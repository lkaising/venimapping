# ------------------------------------------------------------------------------
#  Filename: fake_cmake.py
#
#  Purpose:  Stands in for cmake in the step 5 dry run. It answers the three
#            cmake calls of the harness from the package files: the scratch
#            configure of the no-ROS check, with its trace, its link dump,
#            and its compile commands, and the configure and the build of the
#            installed consumer. The fake colcon imports the CMake reading
#            from here, so that its build fails at configure in the same
#            case.
#
#  Usage:    python3 fake_cmake.py -S <source> -B <build> [options]
#            python3 fake_cmake.py --build <build>
#
#  Copyright (C) 2026 Logan Kaising.  All rights reserved.
# ------------------------------------------------------------------------------

from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True

PACKAGE = "venimapping_camera"
LIBRARY = "venimapping_camera_acquisition"
# The include folder of a ROS package, under the prefix that the dry run
# env script puts in AMENT_PREFIX_PATH.
ROS_INCLUDE = "/opt/fake-ros/rclcpp/include/rclcpp"
KEYWORDS = {"PUBLIC", "PRIVATE", "INTERFACE"}


# --- CMake reading ------------------------------------------------------------


def link_items(text: str) -> list[str]:
    """Returns the items that target_link_libraries gives the library."""
    found = []
    for match in re.finditer(rf"target_link_libraries\(\s*{LIBRARY}\s+([^)]*)\)",
                             text):
        found += [i for i in match.group(1).split() if i not in KEYWORDS]
    return found


def has_target(text: str) -> bool:
    return f"add_library({LIBRARY}" in text


def check_line(text: str) -> int | None:
    """Returns the line of the configure-time check, or None."""
    for number, line in enumerate(text.splitlines(), 1):
        if LIBRARY in line and "LINK_LIBRARIES" in line:
            return number
    return None


def configure_error(text: str) -> str:
    """Returns the CMake error of the configure-time check, or ""."""
    line = check_line(text)
    if line is not None and any("rclcpp" in i for i in link_items(text)):
        return (f"CMake Error at CMakeLists.txt:{line + 2} (message):\n"
                f"  {LIBRARY} links rclcpp")
    return ""


# --- Calls --------------------------------------------------------------------


def option(args: list[str], name: str) -> str:
    return args[args.index(name) + 1] if name in args else ""


def defines(args: list[str]) -> dict[str, str]:
    return dict(a[2:].split("=", 1) for a in args
                if a.startswith("-D") and "=" in a)


def log_call(args: list[str]) -> None:
    state = Path(os.environ["HARNESS_FAKE_STATE"])
    with open(state / "cmake.log", "a", encoding="utf-8") as log:
        log.write(json.dumps({
            "args": args, "domain": os.environ.get("ROS_DOMAIN_ID"),
            "range": os.environ.get("ROS_AUTOMATIC_DISCOVERY_RANGE")}) + "\n")


def no_ros_configure(source: Path, folder: Path, args: list[str]) -> int:
    """Writes the trace, the link dump, and the compile commands."""
    cmake = source / "CMakeLists.txt"
    text = cmake.read_text()
    values = defines(args)
    trace = Path(next(a.split("=", 1)[1] for a in args
                      if a.startswith("--trace-redirect=")))
    traced = next(a.split("=", 1)[1] for a in args
                  if a.startswith("--trace-source="))
    lines = [json.dumps({"version": {"major": 1, "minor": 2}})]
    line = check_line(text)
    if line is not None:
        lines.append(json.dumps({
            "file": traced, "line": line, "cmd": "get_target_property",
            "args": ["_acquisition_links", LIBRARY, "LINK_LIBRARIES"]}))
    trace.write_text("\n".join(lines) + "\n")
    error = configure_error(text)
    if error:
        print(error)
        print("-- Configuring incomplete, errors occurred!")
        return 1
    dump = Path(values["HARNESS_LINK_DUMP"])
    dump.write_text(";".join(link_items(text)) if has_target(text)
                    else "NO-TARGET")
    includes = [f"-I{source}/include"]
    if any("rclcpp" in i for i in link_items(text)):
        includes.append(f"-isystem {ROS_INCLUDE}")
    entries = []
    if has_target(text):
        entries.append({
            "directory": str(folder), "file": str(
                source / "src/acquisition_controller.cpp"),
            "output": f"CMakeFiles/{LIBRARY}.dir/src/acquisition_controller"
                      f".cpp.o",
            "command": f"/usr/bin/c++ {' '.join(includes)} -std=gnu++23 -o "
                       f"CMakeFiles/{LIBRARY}.dir/src/acquisition_controller"
                       f".cpp.o -c {source}/src/acquisition_controller.cpp"})
    (folder / "compile_commands.json").write_text(json.dumps(entries,
                                                             indent=2))
    print("-- Generating done")
    return 0


def consumer_configure(source: Path, folder: Path) -> int:
    """Fails like the real configure when no install call names the
    acquisition target."""
    install = Path(os.environ["HARNESS_FAKE_INSTALL"])
    export = (install / PACKAGE / "share" / PACKAGE / "cmake"
              / f"export_{PACKAGE}Export.cmake")
    text = export.read_text() if export.is_file() else ""
    if not export.is_file():
        print(f"CMake Error at CMakeLists.txt:3 (find_package):\n  Could not "
              f"find a package configuration file provided by \"{PACKAGE}\"")
        return 1
    if f"{PACKAGE}::{LIBRARY}" not in text:
        print(f"CMake Error at CMakeLists.txt:8 (target_link_libraries):\n"
              f"  Target \"consumer\" links to:\n\n    {PACKAGE}::{LIBRARY}\n\n"
              f"  but the target was not found.")
        print("-- Generating done\nCMake Generate step failed.")
        return 1
    (folder / "SOURCE").write_text(str(source))
    print("-- Generating done")
    return 0


def consumer_build(folder: Path) -> int:
    source = Path((folder / "SOURCE").read_text())
    main = (source / "main.cpp").read_text()
    if "DRYRUN-UNDEFINED" in main:
        print("/usr/bin/ld: main.cpp:(.text+0x1a): undefined reference to "
              "`venimapping::camera::AcquisitionController::create'")
        print("collect2: error: ld returned 1 exit status")
        return 1
    print("[100%] Built target consumer")
    return 0


def main() -> int:
    args = sys.argv[1:]
    log_call(args)
    if args[:1] == ["--build"]:
        return consumer_build(Path(args[1]))
    source, folder = Path(option(args, "-S")), Path(option(args, "-B"))
    folder.mkdir(parents=True, exist_ok=True)
    if any(a.startswith("--trace-source=") for a in args):
        return no_ros_configure(source, folder, args)
    return consumer_configure(source, folder)


if __name__ == "__main__":
    sys.exit(main())
