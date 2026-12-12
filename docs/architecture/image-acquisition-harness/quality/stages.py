# ------------------------------------------------------------------------------
#  Filename: stages.py
#
#  Purpose:  Builds the StepConfig of a quality step from its QualityStep: the
#            baseline stage, the rounds of audit and fix, each with an
#            optional defect fix and its checks, the checks, clang-tidy, the
#            include audit, the static fixes, and an optional ThreadSanitizer
#            or combined sanitizer run, the repair rules, the skip rules, the
#            report stage, and the preflight items. Each agent stage runs on
#            the account of the rotation table.
#
#  Usage:    from quality import stages; STEP = stages.make_step(cfg)
#
#  Copyright (C) 2026 Logan Kaising.  All rights reserved.
# ------------------------------------------------------------------------------

from __future__ import annotations

import json
import re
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
# The stage kinds whose passed result counts as the last passing check.
PASSING_FAMILY = (*CHECK_FAMILY, "-tsan", "-sanitize", "-defect-verify")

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
        "FATAL: AddressSanitizer",
        (
            "The AddressSanitizer runtime cannot start, so a file change cannot fix it. Run "
            "the preflight and read its address sanitizer item. Check sanitize.prefix in "
            "settings.json."
        ),
    ),
    (
        "FATAL: LeakSanitizer",
        (
            "The LeakSanitizer runtime cannot start, so a file change cannot fix it. Run "
            "the preflight and read its address sanitizer item. Check sanitize.prefix and "
            "ASAN_OPTIONS in settings.json."
        ),
    ),
    (
        "AddressSanitizer run cannot start",
        (
            "The AddressSanitizer or LeakSanitizer runtime cannot start, so a file change "
            "cannot fix it. Run the preflight and read its address sanitizer item. Check "
            "sanitize.prefix and ASAN_OPTIONS in settings.json."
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
    (
        "the scratch configure failed",
        (
            "cmake could not configure the package in the scratch folder. Read "
            "model/configure.log in the logs. Source scripts/env.sh in a terminal and "
            "check that cmake finds each package."
        ),
    ),
    (
        "the complexity measure failed",
        (
            "clang-tidy could not measure the complexity. Read metrics/complexity.txt in "
            "the logs. A compile error there means that the code does not parse."
        ),
    ),
]


def agent(account: str) -> dict:
    """Returns the tool keys of a stage that runs on the account."""
    if account in ("codex", "gemini"):
        return {"tool": account}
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


def round_base(run, stage: dict) -> dict:
    """Returns the measures of the base of the round of the stage.

    The base of round 1 is the baseline stage. The base of a later round
    is the last passed check stage of the round before it.
    """
    number = round_of(stage) if stage["kind"] != "baseline" else 0
    found = baseline_result(run).get("metrics") or {}
    for s in run.stages():
        if s["kind"] == "baseline" or s["status"] != "done":
            continue
        if s["kind"].endswith(("-check", "-recheck")) and round_of(s) < number:
            result = s.get("result") or {}
            if result.get("passed") and result.get("metrics"):
                found = result["metrics"]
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
            "strength": baseline.get("strength"),
            "model": baseline.get("model"),
        },
        cfg=cfg,
        settings=run.settings,
        guard=build.driver_guard(run.settings) if cfg.guard_id else None,
        round_base=round_base(run, stage) if cfg.metric_groups else {},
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
            and s["kind"].endswith(PASSING_FAMILY)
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
        guard=(cfg.guard_id, ctx.guard) if cfg.guard_id else None,
    )
    # The build adds this worktree's overlay, so the next stage sources the
    # environment again.
    run.env_cache = None
    # A file change cannot fix a driver process.
    return [dict(c, repairable=c["id"] != cfg.guard_id) for c in core["checks"]]


def stopped_early(cfg: QualityStep, found: list[dict]) -> bool:
    """Tells if a check before the build or the driver check failed, so
    that no other check runs."""
    first = {c[0] for c in cfg.pre_checks} | {cfg.guard_id}
    return any(c["id"] in first and not c["passed"] for c in found)


def check_number(check: dict) -> int:
    match = re.fullmatch(r"Q(\d+)", check["id"])
    return int(match.group(1)) if match else 0


def finish_checks(
    cfg: QualityStep,
    run,
    stage: dict,
    attempt: dict,
    found: list[dict],
    extra: dict,
    logs: Path,
) -> None:
    """Sorts the checks if the step asks, writes checks.md if the step asks,
    and sets the attempt result. checks.md holds the full result of each
    check, because the repair prompt carries only the end of a long detail."""
    if cfg.sort_checks:
        found.sort(key=check_number)
    if cfg.checks_md:
        (logs / "checks.md").write_text(
            "# Checks\n\n"
            + "".join(
                f"## {c['id']}: {'PASS' if c['passed'] else 'FAIL'}\n\n{c['detail']}\n\n"
                for c in found
            )
        )
    finish(run, stage, attempt, found, extra)


def id_of(cfg: QualityStep, function, default: str) -> str:
    """Returns the id of a check function in the check list of the step."""
    return next((c[0] for c in cfg.checks if c[1] is function), default)


def write_metrics(
    cfg: QualityStep, run, out_dir: Path, stage: dict, measured: dict
) -> None:
    """Writes metrics.md with the measures of each earlier stage and of this
    stage, for the agents of the next stages."""
    rows = [
        (s["id"], s["result"]["metrics"])
        for s in run.stages()
        if s["status"] == "done" and (s.get("result") or {}).get("metrics")
    ]
    rows.append((stage["id"], measured))
    atomic_write(out_dir / cfg.out / "metrics.md", report.metrics_text(cfg, rows))


# --- Stage handlers -----------------------------------------------------------


def baseline_stage(
    cfg: QualityStep, run, stage: dict, attempt: dict, out_dir: Path
) -> None:
    """Records the base of the run: the warnings, the case list of each
    target, the frozen interface, and the other frozen snapshots and
    measures that the step uses. Each check must pass here."""
    shell = shell_for(run, stage, attempt, out_dir)
    ctx = context(cfg, run, shell, stage)
    if missing_tool(run, stage, attempt, shell, [ctx.colcon[0], ctx.clang[0]]):
        return
    found: list[dict] = []
    checks.run_checks(ctx, cfg.pre_checks, found)
    if not stopped_early(cfg, found):
        baseline_checks(cfg, run, ctx, found)
    for check in found:
        check["repairable"] = False
    extra = ctx.facts.pop("baseline", {})
    snapshot = extra.get("interface")
    if snapshot is not None:
        atomic_write(shell.cwd / "interface.json", json.dumps(snapshot, indent=2))
        atomic_write(out_dir / cfg.out / "scope.md", checks.scope_text(ctx))
    if "metrics" in extra:
        write_metrics(cfg, run, out_dir, stage, extra["metrics"])
    finish_checks(cfg, run, stage, attempt, found, extra, shell.cwd)


def baseline_checks(cfg: QualityStep, run, ctx: Context, found: list[dict]) -> None:
    """Runs the checks of the baseline stage and keeps the snapshots in
    ctx.facts["baseline"]."""
    warnings = build.warning_build(
        ctx.shell,
        ctx.colcon,
        run.worktree,
        run.run_dir / "warnings",
        cfg.package,
        ctx.timeout_s,
    )
    found.append(
        {
            "id": "W0",
            "passed": warnings["exit"] == 0,
            "detail": f"{len(warnings['warnings'])} warnings in the package files at "
            f"the run base; full build exit {warnings['exit']}",
        }
    )
    for entry in build_and_test(cfg, run, ctx.shell, ctx):
        checks.add_result(found, entry)
    if stopped_early(cfg, found):
        return
    checks.run_checks(
        ctx,
        [c for c in cfg.checks if c[0] in cfg.baseline_checks],
        found,
    )
    cases = checks.target_cases(ctx)
    snapshot = checks.interface_snapshot(ctx)
    declarations = sum(len(v) for v in snapshot["declarations"].values())
    found.append(
        {
            "id": cfg.interface_id,
            "passed": not snapshot["errors"],
            "detail": "; ".join(snapshot["errors"])
            or (
                f"{declarations} frozen declarations, {len(snapshot['cmake'])} frozen "
                f"CMake commands"
                if cfg.interface_cmake
                else f"{declarations} frozen declarations"
            ),
        }
    )
    extra = {
        "warnings": warnings["warnings"],
        "case_lists": {t: sorted(c) for t, c in cases.items()},
        "interface": snapshot,
    }
    if cfg.strength_file or cfg.strength_files:
        strength = checks.strength_snapshot(ctx)
        expected = checks.frozen_constant_names(cfg)
        errors = list(strength["errors"])
        if not errors and len(strength["constants"]) != len(expected):
            errors.append(
                f"got {len(strength['constants'])} frozen constants, not {len(expected)}"
            )
        found.append(
            {
                "id": id_of(cfg, checks.check_strength, "strength"),
                "passed": not errors,
                "detail": "; ".join(errors)
                or "frozen constants: "
                + "; ".join(f"{k} {v}" for k, v in strength["constants"].items())
                + "; EXPECT_ and ASSERT_ calls: "
                + ", ".join(f"{k} {v}" for k, v in strength["counts"].items()),
            }
        )
        extra["strength"] = strength
    if cfg.build_model:
        model = checks.configured(ctx)
        found.append(
            {
                "id": id_of(cfg, checks.check_model, "model"),
                "passed": not model["error"],
                "detail": model["error"]
                or f"the build model has {len(model['model']['targets'])} targets, "
                f"{len(model['model']['tests'])} test lines, and "
                f"{len(model['model']['installs'])} install lines",
            }
        )
        extra["model"] = model["model"]
    if cfg.metric_groups:
        measured = checks.measure(ctx)
        sizes = measured["size"]["groups"]
        found.append(
            {
                "id": id_of(cfg, checks.check_comments, "comments"),
                "passed": True,
                "detail": "comment lines and words: "
                + ", ".join(
                    f"{n} {v['comment_lines']} and {v['comment_words']}"
                    for n, v in sizes.items()
                ),
            }
        )
        if cfg.complexity_groups:
            groups = (measured["complexity"] or {}).get("groups", {})
            found.append(
                {
                    "id": id_of(cfg, checks.check_complexity, "complexity"),
                    "passed": not measured["error"],
                    "detail": measured["error"]
                    or "total cognitive complexity: "
                    + ", ".join(f"{n} {v['complexity']}" for n, v in groups.items()),
                }
            )
        extra["metrics"] = measured
    if cfg.cited_file:
        extra["citations"] = checks.citations(ctx)
    if cfg.runtime_target and "runtime" in ctx.facts:
        extra["runtime"] = ctx.facts["runtime"]
    ctx.facts["baseline"] = extra


def check_stage(
    cfg: QualityStep,
    run,
    stage: dict,
    attempt: dict,
    out_dir: Path,
    gates: bool = True,
) -> None:
    """Builds and tests, then runs the scope, interface, and design checks.
    Without gates, the checks that judge a round as a whole do not run."""
    if not baseline_result(run).get("passed"):
        raise Stop(
            "a check stage needs the baseline, and the baseline stage has not passed",
            "Check state.json. The baseline stage must run first.",
        )
    shell = shell_for(run, stage, attempt, out_dir)
    ctx = context(cfg, run, shell, stage)
    if missing_tool(run, stage, attempt, shell, [ctx.colcon[0], ctx.clang[0]]):
        return
    found: list[dict] = []
    checks.run_checks(ctx, cfg.pre_checks, found)
    if stopped_early(cfg, found):
        finish_checks(cfg, run, stage, attempt, found, {}, shell.cwd)
        return
    for entry in build_and_test(cfg, run, shell, ctx):
        checks.add_result(found, entry)
    if stopped_early(cfg, found):
        finish_checks(cfg, run, stage, attempt, found, {}, shell.cwd)
        return
    built = next(c for c in found if c["id"] == cfg.build_checks[0])["passed"]
    entries = [c for c in cfg.checks if gates or c[0] not in cfg.round_gates]
    checks.run_checks(ctx, entries, found, None if built else cfg.source_checks)
    extra = {
        "cases": ctx.facts.get("cases", {}),
        "warnings": (ctx.facts.get("warnings") or {}).get("warnings"),
        "new_warnings": ctx.facts.get("new_warnings"),
    }
    if cfg.metric_groups:
        extra["metrics"] = checks.measure(ctx)
        write_metrics(cfg, run, out_dir, stage, extra["metrics"])
    if cfg.build_model:
        extra["model_removed"] = ctx.facts.get("model_removed")
    if cfg.runtime_target and "runtime" in ctx.facts:
        extra["runtime"] = ctx.facts["runtime"]
    finish_checks(cfg, run, stage, attempt, found, extra, shell.cwd)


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


def sanitize_stage(
    cfg: QualityStep, run, stage: dict, attempt: dict, out_dir: Path
) -> None:
    """Builds the package with each configured sanitizer and runs the sanitized
    targets, with pre-checks and an optional driver guard around the runs."""
    shell = shell_for(run, stage, attempt, out_dir)
    ctx = context(cfg, run, shell, stage)
    found: list[dict] = []
    checks.run_checks(ctx, cfg.pre_checks, found)
    if not stopped_early(cfg, found) and cfg.guard_id and ctx.guard:
        problem = ctx.guard()
        if problem:
            detail = f"before the sanitizer runs: {problem}"
            ctx.shell.note(f"# check {cfg.guard_id}: FAIL {detail}")
            checks.add_result(
                found,
                {
                    "id": cfg.guard_id,
                    "passed": False,
                    "repairable": False,
                    "detail": detail,
                },
            )
    if not stopped_early(cfg, found):
        checks.run_checks(ctx, cfg.sanitize_checks, found)
        if cfg.guard_id and ctx.guard:
            problem = ctx.guard()
            detail = (
                f"after the sanitizer runs: {problem}"
                if problem
                else "no driver process before or after the sanitizer runs"
            )
            ctx.shell.note(
                f"# check {cfg.guard_id}: {'FAIL' if problem else 'PASS'} {detail}"
            )
            checks.add_result(
                found,
                {
                    "id": cfg.guard_id,
                    "passed": not problem,
                    "repairable": False,
                    "detail": detail,
                },
            )
    san_keys = (
        ("cases", "reports", "fatal", "times")
        if cfg.runtime_target
        else ("cases", "reports", "fatal")
    )
    extra = {
        name: {key: ctx.facts[name].get(key) for key in san_keys}
        for name in ("tsan", "asan")
        if name in ctx.facts
    }
    finish_checks(cfg, run, stage, attempt, found, extra, shell.cwd)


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


def skip_fix(cfg: QualityStep, run, stage: dict) -> str | None:
    """Skips a fix stage that has no finding to answer. With a defect stage,
    the defect stage answers the defect findings and the fix stage the
    others."""
    audit = run.state["stages"][f"r{round_of(stage)}-audit"]
    findings = (audit.get("result") or {}).get("findings") or []
    if not findings:
        return f"The round {round_of(stage)} audit has no findings."
    if not records.answers(cfg, stage["kind"], findings):
        which = "defect" if stage["kind"].endswith("-defect") else "non-defect"
        return f"The round {round_of(stage)} audit has no {which} findings."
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
    if number in cfg.focus:
        values["focus"] = cfg.focus[number]
    values.update(cfg.prompt_values)
    fix_values = values
    if cfg.defect:
        fix_values = {
            **values,
            "fix_part": "the findings that are not defects",
            "fix_categories": "is not `defect`",
            "fixes_md": f"{folder}/fixes.md",
            "fixes_json": f"{folder}/fixes.json",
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
            "values": fix_values,
            "check_outputs": partial(records.check_fixes, cfg),
            "skip": partial(skip_fix, cfg),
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
    if cfg.defect:
        kinds[f"{p}-defect"] = {
            **agent(fix_by),
            "prompt": "fix.md",
            "writes": cfg.files,
            "outputs": [f"{folder}/defect-fixes.md", f"{folder}/defect-fixes.json"],
            "values": {
                **values,
                "fix_part": "the defect findings",
                "fix_categories": "is `defect`",
                "fixes_md": f"{folder}/defect-fixes.md",
                "fixes_json": f"{folder}/defect-fixes.json",
            },
            "check_outputs": partial(records.check_fixes, cfg),
            "skip": partial(skip_fix, cfg),
            "commit": f"fix(camera): apply the round {number} defect fixes",
        }
        kinds[f"{p}-defect-verify"] = {
            "tool": "harness",
            "numbered": True,
            "logs": "checks",
            "run": partial(check_stage, cfg, gates=False),
            "skip": unchanged_since(
                (*CHECK_FAMILY, "-defect-verify"), passed, "passed"
            ),
            "repair_limit": "max_fix_repairs",
            "repair_counter": f"{p}-fix",
            "commit": f"{commit} checks after the defect fixes ({{id}})",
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
    if "sanitize" in cfg.round_parts:
        kinds[f"{p}-sanitize"] = {
            "tool": "harness",
            "numbered": True,
            "logs": "sanitize",
            "run": partial(sanitize_stage, cfg),
            "skip": unchanged_since(("-sanitize",), passed, "passed"),
            "repair_limit": "max_sanitize_repairs",
            "repair_counter": f"{p}-sanitize",
            "commit": f"{commit} sanitizer run ({{id}})",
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
    if cfg.defect:
        repairs[f"{p}-defect-verify"] = [f"{p}-fix-repair", f"{p}-defect-verify"]
    if "tsan" in cfg.round_parts:
        repairs[f"{p}-tsan"] = [
            f"{p}-fix-repair",
            f"{p}-check",
            f"{p}-tidy-gate",
            f"{p}-includes-gate",
            f"{p}-tsan",
        ]
    if "sanitize" in cfg.round_parts:
        repairs[f"{p}-sanitize"] = [
            f"{p}-fix-repair",
            f"{p}-check",
            f"{p}-tidy-gate",
            f"{p}-includes-gate",
            f"{p}-sanitize",
        ]
    return kinds, repairs


# --- Preflight items ----------------------------------------------------------


def tools_item(cfg: QualityStep, check, scratch: Path) -> None:
    """The static tools and the two project scripts are on hand."""
    settings = check.settings
    path = (check.env or {}).get("PATH")
    names = ["clang-tidy-20", "run-clang-tidy"]
    if "tsan" in cfg.round_parts or "sanitize" in cfg.round_parts:
        names.append("setarch")
    names.append(settings["interface"]["clang"][0])
    if (
        cfg.build_model
        or cfg.no_ros_library
        or cfg.consumer_project
        or cfg.strength_file
        or cfg.strength_files
        or cfg.complexity_groups
    ):
        names.append((settings.get("build_model") or {}).get("cmake", ["cmake"])[0])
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


def preflight_context(cfg: QualityStep, check, scratch: Path) -> Context:
    env = check.env if check.env is not None else {}
    return Context(
        worktree=check.worktree,
        base="HEAD",
        shell=Shell(env, scratch, scratch / "quality.log"),
        log_dir=scratch,
        colcon=check.settings["build"]["colcon"],
        timeout_s=900,
        run_dir=scratch,
        baseline=[],
        prefix=[],
        step23_base=check.settings.get(cfg.partial_base_setting, ""),
        clang=check.settings["interface"]["clang"],
        cfg=cfg,
        settings=check.settings,
    )


def interface_item(cfg: QualityStep, check, scratch: Path) -> None:
    """The clang AST dump of each interface header works at the base."""
    ctx = preflight_context(cfg, check, scratch)
    snapshot = checks.interface_snapshot(ctx)
    count = sum(len(v) for v in snapshot["declarations"].values())
    check.item(
        not snapshot["errors"] and count > 0,
        "interface dump works",
        "; ".join(snapshot["errors"]) or f"{count} frozen declarations",
    )


def model_item(cfg: QualityStep, check, scratch: Path) -> None:
    """The scratch configure gives the build model and the frozen test
    values at the base."""
    ctx = preflight_context(cfg, check, scratch / "model-item")
    found = checks.configured(ctx)
    detail = found["error"]
    if not detail:
        model = found["model"]
        detail = (
            f"{len(model['targets'])} targets, {len(model['tests'])} test lines, "
            f"{len(model['installs'])} install lines"
        )
    has_strength = bool(cfg.strength_file or cfg.strength_files)
    strength = (
        checks.strength_snapshot(ctx)
        if has_strength and not found["error"]
        else {}
    )
    errors = list(strength.get("errors") or [])
    expected = len(checks.frozen_constant_names(cfg))
    if strength and not errors and len(strength["constants"]) != expected:
        errors.append(
            f"got {len(strength['constants'])} frozen constants, not {expected}"
        )
    if strength and not errors:
        detail += f"; {len(strength['constants'])} frozen constants, " + ", ".join(
            f"{k} {v}" for k, v in strength["counts"].items()
        )
    check.item(
        not found["error"] and not errors,
        "build model and test strength work",
        "; ".join([detail, *errors]) + f"; logs in {scratch / 'model-item'}",
    )


def strength_item(cfg: QualityStep, check, scratch: Path) -> None:
    """The test strength snapshot works at the base when build_model is off."""
    ctx = preflight_context(cfg, check, scratch / "strength-item")
    strength = checks.strength_snapshot(ctx)
    errors = list(strength.get("errors") or [])
    expected = len(checks.frozen_constant_names(cfg))
    if not errors and len(strength["constants"]) != expected:
        errors.append(
            f"got {len(strength['constants'])} frozen constants, not {expected}"
        )
    detail = (
        "; ".join(errors)
        if errors
        else f"{len(strength['constants'])} frozen constants, "
        + ", ".join(f"{k} {v}" for k, v in strength["counts"].items())
    )
    check.item(
        not errors,
        "test strength works",
        f"{detail}; logs in {scratch / 'strength-item'}",
    )


def complexity_item(cfg: QualityStep, check, scratch: Path) -> None:
    """The complexity measure works at the base."""
    ctx = preflight_context(cfg, check, scratch / "complexity-item")
    found = checks.measure(ctx)
    groups = (found["complexity"] or {}).get("groups", {})
    check.item(
        not found["error"],
        "complexity measure works",
        found["error"]
        or ", ".join(f"{n} {v['complexity']}" for n, v in groups.items())
        + f"; log {scratch / 'complexity-item' / 'metrics'}",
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
    first = ["baseline"]
    if cfg.baseline_statics:
        # A finding at the run base stops the run, because no repair can fix
        # the run base.
        for name, tool, handler in (
            ("tidy", "clang-tidy run", statics.tidy_stage),
            ("includes", "include audit", statics.includes_stage),
        ):
            kinds[f"baseline-{name}"] = {
                "tool": "harness",
                "logs": name,
                "run": handler,
                "gate": True,
                "summary": f"{cfg.out}/baseline/{name}-findings.md",
                "commit": f"test({scope}): record the {tool} at the run base",
            }
            first.append(f"baseline-{name}")
    repairs: dict[str, list[str]] = {}
    for number in cfg.rounds:
        round_kind, round_repairs = round_kinds(cfg, number)
        kinds.update(round_kind)
        repairs.update(round_repairs)
    pipeline = [
        *first,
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
        sanitizers=(
            list(cfg.sanitizers)
            if cfg.sanitizers
            else (["thread"] if "tsan" in cfg.round_parts else [])
        ),
        preflight_items=[
            partial(tools_item, cfg),
            partial(interface_item, cfg),
            *([partial(model_item, cfg)] if cfg.build_model else []),
            *(
                [partial(strength_item, cfg)]
                if (cfg.strength_file or cfg.strength_files) and not cfg.build_model
                else []
            ),
            *([partial(complexity_item, cfg)] if cfg.complexity_groups else []),
            tidy_item,
            includes_item,
        ],
    )
