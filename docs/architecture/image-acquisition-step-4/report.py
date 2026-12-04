# ------------------------------------------------------------------------------
#  Filename: report.py
#
#  Purpose:  Writes the step 4 report from the stage results in the runner
#            state: the exit check items of design step 4 and the harness
#            additions, the result of each required gtest case, the repeated
#            adapter runs, the compiler warnings, the repairs with their
#            tools, and the two reviews.
#
#  Usage:    import report; report.render(state, settings, out)
#
#  Copyright (C) 2026 Logan Kaising.  All rights reserved.
# ------------------------------------------------------------------------------

from __future__ import annotations

from checks import CASES, TARGET
from core.common import now, stamp

# --- Configuration ------------------------------------------------------------

# Each design exit check, its text, and the harness checks that prove it.
EXIT_ITEMS = [
    ("Step 4, check 1", "`colcon test` passes on a host with no camera and "
     "no driver. The adapter test uses its own publisher.",
     ["build", "test", "test-env", "no-driver", "adapter-cases"]),
    ("Step 4, check 2", "`ros2 pkg xml venimapping_camera` lists "
     "`sensor_msgs`", ["manifest"]),
]
# The checks that the design does not ask for, and the rule that each one
# guards.
ADDITIONS = [
    ("repeat", "Discovery timing: the adapter test passes each run in a row"),
    ("earlier-cases", "Regression: the 19 cases of steps 2 and 3"),
    ("cmake", "Section 12 CMake layout rules and the step 4 scope"),
    ("suppression", "Scope: no suppression in the new files"),
    ("export", "The install call puts the library in the export set"),
    ("warnings", "No new compiler warning"),
    ("ros-free", "Regression of step 3 check 3"),
    ("probe", "Regression of step 2 check 3"),
]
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
    baseline = state["stages"].get("baseline") or {}
    result = (build or {}).get("result") or {}
    found = {c["id"]: c for c in result.get("checks", [])}
    test_env = settings.get("test_env") or {}

    lines = [
        "# Step 4 report",
        "",
        "The runner writes this file from the results of the checks. Each "
        "check has a fixed pass rule in "
        "`docs/architecture/image-acquisition-step-4/` and "
        "`docs/architecture/image-acquisition-harness/`.",
        "",
        f"- Written: {stamp(now())}",
        f"- Run base commit: `{state['base_commit'][:11]}`",
        f"- Warning baseline stage: logs in "
        f"`{((baseline.get('result') or {}).get('log_dir', '-'))}`",
        f"- Build and test stage: {build['id'] if build else 'none'}, logs in "
        f"`{result.get('log_dir', '-')}`",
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

    lines += cases_section(result)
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
        + ", so the tests cannot reach the driver in domain 0 or another "
        "host. The design does not name a test domain.",
        f"3. `{TARGET}` must pass {settings.get('test_repeat_runs')} more "
        "runs in a row, each read from its own gtest XML, because discovery "
        "timing can make a tier 2 case pass once and fail later.",
        "4. A gtest case passes only when its result is in the gtest XML "
        f"and passed. A missing, skipped, or disabled case fails. `{TARGET}` "
        "must hold the 9 cases of the tier 2 table and no other case.",
        "5. The runner counts warnings in a full build of the package in a "
        "fresh build folder in the run folder, at the run base and after "
        "each change. Only files of the package count.",
        "6. The manifest check also requires that the `package.xml` diff "
        "adds only `<depend>sensor_msgs</depend>`. The CMake check requires "
        "that the diff only adds lines, except the "
        "`ament_export_dependencies` line.",
        "",
    ]
    return "\n".join(lines)


def row(item: str, text: str, check_id: str, found: dict) -> str:
    check = found.get(check_id)
    return (f"| {item} | {text} | {check_id} | "
            f"{verdict(check['passed'] if check else None)} | "
            f"{cell(check['detail']) if check else '-'} |")


def cases_section(result: dict) -> list[str]:
    cases = result.get("cases") or {}
    lines = ["", "## Required gtest cases", "",
             "| Target | Case | Result |", "|---|---|---|"]
    for target, names in CASES.items():
        for name in names:
            got = (cases.get(target) or {}).get(name, "missing")
            lines.append(f"| {target} | {name} | {got} |")
    extra = sorted(f"{name} {state}" for target, names in CASES.items()
                   for name, state in (cases.get(target) or {}).items()
                   if name not in names)
    if extra:
        lines += ["", "Other cases in the results: " + ", ".join(extra) + "."]
    return lines


def repeat_section(result: dict, settings: dict) -> list[str]:
    repeat = result.get("repeat") or {}
    lines = ["", "## Repeated adapter runs", ""]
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
             f"Codex and Claude reviewed the step 4 changes, each without "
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
