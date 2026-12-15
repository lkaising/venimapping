# ------------------------------------------------------------------------------
#  Filename: step.py
#
#  Purpose:  Declares design step 7 (silence, outage, and wedge recovery) as
#            one step for the harness core: the 12 max writable files, the
#            stage kinds and pipeline, three blind reviews (Codex, Claude,
#            Gemini), the build/sanitize/tidy/includes repair cascades and
#            3-tool repair cycle, the 5400 s implement timeout, the commit
#            names, the checks (including plain controller runtime < 30 s), the
#            preflight static items, and the stage handlers. No stage uses the
#            camera. Each harness stage runs in the isolated test environment
#            of settings.json.
#
#  Usage:    python3 docs/architecture/image-acquisition-harness/core/run.py
#            docs/architecture/image-acquisition-step-7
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
from core import build, statics
from core.build import Shell
from core.common import Stop, atomic_write, excerpt
from core.runner import report_stage
from core.stepconfig import StepConfig

# --- Configuration ------------------------------------------------------------

HOME = Path(__file__).resolve().parent
HARNESS = "docs/architecture/image-acquisition-step-7"
OUT = f"{HARNESS}/output"
DESIGN = "docs/architecture/image-acquisition-design.md"
IMPLEMENT_TIMEOUT_S = 5400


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
        worktree=run.worktree,
        base=run.state["base_commit"],
        shell=shell,
        log_dir=shell.cwd,
        colcon=run.settings["build"]["colcon"],
        timeout_s=run.settings["build"]["timeout_s"],
        run_dir=run.run_dir,
        baseline=baseline.get("warnings") or [],
        settings=run.settings,
        ros_env=lambda: fresh_env(run),
        install=run.worktree / "install",
        guard=build.driver_guard(run.settings),
        prefix=run.settings["sanitize"]["prefix"],
    )


def finish(
    run,
    stage: dict,
    attempt: dict,
    found: list[dict],
    extra: dict,
    logs: Path | None = None,
) -> None:
    """Sets the attempt result from the check list. With a logs folder, it also
    writes the full result of each check to checks.md there."""
    failed = [c for c in found if not c["passed"]]
    if logs is not None:
        (logs / "checks.md").write_text(
            "# Checks\n\n"
            + "".join(
                f"## {c['id']}: {'PASS' if c['passed'] else 'FAIL'}\n\n"
                f"{c['detail']}\n\n"
                for c in found
            )
        )
    result = {
        "passed": not failed,
        "repairable": all(c.get("repairable", True) for c in failed),
        "checks": found,
        "detail": (
            "; ".join(f"{c['id']}: {c['detail']}" for c in failed)
            if failed
            else "each check passed"
        ),
        "log_dir": attempt["log_dir"],
    }
    result.update(extra)
    attempt["result"] = result
    run.event(
        f"{stage['id']} {'passed' if result['passed'] else 'failed'}: "
        f"{excerpt(result['detail'], 300)}"
    )


def missing_tool(
    run, stage: dict, attempt: dict, shell: Shell, names: list[str]
) -> bool:
    missing = checks.missing_tools(shell.env, names)
    if missing:
        finish(
            run,
            stage,
            attempt,
            [
                {
                    "id": "tools",
                    "passed": False,
                    "repairable": False,
                    "detail": f"missing tool on PATH: {', '.join(missing)}",
                }
            ],
            {},
        )
    return bool(missing)


def baseline_stage(run, stage: dict, attempt: dict, out_dir: Path) -> None:
    """Counts the warnings of a full package build at the run base."""
    shell = shell_for(run, stage, attempt, out_dir)
    colcon = run.settings["build"]["colcon"]
    if missing_tool(run, stage, attempt, shell, [colcon[0]]):
        return
    found = build.warning_build(
        shell,
        colcon,
        run.worktree,
        run.run_dir / "warnings",
        PACKAGE,
        run.settings["build"]["timeout_s"],
    )
    atomic_write(shell.cwd / "warnings.json", json.dumps(found, indent=2))
    ok = found["exit"] == 0
    detail = (
        f"{len(found['warnings'])} warnings in the package files at the run "
        f"base, {len(found['outside'])} in other files"
        if ok
        else f"the full build at the run base ended with exit {found['exit']}"
    )
    shell.note(f"# check W0: {'PASS' if ok else 'FAIL'} {detail}")
    finish(
        run,
        stage,
        attempt,
        [{"id": "W0", "passed": ok, "repairable": False, "detail": detail}],
        {"warnings": found["warnings"]},
    )


def build_stage(run, stage: dict, attempt: dict, out_dir: Path) -> None:
    """Checks the test environment, builds and tests the package with a driver
    check around the tests, then runs the build exit checks."""
    if not ((run.state["stages"].get("baseline") or {}).get("result") or {}).get(
        "passed"
    ):
        raise Stop(
            "the build stage needs the warning baseline, and the baseline stage "
            "has not passed",
            "Check state.json. The baseline stage must run first.",
        )
    shell = shell_for(run, stage, attempt, out_dir)
    ctx = context(run, shell)
    if missing_tool(run, stage, attempt, shell, [ctx.colcon[0], "cmake"]):
        return
    found: list[dict] = []
    checks.run_checks(ctx, [checks.TEST_ENV_CHECK], found)
    if not found[0]["passed"]:
        finish(run, stage, attempt, found, {}, shell.cwd)
        return
    shutil.rmtree(
        run.worktree / "build" / PACKAGE / "test_results", ignore_errors=True
    )
    core = build.build_and_test(
        shell,
        ctx.colcon,
        run.worktree,
        ctx.timeout_s,
        PACKAGE,
        SUITES,
        run.step.build_checks,
        [],
        guard=("no-driver", ctx.guard),
    )
    ctx.facts["timeouts"] = core.get("timeouts", [])
    run.env_cache = None
    found += [dict(c, repairable=c["id"] != "no-driver") for c in core["checks"]]
    if any(c["id"] == "no-driver" and not c["passed"] for c in found):
        finish(run, stage, attempt, found, {}, shell.cwd)
        return
    built = found[1]["passed"]
    checks.run_checks(
        ctx, checks.BUILD_CHECKS, found, None if built else checks.SOURCE_CHECKS
    )
    finish(
        run,
        stage,
        attempt,
        found,
        {
            "cases": ctx.facts.get("cases", {}),
            "repeat": ctx.facts.get("repeat"),
            "controller_runtime": ctx.facts.get("controller_runtime"),
            "no_ros": ctx.facts.get("no_ros"),
            "warnings": (ctx.facts.get("warnings") or {}).get("warnings"),
            "new_warnings": ctx.facts.get("new_warnings"),
        },
        shell.cwd,
    )


def sanitize_stage(run, stage: dict, attempt: dict, out_dir: Path) -> None:
    """Builds the package with ThreadSanitizer and AddressSanitizer and runs
    both controller targets under each, with the test environment and a driver
    check around the runs."""
    shell = shell_for(run, stage, attempt, out_dir)
    ctx = context(run, shell)
    found: list[dict] = []
    checks.run_checks(ctx, [checks.TEST_ENV_CHECK], found)
    problem = "" if not found[0]["passed"] else ctx.guard()
    if problem:
        found.append(
            {
                "id": "no-driver",
                "passed": False,
                "repairable": False,
                "detail": f"before the sanitizer runs: {problem}",
            }
        )
    if all(c["passed"] for c in found):
        checks.run_checks(ctx, checks.SANITIZE_CHECKS, found)
        problem = ctx.guard()
        found.append(
            {
                "id": "no-driver",
                "passed": not problem,
                "repairable": False,
                "detail": (
                    f"after the sanitizer runs: {problem}"
                    if problem
                    else "no driver process before or after the sanitizer runs"
                ),
            }
        )
    finish(
        run,
        stage,
        attempt,
        found,
        {
            sanitizer: {
                key: (ctx.facts.get(sanitizer) or {}).get(key)
                for key in ("cases", "reports", "fatal", "times")
            }
            for sanitizer in ("tsan", "asan")
        },
        shell.cwd,
    )


# --- Preflight items ----------------------------------------------------------


def tidy_item(check, scratch: Path) -> None:
    """clang-tidy reports no finding at the base."""
    folder = scratch / "tidy"
    shell = Shell(check.env, folder, folder / "commands.log")
    found = statics.run_tidy(shell, check.settings["tidy"], check.worktree)
    clean = found["tool_ran"] and not found["count"] and not found["findings"]
    check.item(
        clean,
        "clang-tidy reports no finding at the base",
        (found["error"] or f"{found['count']} findings") + f"; log {folder}",
    )


def includes_item(check, scratch: Path) -> None:
    """The include audit reports no removable include at the base."""
    folder = scratch / "includes"
    env, dropped = statics.audit_environment(check.env, check.worktree)
    shell = Shell(env, folder, folder / "commands.log")
    found = statics.run_include_audit(shell, check.settings["includes"], check.worktree)
    clean = found["tool_ran"] and found["count"] == 0
    check.item(
        clean,
        "include audit reports no removable include at the base",
        (found["error"] or f"{found['count']} removable")
        + f"; left out {', '.join(dropped) or 'none'}; log {folder}",
    )


# --- Step config --------------------------------------------------------------


def review_kind(tool: str, reviewer: str, prefix: str) -> dict:
    """Returns a blind review kind. Each review writes only its own two files,
    and its finding ids carry its own prefix."""
    name = f"review-{tool}"
    return {
        "tool": tool,
        "prompt": "review.md",
        "writes": [],
        "review": True,
        "outputs": [f"{OUT}/{name}.md", f"{OUT}/{name}.json"],
        "review_file": f"{OUT}/{name}.json",
        "id_prefix": prefix,
        "values": {
            "reviewer": reviewer,
            "prefix": prefix,
            "review_md": f"{OUT}/{name}.md",
            "review_json": f"{OUT}/{name}.json",
        },
        "commit": f"docs(step7): record the {reviewer} review of step 7",
    }


KINDS = {
    "baseline": {
        "tool": "harness",
        "logs": "warnings",
        "run": baseline_stage,
        "commit": "test(step7): record the compiler warnings at the run base",
    },
    "implement": {
        "tool": "claude",
        "prompt": "implement.md",
        "writes": FILES,
        "outputs": [f"{OUT}/implement-notes.md"],
        "new_files": checks.NEW_FILES,
        "changed_files": checks.CHANGED_FILES,
        "timeout_s": IMPLEMENT_TIMEOUT_S,
        "commit": "feat(camera): add step 7 recovery and tests",
    },
    "repair": {
        "tool": "claude",
        "tool_cycle": ["claude", "codex", "gemini"],
        "prompt": "repair.md",
        "writes": FILES,
        "outputs": [f"{OUT}/repairs/{{id}}.md"],
        "numbered": True,
        "commit": "fix(camera): repair the failed {failed} check ({id})",
    },
    "review-codex": review_kind("codex", "Codex", "x"),
    "review-claude": review_kind("claude", "Claude", "c"),
    "review-gemini": review_kind("gemini", "Gemini", "g"),
    "fix": {
        "tool": "claude",
        "prompt": "fix.md",
        "writes": FILES,
        "outputs": [f"{OUT}/fixes.md"],
        "commit": "fix(camera): apply the step 7 review fixes",
    },
    "build": {
        "tool": "harness",
        "numbered": True,
        "logs": "colcon",
        "run": build_stage,
        "commit": "test(step7): record the camera package build and test ({id})",
    },
    "sanitize": {
        "tool": "harness",
        "numbered": True,
        "logs": "sanitize",
        "run": sanitize_stage,
        "commit": "test(step7): record the ThreadSanitizer and AddressSanitizer runs ({id})",
    },
    "tidy": {
        "tool": "harness",
        "numbered": True,
        "logs": "tidy",
        "run": statics.tidy_stage,
        "gate": True,
        "summary": f"{OUT}/tidy-findings.md",
        "repair_limit": "max_static_repairs",
        "repair_counter": "static",
        "commit": "test(step7): record the clang-tidy gate ({id})",
    },
    "includes": {
        "tool": "harness",
        "numbered": True,
        "logs": "includes",
        "run": statics.includes_stage,
        "gate": True,
        "summary": f"{OUT}/include-findings.md",
        "repair_limit": "max_static_repairs",
        "repair_counter": "static",
        "commit": "test(step7): record the include audit gate ({id})",
    },
    "report": {
        "tool": "harness",
        "run": report_stage,
        "commit": "docs(step7): record the step 7 report",
    },
}

PIPELINE = [
    "baseline",
    "implement",
    "build",
    "review-codex",
    "review-claude",
    "review-gemini",
    "fix",
    "build",
    "sanitize",
    "tidy",
    "includes",
    "report",
]

FAILURE_HINTS = [
    (
        "no-driver:",
        "A camera driver process ran during the tests, so a file change cannot "
        "fix it. Step 7 needs no driver. Find out who started it and stop it.",
    ),
    (
        "test-env:",
        "The harness stages need ROS_DOMAIN_ID other than 0 and "
        "ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST. Set both in test_env in "
        "settings.json.",
    ),
    (
        "cannot start",
        "A sanitizer runtime cannot start, so a file change cannot fix it. Run "
        "the preflight and read its sanitizer items. If the program fails under "
        "the prefix too, check sanitize.prefix in settings.json.",
    ),
    (
        "missing tool",
        "Source scripts/env.sh in a terminal and make sure that the tool is on "
        "PATH.",
    ),
    (
        "at the run base",
        "The package does not build at the run base commit, so the warning "
        "baseline is missing. Build it with scripts/env.sh sourced and fix the "
        "cause.",
    ),
    (
        "at its timeout",
        "ctest stopped a test target at its timeout. Read the test output in "
        "the gtest folders of the logs and the repair notes. Fix the deadlock "
        "or slow test.",
    ),
    (
        "build: colcon build",
        "The package does not compile. Read the compiler errors in commands.log "
        "and the repair notes. Fix the files by hand or raise "
        "max_build_repairs.",
    ),
    (
        "controller-runtime:",
        "test_acquisition_controller reached or exceeded 30.0 s in a plain "
        "run. Read the gtest XMLs in gtest/ and repeat/ to find slow waits. "
        "Do not shorten design-specified durations or loosen the 50 ms "
        "tolerance.",
    ),
    (
        "repeat:",
        "A controller target passed once and failed in a later run. Read the "
        "XML of each run in repeat/ and the repair notes.",
    ),
    (
        "Sanitizer reports",
        "A sanitizer still reports after the repairs. Read the test output in "
        "gtest-thread and gtest-address of the sanitize logs and the repair "
        "notes.",
    ),
    (
        "the clang-tidy run did not finish",
        "scripts/tidy.sh check failed to finish, so a file change cannot fix "
        "it. Check build/venimapping_camera/compile_commands.json and run "
        "scripts/tidy.sh check by hand.",
    ),
    (
        "the include audit run did not finish",
        "scripts/audit-includes.sh failed to finish, so a file change cannot "
        "fix it. Run scripts/audit-includes.sh in a clean shell by hand.",
    ),
    (
        "clang-tidy reported",
        "clang-tidy still reports findings after the static repairs. Read "
        "output/tidy-findings.md and the logs in output/tidy/.",
    ),
    (
        "include audit reported",
        "The include audit still reports removable includes after the static "
        "repairs. Read output/include-findings.md and output/includes/.",
    ),
]

STEP = StepConfig(
    name="Step 7",
    scope="step7",
    trailer="Step7",
    stage_env="STEP7_STAGE",
    home=HOME,
    folder=HARNESS,
    out=OUT,
    design=DESIGN,
    package=PACKAGE,
    package_label="camera package",
    references=[("Design", DESIGN)],
    settings_file=HOME / "settings.json",
    kinds=KINDS,
    pipeline=PIPELINE,
    runner_writes=[f"{OUT}/"],
    repairs={
        "build": ["repair", "build"],
        "sanitize": ["repair", "build", "sanitize"],
        "tidy": ["repair", "build", "sanitize", "tidy"],
        "includes": ["repair", "build", "sanitize", "tidy", "includes"],
    },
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
    sanitizers=["thread", "address"],
    preflight_items=[tidy_item, includes_item],
)
