# ------------------------------------------------------------------------------
#  Filename: checks.py
#
#  Purpose:  Holds the exit checks of design step 4, the VimbaX frame source,
#            that the harness core does not hold: the test environment, the
#            required adapter cases, the repeated adapter runs, the earlier
#            step 2-3 cases, the manifest, the CMake layout rules, the
#            suppression rule, the installed export, the new compiler
#            warnings, the ROS-free grep, and the probe.
#
#  Usage:    import checks
#
#  Copyright (C) 2026 Logan Kaising.  All rights reserved.
# ------------------------------------------------------------------------------

from __future__ import annotations

import re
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
PROBE = f"lib/{PACKAGE}/camera_gateway_probe"
PROBE_SOURCE = f"{PKG}/src/camera_gateway_probe.cpp"
PACKAGE_XML = f"{PKG}/package.xml"
CMAKE = f"{PKG}/CMakeLists.txt"
LIBRARY = "venimapping_camera_vimbax_frame_source"
TARGET = "test_vimbax_frame_source"
HEADER = "vimbax_frame_source.hpp"

# Design section 13, step 4 files.
NEW_FILES = [
    f"{INCLUDE}/{HEADER}",
    f"{PKG}/src/vimbax_frame_source.cpp",
    f"{PKG}/test/vimbax_frame_source_test.cpp",
]
CHANGED_FILES = [PACKAGE_XML, CMAKE]
FILES = CHANGED_FILES + NEW_FILES

# The required cases of design section 11, "Tier 2: adapter with ROS, no
# driver". test_vimbax_frame_source holds these and no other case.
ADAPTER_CASES = [
    "Adapter.TopicName",
    "Adapter.EmptyNamespace",
    "Adapter.QosMatches",
    "Adapter.QosIsBestEffort",
    "Adapter.Conversion",
    "Adapter.SequenceAcrossDiscards",
    "Adapter.StampBasis",
    "Adapter.NoPixelCopy",
    "Adapter.TransportLostPresent",
]

# The 19 cases of steps 2 and 3, as image-acquisition-step-2-3/checks.py
# lists them. They must still pass.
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
}
CASES = {**EARLIER_CASES, TARGET: ADAPTER_CASES}
TARGETS = list(CASES)
# build_and_test looks for these names in the test result files. gtest
# writes the suite names, not the target names, into its XML.
SUITES = ["AcquisitionError", "ImageFrame", "Fanout", "Adapter"]

# Step 3 exit check 3: these paths must not name rclcpp or sensor_msgs.
GREP_PATHS = [
    f"{INCLUDE}/image_frame.hpp",
    f"{INCLUDE}/frame_source.hpp",
    f"{PKG}/src/image_frame.cpp",
    f"{PKG}/src/frame_support",
]

# The only manifest line that step 4 adds.
MANIFEST_LINE = "<depend>sensor_msgs</depend>"

# The link items that the new library may name, as design section 12 gives
# them: the frame API, rclcpp, and sensor_msgs.
LINK_KEYWORDS = {"PUBLIC", "PRIVATE", "INTERFACE"}
LINK_ALLOWED = {
    "venimapping_camera_frame_api": "frame_api",
    "rclcpp::rclcpp": "rclcpp",
    "${rclcpp_TARGETS}": "rclcpp",
    "${sensor_msgs_TARGETS}": "sensor_msgs",
}
SHARED_INSTALL = ("venimapping_camera_gateway_api",
                  "venimapping_camera_vimbax_gateway")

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

# The test environment of design step 4. Domain 0 is the domain of the
# driver on the rig, and SUBNET reaches other hosts.
DISCOVERY_RANGE = "LOCALHOST"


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
    # install base, for the ros2 commands.
    ros_env: Callable[[], dict[str, str]]
    # The install base of the colcon build.
    install: Path
    # Returns a problem when a driver process runs, or "".
    guard: Callable[[], str] | None = None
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


def first(commands: list[Command], name: str,
          test: Callable[[Command], bool]) -> Command | None:
    return next((c for c in commands if c.name == name and test(c)), None)


def cmake_problems(base_text: str, text: str, removed: list[str]) -> list[str]:
    """Returns each broken CMake layout rule of design section 12 for step
    4, from the run base text, the current text, and the removed lines."""
    problems = []
    base = cmake_commands(base_text)
    now = cmake_commands(text)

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
    base_targets = [c.args for c in base if c.name == "ament_export_targets"]
    now_targets = [c.args for c in now if c.name == "ament_export_targets"]
    if now_targets != base_targets:
        problems.append(f"the ament_export_targets line changed: "
                        f"{now_targets} from {base_targets}")

    own_install = first(now, "install", lambda c: c.args[:2] == [
        "TARGETS", LIBRARY] and "EXPORT" in c.args and c.args[
            c.args.index("EXPORT") + 1:][:1] == ["export_${PROJECT_NAME}"])
    if own_install is None:
        problems.append(f"no install(TARGETS {LIBRARY} EXPORT "
                        f"export_${{PROJECT_NAME}} ...) call")

    base_found = {c.args[0] for c in base if c.name == "find_package"}
    new_found = sorted({c.args[0] for c in now if c.name == "find_package"}
                       - base_found)
    if new_found != ["sensor_msgs"]:
        problems.append(f"the new find_package calls are {new_found}, not "
                        f"only sensor_msgs")
    elif not first(now, "find_package",
                   lambda c: c.args == ["sensor_msgs", "REQUIRED"]):
        problems.append("find_package(sensor_msgs REQUIRED) is missing")

    base_deps = [a for c in base if c.name == "ament_export_dependencies"
                 for a in c.args]
    deps = [a for c in now if c.name == "ament_export_dependencies"
            for a in c.args]
    if sorted(deps) != sorted([*base_deps, "sensor_msgs"]):
        problems.append(f"ament_export_dependencies names {deps}, not "
                        f"{[*base_deps, 'sensor_msgs']}")

    bad_removed = [r.strip() for r in removed
                   if not r.strip().startswith("ament_export_dependencies(")]
    if bad_removed:
        problems.append("the diff from the run base changes or removes "
                        "lines other than ament_export_dependencies: "
                        + " | ".join(r[:80] for r in bad_removed[:5]))

    library = first(now, "add_library", lambda c: c.args[:1] == [LIBRARY])
    if library is None or "src/vimbax_frame_source.cpp" not in library.args:
        problems.append(f"no add_library({LIBRARY} "
                        f"src/vimbax_frame_source.cpp)")
    links = [a for c in now if c.name == "target_link_libraries"
             and c.args[:1] == [LIBRARY] for a in c.args[1:]]
    items = [a for a in links if a not in LINK_KEYWORDS]
    named = {LINK_ALLOWED.get(a) for a in items}
    unknown = [a for a in items if a not in LINK_ALLOWED]
    if unknown or named != {"frame_api", "rclcpp", "sensor_msgs"}:
        problems.append(f"{LIBRARY} links {items}; it must link only "
                        f"venimapping_camera_frame_api, rclcpp, and "
                        f"sensor_msgs")
    includes = [c.args[1:] for c in now
                if c.name == "target_include_directories"
                and c.args[:1] == [LIBRARY]]
    private_src = any(
        args[:1] == ["PRIVATE"] and any(a.strip('"').endswith("/src")
                                        for a in args[1:])
        for args in includes)
    public_src = any(
        args[:1] != ["PRIVATE"] and any("/src" in a for a in args)
        for args in includes)
    if not private_src or public_src:
        problems.append(f"{LIBRARY} must reach src/ only through a PRIVATE "
                        f"include path; its include calls are {includes}")

    problems += test_block_problems(now, text)
    return problems


def test_block_problems(now: list[Command], text: str) -> list[str]:
    """Checks that the new block adds test_vimbax_frame_source with
    ament_add_gtest inside its own if(BUILD_TESTING) lines."""
    found = labels(text)
    start = next((n for n, name in found if name == LIBRARY), None)
    if start is None:
        return []
    end = next((n for n, _ in found if n > start), 10 ** 9)
    stack, inside = [], None
    for command in now:
        if command.name == "if":
            stack.append(command)
        elif command.name == "endif" and stack:
            stack.pop()
        elif command.name == "ament_add_gtest" and \
                command.args[:1] == [TARGET]:
            inside = (start < command.line < end and any(
                c.args == ["BUILD_TESTING"] and start < c.line < end
                for c in stack))
    if inside is None:
        return [f"no ament_add_gtest({TARGET} ...)"]
    if not inside:
        return [f"ament_add_gtest({TARGET} ...) is not inside an "
                f"if(BUILD_TESTING) of the {LIBRARY} block"]
    return []


# --- Exit checks --------------------------------------------------------------


def check_test_env(ctx: Context) -> tuple:
    """Design check 1, no driver: the test domain and range are set."""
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


def check_adapter_cases(ctx: Context) -> tuple:
    """Design check 1 and the scope: the 9 cases, and no other case."""
    cases = worktree_cases(ctx)[TARGET]
    passed, detail = build.case_check(cases, ADAPTER_CASES)
    extra = sorted(set(cases) - set(ADAPTER_CASES))
    if extra:
        passed = False
        detail += (f"; {TARGET} has cases that the design does not name: "
                   + ", ".join(f"{n} {cases[n]}" for n in extra))
    return passed, detail


def check_earlier_cases(ctx: Context) -> tuple:
    """Regression: the 19 cases of steps 2 and 3 still pass."""
    found = worktree_cases(ctx)
    cases = {name: state for target in EARLIER_CASES
             for name, state in found[target].items()}
    required = [n for names in EARLIER_CASES.values() for n in names]
    return build.case_check(cases, required)


def check_repeat(ctx: Context) -> tuple:
    """Harness addition: the adapter test passes the configured number of
    runs in a row, each read from its own gtest XML."""
    runs = int(ctx.settings["test_repeat_runs"])
    result = build.repeat_test(
        ctx.shell, ctx.colcon, ctx.worktree, PACKAGE, TARGET, runs,
        ADAPTER_CASES, ctx.timeout_s, ctx.log_dir / "repeat", ctx.guard)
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
                   f"{bad or 'no case result'}")


def check_manifest(ctx: Context) -> tuple:
    """Design check 2 and the scope: the installed manifest lists
    sensor_msgs, and package.xml adds only that depend line."""
    code, removed, added = diff_lines(ctx, PACKAGE_XML)
    if code != 0:
        return False, f"git diff of {PACKAGE_XML} failed", False
    problems = []
    if removed or [a.strip() for a in added if a.strip()] != [MANIFEST_LINE] \
            or any(not a.strip() for a in added):
        problems.append(f"the {PACKAGE_XML} diff from the run base must add "
                        f"only {MANIFEST_LINE}; it removes {removed} and "
                        f"adds {[a.strip() for a in added]}")
    shell = Shell(ctx.ros_env(), ctx.log_dir, ctx.shell.transcript)
    prefix_code, prefix, _ = shell.run(["ros2", "pkg", "prefix", PACKAGE], 120)
    want = ctx.install / PACKAGE
    if prefix_code != 0 or Path(prefix.strip()) != want:
        problems.append(f"ros2 pkg prefix {PACKAGE} gives "
                        f"{prefix.strip()[:200] or 'nothing'}, not {want}")
    xml_code, output, _ = shell.run(
        ["ros2", "pkg", "xml", PACKAGE, "-t", "depend"], 120)
    depends = [line.strip() for line in output.splitlines() if line.strip()]
    ctx.facts["depends"] = depends
    if xml_code != 0 or "sensor_msgs" not in depends:
        problems.append(f"ros2 pkg xml {PACKAGE} -t depend exit {xml_code} "
                        f"lists {depends}, without sensor_msgs")
    if problems:
        return False, "; ".join(problems)
    return True, (f"ros2 pkg xml {PACKAGE} -t depend lists {depends}; the "
                  f"diff adds only {MANIFEST_LINE}")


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


def check_export(ctx: Context) -> tuple:
    """Harness addition: the install call puts the library in the export
    set, and the header is installed."""
    share = ctx.install / PACKAGE / "share" / PACKAGE / "cmake"
    exports = sorted(share.glob("export_*.cmake")) if share.is_dir() else []
    named = any(LIBRARY in p.read_text(errors="replace") for p in exports)
    header = ctx.install / PACKAGE / "include" / PACKAGE / PACKAGE / HEADER
    if named and header.exists():
        return True, (f"the installed export files name {LIBRARY}, and "
                      f"{header.relative_to(ctx.install)} is installed")
    return False, (f"{LIBRARY} is {'' if named else 'not '}named in the "
                   f"installed export files {[p.name for p in exports]}; "
                   f"{header.relative_to(ctx.install)} is "
                   f"{'installed' if header.exists() else 'missing'}")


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


def check_grep(ctx: Context) -> tuple:
    """Regression of step 3 check 3: the frame API stays ROS-free."""
    code, output = git(ctx, "grep", "-n", "-E", "rclcpp|sensor_msgs", "--",
                       *GREP_PATHS)
    if code == 1 and not output.strip():
        return True, "git grep printed nothing and exited 1"
    if code == 0:
        lines = output.strip().splitlines()
        return False, (f"git grep found {len(lines)} lines: "
                       + "; ".join(lines[:5]))
    return False, f"git grep exit {code}: {output.strip()[:300]}", False


def check_probe(ctx: Context) -> tuple:
    """Regression of step 2 check 3: the probe source is unchanged and the
    probe is installed."""
    code, output = git(ctx, "diff", "--quiet", ctx.base, "--", PROBE_SOURCE)
    probe = ctx.install / PACKAGE / PROBE
    exists = probe.is_file()
    if code not in (0, 1):
        return False, f"git diff failed: {output.strip()}", False
    return (code == 0 and exists,
            f"{PROBE_SOURCE} {'unchanged' if code == 0 else 'changed'} "
            f"since the run base; install/{PACKAGE}/{PROBE} "
            f"{'exists' if exists else 'is missing'}")


# The check that runs before the build, as (id, check, repairable).
TEST_ENV_CHECK = ("test-env", check_test_env, False)
# The checks of the build stage, after the core checks build, test, and
# no-driver. The flag is a default, and a failure can return its own flag.
# A failure of a file that an agent wrote is repairable. A failed git
# command, a wrong test environment, and a driver process are not.
BUILD_CHECKS = [
    ("adapter-cases", check_adapter_cases, True),
    ("earlier-cases", check_earlier_cases, True),
    ("repeat", check_repeat, True),
    ("manifest", check_manifest, True),
    ("cmake", check_cmake, True),
    ("suppression", check_suppression, True),
    ("export", check_export, True),
    ("warnings", check_warnings, True),
    ("ros-free", check_grep, True),
    ("probe", check_probe, True),
]
# These read only the sources, so they also run after a failed build.
SOURCE_CHECKS = {"cmake", "suppression", "ros-free"}
EXIT_CHECKS = [TEST_ENV_CHECK, *BUILD_CHECKS]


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
