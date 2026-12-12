#!/usr/bin/env python3
# ------------------------------------------------------------------------------
#  Filename: verify_stream_session_split.py
#
#  Purpose:  Proves that the 3-way split of StreamSession into
#            stream_session.cpp, stream_start.cpp, stream_recovery.cpp, and
#            stream_session_helpers.hpp is mechanical: stream_session.hpp is
#            byte-identical, every StreamSession:: definition is byte-identical
#            and defined in exactly one TU, every moved helper, constant, and
#            alias is byte-identical and defined in exactly one place, and each
#            split file is at most 500 lines.
#
#  Usage:    python3 docs/architecture/image-acquisition-step-6-7-quality-a/verify_stream_session_split.py
#            [--before <rev>] [--after <rev>] [--check-citations]
#
#  Copyright (C) 2026 Logan Kaising.  All rights reserved.
# ------------------------------------------------------------------------------

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SUPPORT = "src/venimapping_camera/src/acquisition_support"
HEADER = f"{SUPPORT}/stream_session.hpp"
HELPERS_HPP = f"{SUPPORT}/stream_session_helpers.hpp"
SESSION_CPP = f"{SUPPORT}/stream_session.cpp"
START_CPP = f"{SUPPORT}/stream_start.cpp"
RECOVERY_CPP = f"{SUPPORT}/stream_recovery.cpp"
SPLIT_CPPS = (SESSION_CPP, START_CPP, RECOVERY_CPP)
ALL_SPLIT_FILES = (HELPERS_HPP, SESSION_CPP, START_CPP, RECOVERY_CPP)
CMAKE = "src/venimapping_camera/CMakeLists.txt"
DESIGN = "docs/architecture/image-acquisition-design.md"
LINE_LIMIT = 500


def git(root: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", *args],
        cwd=root,
        capture_output=True,
        text=True,
        stdin=subprocess.DEVNULL,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed: {result.stderr.strip()}")
    return result.stdout


def read_file(root: Path, rev: str | None, rel: str) -> str:
    if rev is None:
        return (root / rel).read_text(encoding="utf-8")
    return git(root, "show", f"{rev}:{rel}")


# --- C++ scanner --------------------------------------------------------------


def skip_ws_and_comments(text: str, pos: int) -> int:
    n = len(text)
    while pos < n:
        if text[pos].isspace():
            pos += 1
        elif text.startswith("//", pos):
            end = text.find("\n", pos)
            pos = n if end == -1 else end + 1
        elif text.startswith("/*", pos):
            end = text.find("*/", pos + 2)
            pos = n if end == -1 else end + 2
        else:
            break
    return pos


def skip_string_or_comment(text: str, pos: int) -> int | None:
    """If a comment or string/char literal starts at pos, returns the index
    immediately after it; otherwise returns None."""
    n = len(text)
    if text.startswith("//", pos):
        end = text.find("\n", pos)
        return n if end == -1 else end + 1
    if text.startswith("/*", pos):
        end = text.find("*/", pos + 2)
        return n if end == -1 else end + 2
    if text.startswith('R"', pos):
        paren = text.find("(", pos + 2)
        if paren != -1:
            delim = text[pos + 2 : paren]
            end = text.find(f'){delim}"', paren + 1)
            if end != -1:
                return end + len(delim) + 2
    if text[pos] in ('"', "'"):
        quote = text[pos]
        pos += 1
        while pos < n:
            if text[pos] == "\\":
                pos += 2
                continue
            if text[pos] == quote:
                return pos + 1
            pos += 1
        return n
    return None


def find_matching_brace(text: str, open_pos: int) -> int:
    assert text[open_pos] == "{"
    depth = 0
    pos = open_pos
    n = len(text)
    while pos < n:
        jumped = skip_string_or_comment(text, pos)
        if jumped is not None:
            pos = jumped
            continue
        ch = text[pos]
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return pos
        pos += 1
    raise ValueError(f"Unmatched '{{' at offset {open_pos}")


def parse_namespace_items(text: str, start: int, end: int) -> list[tuple[str, str, str]]:
    """Parses top-level items in a namespace block [start, end).

    Returns list of (kind, name, raw_text) where kind is one of:
    - "method": StreamSession::foo definition
    - "helper_fn": non-member function or function template definition
    - "const": constexpr / inline constexpr variable declaration
    - "using": using declaration or alias
    - "anon_ns": anonymous namespace block (recurse separately)
    """
    items: list[tuple[str, str, str]] = []
    pos = start
    while True:
        pos = skip_ws_and_comments(text, pos)
        if pos >= end:
            break
        if text.startswith("#", pos):
            nl = text.find("\n", pos)
            pos = end if nl == -1 else nl + 1
            continue
        if text.startswith("namespace", pos) and not (
            pos + 9 < end and (text[pos + 9].isalnum() or text[pos + 9] == "_")
        ):
            brace = text.find("{", pos, end)
            if brace == -1:
                raise ValueError(f"Expected '{{' after namespace at offset {pos}")
            header = text[pos:brace].strip()
            close = find_matching_brace(text, brace)
            if header == "namespace":
                items.extend(parse_namespace_items(text, brace + 1, close))
            else:
                items.extend(parse_namespace_items(text, brace + 1, close))
            pos = close + 1
            continue

        # Scan to next top-level ';' or function body '{'.
        # Member initializer lists (': member_{val}, ...') also use '{...}'
        # before the function body, so skip past comma-separated initializers
        # after a single ':' outside parentheses.
        item_start = pos
        scan = pos
        paren_depth = 0
        in_member_init = False
        kind = None
        item_end = None
        while scan < end:
            jumped = skip_string_or_comment(text, scan)
            if jumped is not None:
                scan = jumped
                continue
            ch = text[scan]
            if ch == "(":
                paren_depth += 1
            elif ch == ")":
                paren_depth = max(0, paren_depth - 1)
            elif ch == ":" and paren_depth == 0:
                if scan + 1 < end and text[scan + 1] == ":":
                    scan += 2
                    continue
                in_member_init = True
            elif ch == ";" and paren_depth == 0:
                item_end = scan + 1
                kind = "decl"
                break
            elif ch == "{" and paren_depth == 0:
                close = find_matching_brace(text, scan)
                after = skip_ws_and_comments(text, close + 1)
                if in_member_init and after < end and text[after] in (",", "{"):
                    scan = close + 1
                    if text[after] == "{":
                        in_member_init = False
                    continue
                if after < end and text[after] == ";":
                    item_end = after + 1
                    kind = "decl"
                else:
                    item_end = close + 1
                    kind = "func"
                break
            scan += 1

        if item_end is None:
            raise ValueError(f"Unterminated item starting at: {text[item_start:item_start + 80]!r}")

        raw = text[item_start:item_end].strip()
        if kind == "decl":
            if raw.startswith("using "):
                m = re.match(r"using\s+(?:[\w:]+::)?(\w+)\s*(?:=|;)", raw)
                assert m, f"Could not parse using: {raw}"
                items.append(("using", m.group(1), raw))
            elif "constexpr" in raw.split("{", 1)[0].split("=", 1)[0]:
                head = raw.split("{", 1)[0].split("=", 1)[0].strip()
                name = head.split()[-1]
                items.append(("const", name, raw))
            else:
                raise ValueError(f"Unexpected declaration: {raw}")
        else:
            sig = raw.split("{", 1)[0]
            m_method = re.search(r"StreamSession::(\w+)\s*\(", sig)
            if m_method:
                items.append(("method", f"StreamSession::{m_method.group(1)}", raw))
            else:
                m_fn = re.search(r"(\w+)\s*\(", sig)
                assert m_fn, f"Could not parse helper function: {sig}"
                items.append(("helper_fn", m_fn.group(1), raw))
        pos = item_end
    return items


def extract_all(text: str) -> list[tuple[str, str, str]]:
    return parse_namespace_items(text, 0, len(text))


def normalize_header_helper(kind: str, raw: str, in_header: bool) -> str:
    """Allows only the ODR-required 'inline ' keyword when a non-template helper
    or constexpr constant moved from an anonymous namespace into a shared header."""
    if not in_header:
        return raw
    if kind == "const" and raw.startswith("inline constexpr "):
        return raw[len("inline ") :]
    if kind == "helper_fn" and "[[nodiscard]] inline " in raw:
        return raw.replace("[[nodiscard]] inline ", "[[nodiscard]] ", 1)
    return raw


def verify_citations(root: Path, rev: str | None) -> list[str]:
    """Checks that every live CMakeLists.txt line citation in the design doc
    matches the expected text in CMakeLists.txt."""
    cmake_lines = read_file(root, rev, CMAKE).splitlines()
    design_lines = read_file(root, rev, DESIGN).splitlines()
    expected = {
        14: "add_compile_options(-Wall -Wextra -Wpedantic)",
        (21, 40): "# --- venimapping_camera_gateway_api",
        (29, 40): "# --- venimapping_camera_vimbax_gateway",
        170: "install(DIRECTORY include/ DESTINATION include/${PROJECT_NAME}",
        (172, 176): "install(TARGETS venimapping_camera_gateway_api venimapping_camera_vimbax_gateway",
        178: "install(TARGETS camera_gateway_probe DESTINATION lib/${PROJECT_NAME})",
        180: "ament_export_targets(export_${PROJECT_NAME} HAS_LIBRARY_TARGET)",
    }
    errors: list[str] = []
    seen = 0
    for lineno, line in enumerate(design_lines, 1):
        # Lines 71-73 are section 1 historical pre-step-2 baseline facts.
        if lineno <= 75:
            continue
        for match in re.finditer(r"src/venimapping_camera/CMakeLists\.txt:(\d+)(?:-(\d+))?", line):
            seen += 1
            first = int(match.group(1))
            last = int(match.group(2)) if match.group(2) else None
            key = (first, last) if last is not None else first
            if key not in expected:
                errors.append(f"design:{lineno} cites unexpected CMakeLists.txt:{match.group(0)}")
                continue
            actual = cmake_lines[first - 1] if 1 <= first <= len(cmake_lines) else ""
            if expected[key] not in actual:
                errors.append(
                    f"design:{lineno} cites CMakeLists.txt:{key}; expected {expected[key]!r}, got {actual!r}"
                )
            if last is not None and last > len(cmake_lines):
                errors.append(f"design:{lineno} range end {last} exceeds CMakeLists.txt length {len(cmake_lines)}")
    if seen != 9:
        errors.append(f"expected 9 live CMakeLists.txt citations in design doc, found {seen}")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify mechanical 3-way split of StreamSession.")
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--before", default="e48414c", help="Pre-split git revision")
    parser.add_argument("--after", default=None, help="Post-split git revision (default: working tree)")
    parser.add_argument("--check-citations", action="store_true", help="Also verify CMakeLists.txt citations in design doc")
    args = parser.parse_args()

    errors: list[str] = []

    # 1. stream_session.hpp must be byte-identical.
    hpp_before = read_file(args.root, args.before, HEADER)
    hpp_after = read_file(args.root, args.after, HEADER)
    if hpp_before != hpp_after:
        errors.append(f"{HEADER} changed between {args.before} and {args.after or 'worktree'}")

    # 2. Extract items before and after.
    before_text = read_file(args.root, args.before, SESSION_CPP)
    before_items = extract_all(before_text)

    before_by_key: dict[tuple[str, str], str] = {}
    for kind, name, raw in before_items:
        key = (kind, name)
        if key in before_by_key:
            errors.append(f"duplicate {kind} {name} in pre-split {SESSION_CPP}")
        before_by_key[key] = raw

    after_by_key: dict[tuple[str, str], list[tuple[str, str]]] = {}
    file_line_counts: dict[str, int] = {}
    method_counts: dict[str, int] = {}

    for rel in ALL_SPLIT_FILES:
        text = read_file(args.root, args.after, rel)
        line_count = len(text.splitlines())
        file_line_counts[rel] = line_count
        if line_count > LINE_LIMIT:
            errors.append(f"{rel} has {line_count} lines (limit {LINE_LIMIT})")
        items = extract_all(text)
        method_counts[rel] = sum(1 for k, _, _ in items if k == "method")
        for kind, name, raw in items:
            if rel == HELPERS_HPP and kind == "method":
                errors.append(f"{HELPERS_HPP} must not define method {name}")
            after_by_key.setdefault((kind, name), []).append((rel, raw))

    # 3. Check every pre-split item appears in exactly one file and is byte-identical.
    for key, before_raw in before_by_key.items():
        kind, name = key
        found = after_by_key.get(key, [])
        if len(found) != 1:
            errors.append(f"{kind} {name}: defined {len(found)} times after split (files: {[f for f, _ in found]})")
            continue
        rel, after_raw = found[0]
        normalized = normalize_header_helper(kind, after_raw, in_header=(rel == HELPERS_HPP))
        if normalized != before_raw:
            errors.append(
                f"{kind} {name} in {rel} is NOT byte-identical to pre-split {SESSION_CPP}"
            )

    # 4. Check no extra items were introduced.
    extra = sorted(set(after_by_key) - set(before_by_key))
    for kind, name in extra:
        files = [f for f, _ in after_by_key[(kind, name)]]
        errors.append(f"unexpected {kind} {name} added in {files}")

    # 5. Check expected counts (49 methods: 23 + 12 + 14; 19 helpers/consts/usings).
    total_methods = sum(1 for k, _ in before_by_key if k == "method")
    if total_methods != 49:
        errors.append(f"expected 49 StreamSession:: methods, found {total_methods}")
    expected_methods = {
        HELPERS_HPP: 0,
        SESSION_CPP: 23,
        START_CPP: 12,
        RECOVERY_CPP: 14,
    }
    for rel, want in expected_methods.items():
        if method_counts[rel] != want:
            errors.append(f"{rel}: expected {want} methods, got {method_counts[rel]}")

    citation_errors: list[str] = []
    if args.check_citations:
        citation_errors = verify_citations(args.root, args.after)
        errors.extend(citation_errors)

    print(f"Pre-split revision:  {args.before}")
    print(f"Post-split revision: {args.after or 'working tree'}")
    print(f"stream_session.hpp:  {'byte-identical' if hpp_before == hpp_after else 'CHANGED'}")
    print(f"Methods verified:    {total_methods} (23 + 12 + 14)")
    helpers_count = sum(1 for k, _ in before_by_key if k != "method")
    print(f"Helpers/consts/uses: {helpers_count} (each defined once, byte-identical)")
    for rel in ALL_SPLIT_FILES:
        print(f"  {Path(rel).name:30s} {file_line_counts[rel]:3d} lines  ({method_counts[rel]:2d} methods)")
    if args.check_citations:
        print(f"Design citations:    {'all 9 live citations verified' if not citation_errors else 'FAILED'}")

    if errors:
        print("\nFAILURES:", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        return 1
    print("\nPASS: mechanical split proof succeeded.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
