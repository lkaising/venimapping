# ------------------------------------------------------------------------------
#  Filename: dryrun.py
#
#  Purpose:  Runs the step 5 quality Pass A runner against a throwaway
#            repository and remote, with fake claude/codex/gemini agents, fake
#            colcon, fake clang-tidy, fake include audit, fake complexity, and
#            fake consumer cmake. Pins SOURCE_COMMIT = 841e7ae and constructs
#            the step5_base stand-in commit for CMakeLists.txt from d2c0c64.
#            Q7 (clang++-20), Q9 (real cmake), and Q14 no-ros (real cmake) run
#            on the real package files.
#
#  Usage:    python3 dryrun.py <empty scratch directory> [scenario ...]
#
#  Copyright (C) 2026 Logan Kaising.  All rights reserved.
# ------------------------------------------------------------------------------

from __future__ import annotations

import json
import os
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

# --- Configuration ------------------------------------------------------------

DRYRUN_DIR = Path(__file__).resolve().parent
STEP_DIR = DRYRUN_DIR.parent
HARNESS_DIR = STEP_DIR.parent / "image-acquisition-harness"
STEP23Q_DIR = STEP_DIR.parent / "image-acquisition-step-2-3-quality"
STEP4Q_DIR = STEP_DIR.parent / "image-acquisition-step-4-quality"
SOURCE_ROOT = STEP_DIR.parents[2]
HARNESS = "docs/architecture/image-acquisition-step-5-quality-a"
OUT = f"{HARNESS}/output"
PKG = "src/venimapping_camera"
DEFAULTS = ".devcontainer/colcon-defaults.yaml"
DESIGN = "docs/architecture/image-acquisition-design.md"
BRANCH = "feat/dryrun-step5-quality-a"
TRAILER = "Step5-Quality-A"
PREFIX = ["setarch", "x86_64", "-R"]
# Pin the dry run source to the post-refactor step 5 commit and step 5 base.
SOURCE_COMMIT = "841e7ae"
STEP5_BASE = "d2c0c64"
TEST_ENV = {"ROS_DOMAIN_ID": "42", "ROS_AUTOMATIC_DISCOVERY_RANGE": "LOCALHOST"}
FAKE_TOOLS = STEP23Q_DIR / "dryrun" / "fake_tools.py"
FAKE_COMPLEXITY = STEP4Q_DIR / "dryrun" / "fake_complexity.py"
REAL_CMAKE = shutil.which("cmake") or "cmake"
CHECK_IDS = [f"Q{n}" for n in (1, 2, 3, 4, 5, 6, 7, 9, 10, 11, 12, 13, 14, 15)]

sys.dont_write_bytecode = True
sys.path.insert(0, str(HARNESS_DIR / "dryrun"))
sys.path.insert(0, str(HARNESS_DIR))
sys.path.insert(0, str(STEP_DIR))
sys.path.insert(0, str(DRYRUN_DIR))
import sandbox
import step as quality
import units
from sandbox import (
    Checks,
    committed,
    drivers_left,
    git,
    interrupt,
    lines_of,
    local_head,
    outcomes,
    remote_head,
    run_once,
    state_of,
)

ALLOWED = set(quality.FILES)
ROLE = {
    "audit": 0,
    "defect": 1,
    "fix": 1,
    "fix-repair": 1,
    "static": 2,
    "static-repair": 2,
}

# Sources upstream ROS so real cmake finds ament_cmake and packages, while
# keeping PATH so fake git/ros2/consumer-cmake stay first.
ENV_SCRIPT = """_dryrun_path="$PATH"
source "$HOME/workspace/upstream/ros2-jazzy/install/setup.bash" >/dev/null 2>&1
source "$HOME/workspace/upstream/vimbax-ros2-driver/install/setup.bash" >/dev/null 2>&1
export PATH="$_dryrun_path"
unset _dryrun_path
if [ -f "{work}/install/setup.bash" ]; then
  export AMENT_PREFIX_PATH="{work}/install/venimapping_camera${{AMENT_PREFIX_PATH:+:$AMENT_PREFIX_PATH}}"
  export LD_LIBRARY_PATH="{work}/install/venimapping_camera/lib${{LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}}"
fi
true
"""


# --- Setup --------------------------------------------------------------------


def make_step5_base(work: Path, root: Path) -> str:
    """Makes a commit holding CMakeLists.txt as it was at d2c0c64 before step 5,
    so Q1 partial-file enforcement finds the exact step 5 hunks."""
    index = root / "step5-base-index"
    env = {**os.environ, "GIT_INDEX_FILE": str(index)}

    def run(*args: str, stdin: str | None = None) -> str:
        return subprocess.run(
            [sandbox.REAL_GIT, *args],
            cwd=work,
            env=env,
            input=stdin,
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()

    run("read-tree", "HEAD")
    old = subprocess.run(
        [sandbox.REAL_GIT, "show", f"{STEP5_BASE}:{quality.CMAKE}"],
        cwd=SOURCE_ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    blob = run("hash-object", "-w", "--stdin", stdin=old)
    run("update-index", "--cacheinfo", f"100644,{blob},{quality.CMAKE}")
    tree = run("write-tree")
    commit = run("commit-tree", tree, "-p", "HEAD", "-m", "step 5 base stand-in")
    index.unlink()
    return commit


def setup(root: Path, scenario: dict, faults: dict | None = None) -> dict:
    agent = ["python3", str(DRYRUN_DIR / "fake_agent.py")]
    consumer_bin = root / "consumer-bin"
    consumer_bin.mkdir(parents=True)
    (consumer_bin / "cmake").write_text(
        sandbox.TOOL_WRAPPER.format(script=DRYRUN_DIR / "fake_cmake.py")
    )
    (consumer_bin / "cmake").chmod(0o755)
    ctx = sandbox.setup(
        root,
        scenario,
        step=HARNESS,
        branch=BRANCH,
        trailer=TRAILER,
        sources=[(PKG, ("__pycache__",), SOURCE_COMMIT)],
        stand_ins={
            DESIGN: git("show", f"{SOURCE_COMMIT}:{DESIGN}", cwd=SOURCE_ROOT),
            DEFAULTS: (SOURCE_ROOT / DEFAULTS).read_text(),
        },
        agent=agent,
        colcon=["python3", str(DRYRUN_DIR / "fake_colcon.py")],
        settings={
            "gemini": {
                "command": [*agent, "gemini"],
                "model": "fake-gemini",
                "timeout_s": 60,
            },
            "max_fix_repairs": 3,
            "max_static_repairs": 3,
            "max_sanitize_repairs": 2,
            "sanitize": {"prefix": PREFIX},
            "test_env": dict(TEST_ENV),
            "test_repeat_runs": 5,
            "env_path_prepend": [str(consumer_bin)],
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
            "interface": {"clang": ["clang++-20"]},
            "build_model": {"cmake": [REAL_CMAKE]},
            "complexity": {
                "clang_tidy": ["python3", str(FAKE_COMPLEXITY)],
            },
        },
        accounts=True,
        faults=faults,
    )
    settings = json.loads(ctx["settings"].read_text())
    settings["step5_base"] = make_step5_base(ctx["work"], root)
    ctx["settings"].write_text(json.dumps(settings, indent=2))
    (root / "camera-env.sh").write_text(ENV_SCRIPT.format(work=ctx["work"]))
    return ctx


def update_scenario(ctx: dict, part: str, **values) -> None:
    data = json.loads(ctx["scenario"].read_text())
    data.setdefault(part, {}).update(values)
    ctx["scenario"].write_text(json.dumps(data, indent=2))


# --- Helpers ------------------------------------------------------------------


def plain_order() -> list[str]:
    order = ["baseline", "baseline-tidy", "baseline-includes"]
    for n in quality.ROUNDS:
        for part in quality.ROUND_PIPELINE:
            numbered = part not in ("audit", "defect", "fix", "static")
            order.append(f"r{n}-{part}-1" if numbered else f"r{n}-{part}")
    return order + ["report"]


def outside_paths(ctx: dict) -> list[str]:
    return sorted(
        p
        for p in sandbox.touched_paths(ctx)
        if p not in ALLOWED and not p.startswith(OUT + "/")
    )


def trailers_ok(ctx: dict) -> tuple[bool, str]:
    base = git("rev-list", "--max-parents=0", "HEAD", cwd=ctx["work"]).strip()
    bad = []
    for commit in git("rev-list", f"{base}..HEAD", cwd=ctx["work"]).split():
        body = git("log", "-1", "--format=%B", commit, cwd=ctx["work"])
        keys = [
            line.split(":")[0] for line in body.splitlines() if line.startswith("Step")
        ]
        staged = {f"{TRAILER}-Stage", f"{TRAILER}-Attempt", f"{TRAILER}-Tool"} <= set(
            keys
        )
        if (
            not keys
            or any(not k.startswith(f"{TRAILER}-") for k in keys)
            or not (staged or keys == [f"{TRAILER}-Event"])
        ):
            bad.append(commit[:10])
    return not bad, f"bad commits: {bad}"


def run_folder_names(ctx: dict) -> list[str]:
    return sorted(
        str(p.relative_to(ctx["run_dir"]))
        for p in ctx["run_dir"].rglob("*")
        if p.is_dir() and p.name in ("build", "install", "log")
    )


def colcon_calls(ctx: dict) -> list[dict]:
    return [json.loads(line) for line in lines_of(ctx, "colcon.log")]


def common_end_checks(c: Checks, ctx: dict, name: str) -> None:
    outside = outside_paths(ctx)
    c.check(
        not outside,
        f"{name}: commits touch only Pass A files in scope and output paths",
        f"outside: {outside}",
    )
    c.check(
        sandbox.one_commit_per_attempt(ctx),
        f"{name}: each stage attempt has at most one checkpoint commit",
    )
    ok, detail = trailers_ok(ctx)
    c.check(ok, f"{name}: each run commit carries {TRAILER} trailers", detail)
    c.check(not drivers_left(), f"{name}: no driver process is left")
    names = run_folder_names(ctx)
    c.check(
        not names,
        f"{name}: the run folder holds no folder named build, install, or log",
        str(names),
    )
    run_md = committed(ctx, f"{OUT}/RUN.md")
    c.check(
        run_md.startswith("# Step 5 quality (Pass A: production) run")
        and "## Camera" not in run_md,
        f"{name}: RUN.md names Pass A and has no camera section",
    )
    status = git("status", "--porcelain", cwd=ctx["work"]).strip()
    c.check(status == "", f"{name}: the worktree is clean", status[:200])
    calls = colcon_calls(ctx)
    c.check(
        calls and all(x["domain"] == "42" and x["range"] == "LOCALHOST" for x in calls),
        f"{name}: each colcon call runs in the test environment",
    )
    inside = [json.loads(line)["inside"] for line in lines_of(ctx, "includes.log")]
    c.check(
        not any(inside),
        f"{name}: the include audit gets no variable that points into the checkout",
        str([i for i in inside if i])[:200],
    )


def check_complete(c: Checks, ctx: dict, name: str, code: int) -> dict:
    state = state_of(ctx)
    c.check(
        code == 0
        and state["status"] == "complete"
        and state.get("final_push") == "verified"
        and remote_head(ctx) == local_head(ctx),
        f"{name}: the run completes and the remote has the final commit",
        f"exit {code}, status {state['status']}, {state.get('stop_reason', '')[:300]}",
    )
    return state


def failed_ids(state: dict, stage: str) -> list[str]:
    return [
        x["id"] for x in state["stages"][stage]["result"]["checks"] if not x["passed"]
    ]


def account_used(state: dict, stage: str) -> str:
    st = state["stages"][stage]
    if not st["attempts"]:
        return "-"
    return st["attempts"][-1].get("account") or st["tool"]


def agent_calls(ctx: dict) -> dict[str, list[tuple[str, str]]]:
    calls: dict[str, list[tuple[str, str]]] = {}
    for line in lines_of(ctx, "agents.log"):
        _, tool, stage, _, config, _ = line.split()
        calls.setdefault(stage, []).append((tool, config))
    return calls


def expected_call(ctx: dict, account: str) -> tuple[str, str]:
    if account in ("codex", "gemini"):
        return account, ctx["env"]["CLAUDE_CONFIG_DIR"]
    if account == "personal":
        return "claude", "-"
    return "claude", str(ctx["root"] / "claude-work")


def wanted_account(stage_id: str, state: dict) -> str:
    kind = state["stages"][stage_id]["kind"]
    number, part = int(kind[1]), kind.split("-", 1)[1]
    return quality.ROTATION[number][ROLE[part]]


def check_accounts(
    c: Checks, ctx: dict, state: dict, name: str, stages: list[str]
) -> None:
    calls = agent_calls(ctx)
    bad = []
    for stage_id in stages:
        want = wanted_account(stage_id, state)
        used = account_used(state, stage_id)
        wanted_call = expected_call(ctx, want)
        if (
            used != want
            or any(call != wanted_call for call in calls.get(stage_id, []))
            or not calls.get(stage_id)
        ):
            bad.append(f"{stage_id} used {used} {calls.get(stage_id)}, want {want}")
    c.check(
        not bad,
        f"{name}: each agent stage runs on the account/tool of the rotation table",
        "; ".join(bad) or ", ".join(f"{s} {account_used(state, s)}" for s in stages),
    )


def bug_scenario(
    root: Path,
    c: Checks,
    name: str,
    plan: dict,
    failing: str,
    ids: list[str],
    words: list[str],
) -> dict:
    ctx = setup(root, {"stages": plan})
    code = run_once(ctx, f"run1 ({name})")
    state = check_complete(c, ctx, name, code)
    result = state["stages"][failing]["result"]
    c.check(
        result["passed"] is False
        and failed_ids(state, failing) == ids
        and result["repairable"]
        and all(w in result["detail"] for w in words),
        f"{name}: {failing} fails only {', '.join(ids)} and names the cause",
        f"{failed_ids(state, failing)} {result['detail'][:400]}",
    )
    position = state["order"].index(failing)
    repair_id = state["order"][position + 1]
    number = failing[1]
    c.check(
        repair_id.startswith(f"r{number}-fix-repair-")
        and state["stages"][repair_id]["status"] == "done",
        f"{name}: the failure adds a repair on the fix account",
        " ".join(state["order"][position : position + 3]),
    )
    if "repair" in repair_id:
        check_accounts(c, ctx, state, name, [repair_id])
    common_end_checks(c, ctx, name)
    return ctx


# --- Scenarios ----------------------------------------------------------------


def units_scenario(root: Path, c: Checks) -> None:
    units.run(root, c, SOURCE_COMMIT, STEP5_BASE)


def success_scenario(root: Path, c: Checks) -> None:
    ctx = setup(root, {})
    name = "success"
    code = run_once(ctx, "run1 (Pass A success path)")
    state = check_complete(c, ctx, name, code)
    c.check(
        state["order"] == plain_order(),
        "success: both rounds run in the pipeline order (including rN-sanitize)",
        " ".join(state["order"]),
    )
    agents = [
        s
        for s in state["order"]
        if state["stages"][s]["tool"] != "harness"
        and state["stages"][s]["status"] == "done"
    ]
    check_accounts(c, ctx, state, name, agents)
    c.check(
        [account_used(state, s) for s in ("r1-audit", "r1-fix", "r2-audit", "r2-fix")]
        == ["gemini", "work", "codex", "gemini"],
        "success: round 1 audits on Gemini and fixes on Claude work; round 2 audits on Codex and fixes on Gemini",
    )
    skipped = [s for s in state["order"] if state["stages"][s]["status"] == "skipped"]
    want_skipped = [
        f"r{n}-{p}" if p in ("defect", "static") else f"r{n}-{p}-1"
        for n in quality.ROUNDS
        for p in (
            "defect",
            "defect-verify",
            "static",
            "recheck",
            "tidy-gate",
            "includes-gate",
        )
    ]
    c.check(
        skipped == want_skipped,
        "success: skips defect, defect-verify, static, recheck, and static gates when clean",
        " ".join(skipped),
    )
    base = state["stages"]["baseline"]["result"]
    c.check(
        base["passed"]
        and sum(len(v) for v in base["case_lists"].values()) == 80
        and len(base["interface"]["declarations"][quality.HEADER]) > 20
        and len(base["interface"]["declarations"][quality.TEST_ACCESS]) >= 2
        and len(base["model"]["targets"]) >= 12
        and base["metrics"]["size"]["groups"]["production"]["comment_lines"] == 322,
        "success: baseline records 80 cases, frozen interfaces, build model, and baseline metrics",
    )
    scope_md = committed(ctx, f"{OUT}/scope.md")
    c.check(
        "Lines 109 to 171:" in scope_md and "venimapping_camera_acquisition" in scope_md,
        "success: scope.md lists the exact step 5 open lines of CMakeLists.txt",
    )
    checks_list = state["stages"]["r1-check-1"]["result"]["checks"]
    c.check(
        [x["id"] for x in checks_list] == CHECK_IDS
        and all(x["passed"] for x in checks_list),
        "success: r1-check-1 runs Q1..Q7 and Q9..Q15 in order and each passes",
        " ".join(x["id"] for x in checks_list),
    )
    san = state["stages"]["r1-sanitize-1"]["result"]
    san_ids = [x["id"] for x in san["checks"]]
    c.check(
        san["passed"] and san_ids == ["tsan", "asan", "Q15"],
        "success: r1-sanitize-1 runs tsan, asan, and Q15 and passes",
        str(san_ids),
    )
    calls = colcon_calls(ctx)
    tsan_calls = [x for x in calls if x.get("tsan_options")]
    asan_calls = [x for x in calls if x.get("asan_options")]
    c.check(
        bool(tsan_calls)
        and all(
            "detect_deadlocks=1" in x["tsan_options"]
            and x["no_randomize"]
            for x in tsan_calls
            if x["command"] == "test"
        )
        and bool(asan_calls)
        and all(
            "detect_leaks=1" in x["asan_options"]
            and x["no_randomize"]
            for x in asan_calls
            if x["command"] == "test"
        ),
        "success: sanitizer test runs execute under setarch -R with TSAN_OPTIONS and ASAN_OPTIONS",
    )
    repeats = [
        x
        for x in calls
        if x["command"] == "test"
        and "-R" in x["args"]
        and not x.get("tsan_options")
        and not x.get("asan_options")
    ]
    c.check(
        len(repeats) == 5 * 2 * 3,
        "success: baseline and each round check run both controller targets 5 times each (30 repeat runs)",
        f"{len(repeats)} repeated runs",
    )
    report = committed(ctx, f"{OUT}/report.md")
    final = report.split("## Final state", 1)[-1]
    c.check(
        "## Size, comments, and complexity" in report
        and "### Sanitizers" in report
        and "- Sanitizers: r2-sanitize-1 PASS" in final
        and "  - tsan: PASS." in final
        and "  - asan: PASS." in final
        and "- clang-tidy: r2-tidy-1 PASS" in final
        and "- Include audit: r2-includes-1 PASS" in final
        and "## Design citations of `CMakeLists.txt`" in report,
        "success: report renders Sanitizers, metrics, citations, and final state",
    )
    stages = [line.split()[2:] for line in lines_of(ctx, "agents.log")]
    c.check(
        stages and all(x[0] == x[3] for x in stages),
        "success: each agent gets its stage id in STEP5_QUALITY_A_STAGE",
    )
    common_end_checks(c, ctx, name)


def scope_scenario(root: Path, c: Checks) -> None:
    ctx = setup(root, {"stages": {"r1-fix": {"attempts": ["fake-gateway", "ok"]}}})
    name = "scope"
    code = run_once(ctx, "run1 (Pass A fix writes out-of-scope fake)")
    state = state_of(ctx)
    c.check(
        code == 2
        and state["stages"]["r1-fix"]["status"] == "failed"
        and f"unexpected output {PKG}/test/fakes/fake_camera_gateway.cpp"
        in state["stop_reason"],
        "scope: writing an out-of-scope fake file fails the stage before import",
    )
    code = run_once(ctx, "run2 (resume)")
    state = check_complete(c, ctx, name, code)
    c.check(
        outcomes(state, "r1-fix") == ["error", "ok"]
        and account_used(state, "r1-fix") == "work",
        "scope: resume runs r1-fix again on Claude work",
    )
    common_end_checks(c, ctx, name)


def partial_cmake_scenario(root: Path, c: Checks) -> None:
    bug_scenario(
        root,
        c,
        "partial_cmake",
        {"r1-fix": {"bugs": ["partial_cmake"]}},
        "r1-check-1",
        ["Q1"],
        ["CMakeLists.txt changes frozen lines outside the step 5 hunks"],
    )


def interface_scenario(root: Path, c: Checks) -> None:
    bug_scenario(
        root,
        c,
        "interface",
        {"r1-fix": {"bugs": ["signature"]}},
        "r1-check-1",
        ["Q7"],
        ["acquisition_controller.hpp", "feed_open"],
    )


def header_scope_scenario(root: Path, c: Checks) -> None:
    bug_scenario(
        root,
        c,
        "header_scope",
        {"r1-fix": {"bugs": ["header_scope"]}},
        "r1-check-1",
        ["Q7", "Q14"],
        ["GetImageOptions", "forbidden symbols outside a comment"],
    )


def no_ros_scenario(root: Path, c: Checks) -> None:
    bug_scenario(
        root,
        c,
        "no_ros",
        {"r1-fix": {"bugs": ["rclcpp_link"]}},
        "r1-check-1",
        ["Q9", "Q10", "Q13", "Q14"],
        ["must stay ROS-free"],
    )


def comments_and_complexity_scenario(root: Path, c: Checks) -> None:
    ctx = bug_scenario(
        root,
        c,
        "comments_complexity",
        {"r1-fix": {"bugs": ["comments"]}, "r2-fix": {"bugs": ["complex"]}},
        "r1-check-1",
        ["Q12"],
        ["production comment lines grew"],
    )
    state = state_of(ctx)
    c.check(
        failed_ids(state, "r2-check-1") == ["Q13"],
        "comments_complexity: round 2 catches complexity rise in Q13",
    )


def defects_scenario(root: Path, c: Checks) -> None:
    ctx = setup(root, {"stages": {"r1-audit": {"defects": 1, "deferred": True}}})
    name = "defects"
    code = run_once(ctx, "run1 (Pass A defect finding)")
    state = check_complete(c, ctx, name, code)
    defect = state["stages"]["r1-defect"]
    verify = state["stages"]["r1-defect-verify-1"]
    ids = [x["id"] for x in verify["result"]["checks"]]
    c.check(
        defect["status"] == "done"
        and account_used(state, "r1-defect") == "work"
        and verify["result"]["passed"]
        and "Q12" not in ids
        and "Q13" not in ids
        and "Q7" in ids
        and state["stages"]["r2-defect"]["status"] == "skipped",
        "defects: r1-defect runs on work, defect-verify omits Q12/Q13, round 2 skips r2-defect",
        " ".join(ids),
    )
    common_end_checks(c, ctx, name)


def statics_scenario(root: Path, c: Checks) -> None:
    ctx = setup(root, {"stages": {"r1-fix": {"bugs": ["tidy", "include"]}}})
    name = "statics"
    code = run_once(ctx, "run1 (Pass A static findings)")
    state = check_complete(c, ctx, name, code)
    c.check(
        state["stages"]["r1-static"]["status"] == "done"
        and account_used(state, "r1-static") == "personal"
        and state["stages"]["r1-recheck-1"]["result"]["passed"]
        and state["stages"]["r1-tidy-gate-1"]["result"]["passed"]
        and state["stages"]["r1-includes-gate-1"]["result"]["passed"],
        "statics: r1-static fixes tidy and include findings on personal and passes recheck + gates",
    )
    check_accounts(c, ctx, state, name, ["r1-static"])
    common_end_checks(c, ctx, name)


def sanitize_repair_scenario(root: Path, c: Checks) -> None:
    ctx = setup(
        root,
        {"stages": {"r1-fix": {"bugs": ["tsan"]}, "r2-fix": {"bugs": ["asan"]}}},
    )
    name = "sanitize_repair"
    code = run_once(ctx, "run1 (r1 TSan failure + r2 ASan failure)")
    state = check_complete(c, ctx, name, code)
    r1_san = state["stages"]["r1-sanitize-1"]["result"]
    r2_san = state["stages"]["r2-sanitize-1"]["result"]
    c.check(
        failed_ids(state, "r1-sanitize-1") == ["tsan"]
        and "ThreadSanitizer reports" in r1_san["detail"]
        and state["stages"]["r1-sanitize-2"]["result"]["passed"]
        and failed_ids(state, "r2-sanitize-1") == ["asan"]
        and "AddressSanitizer reports" in r2_san["detail"]
        and state["stages"]["r2-sanitize-2"]["result"]["passed"],
        "sanitize_repair: TSan in round 1 and ASan in round 2 each trigger repair on fix account and pass on retry",
        f"r1={failed_ids(state, 'r1-sanitize-1')} r2={failed_ids(state, 'r2-sanitize-1')}",
    )
    check_accounts(c, ctx, state, name, ["r1-fix-repair-1", "r2-fix-repair-1"])
    r1_prompt = (ctx["state"] / "r1-fix-repair-1.prompt.md").read_text()
    c.check(
        "gtest-thread/" in r1_prompt and "gtest-address/" in r1_prompt,
        "sanitize_repair: repair prompt documents gtest-thread/ and gtest-address/ logs",
    )
    common_end_checks(c, ctx, name)


def quota_scenario(root: Path, c: Checks) -> None:
    ctx = setup(
        root,
        {
            "stages": {
                "r1-audit": {"attempts": ["quota-usage:2", "ok"]},
                "r1-fix": {"attempts": ["quota-epoch:2", "ok"]},
            }
        },
    )
    name = "quota"
    code = run_once(ctx, "run1 (Gemini usage quota + Claude work quota)")
    state = check_complete(c, ctx, name, code)
    audit_attempts = state["stages"]["r1-audit"]["attempts"]
    fix_attempts = state["stages"]["r1-fix"]["attempts"]
    c.check(
        [a["outcome"] for a in audit_attempts] == ["quota", "ok"]
        and all(call[0] == "gemini" for call in agent_calls(ctx)["r1-audit"])
        and [a["outcome"] for a in fix_attempts] == ["quota", "ok"]
        and [a["account"] for a in fix_attempts] == ["work", "work"],
        "quota: Gemini pauses via usage subcommand and Claude work waits on its pinned account",
    )
    common_end_checks(c, ctx, name)


def build_repair_scenario(root: Path, c: Checks) -> None:
    ctx = bug_scenario(
        root,
        c,
        "repair",
        {"r1-fix": {"bugs": ["build_error"]}},
        "r1-check-1",
        ["Q2"],
        ["colcon build"],
    )
    state = state_of(ctx)
    ran = [x["id"] for x in state["stages"]["r1-check-1"]["result"]["checks"]]
    c.check(
        ran == ["Q1", "Q2", "Q7", "Q9", "Q10", "Q11", "Q12", "Q13", "Q15"],
        "repair: a failed build still runs Pass A source_checks (omitting Q14)",
        " ".join(ran),
    )


def flaky_and_driver_scenario(root: Path, c: Checks) -> None:
    bug_scenario(
        root,
        c,
        "flaky",
        {"r1-fix": {"bugs": ["flaky"]}},
        "r1-check-1",
        ["Q6"],
        ["test_acquisition_controller failed in run 3 of 5", "Controller.ColdFeedOrder failed"],
    )
    droot = root / "driver"
    ctx = setup(droot, {"colcon": {"decoy_on_build": 2}})
    code = run_once(ctx, "run1 (driver starts during r1-check-1 build)")
    state = state_of(ctx)
    decoy = int((ctx["state"] / "decoy.pid").read_text())
    c.check(
        code == 2
        and state["stages"]["r1-check-1"]["status"] == "failed"
        and state["stages"]["r1-check-1"]["result"]["repairable"] is False
        and "Q15: before colcon test" in state["stop_reason"],
        "driver: driver process stops the run without repair",
    )
    os.kill(decoy, signal.SIGTERM)
    time.sleep(0.5)
    update_scenario(ctx, "colcon", decoy_on_build=0)
    code = run_once(ctx, "run2 (resume after driver stops)")
    check_complete(c, ctx, "driver", code)
    common_end_checks(c, ctx, "driver")


def resume_scenario(root: Path, c: Checks) -> None:
    ctx = setup(root, {"stages": {"r2-fix": {"attempts": ["sleep:60", "ok"]}}})
    name = "resume"
    code, orphan = interrupt(
        ctx, "run0 (Ctrl-C during Gemini r2-fix)", "r2-fix.sleeping", signal.SIGINT
    )
    state = state_of(ctx)
    c.check(
        code != 0 and state["stages"]["r2-fix"]["status"] == "running",
        "resume: Ctrl-C interrupts round 2 Gemini fix",
    )
    code = run_once(ctx, "run1 (resume)")
    state = check_complete(c, ctx, name, code)
    c.check(
        not Path(f"/proc/{int(orphan)}").exists()
        and [a["outcome"] for a in state["stages"]["r2-fix"]["attempts"]]
        == ["interrupted", "ok"]
        and agent_calls(ctx)["r2-fix"] == [expected_call(ctx, "gemini")] * 2,
        "resume: resumes r2-fix on Gemini cleanly",
    )
    common_end_checks(c, ctx, name)


SCENARIOS = {
    "units": units_scenario,
    "success": success_scenario,
    "scope": scope_scenario,
    "partial_cmake": partial_cmake_scenario,
    "interface": interface_scenario,
    "header_scope": header_scope_scenario,
    "no_ros": no_ros_scenario,
    "comments_complexity": comments_and_complexity_scenario,
    "defects": defects_scenario,
    "statics": statics_scenario,
    "sanitize_repair": sanitize_repair_scenario,
    "quota": quota_scenario,
    "repair": build_repair_scenario,
    "flaky_driver": flaky_and_driver_scenario,
    "resume": resume_scenario,
}


def main() -> int:
    for tool in ("clang++-20", "cmake", "setarch"):
        if not shutil.which(tool):
            sys.exit(f"the dry run needs {tool}")
    upstream = Path.home() / "workspace/upstream/ros2-jazzy/install/setup.bash"
    if not upstream.is_file():
        sys.exit(f"the dry run needs the upstream ROS install: {upstream}")
    return sandbox.main(SCENARIOS, sys.argv)


if __name__ == "__main__":
    sys.exit(main())
