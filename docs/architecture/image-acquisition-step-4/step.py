# ------------------------------------------------------------------------------
#  Filename: step.py
#
#  Purpose:  Declares design step 4, the VimbaX frame source, as one step for
#            the harness core: the files, the stage kinds and the pipeline,
#            the two reviews, the repair rules and the repair tool cycle, the
#            commit names, the checks, and the handlers of the baseline and
#            build stages. No stage uses the camera. The tests make ROS nodes
#            in the test environment of settings.json.
#
#  Usage:    python3 docs/architecture/image-acquisition-harness/core/run.py
#            docs/architecture/image-acquisition-step-4
#
#  Copyright (C) 2026 Logan Kaising.  All rights reserved.
# ------------------------------------------------------------------------------

from __future__ import annotations

import json
import shutil
from pathlib import Path

import checks
import report
from checks import FILES, PACKAGE, SUITES, Context
from core import build
from core.build import Shell
from core.common import Stop, atomic_write, excerpt
from core.runner import report_stage
from core.stepconfig import StepConfig

# --- Configuration ------------------------------------------------------------

HOME = Path(__file__).resolve().parent
HARNESS = "docs/architecture/image-acquisition-step-4"
OUT = f"{HARNESS}/output"
DESIGN = "docs/architecture/image-acquisition-design.md"


# --- Stage handlers -----------------------------------------------------------


def shell_for(run, stage: dict, attempt: dict, out_dir: Path) -> Shell:
    log_dir = run.log_dir(stage, attempt, out_dir)
    return Shell(run.env(), log_dir, log_dir / "commands.log")


def fresh_env(run) -> dict[str, str]:
    """Sources the environment again, so it holds the new overlay."""
    run.env_cache = None
    return run.env()


def context(run, shell: Shell) -> Context:
    baseline = (run.state["stages"].get("baseline") or {}).get("result") or {}
    return Context(
        worktree=run.worktree, base=run.state["base_commit"], shell=shell,
        log_dir=shell.cwd, colcon=run.settings["build"]["colcon"],
        timeout_s=run.settings["build"]["timeout_s"], run_dir=run.run_dir,
        baseline=baseline.get("warnings") or [], settings=run.settings,
        ros_env=lambda: fresh_env(run), install=run.worktree / "install",
        guard=build.driver_guard(run.settings))


def finish(run, stage: dict, attempt: dict, found: list[dict],
           extra: dict, logs: Path | None = None) -> None:
    """Sets the attempt result from the check list. With a logs folder, it
    also writes the full result of each check to checks.md there, because
    the repair prompt carries only the end of a long detail."""
    failed = [c for c in found if not c["passed"]]
    if logs is not None:
        (logs / "checks.md").write_text("# Checks\n\n" + "".join(
            f"## {c['id']}: {'PASS' if c['passed'] else 'FAIL'}\n\n"
            f"{c['detail']}\n\n" for c in found))
    result = {
        "passed": not failed,
        "repairable": all(c.get("repairable", True) for c in failed),
        "checks": found,
        "detail": ("; ".join(f"{c['id']}: {c['detail']}" for c in failed)
                   if failed else "each check passed"),
        "log_dir": attempt["log_dir"],
    }
    result.update(extra)
    attempt["result"] = result
    run.event(f"{stage['id']} {'passed' if result['passed'] else 'failed'}: "
              f"{excerpt(result['detail'], 300)}")


def missing_tool(run, stage: dict, attempt: dict, shell: Shell,
                 names: list[str]) -> bool:
    missing = checks.missing_tools(shell.env, names)
    if missing:
        finish(run, stage, attempt, [{
            "id": "tools", "passed": False, "repairable": False,
            "detail": f"missing tool on PATH: {', '.join(missing)}"}], {})
    return bool(missing)


def baseline_stage(run, stage: dict, attempt: dict, out_dir: Path) -> None:
    """Counts the warnings of a full package build at the run base."""
    shell = shell_for(run, stage, attempt, out_dir)
    colcon = run.settings["build"]["colcon"]
    if missing_tool(run, stage, attempt, shell, [colcon[0]]):
        return
    found = build.warning_build(shell, colcon, run.worktree,
                                run.run_dir / "warnings", PACKAGE,
                                run.settings["build"]["timeout_s"])
    atomic_write(shell.cwd / "warnings.json", json.dumps(found, indent=2))
    ok = found["exit"] == 0
    detail = (f"{len(found['warnings'])} warnings in the package files at "
              f"the run base, {len(found['outside'])} in other files"
              if ok else f"the full build at the run base ended with exit "
                         f"{found['exit']}")
    shell.note(f"# check W0: {'PASS' if ok else 'FAIL'} {detail}")
    finish(run, stage, attempt,
           [{"id": "W0", "passed": ok, "repairable": False,
             "detail": detail}],
           {"warnings": found["warnings"]})


def build_stage(run, stage: dict, attempt: dict, out_dir: Path) -> None:
    """Checks the test environment, builds and tests the package with a
    driver check around the tests, then runs the build exit checks."""
    if not ((run.state["stages"].get("baseline") or {}).get("result")
            or {}).get("passed"):
        raise Stop("the build stage needs the warning baseline, and the "
                   "baseline stage has not passed",
                   "Check state.json. The baseline stage must run first.")
    shell = shell_for(run, stage, attempt, out_dir)
    ctx = context(run, shell)
    if missing_tool(run, stage, attempt, shell, [ctx.colcon[0], "ros2"]):
        return
    found: list[dict] = []
    checks.run_checks(ctx, [checks.TEST_ENV_CHECK], found)
    if not found[0]["passed"]:
        finish(run, stage, attempt, found, {}, shell.cwd)
        return
    # A test target that the CMake file no longer adds keeps its old XML.
    shutil.rmtree(run.worktree / "build" / PACKAGE / "test_results",
                  ignore_errors=True)
    core = build.build_and_test(shell, ctx.colcon, run.worktree,
                                ctx.timeout_s, PACKAGE, SUITES,
                                run.step.build_checks, [],
                                guard=("no-driver", ctx.guard))
    # The build adds this worktree's overlay, so the next stage sources the
    # environment again.
    run.env_cache = None
    found += [dict(c, repairable=c["id"] != "no-driver")
              for c in core["checks"]]
    if any(c["id"] == "no-driver" and not c["passed"] for c in found):
        finish(run, stage, attempt, found, {}, shell.cwd)
        return
    built = found[1]["passed"]
    checks.run_checks(ctx, checks.BUILD_CHECKS, found,
                      None if built else checks.SOURCE_CHECKS)
    finish(run, stage, attempt, found, {
        "cases": ctx.facts.get("cases", {}),
        "repeat": ctx.facts.get("repeat"),
        "depends": ctx.facts.get("depends"),
        "warnings": (ctx.facts.get("warnings") or {}).get("warnings"),
        "new_warnings": ctx.facts.get("new_warnings"),
    }, shell.cwd)


# --- Step config --------------------------------------------------------------


def review_kind(tool: str, reviewer: str, prefix: str) -> dict:
    """Returns a review kind. Each review writes only its own two files, and
    its finding ids carry its own prefix."""
    name = f"review-{tool}"
    return {
        "tool": tool, "prompt": "review.md", "writes": [], "review": True,
        "outputs": [f"{OUT}/{name}.md", f"{OUT}/{name}.json"],
        "review_file": f"{OUT}/{name}.json", "id_prefix": prefix,
        "values": {"reviewer": reviewer, "prefix": prefix,
                   "review_md": f"{OUT}/{name}.md",
                   "review_json": f"{OUT}/{name}.json"},
        "commit": f"docs(step4): record the {reviewer} review of step 4"}


# Each stage kind. Agent kinds write only their listed paths. Log folders are
# under the output folder. The project .gitignore ignores each folder named
# build, install, or log, so no log folder uses those names.
KINDS = {
    "baseline": {"tool": "harness", "logs": "warnings", "run": baseline_stage,
                 "commit": "test(step4): record the compiler warnings at the "
                           "run base"},
    "implement": {
        "tool": "claude", "prompt": "implement.md", "writes": FILES,
        "outputs": [f"{OUT}/implement-notes.md"],
        "new_files": checks.NEW_FILES, "changed_files": checks.CHANGED_FILES,
        "commit": "feat(camera): add the VimbaX frame source"},
    # The repairs of the run take Claude, Codex, Claude, and so on. The
    # first repair is most often a compile error in the code of Claude. If
    # it does not hold, the next try comes from the other model.
    "repair": {
        "tool": "claude", "tool_cycle": ["claude", "codex"],
        "prompt": "repair.md", "writes": FILES,
        "outputs": [f"{OUT}/repairs/{{id}}.md"], "numbered": True,
        "commit": "fix(camera): repair the failed {failed} check ({id})"},
    "review-codex": review_kind("codex", "Codex", "x"),
    "review-claude": review_kind("claude", "Claude", "c"),
    "fix": {
        "tool": "claude", "prompt": "fix.md", "writes": FILES,
        "outputs": [f"{OUT}/fixes.md"],
        "commit": "fix(camera): apply the step 4 review fixes"},
    "build": {"tool": "harness", "numbered": True, "logs": "colcon",
              "run": build_stage,
              "commit": "test(step4): record the camera package build and "
                        "test ({id})"},
    "report": {"tool": "harness", "run": report_stage,
               "commit": "docs(step4): record the step 4 report"},
}
PIPELINE = ["baseline", "implement", "build", "review-codex", "review-claude",
            "fix", "build", "report"]

FAILURE_HINTS = [
    ("no-driver:", "A camera driver process ran during the tests, so a file "
                   "change cannot fix it. Step 4 needs no driver. Find out "
                   "who started it and stop it."),
    ("test-env:", "The harness stages need ROS_DOMAIN_ID other than 0 and "
                  "ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST. Set both in "
                  "test_env in settings.json."),
    ("missing tool", "Source scripts/env.sh in a terminal and make sure "
                     "that the tool is on PATH."),
    ("at the run base", "The package does not build at the run base "
                        "commit, so the warning baseline is missing. Build "
                        "it with scripts/env.sh sourced and fix the cause."),
    ("build: colcon build", "The package does not compile. Read the "
                            "compiler errors in commands.log and the repair "
                            "notes. Fix the files by hand or decide on more "
                            "repair rounds in max_build_repairs."),
    ("repeat:", "test_vimbax_frame_source passed once and then failed in a "
                "later run. Read the XML of each run in repeat/ and the "
                "repair notes. A case that waits for discovery must wait "
                "with a limit. Fix the test by hand or decide on more repair "
                "rounds in max_build_repairs."),
]

STEP = StepConfig(
    name="Step 4",
    scope="step4",
    trailer="Step4",
    stage_env="STEP4_STAGE",
    home=HOME,
    folder=HARNESS,
    out=OUT,
    design=DESIGN,
    package=PACKAGE,
    package_label="camera package",
    references=[("Design", DESIGN), ("Harness plan", f"{HARNESS}/plan.md")],
    settings_file=HOME / "settings.json",
    kinds=KINDS,
    pipeline=PIPELINE,
    runner_writes=[f"{OUT}/"],
    repairs={"build": ["repair", "build"]},
    build_checks=("build", "test"),
    test_names=SUITES,
    prebuilds=[],
    exit_checks=checks.EXIT_CHECKS,
    failure_hints=FAILURE_HINTS,
    read_features={},
    report=lambda state, settings: report.render(state, settings, OUT),
    test_modules=[],
    test_versions=[],
    test_packages=["ament_cmake_gtest"],
)
