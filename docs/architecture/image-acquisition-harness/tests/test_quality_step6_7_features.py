# ------------------------------------------------------------------------------
#  Filename: test_quality_step6_7_features.py
#
#  Purpose:  Unit tests of the step 6-7 upgrades to the shared quality module
#            and Pass A step-local checks: gtest_time_seconds, opt-in Q16
#            check_runtime (< 30.0 s strict on main + plain repeats), opt-in
#            informational sanitizer runtimes and Runtime summary rendering
#            (and omission when runtime_target is empty), step-local Pass A
#            Q17 check_file_line_limit (<= 500 lines), and the mechanical
#            StreamSession split verification script on e48414c..96ca110.
#            No test runs clang, cmake, or colcon.
#
#  Usage:    PYTHONDONTWRITEBYTECODE=1 python3 -m pytest -p no:cacheprovider
#            docs/architecture/image-acquisition-harness/tests
#
#  Copyright (C) 2026 Logan Kaising.  All rights reserved.
# ------------------------------------------------------------------------------

from __future__ import annotations

import dataclasses
import subprocess
import sys
from pathlib import Path

import pytest

sys.dont_write_bytecode = True
TESTS_DIR = Path(__file__).resolve().parent
HARNESS = TESTS_DIR.parent
ARCHITECTURE = HARNESS.parent
sys.path.insert(0, str(TESTS_DIR))
sys.path.insert(0, str(HARNESS))

from test_quality import CFG, ROOT, load_step
from test_quality_step5_features import make_ctx, make_fake_run, make_sanitize_cfg

from core import build
from quality import checks, report, stages

PASS_A = load_step("image-acquisition-step-6-7-quality-a", "step6_7_quality_a_feat")
SPLIT_PROOF = (
    ARCHITECTURE / "image-acquisition-step-6-7-quality-a" / "verify_stream_session_split.py"
)


def write_gtest_xml(path: Path, elapsed_s: float | None = 1.25, raw: str | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if raw is not None:
        path.write_text(raw, encoding="utf-8")
        return
    time_attr = f' time="{elapsed_s:.3f}"' if elapsed_s is not None else ""
    path.write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        f'<testsuites name="AllTests"{time_attr}>\n'
        f'  <testsuite name="Controller" tests="1" failures="0" errors="0"{time_attr}>\n'
        '    <testcase name="One" status="run" result="completed" time="0.010" '
        'classname="venimapping_camera.Controller"/>\n'
        "  </testsuite>\n"
        "</testsuites>\n",
        encoding="utf-8",
    )


# --- gtest_time_seconds -------------------------------------------------------


def test_gtest_time_seconds_parses_root_suite_and_case_times(tmp_path: Path) -> None:
    root_xml = tmp_path / "root.xml"
    write_gtest_xml(root_xml, elapsed_s=21.375)
    assert checks.gtest_time_seconds(root_xml) == pytest.approx(21.375)

    suite_xml = tmp_path / "suite.xml"
    write_gtest_xml(
        suite_xml,
        raw=(
            '<testsuites name="AllTests">'
            '<testsuite name="A" time="1.5"><testcase name="a" time="0.5"/></testsuite>'
            '<testsuite name="B" time="2.25"><testcase name="b" time="0.5"/></testsuite>'
            "</testsuites>"
        ),
    )
    assert checks.gtest_time_seconds(suite_xml) == pytest.approx(3.75)

    case_xml = tmp_path / "case.xml"
    write_gtest_xml(
        case_xml,
        raw=(
            '<testsuites name="AllTests">'
            '<testsuite name="A">'
            '<testcase name="a" time="0.75"/>'
            '<testcase name="b" time="1.25"/>'
            "</testsuite></testsuites>"
        ),
    )
    assert checks.gtest_time_seconds(case_xml) == pytest.approx(2.0)


@pytest.mark.parametrize(
    "raw",
    [
        None,  # missing file
        "not xml <<<",
        '<testsuites name="AllTests" time="1.0"/>',
        (
            '<testsuite name="pkg" tests="1" failures="1" time="0.000">'
            '<testcase classname="pkg" name="target.gtest.missing_result" time="0.000"/>'
            "</testsuite>"
        ),
        '<testsuites time="-1.0"><testsuite><testcase name="a"/></testsuite></testsuites>',
        (
            '<testsuites time="-1.0">'
            '<testsuite name="A" time="1.5"><testcase name="a" time="1.5"/></testsuite>'
            "</testsuites>"
        ),
        (
            '<testsuites name="AllTests">'
            '<testsuite name="A" time="nan"><testcase name="a" time="1.5"/></testsuite>'
            "</testsuites>"
        ),
        (
            '<testsuites name="AllTests">'
            '<testsuite name="A" time="1.0"><testcase name="a" time="1.0"/></testsuite>'
            '<testsuite name="B"><testcase name="b" time="0.5"/></testsuite>'
            "</testsuites>"
        ),
        '<testsuites time="nan"><testsuite><testcase name="a"/></testsuite></testsuites>',
        '<testsuites time="inf"><testsuite><testcase name="a"/></testsuite></testsuites>',
        '<testsuites time="oops"><testsuite><testcase name="a"/></testsuite></testsuites>',
    ],
)
def test_gtest_time_seconds_rejects_missing_bad_placeholder_and_nonfinite(
    tmp_path: Path, raw: str | None
) -> None:
    xml = tmp_path / "bad.xml"
    if raw is not None:
        write_gtest_xml(xml, raw=raw)
    assert checks.gtest_time_seconds(xml) is None


# --- Q16: check_runtime -------------------------------------------------------


def test_check_runtime_noop_when_unconfigured(tmp_path: Path) -> None:
    ctx = make_ctx(tmp_path, cfg=CFG)
    ok, detail = checks.check_runtime(ctx)
    assert ok and detail == "no runtime limit configured"
    assert "runtime" not in ctx.facts


def test_check_runtime_passes_and_records_other_target_info(
    tmp_path: Path, monkeypatch
) -> None:
    cfg = dataclasses.replace(
        CFG,
        repeat_targets=("test_acquisition_controller", "test_acquisition_controller_stress"),
        runtime_target="test_acquisition_controller",
        runtime_limit_s=30.0,
    )
    ctx = make_ctx(tmp_path, cfg=cfg, settings={"test_repeat_runs": 3})
    monkeypatch.setattr(checks, "worktree_cases", lambda c: {})

    write_gtest_xml(ctx.log_dir / "gtest" / "test_acquisition_controller.gtest.xml", 21.25)
    write_gtest_xml(
        ctx.log_dir / "gtest" / "test_acquisition_controller_stress.gtest.xml", 35.5
    )
    for n, secs in ((1, 21.1), (2, 21.3), (3, 29.999)):
        write_gtest_xml(
            ctx.log_dir
            / "repeat"
            / "test_acquisition_controller"
            / f"test_acquisition_controller.run{n}.gtest.xml",
            secs,
        )

    ok, detail = checks.check_runtime(ctx)
    assert ok, detail
    assert "all < 30.0 s" in detail
    rt = ctx.facts["runtime"]
    assert rt["main"] == pytest.approx(21.25)
    assert rt["repeats"] == [pytest.approx(21.1), pytest.approx(21.3), pytest.approx(29.999)]
    # Stress target > 30 s does not fail the gate and is stored as info only.
    assert rt["other_main"]["test_acquisition_controller_stress"] == pytest.approx(35.5)


@pytest.mark.parametrize(
    ("main_s", "repeat_times", "expected_words"),
    [
        (30.0, [20.0, 20.0], ["main test_acquisition_controller took 30.000 s (limit < 30.0 s)"]),
        (31.5, [20.0, 20.0], ["main test_acquisition_controller took 31.500 s (limit < 30.0 s)"]),
        (None, [20.0, 20.0], ["main test_acquisition_controller.gtest.xml has no valid runtime"]),
        (20.0, [20.0, 30.0], ["repeat run 2 of test_acquisition_controller took 30.000 s"]),
        (20.0, [20.0, None], ["repeat run 2 of test_acquisition_controller has no valid runtime"]),
    ],
)
def test_check_runtime_enforces_strict_less_than_and_missing_xml(
    tmp_path: Path,
    monkeypatch,
    main_s: float | None,
    repeat_times: list[float | None],
    expected_words: list[str],
) -> None:
    cfg = dataclasses.replace(
        CFG,
        repeat_targets=("test_acquisition_controller",),
        runtime_target="test_acquisition_controller",
        runtime_limit_s=30.0,
    )
    ctx = make_ctx(tmp_path, cfg=cfg, settings={"test_repeat_runs": len(repeat_times)})
    monkeypatch.setattr(checks, "worktree_cases", lambda c: {})

    if main_s is not None:
        write_gtest_xml(
            ctx.log_dir / "gtest" / "test_acquisition_controller.gtest.xml", main_s
        )
    for n, secs in enumerate(repeat_times, 1):
        if secs is not None:
            write_gtest_xml(
                ctx.log_dir
                / "repeat"
                / "test_acquisition_controller"
                / f"test_acquisition_controller.run{n}.gtest.xml",
                secs,
            )

    ok, detail = checks.check_runtime(ctx)
    assert not ok
    for word in expected_words:
        assert word in detail


def test_check_runtime_uses_flat_repeat_dir_when_repeat_targets_empty(
    tmp_path: Path,
) -> None:
    cfg = dataclasses.replace(
        CFG,
        repeat_targets=(),
        runtime_target="test_a",
        runtime_limit_s=10.0,
    )
    ctx = make_ctx(tmp_path, cfg=cfg, settings={"test_repeat_runs": 2})
    write_gtest_xml(ctx.log_dir / "gtest" / "test_a.gtest.xml", 4.0)
    write_gtest_xml(ctx.log_dir / "repeat" / "test_a.run1.gtest.xml", 4.5)
    write_gtest_xml(ctx.log_dir / "repeat" / "test_a.run2.gtest.xml", 5.0)

    ok, detail = checks.check_runtime(ctx)
    assert ok, detail


def test_check_runtime_does_not_overwrite_saved_main_xml_after_repeat(
    tmp_path: Path,
) -> None:
    """Regression: Q6 repeat overwrites worktree build XMLs; Q16 must keep reading
    the main XML saved into log_dir/gtest by Q5, not re-copy the post-repeat XML."""
    cfg = dataclasses.replace(
        CFG,
        repeat_targets=("test_acquisition_controller",),
        runtime_target="test_acquisition_controller",
        runtime_limit_s=30.0,
    )
    ctx = make_ctx(tmp_path, cfg=cfg, settings={"test_repeat_runs": 2})
    # Main run (saved by Q5 into log_dir/gtest) was slow (31.5 s).
    write_gtest_xml(
        ctx.log_dir / "gtest" / "test_acquisition_controller.gtest.xml", 31.5
    )
    # Q6 repeat overwrote the worktree build XML with a fast 20.0 s run.
    write_gtest_xml(
        tmp_path
        / "build"
        / cfg.package
        / "test_results"
        / cfg.package
        / "test_acquisition_controller.gtest.xml",
        20.0,
    )
    for n in (1, 2):
        write_gtest_xml(
            ctx.log_dir
            / "repeat"
            / "test_acquisition_controller"
            / f"test_acquisition_controller.run{n}.gtest.xml",
            20.0,
        )
    ctx.facts["repeat"] = {"test_acquisition_controller": {"passed": True}}

    ok, detail = checks.check_runtime(ctx)
    assert not ok
    assert "main test_acquisition_controller took 31.500 s" in detail
    assert ctx.facts["runtime"]["main"] == pytest.approx(31.5)


def test_check_repeat_preserves_main_xml_before_overwriting_worktree(
    tmp_path: Path, monkeypatch
) -> None:
    """Even if Q6 runs before Q5, check_repeat preserves the main run's gtest
    XML before repeat_test overwrites worktree/build/.../test_results/."""
    cfg = dataclasses.replace(
        CFG,
        cases={"test_a": ["S.One"]},
        repeat_targets=("test_a",),
        runtime_target="test_a",
        runtime_limit_s=30.0,
    )
    ctx = make_ctx(tmp_path, cfg=cfg, settings={"test_repeat_runs": 1})
    wt_xml = (
        ctx.worktree
        / "build"
        / cfg.package
        / "test_results"
        / cfg.package
        / "test_a.gtest.xml"
    )
    write_gtest_xml(wt_xml, 35.0)

    def fake_repeat(
        shell, colcon, worktree, pkg, target, runs, cases, timeout_s, out_dir, guard
    ):
        write_gtest_xml(wt_xml, 10.0)
        write_gtest_xml(out_dir / f"{target}.run1.gtest.xml", 10.0)
        return {"passed": True, "guard": "", "runs": [{"exit": 0}]}

    monkeypatch.setattr(build, "repeat_test", fake_repeat)
    rep_ok, _ = checks.check_repeat(ctx)
    assert rep_ok
    rt_ok, rt_detail = checks.check_runtime(ctx)
    assert not rt_ok
    assert "main test_a took 35.000 s" in rt_detail
    assert ctx.facts["runtime"]["main"] == pytest.approx(35.0)


# --- Opt-in sanitizer informational times & report rendering ------------------


def test_sanitizer_times_recorded_only_when_runtime_target_configured(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.setattr(checks, "missing_tools", lambda env, names: [])

    def fake_sanitizer_test(
        shell, colcon, worktree, folder, package, sanitizer, targets, prefix, timeout_s
    ):
        base = folder / "b" / package / "test_results" / package
        for idx, target in enumerate(targets, 1):
            write_gtest_xml(base / f"{target}.gtest.xml", 40.0 + idx)
        return {
            "build_exit": 0,
            "test_exit": 0,
            "cases": {"Suite.One": "passed", "Suite.Two": "passed"},
            "reports": {},
            "fatal": [],
        }

    monkeypatch.setattr(build, "sanitizer_test", fake_sanitizer_test)

    # Without runtime_target: no "times" key and no "(info only: ...)" suffix.
    ctx_off = make_ctx(tmp_path / "off", cfg=make_sanitize_cfg())
    ok_off, detail_off = checks.check_tsan(ctx_off)
    assert ok_off
    assert "times" not in ctx_off.facts["tsan"]
    assert "info only" not in detail_off

    # With runtime_target: sanitizer times > 30 s pass and appear as info only.
    cfg_on = make_sanitize_cfg(runtime_target="test_a", runtime_limit_s=30.0)
    ctx_on = make_ctx(tmp_path / "on", cfg=cfg_on)
    ok_on, detail_on = checks.check_tsan(ctx_on)
    assert ok_on
    assert ctx_on.facts["tsan"]["times"] == {
        "test_a": pytest.approx(41.0),
        "test_b": pytest.approx(42.0),
    }
    assert "info only: test_a 41.000 s, test_b 42.000 s" in detail_on


def test_report_renders_runtime_summary_only_when_opt_in(tmp_path: Path) -> None:
    base_stage = {
        "id": "baseline",
        "kind": "baseline",
        "status": "done",
        "result": {
            "passed": True,
            "runtime": {
                "target": "test_a",
                "limit_s": 30.0,
                "main": 21.25,
                "repeats": [21.1, 21.2],
                "other_main": {"test_b": 12.5},
            },
        },
        "attempts": [],
    }
    san_stage = {
        "id": "r1-sanitize-1",
        "kind": "r1-sanitize",
        "status": "done",
        "commit": "c" * 40,
        "attempts": [{"n": 1, "started": 10.0, "ended": 50.0}],
        "result": {
            "passed": True,
            "detail": "each check passed",
            "checks": [
                {"id": "tsan", "passed": True, "detail": "ok"},
                {"id": "asan", "passed": True, "detail": "ok"},
            ],
            "tsan": {"cases": {}, "reports": {}, "fatal": [], "times": {"test_a": 26.0, "test_b": 13.5}},
            "asan": {"cases": {}, "reports": {}, "fatal": [], "times": {"test_a": 26.5, "test_b": 14.0}},
        },
    }
    all_stages = [base_stage, san_stage]

    cfg_off = make_sanitize_cfg(rounds=(1,), rotation={1: CFG.rotation[1]})
    run_off = make_fake_run(tmp_path / "off", {}, {}, all_stages)
    run_off.step = stages.make_step(cfg_off)
    assert "## Runtime summary" not in report.render(run_off, cfg_off)

    cfg_on = make_sanitize_cfg(
        rounds=(1,),
        rotation={1: CFG.rotation[1]},
        runtime_target="test_a",
        runtime_limit_s=30.0,
    )
    run_on = make_fake_run(tmp_path / "on", {}, {}, all_stages)
    run_on.step = stages.make_step(cfg_on)
    text = report.render(run_on, cfg_on)
    assert "## Runtime summary" in text
    assert "| main | `test_a` | plain | 21.250 s | yes (< 30.0 s) |" in text
    assert "| repeat 1 | `test_a` | plain | 21.100 s | yes (< 30.0 s) |" in text
    assert "| repeat 2 | `test_a` | plain | 21.200 s | yes (< 30.0 s) |" in text
    assert "| main | `test_b` | plain | 12.500 s | no (info only) |" in text
    assert "| sanitize | `test_a` | ThreadSanitizer | 26.000 s | no (info only) |" in text
    assert "| sanitize | `test_b` | AddressSanitizer | 14.000 s | no (info only) |" in text

    # A single-sanitizer config renders only its configured sanitizer rows,
    # and fmt_seconds rejects bool values.
    assert report.fmt_seconds(True) == "-"
    cfg_tsan_only = dataclasses.replace(cfg_on, sanitizers=("thread",))
    run_tsan = make_fake_run(tmp_path / "tsan_only", {}, {}, all_stages)
    run_tsan.step = stages.make_step(cfg_tsan_only)
    tsan_text = report.render(run_tsan, cfg_tsan_only)
    assert "ThreadSanitizer" in tsan_text
    assert "AddressSanitizer" not in tsan_text


# --- Step-local Q17: 500-line ceiling -----------------------------------------


def test_pass_a_q17_check_file_line_limit_boundary_and_missing(tmp_path: Path) -> None:
    ctx = make_ctx(tmp_path, cfg=PASS_A.CONFIG)
    for rel in PASS_A.PROD_FILES:
        path = tmp_path / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("int x;\n" * 500, encoding="utf-8")

    ok, detail = PASS_A.check_file_line_limit(ctx)
    assert ok, detail
    assert "at or below 500 lines" in detail

    # 501 lines fails Q17.
    over = tmp_path / PASS_A.PROD_FILES[0]
    over.write_text("int x;\n" * 501, encoding="utf-8")
    ok_over, detail_over = PASS_A.check_file_line_limit(ctx)
    assert not ok_over
    assert f"{PASS_A.PROD_FILES[0]} has 501 lines (limit 500)" in detail_over

    # Missing file fails Q17.
    over.unlink()
    ok_missing, detail_missing = PASS_A.check_file_line_limit(ctx)
    assert not ok_missing
    assert f"{PASS_A.PROD_FILES[0]} is missing" in detail_missing


# --- Mechanical StreamSession split proof script ------------------------------


def test_verify_stream_session_split_passes_on_commit_3() -> None:
    result = subprocess.run(
        [
            sys.executable,
            str(SPLIT_PROOF),
            "--before",
            "e48414c",
            "--after",
            "96ca110",
            "--check-citations",
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "stream_session.hpp:  byte-identical" in result.stdout
    assert "Methods verified:    49 (23 + 12 + 14)" in result.stdout
    assert "Helpers/consts/uses: 19 (each defined once, byte-identical)" in result.stdout
    assert "Design citations:    all 9 live citations verified" in result.stdout
    assert "PASS: mechanical split proof succeeded." in result.stdout
