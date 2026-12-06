# ------------------------------------------------------------------------------
#  Filename: units.py
#
#  Purpose:  Holds the unit checks of the step 4 quality dry run: the scope
#            check on a git repository, the merge of two checks with one
#            id, the record rules, the CMake layout rules, the assertion
#            counts, and the comment measure. Then the interface, test
#            strength, and build model checks with the real clang and cmake
#            on copies of the real files: each change that the rules allow
#            keeps the snapshot, and each change that they forbid fails.
#
#  Usage:    import units; units.run(root, checks, commit)
#
#  Copyright (C) 2026 Logan Kaising.  All rights reserved.
# ------------------------------------------------------------------------------

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path
from types import SimpleNamespace

import step
from core.build import Shell
from core.common import ros_env
from quality import checks, metrics, records

SOURCE_ROOT = Path(__file__).resolve().parents[4]
PKG = step.PKG
ENV_SCRIPT = """source "$HOME/workspace/upstream/ros2-jazzy/install/setup.bash" >/dev/null 2>&1
source "$HOME/workspace/upstream/vimbax-ros2-driver/install/setup.bash" >/dev/null 2>&1
true
"""


def git(cwd: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=cwd, capture_output=True, text=True, check=True
    ).stdout


def tree_of(root: Path, commit: str, name: str) -> Path:
    """Writes the package of the commit into a new git repository."""
    tree = root / name
    tree.mkdir(parents=True)
    archive = subprocess.run(
        ["git", "archive", commit, PKG],
        cwd=SOURCE_ROOT,
        capture_output=True,
        check=True,
    )
    subprocess.run(["tar", "-x", "-C", str(tree)], input=archive.stdout, check=True)
    git(tree, "init", "-q")
    git(tree, "add", ".")
    git(tree, "-c", "user.name=d", "-c", "user.email=d@d", "commit", "-q", "-m", "base")
    return tree


def context(
    tree: Path, log: Path, env: dict[str, str], base: str = "HEAD"
) -> checks.Context:
    log.mkdir(parents=True, exist_ok=True)
    return checks.Context(
        worktree=tree,
        base=base,
        shell=Shell(env, log, log / "commands.log"),
        log_dir=log,
        colcon=["colcon"],
        timeout_s=600,
        run_dir=log,
        baseline=[],
        prefix=[],
        clang=["clang++-20"],
        cfg=step.CONFIG,
        settings={"build_model": {"cmake": ["cmake"]}},
    )


def edit(tree: Path, rel: str, old: str, new: str) -> None:
    path = tree / rel
    text = path.read_text()
    assert old in text, (rel, old)
    path.write_text(text.replace(old, new, 1))


def commit_all(tree: Path, message: str) -> None:
    git(tree, "add", ".")
    git(
        tree, "-c", "user.name=d", "-c", "user.email=d@d", "commit", "-q", "-m", message
    )


# --- Checks without tools -----------------------------------------------------


def scope_checks(c, root: Path, commit: str) -> None:
    tree = tree_of(root, commit, "scope")
    base = git(tree, "rev-parse", "HEAD").strip()
    ctx = context(tree, root / "scope-log", dict(os.environ), base)
    edit(tree, step.TEST, "// Admission needs", "// Admission needs only")
    commit_all(tree, "in scope")
    inside = checks.check_scope(ctx)
    edit(tree, f"{PKG}/package.xml", "<depend>", "<depend>\n  ")
    commit_all(tree, "out of scope")
    outside = checks.check_scope(ctx)
    c.check(
        inside[0]
        and not outside[0]
        and f"{PKG}/package.xml is out of scope" in outside[1],
        "units: Q1 passes a change to a file in scope and fails a change to package.xml",
        f"{inside[1]} | {outside[1]}",
    )


def merge_checks(c, root: Path) -> None:
    ctx = context(root, root / "merge-log", dict(os.environ))
    found: list[dict] = []
    checks.run_checks(
        ctx,
        [
            ("Q14", lambda _: (True, "manifest ok"), True),
            ("Q14", lambda _: (False, "export missing"), True),
            ("Q14", lambda _: (False, "git failed", False), True),
            ("Q15", lambda _: (True, "env ok"), False),
            ("Q15", lambda _: (True, "no driver"), False),
        ],
        found,
    )
    c.check(
        [(x["id"], x["passed"], x["repairable"], x["detail"]) for x in found]
        == [
            ("Q14", False, False, "export missing; git failed"),
            ("Q15", True, False, "env ok; no driver"),
        ],
        "units: two checks with one id give one entry, with only the failed details",
        str(found),
    )


def finding(**changes) -> dict:
    entry = {
        "id": "r1-1",
        "file": step.TEST,
        "line": 23,
        "function": "(namespace scope)",
        "category": "comments",
        "problem": "The comment restates the constant below it.",
        "change": "Delete the comment on line 23 and keep the constant.",
        "why_safe": "A comment has no effect, so behavior and the interface stay.",
        "code_delta": 0,
        "comment_delta": -1,
    }
    entry.update(changes)
    return entry


def record_checks(c, root: Path) -> None:
    cfg = step.CONFIG
    out = root / "records"
    folder = out / "r1"
    folder.mkdir(parents=True)
    (folder / "findings.md").write_text("".join(f"## {rel}\n" for rel in cfg.files))

    def audit(
        number: int, findings: list[dict], deferred: list | None = None
    ) -> list[str]:
        (folder / "findings.json").write_text(
            json.dumps(
                {
                    "round": number,
                    "findings": findings,
                    "earlier_fixes": [],
                    "deferred": deferred or [],
                }
            )
        )
        run = SimpleNamespace(
            state={"stages": {}},
            outputs=lambda stage: ["r1/findings.md", "r1/findings.json"],
        )
        return records.check_findings(cfg, run, {"kind": f"r{number}-audit"}, {}, out)

    good = audit(1, [finding()])
    growth = audit(1, [finding(code_delta=2, comment_delta=1)])
    defect = audit(1, [finding(category="defect")])
    reduction = audit(
        2,
        [
            finding(id="r2-1", code_delta=2, buys="A named constant for the limit."),
            finding(id="r2-2", category="structure"),
        ],
    )
    deferred = audit(
        1, [finding()], [{"id": "r1-d1", "kind": "wish", "file": step.TEST}]
    )
    c.check(
        good == []
        and growth
        == [
            "r1-1: buys is missing or shorter than 15 characters",
            "r1-1: constraint is missing or shorter than 15 characters",
        ]
        and defect == ["r1-1: scenario is missing or shorter than 30 characters"]
        and reduction
        == [
            (
                "r2-1: a reduction round finding that adds 1 lines needs a strong "
                "reason in buys, at least 40 characters"
            ),
            "r2-2: category 'structure' is not a reduction category: "
            + ", ".join(cfg.reduction_categories),
        ]
        and "r1-d1: kind must be one of defect, design, split" in deferred,
        "units: the record rules need a reason for growth, a constraint for a new "
        "comment, a scenario for a defect, a strong reason for growth in a reduction "
        "round, and a "
        "deferred kind from the list",
        f"{growth} {defect} {reduction} {deferred}",
    )
    findings = [finding(), finding(id="r1-2", category="defect", scenario="x" * 30)]
    run = SimpleNamespace(
        state={"stages": {"r1-audit": {"result": {"findings": findings}}}},
        outputs=lambda stage: ["r1/fixes.md", "r1/fixes.json"],
    )
    (folder / "fixes.json").write_text(
        json.dumps(
            {
                "round": 1,
                "fixes": [
                    {
                        "id": "r1-1",
                        "status": "applied",
                        "reason": "Deleted the comment line.",
                    },
                    {
                        "id": "r1-2",
                        "status": "rejected",
                        "reason": "The defect stage owns it.",
                    },
                ],
            }
        )
    )
    problems = records.check_fixes(
        cfg, run, {"kind": "r1-fix"}, {"changed": ["x"]}, out
    )
    c.check(
        problems
        == [
            "fixes.json answers r1-2, which this stage does not answer",
            "r1-1: check is missing or too short",
            "r1-1: code_delta and comment_delta must be whole numbers",
        ],
        "units: the fix stage answers only the findings that are not defects, and an "
        "applied fix names its check and its deltas",
        str(problems),
    )


def layout_checks(c, commit: str) -> None:
    cfg = step.CONFIG
    base = subprocess.run(
        ["git", "show", f"{commit}:{step.CMAKE}"],
        cwd=SOURCE_ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    library = "# --- venimapping_camera_vimbax_frame_source ---"
    cases = {
        "label": base.replace(library, "# --- vimbax_frame_source ---"),
        "install": base.replace(
            "install(TARGETS venimapping_camera_gateway_api venimapping_camera_vimbax_gateway",
            "install(TARGETS venimapping_camera_vimbax_gateway venimapping_camera_gateway_api",
        ),
        "export": base.replace(
            "ament_export_dependencies(rclcpp vimbax_camera_msgs sensor_msgs)",
            "ament_export_dependencies(rclcpp sensor_msgs vimbax_camera_msgs)",
        ),
        "test block": base.replace(
            "if(BUILD_TESTING)\n  ament_add_gtest(test_vimbax_frame_source",
            "if(TRUE)\n  ament_add_gtest(test_vimbax_frame_source",
        ),
        "link": base.replace(
            "    rclcpp::rclcpp\n  PRIVATE",
            "    rclcpp::rclcpp\n    rcutils\n  PRIVATE",
        ),
    }
    missed = [
        n for n, text in cases.items() if not checks.layout_problems(cfg, base, text)
    ]
    allowed = base.replace(
        "# Temporary integration probe; nothing depends on it.\n", ""
    )
    c.check(
        checks.layout_problems(cfg, base, base) == []
        and checks.layout_problems(cfg, base, allowed) == []
        and not missed,
        "units: Q10 passes the run base and a removed comment, and fails a renamed "
        "label, a changed shared install, a changed ament export line, a test outside "
        "if(BUILD_TESTING), and a new link item",
        f"missed {missed}",
    )


def count_checks(c, commit: str) -> None:
    text = subprocess.run(
        ["git", "show", f"{commit}:{step.TEST}"],
        cwd=SOURCE_ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    counts = checks.assertion_counts(text)
    sample = checks.assertion_counts(
        'TEST(S, A)\n{\n  // EXPECT_TRUE(x);\n  helper("{");\n  ASSERT_EQ(a, b);\n}\n'
        "TEST_F(S, B) { EXPECT_TRUE(c); EXPECT_FALSE(d); }\n"
    )
    c.check(
        list(counts.values()) == [2, 2, 3, 6, 12, 11, 6, 8, 5]
        and sample == {"S.A": 1, "S.B": 2},
        "units: the assertion count of each case of the run base, without a comment "
        "and with a brace inside a string",
        f"{counts} {sample}",
    )


def metric_checks(c) -> None:
    cpp = (
        "// Banner\n// Banner\n\n#include <x>\n\n"
        "// A comment.\nint a = 1;  // A trailing comment.\n"
        'const char* s = "// not a comment";\n/* two\n lines */\n'
        "}  // namespace venimapping\n"
    )
    cmake = (
        "# Banner\n\ncmake_minimum_required(VERSION 3.20)\n"
        '# --- my_library ---\n# A comment.\nadd_library(a "x#y")\n'
    )
    found_cpp = metrics.measure("a.cpp", cpp)
    found_cmake = metrics.measure("CMakeLists.txt", cmake)
    c.check(
        found_cpp["comment_lines"] == 4
        and found_cpp["code_lines"] == 4
        and found_cpp["comment_words"] == 7
        and found_cmake["comment_lines"] == 1
        and found_cmake["code_lines"] == 2,
        "units: the comment measure skips the banner, a namespace closer, a block "
        "label, and a # or // inside a string",
        f"{found_cpp} {found_cmake}",
    )
    c.check(
        checks.locate(["b", "c"], "a\nb\nc\n") == "2-3"
        and checks.locate(["b", "x"], "a\nb\nc\n").startswith(
            "the text changed; its first line is at 2"
        )
        and checks.locate(["z"], "a\n") == "the text changed; its first line is gone",
        "units: a design citation finds its text at the end, or says how it changed",
    )


# --- Checks with clang and cmake ----------------------------------------------


def tool_checks(c, root: Path, commit: str) -> None:
    script = root / "ros-env.sh"
    script.write_text(ENV_SCRIPT)
    env = ros_env(script)
    base = tree_of(root, commit, "base")
    before = context(base, root / "log-base", env)
    interface = checks.interface_snapshot(before)
    strength = checks.strength_snapshot(before)
    model = checks.configured(before)
    c.check(
        not interface["errors"]
        and len(interface["declarations"][step.HEADER]) == 16
        and not strength["errors"]
        and strength["constants"]["kMatchLimit"].endswith("Int 2000")
        and not model["error"],
        "units: the interface, the test strength, and the build model work on the real "
        "files",
        f"{interface['errors']} {strength['errors']} {model['error'][:200]}",
    )
    frozen = {"interface": interface, "strength": strength, "model": model["model"]}

    def variant(name: str, edits: list[tuple[str, str, str]]) -> checks.Context:
        tree = tree_of(root, commit, name)
        for rel, old, new in edits:
            edit(tree, rel, old, new)
        ctx = context(tree, root / f"log-{name}", env)
        ctx.frozen = frozen
        return ctx

    allowed = variant(
        "allowed",
        [
            (
                step.HEADER,
                "const std::string& camera_namespace);",
                "const std::string& name);",
            ),
            (
                step.HEADER,
                "  // Zero also when the middleware cannot give the count.\n",
                "",
            ),
            (
                step.TEST,
                "constexpr std::chrono::milliseconds kMatchLimit{2000};",
                "constexpr std::chrono::milliseconds kMatchLimit{std::chrono::seconds{2}};",
            ),
            (
                step.TEST,
                "  EXPECT_TRUE(frame->is_bigendian());",
                "  EXPECT_TRUE(frame->is_bigendian());\n  EXPECT_TRUE(true);",
            ),
            (step.CMAKE, "# Temporary integration probe; nothing depends on it.\n", ""),
        ],
    )
    results = {
        "interface": checks.check_interface(allowed),
        "strength": checks.check_strength(allowed),
        "model": checks.check_model(allowed),
    }
    c.check(
        all(r[0] for r in results.values()),
        "units: a parameter name, a removed comment, a rewritten constant with the same "
        "value, one more assertion, and a removed CMake comment keep Q7, Q8, and Q9",
        str({k: v[1][:120] for k, v in results.items() if not v[0]}),
    )
    forbidden = {
        "create": (
            checks.check_interface,
            [
                (
                    step.HEADER,
                    "const std::string& camera_namespace);",
                    "std::string camera_namespace);",
                )
            ],
            "VimbaXFrameSource::create",
        ),
        "final": (
            checks.check_interface,
            [(step.HEADER, "class VimbaXFrameSource final", "class VimbaXFrameSource")],
            "VimbaXFrameSource",
        ),
        "constructor": (
            checks.check_interface,
            [
                (
                    step.HEADER,
                    "std::unique_ptr<Impl> impl) noexcept;",
                    "std::unique_ptr<Impl> impl);",
                )
            ],
            "VimbaXFrameSource::VimbaXFrameSource",
        ),
        "step": (
            checks.check_strength,
            [(step.TEST, "kStep = 6;", "kStep = 8;")],
            "kStep",
        ),
        "stamp": (
            checks.check_strength,
            [
                (
                    step.TEST,
                    "12'673 * kNanosecondsPerSecond",
                    "12'674 * kNanosecondsPerSecond",
                )
            ],
            "kCameraClockStampNs",
        ),
        "public": (
            checks.check_model,
            [
                (
                    step.CMAKE,
                    "  PRIVATE\n    ${sensor_msgs_TARGETS})",
                    "  PUBLIC\n    ${sensor_msgs_TARGETS})",
                )
            ],
            "adds PUBLIC sensor_msgs::",
        ),
        "warning": (
            checks.check_model,
            [(step.CMAKE, "-Wall -Wextra -Wpedantic", "-Wall -Wextra")],
            "drops the warning option -Wpedantic",
        ),
    }
    missed = []
    for name, (check, edits, word) in forbidden.items():
        passed, detail = check(variant(name, edits))[:2]
        if passed or word not in detail:
            missed.append(f"{name}: {detail[:160]}")
    c.check(
        not missed,
        "units: a changed create signature, a removed final, a changed private "
        "constructor, a changed kStep, a changed stamp, a PUBLIC link, and a removed "
        "warning option each fail and name the change",
        "; ".join(missed),
    )


def run(root: Path, c, commit: str) -> None:
    root.mkdir(parents=True)
    os.environ.setdefault("PYTHONDONTWRITEBYTECODE", "1")
    scope_checks(c, root, commit)
    merge_checks(c, root)
    record_checks(c, root)
    layout_checks(c, commit)
    count_checks(c, commit)
    metric_checks(c)
    tool_checks(c, root, commit)
