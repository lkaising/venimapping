# ------------------------------------------------------------------------------
#  Filename: fake_cmake.py
#
#  Purpose:  Stands in for cmake in the installed_consumer check of the step
#            6-7 quality dry runs. The build model (Q9), test strength (Q8),
#            complexity (Q13), and no-ROS (Q14) checks use the real cmake via
#            settings.build_model.cmake; installed_consumer calls bare cmake
#            from PATH against the fake install base written by fake_colcon.
#
#  Usage:    python3 fake_cmake.py -S <source> -B <build>
#            python3 fake_cmake.py --build <build>
#
#  Copyright (C) 2026 Logan Kaising.  All rights reserved.
# ------------------------------------------------------------------------------

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

sys.dont_write_bytecode = True

PACKAGE = "venimapping_camera"
LIBRARY = "venimapping_camera_acquisition"


def option(args: list[str], name: str) -> str:
    return args[args.index(name) + 1] if name in args else ""


def log_call(args: list[str]) -> None:
    state = Path(os.environ["HARNESS_FAKE_STATE"])
    with open(state / "consumer-cmake.log", "a", encoding="utf-8") as log:
        log.write(
            json.dumps(
                {
                    "args": args,
                    "domain": os.environ.get("ROS_DOMAIN_ID"),
                    "range": os.environ.get("ROS_AUTOMATIC_DISCOVERY_RANGE"),
                }
            )
            + "\n"
        )


def consumer_configure(source: Path, folder: Path) -> int:
    install = Path(os.environ["HARNESS_FAKE_INSTALL"])
    export = (
        install
        / PACKAGE
        / "share"
        / PACKAGE
        / "cmake"
        / f"export_{PACKAGE}Export.cmake"
    )
    text = export.read_text() if export.is_file() else ""
    if not export.is_file():
        print(
            f'CMake Error at CMakeLists.txt:19 (find_package):\n  Could not find a '
            f'package configuration file provided by "{PACKAGE}"'
        )
        return 1
    if f"{PACKAGE}::{LIBRARY}" not in text:
        print(
            f'CMake Error at CMakeLists.txt:22 (target_link_libraries):\n'
            f'  Target "installed_consumer" links to:\n\n'
            f"    {PACKAGE}::{LIBRARY}\n\n"
            f"  but the target was not found."
        )
        print("-- Generating done\nCMake Generate step failed.")
        return 1
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "SOURCE").write_text(str(source))
    print("-- Generating done")
    return 0


def consumer_build(folder: Path) -> int:
    source = Path((folder / "SOURCE").read_text())
    main_text = (source / "main.cpp").read_text()
    pkg_dir = source.parents[1]
    undefined = "DRYRUN-UNDEFINED" in main_text or any(
        "DRYRUN-CONSUMER-UNDEFINED" in p.read_text(errors="replace")
        for p in (pkg_dir / "src").rglob("*.cpp")
        if p.is_file()
    )
    if undefined:
        print(
            "/usr/bin/ld: main.cpp:(.text+0x1a): undefined reference to "
            "`venimapping::camera::AcquisitionController::create'"
        )
        print("collect2: error: ld returned 1 exit status")
        return 1
    print("[100%] Built target installed_consumer")
    return 0


def main() -> int:
    args = sys.argv[1:]
    log_call(args)
    if args[:1] == ["--build"]:
        return consumer_build(Path(args[1]))
    source, folder = Path(option(args, "-S")), Path(option(args, "-B"))
    return consumer_configure(source, folder)


if __name__ == "__main__":
    sys.exit(main())
