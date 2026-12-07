# ------------------------------------------------------------------------------
#  Filename: dryrun.py
#
#  Purpose:  Runs the step 2-3 quality runner against a throwaway repository
#            and remote, with fake agents, the step 2-3 fake colcon, a fake
#            clang-tidy, and a fake include audit. The interface check runs
#            the real clang on the real headers. Checks the parsers and the
#            interface rules, then the success path and each failure path.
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
from pathlib import Path

# --- Configuration ------------------------------------------------------------

DRYRUN_DIR = Path(__file__).resolve().parent
STEP_DIR = DRYRUN_DIR.parent
HARNESS_DIR = STEP_DIR.parent / "image-acquisition-harness"
STEP23_DIR = STEP_DIR.parent / "image-acquisition-step-2-3"
SOURCE_ROOT = STEP_DIR.parents[2]
HARNESS = "docs/architecture/image-acquisition-step-2-3-quality"
STEP23 = "docs/architecture/image-acquisition-step-2-3"
OUT = f"{HARNESS}/output"
PKG = "src/venimapping_camera"
ERROR_HPP = f"{PKG}/include/venimapping_camera/types/error.hpp"
CMAKE = f"{PKG}/CMakeLists.txt"
DEFAULTS = ".devcontainer/colcon-defaults.yaml"
DESIGN = "docs/architecture/image-acquisition-design.md"
BRANCH = "feat/dryrun-step2-3-quality"
TRAILER = "Step2-3-Quality"
PREFIX = ["setarch", "x86_64", "-R"]
STEP23_BASE = "9a17af636b7"
# The package source of the dry run: the step 2-3 code right before the
# step 2-3 quality run. Later steps' changes in the working tree do not reach
# the dry run.
SOURCE_COMMIT = "bcd8d2f"
FAKE_TOOLS = DRYRUN_DIR / "fake_tools.py"

sys.dont_write_bytecode = True
sys.path.insert(0, str(HARNESS_DIR / "dryrun"))
sys.path.insert(0, str(HARNESS_DIR))
sys.path.insert(0, str(STEP_DIR))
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
ROUND_PARTS = quality.ROUND_PIPELINE
ACCOUNT = {"personal": "claude", "work": "claude", "codex": "codex"}


# --- Setup --------------------------------------------------------------------


def step23_base(work: Path, root: Path) -> str:
    """Makes a commit that holds the two older files as they were before
    step 2-3, so the scope check can find the step 2-3 lines."""
    index = root / "step23-index"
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
    for rel in (ERROR_HPP, CMAKE):
        old = subprocess.run(
            [sandbox.REAL_GIT, "show", f"{STEP23_BASE}:{rel}"],
            cwd=SOURCE_ROOT,
            capture_output=True,
            text=True,
            check=True,
        ).stdout
        blob = run("hash-object", "-w", "--stdin", stdin=old)
        run("update-index", "--cacheinfo", f"100644,{blob},{rel}")
    tree = run("write-tree")
    commit = run("commit-tree", tree, "-p", "HEAD", "-m", "step 2-3 run base stand-in")
    index.unlink()
    return commit


ENV_SCRIPT = """# Adds this worktree's overlay after a build, as scripts/env.sh does.
if [ -f "{work}/install/setup.bash" ]; then
  export AMENT_PREFIX_PATH="{work}/install/venimapping_camera${{AMENT_PREFIX_PATH:+:$AMENT_PREFIX_PATH}}"
  export LD_LIBRARY_PATH="{work}/install/venimapping_camera/lib${{LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}}"
fi
true
"""


def setup(root: Path, scenario: dict, faults: dict | None = None) -> dict:
    ctx = sandbox.setup(
        root,
        scenario,
        step=HARNESS,
        branch=BRANCH,
        trailer=TRAILER,
        sources=[
            (PKG, ("__pycache__",), SOURCE_COMMIT),
            (STEP23, ("__pycache__", "output", "dryrun")),
        ],
        stand_ins={
            DESIGN: "# design stand-in\n",
            DEFAULTS: (SOURCE_ROOT / DEFAULTS).read_text(),
        },
        agent=["python3", str(DRYRUN_DIR / "fake_agent.py")],
        colcon=["python3", str(STEP23_DIR / "dryrun" / "fake_colcon.py")],
        settings={
            "max_fix_repairs": 3,
            "max_static_repairs": 3,
            "max_sanitize_repairs": 2,
            "sanitize": {"prefix": PREFIX},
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
        },
        accounts=True,
        faults=faults,
    )
    settings = json.loads(ctx["settings"].read_text())
    settings["step23_base"] = step23_base(ctx["work"], root)
    ctx["settings"].write_text(json.dumps(settings, indent=2))
    (root / "camera-env.sh").write_text(ENV_SCRIPT.format(work=ctx["work"]))
    return ctx


# --- Helpers ------------------------------------------------------------------


def stage_ids(state: dict) -> list[str]:
    return state["order"]


def plain_order(skipped: dict[str, str] | None = None) -> list[str]:
    """The stage ids of a run with no repair."""
    order = ["baseline"]
    for n in quality.ROUNDS:
        for part in ROUND_PARTS:
            numbered = part not in ("audit", "fix", "static")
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
        run_md.startswith("# Step 2-3 quality run") and "## Camera" not in run_md,
        f"{name}: RUN.md names the step and has no camera section",
    )
    status = git("status", "--porcelain", cwd=ctx["work"]).strip()
    c.check(status == "", f"{name}: the worktree is clean", status[:200])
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
        f"exit {code}, status {state['status']}, {state.get('stop_reason', '')[:200]}",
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


def check_accounts(
    c: Checks, ctx: dict, state: dict, name: str, stages: list[str]
) -> None:
    """Each agent stage ran on the account of the rotation table."""
    calls = agent_calls(ctx)
    bad = []
    for stage_id in stages:
        kind = state["stages"][stage_id]["kind"]
        number, part = int(kind[1]), kind.split("-", 1)[1]
        audit_by, fix_by, static_by = quality.ROTATION[number]
        want = {
            "audit": audit_by,
            "fix": fix_by,
            "static": static_by,
            "fix-repair": fix_by,
            "static-repair": static_by,
        }[part]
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
    stage: str,
    bugs: list[str],
    failing: str,
    ids: list[str],
    words: list[str],
) -> dict:
    """A fix stage adds bugs, a check fails, and a repair on the same account
    fixes it."""
    ctx = setup(root, {"stages": {stage: {"bugs": bugs}}})
    code = run_once(ctx, f"run1 ({stage} adds {', '.join(bugs)})")
    state = check_complete(c, ctx, name, code)
    result = state["stages"][failing]["result"]
    c.check(
        result["passed"] is False
        and failed_ids(state, failing) == ids
        and result["repairable"]
        and all(w in result["detail"] for w in words),
        f"{name}: {failing} fails only {', '.join(ids)} and names the cause",
        f"{failed_ids(state, failing)} {result['detail'][:300]}",
    )
    number = stage[1]
    position = state["order"].index(failing)
    repair_id = state["order"][position + 1]
    c.check(
        repair_id.startswith(f"r{number}-fix-repair-")
        and state["stages"][repair_id]["status"] == "done",
        f"{name}: the failure adds a repair stage of the fix account",
        " ".join(state["order"][position : position + 3]),
    )
    check_accounts(c, ctx, state, name, [stage, repair_id])
    prompt = (ctx["state"] / f"{repair_id}.prompt.md").read_text()
    c.check(
        all(w in prompt for w in words) and failing in prompt,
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
        stage_ids(state) == plain_order(),
        "success: the three rounds run in the pipeline order",
        " ".join(state["order"]),
    )
    agents = [
        s
        for s in state["order"]
        if state["stages"][s]["tool"] != "harness"
        and state["stages"][s]["status"] == "done"
    ]
    check_accounts(c, ctx, state, name, agents)
    commits = git(
        "log",
        f"--format=%(trailers:key={TRAILER}-Stage,valueonly)"
        f"%(trailers:key={TRAILER}-Account,valueonly)",
        cwd=ctx["work"],
    )
    c.check(
        "r1-audit\npersonal" in commits
        and "r2-fix\nwork" in commits
        and "r3-audit\nwork" in commits,
        "success: each Claude stage commit names its account in the trailer",
    )
    skipped = [s for s in state["order"] if state["stages"][s]["status"] == "skipped"]
    want_skipped = [
        f"r{n}-{p}" if p == "static" else f"r{n}-{p}-1"
        for n in quality.ROUNDS
        for p in ("static", "recheck", "tidy-gate", "includes-gate")
    ]
    c.check(
        skipped == want_skipped,
        "success: with no tool finding, each round skips the static fixes and the "
        "checks that would see no change",
        " ".join(skipped),
    )
    static = state["stages"]["r1-static"]["result"]
    run_md = committed(ctx, f"{OUT}/RUN.md")
    subjects = git("log", "--format=%s", cwd=ctx["work"])
    c.check(
        static["skipped"]
        and "nothing to fix" in static["detail"]
        and "| r1-static | claude (work) | skipped |" in run_md
        and "record the skipped r1-static stage" in subjects,
        "success: a skipped static stage is recorded with its reason in the state, "
        "RUN.md, and a commit",
        static["detail"],
    )
    base = state["stages"]["baseline"]["result"]
    c.check(
        base["passed"]
        and sum(len(v) for v in base["case_lists"].values()) == 19
        and len(base["interface"]["declarations"]) == 6,
        "success: the baseline records the 19 cases and the interface of 6 files",
    )
    checks = state["stages"]["r1-check-1"]["result"]["checks"]
    c.check(
        [x["id"] for x in checks]
        == [
            "S2.1",
            "T1",
            "Q1",
            "S2.1w",
            "Q3",
            "S2.2",
            "S3.2",
            "S2.3",
            "S3.1",
            "S3.3",
            "Q5",
            "Q6",
        ]
        and all(x["passed"] for x in checks),
        "success: r1-check-1 runs each check and passes",
        " ".join(x["id"] for x in checks),
    )
    tsan = [state["stages"][f"r{n}-tsan-1"]["result"] for n in quality.ROUNDS]
    c.check(
        all(t["passed"] for t in tsan), "success: ThreadSanitizer passes once per round"
    )
    report = committed(ctx, f"{OUT}/report.md")
    c.check(
        all(f"## Round {n}" in report for n in quality.ROUNDS)
        and "## Final state" in report
        and "Total diff stat" in report
        and "| comments | 2 |" in report
        and "applied 2 findings" in report
        and "image_frame.cpp" in report
        and "- Time: r1-tsan-1 attempt 1:" in report,
        "success: the report has each round, the findings by category, the fix "
        "counts, the files changed, and the final state",
    )
    scope = committed(ctx, f"{OUT}/scope.md")
    c.check(
        "Lines 20 to 20:" in scope
        and "kAcquisition = 2" in scope
        and "from_acquisition" in scope,
        "success: scope.md lists the open lines of error.hpp",
    )
    audit = " ".join((ctx["state"] / "r1-audit.prompt.md").read_text().split())
    c.check(
        "Concrete, acceptable" in audit
        and "Shallow, not acceptable" in audit
        and "could not apply without guessing is not a finding" in audit
        and "Alias rule" in audit
        and "vimbax_camera_gateway.hpp" in audit
        and "Prefer an early return" in audit
        and "Keep every `NOLINT` reason" in audit
        and "follow the reference files" in audit
        and "The folders are none" in audit,
        "success: the audit prompt carries the checklist, the example, the alias rule, "
        "and the reference rules",
    )
    later = " ".join((ctx["state"] / "r2-audit.prompt.md").read_text().split())
    c.check(
        f"`{OUT}/r1/`" in later and "Check of the earlier fixes" in later,
        "success: the round 2 audit prompt points at round 1",
    )
    fix = " ".join((ctx["state"] / "r1-fix.prompt.md").read_text().split())
    c.check(
        "Apply each concrete finding in full" in fix
        and "Do not apply a lighter version" in fix
        and "gateway_support/vimbax_service_calls.cpp" in fix,
        "success: the fix prompt carries the reference code and the full-apply rule",
    )
    r2 = state["stages"]["r2-audit"]["result"]
    c.check(
        len(r2["earlier_fixes"]) == 2,
        "success: the round 2 audit gives a verdict on each round 1 fix",
    )
    stages = [line.split()[2:] for line in lines_of(ctx, "agents.log")]
    c.check(
        stages and all(x[0] == x[3] for x in stages),
        "success: each agent gets its stage id in STEP2_3_QUALITY_STAGE",
    )
    common_end_checks(c, ctx, name)


def scope_scenario(root: Path, c: Checks) -> None:
    ctx = setup(root, {"stages": {"r1-fix": {"attempts": ["gateway", "ok"]}}})
    name = "scope"
    code = run_once(ctx, "run1 (the fix writes a camera gateway file)")
    state = state_of(ctx)
    gateway = f"{PKG}/src/vimbax_camera_gateway.cpp"
    c.check(
        code == 2
        and state["stages"]["r1-fix"]["status"] == "failed"
        and f"unexpected output {gateway}" in state["stop_reason"],
        "scope: a fix that writes a gateway file fails the stage",
        f"exit {code}",
    )
    c.check(
        "out of scope" not in committed(ctx, gateway)
        and "Dry run" not in committed(ctx, f"{PKG}/src/image_frame.cpp"),
        "scope: nothing from the failed stage is imported",
    )
    code = run_once(ctx, "run2 (resume)")
    state = check_complete(c, ctx, name, code)
    c.check(
        outcomes(state, "r1-fix") == ["error", "ok"]
        and account_used(state, "r1-fix") == "codex",
        "scope: the resume runs the fix again on the same account",
    )
    common_end_checks(c, ctx, name)


def frozen_scenario(root: Path, c: Checks) -> None:
    bug_scenario(
        root,
        c,
        "frozen",
        "r1-fix",
        ["frozen"],
        "r1-check-1",
        ["Q1"],
        ["frozen lines", "error.hpp", "line 4"],
    )


def interface_scenario(root: Path, c: Checks) -> None:
    bug_scenario(
        root,
        c,
        "interface",
        "r1-fix",
        ["interface"],
        "r1-check-1",
        ["Q5"],
        ["image_frame.hpp", "ImageFrame::width", "unsigned long"],
    )


def tests_scenario(root: Path, c: Checks) -> None:
    ctx = setup(
        root,
        {"stages": {"r1-fix": {"bugs": ["rename"]}, "r2-fix": {"bugs": ["disable"]}}},
    )
    name = "tests"
    code = run_once(ctx, "run1 (round 1 renames a case, round 2 disables one)")
    state = check_complete(c, ctx, name, code)
    first = state["stages"]["r1-check-1"]["result"]
    c.check(
        failed_ids(state, "r1-check-1") == ["Q3", "S3.2"]
        and "Fanout.DropsOldest" in first["detail"]
        and "lost cases ['Fanout.DropOldest']" in first["detail"],
        "tests: a renamed case fails the case list check",
        f"{failed_ids(state, 'r1-check-1')} {first['detail'][:200]}",
    )
    second = state["stages"]["r2-check-1"]["result"]
    c.check(
        failed_ids(state, "r2-check-1") == ["Q3", "S3.2", "Q6"]
        and "DISABLED_DropOldest" in second["detail"],
        "tests: a disabled case fails the case list and the suppression checks",
        f"{failed_ids(state, 'r2-check-1')} {second['detail'][:200]}",
    )
    c.check(
        state["stages"]["r1-check-2"]["result"]["passed"]
        and state["stages"]["r2-check-2"]["result"]["passed"],
        "tests: each repair restores the case list",
    )
    check_accounts(c, ctx, state, name, ["r1-fix-repair-1", "r2-fix-repair-1"])
    common_end_checks(c, ctx, name)


def tidy_scenario(root: Path, c: Checks) -> None:
    ctx = setup(root, {"stages": {"r1-fix": {"bugs": ["tidy"]}}})
    name = "tidy"
    code = run_once(ctx, "run1 (the round 1 fix adds a clang-tidy finding)")
    state = check_complete(c, ctx, name, code)
    tidy = state["stages"]["r1-tidy-1"]["result"]
    c.check(
        tidy["passed"]
        and tidy["count"] == 1
        and tidy["findings"][0]["check"] == "readability-identifier-naming"
        and tidy["findings"][0]["file"].endswith("frame_fanout.cpp"),
        "tidy: the fake clang-tidy reports one finding that the runner reads",
        tidy["detail"],
    )
    static = state["stages"]["r1-static"]
    c.check(
        static["status"] == "done"
        and account_used(state, "r1-static") == "work"
        and static["attempts"][-1]["changed"]
        == [f"{PKG}/src/frame_support/frame_fanout.cpp"],
        "tidy: the static fix stage runs on the third account of round 1",
    )
    check_accounts(c, ctx, state, name, ["r1-static"])
    c.check(
        all(
            state["stages"][s]["status"] == "done"
            and state["stages"][s]["result"]["passed"]
            for s in ("r1-recheck-1", "r1-tidy-gate-1", "r1-includes-gate-1")
        ),
        "tidy: the checks, the clang-tidy gate, and the include gate pass after it",
    )
    prompt = (ctx["state"] / "r1-static.prompt.md").read_text()
    # The gate writes the same summary later, so read it at the survey commit.
    summary = committed(
        ctx, f"{OUT}/r1/tidy-findings.md", state["stages"]["r1-tidy-1"]["commit"]
    )
    c.check(
        f"{OUT}/r1/tidy-findings.md" in prompt
        and "readability-identifier-naming" in summary,
        "tidy: the static prompt points at the findings summary",
    )
    common_end_checks(c, ctx, name)


def include_scenario(root: Path, c: Checks) -> None:
    ctx = setup(root, {"stages": {"r2-fix": {"bugs": ["include"]}}})
    name = "include"
    code = run_once(ctx, "run1 (the round 2 fix adds a removable include)")
    state = check_complete(c, ctx, name, code)
    found = state["stages"]["r2-includes-1"]["result"]
    c.check(
        found["passed"]
        and found["count"] == 1
        and found["findings"][0]["file"] == f"{PKG}/src/image_frame.cpp"
        and not found["findings"][0]["public"]
        and found["findings"][0]["directive"].startswith("#include <vector>"),
        "include: the fake audit reports one removable include that the runner reads",
        json.dumps(found["findings"])[:200],
    )
    c.check(
        state["stages"]["r2-static"]["status"] == "done"
        and account_used(state, "r2-static") == "personal",
        "include: the static fix stage runs on the third account of round 2",
    )
    gate = state["stages"]["r2-includes-gate-1"]["result"]
    c.check(
        gate["passed"] and gate["count"] == 0 and gate["gate"],
        "include: the include audit gate after the static fixes passes",
        gate["detail"],
    )
    c.check(
        "DRYRUN-INCLUDE" not in committed(ctx, f"{PKG}/src/image_frame.cpp"),
        "include: the removed include is gone from the committed file",
    )
    common_end_checks(c, ctx, name)


def gate_scenario(root: Path, c: Checks) -> None:
    ctx = setup(
        root,
        {
            "stages": {
                "r3-fix": {"bugs": ["tidy"]},
                "r3-static": {"attempts": ["leave-tidy"]},
            }
        },
    )
    name = "gate"
    code = run_once(ctx, "run1 (the round 3 static fix leaves a clang-tidy finding)")
    state = check_complete(c, ctx, name, code)
    gate = state["stages"]["r3-tidy-gate-1"]["result"]
    order = state["order"]
    at = order.index("r3-tidy-gate-1")
    c.check(
        not gate["passed"]
        and gate["repairable"]
        and gate["count"] == 1
        and order[at + 1 : at + 5]
        == [
            "r3-static-repair-1",
            "r3-recheck-2",
            "r3-tidy-gate-2",
            "r3-includes-gate-1",
        ],
        "gate: a clang-tidy finding at the gate adds a static repair, a check, and the "
        "gate again",
        " ".join(order[at : at + 5]),
    )
    check_accounts(c, ctx, state, name, ["r3-static", "r3-static-repair-1"])
    c.check(
        state["stages"]["r3-tidy-gate-2"]["result"]["passed"]
        and state["repairs"].get("r3-static") == 1,
        "gate: the second gate passes, and the round uses one static repair",
    )
    common_end_checks(c, ctx, name)


def quota_scenario(root: Path, c: Checks) -> None:
    ctx = setup(
        root,
        {
            "stages": {
                "r1-audit": {"attempts": ["quota-epoch:3", "ok"]},
                "r1-fix": {"attempts": ["quota-epoch:2", "ok"]},
            }
        },
    )
    name = "quota"
    code = run_once(
        ctx, "run1 (the pinned account of r1-audit and codex hit the limit)"
    )
    state = check_complete(c, ctx, name, code)
    audit = state["stages"]["r1-audit"]["attempts"]
    c.check(
        [a["outcome"] for a in audit] == ["quota", "ok"]
        and [a["account"] for a in audit] == ["personal", "personal"]
        and audit[1]["started"] >= audit[0]["resume_at"],
        "quota: r1-audit waits for its personal account and does not move to work",
        " ".join(f"{a['outcome']}/{a.get('account')}" for a in audit),
    )
    calls = agent_calls(ctx)["r1-audit"]
    c.check(
        calls == [("claude", "-"), ("claude", "-")],
        "quota: both r1-audit calls use the personal configuration",
        str(calls),
    )
    fix = state["stages"]["r1-fix"]["attempts"]
    c.check(
        [a["outcome"] for a in fix] == ["quota", "ok"]
        and fix[1]["started"] >= fix[0]["resume_at"]
        and all(call[0] == "codex" for call in agent_calls(ctx)["r1-fix"]),
        "quota: r1-fix waits for Codex and stays on Codex",
    )
    events = (ctx["run_dir"] / "events.log").read_text()
    c.check(
        "r1-audit waits for personal" in events,
        "quota: the pause event names the pinned account",
    )
    common_end_checks(c, ctx, name)


def repair_scenario(root: Path, c: Checks) -> None:
    ctx = bug_scenario(
        root,
        c,
        "repair",
        "r1-fix",
        ["build_error"],
        "r1-check-1",
        ["S2.1"],
        ["colcon build"],
    )
    state = state_of(ctx)
    ran = [x["id"] for x in state["stages"]["r1-check-1"]["result"]["checks"]]
    c.check(
        ran == ["S2.1", "Q1", "S3.1", "S3.3", "Q5", "Q6"],
        "repair: a failed build still runs the source checks",
        " ".join(ran),
    )


def race_scenario(root: Path, c: Checks) -> None:
    ctx = setup(root, {"stages": {"r2-fix": {"bugs": ["race"]}}})
    name = "race"
    code = run_once(ctx, "run1 (the round 2 fix adds a data race)")
    state = check_complete(c, ctx, name, code)
    order = state["order"]
    at = order.index("r2-tsan-1")
    c.check(
        not state["stages"]["r2-tsan-1"]["result"]["passed"]
        and order[at + 1 : at + 6]
        == [
            "r2-fix-repair-1",
            "r2-check-2",
            "r2-tidy-gate-2",
            "r2-includes-gate-2",
            "r2-tsan-2",
        ]
        and state["stages"]["r2-tsan-2"]["result"]["passed"],
        "race: a ThreadSanitizer report adds a repair, the checks, both gates, and the "
        "ThreadSanitizer run",
        " ".join(order[at : at + 6]),
    )
    check_accounts(c, ctx, state, name, ["r2-fix-repair-1"])
    common_end_checks(c, ctx, name)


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
    result = state["stages"]["r2-check-4"]["result"]
    c.check(
        code == 2
        and state["repairs"]["r2-fix"] == 3
        and state["stages"]["r2-check-4"]["status"] == "failed"
        and "the 3 repair rounds are used" in state["stop_reason"],
        "exhaust: three round 2 repairs run, then the fourth failure stops the run",
        " ".join(state["order"][12:22]),
    )
    c.check(
        f"round 2 started at {start[:11]}" in state["stop_reason"]
        and "last passing check: r1-tsan-1 at" in state["stop_reason"]
        and result["round_start_commit"] == start
        and result["last_passing_commit"] == state["stages"]["r1-tsan-1"]["commit"],
        "exhaust: the stop names the last passing check and the round start commit",
        state["stop_reason"][-200:],
    )
    c.check(
        "drop the round" in state["stop_action"],
        "exhaust: the stop action says how to decide",
        state["stop_action"][:200],
    )
    common_end_checks(c, ctx, name)


def records_scenario(root: Path, c: Checks) -> None:
    ctx = setup(root, {"stages": {"r1-audit": {"attempts": ["shallow", "ok"]}}})
    name = "records"
    code = run_once(ctx, "run1 (the audit writes a shallow finding)")
    state = state_of(ctx)
    c.check(
        code == 2
        and "r1-1: change is missing or shorter than 30" in state["stop_reason"],
        "records: a finding with a short change fails the audit stage",
        state.get("stop_reason", "")[:200],
    )
    code = run_once(ctx, "run2 (resume)")
    check_complete(c, ctx, name, code)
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
        and state["stages"]["r1-tsan-1"]["status"] == "done",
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
    c.check(
        [a["outcome"] for a in attempts] == ["interrupted", "ok"]
        and [a["account"] for a in attempts] == ["work", "work"]
        and stage_ids(state) == plain_order(),
        "resume: the stage runs again on its account, and the run finishes in order",
        " ".join(f"{a['outcome']}/{a['account']}" for a in attempts),
    )
    common_end_checks(c, ctx, name)


SCENARIOS = {
    "units": units_scenario,
    "success": success_scenario,
    "scope": scope_scenario,
    "frozen": frozen_scenario,
    "interface": interface_scenario,
    "tests": tests_scenario,
    "tidy": tidy_scenario,
    "include": include_scenario,
    "gate": gate_scenario,
    "quota": quota_scenario,
    "repair": repair_scenario,
    "race": race_scenario,
    "records": records_scenario,
    "exhaust": exhaust_scenario,
    "resume": resume_scenario,
}


def main() -> int:
    if not shutil.which("clang++-20"):
        sys.exit("the dry run needs clang++-20 for the interface check")
    return sandbox.main(SCENARIOS, sys.argv)


if __name__ == "__main__":
    sys.exit(main())
