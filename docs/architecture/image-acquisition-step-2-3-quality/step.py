# ------------------------------------------------------------------------------
#  Filename: step.py
#
#  Purpose:  Declares the quality pass over the code of design steps 2 and 3
#            for the shared quality module: three rounds of audit and fix,
#            each with its checks, clang-tidy, the include audit, the static
#            fixes, and ThreadSanitizer. Each agent stage runs on the account
#            of the rotation table. No stage uses the camera. This file holds
#            the data of the step. image-acquisition-harness/quality/ holds
#            the code.
#
#  Usage:    python3 docs/architecture/image-acquisition-harness/core/run.py
#            docs/architecture/image-acquisition-step-2-3-quality
#
#  Copyright (C) 2026 Logan Kaising.  All rights reserved.
# ------------------------------------------------------------------------------

from __future__ import annotations

from pathlib import Path

from quality import checks, stages
from quality.checks import Context, git
from quality.config import QualityStep

# --- Configuration ------------------------------------------------------------

HOME = Path(__file__).resolve().parent
HARNESS = "docs/architecture/image-acquisition-step-2-3-quality"
OUT = f"{HARNESS}/output"
DESIGN = "docs/architecture/image-acquisition-design.md"
SCOPE = "step2-3-quality"
ROUNDS = (1, 2, 3)

# The account of the audit, the fix, and the static fixes of each round.
# personal and work are the Claude accounts in settings.json.
ROTATION = {
    1: ("personal", "codex", "work"),
    2: ("codex", "work", "personal"),
    3: ("work", "personal", "codex"),
}

# Logan edited these files by hand. They show the standard of the project.
REFERENCE_CODE = [
    "src/venimapping_camera/include/venimapping_camera/vimbax_camera_gateway.hpp",
    "src/venimapping_camera/src/vimbax_camera_gateway.cpp",
    "src/venimapping_camera/src/gateway_support/gateway_errors.hpp",
    "src/venimapping_camera/src/gateway_support/gateway_errors.cpp",
    "src/venimapping_camera/src/gateway_support/vimbax_response_conversion.hpp",
    "src/venimapping_camera/src/gateway_support/vimbax_response_conversion.cpp",
    "src/venimapping_camera/src/gateway_support/vimbax_service_calls.hpp",
    "src/venimapping_camera/src/gateway_support/vimbax_service_calls.cpp",
]

ROUND_PIPELINE = [
    "audit",
    "fix",
    "check",
    "tidy",
    "includes",
    "static",
    "recheck",
    "tidy-gate",
    "includes-gate",
    "tsan",
]

PACKAGE = "venimapping_camera"
PKG = f"src/{PACKAGE}"
INCLUDE = f"{PKG}/include/{PACKAGE}"
PROBE = f"install/{PACKAGE}/lib/{PACKAGE}/camera_gateway_probe"
# The probe source at the run base of this step, before it moved to probes/.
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
ERROR_HPP = f"{INCLUDE}/types/error.hpp"
CMAKE = f"{PKG}/CMakeLists.txt"
# In these two older files only the lines that step 2-3 added are in scope.
PARTIAL_FILES = [ERROR_HPP, CMAKE]
FILES = PARTIAL_FILES + NEW_FILES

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
# build_and_test looks for these names in the test result files. gtest
# writes the suite names, not the target names, into its XML.
SUITES = ["AcquisitionError", "ImageFrame", "Fanout"]

# The files of the frozen interface and what the check compares in each.
# "all" compares each declaration of a public header, with the exceptions
# that Logan accepted on 2026-12-01: a private member may change, except
# the layout of the private fields and the members in DESIGN_PRIVATE, and
# a private member alias may change. A dict names records and the members
# of each that count, or "all" for each member outside the private part.
PUBLIC_HEADERS = [
    f"{INCLUDE}/types/error.hpp",
    f"{INCLUDE}/types/acquisition_error.hpp",
    f"{INCLUDE}/image_frame.hpp",
    f"{INCLUDE}/frame_source.hpp",
]
FANOUT = "venimapping::camera::frame_support::FrameFanout"
INTERFACE = {
    **{rel: "all" for rel in PUBLIC_HEADERS},
    # Design section 7 names these members. waiting_pulls() and the queue
    # capacity constants may change. The Fanout tests guard the range 1 to 4.
    f"{PKG}/src/frame_support/frame_fanout.hpp": {
        "venimapping::camera::frame_support::FrameFanoutClock": "all",
        FANOUT: {
            "FrameFanout",
            "~FrameFanout",
            "operator=",
            "subscribe",
            "open_admission",
            "close_admission",
            "stats",
            "set_transport_lost",
            "on_message",
        },
    },
    # Design section 11 names these TestClock members. The other helpers
    # may change.
    f"{PKG}/test/fakes/test_clock.hpp": {
        "venimapping::camera::fakes::TestClock": {
            "realtime_ns",
            "steady_now",
            "advance",
            "arm_hold",
            "wait_until_held",
            "release_hold",
        },
    },
}
# Design section 7 names the private stage factory, and FrameFanout calls it
# as a friend, so its signature stays frozen.
DESIGN_PRIVATE = {"venimapping::camera::ImageFrame::stage"}

TO_STRING_PROBE = """#include <cstdio>
#include "venimapping_camera/types/acquisition_error.hpp"
int main()
{
  using venimapping::camera::AcquisitionCode;
  for (int value = -1; value <= 13; ++value) {
    const auto text = venimapping::camera::to_string(static_cast<AcquisitionCode>(value));
    std::printf("%d %.*s\\n", value, static_cast<int>(text.size()), text.data());
  }
  return 0;
}
"""


def check_package_xml(ctx: Context) -> tuple:
    """Step 3 check 1: package.xml has no sensor_msgs and is unchanged."""
    text = (ctx.worktree / PACKAGE_XML).read_text()
    code, _ = git(ctx, "diff", "--quiet", ctx.base, "--", PACKAGE_XML)
    named = "sensor_msgs" in text
    return (
        not named and code == 0,
        (
            f"{PACKAGE_XML} {'names' if named else 'does not name'} "
            f"sensor_msgs and is "
            f"{'unchanged' if code == 0 else 'changed'} since the run base"
        ),
    )


# The checks of a check stage, after the core build and test checks S2.1
# and T1, as (id, check, repairable). The S ids are the step 2-3 checks.
CHECKS = [
    ("Q1", checks.check_scope, True),
    ("S2.1w", checks.check_warnings, True),
    ("Q3", checks.check_case_list, True),
    ("S2.2", checks.required_cases(["test_acquisition_error"]), True),
    ("S3.2", checks.required_cases(["test_image_frame", "test_frame_fanout"]), True),
    ("S2.3", checks.check_probe, True),
    ("S3.1", check_package_xml, True),
    ("S3.3", checks.check_grep, True),
    ("Q5", checks.check_interface, True),
    ("Q6", checks.check_suppressions, True),
]

CONFIG = QualityStep(
    name="Step 2-3 quality",
    scope=SCOPE,
    trailer="Step2-3-Quality",
    stage_env="STEP2_3_QUALITY_STAGE",
    home=HOME,
    folder=HARNESS,
    design=DESIGN,
    rounds=ROUNDS,
    rotation=ROTATION,
    round_parts=ROUND_PIPELINE,
    reference_code=REFERENCE_CODE,
    package=PACKAGE,
    files=FILES,
    new_files=NEW_FILES,
    cases=CASES,
    suites=SUITES,
    build_checks=("S2.1", "T1"),
    checks=CHECKS,
    # These read only the sources, so they also run after a failed build.
    source_checks={"Q1", "S3.1", "S3.3", "Q5", "Q6"},
    baseline_checks=("S2.2", "S3.2", "S2.3", "S3.1", "S3.3"),
    interface_id="Q5",
    interface=INTERFACE,
    design_private=DESIGN_PRIVATE,
    to_string_probe=TO_STRING_PROBE,
    partial_files=PARTIAL_FILES,
    partial_base_setting="step23_base",
    partial_base_label="Step 2-3 run base",
    partial_text=(
        "In these two older files, only the lines that step 2-3 added are in scope. "
        "The numbers are line numbers at the run base `{base}`. The step 2-3 "
        "run base is `{partial_base}`. Each other line is frozen."
    ),
    partial_problem="changes frozen lines outside the step 2-3 hunks",
    scope_detail="error.hpp and CMakeLists.txt change only step 2-3 lines",
    probe_source=PROBE_SOURCE,
    probe=PROBE,
    grep_paths=GREP_PATHS,
    sanitize_checks=[("S3.4", checks.check_tsan, True)],
    sanitize_targets=["test_frame_fanout"],
    sanitize_cases=CASES["test_frame_fanout"],
)

STEP = stages.make_step(CONFIG)
