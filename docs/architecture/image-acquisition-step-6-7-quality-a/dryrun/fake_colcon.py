# ------------------------------------------------------------------------------
#  Filename: fake_colcon.py
#
#  Purpose:  Stands in for colcon in the step 6-7 quality dry runs. Parses
#            multi-source ament_add_gtest targets, prints compiler warnings
#            and errors from markers, installs the probe, headers, manifest,
#            export file, and setup.bash, and runs plain, repeated, and
#            ThreadSanitizer / AddressSanitizer gtest targets with marker
#            injection and realistic gtest XML runtimes (for Q16 and info-only
#            sanitizer times). Logs domain, range, ASLR state, and sanitizer
#            options for every call.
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
# The personality bit that setarch -R sets.
ADDR_NO_RANDOMIZE = 0x0040000
CASE_RE = re.compile(r"^\s*TEST(?:_F|_P)?\(\s*(\w+)\s*,\s*(\w+)\s*\)", re.MULTILINE)
INSTALL_RE = re.compile(r"install\(\s*TARGETS\s+([^)]*?)\s+EXPORT\s")
VENDOR_WARNING = (
    "/opt/fake/gtest_vendor/src/gtest-all.cc:42:3: warning: extra ';' [-Wpedantic]"
)
REPORTS = {
    "thread": [
        "==================",
        "WARNING: ThreadSanitizer: data race (pid=4242)",
        "  Write of size 8 at 0x7b0400000000 by thread T1:",
        "==================",
    ],
    "address": [
        "=================================================================",
        "==4242==ERROR: AddressSanitizer: heap-use-after-free on address 0x602000000010",
        "READ of size 4 at 0x602000000010 thread T0",
    ],
}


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


def no_randomize() -> bool:
    libc = ctypes.CDLL(None)
    return bool(libc.personality(0xFFFFFFFF) & ADDR_NO_RANDOMIZE)


def log_call(command: str, args: list[str]) -> None:
    with open(STATE / "colcon.log", "a", encoding="utf-8") as log:
        log.write(
            json.dumps(
                {
                    "command": command,
                    "args": args,
                    "domain": os.environ.get("ROS_DOMAIN_ID"),
                    "range": os.environ.get("ROS_AUTOMATIC_DISCOVERY_RANGE"),
                    "no_randomize": no_randomize(),
                    "tsan_options": os.environ.get("TSAN_OPTIONS"),
                    "asan_options": os.environ.get("ASAN_OPTIONS"),
                }
            )
            + "\n"
        )


def package_files() -> list[Path]:
    return sorted(p for p in PKG.rglob("*") if p.is_file())


def marks(kind: str) -> set[str]:
    """Returns the values of one marker kind across all package files."""
    found: set[str] = set()
    for path in package_files():
        found |= set(
            re.findall(rf"DRYRUN-{kind}: (\S+)", path.read_text(errors="replace"))
        )
    return found


def flaky_marks() -> dict[str, int]:
    """Returns {Suite.Case: repeat_number} across all package files."""
    found: dict[str, int] = {}
    for path in package_files():
        for name, n in re.findall(
            r"DRYRUN-FLAKY: (\S+)@(\d+)", path.read_text(errors="replace")
        ):
            found[name] = int(n)
    return found


def slow_marks() -> dict[str, float]:
    """Parses DRYRUN-SLOW: <moment>=<seconds> markers (e.g. test=31.5 or
    repeat@18=30.0)."""
    found: dict[str, float] = {}
    for path in package_files():
        for moment, secs in re.findall(
            r"DRYRUN-SLOW: (\S+)=([0-9]+(?:\.[0-9]+)?)",
            path.read_text(errors="replace"),
        ):
            found[moment] = float(secs)
    return found


def gtest_targets(cmake_text: str) -> list[tuple[str, list[Path]]]:
    """Parses each ament_add_gtest(target src1.cpp src2.cpp ...) call."""
    lines = [re.sub(r"(^|\s)#.*$", "", line) for line in cmake_text.splitlines()]
    flat = " ".join(lines)
    found: list[tuple[str, list[Path]]] = []
    index = 0
    pattern = re.compile(r"\bament_add_gtest\s*\(")
    while True:
        match = pattern.search(flat, index)
        if not match:
            return found
        depth, end = 0, match.end() - 1
        for end in range(match.end() - 1, len(flat)):
            depth += {"(": 1, ")": -1}.get(flat[end], 0)
            if depth == 0:
                break
        tokens = flat[match.end() : end].split()
        if tokens:
            target = tokens[0]
            sources = [
                PKG / tok.strip('"')
                for tok in tokens[1:]
                if tok.strip('"').endswith(".cpp")
            ]
            found.append((target, sources))
        index = end + 1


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
        "".join(f"add_library({PACKAGE}::{name} STATIC IMPORTED)\n" for name in targets)
    )


def build(args: list[str]) -> int:
    build_base = Path(option(args, "--build-base", "build")) / PACKAGE
    install_base = Path(option(args, "--install-base", "install"))
    cmake_args = rest(args, "--cmake-args")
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
    sanitizer = next(
        (
            m.group(1)
            for arg in cmake_args
            for m in [re.search(r"-fsanitize=(\w+)", arg)]
            if m
        ),
        "",
    )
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
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        f'<testsuite name="{PACKAGE}" tests="1" failures="1" time="0.000" '
        'errors="0" skipped="0">\n'
        f'  <testcase classname="{PACKAGE}" name="{target}.gtest.missing_result" '
        'time="0.000">\n'
        '    <failure message="The test did not generate a result file."/>\n'
        "  </testcase>\n"
        "</testsuite>\n"
    )


def target_seconds(
    target: str, sanitizer: str, moment: str, slow: dict[str, float]
) -> float:
    if target == "test_acquisition_controller":
        if moment in slow:
            return slow[moment]
        if sanitizer and scenario().get("sanitizer_time_s") is not None:
            return float(scenario()["sanitizer_time_s"])
        return 26.05 if sanitizer else 21.25
    if target == "test_acquisition_controller_stress":
        if sanitizer and scenario().get("sanitizer_stress_time_s") is not None:
            return float(scenario()["sanitizer_stress_time_s"])
        return 13.65 if sanitizer else 12.4
    return 0.5


def run_target(
    target: str,
    sources: list[Path],
    base: Path,
    sanitizer: str,
    moment: str,
    fatal: bool,
) -> bool:
    results = base / "test_results" / PACKAGE
    outputs = base / "ament_cmake_gtest"
    results.mkdir(parents=True, exist_ok=True)
    outputs.mkdir(parents=True, exist_ok=True)
    xml = results / f"{target}.gtest.xml"
    xml.write_text(missing_result(target))
    if fatal:
        (outputs / f"{target}.txt").write_text(
            "FATAL: ThreadSanitizer: unexpected memory mapping "
            "0x626a19621000-0x626a19622000\n"
        )
        return False
    combined = "\n".join(
        source.read_text(errors="replace") for source in sources if source.is_file()
    )
    found = {
        kind: set(re.findall(rf"DRYRUN-{kind}: (\S+)", combined))
        for kind in ("FAIL", "SKIP", "TSAN", "ASAN", "TIMEOUT")
    }
    found["FAIL"] |= marks("BREAKS")
    found["TSAN"] |= marks("TSAN")
    found["ASAN"] |= marks("ASAN")
    found["TIMEOUT"] |= marks("TIMEOUT")
    flaky = flaky_marks()
    slow = slow_marks()
    races = found["TSAN"] if sanitizer == "thread" else set()
    aborts = found["ASAN"] if sanitizer == "address" else set()
    suites: dict[str, list] = {}
    output = ["[==========] Running tests."]
    ok = True
    for suite, case in CASE_RE.findall(combined):
        name = f"{suite}.{case}"
        output.append(f"[ RUN      ] {name}")
        if moment in found["TIMEOUT"]:
            (outputs / f"{target}.txt").write_text("\n".join(output) + "\n")
            print(
                f"    Start 5: {target}\n5/5 Test #5: {target} ......***Timeout  60.02 sec"
            )
            return False
        if name in aborts:
            output += REPORTS["address"]
            (outputs / f"{target}.txt").write_text("\n".join(output) + "\n")
            return False
        element = ElementTree.Element(
            "testcase",
            name=case,
            status="run",
            result="completed",
            time="0.01",
            classname=f"{PACKAGE}.{suite}",
        )
        if name in races:
            output += REPORTS["thread"]
            ok = False
        repeat = int(moment.split("@")[1]) if "@" in moment else None
        if name in found["FAIL"] or (repeat is not None and flaky.get(name) == repeat):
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
    elapsed_s = target_seconds(target, sanitizer, moment, slow)
    root = ElementTree.Element("testsuites", name="AllTests", time=f"{elapsed_s:.3f}")
    for suite, cases in suites.items():
        node = ElementTree.SubElement(
            root,
            "testsuite",
            name=suite,
            tests=str(len(cases)),
            failures=str(sum(1 for c in cases if c.find("failure") is not None)),
            errors="0",
            time=f"{elapsed_s:.3f}",
        )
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
    fatal = sanitizer == "thread" and (
        scenario().get("tsan_fatal") or not no_randomize()
    )
    cmake = (PKG / "CMakeLists.txt").read_text()
    ok = True
    for target, sources in gtest_targets(cmake):
        if pattern and not re.search(pattern, target):
            continue
        if sanitizer:
            moment = sanitizer
        elif pattern:
            moment = f"repeat@{next_repeat(target)}"
        else:
            moment = "test"
        passed = run_target(target, sources, base, sanitizer, moment, fatal)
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
