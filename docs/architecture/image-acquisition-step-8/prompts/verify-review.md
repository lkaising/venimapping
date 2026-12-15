## Task: Post-Fix Verification Review (Codex)

Perform a thorough post-fix verification review of `src/venimapping_camera/probes/camera_feed_probe.cpp` and `src/venimapping_camera/CMakeLists.txt` at the current worktree checkpoint.

Read `{O}/review-codex.json`, `{O}/review-claude.json`, `{O}/review-gemini.json`, and (if present) `{O}/fixes.md`.

### Verification Scope

1. If `fix` ran, verify every `fixed`, `duplicate`, and `rejected` disposition in `{O}/fixes.md` against the actual code. Report any incomplete fix, regression introduced by a fix, or invalid rejection.
2. If `fix` was skipped because initial reviews had zero findings, audit the full implementation independently for any missed defect.
3. Verify Design section 6 construction and reverse shutdown order, single `rclcpp::Node` and `SingleThreadedExecutor`, gateway thread binding, narrow CMake diff, zero suppressions, clean JSON serialization, and exact numeric limits (`feed >= {limit_feed_duration_s} s`, `load >= {limit_load_duration_s} s` at `{limit_load_rate_hz} Hz`, cold `< {limit_get_image_cold_limit_ms} ms`, warm `< {limit_get_image_warm_limit_ms} ms`, `rtt` `{limit_rtt_stopped_calls}`/`{limit_rtt_streaming_calls}`, eviction `< {limit_eviction_ratio_limit}`).

### Required Outputs

Write both `{review_md}` and `{review_json}` under the output root.

Each finding in `{review_json}` must use an `id` starting with `{prefix}` followed by a positive integer (for example `{prefix}1`, `{prefix}2`), `severity` (`"blocking"`, `"major"`, or `"minor"`), `file`, `line`, `summary`, and `detail`. Return an empty `findings` list if the code and dispositions are clean.
