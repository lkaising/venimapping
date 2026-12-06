# ------------------------------------------------------------------------------
#  Filename: checks.py
#
#  Purpose:  Holds the exit checks of design step 5, the controller core and
#            fakes, that the harness core does not hold: the test
#            environment, the required controller cases, the repeated
#            controller runs, the earlier cases of steps 2 to 4, the no-ROS
#            check, the installed consumer, the CMake layout rules, the
#            header scope, the suppression rule, the new compiler warnings,
#            and the ThreadSanitizer and AddressSanitizer runs.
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
HEADER = f"{INCLUDE}/acquisition_controller.hpp"
CONSUMER = f"{PKG}/test/installed_consumer"
SUPPORT = f"{PKG}/src/acquisition_support"
FAKES = f"{PKG}/test/fakes"

# Design section 13, step 5 files.
NEW_FILES = [
    HEADER,
    f"{PKG}/src/acquisition_controller.cpp",
    f"{SUPPORT}/lease_link.hpp",
    f"{SUPPORT}/controller_test_access.hpp",
    f"{SUPPORT}/profile_readback.hpp",
    f"{SUPPORT}/profile_readback.cpp",
    f"{SUPPORT}/stream_formats.hpp",
    f"{FAKES}/fake_frame_source.hpp",
    f"{FAKES}/fake_frame_source.cpp",
    f"{FAKES}/fake_camera_gateway.hpp",
    f"{FAKES}/fake_camera_gateway.cpp",
    f"{PKG}/test/acquisition_controller_test.cpp",
    f"{CONSUMER}/CMakeLists.txt",
    f"{CONSUMER}/main.cpp",
]
CHANGED_FILES = [CMAKE]
FILES = CHANGED_FILES + NEW_FILES

# The step 5 cases of design section 11, "Tier 1: AcquisitionController",
# in the order of the step 5 exit check of section 13. The target holds
# these and no other case.
CONTROLLER_CASES = [f"Controller.{name}" for name in (
    "ColdFeedOrder", "SelectorBeforeMode", "RemoteDeviceModule",
    "KeepsFramesBeforeReply", "MatchTimeout", "FormatRefusal",
    "FormatCorrectionBits", "WriteNeedsConfirmedStop", "CorrectiveWriteOrder",
    "WriteErrorReadbackDecides", "ProfileMismatch", "FloatTolerance",
    "Busy", "FeedOpenDeadline", "ExpiredDuringReadback", "ExpiredBeforeStart",
    "StartFailReconciled", "FirstErrorMinus15", "WedgeOnStartTimeout",
    "WedgeOnStopFailure",
    "QueuedBeforeStart", "InitFailure", "ShutdownFromInit",
    "ShutdownBeforeStart", "StartShutdownOverlap", "InitFailureWithShutdown",
    "ShutdownFromInitWithWaiter", "ShutdownJoinedBeforeStartReads",
    "Shutdown", "DestroyWithPendingRequest", "FeedOutlivesController",
    "FeedDestroyDuringShutdown", "FeedMoveAssignIntoLive")]

# The 28 cases of steps 2 to 4: the 19 of image-acquisition-step-2-3/checks.py
# and the 9 Adapter cases of image-acquisition-step-4/checks.py.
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
CASES = {**EARLIER_CASES, TARGET: CONTROLLER_CASES}
TARGETS = list(CASES)
# build_and_test looks for these names in the test result files. gtest
# writes the suite names, not the target names, into its XML.
SUITES = ["AcquisitionError", "ImageFrame", "Fanout", "Adapter", "Controller"]

# Design section 12: the acquisition library links only the two ROS-free API
# targets.
API_TARGETS = {"venimapping_camera_gateway_api", "venimapping_camera_frame_api"}
LINK_KEYWORDS = {"PUBLIC", "PRIVATE", "INTERFACE"}
SHARED_INSTALL = ("venimapping_camera_gateway_api",
                  "venimapping_camera_vimbax_gateway")

# Design section 13, step 5: "In this step, the header has no get_image and
# no GetImageOptions."
STEP6_NAMES = re.compile(r"\b(get_image|GetImageOptions)\b")

# Lines that turn off a check of the compiler, clang-tidy, or gtest.
SUPPRESSIONS = [
    (re.compile(r"NOLINT"), "NOLINT"),
    (re.compile(r"#\s*pragma\s+(?:GCC|clang)\s+diagnostic\s+ignored"),
     "a pragma that turns off a warning"),
    (re.compile(r"_Pragma\s*\(\s*\"(?:GCC|clang)\s+diagnostic\s+ignored"),
     "a pragma that turns off a warning"),
    (re.compile(r"#\s*pragma\s+warning"), "a pragma that turns off a warning"),
    (re.compile(r"DISABLED_"), "a disabled test"),
    (re.compile(r"GTEST_SKIP"), "a skipped test"),
]

# The test environment of step 4, which still applies: colcon test also runs
# test_vimbax_frame_source, which makes ROS nodes.
DISCOVERY_RANGE = "LOCALHOST"

# The no-ROS check configures the package in a scratch folder. CMake
# includes this file after project(). The deferred call runs after the
# whole CMakeLists.txt, so it reads LINK_LIBRARIES as the configure step
# leaves it.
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
    # Returns the ROS environment after the build, with the overlay of the
    # install base.
    ros_env: Callable[[], dict[str, str]]
    # The install base of the colcon build.
    install: Path
    # Returns a problem when a driver process runs, or "".
    guard: Callable[[], str] | None = None
    # The command prefix of the sanitizer test runs.
    prefix: list[str] = field(default_factory=list)
    facts: dict = field(default_factory=dict)


# --- Helpers ------------------------------------------------------------------


def missing_tools(env: dict[str, str], names: list[str]) -> list[str]:
    return [n for n in names if not shutil.which(n, path=env.get("PATH"))]


def git(ctx: Context, *args: str) -> tuple[int, str]:
    result = subprocess.run(["git", *args], cwd=ctx.worktree,
                            capture_output=True, text=True,
                            stdin=subprocess.DEVNULL)
    return result.returncode, result.stdout + result.stderr


def keep_results(ctx: Context, build_base: Path, targets: list[str],
                 folder: str = "gtest") -> None:
    """Copies the gtest XML and output of each target to the stage logs."""
    keep = ctx.log_dir / folder
    keep.mkdir(parents=True, exist_ok=True)
    base = build_base / PACKAGE
    for target in targets:
        for source in (base / "test_results" / PACKAGE / f"{target}.gtest.xml",
                       base / "ament_cmake_gtest" / f"{target}.txt"):
            if source.is_file():
                shutil.copyfile(source, keep / source.name)


def worktree_cases(ctx: Context) -> dict[str, dict[str, str]]:
    """Returns the case results of each target from the colcon test."""
    if "cases" not in ctx.facts:
        results = ctx.worktree / "build" / PACKAGE / "test_results" / PACKAGE
        ctx.facts["cases"] = {
            target: build.gtest_results(results / f"{target}.gtest.xml",
                                        PACKAGE)
            for target in TARGETS}
        keep_results(ctx, ctx.worktree / "build", TARGETS)
    return ctx.facts["cases"]


def no_result(cases: dict[str, str]) -> tuple[list[str], str]:
    """Splits off the case that ament writes before a test target runs.

    run_test.py writes a failed <package>.<target>.gtest.missing_result
    case first, and gtest replaces the file when it ends. A target that
    ctest stops or a sanitizer aborts keeps it. It is not a test case of
    the target, so the extra case rule does not count it.
    """
    found = sorted(n for n in cases if n.endswith(".missing_result"))
    note = ("; the target wrote no gtest result, so ament recorded "
            + ", ".join(found)) if found else ""
    return found, note


def timeout_note(timeouts: list[str], target: str) -> str:
    """Names a ctest timeout of target, so that a repair can see it."""
    if target not in timeouts:
        return ""
    return (f"; ctest stopped {target} at its timeout, so the target wrote "
            f"no gtest XML")


def describe(warnings: list[dict], limit: int = 8) -> str:
    text = "; ".join(f"{w['file']}:{w['line']} {w['flag']} {w['text']}"
                     for w in warnings[:limit])
    more = len(warnings) - limit
    return text + (f"; and {more} more" if more > 0 else "")


def diff_lines(ctx: Context, rel: str) -> tuple[int, list[str], list[str]]:
    """Returns the git exit code and the removed and added lines of rel
    since the run base."""
    code, output = git(ctx, "diff", "-U0", ctx.base, "--", rel)
    removed, added = [], []
    for line in output.splitlines():
        if line.startswith(("---", "+++")):
            continue
        if line.startswith("-"):
            removed.append(line[1:])
        elif line.startswith("+"):
            added.append(line[1:])
    return code, removed, added


def strip_comments(text: str) -> str:
    """Returns C++ text without comments and string literals.

    The header scope check looks for declarations, so a comment that names
    a later step does not count.
    """
    pattern = re.compile(r'//[^\n]*|/\*.*?\*/|"(?:\\.|[^"\\\n])*"'
                         r"|'(?:\\.|[^'\\\n])*'", re.DOTALL)
    return pattern.sub(lambda m: "\n" * m.group(0).count("\n"), text)


# --- CMake reading ------------------------------------------------------------


@dataclass
class Command:
    name: str
    args: list[str]
    line: int

    def text(self) -> str:
        return f"{self.name}({' '.join(self.args)})"


def cmake_commands(text: str) -> list[Command]:
    """Returns each command of a CMake file with its arguments.

    It drops comments and keeps a quoted argument as one item. It is
    enough for the plain CMake of this package, not for each CMake form.
    """
    commands = []
    i, line, size = 0, 1, len(text)
    while i < size:
        char = text[i]
        if char == "\n":
            line += 1
            i += 1
        elif char == "#":
            while i < size and text[i] != "\n":
                i += 1
        elif char.isalpha() or char == "_":
            match = re.match(r"[A-Za-z_]\w*", text[i:])
            name = match.group(0)
            j = i + len(name)
            while j < size and text[j] in " \t":
                j += 1
            if j >= size or text[j] != "(":
                i = j
                continue
            start_line = line
            args, current, depth, j = [], "", 1, j + 1
            while j < size and depth:
                c = text[j]
                if c == '"':
                    end = text.index('"', j + 1)
                    current += text[j:end + 1]
                    line += text[j:end + 1].count("\n")
                    j = end + 1
                    continue
                if c == "#":
                    while j < size and text[j] != "\n":
                        j += 1
                    continue
                if c == "(":
                    depth += 1
                elif c == ")":
                    depth -= 1
                    if not depth:
                        break
                if c.isspace():
                    if c == "\n":
                        line += 1
                    if current:
                        args.append(current)
                        current = ""
                else:
                    current += c
                j += 1
            if current:
                args.append(current)
            commands.append(Command(name.lower(), args, start_line))
            i = j + 1
        else:
            i += 1
    return commands


def labels(text: str) -> list[tuple[int, str]]:
    """Returns the labeled block lines, like # --- name ---, with lines."""
    found = []
    for number, line in enumerate(text.splitlines(), 1):
        match = re.match(r"\s*#\s*---\s*(\S+)", line)
        # The file header lines are dashes only.
        if match and re.search(r"[A-Za-z]", match.group(1)):
            found.append((number, match.group(1)))
    return found


def block_range(text: str) -> tuple[int, int] | None:
    """Returns the first and the last line of the step 5 block, or None."""
    found = labels(text)
    start = next((n for n, name in found if name == LIBRARY), None)
    if start is None:
        return None
    end = next((n for n, _ in found if n > start), 10 ** 9)
    return start, end - 1


def first(commands: list[Command], name: str,
          test: Callable[[Command], bool]) -> Command | None:
    return next((c for c in commands if c.name == name and test(c)), None)


def is_src(arg: str) -> bool:
    path = arg.strip('"')
    return path == "src" or path.endswith("/src")


def include_scopes(commands: list[Command], target: str) -> list[tuple]:
    """Returns each include directory of target with its scope keyword."""
    found = []
    for command in commands:
        if command.name != "target_include_directories" or \
                command.args[:1] != [target]:
            continue
        scope = ""
        for arg in command.args[1:]:
            if arg in LINK_KEYWORDS:
                scope = arg
            elif arg not in ("SYSTEM", "BEFORE", "AFTER"):
                found.append((scope, arg))
    return found


def cmake_problems(base_text: str, text: str, removed: list[str]) -> list[str]:
    """Returns each broken CMake layout rule of design section 12 for step
    5, from the run base text, the current text, and the removed lines."""
    problems = []
    base = cmake_commands(base_text)
    now = cmake_commands(text)
    block = block_range(text)

    def inside(command: Command | None) -> bool:
        return bool(command and block
                    and block[0] < command.line <= block[1])

    new_labels = [name for _, name in labels(text)
                  if name not in {n for _, n in labels(base_text)}]
    if new_labels != [LIBRARY]:
        problems.append(f"the new labeled blocks are {new_labels}, not one "
                        f"block # --- {LIBRARY} ---")

    def is_shared(c: Command) -> bool:
        return c.args[:1] == ["TARGETS"] and all(t in c.args
                                                 for t in SHARED_INSTALL)
    base_shared = first(base, "install", is_shared)
    shared = [c for c in now if c.name == "install" and
              any(t in c.args for t in SHARED_INSTALL)]
    if base_shared is None or [c.args for c in shared] != [base_shared.args]:
        now_args = [a for c in shared for a in c.args]
        base_args = base_shared.args if base_shared else []
        added = [a for a in now_args if a not in base_args]
        dropped = [a for a in base_args if a not in now_args]
        problems.append(
            "the shared install(TARGETS venimapping_camera_gateway_api "
            "venimapping_camera_vimbax_gateway ...) call changed"
            + (f", adds {' '.join(added)}" if added else "")
            + (f", drops {' '.join(dropped)}" if dropped else "")
            + (f", {len(shared)} calls" if len(shared) != 1 else ""))
    for name in ("ament_export_targets", "ament_export_dependencies"):
        base_args = [c.args for c in base if c.name == name]
        now_args = [c.args for c in now if c.name == name]
        if now_args != base_args:
            problems.append(f"the {name} line changed: {now_args} from "
                            f"{base_args}")

    own_install = first(now, "install", lambda c: c.args[:2] == [
        "TARGETS", LIBRARY] and "EXPORT" in c.args and c.args[
            c.args.index("EXPORT") + 1:][:1] == ["export_${PROJECT_NAME}"])
    if own_install is None:
        problems.append(f"no install(TARGETS {LIBRARY} EXPORT "
                        f"export_${{PROJECT_NAME}} ...) call")
    elif not inside(own_install):
        problems.append(f"the install(TARGETS {LIBRARY} ...) call is not in "
                        f"the {LIBRARY} block")
    base_installs = [c.args for c in base if c.name == "install"]
    new_installs = [c.text() for c in now if c.name == "install"
                    and c.args not in base_installs and c is not own_install]
    if new_installs:
        problems.append("new install calls other than the "
                        f"{LIBRARY} install call: " + " | ".join(
                            t[:100] for t in new_installs))

    base_found = {c.args[0] for c in base if c.name == "find_package"}
    new_found = sorted({c.args[0] for c in now if c.name == "find_package"}
                       - base_found)
    if new_found:
        problems.append(f"new find_package calls: {new_found}")

    bad_removed = [r.strip() for r in removed if r.strip()]
    if bad_removed:
        problems.append("the diff from the run base changes or removes "
                        "lines: " + " | ".join(r[:80] for r in bad_removed[:5]))

    library = first(now, "add_library", lambda c: c.args[:1] == [LIBRARY])
    if library is None or "src/acquisition_controller.cpp" not in library.args:
        problems.append(f"no add_library({LIBRARY} "
                        f"src/acquisition_controller.cpp ...)")
    elif not inside(library):
        problems.append(f"add_library({LIBRARY} ...) is not in the "
                        f"{LIBRARY} block")
    links = [a for c in now if c.name == "target_link_libraries"
             and c.args[:1] == [LIBRARY] for a in c.args[1:]]
    items = [a for a in links if a not in LINK_KEYWORDS]
    if set(items) != API_TARGETS:
        problems.append(f"{LIBRARY} links {items}; it must link only "
                        f"venimapping_camera_gateway_api and "
                        f"venimapping_camera_frame_api")
    public_src = [arg for scope, arg in include_scopes(now, LIBRARY)
                  if scope != "PRIVATE" and "src" in arg.strip('"')
                  .split("/")]
    if public_src:
        problems.append(f"{LIBRARY} has src/ on a non-PRIVATE include path: "
                        f"{public_src}; src/acquisition_support/ stays "
                        f"private")

    problems += test_block_problems(now, text)
    test_src = [arg for scope, arg in include_scopes(now, TARGET)
                if scope == "PRIVATE" and is_src(arg)]
    if not test_src:
        problems.append(f"{TARGET} has no src/ on its PRIVATE include path")
    return problems


def test_block_problems(now: list[Command], text: str) -> list[str]:
    """Checks that the new block adds test_acquisition_controller with
    ament_add_gtest inside its own if(BUILD_TESTING) lines."""
    start, end = block_range(text) or (0, 0)
    stack, inside = [], None
    for command in now:
        if command.name == "if":
            stack.append(command)
        elif command.name == "endif" and stack:
            stack.pop()
        elif command.name == "ament_add_gtest" and \
                command.args[:1] == [TARGET]:
            inside = (start < command.line <= end and any(
                c.args == ["BUILD_TESTING"] and start < c.line <= end
                for c in stack))
    if inside is None:
        return [f"no ament_add_gtest({TARGET} ...)"]
    if not inside:
        return [f"ament_add_gtest({TARGET} ...) is not inside an "
                f"if(BUILD_TESTING) of the {LIBRARY} block"]
    return []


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
                found.append(arg[len(flag):])
                break
        index += 1
    return found


def ros_prefixes(env: dict[str, str]) -> list[str]:
    """Returns the ROS install prefixes of the environment."""
    prefixes = [p for p in env.get("AMENT_PREFIX_PATH", "").split(":") if p]
    return [*prefixes, "/opt/ros/"]


def ros_include_paths(entries: list[dict], prefixes: list[str]) -> list[str]:
    """Returns the include directories under a ROS prefix."""
    found = []
    for entry in entries:
        for path in include_paths(entry):
            resolved = str(Path(entry.get("directory", "/"), path))
            if any(resolved == p.rstrip("/") or resolved.startswith(
                    p.rstrip("/") + "/") for p in prefixes) and \
                    resolved not in found:
                found.append(resolved)
    return found


def traced_reads(trace: Path, cmake: Path, block: tuple[int, int] | None
                 ) -> list[str]:
    """Returns the traced commands in the step 5 block that read the
    LINK_LIBRARIES property of the acquisition target."""
    if block is None or not trace.is_file():
        return []
    found = []
    for line in trace.read_text(errors="replace").splitlines():
        try:
            item = json.loads(line)
        except json.JSONDecodeError:
            continue
        args = item.get("args") or []
        if Path(item.get("file", "")) == cmake and \
                block[0] < int(item.get("line", 0)) <= block[1] and \
                LIBRARY in args and "LINK_LIBRARIES" in args:
            found.append(f"line {item['line']}: {item.get('cmd')}"
                         f"({' '.join(args)})")
    return found


# --- Exit checks --------------------------------------------------------------


def check_test_env(ctx: Context) -> tuple:
    """As in step 4: the test domain and range are set."""
    env = ctx.shell.env
    wanted = {k: str(v) for k, v in
              (ctx.settings.get("test_env") or {}).items()}
    domain = env.get("ROS_DOMAIN_ID", "")
    seen = (f"ROS_DOMAIN_ID={domain or 'unset'}, "
            f"ROS_AUTOMATIC_DISCOVERY_RANGE="
            f"{env.get('ROS_AUTOMATIC_DISCOVERY_RANGE', 'unset')}")
    problems = []
    if not domain.isdigit() or int(domain) == 0:
        problems.append("ROS_DOMAIN_ID must be a number other than 0")
    if env.get("ROS_AUTOMATIC_DISCOVERY_RANGE") != DISCOVERY_RANGE:
        problems.append(f"ROS_AUTOMATIC_DISCOVERY_RANGE must be "
                        f"{DISCOVERY_RANGE}")
    if any(env.get(k) != v for k, v in wanted.items()) or \
            set(wanted) != {"ROS_DOMAIN_ID", "ROS_AUTOMATIC_DISCOVERY_RANGE"}:
        problems.append(f"the stage environment does not match test_env "
                        f"{wanted} in settings.json")
    if problems:
        return False, f"the test environment is wrong ({seen}): " + \
            "; ".join(problems), False
    return True, f"the tests run with {seen}"


def check_controller_cases(ctx: Context) -> tuple:
    """Design step 5 exit check 1, and the scope: the 33 cases, and no
    other case."""
    cases = worktree_cases(ctx)[TARGET]
    passed, detail = build.case_check(cases, CONTROLLER_CASES)
    pseudo, note = no_result(cases)
    extra = sorted(set(cases) - set(CONTROLLER_CASES) - set(pseudo))
    if extra:
        passed = False
        detail += (f"; {TARGET} has cases that the design does not name for "
                   f"step 5: " + ", ".join(f"{n} {cases[n]}" for n in extra))
    if not passed:
        detail += note + timeout_note(ctx.facts.get("timeouts", []), TARGET)
    return passed, detail


def check_earlier_cases(ctx: Context) -> tuple:
    """Regression: the 28 cases of steps 2 to 4 still pass."""
    found = worktree_cases(ctx)
    cases = {name: state for target in EARLIER_CASES
             for name, state in found[target].items()}
    required = [n for names in EARLIER_CASES.values() for n in names]
    passed, detail = build.case_check(cases, required)
    if not passed:
        for target in EARLIER_CASES:
            detail += timeout_note(ctx.facts.get("timeouts", []), target)
    return passed, detail


def check_repeat(ctx: Context) -> tuple:
    """Harness addition, decision D4: the controller test passes the
    configured number of runs in a row, each read from its own gtest XML."""
    runs = int(ctx.settings["test_repeat_runs"])
    result = build.repeat_test(
        ctx.shell, ctx.colcon, ctx.worktree, PACKAGE, TARGET, runs,
        CONTROLLER_CASES, ctx.timeout_s, ctx.log_dir / "repeat", ctx.guard)
    ctx.facts["repeat"] = result
    if result["guard"]:
        return False, f"{result['guard']}", False
    if result["passed"]:
        return True, (f"{TARGET} passed {runs} runs in a row; each run has "
                      f"its own gtest XML in repeat/")
    bad = ", ".join(f"{n} {s}" for n, s in result["failed_cases"].items())
    last = result["runs"][-1] if result["runs"] else {}
    return False, (f"{TARGET} failed in run {result['failed_run']} of "
                   f"{runs} (exit {last.get('exit')}): "
                   f"{bad or 'no case result'}"
                   + timeout_note(last.get("timeouts", []), TARGET))


def check_no_ros(ctx: Context) -> tuple:
    """Design step 5 exit check 2 and decision D3: the configure-time check
    in the step 5 block ran, the acquisition target links no rclcpp, and
    its compile commands have no ROS include path."""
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
        ["cmake", "-S", str(ctx.worktree / PKG), "-B", str(folder / "b"),
         *build.colcon_cmake_args(env), "-DCMAKE_EXPORT_COMPILE_COMMANDS=ON",
         f"-DCMAKE_PROJECT_INCLUDE={inject}", f"-DHARNESS_LINK_DUMP={dump}",
         f"--trace-source={cmake}", "--trace-expand",
         "--trace-format=json-v1", f"--trace-redirect={trace}"],
        ctx.timeout_s, cwd=folder)
    text = cmake.read_text(errors="replace") if cmake.is_file() else ""
    reads = traced_reads(trace, cmake, block_range(text))
    ctx.facts["no_ros"] = {"configure_exit": code, "reads": reads}
    if code != 0:
        return False, (f"the scratch configure of {PKG} ended with exit "
                       f"{code}: " + " | ".join(build.cmake_errors(output))[:500]
                       + ("; the configure-time check read LINK_LIBRARIES "
                          "of the acquisition target" if reads else ""))
    problems = []
    if not reads:
        problems.append(f"the configure step ran no command in the {LIBRARY} "
                        f"block that reads the LINK_LIBRARIES property of "
                        f"{LIBRARY}")
    libs = dump.read_text().strip() if dump.is_file() else "NO-DUMP"
    items = [] if libs in ("NO-TARGET", "NO-DUMP") else \
        [i for i in libs.split(";") if i]
    ctx.facts["no_ros"]["link_libraries"] = items
    if libs in ("NO-TARGET", "NO-DUMP"):
        problems.append(f"the configure step has no target {LIBRARY}")
    elif any("rclcpp" in item for item in items):
        problems.append(f"LINK_LIBRARIES of {LIBRARY} is {libs}, with rclcpp")
    commands = folder / "b" / "compile_commands.json"
    entries = (json.loads(commands.read_text()) if commands.is_file()
               else [])
    own = [e for e in entries if f"CMakeFiles/{LIBRARY}.dir/"
           in e.get("output", "") + e.get("command", "")
           + " ".join(e.get("arguments", []))]
    ros = ros_include_paths(own, ros_prefixes(env))
    ctx.facts["no_ros"]["ros_includes"] = ros
    if not own:
        problems.append(f"compile_commands.json has no entry of {LIBRARY}")
    elif ros:
        problems.append(f"the compile commands of {LIBRARY} have ROS include "
                        f"paths: {', '.join(ros[:4])}")
    if problems:
        return False, "; ".join(problems)
    return True, (f"the configure-time check ran ({reads[0]}); "
                  f"LINK_LIBRARIES of {LIBRARY} is {libs}; the {len(own)} "
                  f"compile commands of {LIBRARY} have no ROS include path")


def check_consumer(ctx: Context) -> tuple:
    """Design step 5 exit check 4: with install/setup.bash sourced, the
    installed consumer configures and builds into a scratch folder with no
    undefined symbol."""
    shell = Shell(ctx.ros_env(), ctx.log_dir, ctx.shell.transcript)
    if missing_tools(shell.env, ["cmake", "bash"]):
        return False, "missing tool on PATH: cmake", False
    setup = ctx.install / "setup.bash"
    if not setup.is_file():
        return False, f"{setup} is missing after the build"
    result = build.installed_consumer(shell, ctx.worktree / CONSUMER,
                                      ctx.run_dir / "consumer", setup,
                                      ctx.timeout_s)
    ctx.facts["consumer"] = result
    if result["configure_exit"] != 0:
        return False, (f"the configure of {CONSUMER} with "
                       f"{setup.name} sourced ended "
                       f"with exit {result['configure_exit']}: "
                       f"{' | '.join(result['errors'][:3])[:500]}")
    if result["build_exit"] != 0 or result["undefined"]:
        return False, (f"the build of {CONSUMER} ended with exit "
                       f"{result['build_exit']}: "
                       f"{' | '.join(result['undefined'] or result['errors'])[:500]}")
    return True, (f"{CONSUMER} configured and built in the scratch folder "
                  f"consumer/ of the run folder with no undefined symbol")


def check_cmake(ctx: Context) -> tuple:
    """Harness addition: the CMake layout rules of design section 12."""
    code, base_text = git(ctx, "show", f"{ctx.base}:{CMAKE}")
    diff_code, removed, _ = diff_lines(ctx, CMAKE)
    if code != 0 or diff_code != 0:
        return False, f"git show or git diff of {CMAKE} failed", False
    problems = cmake_problems(base_text, (ctx.worktree / CMAKE).read_text(),
                              removed)
    if problems:
        return False, "; ".join(problems)
    return True, (f"{CMAKE} adds one {LIBRARY} block that follows each "
                  f"layout rule of design section 12")


def check_header_scope(ctx: Context) -> tuple:
    """Design section 13, step 5: the header declares no get_image and no
    GetImageOptions."""
    path = ctx.worktree / HEADER
    if not path.is_file():
        return False, f"{HEADER} is missing"
    found = []
    code = strip_comments(path.read_text(errors="replace"))
    for number, line in enumerate(code.splitlines(), 1):
        for match in STEP6_NAMES.finditer(line):
            found.append(f"{HEADER}:{number} {match.group(1)}")
    if found:
        return False, (f"the header names step 6 parts outside a comment: "
                       f"{'; '.join(found[:6])}")
    return True, ("the header declares no get_image and no GetImageOptions")


def check_suppression(ctx: Context) -> tuple:
    """Harness addition: no new file turns off a warning or a test."""
    found = []
    for rel in NEW_FILES:
        path = ctx.worktree / rel
        text = path.read_text(errors="replace") if path.is_file() else ""
        for number, line in enumerate(text.splitlines(), 1):
            for pattern, what in SUPPRESSIONS:
                if pattern.search(line):
                    found.append(f"{rel}:{number} {what}: {line.strip()[:80]}")
    if found:
        return False, f"suppressions in the new files: {'; '.join(found[:6])}"
    return True, "the new files have no NOLINT, no warning pragma, and no " \
                 "disabled or skipped test"


def check_warnings(ctx: Context) -> tuple:
    """Harness addition: no warning that the run base does not have."""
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


def sanitizer_check(ctx: Context, check_id: str, sanitizer: str,
                    runtime: str) -> tuple:
    """Design step 5 exit check 3: the suite passes under one sanitizer.

    Each of the 33 cases passes, no other case fails, and the output has
    no report of the sanitizer.
    """
    missing = missing_tools(ctx.shell.env, [ctx.prefix[0], ctx.colcon[0]])
    if missing:
        return False, f"missing tool on PATH: {', '.join(missing)}", False
    folder = ctx.run_dir / f"sanitize-{sanitizer}"
    result = build.sanitizer_test(
        ctx.shell, ctx.colcon, ctx.worktree, folder, PACKAGE, sanitizer,
        [TARGET], ctx.prefix, ctx.timeout_s)
    ctx.facts[check_id] = result
    keep_results(ctx, folder / "b", [TARGET], f"gtest-{sanitizer}")
    if result["build_exit"] != 0:
        return False, (f"the {runtime} build ended with exit "
                       f"{result['build_exit']}")
    if result["fatal"]:
        return False, (f"the {runtime} run cannot start: "
                       f"{result['fatal'][0]}"), False
    passed, detail = build.case_check(result["cases"], CONTROLLER_CASES)
    pseudo, note = no_result(result["cases"])
    others = {n: s for n, s in result["cases"].items()
              if n not in CONTROLLER_CASES and n not in pseudo
              and s != "passed"}
    if others:
        passed = False
        detail += "; other cases did not pass: " + ", ".join(
            f"{n} {s}" for n, s in others.items())
    reports = result["reports"]
    if reports:
        passed = False
        detail = (f"{runtime} reports in "
                  + ", ".join(f"{case} ({lines[0]})"
                              for case, lines in reports.items())
                  + f"; gtest results: {detail}")
    elif passed and result["test_exit"] != 0:
        passed = False
        detail = (f"colcon test ended with exit {result['test_exit']} with "
                  f"no {runtime} report; {detail}")
    elif passed:
        detail = f"{detail} under {runtime}, with no report"
    if not passed:
        detail += note + timeout_note(result.get("timeouts", []), TARGET)
    return passed, detail


def check_tsan(ctx: Context) -> tuple:
    return sanitizer_check(ctx, "tsan", "thread", "ThreadSanitizer")


def check_asan(ctx: Context) -> tuple:
    return sanitizer_check(ctx, "asan", "address", "AddressSanitizer")


# The check that runs before the build and before the sanitizer runs, as
# (id, check, repairable).
TEST_ENV_CHECK = ("test-env", check_test_env, False)
# The checks of the build stage, after the core checks build, test, and
# no-driver. The flag is a default, and a failure can return its own flag.
# A failure of a file that an agent wrote is repairable. A failed git
# command, a missing tool, a wrong test environment, and a driver process
# are not.
BUILD_CHECKS = [
    ("controller-cases", check_controller_cases, True),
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
SOURCE_CHECKS = {"no-ros", "cmake", "header-scope", "suppression"}
SANITIZE_CHECKS = [("tsan", check_tsan, True), ("asan", check_asan, True)]
EXIT_CHECKS = [TEST_ENV_CHECK, *BUILD_CHECKS, *SANITIZE_CHECKS]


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
