# ------------------------------------------------------------------------------
#  Filename: test_step4_core.py
#
#  Purpose:  Unit tests of the optional core features that step 4 added: the
#            test environment, the repeated test runs, the driver check
#            around the tests, more than one review, and the repair tool
#            cycle. Each test also checks that a step without the key
#            behaves as before.
#
#  Usage:    PYTHONDONTWRITEBYTECODE=1 python3 -m pytest -p no:cacheprovider
#            docs/architecture/image-acquisition-harness/tests
#
#  Copyright (C) 2026 Logan Kaising.  All rights reserved.
# ------------------------------------------------------------------------------

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pytest

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from core import build, review
from core import state as run_state
from core.common import Stop, apply_test_env
from test_core_additions import make_runner

REVIEWS = {
    "review-codex": {"tool": "codex", "review": True, "id_prefix": "x"},
    "review-claude": {"tool": "claude", "review": True, "id_prefix": "c"},
    "fix": {"tool": "claude"},
}

# A colcon stand-in for one test target. Run n fails when n is in
# FAIL_RUNS. Each run writes its own gtest XML.
FAKE_COLCON = """\
import os, sys
from pathlib import Path
count = Path("count")
n = int(count.read_text()) + 1 if count.exists() else 1
count.write_text(str(n))
fail = str(n) in os.environ.get("FAIL_RUNS", "").split(",")
xml = Path("build/pkg/test_results/pkg/t.gtest.xml")
xml.parent.mkdir(parents=True, exist_ok=True)
body = '<failure message="run %d"/>' % n if fail else ""
xml.write_text('<testsuites><testsuite name="S">'
               '<testcase name="A" classname="pkg.S" status="run" '
               'result="completed">%s</testcase></testsuite></testsuites>'
               % body)
sys.exit(1 if fail else 0)
"""


# --- Test environment ---------------------------------------------------------


def test_test_env_sets_each_variable_after_the_sourced_values():
    env = {"ROS_DOMAIN_ID": "0", "ROS_AUTOMATIC_DISCOVERY_RANGE": "SUBNET"}
    settings = {"test_env": {"ROS_DOMAIN_ID": 42,
                             "ROS_AUTOMATIC_DISCOVERY_RANGE": "LOCALHOST"}}
    assert apply_test_env(env, settings) == {
        "ROS_DOMAIN_ID": "42", "ROS_AUTOMATIC_DISCOVERY_RANGE": "LOCALHOST"}


def test_test_env_without_the_key_changes_nothing():
    env = {"ROS_AUTOMATIC_DISCOVERY_RANGE": "SUBNET"}
    assert apply_test_env(dict(env), {}) == env
    assert apply_test_env(dict(env), {"test_env": None}) == env


# --- Repeated test runs -------------------------------------------------------


def repeat(tmp_path: Path, fail_runs: str, guard=None) -> dict:
    script = tmp_path / "colcon.py"
    script.write_text(FAKE_COLCON)
    shell = build.Shell({**os.environ, "FAIL_RUNS": fail_runs},
                        tmp_path / "logs", tmp_path / "logs/commands.log")
    return build.repeat_test(shell, [sys.executable, str(script)], tmp_path,
                             "pkg", "t", 5, ["S.A"], 60, tmp_path / "keep",
                             guard)


def test_repeat_passes_when_each_run_passes(tmp_path):
    result = repeat(tmp_path, "")
    assert result["passed"] and result["failed_run"] is None
    assert [r["n"] for r in result["runs"]] == [1, 2, 3, 4, 5]
    assert len(list((tmp_path / "keep").glob("t.run*.gtest.xml"))) == 5


def test_repeat_shows_a_failure_in_run_3_of_5(tmp_path):
    result = repeat(tmp_path, "3")
    assert not result["passed"]
    assert result["failed_run"] == 3
    assert result["failed_cases"] == {"S.A": "failed"}
    assert [r["cases"]["S.A"] for r in result["runs"]] == [
        "passed", "passed", "failed"]
    assert "run 3" in (tmp_path / "keep/t.run3.gtest.xml").read_text()


def test_repeat_stops_before_the_first_run_on_a_guard_problem(tmp_path):
    result = repeat(tmp_path, "", guard=lambda: "a driver runs")
    assert not result["passed"] and result["runs"] == []
    assert result["guard"] == "before the first run: a driver runs"


# --- Driver check around the tests --------------------------------------------


def test_driver_guard_finds_nothing_for_a_process_that_does_not_run():
    guard = build.driver_guard({"camera": {"driver_process": "no_such_proc_x"}})
    assert guard() == ""


def test_build_and_test_guard_fails_before_colcon_test(tmp_path):
    script = tmp_path / "colcon.py"
    script.write_text("import sys\nsys.exit(0)\n")
    shell = build.Shell(dict(os.environ), tmp_path / "logs",
                        tmp_path / "logs/commands.log")
    result = build.build_and_test(
        shell, [sys.executable, str(script)], tmp_path, 60, "pkg", ["S"],
        ("build", "test"), [], guard=("no-driver", lambda: "a driver runs"))
    assert result["passed"] is False and result["repairable"] is False
    assert [(c["id"], c["passed"]) for c in result["checks"]] == [
        ("build", True), ("no-driver", False)]
    assert "colcon.py test" not in (tmp_path / "logs/commands.log").read_text()


# --- More than one review -----------------------------------------------------


def test_review_id_prefix_is_checked_only_when_the_kind_has_one(tmp_path):
    path = tmp_path / "review-codex.json"
    path.write_text(json.dumps({"findings": [
        {"id": "x1", "severity": "minor"}, {"id": "4", "severity": "minor"}]}))
    assert review.check_review(path, {}, "x") == [
        "finding id 4 is not x and a number"]
    assert review.check_review(path, {}) == []


def review_state(codex: list[str], claude: list[str]) -> dict:
    state = run_state.new("base", REVIEWS, list(REVIEWS), {})
    state["stages"]["review-codex"]["result"] = {
        "findings": [{"id": i} for i in codex]}
    state["stages"]["review-claude"]["result"] = {
        "findings": [{"id": i} for i in claude]}
    return state


def test_findings_reads_each_review_kind_in_stage_order():
    state = review_state(["x1", "x2"], ["c1"])
    assert [f["id"] for f in review.findings(state, REVIEWS)] == [
        "x1", "x2", "c1"]
    # Without kinds, only a stage named review counts, as before.
    assert review.findings(state) == []


def test_fixes_needs_its_own_entry_for_each_finding_of_each_review(tmp_path):
    state = review_state(["x1"], ["c1", "c2"])
    fixes = tmp_path / "fixes.md"
    fixes.write_text("# Fixes\n\n- **x1**: Fixed. c2 says the same thing.\n"
                     "| c1 | Rejected |\n")
    assert review.check_fixes(fixes, state, REVIEWS) == [
        "fixes.md has no entry for c2"]
    fixes.write_text(fixes.read_text() + "### c2\n\nFixed with x1.\n")
    assert review.check_fixes(fixes, state, REVIEWS) == []


def test_fixes_without_kinds_keeps_the_old_rule(tmp_path):
    kinds = {"review": {"tool": "codex"}, "fix": {"tool": "claude"}}
    state = run_state.new("base", kinds, ["review", "fix"], {})
    state["stages"]["review"]["result"] = {"findings": [{"id": "1"},
                                                        {"id": "2"}]}
    fixes = tmp_path / "fixes.md"
    fixes.write_text("Finding 1 and finding 2 are fixed.\n")
    assert review.check_fixes(fixes, state) == []


def test_only_the_last_review_decides_the_fix_skip():
    run = make_runner(REVIEWS)
    first = run.state["stages"]["review-codex"]
    second = run.state["stages"]["review-claude"]
    assert run.last_review(first) is False
    second["status"] = "done"
    assert run.last_review(first) is True
    assert run.last_review(second) is True
    assert run.is_review("review-codex") and not run.is_review("fix")


def test_the_kind_named_review_keeps_its_meaning():
    run = make_runner({"review": {"tool": "codex"}, "fix": {"tool": "claude"}})
    assert run.is_review("review")
    assert run.review_file(run.state["stages"]["review"]) == "out/review.json"


# --- Repair tool cycle --------------------------------------------------------


def test_tool_cycle_picks_the_tool_by_the_run_wide_count():
    kinds = {"repair": {"tool": "claude", "numbered": True,
                        "tool_cycle": ["claude", "codex"]}}
    state = run_state.new("base", {}, [], {})
    tools = [state["stages"][run_state.add_stage(state, kinds, "repair", {},
                                                 0)]["tool"]
             for _ in range(3)]
    assert tools == ["claude", "codex", "claude"]


def test_a_repair_without_a_cycle_keeps_its_tool():
    kinds = {"repair": {"tool": "codex", "numbered": True}}
    state = run_state.new("base", {}, [], {})
    tools = [state["stages"][run_state.add_stage(state, kinds, "repair", {},
                                                 0)]["tool"]
             for _ in range(2)]
    assert tools == ["codex", "codex"]


@pytest.mark.parametrize("config", [
    {"tool": "claude", "tool_cycle": []},
    {"tool": "claude", "tool_cycle": ["claude", "unknown"]},
    {"tool": "claude", "tool_cycle": ["claude"], "account": "work"},
])
def test_check_pins_stops_on_a_bad_tool_cycle(config):
    run = make_runner({"repair": config})
    with pytest.raises(Stop, match="tool cycle"):
        run.check_pins()
