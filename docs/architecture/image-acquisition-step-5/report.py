# ------------------------------------------------------------------------------
#  Filename: report.py
#
#  Purpose:  Writes the step 5 report from the stage results in the runner
#            state: the exit check items of design step 5 and the harness
#            additions, the result of each required gtest case in the build
#            and under each sanitizer, the repeated controller runs, the
#            compiler warnings, the repairs with their tools, and the two
#            reviews.
#
#  Usage:    import report; report.render(state, settings, out)
#
#  Copyright (C) 2026 Logan Kaising.  All rights reserved.
# ------------------------------------------------------------------------------

from __future__ import annotations

from checks import CASES, CONTROLLER_CASES, TARGET
from core.common import now, stamp

# --- Configuration ------------------------------------------------------------

# Each design exit check of section 13, step 5, its text, and the harness
# checks that prove it.
EXIT_ITEMS = [
    ("Step 5, check 1", "`test_acquisition_controller` passes these cases, "
     "each with `feed_open` only",
     ["build", "test", "test-env", "no-driver", "controller-cases"]),
    ("Step 5, check 2", "The acquisition target builds with no ROS include "
     "path. A configure-time check reads the `LINK_LIBRARIES` property of "
     "`venimapping_camera_acquisition` and fails on `rclcpp`.", ["no-ros"]),
    ("Step 5, check 3", "The suite passes under ThreadSanitizer and "
     "AddressSanitizer.", ["tsan", "asan"]),
    ("Step 5, check 4", "After `colcon build`, source `install/setup.bash`. "
     "Then configure and build `test/installed_consumer` into a temporary "
     "build directory. The build links with no undefined symbol.",
     ["consumer"]),
]
# The checks that the design exit check does not name, and the rule that
# each one guards.
ADDITIONS = [
    ("repeat", "Decision D4: the controller test passes each run in a row"),
    ("earlier-cases", "Regression: the 28 cases of steps 2 to 4"),
    ("cmake", "Section 12 CMake layout rules and the step 5 file list"),
    ("header-scope", "Section 13, step 5: the header has no `get_image` and "
                     "no `GetImageOptions`"),
    ("suppression", "Scope: no suppression in the new files"),
    ("warnings", "No new compiler warning"),
]
SANITIZERS = [("tsan", "ThreadSanitizer"), ("asan", "AddressSanitizer")]
REVIEWS = [("review-codex", "Codex"), ("review-claude", "Claude")]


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
    result = (build or {}).get("result") or {}
    sanitized = (sanitize or {}).get("result") or {}
    found = {c["id"]: c for c in result.get("checks", [])}
    found.update({c["id"]: c for c in sanitized.get("checks", [])
                  if c["id"] in ("tsan", "asan")})
    test_env = settings.get("test_env") or {}

    lines = [
        "# Step 5 report",
        "",
        "The runner writes this file from the results of the checks. Each "
        "check has a fixed pass rule in "
        "`docs/architecture/image-acquisition-step-5/` and "
        "`docs/architecture/image-acquisition-harness/`.",
        "",
        f"- Written: {stamp(now())}",
        f"- Run base commit: `{state['base_commit'][:11]}`",
        f"- Warning baseline stage: logs in "
        f"`{((baseline.get('result') or {}).get('log_dir', '-'))}`",
        f"- Build and test stage: {build['id'] if build else 'none'}, logs in "
        f"`{result.get('log_dir', '-')}`",
        f"- Sanitize stage: {sanitize['id'] if sanitize else 'none'}, logs "
        f"in `{sanitized.get('log_dir', '-')}`",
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
    lines += ["", "## Harness additions", "",
              "| Check | Rule | Result | Key output |", "|---|---|---|---|"]
    for check_id, rule in ADDITIONS:
        check = found.get(check_id)
        lines.append(f"| {check_id} | {rule} | "
                     f"{verdict(check['passed'] if check else None)} | "
                     f"{cell(check['detail']) if check else '-'} |")

    lines += cases_section(result, sanitized)
    lines += repeat_section(result, settings)
    lines += warnings_section(baseline, result)
    lines += repairs_section(state, stages)
    lines += reviews_section(state, out)
    lines += [
        "",
        "## Differences from the design",
        "",
        "1. The build uses `--symlink-install`, as the project README does.",
        "2. Each harness stage runs with "
        + (", ".join(f"`{k}={v}`" for k, v in test_env.items()) or "no test "
           "variables")
        + ", because `colcon test` also runs the step 4 adapter test, which "
        "makes ROS nodes. The design does not name a test domain.",
        f"3. `{TARGET}` must pass {settings.get('test_repeat_runs')} more "
        "runs in a row, each read from its own gtest XML, because the "
        "controller tests run in real time with a 50 ms tolerance "
        "(decision D4).",
        "4. A gtest case passes only when its result is in the gtest XML "
        f"and passed. A missing, skipped, or disabled case fails. `{TARGET}` "
        f"must hold the {len(CONTROLLER_CASES)} step 5 cases and no other "
        "case.",
        "5. The no-ROS check configures the package in a scratch folder of "
        "the run folder. It reads `LINK_LIBRARIES` after the whole "
        "`CMakeLists.txt` ran, the compile commands of the acquisition "
        "target, and a CMake trace that shows that the configure-time check "
        "of the step 5 block ran (decision D3).",
        "6. The sanitizer test runs use `"
        + " ".join(settings.get("sanitize", {}).get("prefix", []))
        + "` for both sanitizers.",
        "7. The runner counts warnings in a full build of the package in a "
        "fresh build folder in the run folder, at the run base and after "
        "each change. Only files of the package count.",
        "",
    ]
    return "\n".join(lines)


def row(item: str, text: str, check_id: str, found: dict) -> str:
    check = found.get(check_id)
    return (f"| {item} | {text} | {check_id} | "
            f"{verdict(check['passed'] if check else None)} | "
            f"{cell(check['detail']) if check else '-'} |")


def cases_section(result: dict, sanitized: dict) -> list[str]:
    cases = result.get("cases") or {}
    lines = ["", "## Required gtest cases", "",
             "| Target | Case | Build | ThreadSanitizer | AddressSanitizer |",
             "|---|---|---|---|---|"]
    for target, names in CASES.items():
        for name in names:
            got = (cases.get(target) or {}).get(name, "missing")
            under = ["-", "-"]
            if target == TARGET:
                under = [sanitizer_cell(sanitized, key, name)
                         for key, _ in SANITIZERS]
            lines.append(f"| {target} | {name} | {got} | {under[0]} | "
                         f"{under[1]} |")
    extra = sorted(f"{name} {state}" for target, names in CASES.items()
                   for name, state in (cases.get(target) or {}).items()
                   if name not in names)
    if extra:
        lines += ["", "Other cases in the results: " + ", ".join(extra) + "."]
    for key, runtime in SANITIZERS:
        reports = (sanitized.get(key) or {}).get("reports") or {}
        if reports:
            lines += ["", f"{runtime} reports: " + cell("; ".join(
                f"{case}: {found[0]}" for case, found in reports.items()))]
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
    lines += [f"`{TARGET}` ran {len(repeat['runs'])} of "
              f"{settings.get('test_repeat_runs')} runs. The XML of each run "
              f"is in `repeat/` of the build logs.", "",
              "| Run | Exit | Seconds | Cases passed |", "|---|---|---|---|"]
    for run in repeat["runs"]:
        good = sum(1 for s in run["cases"].values() if s == "passed")
        lines.append(f"| {run['n']} | {run['exit']} | {run['seconds']} | "
                     f"{good} of {len(run['cases'])} |")
    if repeat.get("failed_run"):
        lines += ["", f"Run {repeat['failed_run']} failed: "
                  + cell(", ".join(f"{n} {s}" for n, s in
                                   repeat["failed_cases"].items())) + "."]
    return lines


def warnings_section(baseline: dict, result: dict) -> list[str]:
    base = (baseline.get("result") or {}).get("warnings") or []
    now_found = result.get("warnings") or []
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
    lines += ["| Stage | Tool | Failed check | Result that started it |",
              "|---|---|---|---|"]
    for stage in repairs:
        params = stage["params"]
        account = ((stage["attempts"] or [{}])[-1]).get("account")
        tool = f"{stage['tool']} ({account})" if account else stage["tool"]
        lines.append(f"| {stage['id']} | {tool} | {params.get('failed')} | "
                     f"{cell(params.get('detail', ''))} |")
    used = ", ".join(f"{k} {v}" for k, v in state["repairs"].items())
    return lines + ["", f"Repair rounds used: {used}."]


def reviews_section(state: dict, out: str) -> list[str]:
    fix = state["stages"].get("fix") or {}
    lines = ["", "## Reviews", "",
             f"Codex and Claude reviewed the step 5 changes, each without "
             f"the files of the other. Claude answered each finding in stage "
             f"fix (status {fix.get('status')}). The answers are in "
             f"`{out}/fixes.md`. Each review lists the findings that ask for "
             f"more than the design under \"Out of scope\" in its `.md` file."]
    for stage_id, reviewer in REVIEWS:
        stage = state["stages"].get(stage_id) or {}
        findings = ((stage.get("result") or {}).get("findings")) or []
        lines += ["", f"### {reviewer} review", "",
                  f"Stage {stage_id}, status {stage.get('status')}. The "
                  f"review is in `{out}/{stage_id}.md`.", ""]
        if not findings:
            lines.append("The review had no findings.")
            continue
        lines += ["| Id | Severity | File | Finding |", "|---|---|---|---|"]
        for f in findings:
            lines.append(f"| {cell(f.get('id'))} | {cell(f.get('severity'))} "
                         f"| {cell(f.get('file', '-'))} | "
                         f"{cell(f.get('summary', '-'))} |")
    return lines
