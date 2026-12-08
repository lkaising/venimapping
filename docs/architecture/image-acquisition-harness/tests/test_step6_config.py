# ------------------------------------------------------------------------------
#  Filename: test_step6_config.py
#
#  Purpose:  Verifies the step 6 implementation runner configuration, settings
#            model pins, 12-file write scope, 3 blind reviewers, static-gate
#            repair cascades, CMake single-comment rule, and case counts.
#
#  Usage:    PYTHONDONTWRITEBYTECODE=1 python3 -m pytest -p no:cacheprovider
#            docs/architecture/image-acquisition-harness/tests
#
#  Copyright (C) 2026 Logan Kaising.  All rights reserved.
# ------------------------------------------------------------------------------

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

sys.dont_write_bytecode = True

ROOT = Path(__file__).resolve().parents[1]
ARCH = ROOT.parent
STEP6_DIR = ARCH / "image-acquisition-step-6"


def load_step6():
    """Loads step6 modules cleanly without leaving step-6 on sys.path."""
    saved_path = list(sys.path)
    saved_mods = {
        name: sys.modules.pop(name)
        for name in ("step", "checks", "report")
        if name in sys.modules
    }
    sys.path.insert(0, str(ROOT))
    sys.path.insert(0, str(STEP6_DIR))
    try:
        spec = importlib.util.spec_from_file_location("step", STEP6_DIR / "step.py")
        module = importlib.util.module_from_spec(spec)
        sys.modules["step"] = module
        spec.loader.exec_module(module)
        return module, sys.modules["checks"], sys.modules["report"]
    finally:
        for name in ("step", "checks", "report"):
            sys.modules.pop(name, None)
        sys.modules.update(saved_mods)
        sys.path[:] = saved_path


def test_step6_settings_model_pins_and_limits():
    settings = json.loads((STEP6_DIR / "settings.json").read_text())
    assert settings["branch"] == "feat/image-acquisition-step-6"
    assert settings["claude"]["model"] == "claude-opus-5-5"
    assert settings["claude"]["timeout_s"] == 3600
    assert settings["codex"]["model"] == "gpt-6.2-astra"
    assert settings["codex"]["reasoning_effort"] == "high"
    assert settings["gemini"]["command"] == ["agy"]
    assert settings["gemini"]["model"] == "gemini-4-neon-xhigh"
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


def test_step6_pipeline_reviews_and_repair_cascades():
    step_mod, checks_mod, _ = load_step6()
    step = step_mod.STEP

    assert step.name == "Step 6"
    assert step.scope == "step6"
    assert step.trailer == "Step6"
    assert step.stage_env == "STEP6_STAGE"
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
    assert step.kinds["implement"]["timeout_s"] == 3600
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
    assert all("test/fakes/" not in p for p in checks_mod.FILES)
    assert all("installed_consumer" not in p for p in checks_mod.FILES)
    assert len(checks_mod.CONTROLLER_CASES) == 43
    assert len(checks_mod.STRESS_CASES) == 20
    assert "ControllerStress.GetImageShutdownDestroyRace" in checks_mod.STRESS_CASES
    assert sum(len(v) for v in checks_mod.CASES.values()) == 91
    assert checks_mod.SANITIZER_ENV["thread"]["TSAN_OPTIONS"] == (
        "detect_deadlocks=1:second_deadlock_stack=1:halt_on_error=1"
    )
    assert checks_mod.SANITIZER_ENV["address"]["ASAN_OPTIONS"] == (
        "detect_leaks=1:strict_string_checks=1"
    )


def test_step6_prompts_are_blind_and_forbid_web_search():
    prompts = STEP6_DIR / "prompts"
    common = (prompts / "common.md").read_text()
    review = (prompts / "review.md").read_text()
    fix = (prompts / "fix.md").read_text()
    implement = (prompts / "implement.md").read_text()

    assert "web search" in common.lower()
    assert "now >= deadline" in implement
    assert "ceil" in implement
    assert "ControllerStress.GetImageShutdownDestroyRace" in implement
    for other in ("review-codex", "review-claude", "review-gemini"):
        assert other not in review
        assert other in fix


def test_step6_cmake_rule_allows_only_removing_33_from_comment():
    _, checks_mod, _ = load_step6()
    base = (
        "if(BUILD_TESTING)\n"
        "  # Sanitizers slow both suites. Keep stress cases separate from the 33 design cases.\n"
        "  ament_add_gtest(test_acquisition_controller\n"
        "    TIMEOUT 300)\n"
        "endif()\n"
    )
    good = base.replace("from the 33 design cases.", "from the design cases.")
    bad_timeout = base.replace("TIMEOUT 300)", "TIMEOUT 600)")
    bad_extra = base + "# extra\n"

    assert checks_mod.cmake_step6_problems(base, base) == []
    assert checks_mod.cmake_step6_problems(base, good) == []
    assert checks_mod.cmake_step6_problems(base, bad_timeout) != []
    assert checks_mod.cmake_step6_problems(base, bad_extra) != []


@pytest.mark.parametrize(
    "step5_dir",
    [
        "image-acquisition-step-5",
        "image-acquisition-step-5-quality-a",
        "image-acquisition-step-5-quality-b",
    ],
)
def test_step5_settings_not_modified_with_gemini_xhigh(step5_dir: str):
    settings = json.loads((ARCH / step5_dir / "settings.json").read_text())
    assert settings.get("gemini", {}).get("model") != "gemini-4-neon-xhigh"
    assert settings["claude"]["model"] is None
