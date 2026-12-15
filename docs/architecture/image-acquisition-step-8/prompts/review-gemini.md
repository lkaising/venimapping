## Task: Blind Review (Gemini)

You are performing an independent blind review on the frozen product snapshot commit `{snapshot_commit}`.

You have access ONLY to the frozen product snapshot repository and reference files. Do not reference or assume any other review or remediation output.

### Review Focus (Gemini Emphasis)

Inspect `src/venimapping_camera/probes/camera_feed_probe.cpp` and `src/venimapping_camera/CMakeLists.txt` against `{DESIGN}` sections 4, 6, 8, 10, 11, and 13 and `{H}/plan.md`. Focus strongly on:

1. Compiler warning, `clang-tidy`, and include-audit hygiene: check for unused headers, missing direct headers, narrowing conversions, signed/unsigned comparisons, exception safety, and C++23 idioms.
2. Edge cases in timing and counters: monotonic `steady_clock` integer nanoseconds for durations and latencies, `CLOCK_REALTIME` for `bringup` stamp comparison, zero premature rounding, proper handling of `get_image` timeouts or busy errors, and exact `receive_seq > frames_received_before` freshness checking.
3. Parameter loading and ROS argument handling (`rclcpp::remove_ros_arguments`), default namespace handling, safe handling of malformed CLI arguments, `--help` output listing all 7 modes, and zero forbidden edits or suppressions.
4. Verification that `bringup`, `feed`, `load`, `get_image`, `rtt`, `stamps`, and `wedge` match all thresholds (`feed >= {limit_feed_duration_s} s`, `load >= {limit_load_duration_s} s` at `{limit_load_rate_hz} Hz` in `{limit_load_rate_min_hz}-{limit_load_rate_max_hz} Hz` plus `{limit_load_recovery_duration_s} s` at 30 Hz, cold `< {limit_get_image_cold_limit_ms} ms`, warm `< {limit_get_image_warm_limit_ms} ms`, `rtt` `{limit_rtt_stopped_calls}`/`{limit_rtt_streaming_calls}`, eviction `< {limit_eviction_ratio_limit}`).

### Required Outputs

Write both `{review_md}` and `{review_json}` under the output root.

Each finding in `{review_json}` must have an `id` starting with `{prefix}` followed by a positive integer (for example `{prefix}1`), `severity` (`"blocking"`, `"major"`, or `"minor"`), `file`, positive integer `line`, non-empty `summary`, and non-empty `detail`. Mention every finding ID in `{review_md}`. Return an empty `findings` list if no real defect exists.
