## Task: Post-Fix Verification Review (Codex)

Perform an independent post-fix verification review of `src/venimapping_camera/probes/camera_feed_probe.cpp` and `src/venimapping_camera/CMakeLists.txt` at the current worktree checkpoint.

Read `{O}/review-codex.json`, `{O}/review-claude.json`, `{O}/review-gemini.json`, and (if present) `{O}/fixes.md`.

### Verification Scope

1. If `fix` ran, verify every `fixed`, `duplicate`, and `rejected` disposition in `{O}/fixes.md` against the actual code. Report any incomplete fix, regression introduced by a fix, or invalid rejection.
2. If `fix` was skipped because initial reviews had zero findings, audit the full implementation independently for any missed defect.
3. Verify Design section 6 construction and reverse shutdown order, single `rclcpp::Node` and `SingleThreadedExecutor`, `AsyncParametersClient` usage, gateway thread binding (one `bind_to_current_thread()` call per `VimbaXCameraGateway` instance, including separate gateways for `load` Phase 1 and Phase 2), `FeedOptions{.capacity = 4}` in `feed` and `load`, CLI `--mode` plus ROS parameter `mode` and dynamic-typed `duration` (`-p duration:=120` and `-p duration:=120.0`) fallback, real `FrameSourceStats` fields (`discarded_layout`, `discarded_stamp_basis`, `discarded_admission`), narrow CMake diff, zero suppressions, clean JSON serialization, and exact numeric limits (`feed >= {limit_feed_duration_s} s`, `load >= {limit_load_duration_s} s` at `{limit_load_rate_hz} Hz`, cold `< {limit_get_image_cold_limit_ms} ms`, warm `< {limit_get_image_warm_limit_ms} ms`, `rtt` `{limit_rtt_stopped_calls}`/`{limit_rtt_streaming_calls}` over `>= {limit_rtt_streaming_min_window_s} s`, eviction `< {limit_eviction_ratio_limit}`).

### Required Outputs and Failure Behavior

- Allowed product edits: none.
- Required outputs under the output root: `{review_md}` and `{review_json}` (both non-empty).
- `{review_json}` schema: JSON object `{"findings": [...]}`. Each finding requires:
  - `id`: string matching `{prefix}<positive-integer>` (for example `{prefix}1`, `{prefix}2`)
  - `severity`: `"blocking"`, `"major"`, or `"minor"`
  - `file`: non-empty relative path string
  - `line`: positive integer (`>= 1`)
  - `summary`: non-empty string
  - `detail`: non-empty string
- Mention every finding ID in `{review_md}`. Return `"findings": []` if the code and dispositions are clean.
- Failure behavior: malformed output gets at most 1 retry with feedback. Any forbidden edit stops the run immediately without retry.
