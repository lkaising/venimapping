# ------------------------------------------------------------------------------
#  Filename: fake_colcon.py
#
#  Purpose:  Stands in for colcon in the step 4 quality dry run. It is the
#            step 4 fake colcon with one change: the scenario can name the
#            number of the worktree build that starts a fake driver, so that
#            a driver can start during a check stage. The build prints
#            compiler warnings and errors from markers in the package files,
#            and installs the probe, the headers, the manifest, and an export
#            file that names each target of an install call with EXPORT. The
#            test writes a gtest XML file and a test output file for each
#            ament_add_gtest target, also for each repeated run of one
#            target, with case results from the markers. Each call records
#            the test domain and discovery range that it sees.
#
#  Usage:    python3 fake_colcon.py <build|test|test-result> [options]
#
#  Copyright (C) 2026 Logan Kaising.  All rights reserved.
# ------------------------------------------------------------------------------

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from xml.etree import ElementTree

sys.dont_write_bytecode = True

PACKAGE = "venimapping_camera"
PKG = Path("src") / PACKAGE
STATE = Path(os.environ["HARNESS_FAKE_STATE"])
SCENARIO = Path(os.environ["HARNESS_FAKE_SCENARIO"])
HARNESS_DRYRUN = (
    Path(__file__).resolve().parents[2] / "image-acquisition-harness" / "dryrun"
)
CASE_RE = re.compile(r"^TEST(?:_F)?\((\w+), (\w+)\)", re.MULTILINE)
TARGET_RE = re.compile(r"ament_add_gtest\((\w+)\s+(\S+?)[\s)]")
INSTALL_RE = re.compile(r"install\(\s*TARGETS\s+([^)]*?)\s+EXPORT\s")
# A vendor file outside the package, which gtest compiles once a test exists.
VENDOR_WARNING = (
    "/opt/fake/gtest_vendor/src/gtest-all.cc:42:3: warning: extra ';' [-Wpedantic]"
)


def scenario() -> dict:
    return json.loads(SCENARIO.read_text()).get("colcon", {})


def option(args: list[str], name: str, default: str) -> str:
    return args[args.index(name) + 1] if name in args else default


def rest(args: list[str], name: str) -> list[str]:
    if name not in args:
        return []
    found = []
    for arg in args[args.index(name) + 1 :]:
        if arg.startswith("--") and not arg.startswith("--gtest"):
            break
        found.append(arg)
    return found


def log_call(command: str, args: list[str]) -> None:
    with open(STATE / "colcon.log", "a", encoding="utf-8") as log:
        log.write(
            json.dumps(
                {
                    "command": command,
                    "args": args,
                    "domain": os.environ.get("ROS_DOMAIN_ID"),
                    "range": os.environ.get("ROS_AUTOMATIC_DISCOVERY_RANGE"),
                }
            )
            + "\n"
        )


def package_files() -> list[Path]:
    return sorted(p for p in PKG.rglob("*") if p.is_file())


def start_decoy() -> None:
    """Starts a fake driver once, as a process that runs during a build."""
    marker = STATE / "build-decoy-started"
    if marker.exists():
        return
    marker.write_text("1")
    subprocess.Popen(
        [sys.executable, str(HARNESS_DRYRUN / "vimbax_camera_node")],
        env={**os.environ, "HARNESS_DECOY": "1"},
        start_new_session=True,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    # The decoy writes its pid when it runs, so the build ends after that.
    deadline = time.time() + 10
    while not (STATE / "decoy.pid").exists() and time.time() < deadline:
        time.sleep(0.05)


# --- Build --------------------------------------------------------------------


def install(base: Path) -> None:
    """Installs the probe, the headers, the manifest, and the export file."""
    root = base / PACKAGE
    probe = root / "lib" / PACKAGE
    probe.mkdir(parents=True, exist_ok=True)
    (probe / "camera_gateway_probe").write_text("fake\n")
    headers = root / "include" / PACKAGE
    shutil.rmtree(headers, ignore_errors=True)
    shutil.copytree(PKG / "include", headers)
    share = root / "share" / PACKAGE
    (share / "cmake").mkdir(parents=True, exist_ok=True)
    shutil.copyfile(PKG / "package.xml", share / "package.xml")
    cmake = (PKG / "CMakeLists.txt").read_text()
    targets = [name for group in INSTALL_RE.findall(cmake) for name in group.split()]
    (share / "cmake" / f"export_{PACKAGE}Export.cmake").write_text(
        "".join(f"add_library({PACKAGE}::{name} SHARED IMPORTED)\n" for name in targets)
    )


def build(args: list[str]) -> int:
    build_base = Path(option(args, "--build-base", "build")) / PACKAGE
    install_base = Path(option(args, "--install-base", "install"))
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
                warning = (
                    f"{where}:9: warning: {match.group(1).strip()} [-Wunused-variable]"
                )
                # A header warning repeats for each file that includes it.
                lines += [warning] * (2 if path.suffix == ".hpp" else 1)
    if (PKG / "test").is_dir():
        lines.append(VENDOR_WARNING)
    if str(install_base) == "install" and scenario().get("decoy_on_build"):
        counter = STATE / "worktree-builds.count"
        count = int(counter.read_text()) + 1 if counter.exists() else 1
        counter.write_text(str(count))
        if count >= int(scenario()["decoy_on_build"]):
            start_decoy()
    print("Starting >>> venimapping_camera")
    print("\n".join(lines))
    if errors:
        print("Failed   <<< venimapping_camera")
        return 1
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


def run_target(target: str, source: Path, base: Path, repeat: int | None) -> bool:
    results = base / "test_results" / PACKAGE
    outputs = base / "ament_cmake_gtest"
    results.mkdir(parents=True, exist_ok=True)
    outputs.mkdir(parents=True, exist_ok=True)
    xml = results / f"{target}.gtest.xml"
    text = source.read_text() if source.is_file() else ""
    marks = {
        kind: set(re.findall(rf"DRYRUN-{kind}: (\S+)", text))
        for kind in ("FAIL", "SKIP")
    }
    # A flaky case fails in the repeated run with this number.
    flaky = {name: int(n) for name, n in re.findall(r"DRYRUN-FLAKY: (\S+)@(\d+)", text)}
    suites: dict[str, list] = {}
    output = ["[==========] Running tests."]
    ok = True
    for suite, case in CASE_RE.findall(text):
        name = f"{suite}.{case}"
        output.append(f"[ RUN      ] {name}")
        element = ElementTree.Element(
            "testcase",
            name=case,
            status="run",
            result="completed",
            classname=f"{PACKAGE}.{suite}",
        )
        if name in marks["FAIL"] or (repeat is not None and flaky.get(name) == repeat):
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
            root,
            "testsuite",
            name=suite,
            tests=str(len(cases)),
            failures=str(sum(1 for c in cases if c.find("failure") is not None)),
            errors="0",
        )
        node.extend(cases)
    ElementTree.ElementTree(root).write(xml, xml_declaration=True)
    (outputs / f"{target}.txt").write_text("\n".join(output) + "\n")
    return ok


def test(args: list[str]) -> int:
    base = Path(option(args, "--build-base", "build")) / PACKAGE
    ctest = rest(args, "--ctest-args")
    pattern = ctest[ctest.index("-R") + 1] if "-R" in ctest else ""
    cmake = (PKG / "CMakeLists.txt").read_text()
    ok = True
    for target, source in TARGET_RE.findall(cmake):
        if pattern and not re.search(pattern, target):
            continue
        repeat = next_repeat(target) if pattern else None
        passed = run_target(target, PKG / source, base, repeat)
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
    print(
        f"Summary: {tests} tests, {errors} errors, {failures} failures, "
        f"{skipped} skipped"
    )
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
