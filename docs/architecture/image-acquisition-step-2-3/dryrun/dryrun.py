# ------------------------------------------------------------------------------
#  Filename: dryrun.py
#
#  Purpose:  Runs the step 2-3 runner against a throwaway repository and
#            remote, with fake agents and a fake colcon. Checks the core
#            functions for warnings, gtest results, and sanitizer reports,
#            then the success path and each failure path that it can
#            simulate.
#
#  Usage:    python3 dryrun.py <empty scratch directory> [scenario ...]
#
#  Copyright (C) 2026 Logan Kaising.  All rights reserved.
# ------------------------------------------------------------------------------

from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

# --- Configuration ------------------------------------------------------------

DRYRUN_DIR = Path(__file__).resolve().parent
STEP_DIR = DRYRUN_DIR.parent
HARNESS_DIR = STEP_DIR.parent / "image-acquisition-harness"
SOURCE_ROOT = STEP_DIR.parents[2]
HARNESS = "docs/architecture/image-acquisition-step-2-3"
OUT = f"{HARNESS}/output"
PKG = "src/venimapping_camera"
ERROR_HPP = f"{PKG}/include/venimapping_camera/types/error.hpp"
DEFAULTS = ".devcontainer/colcon-defaults.yaml"
DESIGN = "docs/architecture/image-acquisition-design.md"
BRANCH = "feat/dryrun-step2-3"
TRAILER = "Step2-3"
PREFIX = ["setarch", "x86_64", "-R"]
SUCCESS_ORDER = ["baseline", "implement", "build-1", "review", "fix",
                 "build-2", "sanitize-1", "report"]

sys.dont_write_bytecode = True
sys.path.insert(0, str(HARNESS_DIR / "dryrun"))
sys.path.insert(0, str(STEP_DIR))
import sandbox  # noqa: E402
from checks import CASES, FILES  # noqa: E402
from core import build  # noqa: E402
from sandbox import (Checks, committed, drivers_left, git, interrupt,  # noqa
                     lines_of, local_head, outcomes, remote_head, run_once,
                     state_of)

ALLOWED = set(FILES)
ALL_CASES = [name for names in CASES.values() for name in names]


# --- Setup --------------------------------------------------------------------


def setup(root: Path, scenario: dict, accounts: bool = False,
          faults: dict | None = None) -> dict:
    # The run base has one warning in a header, so that a moved warning
    # must not count as new.
    error = (SOURCE_ROOT / ERROR_HPP).read_text()
    error += "// DRYRUN-WARN: a warning that the run base already has\n"
    return sandbox.setup(
        root, scenario, step=HARNESS, branch=BRANCH, trailer=TRAILER,
        sources=[(PKG, ("__pycache__", "test"))],
        stand_ins={DESIGN: "# design stand-in\n", ERROR_HPP: error,
                   DEFAULTS: (SOURCE_ROOT / DEFAULTS).read_text()},
        agent=["python3", str(DRYRUN_DIR / "fake_agent.py")],
        colcon=["python3", str(DRYRUN_DIR / "fake_colcon.py")],
        settings={"max_build_repairs": 3, "max_sanitize_repairs": 2,
                  "sanitize": {"prefix": PREFIX}},
        accounts=accounts, faults=faults)


def set_colcon(ctx: dict, **values) -> None:
    data = json.loads(ctx["scenario"].read_text())
    data.setdefault("colcon", {}).update(values)
    ctx["scenario"].write_text(json.dumps(data, indent=2))


# --- Helpers ------------------------------------------------------------------


def outside_paths(ctx: dict) -> list[str]:
    return sorted(p for p in sandbox.touched_paths(ctx)
                  if p not in ALLOWED and not p.startswith(OUT + "/"))


def trailers_ok(ctx: dict) -> tuple[bool, str]:
    """Each run commit has Step2-3 trailers and names a stage or an event."""
    base = git("rev-list", "--max-parents=0", "HEAD", cwd=ctx["work"]).strip()
    bad = []
    for commit in git("rev-list", f"{base}..HEAD", cwd=ctx["work"]).split():
        body = git("log", "-1", "--format=%B", commit, cwd=ctx["work"])
        keys = [line.split(":")[0] for line in body.splitlines()
                if line.startswith("Step")]
        staged = {f"{TRAILER}-Stage", f"{TRAILER}-Attempt",
                  f"{TRAILER}-Tool"} <= set(keys)
        if not keys or any(not k.startswith(f"{TRAILER}-") for k in keys) \
                or not (staged or keys == [f"{TRAILER}-Event"]):
            bad.append(commit[:10])
    return not bad, f"bad commits: {bad}"


def run_folder_names(ctx: dict) -> list[str]:
    return sorted(str(p.relative_to(ctx["run_dir"]))
                  for p in ctx["run_dir"].rglob("*")
                  if p.is_dir() and p.name in ("build", "install", "log"))


def common_end_checks(c: Checks, ctx: dict, name: str) -> None:
    outside = outside_paths(ctx)
    c.check(not outside,
            f"{name}: commits touch only the 13 step files and output paths",
            f"outside: {outside}")
    c.check(sandbox.one_commit_per_attempt(ctx),
            f"{name}: each stage attempt has at most one checkpoint commit")
    ok, detail = trailers_ok(ctx)
    c.check(ok, f"{name}: each run commit carries Step2-3 trailers", detail)
    c.check(not drivers_left(), f"{name}: no driver process is left")
    names = run_folder_names(ctx)
    c.check(not names,
            f"{name}: the run folder holds no folder named build, install, "
            f"or log", str(names))
    run_md = committed(ctx, f"{OUT}/RUN.md")
    c.check(run_md.startswith("# Step 2-3 run") and "## Camera" not in run_md,
            f"{name}: RUN.md names the step and has no camera section")
    status = git("status", "--porcelain", cwd=ctx["work"]).strip()
    c.check(status == "", f"{name}: the worktree is clean", status[:200])


def check_complete(c: Checks, ctx: dict, name: str, code: int) -> dict:
    state = state_of(ctx)
    c.check(code == 0 and state["status"] == "complete"
            and state.get("final_push") == "verified"
            and remote_head(ctx) == local_head(ctx),
            f"{name}: the run completes and the remote has the final commit",
            f"exit {code}, status {state['status']}")
    return state


def failed_ids(state: dict, stage: str) -> list[str]:
    return [x["id"] for x in state["stages"][stage]["result"]["checks"]
            if not x["passed"]]


def colcon_calls(ctx: dict) -> list[dict]:
    return [json.loads(line) for line in lines_of(ctx, "colcon.log")]


# --- Core function checks -----------------------------------------------------


def units_scenario(root: Path, c: Checks) -> None:
    root.mkdir(parents=True)
    src = root / "src" / "pkg"
    output = "\n".join([
        f"{src}/a.hpp:10:5: warning: unused parameter 'x' [-Wunused-parameter]",
        f"{src}/a.hpp:10:5: warning: unused parameter 'x' [-Wunused-parameter]",
        f"{src}/b.cpp:3:1: warning: extra ';' [-Wpedantic]",
        "/opt/vendor/gtest-all.cc:1:1: warning: vendor [-Wpedantic]",
        f"{src}/c.cpp:4:2: error: not a warning",
        "[ 50%] Building CXX object CMakeFiles/x.dir/b.cpp.o",
    ])
    found = build.parse_warnings(output, src)
    c.check([(w["file"], w["line"], w["flag"]) for w in found]
            == [("a.hpp", 10, "-Wunused-parameter"), ("b.cpp", 3, "-Wpedantic"),
                ("/opt/vendor/gtest-all.cc", 1, "-Wpedantic")],
            "units: the warning parser reads GCC lines once each, with "
            "package paths relative", json.dumps(found)[:200])
    moved = [dict(found[0], line=14), found[1]]
    c.check(build.new_warnings(found[:2], moved) == [],
            "units: a warning that only moved is not new")
    extra = moved + [dict(found[1], line=9)]
    c.check(build.new_warnings(found[:2], extra) == [extra[2]],
            "units: a second copy of an old warning is new")
    xml = root / "t.gtest.xml"
    xml.write_text(
        '<testsuites><testsuite name="S">'
        '<testcase name="Ok" status="run" result="completed" '
        'classname="pkg.S"/>'
        '<testcase name="Bad" status="run" result="completed" '
        'classname="pkg.S"><failure message="x"/></testcase>'
        '<testcase name="Skip" status="run" result="skipped" '
        'classname="pkg.S"><skipped/></testcase>'
        '<testcase name="Off" status="notrun" result="suppressed" '
        'classname="pkg.S"/></testsuite></testsuites>')
    results = build.gtest_results(xml, "pkg")
    c.check(results == {"S.Ok": "passed", "S.Bad": "failed",
                        "S.Skip": "skipped", "S.Off": "disabled"},
            "units: the gtest reader gives each case result without the "
            "package prefix", json.dumps(results))
    ok, detail = build.case_check(results, ["S.Ok", "S.Gone", "S.Skip"])
    c.check(not ok and "S.Gone missing" in detail and "S.Skip skipped"
            in detail and "S.Ok" not in detail,
            "units: the case check fails on a missing or skipped case and "
            "names it", detail)
    c.check(build.gtest_results(root / "none.xml", "pkg") == {}
            and not build.case_check({}, ["S.Ok"])[0],
            "units: a missing result file fails each required case")
    reports = build.sanitizer_reports("\n".join([
        "[ RUN      ] F.A", "[       OK ] F.A (0 ms)", "[ RUN      ] F.B",
        "WARNING: ThreadSanitizer: data race (pid=1)",
        "[       OK ] F.B (1 ms)",
        "WARNING: ThreadSanitizer: thread leak (pid=1)"]))
    c.check(reports == {"F.B": ["WARNING: ThreadSanitizer: data race "
                                "(pid=1)"],
                        "outside a case": ["WARNING: ThreadSanitizer: thread "
                                           "leak (pid=1)"]},
            "units: a sanitizer report counts for the case that was running",
            json.dumps(reports))
    defaults = root / "defaults.yaml"
    defaults.write_text("build:\n  cmake-args:\n    - -DA=ON\n")
    args = build.colcon_cmake_args({**os.environ,
                                    "COLCON_DEFAULTS_FILE": str(defaults)})
    c.check(args == ["-DA=ON"]
            and build.colcon_cmake_args({"PATH": os.environ["PATH"]}) == [],
            "units: the cmake arguments come from the colcon defaults file",
            str(args))


# --- Scenarios ----------------------------------------------------------------


def success_scenario(root: Path, c: Checks) -> None:
    ctx = setup(root, {}, accounts=True)
    name = "success"
    code = run_once(ctx, "run1 (the success path)")
    state = check_complete(c, ctx, name, code)
    c.check(state["order"] == SUCCESS_ORDER
            and all(state["stages"][s]["status"] == "done"
                    for s in SUCCESS_ORDER),
            "success: the stages run in the pipeline order",
            " ".join(state["order"]))
    base = state["stages"]["baseline"]["result"]["warnings"]
    c.check(len(base) == 1 and base[0]["file"].endswith("error.hpp"),
            "success: the baseline counts the run base warning once",
            json.dumps(base)[:160])
    build1 = state["stages"]["build-1"]["result"]
    ids = [x["id"] for x in build1["checks"]]
    c.check(build1["passed"] and ids == ["S2.1", "T1", "S2.1w", "S2.2",
                                         "S3.2", "S2.3", "S3.1", "S3.3"],
            "success: build-1 runs each build exit check and passes",
            " ".join(ids))
    moved = build1["warnings"][0]["line"] != base[0]["line"]
    c.check(moved and "no new warning" in build1["checks"][2]["detail"],
            "success: a warning that moved and a vendor warning are not new",
            build1["checks"][2]["detail"])
    cases = state["stages"]["build-2"]["result"]["cases"]
    c.check(all(cases.get(n) == "passed" for n in ALL_CASES)
            and len(ALL_CASES) == 19,
            "success: each of the 19 required cases passed in the build")
    tsan = state["stages"]["sanitize-1"]["result"]
    c.check(tsan["passed"] and all(tsan["cases"].get(n) == "passed"
                                   for n in CASES["test_frame_fanout"]),
            "success: each Fanout case passed under ThreadSanitizer",
            tsan["detail"][:160])
    calls = colcon_calls(ctx)
    tsan_build = [x for x in calls if x["command"] == "build" and any(
        "-fsanitize=thread" in a for a in x["args"])]
    tsan_test = [x for x in calls if x["command"] == "test"
                 and "--ctest-args" in x["args"]]
    c.check(len(tsan_build) == 1 and "-DCMAKE_EXPORT_COMPILE_COMMANDS=ON"
            in tsan_build[0]["args"] and "-DBUILD_TESTING=ON"
            in tsan_build[0]["args"],
            "success: the sanitizer build keeps the colcon default cmake "
            "arguments and adds its own", str(tsan_build[:1])[:200])
    c.check(len(tsan_test) == 1 and tsan_test[0]["no_randomize"]
            and not any(x["no_randomize"] for x in calls
                        if x not in tsan_test),
            "success: only the sanitizer test runs under setarch -R")
    bases = [x["args"][x["args"].index("--build-base") + 1] for x in calls
             if "--build-base" in x["args"]]
    c.check(bases and all(b.startswith(str(ctx["run_dir"])) for b in bases),
            "success: the warning and sanitizer builds use the run folder",
            str(bases))
    report = committed(ctx, f"{OUT}/report.md")
    rows = [line for line in report.splitlines()
            if line.startswith("| Step ") and "| PASS |" in line]
    c.check(len(rows) == 11 and report.count("| passed |") == 19
            and "| missing |" not in report,
            "success: the report shows each exit check and each case as "
            "passed", f"{len(rows)} PASS rows")
    prompt = (ctx["state"] / "implement.prompt.md").read_text()
    c.check("Do not start a camera driver, a ROS launch, a ROS node" in prompt
            and "Do not run `colcon`" in prompt
            and "Rules for the camera" not in prompt
            and DESIGN in prompt
            and all(n in prompt for n in ALL_CASES)
            and "export_${PROJECT_NAME}" in prompt,
            "success: the implement prompt has the rules, the design path, "
            "the CMake rules, and the 19 cases")
    review = (ctx["state"] / "review.prompt.md").read_text()
    c.check(f"diff {state['base_commit']}..HEAD -- src/venimapping_camera"
            in review, "success: the review prompt diffs from the run base")
    stages = [line.split() for line in lines_of(ctx, "agents.log")]
    c.check(stages and all(x[2] == x[5] for x in stages),
            "success: each agent gets its stage id in STEP2_3_STAGE",
            str(stages))
    common_end_checks(c, ctx, name)


def bug_scenario(root: Path, c: Checks, name: str, bugs: list[str],
                 failing: list[str], words: list[str],
                 order_prefix: list[str]) -> None:
    ctx = setup(root, {"stages": {"implement": {"bugs": bugs}}})
    code = run_once(ctx, f"run1 (implement with {', '.join(bugs)})")
    state = check_complete(c, ctx, name, code)
    stage = order_prefix[order_prefix.index("repair-1") - 1]
    result = state["stages"][stage]["result"]
    c.check(result["passed"] is False and failed_ids(state, stage) == failing
            and result["repairable"]
            and all(w in result["detail"] for w in words),
            f"{name}: {stage} fails only {', '.join(failing)} and names the "
            f"cause", result["detail"][:200])
    c.check(state["order"][:len(order_prefix)] == order_prefix,
            f"{name}: the failure adds the repair stages",
            " ".join(state["order"]))
    prompt = (ctx["state"] / "repair-1.prompt.md").read_text()
    c.check(all(w in prompt for w in words)
            and f"{OUT}/{result['log_dir'].split('/')[-2]}/" in prompt,
            f"{name}: the repair prompt carries the failure and the logs")
    log = committed(ctx, f"{result['log_dir']}/commands.log")
    c.check(any(w in log for w in words),
            f"{name}: the failing stage log is committed")
    common_end_checks(c, ctx, name)


def gtestfail_scenario(root: Path, c: Checks) -> None:
    bug_scenario(root, c, "gtestfail", ["fail:Fanout.DropOldest"],
                 ["T1", "S3.2"], ["Fanout.DropOldest failed"],
                 ["baseline", "implement", "build-1", "repair-1", "build-3",
                  "review"])


def missing_scenario(root: Path, c: Checks) -> None:
    bug_scenario(root, c, "missing",
                 ["missing:Fanout.SourceGone",
                  "skip:ImageFrame.CopySharesOwner"],
                 ["S3.2"], ["Fanout.SourceGone missing",
                            "ImageFrame.CopySharesOwner skipped"],
                 ["baseline", "implement", "build-1", "repair-1", "build-3",
                  "review"])


def race_scenario(root: Path, c: Checks) -> None:
    bug_scenario(root, c, "race", ["race:Fanout.CloseWakesTake"],
                 ["S3.4"], ["Fanout.CloseWakesTake", "data race"],
                 ["baseline", "implement", "build-1", "review", "fix",
                  "build-2", "sanitize-1", "repair-1", "build-3",
                  "sanitize-2", "report"])


def warning_scenario(root: Path, c: Checks) -> None:
    bug_scenario(root, c, "warning", ["warn"], ["S2.1w"],
                 ["new compiler warnings (1)", "unused variable 'spare'",
                  "frame_fanout.cpp"],
                 ["baseline", "implement", "build-1", "repair-1", "build-3",
                  "review"])


def grep_scenario(root: Path, c: Checks) -> None:
    bug_scenario(root, c, "grep", ["rclcpp"], ["S3.3"],
                 ["image_frame.hpp", "rclcpp/time.hpp"],
                 ["baseline", "implement", "build-1", "repair-1", "build-3",
                  "review"])


def forbidden_scenario(root: Path, c: Checks) -> None:
    ctx = setup(root, {"stages": {"implement": {
        "attempts": ["forbidden", "ok"]}}})
    code = run_once(ctx, "run1 (a task writes forbidden paths)")
    state = state_of(ctx)
    run_md = committed(ctx, f"{OUT}/RUN.md")
    c.check(code == 2 and state["stages"]["implement"]["status"] == "failed"
            and f"unexpected output {PKG}/package.xml" in run_md
            and f"unexpected output {PKG}/src/camera_gateway_probe.cpp"
            in run_md,
            "forbidden: a write of package.xml or the probe stops the run",
            f"exit {code}")
    c.check(not committed(ctx, f"{PKG}/src/image_frame.cpp")
            and "forbidden" not in committed(ctx, f"{PKG}/package.xml"),
            "forbidden: nothing from the stopped stage is imported")
    code = run_once(ctx, "run2 (resume after the stop)")
    state = check_complete(c, ctx, "forbidden", code)
    c.check(outcomes(state, "implement") == ["error", "ok"],
            "forbidden: the resume runs the stage again",
            str(outcomes(state, "implement")))
    common_end_checks(c, ctx, "forbidden")


def interrupt_scenario(root: Path, c: Checks) -> None:
    ctx = setup(root, {"stages": {"implement": {"attempts": [
        "sleep:60", "quota-epoch:2", "quota-epoch:4", "ok"]}}},
        accounts=True)
    name = "interrupt"
    code, orphan = interrupt(ctx, "run0 (Ctrl-C while implement runs)",
                             "implement.sleeping", signal.SIGINT)
    state = state_of(ctx)
    orphan = int(orphan)
    c.check(code != 0 and state["stages"]["implement"]["status"] == "running"
            and Path(f"/proc/{orphan}").exists(),
            "interrupt: Ctrl-C stops the runner and leaves its agent behind",
            f"exit {code}, agent {orphan}")
    code = run_once(ctx, "run1 (resume, quota on both accounts)")
    state = check_complete(c, ctx, name, code)
    c.check(not Path(f"/proc/{orphan}").exists(),
            "interrupt: the resume stops the old agent")
    attempts = state["stages"]["implement"]["attempts"]
    c.check([a["outcome"] for a in attempts]
            == ["interrupted", "quota", "quota", "ok"]
            and [a["account"] for a in attempts]
            == ["personal", "work", "personal", "work"],
            "interrupt: the stage runs again and each quota pause moves to "
            "the other account",
            " ".join(f"{a['outcome']}/{a['account']}" for a in attempts))
    c.check(attempts[1]["resume_at"] <= attempts[3]["started"]
            < attempts[2]["resume_at"],
            "interrupt: with both accounts paused the stage waits for the "
            "earliest reset")
    events = git("log", f"--format=%(trailers:key={TRAILER}-Event,valueonly)",
                 cwd=ctx["work"]).split()
    c.check(events.count("run-record") >= 2 and "run-complete" in events,
            "interrupt: each quota pause is recorded in a RUN.md commit",
            str(events))
    common_end_checks(c, ctx, name)


def exhaust_scenario(root: Path, c: Checks) -> None:
    bugs = {"bugs": ["build_error"]}
    ctx = setup(root, {"stages": {"implement": bugs, "repair-1": bugs,
                                  "repair-2": bugs, "repair-3": bugs}})
    code = run_once(ctx, "run1 (each build fails)")
    state = state_of(ctx)
    c.check(code == 2 and state["repairs"]["build"] == 3
            and state["order"][:9] == ["baseline", "implement", "build-1",
                                       "repair-1", "build-3", "repair-2",
                                       "build-4", "repair-3", "build-5"]
            and state["stages"]["build-5"]["status"] == "failed",
            "exhaust: three repairs run, then the fourth build failure stops",
            " ".join(state["order"]))
    c.check("the 3 repair rounds are used" in state["stop_reason"]
            and "The package does not compile" in state["stop_action"]
            and "max_build_repairs" in state["stop_action"],
            "exhaust: the stop names the used repairs and gives a hint",
            state["stop_reason"][:160])
    c.check(failed_ids(state, "build-5") == ["S2.1"]
            and "S3.1" in [x["id"] for x in
                           state["stages"]["build-5"]["result"]["checks"]],
            "exhaust: a failed build still runs the source checks")
    common_end_checks(c, ctx, "exhaust")


def nochange_scenario(root: Path, c: Checks) -> None:
    ctx = setup(root, {"stages": {
        "implement": {"bugs": ["fail:Fanout.DropOldest"]},
        "repair-1": {"attempts": ["nochange"]}}})
    code = run_once(ctx, "run1 (the repair changes no file)")
    state = state_of(ctx)
    c.check(code == 2 and "changed no file" in state["stop_reason"]
            and state["stages"]["repair-1"]["status"] == "done",
            "nochange: a repair with no change stops the run", f"exit {code}")
    common_end_checks(c, ctx, "nochange")


def tsanfatal_scenario(root: Path, c: Checks) -> None:
    ctx = setup(root, {"colcon": {"tsan_fatal": True}})
    code = run_once(ctx, "run1 (ThreadSanitizer cannot start)")
    state = state_of(ctx)
    c.check(code == 2 and state["stages"]["sanitize-1"]["status"] == "failed"
            and "repair-1" not in state["order"]
            and "a file change cannot fix it" in state["stop_reason"]
            and "unexpected memory mapping" in state["stop_reason"],
            "tsanfatal: a sanitizer that cannot start stops with no repair",
            state.get("stop_reason", "")[:160])
    c.check("ThreadSanitizer runtime cannot start" in state["stop_action"]
            and "sanitize.prefix" in state["stop_action"],
            "tsanfatal: the stop says what to check",
            state["stop_action"][:160])
    set_colcon(ctx, tsan_fatal=False)
    code = run_once(ctx, "run2 (resume)")
    state = check_complete(c, ctx, "tsanfatal", code)
    c.check(outcomes(state, "sanitize-1") == ["ok", "ok"]
            and state["stages"]["sanitize-1"]["result"]["passed"],
            "tsanfatal: the resume runs the sanitize stage again")
    common_end_checks(c, ctx, "tsanfatal")


def decoy_scenario(root: Path, c: Checks) -> None:
    ctx = setup(root, {"stages": {"fix": {"attempts": ["decoy", "ok"]}}})
    code = run_once(ctx, "run1 (an agent starts a driver)")
    state = state_of(ctx)
    decoy = int((ctx["state"] / "decoy.pid").read_text())
    c.check(code == 2 and Path(f"/proc/{decoy}").exists()
            and "camera driver is running after the agent task"
            in state["stop_reason"],
            "decoy: without a camera section a driver after a task stops "
            "the run", f"exit {code}")
    os.kill(decoy, signal.SIGTERM)
    time.sleep(0.5)
    code = run_once(ctx, "run2 (resume)")
    check_complete(c, ctx, "decoy", code)
    common_end_checks(c, ctx, "decoy")


SCENARIOS = {
    "units": units_scenario, "success": success_scenario,
    "gtestfail": gtestfail_scenario, "missing": missing_scenario,
    "race": race_scenario, "warning": warning_scenario,
    "grep": grep_scenario, "forbidden": forbidden_scenario,
    "interrupt": interrupt_scenario, "exhaust": exhaust_scenario,
    "nochange": nochange_scenario, "tsanfatal": tsanfatal_scenario,
    "decoy": decoy_scenario,
}


def main() -> int:
    return sandbox.main(SCENARIOS, sys.argv)


if __name__ == "__main__":
    sys.exit(main())
