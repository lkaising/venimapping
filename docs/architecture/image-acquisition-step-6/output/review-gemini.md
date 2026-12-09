# Step 6 review

The production code in `acquisition_controller.hpp`, `acquisition_controller.cpp`, `lease_link.*`, and `stream_session.*` meets the step 6 rules and keeps the step 5 concurrency invariants. Two minor test-strength issues exist in the new step 6 unit tests.

## Findings

| Id | Severity | File | Finding | Evidence | Suggested fix |
|---|---|---|---|---|---|
| g1 | minor | `src/venimapping_camera/test/controller_leases_deadlines_test.cpp` | `Controller.FrameAfterDeadlineRejected` computes its 350 ms sleep from `ImageCaller` construction, before `get_image` computes its 300 ms deadline. A thread start delay of 50 ms or more makes the test release the take hold before `deadline`, so `take_fresh` accepts frame M. | `controller_leases_deadlines_test.cpp:257-273` sleeps until `image.began() + kLateInject`. `controller_test_support.cpp:237-239` sets `began_` before thread start. `acquisition_controller.cpp:211` computes `deadline` inside `get_image`. | After `wait_until_take_held` returns on line 267, record `held_at = SteadyClock::now()`. Sleep until `held_at + kLateInject`, because `get_image` set `deadline` before `held_at`. |
| g2 | minor | `src/venimapping_camera/test/controller_lifecycle_test.cpp` | `Controller.FeedCloseThenDestroy` calls `feed->close()` and `feed.reset()` with no wait between them. A second release from a buggy destructor can coalesce into `ControlBlock::release_pending_` before the worker wakes. A counter-based worker then drops one lease, so the test still passes. | `controller_lifecycle_test.cpp:541-543` runs `feed->close()`, `feed.reset()`, and then waits for `leases == 1U`. `control_block.cpp:176-186` coalesces calls to `post_release()` into one `bool release_pending_` flag. Design section 11 guards against a second release from the destructor. | Wait for `rig_.status().leases == 1U` after `feed->close()`, before `feed.reset()`. The worker then clears `release_pending_` before the destructor runs. |

## Design questions

1. Design section 8 gives no precedence rule when a `get_image` with `deadline <= 0` posts before a concurrent `shutdown()`. In `src/venimapping_camera/src/acquisition_support/lease_link.cpp:54-71`, `RequestState::complete()` calls `deliver()`, which checks `steady_clock::now() >= deadline` and abandons with `kDeadlinePassed`. `feed_open` and `get_image` behave the same way.
2. `ControllerStatus` reports only total `leases` in `src/venimapping_camera/include/venimapping_camera/acquisition_controller.hpp:71`, and `FakeFrameSource` and `ControllerTestAccess` stay read-only in step 6. `ControllerStress.RandomizedChaos` checks `leases <= 2` and `live_feeds <= 1`, but cannot detect two concurrent `kGetImage` leases with no open `Feed`. `Controller.LeaseCount` in `src/venimapping_camera/test/controller_leases_deadlines_test.cpp:178-181` checks that case directly.
3. Design section 11 sets a 300 ms deadline and a 310 ms poll cutoff in `Controller.ExpiredDuringMatch` (`src/venimapping_camera/test/controller_leases_deadlines_test.cpp:334-359`). A 10 ms scheduling stall between `pass_check()` and `matched_publishers()` under heavy sanitizer load can log one poll after 310 ms.
4. Design section 11 asks for 20 sanitizer runs and fewer plain runs in the four step 5 lifecycle tests (`src/venimapping_camera/test/controller_lifecycle_test.cpp:18-31`). This conflicts with the task rule against sanitizer detection in tests. Step 6 did not change that code, and no step 6 test reads `kSanitizedBuild`.

## Out of scope

1. Per-kind lease counts in `ControllerStatus`, `ControllerTestAccess`, or `FakeFrameSource` would let `ControllerStress.RandomizedChaos` check `kGetImage <= 1` without a live `Feed`. That change modifies a step 5 public struct or a read-only file.
2. Checking `image->receive_seq() > frames_received` from before the call inside `chaos_get_image` goes beyond step 6. Step 6 assigns freshness checks to `Controller.WarmFreshness` and `Controller.InFlightFrameSkipped`.
3. Extending step 5 `ControllerStress.GetImageBusyMessage` to check the busy error text through `rig.get_image()` goes beyond step 6. Step 6 lists only `EmptyFeedAndBadOptions`, `RandomizedChaos`, and `GetImageShutdownDestroyRace` in `acquisition_controller_stress_test.cpp`.
