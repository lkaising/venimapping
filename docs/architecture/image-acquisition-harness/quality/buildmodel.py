# ------------------------------------------------------------------------------
#  Filename: buildmodel.py
#
#  Purpose:  Reads the build model of a CMake package from a configure in a
#            scratch folder, and compares two models. A deferred probe reads
#            the evaluated properties of each target after the last line of
#            CMakeLists.txt. The generated install script, test file, and
#            export files give the installs, the test registrations, and what
#            other packages see. So a change of comments, order, whitespace,
#            or variable use does not change the model.
#
#  Usage:    python3 buildmodel.py [--root <worktree>] [--commit <rev>]
#            [--package src/venimapping_camera] [--compare <model.json>]
#            Source scripts/env.sh first, so that find_package works.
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

# --- Configuration ------------------------------------------------------------

# The target properties that come in a private form and an INTERFACE_ form.
FAMILIES = (
    "LINK_LIBRARIES",
    "INCLUDE_DIRECTORIES",
    "COMPILE_OPTIONS",
    "COMPILE_DEFINITIONS",
    "COMPILE_FEATURES",
    "LINK_OPTIONS",
    "LINK_DIRECTORIES",
)
# The target properties with one value.
SCALARS = (
    "TYPE",
    "CXX_STANDARD",
    "CXX_STANDARD_REQUIRED",
    "CXX_EXTENSIONS",
    "POSITION_INDEPENDENT_CODE",
    "OUTPUT_NAME",
    "EXPORT_NAME",
    "VERSION",
    "SOVERSION",
)
# The variables of the top directory that change each target.
VARIABLES = (
    "PROJECT_NAME",
    "CMAKE_MINIMUM_REQUIRED_VERSION",
    "CMAKE_CXX_EXTENSIONS",
    "CMAKE_CXX_STANDARD",
    "BUILD_SHARED_LIBS",
)

# The probe runs after the last line of the top CMakeLists.txt. It writes one
# line for each value: kind, owner, key, and value, with tabs between them.
PROBE = r"""
function(_quality_model)
  set(_out "")
  foreach(_name IN ITEMS @VARIABLES@)
    string(APPEND _out "variable\t-\t${_name}\t${${_name}}\n")
  endforeach()
  get_property(_languages GLOBAL PROPERTY ENABLED_LANGUAGES)
  string(APPEND _out "variable\t-\tENABLED_LANGUAGES\t${_languages}\n")
  get_property(_targets DIRECTORY "${CMAKE_SOURCE_DIR}" PROPERTY BUILDSYSTEM_TARGETS)
  foreach(_target IN LISTS _targets)
    foreach(_key IN ITEMS SOURCES @SCALARS@ @FAMILIES@ @INTERFACES@)
      get_target_property(_value ${_target} ${_key})
      if(NOT _value MATCHES "-NOTFOUND$")
        string(REPLACE "\n" "\\n" _value "${_value}")
        string(APPEND _out "target\t${_target}\t${_key}\t${_value}\n")
      endif()
    endforeach()
  endforeach()
  file(WRITE "${CMAKE_BINARY_DIR}/quality-model.txt" "${_out}")
endfunction()
cmake_language(DEFER DIRECTORY "${CMAKE_SOURCE_DIR}" CALL _quality_model)
"""

LINK_ONLY_RE = re.compile(r"^\$<LINK_ONLY:(.*)>$")
WARNING_RE = re.compile(r"^-W(?!no-)")
SET_PROPERTIES_RE = re.compile(
    r"set_target_properties\((\S+) PROPERTIES\n(.*?)\n\)", re.DOTALL
)
IMPORTED_RE = re.compile(r"add_library\((\S+) (\w+) IMPORTED\)")
PROPERTY_LINE_RE = re.compile(r'^\s*(\w+) "(.*)"\s*$')
EXPORTED_RE = re.compile(r'set\((_exported_\w+) "(.*)"\)')


# --- Configure ----------------------------------------------------------------


def configure(
    cmake: list[str],
    source: Path,
    folder: Path,
    env: dict[str, str] | None,
    timeout_s: float,
    extra_args: list[str] = (),
) -> tuple[int, str]:
    """Configures the package at source into folder/b with the probe.

    The configure also writes compile_commands.json, so the interface,
    test value, and complexity checks get the same flags as the build.
    """
    folder.mkdir(parents=True, exist_ok=True)
    probe = folder / "quality-probe.cmake"
    probe.write_text(
        PROBE.replace("@VARIABLES@", " ".join(VARIABLES))
        .replace("@SCALARS@", " ".join(SCALARS))
        .replace("@FAMILIES@", " ".join(FAMILIES))
        .replace("@INTERFACES@", " ".join(f"INTERFACE_{f}" for f in FAMILIES))
    )
    argv = [
        *cmake,
        "-S",
        str(source),
        "-B",
        str(folder / "b"),
        "-DBUILD_TESTING=ON",
        "-DCMAKE_EXPORT_COMPILE_COMMANDS=ON",
        f"-DCMAKE_PROJECT_INCLUDE={probe}",
        *extra_args,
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
        return 1, f"{' '.join(argv)}: {error}"
    return result.returncode, f"$ {' '.join(argv)}\n{result.stdout}{result.stderr}"


# --- Model --------------------------------------------------------------------


def split_list(value: str) -> list[str]:
    """Splits a CMake list at each top-level ;. A ; inside $<...> stays."""
    items, current, depth, i = [], "", 0, 0
    while i < len(value):
        if value.startswith("$<", i):
            depth += 1
            current += "$<"
            i += 2
            continue
        char = value[i]
        if char == ">" and depth:
            depth -= 1
        if char == ";" and not depth:
            items.append(current)
            current = ""
        else:
            current += char
        i += 1
    items.append(current)
    return [item for item in items if item]


def normalizer(source: Path, build: Path):
    """Returns a function that replaces the source and build folders with
    fixed names, so that two configures in other folders compare."""
    pairs = sorted(
        {
            (str(build.resolve()), "<build>"),
            (str(build), "<build>"),
            (str(source.resolve()), "<source>"),
            (str(source), "<source>"),
        },
        key=lambda p: -len(p[0]),
    )

    def norm(text: str) -> str:
        for old, new in pairs:
            text = text.replace(old, new)
        return text

    return norm


def target_model(values: dict[str, str]) -> dict:
    """Returns the sources, the scalars, and the interface and private items
    of one target from its raw property values.

    An item in the property and in its INTERFACE_ form is PUBLIC. An item
    only in the INTERFACE_ form is INTERFACE. An item only in the property
    is PRIVATE. A static library lists each private link item as
    $<LINK_ONLY:item> in INTERFACE_LINK_LIBRARIES, so that item is PRIVATE.
    """
    model = {
        "sources": sorted(set(split_list(values.get("SOURCES", "")))),
        "scalars": {k: values[k] for k in SCALARS if k in values},
        "interface": {},
        "private": {},
    }
    for family in FAMILIES:
        own = set(split_list(values.get(family, "")))
        shared = set()
        for item in split_list(values.get(f"INTERFACE_{family}", "")):
            match = LINK_ONLY_RE.match(item)
            if match:
                own.add(match.group(1))
            else:
                shared.add(item)
        interface = sorted(
            [f"PUBLIC {i}" for i in shared & own]
            + [f"INTERFACE {i}" for i in shared - own]
        )
        private = sorted(own - shared)
        if interface:
            model["interface"][family] = interface
        if private:
            model["private"][family] = private
    return model


def read_probe(text: str) -> tuple[dict, dict]:
    variables: dict[str, str] = {}
    raw: dict[str, dict[str, str]] = {}
    for line in text.splitlines():
        parts = line.split("\t", 3)
        if len(parts) != 4:
            continue
        kind, owner, key, value = parts
        if kind == "variable":
            variables[key] = value
        else:
            raw.setdefault(owner, {})[key] = value
    return variables, raw


def test_lines(text: str) -> list[str]:
    """Returns the add_test and set_tests_properties lines of a CTest file,
    without the backtrace, which holds CMakeLists.txt line numbers."""
    found = []
    for line in text.splitlines():
        if line.startswith(("add_test(", "set_tests_properties(")):
            found.append(re.sub(r' _BACKTRACE_TRIPLES "[^"]*"', "", line))
    return sorted(found)


def install_lines(text: str) -> list[str]:
    """Returns the file(INSTALL ...) lines of a cmake_install.cmake file."""
    return sorted(
        " ".join(line.split())
        for line in text.splitlines()
        if line.strip().startswith("file(INSTALL ")
    )


def export_model(build: Path, norm) -> dict:
    """Returns what other packages see: each imported target of the export
    files with its properties, and each list of the ament export files. A
    private link item of a static library is not part of it."""
    imported: dict[str, dict] = {}
    for path in sorted((build / "CMakeFiles" / "Export").rglob("*.cmake")):
        text = path.read_text(errors="replace")
        for name, kind in IMPORTED_RE.findall(text):
            imported.setdefault(name, {})["TYPE"] = kind
        for name, body in SET_PROPERTIES_RE.findall(text):
            for line in body.splitlines():
                match = PROPERTY_LINE_RE.match(line)
                if not match:
                    continue
                items = [
                    norm(i)
                    for i in split_list(match.group(2).replace("\\$", "$"))
                    if not LINK_ONLY_RE.match(i)
                ]
                imported.setdefault(name, {})[match.group(1)] = sorted(items)
    lists: dict[str, list[str]] = {}
    for path in sorted(build.glob("ament_cmake_export_*/*.cmake")):
        for key, value in EXPORTED_RE.findall(path.read_text(errors="replace")):
            lists[f"{path.parent.name} {key}"] = sorted(split_list(norm(value)))
    return {"imported": imported, "ament": lists}


def read_model(source: Path, folder: Path) -> dict:
    """Returns the build model of a configure in folder/b."""
    build = folder / "b"
    norm = normalizer(source, build)
    variables, raw = read_probe((build / "quality-model.txt").read_text())
    targets = {
        name: target_model({k: norm(v) for k, v in values.items()})
        for name, values in sorted(raw.items())
    }
    return {
        "variables": {k: norm(v) for k, v in sorted(variables.items())},
        "targets": targets,
        "tests": [
            norm(line)
            for line in test_lines((build / "CTestTestfile.cmake").read_text())
        ],
        "installs": [
            norm(line)
            for line in install_lines((build / "cmake_install.cmake").read_text())
        ],
        "exports": export_model(build, norm),
    }


# --- Comparison ---------------------------------------------------------------


def compare(before: dict, after: dict) -> tuple[list[str], list[str]]:
    """Returns the problems and the removed private items of after.

    A removed private item passes, except a warning option. Any other
    difference is a problem: a new item, a change of visibility, a target,
    a source, a scalar, a test, an install, or an export.
    """
    problems: list[str] = []
    removed: list[str] = []

    def differ(label: str, old, new) -> None:
        if old != new:
            problems.append(f"{label}: {short(old)} became {short(new)}")

    for key in sorted(set(before["variables"]) | set(after["variables"])):
        differ(
            f"variable {key}", before["variables"].get(key), after["variables"].get(key)
        )
    old_targets, new_targets = before["targets"], after["targets"]
    for name in sorted(set(old_targets) - set(new_targets)):
        problems.append(f"target {name} is gone")
    for name in sorted(set(new_targets) - set(old_targets)):
        problems.append(f"target {name} is new")
    for name in sorted(set(old_targets) & set(new_targets)):
        old, new = old_targets[name], new_targets[name]
        differ(f"{name} sources", old["sources"], new["sources"])
        for key in sorted(set(old["scalars"]) | set(new["scalars"])):
            differ(f"{name} {key}", old["scalars"].get(key), new["scalars"].get(key))
        for family in FAMILIES:
            old_shared = old["interface"].get(family, [])
            new_shared = new["interface"].get(family, [])
            for item in sorted(set(new_shared) - set(old_shared)):
                problems.append(f"{name} {family} adds {item}")
            for item in sorted(set(old_shared) - set(new_shared)):
                problems.append(f"{name} {family} drops {item}")
            old_private = set(old["private"].get(family, []))
            new_private = set(new["private"].get(family, []))
            for item in sorted(new_private - old_private):
                problems.append(f"{name} {family} adds PRIVATE {item}")
            for item in sorted(old_private - new_private):
                if family == "COMPILE_OPTIONS" and WARNING_RE.match(item):
                    problems.append(f"{name} {family} drops the warning option {item}")
                elif not any(item in i.split(" ", 1)[1:] for i in new_shared):
                    removed.append(f"{name} {family} PRIVATE {item}")
    for part in ("tests", "installs"):
        old, new = set(before[part]), set(after[part])
        for line in sorted(old - new):
            problems.append(f"{part} lose {short(line)}")
        for line in sorted(new - old):
            problems.append(f"{part} add {short(line)}")
    differ("exports", before["exports"], after["exports"])
    return problems, removed


def short(value, limit: int = 240) -> str:
    text = value if isinstance(value, str) else json.dumps(value, sort_keys=True)
    return text if len(text) <= limit else text[: limit - 3] + "..."


# --- Command line -------------------------------------------------------------


def snapshot(
    cmake: list[str], source: Path, folder: Path, env, timeout_s: float
) -> tuple[dict | None, str]:
    code, output = configure(cmake, source, folder, env, timeout_s)
    if code != 0:
        return None, output[-1500:]
    return read_model(source, folder), output


def checkout(root: Path, commit: str, package: str, folder: Path) -> Path:
    """Writes the package of a commit to folder and returns its path."""
    archive = subprocess.run(
        ["git", "archive", commit, package], cwd=root, capture_output=True, check=True
    )
    subprocess.run(["tar", "-x", "-C", str(folder)], input=archive.stdout, check=True)
    return folder / package


def main() -> int:
    parser = argparse.ArgumentParser(description="Reads or compares a build model.")
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--package", default="src/venimapping_camera")
    parser.add_argument("--commit", help="read the package of this commit")
    parser.add_argument("--compare", type=Path, help="a model JSON to compare with")
    parser.add_argument("--cmake", default="cmake")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="buildmodel-") as scratch:
        folder = Path(scratch)
        source = (
            checkout(args.root, args.commit, args.package, folder / "src")
            if args.commit
            else args.root / args.package
        )
        model, output = snapshot([args.cmake], source, folder / "configure", None, 600)
    if model is None:
        print(output, file=sys.stderr)
        return 1
    if not args.compare:
        print(json.dumps(model, indent=2))
        return 0
    problems, removed = compare(json.loads(args.compare.read_text()), model)
    for line in problems:
        print(f"PROBLEM {line}")
    for line in removed:
        print(f"REMOVED {line}")
    print(f"{len(problems)} problems, {len(removed)} removed private items")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
