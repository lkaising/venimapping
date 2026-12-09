## Task: review the step 7 changes

Claude implemented design step 7, and the runner built the package and ran the
tests. You are {reviewer}. Find every defect before Claude answers the review.

This review is blind. Other tools review the same changes on their own. Read
only the files that this task names, the source files, the design, and the
read-only references. Do not open another review file in `{O}/`, and do not
open `{O}/fixes.md`.

Run `git -C {worktree} diff {base}..HEAD -- src/venimapping_camera` to inspect
the changes. Read the design sections named in "Your role". Also read
`{worktree}/{O}/implement-notes.md` and the build logs in
`{worktree}/{O}/colcon/`.

Check these items:

1. Header, linger validation, and concurrency invariants:
   1. `acquisition_controller.hpp` has comment-only changes (zero non-comment
      diff).
   2. `validate()` accepts `linger >= 0 ms`, rejects `linger < 0 ms` with
      `kInvalidArgument`, and passes `options.linger` to `StreamSession`.
   3. `StreamSession` stays worker-only and mutex-free. `now + linger` clamps
      against `steady_clock::time_point::max()`.
   4. All step 5 and step 6 concurrency invariants hold (`ControlBlock` single
      mutex, lock order `ControlBlock::mutex_ -> RequestState::mutex`,
      lock-free `LeaseLink`).
2. Worker loop and amendments 3a to 3f:
   1. Amendment 3a: `idle_frames_baseline_` re-reads `frames_received` at
      worker start, at EVERY entry to `kIdle`, and after confirmed stops in
      `kIdle`. This includes unconfirmed `kIdle` entry and a `kIdle -> kIdle`
      transition after a no-user stop fails with -3.
   2. Amendment 3b: no-user check runs ONLY in `kIdle`, never in `kWedged`,
      during linger, or with leases.
   3. Amendment 3c: silence checks run ONLY in `kStreaming` (including linger),
      never in `kStalled`, `kFaulted`, `kOutage`, `kConnectionUnknown`, or
      `kWedged`.
   4. Amendment 3d: after reconnect step 4 calls `open_admission`, the
      `connection_status` poll stops while waiting for the first frame or
      step-6 fallback. Polling resumes only after step-3 readback failure or
      step-4 match failure. First-frame promotion checks
      `frames_admitted > admitted_at_open_` (read right before
      `open_admission`) and runs before step-6 fallback fires. Reconnect step 5
      reuses the first readback without a duplicate readback.
   5. Amendment 3e: tick, poll, linger, and fallback use absolute deadlines.
      The worker waits until the earliest active deadline. Request and release
      wakes do not push the tick back. Releases and requests run BEFORE tick
      and timer work in each loop. After `handle_request()`, pending releases
      (such as an abandoned `Feed` in `FeedOpenDeadline` or `DeadlinePassed`)
      drain before tick and timer work.
   6. Amendment 3f: linger starts only on last release from `kStreaming`.
      Silence during linger calls `close_admission()`, cancels linger, calls
      `connection_status()`, stops only on `true` (with failure recovery), and
      enters `kIdle` unconfirmed otherwise.
3. Recovery paths (`kStalled`, `kWedged`, `kFaulted`, shutdown):
   1. After the `kStalled` stop/start cycle succeeds, state stays `kStalled`
      until a frame enters admission (`frames_admitted > admitted_at_open_`).
   2. The worker schedules the first `kWedged` poll at `now + 250 ms` (not on
      entry). Each change signal makes exactly one confirmation
      `stream_stop()` that never enters `kOutage` on -3, never runs
      reconciliation stop, and never overwrites `last_error`.
   3. Recovery failures at readback or steps 4 to 6 enter the right state
      (step 3 poll state for reconnect readback, `kFaulted` otherwise) and
      record `last_error`.
   4. Shutdown interrupts recovery cleanly at checkpoints and exits without
      deadlock.
4. Adjusted step 5 and step 6 tests and 16 new design cases (59 exact
   `Controller.*` cases):
   1. `FrameAfterDeadlineRejected` and `FeedCloseThenDestroy` use a local 5 Hz
      `Rig` with `gateway.set_float("AcquisitionFrameRate", 5.0)` before
      `start()`. `ExpiredInQueue` injects one frame in `on_stream_start`. Each
      has a one-line comment explaining the silence-threshold reason.
   2. All 16 step 7 cases exist in `test/controller_recovery_test.cpp` with
      exact names and follow section 11. Check all 8 numbered steps of
      `ConsumerDuringFailingStart` with a self-disarming `on_stream_start`.
      Check counted scripting synced on `connection_status` count in
      `RequestDuringOutage`, and check old-stamp discard in
      `ReconnectNewEpoch`.
   3. The tests keep every design-specified duration (`Stall` 1 s,
      `WedgePollErrorKeepsWedge` 1 s, `Linger` 500 ms, and the 300 ms windows).
      The tests also keep the 50 ms timing tolerance (`kTolerance`).
   4. For each step 7 case, ask: would this test fail if the code had the fault
      in its "Guards against" column? A test that would still pass is a finding.
5. Stress tests (22 required `ControllerStress.*` cases):
   1. `OptionValidation` rejects `-1 ms` with `kInvalidArgument` and accepts a
      positive linger.
   2. `SilenceThresholdScaling` tests multiple frame rates with generous
      margins and matching fake `AcquisitionFrameRate`.
   3. `RecoveryLingerShutdownRace` covers all five required scenarios with
      fixed run counts and bounded waits.
   4. `RandomizedChaos` adds linger on alternate rounds and `connection_status`
      faults, keeps `get_image` and all invariants, and has no frame pauses of
      250 ms or more. Hitting no-user stop on idle ticks is expected behavior.
6. Scope and static rules:
   1. No edit outside the 12 writable files. Fakes and `installed_consumer`
      stay untouched. `CMakeLists.txt` changes only if Claude created optional
      `stream_recovery.cpp` and added it to `venimapping_camera_acquisition`.
   2. Every wait in a test has a bounded timeout. No test detects a sanitizer
      to skip a case or relax its checks or limits. No `NOLINT`, no warning
      pragmas, no `DISABLED_`, no `GTEST_SKIP`.
   3. No obvious `clang-tidy` defects or unused `#include` directives.

Do not change any file. Do not run `colcon`, `cmake`, a compiler, or a ROS
command. Do not report prose style. Verify every citation before you write it.

A finding that asks for more than the step 7 scope is out of scope. List each
such item under an "Out of scope" heading in `{review_md}` and leave it out of
`{review_json}`.

If the design is unclear or conflicts with the code, list the issue under a
"Design questions" heading in `{review_md}`.

Write `{review_md}` with a markdown table using columns: Id, Severity, File,
Finding, Evidence, and Suggested fix. Use ids `{prefix}1`, `{prefix}2`, and so
on. Each id must be `{prefix}` followed by a number. Use these severities:

1. `blocking`: a step 7 exit check or design requirement fails.
2. `major`: a real gap, race, or wrong value.
3. `minor`: a small error that changes behavior or test strength.

Also write `{review_json}` with the same findings in this exact format:

```json
{"findings": [{"id": "{prefix}1", "severity": "major",
  "file": "src/venimapping_camera/src/acquisition_support/stream_session.cpp",
  "summary": "one sentence"}]}
```

If you find no defect, write `{"findings": []}` in `{review_json}` and state so
in `{review_md}`.
