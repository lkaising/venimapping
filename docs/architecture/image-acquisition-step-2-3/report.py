# ------------------------------------------------------------------------------
#  Filename: report.py
#
#  Purpose:  Writes the step 2-3 report from the stage results in the runner
#            state: the exit check items of design steps 2 and 3, the result
#            of each required gtest case in the build and under
#            ThreadSanitizer, the compiler warnings, the repairs, and the
#            review.
#
#  Usage:    import report; report.render(state, settings, out)
#
#  Copyright (C) 2026 Logan Kaising.  All rights reserved.
# ------------------------------------------------------------------------------

from __future__ import annotations

from checks import CASES, PACKAGE
from core.common import now, stamp

# --- Configuration ------------------------------------------------------------

# Each design exit check, its text, and the harness checks that prove it.
EXIT_ITEMS = [
    ("Step 2, check 1", "`colcon build --packages-select venimapping_camera` "
     "succeeds with no new warning under `-Wall -Wextra -Wpedantic`",
     ["S2.1", "S2.1w"]),
    ("Step 2, check 2", "`colcon test --packages-select venimapping_camera` "
     "runs `test_acquisition_error`, and it passes", ["T1", "S2.2"]),
    ("Step 2, check 3", "`camera_gateway_probe` builds with no source change",
     ["S2.3"]),
    ("Step 3, check 1", "The build succeeds without `sensor_msgs` in "
     "`package.xml`", ["S2.1", "S3.1"]),
    ("Step 3, check 2", "`test_image_frame` and `test_frame_fanout` pass",
     ["T1", "S3.2"]),
    ("Step 3, check 3", "`git grep -n -E 'rclcpp|sensor_msgs'` on the frame "
     "API files prints nothing", ["S3.3"]),
    ("Step 3, check 4", "`test_frame_fanout` passes under ThreadSanitizer",
     ["S3.4"]),
]


def cell(text) -> str:
    return str(text).replace("|", "\\|").replace("\n", " ")[:400]


def verdict(passed) -> str:
    return {True: "PASS", False: "FAIL"}.get(passed, "not run")


def last_done(stages: list[dict], kind: str) -> dict | None:
    found = [s for s in stages if s["kind"] == kind and s["status"] == "done"]
    return found[-1] if found else None


# --- Report -------------------------------------------------------------------


def render(state: dict, settings: dict, out: str) -> str:
    stages = [state["stages"][i] for i in state["order"]]
    build = last_done(stages, "build")
    sanitize = last_done(stages, "sanitize")
    baseline = state["stages"].get("baseline") or {}
    build_result = (build or {}).get("result") or {}
    tsan_result = (sanitize or {}).get("result") or {}
    found = {c["id"]: c for c in build_result.get("checks", [])}
    found.update({c["id"]: c for c in tsan_result.get("checks", [])})

    lines = [
        "# Step 2-3 report",
        "",
        "The runner writes this file from the results of the checks. Each "
        "check has a fixed pass rule in "
        "`docs/architecture/image-acquisition-step-2-3/` and "
        "`docs/architecture/image-acquisition-harness/`.",
        "",
        f"- Written: {stamp(now())}",
        f"- Run base commit: `{state['base_commit'][:11]}`",
        f"- Warning baseline stage: logs in "
        f"`{((baseline.get('result') or {}).get('log_dir', '-'))}`",
        f"- Build and test stage: {build['id'] if build else 'none'}, logs in "
        f"`{build_result.get('log_dir', '-')}`",
        f"- ThreadSanitizer stage: {sanitize['id'] if sanitize else 'none'}, "
        f"logs in `{tsan_result.get('log_dir', '-')}`",
        "",
        "## Exit check",
        "",
        "| Design check | Text | Harness check | Result | Key output |",
        "|---|---|---|---|---|",
    ]
    for item, text, ids in EXIT_ITEMS:
        for check_id in ids:
            check = found.get(check_id)
            lines.append(f"| {item} | {text} | {check_id} | "
                         f"{verdict(check['passed'] if check else None)} | "
                         f"{cell(check['detail']) if check else '-'} |")

    lines += cases_section(build_result, tsan_result)
    lines += warnings_section(baseline, build_result)
    lines += repairs_section(state, stages)
    lines += review_section(state, out)
    lines += [
        "",
        "## Differences from the design",
        "",
        "1. One run implements design steps 2 and 3. The design lands them "
        "as two steps. Step 3 needs step 2, and neither needs the rig.",
        "2. The build uses `--symlink-install`, as the project README does.",
        "3. The runner counts warnings in a full build of the package in a "
        "fresh build folder in the run folder, at the run base and after "
        "each change. A warning is new when its file, flag, and text are "
        "not in the run base build. Line numbers do not count, and only "
        "files of the package count.",
        "4. A gtest case passes only when its result is in the gtest XML "
        "and passed. A missing, skipped, or disabled case fails.",
        "5. The `package.xml` check also requires the file to be unchanged "
        "since the run base.",
        f"6. The ThreadSanitizer build adds `-fsanitize=thread -g -O1 "
        f"-fno-omit-frame-pointer` to the colcon defaults, and its test runs "
        f"under `{' '.join(settings['sanitize']['prefix'])}`, because the "
        f"ThreadSanitizer runtime of GCC 13 does not start with the address "
        f"randomization of this kernel. A report in a case fails that case.",
        "",
    ]
    return "\n".join(lines)


def cases_section(build_result: dict, tsan_result: dict) -> list[str]:
    cases = build_result.get("cases") or {}
    tsan = tsan_result.get("cases") or {}
    reports = tsan_result.get("reports") or {}
    lines = ["", "## Required gtest cases", "",
             "| Target | Case | Build | ThreadSanitizer |",
             "|---|---|---|---|"]
    for target, names in CASES.items():
        for name in names:
            under = "-"
            if target == "test_frame_fanout":
                under = tsan.get(name, "missing" if tsan_result else "not run")
                if name in reports:
                    under = f"report: {reports[name][0]}"
            lines.append(f"| {target} | {name} | "
                         f"{cases.get(name, 'missing')} | {cell(under)} |")
    extra = sorted(set(cases) - {n for v in CASES.values() for n in v})
    if extra:
        lines += ["", f"Other cases in the {PACKAGE} results: "
                  + ", ".join(f"{n} {cases[n]}" for n in extra) + "."]
    return lines


def warnings_section(baseline: dict, build_result: dict) -> list[str]:
    base = (baseline.get("result") or {}).get("warnings") or []
    now_found = build_result.get("warnings") or []
    lines = ["", "## Compiler warnings", "",
             f"Warnings in the package files: {len(base)} in the run base "
             f"build, {len(now_found)} in the last build.", ""]
    if now_found:
        lines += ["| File | Line | Flag | Text |", "|---|---|---|---|"]
        lines += [f"| {cell(w['file'])} | {w['line']} | {w['flag']} | "
                  f"{cell(w['text'])} |" for w in now_found]
    return lines


def repairs_section(state: dict, stages: list[dict]) -> list[str]:
    lines = ["", "## Repairs", ""]
    repairs = [s for s in stages if s["kind"] == "repair"]
    if not repairs:
        return lines + ["No check failed, so no repair ran."]
    lines += ["| Stage | Failed check | Result that started it |",
              "|---|---|---|"]
    for stage in repairs:
        params = stage["params"]
        lines.append(f"| {stage['id']} | {params.get('failed')} | "
                     f"{cell(params.get('detail', ''))} |")
    used = ", ".join(f"{k} {v}" for k, v in state["repairs"].items())
    return lines + ["", f"Repair rounds used: {used}."]


def review_section(state: dict, out: str) -> list[str]:
    review = state["stages"].get("review") or {}
    findings = ((review.get("result") or {}).get("findings")) or []
    fix = state["stages"].get("fix") or {}
    lines = ["", "## Review", "",
             f"Codex reviewed the step 2-3 changes in stage review. Claude "
             f"answered each finding in stage fix (status {fix.get('status')})."
             f" The review is in `{out}/review.md`, and the answers are in "
             f"`{out}/fixes.md`.", ""]
    if not findings:
        return lines + ["The review had no findings."]
    lines += ["| Id | Severity | File | Finding |", "|---|---|---|---|"]
    for f in findings:
        lines.append(f"| {cell(f.get('id'))} | {cell(f.get('severity'))} | "
                     f"{cell(f.get('file', '-'))} | "
                     f"{cell(f.get('summary', '-'))} |")
    return lines
