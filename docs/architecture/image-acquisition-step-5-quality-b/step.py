# ------------------------------------------------------------------------------
#  Filename: step.py
#
#  Purpose:  Declares Pass B of the quality pass over design step 5, the
#            step 5 fakes (4 files) and the split controller tests and stress
#            target (7 files), for the shared quality module: two rounds of
#            audit, defect fix, and fix, each with its checks, clang-tidy,
#            the include audit, the static fixes, and the combined
#            ThreadSanitizer + AddressSanitizer stage. Each agent stage runs
#            on the account of the rotation table. No stage uses the camera.
#            This file holds the data of the step.
#            image-acquisition-harness/quality/ holds the code.
#
#  Usage:    python3 docs/architecture/image-acquisition-harness/core/run.py
#            docs/architecture/image-acquisition-step-5-quality-b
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
HARNESS = "docs/architecture/image-acquisition-step-5-quality-b"
DESIGN = "docs/architecture/image-acquisition-design.md"
ROUNDS = (1, 2)

# The account of the audit, the defect fix and the fix, and the static fixes
# of each round. personal and work are the Claude accounts in settings.json;
# codex names Codex and gemini names Gemini. Claude wrote the step 5 refactor,
# so Pass B starts with Codex auditing. No tool audits its own round 1 fixes
# or round 1 static fixes.
ROTATION = {
    1: ("codex", "personal", "work"),
    2: ("gemini", "codex", "personal"),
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
TEST_DIR = f"{PKG}/test"
FAKES_DIR = f"{TEST_DIR}/fakes"
CONTROLLER_TARGET = "test_acquisition_controller"
STRESS_TARGET = "test_acquisition_controller_stress"
CONSUMER = f"{TEST_DIR}/installed_consumer"

FAKE_GATEWAY_HPP = f"{FAKES_DIR}/fake_camera_gateway.hpp"
FAKE_GATEWAY_CPP = f"{FAKES_DIR}/fake_camera_gateway.cpp"
FAKE_SOURCE_HPP = f"{FAKES_DIR}/fake_frame_source.hpp"
FAKE_SOURCE_CPP = f"{FAKES_DIR}/fake_frame_source.cpp"

SUPPORT_HPP = f"{TEST_DIR}/controller_test_support.hpp"
SUPPORT_CPP = f"{TEST_DIR}/controller_test_support.cpp"
START_TEST = f"{TEST_DIR}/controller_start_sequence_test.cpp"
LEASES_TEST = f"{TEST_DIR}/controller_leases_deadlines_test.cpp"
RECOVERY_TEST = f"{TEST_DIR}/controller_recovery_test.cpp"
LIFECYCLE_TEST = f"{TEST_DIR}/controller_lifecycle_test.cpp"
STRESS_TEST = f"{TEST_DIR}/acquisition_controller_stress_test.cpp"

# The 4 step 5 fake files (test_clock.{hpp,cpp} is step 3 and stays out of scope).
FAKE_FILES = [
    FAKE_GATEWAY_HPP,
    FAKE_GATEWAY_CPP,
    FAKE_SOURCE_HPP,
    FAKE_SOURCE_CPP,
]
# The 7 step 5 test and test-support files.
TEST_FILES = [
    SUPPORT_HPP,
    SUPPORT_CPP,
    START_TEST,
    LEASES_TEST,
    RECOVERY_TEST,
    LIFECYCLE_TEST,
    STRESS_TEST,
]
# All 11 files in scope in full (CMakeLists.txt and production code are out of scope).
FILES = [*FAKE_FILES, *TEST_FILES]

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
SUITES = [
    "AcquisitionError",
    "ImageFrame",
    "Fanout",
    "Adapter",
    "Controller",
    "ControllerStress",
]

# Freeze the step 5-7 fake contracts in fake_frame_source.hpp and
# fake_camera_gateway.hpp while leaving private members and internal template
# helpers (SubscriptionHooks, kScriptable, report_scripted_type,
# scripted_value, not_modeled) free to refactor.
FAKES_NS = "venimapping::camera::fakes"
INTERFACE = {
    FAKE_SOURCE_HPP: {
        f"{FAKES_NS}::FakeFrameSource": "all",
    },
    FAKE_GATEWAY_HPP: {
        f"{FAKES_NS}::FakeCameraGateway": "all",
        f"{FAKES_NS}::ScriptedResult": "all",
        f"{FAKES_NS}::FakeStreamState": "all",
        f"{FAKES_NS}::GatewayMethod": "all",
        f"{FAKES_NS}::ScriptedValue": "all",
        f"{FAKES_NS}::fake_driver_error": "all",
        f"{FAKES_NS}::fake_gateway_timeout": "all",
        f"{FAKES_NS}::kVmbErrorInternalFault": "all",
        f"{FAKES_NS}::kVmbErrorNotFound": "all",
        f"{FAKES_NS}::kVmbErrorInvalidAccess": "all",
        f"{FAKES_NS}::kVmbErrorInvalidCall": "all",
        f"{FAKES_NS}::kGatewayResponseTimeout": "all",
    },
}

# Multi-file helper-aware Q8 test strength over all 5 test translation units
# and shared controller_test_support.{hpp,cpp}, plus 13 frozen constants.
STRENGTH_FILES = [
    START_TEST,
    LEASES_TEST,
    RECOVERY_TEST,
    LIFECYCLE_TEST,
    STRESS_TEST,
]
STRENGTH_SUPPORT_FILES = [SUPPORT_HPP, SUPPORT_CPP]
FROZEN_CONSTANTS = {
    SUPPORT_HPP: [
        "kTolerance",
        "kWaitLimit",
        "kFrameWidth",
        "kFrameHeight",
    ],
    LIFECYCLE_TEST: [
        "kLifecycleRuns",
        "kDestroyRuns",
    ],
    STRESS_TEST: [
        "kTakeCloseRuns",
        "kCreatedShutdownRuns",
        "kDestroyDuringPostRuns",
        "kCloseOpenRuns",
        "kChaosSeed",
        "kChaosRounds",
        "kChaosChurn",
    ],
}

METRIC_GROUPS = {"fakes": FAKE_FILES, "tests": TEST_FILES}
COMPLEXITY_GROUPS = {"fakes": FAKE_FILES, "tests": TEST_FILES}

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


CHECKS = [
    ("Q1", checks.check_scope, True),
    ("Q3", checks.check_warnings, True),
    ("Q4", checks.check_case_list, True),
    ("Q5", checks.check_required, True),
    ("Q6", checks.check_repeat, True),
    ("Q7", checks.check_interface, True),
    ("Q8", checks.check_strength, True),
    ("Q11", checks.check_suppressions, True),
    ("Q12", checks.check_comments, True),
    ("Q13", checks.check_complexity, True),
    ("Q14", checks.check_consumer, True),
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
            "it. Step 5 quality (Pass B) needs no driver. Find out who started it and "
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
]

CONFIG = QualityStep(
    name="Step 5 quality (Pass B: fakes and tests)",
    scope="step5-quality-b",
    trailer="Step5-Quality-B",
    stage_env="STEP5_QUALITY_B_STAGE",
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
    source_checks={"Q1", "Q7", "Q8", "Q11", "Q12", "Q13"},
    baseline_checks=("Q5", "Q6", "Q14"),
    interface_id="Q7",
    interface=INTERFACE,
    interface_cmake=False,
    probe_source=f"{PKG}/probes/camera_gateway_probe.cpp",
    probe=f"install/{PACKAGE}/lib/{PACKAGE}/camera_gateway_probe",
    sanitize_checks=SANITIZE_CHECKS,
    sanitize_targets=SANITIZE_TARGETS,
    sanitize_cases=SANITIZE_CASES,
    failure_hints=FAILURE_HINTS,
    # CMakeLists.txt is out of scope in Pass B, so "cmake" is excluded.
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
    comment_target=0.35,
    build_model=False,
    interface_flags_from="",
    strength_namespace="venimapping::camera::test_support",
    frozen_constants=FROZEN_CONSTANTS,
    repeat_targets=(CONTROLLER_TARGET, STRESS_TARGET),
    exact_targets=(CONTROLLER_TARGET,),
    sanitizers=("thread", "address"),
    sanitize_env=SANITIZE_ENV,
    consumer_project=CONSUMER,
    strength_files=STRENGTH_FILES,
    strength_support_files=STRENGTH_SUPPORT_FILES,
    strength_helper_aware=True,
)

STEP = stages.make_step(CONFIG)
