## Task: Blind Review (Gemini)

You are performing an independent blind review on the frozen product snapshot commit `{snapshot_commit}`.

You have access ONLY to the frozen product snapshot repository and reference files. Do not reference or assume any other review or remediation output.

### Review Focus (Gemini Emphasis)

You may flag any legitimate in-scope defect. Give extra emphasis to experimental validity, hardware assumptions, timing windows, counter populations, cold versus warm acquisition, actual image load during RTT, profile restoration, false passes, and misleading evidence.

Inspect `src/venimapping_camera/probes/camera_feed_probe.cpp` and `src/venimapping_camera/CMakeLists.txt` against `{DESIGN}` sections 4, 6, 8, 10, 11, and 13 and `{H}/plan.md`:

1. Experimental validity and timing windows: verify monotonic `steady_clock` integer nanoseconds without premature rounding, `CLOCK_REALTIME` receipt vs `host_stamp_ns` in `bringup` (`<= 1 s`), T12 `match_time_ms` (`<= {limit_match_time_limit_ms}` ms) and `in_start_match_wait_ms`, and that `feed`/`load` start and end windows exclude startup corrective writes and stop-time discards.
2. Counter populations and false-pass defense: verify exact `FrameSourceStats` fields (`frames_received`, `frames_admitted`, `discarded_layout`, `discarded_stamp_basis`, `discarded_admission`, non-null `transport_lost`, `callback_ns_max`, `callback_ns_total`), `FrameSubscriptionStats` snapshot order before `feed.close()`, `FeedOptions{.capacity = 4}` in `feed` and both `load` phases so the 3 to 5 pre-`stream_start`-reply startup frames (Design section 8) do not false-fail the `< {limit_eviction_ratio_limit}` eviction gate on the 10 s `load.recovery_30hz` window, real eviction ratio `< {limit_eviction_ratio_limit}`, and non-contradictory finite JSON output.
3. Cold versus warm `get_image` integrity: verify genuinely cold calls starting and ending in `kIdle` spaced `{limit_get_image_cold_spacing_s}` s apart (with `request_end_ns` recorded before async `stream_stop` wait), warm calls with an actively drained feed, and strict `receive_seq > frames_received_before` freshness rather than comparing only against the prior returned frame.
4. Actual image load during `rtt`, profile restoration, and hardware safety: verify `{limit_rtt_stopped_calls}` stopped calls with 0 frames received, `{limit_rtt_streaming_calls}` calls inside a verified `>= {limit_rtt_streaming_min_window_s}` s window at `{limit_rtt_streaming_rate_hz}` Hz while draining real frames, zero corrective writes masking a bad reopen in `bringup`, `TriggerSelector` safety around `camera_status()`, and verified 30 Hz restoration after `load` and `rtt`.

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
