# ------------------------------------------------------------------------------
#  Filename: units.py
#
#  Purpose:  Unit checks of the step 5 quality Pass A dry run: Q1 partial-file
#            enforcement on CMakeLists.txt, Q7 real clang AST snapshot on
#            acquisition_controller.hpp and controller_test_access.hpp, Q9
#            real cmake build model, Q10 CMake layout for acquisition + two
#            test targets, Q14 check_no_ros, check_header_scope, and
#            check_grep, and record validation.
#
#  Usage:    import units; units.run(root, checks, commit, step5_base)
#
#  Copyright (C) 2026 Logan Kaising.  All rights reserved.
# ------------------------------------------------------------------------------

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path
from types import SimpleNamespace

import step
from core.build import Shell
from core.common import ros_env
from quality import checks, records

SOURCE_ROOT = Path(__file__).resolve().parents[4]
PKG = step.PKG
REAL_CMAKE = shutil.which("cmake") or "cmake"
ENV_SCRIPT = """source "$HOME/workspace/upstream/ros2-jazzy/install/setup.bash" >/dev/null 2>&1
source "$HOME/workspace/upstream/vimbax-ros2-driver/install/setup.bash" >/dev/null 2>&1
true
"""


def git(cwd: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=cwd, capture_output=True, text=True, check=True
    ).stdout


def tree_of(root: Path, commit: str, name: str) -> Path:
    tree = root / name
    tree.mkdir(parents=True)
    archive = subprocess.run(
        ["git", "archive", commit, PKG],
        cwd=SOURCE_ROOT,
        capture_output=True,
        check=True,
    )
    subprocess.run(["tar", "-x", "-C", str(tree)], input=archive.stdout, check=True)
    git(tree, "init", "-q")
    git(tree, "add", ".")
    git(tree, "-c", "user.name=d", "-c", "user.email=d@d", "commit", "-q", "-m", "base")
    return tree


def make_partial_base(tree: Path, root: Path, base_commit: str) -> str:
    index = root / "partial-index"
    env = {**os.environ, "GIT_INDEX_FILE": str(index)}

    def run(*args: str, stdin: str | None = None) -> str:
        return subprocess.run(
            ["git", *args],
            cwd=tree,
            env=env,
            input=stdin,
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()

    run("read-tree", "HEAD")
    old = git(SOURCE_ROOT, "show", f"{base_commit}:{step.CMAKE}")
    blob = run("hash-object", "-w", "--stdin", stdin=old)
    run("update-index", "--cacheinfo", f"100644,{blob},{step.CMAKE}")
    tree_id = run("write-tree")
    commit = run("commit-tree", tree_id, "-p", "HEAD", "-m", "step5 base stand-in")
    index.unlink()
    return commit


def context(
    tree: Path,
    log: Path,
    env: dict[str, str],
    base: str = "HEAD",
    step5_base: str = "",
) -> checks.Context:
    log.mkdir(parents=True, exist_ok=True)
    return checks.Context(
        worktree=tree,
        base=base,
        shell=Shell(env, log, log / "commands.log"),
        log_dir=log,
        colcon=["colcon"],
        timeout_s=600,
        run_dir=log,
        baseline=[],
        prefix=[],
        step23_base=step5_base,
        clang=["clang++-20"],
        cfg=step.CONFIG,
        settings={"build_model": {"cmake": [REAL_CMAKE]}},
    )


def edit(tree: Path, rel: str, old: str, new: str) -> None:
    path = tree / rel
    text = path.read_text()
    assert old in text, (rel, old)
    path.write_text(text.replace(old, new, 1))


def commit_all(tree: Path, message: str) -> None:
    git(tree, "add", ".")
    git(
        tree, "-c", "user.name=d", "-c", "user.email=d@d", "commit", "-q", "-m", message
    )


def scope_checks(c, root: Path, commit: str, step5_base: str) -> None:
    tree = tree_of(root, commit, "scope")
    base = git(tree, "rev-parse", "HEAD").strip()
    standin = make_partial_base(tree, root, step5_base)
    ctx = context(tree, root / "scope-log", dict(os.environ), base, standin)

    edit(
        tree,
        step.CMAKE,
        "# The controller stays ROS-free, so a consumer can link it without rclcpp.",
        "# Controller stays ROS-free.",
    )
    commit_all(tree, "open cmake hunk")
    open_ok = checks.check_scope(ctx)

    edit(
        tree,
        step.CMAKE,
        "# ament_add_gtest uses the plain target_link_libraries signature.",
        "# touched pre-step5 line",
    )
    commit_all(tree, "frozen cmake line")
    frozen_fail = checks.check_scope(ctx)

    c.check(
        open_ok[0]
        and not frozen_fail[0]
        and "changes frozen lines outside the step 5 hunks" in frozen_fail[1],
        "units: Q1 allows edits inside the step 5 CMake block and rejects frozen lines",
        f"{open_ok[1]} | {frozen_fail[1]}",
    )


def interface_checks(c, root: Path, commit: str, env: dict[str, str]) -> None:
    tree = tree_of(root, commit, "iface")
    ctx = context(tree, root / "iface-log", env)
    base = checks.interface_snapshot(ctx)
    c.check(
        not base["errors"]
        and len(base["declarations"][step.HEADER]) > 20
        and len(base["declarations"][step.TEST_ACCESS]) >= 2,
        "units: Q7 real clang AST snapshot captures acquisition_controller.hpp and controller_test_access.hpp",
        f"header={len(base['declarations'][step.HEADER])}, seam={len(base['declarations'][step.TEST_ACCESS])}, err={base['errors']}",
    )

    # Allowed: parameter rename + comment edit.
    edit(
        tree,
        step.HEADER,
        "[[nodiscard]] Expected<Feed> feed_open(const FeedOptions& options);",
        "[[nodiscard]] Expected<Feed> feed_open(const FeedOptions& opts);",
    )
    allowed = checks.interface_snapshot(ctx)
    c.check(
        not allowed["errors"] and checks.snapshot_differences(base, allowed) == [],
        "units: Q7 allows a parameter rename in acquisition_controller.hpp",
    )

    # Forbidden: signature change.
    edit(
        tree,
        step.HEADER,
        "[[nodiscard]] Expected<Feed> feed_open(const FeedOptions& opts);",
        "[[nodiscard]] Expected<Feed> feed_open(FeedOptions opts);",
    )
    bad_sig = checks.interface_snapshot(ctx)
    diffs = checks.snapshot_differences(base, bad_sig)
    c.check(
        bool(diffs) and "feed_open" in diffs[0],
        "units: Q7 catches a signature change on feed_open",
        str(diffs[:1]),
    )


def header_scope_and_no_ros_checks(
    c, root: Path, commit: str, env: dict[str, str]
) -> None:
    tree = tree_of(root, commit, "q14")
    ctx = context(tree, root / "q14-log", env)

    hs_ok = checks.check_header_scope(ctx)
    nr_ok = checks.check_no_ros(ctx)
    grep_ok = checks.check_grep(ctx)
    lay_ok = checks.check_layout(ctx)
    c.check(
        hs_ok[0] and nr_ok[0] and grep_ok[0] and lay_ok[0],
        "units: Q10 layout and Q14 header-scope, no-ros, and grep pass on real 841e7ae files",
        f"hs={hs_ok[0]} nr={nr_ok[0]} grep={grep_ok[0]} lay={lay_ok[0]}",
    )

    edit(tree, step.HEADER, "struct FeedOptions {", "struct GetImageOptions {};\nstruct FeedOptions {")
    hs_bad = checks.check_header_scope(ctx)
    c.check(
        not hs_bad[0] and "GetImageOptions" in hs_bad[1],
        "units: Q14 header-scope rejects GetImageOptions outside comments",
        hs_bad[1],
    )


def record_checks(c, root: Path) -> None:
    cfg = step.CONFIG
    out = root / "records"
    folder = out / "r1"
    folder.mkdir(parents=True)
    (folder / "findings.md").write_text("".join(f"## {rel}\n" for rel in cfg.files))
    entry = {
        "id": "r1-1",
        "file": step.SOURCE,
        "line": 32,
        "function": "deadline_after",
        "category": "comments",
        "problem": "The comment above the line restates the check below it.",
        "change": "Delete the redundant comment line and keep the code as is.",
        "why_safe": "Comments have no runtime effect so behavior and interface stay.",
        "code_delta": 0,
        "comment_delta": -1,
    }
    (folder / "findings.json").write_text(
        json.dumps(
            {
                "round": 1,
                "findings": [entry],
                "earlier_fixes": [],
                "deferred": [],
            }
        )
    )
    run = SimpleNamespace(
        state={"stages": {}},
        outputs=lambda stage: ["r1/findings.md", "r1/findings.json"],
    )
    problems = records.check_findings(cfg, run, {"kind": "r1-audit"}, {}, out)
    c.check(
        problems == [],
        "units: valid Pass A findings.json passes record validation",
        str(problems),
    )


def run(root: Path, c, commit: str, step5_base: str) -> None:
    root.mkdir(parents=True, exist_ok=True)
    env_script = root / "env.sh"
    env_script.write_text(ENV_SCRIPT)
    env = ros_env(env_script)
    scope_checks(c, root, commit, step5_base)
    interface_checks(c, root, commit, env)
    header_scope_and_no_ros_checks(c, root, commit, env)
    record_checks(c, root)
