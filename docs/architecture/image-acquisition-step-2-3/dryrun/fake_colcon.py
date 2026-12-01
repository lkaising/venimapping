# ------------------------------------------------------------------------------
#  Filename: fake_colcon.py
#
#  Purpose:  Stands in for colcon in the step 2-3 dry run. The build prints
#            compiler warnings and errors from markers in the package files
#            and installs a probe stand-in. The test writes a gtest XML file
#            and a test output file for each ament_add_gtest target, with
#            case results and ThreadSanitizer reports from the markers.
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
import sys
import xml.etree.ElementTree as ElementTree
from pathlib import Path

sys.dont_write_bytecode = True

PACKAGE = "venimapping_camera"
PKG = Path("src") / PACKAGE
STATE = Path(os.environ["HARNESS_FAKE_STATE"])
SCENARIO = Path(os.environ["HARNESS_FAKE_SCENARIO"])
# The personality bit that setarch -R sets.
ADDR_NO_RANDOMIZE = 0x0040000
CASE_RE = re.compile(r"^TEST(?:_F)?\((\w+), (\w+)\)", re.MULTILINE)
TARGET_RE = re.compile(r"ament_add_gtest\((\w+)\s+(\S+?)[\s)]")
# A vendor file outside the package, which gtest compiles once a test exists.
VENDOR_WARNING = ("/opt/fake/gtest_vendor/src/gtest-all.cc:42:3: warning: "
                  "extra ';' [-Wpedantic]")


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
        log.write(json.dumps({"command": command, "args": args,
                              "no_randomize": no_randomize()}) + "\n")


def package_files() -> list[Path]:
    return sorted(p for p in PKG.rglob("*") if p.is_file())


# --- Build --------------------------------------------------------------------


def build(args: list[str]) -> int:
    build_base = Path(option(args, "--build-base", "build")) / PACKAGE
    install_base = Path(option(args, "--install-base", "install"))
    cmake = rest(args, "--cmake-args")
    build_base.mkdir(parents=True, exist_ok=True)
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
    print("Starting >>> venimapping_camera")
    print("\n".join(lines))
    if errors:
        print("Failed   <<< venimapping_camera")
        return 1
    sanitizer = next((m.group(1) for arg in cmake
                      for m in [re.search(r"-fsanitize=(\w+)", arg)] if m),
                     "")
    (build_base / "SANITIZER").write_text(sanitizer)
    probe = install_base / PACKAGE / "lib" / PACKAGE
    probe.mkdir(parents=True, exist_ok=True)
    (probe / "camera_gateway_probe").write_text("fake\n")
    if str(install_base) == "install":
        Path("install/setup.bash").write_text("# fake overlay\n")
    print("Finished <<< venimapping_camera\nSummary: 1 package finished")
    return 0


# --- Test ---------------------------------------------------------------------


def missing_result(target: str) -> str:
    return (f'<testsuite name="{PACKAGE}" tests="1" failures="0" errors="1" '
            f'skipped="0"><testcase classname="{PACKAGE}" '
            f'name="{target}.missing_result"><error message="The test did '
            f'not generate a result file"/></testcase></testsuite>\n')


def run_target(target: str, source: Path, sanitizer: str, base: Path,
               fatal: bool) -> bool:
    results = base / "test_results" / PACKAGE
    outputs = base / "ament_cmake_gtest"
    results.mkdir(parents=True, exist_ok=True)
    outputs.mkdir(parents=True, exist_ok=True)
    xml = results / f"{target}.gtest.xml"
    if fatal:
        (outputs / f"{target}.txt").write_text(
            "FATAL: ThreadSanitizer: unexpected memory mapping "
            "0x626a19621000-0x626a19622000\n")
        xml.write_text(missing_result(target))
        return False
    text = source.read_text() if source.is_file() else ""
    marks = {kind: set(re.findall(rf"DRYRUN-{kind}: (\S+)", text))
             for kind in ("FAIL", "SKIP", "RACE")}
    suites: dict[str, list] = {}
    output = ["[==========] Running tests."]
    ok = True
    for suite, case in CASE_RE.findall(text):
        name = f"{suite}.{case}"
        output.append(f"[ RUN      ] {name}")
        element = ElementTree.Element(
            "testcase", name=case, status="run", result="completed",
            classname=f"{PACKAGE}.{suite}")
        if sanitizer == "thread" and name in marks["RACE"]:
            output += ["==================",
                       "WARNING: ThreadSanitizer: data race (pid=4242)",
                       "  Write of size 8 at 0x7b0400000000 by thread T1:",
                       "=================="]
            ok = False
        if name in marks["FAIL"]:
            ElementTree.SubElement(element, "failure", message="dry run")
            output.append(f"[  FAILED  ] {name} (0 ms)")
            ok = False
        elif name in marks["SKIP"]:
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
    if sanitizer == "thread" and not ok and marks["RACE"]:
        output.append("ThreadSanitizer: reported 1 warnings")
    (outputs / f"{target}.txt").write_text("\n".join(output) + "\n")
    return ok


def test(args: list[str]) -> int:
    base = Path(option(args, "--build-base", "build")) / PACKAGE
    ctest = rest(args, "--ctest-args")
    pattern = ctest[ctest.index("-R") + 1] if "-R" in ctest else ""
    marker = base / "SANITIZER"
    sanitizer = marker.read_text() if marker.exists() else ""
    cmake = (PKG / "CMakeLists.txt").read_text()
    # Like the real runtime, ThreadSanitizer cannot start with the address
    # randomization of the workstation unless setarch -R turns it off.
    fatal = sanitizer == "thread" and (scenario().get("tsan_fatal")
                                       or not no_randomize())
    ok = True
    for target, source in TARGET_RE.findall(cmake):
        if pattern and not re.search(pattern, target):
            continue
        passed = run_target(target, PKG / source, sanitizer, base, fatal)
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
