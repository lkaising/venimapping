# ------------------------------------------------------------------------------
#  Filename: step.py
#
#  Purpose:  Declares design steps 2 and 3, the acquisition error domain and
#            the frame API, as one step for the harness core: the files, the
#            stage kinds and the pipeline, the repair rules, the commit
#            names, the checks, and the handlers of the baseline, build, and
#            sanitize stages. No stage uses the camera.
#
#  Usage:    python3 docs/architecture/image-acquisition-harness/core/run.py
#            docs/architecture/image-acquisition-step-2-3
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
HARNESS = "docs/architecture/image-acquisition-step-2-3"
OUT = f"{HARNESS}/output"
DESIGN = "docs/architecture/image-acquisition-design.md"


# --- Stage handlers -----------------------------------------------------------


def shell_for(run, stage: dict, attempt: dict, out_dir: Path) -> Shell:
    log_dir = run.log_dir(stage, attempt, out_dir)
    return Shell(run.env(), log_dir, log_dir / "commands.log")


def context(run, shell: Shell) -> Context:
    baseline = (run.state["stages"].get("baseline") or {}).get("result") or {}
    return Context(
        worktree=run.worktree, base=run.state["base_commit"], shell=shell,
        log_dir=shell.cwd, colcon=run.settings["build"]["colcon"],
        timeout_s=run.settings["build"]["timeout_s"], run_dir=run.run_dir,
        baseline=baseline.get("warnings") or [],
        prefix=run.settings["sanitize"]["prefix"])


def finish(run, stage: dict, attempt: dict, found: list[dict],
           extra: dict) -> None:
    """Sets the attempt result from the check list."""
    failed = [c for c in found if not c["passed"]]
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
    """Builds and tests the package, then runs the build exit checks."""
    if not ((run.state["stages"].get("baseline") or {}).get("result")
            or {}).get("passed"):
        raise Stop("the build stage needs the warning baseline, and the "
                   "baseline stage has not passed",
                   "Check state.json. The baseline stage must run first.")
    shell = shell_for(run, stage, attempt, out_dir)
    ctx = context(run, shell)
    if missing_tool(run, stage, attempt, shell, [ctx.colcon[0]]):
        return
    # A test target that the CMake file no longer adds keeps its old XML.
    shutil.rmtree(run.worktree / "build" / PACKAGE / "test_results",
                  ignore_errors=True)
    core = build.build_and_test(shell, ctx.colcon, run.worktree,
                                ctx.timeout_s, PACKAGE, SUITES,
                                run.step.build_checks, [])
    # The build adds this worktree's overlay, so the next stage sources the
    # environment again.
    run.env_cache = None
    found = [dict(c, repairable=True) for c in core["checks"]]
    built = found[0]["passed"]
    checks.run_checks(ctx, checks.BUILD_CHECKS, found,
                      None if built else checks.SOURCE_CHECKS)
    finish(run, stage, attempt, found, {
        "cases": ctx.facts.get("cases", {}),
        "warnings": (ctx.facts.get("warnings") or {}).get("warnings"),
        "new_warnings": ctx.facts.get("new_warnings"),
    })


def sanitize_stage(run, stage: dict, attempt: dict, out_dir: Path) -> None:
    """Builds the package with ThreadSanitizer and runs test_frame_fanout."""
    shell = shell_for(run, stage, attempt, out_dir)
    ctx = context(run, shell)
    found: list[dict] = []
    checks.run_checks(ctx, checks.SANITIZE_CHECKS, found)
    tsan = ctx.facts.get("tsan") or {}
    finish(run, stage, attempt, found, {
        "cases": tsan.get("cases", {}), "reports": tsan.get("reports", {}),
        "fatal": tsan.get("fatal", [])})


# --- Step config --------------------------------------------------------------

# Each stage kind. Agent kinds write only their listed paths. Log folders are
# under the output folder. The project .gitignore ignores each folder named
# build, install, or log, so no log folder uses those names.
KINDS = {
    "baseline": {"tool": "harness", "logs": "warnings", "run": baseline_stage,
                 "commit": "test(step2-3): record the compiler warnings at "
                           "the run base"},
    "implement": {
        "tool": "claude", "prompt": "implement.md", "writes": FILES,
        "outputs": [f"{OUT}/implement-notes.md"],
        "new_files": checks.NEW_FILES, "changed_files": checks.CHANGED_FILES,
        "commit": "feat(camera): add the acquisition error domain and the "
                  "frame API"},
    "repair": {
        "tool": "claude", "prompt": "repair.md", "writes": FILES,
        "outputs": [f"{OUT}/repairs/{{id}}.md"], "numbered": True,
        "commit": "fix(camera): repair the failed {failed} check ({id})"},
    "review": {
        "tool": "codex", "prompt": "review.md", "writes": [],
        "outputs": [f"{OUT}/review.md", f"{OUT}/review.json"],
        "commit": "docs(step2-3): record the Codex review of steps 2 and 3"},
    "fix": {
        "tool": "claude", "prompt": "fix.md", "writes": FILES,
        "outputs": [f"{OUT}/fixes.md"],
        "commit": "fix(camera): apply the step 2-3 review fixes"},
    "build": {"tool": "harness", "numbered": True, "logs": "colcon",
              "run": build_stage,
              "commit": "test(step2-3): record the camera package build and "
                        "test ({id})"},
    "sanitize": {"tool": "harness", "numbered": True, "logs": "sanitize",
                 "run": sanitize_stage,
                 "commit": "test(step2-3): record the ThreadSanitizer run "
                           "({id})"},
    "report": {"tool": "harness", "run": report_stage,
               "commit": "docs(step2-3): record the step 2-3 report"},
}
PIPELINE = ["baseline", "implement", "build", "review", "fix", "build",
            "sanitize", "report"]

FAILURE_HINTS = [
    ("FATAL: ThreadSanitizer",
     "The ThreadSanitizer runtime cannot start, so a file change cannot "
     "fix it. Run the preflight and read its thread sanitizer item. If "
     "the program fails under the prefix too, check sanitize.prefix in "
     "settings.json. Changing vm.mmap_rnd_bits needs root and is your "
     "decision."),
    ("missing tool", "Source scripts/env.sh in a terminal and make sure "
                     "that the tool is on PATH."),
    ("at the run base", "The package does not build at the run base "
                        "commit, so the warning baseline is missing. Build "
                        "it with scripts/env.sh sourced and fix the cause."),
    ("S2.1:", "The package does not compile. Read the compiler errors in "
              "commands.log and the repair notes. Fix the files by hand or "
              "decide on more repair rounds in max_build_repairs."),
]

STEP = StepConfig(
    name="Step 2-3",
    scope="step2-3",
    trailer="Step2-3",
    stage_env="STEP2_3_STAGE",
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
    repairs={"build": ["repair", "build"],
             "sanitize": ["repair", "build", "sanitize"]},
    build_checks=("S2.1", "T1"),
    test_names=SUITES,
    prebuilds=[],
    exit_checks=checks.EXIT_CHECKS,
    failure_hints=FAILURE_HINTS,
    read_features={},
    report=lambda state, settings: report.render(state, settings, OUT),
    test_modules=[],
    test_versions=[],
    test_packages=["ament_cmake_gtest"],
    sanitizers=["thread"],
)
