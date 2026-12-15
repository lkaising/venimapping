## Task: Resolve Verification Review Findings (Claude)

Read `{O}/verify-review.md` and `{O}/verify-review.json` in the read-only worktree.

Resolve every valid finding in `src/venimapping_camera/probes/camera_feed_probe.cpp` and `src/venimapping_camera/CMakeLists.txt` under the output root. Stay strictly within the two allowed product files and keep the CMake diff verbatim-preserving.

### Required Disposition Format in `{O}/verify-fixes.md`

Include exactly one unique structured disposition line for EVERY finding ID (`v*`) from `verify-review.json` using this pipe-delimited format:

`- <id> | <status> | <concrete evidence or rationale>`

Rules and numeric limits:

- Every finding ID must appear once (duplicate disposition lines fail validation).
- Every disposition requires at least `{limit_disposition_min_chars}` characters of concrete evidence.
- Allowed `<status>` values:
  - `fixed`: explain the exact code change. For `blocking` or `major` findings, cite concrete file or symbol evidence (containing `camera_feed_probe.cpp`, `CMakeLists.txt`, `::`, `(`, or `line`). Marking any finding `fixed` requires a real non-comment product code change.
  - `duplicate`: cite a valid canonical `v*` finding ID (for example `duplicate of v1`).
  - `rejected`: give a concrete technical refutation (at least `{limit_rejection_min_chars}` characters for `blocking` or `major` findings).
  - `deferred`, `not_fixed`, or `partial`: leaving any `blocking` or `major` finding `deferred`, `not_fixed`, or `partial` stops the run immediately without retry.

Failure behavior: malformed disposition formatting gets at most 1 retry with feedback. Scope violations, comment-only fixes, forbidden edits, suppressions, or unresolved `blocking`/`major` defects stop the run immediately without retry.

Preserve all Step 8 thresholds (`feed >= {limit_feed_duration_s} s`, `load >= {limit_load_duration_s} s` at `{limit_load_rate_hz} Hz`, cold `< {limit_get_image_cold_limit_ms} ms`, warm `< {limit_get_image_warm_limit_ms} ms`, `rtt` `{limit_rtt_stopped_calls}`/`{limit_rtt_streaming_calls}` over `>= {limit_rtt_streaming_min_window_s} s`, eviction `< {limit_eviction_ratio_limit}`).
