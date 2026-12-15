## Task: Resolve Verification Review Findings (Claude)

Read `{O}/verify-review.md` and `{O}/verify-review.json` in the read-only worktree.

Resolve every valid finding in `src/venimapping_camera/probes/camera_feed_probe.cpp` and `src/venimapping_camera/CMakeLists.txt` under the output root. Stay strictly within the two allowed product files and keep the CMake diff narrow.

### Required Disposition Format in `{O}/verify-fixes.md`

Include one structured disposition line for EVERY finding ID (`v*`) from `verify-review.json` using this exact format:

`- <id> | <status> | <concrete evidence or rationale>`

Allowed `<status>` values are `fixed`, `duplicate`, `rejected`, `deferred`, and `not_fixed`. Leaving any blocking or major finding `deferred` or `not_fixed` stops the run for Logan.

Preserve all Step 8 thresholds (`feed >= {limit_feed_duration_s} s`, `load >= {limit_load_duration_s} s` at `{limit_load_rate_hz} Hz`, cold `< {limit_get_image_cold_limit_ms} ms`, warm `< {limit_get_image_warm_limit_ms} ms`, `rtt` `{limit_rtt_stopped_calls}`/`{limit_rtt_streaming_calls}`, eviction `< {limit_eviction_ratio_limit}`).
