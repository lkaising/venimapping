# Step 8 fix dispositions

This stage checked each finding against `camera_feed_probe.cpp`, `CMakeLists.txt`, and the design sections that it cites.
All 28 findings are valid. Each one has a product code change in the two writable files.

## Codex review

- x1 | fixed | `Window::begin()` in camera_feed_probe.cpp samples source and feed counters after the `feed_open` reply. `Window::rate()` divides only the delivered difference by that interval. The `startup` object reports earlier pushes.
- x2 | fixed | `Bringup::check_start()` in camera_feed_probe.cpp records the next sequence before `feed_open` and fails unless the first frame has it. `ArrivalRecorder` reads both receipt clocks at callback entry.
- x3 | fixed | `GuardedGateway` in camera_feed_probe.cpp wraps the controller gateway. In bring-up it counts and refuses each profile write before the driver call. It allows only the FrameStart selector write.
- x4 | fixed | `enum_calls()` in camera_feed_probe.cpp paces the 50 calls on a 30 ms grid outside each timer. It fails on a 100 ms frame gap, an epoch change, or a span under 1 s.
- x5 | fixed | The spin thread in `with_executor()` sets `executor_stopped()` when spin returns before cancel. `check_running()` then throws, so each loop leaves through shutdown. `with_executor()` rethrows the spin exception after the join.
- x6 | fixed | `measure_feed()` in camera_feed_probe.cpp runs `verify_unplug()` for a feed above 30 s. It checks kOutage within 400 ms, an epoch 2 frame after the outage, and an open feed.
- x7 | fixed | The `wedge()` loop in camera_feed_probe.cpp retries only a kStreamWedged refusal at the original epoch. Any other error or a new epoch fails the check. The loop stops after 300 s.
- x8 | fixed | `read_log()` collects the driver `Stream started` and `Stream stopped` times. `analyse_stamps()` in camera_feed_probe.cpp needs one of each, in order, inside the run. Otherwise the condition stays inconclusive.
- x9 | fixed | `WatchedSource` in camera_feed_probe.cpp forwards the controller frame source and times the worker `matched_publishers()` polls. `in_start_match_wait_ms` holds that worker value now.
- x10 | fixed | `Window::record()` in camera_feed_probe.cpp writes `callback_max_us` only if the source maximum rose after the feed opened. Otherwise it writes null. `source_callback_max_us` keeps the cumulative value.

## Claude review

- c1 | fixed | `controlled()` in camera_feed_probe.cpp passes `seconds > kFeedSeconds` to `measure_feed()`, which then runs `verify_unplug()`. The JSON fields `unplug`, `state_changes`, and `epochs` hold the outage evidence.
- c2 | fixed | `read_profile_file()` in camera_feed_probe.cpp declares the profile parameters with no defaults. `mode_rate()` raises the 30 Hz file rate for load and rtt. `mono8()` compares with the loaded size.
- c3 | fixed | `host_check(Object&)` in camera_feed_probe.cpp writes `rmw_implementation`, `rmem_max`, `rmem_default`, and one below-limit flag for each value against 8388608 to the JSON.
- c4 | fixed | `GuardedGateway::writes()` in camera_feed_probe.cpp counts each controller profile write. `check_start()` and `controlled()` write that measured count to `corrective_writes` with the feature names.
- c5 | fixed | `in_start_match_wait_ms` comes from `WatchedSource::wait_ms()`, which times the controller polls. The probe poll before `feed_open` moved to the field `pre_open_match_wait_ms`.
- c6 | fixed | `parse_cli()` in camera_feed_probe.cpp stores `--mode` in the flag loop and calls `validate_mode()` after the loop. So the failure report goes to the `--output` file.
- c7 | fixed | `load()` in camera_feed_probe.cpp writes `recovery_30hz` before the result of `shutdown_phase(low, report)` decides the return.
- c8 | fixed | The header block of camera_feed_probe.cpp marks the probe as temporary and has the project copyright line, like `camera_gateway_probe.cpp`.
- c9 | fixed | The `camera_feed_probe (temporary)` label at CMakeLists.txt line 168 has 80 characters now, like the other block labels.

## Gemini review

- g1 | fixed | `read_status()` in camera_feed_probe.cpp reads TriggerSelector before each status call and writes it back after. `checked_status()` and `confirm_stopped()` use it in every mode.
- g2 | fixed | `mode_rate()` in camera_feed_probe.cpp maps the 30 Hz file rate to 69.7 Hz for rtt. It also accepts 69.7 Hz or 69.71556 Hz as an explicit rate.
- g3 | fixed | `stable_stats()` in camera_feed_probe.cpp repeats `stats()` until `frames_received` holds still and each received frame has one admit or discard count. Each window snapshot uses it.
- g4 | fixed | `Window::verify_steady()` in camera_feed_probe.cpp requires `frames_cleared == 0`, kStreaming at the window end, and a non-null `transport_lost` of 0.
- g5 | fixed | `initial_match()` in camera_feed_probe.cpp returns an empty value at the 5 s limit. Bring-up runs steps 1 to 6 first and fails a missing match at step 7.
- g6 | fixed | `Bringup::steps()` in camera_feed_probe.cpp passes step 9 only when `stream_opened` is true. `check_start()` sets it after a successful `feed_open`.
- g7 | fixed | The rate interval in `Window::begin()` starts after the `feed_open` reply. `wedge()` drains the startup frames with `try_take()` before its 10 s count.
- g8 | fixed | `restore_if_stopped()` in camera_feed_probe.cpp restores 30 Hz when the post-close status reads streaming false. load, rtt, and stamps use it after a reconciliation error.
- g9 | fixed | `parse_cli()` in camera_feed_probe.cpp calls `validate_mode()` after the flag loop. So it stores `--output` and `--attempt-id` before the failure report.

## Thresholds

The fixes keep every Step 8 limit.
`feed` runs 30.0 s at 29 to 31 Hz. `load` runs 30.0 s at 69.71556 Hz and accepts 69 to 70.5 Hz.
Cold `get_image` calls stay under 2000.0 ms. Warm calls stay under 67.0 ms.
`rtt` makes 50 stopped and 50 streaming calls over at least 1.0 s. Queue evictions stay under 1 percent.

## Design notes

1. A `feed` run longer than 30 s is the tier 4 unplug check. The design starts that check with `mode:=feed` and 120 s, so the duration selects the verdict.
2. Bring-up adds a raw best-effort subscription with depth 2, like the adapter reader. A frame that this reader misses falls back to the consumer clocks. Those clocks read later, so the fallback cannot make a failing run pass.
3. The profile still needs Mono8, `TriggerMode` Off, and rate control on. The frame checks count one byte for each pixel, and the rate checks need free run.

## Verification

The shell of this stage could not reach the ROS install or a compiler outside the output root. So this stage did not compile the probe. The `build-2` stage builds it with the full checks.
