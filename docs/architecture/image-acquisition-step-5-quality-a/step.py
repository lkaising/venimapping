# ------------------------------------------------------------------------------
#  Filename: step.py
#
#  Purpose:  Declares Pass A of the quality pass over design step 5, the
#            production controller code (12 files) and the step 5 block of
#            CMakeLists.txt, for the shared quality module: two rounds of
#            audit, defect fix, and fix, each with its checks, clang-tidy,
#            the include audit, the static fixes, and the combined
#            ThreadSanitizer + AddressSanitizer stage. Each agent stage runs
#            on the account of the rotation table. No stage uses the camera.
#            This file holds the data of the step.
#            image-acquisition-harness/quality/ holds the code.
#
#  Usage:    python3 docs/architecture/image-acquisition-harness/core/run.py
#            docs/architecture/image-acquisition-step-5-quality-a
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
HARNESS = "docs/architecture/image-acquisition-step-5-quality-a"
DESIGN = "docs/architecture/image-acquisition-design.md"
ROUNDS = (1, 2)

# The account of the audit, the defect fix and the fix, and the static fixes
# of each round. personal and work are the Claude accounts in settings.json;
# codex names Codex and gemini names Gemini. Claude wrote the step 5 refactor,
# so Pass A starts with Gemini auditing. No tool audits its own round 1 fixes
# or round 1 static fixes.
ROTATION = {
    1: ("gemini", "work", "personal"),
    2: ("codex", "gemini", "work"),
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
    "sanitize",
]

PACKAGE = "venimapping_camera"
PKG = f"src/{PACKAGE}"
INCLUDE = f"{PKG}/include/{PACKAGE}"
SUPPORT = f"{PKG}/src/acquisition_support"
HEADER = f"{INCLUDE}/acquisition_controller.hpp"
SOURCE = f"{PKG}/src/acquisition_controller.cpp"
TEST_ACCESS = f"{SUPPORT}/controller_test_access.hpp"
CMAKE = f"{PKG}/CMakeLists.txt"
LIBRARY = "venimapping_camera_acquisition"
CONTROLLER_TARGET = "test_acquisition_controller"
STRESS_TARGET = "test_acquisition_controller_stress"
CONSUMER = f"{PKG}/test/installed_consumer"

# The 12 production files in scope in full for Pass A.
PROD_FILES = [
    HEADER,
    SOURCE,
    f"{SUPPORT}/control_block.hpp",
    f"{SUPPORT}/control_block.cpp",
    f"{SUPPORT}/stream_session.hpp",
    f"{SUPPORT}/stream_session.cpp",
    f"{SUPPORT}/lease_link.hpp",
    f"{SUPPORT}/lease_link.cpp",
    f"{SUPPORT}/profile_readback.hpp",
    f"{SUPPORT}/profile_readback.cpp",
    TEST_ACCESS,
    f"{SUPPORT}/stream_formats.hpp",
]
# Only the lines added to CMakeLists.txt since step5_base (the step 5
# venimapping_camera_acquisition block) are open in Pass A.
PARTIAL_FILES = [CMAKE]
FILES = [*PROD_FILES, *PARTIAL_FILES]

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

# The 33 step 5 cases of design section 11, "Tier 1: AcquisitionController".
# test_acquisition_controller holds these and no other case.
CONTROLLER_CASES = [
    f"Controller.{name}"
    for name in (
        "ColdFeedOrder",
        "SelectorBeforeMode",
        "RemoteDeviceModule",
        "KeepsFramesBeforeReply",
        "MatchTimeout",
        "FormatRefusal",
        "FormatCorrectionBits",
        "WriteNeedsConfirmedStop",
        "CorrectiveWriteOrder",
        "WriteErrorReadbackDecides",
        "ProfileMismatch",
        "FloatTolerance",
        "Busy",
        "FeedOpenDeadline",
        "ExpiredDuringReadback",
        "ExpiredBeforeStart",
        "StartFailReconciled",
        "FirstErrorMinus15",
        "WedgeOnStartTimeout",
        "WedgeOnStopFailure",
        "QueuedBeforeStart",
        "InitFailure",
        "ShutdownFromInit",
        "ShutdownBeforeStart",
        "StartShutdownOverlap",
        "InitFailureWithShutdown",
        "ShutdownFromInitWithWaiter",
        "ShutdownJoinedBeforeStartReads",
        "Shutdown",
        "DestroyWithPendingRequest",
        "FeedOutlivesController",
        "FeedDestroyDuringShutdown",
        "FeedMoveAssignIntoLive",
    )
]

# The 19 concurrency, regression, and chaos cases in the stress target.
STRESS_CASES = [
    f"ControllerStress.{name}"
    for name in (
        "TakeCloseConcurrent",
        "ShutdownSweep",
        "OptionValidation",
        "DuplicateAndEmptyStart",
        "EmptyFeedAndBadOptions",
        "DriverNotFound",
        "CreatedConcurrentShutdown",
        "DestroyDuringPost",
        "CloseVsOpenRace",
        "RecoveryChecksShutdown",
        "TriggerSelectorDriverRefusalSkipsMode",
        "TriggerSelectorTimeoutContinues",
        "GetImageBusyMessage",
        "WedgeMessageNamesBothErrors",
        "ShutdownFalseWedgeStopsStream",
        "ShutdownDuringReconciliation",
        "ShutdownTrueWedgeKeepsLastError",
        "ColdStartFailureMatrix",
        "RandomizedChaos",
    )
]

# All 6 test targets of venimapping_camera (80 cases total).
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
    "test_vimbax_frame_source": [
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
    CONTROLLER_TARGET: CONTROLLER_CASES,
    STRESS_TARGET: STRESS_CASES,
}
# build_and_test looks for these names in the test result files. gtest
# writes the suite names, not the target names, into its XML.
SUITES = [
    "AcquisitionError",
    "ImageFrame",
    "Fanout",
    "Adapter",
    "Controller",
    "ControllerStress",
]

# Both public and private test-seam headers are ROS-free and frozen in full.
# Design section 8 names Feed's private constructor and AcquisitionController's
# private Impl and constructor, so those stay frozen too.
INTERFACE = {HEADER: "all", TEST_ACCESS: "all"}
DESIGN_PRIVATE = {
    "venimapping::camera::Feed::Feed",
    "venimapping::camera::AcquisitionController::Impl",
    "venimapping::camera::AcquisitionController::AcquisitionController",
}

# Frame API + acquisition production paths must name neither rclcpp nor
# sensor_msgs.
GREP_PATHS = [
    f"{INCLUDE}/image_frame.hpp",
    f"{INCLUDE}/frame_source.hpp",
    f"{PKG}/src/image_frame.cpp",
    f"{PKG}/src/frame_support",
    HEADER,
    SOURCE,
    SUPPORT,
]

# Design section 12: venimapping_camera_acquisition links only the two
# ROS-free API targets.
LAYOUT_LINKS = {
    "venimapping_camera_gateway_api": "gateway_api",
    "venimapping_camera_frame_api": "frame_api",
}

METRIC_GROUPS = {"production": PROD_FILES, "cmake": [CMAKE]}
COMPLEXITY_GROUPS = {"production": PROD_FILES}

SANITIZE_TARGETS = [CONTROLLER_TARGET, STRESS_TARGET]
SANITIZE_CASES = CONTROLLER_CASES + STRESS_CASES
SANITIZE_ENV = {
    "thread": {
        "TSAN_OPTIONS": "detect_deadlocks=1:second_deadlock_stack=1:halt_on_error=1",
    },
    "address": {
        "ASAN_OPTIONS": "detect_leaks=1:strict_string_checks=1",
    },
}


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


# The checks of a check stage after the core build check Q2 and test check Q4,
# as (id, check, repairable). A second entry with the same id adds its result
# to the first.
CHECKS = [
    ("Q1", checks.check_scope, True),
    ("Q3", checks.check_warnings, True),
    ("Q4", checks.check_case_list, True),
    ("Q5", checks.check_required, True),
    ("Q6", checks.check_repeat, True),
    ("Q7", checks.check_interface, True),
    ("Q9", checks.check_model, True),
    ("Q10", checks.check_layout, True),
    ("Q11", checks.check_suppressions, True),
    ("Q12", checks.check_comments, True),
    ("Q13", checks.check_complexity, True),
    ("Q14", checks.check_no_ros, True),
    ("Q14", checks.check_consumer, True),
    ("Q14", checks.check_header_scope, True),
    ("Q14", checks.check_export, True),
    ("Q14", checks.check_grep, True),
    ("Q14", checks.check_probe, True),
]

SANITIZE_CHECKS = [
    ("tsan", checks.check_tsan, True),
    ("asan", checks.check_asan, True),
]

FAILURE_HINTS = [
    (
        "vimbax_camera_node process runs",
        (
            "A camera driver process ran during the tests, so a file change cannot fix "
            "it. Step 5 quality (Pass A) needs no driver. Find out who started it and "
            "stop it."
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
            "A controller test target passed once and then failed in a later run. Read "
            "the XML of each run in repeat/<target>/ and the repair notes."
        ),
    ),
    (
        "names forbidden symbols outside a comment",
        (
            "acquisition_controller.hpp must not declare get_image or GetImageOptions "
            "in step 5. Remove the declaration."
        ),
    ),
]

CONFIG = QualityStep(
    name="Step 5 quality (Pass A: production)",
    scope="step5-quality-a",
    trailer="Step5-Quality-A",
    stage_env="STEP5_QUALITY_A_STAGE",
    home=HOME,
    folder=HARNESS,
    design=DESIGN,
    rounds=ROUNDS,
    rotation=ROTATION,
    round_parts=ROUND_PIPELINE,
    reference_code=REFERENCE_CODE,
    package=PACKAGE,
    files=FILES,
    new_files=PROD_FILES,
    cases=CASES,
    suites=SUITES,
    build_checks=("Q2", "Q4"),
    checks=CHECKS,
    # These read only the sources and the scratch configure, so they also run
    # after a failed build. Q14 is omitted because check_consumer and
    # check_export need the build.
    source_checks={"Q1", "Q7", "Q9", "Q10", "Q11", "Q12", "Q13"},
    baseline_checks=("Q5", "Q6", "Q10", "Q14"),
    interface_id="Q7",
    interface=INTERFACE,
    design_private=DESIGN_PRIVATE,
    interface_cmake=False,
    partial_files=PARTIAL_FILES,
    partial_base_setting="step5_base",
    partial_base_label="Step 5 base commit",
    partial_text=(
        "In this older file, only the lines that step 5 added (the "
        "`venimapping_camera_acquisition` block) are in scope. The numbers are "
        "line numbers at the run base `{base}`. The step 5 base commit is "
        "`{partial_base}`. Each other line is frozen."
    ),
    partial_problem="changes frozen lines outside the step 5 hunks",
    scope_detail="CMakeLists.txt changes only step 5 lines",
    probe_source=f"{PKG}/probes/camera_gateway_probe.cpp",
    probe=f"install/{PACKAGE}/lib/{PACKAGE}/camera_gateway_probe",
    grep_paths=GREP_PATHS,
    sanitize_checks=SANITIZE_CHECKS,
    sanitize_targets=SANITIZE_TARGETS,
    sanitize_cases=SANITIZE_CASES,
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
    comment_target=0.50,
    build_model=True,
    interface_flags_from="",
    layout_library=LIBRARY,
    layout_links=LAYOUT_LINKS,
    layout_tests=(CONTROLLER_TARGET, STRESS_TARGET),
    layout_test_private_src=(CONTROLLER_TARGET, STRESS_TARGET),
    layout_shared_install=(
        "venimapping_camera_gateway_api",
        "venimapping_camera_vimbax_gateway",
    ),
    repeat_targets=(CONTROLLER_TARGET, STRESS_TARGET),
    exact_targets=(CONTROLLER_TARGET,),
    export_library=LIBRARY,
    installed_header=f"{PACKAGE}/acquisition_controller.hpp",
    cited_file=CMAKE,
    sanitizers=("thread", "address"),
    sanitize_env=SANITIZE_ENV,
    no_ros_library=LIBRARY,
    consumer_project=CONSUMER,
    header_scope_file=HEADER,
    forbidden_header_symbols=("get_image", "GetImageOptions"),
)

STEP = stages.make_step(CONFIG)
