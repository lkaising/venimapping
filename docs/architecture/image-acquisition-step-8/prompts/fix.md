## Task: Consolidate Initial Blind Reviews and Apply Fixes (Claude)

Read all three blind reviews in the read-only worktree:

- `{O}/review-codex.md` and `{O}/review-codex.json`
- `{O}/review-claude.md` and `{O}/review-claude.json`
- `{O}/review-gemini.md` and `{O}/review-gemini.json`

Verify every finding directly against `src/venimapping_camera/probes/camera_feed_probe.cpp`, `src/venimapping_camera/CMakeLists.txt`, and `{DESIGN}`.

Apply clean, complete fixes for all valid findings in the writable product files under the output root. Do not touch any file outside the allowed list.

### Required Disposition Format in `{O}/fixes.md`

You must include one structured disposition line for EVERY finding ID (`x*`, `c*`, `g*`) from all three initial reviews using this exact pipe-delimited format:

`- <id> | <status> | <concrete evidence or rationale>`

Allowed `<status>` values:

- `fixed`: explain the exact code change made
- `duplicate`: cite the canonical finding ID (for example `duplicate of x1`)
- `rejected`: give a concrete technical refutation (at least 25 characters for blocking or major findings)
- `deferred` or `not_fixed`: only if an issue truly cannot be resolved within Step 8 scope (note that leaving any blocking or major finding `deferred` or `not_fixed` stops the run for Logan)

Never leave any blocking or major in-scope defect unresolved. Keep all thresholds aligned (`feed >= {limit_feed_duration_s} s`, `load >= {limit_load_duration_s} s` at `{limit_load_rate_hz} Hz`, cold `< {limit_get_image_cold_limit_ms} ms`, warm `< {limit_get_image_warm_limit_ms} ms`, `rtt` `{limit_rtt_stopped_calls}`/`{limit_rtt_streaming_calls}`, eviction `< {limit_eviction_ratio_limit}`).
