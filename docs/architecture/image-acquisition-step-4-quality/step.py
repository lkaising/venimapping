# ------------------------------------------------------------------------------
#  Filename: step.py
#
#  Purpose:  Declares the quality pass over the code of design step 4, the
#            VimbaX frame source, for the shared quality module: two rounds
#            of audit, defect fix, and fix, each with its checks, clang-tidy,
#            the include audit, and the static fixes. Each agent stage runs
#            on the account of the rotation table. No stage uses the camera.
#            The tests make ROS nodes in the test environment of
#            settings.json. This file holds the data of the step.
#            image-acquisition-harness/quality/ holds the code.
#
#  Usage:    python3 docs/architecture/image-acquisition-harness/core/run.py
#            docs/architecture/image-acquisition-step-4-quality
#
#  Copyright (C) 2026 Logan Kaising.  All rights reserved.
# ------------------------------------------------------------------------------

from __future__ import annotations

from pathlib import Path

from quality import checks, metrics, stages
from quality.config import QualityStep

# --- Configuration ------------------------------------------------------------

HOME = Path(__file__).resolve().parent
ROOT = HOME.parents[2]
HARNESS = "docs/architecture/image-acquisition-step-4-quality"
DESIGN = "docs/architecture/image-acquisition-design.md"
ROUNDS = (1, 2)

# The account of the audit, the defect fix and the fix, and the static
# fixes of each round. personal and work are the Claude accounts in
# settings.json. Claude personal wrote the step 4 code, so Codex audits
# first. No account audits its own fixes of the round before.
ROTATION = {
    1: ("codex", "work", "personal"),
    2: ("personal", "codex", "work"),
}
FOCUS = {1: "full", 2: "reduction"}

ROUND_PIPELINE = [
    "audit",
    "defect",
    "defect-verify",
    "fix",
    "check",
    "tidy",
    "includes",
    "static",
    "recheck",
    "tidy-gate",
    "includes-gate",
]

PACKAGE = "venimapping_camera"
PKG = f"src/{PACKAGE}"
INCLUDE = f"{PKG}/include/{PACKAGE}"
HEADER = f"{INCLUDE}/vimbax_frame_source.hpp"
SOURCE = f"{PKG}/src/vimbax_frame_source.cpp"
TEST = f"{PKG}/test/vimbax_frame_source_test.cpp"
CMAKE = f"{PKG}/CMakeLists.txt"
FILES = [HEADER, SOURCE, TEST, CMAKE]
LIBRARY = "venimapping_camera_vimbax_frame_source"
TARGET = "test_vimbax_frame_source"

# Logan edited these files by hand. They show the standard of the project.
REFERENCE_CODE = [
    f"{INCLUDE}/vimbax_camera_gateway.hpp",
    f"{PKG}/src/vimbax_camera_gateway.cpp",
    f"{PKG}/src/gateway_support/gateway_errors.hpp",
    f"{PKG}/src/gateway_support/gateway_errors.cpp",
    f"{PKG}/src/gateway_support/vimbax_response_conversion.hpp",
    f"{PKG}/src/gateway_support/vimbax_response_conversion.cpp",
    f"{PKG}/src/gateway_support/vimbax_service_calls.hpp",
    f"{PKG}/src/gateway_support/vimbax_service_calls.cpp",
]

# The required cases of design section 11 for each test target. The test
# target of step 4 holds the 9 adapter cases and no other case.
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
    TARGET: [
        "Adapter.TopicName",
        "Adapter.EmptyNamespace",
        "Adapter.QosMatches",
        "Adapter.QosIsBestEffort",
        "Adapter.Conversion",
        "Adapter.SequenceAcrossDiscards",
        "Adapter.StampBasis",
        "Adapter.NoPixelCopy",
        "Adapter.TransportLostPresent",
    ],
}
# build_and_test looks for these names in the test result files. gtest
# writes the suite names, not the target names, into its XML.
SUITES = ["AcquisitionError", "ImageFrame", "Fanout", "Adapter"]

# The public header and its frozen members. "all" freezes each public
# declaration and the layout of the private fields. Design section 7 names
# the private Impl and the factory that builds the adapter from it, so both
# stay frozen. The contents of Impl in the .cpp file may change.
INTERFACE = {HEADER: "all"}
DESIGN_PRIVATE = {
    "venimapping::camera::VimbaXFrameSource::Impl",
    "venimapping::camera::VimbaXFrameSource::VimbaXFrameSource",
}

# These test constants carry a design value or a value that the step 4
# review chose: the 2 s match limit, the 4 x 2 message with a padded row,
# and the camera clock stamp of 12673 s.
FROZEN_CONSTANTS = ["kMatchLimit", "kWidth", "kHeight", "kStep", "kCameraClockStampNs"]

# Step 3 exit check 3: these paths must not name rclcpp or sensor_msgs.
GREP_PATHS = [
    f"{INCLUDE}/image_frame.hpp",
    f"{INCLUDE}/frame_source.hpp",
    f"{PKG}/src/image_frame.cpp",
    f"{PKG}/src/frame_support",
]

# The items that the frame source library may link, as design section 12
# names them: the frame API, rclcpp, and sensor_msgs.
LAYOUT_LINKS = {
    "venimapping_camera_frame_api": "frame_api",
    "rclcpp::rclcpp": "rclcpp",
    "${rclcpp_TARGETS}": "rclcpp",
    "${sensor_msgs_TARGETS}": "sensor_msgs",
}

# Q12 measures each group. Q13 measures the C++ groups.
METRIC_GROUPS = {"production": [HEADER, SOURCE], "tests": [TEST], "cmake": [CMAKE]}
COMPLEXITY_GROUPS = {"production": [HEADER, SOURCE], "tests": [TEST]}


def reference_values() -> dict[str, str]:
    """Measures the comment density of the reference code for the prompts.
    The reference files are out of scope, so the numbers hold for the run."""
    found = metrics.measure_files(
        metrics.reader(ROOT, None), {"reference": REFERENCE_CODE}
    )["groups"]["reference"]
    comments, code = found["comment_lines"], found["code_lines"]
    return {
        "reference_comment_lines": str(comments),
        "reference_code_lines": str(code),
        "reference_density": f"{metrics.density(found):.3f}",
        "reference_ratio": str(round(code / comments)) if comments else "-",
    }


# The checks of a check stage after the core build check Q2 and test check
# Q4, as (id, check, repairable). A second entry with the same id adds its
# result to the first.
CHECKS = [
    ("Q1", checks.check_scope, True),
    ("Q3", checks.check_warnings, True),
    ("Q4", checks.check_case_list, True),
    ("Q5", checks.check_required, True),
    ("Q6", checks.check_repeat, True),
    ("Q7", checks.check_interface, True),
    ("Q8", checks.check_strength, True),
    ("Q9", checks.check_model, True),
    ("Q10", checks.check_layout, True),
    ("Q11", checks.check_suppressions, True),
    ("Q12", checks.check_comments, True),
    ("Q13", checks.check_complexity, True),
    ("Q14", checks.check_manifest, True),
    ("Q14", checks.check_export, True),
    ("Q14", checks.check_grep, True),
    ("Q14", checks.check_probe, True),
]

FAILURE_HINTS = [
    (
        "vimbax_camera_node process runs",
        (
            "A camera driver process ran during the tests, so a file change cannot fix "
            "it. Step 4 quality needs no driver. Find out who started it and stop it."
        ),
    ),
    (
        "the test environment is wrong",
        (
            "The harness stages need ROS_DOMAIN_ID other than 0 and "
            "ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST. Set both in test_env in "
            "settings.json."
        ),
    ),
    (
        "Q6:",
        (
            "test_vimbax_frame_source passed once and then failed in a later run. Read "
            "the XML of each run in repeat/ and the repair notes."
        ),
    ),
]

CONFIG = QualityStep(
    name="Step 4 quality",
    scope="step4-quality",
    trailer="Step4-Quality",
    stage_env="STEP4_QUALITY_STAGE",
    home=HOME,
    folder=HARNESS,
    design=DESIGN,
    rounds=ROUNDS,
    rotation=ROTATION,
    round_parts=ROUND_PIPELINE,
    reference_code=REFERENCE_CODE,
    package=PACKAGE,
    files=FILES,
    new_files=FILES,
    cases=CASES,
    suites=SUITES,
    build_checks=("Q2", "Q4"),
    checks=CHECKS,
    # These read only the sources and the scratch configure, so they also
    # run after a failed build.
    source_checks={"Q1", "Q7", "Q8", "Q9", "Q10", "Q11", "Q12", "Q13"},
    baseline_checks=("Q5", "Q6", "Q10", "Q14"),
    interface_id="Q7",
    interface=INTERFACE,
    design_private=DESIGN_PRIVATE,
    interface_cmake=False,
    probe_source=f"{PKG}/probes/camera_gateway_probe.cpp",
    probe=f"install/{PACKAGE}/lib/{PACKAGE}/camera_gateway_probe",
    grep_paths=GREP_PATHS,
    failure_hints=FAILURE_HINTS,
    categories=(
        "readability",
        "logic",
        "naming",
        "structure",
        "duplication",
        "dead-code",
        "best-practice",
        "comments",
        "tests",
        "types",
        "reduction",
        "cmake",
        "defect",
        "regression",
    ),
    defect=True,
    focus=FOCUS,
    reduction_categories=(
        "readability",
        "logic",
        "naming",
        "dead-code",
        "reduction",
        "duplication",
        "comments",
        "cmake",
    ),
    deltas=True,
    prompt_values=reference_values(),
    pre_checks=[("Q15", checks.check_test_env, False)],
    guard_id="Q15",
    round_gates={"Q12", "Q13"},
    sort_checks=True,
    checks_md=True,
    baseline_statics=True,
    metric_groups=METRIC_GROUPS,
    complexity_groups=COMPLEXITY_GROUPS,
    comment_target=0.5,
    build_model=True,
    interface_flags_from=SOURCE,
    strength_file=TEST,
    strength_namespace="venimapping::camera",
    frozen_constants=FROZEN_CONSTANTS,
    layout_library=LIBRARY,
    layout_links=LAYOUT_LINKS,
    layout_test=TARGET,
    layout_shared_install=(
        "venimapping_camera_gateway_api",
        "venimapping_camera_vimbax_gateway",
    ),
    repeat_target=TARGET,
    exact_targets=(TARGET,),
    manifest_depend="sensor_msgs",
    export_library=LIBRARY,
    installed_header=f"{PACKAGE}/vimbax_frame_source.hpp",
    cited_file=CMAKE,
)

STEP = stages.make_step(CONFIG)
