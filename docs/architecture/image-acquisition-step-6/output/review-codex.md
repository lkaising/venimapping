# Step 6 review

| Id | Severity | File | Finding | Evidence | Suggested fix |
|---|---|---|---|---|---|
| x1 | major | `src/venimapping_camera/test/acquisition_controller_stress_test.cpp` | `RandomizedChaos` accepts two image leases when no feed is open. | Lines 833–839 count live feeds. Lines 843–849 check only the shutdown result for images. Lines 990–992 allow two leases of any kind. | Hold one image caller in `take` with no feed open during a chaos round. Require `kRequestBusy` and an unchanged subscription count for the second caller. |
| x2 | major | `src/venimapping_camera/test/controller_leases_deadlines_test.cpp` | `FrameAfterDeadlineRejected` can inject its frame before the caller's deadline. | Line 270 measures 350 ms from `ImageCaller` construction. `controller_test_support.cpp:236–242` starts that clock before launching the caller. A 60 ms launch delay leaves 10 ms to accept the frame. | After the take hold starts, wait at least 300 ms before injecting. Keep the 350 ms target as the earliest injection time. |
| x3 | major | `src/venimapping_camera/test/controller_leases_deadlines_test.cpp` | `ExpiredDuringMatch` can pass with match polls after 310 ms. | Lines 349–355 compare two counts. A poll at 315 ms enters both counts if the first snapshot runs at 320 ms. A poll after the second snapshot enters neither. | Timestamp each match event in the existing source event sink. Queue a worker barrier before checking all timestamps against 310 ms. |
| x4 | major | `src/venimapping_camera/test/controller_leases_deadlines_test.cpp` | `DeadlinePassed` can hang on the missing deadline it must detect. | Lines 289–300 call `get_image` on the test thread. The start returns after three seconds. Without a request deadline, the empty image queue can then wait indefinitely. | Use `ImageCaller` with default options. Bound its join independently of the request deadline. Keep the 2000 ms timing and cleanup checks. |
| x5 | major | `src/venimapping_camera/test/acquisition_controller_stress_test.cpp` | A stuck image caller can block `RandomizedChaos` teardown indefinitely. | Lines 845–846 call `get_image` inside a churn thread. Lines 1005–1010 and 1029–1033 run shutdown and join threads without an independent timeout. | Run each complete chaos round on a `LimitedThread`. Bound its join past the longest expected round. |
| x6 | minor | `src/venimapping_camera/test/acquisition_controller_stress_test.cpp` | The cold destruction race can pass after both requests have left the worker queue. | Lines 1072–1074 delay `stream_start` by 20 ms. Lines 1096–1103 accept a second call that already returned. The first caller can reach `take` before teardown starts. | Hold `stream_start` on a bounded gate. Wait for the second request to queue. Start teardown before releasing the gate. |
| x7 | minor | `src/venimapping_camera/test/controller_lifecycle_test.cpp` | `FeedCloseThenDestroy` can miss a destructor that posts a second release. | Lines 541–546 close and destroy the feed before checking the first release. `control_block.cpp:176–185,223` combines pending release notifications in one flag. Both posts can cause one worker wake. | Close the feed. Wait for one remaining lease before destroying it. Then check the 300 ms window and the image result. |
| x8 | minor | `src/venimapping_camera/test/controller_leases_deadlines_test.cpp` | `StopOutsideDeadline` can reject a caller that returned before the stop ended. | Lines 371–379 include cold startup in a 500 ms limit and read the stop log after return. A scheduling delay can fail either check despite correct event order. | Keep the 500 ms stop delay. Hold the stop callback on a bounded gate until the test observes the image caller return. |
| x9 | minor | `src/venimapping_camera/test/acquisition_controller_stress_test.cpp` | The shutdown check in `RandomizedChaos` passes even if no image call starts after shutdown. | Lines 847–849 count wrong results only. Lines 1029–1040 allow 20 ms of churn and then check for zero errors. Zero calls also give zero errors. | After shutdown returns, call `get_image` once in each round and require `kFeedClosed`. |
| x10 | minor | `src/venimapping_camera/test/acquisition_controller_stress_test.cpp` | `EmptyFeedAndBadOptions` can miss gateway calls from requests with nonpositive deadlines. | Lines 305–315 count opened subscriptions and `stream_start` calls. An unexpected feature read leaves both counts unchanged. Design line 688 rules out every gateway call for an expired queued request. | Wait for the initial stop to finish. Compare the full gateway log before the expired calls and after the capacity refusals. |
| x11 | minor | `src/venimapping_camera/include/venimapping_camera/acquisition_controller.hpp` | The public contract tells callers that every unsuccessful `get_image` returns `kDeadlinePassed`. | Lines 132–134 say `else kDeadlinePassed`. Design lines 1288–1294 require different caller actions for `kFeedClosed`, `kRequestBusy`, and stream errors. | Limit the deadline statement to expiry. Refer callers to section 9 for refusals and gateway errors. |

Evidence uses checkpoint `7dc70df`. Design line numbers refer to `docs/architecture/image-acquisition-design.md`.

The caller passes one absolute deadline to the request and the take loop. It checks expiry before each take and again before accepting a frame. See `src/acquisition_controller.cpp:103–125,208–219` under `src/venimapping_camera/`.

The worker reads the cutoff before subscribing. It adds the lease before delivery. See `src/acquisition_support/stream_session.cpp:171–193` under `src/venimapping_camera/`.

## Runner results

The runner recorded 43 passing controller cases and 20 passing stress cases. Both suites passed five repeats. See `colcon/build-1-a1/checks.md:19–37` beside the implementation notes.

The supplied colcon logs do not establish the sanitizer, clang-tidy, or include audit results required by design lines 2346–2347.

## Design questions

Design line 1203 assigns `kFeedClosed` to running requests at shutdown. Lines 682–683 assign `kDeadlinePassed` when the request expires. Which result takes priority if shutdown starts during a gateway call and the deadline passes before that call returns?

Design line 690 requires a checkpoint before each match poll. Line 1746 sets a 310 ms limit on the poll itself. Does that limit include a scheduler pause between the checkpoint and the poll?

## Out of scope

The step 5 lifecycle tests run 20 iterations under sanitizers and three in plain builds. Design line 1887 prescribes that difference. Step 6 did not change it. See `test/controller_lifecycle_test.cpp:18–31` under `src/venimapping_camera/`.
