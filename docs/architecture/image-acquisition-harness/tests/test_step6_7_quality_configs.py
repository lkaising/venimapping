# ------------------------------------------------------------------------------
#  Filename: test_step6_7_quality_configs.py
#
#  Purpose:  Unit tests of the two-pass step 6-7 quality harness configs
#            (Pass A production with 3-way StreamSession split and Q17, Pass B
#            tests with 41 frozen constants and 4-header Q7): step loading,
#            pipeline and repair wiring, tool and account rotation,
#            Runner.check_pins, disjoint scopes, 109 cases, sanitizer
#            settings, Q7/Q8/Q10/Q14/Q16/Q17 config, pinned models, and prompt
#            placeholder rendering. No test runs clang, cmake, or colcon.
#
#  Usage:    PYTHONDONTWRITEBYTECODE=1 python3 -m pytest -p no:cacheprovider
#            docs/architecture/image-acquisition-harness/tests
#
#  Copyright (C) 2026 Logan Kaising.  All rights reserved.
# ------------------------------------------------------------------------------

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.dont_write_bytecode = True
HARNESS = Path(__file__).resolve().parents[1]
ARCHITECTURE = HARNESS.parent
ROOT = ARCHITECTURE.parents[1]
sys.path.insert(0, str(HARNESS))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_quality import load_step

from core import stepconfig
from core.runner import Runner, fill
from quality import checks, records

PASS_A = load_step("image-acquisition-step-6-7-quality-a", "step6_7_quality_a_step")
PASS_B = load_step("image-acquisition-step-6-7-quality-b", "step6_7_quality_b_step")
PASS_A_DIR = ARCHITECTURE / "image-acquisition-step-6-7-quality-a"
PASS_B_DIR = ARCHITECTURE / "image-acquisition-step-6-7-quality-b"
SHARED_PROMPTS = HARNESS / "prompts"


def load_settings(step_dir: Path) -> dict:
    return json.loads((step_dir / "settings.json").read_text())


def check_runner_pins(step, settings: dict) -> None:
    run = object.__new__(Runner)
    run.step = step
    run.settings = settings
    run.check_pins()


# --- Pass A configuration and pipeline ----------------------------------------


def test_pass_a_config_pipeline_rotation_and_pins(monkeypatch) -> None:
    cfg = PASS_A.CONFIG
    monkeypatch.setattr(sys, "path", list(sys.path))
    monkeypatch.delitem(sys.modules, "step", raising=False)
    step = stepconfig.load(PASS_A_DIR)
    settings = load_settings(PASS_A_DIR)

    check_runner_pins(step, settings)
    assert step.name == "Step 6-7 quality (Pass A: production)"
    assert step.scope == "step6-7-quality-a"
    assert step.trailer == "Step6-7-Quality-A"
    assert step.stage_env == "STEP6_7_QUALITY_A_STAGE"
    assert step.pipeline[:4] == [
        "baseline",
        "baseline-tidy",
        "baseline-includes",
        "r1-audit",
    ]
    assert step.pipeline[-2:] == ["r2-sanitize", "report"]
    assert len(step.pipeline) == 28
    assert step.sanitizers == ["thread", "address"]
    assert len(step.preflight_items) == 6
    assert step.repairs["r1-sanitize"] == [
        "r1-fix-repair",
        "r1-check",
        "r1-tidy-gate",
        "r1-includes-gate",
        "r1-sanitize",
    ]

    accounts = {
        kind: step.kinds[kind].get("account", step.kinds[kind]["tool"])
        for kind in (
            "r1-audit",
            "r1-defect",
            "r1-fix",
            "r1-static",
            "r1-fix-repair",
            "r1-static-repair",
            "r2-audit",
            "r2-defect",
            "r2-fix",
            "r2-static",
            "r2-fix-repair",
            "r2-static-repair",
        )
    }
    assert accounts == {
        "r1-audit": "gemini",
        "r1-defect": "work",
        "r1-fix": "work",
        "r1-static": "personal",
        "r1-fix-repair": "work",
        "r1-static-repair": "personal",
        "r2-audit": "codex",
        "r2-defect": "gemini",
        "r2-fix": "gemini",
        "r2-static": "work",
        "r2-fix-repair": "gemini",
        "r2-static-repair": "work",
    }

    assert cfg.comment_target == pytest.approx(0.35)
    assert cfg.build_model is True
    assert cfg.baseline_statics is True
    assert cfg.partial_files == []
    assert cfg.forbidden_header_symbols == ()
    assert cfg.no_ros_library == "venimapping_camera_acquisition"
    assert cfg.consumer_project == "src/venimapping_camera/test/installed_consumer"
    assert cfg.runtime_target == "test_acquisition_controller"
    assert cfg.runtime_limit_s == pytest.approx(30.0)
    assert cfg.layout_tests == (
        "test_acquisition_controller",
        "test_acquisition_controller_stress",
    )
    assert cfg.layout_test_private_src == cfg.layout_tests
    assert cfg.source_checks == {"Q1", "Q7", "Q9", "Q10", "Q11", "Q12", "Q13", "Q17"}
    assert "Q14" not in cfg.source_checks and "Q16" not in cfg.source_checks
    assert cfg.baseline_checks == ("Q5", "Q6", "Q10", "Q14", "Q16", "Q17")
    check_ids = [cid for cid, _, _ in cfg.checks]
    assert check_ids.index("Q6") < check_ids.index("Q16")
    assert "Q17" in check_ids
    assert set(cfg.interface) == {
        "src/venimapping_camera/include/venimapping_camera/acquisition_controller.hpp",
        "src/venimapping_camera/src/acquisition_support/controller_test_access.hpp",
    }
    assert cfg.design_private == {
        "venimapping::camera::Feed::Feed",
        "venimapping::camera::AcquisitionController::Impl",
        "venimapping::camera::AcquisitionController::AcquisitionController",
    }
    assert "cmake" not in cfg.categories and "cmake" not in cfg.reduction_categories


# --- Pass B configuration and pipeline ----------------------------------------


def test_pass_b_config_pipeline_rotation_and_pins(monkeypatch) -> None:
    cfg = PASS_B.CONFIG
    monkeypatch.setattr(sys, "path", list(sys.path))
    monkeypatch.delitem(sys.modules, "step", raising=False)
    step = stepconfig.load(PASS_B_DIR)
    settings = load_settings(PASS_B_DIR)

    check_runner_pins(step, settings)
    assert step.name == "Step 6-7 quality (Pass B: tests)"
    assert step.scope == "step6-7-quality-b"
    assert step.trailer == "Step6-7-Quality-B"
    assert step.stage_env == "STEP6_7_QUALITY_B_STAGE"
    assert len(step.pipeline) == 28
    assert step.pipeline[-2:] == ["r2-sanitize", "report"]
    assert step.sanitizers == ["thread", "address"]
    assert len(step.preflight_items) == 6
    preflight_names = [getattr(item, "func", item).__name__ for item in step.preflight_items]
    assert "model_item" not in preflight_names
    assert "strength_item" in preflight_names

    accounts = {
        kind: step.kinds[kind].get("account", step.kinds[kind]["tool"])
        for kind in (
            "r1-audit",
            "r1-defect",
            "r1-fix",
            "r1-static",
            "r1-fix-repair",
            "r1-static-repair",
            "r2-audit",
            "r2-defect",
            "r2-fix",
            "r2-static",
            "r2-fix-repair",
            "r2-static-repair",
        )
    }
    assert accounts == {
        "r1-audit": "codex",
        "r1-defect": "personal",
        "r1-fix": "personal",
        "r1-static": "work",
        "r1-fix-repair": "personal",
        "r1-static-repair": "work",
        "r2-audit": "gemini",
        "r2-defect": "codex",
        "r2-fix": "codex",
        "r2-static": "personal",
        "r2-fix-repair": "codex",
        "r2-static-repair": "personal",
    }

    assert cfg.comment_target == pytest.approx(0.35)
    assert cfg.build_model is False
    assert cfg.baseline_statics is True
    assert cfg.partial_files == []
    assert cfg.strength_helper_aware is True
    assert cfg.strength_namespace == "venimapping::camera::test_support"
    assert len(cfg.strength_files) == 5
    assert len(cfg.strength_support_files) == 2
    assert len(checks.frozen_constant_names(cfg)) == 41
    assert cfg.runtime_target == "test_acquisition_controller"
    assert cfg.runtime_limit_s == pytest.approx(30.0)
    assert cfg.source_checks == {"Q1", "Q7", "Q8", "Q11", "Q12", "Q13"}
    assert cfg.baseline_checks == ("Q5", "Q6", "Q14", "Q16")
    check_ids = [cid for cid, _, _ in cfg.checks]
    assert check_ids.index("Q6") < check_ids.index("Q16")
    assert "cmake" not in cfg.categories and "cmake" not in cfg.reduction_categories
    # Pass B Q7 freezes both fakes and controller headers; support header stays unfrozen.
    assert set(cfg.interface) == {
        "src/venimapping_camera/test/fakes/fake_frame_source.hpp",
        "src/venimapping_camera/test/fakes/fake_camera_gateway.hpp",
        "src/venimapping_camera/include/venimapping_camera/acquisition_controller.hpp",
        "src/venimapping_camera/src/acquisition_support/controller_test_access.hpp",
    }
    assert "src/venimapping_camera/test/controller_test_support.hpp" not in cfg.interface
    gw_rules = cfg.interface["src/venimapping_camera/test/fakes/fake_camera_gateway.hpp"]
    assert isinstance(gw_rules, dict) and len(gw_rules) == 12


# --- Shared invariants across Pass A and Pass B -------------------------------


def test_pass_a_and_pass_b_scopes_cases_and_settings_invariants() -> None:
    cfg_a, cfg_b = PASS_A.CONFIG, PASS_B.CONFIG
    set_a, set_b = load_settings(PASS_A_DIR), load_settings(PASS_B_DIR)

    assert len(cfg_a.files) == 9 and cfg_a.files == cfg_a.new_files
    assert len(cfg_b.files) == 6 and cfg_b.files == cfg_b.new_files
    assert set(cfg_a.files).isdisjoint(set(cfg_b.files))
    assert "src/venimapping_camera/src/acquisition_support/stream_session_helpers.hpp" in cfg_a.files
    assert "src/venimapping_camera/src/acquisition_support/stream_start.cpp" in cfg_a.files
    assert "src/venimapping_camera/src/acquisition_support/stream_recovery.cpp" in cfg_a.files

    for rel in [*cfg_a.files, *cfg_b.files]:
        assert (ROOT / rel).is_file(), f"missing in-scope file {rel}"

    # Read-only files must appear in neither pass.
    excluded = {
        "src/venimapping_camera/CMakeLists.txt",
        "src/venimapping_camera/src/acquisition_support/control_block.hpp",
        "src/venimapping_camera/src/acquisition_support/control_block.cpp",
        "src/venimapping_camera/src/acquisition_support/profile_readback.hpp",
        "src/venimapping_camera/src/acquisition_support/profile_readback.cpp",
        "src/venimapping_camera/src/acquisition_support/controller_test_access.hpp",
        "src/venimapping_camera/src/acquisition_support/stream_formats.hpp",
        "src/venimapping_camera/test/fakes/fake_camera_gateway.hpp",
        "src/venimapping_camera/test/fakes/fake_camera_gateway.cpp",
        "src/venimapping_camera/test/fakes/fake_frame_source.hpp",
        "src/venimapping_camera/test/fakes/fake_frame_source.cpp",
        "src/venimapping_camera/test/fakes/test_clock.hpp",
        "src/venimapping_camera/test/fakes/test_clock.cpp",
        "src/venimapping_camera/test/controller_start_sequence_test.cpp",
        "src/venimapping_camera/test/installed_consumer/CMakeLists.txt",
        "src/venimapping_camera/test/installed_consumer/main.cpp",
    }
    assert excluded.isdisjoint(set(cfg_a.files) | set(cfg_b.files))

    # Both passes verify all 6 targets and all 109 cases, with exact 59 controller cases.
    for cfg in (cfg_a, cfg_b):
        assert len(cfg.cases) == 6
        assert sum(len(v) for v in cfg.cases.values()) == 109
        assert len(cfg.cases["test_acquisition_controller"]) == 59
        assert len(cfg.cases["test_acquisition_controller_stress"]) == 22
        assert "Controller.Linger" in cfg.cases["test_acquisition_controller"]
        assert "Controller.ExpiredDuringMatch" in cfg.cases["test_acquisition_controller"]
        assert "ControllerStress.SilenceThresholdScaling" in cfg.cases["test_acquisition_controller_stress"]
        assert "ControllerStress.RecoveryLingerShutdownRace" in cfg.cases["test_acquisition_controller_stress"]
        assert cfg.exact_targets == ("test_acquisition_controller",)
        assert cfg.repeat_targets == (
            "test_acquisition_controller",
            "test_acquisition_controller_stress",
        )
        assert cfg.sanitize_targets == [
            "test_acquisition_controller",
            "test_acquisition_controller_stress",
        ]
        assert len(cfg.sanitize_cases) == 81
        assert cfg.sanitize_env == {
            "thread": {
                "TSAN_OPTIONS": "detect_deadlocks=1:second_deadlock_stack=1:halt_on_error=1",
            },
            "address": {
                "ASAN_OPTIONS": "detect_leaks=1:strict_string_checks=1",
            },
        }
        assert cfg.suites == [
            "AcquisitionError",
            "ImageFrame",
            "Fanout",
            "Adapter",
            "Controller",
            "ControllerStress",
        ]

    # Pinned models, sanitizer prefix, and test_env match settled decisions.
    for settings in (set_a, set_b):
        assert settings["branch"] == "feat/image-acquisition-step-6-7-quality"
        assert settings["claude"]["model"] == "claude-opus-5-5"
        assert settings["claude"]["timeout_s"] == 3600
        assert settings["codex"]["model"] == "gpt-6.3-astra"
        assert settings["codex"]["reasoning_effort"] == "high"
        assert settings["codex"]["timeout_s"] == 3600
        assert settings["gemini"]["command"] == ["agy"]
        assert settings["gemini"]["model"] == "gemini-4-neon-xhigh"
        assert settings["gemini"]["timeout_s"] == 3600
        assert settings["sanitize"]["prefix"] == ["setarch", "x86_64", "-R"]
        assert settings["max_sanitize_repairs"] == 2
        assert settings["output_retries"] == 1
        assert settings["test_repeat_runs"] == 5
        assert settings["test_env"] == {
            "ROS_DOMAIN_ID": "42",
            "ROS_AUTOMATIC_DISCOVERY_RANGE": "LOCALHOST",
        }
    assert set_a["run_dir"].endswith("venimapping-image-acq-step-6-7-quality-a-run")
    assert set_b["run_dir"].endswith("venimapping-image-acq-step-6-7-quality-b-run")


def test_prompts_state_required_step6_7_conditions() -> None:
    pass_a_audit = (PASS_A_DIR / "prompts" / "audit.md").read_text()
    for fn in (
        "`validate` (13)",
        "`StreamSession::run_due_work` (13)",
        "`StreamSession::serve` (12)",
        "`take_fresh` (11)",
        "`StreamSession::run_poll` (10)",
    ):
        assert fn in pass_a_audit
    assert "not required targets" in pass_a_audit
    assert "concurrency invariant" in pass_a_audit

    pass_b_audit = (PASS_B_DIR / "prompts" / "audit.md").read_text()
    assert "out of scope" in pass_b_audit
    for name in (
        "kFrameAfterDeadlineInject",
        "kExpiredMatchLastPoll",
        "kExpiredMatchQuietTime",
        "kStopOutsideBlock",
        "kWedgeNextPoll",
        "kTwoPollPeriods",
        "kLiveWedgeTime",
        "kStallQuietTime",
        "kLingerDuration",
        "kLingerImageDelay",
        "kNoStopWindow",
    ):
        assert name in pass_b_audit
    for large in (
        "controller_recovery_test.cpp",
        "controller_lifecycle_test.cpp",
        "acquisition_controller_stress_test.cpp",
    ):
        assert large in pass_b_audit


@pytest.mark.parametrize("step_dir", [PASS_A_DIR, PASS_B_DIR])
def test_prompts_state_exact_records_minimums_and_content_rule(step_dir: Path) -> None:
    audit_text = " ".join((step_dir / "prompts" / "audit.md").read_text().split())
    for key, least in records.MIN_TEXT.items():
        assert f"`{key}` at least {least} characters" in audit_text, (
            step_dir.name,
            key,
            least,
        )
    for key in ("buys", "constraint", "scenario"):
        least = records.MIN_REQUIRED[key]
        assert f"`{key}` at least {least} characters" in audit_text, (
            step_dir.name,
            key,
            least,
        )
    assert f"at least {records.MIN_REDUCTION_BUYS} characters" in audit_text
    assert "`evidence` at least 20 characters" in audit_text
    assert "`text` at least 20 characters" in audit_text
    assert "`detail` at least 10 characters" in audit_text
    assert "not only by line numbers" in audit_text

    fix_text = " ".join((step_dir / "prompts" / "fix.md").read_text().split())
    assert f"`reason` at least {records.MIN_REASON} characters" in fix_text
    assert f"`check` at least {records.MIN_REQUIRED['check']} characters" in fix_text


@pytest.mark.parametrize(("step_dir", "step_mod"), [(PASS_A_DIR, PASS_A), (PASS_B_DIR, PASS_B)])
def test_all_prompts_render_cleanly_without_unresolved_placeholders(
    step_dir: Path, step_mod
) -> None:
    step = step_mod.STEP
    for kind_name, kind in step.kinds.items():
        if kind["tool"] == "harness":
            continue
        values = {
            "O": step.out,
            "H": step.folder,
            "DESIGN": step.design,
            "id": kind_name,
            "base": "96ca110",
            "worktree": str(ROOT),
            "failed": "r1-check-1",
            "detail": "sample detail",
            "logs": f"{step.out}/checks/r1-check-1-a1",
            **kind.get("values", {}),
        }
        values.update(
            {
                f"shared_{path.stem}": fill(path.read_text(), values).rstrip("\n")
                for path in sorted(SHARED_PROMPTS.glob("*.md"))
            }
        )
        for prompt_name in ("common.md", kind["prompt"]):
            rendered = fill((step_dir / "prompts" / prompt_name).read_text(), values)
            assert rendered.strip()
            for token in (
                "{DESIGN}",
                "{worktree}",
                "{O}",
                "{R}",
                "{round}",
                "{focus}",
                "{reference_density}",
                "{shared_writing}",
                "{shared_finishing}",
            ):
                assert token not in rendered, (step_dir.name, kind_name, prompt_name, token)
