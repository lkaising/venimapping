# ------------------------------------------------------------------------------
#  Filename: test_quality.py
#
#  Purpose:  Unit tests of the shared quality module: the size and comment
#            measure, the complexity report parser, the build model and its
#            comparison, the assertion count, the constant value parser, the
#            merge of two checks with one id, the CMake layout rules, the
#            comment and complexity gates, the record rules, the defect stage
#            and its skip rule, the round base, the report, and the step
#            configs of both quality steps. No test runs clang, cmake, or
#            colcon.
#
#  Usage:    PYTHONDONTWRITEBYTECODE=1 python3 -m pytest -p no:cacheprovider
#            docs/architecture/image-acquisition-harness/tests
#
#  Copyright (C) 2026 Logan Kaising.  All rights reserved.
# ------------------------------------------------------------------------------

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.dont_write_bytecode = True
HARNESS = Path(__file__).resolve().parents[1]
ARCHITECTURE = HARNESS.parent
ROOT = ARCHITECTURE.parents[1]
sys.path.insert(0, str(HARNESS))

from core.build import Shell
from quality import buildmodel, checks, complexity, metrics, records, report, stages


def load_step(folder: str, name: str):
    """Imports the step.py of a quality step folder under its own name."""
    path = ARCHITECTURE / folder / "step.py"
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


STEP4 = load_step("image-acquisition-step-4-quality", "step4_quality_step")
STEP23 = load_step("image-acquisition-step-2-3-quality", "step23_quality_step")
CFG = STEP4.CONFIG


def context(tmp_path: Path, **values) -> checks.Context:
    ctx = checks.Context(
        worktree=tmp_path,
        base="HEAD",
        shell=Shell({}, tmp_path / "logs", tmp_path / "logs" / "commands.log"),
        log_dir=tmp_path / "logs",
        colcon=["colcon"],
        timeout_s=60,
        run_dir=tmp_path,
        baseline=[],
        prefix=[],
        cfg=CFG,
    )
    for key, value in values.items():
        setattr(ctx, key, value)
    return ctx


# --- Metrics ------------------------------------------------------------------


def test_cpp_comments_skip_banner_closer_and_strings() -> None:
    text = (
        "// ---\n//  Filename: a.cpp\n// ---\n\n#include <x>\n\n"
        "// One comment.\nint a = 1;  // A trailing one.\n"
        "const char* s = \"// not a comment\";\nchar c = '/';\n"
        "/* two\n   lines */\nconstexpr int k = 1'000;\n"
        "}  // namespace venimapping::camera\n"
    )
    found = metrics.measure("x.cpp", text)
    assert found["comment_lines"] == 4
    assert found["comment_words"] == 7
    assert found["code_lines"] == 6
    assert found["lines"] == 14


def test_cmake_comments_skip_banner_labels_and_quotes() -> None:
    text = (
        "# ---\n#  Filename: CMakeLists.txt\n# ---\n\nproject(p)\n"
        "# --- my_target -----\n# Why the target exists.\n"
        'add_library(a "x#y")  # trailing\n'
    )
    found = metrics.measure("CMakeLists.txt", text)
    assert found["comment_lines"] == 2
    assert found["code_lines"] == 2
    assert found["code_tokens"] == 5


def test_measure_files_groups_and_density() -> None:
    texts = {"a.cpp": "int a;\n// c\n", "b.cpp": "int b;\nint c;\n"}
    found = metrics.measure_files(
        texts.get, {"one": ["a.cpp"], "both": ["a.cpp", "b.cpp"]}
    )
    assert found["groups"]["both"]["code_lines"] == 3
    assert found["groups"]["one"]["comment_lines"] == 1
    assert metrics.density(found["groups"]["both"]) == pytest.approx(1 / 3)


# --- Complexity ---------------------------------------------------------------


def test_complexity_report_parser(tmp_path: Path) -> None:
    source = tmp_path / "t.cpp"
    source.write_text("int f() { return 1; }\nTEST_F(Adapter, TopicName)\n{\n}\n")
    output = "\n".join(
        [
            (
                f"{source}:1:5: warning: function 'f' has cognitive complexity of 3 "
                "(threshold 0) [readability-function-cognitive-complexity]"
            ),
            (
                f"{source}:1:5: warning: function 'f' exceeds recommended size/complexity "
                "thresholds [readability-function-size]"
            ),
            f"{source}:1:5: note: 7 lines including whitespace and comments (threshold 0)",
            f"{source}:1:5: note: 4 statements (threshold 0)",
            (
                f"{source}:2:1: warning: function 'TestBody' exceeds recommended "
                "size/complexity thresholds [readability-function-size]"
            ),
            f"{source}:2:1: note: 3 lines including whitespace and comments (threshold 0)",
        ]
    )
    found = complexity.parse(output, tmp_path)
    complexity.test_names(found, tmp_path)
    assert [
        (f["name"], f["complexity"], f["lines"], f["statements"]) for f in found
    ] == [
        ("f", 3, 7, 4),
        ("Adapter.TopicName", 0, 3, 0),
    ]
    assert complexity.top(found, 1)[0]["name"] == "f"


def test_complexity_counts_a_lambda_and_plain_gtest(tmp_path: Path) -> None:
    line = (
        f"{tmp_path}/a.cpp:9:3: warning: lambda has cognitive complexity of 2 "
        "(threshold 0) [readability-function-cognitive-complexity]"
    )
    assert [(f["name"], f["complexity"]) for f in complexity.parse(line, tmp_path)] == [
        ("lambda", 2)
    ]
    build = tmp_path / "b"
    build.mkdir()
    entries = [
        {
            "file": "a.cpp",
            "command": "g++ -isystem /x/gtest_vendor/include -isystem /y -c a.cpp",
        },
        {
            "file": "b.cpp",
            "arguments": ["g++", "-isystem", "/x/gmock", "-isystem", "/z"],
        },
    ]
    (build / "compile_commands.json").write_text(json.dumps(entries))
    folder = complexity.plain_gtest(build, tmp_path / "copy")
    copied = json.loads((folder / "compile_commands.json").read_text())
    assert copied[0]["command"] == "g++ -I/x/gtest_vendor/include -isystem /y -c a.cpp"
    assert copied[1]["arguments"] == ["g++", "-I", "/x/gmock", "-isystem", "/z"]


# --- Build model --------------------------------------------------------------


def test_split_list_keeps_generator_expressions() -> None:
    assert buildmodel.split_list("a;$<BUILD_INTERFACE:x;y>;b;;c") == [
        "a",
        "$<BUILD_INTERFACE:x;y>",
        "b",
        "c",
    ]


def test_target_model_visibility() -> None:
    model = buildmodel.target_model(
        {
            "SOURCES": "b.cpp;a.cpp",
            "TYPE": "STATIC_LIBRARY",
            "LINK_LIBRARIES": "pub;priv",
            "INTERFACE_LINK_LIBRARIES": "pub;iface;$<LINK_ONLY:priv>",
            "COMPILE_OPTIONS": "-Wall",
        }
    )
    assert model["sources"] == ["a.cpp", "b.cpp"]
    assert model["interface"]["LINK_LIBRARIES"] == ["INTERFACE iface", "PUBLIC pub"]
    assert model["private"]["LINK_LIBRARIES"] == ["priv"]
    assert model["private"]["COMPILE_OPTIONS"] == ["-Wall"]


def model_of(**targets) -> dict:
    return {
        "variables": {"PROJECT_NAME": "p"},
        "targets": {
            name: buildmodel.target_model(values) for name, values in targets.items()
        },
        "tests": ["add_test(t)"],
        "installs": ["file(INSTALL lib)"],
        "exports": {"imported": {}, "ament": {}},
    }


BASE_TARGET = {
    "SOURCES": "a.cpp",
    "TYPE": "STATIC_LIBRARY",
    "LINK_LIBRARIES": "rclcpp;sensor",
    "INTERFACE_LINK_LIBRARIES": "rclcpp;$<LINK_ONLY:sensor>",
    "INCLUDE_DIRECTORIES": "<source>/src;<source>/unused",
    "COMPILE_OPTIONS": "-Wall;-Wpedantic;-O2",
}


def test_compare_passes_a_private_removal_and_lists_it() -> None:
    before = model_of(lib=BASE_TARGET)
    after = model_of(
        lib={
            **BASE_TARGET,
            "INCLUDE_DIRECTORIES": "<source>/src",
            "COMPILE_OPTIONS": "-Wall;-Wpedantic",
        }
    )
    problems, removed = buildmodel.compare(before, after)
    assert problems == []
    assert removed == [
        "lib INCLUDE_DIRECTORIES PRIVATE <source>/unused",
        "lib COMPILE_OPTIONS PRIVATE -O2",
    ]


@pytest.mark.parametrize(
    ("change", "word"),
    [
        ({"INTERFACE_LINK_LIBRARIES": "rclcpp;sensor"}, "adds PUBLIC sensor"),
        ({"COMPILE_OPTIONS": "-Wall;-O2"}, "drops the warning option -Wpedantic"),
        ({"COMPILE_OPTIONS": "-Wall;-Wpedantic;-O2;-O3"}, "adds PRIVATE -O3"),
        ({"SOURCES": "a.cpp;b.cpp"}, "lib sources"),
        ({"TYPE": "SHARED_LIBRARY"}, "lib TYPE"),
    ],
)
def test_compare_fails_each_forbidden_change(change: dict, word: str) -> None:
    problems, removed = buildmodel.compare(
        model_of(lib=BASE_TARGET), model_of(lib={**BASE_TARGET, **change})
    )
    assert any(word in p for p in problems), problems
    assert all("sensor" not in r for r in removed)


def test_compare_fails_a_changed_test_or_export() -> None:
    before = model_of(lib=BASE_TARGET)
    after = json.loads(json.dumps(before))
    after["tests"] = ["add_test(u)"]
    after["exports"]["ament"] = {"deps": ["sensor_msgs"]}
    problems, _ = buildmodel.compare(before, after)
    assert any(p.startswith("tests lose") for p in problems)
    assert any(p.startswith("exports") for p in problems)


def test_generated_file_readers() -> None:
    tests = buildmodel.test_lines(
        'add_test([=[t]=] "x")\nset_tests_properties([=[t]=] PROPERTIES  TIMEOUT "60" '
        '_BACKTRACE_TRIPLES "/a/CMakeLists.txt;67;x")\n# other\n'
    )
    assert tests == [
        'add_test([=[t]=] "x")',
        'set_tests_properties([=[t]=] PROPERTIES  TIMEOUT "60")',
    ]
    installs = buildmodel.install_lines(
        'if(x)\n  file(INSTALL DESTINATION "lib"   TYPE FILE FILES "a")\n'
        '  file(RPATH_CHANGE FILE "b")\nendif()\n'
    )
    assert installs == ['file(INSTALL DESTINATION "lib" TYPE FILE FILES "a")']
    variables, raw = buildmodel.read_probe(
        "variable\t-\tPROJECT_NAME\tp\ntarget\tlib\tTYPE\tX\n"
    )
    assert variables == {"PROJECT_NAME": "p"} and raw == {"lib": {"TYPE": "X"}}


# --- Test strength ------------------------------------------------------------


def test_assertion_counts_read_only_the_case_bodies() -> None:
    text = (
        "void helper() { EXPECT_TRUE(a); EXPECT_TRUE(b); }\n"
        "TEST_F(Adapter, One)\n{\n  // ASSERT_TRUE(no);\n  helper();\n"
        '  log("{ EXPECT_EQ(");\n  ASSERT_NE(x, nullptr);\n  EXPECT_EQ(a, b);\n}\n'
        "TEST(Plain, Two) { EXPECT_FALSE(c); }\n"
    )
    assert checks.assertion_counts(text) == {"Adapter.One": 2, "Plain.Two": 1}


def test_parse_values_reads_type_and_value() -> None:
    dump = (
        "Dumping quality_value_kMatchLimit:\n"
        "VarDecl 0x1 <probe.cpp:3:1, col:9> col:16 quality_value_kMatchLimit "
        "'const std::chrono::duration<long, std::ratio<1, 1000>>' constexpr cinit\n"
        "|-value: Struct\n| `-field: Int 2000\n"
        "`-ImplicitCastExpr 0x2 <col:9> 'x'\n\n"
        "Dumping quality_value_kStep:\n"
        "VarDecl 0x3 <line:4:1> col:16 quality_value_kStep "
        "'const std::uint32_t':'const unsigned int' constexpr cinit\n"
        "|-value: Int 6\n`-DeclRefExpr 0x4 <col:3> 'x'\n"
    )
    assert checks.parse_values(dump) == {
        "kMatchLimit": "const std::chrono::duration<long, std::ratio<1, 1000>> = "
        "value: Struct field: Int 2000",
        "kStep": "const unsigned int = value: Int 6",
    }


def test_check_strength_names_a_changed_value_and_a_lost_assertion(
    tmp_path: Path, monkeypatch
) -> None:
    ctx = context(tmp_path)
    ctx.frozen = {
        "strength": {
            "constants": {"kStep": "int = 6"},
            "counts": {"Adapter.A": 3, "Adapter.B": 1},
            "errors": [],
        }
    }
    monkeypatch.setattr(
        checks,
        "strength_snapshot",
        lambda _: {
            "constants": {"kStep": "int = 8"},
            "counts": {"Adapter.A": 2},
            "errors": [],
        },
    )
    monkeypatch.setattr(ctx, "cfg", SimpleNamespace(frozen_constants=["kStep"]))
    passed, detail = checks.check_strength(ctx)
    assert not passed
    assert "kStep was int = 6, now int = 8" in detail
    assert "Adapter.A has 2 EXPECT_ and ASSERT_ calls, not 3" in detail
    assert "case Adapter.B is missing" in detail


# --- Check list ---------------------------------------------------------------


def test_add_result_merges_one_id() -> None:
    found: list[dict] = []
    for entry in (
        {"id": "Q14", "passed": True, "detail": "a", "repairable": True},
        {"id": "Q14", "passed": False, "detail": "b", "repairable": True},
        {"id": "Q14", "passed": True, "detail": "c", "repairable": True},
        {"id": "Q14", "passed": False, "detail": "d", "repairable": False},
    ):
        checks.add_result(found, entry)
    assert found == [
        {"id": "Q14", "passed": False, "detail": "b; d", "repairable": False}
    ]


def pre_step8_cmake() -> str:
    """Keep historical layout checks independent of later probe targets."""
    return subprocess.check_output(
        ["git", "show", f"d634f83:{STEP4.CMAKE}"], cwd=ROOT, text=True
    )


def test_layout_rules_on_the_package_cmake_file() -> None:
    text = pre_step8_cmake()
    assert checks.layout_problems(CFG, text, text) == []
    moved = text.replace(
        "# --- venimapping_camera_vimbax_frame_source ---",
        "# --- frame_source_block ---",
    )
    problems = checks.layout_problems(CFG, text, moved)
    assert any("block labels" in p for p in problems)
    assert any("not in its own labeled block" in p for p in problems)


def test_comment_gate_fails_growth_in_any_group(tmp_path: Path) -> None:
    sizes = {
        "production": {"comment_lines": 10, "comment_words": 50},
        "cmake": {"comment_lines": 5, "comment_words": 20},
    }
    ctx = context(tmp_path, round_base={"size": {"groups": sizes}})
    ctx.facts["metrics"] = {
        "size": {
            "groups": {
                "production": {"comment_lines": 9, "comment_words": 40},
                "cmake": {"comment_lines": 5, "comment_words": 21},
            }
        }
    }
    passed, detail = checks.check_comments(ctx)
    assert not passed
    assert "cmake comment words grew from 20 to 21" in detail
    assert "production comment" not in detail.split(";")[0]


def test_complexity_gate_compares_group_totals(tmp_path: Path) -> None:
    base = {"complexity": {"groups": {"production": {"complexity": 6}}}}
    ctx = context(tmp_path, round_base=base)
    ctx.cfg = SimpleNamespace(complexity_groups={"production": ["a.cpp"]})
    function = {"file": "a.cpp", "line": 1, "name": "f", "complexity": 7}
    ctx.facts["metrics"] = {
        "error": "",
        "complexity": {
            "groups": {"production": {"complexity": 7}},
            "functions": [function],
        },
    }
    assert checks.check_complexity(ctx)[0] is False
    ctx.facts["metrics"]["complexity"]["groups"]["production"]["complexity"] = 5
    assert checks.check_complexity(ctx)[0] is True
    ctx.facts["metrics"]["error"] = "clang-tidy reported 1 compile errors"
    assert "the complexity measure failed" in checks.check_complexity(ctx)[1]


def test_test_env_check(tmp_path: Path) -> None:
    ctx = context(
        tmp_path,
        settings={
            "test_env": {
                "ROS_DOMAIN_ID": "42",
                "ROS_AUTOMATIC_DISCOVERY_RANGE": "LOCALHOST",
            }
        },
    )
    ctx.shell.env = {
        "ROS_DOMAIN_ID": "42",
        "ROS_AUTOMATIC_DISCOVERY_RANGE": "LOCALHOST",
    }
    assert checks.check_test_env(ctx)[0]
    ctx.shell.env = {"ROS_DOMAIN_ID": "0", "ROS_AUTOMATIC_DISCOVERY_RANGE": "SUBNET"}
    passed, detail, repairable = checks.check_test_env(ctx)
    assert not passed and not repairable and "ROS_DOMAIN_ID must be" in detail


def test_manifest_and_export_checks(tmp_path: Path) -> None:
    ctx = context(tmp_path)
    share = tmp_path / "install" / CFG.package / "share" / CFG.package
    (share / "cmake").mkdir(parents=True)
    (share / "package.xml").write_text("<package><depend>rclcpp</depend></package>")
    assert not checks.check_manifest(ctx)[0]
    (share / "package.xml").write_text(
        "<package><depend>sensor_msgs</depend></package>"
    )
    assert checks.check_manifest(ctx)[0]
    (share / "cmake" / "export_x.cmake").write_text(
        f"add_library({CFG.export_library})"
    )
    assert not checks.check_export(ctx)[0]
    header = (
        tmp_path
        / "install"
        / CFG.package
        / "include"
        / CFG.package
        / CFG.installed_header
    )
    header.parent.mkdir(parents=True)
    header.write_text("// header\n")
    assert checks.check_export(ctx)[0]


def test_locate_finds_moved_text() -> None:
    assert checks.locate(["x", "y"], "a\nx\ny\n") == "2-3"
    assert checks.locate(["x"], "x\nx\n") == "several places: 1, 2"
    assert (
        checks.locate(["x", "q"], "x\ny\n")
        == "the text changed; its first line is at 1"
    )


# --- Records ------------------------------------------------------------------


def finding(**changes) -> dict:
    entry = {
        "id": "r1-1",
        "file": STEP4.TEST,
        "line": 3,
        "function": "make_image",
        "category": "comments",
        "problem": "The comment restates the loop below it.",
        "change": "Delete the comment on line 3 and keep the loop as it is.",
        "why_safe": "A comment has no effect, so behavior and the interface stay.",
        "code_delta": 0,
        "comment_delta": -1,
    }
    entry.update(changes)
    return entry


def test_delta_rules() -> None:
    assert records.finding_problems(CFG, finding(), 1) == []
    assert records.finding_problems(CFG, finding(code_delta="2"), 1) == [
        "r1-1: code_delta and comment_delta must be whole numbers"
    ]
    growth = records.finding_problems(CFG, finding(comment_delta=1), 1)
    assert growth == [
        "r1-1: buys is missing or shorter than 15 characters",
        "r1-1: constraint is missing or shorter than 15 characters",
    ]
    named = finding(
        comment_delta=1,
        buys="It names the thread rule.",
        constraint="The callbacks run on the spin thread.",
    )
    assert records.finding_problems(CFG, named, 1) == []
    reduction = records.finding_problems(
        CFG, finding(id="r2-1", code_delta=1, buys="x" * 20), 2
    )
    assert reduction == []  # 1 - 1 = 0 lines added.
    reduction = records.finding_problems(
        CFG, finding(id="r2-1", code_delta=2, buys="x" * 20), 2
    )
    assert reduction == [
        (
            "r2-1: a reduction round finding that adds 1 lines needs a strong reason "
            "in buys, at least 40 characters"
        )
    ]
    strong = "It splits the 40-line create into two helpers, complexity 3 to 1."
    assert (
        records.finding_problems(CFG, finding(id="r2-1", code_delta=2, buys=strong), 2)
        == []
    )
    defect = finding(id="r2-1", category="defect", code_delta=3, buys="x" * 20)
    assert records.finding_problems(CFG, defect, 2) == [
        "r2-1: scenario is missing or shorter than 30 characters"
    ]


def test_step23_records_keep_their_rules() -> None:
    old = finding(file="src/venimapping_camera/src/image_frame.cpp")
    old.pop("code_delta")
    old.pop("comment_delta")
    assert records.finding_problems(STEP23.CONFIG, old, 1) == []
    new_category = dict(old, category="reduction")
    assert records.finding_problems(STEP23.CONFIG, new_category, 1)


def test_fix_records_split_defects(tmp_path: Path) -> None:
    findings = [finding(), finding(id="r1-2", category="defect", scenario="x" * 30)]
    run = SimpleNamespace(
        state={"stages": {"r1-audit": {"result": {"findings": findings}}}},
        outputs=lambda stage: ["r1/defect-fixes.md", "r1/defect-fixes.json"],
    )
    folder = tmp_path / "r1"
    folder.mkdir()
    applied = {
        "id": "r1-2",
        "status": "applied",
        "reason": "Fixed the race in the helper.",
        "check": "Followed each path through the helper.",
        "code_delta": 1,
        "comment_delta": 0,
    }
    (folder / "defect-fixes.json").write_text(
        json.dumps({"round": 1, "fixes": [applied]})
    )
    attempt = {"changed": ["x"]}
    assert records.check_fixes(CFG, run, {"kind": "r1-defect"}, attempt, tmp_path) == []
    assert attempt["result"]["actual"] == {"code": 1, "comment": 0}
    assert records.answers(CFG, "r1-fix", findings) == [findings[0]]
    run.state["stages"]["r1-defect"] = {"result": {"fixes": [applied]}}
    assert records.applied_before(run, 2) == ["r1-2"]


def test_deferred_rules() -> None:
    good = {
        "id": "r1-d1",
        "kind": "split",
        "file": STEP4.TEST,
        "text": "The test file has 520 lines after round 1.",
        "detail": "Split after line 224 into adapter_test_support.hpp.",
    }
    assert records.deferred_problems(CFG, [good], 1) == []
    wish = dict(good, kind="wish")
    assert records.deferred_problems(CFG, [wish], 1) == [
        "r1-d1: kind must be one of defect, design, split"
    ]


# --- Stages -------------------------------------------------------------------


def stage(stage_id: str, kind: str, status: str = "done", **result) -> dict:
    return {
        "id": stage_id,
        "kind": kind,
        "status": status,
        "result": result,
        "commit": "c" * 40,
        "attempts": [],
    }


def runner(stages: list[dict]) -> SimpleNamespace:
    return SimpleNamespace(
        state={"stages": {s["id"]: s for s in stages}}, stages=lambda: stages
    )


def test_round_base_takes_the_last_passed_check_of_an_earlier_round() -> None:
    stages_ = [
        stage("baseline", "baseline", passed=True, metrics={"n": 0}),
        stage("r1-check-1", "r1-check", passed=True, metrics={"n": 1}),
        stage("r1-defect-verify-1", "r1-defect-verify", passed=True, metrics={"n": 9}),
        stage("r1-recheck-1", "r1-recheck", passed=True, metrics={"n": 2}),
        stage("r2-check-1", "r2-check", passed=True, metrics={"n": 3}),
    ]
    run = runner(stages_)
    assert stages.round_base(run, {"kind": "r1-check"}) == {"n": 0}
    assert stages.round_base(run, {"kind": "r2-check"}) == {"n": 2}


def test_skip_rules_of_the_defect_and_fix_stages() -> None:
    audit = stage("r1-audit", "r1-audit", findings=[finding()])
    run = runner([audit])
    assert "no defect findings" in stages.skip_fix(CFG, run, {"kind": "r1-defect"})
    assert stages.skip_fix(CFG, run, {"kind": "r1-fix"}) is None
    audit["result"]["findings"] = [finding(category="defect")]
    assert "no non-defect findings" in stages.skip_fix(CFG, run, {"kind": "r1-fix"})


def test_step4_config_pipeline_accounts_and_repairs() -> None:
    step = STEP4.STEP
    assert step.pipeline[:4] == [
        "baseline",
        "baseline-tidy",
        "baseline-includes",
        "r1-audit",
    ]
    assert step.pipeline[-1] == "report" and len(step.pipeline) == 26
    accounts = {
        kind: step.kinds[kind].get("account", step.kinds[kind]["tool"])
        for kind in (
            "r1-audit",
            "r1-defect",
            "r1-fix",
            "r1-static",
            "r2-audit",
            "r2-fix",
            "r2-static",
        )
    }
    assert accounts == {
        "r1-audit": "codex",
        "r1-defect": "work",
        "r1-fix": "work",
        "r1-static": "personal",
        "r2-audit": "personal",
        "r2-fix": "codex",
        "r2-static": "work",
    }
    assert step.repairs["r1-defect-verify"] == ["r1-fix-repair", "r1-defect-verify"]
    assert step.kinds["r1-defect-verify"]["run"].keywords == {"gates": False}
    assert not any(k.endswith("-tsan") for k in step.kinds)
    assert step.kinds["r2-audit"]["values"]["focus"] == "reduction"
    assert step.kinds["baseline-tidy"]["gate"] and "baseline-tidy" not in step.repairs
    assert len(step.preflight_items) == 6


def test_step23_config_keeps_its_pipeline() -> None:
    step = STEP23.STEP
    assert step.pipeline[0] == "baseline" and step.pipeline[1] == "r1-audit"
    assert "r1-tsan" in step.pipeline and "r1-defect" not in step.kinds
    assert "focus" not in step.kinds["r1-audit"]["values"]
    assert len(step.preflight_items) == 4
    assert step.sanitizers == ["thread"]


# --- Report -------------------------------------------------------------------


def test_final_state_names_the_last_runs_not_the_skipped_gates() -> None:
    stages_ = [
        stage("r1-tidy-1", "r1-tidy", passed=True, detail="no findings"),
        stage(
            "r1-tidy-gate-1",
            "r1-tidy-gate",
            status="skipped",
            detail="No source changed.",
        ),
    ]
    assert report.last_ran(stages_, ("r1-tidy", "r1-tidy-gate"))["id"] == "r1-tidy-1"
    assert (
        report.last_of(stages_, ("r1-tidy", "r1-tidy-gate"))["id"] == "r1-tidy-gate-1"
    )


def test_metrics_tables_have_a_row_for_each_stage() -> None:
    measured = {
        "size": {
            "groups": {
                name: {
                    "code_lines": 10,
                    "comment_lines": 2,
                    "comment_words": 9,
                    "code_tokens": 50,
                }
                for name in CFG.metric_groups
            },
            "files": {rel: {"lines": 12} for rel in STEP4.FILES},
        },
        "complexity": {
            "groups": {"production": {"complexity": 6}, "tests": {"complexity": 4}}
        },
    }
    text = report.metrics_text(CFG, [("baseline", measured), ("r1-check-1", measured)])
    assert "| baseline | 10 | 2 | 9 | 50 | 6 |" in text
    assert "| r1-check-1 | 10 | 2 | 9 | 50 |" in text
    assert "0.020 comment lines per code line" in text
