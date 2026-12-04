# ------------------------------------------------------------------------------
#  Filename: dryrun.py
#
#  Purpose:  Runs the step 4 runner against a throwaway repository and
#            remote, with fake agents, a fake colcon, and a fake ros2. The
#            package source comes from a fixed commit, so the dry run does
#            not depend on the step 4 files in the working tree. Checks the
#            step 4 check functions and the core additions, then the success
#            path and each failure path that it can simulate.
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
HARNESS = "docs/architecture/image-acquisition-step-4"
OUT = f"{HARNESS}/output"
PKG = "src/venimapping_camera"
ERROR_HPP = f"{PKG}/include/venimapping_camera/types/error.hpp"
CPP = f"{PKG}/src/vimbax_frame_source.cpp"
DEFAULTS = ".devcontainer/colcon-defaults.yaml"
DESIGN = "docs/architecture/image-acquisition-design.md"
BRANCH = "feat/dryrun-step4"
TRAILER = "Step4"
# The package source of the dry run: the merge of steps 2 and 3, before
# step 4. The step 4 files of a later working tree do not reach the run base.
SOURCE_COMMIT = "99c5929"
TEST_ENV = {"ROS_DOMAIN_ID": "42", "ROS_AUTOMATIC_DISCOVERY_RANGE": "LOCALHOST"}
SUCCESS_ORDER = ["baseline", "implement", "build-1", "review-codex",
                 "review-claude", "fix", "build-2", "report"]
CHECK_IDS = ["test-env", "build", "test", "no-driver", "adapter-cases",
             "earlier-cases", "repeat", "manifest", "cmake", "suppression",
             "export", "warnings", "ros-free", "probe"]
REPAIRED = ["baseline", "implement", "build-1", "repair-1", "build-3",
            "review-codex"]

sys.dont_write_bytecode = True
sys.path.insert(0, str(HARNESS_DIR / "dryrun"))
sys.path.insert(0, str(STEP_DIR))
sys.path.insert(0, str(DRYRUN_DIR))
import sandbox  # noqa: E402, I001
import checks  # noqa: E402
import fake_agent  # noqa: E402
import step as step4  # noqa: E402
from checks import ADAPTER_CASES, CASES, FILES  # noqa: E402
from core import review  # noqa: E402
from core import state as run_state  # noqa: E402
from core.common import apply_test_env  # noqa: E402
from sandbox import (Checks, committed, drivers_left, git, interrupt,  # noqa
                     lines_of, local_head, outcomes, remote_head, run_once,
                     state_of)

ALLOWED = set(FILES)
ALL_CASES = [name for names in CASES.values() for name in names]


# --- Setup --------------------------------------------------------------------


def setup(root: Path, scenario: dict, faults: dict | None = None) -> dict:
    # The run base has one warning in a header, so that a moved warning
    # must not count as new.
    error = git("show", f"{SOURCE_COMMIT}:{ERROR_HPP}", cwd=SOURCE_ROOT)
    error += "// DRYRUN-WARN: a warning that the run base already has\n"
    ctx = sandbox.setup(
        root, scenario, step=HARNESS, branch=BRANCH, trailer=TRAILER,
        sources=[(PKG, ("__pycache__",), SOURCE_COMMIT)],
        stand_ins={DESIGN: "# design stand-in\n", ERROR_HPP: error,
                   DEFAULTS: (SOURCE_ROOT / DEFAULTS).read_text()},
        agent=["python3", str(DRYRUN_DIR / "fake_agent.py")],
        colcon=["python3", str(DRYRUN_DIR / "fake_colcon.py")],
        settings={"max_build_repairs": 3, "test_repeat_runs": 5,
                  "test_env": dict(TEST_ENV)},
        accounts=True, faults=faults)
    # The fake ros2 of step 4 comes before the generic fake ros2.
    bin_dir = root / "step4-bin"
    bin_dir.mkdir()
    (bin_dir / "ros2").write_text(
        sandbox.TOOL_WRAPPER.format(script=DRYRUN_DIR / "fake_ros2.py"))
    (bin_dir / "ros2").chmod(0o755)
    update_settings(ctx, env_path_prepend=[str(bin_dir)])
    return ctx


def update_settings(ctx: dict, drop: tuple[str, ...] = (), **values) -> None:
    data = json.loads(ctx["settings"].read_text())
    data.update(values)
    for key in drop:
        data.pop(key, None)
    ctx["settings"].write_text(json.dumps(data, indent=2))


def update_scenario(ctx: dict, part: str, **values) -> None:
    data = json.loads(ctx["scenario"].read_text())
    data.setdefault(part, {}).update(values)
    ctx["scenario"].write_text(json.dumps(data, indent=2))


# --- Helpers ------------------------------------------------------------------


def outside_paths(ctx: dict) -> list[str]:
    return sorted(p for p in sandbox.touched_paths(ctx)
                  if p not in ALLOWED and not p.startswith(OUT + "/"))


def commits(ctx: dict) -> list[dict]:
    """Returns the subject and the trailers of each run commit, newest
    first."""
    base = git("rev-list", "--max-parents=0", "HEAD", cwd=ctx["work"]).strip()
    found = []
    for commit in git("rev-list", f"{base}..HEAD", cwd=ctx["work"]).split():
        body = git("log", "-1", "--format=%B", commit, cwd=ctx["work"])
        lines = body.strip().splitlines()
        trailers = dict(line.split(": ", 1) for line in lines[1:]
                        if line.startswith("Step"))
        found.append({"commit": commit, "subject": lines[0],
                      "trailers": trailers})
    return found


def trailers_ok(ctx: dict) -> tuple[bool, str]:
    """Each run commit has Step4 trailers and names a stage or an event."""
    bad = []
    for item in commits(ctx):
        keys = list(item["trailers"])
        staged = {f"{TRAILER}-Stage", f"{TRAILER}-Attempt",
                  f"{TRAILER}-Tool"} <= set(keys)
        if not keys or any(not k.startswith(f"{TRAILER}-") for k in keys) \
                or not (staged or keys == [f"{TRAILER}-Event"]):
            bad.append(item["commit"][:10])
    return not bad, f"bad commits: {bad}"


def stage_commit(ctx: dict, stage: str) -> dict:
    """Returns the trailers of the newest commit of a stage."""
    return next((c["trailers"] for c in commits(ctx)
                 if c["trailers"].get(f"{TRAILER}-Stage") == stage), {})


def tool_of(ctx: dict, stage: str) -> str:
    trailers = stage_commit(ctx, stage)
    tool = trailers.get(f"{TRAILER}-Tool", "?")
    account = trailers.get(f"{TRAILER}-Account")
    return f"{tool}/{account}" if account else tool


def run_folder_names(ctx: dict) -> list[str]:
    return sorted(str(p.relative_to(ctx["run_dir"]))
                  for p in ctx["run_dir"].rglob("*")
                  if p.is_dir() and p.name in ("build", "install", "log"))


def common_end_checks(c: Checks, ctx: dict, name: str) -> None:
    outside = outside_paths(ctx)
    c.check(not outside,
            f"{name}: commits touch only the 5 step 4 files and output paths",
            f"outside: {outside}")
    c.check(sandbox.one_commit_per_attempt(ctx),
            f"{name}: each stage attempt has at most one checkpoint commit")
    ok, detail = trailers_ok(ctx)
    c.check(ok, f"{name}: each run commit carries Step4 trailers", detail)
    c.check(not drivers_left(), f"{name}: no driver process is left")
    names = run_folder_names(ctx)
    c.check(not names,
            f"{name}: the run folder holds no folder named build, install, "
            f"or log", str(names))
    run_md = committed(ctx, f"{OUT}/RUN.md")
    c.check(run_md.startswith("# Step 4 run") and "## Camera" not in run_md,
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


def agent_lines(ctx: dict) -> list[list[str]]:
    return [line.split() for line in lines_of(ctx, "agents.log")]


# --- Unit checks --------------------------------------------------------------


def units_scenario(root: Path, c: Checks) -> None:
    root.mkdir(parents=True)
    base = git("show", f"{SOURCE_COMMIT}:{checks.CMAKE}", cwd=SOURCE_ROOT)

    def removed(text: str) -> list[str]:
        old, new = base.splitlines(), text.splitlines()
        return [line for line in old if line not in new]

    def problems(bugs: list[str], edit=None) -> list[str]:
        text = fake_agent.cmake(base, bugs)
        if edit:
            text = edit(text)
        return checks.cmake_problems(base, text, removed(text))

    at_base = checks.cmake_problems(base, base, [])
    c.check(any("new labeled blocks are []" in p for p in at_base)
            and any("no install(TARGETS" in p for p in at_base)
            and any("ament_export_dependencies names" in p for p in at_base),
            "units: the CMake check of the real run base file names the "
            "missing step 4 block, install call, and export dependency",
            "; ".join(at_base)[:300])
    good = problems([])
    c.check(good == [], "units: a step 4 block that follows each section 12 "
            "rule passes the CMake check on the real run base file",
            "; ".join(good)[:300])
    shared = problems(["shared_install"])
    c.check(any("the shared install(TARGETS venimapping_camera_gateway_api "
                "venimapping_camera_vimbax_gateway ...) call changed" in p
                for p in shared),
            "units: an edit of the shared install call fails and names it",
            "; ".join(shared)[:300])
    link = problems([], lambda t: t.replace(
        "  rclcpp::rclcpp\n  ${sensor_msgs_TARGETS})",
        "  rclcpp::rclcpp\n  cv_bridge::cv_bridge\n  ${sensor_msgs_TARGETS})"))
    c.check(any("links" in p and "cv_bridge" in p for p in link),
            "units: a link to a library outside the design fails",
            "; ".join(link)[:300])
    outside = problems([], lambda t: t.replace(
        "if(BUILD_TESTING)\n  ament_add_gtest(test_vimbax_frame_source",
        "if(NOT WIN32)\n  ament_add_gtest(test_vimbax_frame_source"))
    c.check(any("is not inside an if(BUILD_TESTING)" in p for p in outside),
            "units: the test target outside if(BUILD_TESTING) fails",
            "; ".join(outside)[:300])
    header = problems([], lambda t: t.replace(
        "#  Purpose:  Builds the ROS-free gateway API",
        "#  Purpose:  Builds the gateway API"))
    c.check(any("changes or removes lines other than" in p for p in header),
            "units: a changed line other than ament_export_dependencies "
            "fails", "; ".join(header)[:300])
    found = problems([], lambda t: t.replace(
        "find_package(sensor_msgs REQUIRED)\n",
        "find_package(sensor_msgs REQUIRED)\nfind_package(std_msgs REQUIRED)\n"))
    c.check(any("new find_package calls are ['sensor_msgs', 'std_msgs']" in p
                for p in found),
            "units: a second new find_package fails", "; ".join(found)[:300])
    public = problems([], lambda t: t.replace(
        f"target_include_directories({checks.LIBRARY} PRIVATE",
        f"target_include_directories({checks.LIBRARY} PUBLIC"))
    c.check(any("PRIVATE include path" in p for p in public),
            "units: a public src/ include path fails", "; ".join(public)[:300])

    hits = []
    for line in ["int x = 1;  // NOLINT", "#pragma GCC diagnostic ignored "
                 "\"-Wshadow\"", "TEST(Adapter, DISABLED_TopicName) {}",
                 "  GTEST_SKIP() << \"no rmw\";", "#pragma once",
                 "#pragma GCC diagnostic push"]:
        hits.append(any(p.search(line) for p, _ in checks.SUPPRESSIONS))
    c.check(hits == [True, True, True, True, False, False],
            "units: the suppression check finds NOLINT, an ignored warning, "
            "a disabled and a skipped test, and not #pragma once", str(hits))

    shell_env = apply_test_env({"PATH": "/bin"}, {"test_env": TEST_ENV})
    plain = apply_test_env({"PATH": "/bin"}, {})
    c.check(shell_env == {"PATH": "/bin", **TEST_ENV} and plain == {"PATH": "/bin"},
            "units: the test environment adds the test_env variables, and "
            "a settings file without the key changes nothing")

    def env_check(env: dict, settings: dict) -> tuple:
        ctx = checks.Context(
            worktree=root, base="", shell=sandbox_shell(root, env),
            log_dir=root, colcon=[], timeout_s=1, run_dir=root, baseline=[],
            settings=settings, ros_env=lambda: env, install=root)
        return checks.check_test_env(ctx)
    good_env = env_check({**TEST_ENV}, {"test_env": TEST_ENV})
    zero = env_check({**TEST_ENV, "ROS_DOMAIN_ID": "0"},
                     {"test_env": {**TEST_ENV, "ROS_DOMAIN_ID": "0"}})
    subnet = env_check({"ROS_DOMAIN_ID": "42"}, {})
    c.check(good_env[0] and not zero[0] and zero[2] is False
            and not subnet[0] and "LOCALHOST" in subnet[1],
            "units: the test environment check needs a domain other than 0 "
            "and the LOCALHOST range, and a file change cannot fix it",
            f"{zero[1][:120]} | {subnet[1][:120]}")

    path = root / "review-claude.json"
    attempt: dict = {}
    path.write_text(json.dumps({"findings": [
        {"id": "c1", "severity": "minor"}, {"id": "3", "severity": "major"},
        {"id": "x2", "severity": "minor"}]}))
    found_problems = review.check_review(path, attempt, "c")
    plain_problems = review.check_review(path, {})
    c.check(found_problems == ["finding id 3 is not c and a number",
                               "finding id x2 is not c and a number"]
            and plain_problems == [],
            "units: a review with an id prefix fails each id without it, "
            "and a review without one does not", str(found_problems))
    kinds = step4.KINDS
    state = run_state.new("base", kinds, step4.PIPELINE, step4.STEP.repairs)
    state["stages"]["review-codex"]["result"] = {"findings": [{"id": "x1"}]}
    state["stages"]["review-claude"]["result"] = {"findings": [{"id": "c1"}]}
    fixes = root / "fixes.md"
    fixes.write_text("- x1: Fixed.\n")
    c.check([f["id"] for f in review.findings(state, kinds)] == ["x1", "c1"]
            and review.findings(state) == []
            and review.check_fixes(fixes, state, kinds)
            == ["fixes.md has no entry for c1"],
            "units: the findings of both reviews need an answer, and a step "
            "without review kinds reads only the stage named review")
    tools = [state["stages"][run_state.add_stage(
        state, kinds, "repair", {}, len(state["order"]))]["tool"]
        for _ in range(3)]
    c.check(tools == ["claude", "codex", "claude"],
            "units: the repair tool cycle gives Claude, Codex, Claude over "
            "the run", str(tools))

    copy = root / "copy"
    sandbox.copy_source(PKG, ("__pycache__",), copy, SOURCE_COMMIT)
    fanout = f"{PKG}/src/frame_support/frame_fanout.cpp"
    c.check((copy / fanout).read_text()
            == git("show", f"{SOURCE_COMMIT}:{fanout}", cwd=SOURCE_ROOT)
            and not any((copy / rel).exists() for rel in checks.NEW_FILES)
            and "sensor_msgs" not in (copy / checks.PACKAGE_XML).read_text(),
            "units: the dry run source comes from the fixed commit, without "
            "step 4 files")


def sandbox_shell(root: Path, env: dict):
    from core.build import Shell
    return Shell(env, root / "shell", root / "shell" / "commands.log")


# --- Scenarios ----------------------------------------------------------------


def success_scenario(root: Path, c: Checks) -> None:
    ctx = setup(root, {})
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
    for stage in ("build-1", "build-2"):
        result = state["stages"][stage]["result"]
        ids = [x["id"] for x in result["checks"]]
        c.check(result["passed"] and ids == CHECK_IDS,
                f"success: {stage} runs each check in order and passes",
                " ".join(ids))
    cases = state["stages"]["build-2"]["result"]["cases"]
    c.check(all(cases[t].get(n) == "passed" for t, names in CASES.items()
                for n in names) and len(ALL_CASES) == 28,
            "success: each of the 9 adapter cases and the 19 earlier cases "
            "passed")
    repeat = state["stages"]["build-2"]["result"]["repeat"]
    logs = state["stages"]["build-2"]["result"]["log_dir"]
    kept = [committed(ctx, f"{logs}/repeat/test_vimbax_frame_source.run{n}"
                      f".gtest.xml") for n in range(1, 6)]
    c.check(len(repeat["runs"]) == 5 and repeat["failed_run"] is None
            and all("TransportLostPresent" in k for k in kept),
            "success: the adapter test runs 5 more times, and the XML of "
            "each run is committed")
    calls = colcon_calls(ctx)
    repeats = [x for x in calls if x["command"] == "test"
               and "--ctest-args" in x["args"]]
    c.check(len(repeats) == 10 and all(
        x["args"][x["args"].index("-R") + 1] == "^test_vimbax_frame_source$"
        for x in repeats),
            "success: each repeated run is its own colcon test of the one "
            "target", str(len(repeats)))
    expected = {"implement": "claude/personal", "review-codex": "codex",
                "review-claude": "claude/work", "fix": "claude/personal"}
    got = {s: tool_of(ctx, s) for s in expected}
    c.check(got == expected,
            "success: the Step4-Tool and Step4-Account trailers show "
            "implement on personal, review-codex on Codex, review-claude on "
            "work, and fix on personal", str(got))
    c.check(state["stages"]["build-2"]["result"]["depends"]
            == ["rclcpp", "vimbax_camera_msgs", "sensor_msgs"],
            "success: ros2 pkg xml lists sensor_msgs from the installed "
            "manifest")
    report = committed(ctx, f"{OUT}/report.md")
    rows = [line for line in report.splitlines()
            if line.startswith("| Step 4, check") and "| PASS |" in line]
    c.check(len(rows) == 6 and report.count("| passed |") == 28
            and "| missing |" not in report and "| FAIL |" not in report
            and "### Codex review" in report and "### Claude review" in report,
            "success: the report shows each exit check, each addition, each "
            "case, and both reviews", f"{len(rows)} PASS rows")
    run_md = committed(ctx, f"{OUT}/RUN.md")
    c.check("| review-codex | codex | done |" in run_md
            and "| review-claude | claude | done |" in run_md,
            "success: RUN.md lists both reviews with their tools")

    prompt = (ctx["state"] / "implement.prompt.md").read_text()
    c.check("Do not start a camera driver, a ROS launch, a ROS node" in prompt
            and "Do not run `colcon`" in prompt
            and "Rules for the camera" not in prompt
            and DESIGN in prompt
            and all(n in prompt for n in ADAPTER_CASES)
            and "export_${PROJECT_NAME}" in prompt
            and "subscription_base.cpp:162-166" in prompt
            and "subscription_base.cpp:277-288" in prompt
            and "Do not set `ROS_DOMAIN_ID`" in prompt
            and "Deferred scope" in prompt
            and "vimbax_camera_gateway.cpp" in prompt,
            "success: the implement prompt has the rules, the design path, "
            "the CMake rules, the 9 cases, the rclcpp facts, the test "
            "environment rule, the scope, and the reference code")
    codex = (ctx["state"] / "review-codex.prompt.md").read_text()
    claude = (ctx["state"] / "review-claude.prompt.md").read_text()
    c.check(f"diff {state['base_commit']}..HEAD -- src/venimapping_camera"
            in codex and "You are Codex" in codex and "ids x1, x2" in codex
            and "You are Claude" in claude and "ids c1, c2" in claude
            and "Out of scope" in claude,
            "success: each review prompt diffs from the run base and names "
            "its reviewer and id prefix")
    c.check("review-codex.md" not in claude
            and "review-codex.json" not in claude
            and "review-claude" not in codex.replace("review-codex", ""),
            "blind: the rendered review-claude prompt does not name the "
            "files of the Codex review, and the reverse")
    fix = (ctx["state"] / "fix.prompt.md").read_text()
    c.check(all(f"{OUT}/review-{t}.{e}" in fix for t in ("codex", "claude")
                for e in ("md", "json")),
            "success: the fix prompt gives both review files")
    stages = agent_lines(ctx)
    c.check(stages and all(x[2] == x[5] for x in stages),
            "success: each agent gets its stage id in STEP4_STAGE",
            str(stages))
    c.check(all(x[6] == "-" for x in stages),
            "testenv: agent tasks do not get the test environment")
    seen = {(x["domain"], x["range"]) for x in calls}
    c.check(seen == {("42", "LOCALHOST")} and len(calls) > 10,
            "testenv: the fake colcon sees ROS_DOMAIN_ID=42 and "
            "ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST in each call of each "
            "build stage", str(seen))
    common_end_checks(c, ctx, name)


def bug_scenario(root: Path, c: Checks, name: str, bugs: list[str],
                 failing: list[str], words: list[str]) -> dict:
    ctx = setup(root, {"stages": {"implement": {"bugs": bugs}}})
    code = run_once(ctx, f"run1 (implement with {', '.join(bugs)})")
    state = check_complete(c, ctx, name, code)
    result = state["stages"]["build-1"]["result"]
    c.check(result["passed"] is False and failed_ids(state, "build-1")
            == failing and result["repairable"]
            and all(w in result["detail"] for w in words),
            f"{name}: build-1 fails only {', '.join(failing)} and names the "
            f"cause", result["detail"][:240])
    c.check(state["order"][:len(REPAIRED)] == REPAIRED
            and state["stages"]["build-3"]["result"]["passed"],
            f"{name}: the failure adds a repair and a passing rebuild",
            " ".join(state["order"]))
    c.check(tool_of(ctx, "repair-1").startswith("claude/"),
            f"{name}: the first repair of the run runs on Claude",
            tool_of(ctx, "repair-1"))
    prompt = (ctx["state"] / "repair-1.prompt.md").read_text()
    full = committed(ctx, f"{result['log_dir']}/checks.md")
    c.check(all(w in prompt + full for w in words)
            and failing[0] in prompt and "Read `checks.md` first" in prompt
            and f"{OUT}/colcon/build-1-a1/" in prompt
            and all(f"## {i}: FAIL" in full for i in failing),
            f"{name}: the repair prompt carries the failure and the logs, "
            f"and checks.md has the full result of each check")
    log = committed(ctx, f"{result['log_dir']}/commands.log")
    c.check(any(w in log for w in words),
            f"{name}: the failing stage log is committed")
    common_end_checks(c, ctx, name)
    return ctx


def adapterfail_scenario(root: Path, c: Checks) -> None:
    bug_scenario(root, c, "adapterfail", ["fail:Adapter.Conversion"],
                 ["test", "adapter-cases", "repeat"],
                 ["Adapter.Conversion failed"])


def missing_scenario(root: Path, c: Checks) -> None:
    bug_scenario(root, c, "missing", ["missing:Adapter.NoPixelCopy"],
                 ["adapter-cases", "repeat"], ["Adapter.NoPixelCopy missing"])


def flaky_scenario(root: Path, c: Checks) -> None:
    name = "flaky"
    ctx = bug_scenario(root, c, name, ["flaky:Adapter.QosMatches@3"],
                       ["repeat"], ["failed in run 3 of 5",
                                    "Adapter.QosMatches failed"])
    state = state_of(ctx)
    result = state["stages"]["build-1"]["result"]
    logs = result["log_dir"]
    kept = [committed(ctx, f"{logs}/repeat/test_vimbax_frame_source.run{n}"
                      f".gtest.xml") for n in (1, 2, 3, 4)]
    c.check(result["cases"]["test_vimbax_frame_source"]["Adapter.QosMatches"]
            == "passed" and [r["n"] for r in result["repeat"]["runs"]]
            == [1, 2, 3] and "<failure" not in kept[0] + kept[1]
            and "<failure" in kept[2] and kept[3] == "",
            f"{name}: run 1 passes, run 3 fails, and the XML of each run "
            f"shows its own result")


def warning_scenario(root: Path, c: Checks) -> None:
    bug_scenario(root, c, "warning", ["warn"], ["warnings"],
                 ["new compiler warnings (1)", "unused variable 'spare'",
                  "vimbax_frame_source.cpp"])


def manifest_scenario(root: Path, c: Checks) -> None:
    bug_scenario(root, c, "manifest", ["build_depend"], ["manifest"],
                 ["without sensor_msgs", "<build_depend>sensor_msgs"])


def cmake_scenario(root: Path, c: Checks) -> None:
    bug_scenario(root, c, "cmake", ["shared_install"], ["cmake"],
                 ["the shared install(TARGETS venimapping_camera_gateway_api "
                  "venimapping_camera_vimbax_gateway ...) call changed"])


def noinstall_scenario(root: Path, c: Checks) -> None:
    bug_scenario(root, c, "noinstall", ["no_install"], ["cmake", "export"],
                 ["venimapping_camera_vimbax_frame_source is not named in "
                  "the installed export files"])


def extra_scenario(root: Path, c: Checks) -> None:
    bug_scenario(root, c, "extra", ["extra:Adapter.Extra"], ["adapter-cases"],
                 ["cases that the design does not name: Adapter.Extra"])


def nolint_scenario(root: Path, c: Checks) -> None:
    bug_scenario(root, c, "nolint", ["nolint"], ["suppression"],
                 [f"{CPP}:", "NOLINT"])


def extradep_scenario(root: Path, c: Checks) -> None:
    bug_scenario(root, c, "extradep", ["cv_bridge"], ["manifest"],
                 ["<depend>cv_bridge</depend>"])


def forbidden_scenario(root: Path, c: Checks) -> None:
    ctx = setup(root, {"stages": {"implement": {
        "attempts": ["forbidden", "ok"]}}})
    name = "forbidden"
    code = run_once(ctx, "run1 (a task writes forbidden paths)")
    state = state_of(ctx)
    run_md = committed(ctx, f"{OUT}/RUN.md")
    c.check(code == 2 and state["stages"]["implement"]["status"] == "failed"
            and f"unexpected output {PKG}/src/frame_support/frame_fanout.cpp"
            in run_md
            and f"unexpected output {PKG}/src/camera_gateway_probe.cpp"
            in run_md,
            "forbidden: a write of FrameFanout or the probe stops the run",
            f"exit {code}")
    c.check(not committed(ctx, CPP)
            and "forbidden" not in committed(
                ctx, f"{PKG}/src/frame_support/frame_fanout.cpp"),
            "forbidden: nothing from the stopped stage is imported")
    code = run_once(ctx, "run2 (resume after the stop)")
    state = check_complete(c, ctx, name, code)
    c.check(outcomes(state, "implement") == ["error", "ok"]
            and state["order"] == SUCCESS_ORDER,
            "forbidden: the resume runs the stage again and completes",
            str(outcomes(state, "implement")))
    common_end_checks(c, ctx, name)


def driver_scenario(root: Path, c: Checks) -> None:
    ctx = setup(root, {"colcon": {"decoy_on_build": True}})
    name = "driver"
    code = run_once(ctx, "run1 (a driver starts during the build)")
    state = state_of(ctx)
    decoy = int((ctx["state"] / "decoy.pid").read_text())
    result = state["stages"]["build-1"]["result"] or {}
    c.check(code == 2 and state["stages"]["build-1"]["status"] == "failed"
            and "repair-1" not in state["order"]
            and "a file change cannot fix it" in state["stop_reason"]
            and "no-driver: before colcon test" in state["stop_reason"],
            "driver: a driver process before colcon test stops the run with "
            "no repair", state.get("stop_reason", "")[:200])
    c.check("Step 4 needs no driver" in state["stop_action"]
            and not any(x["command"] == "test" for x in colcon_calls(ctx)),
            "driver: the stop gives a hint, and colcon test did not run",
            state["stop_action"][:160])
    c.check(result.get("repairable") is False,
            "driver: the build result is not repairable")
    os.kill(decoy, signal.SIGTERM)
    time.sleep(0.5)
    update_scenario(ctx, "colcon", decoy_on_build=False)
    code = run_once(ctx, "run2 (resume after the driver stops)")
    state = check_complete(c, ctx, name, code)
    c.check(outcomes(state, "build-1") == ["ok", "ok"]
            and state["order"] == SUCCESS_ORDER,
            "driver: the resume runs build-1 again and completes")
    common_end_checks(c, ctx, name)


def noenv_scenario(root: Path, c: Checks) -> None:
    ctx = setup(root, {})
    name = "noenv"
    update_settings(ctx, drop=("test_env",))
    code = run_once(ctx, "run1 (no test environment)")
    state = state_of(ctx)
    c.check(code == 2 and failed_ids(state, "build-1") == ["test-env"]
            and "repair-1" not in state["order"]
            and "a file change cannot fix it" in state["stop_reason"]
            and "test_env in settings.json" in state["stop_action"]
            and not any(x["command"] == "test" for x in colcon_calls(ctx)),
            "noenv: a build stage without the test environment stops before "
            "the tests, with a hint and no repair",
            state.get("stop_reason", "")[:200])
    update_settings(ctx, test_env=dict(TEST_ENV))
    code = run_once(ctx, "run2 (resume with the test environment)")
    check_complete(c, ctx, name, code)
    tests = [x for x in colcon_calls(ctx) if x["command"] == "test"]
    c.check(tests and all(x["domain"] == "42" for x in tests),
            "noenv: after the fix each test runs in the test domain")
    common_end_checks(c, ctx, name)


def quota_scenario(root: Path, c: Checks) -> None:
    ctx = setup(root, {"stages": {
        "review-codex": {"attempts": ["codex-quota:2", "ok"]},
        "review-claude": {"attempts": ["quota-epoch:30", "ok"]},
        "fix": {"attempts": ["sleep:60", "ok"]}}})
    name = "quota"
    code, orphan = interrupt(ctx, "run0 (quotas, then Ctrl-C in fix)",
                             "fix.sleeping", signal.SIGINT)
    state = state_of(ctx)
    orphan = int(orphan)
    c.check(code != 0 and state["stages"]["fix"]["status"] == "running"
            and Path(f"/proc/{orphan}").exists(),
            "quota: Ctrl-C stops the runner and leaves its agent behind",
            f"exit {code}, agent {orphan}")
    codex = state["stages"]["review-codex"]["attempts"]
    c.check([a["outcome"] for a in codex] == ["quota", "ok"]
            and "account" not in codex[0]
            and codex[1]["started"] >= codex[0]["resume_at"],
            "quota: review-codex waits for Codex after its quota error",
            " ".join(a["outcome"] for a in codex))
    claude = state["stages"]["review-claude"]["attempts"]
    c.check([a["outcome"] for a in claude] == ["quota", "ok"]
            and [a["account"] for a in claude] == ["work", "personal"]
            and claude[1]["started"] < claude[0]["resume_at"],
            "quota: review-claude moves from work to personal at once",
            " ".join(f"{a['outcome']}/{a.get('account')}" for a in claude))
    code = run_once(ctx, "run1 (resume)")
    state = check_complete(c, ctx, name, code)
    c.check(not Path(f"/proc/{orphan}").exists()
            and outcomes(state, "fix") == ["interrupted", "ok"],
            "quota: the resume stops the old agent and runs fix again")
    subjects = [x["subject"] for x in commits(ctx)]
    c.check(any("record the codex quota pause" in s for s in subjects)
            and any("record the claude (work) quota pause" in s
                    for s in subjects),
            "quota: each quota pause is recorded in a RUN.md commit")
    common_end_checks(c, ctx, name)


def exhaust_scenario(root: Path, c: Checks) -> None:
    bugs = {"bugs": ["build_error"]}
    ctx = setup(root, {"stages": {"implement": bugs, "repair-1": bugs,
                                  "repair-2": bugs, "repair-3": bugs}})
    name = "exhaust"
    code = run_once(ctx, "run1 (each build fails)")
    state = state_of(ctx)
    c.check(code == 2 and state["repairs"]["build"] == 3
            and state["order"][:9] == ["baseline", "implement", "build-1",
                                       "repair-1", "build-3", "repair-2",
                                       "build-4", "repair-3", "build-5"]
            and state["stages"]["build-5"]["status"] == "failed",
            "exhaust: three repairs run, then the fourth build failure stops",
            " ".join(state["order"]))
    tools = [tool_of(ctx, f"repair-{n}").split("/")[0] for n in (1, 2, 3)]
    c.check(tools == ["claude", "codex", "claude"],
            "exhaust: the three repairs run on Claude, Codex, and Claude",
            str(tools))
    c.check("the 3 repair rounds are used" in state["stop_reason"]
            and "The package does not compile" in state["stop_action"]
            and "max_build_repairs" in state["stop_action"],
            "exhaust: the stop names the used repairs and gives a hint",
            state["stop_reason"][:160])
    c.check(failed_ids(state, "build-5") == ["build"]
            and "cmake" in [x["id"] for x in
                            state["stages"]["build-5"]["result"]["checks"]],
            "exhaust: a failed build still runs the source checks")
    common_end_checks(c, ctx, name)


def cycle_scenario(root: Path, c: Checks) -> None:
    ctx = setup(root, {"stages": {
        "implement": {"bugs": ["fail:Adapter.Conversion"]},
        "fix": {"bugs": ["build_error"]}}})
    name = "cycle"
    code = run_once(ctx, "run1 (build-1 fails, then the fix breaks the build)")
    state = check_complete(c, ctx, name, code)
    order = ["baseline", "implement", "build-1", "repair-1", "build-3",
             "review-codex", "review-claude", "fix", "build-2", "repair-2",
             "build-4", "report"]
    c.check(state["order"] == order
            and failed_ids(state, "build-2") == ["build"],
            "cycle: the fix breaks build-2, and a second repair follows",
            " ".join(state["order"]))
    tools = [tool_of(ctx, s).split("/")[0] for s in ("repair-1", "repair-2")]
    c.check(tools == ["claude", "codex"]
            and state["stages"]["repair-2"]["params"]["failed"] == "build-2",
            "cycle: the repair count is run-wide, so repair 2 runs on Codex",
            str(tools))
    common_end_checks(c, ctx, name)


def findings_scenario(root: Path, c: Checks) -> None:
    codex = [{"id": "x1", "severity": "major", "file": CPP,
              "summary": "matched_publishers does not catch the throw"},
             {"id": "x2", "severity": "minor", "file": CPP,
              "summary": "strip one trailing slash only"}]
    claude = [{"id": "c1", "severity": "minor", "file": CPP,
               "summary": "strip each trailing slash"},
              {"id": "c2", "severity": "major", "file": CPP,
               "summary": "get_publisher_count can throw"}]
    notes = {"x1": "Fixed. c2 says the same thing.",
             "c2": "Fixed with x1, which says the same thing.",
             "x2": "Rejected. It conflicts with c1. Section 7 says to strip "
                   "trailing slashes.",
             "c1": "Fixed. It conflicts with x2. Section 7 decides."}
    ctx = setup(root, {"stages": {
        "review-codex": {"findings": codex,
                         "out_of_scope": ["a RELIABLE reader (section 14)"]},
        "review-claude": {"findings": claude},
        "fix": {"attempts": ["ok", "ok-all"], "omit": ["c2"],
                "notes": notes}}})
    name = "findings"
    code = run_once(ctx, "run1 (fixes.md has no answer for c2)")
    state = state_of(ctx)
    c.check(code == 2 and state["stages"]["fix"]["status"] == "failed"
            and "fixes.md has no entry for c2" in state["stop_reason"]
            and not committed(ctx, f"{OUT}/fixes.md"),
            "findings: a fixes.md without an answer for c2 fails the fix "
            "stage", state.get("stop_reason", "")[:200])
    code = run_once(ctx, "run2 (resume, each finding answered)")
    state = check_complete(c, ctx, name, code)
    fixes = committed(ctx, f"{OUT}/fixes.md")
    c.check(all(f"- {i}:" in fixes for i in ("x1", "x2", "c1", "c2"))
            and "c2 says the same thing" in fixes
            and "Section 7 decides" in fixes,
            "findings: the fix answers each id of both reviews, names the "
            "duplicate, and decides the conflict")
    c.check([f["id"] for f in review.findings(state, step4.KINDS)]
            == ["x1", "x2", "c1", "c2"],
            "findings: the ids of both reviews are kept in stage order")
    md = committed(ctx, f"{OUT}/review-codex.md")
    data = committed(ctx, f"{OUT}/review-codex.json")
    c.check("## Out of scope" in md and "RELIABLE reader" in md
            and "RELIABLE" not in data,
            "findings: an out-of-scope finding is in the review .md and not "
            "in its .json")
    report = committed(ctx, f"{OUT}/report.md")
    c.check(all(f"| {i} |" in report for i in ("x1", "x2", "c1", "c2")),
            "findings: the report lists the findings of both reviews")
    common_end_checks(c, ctx, name)


def onereview_scenario(root: Path, c: Checks) -> None:
    ctx = setup(root, {"stages": {"review-codex": {"findings": []}}})
    name = "onereview"
    code = run_once(ctx, "run1 (only the Claude review has a finding)")
    state = check_complete(c, ctx, name, code)
    c.check(state["stages"]["fix"]["status"] == "done"
            and "c1" in committed(ctx, f"{OUT}/fixes.md"),
            "onereview: the fix runs when one review has a finding")
    common_end_checks(c, ctx, name)


def nofindings_scenario(root: Path, c: Checks) -> None:
    ctx = setup(root, {"stages": {"review-codex": {"findings": []},
                                  "review-claude": {"findings": []}}})
    name = "nofindings"
    code = run_once(ctx, "run1 (no review has a finding)")
    state = check_complete(c, ctx, name, code)
    events = (ctx["run_dir"] / "events.log").read_text()
    c.check(state["stages"]["fix"]["status"] == "skipped"
            and "no review has a finding; skipping fix" in events
            and "fix" not in [x[2] for x in agent_lines(ctx)],
            "nofindings: the runner skips the fix when no review has a "
            "finding")
    common_end_checks(c, ctx, name)


def badid_scenario(root: Path, c: Checks) -> None:
    ctx = setup(root, {"stages": {"review-claude": {"findings": [
        {"id": "3", "severity": "minor", "file": CPP, "summary": "x"}]}}})
    name = "badid"
    code = run_once(ctx, "run1 (a review id without its prefix)")
    state = state_of(ctx)
    c.check(code == 2 and state["stages"]["review-claude"]["status"]
            == "failed" and "finding id 3 is not c and a number"
            in state["stop_reason"],
            "badid: a review id without its prefix fails the review stage",
            state.get("stop_reason", "")[:200])
    update_scenario(ctx, "stages", **{"review-claude": {}})
    code = run_once(ctx, "run2 (resume with good ids)")
    check_complete(c, ctx, name, code)
    common_end_checks(c, ctx, name)


SCENARIOS = {
    "units": units_scenario, "success": success_scenario,
    "adapterfail": adapterfail_scenario, "missing": missing_scenario,
    "flaky": flaky_scenario, "warning": warning_scenario,
    "manifest": manifest_scenario, "cmake": cmake_scenario,
    "noinstall": noinstall_scenario, "forbidden": forbidden_scenario,
    "driver": driver_scenario, "quota": quota_scenario,
    "exhaust": exhaust_scenario, "cycle": cycle_scenario,
    "findings": findings_scenario, "onereview": onereview_scenario,
    "nofindings": nofindings_scenario, "badid": badid_scenario,
    "noenv": noenv_scenario, "extra": extra_scenario,
    "nolint": nolint_scenario, "extradep": extradep_scenario,
}


def main() -> int:
    return sandbox.main(SCENARIOS, sys.argv)


if __name__ == "__main__":
    sys.exit(main())
