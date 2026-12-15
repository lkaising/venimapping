# ------------------------------------------------------------------------------
#  Filename: step.py
#
#  Purpose:  Declares design step 8 (hardware validation through the controller)
#            as one step for the harness core: 2 writable product files,
#            Codex implementation (5400 s), 3 mechanically isolated blind
#            reviews on a frozen snapshot, Claude consolidation, Codex post-fix
#            verification review and Claude correction, retained build/test/
#            sanitizer/static gates, independent late-change review covering
#            the full unverified diff, live hardware rig validation, and
#            hardware-safe preflight checks.
#
#  Usage:    python3 docs/architecture/image-acquisition-harness/core/run.py
#            docs/architecture/image-acquisition-step-8
#
#  Copyright (C) 2026 Logan Kaising.  All rights reserved.
# ------------------------------------------------------------------------------

from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

import checks
import report
from checks import BRINGUP_PACKAGE, CMAKE, FILES, PACKAGE, READ_FEATURES, SUITES, Context
from core import build, state as run_state, statics
from core.build import Shell
from core.common import Stop, atomic_write, excerpt
from core.runner import fill, report_stage
from core.stepconfig import StepConfig

# --- Configuration ------------------------------------------------------------

HOME = Path(__file__).resolve().parent
HARNESS = "docs/architecture/image-acquisition-step-8"
OUT = f"{HARNESS}/output"
DESIGN = "docs/architecture/image-acquisition-design.md"
IMPLEMENT_TIMEOUT_S = 5400


# --- Helpers ------------------------------------------------------------------


def shell_for(run, stage: dict, attempt: dict, out_dir: Path) -> Shell:
    log_dir = run.log_dir(stage, attempt, out_dir)
    return Shell(run.env(), log_dir, log_dir / "commands.log")


def fresh_env(run) -> dict[str, str]:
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


# --- Skip, verified-revision tracking, and late-review hooks ------------------


def record_verified_commit(run, stage: dict) -> None:
    """Marks HEAD as verified after clean verify-review, verify-fix build, or clean late-review."""
    if stage["kind"] == "verify-review":
        findings = ((stage.get("result") or {}).get("findings")) or []
        if not findings:
            run.state["last_verified_commit"] = stage.get("commit") or run.repo.head()
            run.state["unreviewed_repair_tools"] = []
            run.save()
    elif stage["kind"] == "verify-fix":
        run.state["last_verified_commit"] = stage.get("commit") or run.repo.head()
        run.state["unreviewed_repair_tools"] = []
        run.save()


def record_repair_author(run, stage: dict) -> None:
    """Tracks every repair author since last_verified_commit so late-review excludes all of them."""
    authors = list(run.state.get("unreviewed_repair_tools") or [])
    if stage["tool"] not in authors:
        authors.append(stage["tool"])
    run.state["unreviewed_repair_tools"] = authors
    run.save()


def skip_redundant_build(run, stage: dict) -> str | None:
    """Skips build-2 or build-3 only when the immediately preceding fix stage
    made no product-file change and a prior passed build already verified HEAD."""
    order = run.state["order"]
    idx = order.index(stage["id"])
    if idx == 0:
        return None
    prev = run.state["stages"][order[idx - 1]]
    if prev["kind"] not in ("fix", "verify-fix"):
        return None
    if prev["status"] == "done":
        attempts = prev.get("attempts") or []
        if attempts and (attempts[-1].get("changed") or []):
            return None
    elif prev["status"] != "skipped":
        return None

    prior_build = None
    for prior_id in reversed(order[:idx]):
        cand = run.state["stages"][prior_id]
        if (
            cand["kind"] == "build"
            and cand["status"] == "done"
            and (cand.get("result") or {}).get("passed")
            and cand.get("commit")
        ):
            prior_build = cand
            break
    if prior_build is None:
        return None
    diff = run.repo.git(
        "diff", "--name-only", prior_build["commit"], "HEAD", "--", *FILES
    ).strip()
    if diff:
        return None
    return (
        f"{prev['id']} made no product file changes and {prior_build['id']} "
        f"already verified the exact product files"
    )


def select_independent_late_reviewer(
    run, stage_params: dict, repair_tool: str
) -> str:
    """Chooses a review tool not among any unreviewed repair author since last_verified_commit."""
    excluded = set()
    if run is not None:
        excluded.update(run.state.get("unreviewed_repair_tools") or [])
    if repair_tool:
        excluded.add(repair_tool)
    for candidate in ("codex", "claude", "gemini"):
        if candidate not in excluded:
            return candidate
    if run is not None:
        raise Stop(
            f"cannot select an independent late reviewer: all tools ({sorted(excluded)}) "
            f"authored unreviewed repairs since {str(run.state.get('last_verified_commit') or '')[:11]}",
            "Inspect the late repairs manually before resuming.",
        )
    return "codex" if repair_tool != "codex" else "claude"


INCLUDE_LINE_RE = re.compile(r"^\s*#\s*include\s+[<\"][^>\"]+[>\"]\s*(?://.*)?$")
HUNK_RE = re.compile(r"^@@ -\d+(?:,\d+)? \+\d+(?:,\d+)? @@")


def is_include_only_diff(diff_text: str) -> bool:
    """Returns True only when every added/removed hunk line is blank or a #include.
    Never treats hunk body lines starting with '+++' (such as '++attempts;') as headers."""
    saw_change = False
    in_hunk = False
    for line in diff_text.splitlines():
        if line.startswith("diff --git "):
            in_hunk = False
            continue
        if HUNK_RE.match(line):
            in_hunk = True
            continue
        if not in_hunk:
            continue
        if line.startswith("\\ No newline"):
            continue
        if line.startswith(("+", "-")):
            body = line[1:].strip()
            saw_change = True
            if body and not INCLUDE_LINE_RE.match(body):
                return False
    return saw_change


def skip_late_review(run, stage: dict) -> str | None:
    """Skips late-review ONLY when:
    1. An early build repair runs before verify-review (which reviews it anyway), OR
    2. Product files at HEAD are already verified (empty diff since anchor), OR
    3. An includes repair changed strictly #include lines across the ENTIRE diff
       since last_verified_commit (zero CMake edits, zero semantic code edits)."""
    verify_stage = run.state["stages"].get("verify-review")
    if verify_stage and verify_stage.get("status") == "pending":
        return "early build repair before verify-review will be reviewed by planned reviews"

    params = stage.get("params") or {}
    failed = str(params.get("failed") or "")
    # Inject full diff anchor into stage params for the reviewer prompt.
    anchor = run.state.get("last_verified_commit") or run.state.get("base_commit")
    params["diff_base"] = anchor
    product_diff = run.repo.git(
        "diff", "--name-only", anchor, "HEAD", "--", *FILES
    ).strip()
    if not product_diff:
        return f"product files already verified at {anchor[:10]} with no unreviewed diff"
    # Ensure reviewer tool excludes all accumulated unreviewed authors at runtime too.
    excluded = set(run.state.get("unreviewed_repair_tools") or [])
    if params.get("repair_tool"):
        excluded.add(params["repair_tool"])
    if stage["tool"] in excluded:
        stage["tool"] = select_independent_late_reviewer(
            run, params, str(params.get("repair_tool") or "")
        )
        run.save()

    if not failed.startswith("includes"):
        return None
    cmake_diff = run.repo.git("diff", "-U0", anchor, "HEAD", "--", CMAKE).strip()
    if cmake_diff:
        return None
    probe_diff = run.repo.git("diff", "-U0", anchor, "HEAD", "--", checks.PROBE_CPP)
    if is_include_only_diff(probe_diff):
        run.state["last_verified_commit"] = run.repo.head()
        run.state["unreviewed_repair_tools"] = []
        run.save()
        return f"full diff since {anchor[:10]} is strictly non-semantic include-only cleanup"
    return None


def enforce_late_review_closure(run, stage: dict) -> None:
    """Charges material late-review findings against the triggering repair
    budget and inserts a bounded follow-up repair, or marks HEAD verified if clean."""
    attempt = stage["attempts"][-1]
    findings = (
        (stage.get("result") or {}).get("findings")
        or (attempt.get("result") or {}).get("findings")
        or []
    )
    material = [
        f
        for f in findings
        if str(f.get("severity") or "").lower() in ("blocking", "major")
    ]
    if not material:
        run.state["last_verified_commit"] = stage.get("commit") or run.repo.head()
        run.state["unreviewed_repair_tools"] = []
        run.save()
        return
    # Make replay idempotent if interrupted right after inserting follow-up.
    already_added = any(
        run.is_repair(s["kind"]) and (s.get("params") or {}).get("failed") == stage["id"]
        for s in run.state["stages"].values()
    )
    if already_added:
        return
    params = stage.get("params") or {}
    counter = str(params.get("repair_counter") or "static")
    limit_key = str(params.get("repair_limit_key") or "max_static_repairs")
    repair_kind = str(params.get("repair_kind") or "repair")
    limit = int(run.settings[limit_key])
    used = int(run.state["repairs"].get(counter, 0))
    summary = "; ".join(
        f"{f['id']} ({f['severity']}): {f.get('summary', '')}" for f in material[:4]
    )
    review_md = f"{OUT}/late-reviews/{stage['id']}.md"
    if used >= limit:
        stage["status"] = "failed"
        run.save()
        raise Stop(
            f"{stage['id']} reported {len(material)} material finding(s) after "
            f"{params.get('repair_id', 'repair')} and the {counter} repair "
            f"budget ({used}/{limit}) is exhausted: {excerpt(summary, 400)}",
            f"Read {review_md} and {OUT}/late-reviews/{stage['id']}.json. "
            f"Fix the defects manually, then resume.",
        )
    run.state["repairs"][counter] = used + 1
    position = run.state["order"].index(stage["id"]) + 1
    repair_params = {
        "failed": stage["id"],
        "logs": review_md,
        "detail": excerpt(summary, 500),
        "repair_counter": counter,
        "repair_limit_key": limit_key,
    }
    added_repair = run_state.add_stage(
        run.state, run.step.kinds, repair_kind, repair_params, position
    )
    repair_tool = run.state["stages"][added_repair]["tool"]
    added_build = run_state.add_stage(
        run.state, run.step.kinds, "build", {}, position + 1
    )
    late_params = {
        "failed": stage["id"],
        "repair_id": added_repair,
        "repair_tool": repair_tool,
        "repair_counter": counter,
        "repair_limit_key": limit_key,
        "repair_kind": repair_kind,
        "diff_base": run.state.get("last_verified_commit") or run.state.get("base_commit"),
    }
    added_late = run_state.add_stage(
        run.state, run.step.kinds, "late-review", late_params, position + 2
    )
    run.state["stages"][added_late]["tool"] = select_independent_late_reviewer(
        run, late_params, repair_tool
    )
    run.event(
        f"{stage['id']} found {len(material)} material defect(s); charged "
        f"{counter} budget ({used + 1}/{limit}) and added "
        f"{added_repair}, {added_build}, {added_late}"
    )
    run.save()


# --- Harness stage handlers ---------------------------------------------------


def baseline_stage(run, stage: dict, attempt: dict, out_dir: Path) -> None:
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
    b_code, _, _ = shell.run(
        [*ctx.colcon, "build", "--symlink-install", "--packages-select", BRINGUP_PACKAGE],
        ctx.timeout_s,
        cwd=run.worktree,
    )
    if b_code != 0:
        found.append(
            {
                "id": "bringup-build",
                "passed": False,
                "repairable": False,
                "detail": f"colcon build --packages-select {BRINGUP_PACKAGE} exit {b_code}",
            }
        )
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
    built = next((c["passed"] for c in found if c["id"] == "build"), False)
    checks.run_checks(
        ctx, checks.BUILD_CHECKS, found, None if built else checks.SOURCE_CHECKS
    )
    finish(
        run,
        stage,
        attempt,
        found,
        {
            "bringup_tests": ctx.facts.get("bringup_tests"),
            "cases": ctx.facts.get("cases", {}),
            "repeat": ctx.facts.get("repeat"),
            "controller_runtime": ctx.facts.get("controller_runtime"),
            "no_ros": ctx.facts.get("no_ros"),
            "warnings": (ctx.facts.get("warnings") or {}).get("warnings"),
            "new_warnings": ctx.facts.get("new_warnings"),
            "overlay_and_probe": ctx.facts.get("overlay_and_probe"),
        },
        shell.cwd,
    )


def sanitize_stage(run, stage: dict, attempt: dict, out_dir: Path) -> None:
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


def partition_include_findings(
    findings: list[dict], scope_files: set[str]
) -> tuple[list[dict], list[dict]]:
    """Splits verified include-audit removals into in-scope vs unmodified out-of-scope."""
    in_scope = []
    out_of_scope = []
    for item in findings:
        rel = str(item.get("file") or "").lstrip("./")
        if rel in scope_files:
            in_scope.append(item)
        else:
            out_of_scope.append(item)
    return in_scope, out_of_scope


def includes_stage(run, stage: dict, attempt: dict, out_dir: Path) -> None:
    """Runs the full scripts/audit-includes.sh verification and enforces zero
    removable includes on Step 8 writable and modified files while recording
    any pre-existing unmodified out-of-scope base findings transparently."""
    log_dir = run.log_dir(stage, attempt, out_dir)
    env, dropped = statics.audit_environment(run.env(), run.worktree)
    shell = Shell(env, log_dir, log_dir / "commands.log")
    shell.note(
        "# The include audit refuses a variable that points into the checkout. "
        f"Left out: {', '.join(dropped) or 'none'}"
    )
    found = statics.run_include_audit(shell, run.settings["includes"], run.worktree)
    base = run.state["base_commit"]
    changed = {
        line.strip().lstrip("./")
        for line in run.repo.git("diff", "--name-only", base, "HEAD").splitlines()
        if line.strip()
    }
    scope_files = {p.lstrip("./") for p in FILES} | changed
    in_scope, out_of_scope = partition_include_findings(found["findings"], scope_files)
    kind = run.step.kinds[stage["kind"]]
    gate = bool(kind.get("gate"))
    if not found["tool_ran"]:
        passed, repairable = False, False
        detail = f"the include audit run did not finish: {found['error']}"
    elif in_scope:
        passed, repairable = not gate, True
        detail = (
            f"include audit reported {len(in_scope)} in-scope findings: "
            + "; ".join(
                f"{f['file']}:{f['line']} {f.get('directive')}"
                for f in in_scope[:8]
            )
        )
    else:
        passed, repairable = True, True
        if out_of_scope:
            detail = (
                "include audit reported 0 in-scope findings "
                f"({len(out_of_scope)} pre-existing unmodified out-of-scope base "
                f"finding{'s' if len(out_of_scope) != 1 else ''}: "
                + "; ".join(
                    f"{f['file']}:{f['line']} {f.get('directive')}"
                    for f in out_of_scope[:8]
                )
                + ")"
            )
        else:
            detail = "include audit reported no findings"
    attempt["result"] = {
        "passed": passed,
        "repairable": repairable,
        "gate": gate,
        "tool": "include audit",
        "count": len(in_scope),
        "total_count": found["count"],
        "findings": in_scope,
        "out_of_scope_findings": out_of_scope,
        "dropped": dropped,
        "detail": detail,
        "log_dir": attempt["log_dir"],
        "checks": [
            {
                "id": "include audit",
                "passed": passed,
                "detail": detail,
                "repairable": repairable,
            }
        ],
    }
    if kind.get("summary"):
        rel = fill(kind["summary"], run.stage_values(stage))
        text = [
            f"# include audit findings of stage {stage['id']}",
            "",
            (
                "The runner writes this file from the tool report. The tool report is "
                f"in `{attempt['log_dir']}/report.txt`."
            ),
            "",
            f"- Result: {detail}",
            "",
        ]
        if in_scope:
            text += ["## In-scope findings", ""] + statics.include_lines(in_scope)
        else:
            text.append("No in-scope findings.")
        if out_of_scope:
            text += [
                "",
                "## Pre-existing unmodified out-of-scope base findings",
                "",
            ] + statics.include_lines(out_of_scope)
        atomic_write(out_dir / rel, "\n".join(text) + "\n")
    run.event(
        f"{stage['id']} {'passed' if passed else 'failed'}: {excerpt(detail, 300)}"
    )


# --- Preflight items ----------------------------------------------------------


def bringup_overlay_item(check, scratch: Path) -> None:
    folder = scratch / "bringup"
    shell = Shell(check.env, folder, folder / "commands.log")
    colcon = check.settings["build"]["colcon"]
    code, _, _ = shell.run(
        [
            *colcon,
            "test",
            "--packages-select",
            BRINGUP_PACKAGE,
            "--return-code-on-test-failure",
        ],
        check.settings["build"]["timeout_s"],
        cwd=check.worktree,
    )
    prefix = subprocess.run(
        ["ros2", "pkg", "prefix", BRINGUP_PACKAGE],
        env=check.env,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    found = prefix.stdout.strip()
    expected = check.worktree / "install" / BRINGUP_PACKAGE
    xml_path = expected / "share" / BRINGUP_PACKAGE / "config" / "camera_settings.xml"
    prof_path = (
        expected / "share" / BRINGUP_PACKAGE / "config" / "acquisition_profile.yaml"
    )
    ok = (
        code == 0
        and prefix.returncode == 0
        and Path(found) == expected
        and xml_path.is_file()
        and prof_path.is_file()
    )
    check.item(
        ok,
        "venimapping_bringup overlay and config tests",
        f"test exit {code}, prefix={found}, xml={xml_path.is_file()}, "
        f"profile={prof_path.is_file()}",
    )


def driver_fork_item(check, scratch: Path) -> None:
    """Verifies installed driver resolves inside approved driver fork and clean tag."""
    want_tag = (check.settings.get("camera") or {}).get("driver_tag", "")
    driver_src = Path(check.settings["driver_source"]).resolve()
    pkg = subprocess.run(
        ["ros2", "pkg", "prefix", "vimbax_camera"],
        env=check.env,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    pkg_prefix = pkg.stdout.strip()
    top = subprocess.run(
        ["git", "-C", str(driver_src), "rev-parse", "--show-toplevel"],
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    status = subprocess.run(
        ["git", "-C", str(driver_src), "status", "--porcelain=v1"],
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    tags = subprocess.run(
        ["git", "-C", str(driver_src), "tag", "--points-at", "HEAD"],
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    tag_list = [t.strip() for t in tags.stdout.splitlines() if t.strip()]
    tag_ok = (not want_tag) or (want_tag in tag_list)
    # In real runs, verify ros2 pkg prefix resolves inside the approved fork's install dir.
    prefix_ok = pkg.returncode == 0 and bool(pkg_prefix)
    if prefix_ok and not check.settings.get("dryrun"):
        # driver_source is <fork_root>/src/vimbax_ros2_driver; install is <fork_root>/install
        expected_install = driver_src.parents[1] / "install"
        try:
            prefix_ok = Path(pkg_prefix).resolve().is_relative_to(expected_install.resolve())
        except (OSError, ValueError):
            prefix_ok = False
    ok = (
        prefix_ok
        and top.returncode == 0
        and status.returncode == 0
        and not status.stdout.strip()
        and tag_ok
    )
    check.item(
        ok,
        "driver fork is clean at expected tag",
        f"pkg={pkg_prefix or 'missing'}, prefix_ok={prefix_ok}, tags={tag_list}, "
        f"dirty={bool(status.stdout.strip())}",
    )


def host_network_item(check, scratch: Path) -> None:
    """Requires Cyclone DDS (design section 10) and records both socket buffer sysctls."""
    rmw = check.env.get("RMW_IMPLEMENTATION", "default")
    rmw_ok = rmw == checks.REQUIRED_RMW or bool(check.settings.get("dryrun"))
    sb = checks.sysctl_binary(check.env)
    vals: dict[str, str] = {}
    notes: list[str] = []
    sysctl_ok = sb is not None
    for key in ("net.core.rmem_max", "net.core.rmem_default"):
        if not sb:
            vals[key] = "sysctl-missing"
            continue
        res = subprocess.run(
            [sb, "-n", key],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
        vals[key] = res.stdout.strip() if res.returncode == 0 else "unavailable"
        try:
            if int(vals[key]) < 8388608:
                notes.append(f"{key}={vals[key]}<8388608")
        except ValueError:
            notes.append(f"{key}={vals[key]}")
    note_str = f" (below 8 MiB, recorded without tuning: {', '.join(notes)})" if notes else ""
    check.item(
        rmw_ok and sysctl_ok,
        "host Cyclone DDS and socket buffer baseline",
        f"RMW={rmw} (want {checks.REQUIRED_RMW}), sysctl={sb or 'missing'}, "
        f"rmem_max={vals['net.core.rmem_max']}, "
        f"rmem_default={vals['net.core.rmem_default']}{note_str}",
    )


def tidy_item(check, scratch: Path) -> None:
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
    folder = scratch / "includes"
    env, dropped = statics.audit_environment(check.env, check.worktree)
    shell = Shell(env, folder, folder / "commands.log")
    found = statics.run_include_audit(shell, check.settings["includes"], check.worktree)
    scope_files = {p.lstrip("./") for p in FILES}
    in_scope, out_of_scope = partition_include_findings(found["findings"], scope_files)
    clean = found["tool_ran"] and not in_scope
    if not found["tool_ran"]:
        summary = found["error"]
    elif in_scope:
        summary = f"{len(in_scope)} in-scope removable"
    elif out_of_scope:
        listed = "; ".join(
            f"{f['file']}:{f['line']} {f.get('directive')}" for f in out_of_scope[:4]
        )
        summary = (
            f"0 in-scope removable; {len(out_of_scope)} pre-existing out-of-scope "
            f"base finding{'s' if len(out_of_scope) != 1 else ''} ({listed})"
        )
    else:
        summary = "0 removable"
    check.item(
        clean,
        "include audit runs cleanly with no in-scope removable include at the base",
        f"{summary}; left out {', '.join(dropped) or 'none'}; log {folder}",
    )


# --- Step config --------------------------------------------------------------


def blind_review_kind(tool: str, reviewer: str, prefix: str) -> dict:
    name = f"review-{tool}"
    return {
        "tool": tool,
        "prompt": f"{name}.md",
        "writes": [],
        "review": True,
        "blind_review": True,
        "review_group": "initial",
        "fix_stage": "fix",
        "outputs": [f"{OUT}/{name}.md", f"{OUT}/{name}.json"],
        "review_file": f"{OUT}/{name}.json",
        "id_prefix": prefix,
        "check_outputs": checks.check_review_outputs,
        "values": {
            **checks.prompt_limits(),
            "reviewer": reviewer,
            "prefix": prefix,
            "review_md": f"{OUT}/{name}.md",
            "review_json": f"{OUT}/{name}.json",
        },
        "commit": f"docs(step8): record the {reviewer} blind review of step 8",
    }


KINDS = {
    "baseline": {
        "tool": "harness",
        "logs": "warnings",
        "run": baseline_stage,
        "commit": "test(step8): record the compiler warnings at the run base",
    },
    "implement": {
        "tool": "codex",
        "prompt": "implement.md",
        "writes": FILES,
        "outputs": [f"{OUT}/implement-notes.md"],
        "new_files": checks.NEW_FILES,
        "changed_files": checks.CHANGED_FILES,
        "timeout_s": IMPLEMENT_TIMEOUT_S,
        "check_scope": checks.check_scope_step8,
        "check_outputs": checks.check_implement_notes,
        "values": checks.prompt_limits(),
        "commit": "feat(camera): add step 8 camera feed probe",
    },
    "build": {
        "tool": "harness",
        "numbered": True,
        "logs": "colcon",
        "run": build_stage,
        "skip": skip_redundant_build,
        "commit": "test(step8): record the package build and tests ({id})",
    },
    "review-codex": blind_review_kind("codex", "Codex", "x"),
    "review-claude": blind_review_kind("claude", "Claude", "c"),
    "review-gemini": blind_review_kind("gemini", "Gemini", "g"),
    "fix": {
        "tool": "claude",
        "prompt": "fix.md",
        "writes": FILES,
        "outputs": [f"{OUT}/fixes.md"],
        "fix_for_group": "initial",
        "fix_file": f"{OUT}/fixes.md",
        "check_scope": checks.check_scope_step8,
        "check_outputs": checks.check_fix_outputs_for_group("initial", f"{OUT}/fixes.md"),
        "values": checks.prompt_limits(),
        "commit": "fix(camera): apply the step 8 initial review fixes",
    },
    "verify-review": {
        "tool": "codex",
        "prompt": "verify-review.md",
        "writes": [],
        "review": True,
        "review_group": "verify",
        "fix_stage": "verify-fix",
        "outputs": [f"{OUT}/verify-review.md", f"{OUT}/verify-review.json"],
        "review_file": f"{OUT}/verify-review.json",
        "id_prefix": "v",
        "check_outputs": checks.check_review_outputs,
        "after_done": record_verified_commit,
        "values": {
            **checks.prompt_limits(),
            "reviewer": "Codex",
            "prefix": "v",
            "review_md": f"{OUT}/verify-review.md",
            "review_json": f"{OUT}/verify-review.json",
        },
        "commit": "docs(step8): record the Codex post-fix verification review",
    },
    "verify-fix": {
        "tool": "claude",
        "prompt": "verify-fix.md",
        "writes": FILES,
        "outputs": [f"{OUT}/verify-fixes.md"],
        "fix_for_group": "verify",
        "fix_file": f"{OUT}/verify-fixes.md",
        "check_scope": checks.check_scope_step8,
        "check_outputs": checks.check_fix_outputs_for_group(
            "verify", f"{OUT}/verify-fixes.md"
        ),
        "after_done": record_verified_commit,
        "values": checks.prompt_limits(),
        "commit": "fix(camera): apply the step 8 verification review fixes",
    },
    "sanitize": {
        "tool": "harness",
        "numbered": True,
        "logs": "sanitize",
        "run": sanitize_stage,
        "commit": "test(step8): record the ThreadSanitizer and AddressSanitizer runs ({id})",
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
        "commit": "test(step8): record the clang-tidy gate ({id})",
    },
    "includes": {
        "tool": "harness",
        "numbered": True,
        "logs": "includes",
        "run": includes_stage,
        "gate": True,
        "summary": f"{OUT}/include-findings.md",
        "repair_limit": "max_static_repairs",
        "repair_counter": "static",
        "commit": "test(step8): record the include audit gate ({id})",
    },
    "rig": {
        "tool": "harness",
        "numbered": True,
        "logs": "rig",
        "camera": True,
        "overlay": True,
        "overlay_packages": [BRINGUP_PACKAGE, PACKAGE],
        "capture_extra_baseline": True,
        "repair_limit": "max_hardware_repairs",
        "repair_counter": "hardware",
        "run": checks.rig_stage_run,
        "commit": "test(step8): record the hardware rig validation ({id})",
    },
    "repair": {
        "tool": "claude",
        "tool_cycle": ["claude", "codex", "gemini"],
        "prompt": "repair.md",
        "writes": FILES,
        "outputs": [f"{OUT}/repairs/{{id}}.md"],
        "numbered": True,
        "repair": True,
        "check_scope": checks.check_scope_step8,
        "check_outputs": checks.check_repair_notes,
        "after_done": record_repair_author,
        "values": checks.prompt_limits(),
        "commit": "fix(camera): repair the failed {failed} check ({id})",
    },
    "hw-repair": {
        "tool": "claude",
        "tool_cycle": ["claude", "codex", "gemini"],
        "prompt": "hw-repair.md",
        "writes": FILES,
        "outputs": [f"{OUT}/repairs/{{id}}.md"],
        "numbered": True,
        "repair": True,
        "check_scope": checks.check_scope_step8,
        "check_outputs": checks.check_repair_notes,
        "after_done": record_repair_author,
        "values": checks.prompt_limits(),
        "commit": "fix(camera): repair the failed hardware check {failed} ({id})",
    },
    "late-review": {
        "tool": "codex",
        "numbered": True,
        "prompt": "late-review.md",
        "writes": [],
        "review": True,
        "review_group": "late",
        "fix_stage": None,
        "gets_repair_context": True,
        "tool_selector": select_independent_late_reviewer,
        "skip": skip_late_review,
        "check_outputs": checks.check_review_outputs,
        "after_done": enforce_late_review_closure,
        "outputs": [f"{OUT}/late-reviews/{{id}}.md", f"{OUT}/late-reviews/{{id}}.json"],
        "review_file": f"{OUT}/late-reviews/{{id}}.json",
        "id_prefix": "r",
        "values": {
            **checks.prompt_limits(),
            "prefix": "r",
        },
        "commit": "docs(step8): record the independent late-change review ({id})",
    },
    "report": {
        "tool": "harness",
        "run": report_stage,
        "commit": "docs(step8): record the step 8 report",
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
    "verify-review",
    "verify-fix",
    "build",
    "sanitize",
    "tidy",
    "includes",
    "rig",
    "report",
]

FAILURE_HINTS = [
    (
        "no-driver:",
        "A camera driver process ran during a non-camera build or test stage. "
        "Find out who started it and stop it before resuming.",
    ),
    (
        "test-env:",
        "Harness stages require ROS_DOMAIN_ID other than 0 and "
        "ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST.",
    ),
    (
        "xml-extra-features",
        "One of the five XML-controlled extra features differs between the "
        "camera baseline and camera_settings.xml. Inspect the camera before loading XML.",
    ),
    (
        "A11:",
        "Bring-up part A step 11 failed its readback rule. Inspect part_a_step11 "
        "in rig results.json.",
    ),
    (
        "cannot start",
        "A sanitizer runtime could not start under the configured prefix.",
    ),
    (
        "cmake-step8:",
        "src/venimapping_camera/CMakeLists.txt changed outside the temporary "
        "camera_feed_probe target and install block.",
    ),
    (
        "controller-runtime:",
        "test_acquisition_controller reached or exceeded 30.0 s in a plain run.",
    ),
    (
        "probe-",
        "A hardware probe mode failed validation. Inspect the raw JSON and probe "
        "log inside the rig attempt folder.",
    ),
]

STEP = StepConfig(
    name="Step 8",
    scope="step8",
    trailer="Step8",
    stage_env="STEP8_STAGE",
    home=HOME,
    folder=HARNESS,
    out=OUT,
    design=DESIGN,
    package=PACKAGE,
    package_label="camera package",
    references=[("Design", DESIGN), ("Step 8 plan", f"{HARNESS}/plan.md")],
    settings_file=HOME / "settings.json",
    kinds=KINDS,
    pipeline=PIPELINE,
    runner_writes=[f"{OUT}/"],
    repairs={
        "build": ["repair", "build", "late-review"],
        "sanitize": ["repair", "build", "late-review", "sanitize"],
        "tidy": ["repair", "build", "late-review", "sanitize", "tidy"],
        "includes": ["repair", "build", "late-review", "sanitize", "tidy", "includes"],
        "rig": ["hw-repair", "build", "late-review", "sanitize", "tidy", "includes", "rig"],
    },
    build_checks=("build", "test"),
    test_names=SUITES,
    prebuilds=[],
    exit_checks=checks.EXIT_CHECKS,
    failure_hints=FAILURE_HINTS,
    read_features=READ_FEATURES,
    report=lambda state, settings: report.render(state, settings, OUT),
    test_modules=["yaml", "launch", "launch_ros"],
    test_versions=[],
    test_packages=["ament_cmake_gtest", "vimbax_camera"],
    sanitizers=["thread", "address"],
    preflight_items=[
        bringup_overlay_item,
        driver_fork_item,
        host_network_item,
        tidy_item,
        includes_item,
    ],
)
