## Task: Independent Late-Change Review (`{id}`)

Repair stage `{repair_id}` (authored by `{repair_tool}`) modified Step 8 product files in response to `{failed}`.

You are reviewing the complete unverified product diff since `{diff_base}` independently using a tool that did not author any unreviewed repair.

Run `git diff {diff_base} HEAD -- src/venimapping_camera/probes/camera_feed_probe.cpp src/venimapping_camera/CMakeLists.txt` in the read-only worktree, inspect `{O}/repairs/{repair_id}.md`, and inspect the full current files.

### Review Criteria

1. Confirm every late repair since `{diff_base}` fixes its stated cause cleanly without introducing concurrency, shutdown, hardware safety, or JSON schema regressions.
2. Confirm no Step 8 threshold was loosened (`feed >= {limit_feed_duration_s} s` at `{limit_feed_rate_min_hz}-{limit_feed_rate_max_hz} Hz`, `load >= {limit_load_duration_s} s` at `{limit_load_rate_hz} Hz` in `{limit_load_rate_min_hz}-{limit_load_rate_max_hz} Hz` plus `{limit_load_recovery_duration_s} s` at 30 Hz, cold `< {limit_get_image_cold_limit_ms} ms`, warm `< {limit_get_image_warm_limit_ms} ms`, `rtt` `{limit_rtt_stopped_calls}`/`{limit_rtt_streaming_calls}` over `>= {limit_rtt_streaming_min_window_s} s`, eviction `< {limit_eviction_ratio_limit}`).
3. Confirm CMake scope stayed verbatim-preserving and zero suppressions were added.

### Required Outputs and Failure Behavior

- Allowed product edits: none.
- Write both `{O}/late-reviews/{id}.md` and `{O}/late-reviews/{id}.json` under the output root (both non-empty).
- `{O}/late-reviews/{id}.json` schema: JSON object `{"findings": [...]}`. Each finding requires:
  - `id`: string matching `{prefix}<positive-integer>` (for example `{prefix}1`)
  - `severity`: `"blocking"`, `"major"`, or `"minor"`
  - `file`: non-empty relative path string
  - `line`: positive integer (`>= 1`)
  - `summary`: non-empty string
  - `detail`: non-empty string
- Mention every finding ID in `{O}/late-reviews/{id}.md`. Return `"findings": []` if the late diff is clean and safe.
- Failure behavior: malformed output gets at most 1 retry with feedback. Any forbidden edit stops the run immediately without retry. Any `blocking` or `major` finding charges the triggering repair budget and queues a bounded follow-up repair, or stops if that budget is exhausted.
