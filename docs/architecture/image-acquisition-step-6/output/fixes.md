# Step 6 review fixes

Paths are relative to `src/venimapping_camera/`. Line numbers refer to the files in the output root after this fix.

## Codex findings

- x1: Fixed. `ControllerStress.RandomizedChaos` now detects two `get_image` leases at one time, also with no live feed. Same issue as c1.
  1. `ChaosRound` keeps the `receive_seq` of each successful `get_image` in `image_seqs`, under `image_mutex` (`test/acquisition_controller_stress_test.cpp:802-806`).
  2. `chaos_get_image` counts a repeated sequence in `images_over_one` (`:862-870`). Each round expects 0 (`:1065`).
  3. Evidence that a correct controller never repeats a sequence: `get_image` destroys its `Feed` before it returns (`src/acquisition_controller.cpp:217-219`). `handle_request` runs `process_releases()` before the busy check and before it reads `R` (`src/acquisition_support/stream_session.cpp:150-175`).
  4. So the next successful request has `R` at or above the last accepted sequence, and it accepts only a frame above `R`. Two leases at one time put the same frame in both queues.
  5. The suggested held caller in `take` was not used. The chaos fault injector can fail any `stream_start`, so a held caller cannot stay in `take` in each round. `Controller.Busy` keeps the deterministic check (`test/controller_leases_deadlines_test.cpp:31-48`).

- x2: Fixed. `Controller.FrameAfterDeadlineRejected` now measures the 350 ms from the time that `wait_until_take_held` returns (`test/controller_leases_deadlines_test.cpp:278-284`). Same issue as g1.
  1. `get_image` sets its deadline before its first `take` (`src/acquisition_controller.cpp:211-219`). The hold starts after that, so `held_at + 350 ms` is at least 50 ms after the deadline.
  2. The injection also comes at least 350 ms after the `get_image` call, as design section 11 step 5 says.

- x3: Fixed. `Controller.ExpiredDuringMatch` now gets the time of each match poll on the worker thread (`test/controller_leases_deadlines_test.cpp:356-370`).
  1. The test replaces the event sink. The sink records the count and the time of the last `source matched_publishers` event, and it still forwards each event to the gateway log.
  2. After the 200 ms quiet time, the test calls `shutdown()` as a barrier. `shutdown()` joins the worker, so each poll is in the record (`:381-393`).
  3. The test requires at least one poll, and a last poll at or before 310 ms after the call (`:394-396`). The lease, `open_admission`, and `stream_start` checks stay.
  4. A poll at 315 ms now fails the test, because the time comes from the poll and not from a test snapshot.

- x4: Fixed. `Controller.DeadlinePassed` now runs `get_image` through `ImageCaller` with `GetImageOptions{}` (`test/controller_leases_deadlines_test.cpp:306-313`). Same issue as c3.
  1. `join_within(GetImageOptions{}.deadline + kWaitLimit, ...)` bounds the call at 4000 ms. A call with no deadline fails there with a message.
  2. The `static_assert`, the 3000 ms `stream_start` block, the 2000 ms timing check with `image.elapsed()`, and the cleanup checks do not change.

- x5: Fixed. `ControllerStress.RandomizedChaos` now runs each round on a `LimitedThread` (`test/acquisition_controller_stress_test.cpp:1071-1082`).
  1. `join_within(kChaosRoundLimit, ...)` aborts with a message after 20000 ms (`:785-786`). A round takes about 250 ms, so the limit allows a slow sanitizer build.
  2. `SCOPED_TRACE` moved into the round thread, because gtest traces are per thread. `ASSERT_FALSE(HasFatalFailure())` stops the test after a failed round, as `ASSERT_NO_FATAL_FAILURE` did before.

- x6: Fixed. `ControllerStress.GetImageShutdownDestroyRace` now holds `stream_start` on a bounded gate in the pending runs (`test/acquisition_controller_stress_test.cpp:1100-1107`).
  1. The 20 ms `stream_start` delay is gone. The `on_stream_start` callback waits on `start_gate` for at most `kWaitLimit`.
  2. The test waits until `queued_requests` is exactly 1, so the second request is in the queue (`:1129-1133`).
  3. The destroyer thread sets `tearing_down` before `rig.controller.reset()`. The test opens the gate only after it sees `tearing_down` (`:1152-1161`).
  4. In the pending runs with an explicit `shutdown()`, the test sees `kShutDown` before the gate opens. These runs now require `kFeedClosed` for the second call (`:1172-1181`).
  5. In the pending runs with the destructor only, the gate can open a few instructions before the destructor starts its shutdown. These runs still accept `kFeedClosed` or `kRequestBusy` for the second call. The odd runs do not change.

- x7: Fixed. `Controller.FeedCloseThenDestroy` now waits for a lease count of 1 after `feed->close()` and before `feed.reset()` (`test/controller_lifecycle_test.cpp:541-546`). Same issue as g2.
  1. The worker publishes the count after it takes `release_pending_` (`src/acquisition_support/control_block.cpp:223`). So a second release from the destructor sets the flag again and makes its own worker wake.
  2. The 300 ms window, the frame, and the final stop check do not change.

- x8: Fixed. `Controller.StopOutsideDeadline` now holds the `stream_stop` callback on a bounded gate (`test/controller_leases_deadlines_test.cpp:407-413`).
  1. The test opens the gate only after it reads the log at the `get_image` return (`:418-422`). So the order check does not depend on the time of the cold start.
  2. A caller that waits for the stop stays blocked until the gate limit of 2000 ms. The gate then reports a failure, and the log check also fails.
  3. The 500 ms `stream_stop` delay stays, as design section 11 says. The `elapsed < 500 ms` check stays, because it is the design statement for this case. The cold start on the fakes takes a few milliseconds.

- x9: Fixed. Each chaos round now calls `get_image(GetImageOptions{})` after its own `shutdown()` returns, and it requires `kFeedClosed` (`test/acquisition_controller_stress_test.cpp:1052-1054`). The churn checks also stay.

- x10: Fixed. `ControllerStress.EmptyFeedAndBadOptions` now compares the full gateway and source log (`test/acquisition_controller_stress_test.cpp:299-321`).
  1. The `capacity = 0` refusal now comes before the expired calls. The serial worker answers it after the stop of the last release, so the log before the expired calls is complete.
  2. The `capacity = 5` refusal comes after the expired calls. The log must then equal the earlier log plus one `source subscribe 5` entry. The fake source logs each `subscribe` call, also a refused one.
  3. So any gateway call or source call from an expired request fails the test. This matches design section 8, "Requests and deadlines", check point 1.
  4. Both capacity refusals, the four expired calls, and the three calls after `shutdown()` stay.

- x11: Fixed. The `get_image` comment in `include/venimapping_camera/acquisition_controller.hpp:132-134` now limits `kDeadlinePassed` to expiry. It says that refusals, shutdown, and stream errors give the other codes of design section 9. The signature does not change.

## Claude findings

- c1: Fixed. The fix is the `receive_seq` check that this finding suggests. See x1 for the change and the evidence.

- c2: Fixed. `Controller.WarmFreshness` now makes a first `get_image` that returns a frame, and then injects frame A with no caller in `take` (`test/controller_leases_deadlines_test.cpp:204-216`).
  1. The second `get_image` must take on subscription 2, a new get image queue (`:218-220`). The test reports a failure if subscription 2 does not take.
  2. A controller that keeps the first get image queue returns A at once. The check `image_seq > frame_a` then fails (`:226`).
  3. The design check "Inject frame A, then call `get_image`. The result is a later frame" stays. The first call only comes before it.

- c3: Fixed. Same issue as x4. See x4 for the change.

## Gemini findings

- g1: Fixed. Same issue as x2. The test sleeps until `held_at + kLateInject`, as this finding suggests. See x2.

- g2: Fixed. Same issue as x7. The test waits for a lease count of 1 between `close()` and the destructor, as this finding suggests. See x7.

## Design questions

1. Design section 11 sets the `Controller.ExpiredDuringMatch` limit at 310 ms. The same section gives controller times a tolerance of 50 ms. A worker can pass its check point just before 300 ms and then wait for the scheduler for more than 10 ms before the poll. Under a sanitizer, the test can then fail a correct controller. The test keeps 310 ms. The design should say if the 50 ms tolerance applies to this limit. Codex, Claude, and Gemini each asked this question.
2. Design section 9, "Error values", gives `kFeedClosed` to a request that runs when shutdown runs. Design section 8, "Requests and deadlines", gives `kDeadlinePassed` to an expired request. The design gives no order when both apply. The code returns the result of the side that leaves `kPending` first. A `get_image` with `deadline <= 0` that races `shutdown()` gives `kDeadlinePassed` if its post comes first, and `kFeedClosed` if the shutdown comes first. `feed_open` does the same.
3. `ControllerStatus` reports only the total `leases`, and `ControllerTestAccess` and the fakes are read-only in step 6. A test can therefore not read the count for each lease kind. The x1 and c1 fix uses `receive_seq` in place of a count for each kind.
