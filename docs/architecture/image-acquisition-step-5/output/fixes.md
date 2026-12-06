# Step 5 review fixes

This file answers each finding of `review-codex.json` (x1 to x26) and `review-claude.json` (c1 to c4). Paths are relative to `src/venimapping_camera/`. "Design" means `docs/architecture/image-acquisition-design.md`.

The fixes change these files:

1. `src/acquisition_controller.cpp`
2. `src/acquisition_support/lease_link.hpp`
3. `src/acquisition_support/profile_readback.hpp` and `.cpp`
4. `test/fakes/fake_camera_gateway.hpp` and `.cpp`
5. `test/fakes/fake_frame_source.cpp`
6. `test/acquisition_controller_test.cpp`

No design value, limit, tolerance, or repeat count changed. No case was removed, skipped, or weakened. The ctest `TIMEOUT` of `test_acquisition_controller` stays at 300 s. The new delays add about 1.1 s to a normal run.

## Answers

- x1: Fixed. `Impl::answer` in `src/acquisition_controller.cpp` now completes a request with `kFeedClosed` when the stop request is set. It replaces the gateway error in that case.
  1. `fail_request`, the state refusal, and the `subscribe` error use `answer`.
  2. The start sequence and the failure recovery still record the gateway error in `status().last_error`, so the diagnostic stays visible.
  3. Evidence: design section 8, "The worker shutdown steps", step 1, completes the running request with `kFeedClosed`. Section 9, "Error values", gives `kFeedClosed` for a request that "was queued or running when shutdown ran".

- x2: Fixed. A recovery reconciliation stop that starts after the stop request now also counts as the stop of shutdown step 4.
  1. `recover_from_stream_failure` reads `stop_requested()` before its stop. If that stop fails, it keeps the error in the new member `shutdown_stop_error`.
  2. The new `stop_for_shutdown` uses that error as its first stop result. It then makes only the one reconciliation stop, or none after driver -3.
  3. A recovery stop that succeeds confirms the stop, so step 4 makes no call.
  4. So after a stop request the worker makes at most the pending call, one stop, and one reconciliation stop.
  5. Evidence: design section 8, "Controller threads", item 3.

- x3: Fixed. A first error of driver -3 now goes to `kOutage` while a lease remains, and to `kIdle` when no lease remains.
  1. The last release in `kOutage` already calls `close_admission()`, makes no stream call, keeps the stop unconfirmed, and enters `kIdle` (`run_last_release`).
  2. So a failed start with -3 makes no `stream_stop` at the release of its own lease.
  3. A -3 from the last-release stop itself finds no lease, so the state goes to `kIdle` at once.
  4. Evidence: design section 8, "Start and stop failure recovery", rule 2, and "Leases and the stream lifecycle", rule 4.
  5. Design question 1 below records the open point.

- x4: Fixed, with the second fix that the finding offers. `handle_request` now calls `process_releases()` before its first check point, when no stop is requested.
  1. A release that a `Feed` posts after the worker took the request therefore runs its last-release rules before the state rule and the busy check.
  2. A request then never attaches to a stream whose last lease is gone. It runs the start sequence after the stop.
  3. The release still names no link. `Feed::close()` is `noexcept`, and a flag needs no allocation. The worker removes only links whose `released` flag is set, so one lease cannot remove another (design section 8, "Subscription ownership", rule 4).
  4. A close after `process_releases()` is a close that comes after the request. The request then attaches, or gets `kRequestBusy`, as for any later close.

- x5: Fixed. `run_worker` now records a failed init result and calls the new `RequestQueue::close_and_fail` in one lifecycle lock section.
  1. `feed_open` reads the lifecycle value and posts in the same lock. A request therefore either waits in the queue and gets `kFeedClosed` there, or finds the queue closed and returns `kFeedClosed` at once.
  2. `close_and_fail` closes the queue and completes each queued request in one queue lock section. The lock order is lifecycle, queue, then request. No path takes them in another order.
  3. Evidence: design section 8, "Lifecycle and shutdown", the `kStarting` row of the first table and `start` step 4.

- x6: Fixed. Shutdown step 1 now calls the new `RequestQueue::fail_pending`. It completes the queued requests and keeps the queue open. Step 5 calls `close_and_fail`.
  1. No request can post between step 1 and step 5. Each `shutdown()` path sets `kStopping` in the same lifecycle lock section as `request_stop()`, and `feed_open` checks the lifecycle value before it posts.
  2. A release that a `Feed` posts between the steps only sets the release flag of an exiting worker.
  3. Evidence: design section 8, "The worker shutdown steps", steps 1 and 5.

- x7: Fixed. `Impl::status()` now copies the status and applies `kShutDown` in one lifecycle lock section.
  1. The shutdown steps change the status only after `kStopping`, which needs the same lock. So a snapshot cannot show a live state with leases that shutdown cleared.
  2. The lock order is lifecycle, then status. No path takes the status mutex first and then the lifecycle mutex.
  3. Evidence: design section 8, "Lifecycle and shutdown": "`status().state` is `kShutDown` in `kStopping` and `kStopped`".

- x8: Fixed. Each pass of the match loop reads the clock after its check point.
  1. A wake after the 1000 ms limit returns `kSubscriptionNotMatched` and makes no poll.
  2. The sleep now ends at the limit at the latest: `sleep_until(min(polled_at + 10 ms, give_up))`.
  3. Evidence: design section 8, "Start sequence", step 6.

- x9: Fixed. The worker reads the steady clock just before `open_admission` and stores that time in `admission_opened_at`. Evidence: design section 8, "Start sequence", step 7: "the steady time of the call".

- x10: Fixed. `deadline_after` returns the current time for a deadline of 0 or less, before any conversion to clock ticks. Such a request still returns `kDeadlinePassed` at its first check point. Evidence: design section 8, "Requests and deadlines", the `deadline` field and rule 3.

- x11: Fixed. `write_corrections` no longer skips the `TriggerMode` write after a failed `TriggerSelector` write. It runs the check point and then the mode write.
  1. This reverses choice 15 of `implement-notes.md`.
  2. Evidence: design section 8, "Configuration order and readback", corrective write group 2, and "Write results", rule 1: "A write error does not stop the sequence".
  3. Claude design question 3 asks the same point. Design question 2 below records the camera risk.

- x12: Fixed. `WriteReport::first_error_value` is now `first_error_feature`, the name of the setter that failed first.
  1. A failed selector write now gives "the TriggerSelector write failed with ..." in the `kProfileMismatch` or `kFormatNotStreamable` text.
  2. The name points to a `constexpr std::string_view` with static storage.
  3. Evidence: design section 9, "Corrective writes do not pass through", item 3. Claude out-of-scope item 3 names the same problem.

- x13: Fixed. The camera rules of `FakeCameraGateway` now come before a scripted success.
  1. Each setter calls the new `write_refusal` first. It refuses the four locked features while active, and `AcquisitionFrameRate` while the enable is false.
  2. A refusal keeps the value and replaces a scripted success with the camera error.
  3. A scripted error still returns, because a gateway timeout hides the camera answer. The value then does not apply.
  4. `stream_call` returns -15 in `kStarting` and `kStopping`, also when the script gives success.
  5. Evidence: design section 11, "Fakes", `FakeCameraGateway` items 2 and 3. Claude out-of-scope item 4 names the stream case.

- x14: Fixed. `ScriptedResult` has a new `value` field of type `std::optional<ScriptedValue>`, with `ScriptedValue = std::variant<bool, std::int64_t, double, std::string>`, and a new factory `returns`.
  1. `connection_status`, the four feature getters, and each method that the fake does not model return a scripted value of their return type. A value of another type fails the test.
  2. A scripted success on a `void` method that the fake does not model, for example `settings_load`, now succeeds.
  3. Without a script, each method keeps its old result.
  4. Struct results, such as `CameraStatus` and the info lists, stay not scriptable. The controller never calls those methods, and `camera_status()` fails the test.
  5. Evidence: design section 11, "Fakes", item 6. c3 is the same problem for `connection_status`.

- x15: Fixed. `run_feed_destroy_during_shutdown` now uses one `Gate` with a limit. The `Feed` destruction and `shutdown()` each run on a `LimitedThread` and end with `join_within`. All 1000 runs stay. Evidence: design section 11, "Fakes", item 6: "Each wait has a limit". c4 names the same case.

- x16: Fixed. `StartFailReconciled` and `FirstErrorMinus15` now share `expect_start_fail_reconciled`.
  1. The reconciliation stop blocks for 300 ms. `feed_open` must take at least 250 ms, and the log at its return holds one `stream_stop`.
  2. After the lease count is 0, the entries after `stream_start` must be `source close_admission`, `stream_stop`, `source close_admission`. The log holds one `stream_stop` only.
  3. Without the reconciliation stop, `feed_open` returns before the delay, and the release puts `stream_stop` after the second `close_admission`.
  4. Evidence: design section 11, the `StartFailReconciled` and `FirstErrorMinus15` rows. c1 names the same problem.

- x17: Fixed, with the method of c2. The entries after `source open_admission 8` must be `source close_admission`, `source close_admission`, `stream_stop`.
  1. The first close comes from the check point before `stream_start`. The other two come from the last release.
  2. A controller without the check-point close gives only the last two entries, so the case fails.
  3. I did not add a subscription close event. `FrameSubscription::close()` is `noexcept`, an event makes a `std::string`, and a `Feed` can outlive the gateway fake that holds the log.
  4. Evidence: design section 8, "Requests and deadlines", the rules when a check point stops a request, rule 2.

- x18: Fixed. `WriteErrorReadbackDecides` now checks the full gateway log: the 8 readback calls, `stream_stop`, `float_set ExposureTime 4999.455`, the 8 readback calls again, and `stream_start`. A controller that trusts the timed-out setter and skips the second readback fails. Evidence: design section 8, "Write results", rule 1.

- x19: Fixed. `FeedOpenDeadline` sets `on_stream_start` to add the entry `test stream_start delay ended` to the log. The fake runs that callback after the 6 s delay.
  1. `source close_admission` and `stream_stop` must come after that entry.
  2. Both must run on the worker thread. The case reads the worker id in `WorkerInit`.
  3. Evidence: design section 11, the `FeedOpenDeadline` row: "After `stream_start` ends".

- x20: Fixed. In `ShutdownBeforeStart`, each caller sets `entered` before `feed_open` and `returned` after it.
  1. The case waits for both `entered` flags, sleeps 50 ms, and checks that no caller returned.
  2. After `shutdown()`, each return time must be at or after the shutdown call and less than 50 ms after it.
  3. The controller has no hook that shows a queued request. Design question 4 records this.

- x21: Fixed. In `DestroyWithPendingRequest`, the `stream_start` entry is now a required precondition. If it does not appear within 1000 ms, the case joins the caller with a limit of the feed deadline plus 2000 ms and then fails. The controller is destroyed only after that, so the caller never uses a freed pointer.

- x22: Fixed. The `Shutdown` case now delays the shutdown `stream_stop` by 500 ms and runs `shutdown()` on a `LimitedThread`.
  1. `take` must return `kFeedClosed` less than 250 ms after the shutdown call.
  2. A controller that stops the stream before it closes the subscriptions makes `take` return at least 500 ms after the call.
  3. The log and thread checks of the case stay.
  4. Evidence: design section 8, "The worker shutdown steps", steps 2 to 4.

- x23: Fixed. `InitFailureWithShutdown` keeps the init error in `init_error`. It compares the domain, the code, and the text of the `start` result with it. Evidence: design section 11, `InitFailureWithShutdown` step 6.

- x24: Fixed. `ShutdownJoinedBeforeStartReads` now calls `join_within(100 ms + 50 ms)` after the gate opens, and checks a return time below 100 ms. The 50 ms is the timing tolerance of section 11, "Tier 1: `AcquisitionController`". Evidence: design section 11, `ShutdownJoinedBeforeStartReads` step 9, and the paragraph after "Why the order is exact".

- x25: Fixed. `test/acquisition_controller_test.cpp` includes `<expected>`.

- x26: Fixed. `test/fakes/fake_frame_source.cpp` includes `<expected>`.

- c1: Fixed. The fix is the same as for x16. The case now checks the order `source close_admission`, `stream_stop`, `source close_admission` after `stream_start`, and exactly one `stream_stop`. It also checks that the reconciliation stop ends before `feed_open` returns.

- c2: Fixed. The fix is the same as for x17. The case counts two `source close_admission` entries after `source open_admission 8`, in the exact order of the log.

- c3: Fixed. The fix is the same as for x14. `ScriptedResult::returns(false)` makes `connection_status()` return `false`, so `WedgeCleared` and `SilenceToOutage` of step 7 need no change in the fake files. Design question 3 records the general point.

- c4: Fixed. `FeedDestroyDuringShutdown` is fixed as in x15. `Shutdown` and `FeedMoveAssignIntoLive` now call `shutdown()` on a `LimitedThread` and end with `join_within`. A deadlock now aborts the case with a report at the limit, and does not wait for the 300 s ctest timeout.

## Design questions

1. Driver -3 before step 7. Section 8 sends a first error of -3 to the outage rules, and section 13 lists `kOutage` in the step 7 work. Step 5 now enters `kOutage` only after -3 and only while a lease remains. The last release then enters `kIdle` with no stream call, by rule 4 of "Leases and the stream lifecycle". Step 5 has no poll in `kOutage`. Should the design name this interim rule for step 5?
2. Selector write failure. "Write results", rule 1, makes the `TriggerMode` write run after a failed `TriggerSelector` write. If the selector write did not apply, the mode write changes the mode of the old selector, for example `AcquisitionStart`. The second readback then reports `kProfileMismatch`, but the other selector keeps the changed mode. Should the design accept this, or skip the mode write after a selector error?
3. Fake files in later steps. Section 13 lists no fake file for steps 6 and 7, but their cases script results such as `connection_status` `false`. The step 5 fake now supports scripted values. Should section 13 say that the step 5 fakes carry each later need, or list the fake files in the later steps?
4. Queue entry in the pre-start cases. `QueuedBeforeStart`, `InitFailure`, and `ShutdownBeforeStart` cannot prove that a request reached the queue, because the private test hook covers only `start`. The cases use an `entered` flag and a sleep. Should the design add a test hook that shows the queue length?
5. Shutdown stop budget. Section 8 bounds shutdown by "about three gateway timeouts". The code now counts a recovery reconciliation stop that starts after the stop request as the stop of shutdown step 4. Should the design state this rule in "The worker shutdown steps"?
6. Linger and the `Height` lock. Both reviews repeat these open points. The code still rejects a `linger` other than 0, and the fake still locks `Height` during a stream. No finding asks for a change, so these stay as `implement-notes.md` records them.
