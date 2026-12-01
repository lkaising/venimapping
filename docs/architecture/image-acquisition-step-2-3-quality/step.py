# ------------------------------------------------------------------------------
#  Filename: step.py
#
#  Purpose:  Declares the quality pass over the code of design steps 2 and 3
#            for the harness core: three rounds of audit and fix, each with
#            its checks, clang-tidy, the include audit, the static fixes, and
#            ThreadSanitizer. Each agent stage runs on the account of the
#            rotation table. No stage uses the camera.
#
#  Usage:    python3 docs/architecture/image-acquisition-harness/core/run.py
#            docs/architecture/image-acquisition-step-2-3-quality
#
#  Copyright (C) 2026 Logan Kaising.  All rights reserved.
# ------------------------------------------------------------------------------

from __future__ import annotations

import json
import shutil
from pathlib import Path

import checks
import records
import report
from checks import FILES, PACKAGE, SUITES, Context
from core import build, statics
from core.build import Shell
from core.common import Stop, atomic_write, excerpt
from core.stepconfig import StepConfig

# --- Configuration ------------------------------------------------------------

HOME = Path(__file__).resolve().parent
HARNESS = "docs/architecture/image-acquisition-step-2-3-quality"
OUT = f"{HARNESS}/output"
DESIGN = "docs/architecture/image-acquisition-design.md"
SCOPE = "step2-3-quality"
ROUNDS = (1, 2, 3)

# The account of the audit, the fix, and the static fixes of each round.
# personal and work are the Claude accounts in settings.json.
ROTATION = {
    1: ("personal", "codex", "work"),
    2: ("codex", "work", "personal"),
    3: ("work", "personal", "codex"),
}

# Logan edited these files by hand. They show the standard of the project.
REFERENCE_CODE = [
    "src/venimapping_camera/include/venimapping_camera/vimbax_camera_gateway.hpp",
    "src/venimapping_camera/src/vimbax_camera_gateway.cpp",
    "src/venimapping_camera/src/gateway_support/gateway_errors.hpp",
    "src/venimapping_camera/src/gateway_support/gateway_errors.cpp",
    "src/venimapping_camera/src/gateway_support/vimbax_response_conversion.hpp",
    "src/venimapping_camera/src/gateway_support/vimbax_response_conversion.cpp",
    "src/venimapping_camera/src/gateway_support/vimbax_service_calls.hpp",
    "src/venimapping_camera/src/gateway_support/vimbax_service_calls.cpp",
]


def agent(account: str) -> dict:
    """Returns the tool keys of a stage that runs on the account."""
    if account == "codex":
        return {"tool": "codex"}
    return {"tool": "claude", "account": account}


# --- Stage helpers ------------------------------------------------------------


def round_of(stage: dict) -> int:
    return int(stage["kind"].split("-")[0][1:])


def shell_for(run, stage: dict, attempt: dict, out_dir: Path) -> Shell:
    log_dir = run.log_dir(stage, attempt, out_dir)
    return Shell(run.env(), log_dir, log_dir / "commands.log")


def baseline_result(run) -> dict:
    return (run.state["stages"].get("baseline") or {}).get("result") or {}


def round_warnings(run, stage: dict) -> list[dict]:
    """Returns the warnings of the base of the round of the stage.

    The base of round 1 is the baseline stage. The base of a later round
    is the last passed check stage of the round before it.
    """
    number = round_of(stage) if stage["kind"] != "baseline" else 0
    found = baseline_result(run).get("warnings") or []
    for s in run.stages():
        if s["kind"] == "baseline" or s["status"] != "done":
            continue
        if s["kind"].endswith(("-check", "-recheck")) and round_of(s) < number:
            result = s.get("result") or {}
            if result.get("passed") and result.get("warnings") is not None:
                found = result["warnings"]
    return found


def context(run, shell: Shell, stage: dict) -> Context:
    baseline = baseline_result(run)
    ctx = Context(
        worktree=run.worktree,
        base=run.state["base_commit"],
        shell=shell,
        log_dir=shell.cwd,
        colcon=run.settings["build"]["colcon"],
        timeout_s=run.settings["build"]["timeout_s"],
        run_dir=run.run_dir,
        baseline=round_warnings(run, stage) if stage["kind"] != "baseline" else [],
        prefix=run.settings["sanitize"]["prefix"],
        step23_base=run.settings["step23_base"],
        clang=run.settings["interface"]["clang"],
        frozen={
            "cases": baseline.get("case_lists"),
            "interface": baseline.get("interface"),
        },
    )
    ctx.facts["out_folder"] = OUT
    return ctx


def finish(run, stage: dict, attempt: dict, found: list[dict], extra: dict) -> None:
    """Sets the attempt result from the check list."""
    failed = [c for c in found if not c["passed"]]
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
    mark_last_passing(run, stage, result)
    run.event(
        f"{stage['id']} {'passed' if result['passed'] else 'failed'}: "
        f"{excerpt(result['detail'], 300)}"
    )


def mark_last_passing(run, stage: dict, result: dict) -> None:
    """Adds the last passing commit and the start commit of the round to a
    failed result. The detail ends with them, so the stop reason keeps them
    when the repairs run out."""
    if result.get("passed") is not False or stage["kind"] == "baseline":
        return
    last = None
    for s in run.stages():
        if s["id"] == stage["id"]:
            break
        if (
            s["status"] == "done"
            and s.get("commit")
            and s["kind"].endswith(CHECK_FAMILY + ("-tsan",))
            and (s.get("result") or {}).get("passed")
        ):
            last = s
    audit = run.state["stages"].get(f"r{round_of(stage)}-audit") or {}
    start = (audit.get("attempts") or [{}])[-1].get("start_commit")
    result["last_passing_commit"] = last["commit"] if last else None
    result["round_start_commit"] = start
    if last:
        result["detail"] += (
            f"; last passing check: {last['id']} at {last['commit'][:11]}"
        )
    if start:
        result["detail"] += f"; round {round_of(stage)} started at {start[:11]}"


def tidy_stage(run, stage: dict, attempt: dict, out_dir: Path) -> None:
    """The core clang-tidy handler, with the last passing commit on a failure."""
    statics.tidy_stage(run, stage, attempt, out_dir)
    mark_last_passing(run, stage, attempt["result"])


def includes_stage(run, stage: dict, attempt: dict, out_dir: Path) -> None:
    """The core include audit handler, with the last passing commit on a failure."""
    statics.includes_stage(run, stage, attempt, out_dir)
    mark_last_passing(run, stage, attempt["result"])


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


def build_and_test(run, shell: Shell, ctx: Context) -> list[dict]:
    """Runs the core build and test checks S2.1 and T1 in the worktree."""
    # A test target that the CMake file no longer adds keeps its old XML.
    shutil.rmtree(run.worktree / "build" / PACKAGE / "test_results", ignore_errors=True)
    core = build.build_and_test(
        shell,
        ctx.colcon,
        run.worktree,
        ctx.timeout_s,
        PACKAGE,
        SUITES,
        run.step.build_checks,
        [],
    )
    # The build adds this worktree's overlay, so the next stage sources the
    # environment again.
    run.env_cache = None
    return [dict(c, repairable=True) for c in core["checks"]]


# --- Stage handlers -----------------------------------------------------------


def baseline_stage(run, stage: dict, attempt: dict, out_dir: Path) -> None:
    """Records the base of the run: the warnings, the case list of each
    target, and the frozen interface. Each check must pass here."""
    shell = shell_for(run, stage, attempt, out_dir)
    ctx = context(run, shell, stage)
    if missing_tool(run, stage, attempt, shell, [ctx.colcon[0], ctx.clang[0]]):
        return
    warnings = build.warning_build(
        shell,
        ctx.colcon,
        run.worktree,
        run.run_dir / "warnings",
        PACKAGE,
        ctx.timeout_s,
    )
    found = [
        {
            "id": "W0",
            "passed": warnings["exit"] == 0,
            "detail": f"{len(warnings['warnings'])} warnings in the package files at "
            f"the run base; full build exit {warnings['exit']}",
        }
    ]
    found += build_and_test(run, shell, ctx)
    checks.run_checks(
        ctx,
        [c for c in checks.CHECKS if c[0] in ("S2.2", "S3.2", "S2.3", "S3.1", "S3.3")],
        found,
    )
    cases = checks.target_cases(ctx)
    snapshot = checks.interface_snapshot(ctx)
    found.append(
        {
            "id": "Q5",
            "passed": not snapshot["errors"],
            "detail": "; ".join(snapshot["errors"])
            or f"{sum(len(v) for v in snapshot['declarations'].values())} frozen "
            f"declarations, {len(snapshot['cmake'])} frozen CMake commands",
        }
    )
    for check in found:
        check["repairable"] = False
    atomic_write(shell.cwd / "interface.json", json.dumps(snapshot, indent=2))
    atomic_write(out_dir / OUT / "scope.md", checks.scope_text(ctx))
    finish(
        run,
        stage,
        attempt,
        found,
        {
            "warnings": warnings["warnings"],
            "case_lists": {t: sorted(c) for t, c in cases.items()},
            "interface": snapshot,
        },
    )


def check_stage(run, stage: dict, attempt: dict, out_dir: Path) -> None:
    """Builds and tests, then runs the scope, interface, and design checks."""
    if not baseline_result(run).get("passed"):
        raise Stop(
            "a check stage needs the baseline, and the baseline stage has not passed",
            "Check state.json. The baseline stage must run first.",
        )
    shell = shell_for(run, stage, attempt, out_dir)
    ctx = context(run, shell, stage)
    if missing_tool(run, stage, attempt, shell, [ctx.colcon[0], ctx.clang[0]]):
        return
    found = build_and_test(run, shell, ctx)
    built = found[0]["passed"]
    checks.run_checks(
        ctx, checks.CHECKS, found, None if built else checks.SOURCE_CHECKS
    )
    finish(
        run,
        stage,
        attempt,
        found,
        {
            "cases": ctx.facts.get("cases", {}),
            "warnings": (ctx.facts.get("warnings") or {}).get("warnings"),
            "new_warnings": ctx.facts.get("new_warnings"),
        },
    )


def tsan_stage(run, stage: dict, attempt: dict, out_dir: Path) -> None:
    """Builds the package with ThreadSanitizer and runs test_frame_fanout."""
    shell = shell_for(run, stage, attempt, out_dir)
    ctx = context(run, shell, stage)
    found: list[dict] = []
    checks.run_checks(ctx, checks.SANITIZE_CHECKS, found)
    tsan = ctx.facts.get("tsan") or {}
    finish(
        run,
        stage,
        attempt,
        found,
        {
            "cases": tsan.get("cases", {}),
            "reports": tsan.get("reports", {}),
            "fatal": tsan.get("fatal", []),
        },
    )


def report_stage(run, stage: dict, attempt: dict, out_dir: Path) -> None:
    """Writes report.md from the state, the agent records, and git."""
    text = report.render(run, OUT, ROTATION)
    atomic_write(out_dir / OUT / "report.md", text)
    attempt["result"] = {"passed": True}


# --- Skip rules ---------------------------------------------------------------


def source_changed(run, commit: str | None) -> bool:
    if not commit:
        return True
    return bool(
        run.repo.git("diff", "--name-only", commit, "HEAD", "--", "src").strip()
    )


def unchanged_since(family: tuple[str, ...], clean, how: str) -> object:
    """Returns a skip rule: skip when the source did not change since the
    last done stage of the family whose result clean accepts. how says what
    that stage showed."""

    def rule(run, stage: dict) -> str | None:
        last = None
        for s in run.stages():
            if s["id"] == stage["id"]:
                break
            if (
                s["status"] == "done"
                and s["kind"].endswith(family)
                and clean(s["result"] or {})
            ):
                last = s
        if last is None or source_changed(run, last["commit"]):
            return None
        return f"No source file changed since {last['id']} {how}."

    return rule


def passed(result: dict) -> bool:
    return bool(result.get("passed"))


def no_findings(result: dict) -> bool:
    return bool(result.get("passed")) and not result.get("count")


def skip_fix(run, stage: dict) -> str | None:
    audit = run.state["stages"][f"r{round_of(stage)}-audit"]
    if not (audit.get("result") or {}).get("findings"):
        return f"The round {round_of(stage)} audit has no findings."
    return None


def skip_static(run, stage: dict) -> str | None:
    number = round_of(stage)
    counts = []
    for kind in (f"r{number}-tidy", f"r{number}-includes"):
        done = [
            s
            for s in run.stages()
            if s["kind"] == kind and s["status"] in ("done", "skipped")
        ]
        counts.append((done[-1]["result"] or {}).get("count") or 0 if done else 0)
    if not any(counts):
        return (
            "Neither clang-tidy nor the include audit reported a finding, so there is "
            "nothing to fix."
        )
    return None


# --- Step config --------------------------------------------------------------

CHECK_FAMILY = ("baseline", "-check", "-recheck")


def round_kinds(number: int) -> tuple[dict, dict]:
    """Returns the stage kinds and the repair rules of one round."""
    audit_by, fix_by, static_by = ROTATION[number]
    p = f"r{number}"
    folder = f"{OUT}/{p}"
    values = {
        "round": str(number),
        "R": folder,
        "earlier": ", ".join(f"`{OUT}/r{n}/`" for n in range(1, number)) or "none",
        "audit_account": audit_by,
        "fix_account": fix_by,
        "static_account": static_by,
    }
    commit = f"test({SCOPE}): record the round {number}"
    kinds = {
        f"{p}-audit": {
            **agent(audit_by),
            "prompt": "audit.md",
            "writes": [],
            "outputs": [f"{folder}/findings.md", f"{folder}/findings.json"],
            "values": values,
            "check_outputs": records.check_findings,
            "commit": f"docs({SCOPE}): record the round {number} quality audit",
        },
        f"{p}-fix": {
            **agent(fix_by),
            "prompt": "fix.md",
            "writes": FILES,
            "outputs": [f"{folder}/fixes.md", f"{folder}/fixes.json"],
            "values": values,
            "check_outputs": records.check_fixes,
            "skip": skip_fix,
            "commit": f"refactor(camera): apply the round {number} quality fixes",
        },
        f"{p}-check": {
            "tool": "harness",
            "numbered": True,
            "logs": "checks",
            "run": check_stage,
            "skip": unchanged_since(CHECK_FAMILY, passed, "passed"),
            "repair_limit": "max_fix_repairs",
            "repair_counter": f"{p}-fix",
            "commit": f"{commit} checks ({{id}})",
        },
        f"{p}-tidy": {
            "tool": "harness",
            "numbered": True,
            "logs": "tidy",
            "run": tidy_stage,
            "summary": f"{folder}/tidy-findings.md",
            "skip": unchanged_since(
                ("-tidy", "-tidy-gate"), no_findings, "reported no finding"
            ),
            "commit": f"{commit} clang-tidy run ({{id}})",
        },
        f"{p}-includes": {
            "tool": "harness",
            "numbered": True,
            "logs": "includes",
            "run": includes_stage,
            "summary": f"{folder}/include-findings.md",
            "skip": unchanged_since(
                ("-includes", "-includes-gate"), no_findings, "reported no finding"
            ),
            "commit": f"{commit} include audit ({{id}})",
        },
        f"{p}-static": {
            **agent(static_by),
            "prompt": "static.md",
            "writes": FILES,
            "outputs": [f"{folder}/static-fixes.md"],
            "values": values,
            "skip": skip_static,
            "commit": f"refactor(camera): apply the round {number} clang-tidy and include "
            f"fixes",
        },
        f"{p}-recheck": {
            "tool": "harness",
            "numbered": True,
            "logs": "checks",
            "run": check_stage,
            "skip": unchanged_since(CHECK_FAMILY, passed, "passed"),
            "repair_limit": "max_static_repairs",
            "repair_counter": f"{p}-static",
            "commit": f"{commit} checks after the static fixes ({{id}})",
        },
        f"{p}-tidy-gate": {
            "tool": "harness",
            "numbered": True,
            "logs": "tidy",
            "run": tidy_stage,
            "gate": True,
            "summary": f"{folder}/tidy-findings.md",
            "skip": unchanged_since(
                ("-tidy", "-tidy-gate"), no_findings, "reported no finding"
            ),
            "repair_limit": "max_static_repairs",
            "repair_counter": f"{p}-static",
            "commit": f"{commit} clang-tidy gate ({{id}})",
        },
        f"{p}-includes-gate": {
            "tool": "harness",
            "numbered": True,
            "logs": "includes",
            "run": includes_stage,
            "gate": True,
            "summary": f"{folder}/include-findings.md",
            "skip": unchanged_since(
                ("-includes", "-includes-gate"), no_findings, "reported no finding"
            ),
            "repair_limit": "max_static_repairs",
            "repair_counter": f"{p}-static",
            "commit": f"{commit} include audit gate ({{id}})",
        },
        f"{p}-tsan": {
            "tool": "harness",
            "numbered": True,
            "logs": "sanitize",
            "run": tsan_stage,
            "skip": unchanged_since(("-tsan",), passed, "passed"),
            "repair_limit": "max_sanitize_repairs",
            "repair_counter": f"{p}-tsan",
            "commit": f"{commit} ThreadSanitizer run ({{id}})",
        },
        f"{p}-fix-repair": {
            **agent(fix_by),
            "repair": True,
            "prompt": "repair.md",
            "writes": FILES,
            "outputs": [f"{folder}/repairs/{{id}}.md"],
            "numbered": True,
            "values": {**values, "repair_account": fix_by},
            "commit": "fix(camera): repair the failed {failed} check ({id})",
        },
        f"{p}-static-repair": {
            **agent(static_by),
            "repair": True,
            "prompt": "repair.md",
            "writes": FILES,
            "outputs": [f"{folder}/repairs/{{id}}.md"],
            "numbered": True,
            "values": {**values, "repair_account": static_by},
            "commit": "fix(camera): repair the failed {failed} check ({id})",
        },
    }
    repairs = {
        f"{p}-check": [f"{p}-fix-repair", f"{p}-check"],
        f"{p}-recheck": [f"{p}-static-repair", f"{p}-recheck"],
        f"{p}-tidy-gate": [f"{p}-static-repair", f"{p}-recheck", f"{p}-tidy-gate"],
        f"{p}-includes-gate": [
            f"{p}-static-repair",
            f"{p}-recheck",
            f"{p}-tidy-gate",
            f"{p}-includes-gate",
        ],
        f"{p}-tsan": [
            f"{p}-fix-repair",
            f"{p}-check",
            f"{p}-tidy-gate",
            f"{p}-includes-gate",
            f"{p}-tsan",
        ],
    }
    return kinds, repairs


ROUND_PIPELINE = [
    "audit",
    "fix",
    "check",
    "tidy",
    "includes",
    "static",
    "recheck",
    "tidy-gate",
    "includes-gate",
    "tsan",
]

# Log folders are under the output folder. The project .gitignore ignores
# each folder named build, install, or log, so no log folder uses those names.
KINDS: dict[str, dict] = {
    "baseline": {
        "tool": "harness",
        "logs": "baseline",
        "run": baseline_stage,
        "commit": f"test({SCOPE}): record the checks and the interface at the run base",
    },
    "report": {
        "tool": "harness",
        "run": report_stage,
        "commit": f"docs({SCOPE}): record the step 2-3 quality report",
    },
}
REPAIRS: dict[str, list[str]] = {}
for _number in ROUNDS:
    _kinds, _repairs = round_kinds(_number)
    KINDS.update(_kinds)
    REPAIRS.update(_repairs)
PIPELINE = [
    "baseline",
    *[f"r{n}-{part}" for n in ROUNDS for part in ROUND_PIPELINE],
    "report",
]

FAILURE_HINTS = [
    (
        "FATAL: ThreadSanitizer",
        (
            "The ThreadSanitizer runtime cannot start, so a file change cannot fix it. Run "
            "the preflight and read its thread sanitizer item. Check sanitize.prefix in "
            "settings.json."
        ),
    ),
    (
        "missing tool",
        "Source scripts/env.sh in a terminal and make sure that the tool is on PATH.",
    ),
    (
        "clang-tidy run did not finish",
        (
            "scripts/tidy.sh did not print its summary. Read commands.log. A missing "
            "compile_commands.json means that the build folder of the worktree is gone. Run "
            "the preflight, which builds it."
        ),
    ),
    (
        "include audit run did not finish",
        (
            "scripts/audit-includes.sh did not write a VERIFIED report. Read report.txt and "
            "commands.log. If the report says that a variable points into the checkout, read "
            "the Left out line in commands.log. Make sure that no other include audit, dry "
            "run, or colcon build runs at the same time."
        ),
    ),
    (
        "the interface dump failed",
        (
            "clang could not parse an interface header. Read the interface folder in the "
            "logs."
        ),
    ),
    (
        "last passing check:",
        (
            "The stop reason names the last passing check and the commit where the round "
            "started. Read the repair notes of the round, and compare the code with "
            "git diff <commit> HEAD -- src. Then decide: fix the files by hand, allow more "
            "repair rounds in settings.json, or drop the round."
        ),
    ),
]

# --- Preflight items ----------------------------------------------------------


def tools_item(check, scratch: Path) -> None:
    """The static tools and the two project scripts are on hand."""
    settings = check.settings
    path = (check.env or {}).get("PATH")
    names = [
        "clang-tidy-20",
        "run-clang-tidy",
        "setarch",
        settings["interface"]["clang"][0],
    ]
    missing = [n for n in names if not shutil.which(n, path=path)]
    for key in ("tidy", "includes"):
        script = settings[key]["command"][0]
        target = Path(script) if Path(script).is_absolute() else check.worktree / script
        if not target.is_file():
            missing.append(script)
    check.item(
        not missing,
        "static tools exist",
        f"missing {missing}" if missing else ", ".join(names),
    )
    code, _ = check.git("cat-file", "-e", f"{settings['step23_base']}^{{commit}}")
    check.item(
        code == 0,
        "step 2-3 run base exists",
        f"{settings['step23_base']} {'found' if code == 0 else 'is missing'}",
    )


def interface_item(check, scratch: Path) -> None:
    """The clang AST dump of each interface header works at the base."""
    ctx = Context(
        worktree=check.worktree,
        base="HEAD",
        shell=None,
        log_dir=scratch,
        colcon=check.settings["build"]["colcon"],
        timeout_s=60,
        run_dir=scratch,
        baseline=[],
        prefix=[],
        step23_base=check.settings["step23_base"],
        clang=check.settings["interface"]["clang"],
    )
    snapshot = checks.interface_snapshot(ctx)
    count = sum(len(v) for v in snapshot["declarations"].values())
    check.item(
        not snapshot["errors"] and count > 0,
        "interface dump works",
        "; ".join(snapshot["errors"]) or f"{count} frozen declarations",
    )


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
    """The include audit reports no removable include at the base. It runs
    after the build item, because it must not run with a build."""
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


PREFLIGHT_ITEMS = [tools_item, interface_item, tidy_item, includes_item]

STEP = StepConfig(
    name="Step 2-3 quality",
    scope=SCOPE,
    trailer="Step2-3-Quality",
    stage_env="STEP2_3_QUALITY_STAGE",
    home=HOME,
    folder=HARNESS,
    out=OUT,
    design=DESIGN,
    package=PACKAGE,
    package_label="camera package",
    references=[
        ("Design", DESIGN),
        ("Harness plan", f"{HARNESS}/plan.md"),
        *[("Reference code", rel) for rel in REFERENCE_CODE],
    ],
    settings_file=HOME / "settings.json",
    kinds=KINDS,
    pipeline=PIPELINE,
    runner_writes=[f"{OUT}/"],
    repairs=REPAIRS,
    build_checks=("S2.1", "T1"),
    test_names=SUITES,
    prebuilds=[],
    exit_checks=checks.EXIT_CHECKS,
    failure_hints=FAILURE_HINTS,
    read_features={},
    # report_stage writes the report. It reads git and the agent records, so
    # it does not use this function.
    report=lambda state, settings: "",
    test_modules=[],
    test_versions=[],
    test_packages=["ament_cmake_gtest"],
    sanitizers=["thread"],
    preflight_items=PREFLIGHT_ITEMS,
)
