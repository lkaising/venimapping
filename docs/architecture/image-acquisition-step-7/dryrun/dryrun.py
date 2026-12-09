# ------------------------------------------------------------------------------
#  Filename: dryrun.py
#
#  Purpose:  Runs the step 7 runner against a throwaway repository and remote,
#            with fake claude/codex/gemini agents, fake colcon, fake cmake,
#            fake clang-tidy, and fake include audit. Pins SOURCE_COMMIT =
#            75996ec for src/venimapping_camera. Checks unit rules, the 12-stage
#            success path with 3 blind reviewers, optional stream_recovery.cpp
#            plus CMake enforcement, comment-only header enforcement, plain
#            < 30 s runtime gate (main and repeats) plus non-gated sanitizer
#            timing, multi-target repeats and sanitizers, static-gate repair
#            cascades through build and sanitize, 3-tool repair cycling, quota
#            failover (including Gemini usage), forbidden writes, and stops.
#
#  Usage:    python3 dryrun.py <empty scratch directory> [scenario ...]
#
#  Copyright (C) 2026 Logan Kaising.  All rights reserved.
# ------------------------------------------------------------------------------

from __future__ import annotations

import json
import os
import signal
import sys
import time
from pathlib import Path

# --- Configuration ------------------------------------------------------------

DRYRUN_DIR = Path(__file__).resolve().parent
STEP_DIR = DRYRUN_DIR.parent
HARNESS_DIR = STEP_DIR.parent / "image-acquisition-harness"
STEP23Q_DIR = STEP_DIR.parent / "image-acquisition-step-2-3-quality"
SOURCE_ROOT = STEP_DIR.parents[2]
HARNESS = "docs/architecture/image-acquisition-step-7"
OUT = f"{HARNESS}/output"
PKG = "src/venimapping_camera"
ERROR_HPP = f"{PKG}/include/venimapping_camera/types/error.hpp"
DEFAULTS = ".devcontainer/colcon-defaults.yaml"
DESIGN = "docs/architecture/image-acquisition-design.md"
BRANCH = "feat/dryrun-step7"
TRAILER = "Step7"
SOURCE_COMMIT = "75996ec"
FAKE_TOOLS = STEP23Q_DIR / "dryrun" / "fake_tools.py"
TEST_ENV = {"ROS_DOMAIN_ID": "42", "ROS_AUTOMATIC_DISCOVERY_RANGE": "LOCALHOST"}
PREFIX = ["setarch", "x86_64", "-R"]

SUCCESS_ORDER = [
    "baseline",
    "implement",
    "build-1",
    "review-codex",
    "review-claude",
    "review-gemini",
    "fix",
    "build-2",
    "sanitize-1",
    "tidy-1",
    "includes-1",
    "report",
]
CHECK_IDS = [
    "test-env",
    "build",
    "test",
    "no-driver",
    "controller-cases",
    "stress-cases",
    "earlier-cases",
    "repeat",
    "controller-runtime",
    "no-ros",
    "consumer",
    "cmake",
    "header-scope",
    "suppression",
    "warnings",
]
SANITIZE_IDS = ["test-env", "tsan", "asan", "no-driver"]
ENV_SCRIPT = (
    'export AMENT_PREFIX_PATH="/opt/fake-ros/rclcpp"\n'
    'if [ -f "{work}/install/setup.bash" ]; then\n'
    '  export AMENT_PREFIX_PATH="{work}/install/venimapping_camera:$AMENT_PREFIX_PATH"\n'
    "fi\n"
    "true\n"
)

sys.dont_write_bytecode = True
sys.path.insert(0, str(HARNESS_DIR / "dryrun"))
sys.path.insert(0, str(HARNESS_DIR))
sys.path.insert(0, str(STEP_DIR))
sys.path.insert(0, str(DRYRUN_DIR))
import checks  # noqa: E402
import sandbox  # noqa: E402
import step as step7  # noqa: E402
from checks import CASES, CONTROLLER_CASES, FILES, STRESS_CASES  # noqa: E402
from core import review, state as run_state  # noqa: E402
from sandbox import (  # noqa: E402
    Checks,
    committed,
    drivers_left,
    git,
    interrupt,
    lines_of,
    local_head,
    remote_head,
    run_once,
    state_of,
)

ALLOWED = set(FILES)
ALL_CASES = [name for names in CASES.values() for name in names]


# --- Setup --------------------------------------------------------------------


def setup(root: Path, scenario: dict, faults: dict | None = None) -> dict:
    error = git("show", f"{SOURCE_COMMIT}:{ERROR_HPP}", cwd=SOURCE_ROOT)
    error += "// DRYRUN-WARN: a warning that the run base already has\n"
    agent = ["python3", str(DRYRUN_DIR / "fake_agent.py")]
    ctx = sandbox.setup(
        root,
        scenario,
        step=HARNESS,
        branch=BRANCH,
        trailer=TRAILER,
        sources=[(PKG, ("__pycache__",), SOURCE_COMMIT)],
        stand_ins={
            DESIGN: "# design stand-in\n",
            ERROR_HPP: error,
            DEFAULTS: (SOURCE_ROOT / DEFAULTS).read_text(),
        },
        agent=agent,
        colcon=["python3", str(DRYRUN_DIR / "fake_colcon.py")],
        settings={
            "claude": {
                "command": [*agent, "claude"],
                "model": "claude-opus-5-5",
                "timeout_s": 60,
            },
            "codex": {
                "command": [*agent, "codex"],
                "model": "gpt-6.2-astra",
                "reasoning_effort": "high",
                "timeout_s": 60,
            },
            "gemini": {
                "command": [*agent, "gemini"],
                "model": "gemini-4-neon-xhigh",
                "timeout_s": 60,
            },
            "tidy": {
                "command": ["python3", str(FAKE_TOOLS), "tidy", "check"],
                "report": "build/venimapping_camera/tidy/report.txt",
                "timeout_s": 60,
            },
            "includes": {
                "command": ["python3", str(FAKE_TOOLS), "includes"],
                "report": "build/include-audit/report.txt",
                "timeout_s": 60,
            },
            "max_build_repairs": 4,
            "max_sanitize_repairs": 2,
            "max_static_repairs": 3,
            "test_repeat_runs": 5,
            "test_env": dict(TEST_ENV),
            "sanitize": {"prefix": PREFIX},
        },
        accounts=True,
        faults=faults,
    )
    (root / "camera-env.sh").write_text(ENV_SCRIPT.format(work=ctx["work"]))
    bin_dir = root / "step7-bin"
    bin_dir.mkdir()
    (bin_dir / "cmake").write_text(
        sandbox.TOOL_WRAPPER.format(script=DRYRUN_DIR / "fake_cmake.py")
    )
    (bin_dir / "cmake").chmod(0o755)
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
    return sorted(
        p
        for p in sandbox.touched_paths(ctx)
        if p not in ALLOWED and not p.startswith(OUT + "/")
    )


def commits(ctx: dict) -> list[dict]:
    base = git("rev-list", "--max-parents=0", "HEAD", cwd=ctx["work"]).strip()
    found = []
    for commit in git("rev-list", f"{base}..HEAD", cwd=ctx["work"]).split():
        body = git("log", "-1", "--format=%B", commit, cwd=ctx["work"])
        lines = body.strip().splitlines()
        trailers = dict(
            line.split(": ", 1) for line in lines[1:] if line.startswith("Step")
        )
        found.append({"commit": commit, "subject": lines[0], "trailers": trailers})
    return found


def trailers_ok(ctx: dict) -> tuple[bool, str]:
    bad = []
    for item in commits(ctx):
        keys = list(item["trailers"])
        staged = {f"{TRAILER}-Stage", f"{TRAILER}-Attempt", f"{TRAILER}-Tool"} <= set(
            keys
        )
        if (
            not keys
            or any(not k.startswith(f"{TRAILER}-") for k in keys)
            or not (staged or keys == [f"{TRAILER}-Event"])
        ):
            bad.append(item["commit"][:10])
    return not bad, f"bad commits: {bad}"


def stage_commit(ctx: dict, stage: str) -> dict:
    return next(
        (
            c["trailers"]
            for c in commits(ctx)
            if c["trailers"].get(f"{TRAILER}-Stage") == stage
        ),
        {},
    )


def tool_of(ctx: dict, stage: str) -> str:
    trailers = stage_commit(ctx, stage)
    tool = trailers.get(f"{TRAILER}-Tool", "?")
    account = trailers.get(f"{TRAILER}-Account")
    return f"{tool}/{account}" if account else tool


def run_folder_names(ctx: dict) -> list[str]:
    return sorted(
        str(p.relative_to(ctx["run_dir"]))
        for p in ctx["run_dir"].rglob("*")
        if p.is_dir() and p.name in ("build", "install", "log")
    )


def common_end_checks(c: Checks, ctx: dict, name: str) -> None:
    outside = outside_paths(ctx)
    c.check(
        not outside,
        f"{name}: commits touch only the 12 step 7 files and output paths",
        f"outside: {outside}",
    )
    c.check(
        sandbox.one_commit_per_attempt(ctx),
        f"{name}: each stage attempt has at most one checkpoint commit",
    )
    ok, detail = trailers_ok(ctx)
    c.check(ok, f"{name}: each run commit carries Step7 trailers", detail)
    c.check(not drivers_left(), f"{name}: no driver process is left")
    names = run_folder_names(ctx)
    c.check(
        not names,
        f"{name}: the run folder holds no folder named build, install, or log",
        str(names),
    )
    run_md = committed(ctx, f"{OUT}/RUN.md")
    c.check(
        run_md.startswith("# Step 7 run") and "## Camera" not in run_md,
        f"{name}: RUN.md names Step 7 and has no camera section",
    )
    status = git("status", "--porcelain", cwd=ctx["work"]).strip()
    c.check(status == "", f"{name}: the worktree is clean", status[:200])


def check_complete(c: Checks, ctx: dict, name: str, code: int) -> dict:
    state = state_of(ctx)
    c.check(
        code == 0
        and state["status"] == "complete"
        and state.get("final_push") == "verified"
        and remote_head(ctx) == local_head(ctx),
        f"{name}: the run completes and the remote has the final commit",
        f"exit {code}, status {state['status']}",
    )
    return state


def failed_ids(state: dict, stage: str) -> list[str]:
    return [
        x["id"] for x in state["stages"][stage]["result"]["checks"] if not x["passed"]
    ]


def check_ids(state: dict, stage: str) -> list[str]:
    return [x["id"] for x in state["stages"][stage]["result"]["checks"]]


def colcon_calls(ctx: dict) -> list[dict]:
    return [json.loads(line) for line in lines_of(ctx, "colcon.log")]


def agent_calls(ctx: dict) -> list[dict]:
    return [json.loads(line) for line in lines_of(ctx, "agents.log")]


# --- Unit scenario ------------------------------------------------------------


def units_scenario(root: Path, c: Checks) -> None:
    root.mkdir(parents=True)
    base_cmake = git("show", f"{SOURCE_COMMIT}:{checks.CMAKE}", cwd=SOURCE_ROOT)
    c.check(
        checks.cmake_step7_problems(base_cmake, base_cmake, False) == [],
        "units: unchanged CMakeLists.txt without stream_recovery.cpp passes",
    )
    c.check(
        bool(checks.cmake_step7_problems(base_cmake, base_cmake, True)),
        "units: unchanged CMakeLists.txt with stream_recovery.cpp fails",
    )
    added_alpha = base_cmake.replace(
        "  src/acquisition_support/stream_session.cpp)",
        "  src/acquisition_support/stream_recovery.cpp\n"
        "  src/acquisition_support/stream_session.cpp)",
        1,
    )
    c.check(
        checks.cmake_step7_problems(base_cmake, added_alpha, True) == [],
        "units: adding stream_recovery.cpp to venimapping_camera_acquisition passes",
    )
    c.check(
        bool(checks.cmake_step7_problems(base_cmake, added_alpha, False)),
        "units: adding stream_recovery.cpp to CMakeLists.txt without the file fails",
    )
    bad_timeout = base_cmake.replace("TIMEOUT 300)", "TIMEOUT 600)", 1)
    c.check(
        bool(checks.cmake_step7_problems(base_cmake, bad_timeout, True)),
        "units: changing TIMEOUT in CMakeLists.txt fails check_cmake",
    )

    base_header = git("show", f"{SOURCE_COMMIT}:{checks.HEADER}", cwd=SOURCE_ROOT)
    comment_edit = base_header.replace(
        "  // Step 5 accepts only zero linger (design sections 8 and 13).",
        "  // Non-negative linger keeps the stream running after last release.\n"
        "  // See design sections 8 and 13.",
        1,
    )
    code_edit = base_header.replace(
        "  std::chrono::milliseconds linger{0};",
        "  std::chrono::milliseconds linger{10};",
        1,
    )
    spliced_edit = base_header.replace(
        "  // Step 5 accepts only zero linger (design sections 8 and 13).\n"
        "  std::chrono::milliseconds linger{0};",
        "  // Step 7 comment \\\n"
        "  std::chrono::milliseconds linger{0};",
        1,
    )
    c.check(
        checks.header_comment_only_problems(base_header, comment_edit) == [],
        "units: comment-only header edit passes header-scope",
    )
    c.check(
        bool(checks.header_comment_only_problems(base_header, code_edit)),
        "units: non-comment header edit fails header-scope",
    )
    c.check(
        bool(checks.header_comment_only_problems(base_header, spliced_edit)),
        "units: line-spliced // comment deleting code fails header-scope",
    )

    good_xml = root / "good.xml"
    good_xml.write_text(
        '<testsuites tests="1" time="12.345">'
        '<testsuite name="Controller" tests="1" time="12.345">'
        '<testcase classname="venimapping_camera.Controller" name="Linger" time="0.6"/>'
        "</testsuite></testsuites>"
    )
    missing_xml = root / "missing.xml"
    missing_xml.write_text(
        '<testsuite name="venimapping_camera" tests="1" time="0.000">'
        '<testcase classname="venimapping_camera" name="t.gtest.missing_result" time="0.000"/>'
        "</testsuite>"
    )
    c.check(
        checks.gtest_time_seconds(good_xml) == 12.345
        and checks.gtest_time_seconds(missing_xml) is None,
        "units: gtest_time_seconds reads real runtime and rejects missing_result",
    )

    c.check(
        len(CONTROLLER_CASES) == 59 and len(set(CONTROLLER_CASES)) == 59,
        "units: CONTROLLER_CASES holds 59 unique cases",
    )
    c.check(
        len(STRESS_CASES) == 22 and len(set(STRESS_CASES)) == 22,
        "units: STRESS_CASES holds 22 unique cases",
    )
    c.check(
        len(ALL_CASES) == 109,
        "units: total required cases across 6 targets is 109",
    )
    c.check(
        len(FILES) == 12
        and all("test/fakes/" not in f for f in FILES)
        and all("installed_consumer" not in f for f in FILES)
        and all("control_block" not in f for f in FILES)
        and all("lease_link" not in f for f in FILES),
        "units: FILES has 12 paths and keeps fakes, installed_consumer, control_block, and lease_link read-only",
    )
    c.check(
        step7.IMPLEMENT_TIMEOUT_S == 5400,
        "units: IMPLEMENT_TIMEOUT_S is 5400 s",
    )

    work = root / "wt"
    (work / "install" / "venimapping_camera").mkdir(parents=True)
    env = {
        "AMENT_PREFIX_PATH": f"{work / 'install' / 'venimapping_camera'}:/opt/ros/jazzy"
    }
    prefixes = checks.ros_prefixes(env, work)
    c.check(
        all(not p.startswith(str(work)) for p in prefixes) and "/opt/ros/jazzy" in prefixes,
        "units: ros_prefixes excludes the worktree install overlay",
    )

    state = run_state.new("abc", step7.KINDS, step7.PIPELINE, step7.STEP.repairs)
    r1 = run_state.add_stage(state, step7.KINDS, "repair", {}, 0)
    r2 = run_state.add_stage(state, step7.KINDS, "repair", {}, 1)
    r3 = run_state.add_stage(state, step7.KINDS, "repair", {}, 2)
    r4 = run_state.add_stage(state, step7.KINDS, "repair", {}, 3)
    tools = [state["stages"][r]["tool"] for r in (r1, r2, r3, r4)]
    c.check(
        tools == ["claude", "codex", "gemini", "claude"],
        "units: repair tool_cycle rotates claude -> codex -> gemini -> claude",
        str(tools),
    )

    p = root / "g.json"
    p.write_text(
        json.dumps(
            {
                "findings": [
                    {"id": "g1", "severity": "major", "file": "a.cpp", "summary": "x"}
                ]
            }
        )
    )
    att: dict = {}
    c.check(
        review.check_review(p, att, "g") == [],
        "units: Gemini review prefix g passes check_review",
    )
    c.check(
        bool(review.check_review(p, {}, "x")),
        "units: mismatched review prefix fails check_review",
    )


# --- Scenarios ----------------------------------------------------------------


def success_scenario(root: Path, c: Checks) -> None:
    ctx = setup(root, {})
    code = run_once(ctx, "run")
    state = check_complete(c, ctx, "success", code)
    c.check(
        state["order"] == SUCCESS_ORDER,
        "success: exact 12-stage order ran",
        str(state["order"]),
    )
    c.check(
        check_ids(state, "build-1") == CHECK_IDS
        and check_ids(state, "build-2") == CHECK_IDS
        and check_ids(state, "sanitize-1") == SANITIZE_IDS,
        "success: build and sanitize stages ran all configured checks",
    )
    expected_tools = {
        "implement": "claude/personal",
        "review-codex": "codex",
        "review-claude": "claude/work",
        "review-gemini": "gemini",
        "fix": "claude/personal",
    }
    actual_tools = {s: tool_of(ctx, s) for s in expected_tools}
    c.check(
        actual_tools == expected_tools,
        "success: tools and Claude account rotation match trailers",
        str(actual_tools),
    )

    calls = {entry["stage"]: entry["argv"] for entry in agent_calls(ctx)}
    c.check(
        "--model" in calls["implement"]
        and "claude-opus-5-5" in calls["implement"]
        and "gpt-6.2-astra" in calls["review-codex"]
        and "gemini-4-neon-xhigh" in calls["review-gemini"],
        "success: Claude, Codex, and Gemini received their pinned models",
        str({k: v for k, v in calls.items() if k in ("implement", "review-codex", "review-gemini")}),
    )

    for stage_id, other_names in (
        ("review-codex", ("review-claude", "review-gemini")),
        ("review-claude", ("review-codex", "review-gemini")),
        ("review-gemini", ("review-codex", "review-claude")),
    ):
        prompt = (ctx["state"] / f"{stage_id}.prompt.md").read_text()
        c.check(
            all(other not in prompt for other in other_names),
            f"success: {stage_id} prompt is blind to the other reviewers",
        )
    gemini_prompt = (ctx["state"] / "review-gemini.prompt.md").read_text()
    c.check(
        "web search" in gemini_prompt.lower(),
        "success: Gemini prompt forbids web search tools",
    )

    build_log = ctx["work"] / state["stages"]["build-2"]["result"]["log_dir"]
    c.check(
        len(list((build_log / "repeat" / "test_acquisition_controller").glob("*.xml"))) == 5
        and len(
            list(
                (build_log / "repeat" / "test_acquisition_controller_stress").glob(
                    "*.xml"
                )
            )
        )
        == 5,
        "success: 5 repeat XMLs saved for both controller and stress targets",
    )
    san_tests = [
        call
        for call in colcon_calls(ctx)
        if call["command"] == "test"
        and (call["tsan_options"] or call["asan_options"])
    ]
    c.check(
        len(san_tests) == 2
        and all(call["no_randomize"] for call in san_tests)
        and any(
            call["tsan_options"]
            == "detect_deadlocks=1:second_deadlock_stack=1:halt_on_error=1"
            and not call["asan_options"]
            for call in san_tests
        )
        and any(
            call["asan_options"] == "detect_leaks=1:strict_string_checks=1"
            and not call["tsan_options"]
            for call in san_tests
        ),
        "success: TSan and ASan ran under setarch -R with exact options",
        str(san_tests),
    )

    inc_logs = [json.loads(line) for line in lines_of(ctx, "includes.log")]
    c.check(
        len(inc_logs) == 1 and inc_logs[0]["inside"] == [],
        "success: include audit ran with a checkout-free environment",
    )

    report_md = committed(ctx, f"{OUT}/report.md")
    c.check(
        all(case in report_md for case in ALL_CASES)
        and "## Runtime summary" in report_md
        and "### Codex review" in report_md
        and "### Claude review" in report_md
        and "### Gemini review" in report_md
        and "## Static checks" in report_md,
        "success: report.md lists all 109 cases, runtime summary, 3 reviews, and static checks",
    )
    common_end_checks(c, ctx, "success")


def splitrecovery_scenario(root: Path, c: Checks) -> None:
    ctx = setup(root, {"stages": {"implement": {"split_recovery": True}}})
    code = run_once(ctx, "run")
    state = check_complete(c, ctx, "splitrecovery", code)
    c.check(
        state["order"] == SUCCESS_ORDER
        and (ctx["work"] / checks.STREAM_RECOVERY_CPP).is_file(),
        "splitrecovery: optional stream_recovery.cpp + CMakeLists.txt edit passes full pipeline",
        str(state["order"]),
    )
    common_end_checks(c, ctx, "splitrecovery")


def sanitizerslow_scenario(root: Path, c: Checks) -> None:
    ctx = setup(
        root,
        {"colcon": {"sanitizer_time_s": 42.5, "sanitizer_stress_time_s": 55.25}},
    )
    code = run_once(ctx, "run")
    state = check_complete(c, ctx, "sanitizerslow", code)
    report_md = committed(ctx, f"{OUT}/report.md")
    c.check(
        state["order"] == SUCCESS_ORDER
        and "42.500 s" in report_md
        and "55.250 s" in report_md,
        "sanitizerslow: sanitizer runtimes > 30 s do not fail gate and appear in report",
        str(state["order"]),
    )
    common_end_checks(c, ctx, "sanitizerslow")


def build_repair_scenario(
    root: Path, c: Checks, name: str, bug: str, expected_check: str
) -> None:
    ctx = setup(root, {"stages": {"implement": {"bugs": [bug]}}})
    code = run_once(ctx, "run")
    state = check_complete(c, ctx, name, code)
    c.check(
        expected_check in failed_ids(state, "build-1"),
        f"{name}: build-1 failed {expected_check}",
        str(failed_ids(state, "build-1")),
    )
    c.check(
        state["order"][:5] == ["baseline", "implement", "build-1", "repair-1", "build-3"],
        f"{name}: repair-1 and build-3 ran before reviews",
        str(state["order"][:6]),
    )
    common_end_checks(c, ctx, name)


def sanitize_repair_scenario(
    root: Path, c: Checks, name: str, bug: str, expected_check: str
) -> None:
    ctx = setup(root, {"stages": {"fix": {"bugs": [bug]}}})
    code = run_once(ctx, "run")
    state = check_complete(c, ctx, name, code)
    c.check(
        expected_check in failed_ids(state, "sanitize-1"),
        f"{name}: sanitize-1 failed {expected_check}",
        str(failed_ids(state, "sanitize-1")),
    )
    tail = [
        "sanitize-1",
        "repair-1",
        "build-3",
        "sanitize-2",
        "tidy-1",
        "includes-1",
        "report",
    ]
    c.check(
        state["order"][-len(tail) :] == tail,
        f"{name}: sanitize repair reran build and sanitize before static gates",
        str(state["order"]),
    )
    common_end_checks(c, ctx, name)


def tidyrepair_scenario(root: Path, c: Checks) -> None:
    ctx = setup(root, {"stages": {"fix": {"bugs": ["tidy"]}}})
    code = run_once(ctx, "run")
    state = check_complete(c, ctx, "tidyrepair", code)
    tail = [
        "tidy-1",
        "repair-1",
        "build-3",
        "sanitize-2",
        "tidy-2",
        "includes-1",
        "report",
    ]
    c.check(
        state["order"][-len(tail) :] == tail
        and state["repairs"].get("static") == 1,
        "tidyrepair: tidy failure cascades repair -> build -> sanitize -> tidy -> includes -> report",
        str(state["order"]),
    )
    common_end_checks(c, ctx, "tidyrepair")


def includesrepair_scenario(root: Path, c: Checks) -> None:
    ctx = setup(root, {"stages": {"fix": {"bugs": ["include"]}}})
    code = run_once(ctx, "run")
    state = check_complete(c, ctx, "includesrepair", code)
    tail = [
        "includes-1",
        "repair-1",
        "build-3",
        "sanitize-2",
        "tidy-2",
        "includes-2",
        "report",
    ]
    c.check(
        state["order"][-len(tail) :] == tail
        and state["repairs"].get("static") == 1,
        "includesrepair: include failure cascades repair -> build -> sanitize -> tidy -> includes -> report",
        str(state["order"]),
    )
    common_end_checks(c, ctx, "includesrepair")


def tidyerror_scenario(root: Path, c: Checks) -> None:
    ctx = setup(root, {"tools": {"tidy_error": True}})
    code = run_once(ctx, "first")
    state = state_of(ctx)
    c.check(
        code == 2
        and state["status"] == "stopped"
        and "a file change cannot fix it" in state.get("stop_reason", "")
        and state["repairs"].get("static", 0) == 0,
        "tidyerror: broken tidy tool stops with no repair",
        state.get("stop_reason", ""),
    )
    update_scenario(ctx, "tools", tidy_error=False)
    code = run_once(ctx, "resume")
    check_complete(c, ctx, "tidyerror-resume", code)
    common_end_checks(c, ctx, "tidyerror")


def tsanfatal_scenario(root: Path, c: Checks) -> None:
    ctx = setup(root, {"colcon": {"tsan_fatal": True}})
    code = run_once(ctx, "first")
    state = state_of(ctx)
    c.check(
        code == 2
        and state["status"] == "stopped"
        and "a file change cannot fix it" in state.get("stop_reason", "")
        and "cannot start" in state.get("stop_reason", ""),
        "tsanfatal: fatal TSan stops with no repair",
        state.get("stop_reason", ""),
    )
    update_scenario(ctx, "colcon", tsan_fatal=False)
    code = run_once(ctx, "resume")
    check_complete(c, ctx, "tsanfatal-resume", code)
    common_end_checks(c, ctx, "tsanfatal")


def forbidden_scenario(root: Path, c: Checks) -> None:
    ctx = setup(root, {"stages": {"implement": {"bugs": ["forbidden"]}}})
    code = run_once(ctx, "run")
    state = state_of(ctx)
    c.check(
        code == 2
        and state["status"] == "stopped"
        and "fake_frame_source.cpp" in state.get("stop_reason", ""),
        "forbidden: editing a fake stops before import",
        state.get("stop_reason", ""),
    )
    common_end_checks(c, ctx, "forbidden")


def driver_scenario(root: Path, c: Checks) -> None:
    ctx = setup(root, {"colcon": {"decoy_on_build": True}})
    code = run_once(ctx, "run")
    state = state_of(ctx)
    c.check(
        code == 2
        and state["status"] == "stopped"
        and "no-driver" in state.get("stop_reason", ""),
        "driver: active camera driver stops non-repairably",
        state.get("stop_reason", ""),
    )
    pid_file = ctx["state"] / "decoy.pid"
    if pid_file.exists():
        try:
            os.kill(int(pid_file.read_text().strip()), signal.SIGTERM)
            time.sleep(0.1)
        except ProcessLookupError:
            pass
    common_end_checks(c, ctx, "driver")


def nofindings_scenario(root: Path, c: Checks) -> None:
    ctx = setup(
        root,
        {
            "stages": {
                "review-codex": {"findings": 0},
                "review-claude": {"findings": 0},
                "review-gemini": {"findings": 0},
            }
        },
    )
    code = run_once(ctx, "run")
    state = check_complete(c, ctx, "nofindings", code)
    c.check(
        state["stages"]["fix"]["status"] == "skipped",
        "nofindings: zero findings across all 3 reviews skips fix",
    )
    common_end_checks(c, ctx, "nofindings")


def badid_scenario(root: Path, c: Checks) -> None:
    ctx = setup(root, {"stages": {"review-gemini": {"bad_prefix": "x"}}})
    code = run_once(ctx, "run")
    state = state_of(ctx)
    c.check(
        code == 2
        and state["status"] == "stopped"
        and "review-gemini" in state.get("stop_reason", ""),
        "badid: wrong prefix in Gemini review stops validation",
        state.get("stop_reason", ""),
    )
    common_end_checks(c, ctx, "badid")


def quota_scenario(root: Path, c: Checks) -> None:
    ctx = setup(
        root,
        {
            "stages": {
                "review-codex": {"attempts": ["quota-codex:1", "ok"]},
                "review-claude": {"attempts": ["quota-epoch:3", "ok"]},
                "review-gemini": {"attempts": ["quota-usage:2", "ok"]},
                "fix": {"attempts": ["sleep:30", "ok"]},
            }
        },
    )
    code, pid = interrupt(ctx, "interrupt", "fix.sleeping", signal.SIGTERM)
    c.check(code != 0 and bool(pid.strip()), "quota: interrupted fix exited nonzero")
    run_history = git("log", "-p", "--", f"{OUT}/RUN.md", cwd=ctx["work"])
    c.check(
        "gemini: paused until" in run_history,
        "quota: RUN.md listed the Gemini quota pause",
    )
    code = run_once(ctx, "resume")
    state = check_complete(c, ctx, "quota", code)
    c.check(
        tool_of(ctx, "review-claude") == "claude/personal",
        "quota: Claude review failed over from paused work to personal",
        tool_of(ctx, "review-claude"),
    )
    c.check(
        state["stages"]["review-gemini"]["attempts"][0]["outcome"] == "quota"
        and state["stages"]["review-gemini"]["attempts"][1]["outcome"] == "ok",
        "quota: Gemini paused via usage subcommand and resumed",
    )
    common_end_checks(c, ctx, "quota")


def cycle_exhaust_scenario(root: Path, c: Checks) -> None:
    ctx = setup(
        root,
        {
            "stages": {
                "implement": {"bugs": ["build_error"]},
                "repair-1": {"bugs": ["build_error"]},
                "repair-2": {"bugs": ["build_error"]},
                "repair-3": {"bugs": ["build_error"]},
                "repair-4": {"bugs": ["build_error"]},
            }
        },
    )
    code = run_once(ctx, "run")
    state = state_of(ctx)
    repair_tools = [
        tool_of(ctx, f"repair-{n}").split("/")[0] for n in (1, 2, 3, 4)
    ]
    c.check(
        code == 2
        and state["status"] == "stopped"
        and "4 repair rounds are used" in state.get("stop_reason", "")
        and repair_tools == ["claude", "codex", "gemini", "claude"],
        "cycle_exhaust: 4 repairs cycle claude/codex/gemini/claude then stop",
        f"tools={repair_tools}, reason={state.get('stop_reason', '')}",
    )
    common_end_checks(c, ctx, "cycle_exhaust")


def nochange_scenario(root: Path, c: Checks) -> None:
    ctx = setup(
        root,
        {
            "stages": {
                "implement": {"bugs": ["build_error"]},
                "repair-1": {"attempts": ["nochange"]},
            }
        },
    )
    code = run_once(ctx, "run")
    state = state_of(ctx)
    c.check(
        code == 2
        and state["status"] == "stopped"
        and "changed no file" in state.get("stop_reason", ""),
        "nochange: repair that changes no file stops for Logan",
        state.get("stop_reason", ""),
    )
    common_end_checks(c, ctx, "nochange")


# --- Main ---------------------------------------------------------------------

SCENARIOS = {
    "units": units_scenario,
    "success": success_scenario,
    "splitrecovery": splitrecovery_scenario,
    "sanitizerslow": sanitizerslow_scenario,
    "controllerfail": lambda r, c: build_repair_scenario(
        r, c, "controllerfail", "controller_fail", "controller-cases"
    ),
    "stressfail": lambda r, c: build_repair_scenario(
        r, c, "stressfail", "stress_fail", "stress-cases"
    ),
    "missing": lambda r, c: build_repair_scenario(
        r, c, "missing", "missing", "controller-cases"
    ),
    "missingstress": lambda r, c: build_repair_scenario(
        r, c, "missingstress", "missing_stress", "stress-cases"
    ),
    "extra": lambda r, c: build_repair_scenario(
        r, c, "extra", "extra", "controller-cases"
    ),
    "flaky": lambda r, c: build_repair_scenario(
        r, c, "flaky", "flaky_stress", "repeat"
    ),
    "slowmain": lambda r, c: build_repair_scenario(
        r, c, "slowmain", "slow_main", "controller-runtime"
    ),
    "slowrepeat": lambda r, c: build_repair_scenario(
        r, c, "slowrepeat", "slow_repeat", "controller-runtime"
    ),
    "earlier": lambda r, c: build_repair_scenario(
        r, c, "earlier", "earlier_fail", "earlier-cases"
    ),
    "cmakebad": lambda r, c: build_repair_scenario(
        r, c, "cmakebad", "cmake_bad", "cmake"
    ),
    "headerdiff": lambda r, c: build_repair_scenario(
        r, c, "headerdiff", "header_code_diff", "header-scope"
    ),
    "nolint": lambda r, c: build_repair_scenario(
        r, c, "nolint", "nolint", "suppression"
    ),
    "warning": lambda r, c: build_repair_scenario(
        r, c, "warning", "warning", "warnings"
    ),
    "timeout": lambda r, c: build_repair_scenario(
        r, c, "timeout", "timeout", "controller-cases"
    ),
    "tsan": lambda r, c: sanitize_repair_scenario(r, c, "tsan", "tsan", "tsan"),
    "asan": lambda r, c: sanitize_repair_scenario(r, c, "asan", "asan", "asan"),
    "tsanfatal": tsanfatal_scenario,
    "tidyrepair": tidyrepair_scenario,
    "includesrepair": includesrepair_scenario,
    "tidyerror": tidyerror_scenario,
    "forbidden": forbidden_scenario,
    "driver": driver_scenario,
    "nofindings": nofindings_scenario,
    "badid": badid_scenario,
    "quota": quota_scenario,
    "cycle_exhaust": cycle_exhaust_scenario,
    "nochange": nochange_scenario,
}

if __name__ == "__main__":
    sys.exit(sandbox.main(SCENARIOS, sys.argv))
