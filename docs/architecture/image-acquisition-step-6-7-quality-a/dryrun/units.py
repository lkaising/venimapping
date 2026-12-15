# ------------------------------------------------------------------------------
#  Filename: units.py
#
#  Purpose:  Unit checks of the step 6-7 quality Pass A dry run: Q1 scope
#            enforcement (9 production files in scope; CMakeLists.txt and
#            control_block.cpp rejected), Q7 real clang AST snapshot on
#            acquisition_controller.hpp (including GetImageOptions and
#            get_image) and controller_test_access.hpp, Q10 CMake layout,
#            Q14 check_no_ros and check_grep, Q17 500-line file ceiling, and
#            Pass A record validation (no cmake category).
#
#  Usage:    import units; units.run(root, checks, commit)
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


def context(
    tree: Path, log: Path, env: dict[str, str], base: str = "HEAD"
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


def scope_checks(c, root: Path, commit: str) -> None:
    tree = tree_of(root, commit, "scope")
    base = git(tree, "rev-parse", "HEAD").strip()
    ctx = context(tree, root / "scope-log", dict(os.environ), base)

    edit(
        tree,
        f"{step.SUPPORT}/stream_session_helpers.hpp",
        "constexpr std::int32_t kDriverCameraNotFound = -3;",
        "constexpr std::int32_t kDriverCameraNotFound = -3;  // ok",
    )
    commit_all(tree, "in scope helper header")
    inside = checks.check_scope(ctx)

    edit(
        tree,
        f"{step.SUPPORT}/control_block.cpp",
        "namespace venimapping::camera::detail {",
        "namespace venimapping::camera::detail {  // out of scope",
    )
    commit_all(tree, "out of scope control_block")
    outside = checks.check_scope(ctx)

    c.check(
        inside[0]
        and not outside[0]
        and f"{step.SUPPORT}/control_block.cpp is out of scope" in outside[1],
        "units: Q1 accepts Pass A files (including stream_session_helpers.hpp) and rejects control_block.cpp",
        f"{inside[1]} | {outside[1]}",
    )


def interface_checks(c, root: Path, commit: str, env: dict[str, str]) -> None:
    tree = tree_of(root, commit, "iface")
    ctx = context(tree, root / "iface-log", env)
    base = checks.interface_snapshot(ctx)
    hdr_lines = base["declarations"].get(step.HEADER, [])
    seam_lines = base["declarations"].get(step.TEST_ACCESS, [])
    c.check(
        not base["errors"]
        and any("GetImageOptions" in line for line in hdr_lines)
        and any("get_image" in line for line in hdr_lines)
        and len(hdr_lines) > 20
        and len(seam_lines) >= 2,
        "units: Q7 real clang AST snapshot captures acquisition_controller.hpp (with GetImageOptions and get_image) and controller_test_access.hpp",
        f"header={len(hdr_lines)}, seam={len(seam_lines)}, err={base['errors']}",
    )

    # Allowed: parameter rename.
    edit(
        tree,
        step.HEADER,
        "[[nodiscard]] Expected<ImageFrame> get_image(const GetImageOptions& options);",
        "[[nodiscard]] Expected<ImageFrame> get_image(const GetImageOptions& opts);",
    )
    allowed = checks.interface_snapshot(ctx)
    c.check(
        not allowed["errors"] and checks.snapshot_differences(base, allowed) == [],
        "units: Q7 allows a parameter rename in acquisition_controller.hpp",
    )

    # Forbidden: signature change on get_image.
    edit(
        tree,
        step.HEADER,
        "[[nodiscard]] Expected<ImageFrame> get_image(const GetImageOptions& opts);",
        "[[nodiscard]] Expected<ImageFrame> get_image(GetImageOptions opts);",
    )
    bad_sig = checks.interface_snapshot(ctx)
    diffs = checks.snapshot_differences(base, bad_sig)
    c.check(
        bool(diffs) and "get_image" in diffs[0],
        "units: Q7 catches a signature change on get_image",
        str(diffs[:1]),
    )


def layout_no_ros_and_limit_checks(
    c, root: Path, commit: str, env: dict[str, str]
) -> None:
    tree = tree_of(root, commit, "q14")
    ctx = context(tree, root / "q14-log", env)

    nr_ok = checks.check_no_ros(ctx)
    grep_ok = checks.check_grep(ctx)
    lay_ok = checks.check_layout(ctx)
    lim_ok = step.check_file_line_limit(ctx)
    c.check(
        nr_ok[0] and grep_ok[0] and lay_ok[0] and lim_ok[0],
        f"units: Q10 layout, Q14 no-ros and grep, and Q17 <= 500 lines pass on real {commit}",
        f"nr={nr_ok[0]} grep={grep_ok[0]} lay={lay_ok[0]} lim={lim_ok[0]}",
    )

    # Pad stream_session.cpp over 500 lines to prove Q17 fails.
    session = tree / f"{step.SUPPORT}/stream_session.cpp"
    text = session.read_text()
    session.write_text(text + ("\n" * 80))
    lim_bad = step.check_file_line_limit(ctx)
    c.check(
        not lim_bad[0] and "stream_session.cpp has" in lim_bad[1] and "limit 500" in lim_bad[1],
        "units: Q17 rejects a Pass A production file over 500 lines",
        lim_bad[1],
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

    bad_entry = dict(entry, category="cmake")
    (folder / "findings.json").write_text(
        json.dumps(
            {
                "round": 1,
                "findings": [bad_entry],
                "earlier_fixes": [],
                "deferred": [],
            }
        )
    )
    bad_problems = records.check_findings(cfg, run, {"kind": "r1-audit"}, {}, out)
    c.check(
        any("category 'cmake' is not one of" in p for p in bad_problems),
        "units: Pass A rejects the cmake category because CMakeLists.txt is out of scope",
        str(bad_problems),
    )


def run(root: Path, c, commit: str) -> None:
    root.mkdir(parents=True, exist_ok=True)
    env_script = root / "env.sh"
    env_script.write_text(ENV_SCRIPT)
    env = ros_env(env_script)
    scope_checks(c, root, commit)
    interface_checks(c, root, commit, env)
    layout_no_ros_and_limit_checks(c, root, commit, env)
    record_checks(c, root)
