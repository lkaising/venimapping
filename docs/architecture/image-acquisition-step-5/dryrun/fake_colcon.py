# ------------------------------------------------------------------------------
#  Filename: fake_colcon.py
#
#  Purpose:  Stands in for colcon in the step 5 dry run. The build prints
#            compiler warnings and errors from markers in the package files,
#            fails at configure when the step 5 block links rclcpp past its
#            configure-time check, and installs the headers, the manifest,
#            the setup file, and an export file that names each target of an
#            install call with EXPORT. The test writes a gtest XML file and a
#            test output file for each ament_add_gtest target, also for each
#            repeated run of one target and for each sanitizer build, with
#            case results, sanitizer reports, and ctest timeouts from the
#            markers. Each call records the test domain and discovery range
#            that it sees.
#
#  Usage:    python3 fake_colcon.py <build|test|test-result> [options]
#
#  Copyright (C) 2026 Logan Kaising.  All rights reserved.
# ------------------------------------------------------------------------------

from __future__ import annotations

import ctypes
import json
import os
import re
import shutil
import subprocess
import sys
import time
import xml.etree.ElementTree as ElementTree
from pathlib import Path

sys.dont_write_bytecode = True
from fake_cmake import configure_error  # noqa: E402

PACKAGE = "venimapping_camera"
PKG = Path("src") / PACKAGE
STATE = Path(os.environ["HARNESS_FAKE_STATE"])
SCENARIO = Path(os.environ["HARNESS_FAKE_SCENARIO"])
HARNESS_DRYRUN = (Path(__file__).resolve().parents[2]
                  / "image-acquisition-harness" / "dryrun")
# The personality bit that setarch -R sets.
ADDR_NO_RANDOMIZE = 0x0040000
CASE_RE = re.compile(r"^TEST(?:_F)?\((\w+), (\w+)\)", re.MULTILINE)
TARGET_RE = re.compile(r"ament_add_gtest\((\w+)\s+(\S+?)[\s)]")
INSTALL_RE = re.compile(r"install\(\s*TARGETS\s+([^)]*?)\s+EXPORT\s")
# A vendor file outside the package, which gtest compiles once a test exists.
VENDOR_WARNING = ("/opt/fake/gtest_vendor/src/gtest-all.cc:42:3: warning: "
                  "extra ';' [-Wpedantic]")
REPORTS = {
    "thread": ["==================",
               "WARNING: ThreadSanitizer: data race (pid=4242)",
               "  Write of size 8 at 0x7b0400000000 by thread T1:",
               "=================="],
    "address": ["=================================================="
                "===============",
                "==4242==ERROR: AddressSanitizer: heap-use-after-free on "
                "address 0x602000000010",
                "READ of size 4 at 0x602000000010 thread T0"],
}


def scenario() -> dict:
    return json.loads(SCENARIO.read_text()).get("colcon", {})


def option(args: list[str], name: str, default: str) -> str:
    return args[args.index(name) + 1] if name in args else default


def rest(args: list[str], name: str) -> list[str]:
    if name not in args:
        return []
    found = []
    for arg in args[args.index(name) + 1:]:
        if arg.startswith("--") and not arg.startswith("--gtest"):
            break
        found.append(arg)
    return found


def no_randomize() -> bool:
    libc = ctypes.CDLL(None)
    return bool(libc.personality(0xFFFFFFFF) & ADDR_NO_RANDOMIZE)


def log_call(command: str, args: list[str]) -> None:
    with open(STATE / "colcon.log", "a", encoding="utf-8") as log:
        log.write(json.dumps({
            "command": command, "args": args,
            "domain": os.environ.get("ROS_DOMAIN_ID"),
            "range": os.environ.get("ROS_AUTOMATIC_DISCOVERY_RANGE"),
            "no_randomize": no_randomize()}) + "\n")


def package_files() -> list[Path]:
    return sorted(p for p in PKG.rglob("*") if p.is_file())


def marks(kind: str) -> set[str]:
    """Returns the values of one marker kind in each package file."""
    found = set()
    for path in package_files():
        found |= set(re.findall(rf"DRYRUN-{kind}: (\S+)",
                                path.read_text(errors="replace")))
    return found


def start_decoy() -> None:
    """Starts a fake driver once, as a process that runs during a build."""
    marker = STATE / "build-decoy-started"
    if marker.exists():
        return
    marker.write_text("1")
    subprocess.Popen([sys.executable, str(HARNESS_DRYRUN / "vimbax_camera_node")],
                     env={**os.environ, "HARNESS_DECOY": "1"},
                     start_new_session=True, stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    # The decoy writes its pid when it runs, so the build ends after that.
    deadline = time.time() + 10
    while not (STATE / "decoy.pid").exists() and time.time() < deadline:
        time.sleep(0.05)


# --- Build --------------------------------------------------------------------


def install(base: Path) -> None:
    """Installs the headers, the manifest, and the export file."""
    root = base / PACKAGE
    headers = root / "include" / PACKAGE
    shutil.rmtree(headers, ignore_errors=True)
    shutil.copytree(PKG / "include", headers)
    share = root / "share" / PACKAGE
    (share / "cmake").mkdir(parents=True, exist_ok=True)
    shutil.copyfile(PKG / "package.xml", share / "package.xml")
    cmake = (PKG / "CMakeLists.txt").read_text()
    targets = [name for group in INSTALL_RE.findall(cmake)
               for name in group.split()]
    (share / "cmake" / f"export_{PACKAGE}Export.cmake").write_text("".join(
        f"add_library({PACKAGE}::{name} STATIC IMPORTED)\n"
        for name in targets))


def build(args: list[str]) -> int:
    build_base = Path(option(args, "--build-base", "build")) / PACKAGE
    install_base = Path(option(args, "--install-base", "install"))
    cmake_args = rest(args, "--cmake-args")
    build_base.mkdir(parents=True, exist_ok=True)
    print("Starting >>> venimapping_camera")
    error = configure_error((PKG / "CMakeLists.txt").read_text())
    if error:
        print(error)
        print("Failed   <<< venimapping_camera")
        return 1
    lines = []
    errors = False
    for path in package_files():
        text = path.read_text(errors="replace")
        for number, line in enumerate(text.splitlines(), 1):
            where = f"{path.resolve()}:{number}"
            if "BUILD_ERROR" in line:
                lines.append(f"{where}:1: error: dry run build error")
                errors = True
            match = re.search(r"DRYRUN-WARN: (.+)$", line)
            if match:
                warning = (f"{where}:9: warning: {match.group(1).strip()} "
                           f"[-Wunused-variable]")
                # A header warning repeats for each file that includes it.
                lines += [warning] * (2 if path.suffix == ".hpp" else 1)
    if (PKG / "test").is_dir():
        lines.append(VENDOR_WARNING)
    if scenario().get("decoy_on_build") and str(install_base) == "install":
        start_decoy()
    print("\n".join(lines))
    if errors:
        print("Failed   <<< venimapping_camera")
        return 1
    sanitizer = next((m.group(1) for arg in cmake_args
                      for m in [re.search(r"-fsanitize=(\w+)", arg)] if m),
                     "")
    (build_base / "SANITIZER").write_text(sanitizer)
    install(install_base)
    if str(install_base) == "install":
        Path("install/setup.bash").write_text("# fake overlay\n")
    print("Finished <<< venimapping_camera\nSummary: 1 package finished")
    return 0


# --- Test ---------------------------------------------------------------------


def next_repeat(target: str) -> int:
    counter = STATE / f"repeat-{target}.count"
    count = int(counter.read_text()) + 1 if counter.exists() else 1
    counter.write_text(str(count))
    return count


def missing_result(target: str) -> str:
    """The result that ament run_test.py writes before the test runs. It
    stays when ctest stops the target or a sanitizer aborts it."""
    return (f'<?xml version="1.0" encoding="UTF-8"?>\n<testsuite '
            f'name="{PACKAGE}" tests="1" failures="1" time="0.000" errors="0" '
            f'skipped="0">\n  <testcase classname="{PACKAGE}" '
            f'name="{target}.gtest.missing_result" time="0.000">\n    '
            f'<failure message="The test did not generate a result file."/>'
            f'\n  </testcase>\n</testsuite>\n')


def run_target(target: str, source: Path, base: Path, sanitizer: str,
               moment: str, fatal: bool) -> bool:
    """Writes the results of one target. moment names the run for the
    timeout marker: test, repeat@<n>, thread, or address."""
    results = base / "test_results" / PACKAGE
    outputs = base / "ament_cmake_gtest"
    results.mkdir(parents=True, exist_ok=True)
    outputs.mkdir(parents=True, exist_ok=True)
    xml = results / f"{target}.gtest.xml"
    xml.write_text(missing_result(target))
    if fatal:
        (outputs / f"{target}.txt").write_text(
            "FATAL: ThreadSanitizer: unexpected memory mapping "
            "0x626a19621000-0x626a19622000\n")
        return False
    text = source.read_text() if source.is_file() else ""
    found = {kind: set(re.findall(rf"DRYRUN-{kind}: (\S+)", text))
             for kind in ("FAIL", "SKIP", "TSAN", "ASAN", "TIMEOUT")}
    found["FAIL"] |= marks("BREAKS")
    # A flaky case fails in the repeated run with this number.
    flaky = {name: int(n) for name, n in
             re.findall(r"DRYRUN-FLAKY: (\S+)@(\d+)", text)}
    races = found["TSAN"] if sanitizer == "thread" else set()
    aborts = found["ASAN"] if sanitizer == "address" else set()
    suites: dict[str, list] = {}
    output = ["[==========] Running tests."]
    ok = True
    for suite, case in CASE_RE.findall(text):
        name = f"{suite}.{case}"
        output.append(f"[ RUN      ] {name}")
        if moment in found["TIMEOUT"]:
            # ctest kills the target, so it writes no end line and no XML.
            (outputs / f"{target}.txt").write_text("\n".join(output) + "\n")
            print(f"    Start 5: {target}\n5/5 Test #5: {target} "
                  f"......***Timeout  60.02 sec")
            return False
        if name in aborts:
            # AddressSanitizer stops the process at its first report.
            output += REPORTS["address"]
            (outputs / f"{target}.txt").write_text("\n".join(output) + "\n")
            return False
        element = ElementTree.Element(
            "testcase", name=case, status="run", result="completed",
            classname=f"{PACKAGE}.{suite}")
        if name in races:
            output += REPORTS["thread"]
            ok = False
        repeat = int(moment.split("@")[1]) if "@" in moment else None
        if name in found["FAIL"] or (repeat is not None
                                     and flaky.get(name) == repeat):
            ElementTree.SubElement(element, "failure", message="dry run")
            output.append(f"[  FAILED  ] {name} (0 ms)")
            ok = False
        elif name in found["SKIP"]:
            element.set("result", "skipped")
            ElementTree.SubElement(element, "skipped", message="dry run")
            output.append(f"[  SKIPPED ] {name} (0 ms)")
        else:
            output.append(f"[       OK ] {name} (0 ms)")
        suites.setdefault(suite, []).append(element)
    root = ElementTree.Element("testsuites", name="AllTests")
    for suite, cases in suites.items():
        node = ElementTree.SubElement(
            root, "testsuite", name=suite, tests=str(len(cases)),
            failures=str(sum(1 for c in cases if c.find("failure")
                             is not None)), errors="0")
        node.extend(cases)
    ElementTree.ElementTree(root).write(xml, xml_declaration=True)
    if races:
        output.append("ThreadSanitizer: reported 1 warnings")
    (outputs / f"{target}.txt").write_text("\n".join(output) + "\n")
    return ok


def test(args: list[str]) -> int:
    base = Path(option(args, "--build-base", "build")) / PACKAGE
    ctest = rest(args, "--ctest-args")
    pattern = ctest[ctest.index("-R") + 1] if "-R" in ctest else ""
    marker = base / "SANITIZER"
    sanitizer = marker.read_text() if marker.exists() else ""
    # Like the real runtime, ThreadSanitizer cannot start with the address
    # randomization of the workstation unless setarch -R turns it off.
    fatal = sanitizer == "thread" and (scenario().get("tsan_fatal")
                                       or not no_randomize())
    cmake = (PKG / "CMakeLists.txt").read_text()
    ok = True
    for target, source in TARGET_RE.findall(cmake):
        if pattern and not re.search(pattern, target):
            continue
        if sanitizer:
            moment = sanitizer
        elif pattern:
            moment = f"repeat@{next_repeat(target)}"
        else:
            moment = "test"
        passed = run_target(target, PKG / source, base, sanitizer, moment,
                            fatal)
        ok = ok and passed
        print(f"test {target}: {'passed' if passed else 'failed'}")
    return 1 if not ok and "--return-code-on-test-failure" in args else 0


def test_result(args: list[str]) -> int:
    base = Path(option(args, "--test-result-base", f"build/{PACKAGE}"))
    tests = errors = failures = skipped = 0
    for path in base.rglob("*.xml"):
        root = ElementTree.parse(path).getroot()
        for case in root.iter("testcase"):
            tests += 1
            failures += case.find("failure") is not None
            errors += case.find("error") is not None
            skipped += case.find("skipped") is not None
    print(f"Summary: {tests} tests, {errors} errors, {failures} failures, "
          f"{skipped} skipped")
    return 1 if errors or failures else 0


def main() -> int:
    command, args = sys.argv[1], sys.argv[2:]
    log_call(command, args)
    if command == "build":
        return build(args)
    if command == "test":
        return test(args)
    if command == "test-result":
        return test_result(args)
    print(f"fake colcon: unknown command {command}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
