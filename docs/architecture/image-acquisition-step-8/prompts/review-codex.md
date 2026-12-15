## Task: Blind Review (Codex)

You are performing an independent blind review on the frozen product snapshot commit `{snapshot_commit}`.

You have access ONLY to the frozen product snapshot repository and reference files. Do not reference or assume any other review or remediation output.

### Review Focus (Codex Emphasis)

You may flag any legitimate in-scope defect. Give extra emphasis to C++ correctness, ownership and lifetime, concurrency, thread binding, executor behavior, controller startup and shutdown, errors, interfaces, architecture, and regressions.

Inspect `src/venimapping_camera/probes/camera_feed_probe.cpp` and `src/venimapping_camera/CMakeLists.txt` against `{DESIGN}` sections 4, 6, 8, 10, 11, and 13 and `{H}/plan.md`:

1. Exact ROS 2 node, single `SingleThreadedExecutor`, `AsyncParametersClient` (never `SyncParametersClient` on an executor-owned node), gateway thread binding (`bind_to_current_thread()` called at most once per `VimbaXCameraGateway` instance, including separate controller gateways for `load` Phase 1 and Phase 2 constructed before executor startup or after stopping and joining the executor between phases), `AcquisitionController::start(WorkerInit)` after executor startup, `Feed` and `feed_open`, and Design section 6 reverse-order shutdown correctness.
2. Ownership and lifetime safety, concurrency, signal handling, deadlock avoidance, frame draining during `get_image` warm calls and `rtt` streaming phase, and clean stream stop on error paths.
3. Error handling, exact public interface alignment (`acquisition_controller.hpp`, `frame_source.hpp`, `image_frame.hpp`, `profile_readback.hpp`), narrow verbatim-preserving CMake scope, and zero suppressions or regressions.
4. Numeric contract alignment: `bringup` `< {limit_bringup_first_frame_limit_ms}` ms and `|receipt - header.stamp| <= 1 s`, `feed >= {limit_feed_duration_s}` s at `{limit_feed_rate_min_hz}-{limit_feed_rate_max_hz}` Hz, `load >= {limit_load_duration_s}` s at `{limit_load_rate_hz}` Hz (`{limit_load_rate_min_hz}-{limit_load_rate_max_hz}` Hz) plus `{limit_load_recovery_duration_s}` s at 30 Hz, `get_image` `{limit_get_image_cold_calls}` cold `< {limit_get_image_cold_limit_ms}` ms and `{limit_get_image_warm_calls}` warm `< {limit_get_image_warm_limit_ms}` ms, `rtt` `{limit_rtt_stopped_calls}`/`{limit_rtt_streaming_calls}` over `>= {limit_rtt_streaming_min_window_s}` s at `{limit_rtt_streaming_rate_hz}` Hz, eviction `< {limit_eviction_ratio_limit}`.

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
