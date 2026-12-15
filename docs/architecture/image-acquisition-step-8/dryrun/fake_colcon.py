#!/usr/bin/env python3
# ------------------------------------------------------------------------------
#  Filename: fake_colcon.py
#
#  Purpose:  Stands in for colcon in the Step 8 dry run. Builds and installs
#            both venimapping_bringup (config assets) and venimapping_camera
#            (fake gtest executables + camera_feed_probe wrapper), and writes
#            exact gtest/pytest XML results.
#
#  Copyright (C) 2026 Logan Kaising.  All rights reserved.
# ------------------------------------------------------------------------------

from __future__ import annotations

import json
import os
import shutil
import stat
import sys
import xml.etree.ElementTree as ElementTree
from pathlib import Path

sys.dont_write_bytecode = True

STEP_DIR = Path(__file__).resolve().parents[1]
HARNESS_DIR = STEP_DIR.parent / "image-acquisition-harness"
sys.path.insert(0, str(HARNESS_DIR))
sys.path.insert(0, str(STEP_DIR))
import checks  # noqa: E402

STATE = Path(os.environ["HARNESS_FAKE_STATE"])
FAKE_PROBE = Path(__file__).resolve().parent / "fake_probe.py"


def load_scenario() -> dict:
    path = STATE / "scenario.json"
    return json.loads(path.read_text()) if path.is_file() else {}


def consume(section: str, key: str):
    path = STATE / "scenario.json"
    data = json.loads(path.read_text())
    sub = data.get(section) or {}
    val = sub.get(key)
    if isinstance(val, list) and val:
        item = val.pop(0)
        path.write_text(json.dumps(data, indent=2))
        return item
    return None


def write_gtest_xml(path: Path, cases: list[str], elapsed: float = 0.25, fail_case: str = "", prefix_pkg: bool = True) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    suite = ElementTree.Element(
        "testsuites",
        tests=str(len(cases)),
        failures="1" if fail_case else "0",
        errors="0",
        time=f"{elapsed:.3f}",
    )
    ts = ElementTree.SubElement(suite, "testsuite", name="suite", tests=str(len(cases)))
    for full in cases:
        cls, name = full.split(".", 1) if "." in full else ("", full)
        # Emit real ament package-prefixed classnames (e.g. venimapping_camera.Controller)
        # so the dry run catches any XML prefix normalization regression.
        if prefix_pkg and cls:
            cls = f"{checks.PACKAGE}.{cls}"
        tc = ElementTree.SubElement(ts, "testcase", classname=cls, name=name, time="0.001")
        if full == fail_case:
            ElementTree.SubElement(tc, "failure", message="injected failure")
    ElementTree.ElementTree(suite).write(path, encoding="utf-8", xml_declaration=True)


def make_test_bin(path: Path, cases: list[str], elapsed: float = 0.25, fail_text: str = "") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    script = f"""#!/usr/bin/env python3
import sys, xml.etree.ElementTree as ET
from pathlib import Path
cases = {cases!r}
xml_out = None
for a in sys.argv[1:]:
    if a.startswith("--gtest_output=xml:"):
        xml_out = Path(a.split(":", 1)[1])
if {fail_text!r}:
    print({fail_text!r})
if xml_out:
    xml_out.parent.mkdir(parents=True, exist_ok=True)
    root = ET.Element("testsuites", tests=str(len(cases)), failures={"'1'" if fail_text else "'0'"}, errors="0", time="{elapsed:.3f}")
    ts = ET.SubElement(root, "testsuite", name="suite", tests=str(len(cases)))
    for full in cases:
        cls, name = full.split(".", 1)
        tc = ET.SubElement(ts, "testcase", classname="venimapping_camera." + cls, name=name, time="0.001")
        if {fail_text!r} and full == cases[0]:
            ET.SubElement(tc, "failure", message="injected")
    ET.ElementTree(root).write(xml_out, encoding="utf-8", xml_declaration=True)
sys.exit(1 if {fail_text!r} else 0)
"""
    path.write_text(script)
    path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


def arg_value(args: list[str], flag: str, default: str = "") -> str:
    if flag in args and args.index(flag) + 1 < len(args):
        return args[args.index(flag) + 1]
    return default


def do_build(args: list[str]) -> int:
    cwd = Path.cwd()
    pkg = arg_value(args, "--packages-select", "")
    build_base = Path(arg_value(args, "--build-base", str(cwd / "build")))
    install_base = Path(arg_value(args, "--install-base", str(cwd / "install")))

    # Detect sanitizer build via --cmake-args
    joined = " ".join(args)
    sanitizer = ""
    if "-fsanitize=thread" in joined:
        sanitizer = "tsan"
    elif "-fsanitize=address" in joined:
        sanitizer = "asan"

    # Check if this is a warning build (build-base inside run_dir/warnings*)
    is_warning_build = "warnings" in str(build_base)
    if not sanitizer and not is_warning_build and pkg == "venimapping_camera":
        fault = consume("build", "compile_fail")
        if fault:
            print(f"error: injected compile error: {fault}", file=sys.stderr)
            return 1

    # Always install bringup assets when building bringup or full workspace.
    if pkg in ("", "venimapping_bringup"):
        share = install_base / "venimapping_bringup/share/venimapping_bringup"
        (share / "config").mkdir(parents=True, exist_ok=True)
        (share / "launch").mkdir(parents=True, exist_ok=True)
        for rel in ("config/camera.yaml", "config/acquisition_profile.yaml", "config/camera_settings.xml", "launch/camera.launch.py"):
            src = cwd / "src/venimapping_bringup" / rel
            if src.is_file():
                shutil.copyfile(src, share / rel)

    if pkg in ("", "venimapping_camera"):
        pkg_build = build_base / "venimapping_camera"
        pkg_build.mkdir(parents=True, exist_ok=True)
        san_fault = consume("sanitize", f"{sanitizer}_fail") if sanitizer else None
        for target, cases in checks.CASES.items():
            fail_msg = ""
            if san_fault and target == checks.TARGET:
                fail_msg = (
                    "WARNING: ThreadSanitizer: data race"
                    if sanitizer == "tsan"
                    else "ERROR: AddressSanitizer: heap-use-after-free"
                )
            make_test_bin(pkg_build / target, cases, elapsed=0.25, fail_text=fail_msg)
        # Install fake camera_feed_probe if probe cpp exists in worktree.
        probe_src = cwd / checks.PROBE_CPP
        if probe_src.is_file():
            dst = install_base / "venimapping_camera/lib/venimapping_camera/camera_feed_probe"
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(FAKE_PROBE, dst)
            dst.chmod(dst.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        setup_bash = install_base / "setup.bash"
        setup_bash.parent.mkdir(parents=True, exist_ok=True)
        setup_bash.write_text("#!/usr/bin/env bash\ntrue\n", encoding="utf-8")
    return 0


def do_test(args: list[str]) -> int:
    cwd = Path.cwd()
    pkg = arg_value(args, "--packages-select", "")
    if pkg == "venimapping_bringup":
        xml_path = cwd / "build/venimapping_bringup/test_results/venimapping_bringup/pytest.xml"
        write_gtest_xml(xml_path, checks.BRINGUP_CASES, elapsed=0.12, prefix_pkg=False)
        return 0
    if pkg == "venimapping_camera":
        res_dir = cwd / "build/venimapping_camera/test_results/venimapping_camera"
        txt_dir = cwd / "build/venimapping_camera/ament_cmake_gtest"
        txt_dir.mkdir(parents=True, exist_ok=True)
        for target, cases in checks.CASES.items():
            write_gtest_xml(res_dir / f"{target}.gtest.xml", cases, elapsed=0.25)
            (txt_dir / f"{target}.txt").write_text(f"[  PASSED  ] {len(cases)} tests.\n")
        return 0
    return 0


def main() -> int:
    args = sys.argv[1:]
    if not args:
        return 1
    if args[0] == "build":
        return do_build(args[1:])
    if args[0] == "test":
        return do_test(args[1:])
    if args[0] == "test-result":
        total = sum(len(v) for v in checks.CASES.values())
        print(f"Summary: {total} tests, 0 errors, 0 failures, 0 skipped")
        return 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
