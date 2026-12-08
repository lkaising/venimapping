# ------------------------------------------------------------------------------
#  Filename: test_step5_core.py
#
#  Purpose:  Unit tests of the optional core features that step 5 added: the
#            agent time limit of a kind, the name of a test target that
#            ctest stopped at its timeout, the build of a separate CMake
#            project against the installed package, and the pinned Codex
#            model and effort. Each test also checks that a step without
#            the feature behaves as before.
#
#  Usage:    PYTHONDONTWRITEBYTECODE=1 python3 -m pytest -p no:cacheprovider
#            docs/architecture/image-acquisition-harness/tests
#
#  Copyright (C) 2026 Logan Kaising.  All rights reserved.
# ------------------------------------------------------------------------------

from __future__ import annotations

import os
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from core import agents, build
from test_core_additions import make_runner

# The lines that ctest prints for a test that passed and for one that ran
# past its TIMEOUT property.
CTEST_OUTPUT = """\
    Start 4: test_vimbax_frame_source
4/5 Test #4: test_vimbax_frame_source .........   Passed    3.21 sec
    Start 5: test_acquisition_controller
5/5 Test #5: test_acquisition_controller ......***Timeout  60.02 sec
"""

# A colcon stand-in for build_and_test and repeat_test. Its test verb prints
# the ctest timeout line when TIMEOUT is set, and writes no XML then.
FAKE_COLCON = """\
import os, sys
from pathlib import Path
verb = sys.argv[1]
if verb == "build":
    sys.exit(0)
if verb == "test-result":
    print("Summary: 1 tests, 0 errors, 0 failures, 0 skipped")
    sys.exit(0)
if os.environ.get("TIMEOUT"):
    print("1/1 Test #1: t ......***Timeout  60.02 sec")
    sys.exit(8)
xml = Path("build/pkg/test_results/pkg/t.gtest.xml")
xml.parent.mkdir(parents=True, exist_ok=True)
xml.write_text('<testsuites><testsuite name="S"><testcase name="A" '
               'classname="pkg.S" status="run" result="completed"/>'
               '</testsuite></testsuites>')
"""

# A cmake stand-in for the installed consumer. It fails the configure when
# the sourced file did not set CONSUMER_OK, and prints an undefined symbol
# when UNDEFINED is set.
FAKE_CMAKE = """\
#!/bin/sh
if [ "$1" = --build ]; then
  if [ -n "$UNDEFINED" ]; then
    echo "main.cpp:(.text+0x1a): undefined reference to \\`create'"
    exit 1
  fi
  echo "[100%] Built target consumer"
  exit 0
fi
if [ -z "$CONSUMER_OK" ]; then
  echo "CMake Error at CMakeLists.txt:8 (target_link_libraries):"
  echo "  but the target was not found."
  exit 1
fi
echo "-- Generating done"
"""


# --- Agent time limit of a kind -----------------------------------------------


def invoked_timeout(monkeypatch, tmp_path: Path, kind: dict) -> int:
    run = make_runner({"implement": kind}, settings={
        "claude": {"command": ["claude"], "timeout_s": 3600,
                   "accounts": []},
        "read_roots": [], "driver_source": str(tmp_path)})
    seen = {}

    def fake_invoke(tool, config, *args):
        seen["timeout"] = config["timeout_s"]
        return "ok", ""
    monkeypatch.setattr(agents, "invoke", fake_invoke)
    run.step.stage_env = "STEP_STAGE"
    stage = run.state["stages"]["implement"]
    run.invoke(stage, {}, "prompt", tmp_path, tmp_path)
    return seen["timeout"]


def test_a_kind_timeout_replaces_the_tool_timeout(monkeypatch, tmp_path):
    kind = {"tool": "claude", "timeout_s": 7200}
    assert invoked_timeout(monkeypatch, tmp_path, kind) == 7200


def test_a_kind_without_a_timeout_keeps_the_tool_timeout(monkeypatch,
                                                         tmp_path):
    kind = {"tool": "claude"}
    assert invoked_timeout(monkeypatch, tmp_path, kind) == 3600


# --- ctest timeout ------------------------------------------------------------


def test_ctest_timeouts_names_only_the_target_that_timed_out():
    assert build.ctest_timeouts(CTEST_OUTPUT) == [
        "test_acquisition_controller"]
    assert build.ctest_timeouts("5/5 Test #5: t ...   Passed  1.0 sec") == []


def colcon_shell(tmp_path: Path, **env: str) -> tuple:
    script = tmp_path / "colcon.py"
    script.write_text(FAKE_COLCON)
    shell = build.Shell({**os.environ, **env}, tmp_path / "logs",
                        tmp_path / "logs/commands.log")
    return shell, [sys.executable, str(script)]


def test_build_and_test_names_a_ctest_timeout(tmp_path):
    shell, colcon = colcon_shell(tmp_path, TIMEOUT="1")
    result = build.build_and_test(shell, colcon, tmp_path, 60, "pkg", ["S"],
                                  ("build", "test"), [])
    assert result["timeouts"] == ["t"]
    assert result["checks"][-1]["detail"].endswith(
        "; ctest stopped t at its timeout")


def test_build_and_test_without_a_timeout_keeps_its_result(tmp_path):
    shell, colcon = colcon_shell(tmp_path)
    result = build.build_and_test(shell, colcon, tmp_path, 60, "pkg", ["S"],
                                  ("build", "test"), [])
    assert result == {"passed": True, "checks": result["checks"],
                      "repairable": True}
    assert "timeout" not in result["checks"][-1]["detail"]


def test_repeat_names_the_timeout_of_its_run(tmp_path):
    shell, colcon = colcon_shell(tmp_path, TIMEOUT="1")
    result = build.repeat_test(shell, colcon, tmp_path, "pkg", "t", 3,
                               ["S.A"], 60, tmp_path / "keep")
    assert result["failed_run"] == 1
    assert result["runs"][0]["timeouts"] == ["t"]
    shell, colcon = colcon_shell(tmp_path)
    result = build.repeat_test(shell, colcon, tmp_path, "pkg", "t", 2,
                               ["S.A"], 60, tmp_path / "keep")
    assert result["passed"] and all("timeouts" not in r
                                    for r in result["runs"])


# --- Installed consumer -------------------------------------------------------


def consumer(tmp_path: Path, setup_text: str, **env: str) -> dict:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(exist_ok=True)
    (bin_dir / "cmake").write_text(FAKE_CMAKE)
    (bin_dir / "cmake").chmod(0o755)
    setup = tmp_path / "setup.bash"
    setup.write_text(setup_text)
    shell = build.Shell({**os.environ, **env,
                         "PATH": f"{bin_dir}:{os.environ['PATH']}"},
                        tmp_path / "logs", tmp_path / "logs/commands.log")
    return build.installed_consumer(shell, tmp_path / "project",
                                    tmp_path / "scratch", setup, 60)


def test_installed_consumer_sources_the_setup_file_first(tmp_path):
    result = consumer(tmp_path, "export CONSUMER_OK=1\n")
    assert result["configure_exit"] == 0 and result["build_exit"] == 0
    assert result["undefined"] == []
    assert (tmp_path / "scratch").is_dir()


def test_installed_consumer_reports_a_failed_configure(tmp_path):
    result = consumer(tmp_path, "true\n")
    assert result["configure_exit"] == 1 and result["build_exit"] is None
    assert any("not found" in line for line in result["errors"])


def test_installed_consumer_reports_an_undefined_symbol(tmp_path):
    result = consumer(tmp_path, "export CONSUMER_OK=1\n", UNDEFINED="1")
    assert result["build_exit"] == 1
    assert result["undefined"] == [
        "main.cpp:(.text+0x1a): undefined reference to `create'"]


def test_cmake_errors_keeps_the_message_below_each_error():
    output = ("-- Found rclcpp\nCMake Error at CMakeLists.txt:7 "
              "(target_link_libraries):\n  Target \"consumer\" links to:\n\n"
              "    pkg::lib\n\n  but the target was not found.\n\n"
              "-- Generating done\nCMake Error at CMakeLists.txt:9 (message):"
              "\n  links rclcpp\n")
    assert build.cmake_errors(output) == [
        "CMake Error at CMakeLists.txt:7 (target_link_libraries): Target "
        "\"consumer\" links to: pkg::lib but the target was not found.",
        "CMake Error at CMakeLists.txt:9 (message): links rclcpp"]


# --- Codex model --------------------------------------------------------------


def codex_argv(config: dict, tmp_path: Path) -> list[str]:
    return agents.command("codex", {"command": ["codex"], **config},
                          tmp_path, tmp_path, [])


def test_codex_gets_the_pinned_model_and_effort(tmp_path):
    argv = codex_argv({"model": "gpt-6.2-astra", "reasoning_effort": "high"},
                      tmp_path)
    assert argv[:7] == ["codex", "exec", "--json", "--model", "gpt-6.2-astra",
                        "--config", 'model_reasoning_effort="high"']
    assert argv[-1] == "-"


def test_codex_without_a_pin_keeps_its_command(tmp_path):
    argv = codex_argv({"timeout_s": 3600}, tmp_path)
    assert "--model" not in argv and "--config" not in argv
    assert argv[:4] == ["codex", "exec", "--json", "--sandbox"]


def test_preflight_passes_pinned_claude_model_when_set(tmp_path):
    from types import SimpleNamespace
    from core import preflight

    for model, want_flag, want_name in (
        ("claude-opus-5-5", ["--model", "claude-opus-5-5"], "claude account personal (claude-opus-5-5)"),
        (None, [], "claude account personal"),
    ):
        check = object.__new__(preflight.Preflight)
        check.step = SimpleNamespace(kinds={})
        check.settings = {
            "claude": {
                "command": ["claude"],
                "model": model,
                "accounts": [{"name": "personal", "config_dir": None}],
            },
            "codex": {"command": ["codex"], "model": None},
        }
        seen = []
        check.agent_item = lambda name, tool, cmd, env, scratch: seen.append((name, tool, cmd))
        check.agent_items(tmp_path)
        claude_calls = [item for item in seen if item[1] == "claude"]
        assert len(claude_calls) == 1
        name, _, cmd = claude_calls[0]
        assert name == want_name
        if want_flag:
            idx = cmd.index("--model")
            assert cmd[idx : idx + 2] == want_flag
        else:
            assert "--model" not in cmd
