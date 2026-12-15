## Task: Blind Review (Codex)

You are performing an independent blind review on the frozen product snapshot commit `{snapshot_commit}`.

You have access ONLY to the frozen product snapshot repository and reference files. Do not reference or assume any other review or remediation output.

### Review Focus (Codex Emphasis)

Inspect `src/venimapping_camera/probes/camera_feed_probe.cpp` and `src/venimapping_camera/CMakeLists.txt` against `{DESIGN}` sections 4, 6, 8, 10, 11, and 13 and `{H}/plan.md`. Focus strongly on:

1. Exact ROS 2 node, single `SingleThreadedExecutor`, gateway thread binding (`bind_to_current_thread()`), `AcquisitionController::start(WorkerInit)` after executor startup, `Feed` and `feed_open`, and Design section 6 reverse-order shutdown correctness.
2. Concurrency safety, signal handling, deadlock avoidance, queue draining during `get_image` warm calls and `rtt` streaming phase, and clean stream stop on error paths.
3. Exact mathematical and numeric fidelity against Design sections 10, 11, and 13:
   - `bringup`: all 9 ordered Part B steps, `< {limit_bringup_first_frame_limit_ms}` ms first frame, `|receipt - header.stamp| <= 1 s`, `stamp_basis == "ros_time"`, 0 corrective writes, match `<= {limit_match_time_limit_ms}` ms
   - `feed`: duration `>= {limit_feed_duration_s}` s, rate `[{limit_feed_rate_min_hz}, {limit_feed_rate_max_hz}]` Hz, raw start/end counters, zero individual discards, non-null `transport_lost == 0`, strict `queue_evictions < {limit_eviction_ratio_limit} * frames_delivered`
   - `load`: `{limit_load_rate_hz}` Hz for `>= {limit_load_duration_s}` s (`[{limit_load_rate_min_hz}, {limit_load_rate_max_hz}]` Hz) plus `{limit_load_recovery_duration_s}` s at 30 Hz with separate raw counter windows and verified 30 Hz restoration
   - `get_image`: `{limit_get_image_cold_calls}` cold calls `< {limit_get_image_cold_limit_ms}` ms spaced `{limit_get_image_cold_spacing_s}` s apart from `kIdle`, `{limit_get_image_warm_calls}` warm calls `< {limit_get_image_warm_limit_ms}` ms while streaming, strict `receive_seq > frames_received_before` and monotonic counters
   - `rtt`: `{limit_rtt_stopped_calls}` stopped + `{limit_rtt_streaming_calls}` streaming at `{limit_rtt_streaming_rate_hz}` Hz with timed per-call integer nanosecond samples inside the active streaming window and 30 Hz restoration
4. Narrow verbatim-preserving CMake scope and zero suppressions.

### Required Outputs

Write both `{review_md}` and `{review_json}` under the output root.

Each finding in `{review_json}` must have an `id` starting with `{prefix}` followed by a positive integer (for example `{prefix}1`), `severity` (`"blocking"`, `"major"`, or `"minor"`), `file`, positive integer `line`, non-empty `summary`, and non-empty `detail`. Mention every finding ID in `{review_md}`. Return an empty `findings` list if no real defect exists.
