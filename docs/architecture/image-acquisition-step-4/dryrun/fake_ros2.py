# ------------------------------------------------------------------------------
#  Filename: fake_ros2.py
#
#  Purpose:  Stands in for the ros2 package verbs in the step 4 dry run.
#            ros2 pkg prefix and ros2 pkg xml answer from the install folder
#            of the dry run worktree, as the real verbs answer from the
#            overlay that the build installed.
#
#  Usage:    python3 fake_ros2.py pkg <prefix|xml> <package> [-t <tag>]
#
#  Copyright (C) 2026 Logan Kaising.  All rights reserved.
# ------------------------------------------------------------------------------

from __future__ import annotations

import os
import sys
import xml.etree.ElementTree as ElementTree
from pathlib import Path

sys.dont_write_bytecode = True

INSTALL = Path(os.environ["HARNESS_FAKE_INSTALL"])


def main() -> int:
    args = sys.argv[1:]
    if args[:2] not in (["pkg", "prefix"], ["pkg", "xml"]) or len(args) < 3:
        print(f"fake ros2: unsupported command {args}", file=sys.stderr)
        return 2
    prefix = INSTALL / args[2]
    manifest = prefix / "share" / args[2] / "package.xml"
    if not manifest.is_file():
        print(f"Package not found: {args[2]}", file=sys.stderr)
        return 1
    if args[1] == "prefix":
        print(prefix)
        return 0
    root = ElementTree.parse(manifest).getroot()
    if "-t" not in args:
        print(manifest.read_text())
        return 0
    elements = root.findall(args[args.index("-t") + 1])
    if not elements:
        print("XML tag not found", file=sys.stderr)
        return 1
    for element in elements:
        print(element.text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
