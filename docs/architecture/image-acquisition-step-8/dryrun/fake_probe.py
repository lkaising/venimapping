#!/usr/bin/env python3
# ------------------------------------------------------------------------------
#  Filename: fake_probe.py
#
#  Purpose:  Stands in for the installed camera_feed_probe binary during Step 8
#            dry runs. Supports --help (all 7 modes), offline invalid-mode exit,
#            and exact Design sections 10/11/13 raw JSON contracts for bringup,
#            feed, load, get_image, and rtt modes.
#
#  Copyright (C) 2026 Logan Kaising.  All rights reserved.
# ------------------------------------------------------------------------------

from __future__ import annotations

import json
import math
import os
import sys
import time
from pathlib import Path

sys.dont_write_bytecode = True

VALID_MODES = ("bringup", "feed", "load", "get_image", "rtt", "stamps", "wedge")


def _load_scenario() -> dict:
    raw = os.environ.get("HARNESS_FAKE_STATE")
    if not raw:
        return {}
    path = Path(raw) / "scenario.json"
    if not path.is_file():
        return {}
    return json.loads(path.read_text()).get("probe") or {}


def _consume_fault(mode: str) -> str | None:
    raw = os.environ.get("HARNESS_FAKE_STATE")
    if not raw:
        return None
    path = Path(raw) / "scenario.json"
    if not path.is_file():
        return None
    data = json.loads(path.read_text())
    probe = data.get("probe") or {}
    faults = probe.get("faults") or {}
    queue = faults.get(mode)
    if isinstance(queue, list) and queue:
        fault = queue.pop(0)
        path.write_text(json.dumps(data, indent=2))
        return str(fault)
    return None


def _make_window(
    start_ns: int,
    duration_s: float,
    frames: int,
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
            "frames_received": 10,
            "frames_admitted": 10,
            "discarded_layout": 0,
            "discarded_stamp_basis": 0,
            "discarded_admission": 0,
            "transport_lost": 0,
            "callback_ns_max": 20000,
            "callback_ns_total": 100000,
        },
        "source_stats_end": {
            "frames_received": 10 + received,
            "frames_admitted": 10 + received,
            "discarded_layout": 0,
            "discarded_stamp_basis": 0,
            "discarded_admission": 0,
            "transport_lost": 0,
            "callback_ns_max": 65000,
            "callback_ns_total": 100000 + received * 25000,
        },
        "sub_stats_end": {
            "frames_delivered": frames,
            "queue_evictions": evictions,
            "frames_cleared": 0,
        },
        "match_time_ms": 11.5,
        "in_start_match_wait_ms": 0.4,
    }
    if target_rate_hz is not None:
        w["target_rate_hz"] = target_rate_hz
    return w


def main() -> int:
    raw_args = sys.argv[1:]
    if "--help" in raw_args or "-h" in raw_args:
        print(
            "Usage: camera_feed_probe --mode <mode> [--output <path>] [--attempt-id <id>]\n"
            f"Modes: {', '.join(VALID_MODES)}"
        )
        return 0

    ros_args: list[str] = []
    if "--ros-args" in raw_args:
        split_at = raw_args.index("--ros-args")
        ros_args = raw_args[split_at + 1 :]
        raw_args = raw_args[:split_at]

    mode = ""
    saw_mode_flag = False
    output = ""
    attempt_id = ""
    expected_settings = ""
    duration_raw: str | None = None
    saw_duration_flag = False
    idx = 0
    while idx < len(raw_args):
        tok = raw_args[idx]
        if tok == "--mode":
            saw_mode_flag = True
            if idx + 1 < len(raw_args):
                mode = raw_args[idx + 1]
                idx += 2
            else:
                mode = ""
                idx += 1
        elif tok == "--output" and idx + 1 < len(raw_args):
            output = raw_args[idx + 1]
            idx += 2
        elif tok == "--attempt-id" and idx + 1 < len(raw_args):
            attempt_id = raw_args[idx + 1]
            idx += 2
        elif tok == "--expected-settings-file" and idx + 1 < len(raw_args):
            expected_settings = raw_args[idx + 1]
            idx += 2
        elif tok == "--duration" and idx + 1 < len(raw_args):
            duration_raw = raw_args[idx + 1]
            saw_duration_flag = True
            idx += 2
        else:
            idx += 1

    # Fallback to ROS parameter mode:=... / duration:=... when --ros-args is passed without CLI flag.
    if ros_args:
        ridx = 0
        while ridx < len(ros_args):
            if ros_args[ridx] in ("-p", "--param") and ridx + 1 < len(ros_args):
                kv = ros_args[ridx + 1]
                if not saw_mode_flag and kv.startswith("mode:="):
                    mode = kv.split(":=", 1)[1]
                elif not saw_duration_flag and kv.startswith("duration:="):
                    duration_raw = kv.split(":=", 1)[1]
                ridx += 2
            else:
                ridx += 1

    if duration_raw is not None:
        try:
            dur_val = float(duration_raw)
        except ValueError:
            print(f"error: invalid duration ({duration_raw!r})", file=sys.stderr)
            return 2
        if not math.isfinite(dur_val) or dur_val < 0.0:
            print(f"error: invalid duration ({duration_raw!r})", file=sys.stderr)
            return 2

    if not mode or mode not in VALID_MODES:
        print(f"error: invalid or missing --mode ({mode!r})", file=sys.stderr)
        return 2

    if mode in ("stamps", "wedge"):
        print(f"camera_feed_probe operator mode {mode} complete")
        return 0

    if not output:
        print("error: --output is required for automated modes", file=sys.stderr)
        return 2

    scenario = _load_scenario()
    fault = _consume_fault(mode)

    if fault == "bad_json":
        Path(output).write_text("{not valid json")
        return 0
    if fault == "probe_schema_bug":
        payload = {"schema_version": 1, "mode": mode, "attempt_id": "wrong-id", "passed": True}
        Path(output).write_text(json.dumps(payload, indent=2))
        return 0
    if fault == "hardware_loss":
        payload = {
            "schema_version": 1,
            "mode": mode,
            "attempt_id": attempt_id,
            "passed": False,
            "error": "camera transport lost 4 frames",
            "error_kind": "hardware",
        }
        Path(output).write_text(json.dumps(payload, indent=2))
        return 1

    base = {
        "schema_version": 1,
        "mode": mode,
        "attempt_id": attempt_id,
        "passed": True,
        "error": "",
        "error_kind": "",
    }
    now_ns = time.time_ns()
    install = Path(os.environ.get("HARNESS_FAKE_INSTALL", "/tmp"))
    xml_installed = expected_settings or str(
        install / "venimapping_bringup/share/venimapping_bringup/config/camera_settings.xml"
    )

    if mode == "bringup":
        t0 = 1_000_000_000_000
        payload = {
            **base,
            "part_b_steps": [
                {"step": i, "name": f"step_{i}", "passed": True, "detail": "ok"}
                for i in range(1, 10)
            ],
            "driver_use_ros_time": True,
            "driver_settings_file": xml_installed,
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
            "stream_start_steady_ns": t0,
            "first_frame_steady_ns": t0 + 185_000_000,
            "first_frame": {
                "width": 1296,
                "height": 1032,
                "pixel_format": "Mono8",
                "byte_size": 1296 * 1032,
                "receive_seq": 1,
                "stamp_basis": "ros_time",
                "host_stamp_ns": now_ns - 5_000_000,
                "receipt_realtime_ns": now_ns,
            },
            "match_time_ms": 12.4,
            "in_start_match_wait_ms": 0.3,
            "callback_max_us": 42.5,
            "clean_shutdown_ok": True,
            "status_after_close_streaming": False,
        }
    elif mode == "feed":
        payload = {
            **base,
            **_make_window(2_000_000_000_000, 30.05, frames=902, evictions=0),
            "clean_shutdown_ok": True,
            "status_after_close_streaming": False,
        }
    elif mode == "load":
        t_high = 3_000_000_000_000
        high = _make_window(t_high, 30.05, frames=2095, evictions=1, target_rate_hz=69.71556)
        t_rec = high["end_steady_ns"] + 500_000_000
        rec = _make_window(t_rec, 10.05, frames=302, evictions=0, target_rate_hz=30.0)
        payload = {
            **base,
            "high_rate": high,
            "recovery_30hz": rec,
            "restored_rate_hz": 30.0,
            "clean_shutdown_ok": True,
            "status_after_close_streaming": False,
        }
    elif mode == "get_image":
        cold = []
        t = 4_000_000_000_000
        seq = 0
        for i in range(10):
            dur_ns = 210_000_000 + i * 5_000_000
            before = seq
            seq = before + 1
            cold.append(
                {
                    "index": i,
                    "state_before": "kIdle",
                    "state_after": "kIdle",
                    "request_start_ns": t,
                    "request_end_ns": t + dur_ns,
                    "frames_received_before": before,
                    "receive_seq": seq,
                    "width": 1296,
                    "height": 1032,
                    "pixel_format": "Mono8",
                }
            )
            t = t + dur_ns + 2_020_000_000
        warm = []
        seq += 5
        for i in range(10):
            dur_ns = 18_000_000 + i * 1_200_000
            before = seq
            seq = before + 1
            warm.append(
                {
                    "index": i,
                    "state_before": "kStreaming",
                    "feed_open": True,
                    "request_start_ns": t,
                    "request_end_ns": t + dur_ns,
                    "frames_received_before": before,
                    "receive_seq": seq,
                    "width": 1296,
                    "height": 1032,
                    "pixel_format": "Mono8",
                }
            )
            t = t + dur_ns + 40_000_000
        payload = {
            **base,
            "cold_calls": cold,
            "warm_calls": warm,
            "clean_shutdown_ok": True,
            "status_after_close_streaming": False,
        }
    else:  # rtt
        delta_ns = int(round(float(scenario.get("rtt_delta_ms", 1.5)) * 1_000_000))
        t = 5_000_000_000_000
        stopped_calls = []
        for i in range(50):
            dur = 1_200_000 + (i % 5) * 50_000
            stopped_calls.append({"start_ns": t, "end_ns": t + dur, "value": "Mono8"})
            t += dur + 2_000_000
        win_start = t + 100_000_000
        t = win_start + 50_000_000
        streaming_calls = []
        for i in range(50):
            dur = 1_200_000 + delta_ns + (i % 5) * 50_000
            streaming_calls.append({"start_ns": t, "end_ns": t + dur, "value": "Mono8"})
            t += dur + 50_000_000
        win_end = t + 50_000_000
        win_s = (win_end - win_start) / 1e9
        frames = int(round(69.7 * win_s))
        payload = {
            **base,
            "stopped_streaming": False,
            "stopped_frames_received": 0,
            "stopped_calls": stopped_calls,
            "streaming_window_start_ns": win_start,
            "streaming_window_end_ns": win_end,
            "streaming_frames_received": frames,
            "streaming_calls": streaming_calls,
            "restored_rate_hz": 30.0,
            "clean_shutdown_ok": True,
            "status_after_close_streaming": False,
        }

    Path(output).write_text(json.dumps(payload, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
