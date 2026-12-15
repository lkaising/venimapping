## Task: Consolidate Initial Blind Reviews and Apply Fixes (Claude)

Read all three blind reviews in the read-only worktree:

- `{O}/review-codex.md` and `{O}/review-codex.json`
- `{O}/review-claude.md` and `{O}/review-claude.json`
- `{O}/review-gemini.md` and `{O}/review-gemini.json`

Verify every finding directly against `src/venimapping_camera/probes/camera_feed_probe.cpp`, `src/venimapping_camera/CMakeLists.txt`, and `{DESIGN}`.

Apply clean, complete fixes for all valid findings in the writable product files under the output root. Do not touch any file outside the allowed list (`src/venimapping_camera/probes/camera_feed_probe.cpp` and `src/venimapping_camera/CMakeLists.txt`).

### Required Disposition Format in `{O}/fixes.md`

Include exactly one unique structured disposition line for EVERY finding ID (`x*`, `c*`, `g*`) from all three initial reviews using this pipe-delimited format:

`- <id> | <status> | <concrete evidence or rationale>`

Rules and numeric limits:

- Every finding ID must appear once (duplicate disposition lines fail validation).
- Every disposition requires at least `{limit_disposition_min_chars}` characters of concrete evidence.
- Allowed `<status>` values:
  - `fixed`: explain the exact code change. For `blocking` or `major` findings, cite concrete file or symbol evidence (containing `camera_feed_probe.cpp`, `CMakeLists.txt`, `::`, `(`, or `line`). Marking any finding `fixed` requires a real non-comment product code change.
  - `duplicate`: cite a valid canonical finding ID from the same review group (for example `duplicate of x1`). Circular chains or duplicates pointing to unresolved material findings fail validation.
  - `rejected`: give a concrete technical refutation (at least `{limit_rejection_min_chars}` characters for `blocking` or `major` findings).
  - `deferred`, `not_fixed`, or `partial`: only if an issue truly cannot be resolved within Step 8 scope. Leaving any `blocking` or `major` finding `deferred`, `not_fixed`, or `partial` stops the run immediately without retry.

Failure behavior: malformed disposition formatting gets at most 1 retry with feedback. Scope violations, comment-only fixes, forbidden edits, suppressions, or unresolved `blocking`/`major` defects stop the run immediately without retry.

Keep all Step 8 thresholds aligned (`feed >= {limit_feed_duration_s} s`, `load >= {limit_load_duration_s} s` at `{limit_load_rate_hz} Hz`, cold `< {limit_get_image_cold_limit_ms} ms`, warm `< {limit_get_image_warm_limit_ms} ms`, `rtt` `{limit_rtt_stopped_calls}`/`{limit_rtt_streaming_calls}` over `>= {limit_rtt_streaming_min_window_s} s`, eviction `< {limit_eviction_ratio_limit}`).
