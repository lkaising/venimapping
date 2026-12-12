# ------------------------------------------------------------------------------
#  Filename: test_core_additions.py
#
#  Purpose:  Unit tests of the optional core features that the step 2-3
#            quality pass added: a pinned account, the skip rule, the output
#            check, a named repair kind with its limit and shared count, the
#            kind values, the preflight items, and the static tool reports.
#            Each test also checks that a kind without the key behaves as
#            before.
#
#  Usage:    PYTHONDONTWRITEBYTECODE=1 python3 -m pytest -p no:cacheprovider
#            docs/architecture/image-acquisition-harness/tests
#
#  Copyright (C) 2026 Logan Kaising.  All rights reserved.
# ------------------------------------------------------------------------------

from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import preflight, statics, stepconfig
from core import state as run_state
from core.common import Stop
from core.runner import Runner

ACCOUNTS = [
    {"name": "personal", "config_dir": None},
    {"name": "work", "config_dir": "/w"},
]


def make_runner(
    kinds: dict,
    repairs: dict | None = None,
    settings: dict | None = None,
    pipeline: list[str] | None = None,
):
    """Returns a runner with a state and no worktree, git, or run folder."""
    run = object.__new__(Runner)
    run.step = SimpleNamespace(
        kinds=kinds,
        repairs=repairs or {},
        scope="test",
        failure_hints=[],
        out="out",
        folder="h",
        design="d",
        name="Test",
    )
    run.settings = {
        "claude": {"accounts": ACCOUNTS},
        "quota_margin_s": 0,
        "quota_backoff_s": [100],
        **(settings or {}),
    }
    run.state = run_state.new("base", kinds, pipeline or list(kinds), repairs or {})
    run_state.add_accounts(run.state, ACCOUNTS)
    run.worktree = Path("/wt")
    run.events = []
    run.checkpoints = []
    run.save = lambda: None
    run.push = lambda: None
    run.event = run.events.append
    run.checkpoint_run_md = lambda subject, event="run-record": run.checkpoints.append(
        subject
    )
    run.record_error = lambda *args: None
    return run


# --- Pinned account -----------------------------------------------------------


def test_pinned_stage_waits_for_its_own_account():
    run = make_runner(
        {"a": {"tool": "claude", "account": "personal"}, "b": {"tool": "claude"}}
    )
    run.state["accounts"]["personal"]["paused_until"] = 500.0
    run.state["tools"]["claude"]["paused_until"] = 0.0
    assert run.wake_time(run.state["stages"]["a"]) == 500.0
    # A kind without the key waits for the first free account, as before.
    assert run.wake_time(run.state["stages"]["b"]) == 0.0


def test_quota_on_a_pinned_stage_does_not_move_to_another_account(
    monkeypatch, tmp_path
):
    monkeypatch.setattr("core.runner.now", lambda: 1000.0)
    run = make_runner(
        {"a": {"tool": "claude", "account": "personal"}, "b": {"tool": "claude"}}
    )
    for kind in ("a", "b"):
        stage = run.state["stages"][kind]
        attempt = {"dir": str(tmp_path), "account": "personal"}
        run.pause_on_quota(stage, attempt, "no reset time")
    # Both stages paused personal at 1100. work is free.
    assert run.state["accounts"]["personal"]["paused_until"] == 1100.0
    assert run.state["stages"]["a"]["not_before"] == 1100.0
    assert run.state["stages"]["b"]["not_before"] == 0.0
    assert "a waits for personal" in run.events[0]
    assert "b resumes with claude" in run.events[1]


def test_check_pins_rejects_an_unknown_account_and_a_pinned_codex_kind():
    make_runner(
        {"a": {"tool": "claude", "account": "work"}, "b": {"tool": "codex"}}
    ).check_pins()
    with pytest.raises(Stop):
        make_runner({"a": {"tool": "claude", "account": "other"}}).check_pins()
    with pytest.raises(Stop):
        make_runner({"a": {"tool": "codex", "account": "work"}}).check_pins()


def test_tool_label_names_the_pinned_account():
    run = make_runner(
        {"a": {"tool": "claude", "account": "work"}, "b": {"tool": "claude"}}
    )
    assert run.tool_label(run.state["stages"]["a"]) == "claude (work)"
    assert run.tool_label(run.state["stages"]["b"]) == "claude"


# --- Skip rule ----------------------------------------------------------------


def test_skip_rule_records_the_reason_and_a_commit():
    run = make_runner(
        {
            "a": {"tool": "claude", "skip": lambda r, s: "nothing to do"},
            "b": {"tool": "claude", "skip": lambda r, s: None},
            "c": {"tool": "claude"},
        }
    )
    assert run.skip(run.state["stages"]["a"]) is True
    assert run.state["stages"]["a"]["status"] == "skipped"
    assert run.state["stages"]["a"]["result"] == {
        "skipped": True,
        "detail": "nothing to do",
    }
    assert run.checkpoints == ["docs(test): record the skipped a stage"]
    assert run.skip(run.state["stages"]["b"]) is False
    assert run.skip(run.state["stages"]["c"]) is False
    assert run.state["stages"]["c"]["status"] == "pending"


# --- Repair kinds, limits, and counts -----------------------------------------


def failed(run, kind: str) -> dict:
    stage = run.state["stages"][kind]
    stage["result"] = {"passed": False, "repairable": True, "detail": "boom"}
    stage["attempts"] = [{"n": 1}]
    return stage


def test_named_repair_kind_gets_the_parameters_and_shares_a_count():
    kinds = {
        "check": {"tool": "harness", "repair_limit": "max_x", "repair_counter": "x"},
        "gate": {"tool": "harness", "repair_limit": "max_x", "repair_counter": "x"},
        "mend": {"tool": "claude", "repair": True, "outputs": ["n.md"]},
    }
    run = make_runner(
        kinds, {"check": ["mend", "check"], "gate": ["mend", "gate"]}, {"max_x": 2}
    )
    run.continue_after(failed(run, "check"))
    added = run.state["order"][1]
    assert (
        added == "mend" and run.state["stages"]["mend"]["params"]["failed"] == "check"
    )
    assert run.state["repairs"]["x"] == 1
    run.continue_after(failed(run, "gate"))
    assert run.state["repairs"]["x"] == 2
    # The shared count reached the limit of 2, so the next failure stops.
    with pytest.raises(Stop, match="the 2 repair rounds are used"):
        run.continue_after(failed(run, "check"))


def test_repair_kind_by_name_works_as_before():
    kinds = {
        "build": {"tool": "harness", "numbered": True},
        "repair": {"tool": "claude", "numbered": True, "outputs": ["n.md"]},
    }
    run = make_runner(
        kinds,
        {"build": ["repair", "build"]},
        {"max_build_repairs": 1},
        pipeline=["build"],
    )
    run.continue_after(failed(run, "build-1"))
    assert run.state["order"] == ["build-1", "repair-1", "build-2"]
    assert run.state["stages"]["repair-1"]["params"]["failed"] == "build-1"
    assert run.state["stages"]["build-2"]["params"] == {}
    assert run.state["repairs"]["build"] == 1
    assert run.is_repair("repair") and not run.is_repair("build")
    with pytest.raises(Stop, match="the 1 repair rounds are used"):
        run.continue_after(failed(run, "build-2"))


def test_repair_that_changes_no_file_stops_for_a_named_repair_kind(monkeypatch):
    kinds = {"mend": {"tool": "claude", "repair": True, "outputs": ["notes-{id}.md"]}}
    run = make_runner(kinds)
    stage = run.state["stages"]["mend"]
    stage["params"] = {"failed": "check"}
    stage["result"] = None
    stage["attempts"] = [{"n": 1, "changed": []}]
    with pytest.raises(Stop, match="changed no file"):
        run.continue_after(stage)


# --- Output check -------------------------------------------------------------


def test_check_outputs_runs_after_the_generic_checks(tmp_path):
    seen = []

    def check(run, stage, attempt, out_dir):
        seen.append(stage["id"])
        attempt["result"] = {"passed": True}
        return ["bad record"] if stage["id"] == "a" else []

    kinds = {
        "a": {
            "tool": "claude",
            "writes": [],
            "outputs": ["x.json"],
            "check_outputs": check,
        },
        "b": {
            "tool": "claude",
            "writes": [],
            "outputs": ["x.json"],
            "check_outputs": check,
        },
        "c": {"tool": "claude", "writes": [], "outputs": ["x.json"]},
    }
    run = make_runner(kinds)
    guard = {
        "worktree_head": "h",
        "worktree_status": "",
        "driver_head": "d",
        "driver_status": "",
    }
    run.guard_snapshot = lambda: guard
    (tmp_path / "x.json").write_text("{}")
    attempt: dict = {}
    assert run.validate(run.state["stages"]["a"], attempt, tmp_path, guard) == [
        "bad record"
    ]
    assert run.validate(run.state["stages"]["b"], {}, tmp_path, guard) == []
    assert run.validate(run.state["stages"]["c"], {}, tmp_path, guard) == []
    (tmp_path / "x.json").unlink()
    # A missing output fails first, and the hook does not run.
    assert run.validate(run.state["stages"]["a"], {}, tmp_path, guard) == [
        "missing or empty required output x.json"
    ]
    assert seen == ["a", "b"]


# --- Kind values --------------------------------------------------------------


def test_kind_values_fill_placeholders_and_params_win():
    run = make_runner(
        {"a": {"tool": "claude", "values": {"round": "2", "failed": "kind"}}}
    )
    run.state["base_commit"] = "abc"
    stage = run.state["stages"]["a"]
    stage["params"] = {"failed": "param"}
    values = run.stage_values(stage)
    assert values["round"] == "2" and values["failed"] == "param"
    assert values["base"] == "abc"


# --- Preflight items ----------------------------------------------------------


def test_preflight_runs_the_step_items_after_the_build(monkeypatch, tmp_path):
    calls = []
    step = SimpleNamespace(
        name="Test",
        scope="test",
        settings_file=tmp_path / "settings.json",
        home=tmp_path,
        sanitizers=["thread"],
        kinds={},
        pipeline=[],
        preflight_items=[
            lambda check, scratch: calls.append(("item", scratch)),
            lambda check, scratch: calls.append(("second", scratch)),
        ],
    )
    step.settings_file.write_text(json.dumps({"branch": "b"}))
    monkeypatch.setattr(stepconfig, "load", lambda folder: step)
    monkeypatch.setattr(stepconfig, "uses_camera", lambda s: False)
    monkeypatch.setattr(
        preflight.Preflight,
        "__init__",
        lambda self, s, settings: setattr(self, "failures", 0),
    )
    for name in ("git_items", "run_items", "python_item"):
        monkeypatch.setattr(preflight.Preflight, name, lambda self: None)
    monkeypatch.setattr(preflight.Preflight, "env_item", lambda self: True)
    monkeypatch.setattr(
        preflight.Preflight,
        "build_item",
        lambda self, scratch: calls.append(("build", scratch)),
    )
    monkeypatch.setattr(
        preflight.Preflight,
        "sanitizer_item",
        lambda self, scratch, name: calls.append(("sanitizer", scratch)),
    )
    monkeypatch.setattr(sys, "argv", ["preflight.py", str(tmp_path), "--skip-agents"])
    assert preflight.main() == 0
    assert [c[0] for c in calls] == ["build", "sanitizer", "item", "second"]


def test_a_step_without_preflight_items_keeps_the_default():
    fields = stepconfig.StepConfig.__dataclass_fields__
    assert fields["preflight_items"].default_factory() == []


# --- Static tool reports ------------------------------------------------------


def test_tidy_report_and_summary(tmp_path):
    text = (
        f"{tmp_path}/src/a.cpp:3:5: warning: bad [readability-x]\n"
        "12 warnings generated.\n"
        f"{tmp_path}/src/a.cpp:3:5: warning: bad [readability-x]\n"
    )
    found = statics.parse_tidy_report(text, tmp_path)
    assert [(f["file"], f["check"]) for f in found] == [("src/a.cpp", "readability-x")]
    assert statics.tidy_summary("[venimapping] no findings") == 0
    assert statics.tidy_summary("[venimapping] total findings: 2") == 2
    assert statics.tidy_summary("[venimapping] ERROR: clang-tidy failed") is None


def test_include_report_reads_both_file_line_forms():
    text = "  Result        VERIFIED\n  Verified removable together   2\n\nRemovable together (verified)\n-----------------------------\nEach entry shows the original line number and directive.\n\nsrc/p/include/p/a.hpp  (public header)\n  7   #include <memory>\n      Supplied by: x\n\nsrc/p/src/a.cpp\n  4   #include <format>\n\nNot tried\n---------\nsrc/p/src/b.cpp\n  2   #include <map>\n"
    found = statics.parse_include_report(text)
    assert found["result"] == "VERIFIED" and found["count"] == 2
    assert [(f["file"], f["public"], f["line"]) for f in found["removable"]] == [
        ("src/p/include/p/a.hpp", True, 7),
        ("src/p/src/a.cpp", False, 4),
    ]


def test_audit_environment_leaves_out_the_worktree(tmp_path):
    work = tmp_path / "wt"
    work.mkdir()
    env = {
        "PATH": f"/usr/bin:{work}/install/bin",
        "PWD": str(work),
        "CMAKE_PREFIX_PATH": f"/opt/ros:{work}/install/x",
        "HOME": "/home/u",
    }
    clean, dropped = statics.audit_environment(env, work)
    assert dropped == ["CMAKE_PREFIX_PATH", "PWD"]
    assert clean == {"PATH": "/usr/bin", "HOME": "/home/u"}


# --- Bounded output-check retries ---------------------------------------------


def make_agent_runner(
    tmp_path: Path,
    *,
    output_retries: int | None = None,
    writes: list[str] | None = None,
    check_outputs=None,
    repo_head: str = "head-1",
    changed_in_git: str = "",
):
    """Builds a minimal Runner able to execute an agent stage with fake invoke."""
    worktree = tmp_path / "wt"
    (worktree / "prompts").mkdir(parents=True)
    (worktree / "prompts" / "common.md").write_text("Common role.\n")
    (worktree / "prompts" / "task.md").write_text("Do the task.\n")
    for rel in writes or []:
        path = worktree / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"original {rel}\n")

    kinds = {
        "a": {
            "tool": "claude",
            "account": "work",
            "prompt": "task.md",
            "writes": list(writes or []),
            "outputs": ["out/record.json", "out/notes.md"],
            "commit": "docs(test): record stage",
            **({"check_outputs": check_outputs} if check_outputs else {}),
        }
    }
    extra_settings = (
        {"output_retries": output_retries} if output_retries is not None else {}
    )
    run = make_runner(
        kinds,
        settings={
            "driver_source": str(tmp_path / "driver"),
            "read_roots": [],
            **extra_settings,
        },
    )
    run.worktree = worktree
    run.run_dir = tmp_path / "run"
    run.run_dir.mkdir(parents=True)
    run.step.home = worktree
    run.step.references = []
    run.repo = SimpleNamespace(
        head=lambda: repo_head,
        git=lambda *args: changed_in_git,
    )
    guard = {
        "worktree_head": repo_head,
        "worktree_status": "",
        "driver_head": "d",
        "driver_status": "",
    }
    run.guard_snapshot = lambda: dict(guard)
    run.imported: list[dict] = []

    def fake_import(stage):
        stage["status"] = "done"
        run.imported.append(stage["attempts"][-1])

    run.import_stage = fake_import
    return run


def test_output_retries_defaults_to_zero_and_stops_on_first_failure(tmp_path):
    def check(run, stage, attempt, out_dir):
        data = json.loads((out_dir / "out/record.json").read_text())
        return ["r1-1: change is shorter than 30 characters"] if data["bad"] else []

    run = make_agent_runner(tmp_path, check_outputs=check)
    seen_prompts: list[str] = []

    def fake_invoke(stage, attempt, prompt, attempt_dir, out_dir):
        seen_prompts.append(prompt)
        assert not (out_dir / "out/record.json").exists()
        (out_dir / "out").mkdir(parents=True, exist_ok=True)
        (out_dir / "out/record.json").write_text(json.dumps({"bad": True}))
        (out_dir / "out/notes.md").write_text("notes\n")
        return "ok", ""

    run.invoke = fake_invoke
    stage = run.state["stages"]["a"]
    with pytest.raises(Stop, match="r1-1: change is shorter than 30 characters"):
        run.execute(stage)
    assert stage["status"] == "failed"
    assert len(stage["attempts"]) == 1
    assert run.output_retries() == 0

    # With output_retries=0, resuming does not seed prior files or add retry text.
    run.recover()
    with pytest.raises(Stop):
        run.execute(stage)
    assert "## Output check retry" not in seen_prompts[-1]


def test_output_retry_seeds_prior_files_and_passes_feedback_on_second_attempt(tmp_path):
    def check(run, stage, attempt, out_dir):
        data = json.loads((out_dir / "out/record.json").read_text())
        if len(data["change"]) < 30:
            return ["r1-11: change is missing or shorter than 30 characters"]
        return []

    run = make_agent_runner(
        tmp_path, output_retries=1, writes=["src/a.cpp"], check_outputs=check
    )
    prompts: list[str] = []

    def fake_invoke(stage, attempt, prompt, attempt_dir, out_dir):
        prompts.append(prompt)
        (out_dir / "out").mkdir(parents=True, exist_ok=True)
        if attempt["n"] == 1:
            assert "## Output check retry" not in prompt
            (out_dir / "src/a.cpp").write_text("edited by attempt 1\n")
            (out_dir / "out/record.json").write_text(
                json.dumps({"change": "Delete lines 51 and 52.", "keep": 37})
            )
            (out_dir / "out/notes.md").write_text("all 37 findings\n")
        else:
            assert "## Output check retry (read this first)" in prompt
            assert "r1-11: change is missing or shorter than 30 characters" in prompt
            assert (out_dir / "src/a.cpp").read_text() == "edited by attempt 1\n"
            assert (out_dir / "out/notes.md").read_text() == "all 37 findings\n"
            data = json.loads((out_dir / "out/record.json").read_text())
            assert data["keep"] == 37
            data["change"] = "Delete the two-line comment above record_cutoff."
            (out_dir / "out/record.json").write_text(json.dumps(data))
        return "ok", ""

    run.invoke = fake_invoke
    stage = run.state["stages"]["a"]

    run.execute(stage)
    assert stage["status"] == "pending"
    assert stage["output_failures"] == 1
    assert stage["attempts"][0]["outcome"] == "error"
    assert stage["attempts"][0]["output_problems"] == [
        "r1-11: change is missing or shorter than 30 characters"
    ]
    assert any("retrying with feedback" in e for e in run.events)

    run.execute(stage)
    assert stage["status"] == "done"
    assert stage["output_failures"] == 0
    assert [a["outcome"] for a in stage["attempts"]] == ["error", "ok"]
    assert len(run.imported) == 1
    assert run.imported[0]["changed"] == ["src/a.cpp"]


def test_output_retry_stops_when_budget_exhausted_and_resumes_from_last_attempt(
    tmp_path,
):
    def check(run, stage, attempt, out_dir):
        data = json.loads((out_dir / "out/record.json").read_text())
        return [data["err"]] if data.get("err") else []

    run = make_agent_runner(tmp_path, output_retries=1, check_outputs=check)
    seen_prompts: list[str] = []

    def fake_invoke(stage, attempt, prompt, attempt_dir, out_dir):
        seen_prompts.append(prompt)
        (out_dir / "out").mkdir(parents=True, exist_ok=True)
        if attempt["n"] == 1:
            (out_dir / "out/notes.md").write_text("attempt 1\n")
            (out_dir / "out/record.json").write_text(json.dumps({"err": "first err"}))
        elif attempt["n"] == 2:
            assert "first err" in prompt
            assert (out_dir / "out/notes.md").read_text() == "attempt 1\n"
            (out_dir / "out/notes.md").write_text("attempt 2\n")
            (out_dir / "out/record.json").write_text(json.dumps({"err": "second err"}))
        else:
            assert "second err" in prompt
            assert (out_dir / "out/notes.md").read_text() == "attempt 2\n"
            (out_dir / "out/notes.md").write_text("attempt 3\n")
            (out_dir / "out/record.json").write_text(json.dumps({"err": ""}))
        return "ok", ""

    run.invoke = fake_invoke
    stage = run.state["stages"]["a"]
    run.execute(stage)
    assert stage["status"] == "pending" and stage["output_failures"] == 1
    with pytest.raises(Stop, match="second err"):
        run.execute(stage)
    assert stage["status"] == "failed"

    run.recover()
    assert stage["status"] == "pending" and stage["output_failures"] == 0
    run.execute(stage)
    assert stage["status"] == "done"
    assert [a["outcome"] for a in stage["attempts"]] == ["error", "error", "ok"]


def test_output_retry_survives_intervening_quota_pause(tmp_path):
    def check(run, stage, attempt, out_dir):
        data = json.loads((out_dir / "out/record.json").read_text())
        return ["short change"] if data.get("short") else []

    run = make_agent_runner(tmp_path, output_retries=1, check_outputs=check)

    def fake_invoke(stage, attempt, prompt, attempt_dir, out_dir):
        (out_dir / "out").mkdir(parents=True, exist_ok=True)
        if attempt["n"] == 1:
            (out_dir / "out/record.json").write_text(json.dumps({"short": True}))
            (out_dir / "out/notes.md").write_text("from attempt 1\n")
            return "ok", ""
        if attempt["n"] == 2:
            assert (out_dir / "out/notes.md").read_text() == "from attempt 1\n"
            return "quota", "rate limit exceeded"
        assert "## Output check retry (read this first)" in prompt
        assert "short change" in prompt
        assert (out_dir / "out/notes.md").read_text() == "from attempt 1\n"
        (out_dir / "out/record.json").write_text(json.dumps({"short": False}))
        return "ok", ""

    run.invoke = fake_invoke
    stage = run.state["stages"]["a"]
    run.execute(stage)
    assert stage["output_failures"] == 1
    run.execute(stage)
    assert stage["attempts"][-1]["outcome"] == "quota"
    assert stage["output_failures"] == 1
    run.execute(stage)
    assert stage["status"] == "done"
    assert [a["outcome"] for a in stage["attempts"]] == ["error", "quota", "ok"]


def test_output_retry_resumes_legacy_stopped_attempt_without_output_problems_key(
    tmp_path,
):
    def check(run, stage, attempt, out_dir):
        data = json.loads((out_dir / "out/record.json").read_text())
        return [] if len(data["change"]) >= 30 else ["too short"]

    run = make_agent_runner(tmp_path, output_retries=1, check_outputs=check)
    stage = run.state["stages"]["a"]
    prior_dir = run.run_dir / "attempts" / "a" / "1"
    (prior_dir / "out" / "out").mkdir(parents=True)
    (prior_dir / "out" / "out" / "record.json").write_text(
        json.dumps({"change": "Delete lines 51 and 52."})
    )
    (prior_dir / "out" / "out" / "notes.md").write_text("saved audit\n")
    stage["status"] = "failed"
    stage["attempts"].append(
        {
            "n": 1,
            "dir": str(prior_dir),
            "outcome": "error",
            "detail": "output check failed: r1-11: change is missing or shorter than 30 characters",
            "start_commit": "older-commit",
        }
    )

    def fake_invoke(stage, attempt, prompt, attempt_dir, out_dir):
        assert attempt["n"] == 2
        assert "## Output check retry (read this first)" in prompt
        assert "r1-11: change is missing or shorter than 30 characters" in prompt
        assert (out_dir / "out/notes.md").read_text() == "saved audit\n"
        data = json.loads((out_dir / "out/record.json").read_text())
        data["change"] = "Delete the two-line comment above record_cutoff."
        (out_dir / "out/record.json").write_text(json.dumps(data))
        return "ok", ""

    run.invoke = fake_invoke
    run.recover()
    run.execute(stage)
    assert stage["status"] == "done"
    assert [a["outcome"] for a in stage["attempts"]] == ["error", "ok"]


@pytest.mark.parametrize("violation", ["unexpected", "symlink", "worktree"])
def test_output_retry_never_retries_boundary_or_guard_violations(tmp_path, violation):
    run = make_agent_runner(tmp_path, output_retries=1)
    if violation == "worktree":
        snapshots = iter(
            [
                {
                    "worktree_head": "head-1",
                    "worktree_status": "",
                    "driver_head": "d",
                    "driver_status": "",
                },
                {
                    "worktree_head": "head-1",
                    "worktree_status": " M src/bad.cpp",
                    "driver_head": "d",
                    "driver_status": "",
                },
            ]
        )
        run.guard_snapshot = lambda: next(snapshots)

    def fake_invoke(stage, attempt, prompt, attempt_dir, out_dir):
        (out_dir / "out").mkdir(parents=True, exist_ok=True)
        (out_dir / "out/record.json").write_text("{}")
        (out_dir / "out/notes.md").write_text("ok\n")
        if violation == "unexpected":
            (out_dir / "src/forbidden.cpp").parent.mkdir(parents=True, exist_ok=True)
            (out_dir / "src/forbidden.cpp").write_text("// nope\n")
        elif violation == "symlink":
            (out_dir / "out/link.md").symlink_to(out_dir / "out/notes.md")
        return "ok", ""

    run.invoke = fake_invoke
    stage = run.state["stages"]["a"]
    with pytest.raises(Stop):
        run.execute(stage)
    assert stage["status"] == "failed"
    assert stage.get("output_failures", 0) == 0
    assert "output_problems" not in stage["attempts"][0]
    # Even on manual resume, a guard-failed attempt is never used as a seed.
    stage["attempts"].append({"n": 2})
    assert run.previous_output_failure(stage) is None


def test_output_retry_skips_seeding_when_writable_source_changed_in_git(tmp_path):
    run = make_agent_runner(
        tmp_path,
        output_retries=1,
        writes=["src/a.cpp"],
        repo_head="head-2",
        changed_in_git="src/a.cpp\n",
    )
    stage = run.state["stages"]["a"]
    prior_dir = run.run_dir / "attempts" / "a" / "1"
    (prior_dir / "out" / "src").mkdir(parents=True)
    (prior_dir / "out" / "src" / "a.cpp").write_text("stale\n")
    stage["attempts"].append(
        {
            "n": 1,
            "dir": str(prior_dir),
            "outcome": "error",
            "output_problems": ["short reason"],
            "start_commit": "head-1",
        }
    )
    stage["attempts"].append({"n": 2})
    assert run.previous_output_failure(stage) is None


def test_seed_agent_out_dir_ignores_symlinks_in_prior_attempt(tmp_path):
    run = make_agent_runner(tmp_path, output_retries=1, writes=["src/a.cpp"])
    stage = run.state["stages"]["a"]
    prior_dir = run.run_dir / "attempts" / "a" / "1"
    (prior_dir / "out" / "out").mkdir(parents=True)
    secret = tmp_path / "outside.txt"
    secret.write_text("secret\n")
    (prior_dir / "out" / "out" / "notes.md").symlink_to(secret)
    (prior_dir / "out" / "out" / "record.json").write_text('{"ok": true}\n')
    out_dir = run.run_dir / "attempts" / "a" / "2" / "out"
    out_dir.mkdir(parents=True)

    run.seed_agent_out_dir(stage, out_dir, {"dir": str(prior_dir)})
    assert not (out_dir / "out/notes.md").exists()
    assert (out_dir / "out/record.json").read_text() == '{"ok": true}\n'
    assert (out_dir / "src/a.cpp").read_text() == "original src/a.cpp\n"
