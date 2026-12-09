# ------------------------------------------------------------------------------
#  Filename: test_gemini.py
#
#  Purpose:  Unit tests of the Gemini tool: its command and session settings,
#            the result classes, the quota reset, and its use in an agent
#            kind, a tool cycle, and a quality round. No test starts an agent.
#
#  Usage:    PYTHONDONTWRITEBYTECODE=1 python3 -m pytest -p no:cacheprovider
#            docs/architecture/image-acquisition-harness/tests
#
#  Copyright (C) 2026 Logan Kaising.  All rights reserved.
# ------------------------------------------------------------------------------

from __future__ import annotations

import dataclasses
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from test_quality import CFG

from core import agents
from core import state as run_state
from core.common import Stop
from core.runner import Runner
from quality import stages

GEMINI = {"command": ["agy"], "model": "gemini-4-neon-high", "timeout_s": 60}


# --- Command and confinement --------------------------------------------------


def session_settings(tmp_path: Path, monkeypatch) -> dict:
    home = tmp_path / "home"
    for name in (".ssh", ".claude-work", ".gemini", "workspace"):
        (home / name).mkdir(parents=True)
    monkeypatch.setattr(Path, "home", lambda: home)
    argv = agents.command("gemini", GEMINI, tmp_path / "out", tmp_path, [], ["/w", "/d"])
    return json.loads(argv[argv.index("--settings") + 1])


def test_command_pins_the_model_and_takes_the_prompt_on_stdin(tmp_path):
    argv = agents.command("gemini", GEMINI, tmp_path / "out", tmp_path, [], ["/w"])
    assert argv[:3] == ["agy", "--model", "gemini-4-neon-high"]
    assert "--sandbox" in argv and argv[-2:] == ["--output-format", "json"]
    assert not any(a.startswith(("-p", "--print", "--prompt")) for a in argv)
    assert "--dangerously-skip-permissions" not in argv


def test_settings_allow_writes_only_in_the_output_folder(tmp_path, monkeypatch):
    found = session_settings(tmp_path, monkeypatch)
    rules = found["permissions"]
    writes = [r for r in rules["allow"] if r.startswith("write_file")]
    assert writes == [f"write_file({tmp_path / 'out'})"]
    assert {"write_file(/w)", "write_file(/d)"} <= set(rules["deny"])
    assert found["allowNonWorkspaceAccess"] is False
    assert found["enableTerminalSandbox"] is True


def test_settings_deny_the_web_and_the_hidden_home_files(tmp_path, monkeypatch):
    deny = session_settings(tmp_path, monkeypatch)["permissions"]["deny"]
    home = tmp_path / "home"
    assert f"read_file({home / '.ssh'})" in deny
    assert f"read_file({home / '.claude-work'})" in deny
    assert f"read_file({home / 'workspace'})" not in deny
    assert {"read_url(*)", "execute_url(*)", "mcp(*)"} <= set(deny)


def test_the_other_tools_keep_their_command(tmp_path):
    for tool in ("claude", "codex"):
        config = {"command": [tool]}
        old = agents.command(tool, config, tmp_path, tmp_path, ["Glob"])
        assert old == agents.command(tool, config, tmp_path, tmp_path, ["Glob"], ["/w"])
        assert "--settings" not in old


# --- Result classes -----------------------------------------------------------


def result(**values) -> str:
    return json.dumps({"status": "SUCCESS", "response": "Done.", **values})


@pytest.mark.parametrize(
    ("code", "stdout", "stderr", "expected"),
    [
        (0, result(), "", "ok"),
        (0, result(denied_actions=[{"action": "read_url"}]), "", "ok"),
        (0, result(response="", denied_actions=[{"action": "command"}]), "", "transient"),
        (0, result(response=""), "", "error"),
        (1, result(), "", "error"),
        (1, result(status="ERROR", error="invalid model selection"), "", "error"),
        (1, result(status="ERROR", error="code 429 RESOURCE_EXHAUSTED"), "", "quota"),
        (1, result(status="ERROR", error="503 service unavailable"), "", "transient"),
        (0, "not json", "", "error"),
        (0, "[]", "", "error"),
    ],
)
def test_classify(code, stdout, stderr, expected):
    assert agents.classify("gemini", code, stdout, stderr, False, 60)[0] == expected


def test_the_gemini_quota_words_do_not_change_the_other_tools():
    stdout = json.dumps({"type": "error", "message": "the disk quota is full"})
    assert agents.classify("codex", 1, stdout, "", False, 60)[0] == "error"


USAGE = (
    "Gemini Models\tWeekly Limit Remaining\t{week}\t2026-12-13T18:51:55Z\n"
    "Gemini Models\tFive Hour Limit Remaining\t{hours}\t2026-12-06T23:51:55Z\n"
    "Claude and GPT models\tWeekly Limit Remaining\t0%\t2026-12-14T20:43:06Z\n"
)


def test_spent_quota_takes_the_later_reset_of_the_gemini_limits():
    assert agents.spent_quota(USAGE.format(week="99%", hours="98%")) is None
    assert agents.spent_quota(USAGE.format(week="99%", hours="0%")) == (
        "2026-12-06T23:51:55Z"
    )
    assert agents.spent_quota(USAGE.format(week="0%", hours="0%")) == (
        "2026-12-13T18:51:55Z"
    )
    assert agents.spent_quota("") is None


def test_a_failed_run_with_a_spent_limit_is_a_quota_pause(tmp_path):
    """The fake CLI fails with an unknown text, and its usage shows 0%."""
    fake = tmp_path / "agy"
    usage = USAGE.format(week="99%", hours="0%")
    fake.write_text(
        "#!/usr/bin/env python3\nimport sys\n"
        f"if sys.argv[1:] == ['usage']: print({usage!r}); sys.exit(0)\n"
        "sys.stdin.read(); print('{\"status\": \"ERROR\", \"error\": \"odd\"}')\n"
        "sys.exit(1)\n"
    )
    fake.chmod(0o755)
    config = {**GEMINI, "command": [str(fake)]}
    argv = agents.command("gemini", config, tmp_path, tmp_path, [], [])
    kind, detail = agents.invoke(
        "gemini", config, argv, {"PATH": "/usr/bin:/bin"}, "p", {}, tmp_path, tmp_path,
        lambda: None,
    )
    assert kind == "quota" and "odd" in detail
    reference = 1796580000.0  # 2026-12-06T18:00:00Z
    assert agents.parse_reset(detail, reference) == reference + 5 * 3600 + 51 * 60 + 55


# --- Stage kinds --------------------------------------------------------------

WRITER = {"tool": "gemini", "writes": ["src/a.cpp"], "prompt": "fix.md"}
READER = {"tool": "gemini", "writes": [], "prompt": "review.md"}


def make_runner(kinds: dict, settings: dict | None = None):
    run = object.__new__(Runner)
    run.step = SimpleNamespace(kinds=kinds, repairs={}, scope="test")
    run.settings = {"claude": {}, "gemini": GEMINI, **(settings or {})}
    return run


@pytest.mark.parametrize(
    "kind",
    [WRITER, READER, {"tool": "claude", "tool_cycle": ["claude", "codex", "gemini"]}],
)
def test_check_pins_accepts_gemini_in_each_agent_kind(kind):
    make_runner({"a": kind}).check_pins()


@pytest.mark.parametrize("gemini", [None, {"command": ["agy"]}, {"model": "gemini-x"}])
@pytest.mark.parametrize(
    "kind", [WRITER, {"tool": "claude", "tool_cycle": ["claude", "gemini"]}]
)
def test_check_pins_needs_the_gemini_settings(kind, gemini):
    with pytest.raises(Stop, match="settings.gemini"):
        make_runner({"a": kind}, {"gemini": gemini}).check_pins()


def test_check_pins_needs_no_gemini_settings_without_a_gemini_kind():
    make_runner({"a": {"tool": "codex"}}, {"gemini": None}).check_pins()


def test_check_pins_rejects_an_unknown_tool_and_a_pinned_gemini_kind():
    with pytest.raises(Stop, match="tool cycle"):
        make_runner({"a": {"tool": "claude", "tool_cycle": ["other"]}}).check_pins()
    with pytest.raises(Stop, match="account"):
        make_runner({"a": {**WRITER, "account": "work"}}).check_pins()


def test_a_repair_cycle_reaches_gemini():
    kinds = {"repair": {"tool": "claude", "numbered": True,
                        "tool_cycle": ["claude", "codex", "gemini"]}}
    state = run_state.new("base", kinds, [], {})
    for position in range(4):
        run_state.add_stage(state, kinds, "repair", {}, position)
    tools = [state["stages"][i]["tool"] for i in state["order"]]
    assert tools == ["claude", "codex", "gemini", "claude"]
    assert all(tool in state["tools"] for tool in tools)


def test_only_a_step_that_uses_gemini_has_a_gemini_record():
    plain = run_state.new("base", {"a": {"tool": "codex"}}, [], {})
    assert list(plain["tools"]) == ["claude", "codex", "harness"]
    assert "gemini" in run_state.new("base", {"a": WRITER}, [], {})["tools"]


def test_a_quality_round_can_use_gemini_for_each_role():
    config = dataclasses.replace(CFG, rotation={1: ("gemini",) * 3, 2: CFG.rotation[2]})
    step = stages.make_step(config)
    for part in ("audit", "defect", "fix", "static", "fix-repair", "static-repair"):
        kind = step.kinds[f"r1-{part}"]
        assert kind["tool"] == "gemini" and "account" not in kind


def test_render_run_md_lists_gemini_only_when_state_has_it(monkeypatch):
    monkeypatch.setattr("core.runner.now", lambda: 1000.0)
    for kinds, want_gemini in (({"a": {"tool": "codex"}}, False), ({"a": WRITER}, True)):
        run = make_runner(kinds)
        run.step = SimpleNamespace(
            name="Test",
            kinds=kinds,
            pipeline=["a"],
            repairs={},
            scope="test",
            out="out",
        )
        run.command = "python3 core/run.py step"
        run.state = run_state.new("a" * 40, kinds, ["a"], {})
        rendered = run.render_run_md()
        if want_gemini:
            assert "- gemini: available" in rendered
            run.state["tools"]["gemini"]["paused_until"] = 2000.0
            run.state["tools"]["gemini"]["reason"] = "quota on a"
            paused = run.render_run_md()
            assert "- gemini: paused until " in paused
            assert "quota on a" in paused
        else:
            assert "- gemini:" not in rendered
