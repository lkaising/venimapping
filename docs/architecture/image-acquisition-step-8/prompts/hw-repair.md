## Task: Repair Failed Hardware Check `{failed}` (`{id}`)

Read the hardware failure detail in the Parameters header and inspect the rig logs and raw JSON artifacts in `{logs}` in the read-only worktree.

Never start `vimbax_camera_node` or touch camera hardware during this task.

### Strict Hardware Repair Scope

You may edit ONLY `src/venimapping_camera/probes/camera_feed_probe.cpp` and `src/venimapping_camera/CMakeLists.txt` when the logs demonstrate an unambiguous in-scope probe defect (such as JSON schema mismatch, CLI parsing bug, incorrect frame draining, or probe shutdown bug).

If the failure points to a production library bug, bring-up configuration defect, driver bug, camera hardware fault, or unexplained loss, rate, or latency failure:

- Do NOT invent workarounds, loosen thresholds, skip checks, or fake results.
- Leave both product files unchanged and document the exact evidence in `{O}/repairs/{id}.md` so the runner stops immediately for Logan.

Keep all limits exact (`feed >= {limit_feed_duration_s} s`, `load >= {limit_load_duration_s} s` at `{limit_load_rate_hz} Hz`, cold `< {limit_get_image_cold_limit_ms} ms`, warm `< {limit_get_image_warm_limit_ms} ms`, `rtt` `{limit_rtt_stopped_calls}`/`{limit_rtt_streaming_calls}` over `>= {limit_rtt_streaming_min_window_s} s`, eviction `< {limit_eviction_ratio_limit}`).

### Required Output and Failure Behavior

- Write `{O}/repairs/{id}.md` (at least `{limit_repair_notes_min_chars}` characters) documenting the failure analysis and exact changes (or why no in-scope edit is valid).
- Malformed or too-short repair notes get at most 1 retry with feedback. Scope violations, forbidden edits, suppressions, or a no-op repair stop the run immediately.
