# ------------------------------------------------------------------------------
#  Filename: step.py
#
#  Purpose:  Declares Pass B of the quality pass over design steps 6 and 7,
#            covering the 6 controller test and test-support files, for the
#            shared quality module: two rounds of audit, defect fix, and fix,
#            each with its checks (including multi-file helper-aware Q8 over
#            41 frozen constants and 81 cases, plus Q16 < 30.0 s runtime),
#            clang-tidy, the include audit, the static fixes, and the combined
#            ThreadSanitizer + AddressSanitizer stage. Each agent stage runs on
#            the account of the rotation table. No stage uses the camera. This
#            file holds the data of the step.
#            image-acquisition-harness/quality/ holds the code.
#
#  Usage:    python3 docs/architecture/image-acquisition-harness/core/run.py
#            docs/architecture/image-acquisition-step-6-7-quality-b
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
HARNESS = "docs/architecture/image-acquisition-step-6-7-quality-b"
DESIGN = "docs/architecture/image-acquisition-design.md"
ROUNDS = (1, 2)

# The account of the audit, the defect fix and the fix, and the static fixes
# of each round. personal and work are the Claude accounts in settings.json;
# codex names Codex and gemini names Gemini. No tool audits its own round 1
# fixes or round 1 static fixes.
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
SUPPORT = f"{PKG}/src/acquisition_support"
TEST_DIR = f"{PKG}/test"
FAKES_DIR = f"{TEST_DIR}/fakes"
HEADER = f"{INCLUDE}/acquisition_controller.hpp"
TEST_ACCESS = f"{SUPPORT}/controller_test_access.hpp"
CONTROLLER_TARGET = "test_acquisition_controller"
STRESS_TARGET = "test_acquisition_controller_stress"
CONSUMER = f"{TEST_DIR}/installed_consumer"

# Plain controller suite runtime limit (Q16).
RUNTIME_LIMIT_S = 30.0

FAKE_GATEWAY_HPP = f"{FAKES_DIR}/fake_camera_gateway.hpp"
FAKE_SOURCE_HPP = f"{FAKES_DIR}/fake_frame_source.hpp"

SUPPORT_HPP = f"{TEST_DIR}/controller_test_support.hpp"
SUPPORT_CPP = f"{TEST_DIR}/controller_test_support.cpp"
START_TEST = f"{TEST_DIR}/controller_start_sequence_test.cpp"
LEASES_TEST = f"{TEST_DIR}/controller_leases_deadlines_test.cpp"
RECOVERY_TEST = f"{TEST_DIR}/controller_recovery_test.cpp"
LIFECYCLE_TEST = f"{TEST_DIR}/controller_lifecycle_test.cpp"
STRESS_TEST = f"{TEST_DIR}/acquisition_controller_stress_test.cpp"

# The 6 step 6-7 test and test-support files in scope in full.
# test/fakes/*, controller_start_sequence_test.cpp, CMakeLists.txt, and all
# production files stay read-only.
TEST_FILES = [
    SUPPORT_HPP,
    SUPPORT_CPP,
    LEASES_TEST,
    RECOVERY_TEST,
    LIFECYCLE_TEST,
    STRESS_TEST,
]
FILES = list(TEST_FILES)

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

# The 59 cases of design section 11 for steps 5, 6, and 7.
# test_acquisition_controller holds these and no other case.
CONTROLLER_CASES = [
    f"Controller.{name}"
    for name in (
        # Start sequence (12, step 5)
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
        # Leases, get_image, and deadlines (4 step 5 + 8 step 6)
        "Busy",
        "FeedOpenDeadline",
        "ExpiredDuringReadback",
        "ExpiredBeforeStart",
        "LeaseCount",
        "WarmFreshness",
        "InFlightFrameSkipped",
        "FrameAfterDeadlineRejected",
        "DeadlinePassed",
        "ExpiredInQueue",
        "ExpiredDuringMatch",
        "StopOutsideDeadline",
        # Failure recovery (4 step 5 + 6 step 7)
        "StartFailReconciled",
        "FirstErrorMinus15",
        "WedgeOnStartTimeout",
        "WedgeOnStopFailure",
        "StartFailClearsQueue",
        "ConsumerDuringFailingStart",
        "NoUserStopFails",
        "WedgeCleared",
        "WedgePollErrorKeepsWedge",
        "WedgeConfirmMinus3",
        # Silence, outage, and reconnect (10, step 7)
        "SilenceToOutage",
        "ConnectionUnknown",
        "RequestDuringOutage",
        "ReconnectNewEpoch",
        "ReconnectProfileChanged",
        "ReconnectNoRestart",
        "Stall",
        "FaultedRetry",
        "NoUserStreamStopped",
        "Linger",
        # Lifecycle and ownership (13 step 5 + 2 step 6)
        "QueuedBeforeStart",
        "InitFailure",
        "ShutdownFromInit",
        "ShutdownBeforeStart",
        "StartShutdownOverlap",
        "InitFailureWithShutdown",
        "ShutdownFromInitWithWaiter",
        "ShutdownJoinedBeforeStartReads",
        "Shutdown",
        "ShutdownWakesGetImage",
        "DestroyWithPendingRequest",
        "FeedOutlivesController",
        "FeedDestroyDuringShutdown",
        "FeedMoveAssignIntoLive",
        "FeedCloseThenDestroy",
    )
]

# The 22 required stress cases (20 steps 5-6 + 2 step 7 cases).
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
        "GetImageShutdownDestroyRace",
        "SilenceThresholdScaling",
        "RecoveryLingerShutdownRace",
    )
]

# All 6 test targets of venimapping_camera (109 required cases total).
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

# Freeze both the read-only Step 5 fakes contracts AND the production public
# and private test-seam headers (controller_test_support.hpp stays unfrozen
# because it is in scope).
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
    HEADER: "all",
    TEST_ACCESS: "all",
}
DESIGN_PRIVATE = {
    "venimapping::camera::Feed::Feed",
    "venimapping::camera::AcquisitionController::Impl",
    "venimapping::camera::AcquisitionController::AcquisitionController",
}

# Multi-file helper-aware Q8 test strength over all 5 test translation units
# and shared controller_test_support.{hpp,cpp}, plus all 41 frozen constants.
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
        "kSlowRateHz",
    ],
    LEASES_TEST: [
        "kFrameAfterDeadlineInject",
        "kExpiredMatchLastPoll",
        "kExpiredMatchQuietTime",
        "kStopOutsideBlock",
    ],
    RECOVERY_TEST: [
        "kHeldResults",
        "kOutageReport",
        "kWedgeNextPoll",
        "kTwoPollPeriods",
        "kLiveWedgeTime",
        "kStallQuietTime",
        "kLingerDuration",
        "kLingerImageDelay",
    ],
    LIFECYCLE_TEST: [
        "kLifecycleRuns",
        "kDestroyRuns",
        "kNoStopWindow",
    ],
    STRESS_TEST: [
        "kBlockedCall",
        "kTakeCloseRuns",
        "kCreatedShutdownRuns",
        "kDestroyDuringPostRuns",
        "kCloseOpenRuns",
        "kSlowRead",
        "kChaosSeed",
        "kChaosRounds",
        "kChaosChurn",
        "kChaosRoundLimit",
        "kQuietOpenAttempts",
        "kQuietCallLimit",
        "kChaosLinger",
        "kImageRaceRuns",
        "kImageRaceDeadline",
        "kSilenceLateMargin",
        "kClampedQuietTime",
        "kRaceLinger",
        "kLingerRaceRuns",
        "kRaceFramePeriod",
        "kRaceStep",
    ],
}

METRIC_GROUPS = {"tests": TEST_FILES}
COMPLEXITY_GROUPS = {"tests": TEST_FILES}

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


# Q6 must precede Q16 so Q16 reads the repeat XMLs.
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
    ("Q16", checks.check_runtime, True),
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
            "it. Step 6-7 quality (Pass B) needs no driver. Find out who started it and "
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
        "Q16:",
        (
            "test_acquisition_controller reached or exceeded 30.0 s in a plain run. "
            "Read the gtest XMLs in gtest/ and repeat/test_acquisition_controller/."
        ),
    ),
]

CONFIG = QualityStep(
    name="Step 6-7 quality (Pass B: tests)",
    scope="step6-7-quality-b",
    trailer="Step6-7-Quality-B",
    stage_env="STEP6_7_QUALITY_B_STAGE",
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
    baseline_checks=("Q5", "Q6", "Q14", "Q16"),
    interface_id="Q7",
    interface=INTERFACE,
    design_private=DESIGN_PRIVATE,
    interface_cmake=False,
    probe_source=f"{PKG}/probes/camera_gateway_probe.cpp",
    probe=f"install/{PACKAGE}/lib/{PACKAGE}/camera_gateway_probe",
    sanitize_checks=SANITIZE_CHECKS,
    sanitize_targets=SANITIZE_TARGETS,
    sanitize_cases=SANITIZE_CASES,
    failure_hints=FAILURE_HINTS,
    # CMakeLists.txt is read-only in Pass B, so "cmake" is excluded.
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
    runtime_target=CONTROLLER_TARGET,
    runtime_limit_s=RUNTIME_LIMIT_S,
)

STEP = stages.make_step(CONFIG)
