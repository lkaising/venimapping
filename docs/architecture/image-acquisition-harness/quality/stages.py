# ------------------------------------------------------------------------------
#  Filename: stages.py
#
#  Purpose:  Builds the StepConfig of a quality step from its QualityStep: the
#            baseline stage, the rounds of audit and fix, each with its
#            checks, clang-tidy, the include audit, the static fixes, and an
#            optional ThreadSanitizer run, the repair rules, the skip rules,
#            the report stage, and the preflight items. Each agent stage runs
#            on the account of the rotation table.
#
#  Usage:    from quality import stages; STEP = stages.make_step(cfg)
#
#  Copyright (C) 2026 Logan Kaising.  All rights reserved.
# ------------------------------------------------------------------------------

from __future__ import annotations

import json
import shutil
from functools import partial
from pathlib import Path

from core import build, statics
from core.build import Shell
from core.common import Stop, atomic_write, excerpt
from core.stepconfig import StepConfig

from quality import checks, records, report
from quality.checks import Context
from quality.config import QualityStep

# --- Configuration ------------------------------------------------------------

# The stage kinds whose passed result holds the checks of a round.
CHECK_FAMILY = ("baseline", "-check", "-recheck")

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


def context(cfg: QualityStep, run, shell: Shell, stage: dict) -> Context:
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
        prefix=(run.settings.get("sanitize") or {}).get("prefix", []),
        step23_base=run.settings.get(cfg.partial_base_setting, ""),
        clang=run.settings["interface"]["clang"],
        frozen={
            "cases": baseline.get("case_lists"),
            "interface": baseline.get("interface"),
        },
        cfg=cfg,
    )
    ctx.facts["out_folder"] = cfg.out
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


def build_and_test(cfg: QualityStep, run, shell: Shell, ctx: Context) -> list[dict]:
    """Runs the core build and test checks in the worktree."""
    # A test target that the CMake file no longer adds keeps its old XML.
    shutil.rmtree(
        run.worktree / "build" / cfg.package / "test_results", ignore_errors=True
    )
    core = build.build_and_test(
        shell,
        ctx.colcon,
        run.worktree,
        ctx.timeout_s,
        cfg.package,
        cfg.suites,
        run.step.build_checks,
        [],
    )
    # The build adds this worktree's overlay, so the next stage sources the
    # environment again.
    run.env_cache = None
    return [dict(c, repairable=True) for c in core["checks"]]


# --- Stage handlers -----------------------------------------------------------


def baseline_stage(
    cfg: QualityStep, run, stage: dict, attempt: dict, out_dir: Path
) -> None:
    """Records the base of the run: the warnings, the case list of each
    target, and the frozen interface. Each check must pass here."""
    shell = shell_for(run, stage, attempt, out_dir)
    ctx = context(cfg, run, shell, stage)
    if missing_tool(run, stage, attempt, shell, [ctx.colcon[0], ctx.clang[0]]):
        return
    warnings = build.warning_build(
        shell,
        ctx.colcon,
        run.worktree,
        run.run_dir / "warnings",
        cfg.package,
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
    found += build_and_test(cfg, run, shell, ctx)
    checks.run_checks(
        ctx,
        [c for c in cfg.checks if c[0] in cfg.baseline_checks],
        found,
    )
    cases = checks.target_cases(ctx)
    snapshot = checks.interface_snapshot(ctx)
    found.append(
        {
            "id": cfg.interface_id,
            "passed": not snapshot["errors"],
            "detail": "; ".join(snapshot["errors"])
            or f"{sum(len(v) for v in snapshot['declarations'].values())} frozen "
            f"declarations, {len(snapshot['cmake'])} frozen CMake commands",
        }
    )
    for check in found:
        check["repairable"] = False
    atomic_write(shell.cwd / "interface.json", json.dumps(snapshot, indent=2))
    atomic_write(out_dir / cfg.out / "scope.md", checks.scope_text(ctx))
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


def check_stage(
    cfg: QualityStep, run, stage: dict, attempt: dict, out_dir: Path
) -> None:
    """Builds and tests, then runs the scope, interface, and design checks."""
    if not baseline_result(run).get("passed"):
        raise Stop(
            "a check stage needs the baseline, and the baseline stage has not passed",
            "Check state.json. The baseline stage must run first.",
        )
    shell = shell_for(run, stage, attempt, out_dir)
    ctx = context(cfg, run, shell, stage)
    if missing_tool(run, stage, attempt, shell, [ctx.colcon[0], ctx.clang[0]]):
        return
    found = build_and_test(cfg, run, shell, ctx)
    built = found[0]["passed"]
    checks.run_checks(ctx, cfg.checks, found, None if built else cfg.source_checks)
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


def tsan_stage(
    cfg: QualityStep, run, stage: dict, attempt: dict, out_dir: Path
) -> None:
    """Builds the package with ThreadSanitizer and runs the sanitized targets."""
    shell = shell_for(run, stage, attempt, out_dir)
    ctx = context(cfg, run, shell, stage)
    found: list[dict] = []
    checks.run_checks(ctx, cfg.sanitize_checks, found)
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


def report_stage(
    cfg: QualityStep, run, stage: dict, attempt: dict, out_dir: Path
) -> None:
    """Writes report.md from the state, the agent records, and git."""
    text = report.render(run, cfg)
    atomic_write(out_dir / cfg.out / "report.md", text)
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


def round_kinds(cfg: QualityStep, number: int) -> tuple[dict, dict]:
    """Returns the stage kinds and the repair rules of one round."""
    audit_by, fix_by, static_by = cfg.rotation[number]
    p = f"r{number}"
    out = cfg.out
    folder = f"{out}/{p}"
    values = {
        "round": str(number),
        "R": folder,
        "earlier": ", ".join(f"`{out}/r{n}/`" for n in range(1, number)) or "none",
        "audit_account": audit_by,
        "fix_account": fix_by,
        "static_account": static_by,
    }
    scope = cfg.scope
    commit = f"test({scope}): record the round {number}"
    kinds = {
        f"{p}-audit": {
            **agent(audit_by),
            "prompt": "audit.md",
            "writes": [],
            "outputs": [f"{folder}/findings.md", f"{folder}/findings.json"],
            "values": values,
            "check_outputs": partial(records.check_findings, cfg),
            "commit": f"docs({scope}): record the round {number} quality audit",
        },
        f"{p}-fix": {
            **agent(fix_by),
            "prompt": "fix.md",
            "writes": cfg.files,
            "outputs": [f"{folder}/fixes.md", f"{folder}/fixes.json"],
            "values": values,
            "check_outputs": partial(records.check_fixes, cfg),
            "skip": skip_fix,
            "commit": f"refactor(camera): apply the round {number} quality fixes",
        },
        f"{p}-check": {
            "tool": "harness",
            "numbered": True,
            "logs": "checks",
            "run": partial(check_stage, cfg),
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
            "writes": cfg.files,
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
            "run": partial(check_stage, cfg),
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
    }
    if "tsan" in cfg.round_parts:
        kinds[f"{p}-tsan"] = {
            "tool": "harness",
            "numbered": True,
            "logs": "sanitize",
            "run": partial(tsan_stage, cfg),
            "skip": unchanged_since(("-tsan",), passed, "passed"),
            "repair_limit": "max_sanitize_repairs",
            "repair_counter": f"{p}-tsan",
            "commit": f"{commit} ThreadSanitizer run ({{id}})",
        }
    kinds[f"{p}-fix-repair"] = {
        **agent(fix_by),
        "repair": True,
        "prompt": "repair.md",
        "writes": cfg.files,
        "outputs": [f"{folder}/repairs/{{id}}.md"],
        "numbered": True,
        "values": {**values, "repair_account": fix_by},
        "commit": "fix(camera): repair the failed {failed} check ({id})",
    }
    kinds[f"{p}-static-repair"] = {
        **agent(static_by),
        "repair": True,
        "prompt": "repair.md",
        "writes": cfg.files,
        "outputs": [f"{folder}/repairs/{{id}}.md"],
        "numbered": True,
        "values": {**values, "repair_account": static_by},
        "commit": "fix(camera): repair the failed {failed} check ({id})",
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
    }
    if "tsan" in cfg.round_parts:
        repairs[f"{p}-tsan"] = [
            f"{p}-fix-repair",
            f"{p}-check",
            f"{p}-tidy-gate",
            f"{p}-includes-gate",
            f"{p}-tsan",
        ]
    return kinds, repairs


# --- Preflight items ----------------------------------------------------------


def tools_item(cfg: QualityStep, check, scratch: Path) -> None:
    """The static tools and the two project scripts are on hand."""
    settings = check.settings
    path = (check.env or {}).get("PATH")
    names = ["clang-tidy-20", "run-clang-tidy"]
    if "tsan" in cfg.round_parts:
        names.append("setarch")
    names.append(settings["interface"]["clang"][0])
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
    if cfg.partial_base_setting:
        base = settings[cfg.partial_base_setting]
        code, _ = check.git("cat-file", "-e", f"{base}^{{commit}}")
        check.item(
            code == 0,
            f"{cfg.partial_base_label[:1].lower()}{cfg.partial_base_label[1:]} exists",
            f"{base} {'found' if code == 0 else 'is missing'}",
        )


def interface_item(cfg: QualityStep, check, scratch: Path) -> None:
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
        step23_base=check.settings.get(cfg.partial_base_setting, ""),
        clang=check.settings["interface"]["clang"],
        cfg=cfg,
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


# --- Step ---------------------------------------------------------------------


def make_step(cfg: QualityStep) -> StepConfig:
    """Returns the StepConfig of the quality step."""
    scope = cfg.scope
    # Log folders are under the output folder. The project .gitignore ignores
    # each folder named build, install, or log, so no log folder uses those names.
    kinds: dict[str, dict] = {
        "baseline": {
            "tool": "harness",
            "logs": "baseline",
            "run": partial(baseline_stage, cfg),
            "commit": f"test({scope}): record the checks and the interface at the run "
            f"base",
        },
        "report": {
            "tool": "harness",
            "run": partial(report_stage, cfg),
            "commit": f"docs({scope}): record the {cfg.words()} report",
        },
    }
    repairs: dict[str, list[str]] = {}
    for number in cfg.rounds:
        round_kind, round_repairs = round_kinds(cfg, number)
        kinds.update(round_kind)
        repairs.update(round_repairs)
    pipeline = [
        "baseline",
        *[f"r{n}-{part}" for n in cfg.rounds for part in cfg.round_parts],
        "report",
    ]
    return StepConfig(
        name=cfg.name,
        scope=scope,
        trailer=cfg.trailer,
        stage_env=cfg.stage_env,
        home=cfg.home,
        folder=cfg.folder,
        out=cfg.out,
        design=cfg.design,
        package=cfg.package,
        package_label="camera package",
        references=[
            ("Design", cfg.design),
            ("Harness plan", f"{cfg.folder}/plan.md"),
            *[("Reference code", rel) for rel in cfg.reference_code],
        ],
        settings_file=cfg.home / "settings.json",
        kinds=kinds,
        pipeline=pipeline,
        runner_writes=[f"{cfg.out}/"],
        repairs=repairs,
        build_checks=cfg.build_checks,
        test_names=cfg.suites,
        prebuilds=[],
        exit_checks=cfg.checks + cfg.sanitize_checks,
        failure_hints=cfg.failure_hints + FAILURE_HINTS,
        read_features={},
        # report_stage writes the report. It reads git and the agent records, so
        # it does not use this function.
        report=lambda state, settings: "",
        test_modules=[],
        test_versions=[],
        test_packages=["ament_cmake_gtest"],
        sanitizers=["thread"] if "tsan" in cfg.round_parts else [],
        preflight_items=[
            partial(tools_item, cfg),
            partial(interface_item, cfg),
            tidy_item,
            includes_item,
        ],
    )
