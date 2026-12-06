# ------------------------------------------------------------------------------
#  Filename: fake_complexity.py
#
#  Purpose:  Stands in for clang-tidy 20 in the complexity measure of the step
#            4 quality dry run. For each source file, it reports one function
#            in the format of readability-function-cognitive-complexity and
#            readability-function-size. The complexity is the count of if,
#            for, while, and catch statements, plus the value of each
#            kDryrunComplexity constant. It checks that it gets the shared
#            configuration file.
#
#  Usage:    python3 fake_complexity.py --config-file=<file> -p <build>
#            --header-filter=<regex> --quiet <file> ...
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

STATE = Path(os.environ["HARNESS_FAKE_STATE"])
CONTROL_RE = re.compile(r"\b(?:if|for|while|catch)\s*\(")
MARKER_RE = re.compile(r"kDryrunComplexity\s*=\s*(\d+)")


def main() -> int:
    args = sys.argv[1:]
    config = next(
        (a.split("=", 1)[1] for a in args if a.startswith("--config-file=")), ""
    )
    with open(STATE / "complexity.log", "a", encoding="utf-8") as log:
        log.write(json.dumps({"args": args}) + "\n")
    if not config.endswith("quality/complexity.yaml") or "-p" not in args:
        print(f"fake clang-tidy: unexpected arguments {args}", file=sys.stderr)
        return 2
    sources = [a for a in args if a.endswith(".cpp")]
    for source in sources:
        path = Path(source).resolve()
        text = path.read_text(errors="replace")
        value = len(CONTROL_RE.findall(text)) + sum(
            int(n) for n in MARKER_RE.findall(text)
        )
        name = f"dryrun_{path.stem}"
        lines = text.count("\n")
        print(
            f"{path}:1:1: warning: function '{name}' has cognitive complexity of "
            f"{value} (threshold 0) [readability-function-cognitive-complexity]"
        )
        print(
            f"{path}:1:1: warning: function '{name}' exceeds recommended "
            f"size/complexity thresholds [readability-function-size]"
        )
        print(
            f"{path}:1:1: note: {lines} lines including whitespace and comments (threshold 0)"
        )
        print(f"{path}:1:1: note: {lines // 2} statements (threshold 0)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
