# Step 7 implementation notes

These notes cover design step 7, "Silence, outage, and wedge recovery". Paths are relative to `src/venimapping_camera/`. I did not run a build, a test, `tidy.sh`, or `audit-includes.sh`. The runner runs them.

## Changed files

### `include/venimapping_camera/acquisition_controller.hpp`

1. The comment on `ControllerOptions::linger` now says that the value is 0 ms or more and that a positive value keeps a streaming stream running. It cites sections 8 and 15 (L6).
2. The file has no non-comment change.

### `src/acquisition_controller.cpp`

1. `validate()` rejects `options.linger < 0 ms` with `kInvalidArgument`. It accepts 0 ms and each positive value, also `milliseconds::max()`.
2. `Impl` passes `options.linger` to the `StreamSession` constructor.

### `src/acquisition_support/stream_session.hpp`

1. The constructor takes `std::chrono::milliseconds linger` between the profile and the control block.
2. `StartFailure` has a new `FailureStage` field: `kNone`, `kReadback`, `kChecks`, or `kRecovered`. A start sequence with no request uses the stage to pick the next state.
3. New members: `linger_`, `silence_threshold_`, `admitted_at_open_`, `idle_frames_baseline_`, `wedge_saw_not_true_`, and the absolute deadlines `next_tick_`, `poll_at_`, `linger_until_`, and `fallback_at_`.
4. New private methods for the timers, silence, the stall cycle, the polls, the reconnect, the wedge change signal, and `apply_state`.
5. The class stays worker-only and has no mutex.

### `src/acquisition_support/stream_session.cpp`

1. `serve()` reads the no-user baseline and sets the first tick at worker start. Each loop does these steps in this order:
   1. Wait with `control_->wait_until(next_wake())`. `next_wake()` is the earliest of `next_tick_`, `poll_at_`, `linger_until_`, and `fallback_at_`.
   2. If `wake.stop` is set, run the shutdown steps and exit.
   3. Process releases.
   4. Handle the request, then drain the releases again.
   5. If no stop is requested, run `run_due_work()`.
2. `run_due_work()` runs the tick, the linger deadline, the reconnect fallback, and the poll, in that order. It checks `control_->stop_requested()` between them.
3. The tick runs only when `now >= next_tick_`. `next_tick_` then moves forward by whole 100 ms periods past `now`, so a slow gateway call causes no burst of ticks.
4. The tick runs one check for each state:
   1. `kIdle`: the no-user check.
   2. `kStreaming`: the silence check.
   3. `kStalled`: a first-frame check.
   4. `kOutage` and `kConnectionUnknown` with an open reconnect admission: a first-frame check.
5. The silence threshold is `max(250 ms, 5 / frame_rate_hz)`. The constructor computes it once. A five-period value at or above the largest steady duration clamps to `steady_clock::duration::max()`.
6. `clamped_after()` saturates each deadline at `steady_clock::time_point::max()`. The linger deadline and the reconnect fallback deadline use it.
7. The start sequence is split into `read_synced()`, `correct_profile()`, and `finish_start_sequence()`. Reconnect step 5 calls `finish_start_sequence()` with the first reconnect readback, so it makes no duplicate readback. The call order of a request start sequence does not change.
8. `open_and_start()` reads `admitted_at_open_` just before `open_admission`. It no longer sets the state. `prepare_stream()` applies `kStreaming` after a cold start, so `handle_request()` still publishes the state and the lease count in one locked section.
9. `apply_state()` keeps the timers in step with the state:
   1. Each entry to `kIdle` re-reads the baseline and clears all timers. It has no early return for `next == state_`.
   2. Entry to `kOutage` or `kConnectionUnknown` schedules the poll at `now + 250 ms`.
   3. Entry to `kWedged` clears the linger and the fallback, clears `wedge_saw_not_true_`, and schedules the first poll at `now + 250 ms`.
10. `run_last_release()` starts a linger only from `kStreaming` with `linger_ > 0 ms`. A new lease clears `linger_until_` in `handle_request()`.
11. `poll_wedge()` makes exactly one confirmation `stream_stop()` at each change signal. It does not call `recover_from_stream_failure()`, and it does not change `last_error`.

### `CMakeLists.txt`

No change. I did not create `src/acquisition_support/stream_recovery.cpp`.

### `test/controller_test_support.hpp`, `.cpp`

1. `kSlowRateHz` (5.0), `options_at_rate()`, and `options_with_linger()`.
2. `wait_for_state()`, a bounded wait for one `status().state`.

### `test/controller_recovery_test.cpp`

1. The 4 step 5 cases do not change.
2. The file adds the 16 step 7 cases: `StartFailClearsQueue`, `ConsumerDuringFailingStart`, `NoUserStopFails`, `WedgeCleared`, `WedgePollErrorKeepsWedge`, `WedgeConfirmMinus3`, `SilenceToOutage`, `ConnectionUnknown`, `RequestDuringOutage`, `ReconnectNewEpoch`, `ReconnectProfileChanged`, `ReconnectNoRestart`, `Stall`, `FaultedRetry`, `NoUserStreamStopped`, and `Linger`.
3. All 16 cases use `TEST_F(Controller, ...)`. With the other files, `test_acquisition_controller` holds 59 `Controller.*` cases.

### `test/controller_leases_deadlines_test.cpp`

1. `FrameAfterDeadlineRejected` uses a local 5 Hz `Rig` and sets the fake `AcquisitionFrameRate` to 5.0 before `start()`. A new check proves that no `stream_stop` came before the steps. The 8 steps do not change.
2. `ExpiredInQueue` injects one frame from `on_stream_start`, so silence does not fire after the 1 s block.

### `test/controller_lifecycle_test.cpp`

`FeedCloseThenDestroy` uses a local 5 Hz `Rig` with the fake `AcquisitionFrameRate` at 5.0. The 300 ms no-stop window does not change.

### `test/acquisition_controller_stress_test.cpp`

1. `OptionValidation` rejects `-1 ms` with `kInvalidArgument`. It accepts 1 ms, 500 ms, and `milliseconds::max()`.
2. `RandomizedChaos` gives odd rounds a 30 ms linger. `inject_faults` adds four `connection_status` results: `false`, -3, a gateway timeout, and `true`. The fault pick range grows from 0 to 15 to 0 to 19. Frame injection still runs every 1 ms.
3. `SilenceThresholdScaling` checks 60, 30, 10, and 8 Hz (250, 250, 500, and 625 ms). It also checks 1e-12 Hz, where the threshold clamps and silence never fires. The five cases run at the same time on separate rigs.
4. `RecoveryLingerShutdownRace` runs the five scenarios with fixed run counts:
   1. Linger expiry against `feed_open` and `get_image`, 12 runs.
   2. Linger expiry against `shutdown()` and destroy, 12 runs.
   3. Teardown during the `kOutage` poll, 2 runs.
   4. Teardown during the `kWedged` poll and its confirmation stop, 2 runs.
   5. Teardown during the stall stop, the stall readback, and the stall `stream_start`, 3 runs.
5. The file holds 22 `ControllerStress.*` cases.

## Design choices

1. I kept all step 7 code in `stream_session.cpp` and did not create `stream_recovery.cpp`. This keeps `CMakeLists.txt` unchanged and keeps each `#include` already proven by the include audit.
2. A poll result other than `true` in `kOutage` or `kConnectionUnknown` sets the state again from that result. `false` and -3 give `kOutage`. Another error gives `kConnectionUnknown`. The design names the state only at the silence check. A fresh value in `status()` helps the consumer.
3. The worker schedules each poll 250 ms after the previous poll call returns, not 250 ms after the previous poll deadline.
4. In one loop, the timer work runs in this order: tick, linger, fallback, poll. The linger deadline is checked after the tick, so a silence check during a linger runs first and cancels the linger.
5. The stall first-frame check runs right after a successful stall `stream_start`, and on each tick. The reconnect first-frame check runs on each tick and at the fallback deadline. So a first frame moves the state to `kStreaming` within one 100 ms tick.
6. A silence check that finds no lease in `kStreaming` runs the linger-silence rule. Only a linger leaves `kStreaming` with no lease, so this branch has no other case.
7. A readback failure in a recovery start sequence that is not a reconnect goes to `kFaulted`. This covers the stall cycle and the start after a wedge clear. Section 8, "Configuration order and readback", rule 3, says "Other recoveries enter `kFaulted`".
8. A recovery start sequence keeps the step 5 `fail_start()` rule for `last_error`. If a corrective write failed first, `last_error` keeps the write error and not the later check error.
9. `connection_status()` errors from a silence check or a poll do not go to `last_error`. The design names no record for them. Only reconnect readback errors and reconnect match failures go to `last_error`.
10. After a confirmation stop clears a wedge with leases, the state stays `kWedged` until the start sequence ends. The start sequence then sets `kStreaming`, `kFaulted`, or the failure recovery state.
11. Reconnect step 4 gets the bit depth from `check_final_reading()`. The readback matched the profile, so the check passes. A failure there goes to `kFaulted`.
12. A shutdown check comes before each gateway call of a recovery step: the silence and poll `connection_status()`, the no-user stop, the stall stop, the linger-silence stop, and the confirmation stop. The start sequence keeps its check points. The last-release stop and the reconciliation stop keep their step 5 behavior with no added check, so the step 5 stop counts do not change.
13. The no-user check also requires an empty lease set. In `kIdle` the set is always empty, so this changes nothing in normal use.

## Unclear points and conflicts

1. The section 11 `[A]` note says the controller suite takes "a few seconds". With the 16 step 7 cases, I estimate about 20 s in a plain build, because the recovery cases wait for real 250 ms thresholds and polls. The exit check allows 30 s.
2. `Controller.WedgeOnStartTimeout` (step 5) compares the gateway log size around one `feed_open` in `kWedged`. Step 7 adds a wedge poll 250 ms after the wedge entry. The test window is a few milliseconds, so a poll in it needs a very slow host. I did not change the step 5 test.
3. `Controller.RequestDuringOutage` says "the poll gives true 200 ms after the request". The test sends the request 50 ms after the fourth `false` poll, so the fifth poll comes about 200 ms later. The test does not assert the 200 ms value, because the poll period sets it.
4. The design table says that admission is open in `kStalled`. If the stall `stream_start` succeeds, this is true. If the cycle fails, the state is not `kStalled`, so the table holds.
5. `controller_lifecycle_test.cpp` already detects a sanitizer to choose 20 or 3 lifecycle runs, as section 11 asks. I added no sanitizer detection.
6. `FakeCameraGateway::script()` cannot be cleared, and a drained `connection_status` script returns `true`. So `SilenceToOutage` and `ConnectionUnknown` script 8 results, which keep the state for about 2 s.

## Areas for close review

1. `serve()` and `run_due_work()` in `stream_session.cpp`: the order of the release drains, the tick advance, and the stop checks.
2. `apply_state()` and its callers. `prepare_stream()` calls `apply_state()` without a publish, because `handle_request()` publishes the state and the lease count together. Every other caller uses `set_state()`.
3. `finish_recovery_start()`: `kRecovered` keeps the state that `recover_from_stream_failure()` set. A later timer reset would lose the outage poll. For that reason, `run_reconnect()` resets no timer after `finish_start_sequence()`.
4. `poll_wedge()`: one confirmation stop for each change signal, and no change to `last_error`.
5. The timing checks in the tests:
   1. `SilenceToOutage` and `ConnectionUnknown`: less than 400 ms from the `feed_open` return.
   2. `WedgePollErrorKeepsWedge`: the next poll within 300 ms plus the 50 ms tolerance.
   3. `ReconnectNoRestart`: 250 ms within the 50 ms tolerance between the second and third `open_admission`.
   4. `Linger`: 500 ms within the 50 ms tolerance from the `get_image` return to the linger stop.
   5. `SilenceThresholdScaling`: from 50 ms before to 250 ms after each threshold.
6. `RandomizedChaos` has a wider fault pick range, so the fixed seed now gives a different fault sequence.
7. I could not compile the code in this task. Check the new `std::expected` conversions in `keep_driver_restart()` and the `std::chrono` arithmetic in `run_due_work()` and `silence_threshold()`.
