# ------------------------------------------------------------------------------
#  Filename: checks.py
#
#  Purpose:  Holds the exit checks, agent output/scope validators, and
#            deterministic hardware probe validators for design step 8
#            (hardware validation through the controller). Single-source LIMITS
#            populate both prompt templates and validators.
#
#  Usage:    import checks
#
#  Copyright (C) 2026 Logan Kaising.  All rights reserved.
# ------------------------------------------------------------------------------

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import shlex
import shutil
import subprocess
import time
import xml.etree.ElementTree as ElementTree
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from pathlib import Path

from camera import rig
from core import build, review
from core.build import Shell

# --- Single source of truth for numeric limits and profile values -------------

LIMITS: dict[str, object] = {
    "profile_pixel_format": "Mono8",
    "profile_width": 1296,
    "profile_height": 1032,
    "profile_trigger_selector": "FrameStart",
    "profile_trigger_mode": "Off",
    "profile_exposure_us": 4999.455,
    "profile_frame_rate_enable": True,
    "profile_frame_rate_hz": 30.0,
    "float_tolerance": 0.001,
    "part_a_exposure_us": 10000.0,
    "part_a_frame_rate_hz": 20.0,
    "match_time_limit_ms": 5000.0,
    "bringup_first_frame_limit_ms": 2000.0,
    "bringup_stamp_skew_limit_s": 1.0,
    "feed_duration_s": 30.0,
    "feed_rate_min_hz": 29.0,
    "feed_rate_max_hz": 31.0,
    "load_rate_hz": 69.71556,
    "load_duration_s": 30.0,
    "load_rate_min_hz": 69.0,
    "load_rate_max_hz": 70.5,
    "load_recovery_duration_s": 10.0,
    "load_recovery_rate_min_hz": 29.0,
    "load_recovery_rate_max_hz": 31.0,
    "eviction_ratio_limit": 0.01,
    "get_image_cold_calls": 10,
    "get_image_cold_spacing_s": 2.0,
    "get_image_cold_min_spacing_s": 1.9,
    "get_image_cold_limit_ms": 2000.0,
    "get_image_warm_calls": 10,
    "get_image_warm_limit_ms": 67.0,
    "rtt_stopped_calls": 50,
    "rtt_streaming_calls": 50,
    "rtt_streaming_rate_hz": 69.7,
    "rtt_streaming_min_window_s": 1.0,
    "step_9a_trigger_ms": 5.0,
    "controller_runtime_limit_s": 30.0,
    "bringup_test_cases": 7,
    "test_repeat_runs": 5,
    "implement_notes_min_chars": 200,
    "disposition_min_chars": 12,
    "rejection_min_chars": 25,
    "repair_notes_min_chars": 80,
}


def prompt_limits() -> dict[str, str]:
    """Returns stringified LIMITS entries for prompt template substitution."""
    return {f"limit_{key}": str(value) for key, value in LIMITS.items()}


# --- Package, scope, and suite configuration ----------------------------------

PACKAGE = "venimapping_camera"
BRINGUP_PACKAGE = "venimapping_bringup"
PKG = f"src/{PACKAGE}"
BRINGUP_PKG = f"src/{BRINGUP_PACKAGE}"
CMAKE = f"{PKG}/CMakeLists.txt"
PROBE_CPP = f"{PKG}/probes/camera_feed_probe.cpp"
PROBE_EXEC = "camera_feed_probe"
XML_REL = f"{BRINGUP_PKG}/config/camera_settings.xml"
PROFILE_YAML_REL = f"{BRINGUP_PKG}/config/acquisition_profile.yaml"

LIBRARY = "venimapping_camera_acquisition"
TARGET = "test_acquisition_controller"
STRESS_TARGET = "test_acquisition_controller_stress"
CONTROLLER_TARGETS = [TARGET, STRESS_TARGET]
CONSUMER = f"{PKG}/test/installed_consumer"

# Only two product files are writable by Step 8 agent stages.
FILES = [PROBE_CPP, CMAKE]
NEW_FILES = [PROBE_CPP]
CHANGED_FILES = [CMAKE]
ALL_PROBE_MODES = ("bringup", "feed", "load", "get_image", "rtt", "stamps", "wedge")

# Extra features controlled by camera_settings.xml that the runner reads back
# but never writes.
READ_FEATURES = {
    "AcquisitionFrameRateMode": "enum",
    "ExposureMode": "enum",
    "ExposureAuto": "enum",
    "OffsetX": "int",
    "OffsetY": "int",
}

PROFILE = {
    "PixelFormat": str(LIMITS["profile_pixel_format"]),
    "Width": int(LIMITS["profile_width"]),
    "Height": int(LIMITS["profile_height"]),
    "TriggerSelector": str(LIMITS["profile_trigger_selector"]),
    "TriggerMode": str(LIMITS["profile_trigger_mode"]),
    "ExposureTime": float(LIMITS["profile_exposure_us"]),
    "AcquisitionFrameRateEnable": bool(LIMITS["profile_frame_rate_enable"]),
    "AcquisitionFrameRate": float(LIMITS["profile_frame_rate_hz"]),
}

PART_A_WRITES: list[tuple[str, float]] = [
    ("ExposureTime", float(LIMITS["part_a_exposure_us"])),
    ("AcquisitionFrameRate", float(LIMITS["part_a_frame_rate_hz"])),
]

BRINGUP_CASES = [
    "test_camera_yaml_has_driver_parameters",
    "test_profile_allowed_formats_are_mono8_or_mono12",
    "test_launch_arguments_have_defaults",
    "test_mirror_covers_exact_entry_then_matching_wildcard",
    "test_mirror_keeps_nested_node_keys_and_only_set_names",
    "test_mirror_of_shipped_camera_yaml",
    "test_settings_file_path_with_hash_stays_whole",
]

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
        "LeaseCount",
        "WarmFreshness",
        "InFlightFrameSkipped",
        "FrameAfterDeadlineRejected",
        "DeadlinePassed",
        "ExpiredInQueue",
        "ExpiredDuringMatch",
        "StopOutsideDeadline",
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

EARLIER_CASES = {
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
}

CASES = {
    **EARLIER_CASES,
    TARGET: CONTROLLER_CASES,
    STRESS_TARGET: STRESS_CASES,
}
TARGETS = list(CASES)
SANITIZE_CASES = CONTROLLER_CASES + STRESS_CASES
SUITES = [
    "AcquisitionError",
    "ImageFrame",
    "Fanout",
    "Adapter",
    "Controller",
    "ControllerStress",
]

CONTROLLER_RUNTIME_LIMIT_S = float(LIMITS["controller_runtime_limit_s"])

SANITIZER_ENV = {
    "thread": {
        "TSAN_OPTIONS": "detect_deadlocks=1:second_deadlock_stack=1:halt_on_error=1",
    },
    "address": {
        "ASAN_OPTIONS": "detect_leaks=1:strict_string_checks=1",
    },
}

SUPPRESSIONS = [
    (re.compile(r"NOLINT"), "NOLINT"),
    (
        re.compile(r"#\s*pragma\s+(?:GCC|clang)\s+diagnostic\s+ignored"),
        "a pragma that turns off a warning",
    ),
    (
        re.compile(r'_Pragma\s*\(\s*"(?:GCC|clang)\s+diagnostic\s+ignored'),
        "a pragma that turns off a warning",
    ),
    (re.compile(r"#\s*pragma\s+warning"), "a pragma that turns off a warning"),
    (re.compile(r"DISABLED_"), "a disabled test"),
    (re.compile(r"GTEST_SKIP"), "a skipped test"),
]

DISCOVERY_RANGE = "LOCALHOST"
REQUIRED_RMW = "rmw_cyclonedds_cpp"

LINK_DUMP = """cmake_language(DEFER CALL _harness_link_dump)
function(_harness_link_dump)
  if(TARGET venimapping_camera_acquisition)
    get_target_property(_libs venimapping_camera_acquisition LINK_LIBRARIES)
    file(WRITE "${HARNESS_LINK_DUMP}" "${_libs}")
  else()
    file(WRITE "${HARNESS_LINK_DUMP}" "NO-TARGET")
  endif()
endfunction()
"""
INCLUDE_FLAGS = ("-isystem", "-iquote", "-idirafter", "-I")

ALLOWED_PROBE_LINK_TOKENS = {
    "PRIVATE",
    "venimapping_camera_acquisition",
    "venimapping_camera_vimbax_gateway",
    "venimapping_camera_vimbax_frame_source",
    "venimapping_camera_frame_api",
    "venimapping_camera_gateway_api",
    "rclcpp::rclcpp",
    "${vimbax_camera_msgs_TARGETS}",
    "${sensor_msgs_TARGETS}",
}

ALLOWED_PROBE_INCLUDE_TOKENS = {
    "PRIVATE",
    "src",
    '"src"',
    "${CMAKE_CURRENT_SOURCE_DIR}/src",
    '"${CMAKE_CURRENT_SOURCE_DIR}/src"',
}

VALID_DISPOSITIONS = {"fixed", "rejected", "duplicate", "deferred", "not_fixed", "partial"}
UNRESOLVED_DISPOSITIONS = {"deferred", "not_fixed", "partial"}
BRACKET_COMMENT_RE = re.compile(r"#\[=*\[|\]=*\]")


@dataclass
class Context:
    """What a build or sanitizer exit check reads."""

    worktree: Path
    base: str
    shell: Shell
    log_dir: Path
    colcon: list[str]
    timeout_s: float
    run_dir: Path
    baseline: list[dict]
    settings: dict
    ros_env: Callable[[], dict[str, str]]
    install: Path
    guard: Callable[[], str] | None = None
    prefix: list[str] = field(default_factory=list)
    facts: dict = field(default_factory=dict)


# --- General helpers ----------------------------------------------------------


def missing_tools(env: dict[str, str], names: list[str]) -> list[str]:
    return [n for n in names if not shutil.which(n, path=env.get("PATH"))]


def sysctl_binary(env: dict[str, str] | None = None) -> str | None:
    found = shutil.which("sysctl", path=(env or {}).get("PATH"))
    if found:
        return found
    for candidate in ("/usr/sbin/sysctl", "/sbin/sysctl"):
        if Path(candidate).is_file():
            return candidate
    return None


def git(ctx: Context, *args: str) -> tuple[int, str]:
    result = subprocess.run(
        ["git", *args],
        cwd=ctx.worktree,
        capture_output=True,
        text=True,
        stdin=subprocess.DEVNULL,
        check=False,
    )
    return result.returncode, result.stdout + result.stderr


def is_number(value: object) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(float(value))
    )


def is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def exact_median(samples: list[float]) -> float:
    """Computes exact unrounded median of a non-empty list of numbers."""
    if not samples:
        raise ValueError("empty sample list")
    ordered = sorted(float(x) for x in samples)
    mid = len(ordered) // 2
    if len(ordered) % 2 == 1:
        return ordered[mid]
    return (ordered[mid - 1] + ordered[mid]) / 2.0


def twice_median_ns(samples_ns: list[int]) -> int:
    """Returns exact 2 * median in integer nanoseconds (zero float error)."""
    if not samples_ns:
        raise ValueError("empty sample list")
    ordered = sorted(int(x) for x in samples_ns)
    mid = len(ordered) // 2
    if len(ordered) % 2 == 1:
        return 2 * ordered[mid]
    return ordered[mid - 1] + ordered[mid]


def nearest_rank_p95(samples: list[float]) -> float:
    """Computes exact unrounded nearest-rank 95th percentile."""
    if not samples:
        raise ValueError("empty sample list")
    ordered = sorted(float(x) for x in samples)
    index = math.ceil(0.95 * len(ordered)) - 1
    index = max(0, min(len(ordered) - 1, index))
    return ordered[index]


def nearest_rank_p95_ns(samples_ns: list[int]) -> int:
    if not samples_ns:
        raise ValueError("empty sample list")
    ordered = sorted(int(x) for x in samples_ns)
    index = math.ceil(0.95 * len(ordered)) - 1
    index = max(0, min(len(ordered) - 1, index))
    return ordered[index]


def sample_stats(samples: list[float]) -> dict[str, float]:
    ordered = sorted(float(x) for x in samples)
    return {
        "count": len(ordered),
        "min_ms": ordered[0],
        "median_ms": exact_median(ordered),
        "p95_ms": nearest_rank_p95(ordered),
        "max_ms": ordered[-1],
    }


def sample_stats_from_ns(samples_ns: list[int]) -> dict[str, object]:
    ordered = sorted(int(x) for x in samples_ns)
    tmed = twice_median_ns(ordered)
    p95_ns = nearest_rank_p95_ns(ordered)
    return {
        "count": len(ordered),
        "min_ns": ordered[0],
        "twice_median_ns": tmed,
        "p95_ns": p95_ns,
        "max_ns": ordered[-1],
        "min_ms": ordered[0] / 1e6,
        "median_ms": tmed / 2e6,
        "p95_ms": p95_ns / 1e6,
        "max_ms": ordered[-1] / 1e6,
    }


def keep_results(
    ctx: Context, build_base: Path, targets: list[str], folder: str = "gtest"
) -> None:
    keep = ctx.log_dir / folder
    keep.mkdir(parents=True, exist_ok=True)
    base = build_base / PACKAGE
    for target in targets:
        for source in (
            base / "test_results" / PACKAGE / f"{target}.gtest.xml",
            base / "ament_cmake_gtest" / f"{target}.txt",
        ):
            if source.is_file():
                shutil.copyfile(source, keep / source.name)


def gtest_time(xml_path: Path) -> tuple[float | None, str]:
    if not xml_path.is_file():
        return None, f"no gtest XML at {xml_path.name}"
    try:
        root = ElementTree.parse(xml_path).getroot()
    except ElementTree.ParseError as error:
        return None, f"cannot parse {xml_path.name}: {error}"
    raw = root.get("time")
    if raw is None:
        return None, f"no root time attribute in {xml_path.name}"
    try:
        seconds = float(raw)
    except ValueError:
        return None, f"non-numeric root time {raw!r} in {xml_path.name}"
    if not math.isfinite(seconds) or seconds < 0:
        return None, f"invalid root time {raw!r} in {xml_path.name}"
    return seconds, ""


def verify_target_cases(
    xml_path: Path, expected: list[str], exact: bool
) -> tuple[bool, str, dict[str, str]]:
    """Uses core.build.gtest_results to normalize ament package prefixes."""
    if not xml_path.is_file():
        return False, f"no gtest XML at {xml_path.name}", {}
    cases = build.gtest_results(xml_path, PACKAGE)
    if not cases:
        return False, f"empty or unparseable gtest XML at {xml_path.name}", {}
    missing = [name for name in expected if name not in cases]
    extra = [name for name in sorted(cases) if name not in set(expected)] if exact else []
    bad = [f"{name} ({state})" for name, state in sorted(cases.items()) if state != "passed"]
    problems = []
    if missing:
        problems.append(f"missing {len(missing)}: {', '.join(missing[:8])}")
    if extra:
        problems.append(f"extra {len(extra)}: {', '.join(extra[:8])}")
    if bad:
        problems.append(f"not passed: {', '.join(bad[:8])}")
    if problems:
        return False, "; ".join(problems), cases
    return True, f"all {len(cases)} cases passed", cases


def run_checks(
    ctx: Context,
    checks: list[tuple[str, Callable[[Context], tuple], bool]],
    found: list[dict],
    only: set[str] | None = None,
) -> None:
    for check_id, function, repairable in checks:
        if only is not None and check_id not in only:
            continue
        passed, detail, *override = function(ctx)
        rep = override[0] if override else repairable
        ctx.shell.note(f"# check {check_id}: {'PASS' if passed else 'FAIL'} {detail}")
        found.append(
            {
                "id": check_id,
                "passed": passed,
                "repairable": rep,
                "detail": detail,
            }
        )


# --- Retained and adapted Step 7 build / test / source / sanitizer checks -----


def check_test_env(ctx: Context) -> tuple[bool, str, bool]:
    env = ctx.shell.env
    domain = env.get("ROS_DOMAIN_ID", "").strip()
    discovery = env.get("ROS_AUTOMATIC_DISCOVERY_RANGE", "").strip()
    problems = []
    if not domain:
        problems.append("ROS_DOMAIN_ID is unset")
    elif domain == "0":
        problems.append("ROS_DOMAIN_ID is 0")
    if discovery != DISCOVERY_RANGE:
        problems.append(
            f"ROS_AUTOMATIC_DISCOVERY_RANGE is {discovery or 'unset'}, "
            f"expected {DISCOVERY_RANGE}"
        )
    if problems:
        return False, "; ".join(problems), False
    return True, f"ROS_DOMAIN_ID={domain}, ROS_AUTOMATIC_DISCOVERY_RANGE={discovery}", False


def check_bringup_tests(ctx: Context) -> tuple[bool, str, bool]:
    """Runs venimapping_bringup config tests and fails closed on missing/corrupt XML."""
    shutil.rmtree(
        ctx.worktree / "build" / BRINGUP_PACKAGE / "test_results", ignore_errors=True
    )
    code, _, _ = ctx.shell.run(
        [
            *ctx.colcon,
            "test",
            "--packages-select",
            BRINGUP_PACKAGE,
            "--return-code-on-test-failure",
        ],
        ctx.timeout_s,
        cwd=ctx.worktree,
    )
    results_dir = ctx.worktree / "build" / BRINGUP_PACKAGE / "test_results" / BRINGUP_PACKAGE
    xml_files = sorted(results_dir.glob("*.xml")) if results_dir.is_dir() else []
    if not xml_files:
        return False, f"no test result XML files produced for {BRINGUP_PACKAGE}", False
    passed_names: set[str] = set()
    failed_names: list[str] = []
    parse_errors: list[str] = []
    for xml_path in xml_files:
        try:
            root = ElementTree.parse(xml_path).getroot()
        except ElementTree.ParseError as error:
            parse_errors.append(f"{xml_path.name}: {error}")
            continue
        for case in root.iter("testcase"):
            name = case.get("name") or ""
            if case.find("failure") is not None or case.find("error") is not None:
                failed_names.append(name)
            elif case.find("skipped") is None and case.get("status") != "notrun":
                passed_names.add(name)
    missing = [name for name in BRINGUP_CASES if name not in passed_names]
    ctx.facts["bringup_tests"] = {
        "exit": code,
        "passed": sorted(passed_names),
        "failed": failed_names,
        "missing": missing,
        "parse_errors": parse_errors,
    }
    if code != 0 or parse_errors or failed_names or missing:
        return (
            False,
            f"venimapping_bringup tests failed (exit={code}, parse_errors={parse_errors}, "
            f"failed={failed_names}, missing={missing})",
            False,
        )
    return True, f"all {len(BRINGUP_CASES)} bringup config tests passed", False


def check_controller_cases(ctx: Context) -> tuple[bool, str]:
    keep_results(ctx, ctx.worktree / "build", TARGETS)
    xml_path = (
        ctx.worktree
        / "build"
        / PACKAGE
        / "test_results"
        / PACKAGE
        / f"{TARGET}.gtest.xml"
    )
    ok, detail, cases = verify_target_cases(xml_path, CONTROLLER_CASES, exact=True)
    ctx.facts.setdefault("cases", {})[TARGET] = cases
    return ok, detail


def check_stress_cases(ctx: Context) -> tuple[bool, str]:
    xml_path = (
        ctx.worktree
        / "build"
        / PACKAGE
        / "test_results"
        / PACKAGE
        / f"{STRESS_TARGET}.gtest.xml"
    )
    ok, detail, cases = verify_target_cases(xml_path, STRESS_CASES, exact=False)
    ctx.facts.setdefault("cases", {})[STRESS_TARGET] = cases
    return ok, detail


def check_earlier_cases(ctx: Context) -> tuple[bool, str]:
    problems = []
    total = 0
    for target, expected in EARLIER_CASES.items():
        xml_path = (
            ctx.worktree
            / "build"
            / PACKAGE
            / "test_results"
            / PACKAGE
            / f"{target}.gtest.xml"
        )
        ok, detail, cases = verify_target_cases(xml_path, expected, exact=False)
        ctx.facts.setdefault("cases", {})[target] = cases
        total += len(cases)
        if not ok:
            problems.append(f"{target}: {detail}")
    if problems:
        return False, "; ".join(problems)
    return True, f"all {total} cases across {len(EARLIER_CASES)} earlier targets passed"


def check_repeat(ctx: Context) -> tuple[bool, str]:
    runs = int(ctx.settings.get("test_repeat_runs", LIMITS["test_repeat_runs"]))
    keep = ctx.log_dir / "repeat"
    keep.mkdir(parents=True, exist_ok=True)
    records = []
    problems = []
    for target in CONTROLLER_TARGETS:
        binary = ctx.worktree / "build" / PACKAGE / target
        if not binary.is_file():
            return False, f"test binary missing: {binary}"
        expected = CONTROLLER_CASES if target == TARGET else STRESS_CASES
        exact = target == TARGET
        for run_no in range(1, runs + 1):
            xml_path = keep / f"{target}-r{run_no}.gtest.xml"
            xml_path.unlink(missing_ok=True)
            code, _, elapsed = ctx.shell.run(
                [str(binary), f"--gtest_output=xml:{xml_path}"],
                ctx.timeout_s,
                cwd=ctx.worktree,
            )
            ok, detail, _ = verify_target_cases(xml_path, expected, exact=exact)
            xml_seconds, time_err = gtest_time(xml_path)
            records.append(
                {
                    "target": target,
                    "run": run_no,
                    "exit": code,
                    "ok": code == 0 and ok and not time_err,
                    "seconds": round(elapsed, 2),
                    "xml_seconds": xml_seconds,
                    "time_error": time_err,
                }
            )
            if code != 0 or not ok or time_err:
                problems.append(
                    f"{target} run {run_no}: exit {code}, {detail or time_err}"
                )
    ctx.facts["repeat"] = records
    if problems:
        return False, "; ".join(problems[:6])
    return True, f"{runs} repeat runs passed for each controller target"


def check_controller_runtime(ctx: Context) -> tuple[bool, str]:
    """Requires all 1 + repeat_runs finite plain runtimes and enforces < 30.0 s."""
    runs = int(ctx.settings.get("test_repeat_runs", LIMITS["test_repeat_runs"]))
    main_xml = (
        ctx.worktree
        / "build"
        / PACKAGE
        / "test_results"
        / PACKAGE
        / f"{TARGET}.gtest.xml"
    )
    main_seconds, err = gtest_time(main_xml)
    if err or main_seconds is None:
        return False, f"main run runtime unavailable: {err}"
    times: list[tuple[str, float]] = [("main", main_seconds)]
    repeat_recs = [
        rec for rec in (ctx.facts.get("repeat") or []) if rec.get("target") == TARGET
    ]
    if len(repeat_recs) != runs:
        return (
            False,
            f"expected {runs} repeat runtimes for {TARGET}, got {len(repeat_recs)}",
        )
    for rec in repeat_recs:
        sec = rec.get("xml_seconds")
        if sec is None or not is_number(sec):
            return (
                False,
                f"repeat-{rec.get('run')} runtime missing or invalid ({rec.get('time_error')})",
            )
        times.append((f"repeat-{rec['run']}", float(sec)))
    over = [
        f"{label}={sec:.3f}s"
        for label, sec in times
        if sec >= CONTROLLER_RUNTIME_LIMIT_S
    ]
    ctx.facts["controller_runtime"] = {
        "limit_s": CONTROLLER_RUNTIME_LIMIT_S,
        "runs": [{"run": label, "seconds": sec} for label, sec in times],
        "max_s": max(sec for _, sec in times),
    }
    if over:
        return (
            False,
            f"{TARGET} reached or exceeded {CONTROLLER_RUNTIME_LIMIT_S:.1f} s: "
            + ", ".join(over),
        )
    return (
        True,
        f"{TARGET} max runtime {max(sec for _, sec in times):.3f} s across "
        f"{len(times)} plain runs (< {CONTROLLER_RUNTIME_LIMIT_S:.1f} s)",
    )


def check_no_ros(ctx: Context) -> tuple[bool, str]:
    """Confirms venimapping_camera_acquisition links and compiles with zero ROS deps."""
    scratch = ctx.run_dir / "no-ros-check"
    shutil.rmtree(scratch, ignore_errors=True)
    scratch.mkdir(parents=True, exist_ok=True)
    inject = scratch / "inject.cmake"
    dump = scratch / "links.txt"
    inject.write_text(LINK_DUMP)
    code, _, _ = ctx.shell.run(
        [
            "cmake",
            "-S",
            str(ctx.worktree / PKG),
            "-B",
            str(scratch / "build"),
            "-DCMAKE_EXPORT_COMPILE_COMMANDS=ON",
            f"-DCMAKE_PROJECT_{PACKAGE}_INCLUDE={inject}",
            f"-DHARNESS_LINK_DUMP={dump}",
            "-DBUILD_TESTING=OFF",
        ],
        ctx.timeout_s,
    )
    if code != 0 or not dump.is_file():
        return False, f"cmake configure for no-ROS check failed (exit {code})"
    links = [item.strip() for item in dump.read_text().split(";") if item.strip()]
    bad_links = [
        lib
        for lib in links
        if any(
            tok in lib
            for tok in ("rclcpp", "rcutils", "rosidl", "rmw", "vimbax", "sensor_msgs")
        )
    ]
    commands_file = scratch / "build" / "compile_commands.json"
    if not commands_file.is_file():
        return False, "no-ROS check failed: compile_commands.json missing"
    try:
        entries = json.loads(commands_file.read_text())
    except json.JSONDecodeError as error:
        return False, f"no-ROS check failed: invalid compile_commands.json: {error}"
    bad_includes: list[str] = []
    inspected_tus = 0
    for entry in entries:
        src = str(entry.get("file") or "")
        if "/src/acquisition_" not in src and not src.endswith("acquisition_controller.cpp"):
            continue
        inspected_tus += 1
        args = entry.get("arguments") or shlex.split(entry.get("command") or "")
        for idx, tok in enumerate(args):
            inc = ""
            if tok in INCLUDE_FLAGS and idx + 1 < len(args):
                inc = args[idx + 1]
            elif tok.startswith("-I") and len(tok) > 2:
                inc = tok[2:]
            if inc and any(
                ros in inc
                for ros in ("/opt/ros/", "rclcpp", "vimbax_camera_msgs", "sensor_msgs")
            ):
                bad_includes.append(f"{Path(src).name}: {inc}")
    ctx.facts["no_ros"] = {
        "links": links,
        "inspected_tus": inspected_tus,
        "bad_links": bad_links,
        "bad_includes": bad_includes,
    }
    if inspected_tus == 0:
        return False, f"no-ROS check inspected 0 translation units for {LIBRARY}"
    if bad_links or bad_includes:
        return (
            False,
            f"{LIBRARY} pulled ROS dependencies (links={bad_links}, includes={bad_includes[:4]})",
        )
    return True, f"{LIBRARY} stays ROS-free ({inspected_tus} TUs inspected, links={links})"


def check_consumer(ctx: Context) -> tuple[bool, str]:
    scratch = ctx.run_dir / "consumer-check"
    shutil.rmtree(scratch, ignore_errors=True)
    scratch.mkdir(parents=True, exist_ok=True)
    env = ctx.ros_env()
    shell = Shell(env, ctx.log_dir, ctx.log_dir / "consumer.log")
    setup = ctx.install / "setup.bash"
    if setup.is_file():
        result = build.installed_consumer(
            shell,
            ctx.worktree / CONSUMER,
            scratch / "build",
            setup,
            ctx.timeout_s,
        )
        ctx.facts["consumer"] = result
        if result["configure_exit"] != 0:
            return (
                False,
                f"installed_consumer configure failed (exit {result['configure_exit']}): "
                + " | ".join(result["errors"][:3])[:300],
            )
        if result["build_exit"] != 0 or result["undefined"]:
            return (
                False,
                f"installed_consumer build failed (exit {result['build_exit']}): "
                + " | ".join(result["undefined"] or result["errors"])[:300],
            )
        exe = scratch / "build" / "installed_consumer"
        if not exe.is_file() or not os.access(exe, os.X_OK):
            return False, f"installed_consumer executable missing after build: {exe}"
        script = 'source "$1" && shift && exec "$@"'
        code, _, _ = shell.run(
            ["bash", "-c", script, "_", str(setup), str(exe)],
            ctx.timeout_s,
            cwd=scratch / "build",
        )
        result["run_exit"] = code
        if code != 0:
            return False, f"installed_consumer executable failed (exit {code})"
        return True, "installed_consumer configured, built, and ran with zero undefined symbols"
    code, _, _ = shell.run(
        ["cmake", "-S", str(ctx.worktree / CONSUMER), "-B", str(scratch / "build")],
        ctx.timeout_s,
    )
    if code != 0:
        return False, f"installed_consumer configure failed (exit {code})"
    code, output, _ = shell.run(
        ["cmake", "--build", str(scratch / "build")], ctx.timeout_s
    )
    if code != 0 or build.UNDEFINED_RE.search(output):
        return False, f"installed_consumer build failed (exit {code})"
    exe = scratch / "build" / "installed_consumer"
    if not exe.is_file() or not os.access(exe, os.X_OK):
        return False, f"installed_consumer executable missing after build: {exe}"
    code, _, _ = shell.run([str(exe)], ctx.timeout_s, cwd=scratch / "build")
    if code != 0:
        return False, f"installed_consumer executable failed (exit {code})"
    return True, "installed_consumer configured, built, and ran with zero undefined symbols"


def _join_cmake_statements(lines: list[str]) -> tuple[list[str] | None, str]:
    stmts: list[str] = []
    buf: list[str] = []
    depth = 0
    for raw in lines:
        if BRACKET_COMMENT_RE.search(raw):
            return None, f"bracket comment syntax is disallowed in added CMake lines: {raw.strip()}"
        code = raw.split("#", 1)[0].strip()
        if not code:
            continue
        buf.append(code)
        depth += code.count("(") - code.count(")")
        if depth < 0:
            return None, f"unbalanced parentheses in added CMake line: {code}"
        if depth == 0:
            stmts.append(" ".join(buf))
            buf = []
    if buf or depth != 0:
        return None, f"unterminated CMake statement in added lines: {' '.join(buf)[:100]}"
    return stmts, ""


def validate_cmake_diff(base_text: str, current_text: str) -> tuple[bool, str]:
    """Strict Step 8 CMake rule with literal base preservation and bracket-comment block."""
    if BRACKET_COMMENT_RE.search(current_text) and not BRACKET_COMMENT_RE.search(base_text):
        return False, "CMake bracket comment syntax (#[[ / ]]) is forbidden"

    gateway_install_re = re.compile(
        r"^install\(\s*TARGETS\s+camera_gateway_probe\s+DESTINATION\s+lib/\$\{PROJECT_NAME\}\s*\)$"
    )
    combined_install_re = re.compile(
        r"^install\(\s*TARGETS\s+(?:camera_gateway_probe\s+camera_feed_probe|camera_feed_probe\s+camera_gateway_probe)\s+DESTINATION\s+lib/\$\{PROJECT_NAME\}\s*\)$"
    )

    base_lines = [line.rstrip() for line in base_text.splitlines() if line.strip()]
    cur_lines = [line.rstrip() for line in current_text.splitlines() if line.strip()]

    # Every non-blank base line must survive verbatim in exact relative order
    # (with only the single optional expansion of install(TARGETS camera_gateway_probe ...)).
    matched_cur: set[int] = set()
    cursor = 0
    installed_probe = False
    for bline in base_lines:
        found_idx = None
        for idx in range(cursor, len(cur_lines)):
            if cur_lines[idx] == bline:
                found_idx = idx
                break
            if gateway_install_re.match(bline.strip()) and combined_install_re.match(
                cur_lines[idx].strip()
            ):
                found_idx = idx
                installed_probe = True
                break
        if found_idx is None:
            return (
                False,
                f"existing CMake line modified, commented, or removed: {bline.strip()[:120]}",
            )
        matched_cur.add(found_idx)
        cursor = found_idx + 1

    added_lines = [cur_lines[i] for i in range(len(cur_lines)) if i not in matched_cur]
    added_stmts, err = _join_cmake_statements(added_lines)
    if added_stmts is None:
        return False, err

    def _unquote(tok: str) -> str:
        return tok[1:-1] if len(tok) >= 2 and tok[0] == '"' and tok[-1] == '"' else tok

    has_exec = False
    for stmt in added_stmts:
        m = re.match(r"^([A-Za-z_][A-Za-z0-9_]*)\s*\((.*)\)$", stmt)
        if not m:
            return False, f"unexpected CMake addition: {stmt[:120]}"
        cmd = m.group(1).lower()
        tokens = m.group(2).split()
        norm_tokens = [_unquote(t) for t in tokens]
        if cmd == "add_executable":
            if norm_tokens != [PROBE_EXEC, "probes/camera_feed_probe.cpp"]:
                return False, f"unexpected add_executable addition: {stmt[:120]}"
            has_exec = True
        elif cmd == "target_compile_features":
            if (
                len(norm_tokens) < 3
                or norm_tokens[0] != PROBE_EXEC
                or norm_tokens[1] not in ("PRIVATE", "PUBLIC")
                or any(t != "cxx_std_23" for t in norm_tokens[2:])
            ):
                return False, f"unexpected target_compile_features addition: {stmt[:120]}"
        elif cmd == "target_include_directories":
            if len(norm_tokens) < 3 or norm_tokens[0] != PROBE_EXEC or norm_tokens[1] != "PRIVATE":
                return False, f"unexpected target_include_directories addition: {stmt[:120]}"
            bad = [t for t in tokens[1:] if t not in ALLOWED_PROBE_INCLUDE_TOKENS and _unquote(t) not in ALLOWED_PROBE_INCLUDE_TOKENS]
            if bad:
                return False, f"disallowed probe include directories: {bad}"
        elif cmd == "target_link_libraries":
            if len(norm_tokens) < 3 or norm_tokens[0] != PROBE_EXEC or norm_tokens[1] != "PRIVATE":
                return False, f"unexpected target_link_libraries addition: {stmt[:120]}"
            bad = [t for t in norm_tokens[1:] if t not in ALLOWED_PROBE_LINK_TOKENS]
            if bad:
                return False, f"disallowed probe link libraries: {bad}"
        elif cmd == "install":
            if norm_tokens != ["TARGETS", PROBE_EXEC, "DESTINATION", "lib/${PROJECT_NAME}"]:
                return False, f"unexpected install addition: {stmt[:120]}"
            installed_probe = True
        else:
            return False, f"disallowed CMake command added: {stmt[:120]}"

    if not has_exec:
        return False, f"CMakeLists.txt does not add executable {PROBE_EXEC}"
    if not installed_probe:
        return (
            False,
            f"CMakeLists.txt does not install {PROBE_EXEC} to lib/${{PROJECT_NAME}}",
        )
    return True, f"CMakeLists.txt preserves base verbatim and adds only {PROBE_EXEC} target and install"


def check_cmake_step8(ctx: Context) -> tuple[bool, str]:
    code, base_text = git(ctx, "show", f"{ctx.base}:{CMAKE}")
    if code != 0:
        return False, f"cannot read base {CMAKE} at {ctx.base[:10]}"
    cur_path = ctx.worktree / CMAKE
    if not cur_path.is_file():
        return False, f"missing {CMAKE}"
    return validate_cmake_diff(base_text, cur_path.read_text(encoding="utf-8"))


def find_suppressions(root: Path, rel_paths: list[str]) -> list[str]:
    hits = []
    for rel in rel_paths:
        path = root / rel
        if not path.is_file():
            continue
        for lineno, line in enumerate(path.read_text(errors="replace").splitlines(), 1):
            for pattern, label in SUPPRESSIONS:
                if pattern.search(line):
                    hits.append(f"{rel}:{lineno} ({label})")
    return hits


def check_suppression(ctx: Context) -> tuple[bool, str]:
    hits = find_suppressions(ctx.worktree, FILES)
    if hits:
        return False, "forbidden suppression found: " + "; ".join(hits[:8])
    return True, "no compiler, tidy, or gtest suppression in step 8 files"


def check_warnings(ctx: Context) -> tuple[bool, str]:
    """Counts compiler warnings with multiplicity preserved against baseline."""
    found = build.warning_build(
        ctx.shell,
        ctx.colcon,
        ctx.worktree,
        ctx.run_dir / "warnings-check",
        PACKAGE,
        ctx.timeout_s,
    )
    ctx.facts["warnings"] = found
    if found["exit"] != 0:
        return False, f"warning build failed with exit {found['exit']}"
    base_counts = Counter((w["file"], w["text"]) for w in ctx.baseline)
    seen = Counter()
    new = []
    for w in found["warnings"]:
        key = (w["file"], w["text"])
        seen[key] += 1
        if seen[key] > base_counts[key]:
            new.append(w)
    ctx.facts["new_warnings"] = new
    if new:
        sample = "; ".join(f"{w['file']}:{w['line']} {w['text']}" for w in new[:5])
        return False, f"{len(new)} new compiler warnings: {sample}"
    return True, f"0 new compiler warnings ({len(found['warnings'])} total at or below baseline)"


def check_overlay_and_probe(ctx: Context) -> tuple[bool, str, bool]:
    """Verifies both overlays, installed assets, --help modes, and offline probe contract."""
    env = ctx.ros_env()
    shell = Shell(env, ctx.log_dir, ctx.log_dir / "overlay.log")
    for pkg in (BRINGUP_PACKAGE, PACKAGE):
        code, output, _ = shell.run(["ros2", "pkg", "prefix", pkg], 60)
        found = output.strip().splitlines()[-1] if output.strip() else ""
        expected = ctx.worktree / "install" / pkg
        if code != 0 or Path(found) != expected:
            return (
                False,
                f"ros2 pkg prefix {pkg} gave {found!r}, expected {expected}",
                False,
            )
    xml_inst = (
        ctx.worktree
        / "install"
        / BRINGUP_PACKAGE
        / "share"
        / BRINGUP_PACKAGE
        / "config"
        / "camera_settings.xml"
    )
    prof_inst = (
        ctx.worktree
        / "install"
        / BRINGUP_PACKAGE
        / "share"
        / BRINGUP_PACKAGE
        / "config"
        / "acquisition_profile.yaml"
    )
    if not xml_inst.is_file() or not prof_inst.is_file():
        return (
            False,
            f"installed bringup config missing ({xml_inst.exists()}, {prof_inst.exists()})",
            False,
        )
    probe_bin = ctx.worktree / "install" / PACKAGE / "lib" / PACKAGE / PROBE_EXEC
    if not probe_bin.is_file():
        return False, f"installed probe executable missing at {probe_bin}", True
    offline_timeout = float(
        ((ctx.settings.get("camera") or {}).get("probe_timeouts_s") or {}).get(
            "offline", 30
        )
    )
    # 1. --help must succeed cleanly offline and advertise all 7 modes.
    h_code, h_out, h_elapsed = shell.run(
        [str(probe_bin), "--help"], offline_timeout, cwd=ctx.log_dir
    )
    missing_modes = [m for m in ALL_PROBE_MODES if m not in h_out]
    if h_code != 0 or h_elapsed >= offline_timeout or missing_modes:
        return (
            False,
            f"camera_feed_probe --help failed offline contract (exit={h_code}, "
            f"missing_modes={missing_modes})",
            True,
        )
    # 2. Invalid mode must fail fast cleanly without touching hardware.
    bad_json = ctx.log_dir / "offline-invalid.json"
    code, _, elapsed = shell.run(
        [str(probe_bin), "--mode", "invalid_mode_check", "--output", str(bad_json)],
        offline_timeout,
        cwd=ctx.log_dir,
    )
    if code == 0 or code < 0 or elapsed >= offline_timeout:
        return (
            False,
            f"camera_feed_probe failed invalid-mode contract (exit {code}, {elapsed:.1f}s)",
            True,
        )
    # 3. Missing mode must also fail cleanly without hanging.
    code2, _, elapsed2 = shell.run([str(probe_bin)], offline_timeout, cwd=ctx.log_dir)
    if code2 == 0 or code2 < 0 or elapsed2 >= offline_timeout:
        return (
            False,
            f"camera_feed_probe failed no-args contract (exit {code2}, {elapsed2:.1f}s)",
            True,
        )
    # 4. ROS parameter mode fallback with an invalid value must fail fast cleanly without hardware.
    code3, _, elapsed3 = shell.run(
        [str(probe_bin), "--ros-args", "-p", "mode:=invalid_mode_check"],
        offline_timeout,
        cwd=ctx.log_dir,
    )
    if code3 == 0 or code3 < 0 or elapsed3 >= offline_timeout:
        return (
            False,
            f"camera_feed_probe failed ROS parameter invalid-mode contract (exit {code3}, {elapsed3:.1f}s)",
            True,
        )
    if ctx.guard is not None:
        problem = ctx.guard()
        if problem:
            return False, f"offline probe check left a driver running: {problem}", False
    ctx.facts["overlay_and_probe"] = {
        "probe_bin": str(probe_bin),
        "help_exit": h_code,
        "invalid_mode_exit": code,
        "no_args_exit": code2,
        "ros_param_invalid_mode_exit": code3,
    }
    return True, "both overlays, installed config, --help, and offline probe contract passed", True


def _run_sanitizer(ctx: Context, sanitizer: str, fact_key: str) -> tuple[bool, str, bool]:
    req_tools = [ctx.colcon[0]] + ([ctx.prefix[0]] if ctx.prefix else [])
    missing = missing_tools(ctx.shell.env, req_tools)
    if missing:
        return False, f"missing tool on PATH: {', '.join(missing)}", False
    base = ctx.run_dir / f"sanitize-{sanitizer}"
    shutil.rmtree(base, ignore_errors=True)
    build_base = base / "build"
    install_base = base / "install"
    env = dict(ctx.shell.env)
    env.pop("TSAN_OPTIONS", None)
    env.pop("ASAN_OPTIONS", None)
    env.update(SANITIZER_ENV.get(sanitizer, {}))
    shell = Shell(env, ctx.log_dir, ctx.log_dir / f"sanitize-{sanitizer}.log")
    flags = f"-fsanitize={sanitizer} -fno-omit-frame-pointer -g -O1"
    code, _, _ = shell.run(
        [
            *ctx.colcon,
            "build",
            "--packages-select",
            PACKAGE,
            "--build-base",
            str(build_base),
            "--install-base",
            str(install_base),
            "--cmake-args",
            f"-DCMAKE_CXX_FLAGS={flags}",
            f"-DCMAKE_EXE_LINKER_FLAGS=-fsanitize={sanitizer}",
            f"-DCMAKE_SHARED_LINKER_FLAGS=-fsanitize={sanitizer}",
            "-DBUILD_TESTING=ON",
        ],
        ctx.timeout_s,
        cwd=ctx.worktree,
    )
    if code != 0:
        return False, f"{sanitizer} build failed (exit {code})", True
    keep = ctx.log_dir / f"gtest-{sanitizer}"
    keep.mkdir(parents=True, exist_ok=True)
    fatal_markers = ("FATAL:", "cannot map shadow", "AddressSanitizer:DEADLYSIGNAL")
    report_markers = (
        "WARNING: ThreadSanitizer:",
        "ERROR: AddressSanitizer:",
        "ERROR: LeakSanitizer:",
        "SUMMARY: ThreadSanitizer:",
        "SUMMARY: AddressSanitizer:",
    )
    times: dict[str, float] = {}
    all_cases: dict[str, str] = {}
    reports: list[str] = []
    fatal: list[str] = []
    problems: list[str] = []
    for target in CONTROLLER_TARGETS:
        binary = build_base / PACKAGE / target
        xml_path = keep / f"{target}.gtest.xml"
        code, text, elapsed = shell.run(
            [*ctx.prefix, str(binary), f"--gtest_output=xml:{xml_path}"],
            ctx.timeout_s,
            cwd=ctx.worktree,
        )
        (keep / f"{target}.txt").write_text(text)
        times[target] = round(elapsed, 2)
        if any(m in text for m in fatal_markers):
            fatal.append(f"{target}: sanitizer runtime cannot start")
        if any(m in text for m in report_markers):
            reports.append(f"{target}: sanitizer report")
        expected = CONTROLLER_CASES if target == TARGET else STRESS_CASES
        ok, detail, cases = verify_target_cases(xml_path, expected, exact=(target == TARGET))
        all_cases.update(cases)
        if code != 0 or not ok:
            problems.append(f"{target}: exit {code}, {detail}")
    ctx.facts[fact_key] = {
        "cases": all_cases,
        "reports": reports,
        "fatal": fatal,
        "times": times,
    }
    if fatal:
        return False, f"{sanitizer} runtime cannot start: {'; '.join(fatal)}", False
    if reports or problems:
        return False, f"{sanitizer} failed: {'; '.join(reports + problems)}", True
    return True, f"{sanitizer} passed ({len(all_cases)} cases, times={times})", True


def check_tsan(ctx: Context) -> tuple[bool, str, bool]:
    return _run_sanitizer(ctx, "thread", "tsan")


def check_asan(ctx: Context) -> tuple[bool, str, bool]:
    return _run_sanitizer(ctx, "address", "asan")


TEST_ENV_CHECK = ("test-env", check_test_env, False)
BUILD_CHECKS = [
    ("bringup-tests", check_bringup_tests, False),
    ("controller-cases", check_controller_cases, True),
    ("stress-cases", check_stress_cases, True),
    ("earlier-cases", check_earlier_cases, True),
    ("repeat", check_repeat, True),
    ("controller-runtime", check_controller_runtime, True),
    ("no-ros", check_no_ros, True),
    ("consumer", check_consumer, True),
    ("cmake-step8", check_cmake_step8, True),
    ("suppression", check_suppression, True),
    ("warnings", check_warnings, True),
    ("overlay-and-probe", check_overlay_and_probe, True),
]
SOURCE_CHECKS = {"cmake-step8", "suppression"}
SANITIZE_CHECKS = [
    ("tsan", check_tsan, True),
    ("asan", check_asan, True),
]
EXIT_CHECKS = [
    "test-env",
    "build",
    "test",
    *[cid for cid, _, _ in BUILD_CHECKS],
    "tsan",
    "asan",
    "tidy",
    "includes",
    "rig",
]


# --- Agent scope and output validators ----------------------------------------


def check_scope_step8(run, stage: dict, attempt: dict, out_dir: Path) -> list[str]:
    """Mandatory scope validator executed unconditionally before output retry or import."""
    problems: list[str] = []
    # Check suppressions in staged writable files immediately (non-retryable scope violation).
    supp = find_suppressions(out_dir, FILES)
    if supp:
        problems.append(
            "scope violation: forbidden suppression in staged files: "
            + "; ".join(supp[:6])
        )
    cmake_out = out_dir / CMAKE
    if cmake_out.is_file() and (
        stage["kind"] == "implement" or CMAKE in (attempt.get("changed") or [])
    ):
        base_res = subprocess.run(
            ["git", "show", f"{run.state['base_commit']}:{CMAKE}"],
            cwd=run.worktree,
            capture_output=True,
            text=True,
            stdin=subprocess.DEVNULL,
            check=False,
        )
        if base_res.returncode != 0:
            problems.append(
                f"scope violation: cannot read base {CMAKE} at {run.state['base_commit'][:10]}"
            )
        else:
            ok, detail = validate_cmake_diff(
                base_res.stdout, cmake_out.read_text(encoding="utf-8")
            )
            if not ok:
                problems.append(f"scope violation in {CMAKE}: {detail}")
    return problems


def check_implement_notes(run, stage: dict, attempt: dict, out_dir: Path) -> list[str]:
    problems: list[str] = []
    notes = out_dir / f"{run.step.out}/implement-notes.md"
    if not notes.is_file():
        return ["missing implement-notes.md"]
    text = notes.read_text(errors="replace")
    lower = text.lower()
    for required in ALL_PROBE_MODES:
        if required not in lower:
            problems.append(f"implement-notes.md does not document mode '{required}'")
    min_chars = int(LIMITS["implement_notes_min_chars"])
    if len(text.strip()) < min_chars:
        problems.append(
            f"implement-notes.md is shorter than {min_chars} characters "
            f"({len(text.strip())})"
        )
    return problems


def check_repair_notes(run, stage: dict, attempt: dict, out_dir: Path) -> list[str]:
    rel = f"{run.step.out}/repairs/{stage['id']}.md"
    notes = out_dir / rel
    if not notes.is_file():
        return [f"missing {rel}"]
    text = notes.read_text(errors="replace").strip()
    min_chars = int(LIMITS["repair_notes_min_chars"])
    if len(text) < min_chars:
        return [
            f"{rel} is shorter than {min_chars} characters ({len(text)})"
        ]
    return []


def check_review_outputs(run, stage: dict, attempt: dict, out_dir: Path) -> list[str]:
    """Requires complete finding records and markdown consistency for Step 8 reviews."""
    problems: list[str] = []
    json_rel = run.review_file(stage)
    md_rel = json_rel[:-5] + ".md" if json_rel.endswith(".json") else ""
    json_path = out_dir / json_rel
    if not json_path.is_file():
        return [f"missing {json_rel}"]
    try:
        findings = json.loads(json_path.read_text()).get("findings") or []
    except (json.JSONDecodeError, AttributeError):
        return [f"invalid review JSON {json_rel}"]
    md_text = (out_dir / md_rel).read_text(errors="replace") if (md_rel and (out_dir / md_rel).is_file()) else ""
    for f in findings:
        fid = str(f.get("id") or "?")
        if not str(f.get("file") or "").strip():
            problems.append(f"finding {fid} missing non-empty 'file'")
        if not is_int(f.get("line")) or int(f["line"]) <= 0:
            problems.append(f"finding {fid} missing positive integer 'line'")
        if not str(f.get("summary") or "").strip():
            problems.append(f"finding {fid} missing non-empty 'summary'")
        if not str(f.get("detail") or "").strip():
            problems.append(f"finding {fid} missing non-empty 'detail'")
        if md_text and fid not in md_text:
            problems.append(f"companion {Path(md_rel).name} does not mention finding {fid}")
    return problems


DISPOSITION_LINE_RE = re.compile(
    r"^\s*(?:[-*]\s*|\|\s*)?(?:\*\*)?([a-z]\d+)(?:\*\*)?\s*(?:\||:|-)\s*"
    r"(?:\*\*)?(fixed|rejected|duplicate|deferred|not_fixed|partial)(?:\*\*)?"
    r"(?:\s*(?:\||:|-)\s*(.*))?$",
    re.IGNORECASE,
)


def parse_dispositions(text: str) -> tuple[dict[str, dict[str, str]], list[str]]:
    """Extracts unique ID -> {status, evidence} entries; reports duplicate IDs."""
    found: dict[str, dict[str, str]] = {}
    duplicates: list[str] = []
    for line in text.splitlines():
        m = DISPOSITION_LINE_RE.match(line.strip())
        if not m:
            continue
        fid = m.group(1)
        status = m.group(2).lower()
        rest = (m.group(3) or "").strip().strip("|").strip()
        if fid in found:
            duplicates.append(fid)
        else:
            found[fid] = {"status": status, "evidence": rest}
    return found, duplicates


def _has_non_comment_product_change(worktree: Path, out_dir: Path, changed_files: list[str]) -> bool:
    for rel in changed_files:
        if rel not in FILES:
            continue
        new_path = out_dir / rel
        if not new_path.is_file():
            continue
        old_lines = (
            (worktree / rel).read_text(errors="replace").splitlines()
            if (worktree / rel).is_file()
            else []
        )
        new_lines = new_path.read_text(errors="replace").splitlines()

        def _strip_comments(lines: list[str], is_cmake: bool) -> list[str]:
            out = []
            for raw in lines:
                s = raw.strip()
                if not s:
                    continue
                if is_cmake and s.startswith("#"):
                    continue
                if not is_cmake and s.startswith("//"):
                    continue
                out.append(s)
            return out

        is_cmake = rel == CMAKE
        if _strip_comments(old_lines, is_cmake) != _strip_comments(new_lines, is_cmake):
            return True
    return False


def validate_fix_dispositions(
    text: str,
    findings: list[dict],
    changed_files: list[str],
    label: str = "fixes.md",
    *,
    non_comment_changed: bool | None = None,
) -> list[str]:
    """Validates unique ID-linked dispositions and stops on unresolved material defects."""
    problems: list[str] = []
    if not findings:
        return problems
    by_id = {str(f["id"]): f for f in findings}
    parsed, dup_ids = parse_dispositions(text)
    for dup in dup_ids:
        problems.append(f"{label} contains duplicate disposition lines for finding {dup}")

    for fid, finding in by_id.items():
        if fid not in parsed:
            problems.append(
                f"{label} lacks a structured disposition line for finding {fid} "
                f"(expected '{fid} | fixed|rejected|duplicate|deferred|not_fixed | evidence')"
            )
            continue
        entry = parsed[fid]
        status = entry["status"]
        evidence = entry["evidence"]
        severity = str(finding.get("severity") or "").lower()
        if status not in VALID_DISPOSITIONS:
            problems.append(f"{label} has invalid status {status!r} for {fid}")
            continue
        min_disp = int(LIMITS["disposition_min_chars"])
        min_rej = int(LIMITS["rejection_min_chars"])
        if len(evidence) < min_disp:
            problems.append(
                f"{label} gives insufficient evidence for {fid} ({status}, "
                f"need at least {min_disp} characters)"
            )
        if status in UNRESOLVED_DISPOSITIONS and severity in ("blocking", "major"):
            problems.append(
                f"unresolved material defect: {severity} finding {fid} left {status}"
            )
        if status == "fixed" and severity in ("blocking", "major"):
            # Require ID-specific evidence citing a concrete file or symbol.
            if not any(
                tok in evidence
                for tok in ("camera_feed_probe.cpp", "CMakeLists.txt", "::", "(", "line")
            ):
                problems.append(
                    f"{label} marks {severity} finding {fid} fixed without citing concrete file or symbol evidence"
                )
        if status == "duplicate":
            refs = [
                tok
                for tok in re.findall(r"\b[a-z]\d+\b", evidence)
                if tok != fid and tok in by_id
            ]
            if not refs:
                problems.append(
                    f"{label} marks {fid} duplicate without naming a valid target finding ID"
                )
            elif severity in ("blocking", "major"):
                seen = {fid}
                cur = refs[0]
                while cur in parsed and parsed[cur]["status"] == "duplicate":
                    if cur in seen:
                        problems.append(
                            f"unresolved material defect: circular duplicate chain for {fid}"
                        )
                        cur = ""
                        break
                    seen.add(cur)
                    next_refs = [
                        tok
                        for tok in re.findall(r"\b[a-z]\d+\b", parsed[cur]["evidence"])
                        if tok != cur and tok in by_id
                    ]
                    cur = next_refs[0] if next_refs else ""
                if cur and cur in parsed and parsed[cur]["status"] in UNRESOLVED_DISPOSITIONS:
                    problems.append(
                        f"unresolved material defect: {severity} finding {fid} duplicates unresolved {cur}"
                    )
        if status == "rejected" and severity in ("blocking", "major") and len(evidence) < min_rej:
            problems.append(
                f"unresolved material defect: {severity} finding {fid} rejected without "
                f"substantive justification (need at least {min_rej} characters)"
            )
    if any(p["status"] == "fixed" for p in parsed.values()):
        if not changed_files:
            problems.append(
                f"{label} claims at least one finding fixed, but no writable product file changed"
            )
        elif non_comment_changed is False:
            problems.append(
                f"unresolved material defect: {label} claims findings fixed, but product diff is comment-only"
            )
    return problems


def check_fix_outputs_for_group(group: str, rel_file: str) -> Callable:
    def _validator(run, stage: dict, attempt: dict, out_dir: Path) -> list[str]:
        path = out_dir / rel_file
        if not path.is_file():
            return [f"missing {rel_file}"]
        group_findings = review.findings(run.state, run.step.kinds, group=group)
        changed = attempt.get("changed") or []
        non_comment = (
            _has_non_comment_product_change(run.worktree, out_dir, changed)
            if changed
            else False
        )
        return validate_fix_dispositions(
            path.read_text(errors="replace"),
            group_findings,
            changed,
            label=Path(rel_file).name,
            non_comment_changed=non_comment,
        )

    return _validator


# --- Hardware rig validators (pure functions + rig runner) --------------------


def parse_xml_features(xml_path: Path) -> dict[str, list[str]]:
    root = ElementTree.parse(xml_path).getroot()
    found: dict[str, list[str]] = {}
    for element in root.iter():
        name = element.get("Name") or element.get("name")
        if not name:
            continue
        value = (element.text or "").strip()
        if not value:
            value = element.get("Value") or element.get("value") or ""
        found.setdefault(name, []).append(value)
    return found


def check_xml_extra_features(
    baseline_extra: dict[str, object], xml_path: Path
) -> tuple[bool, str, dict]:
    if not xml_path.is_file():
        return False, f"camera settings XML missing: {xml_path}", {}
    xml_map = parse_xml_features(xml_path)
    mismatches = []
    compared = {}
    for name, kind in READ_FEATURES.items():
        if name not in baseline_extra:
            mismatches.append({"name": name, "error": "missing from baseline"})
            continue
        xml_vals = xml_map.get(name) or []
        if len(xml_vals) != 1:
            mismatches.append(
                {"name": name, "baseline": baseline_extra[name], "xml": xml_vals}
            )
            continue
        raw = xml_vals[0].strip()
        if kind == "int":
            try:
                expected: object = int(raw)
            except ValueError:
                expected = raw
        else:
            expected = raw
        actual = baseline_extra[name]
        compared[name] = {"baseline": actual, "xml": expected}
        if actual != expected:
            mismatches.append({"name": name, "baseline": actual, "xml": expected})
    if mismatches:
        return (
            False,
            f"camera baseline extra XML-controlled features differ from "
            f"{xml_path.name} (refusing XML load): {mismatches}",
            {"compared": compared, "mismatches": mismatches},
        )
    return (
        True,
        f"all {len(READ_FEATURES)} XML-controlled extra features match baseline",
        {"compared": compared, "mismatches": []},
    )


def validate_part_a_step11(
    writes: list[tuple[str, float]],
    readback: dict[str, object],
    profile: dict[str, object],
    exposure_inc_info: tuple[bool, float] | None,
) -> tuple[bool, str, dict]:
    """Approved Step 8 rule for Bring-Up Part A step 11 (exact Decimal math)."""
    tol = float(LIMITS["float_tolerance"])
    details: dict[str, dict] = {}
    errors: list[str] = []

    for name, requested in writes:
        raw = readback.get(name)
        if not is_number(raw):
            errors.append(f"{name}: non-finite or missing readback {raw!r}")
            details[name] = {"requested": requested, "readback": raw, "ok": False}
            continue
        val = float(raw)
        diff = abs(val - float(requested))
        prof_val = float(profile[name])
        try:
            d_val = Decimal(str(val))
            d_req = Decimal(str(float(requested)))
            d_prof = Decimal(str(prof_val))
            d_tol = Decimal(str(tol))
            d_diff = abs(d_val - d_req)
            eq_profile = abs(d_val - d_prof) <= d_tol
        except InvalidOperation:
            d_diff = None
            d_tol = None
            eq_profile = abs(val - prof_val) <= tol

        entry: dict[str, object] = {
            "requested": float(requested),
            "readback": val,
            "abs_diff": diff,
            "profile": prof_val,
            "equal_to_profile": eq_profile,
            "rounding_used": False,
        }

        if name == "ExposureTime":
            inc_avail = False
            inc_val: float | None = None
            if exposure_inc_info is not None:
                inc_avail = bool(exposure_inc_info[0])
                raw_inc = exposure_inc_info[1]
                inc_val = float(raw_inc) if is_number(raw_inc) else None
            entry["inc_available"] = inc_avail
            entry["inc_value"] = inc_val
            within_tol = (
                (d_diff <= d_tol)
                if (d_diff is not None and d_tol is not None)
                else (diff <= tol)
            )
            within_inc = False
            if inc_avail and inc_val is not None and inc_val > 0.0:
                if d_diff is not None:
                    within_inc = d_diff <= Decimal(str(inc_val))
                else:
                    within_inc = diff <= inc_val
            if eq_profile:
                entry["ok"] = False
                errors.append(
                    f"{name}: readback {val} equals profile value {prof_val} within {tol}"
                )
            elif within_tol:
                entry["ok"] = True
            elif within_inc:
                entry["ok"] = True
                entry["rounding_used"] = True
            else:
                entry["ok"] = False
                errors.append(
                    f"{name}: requested {requested}, read {val}, abs_diff {diff:.6f} "
                    f"(tol={tol}, inc_available={inc_avail}, inc={inc_val})"
                )
        else:
            within_tol = (
                (d_diff <= d_tol)
                if (d_diff is not None and d_tol is not None)
                else (diff <= tol)
            )
            if eq_profile:
                entry["ok"] = False
                errors.append(
                    f"{name}: readback {val} equals profile value {prof_val} within {tol}"
                )
            elif within_tol:
                entry["ok"] = True
            else:
                entry["ok"] = False
                errors.append(
                    f"{name}: requested {requested}, read {val}, abs_diff {diff:.6f} "
                    f"exceeds strict tolerance {tol}"
                )
        details[name] = entry

    if errors:
        return False, "; ".join(errors), details
    exp = details.get("ExposureTime", {})
    if exp.get("rounding_used"):
        return (
            True,
            f"Part A step 11 passed (ExposureTime rounded within 1 live increment: "
            f"requested={exp['requested']}, read={exp['readback']}, "
            f"abs_diff={exp['abs_diff']:.6f} <= inc={exp['inc_value']}; "
            f"AcquisitionFrameRate within {tol})",
            details,
        )
    return (
        True,
        f"Part A step 11 passed (both readbacks within {tol} and differ from profile)",
        details,
    )


def _check_common_probe_json(
    data: object, expected_mode: str, expected_attempt_id: str
) -> tuple[bool, str, bool]:
    """Common schema check for all 5 probe JSON files.
    Rejects contradictory error strings when passed=True."""
    if not isinstance(data, dict):
        return False, "probe JSON root is not an object", True
    if data.get("schema_version") != 1:
        return False, f"unexpected schema_version {data.get('schema_version')!r}", True
    if data.get("mode") != expected_mode:
        return False, f"mode {data.get('mode')!r} != expected {expected_mode!r}", True
    if data.get("attempt_id") != expected_attempt_id:
        return (
            False,
            f"attempt_id {data.get('attempt_id')!r} != expected {expected_attempt_id!r}",
            True,
        )
    if not isinstance(data.get("passed"), bool):
        return False, "missing boolean 'passed' field", True
    err_str = str(data.get("error") or "").strip()
    err_kind = str(data.get("error_kind") or "").strip()
    if data["passed"] and (err_str or err_kind):
        return (
            False,
            f"contradictory probe output: passed=true with error={err_str!r}, "
            f"error_kind={err_kind!r}",
            True,
        )
    if not data["passed"]:
        return False, f"probe reported failure: {err_str or 'passed=false'}", False
    return True, "", False


def _validate_profile_readback(readback: object) -> tuple[bool, str]:
    if not isinstance(readback, dict):
        return False, "missing readback_profile object"
    tol = float(LIMITS["float_tolerance"])
    checks = (
        ("pixel_format", PROFILE["PixelFormat"], "str"),
        ("width", PROFILE["Width"], "int"),
        ("height", PROFILE["Height"], "int"),
        ("trigger_selector", PROFILE["TriggerSelector"], "str"),
        ("trigger_mode", PROFILE["TriggerMode"], "str"),
        ("exposure_time", PROFILE["ExposureTime"], "float"),
        ("acquisition_frame_rate_enable", PROFILE["AcquisitionFrameRateEnable"], "bool"),
        ("acquisition_frame_rate", PROFILE["AcquisitionFrameRate"], "float"),
    )
    problems = []
    for key, want, kind in checks:
        if key not in readback:
            problems.append(f"missing {key}")
            continue
        got = readback[key]
        if kind == "float":
            if not is_number(got) or abs(float(got) - float(want)) > tol:
                problems.append(f"{key}={got!r} (expected {want} +/- {tol})")
        elif kind == "bool":
            if not isinstance(got, bool) or got != want:
                problems.append(f"{key}={got!r} (expected {want})")
        elif kind == "int":
            if not is_int(got) or got != want:
                problems.append(f"{key}={got!r} (expected {want})")
        else:
            if got != want:
                problems.append(f"{key}={got!r} (expected {want!r})")
    if problems:
        return False, "profile readback mismatch: " + "; ".join(problems)
    return True, "all 8 profile features matched"


def _matches_pixel_format(got: object, expected: str) -> bool:
    """Matches either VimbaX PixelFormat ('Mono8') or ROS Image encoding ('mono8')."""
    return isinstance(got, str) and got.lower() == expected.lower()


def validate_bringup_json(
    data: object,
    expected_attempt_id: str,
    *,
    expected_settings_file: str = "",
    camera_namespace: str = "/vimbax_camera",
) -> tuple[bool, str, bool, dict]:
    """Independently validates all 9 ordered Design section 10 Part B steps."""
    ok, err, rep = _check_common_probe_json(data, "bringup", expected_attempt_id)
    if not ok:
        return False, err, rep, {}
    assert isinstance(data, dict)

    # Verify ordered 9-step log from Design section 10 Part B.
    steps = data.get("part_b_steps")
    if not isinstance(steps, list) or len(steps) != 9:
        return False, f"part_b_steps must contain 9 ordered step records, got {type(steps).__name__}", True, {}
    for expected_idx, item in enumerate(steps, 1):
        if not isinstance(item, dict) or item.get("step") != expected_idx or item.get("passed") is not True:
            return False, f"part_b_steps[{expected_idx - 1}] missing step={expected_idx} or passed=true", False, {}

    # Step 1: driver parameter use_ros_time == True
    if data.get("driver_use_ros_time") is not True:
        return False, f"Part B step 1 failed: driver_use_ros_time={data.get('driver_use_ros_time')!r}", False, {}
    # Step 2: driver parameter settings_file matches installed camera_settings.xml and exists
    sfile = str(data.get("driver_settings_file") or "")
    if not sfile or not sfile.endswith("camera_settings.xml") or data.get("driver_settings_file_exists") is not True:
        return False, f"Part B step 2 failed: driver_settings_file={sfile!r}", False, {}
    if expected_settings_file and Path(sfile).resolve() != Path(expected_settings_file).resolve():
        return (
            False,
            f"Part B step 2 failed: driver settings_file {sfile!r} != installed {expected_settings_file!r}",
            False,
            {},
        )
    # Step 3: driver parameter image_raw.enable_pub_plugins == ["image_transport/raw"]
    if data.get("driver_enable_pub_plugins") != ["image_transport/raw"]:
        return (
            False,
            f"Part B step 3 failed: enable_pub_plugins={data.get('driver_enable_pub_plugins')!r}",
            False,
            {},
        )
    # Step 4: graph publisher count of <ns>/image_raw == 1
    if data.get("image_raw_publisher_count") != 1:
        return (
            False,
            f"Part B step 4 failed: publisher count={data.get('image_raw_publisher_count')!r}",
            False,
            {},
        )
    # Step 5: no topic starts with <ns>/image_raw/
    ns = camera_namespace.rstrip("/")
    topics = data.get("namespace_topics")
    if not isinstance(topics, list) or f"{ns}/image_raw" not in topics:
        return False, f"Part B step 5 failed: namespace_topics missing {ns}/image_raw", False, {}
    subtopics = [t for t in topics if isinstance(t, str) and t.startswith(f"{ns}/image_raw/")]
    if subtopics:
        return False, f"Part B step 5 failed: unexpected plugin subtopics {subtopics}", False, {}

    # Step 6: uncorrected 8-feature profile readback via read_profile with 0 corrective writes
    if data.get("status_before_open_streaming") is not False:
        return False, "status_before_open_streaming is not False", False, {}
    prof_ok, prof_detail = _validate_profile_readback(data.get("readback_profile"))
    if not prof_ok:
        return False, f"Part B step 6 failed: {prof_detail}", False, {}
    corr = data.get("corrective_writes")
    if not is_int(corr):
        return False, f"corrective_writes must be an integer, got {corr!r}", True, {}
    if corr != 0:
        return False, f"Part B step 6 failed: corrective_writes={corr} (must be 0)", False, {}

    # Step 7: start stream through controller and receive first frame within < 2000 ms
    if data.get("feed_open_ok") is not True or data.get("first_frame_ok") is not True:
        return False, "Part B step 7 failed: feed_open_ok or first_frame_ok is not True", False, {}
    s_ns = data.get("stream_start_steady_ns")
    f_ns = data.get("first_frame_steady_ns")
    if not is_int(s_ns) or not is_int(f_ns) or f_ns < s_ns:
        return False, f"invalid raw first-frame steady timestamps ({s_ns!r}, {f_ns!r})", True, {}
    first_frame_wait_ms = (f_ns - s_ns) / 1e6
    ff_limit = float(LIMITS["bringup_first_frame_limit_ms"])
    if first_frame_wait_ms >= ff_limit:
        return (
            False,
            f"Part B step 7 failed: first frame wait {first_frame_wait_ms:.3f} ms >= {ff_limit:.1f} ms",
            False,
            {},
        )

    # Step 8: first frame geometry, host stamp basis, and |receipt - header.stamp| <= 1.0 s
    ff = data.get("first_frame")
    if not isinstance(ff, dict):
        return False, "missing first_frame object", True, {}
    want_w, want_h = int(PROFILE["Width"]), int(PROFILE["Height"])
    if (
        ff.get("width") != want_w
        or ff.get("height") != want_h
        or not _matches_pixel_format(ff.get("pixel_format"), str(PROFILE["PixelFormat"]))
        or ff.get("byte_size") != want_w * want_h
    ):
        return False, f"unexpected first frame geometry/format: {ff}", False, {}
    if not is_int(ff.get("receive_seq")) or int(ff["receive_seq"]) < 1:
        return False, f"invalid first frame receive_seq: {ff.get('receive_seq')!r}", True, {}
    if ff.get("stamp_basis") != "ros_time":
        return (
            False,
            f"Part B step 8 failed: stamp_basis={ff.get('stamp_basis')!r}, expected 'ros_time'",
            False,
            {},
        )
    h_stamp_ns = ff.get("host_stamp_ns")
    rcpt_ns = ff.get("receipt_realtime_ns")
    if not is_int(h_stamp_ns) or not is_int(rcpt_ns):
        return False, "Part B step 8 failed: missing integer host_stamp_ns or receipt_realtime_ns", True, {}
    skew_limit_ns = int(float(LIMITS["bringup_stamp_skew_limit_s"]) * 1_000_000_000)
    skew_ns = abs(rcpt_ns - h_stamp_ns)
    if skew_ns > skew_limit_ns:
        return (
            False,
            f"Part B step 8 failed: |receipt - header.stamp| = {skew_ns / 1e9:.3f} s > 1.0 s",
            False,
            {},
        )

    # Match time (T12 <= 5000 ms) and callback stats
    match_ms = data.get("match_time_ms")
    in_start_match_ms = data.get("in_start_match_wait_ms")
    match_limit = float(LIMITS["match_time_limit_ms"])
    if not is_number(match_ms) or float(match_ms) < 0.0:
        return False, f"invalid match_time_ms: {match_ms!r}", True, {}
    if float(match_ms) > match_limit:
        return False, f"match_time_ms {float(match_ms):.2f} exceeds {match_limit:.1f} ms limit", False, {}
    if not is_number(in_start_match_ms) or float(in_start_match_ms) < 0.0:
        return False, f"invalid in_start_match_wait_ms: {in_start_match_ms!r}", True, {}
    cb_us = data.get("callback_max_us")
    if not is_number(cb_us) or float(cb_us) < 0.0:
        return False, f"invalid callback_max_us: {cb_us!r}", True, {}

    # Step 9: stop stream cleanly
    if data.get("clean_shutdown_ok") is not True or data.get("status_after_close_streaming") is not False:
        return False, "Part B step 9 failed: clean shutdown or post-close stopped status failed", False, {}

    summary = {
        "first_frame_wait_ms": first_frame_wait_ms,
        "stamp_skew_ms": skew_ns / 1e6,
        "match_time_ms": float(match_ms),
        "in_start_match_wait_ms": float(in_start_match_ms),
        "callback_max_us": float(cb_us),
        "corrective_writes": corr,
        "first_frame": ff,
        "readback_profile": data["readback_profile"],
    }
    return (
        True,
        f"bringup passed all 9 Part B steps (0 corrective writes, first_frame={first_frame_wait_ms:.2f} ms, "
        f"stamp_skew={skew_ns / 1e6:.2f} ms, match={float(match_ms):.2f} ms)",
        False,
        summary,
    )


def _validate_counter_window(
    window: object,
    label: str,
    min_duration_s: float,
    min_rate_hz: float,
    max_rate_hz: float,
    expected_target_rate_hz: float | None = None,
) -> tuple[bool, str, bool, dict]:
    """Validates one raw counter window (feed, load high_rate, or load recovery_30hz)."""
    if not isinstance(window, dict):
        return False, f"{label} is not an object", True, {}
    if expected_target_rate_hz is not None:
        tr = window.get("target_rate_hz")
        if not is_number(tr) or abs(float(tr) - expected_target_rate_hz) > 0.05:
            return False, f"{label}: target_rate_hz={tr!r}, expected {expected_target_rate_hz}", True, {}

    start_ns = window.get("start_steady_ns")
    end_ns = window.get("end_steady_ns")
    if not is_int(start_ns) or not is_int(end_ns) or end_ns <= start_ns:
        return False, f"{label}: invalid start/end monotonic timestamps ({start_ns!r}, {end_ns!r})", True, {}
    duration_s = (end_ns - start_ns) / 1e9
    if duration_s < min_duration_s:
        return (
            False,
            f"{label}: measured monotonic duration {duration_s:.6f} s < {min_duration_s:.1f} s",
            True,
            {},
        )

    s_start = window.get("source_stats_start")
    s_end = window.get("source_stats_end")
    sub_end = window.get("sub_stats_end")
    if not isinstance(s_start, dict) or not isinstance(s_end, dict) or not isinstance(sub_end, dict):
        return False, f"{label}: missing raw source_stats_start/source_stats_end/sub_stats_end", True, {}

    req_src = (
        "frames_received",
        "frames_admitted",
        "discarded_layout",
        "discarded_stamp_basis",
        "discarded_admission",
        "transport_lost",
        "callback_ns_max",
        "callback_ns_total",
    )
    for k in req_src:
        if not is_int(s_start.get(k)) or s_start[k] < 0:
            return False, f"{label}: source_stats_start.{k} must be non-null non-negative int", True, {}
        if not is_int(s_end.get(k)) or s_end[k] < 0:
            return False, f"{label}: source_stats_end.{k} must be non-null non-negative int", True, {}
        if s_end[k] < s_start[k]:
            return False, f"{label}: source_stats.{k} decreased ({s_end[k]} < {s_start[k]})", True, {}

    for k in ("frames_delivered", "queue_evictions", "frames_cleared"):
        if not is_int(sub_end.get(k)) or sub_end[k] < 0:
            return False, f"{label}: sub_stats_end.{k} must be non-negative int", True, {}

    received = s_end["frames_received"] - s_start["frames_received"]
    admitted = s_end["frames_admitted"] - s_start["frames_admitted"]
    d_lay = s_end["discarded_layout"] - s_start["discarded_layout"]
    d_stp = s_end["discarded_stamp_basis"] - s_start["discarded_stamp_basis"]
    d_adm = s_end["discarded_admission"] - s_start["discarded_admission"]
    t_lost = s_end["transport_lost"] - s_start["transport_lost"]
    cb_total_delta = s_end["callback_ns_total"] - s_start["callback_ns_total"]
    cb_max_ns = s_end["callback_ns_max"]
    cb_start_max_ns = s_start["callback_ns_max"]
    delivered = sub_end["frames_delivered"]
    evictions = sub_end["queue_evictions"]
    cleared = sub_end["frames_cleared"]

    if delivered <= 0 or received <= 0:
        return False, f"{label}: zero frames received/delivered ({received}/{delivered})", False, {}
    if d_lay != 0 or d_stp != 0 or d_adm != 0:
        return (
            False,
            f"{label}: nonzero discards (layout={d_lay}, stamp_basis={d_stp}, admission={d_adm})",
            False,
            {},
        )
    if t_lost != 0:
        return False, f"{label}: nonzero transport_lost delta ({t_lost})", False, {}
    # Real FrameFanout::push_frame increments frames_delivered on every push into
    # the subscription queue, including frames later evicted or cleared. With zero
    # discards on one open subscription, admitted and delivered must match received
    # within at most 4 in-flight frames, and evictions + cleared cannot exceed delivered.
    if admitted > received or (received - admitted) > 4:
        return (
            False,
            f"{label}: received/admitted counter mismatch: received={received}, "
            f"admitted={admitted} (discards=0)",
            True,
            {},
        )
    if delivered > received or (received - delivered) > 4:
        return (
            False,
            f"{label}: counter mismatch: received={received}, admitted={admitted}, "
            f"delivered={delivered}, evictions={evictions}, cleared={cleared} "
            f"(received - delivered={received - delivered})",
            True,
            {},
        )
    if evictions + cleared > delivered:
        return (
            False,
            f"{label}: evictions ({evictions}) + cleared ({cleared}) exceeds "
            f"frames_delivered ({delivered})",
            True,
            {},
        )
    # Strict eviction limit: queue_evictions < 0.01 * frames_delivered (exact 1% fails).
    if evictions * 100 >= delivered:
        return (
            False,
            f"{label}: queue_evictions {evictions}/{delivered} ({100.0 * evictions / delivered:.3f}%) "
            f"reached or exceeded 1.0%",
            False,
            {},
        )
    measured_rate = delivered / duration_s
    if measured_rate < min_rate_hz or measured_rate > max_rate_hz:
        return (
            False,
            f"{label}: measured rate {measured_rate:.4f} Hz outside [{min_rate_hz}, {max_rate_hz}] Hz",
            False,
            {},
        )
    new_max_in_window = (cb_start_max_ns == 0) or (cb_max_ns > cb_start_max_ns)
    if cb_total_delta <= 0 or cb_max_ns <= 0 or (new_max_in_window and cb_total_delta < cb_max_ns):
        return (
            False,
            f"{label}: invalid callback timing counters (total_delta_ns={cb_total_delta}, max_ns={cb_max_ns})",
            True,
            {},
        )
    match_ms = window.get("match_time_ms")
    in_start_ms = window.get("in_start_match_wait_ms")
    match_limit = float(LIMITS["match_time_limit_ms"])
    if not is_number(match_ms) or float(match_ms) < 0.0:
        return False, f"{label}: invalid match_time_ms ({match_ms!r})", True, {}
    if float(match_ms) > match_limit:
        return False, f"{label}: match_time_ms {float(match_ms):.2f} > {match_limit:.1f} ms", False, {}
    if not is_number(in_start_ms) or float(in_start_ms) < 0.0:
        return False, f"{label}: invalid in_start_match_wait_ms ({in_start_ms!r})", True, {}

    cb_mean_us = (cb_total_delta / received) / 1000.0
    cb_max_us = cb_max_ns / 1000.0
    return (
        True,
        f"{label} passed ({delivered} frames / {duration_s:.3f} s = {measured_rate:.2f} Hz, "
        f"discards=0, transport_lost=0, evictions={evictions})",
        False,
        {
            "duration_s": duration_s,
            "frames_received": received,
            "frames_admitted": admitted,
            "frames_delivered": delivered,
            "measured_rate_hz": measured_rate,
            "discarded_layout": d_lay,
            "discarded_stamp_basis": d_stp,
            "discarded_admission": d_adm,
            "discards": d_lay + d_stp + d_adm,
            "transport_lost": t_lost,
            "queue_evictions": evictions,
            "frames_cleared": cleared,
            "eviction_ratio": evictions / delivered,
            "match_time_ms": float(match_ms),
            "in_start_match_wait_ms": float(in_start_ms),
            "callback_mean_us": cb_mean_us,
            "callback_max_us": cb_max_us,
            "callback_ns_total": cb_total_delta,
            "callback_ns_max": cb_max_ns,
        },
    )


def validate_feed_json(
    data: object, expected_attempt_id: str
) -> tuple[bool, str, bool, dict]:
    ok, err, rep = _check_common_probe_json(data, "feed", expected_attempt_id)
    if not ok:
        return False, err, rep, {}
    assert isinstance(data, dict)
    ok_w, detail, rep_w, summary = _validate_counter_window(
        data,
        "feed",
        min_duration_s=float(LIMITS["feed_duration_s"]),
        min_rate_hz=float(LIMITS["feed_rate_min_hz"]),
        max_rate_hz=float(LIMITS["feed_rate_max_hz"]),
    )
    if not ok_w:
        return False, detail, rep_w, {}
    if data.get("clean_shutdown_ok") is not True or data.get("status_after_close_streaming") is not False:
        return False, "clean shutdown or post-close stopped status failed", False, {}
    return True, detail, False, summary


def validate_load_json(
    data: object, expected_attempt_id: str
) -> tuple[bool, str, bool, dict]:
    """Validates Design section 11/13 load mode: 30 s at 69.71556 Hz (69-70.5 Hz)
    followed by 10 s recovery at 30 Hz (29-31 Hz) with separate counter windows."""
    ok, err, rep = _check_common_probe_json(data, "load", expected_attempt_id)
    if not ok:
        return False, err, rep, {}
    assert isinstance(data, dict)
    ok_h, det_h, rep_h, high = _validate_counter_window(
        data.get("high_rate"),
        "load.high_rate",
        min_duration_s=float(LIMITS["load_duration_s"]),
        min_rate_hz=float(LIMITS["load_rate_min_hz"]),
        max_rate_hz=float(LIMITS["load_rate_max_hz"]),
        expected_target_rate_hz=float(LIMITS["load_rate_hz"]),
    )
    if not ok_h:
        return False, det_h, rep_h, {}
    ok_r, det_r, rep_r, rec = _validate_counter_window(
        data.get("recovery_30hz"),
        "load.recovery_30hz",
        min_duration_s=float(LIMITS["load_recovery_duration_s"]),
        min_rate_hz=float(LIMITS["load_recovery_rate_min_hz"]),
        max_rate_hz=float(LIMITS["load_recovery_rate_max_hz"]),
        expected_target_rate_hz=float(LIMITS["profile_frame_rate_hz"]),
    )
    if not ok_r:
        return False, det_r, rep_r, {}
    # Ensure recovery window starts strictly after high_rate window ended.
    if data["recovery_30hz"]["start_steady_ns"] < data["high_rate"]["end_steady_ns"]:
        return False, "load recovery_30hz window overlapped high_rate window", True, {}
    restored_rate = data.get("restored_rate_hz")
    tol = float(LIMITS["float_tolerance"])
    if not is_number(restored_rate) or abs(float(restored_rate) - float(LIMITS["profile_frame_rate_hz"])) > tol:
        return False, f"load probe did not verify 30 Hz restoration (restored_rate_hz={restored_rate!r})", False, {}
    if data.get("clean_shutdown_ok") is not True or data.get("status_after_close_streaming") is not False:
        return False, "clean shutdown or post-close stopped status failed", False, {}
    summary = {
        "high_rate": high,
        "recovery_30hz": rec,
        "restored_rate_hz": float(restored_rate),
        # Top-level convenience fields mirroring high_rate for report table.
        "duration_s": high["duration_s"],
        "frames_delivered": high["frames_delivered"],
        "measured_rate_hz": high["measured_rate_hz"],
        "discards": high["discards"],
        "transport_lost": high["transport_lost"],
        "queue_evictions": high["queue_evictions"],
    }
    return True, f"load passed ({det_h}; {det_r})", False, summary


def validate_get_image_json(
    data: object, expected_attempt_id: str
) -> tuple[bool, str, bool, dict]:
    """Independently validates 10 cold (2 s apart, < 2000 ms) + 10 warm (< 67 ms)
    get_image calls with contiguous indices, non-overlapping windows, and strictly
    advancing source counters."""
    ok, err, rep = _check_common_probe_json(data, "get_image", expected_attempt_id)
    if not ok:
        return False, err, rep, {}
    assert isinstance(data, dict)
    cold = data.get("cold_calls")
    warm = data.get("warm_calls")
    want_cold = int(LIMITS["get_image_cold_calls"])
    want_warm = int(LIMITS["get_image_warm_calls"])
    cold_limit_ns = int(float(LIMITS["get_image_cold_limit_ms"]) * 1_000_000)
    warm_limit_ns = int(float(LIMITS["get_image_warm_limit_ms"]) * 1_000_000)
    min_spacing_ns = int(float(LIMITS["get_image_cold_min_spacing_s"]) * 1_000_000_000)

    if not isinstance(cold, list) or len(cold) != want_cold:
        return False, f"cold_calls must have {want_cold} entries", True, {}
    if not isinstance(warm, list) or len(warm) != want_warm:
        return False, f"warm_calls must have {want_warm} entries", True, {}

    want_w, want_h = int(PROFILE["Width"]), int(PROFILE["Height"])
    cold_ns: list[int] = []
    prev_end_ns: int | None = None
    prev_seq = 0
    for idx, rec in enumerate(cold):
        if not isinstance(rec, dict):
            return False, f"cold_calls[{idx}] is not an object", True, {}
        if rec.get("index") != idx:
            return False, f"cold_calls[{idx}] non-contiguous index {rec.get('index')!r}", True, {}
        if rec.get("state_before") != "kIdle" or rec.get("state_after") != "kIdle":
            return False, f"cold_calls[{idx}] must start and end in kIdle", True, {}
        s_ns = rec.get("request_start_ns")
        e_ns = rec.get("request_end_ns")
        if not is_int(s_ns) or not is_int(e_ns) or e_ns <= s_ns:
            return False, f"cold_calls[{idx}] invalid request_start_ns/request_end_ns", True, {}
        if prev_end_ns is not None:
            gap_ns = s_ns - prev_end_ns
            if gap_ns < min_spacing_ns:
                return (
                    False,
                    f"cold_calls[{idx}] spacing {gap_ns / 1e9:.3f} s < "
                    f"{min_spacing_ns / 1e9:.2f} s",
                    True,
                    {},
                )
        prev_end_ns = e_ns
        before_n = rec.get("frames_received_before")
        seq = rec.get("receive_seq")
        if not is_int(before_n) or before_n < 0 or not is_int(seq):
            return False, f"cold_calls[{idx}] invalid sequence counters", True, {}
        if idx > 0 and before_n < prev_seq:
            return (
                False,
                f"cold_calls[{idx}] non-monotonic frames_received_before ({before_n}) < prev receive_seq ({prev_seq})",
                True,
                {},
            )
        if seq <= before_n:
            return (
                False,
                f"cold_calls[{idx}] stale frame: receive_seq ({seq}) <= frames_received_before ({before_n})",
                False,
                {},
            )
        prev_seq = seq
        dur_ns = e_ns - s_ns
        if dur_ns >= cold_limit_ns:
            return (
                False,
                f"cold_calls[{idx}] elapsed {dur_ns / 1e6:.3f} ms >= {cold_limit_ns / 1e6:.1f} ms",
                False,
                {},
            )
        if (
            rec.get("width") != want_w
            or rec.get("height") != want_h
            or not _matches_pixel_format(rec.get("pixel_format"), str(PROFILE["PixelFormat"]))
        ):
            return False, f"cold_calls[{idx}] wrong frame format/size", False, {}
        cold_ns.append(dur_ns)

    warm_ns: list[int] = []
    warm_prev_end_ns: int | None = prev_end_ns
    warm_prev_seq = prev_seq
    for idx, rec in enumerate(warm):
        if not isinstance(rec, dict):
            return False, f"warm_calls[{idx}] is not an object", True, {}
        if rec.get("index") != idx:
            return False, f"warm_calls[{idx}] non-contiguous index {rec.get('index')!r}", True, {}
        if rec.get("state_before") != "kStreaming" or rec.get("feed_open") is not True:
            return False, f"warm_calls[{idx}] must run while feed is open and streaming", True, {}
        s_ns = rec.get("request_start_ns")
        e_ns = rec.get("request_end_ns")
        if not is_int(s_ns) or not is_int(e_ns) or e_ns <= s_ns:
            return False, f"warm_calls[{idx}] invalid request_start_ns/request_end_ns", True, {}
        if warm_prev_end_ns is not None and s_ns < warm_prev_end_ns:
            return False, f"warm_calls[{idx}] overlapped previous request window", True, {}
        warm_prev_end_ns = e_ns
        before_n = rec.get("frames_received_before")
        seq = rec.get("receive_seq")
        if not is_int(before_n) or before_n < 1 or not is_int(seq):
            return False, f"warm_calls[{idx}] invalid sequence counters", True, {}
        if idx > 0 and before_n < warm_prev_seq:
            return (
                False,
                f"warm_calls[{idx}] non-monotonic frames_received_before ({before_n}) < prev receive_seq ({warm_prev_seq})",
                True,
                {},
            )
        if seq <= before_n:
            return (
                False,
                f"warm_calls[{idx}] stale frame: receive_seq ({seq}) <= frames_received_before ({before_n})",
                False,
                {},
            )
        warm_prev_seq = seq
        dur_ns = e_ns - s_ns
        if dur_ns >= warm_limit_ns:
            return (
                False,
                f"warm_calls[{idx}] elapsed {dur_ns / 1e6:.3f} ms >= {warm_limit_ns / 1e6:.1f} ms",
                False,
                {},
            )
        if (
            rec.get("width") != want_w
            or rec.get("height") != want_h
            or not _matches_pixel_format(rec.get("pixel_format"), str(PROFILE["PixelFormat"]))
        ):
            return False, f"warm_calls[{idx}] wrong frame format/size", False, {}
        warm_ns.append(dur_ns)

    if data.get("clean_shutdown_ok") is not True or data.get("status_after_close_streaming") is not False:
        return False, "clean shutdown or post-close stopped status failed", False, {}

    cold_stats = sample_stats_from_ns(cold_ns)
    warm_stats = sample_stats_from_ns(warm_ns)
    summary = {"cold": cold_stats, "warm": warm_stats}
    return (
        True,
        f"get_image passed (cold max={cold_stats['max_ms']:.2f} ms < 2000 ms, "
        f"warm max={warm_stats['max_ms']:.2f} ms < 67 ms)",
        False,
        summary,
    )


def _validate_rtt_calls(
    calls: object, expected_len: int, label: str
) -> tuple[list[dict] | None, str]:
    if not isinstance(calls, list) or len(calls) != expected_len:
        return None, f"{label} must have {expected_len} call records"
    out: list[dict] = []
    prev_end: int | None = None
    for idx, rec in enumerate(calls):
        if not isinstance(rec, dict):
            return None, f"{label}[{idx}] is not an object"
        s_ns = rec.get("start_ns")
        e_ns = rec.get("end_ns")
        if not is_int(s_ns) or not is_int(e_ns) or e_ns < s_ns:
            return None, f"{label}[{idx}] invalid start_ns/end_ns"
        if prev_end is not None and s_ns < prev_end:
            return None, f"{label}[{idx}] overlapped previous call"
        prev_end = e_ns
        if rec.get("value") != PROFILE["PixelFormat"]:
            return None, f"{label}[{idx}] returned PixelFormat {rec.get('value')!r}, expected {PROFILE['PixelFormat']!r}"
        out.append({"start_ns": s_ns, "end_ns": e_ns, "elapsed_ns": e_ns - s_ns})
    return out, ""


def validate_rtt_json(
    data: object, expected_attempt_id: str
) -> tuple[bool, str, bool, dict]:
    """Independently validates 50 stopped + 50 streaming PixelFormat RTT calls
    using exact integer nanosecond arithmetic and reconciled active streaming."""
    ok, err, rep = _check_common_probe_json(data, "rtt", expected_attempt_id)
    if not ok:
        return False, err, rep, {}
    assert isinstance(data, dict)
    want_stopped = int(LIMITS["rtt_stopped_calls"])
    want_streaming = int(LIMITS["rtt_streaming_calls"])

    stopped_calls, err = _validate_rtt_calls(
        data.get("stopped_calls"), want_stopped, "stopped_calls"
    )
    if stopped_calls is None:
        return False, err, True, {}
    streaming_calls, err = _validate_rtt_calls(
        data.get("streaming_calls"), want_streaming, "streaming_calls"
    )
    if streaming_calls is None:
        return False, err, True, {}

    if data.get("stopped_streaming") is not False:
        return False, "stopped phase reported streaming != False", True, {}
    if not is_int(data.get("stopped_frames_received")) or data["stopped_frames_received"] != 0:
        return False, f"stopped phase received frames: {data.get('stopped_frames_received')!r}", False, {}

    w_start = data.get("streaming_window_start_ns")
    w_end = data.get("streaming_window_end_ns")
    if not is_int(w_start) or not is_int(w_end) or w_end <= w_start:
        return False, "invalid streaming_window_start_ns / streaming_window_end_ns", True, {}
    if w_start > streaming_calls[0]["start_ns"] or w_end < streaming_calls[-1]["end_ns"]:
        return False, "streaming RTT calls did not execute inside active streaming window", True, {}

    streaming_frames = data.get("streaming_frames_received")
    if not is_int(streaming_frames) or streaming_frames < 10:
        return False, f"streaming RTT phase lacked meaningful frame load ({streaming_frames!r} frames)", False, {}
    win_dur_s = (w_end - w_start) / 1e9
    min_win_s = float(LIMITS["rtt_streaming_min_window_s"])
    if win_dur_s < min_win_s:
        return (
            False,
            f"streaming RTT window {win_dur_s:.3f} s < minimum {min_win_s:.1f} s "
            f"(too short for accurate streaming rate verification)",
            True,
            {},
        )
    recomputed_rate = streaming_frames / win_dur_s
    if recomputed_rate < 60.0 or recomputed_rate > 72.0:
        return (
            False,
            f"recomputed streaming RTT frame rate {recomputed_rate:.2f} Hz "
            f"({streaming_frames} frames in {win_dur_s:.3f} s) outside [60.0, 72.0] Hz",
            False,
            {},
        )
    restored_rate = data.get("restored_rate_hz")
    tol = float(LIMITS["float_tolerance"])
    if not is_number(restored_rate) or abs(float(restored_rate) - float(LIMITS["profile_frame_rate_hz"])) > tol:
        return False, f"rtt probe did not verify 30 Hz restoration (restored_rate_hz={restored_rate!r})", False, {}
    if data.get("clean_shutdown_ok") is not True or data.get("status_after_close_streaming") is not False:
        return False, "clean shutdown or post-close stopped status failed", False, {}

    stopped_stats = sample_stats_from_ns([c["elapsed_ns"] for c in stopped_calls])
    streaming_stats = sample_stats_from_ns([c["elapsed_ns"] for c in streaming_calls])

    # Exact integer nanosecond comparison for Step 9a trigger:
    # (streaming_median - stopped_median) > 5.0 ms  <=>  (2*s_med - 2*st_med) > 10_000_000 ns
    twice_delta_ns = int(streaming_stats["twice_median_ns"]) - int(stopped_stats["twice_median_ns"])
    trigger_threshold_ms = float(LIMITS["step_9a_trigger_ms"])
    twice_threshold_ns = int(round(trigger_threshold_ms * 2_000_000))
    step_9a = twice_delta_ns > twice_threshold_ns
    delta_ms = twice_delta_ns / 2e6

    summary = {
        "stopped": stopped_stats,
        "streaming": streaming_stats,
        "twice_median_delta_ns": twice_delta_ns,
        "median_delta_ms": delta_ms,
        "step_9a_trigger_threshold_ms": trigger_threshold_ms,
        "step_9a_triggered": step_9a,
        "streaming_frames_received": streaming_frames,
        "streaming_window_s": win_dur_s,
        "streaming_rate_hz": recomputed_rate,
        "restored_rate_hz": float(restored_rate),
    }
    return (
        True,
        f"rtt passed (stopped med={stopped_stats['median_ms']:.3f} ms / p95={stopped_stats['p95_ms']:.3f} ms; "
        f"streaming med={streaming_stats['median_ms']:.3f} ms / p95={streaming_stats['p95_ms']:.3f} ms "
        f"at {recomputed_rate:.1f} Hz; delta={delta_ms:.3f} ms; step_9a_triggered={step_9a})",
        False,
        summary,
    )


# --- Step 8 live rig stage execution ------------------------------------------


def _record_host_network(session: rig.Rig) -> dict:
    shell = session.cli.shell
    info: dict[str, object] = {
        "rmw_implementation": shell.env.get("RMW_IMPLEMENTATION", "default"),
        "ros_domain_id": shell.env.get("ROS_DOMAIN_ID", "unset"),
        "ros_automatic_discovery_range": shell.env.get(
            "ROS_AUTOMATIC_DISCOVERY_RANGE", "unset"
        ),
    }
    sb = sysctl_binary(shell.env)
    for key in ("net.core.rmem_max", "net.core.rmem_default"):
        if not sb:
            info[key] = None
            continue
        code, output, _ = shell.run([sb, "-n", key], 15)
        raw = output.strip().splitlines()[-1] if output.strip() else ""
        try:
            info[key] = int(raw) if code == 0 else None
        except ValueError:
            info[key] = raw
    session.facts["host_network"] = info
    session.record(
        "host-network",
        True,
        f"RMW={info['rmw_implementation']}, rmem_max={info.get('net.core.rmem_max')}, "
        f"rmem_default={info.get('net.core.rmem_default')}",
    )
    return info


def _verify_rate_30hz_or_fallback(session: rig.Rig, mode: str) -> None:
    """Verifies the probe itself restored 30.0 Hz; restores in safety fallback if not."""
    cli = session.cli
    target = float(LIMITS["profile_frame_rate_hz"])
    tol = float(LIMITS["float_tolerance"])
    if cli.streaming():
        session.fail(f"{mode}-probe-restored-rate", f"camera still streaming after {mode}", False)
    got = cli.get("AcquisitionFrameRate")
    if is_number(got) and abs(float(got) - target) <= tol:
        session.record(
            f"{mode}-probe-restored-rate",
            True,
            f"verified probe restored AcquisitionFrameRate={got}",
        )
        return
    # Safety fallback so camera returns to 30 Hz even as we fail the mode check.
    cli.set("AcquisitionFrameRate", target)
    session.fail(
        f"{mode}-probe-restored-rate",
        f"probe {mode} left AcquisitionFrameRate={got!r} instead of restoring {target} Hz",
        True,
    )


def _run_probe_mode(
    session: rig.Rig,
    probe_bin: Path,
    profile_yaml: Path,
    mode: str,
    attempt_id: str,
    timeout_s: float,
    validator: Callable[[object, str], tuple[bool, str, bool, dict]],
    extra_ros_params: list[str] | None = None,
    extra_cli_args: list[str] | None = None,
) -> dict:
    """Invokes camera_feed_probe and fails closed (repairable=False) on unknown failures."""
    json_path = session.log_dir / f"probe-{mode}.json"
    json_path.unlink(missing_ok=True)
    session.mark_mutated(f"probe:{mode}")
    argv = [
        str(probe_bin),
        "--mode",
        mode,
        "--attempt-id",
        attempt_id,
        "--output",
        str(json_path),
        *(extra_cli_args or []),
        "--ros-args",
        "--params-file",
        str(profile_yaml),
    ]
    for param in extra_ros_params or []:
        argv.extend(["-p", param])

    code, output, elapsed = session.cli.shell.run(argv, timeout_s, cwd=session.log_dir)
    (session.log_dir / f"probe-{mode}.log").write_text(output)

    if code != 0:
        # Fail closed by default: unknown nonzero exits, timeouts, or crashes
        # are NOT automatically repairable unless positive probe-error evidence exists.
        repairable = False
        detail = f"camera_feed_probe --mode {mode} exited {code} in {elapsed:.1f}s"
        if json_path.is_file():
            try:
                parsed = json.loads(json_path.read_text())
                if isinstance(parsed, dict):
                    if parsed.get("error"):
                        detail += f": {parsed['error']}"
                    if str(parsed.get("error_kind") or "").lower() == "probe":
                        repairable = True
            except json.JSONDecodeError:
                detail += " (corrupt JSON output)"
        session.fail(f"probe-{mode}", detail, repairable)

    if not json_path.is_file():
        session.fail(
            f"probe-{mode}",
            f"camera_feed_probe --mode {mode} exited 0 but wrote no {json_path.name}",
            True,
        )
    try:
        data = json.loads(json_path.read_text())
    except json.JSONDecodeError as error:
        session.fail(
            f"probe-{mode}",
            f"camera_feed_probe --mode {mode} wrote invalid JSON: {error}",
            True,
        )

    ok, detail, repairable, summary = validator(data, attempt_id)
    if not ok:
        session.fail(f"probe-{mode}", detail, repairable)
    session.record(f"probe-{mode}", True, detail)
    summary["json_file"] = json_path.name
    summary["elapsed_s"] = round(elapsed, 2)
    return summary


def rig_stage_run(run, session: rig.Rig, attempt_dir: Path, out_dir: Path) -> dict:
    """Runs Step 8 hardware validation: Part A controlled reopen + 5 probe modes."""
    attempt_id = f"{session.log_dir.name}-{int(time.time())}"
    session.facts["attempt_id"] = attempt_id
    _record_host_network(session)

    xml_path = (
        run.worktree
        / "install"
        / BRINGUP_PACKAGE
        / "share"
        / BRINGUP_PACKAGE
        / "config"
        / "camera_settings.xml"
    )
    profile_yaml = (
        run.worktree
        / "install"
        / BRINGUP_PACKAGE
        / "share"
        / BRINGUP_PACKAGE
        / "config"
        / "acquisition_profile.yaml"
    )
    probe_bin = run.worktree / "install" / PACKAGE / "lib" / PACKAGE / PROBE_EXEC
    if not probe_bin.is_file():
        session.fail("probe-binary", f"missing installed probe {probe_bin}", True)
    if not xml_path.is_file() or not profile_yaml.is_file():
        session.fail(
            "bringup-assets",
            f"missing installed bringup assets ({xml_path}, {profile_yaml})",
            False,
        )
    probe_sha = hashlib.sha256(probe_bin.read_bytes()).hexdigest()
    product_commit = run.repo.head()
    simulated = bool(run.settings.get("env_path_prepend") or run.settings.get("dryrun"))
    session.facts["provenance"] = {
        "product_commit": product_commit,
        "probe_sha256": probe_sha,
        "simulated": simulated,
    }

    # Verify BOTH the immutable original baseline AND fresh snapshot against
    # camera_settings.xml BEFORE launching driver_a.
    def check_extra_before_xml(rig_session: rig.Rig) -> None:
        orig_extra = (run.state.get("baseline") or {}).get("extra_features") or {}
        fresh_extra = (
            ((run.state.get("camera") or {}).get("fresh_baseline") or {}).get(
                "extra_features"
            )
            or orig_extra
        )
        ok_orig, det_orig, info_orig = check_xml_extra_features(orig_extra, xml_path)
        ok_fresh, det_fresh, info_fresh = check_xml_extra_features(fresh_extra, xml_path)
        rig_session.facts["xml_extra_check"] = {"original": info_orig, "fresh": info_fresh}
        if not ok_orig:
            rig_session.fail("xml-extra-features", det_orig, False)
        if not ok_fresh:
            rig_session.fail("xml-extra-features", det_fresh, False)
        rig_session.record("xml-extra-features", True, det_fresh)

    def step11_validator(
        rig_session: rig.Rig,
        writes: list[tuple[str, float]],
        readback: dict,
        profile: dict,
        loaded: bool,
    ) -> None:
        try:
            inc_info = rig_session.cli.float_increment_info("ExposureTime")
        except rig.CameraError as error:
            rig_session.facts["part_a_exposure_inc_error"] = str(error)
            inc_info = None
        ok, detail, details = validate_part_a_step11(writes, readback, profile, inc_info)
        rig_session.facts["part_a_step11"] = details
        if not ok:
            rig_session.fail("A11", detail, False)
        rig_session.record("A11", True, detail)

    pgid = rig.part_a(
        session,
        PART_A_WRITES,
        PROFILE,
        step11_validator=step11_validator,
        before_default_launch=check_extra_before_xml,
        bringup_repairable=False,
    )

    timeouts = (run.settings.get("camera") or {}).get("probe_timeouts_s") or {}
    mode_results: dict[str, dict] = {}
    ns = str((run.settings.get("camera") or {}).get("namespace", "/vimbax_camera"))
    try:
        # Mode 1: bringup (all 9 Part B steps) immediately after Part A reopen.
        mode_results["bringup"] = _run_probe_mode(
            session,
            probe_bin,
            profile_yaml,
            "bringup",
            attempt_id,
            float(timeouts.get("bringup", 60)),
            lambda d, aid: validate_bringup_json(
                d,
                aid,
                expected_settings_file=str(xml_path),
                camera_namespace=ns,
            ),
            extra_cli_args=["--expected-settings-file", str(xml_path)],
        )
        # Mode 2: feed (30 s at 30 Hz).
        mode_results["feed"] = _run_probe_mode(
            session,
            probe_bin,
            profile_yaml,
            "feed",
            attempt_id,
            float(timeouts.get("feed", 90)),
            validate_feed_json,
        )
        # Mode 3: load (30 s at 69.71556 Hz + 10 s at 30 Hz; probe restores 30 Hz).
        load_hz = float(LIMITS["load_rate_hz"])
        mode_results["load"] = _run_probe_mode(
            session,
            probe_bin,
            profile_yaml,
            "load",
            attempt_id,
            float(timeouts.get("load", 120)),
            validate_load_json,
            extra_ros_params=[f"profile.acquisition_frame_rate:={load_hz}"],
        )
        _verify_rate_30hz_or_fallback(session, "load")
        # Mode 4: get_image (10 cold + 10 warm at 30 Hz).
        mode_results["get_image"] = _run_probe_mode(
            session,
            probe_bin,
            profile_yaml,
            "get_image",
            attempt_id,
            float(timeouts.get("get_image", 90)),
            validate_get_image_json,
        )
        # Mode 5: rtt (50 stopped + 50 streaming at 69.7 Hz; probe restores 30 Hz).
        rtt_hz = float(LIMITS["rtt_streaming_rate_hz"])
        mode_results["rtt"] = _run_probe_mode(
            session,
            probe_bin,
            profile_yaml,
            "rtt",
            attempt_id,
            float(timeouts.get("rtt", 120)),
            validate_rtt_json,
            extra_ros_params=[f"profile.acquisition_frame_rate:={rtt_hz}"],
        )
        _verify_rate_30hz_or_fallback(session, "rtt")
    finally:
        session.driver.stop(pgid)
        session.record("rig-driver-stop", True, "stopped driver_b after hardware modes")

    session.facts["modes"] = mode_results
    return {
        "passed": True,
        "repairable": False,
        "detail": "all Step 8 hardware checks passed (Part A + bringup, feed, load, get_image, rtt)",
        "modes": mode_results,
        "host_network": session.facts.get("host_network"),
        "step_9a_triggered": mode_results["rtt"]["step_9a_triggered"],
        "provenance": session.facts["provenance"],
    }
