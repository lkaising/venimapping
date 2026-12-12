# ------------------------------------------------------------------------------
#  Filename: report.py
#
#  Purpose:  Writes the report of a quality pass from the runner state and
#            git: for each round, the accounts, the findings by category, the
#            applied and rejected counts with the reasons, the line deltas,
#            the clang-tidy and include audit results, the checks, the
#            repairs, ThreadSanitizer or combined sanitizers, and the files
#            changed. Then the size, comment, and complexity measures after
#            each stage, the comment target, the design citations, the
#            deferred findings, and the removed private build items, when the
#            step has them. It ends with the total diff stat and the final
#            state of each check.
#
#  Usage:    from quality import report; report.render(run, cfg)
#
#  Copyright (C) 2026 Logan Kaising.  All rights reserved.
# ------------------------------------------------------------------------------

from __future__ import annotations

from collections import Counter
from pathlib import Path

from core.common import now, stamp

from quality import checks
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
    if not stage or not stage.get("attempts"):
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


def attempt_times(stages: list[dict], kind: str) -> list[str]:
    """Gives the duration of each attempt of stages matching kind."""
    times = [
        f"{s['id']} attempt {a['n']}: {a['ended'] - a['started']:.0f} s"
        for s in stages
        if s["kind"] == kind
        for a in s["attempts"]
        if a.get("ended") and a.get("started")
    ]
    return [f"- Time: {', '.join(times)}."] if times else []


def tsan_times(stages: list[dict], prefix: str) -> list[str]:
    """Gives the time of each ThreadSanitizer attempt, to decide later if it
    runs after each round or once."""
    return attempt_times(stages, f"{prefix}-tsan")


def sanitize_lines(stage: dict | None, label: str) -> list[str]:
    """Renders a sanitize stage line and each individual check summary."""
    lines = [stage_line(stage, label)]
    if stage is None or stage["status"] == "skipped":
        return lines
    for entry in (stage.get("result") or {}).get("checks", []):
        detail = entry.get("detail", "")
        detail = detail[:1].upper() + detail[1:]
        lines.append(f"  - {entry['id']}: {verdict(entry)}. {cell(detail)}")
    return lines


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


def fixes_lines(fix: dict, audit: dict, label: str = "fix") -> list[str]:
    if fix["status"] == "skipped":
        return [
            (
                f"The {label} stage was skipped. "
                f"{(fix.get('result') or {}).get('detail', '')}"
            ),
            "",
        ]
    result = fix.get("result") or {}
    fixes = result.get("fixes") or []
    by_id = {f["id"]: f for f in (audit.get("result") or {}).get("findings", [])}
    lines = [
        (
            f"The {label} stage on {account_of(fix)} applied {result.get('applied', 0)} "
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
    if cfg.defect:
        defect = run.state["stages"].get(f"{prefix}-defect") or {"status": "not run"}
        lines += (
            fixes_lines(defect, audit, "defect")
            if defect["status"] in ("done", "skipped")
            else ["The defect stage did not run.", ""]
        )
    lines += (
        fixes_lines(fix, audit)
        if fix["status"] in ("done", "skipped")
        else ["The fix stage did not run.", ""]
    )
    if cfg.deltas:
        lines += delta_lines(run, inside, audit, prefix, cfg)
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
    if "sanitize" in cfg.round_parts:
        lines += [
            "### Sanitizers",
            "",
            *sanitize_lines(
                last_of(inside, (f"{prefix}-sanitize",)),
                ", ".join(cfg.sanitize_targets) or "Sanitizers",
            ),
            *attempt_times(inside, f"{prefix}-sanitize"),
            "",
        ]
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
    if "sanitize" in cfg.round_parts:
        san_kinds = tuple(k for k in run.step.kinds if k.endswith("-sanitize"))
        san = last_ran(stages, san_kinds) or last_of(stages, san_kinds)
        lines += sanitize_lines(san, "Sanitizers")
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
    if cfg.metric_groups:
        lines += measure_section(run, stages, cfg, baseline)
    if cfg.runtime_target:
        lines += runtime_lines(stages, cfg, baseline)
    if cfg.cited_file:
        lines += citation_lines(run, cfg, baseline)
    if cfg.deltas:
        lines += deferred_lines(run, cfg)
    if cfg.build_model:
        lines += removed_lines(stages)
    lines += final_lines(run, stages, cfg)
    used = ", ".join(f"{k} {v}" for k, v in run.state["repairs"].items() if v)
    lines += [f"Repair rounds used: {used or 'none'}.", ""]
    return "\n".join(lines)


# --- Line deltas and measures -------------------------------------------------


def delta_lines(run, inside: list[dict], audit: dict, prefix: str, cfg) -> list[str]:
    """Gives the expected change in lines of the applied findings of each
    fix stage, the change that its record states, and the measured change of
    the round."""
    findings = {f["id"]: f for f in (audit.get("result") or {}).get("findings", [])}
    lines = [
        (
            "| Stage | Applied | Expected code lines | Expected comment lines | "
            "Recorded code lines | Recorded comment lines |"
        ),
        "|---|---|---|---|---|---|",
    ]
    for part in ("defect", "fix"):
        stage = run.state["stages"].get(f"{prefix}-{part}") or {}
        result = stage.get("result") or {}
        applied = [
            f["id"] for f in result.get("fixes", []) if f.get("status") == "applied"
        ]
        expected_code = sum(findings.get(i, {}).get("code_delta", 0) for i in applied)
        expected_comment = sum(
            findings.get(i, {}).get("comment_delta", 0) for i in applied
        )
        actual = result.get("actual") or {}
        lines.append(
            f"| {prefix}-{part} | {len(applied)} | {expected_code} | {expected_comment} | "
            f"{actual.get('code', '-')} | {actual.get('comment', '-')} |"
        )
    measured = [
        s
        for s in inside
        if s["status"] == "done" and (s.get("result") or {}).get("metrics")
    ]
    base = round_base_metrics(run, prefix)
    if measured and base:
        end = measured[-1]["result"]["metrics"]["size"]["groups"]
        start = base["size"]["groups"]
        lines += [
            "",
            f"Measured from the base of the round to {measured[-1]['id']}: "
            + "; ".join(
                f"{name} code lines {start[name]['code_lines']} to {v['code_lines']}, "
                f"comment lines {start[name]['comment_lines']} to {v['comment_lines']}"
                for name, v in end.items()
                if name in start
            )
            + ".",
        ]
    return lines + [""]


def round_base_metrics(run, prefix: str) -> dict:
    number = int(prefix[1:])
    found = ((run.state["stages"].get("baseline") or {}).get("result") or {}).get(
        "metrics"
    ) or {}
    for s in run.stages():
        kind = s["kind"]
        if not kind.startswith("r") or not kind.endswith(("-check", "-recheck")):
            continue
        result = s.get("result") or {}
        if (
            s["status"] == "done"
            and int(kind.split("-")[0][1:]) < number
            and result.get("passed")
            and result.get("metrics")
        ):
            found = result["metrics"]
    return found


MEASURES = (
    ("code_lines", "Code lines"),
    ("comment_lines", "Comment lines"),
    ("comment_words", "Comment words"),
    ("code_tokens", "Code tokens"),
)


def metrics_tables(cfg, rows: list[tuple[str, dict]]) -> list[str]:
    """Returns the measure table of each group and the line count of each
    file, with one row for each stage that measured."""
    lines = []
    for group in cfg.metric_groups:
        complexity = group in cfg.complexity_groups
        head = "| Stage | " + " | ".join(label for _, label in MEASURES)
        head += " | Complexity |" if complexity else " |"
        lines += [
            f"### {group}",
            "",
            head,
            "|---" * (len(MEASURES) + 1 + complexity) + "|",
        ]
        for stage_id, measured in rows:
            values = measured["size"]["groups"].get(group, {})
            cells = [str(values.get(key, "-")) for key, _ in MEASURES]
            if complexity:
                groups = (measured.get("complexity") or {}).get("groups", {})
                cells.append(str(groups.get(group, {}).get("complexity", "-")))
            lines.append(f"| {stage_id} | " + " | ".join(cells) + " |")
        lines.append("")
    files = sorted({rel for members in cfg.metric_groups.values() for rel in members})
    lines += [
        "### Lines of each file",
        "",
        "| Stage | " + " | ".join(f"`{Path(rel).name}`" for rel in files) + " |",
        "|---" * (len(files) + 1) + "|",
    ]
    for stage_id, measured in rows:
        sizes = measured["size"]["files"]
        lines.append(
            f"| {stage_id} | "
            + " | ".join(str(sizes.get(rel, {}).get("lines", "-")) for rel in files)
            + " |"
        )
    return lines + [""]


def metrics_text(cfg, rows: list[tuple[str, dict]]) -> str:
    """Returns metrics.md, which the agents read."""
    lines = [
        "# Size, comments, and complexity",
        "",
        (
            "The runner writes this file after each stage that measures the code. A "
            "comment line is a line that holds a comment. The file banner, the CMake "
            "block labels, and the namespace closer comments do not count. Complexity "
            "is the total cognitive complexity that clang-tidy 20 gives."
        ),
        "",
    ]
    reference = cfg.prompt_values.get("reference_density")
    if reference:
        lines += [
            (
                f"The reference code has {cfg.prompt_values['reference_comment_lines']} "
                f"comment lines in {cfg.prompt_values['reference_code_lines']} code lines, "
                f"{reference} comment lines per code line."
            ),
            "",
        ]
    return "\n".join(lines + metrics_tables(cfg, rows))


def measured_rows(stages: list[dict]) -> list[tuple[str, dict]]:
    return [
        (s["id"], s["result"]["metrics"])
        for s in stages
        if s["status"] == "done" and (s.get("result") or {}).get("metrics")
    ]


def measure_section(run, stages: list[dict], cfg, baseline: dict) -> list[str]:
    rows = measured_rows(stages)
    lines = ["## Size, comments, and complexity", ""]
    if not rows:
        return lines + ["No stage measured the code.", ""]
    lines += metrics_tables(cfg, rows)
    start, end = rows[0][1], rows[-1][1]
    before = sum(v["comment_lines"] for v in start["size"]["groups"].values())
    after = sum(v["comment_lines"] for v in end["size"]["groups"].values())
    cut = (before - after) / before if before else 0.0
    met = cut >= cfg.comment_target
    lines += [
        "## Run target",
        "",
        (
            f"The target is at least {cfg.comment_target:.0%} fewer comment lines in the "
            f"files in scope, from the run base to the end. The files had {before} "
            f"comment lines at the run base and have {after} after {rows[-1][0]}. That "
            f"is {cut:.0%} fewer. The run {'met' if met else 'did not meet'} the target."
        ),
        "",
    ]
    reference = cfg.prompt_values.get("reference_density")
    if reference:
        lines += [
            f"The reference code has {reference} comment lines per code line.",
            "",
        ]
    for label, measured in (("run base", start), ("end", end)):
        found = (measured.get("complexity") or {}).get("functions") or []
        if not found:
            continue
        highest = sorted(found, key=lambda f: (-f["complexity"], f["file"], f["line"]))[
            :5
        ]
        lines += [
            f"The five most complex functions at the {label}:",
            "",
            *[
                f"- {f['name']}: {f['complexity']}, {f['lines']} lines "
                f"(`{Path(f['file']).name}:{f['line']}`)"
                for f in highest
            ],
            "",
        ]
    return lines


def citation_lines(run, cfg, baseline: dict) -> list[str]:
    """Gives each design citation of the cited file: the cited lines at the
    run base and the lines of the same text at the end."""
    found = baseline.get("citations") or []
    path = run.worktree / cfg.cited_file
    text = path.read_text() if path.is_file() else ""
    lines = [
        f"## Design citations of `{Path(cfg.cited_file).name}`",
        "",
        (
            f"The design cites `{cfg.cited_file}` by line number {len(found)} times. Each "
            "row gives the cited lines at the run base and the lines of the same text "
            "now. Use it to update the design."
        ),
        "",
        "| Design line | Citation | First cited text at the run base | Lines now |",
        "|---|---|---|---|",
    ]
    for entry in found:
        filled = [line.strip() for line in entry["text"] if line.strip()]
        first = filled[0] if filled else "(no text: blank lines or past the end)"
        lines.append(
            f"| {entry['design_line']} | `{entry['cited']}` | `{cell(first)}` | "
            f"{cell(checks.locate(entry['text'], text))} |"
        )
    return lines + [""]


def deferred_lines(run, cfg) -> list[str]:
    lines = ["## Deferred findings", ""]
    found = []
    for number in cfg.rounds:
        audit = run.state["stages"].get(f"r{number}-audit") or {}
        found += (audit.get("result") or {}).get("deferred") or []
    if not found:
        return lines + ["No audit deferred a finding.", ""]
    lines += [
        "| Id | Kind | File | Line | Finding | Detail |",
        "|---|---|---|---|---|---|",
    ]
    for entry in found:
        lines.append(
            f"| {entry.get('id')} | {entry.get('kind')} | "
            f"`{Path(str(entry.get('file'))).name}` | {entry.get('line', '-')} | "
            f"{cell(entry.get('text', ''))} | {cell(entry.get('detail', ''))} |"
        )
    return lines + [""]


def removed_lines(stages: list[dict]) -> list[str]:
    lines = ["## Removed private build items", ""]
    last = None
    for s in stages:
        if s["status"] == "done" and "model_removed" in (s.get("result") or {}):
            last = s
    removed = ((last or {}).get("result") or {}).get("model_removed") or []
    if not removed:
        return lines + ["The run removed no private build item.", ""]
    lines += [
        (
            f"The build model check of {last['id']} lists these private items, which the "
            f"run base has and the end does not:"
        ),
        "",
    ]
    return lines + [f"- {item}" for item in removed] + [""]


def fmt_seconds(value) -> str:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return "-"
    return f"{value:.3f} s"


def runtime_lines(stages: list[dict], cfg: QualityStep, baseline: dict) -> list[str]:
    """Renders the opt-in plain runtime gate and informational sanitizer times."""
    last_rt = baseline.get("runtime") or {}
    for stage in stages:
        if stage["status"] == "done" and (stage.get("result") or {}).get("runtime"):
            last_rt = stage["result"]["runtime"]
    san_kinds = tuple(
        s["kind"] for s in stages if s["kind"].endswith("-sanitize")
    )
    san_stage = last_ran(stages, san_kinds) if san_kinds else None
    sanitized = (san_stage or {}).get("result") or {}
    target = last_rt.get("target") or cfg.runtime_target
    limit = float(last_rt.get("limit_s") or cfg.runtime_limit_s)
    repeats = last_rt.get("repeats") or []
    other_main = last_rt.get("other_main") or {}
    lines = [
        "## Runtime summary",
        "",
        (
            f"The `< {limit:.1f} s` gate applies only to plain `{target}` runs. "
            "Other targets and sanitizer times are recorded for information only."
        ),
        "",
        "| Run | Target | Mode | Gtest time | Gated |",
        "|---|---|---|---|---|",
        (
            f"| main | `{target}` | plain | {fmt_seconds(last_rt.get('main'))} | "
            f"yes (< {limit:.1f} s) |"
        ),
    ]
    for index, seconds in enumerate(repeats, 1):
        lines.append(
            f"| repeat {index} | `{target}` | plain | {fmt_seconds(seconds)} | "
            f"yes (< {limit:.1f} s) |"
        )
    for other, seconds in other_main.items():
        lines.append(
            f"| main | `{other}` | plain | {fmt_seconds(seconds)} | no (info only) |"
        )
    san_map = (
        ("thread", "tsan", "ThreadSanitizer"),
        ("address", "asan", "AddressSanitizer"),
    )
    for san_name, key, label in san_map:
        if san_name not in cfg.sanitizers:
            continue
        times = (sanitized.get(key) or {}).get("times") or {}
        for san_target in cfg.sanitize_targets:
            lines.append(
                f"| sanitize | `{san_target}` | {label} | "
                f"{fmt_seconds(times.get(san_target))} | no (info only) |"
            )
    return lines + [""]
