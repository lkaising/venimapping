# ------------------------------------------------------------------------------
#  Filename: dryrun.py
#
#  Purpose:  Runs the step 4 quality runner against a throwaway repository and
#            remote, with fake agents, a fake colcon, a fake clang-tidy, and a
#            fake include audit. The package source comes from a fixed
#            commit. The interface, test strength, and build model checks run
#            the real clang and cmake on the real files, in the ROS
#            environment of the upstream install. Checks the shared quality
#            features, then the success path and each failure path.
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
import sys
import time
from pathlib import Path

# --- Configuration ------------------------------------------------------------

DRYRUN_DIR = Path(__file__).resolve().parent
STEP_DIR = DRYRUN_DIR.parent
HARNESS_DIR = STEP_DIR.parent / "image-acquisition-harness"
STEP23Q_DIR = STEP_DIR.parent / "image-acquisition-step-2-3-quality"
SOURCE_ROOT = STEP_DIR.parents[2]
HARNESS = "docs/architecture/image-acquisition-step-4-quality"
OUT = f"{HARNESS}/output"
PKG = "src/venimapping_camera"
DEFAULTS = ".devcontainer/colcon-defaults.yaml"
DESIGN = "docs/architecture/image-acquisition-design.md"
BRANCH = "feat/dryrun-step4-quality"
TRAILER = "Step4-Quality"
# The package source of the dry run: the step 4 code after the clang-tidy
# fixes. The changes of a real run do not reach the dry run.
SOURCE_COMMIT = "0e5ebb5"
TEST_ENV = {"ROS_DOMAIN_ID": "42", "ROS_AUTOMATIC_DISCOVERY_RANGE": "LOCALHOST"}
FAKE_TOOLS = STEP23Q_DIR / "dryrun" / "fake_tools.py"
CHECK_IDS = [f"Q{n}" for n in range(1, 16)]

sys.dont_write_bytecode = True
sys.path.insert(0, str(HARNESS_DIR / "dryrun"))
sys.path.insert(0, str(HARNESS_DIR))
sys.path.insert(0, str(STEP_DIR))
sys.path.insert(0, str(DRYRUN_DIR))
import fake_agent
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


# --- Setup --------------------------------------------------------------------

# The env script of the dry run. It sources the upstream ROS install, so that
# the scratch configure finds each package, and keeps the PATH, so that the
# fake ros2 and the fake git stay first and no real ros2 or colcon runs. Like
# scripts/env.sh, it adds this worktree's overlay after a build.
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


def base_cmake() -> str:
    """The CMake file of the run base, with one PRIVATE include directory
    that no source needs, so that a fix can remove it."""
    text = git("show", f"{SOURCE_COMMIT}:{quality.CMAKE}", cwd=SOURCE_ROOT)
    anchor = "  target_link_libraries(test_acquisition_error venimapping_camera_gateway_api)\n"
    assert anchor in text
    return text.replace(anchor, anchor + fake_agent.UNUSED_INCLUDE)


def setup(root: Path, scenario: dict, faults: dict | None = None) -> dict:
    ctx = sandbox.setup(
        root,
        scenario,
        step=HARNESS,
        branch=BRANCH,
        trailer=TRAILER,
        sources=[(PKG, ("__pycache__",), SOURCE_COMMIT)],
        stand_ins={
            DESIGN: git("show", f"{SOURCE_COMMIT}:{DESIGN}", cwd=SOURCE_ROOT),
            quality.CMAKE: base_cmake(),
            DEFAULTS: (SOURCE_ROOT / DEFAULTS).read_text(),
        },
        agent=["python3", str(DRYRUN_DIR / "fake_agent.py")],
        colcon=["python3", str(DRYRUN_DIR / "fake_colcon.py")],
        settings={
            "max_fix_repairs": 3,
            "max_static_repairs": 3,
            "test_env": dict(TEST_ENV),
            "test_repeat_runs": 5,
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
            "build_model": {"cmake": ["cmake"]},
            "complexity": {
                "clang_tidy": ["python3", str(DRYRUN_DIR / "fake_complexity.py")]
            },
        },
        accounts=True,
        faults=faults,
    )
    (root / "camera-env.sh").write_text(ENV_SCRIPT.format(work=ctx["work"]))
    return ctx


def update_scenario(ctx: dict, part: str, **values) -> None:
    data = json.loads(ctx["scenario"].read_text())
    data.setdefault(part, {}).update(values)
    ctx["scenario"].write_text(json.dumps(data, indent=2))


# --- Helpers ------------------------------------------------------------------


def plain_order() -> list[str]:
    """The stage ids of a run with no repair."""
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
    """Each run commit has the step trailers and names a stage or an event."""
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
        f"{name}: commits touch only the files in scope and output paths",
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
        run_md.startswith("# Step 4 quality run") and "## Camera" not in run_md,
        f"{name}: RUN.md names the step and has no camera section",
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
    stage = state["stages"][stage]
    if not stage["attempts"]:
        return "-"
    return stage["attempts"][-1].get("account") or stage["tool"]


def agent_calls(ctx: dict) -> dict[str, list[tuple[str, str]]]:
    """Returns the (tool, config folder) of each call of each stage."""
    calls: dict[str, list[tuple[str, str]]] = {}
    for line in lines_of(ctx, "agents.log"):
        _, tool, stage, _, config, _ = line.split()
        calls.setdefault(stage, []).append((tool, config))
    return calls


def expected_call(ctx: dict, account: str) -> tuple[str, str]:
    if account == "codex":
        return "codex", ctx["env"]["CLAUDE_CONFIG_DIR"]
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
    """Each agent stage ran on the account of the rotation table."""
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
        f"{name}: each agent stage runs on the account of the rotation table",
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
    """A fix adds bugs, a check fails, and a repair on the same account fixes
    it. plan maps each stage to its plan."""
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
        and state["stages"][repair_id]["status"] == "done"
        and state["stages"][state["order"][position + 2]]["result"]["passed"],
        f"{name}: the failure adds a repair on the fix account, and the check after it passes",
        " ".join(state["order"][position : position + 3]),
    )
    if "repair" in repair_id:
        check_accounts(c, ctx, state, name, [repair_id])
    path = ctx["state"] / f"{repair_id}.prompt.md"
    prompt = path.read_text() if path.is_file() else ""
    c.check(
        failing in prompt and "checks.md" in prompt,
        f"{name}: the repair prompt carries the failure and the logs",
    )
    common_end_checks(c, ctx, name)
    return ctx


# --- Scenarios ----------------------------------------------------------------


def units_scenario(root: Path, c: Checks) -> None:
    units.run(root, c, SOURCE_COMMIT)


def success_scenario(root: Path, c: Checks) -> None:
    ctx = setup(root, {})
    name = "success"
    code = run_once(ctx, "run1 (the success path)")
    state = check_complete(c, ctx, name, code)
    c.check(
        state["order"] == plain_order(),
        "success: both rounds run in the pipeline order",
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
        == ["codex", "work", "personal", "codex"],
        "success: round 1 audits on Codex and fixes on Claude work, round 2 audits on "
        "Claude personal and fixes on Codex",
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
        "success: with no defect and no tool finding, each round skips the defect "
        "stage, its checks, the static fixes, and the checks that would see no change",
        " ".join(skipped),
    )
    run_md = committed(ctx, f"{OUT}/RUN.md")
    subjects = git("log", "--format=%s", cwd=ctx["work"])
    defect = state["stages"]["r1-defect"]["result"]
    c.check(
        "no defect findings" in defect["detail"]
        and "| r1-defect | claude (work) | skipped |" in run_md
        and "| r1-static | claude (personal) | skipped |" in run_md
        and "record the skipped r1-defect stage" in subjects
        and "record the skipped r1-static stage" in subjects,
        "success: the skipped defect and static stages are recorded with their "
        "reasons in the state, RUN.md, and a commit",
        defect["detail"],
    )
    base = state["stages"]["baseline"]["result"]
    c.check(
        base["passed"]
        and sum(len(v) for v in base["case_lists"].values()) == 28
        and len(base["interface"]["declarations"][quality.HEADER]) == 16
        and base["strength"]["counts"]["Adapter.Conversion"] == 12
        and len(base["strength"]["constants"]) == 5
        and len(base["model"]["targets"]) == 11
        and len(base["citations"]) == 13
        and base["metrics"]["complexity"]["groups"]["production"]["complexity"] > 0,
        "success: the baseline records the 28 cases, the 16 frozen declarations, the "
        "test constants and counts, the build model, the 13 design citations, and the "
        "measures",
    )
    statics = [
        state["stages"][s]["result"] for s in ("baseline-tidy", "baseline-includes")
    ]
    c.check(
        all(r["passed"] and r["gate"] and not r["count"] for r in statics),
        "success: clang-tidy and the include audit report zero findings at the run base",
    )
    checks = state["stages"]["r1-check-1"]["result"]["checks"]
    c.check(
        [x["id"] for x in checks] == CHECK_IDS and all(x["passed"] for x in checks),
        "success: r1-check-1 runs Q1 to Q15 in order and each passes",
        " ".join(x["id"] for x in checks),
    )
    calls = colcon_calls(ctx)
    repeats = [x for x in calls if x["command"] == "test" and "-R" in x["args"]]
    c.check(
        len(repeats) == 5 * 3,
        "success: the baseline and each round check run test_vimbax_frame_source 5 "
        "times in a row",
        f"{len(repeats)} repeated runs",
    )
    report = committed(ctx, f"{OUT}/report.md")
    final = report.split("## Final state", 1)[-1]
    c.check(
        "## Size, comments, and complexity" in report
        and "## Run target" in report
        and "The run did not meet the target" in report
        and "## Design citations of `CMakeLists.txt`" in report
        and report.count("| `CMakeLists.txt:") == 13
        and "## Deferred findings" in report
        and "## Removed private build items" in report
        and "| r1-fix | 2 | 0 | -2 | 0 | -2 |" in report
        and "- clang-tidy: r2-tidy-1 PASS" in final
        and "- Include audit: r2-includes-1 PASS" in final
        and "gate-1 skipped" not in final,
        "success: the report has the measures, the run target, the 13 citations, the "
        "deferred findings, the line deltas, and a final state with the last tool runs",
    )
    metrics_md = committed(ctx, f"{OUT}/metrics.md")
    c.check(
        "| baseline |" in metrics_md
        and "| r2-check-1 |" in metrics_md
        and "0.020 comment lines per code line" in metrics_md,
        "success: metrics.md gives the measures after each stage and the reference "
        "density",
    )
    audit = " ".join((ctx["state"] / "r1-audit.prompt.md").read_text().split())
    c.check(
        all(
            text in audit
            for text in (
                "Concrete, acceptable",
                "Shallow, not acceptable",
                "could not apply without guessing is not a finding",
                "Its focus is full",
                "Delete is the default",
                "Remove a wrapper that only forwards",
                "Removal is a first-rank goal",
                "19 comment lines in 958 code lines",
                "0.020 comment lines per code line",
                "vimbax_camera_gateway.hpp",
                'Section 7, "Data plane"',
                'Section 9, "Error vocabulary"',
                'Section 11, "Testing"',
                'Section 12, "Proposed source tree"',
                'Section 13, "Step 4. VimbaX frame source"',
                "Do not start a camera driver, a ROS launch, a ROS node, or a ROS command",
                "Do not run `colcon`",
                "The folders are none",
                "A file over 500 lines gets a deferred finding",
            )
        ),
        "success: the audit prompt carries the checklist, the example, the focus, the "
        "reference density, the design sections, and the command rules",
    )
    later = " ".join((ctx["state"] / "r2-audit.prompt.md").read_text().split())
    c.check(
        f"`{OUT}/r1/`" in later
        and "Its focus is reduction" in later
        and "Check of the earlier fixes" in later,
        "success: the round 2 audit prompt has the reduction focus and points at round 1",
    )
    fix = " ".join((ctx["state"] / "r1-fix.prompt.md").read_text().split())
    c.check(
        "Apply each concrete finding in full" in fix
        and "Do not apply a lighter version" in fix
        and "Reject a finding that adds a comment without a named constraint" in fix
        and "is not `defect`" in fix
        and f"{OUT}/r1/fixes.json" in fix,
        "success: the fix prompt carries the full-apply rule and the comment rule",
    )
    r2 = state["stages"]["r2-audit"]["result"]
    c.check(
        len(r2["earlier_fixes"]) == 2,
        "success: the round 2 audit gives a verdict on each round 1 fix",
    )
    stages = [line.split()[2:] for line in lines_of(ctx, "agents.log")]
    c.check(
        stages and all(x[0] == x[3] for x in stages),
        "success: each agent gets its stage id in STEP4_QUALITY_STAGE",
    )
    common_end_checks(c, ctx, name)


def scope_scenario(root: Path, c: Checks) -> None:
    ctx = setup(root, {"stages": {"r1-fix": {"attempts": ["package-xml", "ok"]}}})
    name = "scope"
    code = run_once(ctx, "run1 (the fix writes package.xml)")
    state = state_of(ctx)
    c.check(
        code == 2
        and state["stages"]["r1-fix"]["status"] == "failed"
        and f"unexpected output {PKG}/package.xml" in state["stop_reason"],
        "scope: a fix that writes package.xml fails its stage",
        f"exit {code}, {state.get('stop_reason', '')[:200]}",
    )
    c.check(
        "out of scope" not in committed(ctx, f"{PKG}/package.xml"),
        "scope: nothing from the failed stage is imported",
    )
    code = run_once(ctx, "run2 (resume)")
    state = check_complete(c, ctx, name, code)
    c.check(
        outcomes(state, "r1-fix") == ["error", "ok"]
        and account_used(state, "r1-fix") == "work",
        "scope: the resume runs the fix again on the same account",
    )
    common_end_checks(c, ctx, name)


def interface_scenario(root: Path, c: Checks) -> None:
    bug_scenario(
        root,
        c,
        "interface",
        {"r1-fix": {"bugs": ["signature"]}},
        "r1-check-1",
        ["Q7"],
        ["vimbax_frame_source.hpp", "VimbaXFrameSource::create", "basic_string_view"],
    )


def strength_scenario(root: Path, c: Checks) -> None:
    ctx = bug_scenario(
        root,
        c,
        "strength",
        {"r1-fix": {"bugs": ["match_limit"]}, "r2-fix": {"bugs": ["assertion"]}},
        "r1-check-1",
        ["Q8"],
        ["kMatchLimit", "Int 2000", "Int 3000"],
    )
    state = state_of(ctx)
    second = state["stages"]["r2-check-1"]["result"]
    c.check(
        failed_ids(state, "r2-check-1") == ["Q8"]
        and "Adapter.Conversion has 11 EXPECT_ and ASSERT_ calls, not 12"
        in second["detail"],
        "strength: a removed assertion in Adapter.Conversion fails Q8",
        second["detail"][:200],
    )


def tests_scenario(root: Path, c: Checks) -> None:
    ctx = bug_scenario(
        root,
        c,
        "tests",
        {"r1-fix": {"bugs": ["rename"]}, "r2-fix": {"bugs": ["disable"]}},
        "r1-check-1",
        ["Q4", "Q5", "Q6", "Q8"],
        ["Adapter.TopicNames", "lost cases ['Adapter.TopicName']"],
    )
    state = state_of(ctx)
    second = state["stages"]["r2-check-1"]["result"]
    c.check(
        failed_ids(state, "r2-check-1") == ["Q4", "Q5", "Q6", "Q8", "Q11"]
        and "DISABLED_TopicName" in second["detail"],
        "tests: a disabled case fails the case list, the adapter cases, the repeated "
        "runs, the test strength, and the suppression checks",
        f"{failed_ids(state, 'r2-check-1')} {second['detail'][:200]}",
    )


def model_scenario(root: Path, c: Checks) -> None:
    ctx = bug_scenario(
        root,
        c,
        "model",
        {
            "r1-fix": {"bugs": ["public_link"]},
            "r2-fix": {"changes": ["reorder", "drop_include"]},
        },
        "r1-check-1",
        ["Q9"],
        [
            "venimapping_camera_vimbax_frame_source LINK_LIBRARIES adds PUBLIC sensor_msgs::"
        ],
    )
    state = state_of(ctx)
    second = state["stages"]["r2-check-1"]["result"]
    q9 = next(x for x in second["checks"] if x["id"] == "Q9")
    removed = second.get("model_removed") or []
    c.check(
        second["passed"]
        and removed
        == ["test_acquisition_error INCLUDE_DIRECTORIES PRIVATE <source>/src"]
        and "removed private items" in q9["detail"],
        "model: a fix that reorders CMakeLists.txt, removes a comment, and removes an "
        "unused PRIVATE include directory passes, and Q9 lists the removal",
        q9["detail"][:300],
    )
    report = committed(ctx, f"{OUT}/report.md")
    c.check(
        "- test_acquisition_error INCLUDE_DIRECTORIES PRIVATE <source>/src" in report,
        "model: the report lists the removed private include directory",
    )


def warning_scenario(root: Path, c: Checks) -> None:
    bug_scenario(
        root,
        c,
        "warning",
        {"r1-fix": {"bugs": ["drop_warning"]}},
        "r1-check-1",
        ["Q9"],
        ["drops the warning option -Wpedantic"],
    )


def comments_scenario(root: Path, c: Checks) -> None:
    bug_scenario(
        root,
        c,
        "comments",
        {"r1-fix": {"bugs": ["comments"]}},
        "r1-check-1",
        ["Q12"],
        ["production comment lines grew"],
    )


def complexity_scenario(root: Path, c: Checks) -> None:
    bug_scenario(
        root,
        c,
        "complexity",
        {"r1-fix": {"bugs": ["complex"]}},
        "r1-check-1",
        ["Q13"],
        ["production complexity rose", "dryrun_vimbax_frame_source"],
    )


def defects_scenario(root: Path, c: Checks) -> None:
    ctx = setup(root, {"stages": {"r1-audit": {"defects": 1, "deferred": True}}})
    name = "defects"
    code = run_once(ctx, "run1 (the round 1 audit has a defect finding)")
    state = check_complete(c, ctx, name, code)
    defect = state["stages"]["r1-defect"]
    verify = state["stages"]["r1-defect-verify-1"]
    subjects = git("log", "--format=%s", cwd=ctx["work"])
    c.check(
        defect["status"] == "done"
        and account_used(state, "r1-defect") == "work"
        and defect["attempts"][-1]["changed"] == [quality.SOURCE]
        and "fix(camera): apply the round 1 defect fixes" in subjects,
        "defects: r1-defect applies the defect finding on the fix account in its own commit",
    )
    ids = [x["id"] for x in verify["result"]["checks"]]
    c.check(
        verify["status"] == "done"
        and verify["result"]["passed"]
        and "Q12" not in ids
        and "Q13" not in ids
        and "Q7" in ids,
        "defects: the checks after the defect fix run without Q12 and Q13",
        " ".join(ids),
    )
    fix = state["stages"]["r1-fix"]["result"]
    c.check(
        [f["id"] for f in fix["fixes"]] == ["r1-1", "r1-2"]
        and [f["id"] for f in defect["result"]["fixes"]] == ["r1-3"],
        "defects: the fix stage answers only the other findings",
    )
    c.check(
        state["stages"]["r2-defect"]["status"] == "skipped",
        "defects: with no defect finding in round 2, the runner skips r2-defect",
    )
    r2 = state["stages"]["r2-audit"]["result"]
    report = committed(ctx, f"{OUT}/report.md")
    c.check(
        sorted(e["id"] for e in r2["earlier_fixes"]) == ["r1-1", "r1-2", "r1-3"]
        and "| r1-d1 | design |" in report
        and "The defect stage on work applied 1 findings" in report,
        "defects: round 2 checks the defect fix too, and the report lists the deferred "
        "finding and the defect stage",
    )
    common_end_checks(c, ctx, name)


def statics_scenario(root: Path, c: Checks) -> None:
    ctx = setup(root, {"stages": {"r1-fix": {"bugs": ["tidy", "include"]}}})
    name = "statics"
    code = run_once(ctx, "run1 (the round 1 fix adds a tidy and an include finding)")
    state = check_complete(c, ctx, name, code)
    tidy = state["stages"]["r1-tidy-1"]["result"]
    found = state["stages"]["r1-includes-1"]["result"]
    c.check(
        tidy["passed"]
        and tidy["count"] == 1
        and found["count"] == 1
        and found["findings"][0]["file"] == quality.TEST,
        "statics: clang-tidy and the include audit each report one finding",
        f"{tidy['detail']} | {found['detail']}",
    )
    static = state["stages"]["r1-static"]
    c.check(
        static["status"] == "done"
        and account_used(state, "r1-static") == "personal"
        and sorted(static["attempts"][-1]["changed"])
        == sorted([quality.SOURCE, quality.TEST]),
        "statics: the static fix stage runs on the third account of round 1",
    )
    check_accounts(c, ctx, state, name, ["r1-static"])
    c.check(
        all(
            state["stages"][s]["status"] == "done"
            and state["stages"][s]["result"]["passed"]
            for s in ("r1-recheck-1", "r1-tidy-gate-1", "r1-includes-gate-1")
        ),
        "statics: the checks and both gates pass after the static fixes",
    )
    common_end_checks(c, ctx, name)


def quota_scenario(root: Path, c: Checks) -> None:
    ctx = setup(
        root,
        {
            "stages": {
                "r1-audit": {"attempts": ["quota-epoch:2", "ok"]},
                "r1-fix": {"attempts": ["quota-epoch:3", "ok"]},
            }
        },
    )
    name = "quota"
    code = run_once(ctx, "run1 (Codex and the pinned account of r1-fix hit the limit)")
    state = check_complete(c, ctx, name, code)
    fix = state["stages"]["r1-fix"]["attempts"]
    c.check(
        [a["outcome"] for a in fix] == ["quota", "ok"]
        and [a["account"] for a in fix] == ["work", "work"]
        and fix[1]["started"] >= fix[0]["resume_at"],
        "quota: r1-fix waits for its work account and does not move to personal",
        " ".join(f"{a['outcome']}/{a.get('account')}" for a in fix),
    )
    calls = agent_calls(ctx)["r1-fix"]
    c.check(
        calls == [("claude", str(ctx["root"] / "claude-work"))] * 2,
        "quota: both r1-fix calls use the work configuration",
        str(calls),
    )
    audit = state["stages"]["r1-audit"]["attempts"]
    c.check(
        [a["outcome"] for a in audit] == ["quota", "ok"]
        and audit[1]["started"] >= audit[0]["resume_at"]
        and all(call[0] == "codex" for call in agent_calls(ctx)["r1-audit"]),
        "quota: r1-audit waits for Codex and stays on Codex",
    )
    events = (ctx["run_dir"] / "events.log").read_text()
    c.check(
        "r1-fix waits for work" in events,
        "quota: the pause event names the pinned account",
    )
    common_end_checks(c, ctx, name)


def repair_scenario(root: Path, c: Checks) -> None:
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
        ran == ["Q1", "Q2", "Q7", "Q8", "Q9", "Q10", "Q11", "Q12", "Q13", "Q15"],
        "repair: a failed build still runs the checks that read the sources",
        " ".join(ran),
    )
    logs = state["stages"]["r1-check-1"]["result"]["log_dir"]
    checks_md = committed(ctx, f"{logs}/checks.md")
    c.check(
        "## Q2: FAIL" in checks_md and "## Q7: PASS" in checks_md,
        "repair: checks.md in the logs holds the full result of each check",
    )


def exhaust_scenario(root: Path, c: Checks) -> None:
    bugs = {"bugs": ["build_error"]}
    ctx = setup(
        root,
        {
            "stages": {
                "r2-fix": bugs,
                "r2-fix-repair-1": bugs,
                "r2-fix-repair-2": bugs,
                "r2-fix-repair-3": bugs,
            }
        },
    )
    name = "exhaust"
    code = run_once(ctx, "run1 (each round 2 build fails)")
    state = state_of(ctx)
    start = state["stages"]["r2-audit"]["attempts"][-1]["start_commit"]
    c.check(
        code == 2
        and state["repairs"]["r2-fix"] == 3
        and state["stages"]["r2-check-4"]["status"] == "failed"
        and "the 3 repair rounds are used" in state["stop_reason"]
        and f"round 2 started at {start[:11]}" in state["stop_reason"]
        and "last passing check:" in state["stop_reason"],
        "exhaust: three round 2 repairs run, then the fourth failure stops the run and "
        "names the last passing check and the round start",
        state.get("stop_reason", "")[-240:],
    )
    c.check(
        "drop the round" in state["stop_action"]
        and state["stages"]["r1-check-1"]["status"] == "done",
        "exhaust: the stop gives a clear hint, and round 1 stays committed",
        state["stop_action"][:200],
    )
    common_end_checks(c, ctx, name)


def flaky_scenario(root: Path, c: Checks) -> None:
    bug_scenario(
        root,
        c,
        "flaky",
        {"r1-fix": {"bugs": ["flaky"]}},
        "r1-check-1",
        ["Q6"],
        ["test_vimbax_frame_source failed in run 3 of 5", "Adapter.QosMatches failed"],
    )


def driver_scenario(root: Path, c: Checks) -> None:
    # The baseline makes the first worktree build. r1-check-1 makes the
    # second, because the runner skips r1-defect-verify-1.
    ctx = setup(root, {"colcon": {"decoy_on_build": 2}})
    name = "driver"
    code = run_once(ctx, "run1 (a driver starts during the r1-check-1 build)")
    state = state_of(ctx)
    decoy = int((ctx["state"] / "decoy.pid").read_text())
    result = state["stages"]["r1-check-1"]["result"] or {}
    c.check(
        code == 2
        and state["stages"]["r1-check-1"]["status"] == "failed"
        and not any(s.startswith("r1-fix-repair") for s in state["order"])
        and "a file change cannot fix it" in state["stop_reason"]
        and "Q15: before colcon test" in state["stop_reason"]
        and result.get("repairable") is False,
        "driver: a driver process in a check stage stops the run with no repair",
        state.get("stop_reason", "")[:240],
    )
    c.check(
        "Step 4 quality needs no driver" in state["stop_action"],
        "driver: the stop gives a hint",
        state["stop_action"][:160],
    )
    os.kill(decoy, signal.SIGTERM)
    time.sleep(0.5)
    update_scenario(ctx, "colcon", decoy_on_build=0)
    code = run_once(ctx, "run2 (resume after the driver stops)")
    state = check_complete(c, ctx, name, code)
    c.check(
        outcomes(state, "r1-check-1") == ["ok", "ok"]
        and state["order"] == plain_order(),
        "driver: the resume runs r1-check-1 again and completes",
    )
    common_end_checks(c, ctx, name)


def resume_scenario(root: Path, c: Checks) -> None:
    ctx = setup(root, {"stages": {"r2-fix": {"attempts": ["sleep:60", "ok"]}}})
    name = "resume"
    code, orphan = interrupt(
        ctx, "run0 (Ctrl-C while r2-fix runs)", "r2-fix.sleeping", signal.SIGINT
    )
    state = state_of(ctx)
    c.check(
        code != 0
        and state["stages"]["r2-fix"]["status"] == "running"
        and state["stages"]["r1-includes-gate-1"]["status"] == "skipped",
        "resume: Ctrl-C stops the runner in the middle of round 2",
        f"exit {code}",
    )
    code = run_once(ctx, "run1 (resume)")
    state = check_complete(c, ctx, name, code)
    c.check(
        not Path(f"/proc/{int(orphan)}").exists(),
        "resume: the resume stops the old agent",
    )
    attempts = state["stages"]["r2-fix"]["attempts"]
    calls = agent_calls(ctx)["r2-fix"]
    c.check(
        [a["outcome"] for a in attempts] == ["interrupted", "ok"]
        and calls == [expected_call(ctx, "codex")] * 2,
        "resume: the stage runs again on Codex, its account",
        " ".join(a["outcome"] for a in attempts) + f" {calls}",
    )
    c.check(state["order"] == plain_order(), "resume: the run finishes in order")
    common_end_checks(c, ctx, name)


SCENARIOS = {
    "units": units_scenario,
    "success": success_scenario,
    "scope": scope_scenario,
    "interface": interface_scenario,
    "strength": strength_scenario,
    "tests": tests_scenario,
    "model": model_scenario,
    "warning": warning_scenario,
    "comments": comments_scenario,
    "complexity": complexity_scenario,
    "defects": defects_scenario,
    "statics": statics_scenario,
    "quota": quota_scenario,
    "repair": repair_scenario,
    "exhaust": exhaust_scenario,
    "flaky": flaky_scenario,
    "driver": driver_scenario,
    "resume": resume_scenario,
}


def main() -> int:
    for tool in ("clang++-20", "cmake"):
        if not shutil.which(tool):
            sys.exit(f"the dry run needs {tool}")
    upstream = Path.home() / "workspace/upstream/ros2-jazzy/install/setup.bash"
    if not upstream.is_file():
        sys.exit(f"the dry run needs the upstream ROS install: {upstream}")
    return sandbox.main(SCENARIOS, sys.argv)


if __name__ == "__main__":
    sys.exit(main())
