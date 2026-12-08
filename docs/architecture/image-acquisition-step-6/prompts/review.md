## Task: review the step 6 changes

Claude implemented design step 6, and the runner built the package and ran the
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

1. Public header and deadline rules: `GetImageOptions` (`deadline{2000}`) and
   `AcquisitionController::get_image` match section 8. Existing step 5
   declarations and signatures are unchanged. `get_image` matches `feed_open`:
   a `0` or negative deadline returns `kDeadlinePassed` (with no subscription
   or gateway call), and any call after `shutdown()` returns `kFeedClosed`
   (even with `0` or negative deadline).
2. Single deadline and take loop:
   1. `deadline` is computed once at `get_image` entry and shared across
      `RequestState` and the take loop.
   2. Both take-loop checks use `now >= deadline` (before `take` and at frame
      acceptance).
   3. `take` receives `std::chrono::ceil<std::chrono::milliseconds>(deadline - now)`
      so a positive sub-millisecond remainder waits at least 1 ms.
   4. Frames with `receive_seq <= R` are skipped even if they are the only
      frame in the queue.
   5. The local `Feed` is destroyed before every return, and `get_image` never
      touches `this` or `impl_` during or after the take loop.
3. Worker `kGetImage` and `R` cutoff:
   1. `R = frames_.stats().frames_received` is read before
      `frames_.subscribe({1})`.
   2. On failure or expired/shutdown checkpoint before `stream_start`, the
      local subscription closes with no lease added and no `stream_stop`.
   3. On success, `LeaseLink` is added to `leases_` before delivering `Feed`
      and `R`. An undelivered `Feed` is destroyed outside `RequestState::mutex`.
   4. Step 5 concurrency invariants hold (single `ControlBlock` mutex, lock
      order `ControlBlock::mutex_ -> RequestState::mutex`, lock-free
      `LeaseLink`, mutex-free `StreamSession`).
4. Design tests (43 exact `Controller.*` cases):
   1. `Controller.Busy` tests both feeds and `get_image`.
   2. All 10 new step 6 cases exist with exact names and follow section 11,
      including the 8 numbered steps of `InFlightFrameSkipped` and
      `FrameAfterDeadlineRejected`, and `static_assert` plus the real 2000 ms
      default deadline in `DeadlinePassed`.
   3. For each step 6 case, ask: would this test fail if the code had the fault
      in its "Guards against" column? A test that would still pass is a finding.
5. Stress tests:
   1. `ControllerStress.EmptyFeedAndBadOptions` checks `get_image` with `0ms`
      and `-5ms` deadlines (`kDeadlinePassed`, no new subscription or
      `stream_start`) and `get_image` after `shutdown()` (`kFeedClosed`).
   2. `ControllerStress.RandomizedChaos` actually calls `get_image` alongside
      `feed_open` (total `leases <= 2`, at most 1 lease per kind, `get_image`
      after `shutdown()` returns `kFeedClosed`).
   3. `ControllerStress.GetImageShutdownDestroyRace` exercises repeated
      `get_image` races against `shutdown()` and controller destruction with
      bounded waits.
6. Scope and static rules:
   1. No step 7 behavior (no worker tick logic, no outage/reconnect/stall/
      linger > 0).
   2. No edit outside the 12 writable files. Fakes are untouched.
      `CMakeLists.txt` only removed `"33 "` from the `"33 design cases"`
      comment.
   3. Every wait in a test has a bounded timeout. No test detects a sanitizer
      to skip a case or relax its checks or limits. No `NOLINT`, no warning
      pragmas, no `DISABLED_`, no `GTEST_SKIP`.
   4. No obvious `clang-tidy` defects or unused `#include` directives.

Do not change any file. Do not run `colcon`, `cmake`, a compiler, or a ROS
command. Do not report prose style. Verify every citation before you write it.

A finding that asks for more than the step 6 scope is out of scope. List each
such item under an "Out of scope" heading in `{review_md}` and leave it out of
`{review_json}`.

If the design is unclear or conflicts with the code, list the issue under a
"Design questions" heading in `{review_md}`.

Write `{review_md}` with a markdown table using columns: Id, Severity, File,
Finding, Evidence, and Suggested fix. Use ids `{prefix}1`, `{prefix}2`, and so
on. Each id must be `{prefix}` followed by a number. Use these severities:

1. `blocking`: a step 6 exit check or design requirement fails.
2. `major`: a real gap, race, or wrong value.
3. `minor`: a small error that changes behavior or test strength.

Also write `{review_json}` with the same findings in this exact format:

```json
{"findings": [{"id": "{prefix}1", "severity": "major",
  "file": "src/venimapping_camera/src/acquisition_controller.cpp",
  "summary": "one sentence"}]}
```

If you find no defect, write `{"findings": []}` in `{review_json}` and state so
in `{review_md}`.
