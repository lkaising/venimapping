# ------------------------------------------------------------------------------
#  Filename: report.py
#
#  Purpose:  Writes the step 7 report from the stage results in the runner
#            state: the exit check items of design step 7 and the harness
#            additions, the plain controller runtime gate and informational
#            sanitizer runtimes, the result of each required gtest case in the
#            build and under each sanitizer, the repeated runs of both
#            controller targets, the clang-tidy and include audit gates, the
#            compiler warnings, the repairs with their tools, and the three
#            reviews.
#
#  Usage:    import report; report.render(state, settings, out)
#
#  Copyright (C) 2026 Logan Kaising.  All rights reserved.
# ------------------------------------------------------------------------------

from __future__ import annotations

from checks import (
    CASES,
    CONTROLLER_CASES,
    CONTROLLER_RUNTIME_LIMIT_S,
    CONTROLLER_TARGETS,
    STRESS_CASES,
    STRESS_TARGET,
    TARGET,
)
from core.common import now, stamp

# --- Configuration ------------------------------------------------------------

# Each design exit check of section 13, step 7, its text, and the harness
# checks that prove it.
EXIT_ITEMS = [
    (
        "Step 7, check 1 and 2",
        "The 16 step 7 cases, all 43 step 5 and step 6 design cases, and the "
        "28 earlier cases pass.",
        ["build", "test", "test-env", "no-driver", "controller-cases", "earlier-cases"],
    ),
    (
        "Step 7, check 3",
        "`test_acquisition_controller_stress` passes all 22 required cases, "
        "including updated `OptionValidation` and `RandomizedChaos`, "
        "`SilenceThresholdScaling`, and `RecoveryLingerShutdownRace`.",
        ["stress-cases"],
    ),
    (
        "Step 7, check 4",
        "`test_acquisition_controller` finishes in less than 30 s in the plain "
        "main run and in each of the 5 plain repeat runs.",
        ["controller-runtime"],
    ),
    (
        "Step 7, check 5",
        "Both `test_acquisition_controller` and "
        "`test_acquisition_controller_stress` pass 5x repeats, ThreadSanitizer, "
        "and AddressSanitizer.",
        ["repeat", "tsan", "asan"],
    ),
    (
        "Step 7, check 6",
        "`scripts/tidy.sh check` and `scripts/audit-includes.sh` pass with zero "
        "findings.",
        ["clang-tidy", "include audit"],
    ),
]
# The checks that the design exit check does not name directly, and the rule
# that each one guards.
ADDITIONS = [
    (
        "no-ros",
        "Regression: the acquisition target builds with no ROS include path and "
        "links no `rclcpp`",
    ),
    (
        "consumer",
        "Regression: `test/installed_consumer` configures and builds against "
        "`install/setup.bash` with no undefined symbol",
    ),
    (
        "cmake",
        "Scope: `CMakeLists.txt` is unchanged unless optional "
        "`src/acquisition_support/stream_recovery.cpp` was added to "
        "`venimapping_camera_acquisition`",
    ),
    (
        "header-scope",
        "Scope: `acquisition_controller.hpp` has comment-only changes vs the "
        "run base",
    ),
    (
        "suppression",
        "Scope: no `NOLINT`, warning pragma, disabled test, or skipped test in "
        "step 7 files",
    ),
    ("warnings", "No new compiler warning above the run base"),
]
SANITIZERS = [("tsan", "ThreadSanitizer"), ("asan", "AddressSanitizer")]
REVIEWS = [
    ("review-codex", "Codex"),
    ("review-claude", "Claude"),
    ("review-gemini", "Gemini"),
]


def cell(text) -> str:
    return str(text).replace("|", "\\|").replace("\n", " ")[:400]


def verdict(passed) -> str:
    return {True: "PASS", False: "FAIL"}.get(passed, "not run")


def fmt_seconds(value) -> str:
    return f"{value:.3f} s" if isinstance(value, (int, float)) else "-"


def last_done(stages: list[dict], kind: str) -> dict | None:
    found = [s for s in stages if s["kind"] == kind and s["status"] == "done"]
    return found[-1] if found else None


# --- Report -------------------------------------------------------------------


def render(state: dict, settings: dict, out: str) -> str:
    stages = [state["stages"][i] for i in state["order"]]
    build = last_done(stages, "build")
    sanitize = last_done(stages, "sanitize")
    tidy = last_done(stages, "tidy")
    includes = last_done(stages, "includes")
    baseline = state["stages"].get("baseline") or {}
    result = (build or {}).get("result") or {}
    sanitized = (sanitize or {}).get("result") or {}
    tidy_res = (tidy or {}).get("result") or {}
    inc_res = (includes or {}).get("result") or {}

    found = {c["id"]: c for c in result.get("checks", [])}
    found.update(
        {
            c["id"]: c
            for c in sanitized.get("checks", [])
            if c["id"] in ("tsan", "asan")
        }
    )
    for static_res in (tidy_res, inc_res):
        for check in static_res.get("checks", []):
            found[check["id"]] = check
    test_env = settings.get("test_env") or {}

    lines = [
        "# Step 7 report",
        "",
        "The runner writes this file from the results of the checks. Each "
        "check has a fixed pass rule in "
        "`docs/architecture/image-acquisition-step-7/` and "
        "`docs/architecture/image-acquisition-harness/`.",
        "",
        f"- Written: {stamp(now())}",
        f"- Run base commit: `{state['base_commit'][:11]}`",
        f"- Warning baseline stage: logs in "
        f"`{((baseline.get('result') or {}).get('log_dir', '-'))}`",
        f"- Build and test stage: {build['id'] if build else 'none'}, logs in "
        f"`{result.get('log_dir', '-')}`",
        f"- Sanitize stage: {sanitize['id'] if sanitize else 'none'}, logs in "
        f"`{sanitized.get('log_dir', '-')}`",
        f"- Clang-tidy stage: {tidy['id'] if tidy else 'none'}, logs in "
        f"`{tidy_res.get('log_dir', '-')}`",
        f"- Include audit stage: {includes['id'] if includes else 'none'}, "
        f"logs in `{inc_res.get('log_dir', '-')}`",
        "- Test environment: "
        + (", ".join(f"`{k}={v}`" for k, v in test_env.items()) or "none"),
        "",
        "## Exit check",
        "",
        "| Design check | Text | Harness check | Result | Key output |",
        "|---|---|---|---|---|",
    ]
    for item, text, ids in EXIT_ITEMS:
        for check_id in ids:
            lines.append(row(item, text, check_id, found))
    lines += [
        "",
        "## Harness additions",
        "",
        "| Check | Rule | Result | Key output |",
        "|---|---|---|---|",
    ]
    for check_id, rule in ADDITIONS:
        check = found.get(check_id)
        lines.append(
            f"| {check_id} | {rule} | "
            f"{verdict(check['passed'] if check else None)} | "
            f"{cell(check['detail']) if check else '-'} |"
        )

    lines += runtime_section(result, sanitized)
    lines += cases_section(result, sanitized)
    lines += repeat_section(result, settings)
    lines += statics_section(tidy, includes, out)
    lines += warnings_section(baseline, result)
    lines += repairs_section(state, stages)
    lines += reviews_section(state, out)
    lines += [
        "",
        "## Differences from the design",
        "",
        "1. The build uses `--symlink-install`, as the project README does.",
        "2. Each harness stage runs with "
        + (
            ", ".join(f"`{k}={v}`" for k, v in test_env.items())
            or "no test variables"
        )
        + ", because `colcon test` also runs the step 4 adapter test, which "
        "makes ROS nodes.",
        f"3. Both `test_acquisition_controller` ({len(CONTROLLER_CASES)} exact "
        f"cases) and `test_acquisition_controller_stress` ({len(STRESS_CASES)} "
        f"required cases) run {settings.get('test_repeat_runs')} times in a row "
        "and under both ThreadSanitizer and AddressSanitizer.",
        f"4. The `< {CONTROLLER_RUNTIME_LIMIT_S:.0f} s` runtime gate applies "
        "only to `test_acquisition_controller` in the plain main run and in "
        "each of the 5 plain repeat runs. Sanitizer runtimes are recorded for "
        "information only.",
        "5. A gtest case passes only when its result is in the gtest XML and "
        "passed. A missing, skipped, or disabled case fails. "
        "`test_acquisition_controller` holds no case outside the "
        f"{len(CONTROLLER_CASES)} design cases for steps 5, 6, and 7.",
        "6. The sanitizer test runs use `"
        + " ".join(settings.get("sanitize", {}).get("prefix", []))
        + "` with `TSAN_OPTIONS` and `ASAN_OPTIONS`.",
        "7. Any static repair from `tidy` or `includes` reruns the full build, "
        "tests, repeated runs, sanitizers, and static gates before the report.",
        "8. The runner counts warnings in a full build of the package in a "
        "fresh build folder in the run folder, at the run base and after each "
        "change. Only files of the package count.",
        "",
    ]
    return "\n".join(lines)


def row(item: str, text: str, check_id: str, found: dict) -> str:
    check = found.get(check_id)
    return (
        f"| {item} | {text} | {check_id} | "
        f"{verdict(check['passed'] if check else None)} | "
        f"{cell(check['detail']) if check else '-'} |"
    )


def runtime_section(result: dict, sanitized: dict) -> list[str]:
    runtime = result.get("controller_runtime") or {}
    limit = runtime.get("limit_s", CONTROLLER_RUNTIME_LIMIT_S)
    repeats = runtime.get("repeats") or []
    lines = [
        "",
        "## Runtime summary",
        "",
        f"The `< {limit:.1f} s` gate applies only to plain `{TARGET}` runs. "
        "Stress and sanitizer times are recorded for information only.",
        "",
        "| Run | Target | Mode | Gtest time | Gated |",
        "|---|---|---|---|---|",
        f"| main | `{TARGET}` | plain | {fmt_seconds(runtime.get('main'))} | "
        f"yes (< {limit:.1f} s) |",
    ]
    for index, seconds in enumerate(repeats, 1):
        lines.append(
            f"| repeat {index} | `{TARGET}` | plain | {fmt_seconds(seconds)} | "
            f"yes (< {limit:.1f} s) |"
        )
    lines.append(
        f"| main | `{STRESS_TARGET}` | plain | "
        f"{fmt_seconds(runtime.get('stress_main'))} | no (info only) |"
    )
    for key, label in SANITIZERS:
        times = (sanitized.get(key) or {}).get("times") or {}
        for target in CONTROLLER_TARGETS:
            lines.append(
                f"| sanitize | `{target}` | {label} | "
                f"{fmt_seconds(times.get(target))} | no (info only) |"
            )
    return lines


def cases_section(result: dict, sanitized: dict) -> list[str]:
    cases = result.get("cases") or {}
    lines = [
        "",
        "## Required gtest cases",
        "",
        "| Target | Case | Build | ThreadSanitizer | AddressSanitizer |",
        "|---|---|---|---|---|",
    ]
    for target, names in CASES.items():
        for name in names:
            got = (cases.get(target) or {}).get(name, "missing")
            under = ["-", "-"]
            if target in CONTROLLER_TARGETS:
                under = [
                    sanitizer_cell(sanitized, key, name) for key, _ in SANITIZERS
                ]
            lines.append(
                f"| {target} | {name} | {got} | {under[0]} | {under[1]} |"
            )
    extra = sorted(
        f"{name} {state}"
        for target, names in CASES.items()
        for name, state in (cases.get(target) or {}).items()
        if name not in names
    )
    if extra:
        lines += ["", "Other cases in the results: " + ", ".join(extra) + "."]
    for key, runtime in SANITIZERS:
        reports = (sanitized.get(key) or {}).get("reports") or {}
        if reports:
            lines += [
                "",
                f"{runtime} reports: "
                + cell(
                    "; ".join(f"{case}: {found[0]}" for case, found in reports.items())
                ),
            ]
    return lines


def sanitizer_cell(sanitized: dict, key: str, name: str) -> str:
    part = sanitized.get(key) or {}
    if not part.get("cases") and not part.get("reports"):
        return "not run"
    got = (part.get("cases") or {}).get(name, "missing")
    return f"{got}, report" if name in (part.get("reports") or {}) else got


def repeat_section(result: dict, settings: dict) -> list[str]:
    repeat = result.get("repeat") or {}
    lines = ["", "## Repeated controller runs", ""]
    if not repeat:
        return lines + ["The repeated runs did not run in the last build."]
    configured = settings.get("test_repeat_runs")
    for target in CONTROLLER_TARGETS:
        part = repeat.get(target)
        if not part:
            lines += [f"`{target}` did not run in the repeated check.", ""]
            continue
        lines += [
            f"### `{target}`",
            "",
            f"`{target}` ran {len(part['runs'])} of {configured} runs. The XML "
            f"of each run is in `repeat/{target}/` of the build logs.",
            "",
            "| Run | Exit | Seconds | Cases passed |",
            "|---|---|---|---|",
        ]
        for run in part["runs"]:
            good = sum(1 for s in run["cases"].values() if s == "passed")
            lines.append(
                f"| {run['n']} | {run['exit']} | {run['seconds']} | "
                f"{good} of {len(run['cases'])} |"
            )
        if part.get("failed_run"):
            lines += [
                "",
                f"Run {part['failed_run']} failed: "
                + cell(
                    ", ".join(f"{n} {s}" for n, s in part["failed_cases"].items())
                )
                + ".",
            ]
        lines.append("")
    return lines


def statics_section(tidy: dict | None, includes: dict | None, out: str) -> list[str]:
    lines = ["", "## Static checks", ""]
    entries = [
        ("clang-tidy", tidy, f"{out}/tidy-findings.md"),
        ("include audit", includes, f"{out}/include-findings.md"),
    ]
    lines += [
        "| Tool | Stage | Result | Findings | Summary |",
        "|---|---|---|---|---|",
    ]
    for label, stage, summary in entries:
        res = (stage or {}).get("result") or {}
        stage_id = stage["id"] if stage else "none"
        count = res.get("count") if stage else "-"
        lines.append(
            f"| {label} | {stage_id} | {verdict(res.get('passed') if stage else None)} "
            f"| {count} | `{summary}` |"
        )
    return lines


def warnings_section(baseline: dict, result: dict) -> list[str]:
    base = (baseline.get("result") or {}).get("warnings") or []
    now_found = result.get("warnings") or []
    lines = [
        "",
        "## Compiler warnings",
        "",
        f"Warnings in the package files: {len(base)} in the run base build, "
        f"{len(now_found)} in the last build.",
        "",
    ]
    if now_found:
        lines += ["| File | Line | Flag | Text |", "|---|---|---|---|"]
        lines += [
            f"| {cell(w['file'])} | {w['line']} | {w['flag']} | {cell(w['text'])} |"
            for w in now_found
        ]
    return lines


def repairs_section(state: dict, stages: list[dict]) -> list[str]:
    lines = ["", "## Repairs", ""]
    repairs = [s for s in stages if s["kind"] == "repair"]
    if not repairs:
        return lines + ["No check failed, so no repair ran."]
    lines += [
        "| Stage | Tool | Failed check | Result that started it |",
        "|---|---|---|---|",
    ]
    for stage in repairs:
        params = stage["params"]
        account = ((stage["attempts"] or [{}])[-1]).get("account")
        tool = f"{stage['tool']} ({account})" if account else stage["tool"]
        lines.append(
            f"| {stage['id']} | {tool} | {params.get('failed')} | "
            f"{cell(params.get('detail', ''))} |"
        )
    counters = [
        f"{name} {state['repairs'].get(name, 0)}"
        for name in ("build", "sanitize", "static")
    ]
    return lines + ["", f"Repair rounds used: {', '.join(counters)}."]


def reviews_section(state: dict, out: str) -> list[str]:
    fix = state["stages"].get("fix") or {}
    lines = [
        "",
        "## Reviews",
        "",
        f"Codex, Claude, and Gemini reviewed the step 7 changes, each without "
        f"the files of the others. Claude answered each finding in stage fix "
        f"(status {fix.get('status')}). The answers are in `{out}/fixes.md`. "
        f'Each review lists findings that ask for more than the design under '
        f'"Out of scope" in its `.md` file.',
    ]
    for stage_id, reviewer in REVIEWS:
        stage = state["stages"].get(stage_id) or {}
        findings = ((stage.get("result") or {}).get("findings")) or []
        lines += [
            "",
            f"### {reviewer} review",
            "",
            f"Stage {stage_id}, status {stage.get('status')}. The review is in "
            f"`{out}/{stage_id}.md`.",
            "",
        ]
        if not findings:
            lines.append("The review had no findings.")
            continue
        lines += ["| Id | Severity | File | Finding |", "|---|---|---|---|"]
        for finding in findings:
            lines.append(
                f"| {cell(finding.get('id'))} | {cell(finding.get('severity'))} "
                f"| {cell(finding.get('file', '-'))} | "
                f"{cell(finding.get('summary', '-'))} |"
            )
    return lines
