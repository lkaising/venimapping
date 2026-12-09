# Step 6 implementation notes

These notes cover design step 6, "Get image". Paths are relative to `src/venimapping_camera/`.

## Changed files

| File | Change |
|---|---|
| `include/venimapping_camera/acquisition_controller.hpp` | Adds `GetImageOptions` with `deadline{2000}` and `[[nodiscard]] Expected<ImageFrame> get_image(const GetImageOptions& options)`. The step 5 declarations do not change. |
| `src/acquisition_controller.cpp` | Renames `Impl::open` to `Impl::post_and_wait`. The new name takes a prepared `RequestState`, so `feed_open` and `get_image` share the post and the wait. Adds `get_image` and the caller take loop `take_fresh` in the unnamed namespace. |
| `src/acquisition_support/lease_link.hpp`, `.cpp` | Adds `RequestState::receive_cutoff` (guarded by `mutex`), `record_cutoff(std::uint64_t)`, and `cutoff()`. The 3-argument constructor and the `mutex`, `outcome`, and `result` members do not change. |
| `src/acquisition_support/stream_session.hpp`, `.cpp` | In `handle_request`, a `kGetImage` request reads `frames_.stats().frames_received` and records it as `R` before `frames_.subscribe`. Adds comments on the lease order and the Feed release outside `RequestState::mutex`. |
| `test/controller_test_support.hpp`, `.cpp` | Adds `Rig::get_image`, the `ImageCaller` helper, and `image_seq`. `ImageCaller` runs one `get_image` on a `LimitedThread` and keeps its result and timing. |
| `test/controller_leases_deadlines_test.cpp` | Extends `Controller.Busy` with the second `get_image` check. Adds `LeaseCount`, `WarmFreshness`, `InFlightFrameSkipped`, `FrameAfterDeadlineRejected`, `DeadlinePassed`, `ExpiredInQueue`, `ExpiredDuringMatch`, and `StopOutsideDeadline`. |
| `test/controller_lifecycle_test.cpp` | Adds `ShutdownWakesGetImage` and `FeedCloseThenDestroy`. |
| `test/acquisition_controller_stress_test.cpp` | Extends `EmptyFeedAndBadOptions` and `RandomizedChaos`. Adds `GetImageShutdownDestroyRace`. |
| `CMakeLists.txt` | Removes `33 ` from the comment on line 141. No other line changes. |

`test_acquisition_controller` now has 43 `Controller.*` cases: 12 start sequence, 12 leases and deadlines, 4 recovery, and 15 lifecycle. `test_acquisition_controller_stress` has 20 `ControllerStress.*` cases.

## Design choices

### Where `R` lives

1. `RequestState` keeps `R` in a separate member `receive_cutoff`. `wait()` still returns `Expected<Feed>`.
2. The worker calls `record_cutoff` before `subscribe`, under `RequestState::mutex`. The worker holds no `ControlBlock::mutex_` at that point, so the lock order does not change.
3. The caller calls `cutoff()` after `wait()` returns a `Feed`. The `kDelivered` transition under the same mutex orders the write before the read.
4. Reason: a new return type for `wait()` would change the step 5 request API that `feed_open` and the stress tests use.

### Worker path

1. Both lease kinds use one `handle_request`. The only kind-specific step is the `R` read. The design gives both kinds the same state rule, attach, start sequence, and lease rules.
2. The step 5 code already closes the local subscription on a start failure, and adds the link before delivery. It also destroys an undelivered `Feed` after `deliver` releases `RequestState::mutex`, because `deliver` takes the value as a by-value parameter. Step 6 needed no change there.

### Caller path

1. `get_image` calls `deadline_after(options.deadline)` once. The same `deadline` goes to `RequestState` and to `take_fresh`.
2. `take_fresh` is a free function that gets only the `Feed`, `R`, and the deadline. It cannot reach `this` or `impl_`, so a controller destroyed during the take loop is safe.
3. `take_fresh` returns any `take` error unchanged, as the task says. Only `kFeedClosed` can occur, because the caller thread is the only puller on its subscription.
4. The take-loop `kDeadlinePassed` text is "the get image deadline passed before a fresh frame was accepted". The queue and worker stages keep the step 5 text from `RequestState::wait()`.

### Test synchronization

1. `ExpiredInQueue` uses a second `feed_open` that returns `kRequestBusy` as a worker barrier. The worker is serial, so it answers that refusal only after it took the expired `get_image`. The busy path makes no gateway call and no `subscribe`.
2. `LeaseCount` uses a second `get_image` that returns `kRequestBusy` as the same kind of barrier. After that reply, any wrong stop from the feed release is already in the log.
3. `ExpiredDuringMatch` counts `source matched_publishers` events at 310 ms after the call. It then waits 200 ms and checks that the count did not rise. Without the deadline check, the worker would add about 20 polls in that window.
4. `StopOutsideDeadline` uses `delay(kStreamStop, 500 ms)` and an `on_stream_stop` note that runs after the delay. The log at the `get_image` return must not hold that note.
5. `DeadlinePassed` uses the real 2000 ms default and a 3000 ms `stream_start` block, so the case runs about 3 s.

### Stress cases

1. `EmptyFeedAndBadOptions` sends the `0ms` and `-5ms` `get_image` calls before the capacity refusals. The FIFO worker queue then proves that the expired requests opened no subscription.
2. `RandomizedChaos` adds `get_image` as operation 7 of 0 to 8 in both churn threads, with a deadline from -1 to 60 ms. The new operation changes the random sequence of the fixed seed.
3. `RandomizedChaos` tracks live feed slots in `ChaosRound::live_feeds`. A slot leaves the count before its `Feed` closes, and a granted `Feed` joins the count after `feed_open` returns. So the count never runs ahead of the controller leases, and a count of 2 proves two live feeds.
4. `GetImageShutdownDestroyRace` runs 120 times. Even runs race a request that waits behind a 20 ms `stream_start`. Odd runs race a caller that waits in `take` on a warm stream. Half of the runs also call `shutdown()` on another thread before the destructor.
5. In the race case, the second call counts as inside the controller when `queued_requests` is above 0 or the call returned. Only then does the test start the destructor.

## Unclear points and conflicts

1. `ControllerStatus` reports only the total lease count. A sound per-kind check for `get_image` leases is not possible from `status()` and caller timing. A `get_image` lease stays in the set after the call returns, until the worker handles the release. `RandomizedChaos` therefore checks that the total never exceeds 2 and that live feeds never exceed 1. A second `get_image` lease with a live feed gives 3 and fails the check. A second `get_image` lease with no live feed is not caught there. `Controller.Busy` covers that case directly.
2. Design take loop step 3 names only `kFeedClosed`. The task says to return any `take` error. The code returns any error, and only `kFeedClosed` can occur.
3. `controller_lifecycle_test.cpp` has a step 5 `kSanitizedBuild` check that sets 20 or 3 runs. This conflicts with the rule against sanitizer detection, but design section 11 prescribes those counts. Step 6 did not change it, and no new case reads it.
4. `FrameAfterDeadlineRejected` step 5 sleeps until 350 ms after the `get_image` call. The test measures that time from `ImageCaller` construction. The controller computes its deadline a little later, so the real margin is slightly less than 50 ms.
5. `ExpiredDuringMatch` follows the design limit of 310 ms. A worker that passes its check point before 300 ms and then stalls for more than 10 ms before the poll would log a poll after 310 ms. This is possible under a heavy sanitizer load.
6. Design section 8, "Lifecycle and shutdown", gives no rule for a `get_image` with `deadline <= 0` that races a concurrent `shutdown()`. If the post succeeds first, the caller returns `kDeadlinePassed`. If the shutdown comes first, the post fails and the caller returns `kFeedClosed`. `feed_open` behaves the same way.

## Review focus

1. `take_fresh` and `get_image` in `src/acquisition_controller.cpp`. Make sure that no path reads `this` or `impl_` after `post_and_wait` returns. Make sure also that the local `Feed` is destroyed before each return.
2. The `R` read in `StreamSession::handle_request`. It must come before `frames_.subscribe`, and only for `LeaseKind::kGetImage`.
3. `RequestState::record_cutoff` and `cutoff`. Both lock only `RequestState::mutex`, and no caller holds `ControlBlock::mutex_` at that time.
4. The slot count in `RandomizedChaos` (`leave_live_count`, `open_chaos_feed`, and operation 6). A wrong order would give a false failure or hide a double grant.
5. The object lifetime in `GetImageShutdownDestroyRace`. The callers hold a raw controller pointer. The test starts the destructor only after each call is queued, in `take`, or returned, and only after `kShutDown` shows the pin of an explicit `shutdown()`.
6. `ImageCaller` in `test/controller_test_support.hpp`. The thread member is last, so the fields exist before the body runs and the join comes before the fields go away.
