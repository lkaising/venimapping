## Task: Blind Review (Claude)

You are performing an independent blind review on the frozen product snapshot commit `{snapshot_commit}`.

You have access ONLY to the frozen product snapshot repository and reference files. Do not reference or assume any other review or remediation output.

### Review Focus (Claude Emphasis)

Inspect `src/venimapping_camera/probes/camera_feed_probe.cpp` and `src/venimapping_camera/CMakeLists.txt` against `{DESIGN}` sections 4, 6, 8, 10, 11, and 13 and `{H}/plan.md`. Focus strongly on:

1. Hardware safety and failure behavior: can any mode leave streaming active on error, violate `use_sim_time` parameter handling, silently trigger corrective writes during `bringup`, fail to restore 30 Hz after `load` or `rtt`, or fail to verify stopped status after close?
2. JSON schema and anti-false-pass integrity: verify `schema_version`, `mode`, `attempt_id`, raw integer nanosecond timestamps and start/end counter snapshots, non-null `transport_lost`, finite JSON serialization, non-contradictory `passed` and `error` fields, and accurate `error_kind` classification.
3. Operator modes (`stamps` raw two-rate `MessageInfo` experiment with gap rules, `wedge` single-controller driver-restart loop, and `feed --duration 120` unplug support) plus offline `--help` and invalid-mode contract.
4. Alignment with `AcquisitionController`, `Feed`, `feed_open`, `start(WorkerInit)`, `VimbaXCameraGateway`, `VimbaXFrameSource`, `acquisition_support::read_profile`, `acquisition_profile.yaml`, and narrow CMake diff rules.

Thresholds: `feed >= {limit_feed_duration_s} s` at `{limit_feed_rate_min_hz}-{limit_feed_rate_max_hz} Hz`, `load >= {limit_load_duration_s} s` at `{limit_load_rate_hz} Hz` (`{limit_load_rate_min_hz}-{limit_load_rate_max_hz} Hz`) plus `{limit_load_recovery_duration_s} s` at 30 Hz, evictions `< {limit_eviction_ratio_limit}`, cold `< {limit_get_image_cold_limit_ms} ms`, warm `< {limit_get_image_warm_limit_ms} ms`, `rtt` `{limit_rtt_stopped_calls}`/`{limit_rtt_streaming_calls}` at `{limit_rtt_streaming_rate_hz} Hz`.

### Required Outputs

Write both `{review_md}` and `{review_json}` under the output root.

Each finding in `{review_json}` must have an `id` starting with `{prefix}` followed by a positive integer (for example `{prefix}1`), `severity` (`"blocking"`, `"major"`, or `"minor"`), `file`, positive integer `line`, non-empty `summary`, and non-empty `detail`. Mention every finding ID in `{review_md}`. Return an empty `findings` list if no real defect exists.
