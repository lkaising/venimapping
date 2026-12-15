## Task: Blind Review (Claude)

You are performing an independent blind review on the frozen product snapshot commit `{snapshot_commit}`.

You have access ONLY to the frozen product snapshot repository and reference files. Do not reference or assume any other review or remediation output.

### Review Focus (Claude Emphasis)

You may flag any legitimate in-scope defect. Give extra emphasis to complete design coverage across all seven modes, scope, missing behavior, configuration, startup, maintainability, readability, use of project abstractions, and readiness for design Step 9.

Inspect `src/venimapping_camera/probes/camera_feed_probe.cpp` and `src/venimapping_camera/CMakeLists.txt` against `{DESIGN}` sections 4, 6, 8, 10, 11, and 13 and `{H}/plan.md`:

1. Complete coverage across all seven modes (`bringup`, `feed`, `load`, `get_image`, `rtt`, `stamps`, and `wedge`), CLI flag parsing (`--help`, `--mode`, `--output`, `--attempt-id`, `--camera-namespace`, `--expected-settings-file`, `--duration`, `--driver-log`), ROS parameter fallback (`mode` and dynamic-typed `duration` accepting both integer `-p duration:=120` and double `-p duration:=120.0` without throwing `InvalidParameterTypeException` when `--ros-args` is passed without `--mode`), offline fast-fail validation (failing before `rclcpp::init` on invalid `--mode` or when neither `--mode` nor `--ros-args` is provided), and Step 9 readiness (`stamps` raw `MessageInfo` gap/condition rules, `wedge` single-controller driver-restart loop, and `feed` 120 s unplug support via `--duration` or `--ros-args -p duration:=120`).
2. Configuration and startup fidelity: ROS parameter loading from `acquisition_profile.yaml` without re-declaring `use_sim_time`, host RMW and `rmem` reporting, `bringup` ordered 9-step Part B verification without corrective writes, and `load`/`rtt` 30 Hz restoration.
3. Scope, maintainability, readability, and proper use of project abstractions (`AcquisitionController`, `Feed`, `VimbaXCameraGateway`, `VimbaXFrameSource`, `acquisition_support::read_profile`, `profile_differences`) plus narrow verbatim-preserving CMake rules and zero suppressions.
4. Exact schema and threshold alignment: `bringup` 9 steps `< {limit_bringup_first_frame_limit_ms}` ms, `feed >= {limit_feed_duration_s}` s at `{limit_feed_rate_min_hz}-{limit_feed_rate_max_hz}` Hz, `load >= {limit_load_duration_s}` s at `{limit_load_rate_hz}` Hz (`{limit_load_rate_min_hz}-{limit_load_rate_max_hz}` Hz) plus `{limit_load_recovery_duration_s}` s at 30 Hz, `get_image` `{limit_get_image_cold_calls}` cold `< {limit_get_image_cold_limit_ms}` ms and `{limit_get_image_warm_calls}` warm `< {limit_get_image_warm_limit_ms}` ms, `rtt` `{limit_rtt_stopped_calls}`/`{limit_rtt_streaming_calls}` over `>= {limit_rtt_streaming_min_window_s}` s at `{limit_rtt_streaming_rate_hz}` Hz, eviction `< {limit_eviction_ratio_limit}`.

### Required Outputs and Failure Behavior

- Allowed product edits: none.
- Required outputs under the output root: `{review_md}` and `{review_json}` (both non-empty).
- `{review_json}` schema: JSON object `{"findings": [...]}`. Each finding requires:
  - `id`: string matching `{prefix}<positive-integer>` (for example `{prefix}1`)
  - `severity`: `"blocking"`, `"major"`, or `"minor"`
  - `file`: non-empty relative path string
  - `line`: positive integer (`>= 1`)
  - `summary`: non-empty string
  - `detail`: non-empty string
- Mention every finding ID in `{review_md}`. Return `"findings": []` when no real defect exists.
- Failure behavior: malformed output gets at most 1 retry with feedback. Any forbidden edit stops the run immediately without retry.
