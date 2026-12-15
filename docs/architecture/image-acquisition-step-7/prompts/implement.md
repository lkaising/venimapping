## Task: implement design step 7

Read the design sections named in "Your role" before you edit any file. Read
the current step 6 files in `src/venimapping_camera/` in the worktree:

1. `include/venimapping_camera/acquisition_controller.hpp` and
   `src/acquisition_controller.cpp`.
2. `src/acquisition_support/control_block.{hpp,cpp}`,
   `stream_session.{hpp,cpp}`, `lease_link.{hpp,cpp}`, and
   `profile_readback.{hpp,cpp}`.
3. `include/venimapping_camera/frame_source.hpp` and
   `src/frame_support/frame_fanout.{hpp,cpp}`.
4. `test/fakes/test_clock.{hpp,cpp}`, `fake_frame_source.{hpp,cpp}`, and
   `fake_camera_gateway.{hpp,cpp}` (read-only).
5. `test/controller_test_support.{hpp,cpp}`, `controller_recovery_test.cpp`,
   `controller_leases_deadlines_test.cpp`, `controller_lifecycle_test.cpp`, and
   `acquisition_controller_stress_test.cpp`.

## Writable files

Edit copies under the output root. Paths are relative to
`src/venimapping_camera/`. You may create only one optional new file:
`src/acquisition_support/stream_recovery.cpp`.

1. `include/venimapping_camera/acquisition_controller.hpp`
2. `src/acquisition_controller.cpp`
3. `src/acquisition_support/stream_session.hpp`
4. `src/acquisition_support/stream_session.cpp`
5. `src/acquisition_support/stream_recovery.cpp` (optional new file)
6. `CMakeLists.txt`
7. `test/controller_recovery_test.cpp`
8. `test/controller_leases_deadlines_test.cpp`
9. `test/controller_lifecycle_test.cpp`
10. `test/controller_test_support.hpp`
11. `test/controller_test_support.cpp`
12. `test/acquisition_controller_stress_test.cpp`

Follow these strict file guards:

1. `acquisition_controller.hpp`: update only the stale comment on
   `ControllerOptions::linger` (line 41). Make zero non-comment edits. The
   `header-scope` check fails on any non-comment diff.
2. `CMakeLists.txt`: leave it untouched if you do not create
   `src/acquisition_support/stream_recovery.cpp`. If you create
   `src/acquisition_support/stream_recovery.cpp`, add only
   `src/acquisition_support/stream_recovery.cpp` to
   `add_library(venimapping_camera_acquisition ...)`. Make no other change.

## Implementation rules

1. Linger validation and clamping (`acquisition_controller.cpp`,
   `stream_session.{hpp,cpp}`):
   1. In `validate()`, accept `options.linger >= 0 ms` and reject
      `options.linger < 0 ms` with `AcquisitionCode::kInvalidArgument`.
   2. Pass `options.linger` into `StreamSession`.
   3. Clamp `now + linger` against `steady_clock::time_point::max()` so large
      linger values cannot overflow.
2. Worker loop, absolute deadlines, and order (`stream_session.{hpp,cpp}`,
   optional `stream_recovery.cpp`):
   1. Keep `StreamSession` worker-only and mutex-free.
   2. Use absolute `std::chrono::steady_clock::time_point` deadlines for the
      100 ms tick, the 250 ms poll, linger expiry, and the reconnect fallback.
   3. Wait with `control_->wait_until(earliest)` where `earliest` is the
      minimum of the tick deadline and all active timer deadlines.
   4. Do not push the tick deadline back when a request or release wakes the
      worker. Advance `next_tick_` past `now` only when `now >= next_tick_`.
      Never run a burst of catch-up ticks after a slow gateway call.
   5. In each loop iteration, check `wake.stop` first. Next, process releases.
      Then handle `wake.request`. After `handle_request()`, drain
      `process_releases()` again before tick and timer work. An abandoned
      `Feed` delivery posts its release during `handle_request()`, so running
      silence checks before that drain breaks `FeedOpenDeadline` and
      `DeadlinePassed`. Check `control_->stop_requested()` before tick and
      timer work.
3. No-user stream stop (`kIdle` only):
   1. Read `idle_frames_baseline_ = frames_.stats().frames_received` at worker
      start (`serve()` entry). Re-read it on EVERY entry to `kIdle`, whether
      `stop_confirmed_` is true or false, and after each confirmed stop in
      `kIdle`. Also re-read it on a `kIdle -> kIdle` transition after a
      no-user stop fails with -3. Do not early-return on `next == state_`
      before refreshing the baseline. Without this refresh, a -3 failure
      repeats on every tick.
   2. Run the no-user check ONLY in `kIdle`. Never run it in `kWedged`, during
      a linger, or while a lease exists.
   3. On a tick in `kIdle`, if `frames_.stats().frames_received` rose above the
      baseline, set `stop_confirmed_ = false` and call `gateway_.stream_stop()`.
      On success, set `stop_confirmed_ = true` and re-read the baseline. On
      failure, run `recover_from_stream_failure` (which re-reads the baseline
      when entering `kIdle`, or enters `kWedged`).
4. Silence detection (`kStreaming` only):
   1. Run silence checks ONLY in `kStreaming` (including a linger with no
      lease). Never run silence checks in `kStalled`, `kFaulted`, `kOutage`,
      `kConnectionUnknown`, or `kWedged`.
   2. Compute the silence threshold as `max(250 ms, 5 / profile_.frame_rate_hz)`,
      clamped against duration overflow for very small positive frame rates.
   3. Compute silence start as the later of `admission_opened_at_` and
      `frames_.stats().last_admitted` (when present).
   4. When `now - silence_start >= threshold` with active leases: call
      `frames_.close_admission()`, then call `gateway_.connection_status()`.
      On `false` or driver error -3, enter `kOutage` and schedule the 250 ms
      poll. On another error, enter `kConnectionUnknown` and schedule the
      250 ms poll. On `true`, enter `kStalled` and run the one stall cycle.
5. Linger and linger-silence policy:
   1. Start a linger ONLY on the last release from `kStreaming` when
      `linger_ > 0 ms`. Keep `kStreaming` and admission open, and set the
      absolute linger deadline.
   2. Last release from `kFaulted`, `kStalled`, `kOutage`, `kConnectionUnknown`,
      or `kWedged` starts no linger.
   3. A new request during a linger attaches in `kStreaming` and cancels the
      linger deadline.
   4. At the linger deadline with no lease, cancel the linger and run the
      normal last-release stop. That stop calls `close_admission()`, calls
      `stream_stop()` if unconfirmed, enters `kIdle` on success, and runs
      failure recovery on error.
   5. If silence fires during a linger with no lease, call `close_admission()`,
      cancel the linger, and call `connection_status()`. On `true`, call
      `stream_stop()` (running failure recovery on failure) and enter `kIdle`
      on success. On any other result (`false`, -3, or error), enter `kIdle`
      with `stop_confirmed_ = false` and make no `stream_stop()` call.
6. `kStalled` cycle and promotion:
   1. Admission closes before `connection_status()` returns `true`. In
      `kStalled`, call `stream_stop()`. On failure, run
      `recover_from_stream_failure`. On success, set `stop_confirmed_ = true`.
   2. Run the start sequence with `request = nullptr`. Read
      `admitted_at_open_ = frames_.stats().frames_admitted` right before
      `open_admission`.
   3. If the start sequence succeeds, STAY in `kStalled` (do not set
      `kStreaming` yet) unless `frames_.stats().frames_admitted > admitted_at_open_`.
      If the start sequence fails at readback or steps 4 to 6, record
      `last_error` and enter `kFaulted`. If `stream_start` fails,
      `recover_from_stream_failure` sets `kOutage`, `kFaulted`, or `kWedged`.
   4. Because silence checks never run in `kStalled`, continued silence makes
      no more gateway calls. On any tick in `kStalled` where
      `frames_.stats().frames_admitted > admitted_at_open_`, set `kStreaming`.
7. Outage, connection unknown, and reconnect:
   1. On entry to `kOutage` or `kConnectionUnknown` (including from -3 with
      active leases in `recover_from_stream_failure`), schedule the 250 ms
      `connection_status()` poll at `now + 250 ms`.
   2. On last release in `kOutage` or `kConnectionUnknown`, call
      `close_admission()`, cancel poll and reconnect fallback, keep
      `stop_confirmed_ = false`, and enter `kIdle` with no `stream_stop()`.
   3. On a `true` poll result, set `stop_confirmed_ = false` and run reconnect
      step 2 (one profile readback with admission closed).
   4. Step 3 (readback failure): record `last_error`, set `kOutage` on -3 or
      `kConnectionUnknown` on another error, and resume the 250 ms poll.
   5. Step 4 (all values match): run the match wait. If the match wait fails,
      record `kSubscriptionNotMatched` in `last_error`, stay in the poll state,
      and resume the 250 ms poll. If it succeeds, read
      `admitted_at_open_ = frames_.stats().frames_admitted` right before
      `open_admission(significant_bits)`, record `admission_opened_at_` and
      epoch, STOP the `connection_status()` poll, and set the step-6 fallback
      deadline to `admission_opened_at_ + threshold`.
   6. Step 5 (a value differs in step 2): continue the start sequence from that
      first readback without a duplicate readback. Run the confirmed stop if
      needed, corrective writes, second readback, format and mismatch checks,
      match wait, `open_admission`, and `stream_start`. Cancel poll and
      fallback. On success, set `kStreaming`. On second readback error, follow
      step 3. On steps 4 to 6 failure, enter `kFaulted`. On stream error, run
      failure recovery.
   7. Step 7 (first frame after step 4): while waiting in `kOutage` or
      `kConnectionUnknown` with admission open, check
      `frames_.stats().frames_admitted > admitted_at_open_`. If true, cancel
      the fallback and set `kStreaming`.
   8. Step 6 (fallback deadline expires): check step 7
      (`frames_.stats().frames_admitted > admitted_at_open_`) FIRST before
      firing fallback. If no frame arrived, cancel fallback, call
      `close_admission()`, and run the full start sequence once. On success,
      set `kStreaming` (step 8: silence runs again from the new
      `open_admission` time). Handle readback, steps 4 to 6, and stream errors
      as in step 5.
8. `kWedged` poll and confirmation stop:
   1. On entry to `kWedged`, clear linger and fallback, set
      `wedge_saw_not_true_ = false`, and schedule the first poll at
      `now + 250 ms` (never immediately on entry).
   2. Poll `connection_status()` every 250 ms in `kWedged`, with or without
      leases. Never run the no-user check in `kWedged`.
   3. A result other than `true` (`false`, -3, or error) sets
      `wedge_saw_not_true_ = true`.
   4. When `connection_status()` returns `true` after `wedge_saw_not_true_`,
      clear `wedge_saw_not_true_` and run EXACTLY ONE confirmation
      `stream_stop()`. Do not run `recover_from_stream_failure`, do not enter
      `kOutage` on -3, do not modify `last_error`, and make no second stop.
   5. If the confirmation stop fails in any way, record the error in
      `last_reconciliation`, stay `kWedged`, and schedule the next poll at
      `now + 250 ms` (within 300 ms).
   6. If the confirmation stop succeeds, set `stop_confirmed_ = true`, clear
      `last_reconciliation`, and cancel the poll. With no leases, enter `kIdle`.
      With leases, run the start sequence (`kStreaming` on success, `kFaulted`
      on readback or steps 4 to 6 failure, failure recovery on `stream_start`
      failure).
9. Shutdown during recovery:
   1. Every recovery step checks `control_->stop_requested()` at each
      checkpoint and exits promptly to `run_shutdown_steps()`.

## Fake semantics (read-only fakes)

All files under `test/fakes/` stay read-only. Follow these exact behaviors of
`FakeCameraGateway` and `FakeFrameSource` when writing tests:

1. `FakeCameraGateway::script()` appends to a per-key queue and cannot be
   cleared.
2. When a `connection_status` script drains, `connection_status()` returns
   `true`, which starts a reconnect readback in `kOutage` or
   `kConnectionUnknown` (or fires a change signal in `kWedged`).
3. `FakeCameraGateway::delay()` is one-shot (consumed by the next matching
   call).
4. `on_stream_start` and `on_stream_stop` are persistent until replaced.
   `Controller.ConsumerDuringFailingStart` MUST use a self-disarming callback
   so it fires on the failing stall `stream_start` only.
5. `Controller.RequestDuringOutage` MUST use counted scripting. Script exactly
   `k` non-`true` `connection_status` results and sync on
   `gateway.wait_for_call_count("connection_status", ...)`. This keeps the
   script from draining during the first 500 ms run and prevents delay in the
   second run's 200 ms reconnect.
6. `FakeFrameSource::inject(w, h)` without a stamp advances `TestClock` by
   1 ms. To test old-stamp discard in `ReconnectNewEpoch`, save
   `clock.realtime_ns()` before reconnect's `open_admission` and pass it as
   `host_stamp_ns`.

## Adjusted step 5 and step 6 tests

Add a one-line comment in each adjusted test explaining the silence-threshold
reason. Keep `TEST_F(Controller, ...)` on all three tests (GoogleTest forbids
mixing `TEST` and `TEST_F` in the `Controller` suite):

1. `test/controller_leases_deadlines_test.cpp`:
   1. `Controller.FrameAfterDeadlineRejected`: use a local `Rig` with
      `frame_rate_hz = 5.0` (1000 ms silence threshold). Call
      `rig.gateway.set_float("AcquisitionFrameRate", 5.0)` before `rig.start()`
      so no corrective write or `stream_stop` appears. Keep all 8 numbered
      steps intact.
   2. `Controller.ExpiredInQueue`: inject one frame in `on_stream_start` so
      silence does not fire right after the 1 s `stream_start` block.
2. `test/controller_lifecycle_test.cpp`:
   1. `Controller.FeedCloseThenDestroy`: use a local `Rig` with
      `frame_rate_hz = 5.0` (1000 ms silence threshold). Call
      `rig.gateway.set_float("AcquisitionFrameRate", 5.0)` before `rig.start()`
      so no corrective write or `stream_stop` appears. Keep the 300 ms no-stop
      window intact.

## Required step 7 tests

1. In `test/controller_recovery_test.cpp`, keep the 4 step 5 cases and add
   these exact 16 step 7 cases following section 11:
   - `Controller.StartFailClearsQueue`
   - `Controller.ConsumerDuringFailingStart` (follow all 8 numbered steps in
     section 11 with a self-disarming `on_stream_start` callback)
   - `Controller.NoUserStopFails`
   - `Controller.WedgeCleared`
   - `Controller.WedgePollErrorKeepsWedge`
   - `Controller.WedgeConfirmMinus3`
   - `Controller.SilenceToOutage`
   - `Controller.ConnectionUnknown`
   - `Controller.RequestDuringOutage` (counted scripting synced on
     `connection_status` call count)
   - `Controller.ReconnectNewEpoch`
   - `Controller.ReconnectProfileChanged`
   - `Controller.ReconnectNoRestart`
   - `Controller.Stall`
   - `Controller.FaultedRetry`
   - `Controller.NoUserStreamStopped`
   - `Controller.Linger`
   `test_acquisition_controller` must hold these exact 59 `Controller.*` cases
   and no other case.
2. In `test/acquisition_controller_stress_test.cpp`, keep all 20 existing cases
   passing (with updates below) and add 2 new required cases (22 total):
   1. Update `ControllerStress.OptionValidation`: replace the rejected `1ms`
      linger case with `-1ms` rejected with `kInvalidArgument`. Verify that
      `AcquisitionController::create` accepts a positive linger.
   2. Update `ControllerStress.RandomizedChaos`: enable positive linger on
      alternate rounds and add `connection_status` results (`false`, -3,
      timeout, `true`) to `inject_faults`. Do not add frame pauses of 250 ms or
      more (rounds are 150 ms). Chaos now hits the no-user stop on every idle
      tick because `inject_frames` runs every 1 ms. That is expected behavior.
      Keep `get_image` and all existing invariants intact.
   3. Add `ControllerStress.SilenceThresholdScaling`: verify the
      `max(250 ms, 5 x frame period)` silence threshold across multiple frame
      rates (setting matching fake `AcquisitionFrameRate` before `start()`)
      using generous margins.
   4. Add `ControllerStress.RecoveryLingerShutdownRace`: fixed run counts
      covering all five concrete scenarios:
      1. Linger expiry vs new request (`feed_open` and `get_image`).
      2. Linger expiry vs `shutdown()` and controller destroy.
      3. `shutdown()` and destroy during the `kOutage` poll.
      4. `shutdown()` and destroy during the `kWedged` poll plus confirmation
         stop.
      5. `shutdown()` and destroy during the `kStalled` cycle.
      Target total `test_acquisition_controller_stress` runtime under 20 s in
      plain builds.

## Test, runtime, and build rules

1. Give every wait in a test a bounded timeout so no test hangs.
2. Do not detect a sanitizer to skip or relax a test.
3. `test_acquisition_controller` must finish in less than 30.0 s in the plain
   main run and in all 5 plain repeat runs. Use event-driven waits instead of
   extra sleeps. Never shorten design-specified durations (`Stall` 1 s,
   `WedgePollErrorKeepsWedge` 1 s, `Linger` 500 ms, the 300 ms windows) or
   loosen the 50 ms timing tolerance (`kTolerance`).
4. Both `test_acquisition_controller` and `test_acquisition_controller_stress`
   run 5 times in a row and under ThreadSanitizer (`detect_deadlocks=1`) and
   AddressSanitizer (`detect_leaks=1`). Sanitizer runtimes are informational
   only.
5. Do not set `ROS_DOMAIN_ID` or `ROS_AUTOMATIC_DISCOVERY_RANGE` in a test.
6. Write C++23 that compiles cleanly with GCC 13 under `-Wall -Wextra
   -Wpedantic`, passes `clang-tidy-20`, and has zero removable `#include`
   directives.

Write `{O}/implement-notes.md` with these sections:

1. Each changed or created file and what changed.
2. Each design choice you made where the design left a choice open.
3. Any place where the design was unclear or conflicted with the code.
4. Any part of the code that you want reviewers to inspect closely.
