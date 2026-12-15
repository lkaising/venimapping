# ------------------------------------------------------------------------------
#  Filename: build.py
#
#  Purpose:  Runs commands for the harness stages with a transcript, and runs
#            the build stage: the colcon build and colcon test of the step
#            package, the test-result summary, and the check that each
#            required test reported a result. Also reads the result of each
#            gtest case, counts the compiler warnings of a full build,
#            builds and tests a package with a sanitizer, runs one test
#            target several times in a row, checks for a driver process
#            around the tests, names each test target that ctest stopped at
#            its timeout, and builds a separate CMake project against the
#            installed package.
#
#  Usage:    from core.build import Shell, build_and_test
#
#  Copyright (C) 2026 Logan Kaising.  All rights reserved.
# ------------------------------------------------------------------------------

from __future__ import annotations

import json
import re
import shlex
import shutil
import subprocess
import time
import xml.etree.ElementTree as ElementTree
from collections import Counter
from collections.abc import Callable
from pathlib import Path

from core.common import driver_process, kill_group, pids_named

# --- Configuration ------------------------------------------------------------

SUMMARY_RE = re.compile(
    r"Summary: (\d+) tests?, (\d+) errors?, (\d+) failures?, (\d+) skipped")

# A GCC or Clang warning line. The flag in brackets is the -W option that
# enables the warning.
WARNING_RE = re.compile(
    r"^(?P<file>[^\s:][^:]*):(?P<line>\d+):(?P<col>\d+): warning: "
    r"(?P<text>.*?) \[(?P<flag>-W[^\]]+)\]\s*$")
# gtest prints these lines around each case.
CASE_START_RE = re.compile(r"^\[ RUN      \] (\S+)")
CASE_END_RE = re.compile(r"^\[ +(?:OK|FAILED|SKIPPED) +\] (\S+)")
SANITIZER_REPORT_RE = re.compile(r"(?:WARNING|ERROR): (\w+Sanitizer): (.*)")
SANITIZER_FATAL_RE = re.compile(r"FATAL: \w+Sanitizer: .*")
# The ctest line of a test that ran past its TIMEOUT property.
CTEST_TIMEOUT_RE = re.compile(r"Test\s+#\d+:\s+(\S+)\s+\.*\s*\*+Timeout\b")
# A linker line for a symbol that no input defines.
UNDEFINED_RE = re.compile(r".*undefined (?:reference|symbol).*")


# --- Commands -----------------------------------------------------------------


class Shell:
    """Runs commands in the ROS environment and writes a transcript."""

    def __init__(
        self,
        env: dict[str, str],
        cwd: Path,
        transcript: Path,
        on_spawn: Callable[[int], None] | None = None,
        on_exit: Callable[[int], None] | None = None,
    ) -> None:
        self.env = env
        self.cwd = cwd
        self.transcript = transcript
        self.on_spawn = on_spawn
        self.on_exit = on_exit
        cwd.mkdir(parents=True, exist_ok=True)

    def note(self, text: str) -> None:
        with open(self.transcript, "a", encoding="utf-8") as log:
            log.write(text.rstrip("\n") + "\n\n")

    def run(self, argv: list[str], timeout: float,
            cwd: Path | None = None) -> tuple[int, str, float]:
        start = time.monotonic()
        process = subprocess.Popen(
            argv, cwd=cwd or self.cwd, env=self.env, stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
            start_new_session=True)
        if self.on_spawn is not None:
            self.on_spawn(process.pid)
        try:
            try:
                output, _ = process.communicate(timeout=timeout)
                code = process.returncode
            except subprocess.TimeoutExpired:
                kill_group(process.pid, 2)
                output, _ = process.communicate()
                output += "\n[the runner killed the command at its time limit]"
                code = 124
            except BaseException:
                kill_group(process.pid, 2)
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    pass
                raise
        finally:
            if self.on_exit is not None:
                self.on_exit(process.pid)
        elapsed = time.monotonic() - start
        self.note(f"$ {shlex.join(argv)}\n{output.rstrip()}\n"
                  f"[exit {code}, {elapsed:.2f} s]")
        return code, output, elapsed


# --- Build and test -----------------------------------------------------------


def ctest_timeouts(output: str) -> list[str]:
    """Returns each test target that ctest stopped at its timeout.

    ctest kills such a target, so the target writes no gtest XML, and its
    cases look missing. The name lets a repair and a person see the cause.
    """
    found = []
    for match in CTEST_TIMEOUT_RE.finditer(output):
        if match.group(1) not in found:
            found.append(match.group(1))
    return found


def driver_guard(settings: dict) -> Callable[[], str]:
    """Returns a check that names each running driver process, or "".

    It uses the process check that the runner uses after an agent task.
    """
    name = driver_process(settings)

    def find() -> str:
        found = pids_named(name)
        return f"a {name} process runs: {found}" if found else ""
    return find


def build_and_test(shell: Shell, colcon: list[str], worktree: Path,
                   timeout_s: float, package: str, test_names: list[str],
                   ids: tuple[str, str],
                   prebuilds: list[tuple[str, str, str, str]],
                   guard: tuple[str, Callable[[], str]] | None = None) -> dict:
    """Builds the prebuilds that are missing, then builds and tests package.

    guard is an optional check id and a function that returns a problem or
    "". It runs right before and right after the colcon test. A problem
    fails the check with that id, and a file change cannot repair it.
    """
    checks = []

    def record(check: str, passed: bool, detail: str) -> bool:
        checks.append({"id": check, "passed": passed, "detail": detail})
        shell.note(f"# check {check}: {'PASS' if passed else 'FAIL'} {detail}")
        return passed

    def colcon_run(*args: str) -> tuple[int, str]:
        code, output, _ = shell.run([*colcon, *args], timeout_s, cwd=worktree)
        return code, output

    for check_id, prebuild, needed, purpose in prebuilds:
        if not (worktree / needed).exists():
            code, _ = colcon_run("build", "--symlink-install",
                                 "--packages-select", prebuild)
            if not record(check_id, code == 0,
                          f"build of {prebuild} for {purpose} ended with "
                          f"exit {code}"):
                return {"passed": False, "checks": checks, "repairable": False}

    build_id, test_id = ids
    code, _ = colcon_run("build", "--symlink-install", "--packages-select",
                         package, "--event-handlers", "console_cohesion+")
    if not record(build_id, code == 0,
                  f"colcon build --packages-select {package} ended with "
                  f"exit {code}"):
        return {"passed": False, "checks": checks, "repairable": True}

    if guard is not None:
        problem = guard[1]()
        if problem:
            record(guard[0], False, f"before colcon test: {problem}")
            return {"passed": False, "checks": checks, "repairable": False}
    code, test_output = colcon_run("test", "--packages-select", package,
                                   "--return-code-on-test-failure",
                                   "--event-handlers", "console_cohesion+")
    timeouts = ctest_timeouts(test_output)
    result_code, output = colcon_run(
        "test-result", "--test-result-base", f"build/{package}", "--verbose")
    match = SUMMARY_RE.search(output)
    counts = tuple(int(x) for x in match.groups()) if match else None
    results = worktree / "build" / package / "test_results"
    texts = ([p.read_text(errors="replace") for p in results.rglob("*.xml")]
             if results.exists() else [])
    named = all(any(name in text for text in texts) for name in test_names)
    passed = (code == 0 and result_code == 0 and counts is not None
              and counts[0] > 0 and counts[1] == 0 and counts[2] == 0
              and named)
    record(test_id, passed,
           f"colcon test exit {code}, test-result exit {result_code}, "
           f"{match.group(0) if match else 'no summary line'}, "
           f"{', '.join(test_names)} results found: {named}"
           + (f"; ctest stopped {', '.join(timeouts)} at its timeout"
              if timeouts else ""))
    # A step that reads no timeout gets the result keys it had before.
    extra = {"timeouts": timeouts} if timeouts else {}
    if guard is not None:
        problem = guard[1]()
        record(guard[0], not problem,
               f"after colcon test: {problem}" if problem
               else "no driver process before or after colcon test")
        if problem:
            return {"passed": False, "checks": checks, "repairable": False,
                    **extra}
    return {"passed": passed, "checks": checks, "repairable": True, **extra}


def run_stage(run, stage: dict, attempt: dict, out_dir: Path) -> None:
    """The handler of a build stage."""
    step = run.step
    log_dir = run.log_dir(stage, attempt, out_dir)
    shell = Shell(run.env(), log_dir, log_dir / "commands.log")
    result = build_and_test(
        shell, run.settings["build"]["colcon"], run.worktree,
        run.settings["build"]["timeout_s"], step.package, step.test_names,
        step.build_checks, step.prebuilds)
    # The build adds this worktree's overlay, so the next stage sources the
    # environment again.
    run.env_cache = None
    result["log_dir"] = attempt["log_dir"]
    attempt["result"] = result
    run.event(f"{stage['id']} {'passed' if result['passed'] else 'failed'}"
              f": {result['checks'][-1]['detail']}")


# --- gtest results ------------------------------------------------------------


def gtest_results(xml_path: Path, package: str) -> dict[str, str]:
    """Returns the result of each Suite.Case in a gtest XML file.

    The result is passed, failed, skipped, or disabled. ament puts the
    package name before each class name, so the function removes it. A
    missing or broken file gives no cases.
    """
    try:
        root = ElementTree.parse(xml_path).getroot()
    except (OSError, ElementTree.ParseError):
        return {}
    results = {}
    for case in root.iter("testcase"):
        suite = case.get("classname", "")
        if suite.startswith(package + "."):
            suite = suite[len(package) + 1:]
        name = f"{suite}.{case.get('name', '')}"
        children = {child.tag for child in case}
        if "failure" in children or "error" in children:
            results[name] = "failed"
        elif "skipped" in children or case.get("result") == "skipped":
            results[name] = "skipped"
        elif case.get("status") == "notrun" or \
                case.get("result") == "suppressed":
            results[name] = "disabled"
        else:
            results[name] = "passed"
    return results


def case_check(results: dict[str, str], required: list[str]) -> tuple:
    """Passes when each required case passed. A missing case fails."""
    bad = {name: results.get(name, "missing") for name in required
           if results.get(name) != "passed"}
    if not bad:
        return True, f"each of the {len(required)} required cases passed"
    return False, (f"{len(bad)} of {len(required)} required cases did not "
                   f"pass: " + ", ".join(f"{n} {r}" for n, r in bad.items()))


def repeat_test(shell: Shell, colcon: list[str], worktree: Path,
                package: str, target: str, runs: int, required: list[str],
                timeout_s: float, keep: Path,
                guard: Callable[[], str] | None = None) -> dict:
    """Runs one test target of package up to runs times, one run at a time.

    Each run is its own colcon test with a ctest filter on the target, so
    each run writes its own gtest XML. A ctest --repeat run would leave
    only the XML of its last run, and a failure in an earlier run would
    not show in the cases. The XML of run n is kept as
    <target>.run<n>.gtest.xml in keep.

    A run passes when colcon test exits 0, the XML exists, each required
    case passed, and no other case failed. The runs stop at the first run
    that does not pass. The result names that run and its cases that did
    not pass. guard runs before the first run and after the last one. A
    problem that it returns stops the runs and is in result["guard"]. A run
    that ctest stopped at its timeout names the target in its timeouts.
    """
    xml = worktree / "build" / package / "test_results" / package / \
        f"{target}.gtest.xml"
    keep.mkdir(parents=True, exist_ok=True)
    result: dict = {"target": target, "runs": [], "wanted": runs,
                    "failed_run": None, "failed_cases": {}, "guard": ""}
    problem = guard() if guard else ""
    if problem:
        result["guard"] = f"before the first run: {problem}"
    for number in range(1, runs + 1):
        if problem:
            break
        # A stale file from an earlier run must not count for this one.
        xml.unlink(missing_ok=True)
        code, output, elapsed = shell.run(
            [*colcon, "test", "--packages-select", package,
             "--ctest-args", "-R", f"^{re.escape(target)}$",
             "--return-code-on-test-failure",
             "--event-handlers", "console_cohesion+"],
            timeout_s, cwd=worktree)
        timeouts = ctest_timeouts(output)
        cases = gtest_results(xml, package)
        if xml.is_file():
            shutil.copyfile(xml, keep / f"{target}.run{number}.gtest.xml")
        bad = {name: cases.get(name, "missing") for name in required
               if cases.get(name) != "passed"}
        bad.update({name: state for name, state in cases.items()
                    if state != "passed" and name not in bad})
        result["runs"].append({"n": number, "exit": code,
                               "seconds": round(elapsed, 2), "cases": cases,
                               **({"timeouts": timeouts} if timeouts else {})})
        shell.note(f"# run {number} of {runs} of {target}: exit {code}, "
                   f"{len(cases)} cases, not passed: {bad or 'none'}")
        if code != 0 or not cases or bad:
            result["failed_run"] = number
            result["failed_cases"] = bad
            break
    if guard and not problem:
        problem = guard()
        if problem:
            result["guard"] = f"after the runs: {problem}"
    result["passed"] = (result["failed_run"] is None and not result["guard"]
                        and len(result["runs"]) == runs)
    return result


# --- Builds outside the worktree ----------------------------------------------


def colcon_cmake_args(env: dict[str, str]) -> list[str]:
    """Returns build.cmake-args from the colcon defaults file of env.

    A --cmake-args option on the command line replaces these defaults, so a
    build that adds its own flags passes them again. colcon itself needs
    PyYAML, so the Python of env can read the file.
    """
    path = env.get("COLCON_DEFAULTS_FILE")
    if not path or not Path(path).is_file():
        return []
    code = ("import json, sys, yaml; "
            "data = yaml.safe_load(open(sys.argv[1])) or {}; "
            "print(json.dumps((data.get('build') or {}).get('cmake-args') "
            "or []))")
    result = subprocess.run(["python3", "-c", code, path], env=env,
                            capture_output=True, text=True, timeout=60)
    if result.returncode != 0:
        raise RuntimeError(f"cannot read {path}: {result.stderr.strip()}")
    return [str(arg) for arg in json.loads(result.stdout)]


def fresh_build(shell: Shell, colcon: list[str], worktree: Path,
                folder: Path, package: str, timeout_s: float,
                extra_args: list[str]) -> tuple[int, str]:
    """Builds package from scratch into folder/b and folder/i.

    A fresh build base compiles each file, so the output holds the warnings
    of each file and not only of the changed ones.
    """
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    args = [*colcon_cmake_args(shell.env), *extra_args]
    code, output, _ = shell.run(
        [*colcon, "build", "--packages-select", package,
         "--build-base", str(folder / "b"), "--install-base",
         str(folder / "i"), "--event-handlers", "console_cohesion+",
         *(["--cmake-args", *args] if args else [])],
        timeout_s, cwd=worktree)
    return code, output


def parse_warnings(output: str, source_root: Path) -> list[dict]:
    """Returns each compiler warning in output once.

    A file under source_root gets a path relative to it. A header warning repeats for each file that includes the header. The
    same file, line, column, flag, and text count as one warning.
    """
    seen, found = set(), []
    for line in output.splitlines():
        match = WARNING_RE.match(line.strip())
        if not match:
            continue
        path = Path(match["file"])
        try:
            rel = str(path.resolve().relative_to(source_root.resolve()))
        except ValueError:
            rel = str(path)
        key = (rel, match["line"], match["col"], match["flag"],
               match["text"])
        if key not in seen:
            seen.add(key)
            found.append({"file": rel, "line": int(match["line"]),
                          "col": int(match["col"]), "flag": match["flag"],
                          "text": match["text"]})
    return found


def new_warnings(baseline: list[dict], current: list[dict]) -> list[dict]:
    """Returns the warnings in current that baseline does not have.

    The comparison ignores line and column numbers, so a warning that only
    moved is not new. It counts each (file, flag, text), so a second copy
    of an old warning is new.
    """
    def key(w: dict) -> tuple:
        return (w["file"], w["flag"], w["text"])

    def place(w: dict) -> tuple:
        return (*key(w), w["line"], w["col"])

    # A warning at its old place uses up a baseline copy first, so that the
    # new copy is the one that the result names.
    budget = Counter(map(key, baseline))
    exact = Counter(map(place, baseline))
    old = set()
    for index, warning in enumerate(current):
        if exact[place(warning)] > 0 and budget[key(warning)] > 0:
            exact[place(warning)] -= 1
            budget[key(warning)] -= 1
            old.add(index)
    found = []
    for index, warning in enumerate(current):
        if index in old:
            continue
        if budget[key(warning)] > 0:
            budget[key(warning)] -= 1
        else:
            found.append(warning)
    return found


def warning_build(shell: Shell, colcon: list[str], worktree: Path,
                  folder: Path, package: str, timeout_s: float) -> dict:
    """Builds package from scratch and returns its warnings."""
    code, output = fresh_build(shell, colcon, worktree, folder, package,
                               timeout_s, [])
    found = parse_warnings(output, worktree / "src" / package)
    # gtest compiles from the vendor sources once a test exists. Its
    # warnings are not in the package, and the base has none to compare.
    inside = [w for w in found if not Path(w["file"]).is_absolute()]
    outside = [w for w in found if Path(w["file"]).is_absolute()]
    shell.note(f"# {len(inside)} warnings in the files of {package}, "
               f"{len(outside)} in other files, in the full build")
    return {"exit": code, "warnings": inside, "outside": outside}


def sanitizer_test(shell: Shell, colcon: list[str], worktree: Path,
                   folder: Path, package: str, sanitizer: str,
                   targets: list[str], prefix: list[str],
                   timeout_s: float) -> dict:
    """Builds package with -fsanitize=<sanitizer> and runs targets.

    The test runs under prefix, for example setarch with -R. The result has
    the build exit, the test exit, the gtest result of each case, the
    sanitizer reports of each case, and the fatal start lines. It also
    names each target that ctest stopped at its timeout, if one was.
    """
    flag = f"-fsanitize={sanitizer}"
    code, _ = fresh_build(
        shell, colcon, worktree, folder, package, timeout_s,
        [f"-DCMAKE_CXX_FLAGS={flag} -g -O1 -fno-omit-frame-pointer",
         f"-DCMAKE_EXE_LINKER_FLAGS={flag}",
         f"-DCMAKE_SHARED_LINKER_FLAGS={flag}", "-DBUILD_TESTING=ON"])
    result = {"build_exit": code, "test_exit": None, "cases": {},
              "reports": {}, "fatal": []}
    if code != 0:
        return result
    pattern = "^(" + "|".join(map(re.escape, targets)) + ")$"
    code, output, _ = shell.run(
        [*prefix, *colcon, "test", "--packages-select", package,
         "--build-base", str(folder / "b"), "--install-base",
         str(folder / "i"), "--ctest-args", "-R", pattern,
         "--return-code-on-test-failure",
         "--event-handlers", "console_cohesion+"],
        timeout_s, cwd=worktree)
    result["test_exit"] = code
    result["fatal"] = SANITIZER_FATAL_RE.findall(output)
    timeouts = ctest_timeouts(output)
    if timeouts:
        result["timeouts"] = timeouts
    base = folder / "b" / package
    for target in targets:
        xml = base / "test_results" / package / f"{target}.gtest.xml"
        result["cases"].update(gtest_results(xml, package))
        text_path = base / "ament_cmake_gtest" / f"{target}.txt"
        text = (text_path.read_text(errors="replace")
                if text_path.exists() else "")
        result["fatal"] += SANITIZER_FATAL_RE.findall(text)
        for case, lines in sanitizer_reports(text).items():
            result["reports"].setdefault(case, []).extend(lines)
    result["fatal"] = sorted(set(result["fatal"]))
    return result


def sanitizer_reports(output: str) -> dict[str, list[str]]:
    """Returns the sanitizer report lines of each gtest case in output.

    A sanitizer writes its report while the case runs, between the RUN line
    and the end line of the case. A report outside each case goes under the
    key "outside a case".
    """
    reports: dict[str, list[str]] = {}
    current = None
    for line in output.splitlines():
        start = CASE_START_RE.match(line)
        if start:
            current = start.group(1)
            continue
        if CASE_END_RE.match(line):
            current = None
            continue
        match = SANITIZER_REPORT_RE.search(line)
        if match:
            reports.setdefault(current or "outside a case", []).append(
                match.group(0).strip())
    return reports


# --- Installed consumer -------------------------------------------------------


def cmake_errors(output: str, limit: int = 6) -> list[str]:
    """Returns each CMake error with up to limit indented message lines
    below it, on one line, so that a check detail shows the cause and not
    only the place."""
    found, lines = [], output.splitlines()
    for index, line in enumerate(lines):
        if not line.startswith("CMake Error"):
            continue
        text = [line.strip()]
        for after in lines[index + 1:]:
            if not after.strip():
                continue
            if not after[0].isspace() or len(text) > limit:
                break
            text.append(after.strip())
        found.append(" ".join(text))
    return found


def installed_consumer(shell: Shell, project: Path, folder: Path,
                       setup: Path, timeout_s: float) -> dict:
    """Configures and builds the separate CMake project at project into
    folder, with setup sourced first, as a consumer of the installed
    package would.

    folder is deleted first, so each call configures from scratch. The
    result has the exit of each step, the CMake error lines, and the linker
    lines for an undefined symbol.
    """
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    script = 'source "$1" && shift && exec "$@"'
    result = {"configure_exit": None, "build_exit": None, "errors": [],
              "undefined": []}
    code, output, _ = shell.run(
        ["bash", "-c", script, "_", str(setup), "cmake", "-S", str(project),
         "-B", str(folder)], timeout_s, cwd=folder)
    result["configure_exit"] = code
    result["errors"] = cmake_errors(output)
    if code != 0:
        return result
    code, output, _ = shell.run(
        ["bash", "-c", script, "_", str(setup), "cmake", "--build",
         str(folder)], timeout_s, cwd=folder)
    result["build_exit"] = code
    result["errors"] = [line.strip() for line in output.splitlines()
                        if "error" in line.lower()]
    result["undefined"] = [line.strip() for line in
                           UNDEFINED_RE.findall(output)]
    return result
