# ------------------------------------------------------------------------------
#  Filename: complexity.py
#
#  Purpose:  Measures the cognitive complexity and the size of each function
#            and each lambda of C++ files with clang-tidy 20 and
#            complexity.yaml, and the total of each group of files. A file in
#            a group that is not a .cpp file counts through the .cpp files
#            that include it. The gtest include path is a system path in the
#            build, and clang-tidy drops each diagnostic whose name comes from
#            a system macro, so the measure uses a copy of the compile
#            database with gtest as a plain include path. Then each test body
#            that TEST_F declares counts.
#
#  Usage:    python3 complexity.py [--root <worktree>] [--commit <rev>]
#            [--build <folder with compile_commands.json>]
#            [--group <name>=<file>,<file>] [--clang-tidy clang-tidy-20]
#            Without --build, it configures the package in a scratch folder.
#            Source scripts/env.sh first.
#
#  Copyright (C) 2026 Logan Kaising.  All rights reserved.
# ------------------------------------------------------------------------------

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from quality import buildmodel

# --- Configuration ------------------------------------------------------------

CONFIG = Path(__file__).resolve().parent / "complexity.yaml"
COGNITIVE_RE = re.compile(
    r"^(?P<file>[^\s:][^:]*):(?P<line>\d+):(?P<col>\d+): warning: "
    r"(?:function '(?P<name>[^']*)'|(?P<lambda>lambda)) has cognitive complexity of "
    r"(?P<value>\d+) \(threshold \d+\) \[readability-function-cognitive-complexity\]"
)
SIZE_RE = re.compile(
    r"^(?P<file>[^\s:][^:]*):(?P<line>\d+):(?P<col>\d+): warning: function "
    r"'(?P<name>[^']*)' exceeds recommended size/complexity thresholds "
    r"\[readability-function-size\]"
)
NOTE_RE = re.compile(
    r": note: (?P<value>\d+) (?P<what>lines including whitespace and comments"
    r"|statements|branches) \(threshold \d+\)"
)
ERROR_RE = re.compile(r"^[^\s:][^:]*:\d+:\d+: error: .*$", re.MULTILINE)
SYSTEM_GTEST_RE = re.compile(r"-isystem\s+(\S*g(?:test|mock)\S*)")
TEST_RE = re.compile(r"^\s*TEST(?:_F)?\(\s*(\w+)\s*,\s*(\w+)\s*\)")
NOTE_KEYS = {
    "lines including whitespace and comments": "lines",
    "statements": "statements",
    "branches": "branches",
}


# --- Measure ------------------------------------------------------------------


def run_tidy(
    clang_tidy: list[str],
    build: Path,
    sources: list[Path],
    header_filter: str,
    env: dict[str, str] | None,
    timeout_s: float,
) -> tuple[int, str]:
    argv = [
        *clang_tidy,
        f"--config-file={CONFIG}",
        "-p",
        str(build),
        f"--header-filter={header_filter}",
        "--quiet",
        *[str(s) for s in sources],
    ]
    try:
        result = subprocess.run(
            argv,
            env=env,
            capture_output=True,
            text=True,
            stdin=subprocess.DEVNULL,
            timeout=timeout_s,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        return 1, f"$ {' '.join(argv)}\n{error}"
    return result.returncode, f"$ {' '.join(argv)}\n{result.stdout}{result.stderr}"


def parse(output: str, root: Path) -> list[dict]:
    """Returns each function of the report once, with its complexity and
    its size. A function with no complexity line has complexity 0."""
    found: dict[tuple, dict] = {}
    current = None
    for line in output.splitlines():
        for pattern, key in ((COGNITIVE_RE, "complexity"), (SIZE_RE, None)):
            match = pattern.match(line)
            if not match:
                continue
            path = Path(match["file"])
            try:
                rel = str(path.resolve().relative_to(root.resolve()))
            except ValueError:
                rel = str(path)
            where = (rel, int(match["line"]), int(match["col"]))
            entry = found.setdefault(
                where,
                {
                    "file": rel,
                    "line": where[1],
                    "col": where[2],
                    "name": match["name"] or "lambda",
                    "complexity": 0,
                    "lines": 0,
                    "statements": 0,
                    "branches": 0,
                },
            )
            if key:
                entry[key] = int(match["value"])
                current = None
            else:
                current = entry
            break
        else:
            note = NOTE_RE.search(line)
            if note and current is not None:
                current[NOTE_KEYS[note["what"]]] = int(note["value"])
    return sorted(found.values(), key=lambda e: (e["file"], e["line"], e["col"]))


def test_names(functions: list[dict], root: Path) -> None:
    """Names each gtest body by its suite and case, as Adapter.TopicName."""
    for entry in functions:
        if entry["name"] != "TestBody":
            continue
        path = root / entry["file"]
        lines = path.read_text(errors="replace").splitlines() if path.is_file() else []
        if 0 < entry["line"] <= len(lines):
            match = TEST_RE.match(lines[entry["line"] - 1])
            if match:
                entry["name"] = f"{match.group(1)}.{match.group(2)}"


def plain_gtest(build: Path, folder: Path) -> Path:
    """Writes a copy of the compile database of build to folder, with each
    gtest or gmock include path as a plain include path. Returns folder."""
    entries = json.loads((build / "compile_commands.json").read_text())
    for entry in entries:
        if "command" in entry:
            entry["command"] = SYSTEM_GTEST_RE.sub(r"-I\1", entry["command"])
        if "arguments" in entry:
            args = entry["arguments"]
            entry["arguments"] = [
                "-I"
                if a == "-isystem"
                and re.search(r"g(?:test|mock)", "".join(args[i + 1 : i + 2]))
                else a
                for i, a in enumerate(args)
            ]
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "compile_commands.json").write_text(json.dumps(entries, indent=1))
    return folder


def measure(
    clang_tidy: list[str],
    build: Path,
    root: Path,
    groups: dict[str, list[str]],
    env: dict[str, str] | None = None,
    timeout_s: float = 900,
) -> dict:
    """Returns the functions, the total of each group, and the tool output.

    error is not empty when clang-tidy reported a compile error or did not
    run, so the numbers are not complete.
    """
    members = sorted({rel for files in groups.values() for rel in files})
    sources = [root / rel for rel in members if rel.endswith(".cpp")]
    headers = [rel for rel in members if not rel.endswith(".cpp")]
    header_filter = "|".join(re.escape(Path(h).name) for h in headers) or "^$"
    database = plain_gtest(build, build.parent / "complexity-database")
    code, output = run_tidy(
        clang_tidy, database, sources, header_filter, env, timeout_s
    )
    functions = [f for f in parse(output, root) if f["file"] in members]
    test_names(functions, root)
    errors = ERROR_RE.findall(output)
    ran = "$ " in output and (code == 0 or not errors) and code in (0, 1)
    totals = {
        name: {
            "complexity": sum(f["complexity"] for f in functions if f["file"] in files),
            "functions": sum(1 for f in functions if f["file"] in files),
            "function_lines": sum(f["lines"] for f in functions if f["file"] in files),
        }
        for name, files in groups.items()
    }
    error = ""
    if errors:
        error = f"clang-tidy reported {len(errors)} compile errors: {errors[0][:300]}"
    elif not ran:
        error = f"clang-tidy exit {code}: {output.strip()[-400:]}"
    return {
        "functions": functions,
        "groups": totals,
        "error": error,
        "output": output,
    }


def top(functions: list[dict], count: int = 5) -> list[dict]:
    return sorted(functions, key=lambda f: (-f["complexity"], f["file"], f["line"]))[
        :count
    ]


# --- Command line -------------------------------------------------------------


def main() -> int:
    parser = argparse.ArgumentParser(description="Measures function complexity.")
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--package", default="src/venimapping_camera")
    parser.add_argument("--commit", help="measure the package of this commit")
    parser.add_argument(
        "--build", type=Path, help="a folder with compile_commands.json"
    )
    parser.add_argument("--clang-tidy", default="clang-tidy-20")
    parser.add_argument(
        "--group",
        action="append",
        default=[],
        required=True,
        help="a group as name=file,file; repeat for each group",
    )
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    groups = {}
    for item in args.group:
        name, _, members = item.partition("=")
        groups[name] = [m for m in members.split(",") if m]
    with tempfile.TemporaryDirectory(prefix="complexity-") as scratch:
        folder = Path(scratch)
        root = args.root
        if args.commit:
            buildmodel.checkout(args.root, args.commit, args.package, folder / "tree")
            root = folder / "tree"
        build = args.build
        if build is None:
            code, output = buildmodel.configure(
                ["cmake"], root / args.package, folder / "configure", None, 600
            )
            if code != 0:
                print(output[-1500:], file=sys.stderr)
                return 1
            build = folder / "configure" / "b"
        found = measure([args.clang_tidy], build, root, groups)
    found.pop("output")
    if args.json:
        print(json.dumps(found, indent=2))
        return 0
    if found["error"]:
        print(f"ERROR {found['error']}")
    for name, values in found["groups"].items():
        print(
            f"{name}: complexity {values['complexity']}, {values['functions']} "
            f"functions, {values['function_lines']} function lines"
        )
    print("Highest functions:")
    for entry in top(found["functions"]):
        print(
            f"  {entry['complexity']:3}  {entry['name']}  {entry['file']}:{entry['line']}"
            f"  ({entry['lines']} lines, {entry['statements']} statements)"
        )
    return 1 if found["error"] else 0


if __name__ == "__main__":
    sys.exit(main())
