# ------------------------------------------------------------------------------
#  Filename: checks.py
#
#  Purpose:  Holds the exit checks of design step 6 (get_image) that the
#            harness core does not hold: the test environment, the 43 required
#            controller cases, the 20 required stress cases, the 28 earlier
#            cases of steps 2 to 4, the repeated runs of both controller
#            targets, the no-ROS check, the installed consumer, the narrow
#            CMake comment rule, the header scope (GetImageOptions and
#            get_image), the suppression rule, the new compiler warnings, and
#            the ThreadSanitizer and AddressSanitizer runs on both controller
#            targets.
#
#  Usage:    import checks
#
#  Copyright (C) 2026 Logan Kaising.  All rights reserved.
# ------------------------------------------------------------------------------

from __future__ import annotations

import json
import re
import shlex
import shutil
import subprocess
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from core import build
from core.build import Shell

# --- Configuration ------------------------------------------------------------

PACKAGE = "venimapping_camera"
PKG = f"src/{PACKAGE}"
INCLUDE = f"{PKG}/include/{PACKAGE}"
CMAKE = f"{PKG}/CMakeLists.txt"
LIBRARY = "venimapping_camera_acquisition"
TARGET = "test_acquisition_controller"
STRESS_TARGET = "test_acquisition_controller_stress"
CONTROLLER_TARGETS = [TARGET, STRESS_TARGET]
HEADER = f"{INCLUDE}/acquisition_controller.hpp"
CONSUMER = f"{PKG}/test/installed_consumer"
SUPPORT = f"{PKG}/src/acquisition_support"

STRESS_TEST = f"{PKG}/test/acquisition_controller_stress_test.cpp"
TEST_SUPPORT_HPP = f"{PKG}/test/controller_test_support.hpp"
TEST_SUPPORT_CPP = f"{PKG}/test/controller_test_support.cpp"

# The 12 files that step 6 agent tasks may write. All fakes stay read-only.
FILES = [
    HEADER,
    f"{PKG}/src/acquisition_controller.cpp",
    f"{SUPPORT}/stream_session.hpp",
    f"{SUPPORT}/stream_session.cpp",
    f"{SUPPORT}/lease_link.hpp",
    f"{SUPPORT}/lease_link.cpp",
    f"{PKG}/test/controller_leases_deadlines_test.cpp",
    f"{PKG}/test/controller_lifecycle_test.cpp",
    TEST_SUPPORT_HPP,
    TEST_SUPPORT_CPP,
    STRESS_TEST,
    CMAKE,
]
NEW_FILES: list[str] = []
# Files that the step 6 implementation must change. Support helpers, header/cpp
# siblings, and the CMakeLists.txt comment edit stay optional in changed_files
# while remaining in FILES.
CHANGED_FILES = [
    HEADER,
    f"{PKG}/src/acquisition_controller.cpp",
    f"{SUPPORT}/stream_session.cpp",
    f"{SUPPORT}/lease_link.hpp",
    f"{PKG}/test/controller_leases_deadlines_test.cpp",
    f"{PKG}/test/controller_lifecycle_test.cpp",
    STRESS_TEST,
]

# The 43 cases of design section 11 for steps 5 and 6 (33 step 5 + 10 new
# step 6; Controller.Busy adds the get_image check). test_acquisition_controller
# holds these and no other case.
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
        # Leases, get_image, and deadlines (4 step 5 + 8 new step 6)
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
        # Failure recovery (4, step 5)
        "StartFailReconciled",
        "FirstErrorMinus15",
        "WedgeOnStartTimeout",
        "WedgeOnStopFailure",
        # Lifecycle and ownership (13 step 5 + 2 new step 6)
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

# The 20 required stress cases (19 step 5 + 1 new step 6 race case).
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
    )
]

# The 28 cases of steps 2 to 4.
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
# build_and_test looks for these names in the test result files. gtest writes
# the suite names, not the target names, into its XML.
SUITES = [
    "AcquisitionError",
    "ImageFrame",
    "Fanout",
    "Adapter",
    "Controller",
    "ControllerStress",
]

# Per-sanitizer runtime options matching the step 5 quality gates.
SANITIZER_ENV = {
    "thread": {
        "TSAN_OPTIONS": "detect_deadlocks=1:second_deadlock_stack=1:halt_on_error=1",
    },
    "address": {
        "ASAN_OPTIONS": "detect_leaks=1:strict_string_checks=1",
    },
}

# Step 6 adds GetImageOptions and get_image to acquisition_controller.hpp.
GET_IMAGE_OPTIONS_RE = re.compile(r"\bstruct\s+GetImageOptions\b")
GET_IMAGE_METHOD_RE = re.compile(r"\bget_image\s*\(")
ARROW_GET_IMAGE_RE = re.compile(r"->\s*get_image\s*\(")
DOT_GET_IMAGE_RE = re.compile(r"\.\s*get_image\s*\(")
TEST_DEF_RE = re.compile(
    r"\bTEST(?:_F|_P)?\s*\(\s*(\w+)\s*,\s*(\w+)\s*\)\s*\{"
)
FUNC_HEAD_RE = re.compile(r"(?<![.\w>])(?:[A-Za-z_]\w*::)*([A-Za-z_]\w*)\s*\(")
FUNC_TAIL_RE = re.compile(
    r"\s*(?:(?:const|volatile|noexcept(?:\s*\([^)]*\))?|override|final)\s*)*"
    r"(?:->\s*[^{;]+?)?\s*\{"
)
CONTAINER_RE = re.compile(r"\b(?:namespace|struct|class)\b[^{;]*\{")
CPP_KEYWORDS = {
    "if",
    "for",
    "while",
    "switch",
    "catch",
    "sizeof",
    "decltype",
    "alignof",
    "static_assert",
    "return",
    "else",
    "do",
    "namespace",
    "struct",
    "class",
    "enum",
    "template",
}

# The only CMakeLists.txt line step 6 may edit (removing the fixed "33" count).
CMAKE_COUNT_COMMENT_MARKER = "33 design cases"

# Lines that turn off a check of the compiler, clang-tidy, or gtest.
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

# The no-ROS check configures the package in a scratch folder. CMake includes
# this file after project(). The deferred call runs after the whole
# CMakeLists.txt, so it reads LINK_LIBRARIES as the configure step leaves it.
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
    settings: dict
    ros_env: Callable[[], dict[str, str]]
    install: Path
    guard: Callable[[], str] | None = None
    prefix: list[str] = field(default_factory=list)
    facts: dict = field(default_factory=dict)


# --- Helpers ------------------------------------------------------------------


def missing_tools(env: dict[str, str], names: list[str]) -> list[str]:
    return [n for n in names if not shutil.which(n, path=env.get("PATH"))]


def git(ctx: Context, *args: str) -> tuple[int, str]:
    result = subprocess.run(
        ["git", *args],
        cwd=ctx.worktree,
        capture_output=True,
        text=True,
        stdin=subprocess.DEVNULL,
    )
    return result.returncode, result.stdout + result.stderr


def keep_results(
    ctx: Context, build_base: Path, targets: list[str], folder: str = "gtest"
) -> None:
    """Copies the gtest XML and output of each target to the stage logs."""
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


def worktree_cases(ctx: Context) -> dict[str, dict[str, str]]:
    """Returns the case results of each target from the colcon test."""
    if "cases" not in ctx.facts:
        results = ctx.worktree / "build" / PACKAGE / "test_results" / PACKAGE
        ctx.facts["cases"] = {
            target: build.gtest_results(results / f"{target}.gtest.xml", PACKAGE)
            for target in TARGETS
        }
        keep_results(ctx, ctx.worktree / "build", TARGETS)
    return ctx.facts["cases"]


def no_result(cases: dict[str, str]) -> tuple[list[str], str]:
    """Splits off the case that ament writes before a test target runs."""
    found = sorted(n for n in cases if n.endswith(".missing_result"))
    note = (
        "; the target wrote no gtest result, so ament recorded " + ", ".join(found)
        if found
        else ""
    )
    return found, note


def timeout_note(timeouts: list[str], targets: list[str]) -> str:
    """Names each ctest timeout in targets, so that a repair can see it."""
    hit = [target for target in targets if target in timeouts]
    if not hit:
        return ""
    return (
        f"; ctest stopped {', '.join(hit)} at its timeout, so the target wrote "
        f"no gtest XML"
    )


def describe(warnings: list[dict], limit: int = 8) -> str:
    text = "; ".join(
        f"{w['file']}:{w['line']} {w['flag']} {w['text']}" for w in warnings[:limit]
    )
    more = len(warnings) - limit
    return text + (f"; and {more} more" if more > 0 else "")


def strip_comments(text: str) -> str:
    """Returns C++ text without comments and string literals."""
    pattern = re.compile(
        r'//[^\n]*|/\*.*?\*/|"(?:\\.|[^"\\\n])*"|' + r"'(?:\\.|[^'\\\n])*'",
        re.DOTALL,
    )
    return pattern.sub(lambda m: "\n" * m.group(0).count("\n"), text)


def match_delim(text: str, open_index: int, left: str, right: str) -> int:
    """Returns the index of the matching closing delimiter, or -1."""
    depth = 0
    for idx in range(open_index, len(text)):
        ch = text[idx]
        if ch == left:
            depth += 1
        elif ch == right:
            depth -= 1
            if depth == 0:
                return idx
    return -1


def index_cpp_definitions(
    code: str,
) -> tuple[dict[tuple[str, str], str], dict[str, list[str]]]:
    """Extracts gtest bodies and non-test function/method bodies from stripped C++."""
    tests: dict[tuple[str, str], str] = {}
    helpers: dict[str, list[str]] = {}
    pos, size = 0, len(code)
    while pos < size:
        test_match = TEST_DEF_RE.search(code, pos)
        container_match = CONTAINER_RE.search(code, pos)
        func_match = FUNC_HEAD_RE.search(code, pos)
        candidates = [
            (m.start(), kind, m)
            for kind, m in (
                ("test", test_match),
                ("container", container_match),
                ("func", func_match),
            )
            if m is not None
        ]
        if not candidates:
            break
        candidates.sort(key=lambda item: item[0])
        _, kind, match = candidates[0]
        if kind == "container":
            # Enter namespace/struct/class bodies so nested definitions are indexed.
            pos = match.end()
            continue
        if kind == "test":
            open_idx = match.end() - 1
            close_idx = match_delim(code, open_idx, "{", "}")
            if close_idx < 0:
                break
            tests[(match.group(1), match.group(2))] = code[open_idx + 1 : close_idx]
            pos = close_idx + 1
            continue
        name = match.group(1)
        close_paren = match_delim(code, match.end() - 1, "(", ")")
        if close_paren < 0:
            break
        tail = FUNC_TAIL_RE.match(code, close_paren + 1)
        if name in CPP_KEYWORDS or tail is None:
            pos = match.end()
            continue
        open_brace = tail.end() - 1
        close_brace = match_delim(code, open_brace, "{", "}")
        if close_brace < 0:
            break
        helpers.setdefault(name, []).append(code[open_brace + 1 : close_brace])
        pos = close_brace + 1
    return tests, helpers


def chaos_get_image_problems(
    stress_text: str,
    support_hpp_text: str = "",
    support_cpp_text: str = "",
) -> list[str]:
    """Verifies that ControllerStress.RandomizedChaos (directly or through
    helpers reachable from it) actually calls get_image."""
    stress_code = strip_comments(stress_text)
    tests, helpers = index_cpp_definitions(stress_code)
    chaos_body = tests.get(("ControllerStress", "RandomizedChaos"))
    if chaos_body is None:
        return [
            f"{STRESS_TEST} has no TEST(ControllerStress, RandomizedChaos) definition"
        ]
    for support_text in (support_hpp_text, support_cpp_text):
        if support_text:
            _, extra = index_cpp_definitions(strip_comments(support_text))
            for name, bodies in extra.items():
                helpers.setdefault(name, []).extend(bodies)

    visited: set[str] = set()
    worklist: list[str] = [chaos_body]
    while worklist:
        body = worklist.pop()
        if ARROW_GET_IMAGE_RE.search(body):
            return []
        if DOT_GET_IMAGE_RE.search(body):
            # If a wrapper named get_image (e.g. Rig::get_image) exists in helpers,
            # trace into it so it must reach controller->get_image; otherwise a direct
            # AcquisitionController& .get_image(...) call satisfies the check.
            if "get_image" not in helpers:
                return []
        for ident in set(re.findall(r"\b[A-Za-z_]\w*\b", body)):
            if ident in helpers and ident not in visited:
                visited.add(ident)
                worklist.extend(helpers[ident])
    return [
        f"ControllerStress.RandomizedChaos in {STRESS_TEST} does not call "
        f"get_image (directly or via reachable helpers)"
    ]


# --- CMake reading ------------------------------------------------------------


def labels(text: str) -> list[tuple[int, str]]:
    """Returns the labeled block lines, like # --- name ---, with lines."""
    found = []
    for number, line in enumerate(text.splitlines(), 1):
        match = re.match(r"\s*#\s*---\s*(\S+)", line)
        if match and re.search(r"[A-Za-z]", match.group(1)):
            found.append((number, match.group(1)))
    return found


def block_range(text: str) -> tuple[int, int] | None:
    """Returns the first and the last line of the acquisition block, or None."""
    found = labels(text)
    start = next((n for n, name in found if name == LIBRARY), None)
    if start is None:
        return None
    end = next((n for n, _ in found if n > start), 10**9)
    return start, end - 1


def cmake_step6_problems(base_text: str, text: str) -> list[str]:
    """Allows no change to CMakeLists.txt except removing the fixed '33' count
    from the '33 design cases' comment line."""
    if text == base_text:
        return []
    base_lines = base_text.splitlines()
    now_lines = text.splitlines()
    if len(now_lines) != len(base_lines):
        return [
            f"{CMAKE} changed line count ({len(base_lines)} to {len(now_lines)}); "
            f"step 6 may only remove the '33' count from the '33 design cases' comment"
        ]
    problems = []
    for number, (old, new) in enumerate(zip(base_lines, now_lines, strict=True), 1):
        if old == new:
            continue
        if CMAKE_COUNT_COMMENT_MARKER not in old or not old.lstrip().startswith("#"):
            problems.append(
                f"{CMAKE}:{number} changed a disallowed line: {old.strip()[:80]} -> "
                f"{new.strip()[:80]}"
            )
            continue
        allowed = {
            old.replace("33 ", "", 1),
            old.replace("the 33 ", "", 1),
        }
        if new not in allowed:
            problems.append(
                f"{CMAKE}:{number} changed the comment beyond removing the '33' "
                f"count: {new.strip()[:100]}"
            )
    if not problems and text.endswith("\n") != base_text.endswith("\n"):
        problems.append(f"{CMAKE} changed its trailing newline")
    return problems


# --- The no-ROS reading -------------------------------------------------------


def include_paths(entry: dict) -> list[str]:
    """Returns the include directories of one compile_commands.json entry."""
    args = entry.get("arguments") or shlex.split(entry.get("command", ""))
    found, index = [], 0
    while index < len(args):
        arg = args[index]
        for flag in INCLUDE_FLAGS:
            if arg == flag and index + 1 < len(args):
                found.append(args[index + 1])
                index += 1
                break
            if arg.startswith(flag) and len(arg) > len(flag):
                found.append(arg[len(flag) :])
                break
        index += 1
    return found


def ros_prefixes(env: dict[str, str], worktree: Path | None = None) -> list[str]:
    """Returns the ROS install prefixes of the environment, excluding any
    overlay path inside worktree."""
    root = worktree.resolve() if worktree is not None else None
    prefixes = []
    for prefix in env.get("AMENT_PREFIX_PATH", "").split(":"):
        if not prefix:
            continue
        if root is not None and Path(prefix).resolve().is_relative_to(root):
            continue
        prefixes.append(prefix)
    return [*prefixes, "/opt/ros/"]


def ros_include_paths(entries: list[dict], prefixes: list[str]) -> list[str]:
    """Returns the include directories under a ROS prefix."""
    normalized = [
        {p.rstrip("/"), str(Path(p).resolve()).rstrip("/")}
        for p in prefixes
        if p.rstrip("/")
    ]
    all_prefixes = [item for group in normalized for item in group]
    found = []
    for entry in entries:
        for path in include_paths(entry):
            candidate = Path(entry.get("directory", "/"), path)
            resolved = str(candidate.resolve())
            raw = str(candidate)
            if (
                any(
                    val == p or val.startswith(p + "/")
                    for p in all_prefixes
                    for val in (resolved, raw)
                )
                and resolved not in found
            ):
                found.append(resolved)
    return found


def traced_reads(
    trace: Path, cmake: Path, block: tuple[int, int] | None
) -> list[str]:
    """Returns the traced commands in the acquisition block that read the
    LINK_LIBRARIES property of the acquisition target."""
    if block is None or not trace.is_file():
        return []
    target = cmake.resolve()
    found = []
    for line in trace.read_text(errors="replace").splitlines():
        try:
            item = json.loads(line)
        except json.JSONDecodeError:
            continue
        args = item.get("args") or []
        traced_file = item.get("file", "")
        if not traced_file:
            continue
        same = Path(traced_file) == cmake or Path(traced_file).resolve() == target
        if (
            same
            and block[0] < int(item.get("line", 0)) <= block[1]
            and LIBRARY in args
            and "LINK_LIBRARIES" in args
        ):
            found.append(f"line {item['line']}: {item.get('cmd')}({' '.join(args)})")
    return found


# --- Exit checks --------------------------------------------------------------


def check_test_env(ctx: Context) -> tuple:
    """The test domain and discovery range are set to isolate tests."""
    env = ctx.shell.env
    wanted = {k: str(v) for k, v in (ctx.settings.get("test_env") or {}).items()}
    domain = env.get("ROS_DOMAIN_ID", "")
    seen = (
        f"ROS_DOMAIN_ID={domain or 'unset'}, "
        f"ROS_AUTOMATIC_DISCOVERY_RANGE="
        f"{env.get('ROS_AUTOMATIC_DISCOVERY_RANGE', 'unset')}"
    )
    problems = []
    if not domain.isdigit() or int(domain) == 0:
        problems.append("ROS_DOMAIN_ID must be a number other than 0")
    if env.get("ROS_AUTOMATIC_DISCOVERY_RANGE") != DISCOVERY_RANGE:
        problems.append(f"ROS_AUTOMATIC_DISCOVERY_RANGE must be {DISCOVERY_RANGE}")
    if any(env.get(k) != v for k, v in wanted.items()) or set(wanted) != {
        "ROS_DOMAIN_ID",
        "ROS_AUTOMATIC_DISCOVERY_RANGE",
    }:
        problems.append(
            f"the stage environment does not match test_env {wanted} in settings.json"
        )
    if problems:
        return (
            False,
            f"the test environment is wrong ({seen}): " + "; ".join(problems),
            False,
        )
    return True, f"the tests run with {seen}"


def check_controller_cases(ctx: Context) -> tuple:
    """Design step 6 exit check 1 and 2: the exact 43 Controller cases, and no
    other case."""
    cases = worktree_cases(ctx)[TARGET]
    passed, detail = build.case_check(cases, CONTROLLER_CASES)
    pseudo, note = no_result(cases)
    extra = sorted(set(cases) - set(CONTROLLER_CASES) - set(pseudo))
    if extra:
        passed = False
        detail += (
            f"; {TARGET} has cases that the design does not name for step 6: "
            + ", ".join(f"{n} {cases[n]}" for n in extra)
        )
    if not passed:
        detail += note + timeout_note(ctx.facts.get("timeouts", []), [TARGET])
    return passed, detail


def check_stress_cases(ctx: Context) -> tuple:
    """Design step 6 exit check 3: the 20 required ControllerStress cases pass,
    and no additional stress case fails or skips."""
    cases = worktree_cases(ctx)[STRESS_TARGET]
    passed, detail = build.case_check(cases, STRESS_CASES)
    pseudo, note = no_result(cases)
    others = {
        n: s
        for n, s in cases.items()
        if n not in STRESS_CASES and n not in pseudo and s != "passed"
    }
    if others:
        passed = False
        detail += "; other stress cases did not pass: " + ", ".join(
            f"{n} {s}" for n, s in sorted(others.items())
        )
    if not passed:
        detail += note + timeout_note(ctx.facts.get("timeouts", []), [STRESS_TARGET])
    return passed, detail


def check_chaos_get_image(ctx: Context) -> tuple:
    """Design step 6 exit check 3: ControllerStress.RandomizedChaos actually
    calls get_image (directly or via reachable helpers)."""
    stress_path = ctx.worktree / STRESS_TEST
    if not stress_path.is_file():
        return False, f"{STRESS_TEST} is missing"
    support_hpp = ctx.worktree / TEST_SUPPORT_HPP
    support_cpp = ctx.worktree / TEST_SUPPORT_CPP
    problems = chaos_get_image_problems(
        stress_path.read_text(errors="replace"),
        support_hpp.read_text(errors="replace") if support_hpp.is_file() else "",
        support_cpp.read_text(errors="replace") if support_cpp.is_file() else "",
    )
    if problems:
        return False, "; ".join(problems)
    return True, f"ControllerStress.RandomizedChaos in {STRESS_TEST} calls get_image"


def check_earlier_cases(ctx: Context) -> tuple:
    """Regression: the 28 cases of steps 2 to 4 still pass."""
    found = worktree_cases(ctx)
    cases = {
        name: state
        for target in EARLIER_CASES
        for name, state in found[target].items()
    }
    required = [n for names in EARLIER_CASES.values() for n in names]
    passed, detail = build.case_check(cases, required)
    if not passed:
        detail += timeout_note(ctx.facts.get("timeouts", []), list(EARLIER_CASES))
    return passed, detail


def check_repeat(ctx: Context) -> tuple:
    """Design step 6 exit check 4: both controller targets pass the configured
    number of runs in a row, each read from its own gtest XML."""
    runs = int(ctx.settings["test_repeat_runs"])
    results: dict[str, dict] = {}
    passed_details: list[str] = []
    problems: list[str] = []
    for target in CONTROLLER_TARGETS:
        result = build.repeat_test(
            ctx.shell,
            ctx.colcon,
            ctx.worktree,
            PACKAGE,
            target,
            runs,
            CASES[target],
            ctx.timeout_s,
            ctx.log_dir / "repeat" / target,
            ctx.guard,
        )
        results[target] = result
        if result["guard"]:
            ctx.facts["repeat"] = results
            return False, f"{target}: {result['guard']}", False
        if result["passed"]:
            passed_details.append(
                f"{target} passed {runs} runs in a row (XML in repeat/{target}/)"
            )
        else:
            bad = ", ".join(f"{n} {s}" for n, s in result["failed_cases"].items())
            last = result["runs"][-1] if result["runs"] else {}
            problems.append(
                f"{target} failed in run {result['failed_run']} of {runs} "
                f"(exit {last.get('exit')}): {bad or 'no case result'}"
                + timeout_note(last.get("timeouts", []), [target])
            )
    ctx.facts["repeat"] = results
    if problems:
        return False, "; ".join(problems)
    return True, "; ".join(passed_details)


def check_no_ros(ctx: Context) -> tuple:
    """Regression: the configure-time check ran, the acquisition target links
    no rclcpp, and its compile commands have no ROS include path."""
    env = ctx.shell.env
    if missing_tools(env, ["cmake"]):
        return False, "missing tool on PATH: cmake", False
    folder = ctx.run_dir / "no-ros"
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    inject, dump = folder / "link_dump.cmake", folder / "link-libraries.txt"
    trace, cmake = folder / "trace.json", ctx.worktree / CMAKE
    inject.write_text(LINK_DUMP)
    code, output, _ = ctx.shell.run(
        [
            "cmake",
            "-S",
            str(ctx.worktree / PKG),
            "-B",
            str(folder / "b"),
            *build.colcon_cmake_args(env),
            "-DCMAKE_EXPORT_COMPILE_COMMANDS=ON",
            f"-DCMAKE_PROJECT_INCLUDE={inject}",
            f"-DHARNESS_LINK_DUMP={dump}",
            f"--trace-source={cmake}",
            "--trace-expand",
            "--trace-format=json-v1",
            f"--trace-redirect={trace}",
        ],
        ctx.timeout_s,
        cwd=folder,
    )
    text = cmake.read_text(errors="replace") if cmake.is_file() else ""
    reads = traced_reads(trace, cmake, block_range(text))
    ctx.facts["no_ros"] = {"configure_exit": code, "reads": reads}
    if code != 0:
        return False, (
            f"the scratch configure of {PKG} ended with exit {code}: "
            + " | ".join(build.cmake_errors(output))[:500]
            + (
                "; the configure-time check read LINK_LIBRARIES of the acquisition "
                "target"
                if reads
                else ""
            )
        )
    problems = []
    if not reads:
        problems.append(
            f"the configure step ran no command in the {LIBRARY} block that reads "
            f"the LINK_LIBRARIES property of {LIBRARY}"
        )
    libs = dump.read_text().strip() if dump.is_file() else "NO-DUMP"
    items = (
        [] if libs in ("NO-TARGET", "NO-DUMP") else [i for i in libs.split(";") if i]
    )
    ctx.facts["no_ros"]["link_libraries"] = items
    if libs in ("NO-TARGET", "NO-DUMP"):
        problems.append(f"the configure step has no target {LIBRARY}")
    elif any("rclcpp" in item for item in items):
        problems.append(f"LINK_LIBRARIES of {LIBRARY} is {libs}, with rclcpp")
    commands = folder / "b" / "compile_commands.json"
    entries = json.loads(commands.read_text()) if commands.is_file() else []
    own = [
        e
        for e in entries
        if f"CMakeFiles/{LIBRARY}.dir/"
        in e.get("output", "")
        + e.get("command", "")
        + " ".join(e.get("arguments", []))
    ]
    ros = ros_include_paths(own, ros_prefixes(env, ctx.worktree))
    ctx.facts["no_ros"]["ros_includes"] = ros
    if not own:
        problems.append(f"compile_commands.json has no entry of {LIBRARY}")
    elif ros:
        problems.append(
            f"the compile commands of {LIBRARY} have ROS include paths: "
            f"{', '.join(ros[:4])}"
        )
    if problems:
        return False, "; ".join(problems)
    return True, (
        f"the configure-time check ran ({reads[0]}); LINK_LIBRARIES of {LIBRARY} "
        f"is {libs}; the {len(own)} compile commands of {LIBRARY} have no ROS "
        f"include path"
    )


def check_consumer(ctx: Context) -> tuple:
    """Regression: with install/setup.bash sourced, test/installed_consumer
    configures and builds into a scratch folder with no undefined symbol."""
    shell = Shell(ctx.ros_env(), ctx.log_dir, ctx.shell.transcript)
    if missing_tools(shell.env, ["cmake", "bash"]):
        return False, "missing tool on PATH: cmake", False
    setup = ctx.install / "setup.bash"
    if not setup.is_file():
        return False, f"{setup} is missing after the build"
    result = build.installed_consumer(
        shell,
        ctx.worktree / CONSUMER,
        ctx.run_dir / "consumer",
        setup,
        ctx.timeout_s,
    )
    ctx.facts["consumer"] = result
    if result["configure_exit"] != 0:
        return False, (
            f"the configure of {CONSUMER} with {setup.name} sourced ended "
            f"with exit {result['configure_exit']}: "
            f"{' | '.join(result['errors'][:3])[:500]}"
        )
    if result["build_exit"] != 0 or result["undefined"]:
        return False, (
            f"the build of {CONSUMER} ended with exit {result['build_exit']}: "
            f"{' | '.join(result['undefined'] or result['errors'])[:500]}"
        )
    return True, (
        f"{CONSUMER} configured and built in the scratch folder consumer/ of "
        f"the run folder with no undefined symbol"
    )


def check_cmake(ctx: Context) -> tuple:
    """Scope guard: CMakeLists.txt is unchanged or only removes the fixed '33'
    count from the '33 design cases' comment."""
    code, base_text = git(ctx, "show", f"{ctx.base}:{CMAKE}")
    if code != 0:
        return False, f"git show of {CMAKE} failed", False
    now_path = ctx.worktree / CMAKE
    if not now_path.is_file():
        return False, f"{CMAKE} is missing"
    problems = cmake_step6_problems(base_text, now_path.read_text())
    if problems:
        return False, "; ".join(problems)
    changed = now_path.read_text() != base_text
    if changed:
        return True, (
            f"{CMAKE} only removed the fixed '33' count from the design cases comment"
        )
    return True, f"{CMAKE} matches the run base"


def check_header_scope(ctx: Context) -> tuple:
    """Design section 13, step 6: the header declares GetImageOptions and
    get_image."""
    path = ctx.worktree / HEADER
    if not path.is_file():
        return False, f"{HEADER} is missing"
    code = strip_comments(path.read_text(errors="replace"))
    missing = []
    if not GET_IMAGE_OPTIONS_RE.search(code):
        missing.append("struct GetImageOptions")
    if not GET_IMAGE_METHOD_RE.search(code):
        missing.append("get_image(")
    if missing:
        return False, (
            f"{HEADER} is missing step 6 declarations outside comments: "
            f"{', '.join(missing)}"
        )
    return True, f"{HEADER} declares GetImageOptions and get_image"


def check_suppression(ctx: Context) -> tuple:
    """Scope guard: no writable file turns off a warning or a test."""
    found = []
    for rel in FILES:
        path = ctx.worktree / rel
        text = path.read_text(errors="replace") if path.is_file() else ""
        for number, line in enumerate(text.splitlines(), 1):
            for pattern, what in SUPPRESSIONS:
                if pattern.search(line):
                    found.append(f"{rel}:{number} {what}: {line.strip()[:80]}")
    if found:
        return False, f"suppressions in step 6 files: {'; '.join(found[:6])}"
    return True, (
        "the step 6 files have no NOLINT, no warning pragma, and no disabled or "
        "skipped test"
    )


def check_warnings(ctx: Context) -> tuple:
    """No compiler warning that the run base does not have."""
    found = build.warning_build(
        ctx.shell,
        ctx.colcon,
        ctx.worktree,
        ctx.run_dir / "warnings",
        PACKAGE,
        ctx.timeout_s,
    )
    ctx.facts["warnings"] = found
    if found["exit"] != 0:
        return False, f"the full warning build ended with exit {found['exit']}"
    new = build.new_warnings(ctx.baseline, found["warnings"])
    ctx.facts["new_warnings"] = new
    if new:
        return False, f"new compiler warnings ({len(new)}): {describe(new)}"
    return True, (
        f"no new warning: {len(found['warnings'])} in the package files, "
        f"{len(ctx.baseline)} at the run base"
    )


def sanitizer_shell(ctx: Context, sanitizer: str) -> Shell:
    """Returns a Shell with per-sanitizer runtime options applied cleanly."""
    env = dict(ctx.shell.env)
    env.pop("TSAN_OPTIONS", None)
    env.pop("ASAN_OPTIONS", None)
    env.update(SANITIZER_ENV.get(sanitizer, {}))
    return Shell(env, ctx.shell.cwd, ctx.shell.transcript)


def sanitizer_check(
    ctx: Context, check_id: str, sanitizer: str, runtime: str
) -> tuple:
    """Design step 6 exit check 4: both controller targets pass under one
    sanitizer with no sanitizer report."""
    missing = missing_tools(ctx.shell.env, [ctx.prefix[0], ctx.colcon[0]])
    if missing:
        return False, f"missing tool on PATH: {', '.join(missing)}", False
    folder = ctx.run_dir / f"sanitize-{sanitizer}"
    result = build.sanitizer_test(
        sanitizer_shell(ctx, sanitizer),
        ctx.colcon,
        ctx.worktree,
        folder,
        PACKAGE,
        sanitizer,
        CONTROLLER_TARGETS,
        ctx.prefix,
        ctx.timeout_s,
    )
    ctx.facts[check_id] = result
    keep_results(ctx, folder / "b", CONTROLLER_TARGETS, f"gtest-{sanitizer}")
    if result["build_exit"] != 0:
        return False, f"the {runtime} build ended with exit {result['build_exit']}"
    if result["fatal"]:
        return False, f"the {runtime} run cannot start: {result['fatal'][0]}", False
    passed, detail = build.case_check(result["cases"], SANITIZE_CASES)
    pseudo, note = no_result(result["cases"])
    others = {
        n: s
        for n, s in result["cases"].items()
        if n not in SANITIZE_CASES and n not in pseudo and s != "passed"
    }
    if others:
        passed = False
        detail += "; other cases did not pass: " + ", ".join(
            f"{n} {s}" for n, s in sorted(others.items())
        )
    reports = result["reports"]
    if reports:
        passed = False
        detail = (
            f"{runtime} reports in "
            + ", ".join(f"{case} ({lines[0]})" for case, lines in reports.items())
            + f"; gtest results: {detail}"
        )
    elif passed and result["test_exit"] != 0:
        passed = False
        detail = (
            f"colcon test ended with exit {result['test_exit']} with no "
            f"{runtime} report; {detail}"
        )
    elif passed:
        detail = f"{detail} under {runtime}, with no report"
    if not passed:
        detail += note + timeout_note(result.get("timeouts", []), CONTROLLER_TARGETS)
    return passed, detail


def check_tsan(ctx: Context) -> tuple:
    return sanitizer_check(ctx, "tsan", "thread", "ThreadSanitizer")


def check_asan(ctx: Context) -> tuple:
    return sanitizer_check(ctx, "asan", "address", "AddressSanitizer")


TEST_ENV_CHECK = ("test-env", check_test_env, False)
BUILD_CHECKS = [
    ("controller-cases", check_controller_cases, True),
    ("stress-cases", check_stress_cases, True),
    ("chaos-get-image", check_chaos_get_image, True),
    ("earlier-cases", check_earlier_cases, True),
    ("repeat", check_repeat, True),
    ("no-ros", check_no_ros, True),
    ("consumer", check_consumer, True),
    ("cmake", check_cmake, True),
    ("header-scope", check_header_scope, True),
    ("suppression", check_suppression, True),
    ("warnings", check_warnings, True),
]
# These need no package build, so they also run after a failed build.
SOURCE_CHECKS = {"chaos-get-image", "no-ros", "cmake", "header-scope", "suppression"}
SANITIZE_CHECKS = [("tsan", check_tsan, True), ("asan", check_asan, True)]
EXIT_CHECKS = [TEST_ENV_CHECK, *BUILD_CHECKS, *SANITIZE_CHECKS]


def run_checks(
    ctx: Context, entries: list, checks: list[dict], only: set[str] | None = None
) -> None:
    """Runs each entry and appends its result to checks."""
    for check_id, function, repairable in entries:
        if only is not None and check_id not in only:
            continue
        found = function(ctx)
        passed, detail = found[0], found[1]
        flag = found[2] if len(found) > 2 else repairable
        checks.append(
            {"id": check_id, "passed": passed, "detail": detail, "repairable": flag}
        )
        ctx.shell.note(
            f"# check {check_id}: {'PASS' if passed else 'FAIL'} {detail}"
        )
