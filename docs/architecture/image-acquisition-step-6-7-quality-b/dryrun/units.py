# ------------------------------------------------------------------------------
#  Filename: units.py
#
#  Purpose:  Unit checks of the step 6-7 quality Pass B dry run: Q1 scope
#            isolation (6 test files in scope; fakes, start sequence test,
#            and production files rejected), Q7 real clang AST snapshot on all
#            4 frozen headers (fake_frame_source.hpp, fake_camera_gateway.hpp,
#            acquisition_controller.hpp, controller_test_access.hpp; leaving
#            controller_test_support.hpp unfrozen), Q8 multi-file helper-aware
#            strength_snapshot (all 81 cases and all 41 frozen constants across
#            5 files), and Pass B record validation (no cmake category).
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

    edit(tree, step.RECOVERY_TEST, "namespace {\n", "namespace {\n// ok\n")
    commit_all(tree, "in scope")
    inside = checks.check_scope(ctx)

    edit(tree, step.START_TEST, "namespace {\n", "namespace {\n// out of scope\n")
    commit_all(tree, "out of scope start test")
    outside_start = checks.check_scope(ctx)

    edit(
        tree,
        f"{step.FAKES_DIR}/fake_camera_gateway.cpp",
        "namespace {\n",
        "namespace {\n// out of scope\n",
    )
    commit_all(tree, "out of scope fake")
    outside_fake = checks.check_scope(ctx)

    c.check(
        inside[0]
        and not outside_start[0]
        and f"{step.START_TEST} is out of scope" in outside_start[1]
        and not outside_fake[0]
        and f"{step.FAKES_DIR}/fake_camera_gateway.cpp is out of scope" in outside_fake[1],
        "units: Q1 accepts Pass B files and rejects controller_start_sequence_test.cpp and fakes",
        f"{inside[1]} | {outside_start[1]} | {outside_fake[1]}",
    )


def interface_checks(c, root: Path, commit: str, env: dict[str, str]) -> None:
    tree = tree_of(root, commit, "iface")
    ctx = context(tree, root / "iface-log", env)
    base = checks.interface_snapshot(ctx)
    decls = base["declarations"]
    gw_lines = decls.get(step.FAKE_GATEWAY_HPP, [])
    src_lines = decls.get(step.FAKE_SOURCE_HPP, [])
    hdr_lines = decls.get(step.HEADER, [])
    seam_lines = decls.get(step.TEST_ACCESS, [])
    total = sum(len(v) for v in decls.values())
    c.check(
        not base["errors"]
        and set(decls) == {step.FAKE_SOURCE_HPP, step.FAKE_GATEWAY_HPP, step.HEADER, step.TEST_ACCESS}
        and step.SUPPORT_HPP not in decls
        and any("FakeStreamState::kActive" in line for line in gw_lines)
        and any("GatewayMethod::kStreamStart" in line for line in gw_lines)
        and any("FakeFrameSource::inject" in line for line in src_lines)
        and any("GetImageOptions" in line for line in hdr_lines)
        and any("get_image" in line for line in hdr_lines)
        and len(seam_lines) >= 2
        and total == 213,
        "units: Q7 real clang AST snapshot freezes all 4 headers (213 decls) and leaves controller_test_support.hpp unfrozen",
        f"gw={len(gw_lines)}, src={len(src_lines)}, hdr={len(hdr_lines)}, seam={len(seam_lines)}, total={total}, err={base['errors']}",
    )

    # Forbidden: rename FakeStreamState enumerator.
    edit(tree, step.FAKE_GATEWAY_HPP, "  kActive,\n", "  kRunning,\n")
    bad_enum = checks.interface_snapshot(ctx)
    diffs_fake = checks.snapshot_differences(base, bad_enum)
    c.check(
        bool(diffs_fake) and "FakeStreamState" in diffs_fake[0],
        "units: Q7 catches FakeStreamState enumerator rename",
        str(diffs_fake[:1]),
    )
    edit(tree, step.FAKE_GATEWAY_HPP, "  kRunning,\n", "  kActive,\n")

    # Forbidden: change get_image signature in acquisition_controller.hpp.
    edit(
        tree,
        step.HEADER,
        "[[nodiscard]] Expected<ImageFrame> get_image(const GetImageOptions& options);",
        "[[nodiscard]] Expected<ImageFrame> get_image(GetImageOptions options);",
    )
    bad_hdr = checks.interface_snapshot(ctx)
    diffs_hdr = checks.snapshot_differences(base, bad_hdr)
    c.check(
        bool(diffs_hdr) and "get_image" in diffs_hdr[0],
        "units: Q7 catches get_image signature change in acquisition_controller.hpp",
        str(diffs_hdr[:1]),
    )


def strength_checks(c, root: Path, commit: str, env: dict[str, str]) -> None:
    tree = tree_of(root, commit, "strength")
    ctx = context(tree, root / "strength-log", env)
    snap = checks.strength_snapshot(ctx)
    expected_cases = set(step.CONTROLLER_CASES + step.STRESS_CASES)
    c.check(
        not snap["errors"]
        and len(snap["constants"]) == 41
        and set(snap["counts"]) == expected_cases
        and all(count > 0 for count in snap["counts"].values()),
        "units: Q8 real strength_snapshot captures all 41 frozen constants and all 81 cases with positive counts",
        f"constants={len(snap['constants'])}, cases={len(snap['counts'])}, err={snap['errors']}",
    )

    # Allowed: extract repeated assertions into a same-file helper in leases test.
    ctx.frozen["strength"] = snap
    edit(
        tree,
        step.LEASES_TEST,
        "  EXPECT_TRUE(is_code(second, AcquisitionCode::kRequestBusy)) << describe(second);\n"
        "  EXPECT_EQ(rig_.gateway_calls().size(), calls_before);\n"
        "  EXPECT_EQ(rig_.source.subscriptions_opened(), opened_before);\n"
        "  EXPECT_EQ(rig_.status().leases, 1U);\n",
        "  const auto check_busy = [&] {\n"
        "    EXPECT_TRUE(is_code(second, AcquisitionCode::kRequestBusy)) << describe(second);\n"
        "    EXPECT_EQ(rig_.gateway_calls().size(), calls_before);\n"
        "    EXPECT_EQ(rig_.source.subscriptions_opened(), opened_before);\n"
        "    EXPECT_EQ(rig_.status().leases, 1U);\n"
        "  };\n"
        "  check_busy();\n",
    )
    ok_helper = checks.check_strength(ctx)
    c.check(
        ok_helper[0],
        "units: Q8 helper-aware counting allows refactoring assertions into a helper",
        ok_helper[1],
    )

    # Forbidden: lower a hoisted timing constant.
    edit(
        tree,
        step.LEASES_TEST,
        "constexpr std::chrono::milliseconds kExpiredMatchLastPoll{350};",
        "constexpr std::chrono::milliseconds kExpiredMatchLastPoll{310};",
    )
    bad_hoisted = checks.check_strength(ctx)
    c.check(
        not bad_hoisted[0] and "kExpiredMatchLastPoll" in bad_hoisted[1],
        "units: Q8 catches changing hoisted constant kExpiredMatchLastPoll",
        bad_hoisted[1],
    )

    # Forbidden: lower a stress constant.
    edit(
        tree,
        step.STRESS_TEST,
        "constexpr int kChaosRounds = 8;",
        "constexpr int kChaosRounds = 4;",
    )
    bad_const = checks.check_strength(ctx)
    c.check(
        not bad_const[0] and "kChaosRounds" in bad_const[1],
        "units: Q8 catches lowering kChaosRounds in acquisition_controller_stress_test.cpp",
        bad_const[1],
    )


def record_checks(c, root: Path) -> None:
    cfg = step.CONFIG
    out = root / "records"
    folder = out / "r1"
    folder.mkdir(parents=True)
    (folder / "findings.md").write_text("".join(f"## {rel}\n" for rel in cfg.files))
    entry = {
        "id": "r1-1",
        "file": step.RECOVERY_TEST,
        "line": 22,
        "function": "StartFailReconciled",
        "category": "cmake",
        "problem": "Trying to use cmake category in Pass B where CMake is out of scope.",
        "change": "This should be rejected by Pass B record validation rules.",
        "why_safe": "Never applied; verifies Pass B omits cmake from categories.",
        "code_delta": 0,
        "comment_delta": 0,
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
        any("category 'cmake' is not one of" in p for p in problems),
        "units: Pass B rejects the cmake category because CMakeLists.txt is out of scope",
        str(problems),
    )


def run(root: Path, c, commit: str) -> None:
    root.mkdir(parents=True, exist_ok=True)
    env_script = root / "env.sh"
    env_script.write_text(ENV_SCRIPT)
    env = ros_env(env_script)
    scope_checks(c, root, commit)
    interface_checks(c, root, commit, env)
    strength_checks(c, root, commit, env)
    record_checks(c, root)
