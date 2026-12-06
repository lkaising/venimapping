# ------------------------------------------------------------------------------
#  Filename: report.py
#
#  Purpose:  Writes the report of a quality pass from the runner state and
#            git: for each round, the accounts, the findings by category, the
#            applied and rejected counts with the reasons, the clang-tidy and
#            include audit results, the checks, the repairs, ThreadSanitizer,
#            and the files changed. It ends with the total diff stat from the
#            run base and the final state of each check.
#
#  Usage:    from quality import report; report.render(run, cfg)
#
#  Copyright (C) 2026 Logan Kaising.  All rights reserved.
# ------------------------------------------------------------------------------

from __future__ import annotations

from collections import Counter

from core.common import now, stamp

from quality.config import QualityStep

# --- Helpers ------------------------------------------------------------------


def cell(text) -> str:
    return str(text).replace("|", "\\|").replace("\n", " ")[:400]


def verdict(result: dict | None, status: str = "") -> str:
    if status == "skipped":
        return "skipped"
    if not result:
        return "not run"
    return "PASS" if result.get("passed") else "FAIL"


def of_kind(stages: list[dict], kind: str) -> list[dict]:
    return [s for s in stages if s["kind"] == kind]


def last_of(stages: list[dict], kinds: tuple[str, ...]) -> dict | None:
    found = [
        s for s in stages if s["kind"] in kinds and s["status"] in ("done", "skipped")
    ]
    return found[-1] if found else None


def last_ran(stages: list[dict], kinds: tuple[str, ...]) -> dict | None:
    """Returns the last stage of the kinds that ran, not one that the
    runner skipped."""
    found = [s for s in stages if s["kind"] in kinds and s["status"] == "done"]
    return found[-1] if found else None


def account_of(stage: dict | None) -> str:
    if not stage or not stage["attempts"]:
        return "-"
    last = stage["attempts"][-1]
    return last.get("account") or stage["tool"]


def diff_stat(run, start: str | None, end: str | None) -> list[str]:
    if not start or not end:
        return ["No commit range."]
    text = run.repo.git("diff", "--stat", start, end, "--", "src").rstrip()
    return ["```text", text, "```"] if text else ["No source file changed."]


# --- Sections -----------------------------------------------------------------


def stage_line(stage: dict | None, label: str) -> str:
    if stage is None:
        return f"- {label}: not run."
    result = stage.get("result") or {}
    if stage["status"] == "skipped":
        return f"- {label}: {stage['id']} skipped. {result.get('detail', '')}"
    detail = result.get("detail", "")
    if len(result.get("checks", [])) == 1:
        detail = result["checks"][0]["detail"]
    detail = detail[:1].upper() + detail[1:]
    return f"- {label}: {stage['id']} {verdict(result)}. {cell(detail)}"


def tsan_times(stages: list[dict], prefix: str) -> list[str]:
    """Gives the time of each ThreadSanitizer attempt, to decide later if it
    runs after each round or once."""
    times = [
        f"{s['id']} attempt {a['n']}: {a['ended'] - a['started']:.0f} s"
        for s in stages
        if s["kind"] == f"{prefix}-tsan"
        for a in s["attempts"]
        if a.get("ended") and a.get("started")
    ]
    return [f"- Time: {', '.join(times)}."] if times else []


def findings_lines(audit: dict) -> list[str]:
    result = audit.get("result") or {}
    findings = result.get("findings") or []
    by_category = Counter(f["category"] for f in findings)
    lines = [f"The audit on {account_of(audit)} gave {len(findings)} findings.", ""]
    if by_category:
        lines += ["| Category | Findings |", "|---|---|"]
        lines += [
            f"| {name} | {count} |" for name, count in sorted(by_category.items())
        ]
        lines.append("")
    earlier = result.get("earlier_fixes") or []
    if earlier:
        kept = sum(1 for e in earlier if e.get("verdict") == "kept")
        lines += [
            (
                f"The audit checked {len(earlier)} fixes of earlier rounds. It found "
                f"{kept} that kept the behavior and {len(earlier) - kept} that changed "
                f"it."
            ),
            "",
        ]
    return lines


def fixes_lines(fix: dict, audit: dict) -> list[str]:
    if fix["status"] == "skipped":
        return [
            f"The fix stage was skipped. {(fix.get('result') or {}).get('detail', '')}",
            "",
        ]
    result = fix.get("result") or {}
    fixes = result.get("fixes") or []
    by_id = {f["id"]: f for f in (audit.get("result") or {}).get("findings", [])}
    lines = [
        (
            f"The fix stage on {account_of(fix)} applied {result.get('applied', 0)} "
            f"findings and rejected {result.get('rejected', 0)}."
        ),
        "",
    ]
    rejected = [f for f in fixes if f.get("status") == "rejected"]
    if rejected:
        lines += [
            "| Finding | File | Category | Reason for the rejection |",
            "|---|---|---|---|",
        ]
        for entry in rejected:
            finding = by_id.get(entry["id"], {})
            lines.append(
                f"| {entry['id']} | {cell(finding.get('file', '-'))} | "
                f"{finding.get('category', '-')} | {cell(entry.get('reason', ''))} |"
            )
        lines.append("")
    return lines


def checks_lines(stage: dict | None) -> list[str]:
    if stage is None:
        return ["No check stage ran.", ""]
    result = stage.get("result") or {}
    if stage["status"] == "skipped":
        return [f"{stage['id']} was skipped. {result.get('detail', '')}", ""]
    lines = [
        (
            f"The last check stage is {stage['id']}, logs in "
            f"`{result.get('log_dir', '-')}`."
        ),
        "",
        "| Check | Result | Detail |",
        "|---|---|---|",
    ]
    lines += [
        f"| {c['id']} | {verdict(c)} | {cell(c['detail'])} |"
        for c in result.get("checks", [])
    ]
    return lines + [""]


def repairs_lines(stages: list[dict], prefix: str) -> list[str]:
    repairs = [
        s
        for s in stages
        if s["kind"] in (f"{prefix}-fix-repair", f"{prefix}-static-repair")
    ]
    if not repairs:
        return ["No check failed, so no repair ran.", ""]
    lines = [
        "| Stage | Account | Failed check | Result that started it |",
        "|---|---|---|---|",
    ]
    for stage in repairs:
        params = stage["params"]
        lines.append(
            f"| {stage['id']} | {account_of(stage)} | {params.get('failed')} | "
            f"{cell(params.get('detail', ''))} |"
        )
    return lines + [""]


def round_section(run, stages: list[dict], number: int, cfg: QualityStep) -> list[str]:
    prefix = f"r{number}"
    inside = [s for s in stages if s["kind"].startswith(prefix + "-")]
    audit = run.state["stages"].get(f"{prefix}-audit") or {}
    fix = run.state["stages"].get(f"{prefix}-fix") or {"status": "not run"}
    static = run.state["stages"].get(f"{prefix}-static")
    planned = cfg.rotation[number]
    lines = [
        f"## Round {number}",
        "",
        (
            f"Planned accounts: audit {planned[0]}, fix {planned[1]}, static fixes "
            f"{planned[2]}. Used: audit {account_of(audit)}, fix {account_of(fix)}, "
            f"static fixes {account_of(static) if static and static['status'] == 'done' else '-'}."
        ),
        "",
        "### Findings",
        "",
    ]
    lines += (
        findings_lines(audit) if audit.get("result") else ["The audit did not run.", ""]
    )
    lines += ["### Fixes", ""]
    lines += (
        fixes_lines(fix, audit)
        if fix["status"] in ("done", "skipped")
        else ["The fix stage did not run.", ""]
    )
    lines += ["### Static tools", ""]
    lines.append(
        stage_line(last_of(inside, (f"{prefix}-tidy",)), "clang-tidy after the fixes")
    )
    lines.append(
        stage_line(
            last_of(inside, (f"{prefix}-includes",)), "Include audit after the fixes"
        )
    )
    if static and static["status"] == "skipped":
        lines.append(
            f"- Static fixes: skipped. {(static.get('result') or {}).get('detail', '')}"
        )
    elif static and static["status"] == "done":
        lines.append(
            f"- Static fixes: {static['id']} on {account_of(static)}, changed "
            f"{len(static['attempts'][-1].get('changed', []))} files."
        )
    else:
        lines.append("- Static fixes: not run.")
    lines.append(
        stage_line(last_of(inside, (f"{prefix}-tidy-gate",)), "clang-tidy gate")
    )
    lines.append(
        stage_line(last_of(inside, (f"{prefix}-includes-gate",)), "Include audit gate")
    )
    lines += ["", "### Checks", ""]
    ran = [
        s
        for s in inside
        if s["kind"] in (f"{prefix}-check", f"{prefix}-recheck")
        and s["status"] == "done"
    ]
    lines += checks_lines(ran[-1] if ran else None)
    lines += ["### Repairs", ""]
    lines += repairs_lines(inside, prefix)
    if "tsan" in cfg.round_parts:
        lines += [
            "### ThreadSanitizer",
            "",
            stage_line(
                last_of(inside, (f"{prefix}-tsan",)), ", ".join(cfg.sanitize_targets)
            ),
        ]
        lines += tsan_times(inside, prefix) + [""]
    start = (audit.get("attempts") or [{}])[-1].get("start_commit")
    done = [s for s in inside if s["status"] == "done" and s.get("commit")]
    lines += ["### Files changed", ""]
    lines += diff_stat(run, start, done[-1]["commit"] if done else None)
    return lines + [""]


def final_lines(run, stages: list[dict], cfg: QualityStep) -> list[str]:
    lines = [
        "## Final state",
        "",
        (
            f"Total diff stat of `src/` from the run base "
            f"`{run.state['base_commit'][:11]}`:"
        ),
        "",
    ]
    lines += diff_stat(run, run.state["base_commit"], run.repo.head())
    lines += ["", "The final state of each check:", ""]
    last_check = None
    for s in stages:
        if s["kind"].endswith(("-check", "-recheck")) and s["status"] == "done":
            last_check = s
    lines += checks_lines(last_check)
    # The last runs that happened, not the gates that the runner skipped
    # because no source changed after them.
    tidy = last_ran(
        stages, tuple(k for k in run.step.kinds if k.endswith(("-tidy", "-tidy-gate")))
    )
    includes = last_ran(
        stages,
        tuple(k for k in run.step.kinds if k.endswith(("-includes", "-includes-gate"))),
    )
    lines += [
        stage_line(tidy, "clang-tidy"),
        stage_line(includes, "Include audit"),
    ]
    if "tsan" in cfg.round_parts:
        tsan = last_of(stages, tuple(k for k in run.step.kinds if k.endswith("-tsan")))
        lines.append(stage_line(tsan, "ThreadSanitizer"))
    return lines + [""]


# --- Report -------------------------------------------------------------------


def render(run, cfg: QualityStep) -> str:
    stages = run.stages()
    baseline = (run.state["stages"].get("baseline") or {}).get("result") or {}
    lines = [
        f"# {cfg.name} report",
        "",
        (
            "The runner writes this file from the stage results and the agent records. "
            "Each check has a fixed pass rule in "
            f"`{cfg.folder}/` and "
            "`docs/architecture/image-acquisition-harness/`. The findings and the fix "
            f"records of each round are in `{cfg.out}/r<n>/`."
        ),
        "",
        f"- Written: {stamp(now())}",
        f"- Run base commit: `{run.state['base_commit'][:11]}`",
    ]
    if cfg.partial_base_setting:
        lines.append(
            f"- {cfg.partial_base_label}: `{run.settings[cfg.partial_base_setting]}`"
        )
    lines += [
        f"- Baseline: {verdict(baseline)}, logs in `{baseline.get('log_dir', '-')}`",
        "",
    ]
    for number in cfg.rotation:
        lines += round_section(run, stages, number, cfg)
    lines += final_lines(run, stages, cfg)
    used = ", ".join(f"{k} {v}" for k, v in run.state["repairs"].items() if v)
    lines += [f"Repair rounds used: {used or 'none'}.", ""]
    return "\n".join(lines)
