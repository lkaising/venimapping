# Step 8 verification fixes

This file gives one disposition for each finding in `verify-review.json`.
All changes are in `src/venimapping_camera/probes/camera_feed_probe.cpp`.
`src/venimapping_camera/CMakeLists.txt` has no change.

## Dispositions

- v1 | fixed | In `camera_feed_probe.cpp`, `Window::record()` now writes `sub_stats_end` from `Window::timed()`, which subtracts the `before.sub` snapshot. `sub_stats_start` is a zero object. The raw feed snapshots move to `sub_stats_raw_start` and `sub_stats_raw_end`, and `startup` adds its evictions and clears. `Window::verify_steady()` applies the delivered, eviction and `queue_evictions * 100 < frames_delivered` checks to the same timed deltas.
- v2 | fixed | In `camera_feed_probe.cpp`, `ArrivalRecorder` keeps only the first raw image after `arm()`, with stamp, both callback clocks, width, height, step, encoding and byte count. `Bringup::check_start()` fails before step 7 if that record is missing or its stamp differs from `frame->host_stamp_ns()`. The consumer clock fallback is gone. Step 8 also requires `raw_mono8()` for the raw record.
- v3 | fixed | In `camera_feed_probe.cpp`, `Window::begin()` and `Window::finish()` save the controller epoch, and the snapshots keep `FrameSourceStats::current_epoch`. `consume()` sets `FeedEvents::left_streaming` on each status read that is not `kStreaming`. `Window::verify_steady()` fails on an epoch change, more than one frame epoch, or any departure from `kStreaming`. `verify_unplug()` keeps its separate epoch 2 rule.
- v4 | fixed | In `camera_feed_probe.cpp`, the polling `Progress` struct is gone. The new `FrameGaps` class records the take time of each frame on the drain thread in `with_drain()`. That thread blocks in `take()` and wakes at each push, so service calls and pacing waits do not hide a gap. `enum_calls()` reports the longest gap, the frame count, sequence skips and the `drain_take` clock, and it keeps the 100 ms limit.
- v5 | fixed | In `camera_feed_probe.cpp`, `Window::new_peak()` compares the end maximum with `before.source.callback_ns_max` and not with the pre-open snapshot. `callback_max_us` is null when the maximum did not rise in the timed window. `source_callback_max_us` keeps the cumulative value, and `verify_steady()` uses the same rule for its callback counter check.
- v6 | fixed | In `camera_feed_probe.cpp`, `stable_stats()` is gone. The new `snapshot()` function creates a one-shot 0 ns wall timer on the single executor node, so it reads `FrameSource::stats()` and `Feed::stats()` together between image callbacks. The probe thread waits at most 2 s through `kSnapshotLimit` and fails after that. A mutex flag stops a late timer callback from reading the source or feed.
- v7 | fixed | In `camera_feed_probe.cpp`, `parse_cli()` stores the first CLI problem and keeps parsing, so later `--output` and `--attempt-id` values still reach the report. Each explicit `--mode` goes through `known_mode()`, an empty value fails, and a second `--mode` fails. `Options::mode_given` makes `read_options()` use the ROS mode parameter only when the caller omits `--mode`.
- v8 | fixed | In `camera_feed_probe.cpp`, the new `utf8_sequence()` function checks each UTF-8 sequence by the RFC 3629 byte ranges. The `Json(std::string_view)` constructor writes `�` for each malformed byte and copies valid sequences unchanged. `parse_cli()` rejects any CLI value that `valid_utf8()` refuses, so a malformed attempt ID fails with a valid JSON report.

## Limits

1. The Step 8 thresholds have no change. The feed lasts at least 30.0 s, and load runs 30.0 s at 69.71556 Hz.
2. The cold limit stays below 2000.0 ms, and the warm limit stays below 67.0 ms.
3. RTT still uses 50 stopped and 50 streaming calls over at least 1.0 s, and the eviction ratio stays below 0.01.
4. This stage had no shell access, so no build or test ran here. The harness build must compile the probe and run clang-tidy.
