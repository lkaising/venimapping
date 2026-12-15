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
import subprocess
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
    assert "ControllerStress.EmptyFeedAndBadOptions" in implement
    assert "0ms" in implement and "-5ms" in implement
    assert "ControllerStress.EmptyFeedAndBadOptions" in review
    assert "0ms" in review and "-5ms" in review
    assert "Error::invalid_argument" not in implement
    assert "invalid_argument" not in review
    assert "No sanitizer detection" not in review
    for other in ("review-codex", "review-claude", "review-gemini"):
        assert other not in review
        assert other in fix


def test_step6_chaos_get_image_check():
    _, checks_mod, _ = load_step6()
    repo_root = ARCH.parents[1]

    def show_commit(commit: str, rel: str) -> str:
        return subprocess.check_output(
            ["git", "show", f"{commit}:{rel}"], cwd=repo_root, text=True
        )

    real_stress = show_commit("156f9de", checks_mod.STRESS_TEST)
    real_support_hpp = show_commit("156f9de", checks_mod.TEST_SUPPORT_HPP)
    real_support_cpp = show_commit("156f9de", checks_mod.TEST_SUPPORT_CPP)

    # Pin to Step 6 completion commit 75996ec so later steps editing RandomizedChaos
    # do not break this test.
    assert (
        checks_mod.chaos_get_image_problems(
            show_commit("75996ec", checks_mod.STRESS_TEST),
            show_commit("75996ec", checks_mod.TEST_SUPPORT_HPP),
            show_commit("75996ec", checks_mod.TEST_SUPPORT_CPP),
        )
        == []
    )

    # Step 5 stress file has no get_image call in RandomizedChaos.
    assert checks_mod.chaos_get_image_problems(
        real_stress, real_support_hpp, real_support_cpp
    ) != []

    # A get_image call only in another test (e.g. GetImageShutdownDestroyRace) must fail.
    only_other_test = real_stress.replace(
        "}  // namespace\n",
        "\nTEST(ControllerStress, GetImageShutdownDestroyRace)\n{\n"
        "  Rig rig;\n"
        "  static_cast<void>(rig.controller->get_image(GetImageOptions{}));\n"
        "}\n\n}  // namespace\n",
        1,
    )
    assert checks_mod.chaos_get_image_problems(
        only_other_test, real_support_hpp, real_support_cpp
    ) != []

    # A comment or string literal mentioning get_image inside RandomizedChaos must fail.
    only_comment = real_stress.replace(
        "ASSERT_NO_FATAL_FAILURE(run_chaos_round(index));",
        "// round.rig.controller->get_image(GetImageOptions{});\n"
        '    const char* s = "controller->get_image()";\n'
        "    static_cast<void>(s);\n"
        "    ASSERT_NO_FATAL_FAILURE(run_chaos_round(index));",
        1,
    )
    assert checks_mod.chaos_get_image_problems(only_comment) != []

    # An unreferenced dead helper calling get_image must fail.
    dead_helper = real_stress.replace(
        "void run_chaos_round(int index)",
        "void unused_helper(ChaosRound& r) { static_cast<void>(r.rig.controller->get_image({})); }\n\n"
        "void run_chaos_round(int index)",
        1,
    )
    assert checks_mod.chaos_get_image_problems(dead_helper) != []

    # A get_image call inside churn_feeds (spawned by run_chaos_round) must pass.
    via_churn = real_stress.replace(
        "open_chaos_feed(round, slot, random, closed_before);",
        "open_chaos_feed(round, slot, random, closed_before);\n"
        "        static_cast<void>(round.rig.controller->get_image(GetImageOptions{}));",
        1,
    )
    assert checks_mod.chaos_get_image_problems(via_churn) == []

    # A new thread helper spawned by run_chaos_round calling get_image must pass.
    via_new_thread = real_stress.replace(
        "void run_chaos_round(int index)",
        "void churn_get_image(const std::stop_token& stop, ChaosRound& round) {\n"
        "  while (!stop.stop_requested()) {\n"
        "    static_cast<void>(round.rig.controller->get_image(GetImageOptions{}));\n"
        "  }\n"
        "}\n\n"
        "void run_chaos_round(int index)",
        1,
    ).replace(
        "users.emplace_back(watch_status, std::ref(round));",
        "users.emplace_back(churn_get_image, std::ref(round));\n"
        "    users.emplace_back(watch_status, std::ref(round));",
        1,
    )
    assert checks_mod.chaos_get_image_problems(via_new_thread) == []

    # Calling Rig::get_image(...) with a brace-init default argument in support files must pass,
    # while a stub Rig::get_image(...) that does not call controller->get_image must fail.
    via_rig_helper = real_stress.replace(
        "open_chaos_feed(round, slot, random, closed_before);",
        "open_chaos_feed(round, slot, random, closed_before);\n"
        "        static_cast<void>(round.rig.get_image());",
        1,
    )
    support_hpp_with_rig = real_support_hpp.replace(
        "[[nodiscard]] Expected<Feed> open(const FeedOptions& options = FeedOptions{}) const;",
        "[[nodiscard]] Expected<Feed> open(const FeedOptions& options = FeedOptions{}) const;\n"
        "  [[nodiscard]] Expected<ImageFrame> get_image("
        "const GetImageOptions& options = GetImageOptions{}) const;",
        1,
    )
    support_cpp_real = real_support_cpp + (
        "\nExpected<ImageFrame> Rig::get_image(const GetImageOptions& options) const\n"
        "{\n"
        "  return controller->get_image(options);\n"
        "}\n"
    )
    support_cpp_fake = real_support_cpp + (
        "\nExpected<ImageFrame> Rig::get_image(const GetImageOptions&) const\n"
        "{\n"
        "  return std::unexpected(fake_gateway_timeout());\n"
        "}\n"
    )
    assert (
        checks_mod.chaos_get_image_problems(
            via_rig_helper, support_hpp_with_rig, support_cpp_real
        )
        == []
    )
    assert (
        checks_mod.chaos_get_image_problems(
            via_rig_helper, support_hpp_with_rig, support_cpp_fake
        )
        != []
    )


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
