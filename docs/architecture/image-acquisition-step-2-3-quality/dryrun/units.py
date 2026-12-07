# ------------------------------------------------------------------------------
#  Filename: units.py
#
#  Purpose:  Holds the unit checks of the step 2-3 quality dry run: the tool
#            report parsers, the include audit environment, the scope lines,
#            the suppression count, the CMake commands, the agent records,
#            and the interface rules with the real clang on a copy of the
#            real headers.
#
#  Usage:    import units; units.run(root, checks)
#
#  Copyright (C) 2026 Logan Kaising.  All rights reserved.
# ------------------------------------------------------------------------------

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path
from types import SimpleNamespace

from core import statics
from quality import checks, records
from step import CONFIG

PKG = "src/venimapping_camera"
INC = f"{PKG}/include/venimapping_camera"
SOURCE_ROOT = Path(__file__).resolve().parents[4]

INCLUDE_REPORT = """VeniMapping include audit
=========================

  Result        VERIFIED

Summary
-------
  Include directives examined   116
  Verified removable together   3

Removable together (verified)
-----------------------------
Each entry shows the original line number and directive. The note says what the
trace of the file's own check showed with all removals in place.

src/venimapping_camera/include/venimapping_camera/image_frame.hpp  (public header)
  11  #include <memory>
      Supplied by: types/expected.hpp
  12  #include <span>

src/venimapping_camera/src/image_frame.cpp
  11  #include <format>

Kept: removal failed a check
----------------------------
src/venimapping_camera/src/frame_support/frame_fanout.cpp
  9   #include "frame_support/frame_fanout.hpp"
      Failed its standalone check.
"""


def parser_checks(c, root: Path) -> None:
    found = statics.parse_include_report(INCLUDE_REPORT)
    c.check(
        found["result"] == "VERIFIED"
        and found["count"] == 3
        and [
            (f["file"].rsplit("/", 1)[1], f["public"], f["line"])
            for f in found["removable"]
        ]
        == [
            ("image_frame.hpp", True, 11),
            ("image_frame.hpp", True, 12),
            ("image_frame.cpp", False, 11),
        ],
        "units: the include report parser reads a .cpp line and a public header line, "
        "and only the verified section",
        json.dumps(found)[:300],
    )
    real = SOURCE_ROOT / "build/include-audit/report.txt"
    if real.is_file():
        parsed = statics.parse_include_report(real.read_text())
        c.check(
            parsed["result"] in ("VERIFIED", "FAILED", "INCOMPLETE")
            and (
                parsed["result"] != "VERIFIED"
                or parsed["count"] == len(parsed["removable"])
            ),
            "units: the include report parser reads the last real report",
            f"{parsed['result']} {parsed['count']}",
        )
    tidy = "\n".join(
        [
            f"{root}/src/a.cpp:3:5: warning: bad name [readability-identifier-naming]",
            "16111 warnings generated.",
            f"{root}/src/a.cpp:3:5: warning: bad name [readability-identifier-naming]",
            "error: no compile database [clang-diagnostic-error]",
            f"{root}/src/a.cpp:9:1: note: declared here",
        ]
    )
    found = statics.parse_tidy_report(tidy, root)
    c.check(
        [(f["file"], f["line"], f["check"]) for f in found]
        == [
            ("src/a.cpp", 3, "readability-identifier-naming"),
            ("", 0, "clang-diagnostic-error"),
        ],
        "units: the clang-tidy parser reads each diagnostic once and skips the counts "
        "and notes",
        json.dumps(found)[:300],
    )
    c.check(
        statics.tidy_summary("[venimapping] no findings") == 0
        and statics.tidy_summary("[venimapping] total findings: 4") == 4
        and statics.tidy_summary("[venimapping] ERROR: clang-tidy failed") is None,
        "units: the clang-tidy summary tells no findings, findings, and an error apart",
    )


def environment_checks(c, root: Path) -> None:
    work = root / "work"
    work.mkdir(parents=True)
    link = root / "link"
    link.symlink_to(work)
    env = {
        "PATH": f"/usr/bin:{work}/install/bin:{link}/.venv/bin:/bin",
        "AMENT_PREFIX_PATH": f"{work}/install/venimapping_camera:/opt/ros/jazzy",
        "COLCON_DEFAULTS_FILE": f"{work}/.devcontainer/colcon-defaults.yaml",
        "PWD": str(work),
        "OLDPWD": f"{link}/src",
        "HOME": str(root),
        "GENICAM_GENTL64_PATH": "/opt/vimbax/cti",
        "TMPDIR": f"{work}/tmp",
    }
    clean, dropped = statics.audit_environment(env, work)
    c.check(
        dropped
        == ["AMENT_PREFIX_PATH", "COLCON_DEFAULTS_FILE", "OLDPWD", "PWD", "TMPDIR"]
        and clean["PATH"] == "/usr/bin:/bin"
        and clean["HOME"] == str(root)
        and clean["GENICAM_GENTL64_PATH"] == "/opt/vimbax/cti",
        "units: the include audit environment leaves out each variable that points "
        "into the worktree, also through a link",
        f"{dropped} {clean['PATH']}",
    )


def scope_checks(c) -> None:
    opened = "@@ -19,0 +20 @@\n+x\n@@ -35,0 +37,6 @@\n+y\n"
    lines = checks.added_lines(opened)
    c.check(
        lines == {20, 37, 38, 39, 40, 41, 42},
        "units: the open lines are the lines that the step 2-3 diff added",
        str(lines),
    )
    inside = "@@ -38,2 +38,3 @@\n"
    insert_next = "@@ -42,0 +43 @@\n"
    frozen = "@@ -4 +4 @@\n"
    insert_far = "@@ -10,0 +11 @@\n"
    c.check(
        checks.frozen_touches(inside, lines) == []
        and checks.frozen_touches(insert_next, lines) == []
        and checks.frozen_touches(frozen, lines) == [4]
        and checks.frozen_touches(insert_far, lines) == [10],
        "units: a change inside or next to the open lines passes, and a change of a "
        "frozen line fails",
    )
    before = checks.suppressions("int a;  // NOLINT(x): why\nTEST(S, A) {}\n")
    after = checks.suppressions(
        "int a;  // NOLINT(x): a better why\n"
        '#pragma GCC diagnostic ignored "-Wshadow"\n'
        "TEST(S, DISABLED_A) { GTEST_SKIP(); }\n"
    )
    added = sorted(name for name, _ in after - before)
    c.check(
        added == ["DISABLED_", "GTEST_SKIP", "pragma"],
        "units: a kept NOLINT with a new reason is not new, and a pragma, a disabled "
        "test, and a skip are",
        str(added),
    )
    commands = checks.cmake_commands(
        "add_library(a  src/b.cpp # a comment\n  src/a.cpp)\n"
        "target_link_libraries(a PRIVATE c PUBLIC b)\n"
        "target_include_directories(a PRIVATE src PUBLIC inc)\n"
        "target_include_directories(test_a PRIVATE test)\n# install(TARGETS old)\n"
        "install(TARGETS a\n  EXPORT export_${PROJECT_NAME})\n"
    )
    c.check(
        commands
        == [
            "add_library(a src/a.cpp src/b.cpp)",
            "install(TARGETS a EXPORT export_${PROJECT_NAME})",
            "target_include_directories(a PUBLIC: inc)",
            "target_link_libraries(a PRIVATE: c; PUBLIC: b)",
        ],
        "units: the frozen CMake commands keep what a consumer sees and leave out "
        "comments, layout, source order, PRIVATE properties, and test wiring",
        str(commands),
    )


def interface_context(tree: Path, log: Path) -> checks.Context:
    return checks.Context(
        worktree=tree,
        base="HEAD",
        shell=None,
        log_dir=log,
        colcon=["colcon"],
        timeout_s=60,
        run_dir=log,
        baseline=[],
        prefix=[],
        step23_base="",
        clang=["clang++-20"],
        cfg=CONFIG,
    )


def edit(tree: Path, rel: str, old: str, new: str) -> None:
    path = tree / rel
    text = path.read_text()
    assert old in text, (rel, old)
    path.write_text(text.replace(old, new))


def interface_checks(c, root: Path, commit: str | None = None) -> None:
    """The interface rules with the real clang on a copy of the headers."""
    base = root / "base"
    if commit:
        base.mkdir(parents=True, exist_ok=True)
        archive = subprocess.run(
            ["git", "archive", commit, PKG],
            cwd=SOURCE_ROOT,
            capture_output=True,
            check=True,
        )
        subprocess.run(["tar", "-x", "-C", str(base)], input=archive.stdout, check=True)
    else:
        shutil.copytree(
            SOURCE_ROOT / PKG, base / PKG, ignore=shutil.ignore_patterns("__pycache__")
        )
    before = checks.interface_snapshot(interface_context(base, root / "log-base"))
    c.check(
        not before["errors"] and len(before["to_string"].splitlines()) == 15,
        "units: the interface snapshot of the real headers works",
        "; ".join(before["errors"])[:200],
    )

    def variant(name: str, edits: list[tuple[str, str, str]]) -> tuple[list, list]:
        tree = root / name
        shutil.copytree(base, tree)
        for rel, old, new in edits:
            edit(tree, rel, old, new)
        after = checks.interface_snapshot(interface_context(tree, root / f"log-{name}"))
        return after["errors"], checks.snapshot_differences(before, after)

    fanout_hpp = f"{PKG}/src/frame_support/frame_fanout.hpp"
    # Each change that Logan allowed on 2026-12-01, together.
    errors, same = variant(
        "allowed",
        [
            (
                f"{INC}/image_frame.hpp",
                "// Copies share one block",
                "// Each copy shares one block",
            ),
            (
                f"{INC}/image_frame.hpp",
                "  [[nodiscard]] std::uint32_t width() const noexcept { return block_->fields.width; }",
                (
                    "  [[nodiscard]] std::uint32_t width() const noexcept\n  {\n"
                    "    const auto& fields = block_->fields;\n    return fields.width;\n  }"
                ),
            ),
            # Nonvirtual methods change order.
            (
                f"{INC}/image_frame.hpp",
                "  [[nodiscard]] std::uint32_t height() const noexcept { return block_->fields.height; }\n",
                "",
            ),
            (
                f"{INC}/image_frame.hpp",
                "  [[nodiscard]] std::uint32_t step() const noexcept",
                (
                    "  [[nodiscard]] std::uint32_t height() const noexcept { return block_->fields.height; }\n"
                    "  [[nodiscard]] std::uint32_t step() const noexcept"
                ),
            ),
            (
                f"{INC}/image_frame.hpp",
                "std::shared_ptr<const void> owner,\n",
                "std::shared_ptr<const void> payload_owner,\n",
            ),
            # A private alias, a private rename, and a private constructor change.
            (
                f"{INC}/image_frame.hpp",
                "  // Validates and allocates before",
                "  using BlockPtr = std::shared_ptr<const Block>;\n\n  // Validates and allocates before",
            ),
            (
                f"{INC}/image_frame.hpp",
                "explicit ImageFrame(std::shared_ptr<const Block> block) noexcept : block_{std::move(block)} {}",
                "explicit ImageFrame(BlockPtr block) : frame_block_{std::move(block)} {}",
            ),
            (
                f"{INC}/image_frame.hpp",
                "std::shared_ptr<const Block> block_;",
                "BlockPtr frame_block_;",
            ),
            (f"{INC}/image_frame.hpp", "block_->", "frame_block_->"),
            # A private alias as a public return type, for the same type.
            (
                f"{INC}/frame_source.hpp",
                "class FrameSubscription {\n public:",
                "class FrameSubscription {\n  using FrameResult = Expected<std::optional<ImageFrame>>;\n\n public:",
            ),
            (
                f"{INC}/frame_source.hpp",
                "virtual Expected<std::optional<ImageFrame>> take(",
                "virtual FrameResult take(",
            ),
            (
                f"{INC}/frame_source.hpp",
                "virtual Expected<std::optional<ImageFrame>> try_take()",
                "virtual FrameResult try_take()",
            ),
            # A new [[nodiscard]].
            (
                f"{INC}/frame_source.hpp",
                "struct EpochStart {",
                "struct [[nodiscard]] EpochStart {",
            ),
            (
                f"{INC}/frame_source.hpp",
                "struct SubscribeOptions {",
                "// Options of one subscription.\nstruct SubscribeOptions {",
            ),
            # FrameFanout internals, waiting_pulls(), and the capacity constants.
            (
                fanout_hpp,
                "  std::size_t waiting_pulls = 0;",
                "  std::size_t waiting_pull_count = 0;",
            ),
            (
                fanout_hpp,
                "[[nodiscard]] std::size_t waiting_pulls() const;",
                "[[nodiscard]] std::size_t pending_pulls() const;",
            ),
            (fanout_hpp, "kMaxQueueCapacity", "kQueueCapacityMax"),
            (
                f"{PKG}/test/fakes/test_clock.hpp",
                "  [[nodiscard]] bool hold_expired() const;",
                "  [[nodiscard]] bool hold_ran_out() const;",
            ),
            # PRIVATE and test wiring in CMake, and the order of the sources.
            (
                f"{PKG}/CMakeLists.txt",
                "  src/image_frame.cpp\n  src/frame_support/frame_fanout.cpp)",
                "  src/frame_support/frame_fanout.cpp\n  src/image_frame.cpp)",
            ),
            (
                f"{PKG}/CMakeLists.txt",
                (
                    "target_include_directories(venimapping_camera_frame_api PRIVATE\n"
                    '  "${CMAKE_CURRENT_SOURCE_DIR}/src")'
                ),
                "target_include_directories(venimapping_camera_frame_api PRIVATE src)",
            ),
            (
                f"{PKG}/CMakeLists.txt",
                '    "${CMAKE_CURRENT_SOURCE_DIR}/src"\n    "${CMAKE_CURRENT_SOURCE_DIR}/test")',
                '    "${CMAKE_CURRENT_SOURCE_DIR}/test"\n    "${CMAKE_CURRENT_SOURCE_DIR}/src")',
            ),
        ],
    )
    c.check(
        not errors and same == [],
        "units: comments, bodies, parameter names, the order of nonvirtual methods, private "
        "renames and aliases, an alias of the same return type, a new [[nodiscard]], the "
        "FrameFanout internals, and PRIVATE CMake wiring keep the interface",
        "; ".join(errors + same)[:400],
    )
    cases = {
        "noexcept": (
            f"{INC}/frame_source.hpp",
            "virtual void close() noexcept = 0;",
            "virtual void close() = 0;",
        ),
        "field": (
            f"{INC}/frame_source.hpp",
            "  std::uint64_t queue_evictions = 0;\n",
            "",
        ),
        "order": (
            f"{INC}/frame_source.hpp",
            "  std::uint64_t frames_delivered = 0;\n  std::uint64_t queue_evictions = 0;",
            "  std::uint64_t queue_evictions = 0;\n  std::uint64_t frames_delivered = 0;",
        ),
        "default": (
            f"{INC}/frame_source.hpp",
            "std::size_t capacity = 1;",
            "std::size_t capacity = 2;",
        ),
        "public alias": (
            f"{INC}/image_frame.hpp",
            "struct ImageFrameFields {",
            (
                "using FrameBytes = std::span<const std::byte>;\n\n"
                "struct ImageFrameFields {"
            ),
        ),
        "nodiscard": (
            f"{INC}/frame_source.hpp",
            "[[nodiscard]] virtual std::size_t matched_publishers",
            "virtual std::size_t matched_publishers",
        ),
        "virtual order": (
            f"{INC}/frame_source.hpp",
            (
                "  virtual void close_admission() noexcept = 0;\n"
                "  [[nodiscard]] virtual FrameSourceStats stats() const = 0;"
            ),
            (
                "  [[nodiscard]] virtual FrameSourceStats stats() const = 0;\n"
                "  virtual void close_admission() noexcept = 0;"
            ),
        ),
        "alias type": [
            (
                f"{INC}/frame_source.hpp",
                "class FrameSource {\n public:",
                "class FrameSource {\n  using Count = std::uint32_t;\n\n public:",
            ),
            (
                f"{INC}/frame_source.hpp",
                "[[nodiscard]] virtual std::size_t matched_publishers() const = 0;",
                "[[nodiscard]] virtual Count matched_publishers() const = 0;",
            ),
        ],
        "private layout": (
            f"{INC}/image_frame.hpp",
            (
                "    std::shared_ptr<const void> owner;\n"
                "    std::span<const std::byte> pixels;"
            ),
            (
                "    std::span<const std::byte> pixels;\n"
                "    std::shared_ptr<const void> owner;"
            ),
        ),
        "stage": (
            f"{INC}/image_frame.hpp",
            "stage(ImageFrameFields fields,",
            "stage(const ImageFrameFields& fields,",
        ),
        "friend": (
            f"{INC}/image_frame.hpp",
            "  friend class frame_support::FrameFanout;\n",
            "",
        ),
        "enum": (
            f"{INC}/types/acquisition_error.hpp",
            "kRequestBusy = 9,",
            "kRequestBusy = 12,",
        ),
        "to_string": (
            f"{INC}/types/acquisition_error.hpp",
            'return "kWrongThread";',
            'return "wrong thread";',
        ),
        "fanout": (
            fanout_hpp,
            "void set_transport_lost(std::optional<std::uint64_t> total);",
            "void set_transport_lost(std::uint64_t total);",
        ),
        "clock": (
            f"{PKG}/test/fakes/test_clock.hpp",
            "void advance(std::chrono::nanoseconds step);",
            "void advance(std::chrono::microseconds step);",
        ),
        "test target": (
            f"{PKG}/CMakeLists.txt",
            "ament_add_gtest(test_image_frame",
            "ament_add_gtest(test_image_frames",
        ),
        "public link": (
            f"{PKG}/CMakeLists.txt",
            "target_link_libraries(venimapping_camera_frame_api PUBLIC",
            "target_link_libraries(venimapping_camera_frame_api PRIVATE",
        ),
        "public feature": (
            f"{PKG}/CMakeLists.txt",
            "target_compile_features(venimapping_camera_frame_api PUBLIC cxx_std_23)",
            "target_compile_features(venimapping_camera_frame_api PUBLIC cxx_std_20)",
        ),
    }
    results = {
        name: variant(
            name.replace(" ", "-"), change if isinstance(change, list) else [change]
        )
        for name, change in cases.items()
    }
    missed = [name for name, (errs, diffs) in results.items() if errs or not diffs]
    c.check(
        not missed,
        "units: noexcept, a field, the field order, a default, a public alias, a removed "
        "[[nodiscard]], the virtual order, an alias of another type, the private layout, "
        "stage, the friend, an enum value, a to_string text, the FrameFanout and TestClock "
        "members, a test target, and the PUBLIC CMake wiring each change the interface",
        f"missed: {[(n, results[n][0][:1]) for n in missed]}",
    )


def records_checks(c, root: Path) -> None:
    good = {
        "id": "r1-1",
        "file": f"{PKG}/src/image_frame.cpp",
        "line": 3,
        "function": "ImageFrame::stage",
        "category": "comments",
        "problem": "The comment restates the check below it.",
        "change": "Delete the comment on line 3 and keep the check.",
        "why_safe": "A comment has no effect, so behavior and endpoints stay the same.",
    }
    shallow = dict(good, id="r1-2", change="Improve it.", category="style")
    out = root / "records"
    folder = out / "r1"
    folder.mkdir(parents=True)
    run = SimpleNamespace(
        state={"stages": {}},
        outputs=lambda stage: ["r1/findings.md", "r1/findings.json"],
    )
    (folder / "findings.md").write_text("".join(f"## {rel}\n" for rel in CONFIG.files))
    (folder / "findings.json").write_text(
        json.dumps({"round": 1, "findings": [good, shallow], "earlier_fixes": []})
    )
    attempt: dict = {}
    problems = records.check_findings(CONFIG, run, {"kind": "r1-audit"}, attempt, out)
    c.check(
        problems
        == [
            "r1-2: category 'style' is not one of " + ", ".join(records.CATEGORIES),
            "r1-2: change is missing or shorter than 30 characters",
        ],
        "units: the findings check rejects a vague change and an unknown category",
        str(problems),
    )
    (folder / "findings.md").write_text(f"## {PKG}/src/image_frame.cpp only\n")
    (folder / "findings.json").write_text(
        json.dumps({"round": 1, "findings": [good], "earlier_fixes": []})
    )
    problems = records.check_findings(CONFIG, run, {"kind": "r1-audit"}, attempt, out)
    c.check(
        len(problems) == len(CONFIG.files) - 1,
        "units: the findings check rejects findings.md without a section for each file",
        str(problems[:2]),
    )
    run.state = {"stages": {"r1-audit": {"result": {"findings": [good]}}}}
    run.outputs = lambda stage: ["r1/fixes.md", "r1/fixes.json"]
    (folder / "fixes.json").write_text(
        json.dumps(
            {
                "round": 1,
                "fixes": [
                    {
                        "id": "r1-1",
                        "status": "applied",
                        "reason": "Deleted the comment.",
                    }
                ],
            }
        )
    )
    problems = records.check_fixes(
        CONFIG, run, {"kind": "r1-fix"}, {"changed": []}, out
    )
    c.check(
        problems == ["fixes.json marks 1 findings applied, but no file changed"],
        "units: the fix check rejects an applied finding with no changed file",
        str(problems),
    )


def run(root: Path, c, commit: str | None = None) -> None:
    root.mkdir(parents=True)
    os.environ.setdefault("PYTHONDONTWRITEBYTECODE", "1")
    parser_checks(c, root)
    environment_checks(c, root / "env")
    scope_checks(c)
    records_checks(c, root)
    interface_checks(c, root / "interface", commit)
