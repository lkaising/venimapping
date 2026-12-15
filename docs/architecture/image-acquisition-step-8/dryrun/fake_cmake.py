#!/usr/bin/env python3
# ------------------------------------------------------------------------------
#  Filename: fake_cmake.py
#
#  Purpose:  Stands in for cmake/ctest in Step 8 dry runs for the no-ROS check
#            and installed_consumer build/test check.
#
#  Copyright (C) 2026 Logan Kaising.  All rights reserved.
# ------------------------------------------------------------------------------

from __future__ import annotations

import json
import stat
import sys
from pathlib import Path


def main() -> int:
    args = sys.argv[1:]
    # Support HARNESS_LINK_DUMP for check_no_ros and --build for check_consumer.
    build_dir = None
    cmake_build_dir = None
    link_dump = None
    for idx, arg in enumerate(args):
        if arg == "-B" and idx + 1 < len(args):
            build_dir = Path(args[idx + 1])
        elif arg == "--build" and idx + 1 < len(args):
            cmake_build_dir = Path(args[idx + 1])
        elif arg.startswith("-DHARNESS_LINK_DUMP="):
            link_dump = Path(arg.split("=", 1)[1])
    if build_dir is not None:
        build_dir.mkdir(parents=True, exist_ok=True)
        (build_dir / "compile_commands.json").write_text(
            json.dumps(
                [
                    {
                        "file": "src/acquisition_controller.cpp",
                        "arguments": ["g++", "-Iinclude", "-c", "src/acquisition_controller.cpp"],
                    }
                ]
            )
        )
    if link_dump is not None:
        link_dump.parent.mkdir(parents=True, exist_ok=True)
        link_dump.write_text("venimapping_camera_gateway_api;venimapping_camera_frame_api")
    if cmake_build_dir is not None:
        cmake_build_dir.mkdir(parents=True, exist_ok=True)
        exe = cmake_build_dir / "installed_consumer"
        exe.write_text("#!/usr/bin/env bash\nexit 0\n", encoding="utf-8")
        exe.chmod(exe.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return 0


if __name__ == "__main__":
    sys.exit(main())
