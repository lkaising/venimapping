# ------------------------------------------------------------------------------
#  Filename: checks.py
#
#  Purpose:  Holds the exit checks of design steps 2 and 3 that the harness
#            core does not hold: the new compiler warnings against the run
#            base, the result of each required gtest case, the probe, the
#            package.xml rule, the rclcpp and sensor_msgs grep, and the
#            ThreadSanitizer run of test_frame_fanout.
#
#  Usage:    import checks
#
#  Copyright (C) 2026 Logan Kaising.  All rights reserved.
# ------------------------------------------------------------------------------

from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from core import build
from core.build import Shell

# --- Configuration ------------------------------------------------------------

PACKAGE = "venimapping_camera"
PKG = f"src/{PACKAGE}"
INCLUDE = f"{PKG}/include/{PACKAGE}"
PROBE = f"install/{PACKAGE}/lib/{PACKAGE}/camera_gateway_probe"
PROBE_SOURCE = f"{PKG}/src/camera_gateway_probe.cpp"
PACKAGE_XML = f"{PKG}/package.xml"

# Design section 13, step 2 files, then step 3 files.
STEP2_NEW = [
    f"{INCLUDE}/types/acquisition_error.hpp",
    f"{PKG}/test/acquisition_error_test.cpp",
]
STEP3_NEW = [
    f"{INCLUDE}/image_frame.hpp",
    f"{INCLUDE}/frame_source.hpp",
    f"{PKG}/src/image_frame.cpp",
    f"{PKG}/src/frame_support/frame_fanout.hpp",
    f"{PKG}/src/frame_support/frame_fanout.cpp",
    f"{PKG}/test/fakes/test_clock.hpp",
    f"{PKG}/test/fakes/test_clock.cpp",
    f"{PKG}/test/image_frame_test.cpp",
    f"{PKG}/test/frame_fanout_test.cpp",
]
NEW_FILES = STEP2_NEW + STEP3_NEW
CHANGED_FILES = [f"{INCLUDE}/types/error.hpp", f"{PKG}/CMakeLists.txt"]
FILES = CHANGED_FILES + NEW_FILES

# Step 3 exit check 3: these paths must not name rclcpp or sensor_msgs.
GREP_PATHS = [
    f"{INCLUDE}/image_frame.hpp",
    f"{INCLUDE}/frame_source.hpp",
    f"{PKG}/src/image_frame.cpp",
    f"{PKG}/src/frame_support",
]

# The required gtest cases of design section 11 for each test target.
CASES = {
    "test_acquisition_error": [
        "AcquisitionError.FixedNumbers",
        "AcquisitionError.Factory",
    ],
    "test_image_frame": [
        "ImageFrame.RejectsBadLayout",
        "ImageFrame.CopySharesOwner",
        "ImageFrame.OutlivesOwnerHandle",
    ],
    "test_frame_fanout": [
        "Fanout.SequenceFromOne",
        "Fanout.ClosedAdmissionDiscards",
        "Fanout.BoundaryDiscards",
        "Fanout.StampBasisDiscards",
        "Fanout.EpochAndBits",
        "Fanout.DropOldest",
        "Fanout.CapacityRange",
        "Fanout.CloseWakesTake",
        "Fanout.CloseAdmissionClears",
        "Fanout.WrongThread",
        "Fanout.SubscribeAfterPush",
        "Fanout.InFlightPushAfterLink",
        "Fanout.CallbackDuration",
        "Fanout.SourceGone",
    ],
}
TARGETS = list(CASES)
SANITIZED_TARGETS = ["test_frame_fanout"]
# build_and_test looks for these names in the test result files. gtest
# writes the suite names, not the target names, into its XML.
SUITES = ["AcquisitionError", "ImageFrame", "Fanout"]


@dataclass
class Context:
    """What an exit check reads. A check may add its findings to facts."""

    worktree: Path
    base: str
    shell: Shell
    log_dir: Path
    colcon: list[str]
    timeout_s: float
    run_dir: Path
    baseline: list[dict]
    prefix: list[str]
    facts: dict = field(default_factory=dict)


# --- Helpers ------------------------------------------------------------------


def missing_tools(env: dict[str, str], names: list[str]) -> list[str]:
    return [n for n in names if not shutil.which(n, path=env.get("PATH"))]


def git(ctx: Context, *args: str) -> tuple[int, str]:
    result = subprocess.run(["git", *args], cwd=ctx.worktree,
                            capture_output=True, text=True,
                            stdin=subprocess.DEVNULL)
    return result.returncode, result.stdout + result.stderr


def keep_results(ctx: Context, build_base: Path, targets: list[str]) -> None:
    """Copies the gtest XML and output of each target to the stage logs."""
    folder = ctx.log_dir / "gtest"
    folder.mkdir(parents=True, exist_ok=True)
    base = build_base / PACKAGE
    for target in targets:
        for source in (base / "test_results" / PACKAGE / f"{target}.gtest.xml",
                       base / "ament_cmake_gtest" / f"{target}.txt"):
            if source.is_file():
                shutil.copyfile(source, folder / source.name)


def worktree_cases(ctx: Context) -> dict[str, str]:
    if "cases" not in ctx.facts:
        results = ctx.worktree / "build" / PACKAGE / "test_results" / PACKAGE
        cases: dict[str, str] = {}
        for target in TARGETS:
            cases.update(build.gtest_results(
                results / f"{target}.gtest.xml", PACKAGE))
        ctx.facts["cases"] = cases
        keep_results(ctx, ctx.worktree / "build", TARGETS)
    return ctx.facts["cases"]


def describe(warnings: list[dict], limit: int = 8) -> str:
    text = "; ".join(f"{w['file']}:{w['line']} {w['flag']} {w['text']}"
                     for w in warnings[:limit])
    more = len(warnings) - limit
    return text + (f"; and {more} more" if more > 0 else "")


# --- Exit checks --------------------------------------------------------------


def check_warnings(ctx: Context) -> tuple:
    """Step 2 check 1: no warning that the run base does not have."""
    found = build.warning_build(ctx.shell, ctx.colcon, ctx.worktree,
                                ctx.run_dir / "warnings", PACKAGE,
                                ctx.timeout_s)
    ctx.facts["warnings"] = found
    if found["exit"] != 0:
        return False, (f"the full warning build ended with exit "
                       f"{found['exit']}")
    new = build.new_warnings(ctx.baseline, found["warnings"])
    ctx.facts["new_warnings"] = new
    if new:
        return False, (f"new compiler warnings ({len(new)}): "
                       f"{describe(new)}")
    return True, (f"no new warning: {len(found['warnings'])} in the package "
                  f"files, {len(ctx.baseline)} at the run base")


def check_step2_cases(ctx: Context) -> tuple:
    """Step 2 check 2: test_acquisition_error ran and each case passed."""
    return build.case_check(worktree_cases(ctx),
                            CASES["test_acquisition_error"])


def check_step3_cases(ctx: Context) -> tuple:
    """Step 3 check 2: each test_image_frame and test_frame_fanout case."""
    return build.case_check(worktree_cases(ctx),
                            CASES["test_image_frame"]
                            + CASES["test_frame_fanout"])


def check_probe(ctx: Context) -> tuple:
    """Step 2 check 3: the probe builds with no source change."""
    code, output = git(ctx, "diff", "--quiet", ctx.base, "--", PROBE_SOURCE)
    exists = (ctx.worktree / PROBE).is_file()
    if code not in (0, 1):
        return False, f"git diff failed: {output.strip()}", False
    return (code == 0 and exists,
            f"{PROBE_SOURCE} {'unchanged' if code == 0 else 'changed'} "
            f"since the run base; {PROBE} "
            f"{'exists' if exists else 'is missing'}")


def check_package_xml(ctx: Context) -> tuple:
    """Step 3 check 1: package.xml has no sensor_msgs and is unchanged."""
    text = (ctx.worktree / PACKAGE_XML).read_text()
    code, _ = git(ctx, "diff", "--quiet", ctx.base, "--", PACKAGE_XML)
    named = "sensor_msgs" in text
    return (not named and code == 0,
            f"{PACKAGE_XML} {'names' if named else 'does not name'} "
            f"sensor_msgs and is "
            f"{'unchanged' if code == 0 else 'changed'} since the run base")


def check_grep(ctx: Context) -> tuple:
    """Step 3 check 3: the frame API names neither rclcpp nor sensor_msgs."""
    code, output = git(ctx, "grep", "-n", "-E", "rclcpp|sensor_msgs", "--",
                       *GREP_PATHS)
    if code == 1 and not output.strip():
        return True, "git grep printed nothing and exited 1"
    if code == 0:
        lines = output.strip().splitlines()
        return False, (f"git grep found {len(lines)} lines: "
                       + "; ".join(lines[:5]))
    return False, f"git grep exit {code}: {output.strip()[:300]}", False


def check_tsan(ctx: Context) -> tuple:
    """Step 3 check 4: test_frame_fanout passes under ThreadSanitizer."""
    missing = missing_tools(ctx.shell.env, [ctx.prefix[0], ctx.colcon[0]])
    if missing:
        return False, f"missing tool on PATH: {', '.join(missing)}", False
    folder = ctx.run_dir / "sanitize-thread"
    result = build.sanitizer_test(
        ctx.shell, ctx.colcon, ctx.worktree, folder, PACKAGE, "thread",
        SANITIZED_TARGETS, ctx.prefix, ctx.timeout_s)
    ctx.facts["tsan"] = result
    keep_results(ctx, folder / "b", SANITIZED_TARGETS)
    if result["build_exit"] != 0:
        return False, (f"the ThreadSanitizer build ended with exit "
                       f"{result['build_exit']}")
    if result["fatal"]:
        return False, (f"the ThreadSanitizer run cannot start: "
                       f"{result['fatal'][0]}"), False
    required = CASES["test_frame_fanout"]
    passed, detail = build.case_check(result["cases"], required)
    reports = result["reports"]
    if reports:
        passed = False
        detail = (f"ThreadSanitizer reports in "
                  + ", ".join(f"{case} ({lines[0]})"
                              for case, lines in reports.items())
                  + f"; gtest results: {detail}")
    elif passed and result["test_exit"] != 0:
        passed = False
        detail = (f"colcon test ended with exit {result['test_exit']} with "
                  f"no ThreadSanitizer report; {detail}")
    elif passed:
        detail = f"{detail} under ThreadSanitizer, with no report"
    return passed, detail


# The checks of the build stage, after the core build and test checks S2.1
# and T1, as (id, check, repairable). The flag is a default, and a failure
# can return its own flag. A failure of a file that an agent wrote is
# repairable. A failed git command is not.
BUILD_CHECKS = [
    ("S2.1w", check_warnings, True),
    ("S2.2", check_step2_cases, True),
    ("S3.2", check_step3_cases, True),
    ("S2.3", check_probe, True),
    ("S3.1", check_package_xml, True),
    ("S3.3", check_grep, True),
]
# These read only the sources, so they also run after a failed build.
SOURCE_CHECKS = {"S3.1", "S3.3"}
SANITIZE_CHECKS = [("S3.4", check_tsan, True)]
EXIT_CHECKS = BUILD_CHECKS + SANITIZE_CHECKS


def run_checks(ctx: Context, entries: list, checks: list[dict],
               only: set[str] | None = None) -> None:
    """Runs each entry and appends its result to checks."""
    for check_id, function, repairable in entries:
        if only is not None and check_id not in only:
            continue
        found = function(ctx)
        passed, detail = found[0], found[1]
        flag = found[2] if len(found) > 2 else repairable
        checks.append({"id": check_id, "passed": passed, "detail": detail,
                       "repairable": flag})
        ctx.shell.note(f"# check {check_id}: {'PASS' if passed else 'FAIL'} "
                       f"{detail}")
