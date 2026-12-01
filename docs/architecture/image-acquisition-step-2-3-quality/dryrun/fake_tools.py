# ------------------------------------------------------------------------------
#  Filename: fake_tools.py
#
#  Purpose:  Stands in for scripts/tidy.sh and scripts/audit-includes.sh in
#            the step 2-3 quality dry run. The fake clang-tidy reports each
#            DRYRUN-TIDY marker in the package files. The fake include audit
#            reports each line with a DRYRUN-INCLUDE marker as removable, in
#            the format of the real report. Like the real audit, it refuses a
#            variable that points into the checkout.
#
#  Usage:    python3 fake_tools.py tidy check
#            python3 fake_tools.py includes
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
SCENARIO = Path(os.environ["HARNESS_FAKE_SCENARIO"])
PKG = Path("src") / "venimapping_camera"
TIDY_REPORT = Path("build/venimapping_camera/tidy/report.txt")
INCLUDE_REPORT = Path("build/include-audit/report.txt")
TIDY_RE = re.compile(r"DRYRUN-TIDY: ([\w-]+)")


def scenario() -> dict:
    return json.loads(SCENARIO.read_text()).get("tools", {})


def marked(marker: str) -> list[tuple[Path, int, str]]:
    found = []
    for path in sorted(Path("src").rglob("*")):
        if path.is_file() and path.suffix in (".hpp", ".cpp", ".txt"):
            for number, line in enumerate(
                path.read_text(errors="replace").splitlines(), 1
            ):
                if marker in line:
                    found.append((path, number, line))
    return found


def log(name: str, record: dict) -> None:
    with open(STATE / name, "a", encoding="utf-8") as handle:
        handle.write(json.dumps(record) + "\n")


# --- clang-tidy ---------------------------------------------------------------


def tidy() -> int:
    if scenario().get("tidy_error"):
        print("[venimapping] ERROR: clang-tidy failed")
        return 1
    findings = []
    for path, number, line in marked("DRYRUN-TIDY"):
        check = TIDY_RE.search(line).group(1)
        findings.append(
            f"{path.resolve()}:{number}:1: warning: dry run finding [{check}]"
        )
    TIDY_REPORT.parent.mkdir(parents=True, exist_ok=True)
    TIDY_REPORT.write_text(
        "/usr/bin/clang-tidy-20 -p=build/venimapping_camera -quiet src/x.cpp\n"
        "16111 warnings generated.\n" + "".join(f"{f}\n" for f in findings)
    )
    log("tidy.log", {"findings": len(findings)})
    print("[venimapping] running clang-tidy...")
    if not findings:
        print("\n[venimapping] no findings")
        return 0
    print("\n[venimapping] findings:\n" + "\n".join(findings))
    print(f"[venimapping] total findings: {len(findings)}")
    return 1


# --- Include audit ------------------------------------------------------------


def inside_checkout() -> list[str]:
    root = os.path.realpath(Path.cwd())
    bad = []
    for name, value in sorted(os.environ.items()):
        for piece in value.split(os.pathsep):
            if piece.startswith(os.sep):
                path = os.path.normpath(piece)
                if path == root or path.startswith(root + os.sep):
                    bad.append(f"{name} points into the developer checkout: {piece}")
    return bad


def report_text(
    result: str, removable: list[tuple[Path, int, str]], problem: str
) -> str:
    lines = [
        "VeniMapping include audit",
        "=========================",
        "",
        f"  Result        {result}",
        "  Started       2026-12-01 00:00:00 -0500",
    ]
    if problem:
        lines += ["  Failed stage  prepare", f"  Problem       {problem}"]
    lines += [
        "",
        "Summary",
        "-------",
        "  Include directives examined   116",
        f"  Verified removable together   {len(removable) if not problem else 'none'}",
        "",
    ]
    if problem:
        return "\n".join(lines + ["No removal in this report is verified.", ""])
    lines += [
        "Removable together (verified)",
        "-----------------------------",
        (
            "Each entry shows the original line number and directive. The note says "
            "what the trace"
        ),
        "of the file's own check showed with all removals in place.",
        "",
    ]
    if not removable:
        lines += ["None.", ""]
    by_file: dict[str, list[tuple[int, str]]] = {}
    for path, number, line in removable:
        by_file.setdefault(str(path), []).append((number, line))
    for rel, entries in sorted(by_file.items()):
        public = "  (public header)" if "/include/" in rel else ""
        lines.append(rel + public)
        for number, line in entries:
            lines.append(f"  {number:<4}{line.strip()}")
            lines.append("      Supplied by: nothing it uses (dry run)")
        lines.append("")
    lines += [
        "Kept: removal failed a check",
        "----------------------------",
        "None.",
        "",
    ]
    return "\n".join(lines)


def includes() -> int:
    INCLUDE_REPORT.parent.mkdir(parents=True, exist_ok=True)
    bad = inside_checkout()
    log("includes.log", {"inside": bad})
    if bad:
        INCLUDE_REPORT.write_text(report_text("FAILED", [], bad[0]))
        print(f"[venimapping] ERROR: {bad[0]}")
        return 1
    removable = marked("DRYRUN-INCLUDE")
    INCLUDE_REPORT.write_text(report_text("VERIFIED", removable, ""))
    print("[venimapping]   report:                      build/include-audit/report.txt")
    return 0


def main() -> int:
    if sys.argv[1] == "tidy":
        return tidy()
    if sys.argv[1] == "includes":
        return includes()
    print(f"fake_tools: unknown tool {sys.argv[1]}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
