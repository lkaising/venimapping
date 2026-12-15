# ------------------------------------------------------------------------------
#  Filename: test_step7_config.py
#
#  Purpose:  Verifies the step 7 implementation runner configuration, settings
#            model pins, 5400 s implement timeout, 12-file max write scope, 3
#            blind reviewers, static-gate repair cascades, comment-only header
#            enforcement, optional stream_recovery.cpp CMake rule, plain
#            controller runtime gate (< 30 s) with informational sanitizer
#            runtimes, case counts (59 controller, 22 stress, 109 total), and
#            prompt alignment with Logan's decisions.
#
#  Usage:    PYTHONDONTWRITEBYTECODE=1 python3 -m pytest -p no:cacheprovider
#            docs/architecture/image-acquisition-harness/tests
#
#  Copyright (C) 2026 Logan Kaising.  All rights reserved.
# ------------------------------------------------------------------------------

from __future__ import annotations

import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True

ROOT = Path(__file__).resolve().parents[1]
ARCH = ROOT.parent
STEP7_DIR = ARCH / "image-acquisition-step-7"
REPO_ROOT = ARCH.parents[1]
BASE_COMMIT = "75996ec"


def load_step7():
    """Loads step7 modules cleanly without leaving step-7 on sys.path."""
    saved_path = list(sys.path)
    saved_mods = {
        name: sys.modules.pop(name)
        for name in ("step", "checks", "report")
        if name in sys.modules
    }
    sys.path.insert(0, str(ROOT))
    sys.path.insert(0, str(STEP7_DIR))
    try:
        spec = importlib.util.spec_from_file_location("step", STEP7_DIR / "step.py")
        module = importlib.util.module_from_spec(spec)
        sys.modules["step"] = module
        spec.loader.exec_module(module)
        return module, sys.modules["checks"], sys.modules["report"]
    finally:
        for name in ("step", "checks", "report"):
            sys.modules.pop(name, None)
        sys.modules.update(saved_mods)
        sys.path[:] = saved_path


def show_base(rel: str) -> str:
    return subprocess.check_output(
        ["git", "show", f"{BASE_COMMIT}:{rel}"], cwd=REPO_ROOT, text=True
    )


def test_step7_settings_model_pins_and_limits():
    settings = json.loads((STEP7_DIR / "settings.json").read_text())
    assert settings["branch"] == "feat/image-acquisition-step-7"
    assert settings["run_dir"].endswith("venimapping-image-acq-step-7-run")
    assert settings["claude"]["model"] == "claude-opus-5-5"
    assert settings["claude"]["timeout_s"] == 3600
    assert settings["codex"]["model"] == "gpt-6.2-astra"
    assert settings["codex"]["reasoning_effort"] == "high"
    assert settings["codex"]["timeout_s"] == 3600
    assert settings["gemini"]["command"] == ["agy"]
    assert settings["gemini"]["model"] == "gemini-4-neon-xhigh"
    assert settings["gemini"]["timeout_s"] == 3600
    assert settings["test_repeat_runs"] == 5
    assert settings["max_build_repairs"] == 4
    assert settings["max_sanitize_repairs"] == 2
    assert settings["max_static_repairs"] == 3
    assert settings["test_env"] == {
        "ROS_DOMAIN_ID": "42",
        "ROS_AUTOMATIC_DISCOVERY_RANGE": "LOCALHOST",
    }
    assert settings["sanitize"]["prefix"] == ["setarch", "x86_64", "-R"]
    assert settings["tidy"]["command"] == ["scripts/tidy.sh", "check"]
    assert settings["includes"]["command"] == ["scripts/audit-includes.sh"]


def test_step7_pipeline_reviews_timeouts_and_scope():
    step_mod, checks_mod, _ = load_step7()
    step = step_mod.STEP

    assert step.name == "Step 7"
    assert step.scope == "step7"
    assert step.trailer == "Step7"
    assert step.stage_env == "STEP7_STAGE"
    assert step.pipeline == [
        "baseline",
        "implement",
        "build",
        "review-codex",
        "review-claude",
        "review-gemini",
        "fix",
        "build",
        "sanitize",
        "tidy",
        "includes",
        "report",
    ]
    assert step.repairs == {
        "build": ["repair", "build"],
        "sanitize": ["repair", "build", "sanitize"],
        "tidy": ["repair", "build", "sanitize", "tidy"],
        "includes": ["repair", "build", "sanitize", "tidy", "includes"],
    }
    assert step.kinds["implement"]["timeout_s"] == 5400
    assert step.kinds["repair"]["tool_cycle"] == ["claude", "codex", "gemini"]
    assert step.kinds["review-codex"]["id_prefix"] == "x"
    assert step.kinds["review-claude"]["id_prefix"] == "c"
    assert step.kinds["review-gemini"]["id_prefix"] == "g"
    assert step.kinds["tidy"]["gate"] is True
    assert step.kinds["tidy"]["repair_counter"] == "static"
    assert step.kinds["includes"]["gate"] is True
    assert step.kinds["includes"]["repair_counter"] == "static"
    assert len(step.preflight_items) == 2
    assert step.sanitizers == ["thread", "address"]

    assert len(checks_mod.FILES) == 12
    assert checks_mod.NEW_FILES == []
    assert checks_mod.STREAM_RECOVERY_CPP in checks_mod.FILES
    assert checks_mod.STREAM_RECOVERY_CPP not in checks_mod.CHANGED_FILES
    assert checks_mod.CMAKE in checks_mod.FILES
    assert checks_mod.CMAKE not in checks_mod.CHANGED_FILES
    for forbidden in (
        "test/fakes/",
        "installed_consumer",
        "control_block",
        "lease_link",
        "profile_readback",
        "stream_formats",
        "controller_test_access",
        "controller_start_sequence_test",
        "package.xml",
    ):
        assert all(forbidden not in p for p in checks_mod.FILES)

    assert len(checks_mod.CONTROLLER_CASES) == 59
    assert len(set(checks_mod.CONTROLLER_CASES)) == 59
    for step7_case in (
        "StartFailClearsQueue",
        "ConsumerDuringFailingStart",
        "NoUserStopFails",
        "WedgeCleared",
        "WedgePollErrorKeepsWedge",
        "WedgeConfirmMinus3",
        "SilenceToOutage",
        "ConnectionUnknown",
        "RequestDuringOutage",
        "ReconnectNewEpoch",
        "ReconnectProfileChanged",
        "ReconnectNoRestart",
        "Stall",
        "FaultedRetry",
        "NoUserStreamStopped",
        "Linger",
    ):
        assert f"Controller.{step7_case}" in checks_mod.CONTROLLER_CASES

    assert len(checks_mod.STRESS_CASES) == 22
    assert len(set(checks_mod.STRESS_CASES)) == 22
    assert "ControllerStress.SilenceThresholdScaling" in checks_mod.STRESS_CASES
    assert "ControllerStress.RecoveryLingerShutdownRace" in checks_mod.STRESS_CASES
    assert sum(len(v) for v in checks_mod.CASES.values()) == 109
    assert len(checks_mod.SANITIZE_CASES) == 81

    build_ids = [cid for cid, _, _ in checks_mod.BUILD_CHECKS]
    assert "controller-runtime" in build_ids
    assert build_ids.index("controller-runtime") > build_ids.index("repeat")
    assert "controller-runtime" not in checks_mod.SOURCE_CHECKS

    assert checks_mod.SANITIZER_ENV["thread"]["TSAN_OPTIONS"] == (
        "detect_deadlocks=1:second_deadlock_stack=1:halt_on_error=1"
    )
    assert checks_mod.SANITIZER_ENV["address"]["ASAN_OPTIONS"] == (
        "detect_leaks=1:strict_string_checks=1"
    )


def test_step7_prompts_decisions_and_blindness():
    prompts = STEP7_DIR / "prompts"
    common = (prompts / "common.md").read_text()
    implement = (prompts / "implement.md").read_text()
    review = (prompts / "review.md").read_text()
    fix = (prompts / "fix.md").read_text()
    repair = (prompts / "repair.md").read_text()
    plan = (STEP7_DIR / "plan.md").read_text()

    common_flat = " ".join(common.split())
    implement_flat = " ".join(implement.split())
    fix_flat = " ".join(fix.split())
    repair_flat = " ".join(repair.split())

    assert "web search" in common_flat.lower()
    assert "StreamSession" in common_flat and "mutex-free" in common_flat

    # Fake semantics (Decision 8).
    assert "appends" in implement_flat and "cannot be cleared" in implement_flat
    assert "drained" in implement_flat or "drains" in implement_flat
    assert "one-shot" in implement_flat
    assert "self-disarming" in implement_flat
    assert "counted scripting" in implement_flat
    assert "wait_for_call_count" in implement_flat

    # Adjusted step 5/6 tests (Decision 2).
    assert 'set_float("AcquisitionFrameRate", 5.0)' in implement_flat
    assert "FrameAfterDeadlineRejected" in implement_flat
    assert "FeedCloseThenDestroy" in implement_flat
    assert "ExpiredInQueue" in implement_flat
    assert "one-line comment" in implement_flat

    # Chaos expected no-user stop note and no pauses >= 250 ms (Decision 4).
    assert "expected behavior" in implement_flat
    assert "250 ms" in implement_flat
    assert "SilenceThresholdScaling" in implement_flat
    assert "RecoveryLingerShutdownRace" in implement_flat

    # Runtime anti-shortening rule in fix and repair (Decision 5).
    for doc in (fix_flat, repair_flat):
        assert "1 s" in doc
        assert "500 ms" in doc
        assert "300 ms" in doc
        assert "50 ms" in doc
        assert "kTolerance" in doc

    # Critical worker-loop and state-machine trap guards.
    review_flat = " ".join(review.split())
    assert "FeedOpenDeadline" in implement_flat and "DeadlinePassed" in implement_flat
    assert "kIdle -> kIdle" in implement_flat and "kIdle -> kIdle" in review_flat
    assert "TEST_F(Controller, ...)" in implement_flat
    assert "before firing fallback" in implement_flat or "before step-6 fallback" in review_flat

    # Blind review checks.
    for other in ("review-codex", "review-claude", "review-gemini"):
        assert other not in review
        assert other in fix

    # Basic ASD-STE100 prose lint across plan and prompts (strip code fences).
    for name, text in (
        ("plan.md", plan),
        ("common.md", common),
        ("implement.md", implement),
        ("review.md", review),
        ("fix.md", fix),
        ("repair.md", repair),
    ):
        no_fences = re.sub(r"```.*?```", "", text, flags=re.DOTALL)
        no_inline = re.sub(r"`[^`]*`", "", no_fences)
        assert ";" not in no_inline, f"semicolon in prose of {name}"
        assert "\u2014" not in no_inline, f"em dash in prose of {name}"
        assert not re.search(
            r"\b(?:don't|doesn't|can't|won't|isn't|aren't|haven't|hasn't|it's)\b",
            no_inline,
            flags=re.IGNORECASE,
        ), f"contraction in prose of {name}"


def test_step7_header_comment_only_rule():
    _, checks_mod, _ = load_step7()
    base = show_base(checks_mod.HEADER)

    assert checks_mod.header_comment_only_problems(base, base) == []

    # Single-line comment edit passes.
    edited = base.replace(
        "  // Step 5 accepts only zero linger (design sections 8 and 13).",
        "  // Idle stream time after last release; must be >= 0 ms (design sections 8 and 13).",
        1,
    )
    assert checks_mod.header_comment_only_problems(base, edited) == []

    # Multi-line comment rewrap passes.
    rewrapped = base.replace(
        "  // Step 5 accepts only zero linger (design sections 8 and 13).",
        "  // Idle stream time after the last release.\n"
        "  // Must be >= 0 ms (design sections 8 and 13).",
        1,
    )
    assert checks_mod.header_comment_only_problems(base, rewrapped) == []

    # Trailing inline comment passes.
    inline = base.replace(
        "  std::chrono::milliseconds linger{0};",
        "  std::chrono::milliseconds linger{0};  // non-negative",
        1,
    )
    assert checks_mod.header_comment_only_problems(base, inline) == []

    # Block comment passes.
    block = base.replace(
        "  // Step 5 accepts only zero linger (design sections 8 and 13).",
        "  /* Non-negative idle stream time after last release. */",
        1,
    )
    assert checks_mod.header_comment_only_problems(base, block) == []

    # Changing a default value fails.
    bad_default = base.replace(
        "  std::chrono::milliseconds linger{0};",
        "  std::chrono::milliseconds linger{100};",
        1,
    )
    assert checks_mod.header_comment_only_problems(base, bad_default) != []

    # Adding a member or include fails.
    bad_include = "#include <atomic>\n" + base
    assert checks_mod.header_comment_only_problems(base, bad_include) != []
    bad_field = base.replace(
        "  std::chrono::milliseconds linger{0};",
        "  std::chrono::milliseconds linger{0};\n  bool extra = false;",
        1,
    )
    assert checks_mod.header_comment_only_problems(base, bad_field) != []

    # C++ line-spliced // comment deleting a code line must fail (LF and CRLF).
    bad_splice_lf = base.replace(
        "  // Step 5 accepts only zero linger (design sections 8 and 13).\n"
        "  std::chrono::milliseconds linger{0};",
        "  // Step 7 comment \\\n"
        "  std::chrono::milliseconds linger{0};",
        1,
    )
    bad_splice_crlf = base.replace(
        "  // Step 5 accepts only zero linger (design sections 8 and 13).\n"
        "  std::chrono::milliseconds linger{0};",
        "  // Step 7 comment \\\r\n"
        "  std::chrono::milliseconds linger{0};",
        1,
    )
    assert checks_mod.header_comment_only_problems(base, bad_splice_lf) != []
    assert checks_mod.header_comment_only_problems(base, bad_splice_crlf) != []


def test_step7_cmake_optional_recovery_rule():
    _, checks_mod, _ = load_step7()
    base = show_base(checks_mod.CMAKE)

    # Unchanged with no stream_recovery.cpp passes; with file fails.
    assert checks_mod.cmake_step7_problems(base, base, False) == []
    assert checks_mod.cmake_step7_problems(base, base, True) != []

    # Alphabetical addition with stream_recovery.cpp passes; without file fails.
    added_alpha = base.replace(
        "  src/acquisition_support/stream_session.cpp)",
        "  src/acquisition_support/stream_recovery.cpp\n"
        "  src/acquisition_support/stream_session.cpp)",
        1,
    )
    assert checks_mod.cmake_step7_problems(base, added_alpha, True) == []
    assert checks_mod.cmake_step7_problems(base, added_alpha, False) != []

    # End addition (same line or newline before ')') passes.
    added_end = base.replace(
        "  src/acquisition_support/stream_session.cpp)",
        "  src/acquisition_support/stream_session.cpp\n"
        "  src/acquisition_support/stream_recovery.cpp)",
        1,
    )
    added_newline_paren = base.replace(
        "  src/acquisition_support/stream_session.cpp)",
        "  src/acquisition_support/stream_session.cpp\n"
        "  src/acquisition_support/stream_recovery.cpp\n)",
        1,
    )
    assert checks_mod.cmake_step7_problems(base, added_end, True) == []
    assert checks_mod.cmake_step7_problems(base, added_newline_paren, True) == []

    # Disallowed edits fail.
    bad_timeout = added_alpha.replace("TIMEOUT 300)", "TIMEOUT 600)", 1)
    bad_extra_src = added_alpha.replace(
        "  src/acquisition_support/stream_recovery.cpp",
        "  src/acquisition_support/stream_recovery.cpp\n"
        "  src/acquisition_support/other.cpp",
        1,
    )
    bad_removed = added_alpha.replace(
        "  src/acquisition_support/lease_link.cpp\n", "", 1
    )
    bad_comment = added_alpha.replace(
        "  src/acquisition_support/stream_recovery.cpp",
        "  # added in step 7\n  src/acquisition_support/stream_recovery.cpp",
        1,
    )
    bad_dup = added_alpha.replace(
        "  src/acquisition_support/stream_recovery.cpp",
        "  src/acquisition_support/stream_recovery.cpp\n"
        "  src/acquisition_support/stream_recovery.cpp",
        1,
    )
    for bad in (bad_timeout, bad_extra_src, bad_removed, bad_comment, bad_dup):
        assert checks_mod.cmake_step7_problems(base, bad, True) != []


def test_step7_gtest_time_and_runtime_gate(tmp_path: Path):
    _, checks_mod, report_mod = load_step7()

    def write_xml(path: Path, seconds: float, case_name: str = "Linger") -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            f'<?xml version="1.0" encoding="UTF-8"?>\n'
            f'<testsuites tests="1" failures="0" time="{seconds:.3f}" name="AllTests">\n'
            f'  <testsuite name="Controller" tests="1" failures="0" time="{seconds:.3f}">\n'
            f'    <testcase name="{case_name}" time="{seconds:.3f}" '
            f'classname="venimapping_camera.Controller" />\n'
            f"  </testsuite>\n"
            f"</testsuites>\n"
        )

    # Fallback when root <testsuites> omits time attribute.
    suite_only = tmp_path / "suite_only.xml"
    suite_only.write_text(
        '<testsuites name="AllTests">'
        '<testsuite name="Controller" time="4.25">'
        '<testcase name="Linger" classname="venimapping_camera.Controller" />'
        "</testsuite></testsuites>"
    )
    assert checks_mod.gtest_time_seconds(suite_only) == 4.25

    # Missing result placeholder must not count as 0.0 s pass.
    placeholder = tmp_path / "placeholder.xml"
    placeholder.write_text(
        '<testsuite name="venimapping_camera" time="0.000">'
        '<testcase name="test_acquisition_controller.gtest.missing_result" time="0.000"/>'
        "</testsuite>"
    )
    assert checks_mod.gtest_time_seconds(placeholder) is None
    assert checks_mod.gtest_time_seconds(tmp_path / "absent.xml") is None

    def make_ctx(log_dir: Path):
        return checks_mod.Context(
            worktree=tmp_path / "wt",
            base="abc",
            shell=None,
            log_dir=log_dir,
            colcon=["colcon"],
            timeout_s=60.0,
            run_dir=tmp_path / "run",
            baseline=[],
            settings={"test_repeat_runs": 5},
            ros_env=lambda: {},
            install=tmp_path / "wt" / "install",
            facts={"cases": {}},
        )

    # All plain controller runs < 30.0 s passes (even if stress is > 30.0 s).
    ok_logs = tmp_path / "ok"
    write_xml(ok_logs / "gtest" / f"{checks_mod.TARGET}.gtest.xml", 19.5)
    write_xml(ok_logs / "gtest" / f"{checks_mod.STRESS_TARGET}.gtest.xml", 35.0)
    for n in range(1, 6):
        write_xml(
            ok_logs / "repeat" / checks_mod.TARGET / f"{checks_mod.TARGET}.run{n}.gtest.xml",
            19.0 + n * 0.2,
        )
    ctx_ok = make_ctx(ok_logs)
    passed, detail = checks_mod.check_controller_runtime(ctx_ok)
    assert passed is True, detail
    assert "19.500 s" in detail

    # Main run at exact 30.0 s boundary fails.
    bad_main = tmp_path / "bad_main"
    write_xml(bad_main / "gtest" / f"{checks_mod.TARGET}.gtest.xml", 30.0)
    for n in range(1, 6):
        write_xml(
            bad_main / "repeat" / checks_mod.TARGET / f"{checks_mod.TARGET}.run{n}.gtest.xml",
            18.0,
        )
    passed, detail = checks_mod.check_controller_runtime(make_ctx(bad_main))
    assert passed is False
    assert "main test_acquisition_controller took 30.000 s" in detail

    # Repeat run 3 over 30.0 s fails.
    bad_rep = tmp_path / "bad_rep"
    write_xml(bad_rep / "gtest" / f"{checks_mod.TARGET}.gtest.xml", 18.0)
    for n in range(1, 6):
        write_xml(
            bad_rep / "repeat" / checks_mod.TARGET / f"{checks_mod.TARGET}.run{n}.gtest.xml",
            31.25 if n == 3 else 18.0,
        )
    passed, detail = checks_mod.check_controller_runtime(make_ctx(bad_rep))
    assert passed is False
    assert "repeat run 3" in detail and "31.250 s" in detail

    # Report renders plain gated times and informational sanitizer times.
    state = {
        "base_commit": "75996ec1234",
        "order": ["baseline", "build-2", "sanitize-1"],
        "repairs": {},
        "stages": {
            "baseline": {"id": "baseline", "kind": "baseline", "status": "done", "result": {"warnings": []}},
            "build-2": {
                "id": "build-2",
                "kind": "build",
                "status": "done",
                "result": {
                    "checks": [{"id": "controller-runtime", "passed": True, "detail": "ok"}],
                    "controller_runtime": ctx_ok.facts["controller_runtime"],
                    "cases": {},
                    "repeat": {},
                    "warnings": [],
                },
            },
            "sanitize-1": {
                "id": "sanitize-1",
                "kind": "sanitize",
                "status": "done",
                "result": {
                    "checks": [],
                    "tsan": {"cases": {}, "reports": {}, "times": {checks_mod.TARGET: 44.125, checks_mod.STRESS_TARGET: 51.5}},
                    "asan": {"cases": {}, "reports": {}, "times": {checks_mod.TARGET: 36.75, checks_mod.STRESS_TARGET: 40.0}},
                },
            },
        },
    }
    rendered = report_mod.render(
        state,
        {
            "test_env": {"ROS_DOMAIN_ID": "42", "ROS_AUTOMATIC_DISCOVERY_RANGE": "LOCALHOST"},
            "test_repeat_runs": 5,
            "sanitize": {"prefix": ["setarch", "x86_64", "-R"]},
        },
        "docs/architecture/image-acquisition-step-7/output",
    )
    assert "## Runtime summary" in rendered
    assert "yes (< 30.0 s)" in rendered
    assert "no (info only)" in rendered
    assert "44.125 s" in rendered
    assert "36.750 s" in rendered
