# Blind review (Gemini)

This review inspects `src/venimapping_camera/probes/camera_feed_probe.cpp` and `src/venimapping_camera/CMakeLists.txt` at commit `f2628f971de52eaea8c1630d3d3c649fe934db12`. It checks timing windows, counter populations, `get_image` freshness, RTT load, profile restoration, and hardware safety against `docs/architecture/image-acquisition-design.md` and `docs/architecture/image-acquisition-step-8/plan.md`.

## Findings summary

| ID | Severity | File | Line | Summary |
| --- | --- | --- | --- | --- |
| g1 | major | `src/venimapping_camera/probes/camera_feed_probe.cpp` | 1251 | `camera_status()` leaves `TriggerSelector` moved on probe exit |
| g2 | major | `src/venimapping_camera/probes/camera_feed_probe.cpp` | 372 | `read_options()` rejects `acquisition_profile.yaml` and `69.71556 Hz` in `rtt` mode |
| g3 | major | `src/venimapping_camera/probes/camera_feed_probe.cpp` | 737 | `measure_feed()` can read a torn end snapshot where `frames_admitted` exceeds `frames_received` |
| g4 | major | `src/venimapping_camera/probes/camera_feed_probe.cpp` | 662 | `Window::record()` can pass with `frames_cleared > 0`, a stalled stream, or nonzero `transport_lost` |
| g5 | major | `src/venimapping_camera/probes/camera_feed_probe.cpp` | 1409 | `controlled()` waits for matched publishers before `bringup` Part B steps 1 to 4 |
| g6 | minor | `src/venimapping_camera/probes/camera_feed_probe.cpp` | 496 | `Bringup::steps()` marks step 9 verified when steps 1 to 6 fail |
| g7 | minor | `src/venimapping_camera/probes/camera_feed_probe.cpp` | 729 | `measure_feed()` includes pre-reply startup frames in rate numerator without their elapsed time |
| g8 | minor | `src/venimapping_camera/probes/camera_feed_probe.cpp` | 1367 | `load()` and `rtt` skip 30 Hz restoration on non-clean shutdown and `load()` drops `recovery_30hz` |
| g9 | minor | `src/venimapping_camera/probes/camera_feed_probe.cpp` | 302 | `parse_cli()` throws on invalid `--mode` before parsing later `--output` and `--attempt-id` flags |

## Findings

### g1: `camera_status()` leaves `TriggerSelector` moved on probe exit

Severity is major in `src/venimapping_camera/probes/camera_feed_probe.cpp` at line 1251.

The driver `status` service loops over every `TriggerSelector` value and leaves `TriggerSelector` on the last entry (`driver:vimbax_camera/src/vimbax_camera.cpp:1452-1473`). `confirm_stopped()` calls `probe.camera_status()` at line 1251 during shutdown of every probe mode without restoring `TriggerSelector`. `Bringup::check_profile()` at line 558, `round_trips()` at line 849, and `stamps()` at line 1292 also call `probe.camera_status()` without restoring `TriggerSelector`.

`camera_settings.xml` sets `TriggerSelector` to `FrameStart`. Every probe mode exits with `TriggerSelector` moved away from `FrameStart`. That drift risks misdirected `TriggerMode` writes (Design section 4, c2) and post-run baseline drift.

Restore `TriggerSelector` to its prior value or `FrameStart` after each `camera_status()` call.

### g2: `read_options()` rejects `acquisition_profile.yaml` and `69.71556 Hz` in `rtt` mode

Severity is major in `src/venimapping_camera/probes/camera_feed_probe.cpp` at line 372.

`read_options()` sets `target` to `69.7` Hz (`kFastRate`) for `rtt` mode at line 373. Line 380 rejects any `profile.acquisition_frame_rate` outside `0.001` Hz of `69.7`. `acquisition_profile.yaml` sets `profile.acquisition_frame_rate` to `30.0`, and Design section 11 sets a rate parameter override only for `load` mode.

Running `rtt` with `acquisition_profile.yaml` reads `30.0` and aborts before any RPC runs. Passing `69.71556` Hz from Design section 4 and `load` mode also aborts because `69.71556` differs from `69.7` by `0.01556` Hz. `round_trips()` itself accepts measured streaming rates from `60` to `72` Hz at line 870.

In `rtt` mode, promote the `30.0` Hz base profile to the fast rate. Accept both `69.7` Hz and `69.71556` Hz.

### g3: `measure_feed()` can read a torn end snapshot where `frames_admitted` exceeds `frames_received`

Severity is major in `src/venimapping_camera/probes/camera_feed_probe.cpp` at line 737.

`measure_feed()` calls `session.frames->stats()` at line 737 while frames arrive at `30` Hz or `69.7` Hz before `feed.close()` at line 738. `FrameFanout::stats()` loads `frames_received_` and `frames_admitted_` as separate unlocked atomics at `frame_fanout.cpp:324-325`. The executor thread increments both counters in `FrameFanout::on_message()` at `frame_fanout.cpp:362` and `404`.

If one frame completes admission between those two atomic loads, `window.after` records `frames_admitted` greater than `frames_received`. The same tear affects the `load.recovery_30hz` delta `admitted > received`. `Window::record()` writes that contradictory `source_stats_end` object to JSON at line 651 and then fails `admitted <= received` at line 660 on a healthy stream.

Retry the `end`, `sub`, and `after` snapshot in a bounded loop until the counter deltas satisfy `admitted <= received`.

### g4: `Window::record()` can pass with `frames_cleared > 0`, a stalled stream, or nonzero `transport_lost`

Severity is major in `src/venimapping_camera/probes/camera_feed_probe.cpp` at line 662.

`Window::record()` checks `sub.queue_evictions + sub.frames_cleared <= sub.frames_delivered` at line 662 and does not require `sub.frames_cleared == 0`. `measure_feed()` reads `sub` before `feed.close()`, so `frames_cleared` rises only when `AcquisitionController` calls `close_admission()` during a silence stall, outage, or stream failure. `Window::record()` also does not verify `controller->status().state == StreamState::kStreaming` at window end. A brief stall and restart during a `30` s window can stay above `29` Hz and pass falsely.

Line 679 checks `before.transport_lost && before.transport_lost == after.transport_lost`. That comparison verifies zero delta across the window, not `*after.transport_lost == 0` as required by Design section 11 and `plan.md` section 5. A nonzero `transport_lost` acquired before `measure_feed()` (for example during `load.high_rate` shutdown) passes silently.

Require `sub.frames_cleared == 0`, `StreamState::kStreaming` at window end, and `*after.transport_lost == 0`.

### g5: `controlled()` waits for matched publishers before `bringup` Part B steps 1 to 4

Severity is major in `src/venimapping_camera/probes/camera_feed_probe.cpp` at line 1409.

`controlled()` calls `wait_for(frames->matched_publishers() >= 1, 5s)` at line 1409 before `with_executor()`, `Bringup::check_driver()`, and `Bringup::check_graph()`. Design section 10 Part B orders driver parameter checks in steps 1 to 3 and publisher count in step 4.

If `image_raw` has zero publishers, `controlled()` throws at line 1409 before any Part B step runs. `run()` then constructs `part_b_steps` at line 1506 with `completed` equal to `0`. That JSON output blames step 1 (`use_ros_time`) for the missing publisher and marks step 4 (`Publisher count`) as `"Did not run"`. It also omits the driver parameter fields.

In `bringup` mode, run the publisher match wait after steps 1 to 5 or inside step 7.

### g6: `Bringup::steps()` marks step 9 verified when steps 1 to 6 fail

Severity is minor in `src/venimapping_camera/probes/camera_feed_probe.cpp` at line 496.

`Bringup::steps()` computes `ok` as `stopped` for index `9` at line 496 without checking `completed`. If any step from 1 to 6 fails, `check_start()` never opens a feed and `controlled()` still runs `shutdown_phase()` at line 1450. `shutdown_phase()` observes the idle camera and returns `true`. `part_b_steps` then reports step 9 (`Stream stop`) as `passed: true` and `"Verified"` while steps 7 and 8 report `"Did not run"`.

Mark step 9 passed only when `completed >= 7` and `stopped` is `true`.

### g7: `measure_feed()` includes pre-reply startup frames in rate numerator without their elapsed time

Severity is minor in `src/venimapping_camera/probes/camera_feed_probe.cpp` at line 729.

`measure_feed()` reads `window.before` before `feed_open()` at line 729 and records `window.start` after `feed_open()` returns at line 731. Design section 4 and section 8 show that `3` to `5` frames arrive during the `79` ms before the `stream_start` reply. `Window::record()` divides total `sub.frames_delivered` by `end - start` at line 658, omitting those `79` ms from the denominator.

On the `10` s `load.recovery_30hz` window, `3` pre-reply frames raise `measured_rate_hz` by about `0.3` Hz (`1` percent). That upward bias can mask a `28.7` Hz stream or push a slow start reply over `31` Hz. `wedge()` lines 923 to 941 carry the same startup-frame bias over `10` s. Reading `window.before` before `feed_open()` also folds any pre-admission frames during a corrective `stream_stop` into `discarded_admission`.

Align the rate numerator with the timed steady-state interval after `feed_open()`. Drain startup frames before timing `wedge()`.

### g8: `load()` and `rtt` skip 30 Hz restoration on non-clean shutdown and `load()` drops `recovery_30hz`

Severity is minor in `src/venimapping_camera/probes/camera_feed_probe.cpp` at line 1367.

`shutdown_phase()` returns `false` when `confirm_stopped()` sees a nonempty `last_reconciliation` error even if `probe.camera_status()` confirmed `streaming` is `false`. `load()` returns early at lines 1368 and 1388 on that `false` result and skips `restore_rate()`. `controlled()` skips `restore_rate()` for `rtt` at line 1451, and `stamps()` skips it at line 1312 under the same condition. That early exit can leave the stopped camera at `69.71556` Hz or `69.7` Hz.

Returning at line 1388 in `load()` also skips line 1390 and omits `recovery_30hz` diagnostics from the JSON output.

Record `recovery_30hz` before checking `shutdown_phase()`. Run `restore_rate()` when `status_after_close_known` is `true` and `status_after_close_streaming` is `false`.

### g9: `parse_cli()` throws on invalid `--mode` before parsing later `--output` and `--attempt-id` flags

Severity is minor in `src/venimapping_camera/probes/camera_feed_probe.cpp` at line 302.

`parse_cli()` calls `validate_mode()` inside the flag loop at line 302. If an invalid `--mode` appears before `--output PATH` or `--attempt-id ID`, `parse_cli()` throws before storing those values. `Report::finish()` then writes the failure JSON to `stdout` instead of `PATH` with empty `mode` and `attempt_id` fields.

Parse every CLI flag first. Call `validate_mode()` after the loop.

## Verified areas without defects

- `src/venimapping_camera/CMakeLists.txt` preserves the base file verbatim and adds only `camera_feed_probe` and its `lib/${PROJECT_NAME}` install rule. It leaves `venimapping_camera_acquisition` and package exports unchanged.
- `image_calls()` (lines 775 to 823) records `request_end_ns` before the async `stream_stop` wait to `kIdle`. It spaces `10` cold calls by at least `2.0` s after `kIdle`. It drains an active feed during `10` warm calls and enforces `receive_seq > frames_received_before`, `< 2000` ms cold, and `< 67` ms warm.
- `round_trips()` and `enum_calls()` (lines 825 to 875) verify `0` frames during `50` stopped calls. They run `50` streaming calls inside a `>= 1.5` s drained window at `60` to `72` Hz. They compute exact integer-based medians, nearest-rank `p95` (`times.at(47)`), and the Step 9a trigger (`streaming - stopped > 10'000'000`).
- `Bringup::check_profile()` (lines 556 to 585) runs `support::read_profile()` with zero corrective writes before `check_start()` calls `feed_open()`. `Bringup::check_start()` verifies `< 2000` ms first-frame latency and `|receipt - host_stamp_ns| <= 1` s on `CLOCK_REALTIME`.
- The probe passes `FeedOptions{.capacity = 4}` in `feed`, both `load` phases, `with_drain()`, `bringup`, and `wedge`. `measure_feed()` reads `FrameSubscriptionStats` before `feed.close()`, and `Window::record()` enforces `queue_evictions * 100 < frames_delivered`.
- `Json` serialization (lines 41 to 99) encodes counters and nanosecond timestamps as exact integers and suppresses non-finite doubles.
