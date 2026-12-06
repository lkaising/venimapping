# ------------------------------------------------------------------------------
#  Filename: metrics.py
#
#  Purpose:  Measures the size and the comments of C++ and CMake files: the
#            line count, the code lines, the comment lines, the comment
#            words, and the code tokens of each file and of each group. The
#            file banner, the CMake block labels, and the namespace closer
#            comments that clang-format adds do not count as comments. A line
#            with code and a comment counts as a code line and as a comment
#            line.
#
#  Usage:    python3 metrics.py [--root <worktree>] [--commit <rev>]
#            [--group <name>=<file>,<file>] [--json] [<file> ...]
#            Paths are relative to the root. With --commit, the files come
#            from that commit through git show.
#
#  Copyright (C) 2026 Logan Kaising.  All rights reserved.
# ------------------------------------------------------------------------------

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

# --- Configuration ------------------------------------------------------------

FIELDS = ("lines", "code_lines", "comment_lines", "comment_words", "code_tokens")

# A C++ token: a raw string, a string or char literal, a number with digit
# separators, a name, or an operator. A longer operator comes first.
CPP_TOKEN_RE = re.compile(
    r"""R"(?P<delim>[^(\s]*)\(.*?\)(?P=delim)"|"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])+'"""
    r"""|\.?\d(?:[\w.']|[eEpP][+-])*|[A-Za-z_]\w*"""
    r"""|>>=|<<=|->\*|\.\.\.|::|->|\+\+|--|<<|>>|<=|>=|==|!=|&&|\|\||[-+*/%&|^]="""
    r"""|\.\*|##|\S""",
    re.DOTALL,
)
# A CMake word: a quoted argument or a run of characters that ends at a
# space, a parenthesis, or a quote.
CMAKE_WORD_RE = re.compile(r'"(?:\\.|[^"\\])*"|[^\s()"#]+')
# A CMake block label, as in # --- venimapping_camera_frame_api ---.
LABEL_RE = re.compile(r"^\s*#\s*---\s*\S*[A-Za-z]")
# The comment that clang-format puts after the brace that closes a namespace.
NAMESPACE_END_RE = re.compile(r"^\s*namespace\b")


# --- C++ ----------------------------------------------------------------------


def cpp_parts(text: str) -> tuple[list[str], list[str]]:
    """Splits each line into its code text and its comment text.

    It skips string and char literals, so a // inside a string is code. A
    digit separator, as in 1'000, is part of a number.
    """
    code = [""] * (text.count("\n") + 1)
    comment = [""] * len(code)
    line, i, size = 0, 0, len(text)
    while i < size:
        char = text[i]
        if char == "\n":
            line += 1
            i += 1
        elif text.startswith("//", i):
            end = text.find("\n", i)
            end = size if end < 0 else end
            comment[line] += " " + text[i + 2 : end]
            i = end
        elif text.startswith("/*", i):
            end = text.find("*/", i + 2)
            end = size if end < 0 else end
            for number, piece in enumerate(text[i + 2 : end].split("\n")):
                comment[line + number] += " " + piece
            line += text.count("\n", i, end)
            i = end + 2
        else:
            match = CPP_TOKEN_RE.match(text, i)
            if match is None or char.isspace():
                i += 1
                continue
            token = match.group(0)
            for number, piece in enumerate(token.split("\n")):
                code[line + number] += " " + piece
            line += token.count("\n")
            i = match.end()
    return code, comment


def cpp_banner(lines: list[str]) -> int:
    """Returns the number of leading comment lines: the file banner."""
    count = 0
    for line in lines:
        if not line.lstrip().startswith("//"):
            break
        count += 1
    return count


def measure_cpp(text: str) -> dict:
    lines = text.splitlines()
    code, comment = cpp_parts(text)
    banner = cpp_banner(lines)
    for n in range(min(len(lines), len(comment))):
        closer = code[n].strip() == "}" and NAMESPACE_END_RE.match(comment[n])
        if n < banner or closer:
            comment[n] = ""
    return totals(lines, code, comment, cpp_tokens)


def cpp_tokens(code_text: str) -> int:
    return sum(1 for m in CPP_TOKEN_RE.finditer(code_text) if not m.group(0).isspace())


# --- CMake --------------------------------------------------------------------


def cmake_parts(text: str) -> tuple[list[str], list[str]]:
    """Splits each line into its code text and its comment text. A # inside
    a quoted argument is code."""
    code, comment = [], []
    quoted = False
    for line in text.split("\n"):
        code_part, comment_part = "", ""
        i = 0
        while i < len(line):
            char = line[i]
            if quoted:
                code_part += char
                if char == "\\" and i + 1 < len(line):
                    code_part += line[i + 1]
                    i += 1
                elif char == '"':
                    quoted = False
            elif char == '"':
                quoted = True
                code_part += char
            elif char == "#":
                comment_part = line[i + 1 :]
                break
            else:
                code_part += char
            i += 1
        code.append(code_part)
        comment.append(comment_part)
    return code, comment


def measure_cmake(text: str) -> dict:
    lines = text.splitlines()
    code, comment = cmake_parts(text)
    banner = 0
    for line in lines:
        if not line.lstrip().startswith("#"):
            break
        banner += 1
    for n, line in enumerate(lines):
        if n < banner or LABEL_RE.match(line):
            comment[n] = ""
    return totals(lines, code, comment, cmake_tokens)


def cmake_tokens(code_text: str) -> int:
    return len(CMAKE_WORD_RE.findall(code_text))


# --- Totals -------------------------------------------------------------------


def totals(lines: list[str], code: list[str], comment: list[str], tokens) -> dict:
    count = len(lines)
    code = code[:count]
    comment = comment[:count]
    return {
        "lines": count,
        "code_lines": sum(1 for c in code if c.strip()),
        "comment_lines": sum(1 for c in comment if c),
        "comment_words": sum(len(c.split()) for c in comment),
        "code_tokens": sum(tokens(c) for c in code),
    }


def measure(rel: str, text: str) -> dict:
    """Returns the measures of one file. A CMake file has the name
    CMakeLists.txt or ends in .cmake. Each other file is C++."""
    name = Path(rel).name
    if name == "CMakeLists.txt" or name.endswith(".cmake"):
        return measure_cmake(text)
    return measure_cpp(text)


def add(found: list[dict]) -> dict:
    return {key: sum(f[key] for f in found) for key in FIELDS}


def measure_files(read, groups: dict[str, list[str]]) -> dict:
    """Returns the measures of each file and the total of each group. read
    gets a path and returns its text, or None if the file is missing."""
    files: dict[str, dict] = {}
    for rel in sorted({rel for members in groups.values() for rel in members}):
        text = read(rel)
        files[rel] = (
            measure(rel, text) if text is not None else dict.fromkeys(FIELDS, 0)
        )
    return {
        "files": files,
        "groups": {
            name: add([files[rel] for rel in members])
            for name, members in groups.items()
        },
    }


def density(measures: dict) -> float:
    """Returns the comment lines per code line."""
    return (
        measures["comment_lines"] / measures["code_lines"]
        if measures["code_lines"]
        else 0.0
    )


# --- Command line -------------------------------------------------------------


def reader(root: Path, commit: str | None):
    def read(rel: str) -> str | None:
        if commit:
            result = subprocess.run(
                ["git", "show", f"{commit}:{rel}"],
                cwd=root,
                capture_output=True,
                text=True,
                check=False,
            )
            return result.stdout if result.returncode == 0 else None
        path = root / rel
        return path.read_text() if path.is_file() else None

    return read


def table(found: dict) -> str:
    head = (
        "| File or group | " + " | ".join(FIELDS) + " | Comment lines per code line |"
    )
    rows = [head, "|---" * (len(FIELDS) + 2) + "|"]
    for name, values in [*found["files"].items(), *found["groups"].items()]:
        rows.append(
            f"| {name} | "
            + " | ".join(str(values[k]) for k in FIELDS)
            + f" | {density(values):.3f} |"
        )
    return "\n".join(rows)


def main() -> int:
    parser = argparse.ArgumentParser(description="Measures size and comments.")
    parser.add_argument("files", nargs="*", help="files relative to the root")
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--commit", help="read the files from this commit")
    parser.add_argument(
        "--group",
        action="append",
        default=[],
        help="a group as name=file,file; repeat for each group",
    )
    parser.add_argument("--json", action="store_true", help="print JSON")
    args = parser.parse_args()
    groups = {}
    for item in args.group:
        name, _, members = item.partition("=")
        groups[name] = [m for m in members.split(",") if m]
    if args.files:
        groups["all"] = list(args.files)
    if not groups:
        parser.error("give at least one file or one --group")
    found = measure_files(reader(args.root, args.commit), groups)
    print(json.dumps(found, indent=2) if args.json else table(found))
    return 0


if __name__ == "__main__":
    sys.exit(main())
