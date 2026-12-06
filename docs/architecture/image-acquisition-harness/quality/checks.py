# ------------------------------------------------------------------------------
#  Filename: checks.py
#
#  Purpose:  Holds the checks that each quality step shares: the scope of
#            each change, the new compiler warnings, the gtest case list of
#            each target, the required cases, the repeated runs, the probe,
#            the rclcpp and sensor_msgs grep, the frozen interface from a
#            clang AST dump, the frozen CMake commands, the test strength,
#            the build model, the CMake layout, the new suppressions, the
#            comment and complexity gates, the installed manifest and export,
#            the test environment, and the ThreadSanitizer run. Each check
#            reads the step data from the QualityStep in its context.
#
#  Usage:    from quality import checks
#
#  Copyright (C) 2026 Logan Kaising.  All rights reserved.
# ------------------------------------------------------------------------------

from __future__ import annotations

import difflib
import json
import re
import shlex
import shutil
import subprocess
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from core import build
from core.build import Shell

from quality import buildmodel, complexity, metrics
from quality.config import QualityStep

# --- Configuration ------------------------------------------------------------

# A new [[nodiscard]] is allowed. A removed one fails.
NODISCARD = "WarnUnusedResultAttr"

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
class Context:
    """What a check reads. A check may add its findings to facts."""

    worktree: Path
    base: str
    shell: Shell
    log_dir: Path
    colcon: list[str]
    timeout_s: float
    run_dir: Path
    baseline: list[dict]
    prefix: list[str]
    facts: dict = field(default_factory=dict)
    step23_base: str = ""
    clang: list[str] = field(default_factory=list)
    frozen: dict = field(default_factory=dict)
    cfg: QualityStep | None = None
    # The settings of the run, the driver check, and the measures of the
    # base of the round.
    settings: dict = field(default_factory=dict)
    guard: Callable[[], str] | None = None
    round_base: dict = field(default_factory=dict)


# --- Helpers ------------------------------------------------------------------


def missing_tools(env: dict[str, str], names: list[str]) -> list[str]:
    return [n for n in names if not shutil.which(n, path=env.get("PATH"))]


def git(ctx: Context, *args: str) -> tuple[int, str]:
    result = subprocess.run(
        ["git", *args],
        cwd=ctx.worktree,
        capture_output=True,
        text=True,
        stdin=subprocess.DEVNULL,
        check=False,
    )
    return result.returncode, result.stdout + result.stderr


def show(ctx: Context, commit: str, rel: str) -> str:
    code, text = git(ctx, "show", f"{commit}:{rel}")
    return text if code == 0 else ""


def keep_results(ctx: Context, build_base: Path, targets: list[str]) -> None:
    """Copies the gtest XML and output of each target to the stage logs."""
    package = ctx.cfg.package
    folder = ctx.log_dir / "gtest"
    folder.mkdir(parents=True, exist_ok=True)
    base = build_base / package
    for target in targets:
        for source in (
            base / "test_results" / package / f"{target}.gtest.xml",
            base / "ament_cmake_gtest" / f"{target}.txt",
        ):
            if source.is_file():
                shutil.copyfile(source, folder / source.name)


def worktree_cases(ctx: Context) -> dict[str, str]:
    """Returns the result of each case of the worktree build, over all
    targets, and keeps the result files in the stage logs."""
    if "cases" not in ctx.facts:
        package = ctx.cfg.package
        results = ctx.worktree / "build" / package / "test_results" / package
        cases: dict[str, str] = {}
        for target in ctx.cfg.targets:
            cases.update(build.gtest_results(results / f"{target}.gtest.xml", package))
        ctx.facts["cases"] = cases
        keep_results(ctx, ctx.worktree / "build", ctx.cfg.targets)
    return ctx.facts["cases"]


def describe(warnings: list[dict], limit: int = 8) -> str:
    text = "; ".join(
        f"{w['file']}:{w['line']} {w['flag']} {w['text']}" for w in warnings[:limit]
    )
    more = len(warnings) - limit
    return text + (f"; and {more} more" if more > 0 else "")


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
    package = ctx.cfg.package
    results = ctx.worktree / "build" / package / "test_results" / package
    return {
        target: build.gtest_results(results / f"{target}.gtest.xml", package)
        for target in ctx.cfg.targets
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


def include_path(rel: str, pkg: str) -> str:
    """Returns the include spelling of a header: its path below include/,
    src/, or test/ of the package."""
    inside = Path(rel).relative_to(pkg)
    return str(inside.relative_to(inside.parts[0]))


def run_clang(
    ctx: Context, folder: Path, unit: str, extra: list[str]
) -> tuple[str, str]:
    package = ctx.worktree / ctx.cfg.pkg
    argv = [
        *ctx.clang,
        "-x",
        "c++",
        "-std=c++23",
        "-fsyntax-only",
        *[f"-I{package / d}" for d in ctx.cfg.include_dirs],
        *ctx.facts.get("clang_flags", []),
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
    (folder / "unit.cpp").write_text(f'#include "{include_path(rel, ctx.cfg.pkg)}"\n')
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
    lines = [f'#include "{include_path(rel, ctx.cfg.pkg)}"']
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


def kept(cfg: QualityStep, rel: str, entry: dict) -> bool:
    """Tells if the interface rule of the file freezes the entry."""
    rule = cfg.interface[rel]
    if rule == "all":
        if entry["hidden"]:
            return entry["what"] in ("field", "record", "data", "friend") or (
                entry["qual"] in cfg.design_private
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
    entries = [e for e in entries if kept(ctx.cfg, rel, e)]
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


def to_string_probe(ctx: Context) -> tuple[str, str]:
    """Compiles and runs a probe that prints to_string of each code.

    The tests check two of the eleven texts, so the probe freezes them all,
    and the text of a value outside the codes.
    """
    folder = ctx.log_dir / "interface"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "probe.cpp").write_text(ctx.cfg.to_string_probe)
    argv = [
        *ctx.clang,
        "-std=c++23",
        f"-I{ctx.worktree / ctx.cfg.pkg / 'include'}",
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
    cfg = ctx.cfg
    snapshot: dict = {"declarations": {}, "errors": []}
    if cfg.interface_flags_from:
        flags, error = compile_flags(ctx, cfg.interface_flags_from)
        if error:
            snapshot["errors"].append(
                f"the interface dump needs the build flags: {error}"
            )
            snapshot["to_string"], snapshot["cmake"] = "", []
            return snapshot
        ctx.facts["clang_flags"] = flags
    for rel in cfg.interface:
        lines, error = frozen_lines(ctx, rel)
        if error:
            snapshot["errors"].append(f"{rel}: {error}")
        snapshot["declarations"][rel] = lines
    snapshot["to_string"], error = (
        to_string_probe(ctx) if cfg.to_string_probe else ("", "")
    )
    if error:
        snapshot["errors"].append(error)
    snapshot["cmake"] = (
        cmake_commands((ctx.worktree / f"{cfg.pkg}/CMakeLists.txt").read_text())
        if cfg.interface_cmake
        else []
    )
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
        for rel in before["declarations"]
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
    """Returns scope.md: the files in scope and the open lines of the
    partial files at the run base."""
    cfg = ctx.cfg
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
        *[f"- `{rel}`" for rel in cfg.new_files],
    ]
    if cfg.partial_files:
        lines += [
            "",
            cfg.partial_text.format(base=ctx.base[:11], partial_base=ctx.step23_base),
        ]
    for rel in cfg.partial_files:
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
    """Each change is in scope, and each partial file changes only in the
    lines that the earlier step added."""
    cfg = ctx.cfg
    out = ctx.facts.get("out_folder", "")
    code, names = git(ctx, "diff", "--name-only", ctx.base, "HEAD")
    if code != 0:
        return False, f"git diff failed: {names.strip()[:300]}", False
    changed = [n for n in names.split() if not (out and n.startswith(out + "/"))]
    outside = [n for n in changed if n not in cfg.files]
    problems = [f"{n} is out of scope" for n in outside]
    for rel in cfg.partial_files:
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
            problems.append(f"{rel} {cfg.partial_problem}: {shown}")
    if problems:
        return False, "; ".join(problems)
    detail = f"{len(changed)} changed files since the run base, each in scope"
    return True, detail + (f"; {cfg.scope_detail}" if cfg.scope_detail else "")


def check_case_list(ctx: Context) -> tuple:
    """Each target has the baseline case list, and each case passed."""
    baseline = ctx.frozen.get("cases") or {}
    current = target_cases(ctx)
    problems = []
    for target in ctx.cfg.targets:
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
    """The frozen interface matches the baseline."""
    current = interface_snapshot(ctx)
    ctx.facts["interface"] = current
    if current["errors"]:
        return False, "the interface dump failed: " + "; ".join(current["errors"])
    problems = snapshot_differences(ctx.frozen["interface"], current)
    if problems:
        return False, "; ".join(problems)
    count = sum(len(v) for v in current["declarations"].values())
    parts = [f"{count} frozen declarations"]
    if ctx.cfg.to_string_probe:
        parts.append(f"the {len(current['to_string'].splitlines())} to_string texts")
    if ctx.cfg.interface_cmake:
        parts.append(f"{len(current['cmake'])} frozen CMake commands")
    listed = parts[0] if len(parts) == 1 else ", ".join(parts[:-1])
    if len(parts) > 1:
        listed += f"{',' if len(parts) > 2 else ''} and {parts[-1]}"
    return True, f"{listed} match the baseline"


def check_suppressions(ctx: Context) -> tuple:
    """No new NOLINT, warning pragma, or disabled test."""
    problems = []
    for rel in ctx.cfg.files:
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


def check_warnings(ctx: Context) -> tuple:
    """No warning that the base of the round does not have."""
    found = build.warning_build(
        ctx.shell,
        ctx.colcon,
        ctx.worktree,
        ctx.run_dir / "warnings",
        ctx.cfg.package,
        ctx.timeout_s,
    )
    ctx.facts["warnings"] = found
    if found["exit"] != 0:
        return False, (f"the full warning build ended with exit {found['exit']}")
    new = build.new_warnings(ctx.baseline, found["warnings"])
    ctx.facts["new_warnings"] = new
    if new:
        return False, (f"new compiler warnings ({len(new)}): {describe(new)}")
    return True, (
        f"no new warning: {len(found['warnings'])} in the package "
        f"files, {len(ctx.baseline)} at the run base"
    )


def required_cases(targets: list[str]) -> Callable[[Context], tuple]:
    """Returns a check that each required case of the targets passed."""

    def check(ctx: Context) -> tuple:
        required = [name for target in targets for name in ctx.cfg.cases[target]]
        return build.case_check(worktree_cases(ctx), required)

    return check


def check_probe(ctx: Context) -> tuple:
    """The probe source is unchanged, and the probe exists."""
    source, probe = ctx.cfg.probe_source, ctx.cfg.probe
    code, output = git(ctx, "diff", "--quiet", ctx.base, "--", source)
    exists = (ctx.worktree / probe).is_file()
    if code not in (0, 1):
        return False, f"git diff failed: {output.strip()}", False
    return (
        code == 0 and exists,
        (
            f"{source} {'unchanged' if code == 0 else 'changed'} "
            f"since the run base; {probe} "
            f"{'exists' if exists else 'is missing'}"
        ),
    )


def check_grep(ctx: Context) -> tuple:
    """The frame API names neither rclcpp nor sensor_msgs."""
    code, output = git(
        ctx, "grep", "-n", "-E", "rclcpp|sensor_msgs", "--", *ctx.cfg.grep_paths
    )
    if code == 1 and not output.strip():
        return True, "git grep printed nothing and exited 1"
    if code == 0:
        lines = output.strip().splitlines()
        return False, (f"git grep found {len(lines)} lines: " + "; ".join(lines[:5]))
    return False, f"git grep exit {code}: {output.strip()[:300]}", False


def check_tsan(ctx: Context) -> tuple:
    """The sanitized targets pass under ThreadSanitizer."""
    missing = missing_tools(ctx.shell.env, [ctx.prefix[0], ctx.colcon[0]])
    if missing:
        return False, f"missing tool on PATH: {', '.join(missing)}", False
    folder = ctx.run_dir / "sanitize-thread"
    result = build.sanitizer_test(
        ctx.shell,
        ctx.colcon,
        ctx.worktree,
        folder,
        ctx.cfg.package,
        "thread",
        ctx.cfg.sanitize_targets,
        ctx.prefix,
        ctx.timeout_s,
    )
    ctx.facts["tsan"] = result
    keep_results(ctx, folder / "b", ctx.cfg.sanitize_targets)
    if result["build_exit"] != 0:
        return False, (
            f"the ThreadSanitizer build ended with exit {result['build_exit']}"
        )
    if result["fatal"]:
        return (
            False,
            (f"the ThreadSanitizer run cannot start: {result['fatal'][0]}"),
            False,
        )
    passed, detail = build.case_check(result["cases"], ctx.cfg.sanitize_cases)
    reports = result["reports"]
    if reports:
        passed = False
        detail = (
            "ThreadSanitizer reports in "
            + ", ".join(f"{case} ({lines[0]})" for case, lines in reports.items())
            + f"; gtest results: {detail}"
        )
    elif passed and result["test_exit"] != 0:
        passed = False
        detail = (
            f"colcon test ended with exit {result['test_exit']} with "
            f"no ThreadSanitizer report; {detail}"
        )
    elif passed:
        detail = f"{detail} under ThreadSanitizer, with no report"
    return passed, detail


def add_result(checks: list[dict], entry: dict) -> None:
    """Appends a check result. A result whose id is already in the list adds
    to that entry. A failed entry keeps only the details of its failed parts."""
    earlier = next((c for c in checks if c["id"] == entry["id"]), None)
    if earlier is None:
        checks.append(entry)
    elif entry["passed"] == earlier["passed"]:
        earlier["detail"] += f"; {entry['detail']}"
        earlier["repairable"] = earlier["repairable"] and entry["repairable"]
    elif not entry["passed"]:
        earlier.update(
            passed=False, detail=entry["detail"], repairable=entry["repairable"]
        )


def run_checks(
    ctx: Context, entries: list, checks: list[dict], only: set[str] | None = None
) -> None:
    """Runs each entry and appends its result to checks."""
    for check_id, function, repairable in entries:
        if only is not None and check_id not in only:
            continue
        found = function(ctx)
        passed, detail = found[0], found[1]
        flag = found[2] if len(found) > 2 else repairable
        ctx.shell.note(f"# check {check_id}: {'PASS' if passed else 'FAIL'} {detail}")
        add_result(
            checks,
            {"id": check_id, "passed": passed, "detail": detail, "repairable": flag},
        )


# --- Scratch configure --------------------------------------------------------


def configured(ctx: Context) -> dict:
    """Configures the package of the worktree in a scratch folder once for
    each stage, and returns the build model and the folder of the configure.

    The folder is in the run folder, so that no CMake tree reaches the
    output folder. The stage logs keep the model and the configure output.
    """
    if "configured" in ctx.facts:
        return ctx.facts["configured"]
    folder = ctx.run_dir / "configure"
    shutil.rmtree(folder, ignore_errors=True)
    cmake = (ctx.settings.get("build_model") or {}).get("cmake", ["cmake"])
    logs = ctx.log_dir / "model"
    logs.mkdir(parents=True, exist_ok=True)
    source = ctx.worktree / ctx.cfg.pkg
    model, output = buildmodel.snapshot(cmake, source, folder, ctx.shell.env, 600)
    (logs / "configure.log").write_text(output)
    if model is not None:
        (logs / "model.json").write_text(json.dumps(model, indent=2))
    found = {
        "model": model,
        "build": folder / "b",
        "error": ""
        if model is not None
        else f"the scratch configure failed: {output[-400:]}",
    }
    ctx.facts["configured"] = found
    return found


FLAG_RE = re.compile(r"^(?:-I|-isystem|-iquote|-D|-std=)")


def compile_flags(ctx: Context, rel: str) -> tuple[list[str], str]:
    """Returns the include, define, and standard flags of one source file
    from the compile database of the scratch configure."""
    found = configured(ctx)
    if found["error"]:
        return [], found["error"]
    database = found["build"] / "compile_commands.json"
    target = (ctx.worktree / rel).resolve()
    try:
        entries = json.loads(database.read_text())
    except (OSError, json.JSONDecodeError) as error:
        return [], f"{database} is not readable: {error}"
    for entry in entries:
        if Path(entry["file"]).resolve() != target:
            continue
        argv = entry.get("arguments") or shlex.split(entry["command"])
        flags: list[str] = []
        for index, arg in enumerate(argv):
            if arg in ("-isystem", "-I", "-iquote", "-D") and index + 1 < len(argv):
                flags += [arg, argv[index + 1]]
            elif FLAG_RE.match(arg) and arg not in ("-isystem", "-I", "-iquote", "-D"):
                flags.append(arg)
        return flags, ""
    return [], f"the compile database has no entry for {rel}"


# --- Test strength ------------------------------------------------------------

ASSERTION_RE = re.compile(r"^(?:EXPECT|ASSERT)_[A-Z0-9_]+$")
TEST_MACROS = ("TEST", "TEST_F", "TEST_P")


def code_tokens(text: str) -> list[str]:
    """Returns the C++ tokens of text without its comments. A string or char
    literal is one token, so a brace inside it does not count."""
    code, _ = metrics.cpp_parts(text)
    return [
        m.group(0)
        for m in metrics.CPP_TOKEN_RE.finditer("\n".join(code))
        if not m.group(0).isspace()
    ]


def assertion_counts(text: str) -> dict[str, int]:
    """Returns the EXPECT_ and ASSERT_ calls in the body of each test case,
    by Suite.Case. A call in a helper that the body calls does not count."""
    tokens = code_tokens(text)
    counts: dict[str, int] = {}
    index = 0
    while index < len(tokens):
        if tokens[index] in TEST_MACROS and tokens[index + 1 : index + 2] == ["("]:
            close = tokens.index(")", index)
            name = ".".join(t for t in tokens[index + 2 : close] if t != ",")
            start = tokens.index("{", close)
            depth, end = 0, start
            for end in range(start, len(tokens)):
                depth += {"{": 1, "}": -1}.get(tokens[end], 0)
                if depth == 0:
                    break
            body = tokens[start:end]
            counts[name] = sum(
                1
                for n, token in enumerate(body[:-1])
                if ASSERTION_RE.match(token) and body[n + 1] == "("
            )
            index = end
        index += 1
    return counts


def constant_values(ctx: Context) -> tuple[dict[str, str], str]:
    """Returns the type and the value of each frozen test constant, as clang
    evaluates them.

    A probe includes the test file and copies each constant into a new
    constexpr variable. The clang AST dump of each copy holds its type and
    its value, so a rewrite that keeps the value keeps the entry.
    """
    cfg = ctx.cfg
    flags, error = compile_flags(ctx, cfg.strength_file)
    if error:
        return {}, error
    folder = ctx.log_dir / "strength"
    folder.mkdir(parents=True, exist_ok=True)
    lines = [
        f'#include "{(ctx.worktree / cfg.strength_file).resolve()}"',
        f"using namespace {cfg.strength_namespace};",
        *[f"constexpr auto quality_value_{n} = {n};" for n in cfg.frozen_constants],
    ]
    (folder / "probe.cpp").write_text("\n".join(lines) + "\n")
    argv = [
        *ctx.clang,
        "-x",
        "c++",
        "-std=c++23",
        "-fsyntax-only",
        *flags,
        "-Xclang",
        "-ast-dump",
        "-Xclang",
        "-ast-dump-filter=quality_value_",
        "probe.cpp",
    ]
    result = subprocess.run(
        argv,
        cwd=folder,
        capture_output=True,
        text=True,
        stdin=subprocess.DEVNULL,
        check=False,
    )
    (folder / "probe.log").write_text(result.stdout + result.stderr)
    if result.returncode != 0:
        errors = re.findall(r"error: (.*)", result.stderr)
        return {}, "the constant probe did not build: " + "; ".join(errors[:4])
    return parse_values(result.stdout), ""


def parse_values(dump: str) -> dict[str, str]:
    """Reads the type and the value of each quality_value_ copy of a clang
    AST text dump. A value line has no node address."""
    values: dict[str, str] = {}
    for block in re.split(r"^Dumping ", dump, flags=re.MULTILINE)[1:]:
        lines = block.splitlines()
        name = lines[0].rstrip(":").rsplit("quality_value_", 1)[-1]
        types = re.findall(r"'([^']*)'", lines[1]) if len(lines) > 1 else []
        value = []
        for line in lines[2:]:
            if "0x" in line or not line.strip():
                break
            value.append(line.lstrip("|`- "))
        values[name] = f"{types[-1] if types else '?'} = {' '.join(value)}"
    return values


def strength_snapshot(ctx: Context) -> dict:
    """Returns the frozen constants and the assertion count of each case."""
    path = ctx.worktree / ctx.cfg.strength_file
    values, error = constant_values(ctx)
    found = {
        "constants": values,
        "counts": assertion_counts(path.read_text() if path.is_file() else ""),
        "errors": [error] if error else [],
    }
    (ctx.log_dir / "strength").mkdir(parents=True, exist_ok=True)
    (ctx.log_dir / "strength" / "strength.json").write_text(json.dumps(found, indent=2))
    return found


def check_strength(ctx: Context) -> tuple:
    """The frozen test constants keep their names, types, and values, and no
    case has fewer EXPECT_ and ASSERT_ calls than at the run base."""
    before = ctx.frozen.get("strength") or {}
    now = strength_snapshot(ctx)
    ctx.facts["strength"] = now
    problems = list(now["errors"])
    for name in ctx.cfg.frozen_constants:
        old, new = before["constants"].get(name), now["constants"].get(name)
        if new != old and not now["errors"]:
            problems.append(f"{name} was {old}, now {new or 'missing'}")
    for case, count in before["counts"].items():
        current = now["counts"].get(case)
        if current is None:
            problems.append(f"case {case} is missing")
        elif current < count:
            problems.append(
                f"{case} has {current} EXPECT_ and ASSERT_ calls, not {count}"
            )
    if problems:
        return False, "; ".join(problems)
    total = sum(now["counts"].values())
    return True, (
        f"the {len(ctx.cfg.frozen_constants)} frozen constants keep their types and "
        f"values, and the {len(now['counts'])} cases have {total} EXPECT_ and ASSERT_ "
        f"calls, none fewer than at the run base"
    )


# --- Build model --------------------------------------------------------------


def check_model(ctx: Context) -> tuple:
    """What other packages and the install see equals the baseline. A
    removed private item other than a warning option passes and is listed."""
    found = configured(ctx)
    if found["error"]:
        return False, found["error"]
    problems, removed = buildmodel.compare(ctx.frozen["model"], found["model"])
    ctx.facts["model_removed"] = removed
    if problems:
        more = f"; and {len(problems) - 6} more" if len(problems) > 6 else ""
        return False, "the build model changed: " + "; ".join(problems[:6]) + more
    targets = len(found["model"]["targets"])
    if removed:
        return True, (
            f"the {targets} targets, their sources, their interface items, the installs, "
            f"the exports, and the tests match the baseline; removed private items: "
            + "; ".join(removed)
        )
    return True, (
        f"the {targets} targets, their sources, their interface and private items, the "
        f"installs, the exports, and the tests match the baseline"
    )


# --- CMake layout -------------------------------------------------------------


@dataclass
class Command:
    name: str
    args: list[str]
    line: int


def cmake_parse(text: str) -> list[Command]:
    """Returns each command of a CMake file with its arguments and its line.

    It drops comments and keeps a quoted argument as one item. It is
    enough for the plain CMake of this package, not for each CMake form.
    """
    found = []
    code, _ = metrics.cmake_parts(text)
    words_re = re.compile(r'"(?:\\.|[^"\\])*"|[()]|[^\s()"]+')
    tokens = [
        (m.group(0), n + 1)
        for n, line in enumerate(code)
        for m in words_re.finditer(line)
    ]
    index = 0
    while index < len(tokens):
        word, line = tokens[index]
        if (
            re.fullmatch(r"[A-Za-z_]\w*", word)
            and index + 1 < len(tokens)
            and tokens[index + 1][0] == "("
        ):
            depth, args, end = 0, [], index + 1
            for end in range(index + 1, len(tokens)):
                token = tokens[end][0]
                if token == "(":
                    depth += 1
                    if depth == 1:
                        continue
                elif token == ")":
                    depth -= 1
                    if depth == 0:
                        break
                args.append(token)
            found.append(Command(word.lower(), args, line))
            index = end
        index += 1
    return found


def labels(text: str) -> list[tuple[int, str]]:
    """Returns the labeled block lines, like # --- name ---, with lines."""
    found = []
    for number, line in enumerate(text.splitlines(), 1):
        match = re.match(r"\s*#\s*---\s*(\S+)", line)
        # The file banner lines are dashes only.
        if match and re.search(r"[A-Za-z]", match.group(1)):
            found.append((number, match.group(1)))
    return found


def block_of(found: list[tuple[int, str]], line: int) -> str:
    """Returns the label of the block that holds a line."""
    owner = ""
    for number, name in found:
        if number > line:
            break
        owner = name
    return owner


def layout_problems(cfg: QualityStep, base_text: str, text: str) -> list[str]:
    """Returns each broken CMake layout rule of design section 12."""
    problems = []
    base, now = cmake_parse(base_text), cmake_parse(text)
    base_labels, now_labels = labels(base_text), labels(text)
    if [n for _, n in now_labels] != [n for _, n in base_labels]:
        problems.append(
            f"the block labels are {[n for _, n in now_labels]}, not "
            f"{[n for _, n in base_labels]}"
        )
    for command in now:
        if command.name == "add_library" and command.args:
            owner = block_of(now_labels, command.line)
            if owner != command.args[0]:
                problems.append(
                    f"add_library({command.args[0]} ...) on line {command.line} is in the "
                    f"block {owner or '(none)'}, not in its own labeled block"
                )

    def installs(commands: list[Command]) -> list[list[str]]:
        return sorted(c.args for c in commands if c.name == "install")

    if installs(now) != installs(base):
        problems.append("the install calls changed from the run base")
    shared = [
        c.args
        for c in now
        if c.name == "install"
        and all(t in c.args for t in cfg.layout_shared_install)
        and c.args[:1] == ["TARGETS"]
    ]
    if len(shared) != 1:
        problems.append(
            f"{len(shared)} shared install(TARGETS {' '.join(cfg.layout_shared_install)} "
            f"...) calls, not 1"
        )
    exports = [c.args for c in now if c.name.startswith("ament_export_")]
    base_exports = [c.args for c in base if c.name.startswith("ament_export_")]
    if exports != base_exports:
        problems.append(
            f"the ament_export_* lines changed: {exports} from {base_exports}"
        )
    gtest = [
        c
        for c in now
        if c.name == "find_package" and c.args[:1] == ["ament_cmake_gtest"]
    ]
    if len(gtest) != 1:
        problems.append(
            f"find_package(ament_cmake_gtest ...) appears {len(gtest)} times"
        )
    library = cfg.layout_library
    own = [
        c
        for c in now
        if c.name == "install"
        and c.args[:2] == ["TARGETS", library]
        and "EXPORT" in c.args
        and c.args[c.args.index("EXPORT") + 1 :][:1] == ["export_${PROJECT_NAME}"]
    ]
    if len(own) != 1:
        problems.append(
            f"no own install(TARGETS {library} EXPORT export_${{PROJECT_NAME}} ...)"
        )
    links = [
        a
        for c in now
        if c.name == "target_link_libraries" and c.args[:1] == [library]
        for a in c.args[1:]
        if a not in VISIBILITY
    ]
    named = {cfg.layout_links.get(a) for a in links}
    if any(a not in cfg.layout_links for a in links) or named != set(
        cfg.layout_links.values()
    ):
        problems.append(
            f"{library} links {links}; it must link only {sorted(set(cfg.layout_links.values()))}"
        )
    includes = [
        c.args[1:]
        for c in now
        if c.name == "target_include_directories" and c.args[:1] == [library]
    ]
    private_src = any(
        args[:1] == ["PRIVATE"] and any(a.strip('"').endswith("/src") for a in args[1:])
        for args in includes
    )
    public_src = any(
        args[:1] != ["PRIVATE"] and any("/src" in a for a in args) for args in includes
    )
    if not private_src or public_src:
        problems.append(
            f"{library} must reach src/ only through a PRIVATE include path; its "
            f"include calls are {includes}"
        )
    problems += test_block_problems(cfg, now, now_labels)
    return problems


def test_block_problems(
    cfg: QualityStep, now: list[Command], found: list[tuple[int, str]]
) -> list[str]:
    """Checks that the test target of the library is added inside an
    if(BUILD_TESTING) of the block of the library."""
    stack: list[Command] = []
    inside = None
    for command in now:
        if command.name == "if":
            stack.append(command)
        elif command.name == "endif" and stack:
            stack.pop()
        elif command.name == "ament_add_gtest" and command.args[:1] == [
            cfg.layout_test
        ]:
            in_block = block_of(found, command.line) == cfg.layout_library
            guarded = any(
                c.args == ["BUILD_TESTING"]
                and block_of(found, c.line) == cfg.layout_library
                for c in stack
            )
            inside = in_block and guarded
    if inside is None:
        return [f"no ament_add_gtest({cfg.layout_test} ...)"]
    if not inside:
        return [
            (
                f"ament_add_gtest({cfg.layout_test} ...) is not inside an "
                f"if(BUILD_TESTING) of the {cfg.layout_library} block"
            )
        ]
    return []


def check_layout(ctx: Context) -> tuple:
    """The CMake layout rules of design section 12 still hold."""
    rel = f"{ctx.cfg.pkg}/CMakeLists.txt"
    code, base_text = git(ctx, "show", f"{ctx.base}:{rel}")
    if code != 0:
        return False, f"git show of {rel} failed", False
    problems = layout_problems(ctx.cfg, base_text, (ctx.worktree / rel).read_text())
    if problems:
        return False, "; ".join(problems)
    return True, (
        f"each library has its labeled block and its install call, the labels, the "
        f"install calls, and the ament_export_* lines match the run base, and "
        f"{ctx.cfg.layout_test} is inside the if(BUILD_TESTING) of its block"
    )


# --- Comments and complexity --------------------------------------------------


def measure(ctx: Context) -> dict:
    """Measures the size, the comments, and the complexity of each group
    once for each stage. The logs keep the numbers and the tool output."""
    if "metrics" in ctx.facts:
        return ctx.facts["metrics"]
    cfg = ctx.cfg
    folder = ctx.log_dir / "metrics"
    folder.mkdir(parents=True, exist_ok=True)
    found: dict = {
        "size": metrics.measure_files(
            metrics.reader(ctx.worktree, None), cfg.metric_groups
        ),
        "complexity": None,
        "error": "",
    }
    if cfg.complexity_groups:
        configure = configured(ctx)
        if configure["error"]:
            found["error"] = configure["error"]
        else:
            tool = (ctx.settings.get("complexity") or {}).get(
                "clang_tidy", ["clang-tidy-20"]
            )
            measured = complexity.measure(
                tool,
                configure["build"],
                ctx.worktree,
                cfg.complexity_groups,
                ctx.shell.env,
                ctx.timeout_s,
            )
            (folder / "complexity.txt").write_text(measured.pop("output"))
            found["complexity"] = measured
            found["error"] = measured["error"]
    (folder / "metrics.json").write_text(json.dumps(found, indent=2))
    ctx.facts["metrics"] = found
    return found


def check_comments(ctx: Context) -> tuple:
    """No group has more comment lines or comment words than at the base of
    the round."""
    now = measure(ctx)["size"]["groups"]
    base = ctx.round_base["size"]["groups"]
    problems, parts = [], []
    for name, values in now.items():
        old = base.get(name, values)
        parts.append(
            f"{name} {values['comment_lines']} lines and {values['comment_words']} words "
            f"(base {old['comment_lines']} and {old['comment_words']})"
        )
        for key in ("comment_lines", "comment_words"):
            if values[key] > old[key]:
                problems.append(
                    f"{name} {key.replace('_', ' ')} grew from {old[key]} to {values[key]}"
                )
    if problems:
        return False, "; ".join(problems) + "; " + ", ".join(parts)
    return (
        True,
        "no group has more comments than at the base of the round: " + ", ".join(parts),
    )


def check_complexity(ctx: Context) -> tuple:
    """The total cognitive complexity of no group rose above the base of the
    round."""
    found = measure(ctx)
    if found["error"]:
        return False, f"the complexity measure failed: {found['error']}"
    now = found["complexity"]["groups"]
    base = ctx.round_base["complexity"]["groups"]
    problems, parts = [], []
    for name, values in now.items():
        old = base.get(name, values)["complexity"]
        parts.append(f"{name} {values['complexity']} (base {old})")
        if values["complexity"] > old:
            highest = [
                f"{f['name']} {f['complexity']}"
                for f in complexity.top(
                    [
                        f
                        for f in found["complexity"]["functions"]
                        if f["file"] in ctx.cfg.complexity_groups[name]
                    ],
                    3,
                )
            ]
            problems.append(
                f"{name} complexity rose from {old} to {values['complexity']}; highest: "
                + ", ".join(highest)
            )
    if problems:
        return False, "; ".join(problems)
    return True, "no group is more complex than at the base of the round: " + ", ".join(
        parts
    )


# --- Tests --------------------------------------------------------------------


def check_required(ctx: Context) -> tuple:
    """Each required case of each target passed, and an exact target has no
    other case."""
    cases = target_cases(ctx)
    keep_results(ctx, ctx.worktree / "build", ctx.cfg.targets)
    flat = {name: state for found in cases.values() for name, state in found.items()}
    required = [name for names in ctx.cfg.cases.values() for name in names]
    passed, detail = build.case_check(flat, required)
    for target in ctx.cfg.exact_targets:
        extra = sorted(set(cases.get(target, {})) - set(ctx.cfg.cases[target]))
        if extra:
            passed = False
            detail += f"; {target} has cases that the design does not name: {extra}"
    return passed, detail


def check_repeat(ctx: Context) -> tuple:
    """The repeat target passes the configured number of runs in a row,
    each read from its own gtest XML."""
    cfg = ctx.cfg
    runs = int(ctx.settings["test_repeat_runs"])
    result = build.repeat_test(
        ctx.shell,
        ctx.colcon,
        ctx.worktree,
        cfg.package,
        cfg.repeat_target,
        runs,
        cfg.cases[cfg.repeat_target],
        ctx.timeout_s,
        ctx.log_dir / "repeat",
        ctx.guard,
    )
    ctx.facts["repeat"] = result
    if result["guard"]:
        return False, result["guard"], False
    if result["passed"]:
        return True, f"{cfg.repeat_target} passed {runs} runs in a row"
    bad = ", ".join(f"{n} {s}" for n, s in result["failed_cases"].items())
    last = result["runs"][-1] if result["runs"] else {}
    return False, (
        f"{cfg.repeat_target} failed in run {result['failed_run']} of {runs} "
        f"(exit {last.get('exit')}): {bad or 'no case result'}"
    )


def check_test_env(ctx: Context) -> tuple:
    """The stage runs with the test domain and discovery range of test_env.
    Domain 0 is the domain of the driver on the rig."""
    env = ctx.shell.env
    wanted = {k: str(v) for k, v in (ctx.settings.get("test_env") or {}).items()}
    domain = env.get("ROS_DOMAIN_ID", "")
    seen = (
        f"ROS_DOMAIN_ID={domain or 'unset'}, ROS_AUTOMATIC_DISCOVERY_RANGE="
        f"{env.get('ROS_AUTOMATIC_DISCOVERY_RANGE', 'unset')}"
    )
    problems = []
    if not domain.isdigit() or int(domain) == 0:
        problems.append("ROS_DOMAIN_ID must be a number other than 0")
    if env.get("ROS_AUTOMATIC_DISCOVERY_RANGE") != "LOCALHOST":
        problems.append("ROS_AUTOMATIC_DISCOVERY_RANGE must be LOCALHOST")
    if any(env.get(k) != v for k, v in wanted.items()) or set(wanted) != {
        "ROS_DOMAIN_ID",
        "ROS_AUTOMATIC_DISCOVERY_RANGE",
    }:
        problems.append(f"the stage environment does not match test_env {wanted}")
    if problems:
        return (
            False,
            f"the test environment is wrong ({seen}): " + "; ".join(problems),
            False,
        )
    return True, f"the tests run with {seen}"


# --- Regressions --------------------------------------------------------------


def check_manifest(ctx: Context) -> tuple:
    """The installed manifest lists the dependency."""
    package = ctx.cfg.package
    path = ctx.worktree / "install" / package / "share" / package / "package.xml"
    text = path.read_text(errors="replace") if path.is_file() else ""
    depends = re.findall(r"<depend>\s*([^<\s]+)\s*</depend>", text)
    if ctx.cfg.manifest_depend in depends:
        return True, f"the installed manifest lists {ctx.cfg.manifest_depend}"
    return False, (
        f"the installed manifest {path.relative_to(ctx.worktree)} lists {depends}, "
        f"without {ctx.cfg.manifest_depend}"
    )


def check_export(ctx: Context) -> tuple:
    """The installed export files name the library, and its header is
    installed."""
    cfg = ctx.cfg
    install = ctx.worktree / "install" / cfg.package
    share = install / "share" / cfg.package / "cmake"
    exports = sorted(share.glob("export_*.cmake")) if share.is_dir() else []
    named = any(cfg.export_library in p.read_text(errors="replace") for p in exports)
    header = install / "include" / cfg.package / cfg.installed_header
    if named and header.is_file():
        return (
            True,
            f"the installed export files name {cfg.export_library}, and its header is installed",
        )
    return False, (
        f"{cfg.export_library} is {'' if named else 'not '}named in the installed "
        f"export files {[p.name for p in exports]}; {header.relative_to(ctx.worktree)} is "
        f"{'installed' if header.is_file() else 'missing'}"
    )


# --- Design citations ---------------------------------------------------------


def citations(ctx: Context) -> list[dict]:
    """Returns each design citation of the cited file, with the cited lines
    at the run base."""
    rel = ctx.cfg.cited_file
    name = Path(rel).name
    design = show(ctx, ctx.base, ctx.cfg.design).splitlines()
    text = show(ctx, ctx.base, rel).splitlines()
    found = []
    for number, line in enumerate(design, 1):
        for match in re.finditer(rf"{re.escape(name)}:(\d+)(?:-(\d+))?", line):
            first = int(match.group(1))
            last = int(match.group(2) or first)
            found.append(
                {
                    "design_line": number,
                    "cited": match.group(0),
                    "first": first,
                    "last": last,
                    "text": text[first - 1 : last],
                }
            )
    return found


def locate(lines: list[str], text: str) -> str:
    """Returns the line range of the same lines in text, or how it changed.

    The lines compare without leading and trailing spaces.
    """
    want = [line.strip() for line in lines]
    have = [line.strip() for line in text.splitlines()]
    if not want:
        return "no lines cited"
    hits = [
        n + 1
        for n in range(len(have) - len(want) + 1)
        if have[n : n + len(want)] == want
    ]
    if len(hits) == 1:
        first = hits[0]
        last = first + len(want) - 1
        return f"{first}-{last}" if last != first else str(first)
    if hits:
        return "several places: " + ", ".join(str(h) for h in hits)
    firsts = [n + 1 for n, line in enumerate(have) if line == want[0]]
    return (
        f"the text changed; its first line is at {', '.join(map(str, firsts))}"
        if firsts
        else "the text changed; its first line is gone"
    )
