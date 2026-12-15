# ------------------------------------------------------------------------------
#  Filename: test_step8_harness.py
#
#  Purpose:  Unit and contract tests for the Step 8 harness, shared core
#            extensions, camera safety helpers, real ament-prefixed XML
#            normalization, CMake bracket-comment defense, Part A Step 11 exact
#            Decimal boundaries, all 5 probe JSON validators, integer-ns RTT
#            Step 9a trigger, disposition closure, rendered prompts, and STE
#            prose rules.
#
#  Copyright (C) 2026 Logan Kaising.  All rights reserved.
# ------------------------------------------------------------------------------

from __future__ import annotations

import importlib.util
import json
import os
import re
import stat
import subprocess
import sys
import time
from pathlib import Path

import pytest

HARNESS_DIR = Path(__file__).resolve().parents[1]
STEP8_DIR = HARNESS_DIR.parent / "image-acquisition-step-8"
REPO_ROOT = HARNESS_DIR.parents[2]
sys.path.insert(0, str(HARNESS_DIR))
sys.path.insert(0, str(STEP8_DIR))

from camera import rig, vmbc_readonly  # noqa: E402
from core import runner as core_runner  # noqa: E402
from core import stepconfig  # noqa: E402
import checks  # noqa: E402
import report  # noqa: E402
import step as step8  # noqa: E402


# --- Fixture builders ---------------------------------------------------------


def _make_window(
    start_ns: int = 1_000_000_000_000,
    duration_s: float = 30.0,
    frames: int = 900,
    evictions: int = 0,
    target_rate_hz: float | None = None,
) -> dict:
    end_ns = start_ns + int(round(duration_s * 1e9))
    # Real FrameFanout::push_frame increments frames_delivered on every push,
    # including frames later evicted or cleared, so received == frames.
    received = frames
    w = {
        "start_steady_ns": start_ns,
        "end_steady_ns": end_ns,
        "source_stats_start": {
            "frames_received": 5,
            "frames_admitted": 5,
            "discarded_layout": 0,
            "discarded_stamp_basis": 0,
            "discarded_admission": 0,
            "transport_lost": 0,
            "callback_ns_max": 10_000,
            "callback_ns_total": 50_000,
        },
        "source_stats_end": {
            "frames_received": 5 + received,
            "frames_admitted": 5 + received,
            "discarded_layout": 0,
            "discarded_stamp_basis": 0,
            "discarded_admission": 0,
            "transport_lost": 0,
            "callback_ns_max": 50_000,
            "callback_ns_total": 50_000 + received * 20_000,
        },
        "sub_stats_end": {
            "frames_delivered": frames,
            "queue_evictions": evictions,
            "frames_cleared": 0,
        },
        "match_time_ms": 12.0,
        "in_start_match_wait_ms": 0.5,
    }
    if target_rate_hz is not None:
        w["target_rate_hz"] = target_rate_hz
    return w


def _valid_bringup(attempt_id: str = "a1") -> dict:
    now_ns = time.time_ns()
    return {
        "schema_version": 1,
        "mode": "bringup",
        "attempt_id": attempt_id,
        "passed": True,
        "error": "",
        "error_kind": "",
        "part_b_steps": [
            {"step": i, "name": f"step_{i}", "passed": True, "detail": "ok"}
            for i in range(1, 10)
        ],
        "driver_use_ros_time": True,
        "driver_settings_file": "/opt/install/venimapping_bringup/share/venimapping_bringup/config/camera_settings.xml",
        "driver_settings_file_exists": True,
        "driver_enable_pub_plugins": ["image_transport/raw"],
        "image_raw_publisher_count": 1,
        "namespace_topics": ["/vimbax_camera/camera_info", "/vimbax_camera/image_raw"],
        "status_before_open_streaming": False,
        "readback_profile": {
            "pixel_format": "Mono8",
            "width": 1296,
            "height": 1032,
            "trigger_selector": "FrameStart",
            "trigger_mode": "Off",
            "exposure_time": 4999.455,
            "acquisition_frame_rate_enable": True,
            "acquisition_frame_rate": 30.0,
        },
        "corrective_writes": 0,
        "feed_open_ok": True,
        "first_frame_ok": True,
        "stream_start_steady_ns": 1_000_000_000_000,
        "first_frame_steady_ns": 1_000_180_000_000,
        "first_frame": {
            "width": 1296,
            "height": 1032,
            "pixel_format": "Mono8",
            "byte_size": 1296 * 1032,
            "receive_seq": 1,
            "stamp_basis": "ros_time",
            "host_stamp_ns": now_ns - 3_000_000,
            "receipt_realtime_ns": now_ns,
        },
        "match_time_ms": 10.5,
        "in_start_match_wait_ms": 0.2,
        "callback_max_us": 45.0,
        "clean_shutdown_ok": True,
        "status_after_close_streaming": False,
    }


def _valid_feed(attempt_id: str = "a1") -> dict:
    return {
        "schema_version": 1,
        "mode": "feed",
        "attempt_id": attempt_id,
        "passed": True,
        "error": "",
        "error_kind": "",
        **_make_window(duration_s=30.0, frames=900),
        "clean_shutdown_ok": True,
        "status_after_close_streaming": False,
    }


def _valid_load(attempt_id: str = "a1") -> dict:
    high = _make_window(
        start_ns=2_000_000_000_000,
        duration_s=30.0,
        frames=2091,
        evictions=0,
        target_rate_hz=69.71556,
    )
    rec = _make_window(
        start_ns=high["end_steady_ns"] + 500_000_000,
        duration_s=10.0,
        frames=300,
        evictions=0,
        target_rate_hz=30.0,
    )
    return {
        "schema_version": 1,
        "mode": "load",
        "attempt_id": attempt_id,
        "passed": True,
        "error": "",
        "error_kind": "",
        "high_rate": high,
        "recovery_30hz": rec,
        "restored_rate_hz": 30.0,
        "clean_shutdown_ok": True,
        "status_after_close_streaming": False,
    }


def _valid_get_image(attempt_id: str = "a1") -> dict:
    t = 4_000_000_000_000
    seq = 0
    cold = []
    for i in range(10):
        dur = 250_000_000
        before = seq
        seq = before + 1
        cold.append(
            {
                "index": i,
                "state_before": "kIdle",
                "state_after": "kIdle",
                "request_start_ns": t,
                "request_end_ns": t + dur,
                "frames_received_before": before,
                "receive_seq": seq,
                "width": 1296,
                "height": 1032,
                "pixel_format": "Mono8",
            }
        )
        t += dur + 2_000_000_000
    warm = []
    seq += 5
    for i in range(10):
        dur = 20_000_000
        before = seq
        seq = before + 1
        warm.append(
            {
                "index": i,
                "state_before": "kStreaming",
                "feed_open": True,
                "request_start_ns": t,
                "request_end_ns": t + dur,
                "frames_received_before": before,
                "receive_seq": seq,
                "width": 1296,
                "height": 1032,
                "pixel_format": "Mono8",
            }
        )
        t += dur + 35_000_000
    return {
        "schema_version": 1,
        "mode": "get_image",
        "attempt_id": attempt_id,
        "passed": True,
        "error": "",
        "error_kind": "",
        "cold_calls": cold,
        "warm_calls": warm,
        "clean_shutdown_ok": True,
        "status_after_close_streaming": False,
    }


def _valid_rtt(
    attempt_id: str = "a1",
    stopped_dur_ns: int = 3_002_000,
    streaming_dur_ns: int = 4_002_000,
) -> dict:
    t = 5_000_000_000_000
    stopped = []
    for _ in range(50):
        stopped.append({"start_ns": t, "end_ns": t + stopped_dur_ns, "value": "Mono8"})
        t += stopped_dur_ns + 1_000_000
    win_start = t + 100_000_000
    t = win_start + 50_000_000
    streaming = []
    for _ in range(50):
        streaming.append({"start_ns": t, "end_ns": t + streaming_dur_ns, "value": "Mono8"})
        t += streaming_dur_ns + 50_000_000
    win_end = t + 50_000_000
    frames = int(round(69.7 * (win_end - win_start) / 1e9))
    return {
        "schema_version": 1,
        "mode": "rtt",
        "attempt_id": attempt_id,
        "passed": True,
        "error": "",
        "error_kind": "",
        "stopped_streaming": False,
        "stopped_frames_received": 0,
        "stopped_calls": stopped,
        "streaming_window_start_ns": win_start,
        "streaming_window_end_ns": win_end,
        "streaming_frames_received": frames,
        "streaming_calls": streaming,
        "restored_rate_hz": 30.0,
        "clean_shutdown_ok": True,
        "status_after_close_streaming": False,
    }


# --- 1. Step 8 config, prompts, STE prose, and real ament XML -----------------


def test_step8_settings_and_config() -> None:
    loaded = stepconfig.load(STEP8_DIR)
    assert loaded.name == "Step 8"
    assert loaded.scope == "step8"
    assert loaded.trailer == "Step8"
    assert step8.IMPLEMENT_TIMEOUT_S == 5400
    assert loaded.kinds["implement"]["tool"] == "codex"
    assert loaded.kinds["implement"]["timeout_s"] == 5400
    assert loaded.kinds["fix"]["tool"] == "claude"
    assert loaded.kinds["verify-review"]["tool"] == "codex"
    assert loaded.kinds["verify-fix"]["tool"] == "claude"
    assert checks.FILES == [
        "src/venimapping_camera/probes/camera_feed_probe.cpp",
        "src/venimapping_camera/CMakeLists.txt",
    ]
    assert checks.LIMITS["load_rate_hz"] == 69.71556
    assert checks.LIMITS["load_duration_s"] == 30.0
    assert checks.LIMITS["load_rate_min_hz"] == 69.0
    assert checks.LIMITS["load_rate_max_hz"] == 70.5
    assert checks.LIMITS["load_recovery_duration_s"] == 10.0
    for rev in ("review-codex", "review-claude", "review-gemini"):
        assert loaded.kinds[rev].get("blind_review") is True
    assert "skip" not in loaded.kinds["verify-review"]
    for edit_kind in ("implement", "fix", "verify-fix", "repair", "hw-repair"):
        assert loaded.kinds[edit_kind].get("check_scope") is checks.check_scope_step8


def test_real_ament_prefixed_gtest_xml_passes(tmp_path: Path) -> None:
    xml_path = tmp_path / "test_acquisition_controller.gtest.xml"
    cases_xml = "\n".join(
        f'    <testcase classname="venimapping_camera.{c.split(".", 1)[0]}" '
        f'name="{c.split(".", 1)[1]}" status="run" result="completed" time="0.01" />'
        for c in checks.CONTROLLER_CASES
    )
    xml_path.write_text(
        f'<?xml version="1.0" encoding="UTF-8"?>\n'
        f'<testsuites tests="{len(checks.CONTROLLER_CASES)}" failures="0" errors="0" time="1.23">\n'
        f'  <testsuite name="Controller" tests="{len(checks.CONTROLLER_CASES)}">\n'
        f"{cases_xml}\n"
        f"  </testsuite>\n"
        f"</testsuites>\n",
        encoding="utf-8",
    )
    ok, detail, parsed = checks.verify_target_cases(xml_path, checks.CONTROLLER_CASES, exact=True)
    assert ok, detail
    assert len(parsed) == 59


def test_late_review_tool_selector_excludes_all_authors() -> None:
    for repair_tool in ("claude", "codex", "gemini"):
        chosen = step8.select_independent_late_reviewer(None, {}, repair_tool)
        assert chosen != repair_tool

    class _FakeRun:
        state = {"unreviewed_repair_tools": ["claude", "codex"], "last_verified_commit": "abc"}

    assert step8.select_independent_late_reviewer(_FakeRun(), {}, "codex") == "gemini"


def test_step8_prompts_render_cleanly_with_single_source_limits() -> None:
    shared_dir = HARNESS_DIR / "prompts"
    base_values = {
        "O": step8.OUT,
        "H": step8.HARNESS,
        "DESIGN": step8.DESIGN,
        "id": "stage-1",
        "base": "0" * 40,
        "worktree": "/tmp/fake-worktree",
        "snapshot_commit": "a" * 40,
        "diff_base": "b" * 40,
        "failed": "build-1",
        "logs": f"{step8.OUT}/colcon/build-1-a1",
        "detail": "sample failure",
        "repair_id": "repair-1",
        "repair_tool": "claude",
    }
    for kind_name, kind in step8.KINDS.items():
        if kind["tool"] == "harness":
            continue
        values = {**base_values, **kind.get("values", {})}
        for path in sorted(shared_dir.glob("*.md")):
            values[f"shared_{path.stem}"] = core_runner.fill(path.read_text(), values).rstrip("\n")
        rendered = "\n".join(
            core_runner.fill((STEP8_DIR / "prompts" / name).read_text(), values)
            for name in ("common.md", kind["prompt"])
        )
        stripped = re.sub(r"\$\{[A-Za-z0-9_]+\}", "", rendered)
        leftover = re.findall(r"\{[a-zA-Z_][a-zA-Z0-9_]*\}", stripped)
        assert not leftover, f"{kind_name} left unresolved placeholders: {leftover}"
        if kind_name == "implement":
            assert "feed_open" in rendered
            assert "FrameFeed" not in rendered
            assert "open_feed" not in rendered
            assert "69.71556" in rendered
            assert "discarded_layout" in rendered
            assert "discarded_boundary" not in rendered
            assert "AsyncParametersClient" in rendered
            assert "kThreadContractViolation" in rendered
            assert "FeedOptions{.capacity = 4}" in rendered
            assert "--ros-args -p mode:=feed" in rendered
            assert "dynamic_typing = true" in rendered
            assert "InvalidParameterTypeException" in rendered
            assert "200" in rendered
        elif kind_name == "review-codex":
            assert "ownership and lifetime" in rendered
            assert "load` Phase 1 and Phase 2" in rendered
        elif kind_name == "review-claude":
            assert "complete design coverage across all seven modes" in rendered
            assert "ROS parameter fallback" in rendered
            assert "InvalidParameterTypeException" in rendered
        elif kind_name == "review-gemini":
            assert "experimental validity" in rendered
            assert "FeedOptions{.capacity = 4}" in rendered
        elif kind_name == "verify-review":
            assert "FeedOptions{.capacity = 4}" in rendered
            assert "load` Phase 1 and Phase 2" in rendered
            assert "dynamic-typed `duration`" in rendered
        elif kind_name in ("fix", "verify-fix"):
            assert "12" in rendered and "25" in rendered
        elif kind_name in ("repair", "hw-repair"):
            assert "80" in rendered


def test_step8_prose_rules_ste_style() -> None:
    contraction_re = re.compile(
        r"\b(?:don't|can't|won't|doesn't|isn't|aren't|wasn't|weren't|it's|that's|"
        r"there's|shouldn't|couldn't|wouldn't|haven't|hasn't|hadn't|let's)\b",
        re.IGNORECASE,
    )
    docs = [STEP8_DIR / "plan.md", *sorted((STEP8_DIR / "prompts").glob("*.md"))]
    for path in docs:
        text = path.read_text(encoding="utf-8")
        assert "\u2014" not in text, f"em dash found in {path.name}"
        assert not contraction_re.search(text), f"contraction found in {path.name}"
        no_code = re.sub(r"`[^`]*`", "", text)
        assert ";" not in no_code, f"prose semicolon found in {path.name}"


# --- 2. Narrow CMake validator including bracket-comment defense --------------


def test_cmake_step8_validator_blocks_bracket_comments() -> None:
    base = subprocess.check_output(
        ["git", "show", f"d634f83:{checks.CMAKE}"],
        cwd=REPO_ROOT,
        text=True,
    )
    good_add = (
        "\nadd_executable(camera_feed_probe probes/camera_feed_probe.cpp)\n"
        "target_include_directories(camera_feed_probe PRIVATE src)\n"
        "target_link_libraries(camera_feed_probe PRIVATE\n"
        "  venimapping_camera_acquisition\n"
        "  venimapping_camera_vimbax_gateway\n"
        "  venimapping_camera_vimbax_frame_source\n"
        "  rclcpp::rclcpp)\n"
        "install(TARGETS camera_feed_probe DESTINATION lib/${PROJECT_NAME})\n"
    )
    ok, detail = checks.validate_cmake_diff(
        base, base.replace("ament_package()", good_add + "\nament_package()")
    )
    assert ok, detail

    # Bracket comment wrapping existing install line MUST FAIL!
    bracket_attack = base.replace(
        "install(TARGETS camera_gateway_probe DESTINATION lib/${PROJECT_NAME})",
        "#[[disabled\ninstall(TARGETS camera_gateway_probe DESTINATION lib/${PROJECT_NAME})\n#]]",
    ).replace("ament_package()", good_add + "\nament_package()")
    assert not checks.validate_cmake_diff(base, bracket_attack)[0]

    # Quoted source path and install destination remain valid.
    quoted_add = (
        '\nadd_executable(camera_feed_probe "probes/camera_feed_probe.cpp")\n'
        "target_link_libraries(camera_feed_probe PRIVATE venimapping_camera_acquisition)\n"
        'install(TARGETS camera_feed_probe DESTINATION "lib/${PROJECT_NAME}")\n'
    )
    ok_q, det_q = checks.validate_cmake_diff(
        base, base.replace("ament_package()", quoted_add + "\nament_package()")
    )
    assert ok_q, det_q

    # Adding find_package fails.
    bad_pkg = base.replace(
        "ament_package()",
        good_add + "\nfind_package(ament_index_cpp REQUIRED)\nament_package()",
    )
    assert not checks.validate_cmake_diff(base, bad_pkg)[0]


# --- 3. Part A Step 11 exact boundaries ---------------------------------------


def test_part_a_step11_boundaries() -> None:
    writes = checks.PART_A_WRITES
    profile = checks.PROFILE
    ok, _, d = checks.validate_part_a_step11(
        writes, {"ExposureTime": 10004.707, "AcquisitionFrameRate": 20.0}, profile, (True, 4.707)
    )
    assert ok and d["ExposureTime"]["rounding_used"] is True
    assert not checks.validate_part_a_step11(
        writes, {"ExposureTime": 10004.7074, "AcquisitionFrameRate": 20.0}, profile, (True, 4.707)
    )[0]
    for bad_inc in [(False, 5.0), (True, 0.0), (True, -4.707), (True, float("nan")), (True, float("inf")), None]:
        assert not checks.validate_part_a_step11(
            writes, {"ExposureTime": 10002.0, "AcquisitionFrameRate": 20.0}, profile, bad_inc
        )[0]
    assert not checks.validate_part_a_step11(
        writes, {"ExposureTime": 10000.0, "AcquisitionFrameRate": 20.002}, profile, (True, 5.0)
    )[0]
    assert not checks.validate_part_a_step11(
        [("ExposureTime", 4999.455), ("AcquisitionFrameRate", 20.0)],
        {"ExposureTime": 4999.455, "AcquisitionFrameRate": 20.0},
        profile,
        (True, 4.707),
    )[0]


# --- 4. Hardware probe JSON validators (hardened contracts) -------------------


def test_bringup_json_9_steps_and_anti_false_pass() -> None:
    ok, detail, _, _ = checks.validate_bringup_json(_valid_bringup("a1"), "a1")
    assert ok, detail

    # Contradictory passed=True with non-empty error MUST FAIL.
    c = _valid_bringup("a1")
    c["error"] = "hardware error"
    assert not checks.validate_bringup_json(c, "a1")[0]

    # Device stamp basis MUST FAIL.
    dev = _valid_bringup("a1")
    dev["first_frame"]["stamp_basis"] = "device"
    assert not checks.validate_bringup_json(dev, "a1")[0]

    # First frame >= 2000 ms MUST FAIL.
    slow = _valid_bringup("a1")
    slow["first_frame_steady_ns"] = slow["stream_start_steady_ns"] + 2_000_000_000
    assert not checks.validate_bringup_json(slow, "a1")[0]

    # Extra plugin subtopic MUST FAIL.
    sub = _valid_bringup("a1")
    sub["namespace_topics"].append("/vimbax_camera/image_raw/compressed")
    assert not checks.validate_bringup_json(sub, "a1")[0]

    # ROS ImageFrame::encoding() lowercase 'mono8' is accepted; 'mono16' fails.
    lower_fmt = _valid_bringup("a1")
    lower_fmt["first_frame"]["pixel_format"] = "mono8"
    assert checks.validate_bringup_json(lower_fmt, "a1")[0]
    wrong_fmt = _valid_bringup("a1")
    wrong_fmt["first_frame"]["pixel_format"] = "mono16"
    assert not checks.validate_bringup_json(wrong_fmt, "a1")[0]

    # Stamp skew > 1.0 s MUST FAIL.
    skew = _valid_bringup("a1")
    skew["first_frame"]["host_stamp_ns"] = skew["first_frame"]["receipt_realtime_ns"] - 1_500_000_000
    assert not checks.validate_bringup_json(skew, "a1")[0]


def test_feed_and_load_hardened_contracts() -> None:
    assert checks.validate_feed_json(_valid_feed("a1"), "a1")[0]

    # 99,999 received with 900 delivered and 0 discards MUST FAIL counter reconciliation!
    inflated = _valid_feed("a1")
    inflated["source_stats_end"]["frames_received"] = 100_004
    assert not checks.validate_feed_json(inflated, "a1")[0]

    # Match time > 5000 ms MUST FAIL!
    slow_match = _valid_feed("a1")
    slow_match["match_time_ms"] = 5001.0
    assert not checks.validate_feed_json(slow_match, "a1")[0]

    # Exact 1% eviction fails; 0.9% passes under real FrameFanout push-delivery
    # semantics (received == admitted == delivered even when evictions > 0).
    ev = _valid_feed("a1")
    ev["end_steady_ns"] = ev["start_steady_ns"] + int(33.33 * 1e9)
    ev["source_stats_end"]["frames_received"] = 5 + 1000
    ev["source_stats_end"]["frames_admitted"] = 5 + 1000
    ev["sub_stats_end"]["frames_delivered"] = 1000
    ev["sub_stats_end"]["queue_evictions"] = 10
    assert not checks.validate_feed_json(ev, "a1")[0]
    ev["sub_stats_end"]["queue_evictions"] = 9
    assert checks.validate_feed_json(ev, "a1")[0]

    # Nonzero discarded_layout MUST FAIL.
    lay = _valid_feed("a1")
    lay["source_stats_end"]["discarded_layout"] = 1
    assert not checks.validate_feed_json(lay, "a1")[0]

    # evictions + cleared exceeding delivered MUST FAIL.
    bad_ev = _valid_feed("a1")
    bad_ev["sub_stats_end"]["frames_cleared"] = 901
    assert not checks.validate_feed_json(bad_ev, "a1")[0]

    # Load mode: 69.71556 Hz for 30 s (69-70.5 Hz) + 10 s at 30 Hz.
    # Also verify reused VimbaXFrameSource where Phase 1's lifetime callback_ns_max
    # carries unchanged into Phase 2 and exceeds Phase 2's 10 s cb_total_delta.
    load_reused = _valid_load("a1")
    load_reused["recovery_30hz"]["source_stats_start"]["callback_ns_max"] = 50_000_000
    load_reused["recovery_30hz"]["source_stats_end"]["callback_ns_max"] = 50_000_000
    load_reused["recovery_30hz"]["source_stats_end"]["callback_ns_total"] = (
        load_reused["recovery_30hz"]["source_stats_start"]["callback_ns_total"] + 15_000_000
    )
    assert checks.validate_load_json(load_reused, "a1")[0]
    assert checks.validate_load_json(_valid_load("a1"), "a1")[0]
    # 65 Hz (1950 frames in 30 s) MUST FAIL the 69-70.5 Hz Design section 11 gate!
    slow_load = _valid_load("a1")
    slow_load["high_rate"] = _make_window(
        start_ns=2_000_000_000_000, duration_s=30.0, frames=1950, target_rate_hz=69.71556
    )
    assert not checks.validate_load_json(slow_load, "a1")[0]


def test_get_image_reused_samples_and_spacing() -> None:
    assert checks.validate_get_image_json(_valid_get_image("a1"), "a1")[0]

    # Ten copies of the same qualifying cold record MUST FAIL!
    reused = _valid_get_image("a1")
    reused["cold_calls"] = [dict(reused["cold_calls"][0]) for _ in range(10)]
    assert not checks.validate_get_image_json(reused, "a1")[0]

    # 1.5 s spacing MUST FAIL (>= 1.9 s required for 2 s target).
    tight = _valid_get_image("a1")
    tight["cold_calls"][1]["request_start_ns"] = tight["cold_calls"][0]["request_end_ns"] + 1_500_000_000
    tight["cold_calls"][1]["request_end_ns"] = tight["cold_calls"][1]["request_start_ns"] + 250_000_000
    assert not checks.validate_get_image_json(tight, "a1")[0]


def test_rtt_integer_ns_exact_boundary_and_load_reconciliation() -> None:
    # Exact 8.002 ms - 3.002 ms == 5.000 ms MUST NOT trigger Step 9a (zero float drift!).
    ok, _, _, s_eq = checks.validate_rtt_json(
        _valid_rtt("a1", stopped_dur_ns=3_002_000, streaming_dur_ns=8_002_000), "a1"
    )
    assert ok and s_eq["step_9a_triggered"] is False

    # 1 ns above 5.000 ms triggers Step 9a.
    ok, _, _, s_gt = checks.validate_rtt_json(
        _valid_rtt("a1", stopped_dur_ns=3_002_000, streaming_dur_ns=8_002_001), "a1"
    )
    assert ok and s_gt["step_9a_triggered"] is True

    # Single received frame over multi-second streaming window MUST FAIL!
    fake_load = _valid_rtt("a1")
    fake_load["streaming_frames_received"] = 1
    assert not checks.validate_rtt_json(fake_load, "a1")[0]

    # Too-short (< 1.0 s) RTT streaming window MUST FAIL to prevent quantization noise.
    short_rtt = _valid_rtt("a1")
    t0 = 6_000_000_000_000
    short_calls = []
    t = t0 + 1_000_000
    for _ in range(50):
        short_calls.append({"start_ns": t, "end_ns": t + 2_000_000, "value": "Mono8"})
        t += 2_500_000
    short_rtt["streaming_window_start_ns"] = t0
    short_rtt["streaming_window_end_ns"] = t + 10_000_000
    short_rtt["streaming_calls"] = short_calls
    short_rtt["streaming_frames_received"] = 10
    assert not checks.validate_rtt_json(short_rtt, "a1")[0]

    # Lowercase 'mono8' from ImageFrame::encoding() is accepted in get_image.
    gi = _valid_get_image("a1")
    gi["cold_calls"][0]["pixel_format"] = "mono8"
    gi["warm_calls"][0]["pixel_format"] = "mono8"
    assert checks.validate_get_image_json(gi, "a1")[0]


# --- 5. Dispositions, include-only diff, and fail-closed report ---------------


def test_dispositions_reject_duplicates_and_comment_only_fixes() -> None:
    findings = [{"id": "x1", "severity": "major", "summary": "bug"}]
    dup_text = (
        "- x1 | deferred | skipped first\n"
        "- x1 | fixed | camera_feed_probe.cpp fixed it\n"
    )
    probs = checks.validate_fix_dispositions(dup_text, findings, [checks.PROBE_CPP])
    assert any("duplicate disposition" in p for p in probs)

    # Comment-only product change claiming fixed MUST FAIL as unresolved material defect.
    ok_text = "- x1 | fixed | Updated camera_feed_probe.cpp to resolve bug\n"
    probs2 = checks.validate_fix_dispositions(
        ok_text, findings, [checks.PROBE_CPP], non_comment_changed=False
    )
    assert any("unresolved material defect" in p for p in probs2)


def test_is_include_only_diff_catches_prefix_increment() -> None:
    inc_diff = (
        "diff --git a/src/venimapping_camera/probes/camera_feed_probe.cpp b/src/venimapping_camera/probes/camera_feed_probe.cpp\n"
        "--- a/src/venimapping_camera/probes/camera_feed_probe.cpp\n"
        "+++ b/src/venimapping_camera/probes/camera_feed_probe.cpp\n"
        "@@ -1,2 +1,2 @@\n"
        "-#include <string>\n"
        "+#include <cstdint>\n"
    )
    assert step8.is_include_only_diff(inc_diff) is True

    # Added line `++attempts;` starts with `+++` in unified diff and MUST return False!
    plusplus_diff = (
        "diff --git a/src/venimapping_camera/probes/camera_feed_probe.cpp b/src/venimapping_camera/probes/camera_feed_probe.cpp\n"
        "--- a/src/venimapping_camera/probes/camera_feed_probe.cpp\n"
        "+++ b/src/venimapping_camera/probes/camera_feed_probe.cpp\n"
        "@@ -10,1 +10,2 @@\n"
        " int attempts = 0;\n"
        "+++attempts;\n"
    )
    assert step8.is_include_only_diff(plusplus_diff) is False


def test_report_fails_closed_without_on_disk_artifacts_and_cleanup() -> None:
    # Even if state claims rig passed, missing on-disk probe JSON and cleanup JSON
    # MUST NOT render PASS!
    fake_state = {
        "worktree": "/nonexistent-worktree-path",
        "base_commit": "a" * 40,
        "order": ["rig-1"],
        "stages": {
            "rig-1": {
                "id": "rig-1",
                "kind": "rig",
                "tool": "harness",
                "status": "done",
                "attempts": [],
                "result": {"passed": True, "log_dir": "docs/architecture/image-acquisition-step-8/output/rig/rig-1-a1"},
            }
        },
        "repairs": {},
    }
    md = report.render(fake_state, {"branch": "feat/image-acquisition-step-8"}, step8.OUT)
    assert "HARDWARE VALIDATION NOT PASSED" in md
    assert "`FAIL / INCOMPLETE`" in md


def test_vmbc_compare_and_identity() -> None:
    base_disabled = {
        "TriggerSelector": "FrameStart",
        "PixelFormat": "Mono8",
        "Width": 1296,
        "Height": 1032,
        "TriggerMode": "Off",
        "ExposureTime": 5000.0,
        "AcquisitionFrameRateEnable": False,
        "AcquisitionFrameRate": 69.7,
        "AcquisitionFrameRateMode": "Basic",
        "ExposureAuto": "Off",
        "ExposureMode": "Timed",
        "OffsetX": 0,
        "OffsetY": 0,
    }
    assert vmbc_readonly.compare_features(base_disabled, dict(base_disabled, AcquisitionFrameRate=69.5)) == []
    assert len(vmbc_readonly.compare_features(base_disabled, dict(base_disabled, TriggerSelector="ExposureActive"))) == 1
    rig.check_identity(
        {"device_serial_number": "0GPF3", "device_id": "DEV_000A471E3D7C", "model_name": "Alvium G1-130 VSWIR"},
        {"expected_serial": "0GPF3", "expected_device_id": "DEV_000A471E3D7C", "expected_model": "Alvium G1-130 VSWIR"},
    )
    with pytest.raises(rig.CameraError):
        rig.check_identity(
            {"device_serial_number": "WRONG", "device_id": "DEV_000A471E3D7C", "model_name": "Alvium G1-130 VSWIR"},
            {"expected_serial": "0GPF3"},
        )


def test_vmbc_compare_probes_gvsp_packet_size_rules() -> None:
    base_feats = {
        "TriggerSelector": "FrameStart",
        "PixelFormat": "Mono8",
        "Width": 1296,
        "Height": 1032,
        "TriggerMode": "Off",
        "ExposureTime": 5005.515,
        "AcquisitionFrameRateEnable": False,
        "AcquisitionFrameRate": 60.556,
        "AcquisitionFrameRateMode": "Basic",
        "ExposureAuto": "Off",
        "ExposureMode": "Timed",
        "OffsetX": 0,
        "OffsetY": 0,
    }
    after_feats = dict(base_feats, ExposureTime=4999.455, AcquisitionFrameRate=69.71556)
    # Unchanged packet size: ExposureTime drift must still fail strictly.
    pre_same = {"features": base_feats, "metadata": {"GevSCPSPacketSize": 9000, "ExposureTime_inc": 13.172}}
    post_same = {"features": after_feats, "metadata": {"GevSCPSPacketSize": 9000, "ExposureTime_inc": 13.172}}
    diffs, notes = vmbc_readonly.compare_probes(pre_same, post_same)
    assert len(diffs) == 1 and diffs[0]["name"] == "ExposureTime"
    assert notes == []

    # Packet size changed by GVSPAdjustPacketSize (1500 -> 9000), shift <= 1 increment: passes with explicit note.
    pre_boot = {"features": base_feats, "metadata": {"GevSCPSPacketSize": 1500, "ExposureTime_inc": 15.0}}
    diffs, notes = vmbc_readonly.compare_probes(pre_boot, post_same)
    assert diffs == []
    assert len(notes) == 1 and "GVSPAdjustPacketSize" in notes[0] and "1500 -> 9000" in notes[0]

    # Packet size changed, but ExposureTime shifted by > 1 increment: must fail.
    post_too_far = {
        "features": dict(base_feats, ExposureTime=5025.0),
        "metadata": {"GevSCPSPacketSize": 9000, "ExposureTime_inc": 13.172},
    }
    diffs, notes = vmbc_readonly.compare_probes(pre_boot, post_too_far)
    assert len(diffs) == 1 and diffs[0]["name"] == "ExposureTime"
    assert notes == []

    # Packet size changed, and TriggerSelector also drifted: TriggerSelector still fails.
    post_sel = {
        "features": dict(after_feats, TriggerSelector="ExposureActive"),
        "metadata": {"GevSCPSPacketSize": 9000, "ExposureTime_inc": 13.172},
    }
    diffs, notes = vmbc_readonly.compare_probes(pre_boot, post_sel)
    assert len(diffs) == 1 and diffs[0]["name"] == "TriggerSelector"
    assert len(notes) == 1

    # Missing/non-positive increment: cannot excuse ExposureTime shift.
    post_no_inc = {"features": after_feats, "metadata": {"GevSCPSPacketSize": 9000}}
    diffs, notes = vmbc_readonly.compare_probes(pre_boot, post_no_inc)
    assert len(diffs) == 1 and diffs[0]["name"] == "ExposureTime"


def test_step8_include_partition_scope_rules() -> None:
    findings = [
        {"file": "src/venimapping_camera/test/fakes/fake_camera_gateway.hpp", "public": False, "line": 12, "directive": "#include <chrono>"},
        {"file": "src/venimapping_camera/probes/camera_feed_probe.cpp", "public": False, "line": 3, "directive": "#include <string>"},
    ]
    in_scope, out_of_scope = step8.partition_include_findings(findings, set(checks.FILES))
    assert len(in_scope) == 1 and in_scope[0]["file"].endswith("camera_feed_probe.cpp")
    assert len(out_of_scope) == 1 and out_of_scope[0]["file"].endswith("fake_camera_gateway.hpp")

    # If a file outside FILES was modified since base_commit, it enters scope_files and blocks.
    modified = set(checks.FILES) | {"src/venimapping_camera/test/fakes/fake_camera_gateway.hpp"}
    in_scope2, out_of_scope2 = step8.partition_include_findings(findings, modified)
    assert len(in_scope2) == 2 and out_of_scope2 == []


def test_skip_late_review_skips_when_already_verified_at_head() -> None:
    class _FakeRepo:
        def git(self, *args: str) -> str:
            return ""

    class _FakeRun:
        repo = _FakeRepo()
        state = {
            "stages": {"verify-review": {"status": "done"}},
            "last_verified_commit": "a" * 40,
            "base_commit": "b" * 40,
            "unreviewed_repair_tools": [],
        }

        def save(self) -> None:
            pass

    reason = step8.skip_late_review(
        _FakeRun(), {"id": "late-review-1", "tool": "codex", "params": {"failed": "tidy-1"}}
    )
    assert reason is not None and "already verified" in reason


def _make_consumer_ctx(tmp_path: Path, fake_cmake_body: str, with_setup: bool) -> checks.Context:
    work = tmp_path / "work"
    (work / checks.CONSUMER).mkdir(parents=True, exist_ok=True)
    install = work / "install"
    install.mkdir(parents=True, exist_ok=True)
    if with_setup:
        (install / "setup.bash").write_text("#!/usr/bin/env bash\ntrue\n", encoding="utf-8")
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(parents=True, exist_ok=True)
    cmake_bin = bin_dir / "cmake"
    cmake_bin.write_text(fake_cmake_body, encoding="utf-8")
    cmake_bin.chmod(cmake_bin.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    env = dict(os.environ)
    env["PATH"] = f"{bin_dir}:{env.get('PATH', '')}"
    log_dir = tmp_path / "logs"
    run_dir = tmp_path / "run"
    shell = checks.Shell(env, log_dir, log_dir / "commands.log")
    return checks.Context(
        worktree=work,
        base="0" * 40,
        shell=shell,
        log_dir=log_dir,
        colcon=["colcon"],
        timeout_s=30.0,
        run_dir=run_dir,
        baseline=[],
        settings={},
        ros_env=lambda: env,
        install=install,
    )


@pytest.mark.parametrize("with_setup", [True, False])
def test_check_consumer_fails_closed_when_executable_missing(
    tmp_path: Path, with_setup: bool
) -> None:
    # A cmake stub that exits 0 without producing installed_consumer MUST FAIL!
    ctx = _make_consumer_ctx(tmp_path, "#!/usr/bin/env bash\nexit 0\n", with_setup)
    ok, detail = checks.check_consumer(ctx)
    assert not ok
    assert "executable missing" in detail


@pytest.mark.parametrize("with_setup", [True, False])
def test_check_consumer_fails_when_executable_exits_nonzero(
    tmp_path: Path, with_setup: bool
) -> None:
    failing_cmake = (
        "#!/usr/bin/env python3\n"
        "import stat, sys\n"
        "from pathlib import Path\n"
        "args = sys.argv[1:]\n"
        "if '--build' in args:\n"
        "    b = Path(args[args.index('--build') + 1])\n"
        "    b.mkdir(parents=True, exist_ok=True)\n"
        "    exe = b / 'installed_consumer'\n"
        "    exe.write_text('#!/usr/bin/env bash\\nexit 7\\n')\n"
        "    exe.chmod(exe.stat().st_mode | stat.S_IXUSR)\n"
    )
    ctx = _make_consumer_ctx(tmp_path, failing_cmake, with_setup)
    ok, detail = checks.check_consumer(ctx)
    assert not ok
    assert "exit 7" in detail


@pytest.mark.parametrize("with_setup", [True, False])
def test_check_consumer_passes_with_dryrun_fake_cmake(
    tmp_path: Path, with_setup: bool
) -> None:
    fake_cmake_py = STEP8_DIR / "dryrun" / "fake_cmake.py"
    wrapper = f'#!/usr/bin/env bash\nexec "{sys.executable}" "{fake_cmake_py}" "$@"\n'
    ctx = _make_consumer_ctx(tmp_path, wrapper, with_setup)
    ok, detail = checks.check_consumer(ctx)
    assert ok, detail
    assert "and ran" in detail


def test_step8_dryrun_pins_immutable_source_commit(tmp_path: Path) -> None:
    spec = importlib.util.spec_from_file_location(
        "step8_dryrun_mod", STEP8_DIR / "dryrun" / "dryrun.py"
    )
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert mod.SOURCE_COMMIT == "d634f83"
    mod.extract_pinned_sources(tmp_path)
    assert (tmp_path / "src/venimapping_camera/CMakeLists.txt").is_file()
    assert (tmp_path / "src/venimapping_bringup/config/camera_settings.xml").is_file()
    assert (tmp_path / "src/venimapping_bringup/config/acquisition_profile.yaml").is_file()
    assert (tmp_path / "src/venimapping_camera/test/installed_consumer/CMakeLists.txt").is_file()
    assert "camera_feed_probe" not in (
        tmp_path / "src/venimapping_camera/CMakeLists.txt"
    ).read_text(encoding="utf-8")


def test_report_step9_notes_are_consistent_with_cli_and_ros_param() -> None:
    md = report.render(
        {"worktree": "/nonexistent", "base_commit": "a" * 40, "order": [], "stages": {}, "repairs": {}},
        {"branch": "feat/image-acquisition-step-8"},
        step8.OUT,
    )
    assert "--mode feed --duration 120" in md
    assert "camera_feed_probe --ros-args -p mode:=feed -p duration:=120" in md
    assert "--mode feed" in md and "camera_feed_probe --ros-args -p mode:=feed" in md
    assert "--mode stamps" in md and "camera_feed_probe --ros-args -p mode:=stamps" in md
    assert "--mode wedge" in md and "camera_feed_probe --ros-args -p mode:=wedge" in md


def test_fake_probe_cli_precedence_and_ros_param_duration(tmp_path: Path) -> None:
    fake_probe = STEP8_DIR / "dryrun" / "fake_probe.py"
    # Explicit empty --mode MUST fail even when --ros-args -p mode:=feed is present.
    res_empty = subprocess.run(
        [sys.executable, str(fake_probe), "--mode", "", "--ros-args", "-p", "mode:=feed"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert res_empty.returncode != 0

    # Invalid ROS parameter mode must fail fast cleanly.
    res_bad = subprocess.run(
        [sys.executable, str(fake_probe), "--ros-args", "-p", "mode:=invalid_mode_check"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert res_bad.returncode != 0

    # Step 9 ROS param fallback for operator mode and integer/float duration must succeed.
    res_stamps = subprocess.run(
        [sys.executable, str(fake_probe), "--ros-args", "-p", "mode:=stamps"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert res_stamps.returncode == 0, res_stamps.stderr

    out_int = tmp_path / "feed-int.json"
    res_int = subprocess.run(
        [
            sys.executable,
            str(fake_probe),
            "--output",
            str(out_int),
            "--ros-args",
            "-p",
            "mode:=feed",
            "-p",
            "duration:=120",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert res_int.returncode == 0 and out_int.is_file(), res_int.stderr

    # Negative or NaN duration must fail.
    res_neg = subprocess.run(
        [sys.executable, str(fake_probe), "--ros-args", "-p", "mode:=stamps", "-p", "duration:=-1"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert res_neg.returncode != 0


def test_check_overlay_and_probe_enforces_ros_param_invalid_mode(tmp_path: Path) -> None:
    work = tmp_path / "work"
    inst = work / "install"
    cfg_dir = inst / checks.BRINGUP_PACKAGE / "share" / checks.BRINGUP_PACKAGE / "config"
    cfg_dir.mkdir(parents=True, exist_ok=True)
    (cfg_dir / "camera_settings.xml").write_text("<Settings/>", encoding="utf-8")
    (cfg_dir / "acquisition_profile.yaml").write_text("profile: {}\n", encoding="utf-8")

    probe_bin = inst / checks.PACKAGE / "lib" / checks.PACKAGE / checks.PROBE_EXEC
    probe_bin.parent.mkdir(parents=True, exist_ok=True)

    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(parents=True, exist_ok=True)
    ros2_bin = bin_dir / "ros2"
    ros2_bin.write_text(
        f"#!/usr/bin/env bash\necho '{inst}/'$3\n",
        encoding="utf-8",
    )
    ros2_bin.chmod(ros2_bin.stat().st_mode | stat.S_IXUSR)

    env = dict(os.environ)
    env["PATH"] = f"{bin_dir}:{env.get('PATH', '')}"
    log_dir = tmp_path / "logs"
    run_dir = tmp_path / "run"

    def _run_with_probe(body: str) -> tuple[bool, str, dict]:
        probe_bin.write_text(body, encoding="utf-8")
        probe_bin.chmod(probe_bin.stat().st_mode | stat.S_IXUSR)
        shell = checks.Shell(env, log_dir, log_dir / "commands.log")
        ctx = checks.Context(
            worktree=work,
            base="0" * 40,
            shell=shell,
            log_dir=log_dir,
            colcon=["colcon"],
            timeout_s=30.0,
            run_dir=run_dir,
            baseline=[],
            settings={},
            ros_env=lambda: env,
            install=inst,
        )
        ok, detail, _ = checks.check_overlay_and_probe(ctx)
        return ok, detail, ctx.facts

    # A probe that exits 0 on --ros-args -p mode:=invalid_mode_check MUST FAIL!
    bad_probe = (
        "#!/usr/bin/env bash\n"
        "if [[ \"$1\" == \"--help\" ]]; then echo 'bringup feed load get_image rtt stamps wedge'; exit 0; fi\n"
        "if [[ \"$1\" == \"--ros-args\" ]]; then exit 0; fi\n"
        "exit 2\n"
    )
    ok_bad, detail_bad, _ = _run_with_probe(bad_probe)
    assert not ok_bad
    assert "ROS parameter invalid-mode" in detail_bad

    # Real dryrun fake_probe.py passes all 4 offline checks cleanly!
    good_probe = f'#!/usr/bin/env bash\nexec "{sys.executable}" "{STEP8_DIR / "dryrun" / "fake_probe.py"}" "$@"\n'
    ok_good, detail_good, facts = _run_with_probe(good_probe)
    assert ok_good, detail_good
    assert facts["overlay_and_probe"]["ros_param_invalid_mode_exit"] == 2
