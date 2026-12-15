## Task: Repair Failed Gate `{failed}` (`{id}`)

Read the failure detail in the Parameters header and inspect the logs at `{logs}` in the read-only worktree.

Diagnose the root cause and fix only the defect inside the two allowed Step 8 product files (`src/venimapping_camera/probes/camera_feed_probe.cpp` and `src/venimapping_camera/CMakeLists.txt`).

### Strict Repair Rules

- Never weaken checks, add suppressions (`NOLINT`, warning pragmas, `DISABLED_`, `GTEST_SKIP`), or widen the CMake diff outside the temporary `camera_feed_probe` executable target and install line.
- For `includes` failures, remove only unused includes or add missing direct includes without altering unrelated probe logic.
- If the failure cannot be fixed within the two allowed files (for example a production library defect or environment problem), leave both product files unchanged and explain why in `{O}/repairs/{id}.md` so the runner stops cleanly for Logan.

### Required Output and Failure Behavior

- Write `{O}/repairs/{id}.md` (at least `{limit_repair_notes_min_chars}` characters) summarizing the root cause, the exact edits made, and why the fix resolves `{failed}` (or why no in-scope edit is valid).
- Malformed or too-short repair notes get at most 1 retry with feedback. Scope violations, forbidden edits, suppressions, or a no-op repair stop the run immediately.
