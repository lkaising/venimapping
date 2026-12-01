# ------------------------------------------------------------------------------
#  Filename: checks.py
#
#  Purpose:  Holds the checks of the step 2-3 quality pass that the step 2-3
#            harness does not hold: the scope of each change, the gtest case
#            list of each target, the frozen interface from a clang AST dump,
#            the to_string probe, the frozen CMake commands, and the new
#            suppressions. Imports the step 2-3 exit checks and reuses them.
#
#  Usage:    import checks
#
#  Copyright (C) 2026 Logan Kaising.  All rights reserved.
# ------------------------------------------------------------------------------

from __future__ import annotations

import difflib
import importlib.util
import json
import re
import subprocess
import sys
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from core import build

# --- Configuration ------------------------------------------------------------

HOME = Path(__file__).resolve().parent
STEP23_CHECKS = HOME.parent / "image-acquisition-step-2-3" / "checks.py"


def load_step23() -> object:
    """Imports the step 2-3 checks.py under its own module name.

    Both step folders have a checks.py, so a plain import would load this
    file twice.
    """
    if "step23_checks" in sys.modules:
        return sys.modules["step23_checks"]
    spec = importlib.util.spec_from_file_location("step23_checks", STEP23_CHECKS)
    module = importlib.util.module_from_spec(spec)
    # A dataclass looks up its module in sys.modules while it runs.
    sys.modules["step23_checks"] = module
    spec.loader.exec_module(module)
    return module


step23 = load_step23()

PACKAGE = step23.PACKAGE
PKG = step23.PKG
INCLUDE = step23.INCLUDE
CASES = step23.CASES
TARGETS = step23.TARGETS
SUITES = step23.SUITES
NEW_FILES = step23.NEW_FILES
CHANGED_FILES = step23.CHANGED_FILES
FILES = step23.FILES
ERROR_HPP = f"{INCLUDE}/types/error.hpp"
CMAKE = f"{PKG}/CMakeLists.txt"
# In these two older files only the lines that step 2-3 added are in scope.
PARTIAL_FILES = [ERROR_HPP, CMAKE]

# The files of the frozen interface and what the check compares in each.
# "all" compares each declaration of a public header, with the exceptions
# that Logan accepted on 2026-12-01: a private member may change, except
# the layout of the private fields and the members in DESIGN_PRIVATE, and
# a private member alias may change. A dict names records and the members
# of each that count, or "all" for each member outside the private part.
PUBLIC_HEADERS = [
    f"{INCLUDE}/types/error.hpp",
    f"{INCLUDE}/types/acquisition_error.hpp",
    f"{INCLUDE}/image_frame.hpp",
    f"{INCLUDE}/frame_source.hpp",
]
FANOUT = "venimapping::camera::frame_support::FrameFanout"
INTERFACE = {
    **{rel: "all" for rel in PUBLIC_HEADERS},
    # Design section 7 names these members. waiting_pulls() and the queue
    # capacity constants may change. The Fanout tests guard the range 1 to 4.
    f"{PKG}/src/frame_support/frame_fanout.hpp": {
        "venimapping::camera::frame_support::FrameFanoutClock": "all",
        FANOUT: {
            "FrameFanout",
            "~FrameFanout",
            "operator=",
            "subscribe",
            "open_admission",
            "close_admission",
            "stats",
            "set_transport_lost",
            "on_message",
        },
    },
    # Design section 11 names these TestClock members. The other helpers
    # may change.
    f"{PKG}/test/fakes/test_clock.hpp": {
        "venimapping::camera::fakes::TestClock": {
            "realtime_ns",
            "steady_now",
            "advance",
            "arm_hold",
            "wait_until_held",
            "release_hold",
        },
    },
}
# Design section 7 names the private stage factory, and FrameFanout calls it
# as a friend, so its signature stays frozen.
DESIGN_PRIVATE = {"venimapping::camera::ImageFrame::stage"}
# A new [[nodiscard]] is allowed. A removed one fails.
NODISCARD = "WarnUnusedResultAttr"
# The include path of each interface file, relative to the package.
INCLUDE_DIRS = ["include", "src", "test"]

# The CMake commands that a consumer of the package sees. The sources of a
# target compare as a set. For a library target, each link library counts,
# and the PUBLIC and INTERFACE parts of its other properties count. Test
# wiring and PRIVATE properties may change if the build and the tests pass.
FROZEN_CMAKE = {
    "install",
    "ament_export_targets",
    "ament_export_dependencies",
    "ament_export_include_directories",
    "ament_export_libraries",
    "find_package",
    "project",
    "ament_package",
}
TARGET_COMMANDS = {"add_library", "add_executable", "ament_add_gtest"}
LIBRARY_PROPERTIES = {
    "target_include_directories",
    "target_compile_features",
    "target_compile_definitions",
    "target_compile_options",
    "target_link_options",
}
VISIBILITY = {"PUBLIC", "PRIVATE", "INTERFACE"}

# A change may not add one of these. Each pattern gives the text that counts
# as one suppression.
SUPPRESSIONS = {
    "NOLINT": re.compile(r"NOLINT(?:NEXTLINE|BEGIN|END)?(?:\([^)]*\))?"),
    "pragma": re.compile(r"^\s*#\s*pragma\s+(?!once\b)(.*?)\s*$", re.MULTILINE),
    "DISABLED_": re.compile(r"\bDISABLED_\w+"),
    "GTEST_SKIP": re.compile(r"\bGTEST_SKIP\b"),
    "SKIP_TEST": re.compile(r"\bSKIP_TEST\b"),
    "gtest_filter": re.compile(r"gtest_filter"),
    "-Wno-": re.compile(r"-Wno-[\w-]+"),
}

AST_DROP = {
    "id",
    "loc",
    "range",
    "previousDecl",
    "parentDeclContextId",
    "isUsed",
    "isReferenced",
    "mangledName",
    "typeAliasDeclId",
    "ownedTagDecl",
    "needsImplicit",
    "needsOverloadResolution",
    "originalNamespace",
}
# Bodies, initializer lists, and comments are not part of the interface.
AST_SKIP_KINDS = {"CompoundStmt", "CXXCtorInitializer", "FullComment"}


@dataclass
class Context(step23.Context):
    """The step 2-3 check context, with what the quality checks read."""

    step23_base: str = ""
    clang: list[str] = field(default_factory=list)
    frozen: dict = field(default_factory=dict)


# --- Helpers ------------------------------------------------------------------


def git(ctx: Context, *args: str) -> tuple[int, str]:
    return step23.git(ctx, *args)


def show(ctx: Context, commit: str, rel: str) -> str:
    code, text = git(ctx, "show", f"{commit}:{rel}")
    return text if code == 0 else ""


HUNK_RE = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@", re.MULTILINE)


def hunks(diff: str) -> list[tuple[int, int, int, int]]:
    """Returns (old start, old count, new start, new count) of each hunk."""
    found = []
    for match in HUNK_RE.finditer(diff):
        old, old_count, new, new_count = match.groups()
        found.append(
            (
                int(old),
                1 if old_count is None else int(old_count),
                int(new),
                1 if new_count is None else int(new_count),
            )
        )
    return found


def added_lines(diff: str) -> set[int]:
    """Returns the new-side line numbers that a zero-context diff adds."""
    lines: set[int] = set()
    for _, _, new, count in hunks(diff):
        lines.update(range(new, new + count))
    return lines


def frozen_touches(diff: str, open_lines: set[int]) -> list[int]:
    """Returns the old-side lines of a diff that fall outside open_lines.

    A changed or deleted line must be open. A pure insertion after line n
    must touch an open line: n or n + 1.
    """
    touched = []
    for old, count, _, _ in hunks(diff):
        if count == 0:
            if old not in open_lines and old + 1 not in open_lines:
                touched.append(old)
            continue
        touched += [n for n in range(old, old + count) if n not in open_lines]
    return touched


def target_cases(ctx: Context) -> dict[str, dict[str, str]]:
    """Returns the result of each case of each target in the worktree build."""
    results = ctx.worktree / "build" / PACKAGE / "test_results" / PACKAGE
    return {
        target: build.gtest_results(results / f"{target}.gtest.xml", PACKAGE)
        for target in TARGETS
    }


def suppressions(text: str) -> Counter:
    found: Counter = Counter()
    for name, pattern in SUPPRESSIONS.items():
        for match in pattern.finditer(text):
            found[(name, " ".join(match.group(0).split()))] += 1
    return found


# --- Interface from the clang AST ---------------------------------------------


def strip(node):
    """Returns a node without ids, places, and the other unstable keys."""
    if isinstance(node, dict):
        return {
            k: strip(v)
            for k, v in node.items()
            if k not in AST_DROP
            and not (k == "inner" and isinstance(v, list) and not v)
        }
    if isinstance(node, list):
        return [
            strip(v)
            for v in node
            if not (isinstance(v, dict) and v.get("kind") in AST_SKIP_KINDS)
        ]
    return node


def print_json(node) -> str:
    return json.dumps(strip(node), sort_keys=True, separators=(",", ":"))


def type_of(node: dict) -> str:
    kind = node.get("type") or {}
    return kind.get("desugaredQualType") or kind.get("qualType") or ""


def attributes(node: dict) -> list[str]:
    return sorted(
        c["kind"] for c in node.get("inner", []) if c.get("kind", "").endswith("Attr")
    )


def split_function_type(text: str) -> tuple[str, str]:
    """Splits a function type into its return type and its qualifiers.

    The parameter list is the last balanced pair of parentheses.
    """
    end = text.rfind(")")
    depth = 0
    for start in range(end, -1, -1):
        depth += {")": 1, "(": -1}.get(text[start], 0)
        if depth == 0:
            return text[:start].strip(), text[end + 1 :].strip()
    return text, ""


FUNCTIONS = (
    "FunctionDecl",
    "CXXMethodDecl",
    "CXXConstructorDecl",
    "CXXDestructorDecl",
    "CXXConversionDecl",
)
TYPE_KINDS = ("CXXRecordDecl", "TypeAliasDecl", "TypedefDecl", "EnumDecl")


def function_entry(node: dict, base: dict) -> dict:
    """Describes a function. Its types get resolved later, so an alias and
    the type that it names compare the same. A parameter name does not
    count."""
    returns, qualifiers = split_function_type(
        (node.get("type") or {}).get("qualType", "")
    )
    params = [
        (p.get("type") or {}).get("qualType", "")
        for p in node.get("inner", [])
        if p.get("kind") == "ParmVarDecl"
    ]
    flags = [
        f for f in ("inline", "constexpr", "virtual", "pure", "explicit") if node.get(f)
    ]
    for key in ("storageClass", "explicitlyDeleted", "explicitlyDefaulted"):
        if node.get(key):
            flags.append(f"{key}={node[key]}")
    attrs = attributes(node)
    defaults = [
        print_json(p.get("inner", []))
        for p in node.get("inner", [])
        if p.get("kind") == "ParmVarDecl" and p.get("init")
    ]
    return {
        **base,
        "what": "function",
        "kind": node["kind"],
        "types": [returns, *params],
        "qualifiers": qualifiers,
        "flags": flags,
        "attrs": [a for a in attrs if a != NODISCARD],
        "nodiscard": NODISCARD in attrs,
        "defaults": defaults,
        # An override without the virtual keyword is still virtual.
        "virtual": bool(
            node.get("virtual")
            or node.get("pure")
            or {"OverrideAttr", "FinalAttr"} & set(attrs)
        ),
    }


def walk(
    node: dict,
    namespace: str,
    record: str,
    hidden: bool,
    access: str,
    out: list[dict],
    member_types: dict[str, list[str]],
) -> None:
    """Appends an entry for each declaration in node, in source order.

    hidden is true inside the private part of a record, also in a nested
    record there.
    """
    kind = node.get("kind", "")
    name = node.get("name", "")
    if node.get("isImplicit") or kind in AST_SKIP_KINDS or kind.endswith("Attr"):
        return
    scope = record or namespace
    qual = f"{scope}::{name}" if scope and name else (name or scope)
    base = {
        "qual": qual,
        "name": name,
        "record": record,
        "namespace": namespace,
        "access": access,
        "hidden": hidden,
        "nodiscard": False,
        "virtual": False,
    }
    if kind == "NamespaceDecl":
        inner = qual if name else f"{namespace}::(anonymous)"
        for child in node.get("inner", []):
            walk(child, inner, "", False, "public", out, member_types)
    elif kind == "CXXRecordDecl":
        if not node.get("completeDefinition"):
            out.append(
                {
                    **base,
                    "what": "declaration",
                    "text": f"declaration {node.get('tagUsed')} {qual}",
                }
            )
            return
        member_types[qual] = [
            c["name"]
            for c in node.get("inner", [])
            if c.get("kind") in TYPE_KINDS and c.get("name") and not c.get("isImplicit")
        ]
        attrs = attributes(node)
        bases = [
            f"{b.get('access')} {'virtual ' if b.get('isVirtual') else ''}{type_of(b)}"
            for b in node.get("bases", [])
        ]
        out.append(
            {
                **base,
                "what": "record",
                "nodiscard": NODISCARD in attrs,
                "text": f"{node.get('tagUsed')} access={access} bases={bases} "
                f"attrs={','.join(a for a in attrs if a != NODISCARD)}",
            }
        )
        # The copy, move, and layout facts of the class.
        out.append(
            {**base, "what": "data", "text": print_json(node.get("definitionData", {}))}
        )
        inner_access = "public" if node.get("tagUsed") == "struct" else "private"
        for child in node.get("inner", []):
            if child.get("kind") == "AccessSpecDecl":
                inner_access = child["access"]
                continue
            walk(
                child,
                namespace,
                qual,
                hidden or inner_access == "private",
                inner_access,
                out,
                member_types,
            )
    elif kind in FUNCTIONS:
        out.append(function_entry(node, base))
    elif kind in ("FieldDecl", "VarDecl"):
        flags = [
            f for f in ("constexpr", "inline", "mutable", "storageClass") if node.get(f)
        ]
        out.append(
            {
                **base,
                "what": "field" if kind == "FieldDecl" else "var",
                "text": f"{kind} : {type_of(node)} access={access} flags={flags} "
                f"init={print_json(node.get('inner', []))}",
            }
        )
    elif kind == "EnumDecl":
        base_type = (node.get("fixedUnderlyingType") or {}).get("qualType", "")
        out.append(
            {
                **base,
                "what": "enum",
                "text": f"enum scoped={node.get('scopedEnumTag', '')} base={base_type}",
            }
        )
        for child in node.get("inner", []):
            if child.get("kind") == "EnumConstantDecl":
                out.append(
                    {
                        **base,
                        "what": "enumerator",
                        "qual": f"{qual}::{child['name']}",
                        "text": f"= {print_json(child.get('inner', []))}",
                    }
                )
    elif kind in ("TypeAliasDecl", "TypedefDecl"):
        out.append(
            {**base, "what": "alias", "text": f"= {type_of(node)} access={access}"}
        )
    elif kind == "FriendDecl":
        out.append(
            {
                **base,
                "what": "friend",
                "qual": f"{scope}::(friend)",
                "text": f"{type_of(node) or print_json(node)}",
            }
        )
    else:
        out.append({**base, "what": "other", "text": f"{kind} {print_json(node)}"})


def decode_stream(text: str) -> list[dict]:
    """Reads the concatenated JSON objects that -ast-dump-filter prints."""
    decoder = json.JSONDecoder()
    objects, index = [], 0
    while True:
        while index < len(text) and text[index].isspace():
            index += 1
        if index >= len(text):
            return objects
        found, index = decoder.raw_decode(text, index)
        objects.append(found)


def include_path(rel: str) -> str:
    """Returns the include spelling of a header: its path below include/,
    src/, or test/ of the package."""
    inside = Path(rel).relative_to(PKG)
    return str(inside.relative_to(inside.parts[0]))


def run_clang(
    ctx: Context, folder: Path, unit: str, extra: list[str]
) -> tuple[str, str]:
    package = ctx.worktree / PKG
    argv = [
        *ctx.clang,
        "-x",
        "c++",
        "-std=c++23",
        "-fsyntax-only",
        *[f"-I{package / d}" for d in INCLUDE_DIRS],
        *extra,
        unit,
    ]
    result = subprocess.run(
        argv,
        cwd=folder,
        capture_output=True,
        text=True,
        stdin=subprocess.DEVNULL,
        check=False,
    )
    if result.returncode != 0:
        return "", f"{' '.join(argv)} exit {result.returncode}: {result.stderr[-600:]}"
    return result.stdout, ""


def header_declarations(ctx: Context, rel: str) -> tuple[list[dict], dict, str]:
    """Dumps the AST of one header and returns its own declarations.

    The translation unit includes only the header. A top-level namespace
    belongs to the header when the header includes it directly from the
    translation unit. Also returns the type names of each record.
    """
    folder = ctx.log_dir / "interface"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "unit.cpp").write_text(f'#include "{include_path(rel)}"\n')
    dump, error = run_clang(
        ctx,
        folder,
        "unit.cpp",
        ["-Xclang", "-ast-dump=json", "-Xclang", "-ast-dump-filter=venimapping"],
    )
    if error:
        return [], {}, error
    out: list[dict] = []
    member_types: dict[str, list[str]] = {}
    for top in decode_stream(dump):
        where = top.get("loc", {})
        where = where.get("expansionLoc", where)
        if (where.get("includedFrom") or {}).get("file") == "unit.cpp":
            walk(top, "", "", False, "public", out, member_types)
    return out, member_types, ""


TYPE_RE = re.compile(
    r"^(?P<cv>const )?(?P<base>.+?)(?P<tail>(?: ?(?:&&|&|\*|const))*)$"
)


def qualify(text: str, record: str, member_types: dict[str, list[str]]) -> str:
    """Qualifies the member type names of the record and its outer records,
    so the type resolves at namespace scope."""
    scopes = [r for r in member_types if record == r or record.startswith(r + "::")]
    for scope in sorted(scopes, key=len, reverse=True):
        for name in member_types[scope]:
            text = re.sub(rf"(?<![\w:]){re.escape(name)}\b", f"::{scope}::{name}", text)
    return text


def resolve_types(
    ctx: Context, rel: str, entries: list[dict], member_types: dict[str, list[str]]
) -> tuple[dict, str]:
    """Returns the type without sugar of each function type of the header.

    The probe declares one alias for each type next to the header, with
    access checks off so that a private member type resolves, and reads
    the type that clang resolves it to. A const, a reference, and a pointer
    around the type stay as written.
    """
    wanted: dict[tuple[str, str, str], int] = {}
    for entry in entries:
        for text in entry.get("types", []):
            wanted.setdefault((entry["namespace"], entry["record"], text), len(wanted))
    lines = [f'#include "{include_path(rel)}"']
    parts = {}
    for (namespace, record, text), index in wanted.items():
        match = TYPE_RE.match(qualify(text, record, member_types))
        parts[index] = match
        lines.append(
            f"namespace {namespace} {{ using quality_probe_{index} = "
            f"{match['base']}; }}"
        )
    folder = ctx.log_dir / "interface"
    (folder / "types.cpp").write_text("\n".join(lines) + "\n")
    dump, error = run_clang(
        ctx,
        folder,
        "types.cpp",
        [
            "-Xclang",
            "-fno-access-control",
            "-Xclang",
            "-ast-dump=json",
            "-Xclang",
            "-ast-dump-filter=quality_probe_",
        ],
    )
    if error:
        return {}, f"the type probe did not build: {error}"
    resolved = {
        int(o["name"].rsplit("_", 1)[1]): type_of(o)
        for o in decode_stream(dump)
        if o.get("kind") == "TypeAliasDecl"
    }
    found = {}
    for key, index in wanted.items():
        match = parts[index]
        found[key] = (
            f"{match['cv'] or ''}{resolved.get(index, match['base'])}{match['tail']}"
        )
    return found, ""


def render(entry: dict, types: dict) -> str:
    """Returns the line of one entry. A private field keeps its type and
    place, not its name. A private nested record keeps its fields."""
    qual = entry["qual"]
    if entry["hidden"] and entry["what"] in ("field", "record", "data"):
        qual = f"a private member of {entry['record']}"
    if entry["what"] == "function":
        resolved = [
            types[(entry["namespace"], entry["record"], t)] for t in entry["types"]
        ]
        line = (
            f"{entry['kind']} {qual} : {resolved[0]} ({', '.join(resolved[1:])}) "
            f"{entry['qualifiers']} access={entry['access']} "
            f"flags={','.join(entry['flags'])} attrs={','.join(entry['attrs'])} "
            f"defaults={entry['defaults']}"
        )
    else:
        line = f"{entry['what']} {qual} {entry['text']}"
    return line + (" +nodiscard" if entry["nodiscard"] else "")


def kept(rel: str, entry: dict) -> bool:
    """Tells if the interface rule of the file freezes the entry."""
    rule = INTERFACE[rel]
    if rule == "all":
        if entry["hidden"]:
            return entry["what"] in ("field", "record", "data", "friend") or (
                entry["qual"] in DESIGN_PRIVATE
            )
        return True
    for name, members in rule.items():
        if entry["qual"] == name and entry["what"] == "record":
            return True
        if entry["record"] == name and not entry["hidden"] and entry["what"] != "data":
            return members == "all" or entry["name"] in members
    return False


def frozen_lines(ctx: Context, rel: str) -> tuple[list[str], str]:
    """Returns the frozen lines of one header. The fields, the virtual
    functions, and the other declarations keep their order. The other
    functions compare as a sorted list, so their order may change."""
    entries, member_types, error = header_declarations(ctx, rel)
    if error:
        return [], error
    entries = [e for e in entries if kept(rel, e)]
    types, error = resolve_types(ctx, rel, entries, member_types)
    if error:
        return [], error
    ordered = [
        render(e, types)
        for e in entries
        if not (e["what"] == "function" and not e["virtual"])
    ]
    free = sorted(
        render(e, types)
        for e in entries
        if e["what"] == "function" and not e["virtual"]
    )
    return ordered + free, ""


TO_STRING_PROBE = """#include <cstdio>
#include "venimapping_camera/types/acquisition_error.hpp"
int main()
{
  using venimapping::camera::AcquisitionCode;
  for (int value = -1; value <= 13; ++value) {
    const auto text = venimapping::camera::to_string(static_cast<AcquisitionCode>(value));
    std::printf("%d %.*s\\n", value, static_cast<int>(text.size()), text.data());
  }
  return 0;
}
"""


def to_string_probe(ctx: Context) -> tuple[str, str]:
    """Compiles and runs a probe that prints to_string of each code.

    The tests check two of the eleven texts, so the probe freezes them all,
    and the text of a value outside the codes.
    """
    folder = ctx.log_dir / "interface"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "probe.cpp").write_text(TO_STRING_PROBE)
    argv = [
        *ctx.clang,
        "-std=c++23",
        f"-I{ctx.worktree / PKG / 'include'}",
        "probe.cpp",
        "-o",
        "probe",
    ]
    built = subprocess.run(
        argv,
        cwd=folder,
        capture_output=True,
        text=True,
        stdin=subprocess.DEVNULL,
        check=False,
    )
    if built.returncode != 0:
        return "", f"the to_string probe did not build: {built.stderr[-400:]}"
    ran = subprocess.run(
        [str(folder / "probe")],
        capture_output=True,
        text=True,
        stdin=subprocess.DEVNULL,
        timeout=60,
        check=False,
    )
    if ran.returncode != 0:
        return "", f"the to_string probe ended with exit {ran.returncode}"
    return ran.stdout, ""


CMAKE_COMMAND_RE = re.compile(r"(\w+)\s*\(")


def cmake_calls(text: str) -> list[tuple[str, list[str]]]:
    """Returns each CMake command and its arguments, without comments."""
    lines = [re.sub(r"(^|\s)#.*$", "", line) for line in text.splitlines()]
    flat = " ".join(lines)
    found, index = [], 0
    while True:
        match = CMAKE_COMMAND_RE.search(flat, index)
        if not match:
            return found
        depth, end = 0, match.end() - 1
        for end in range(match.end() - 1, len(flat)):
            depth += {"(": 1, ")": -1}.get(flat[end], 0)
            if depth == 0:
                break
        found.append((match.group(1), flat[match.end() : end].split()))
        index = end + 1


def visibility_groups(args: list[str], keep: set[str] | None) -> str:
    """Groups the arguments after each visibility keyword and sorts each
    group. keep limits the groups. None keeps each one."""
    groups: dict[str, list[str]] = {}
    current = ""
    for arg in args:
        if arg in VISIBILITY:
            current = arg
            continue
        groups.setdefault(current, []).append(arg)
    return "; ".join(
        f"{k or 'plain'}: {' '.join(sorted(v))}"
        for k, v in sorted(groups.items())
        if keep is None or k in keep
    )


def cmake_commands(text: str) -> list[str]:
    """Returns the frozen CMake commands as a sorted list."""
    calls = cmake_calls(text)
    libraries = {args[0] for name, args in calls if name == "add_library" and args}
    found = []
    for name, args in calls:
        if name in TARGET_COMMANDS and args:
            found.append(f"{name}({args[0]} {' '.join(sorted(args[1:]))})")
        elif name in FROZEN_CMAKE:
            found.append(f"{name}({' '.join(args)})")
        elif not args or args[0] not in libraries:
            continue
        elif name == "target_link_libraries":
            found.append(f"{name}({args[0]} {visibility_groups(args[1:], None)})")
        elif name == "set_target_properties":
            found.append(f"{name}({' '.join(args)})")
        elif name in LIBRARY_PROPERTIES:
            groups = visibility_groups(args[1:], {"PUBLIC", "INTERFACE"})
            if groups:
                found.append(f"{name}({args[0]} {groups})")
    return sorted(found)


def interface_snapshot(ctx: Context) -> dict:
    """Returns the frozen interface: declarations, probe, and CMake commands."""
    snapshot: dict = {"declarations": {}, "errors": []}
    for rel in INTERFACE:
        lines, error = frozen_lines(ctx, rel)
        if error:
            snapshot["errors"].append(f"{rel}: {error}")
        snapshot["declarations"][rel] = lines
    snapshot["to_string"], error = to_string_probe(ctx)
    if error:
        snapshot["errors"].append(error)
    snapshot["cmake"] = cmake_commands((ctx.worktree / CMAKE).read_text())
    return snapshot


def without_nodiscard(lines: list[str]) -> list[str]:
    return [line.removesuffix(" +nodiscard") for line in lines]


def snapshot_differences(before: dict, after: dict) -> list[str]:
    """Returns a short unified diff for each part that differs. A new
    [[nodiscard]] is not a difference. A removed one is."""
    problems = []
    parts = [
        (
            f"declarations of {rel}",
            before["declarations"].get(rel, []),
            after["declarations"].get(rel, []),
        )
        for rel in INTERFACE
    ]
    parts.append(
        (
            "to_string texts",
            before["to_string"].splitlines(),
            after["to_string"].splitlines(),
        )
    )
    parts.append(("frozen CMake commands", before["cmake"], after["cmake"]))
    for label, old, new in parts:
        removed = Counter(
            line for line in old if line.endswith(" +nodiscard")
        ) - Counter(line for line in new if line.endswith(" +nodiscard"))
        old, new = without_nodiscard(old), without_nodiscard(new)
        if old != new:
            diff = [
                line
                for line in difflib.unified_diff(old, new, lineterm="", n=0)
                if line[:1] in "+-" and line[:3] not in ("+++", "---")
            ]
            problems.append(
                f"{label} changed: " + " | ".join(line[:300] for line in diff[:6])
            )
        elif removed:
            problems.append(
                f"{label} lose [[nodiscard]]: "
                + " | ".join(line[:200] for line in removed)
            )
    return problems


def open_ranges(lines: set[int]) -> list[tuple[int, int]]:
    ranges: list[tuple[int, int]] = []
    for n in sorted(lines):
        if ranges and n == ranges[-1][1] + 1:
            ranges[-1] = (ranges[-1][0], n)
        else:
            ranges.append((n, n))
    return ranges


def scope_text(ctx: Context) -> str:
    """Returns scope.md: the files in scope and the open lines of the two
    older files at the run base."""
    lines = [
        "# Scope of the quality pass",
        "",
        (
            "The runner writes this file at the run base. A change outside this scope "
            "fails the Q1 check."
        ),
        "",
        "Each line of these files is in scope:",
        "",
        *[f"- `{rel}`" for rel in NEW_FILES],
        "",
        (
            "In these two older files, only the lines that step 2-3 added are in scope. "
            f"The numbers are line numbers at the run base `{ctx.base[:11]}`. The step 2-3 "
            f"run base is `{ctx.step23_base}`. Each other line is frozen."
        ),
    ]
    for rel in PARTIAL_FILES:
        _, diff = git(ctx, "diff", "-U0", ctx.step23_base, ctx.base, "--", rel)
        text = show(ctx, ctx.base, rel).splitlines()
        lines += ["", f"## `{rel}`", ""]
        for first, last in open_ranges(added_lines(diff)):
            lines += [f"Lines {first} to {last}:", "", "```text"]
            lines += [
                f"{n:4} {text[n - 1]}" for n in range(first, last + 1) if n <= len(text)
            ]
            lines += ["```", ""]
    return "\n".join(lines).rstrip() + "\n"


# --- Checks -------------------------------------------------------------------


def check_scope(ctx: Context) -> tuple:
    """Section 5 check 1: each change is in scope, and the two older files
    change only in the lines that step 2-3 added."""
    out = ctx.facts.get("out_folder", "")
    code, names = git(ctx, "diff", "--name-only", ctx.base, "HEAD")
    if code != 0:
        return False, f"git diff failed: {names.strip()[:300]}", False
    changed = [n for n in names.split() if not (out and n.startswith(out + "/"))]
    outside = [n for n in changed if n not in FILES]
    problems = [f"{n} is out of scope" for n in outside]
    for rel in PARTIAL_FILES:
        if rel not in changed:
            continue
        _, opened = git(ctx, "diff", "-U0", ctx.step23_base, ctx.base, "--", rel)
        _, now = git(ctx, "diff", "-U0", ctx.base, "HEAD", "--", rel)
        frozen = frozen_touches(now, added_lines(opened))
        if frozen:
            text = show(ctx, ctx.base, rel).splitlines()
            shown = "; ".join(
                f"line {n}: {text[n - 1].strip()[:80] if 0 < n <= len(text) else '(end)'}"
                for n in frozen[:5]
            )
            problems.append(
                f"{rel} changes frozen lines outside the step 2-3 hunks: {shown}"
            )
    if problems:
        return False, "; ".join(problems)
    return True, (
        f"{len(changed)} changed files since the run base, each in scope; "
        f"error.hpp and CMakeLists.txt change only step 2-3 lines"
    )


def check_case_list(ctx: Context) -> tuple:
    """Section 5 check 3: each target has the baseline case list, and each
    case passed."""
    baseline = ctx.frozen.get("cases") or {}
    current = target_cases(ctx)
    problems = []
    for target in TARGETS:
        old = sorted(baseline.get(target, []))
        new = current.get(target, {})
        added = sorted(set(new) - set(old))
        removed = sorted(set(old) - set(new))
        bad = sorted(f"{n} {r}" for n, r in new.items() if r != "passed")
        if added:
            problems.append(f"{target} has new cases {added}")
        if removed:
            problems.append(f"{target} lost cases {removed}")
        if bad:
            problems.append(f"{target} cases did not pass: {bad}")
    total = sum(len(v) for v in baseline.values())
    if not baseline:
        return False, "the baseline has no case list", False
    if problems:
        return False, "; ".join(problems)
    return True, f"each target has its {total} baseline cases, and each passed"


def check_interface(ctx: Context) -> tuple:
    """Section 5 check 5: the frozen interface matches the baseline."""
    current = interface_snapshot(ctx)
    ctx.facts["interface"] = current
    if current["errors"]:
        return False, "the interface dump failed: " + "; ".join(current["errors"])
    problems = snapshot_differences(ctx.frozen["interface"], current)
    if problems:
        return False, "; ".join(problems)
    count = sum(len(v) for v in current["declarations"].values())
    return True, (
        f"{count} frozen declarations, the 15 to_string texts, and "
        f"{len(current['cmake'])} frozen CMake commands match the baseline"
    )


def check_suppressions(ctx: Context) -> tuple:
    """Section 5 check 6: no new NOLINT, warning pragma, or disabled test."""
    problems = []
    for rel in FILES:
        path = ctx.worktree / rel
        now = suppressions(path.read_text() if path.is_file() else "")
        added = now - suppressions(show(ctx, ctx.base, rel))
        if added:
            problems.append(
                f"{rel} adds " + ", ".join(f"{text}" for (_, text) in added)
            )
    if problems:
        return False, "; ".join(problems)
    return (
        True,
        "no file in scope adds a NOLINT, a pragma, or a disabled or skipped test",
    )


# The checks of a check stage, after the core build and test checks S2.1
# and T1, as (id, check, repairable). The S ids are the step 2-3 checks.
CHECKS = [
    ("Q1", check_scope, True),
    ("S2.1w", step23.check_warnings, True),
    ("Q3", check_case_list, True),
    ("S2.2", step23.check_step2_cases, True),
    ("S3.2", step23.check_step3_cases, True),
    ("S2.3", step23.check_probe, True),
    ("S3.1", step23.check_package_xml, True),
    ("S3.3", step23.check_grep, True),
    ("Q5", check_interface, True),
    ("Q6", check_suppressions, True),
]
# These read only the sources, so they also run after a failed build.
SOURCE_CHECKS = {"Q1", "S3.1", "S3.3", "Q5", "Q6"}
SANITIZE_CHECKS = [("S3.4", step23.check_tsan, True)]
EXIT_CHECKS = CHECKS + SANITIZE_CHECKS
run_checks = step23.run_checks
missing_tools = step23.missing_tools
