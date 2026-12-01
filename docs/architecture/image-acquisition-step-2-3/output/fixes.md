# Step 2-3 review fixes

This file answers each finding in `output/review.md` and `output/review.json`. Paths are relative to the output root. No build ran in this task. The runner builds and tests the package after this task.

## Summary

| Id | Result | Files |
|---|---|---|
| r1 | Fixed | `src/frame_support/frame_fanout.hpp`, `src/frame_support/frame_fanout.cpp`, `test/frame_fanout_test.cpp` |
| r2 | Fixed | `src/frame_support/frame_fanout.hpp`, `src/frame_support/frame_fanout.cpp`, `test/frame_fanout_test.cpp` |
| r3 | Fixed | `test/frame_fanout_test.cpp` |
| r4 | Fixed | `test/frame_fanout_test.cpp` |
| r5 | Fixed | `test/frame_fanout_test.cpp` |
| r6 | Fixed | `test/frame_fanout_test.cpp` |
| r7 | Fixed | `test/fakes/test_clock.hpp`, `test/fakes/test_clock.cpp`, `test/frame_fanout_test.cpp` |
| r8 | Fixed | `test/fakes/test_clock.hpp`, `test/fakes/test_clock.cpp`, `test/frame_fanout_test.cpp` |
| r9 | Fixed | `test/frame_fanout_test.cpp` |
| r10 | Fixed | `test/image_frame_test.cpp` |

All paths in the table are under `src/venimapping_camera/`.

## r1

Result: Fixed.

The finding is correct. The C++ standard lets a new thread get the `std::thread::id` of a thread that ended. A new thread with a reused ID then passed the consumer check. Design section 7 says that a pull from another thread on an open subscription returns `kWrongThread`.

What changed:

1. `QueueBlock::consumer` is now a `std::uint64_t` token. Zero means that no pull has bound the queue.
2. `consumer_token()` in `frame_fanout.cpp` gives each thread one token from a static atomic counter. A `thread_local` keeps the token. The counter never gives a value twice, so a token is not reused.
3. `pull` gets the token before it takes the fan-out lock. The lock section does no new work.
4. `frame_fanout.hpp` no longer includes `<thread>`, because no field uses `std::thread::id`.
5. `Fanout.WrongThread` now also opens an empty subscription. A first thread makes an empty `try_take` and exits. A second thread then calls `try_take` and must get `kWrongThread`. This checks that an empty first pull binds the thread, and that the binding holds after its thread exits.

## r2

Result: Fixed.

The finding is correct. `pull` checks the closed flag before it waits. A close before the wait starts gives `kFeedClosed` without a wake. The 20 ms pause in `Fanout.CloseWakesTake` made the wake path likely, but not certain. `Fanout.SourceGone` started both pulls after teardown, so it did not test the teardown wake. Design section 7 says that a waiting or later pull returns `kFeedClosed` when the source goes away.

What changed:

1. `QueueBlock` has a new `waiting_pulls` count. `pull` increments it before `pull_cv.wait_until` and decrements it after, under the fan-out lock.
2. `FrameFanout::waiting_pulls()` adds the counts of the linked queues under the fan-out lock.
3. A new test helper `wait_for` polls a condition with the `TestClock::kWaitLimit` deadline.
4. `Fanout.CloseWakesTake` closes the subscription only after `waiting_pulls()` is 1. The condition variable releases the lock only while the pull waits, so a close after that read must wake the pull. A missing notification makes the pull wait 10 s, and the 50 ms check fails.
5. `Fanout.SourceGone` adds a second subscription after the push, so its queue is empty. A consumer thread waits in `take(10s)`. The test destroys the source after `waiting_pulls()` is 1. The pull must return `kFeedClosed` within 50 ms. The checks on the first subscription stay the same.

Difference from the design: design section 7, "Admission and loss reporting", lists the methods of `FrameFanout`. It does not list `waiting_pulls()`. The tests need a point that proves the pull waits, and `FrameSubscription` has no such point. `FrameFanout` is private to the package, so the public frame API does not change.

## r3

Result: Fixed.

The finding is correct. The test used one subscription, so it could not show that a push reaches each open queue. It also could not show that the sequence is per source and not per subscription. Design section 11 says that `Fanout.SequenceFromOne` guards against a sequence per subscription.

What changed: `Fanout.SequenceFromOne` links a second subscription after frames 1 and 2. Both queues must then get frames 4 and 6. The test also checks `frames_delivered` as 4 on the first queue and 2 on the second queue.

## r4

Result: Fixed.

The finding is correct. A check that uses `==` in place of `<=` passed the old test. Design section 7, step 5, discards a stamp at or below the boundary.

What changed: `Fanout.BoundaryDiscards` reads the clock before `open_admission` and checks that `boundary_ns` equals that value. It then injects stamps at the boundary minus 1 ns, at the boundary, and at the boundary plus 1 ns. The first two stamps must count in `discarded_admission` and leave the queue empty. The third stamp must reach the queue.

## r5

Result: Fixed.

The finding is correct. The old test used only the 12673 s stamp, so a 2 s limit or a check in one direction also passed. Design section 7, step 4, discards a stamp that differs from the realtime read by more than 1 s.

What changed: `Fanout.StampBasisDiscards` does not call `advance`, so the boundary equals each realtime read. The test injects five messages.

1. The 12673 s camera-clock stamp must count in `discarded_stamp_basis`.
2. Realtime plus 1 s plus 1 ns must count in `discarded_stamp_basis`.
3. Realtime minus 1 s minus 1 ns must count in `discarded_stamp_basis`.
4. Realtime minus 1 s must pass the stamp check and count in `discarded_admission`.
5. Realtime plus 1 s must reach the queue with `receive_seq` 5.

The `receive_seq` of 5 shows that each stamp-basis discard took its own number.

## r6

Result: Fixed.

The finding is correct. The old test made the third push on the thread that pulls later. A push that waits for space would block the test executable until the ctest timeout. Design section 11 says that `Fanout.DropOldest` guards against a full queue that blocks the callback. The `FakeFrameSource` rules in section 11 also say that a test fails at a limit and does not hang.

What changed: `Fanout.DropOldest` makes the third push on a producer thread. The test waits for the push with the `TestClock::kWaitLimit` deadline. If the push does not return, the test closes the subscription, which clears the queue and frees space for a waiting producer. The test then joins the producer and fails.

## r7

Result: Fixed.

The finding is correct. `TestClock::steady_now()` ignored the result of `wait_for`. An expired hold let the callback go on after 5 s, and `Fanout.InFlightPushAfterLink` still passed.

What changed:

1. `TestClock` has a new `hold_expired_` flag. `steady_now()` sets it under the clock mutex when the hold ends at `kWaitLimit`.
2. `TestClock::hold_expired()` reads the flag under the clock mutex. `arm_hold` does not clear it, so a later hold cannot hide an earlier expiry.
3. `Fanout.InFlightPushAfterLink` checks `EXPECT_FALSE(clock.hold_expired())` after it joins the helper.

Difference from the design: design section 11, "Fakes", shows the `TestClock` interface without `hold_expired()`. The method adds a check and does not change the other methods.

## r8

Result: Fixed.

The finding is correct. The old checks were a positive total, a positive maximum, and a total at or above the maximum. A total that held the maximum also passed. Design section 7 says that `callback_ns_total` is the sum of the measured intervals and `callback_ns_max` is the longest one.

What changed:

1. `TestClock::steady_now()` records each result under the clock mutex. `TestClock::steady_reads()` returns a copy of the list.
2. In `Fanout.CallbackDuration`, only `on_message` calls `steady_now()`, two times for each callback. The test checks that there are 20 reads. It computes each interval from a pair of reads.
3. The test checks that `callback_ns_total` equals the sum of the 10 intervals and `callback_ns_max` equals the longest interval. The fan-out computes each interval from the same two values in nanoseconds, so the equality is exact.
4. The test does not arm a hold, as design section 11, "Fakes", item 4, requires.

Difference from the design: design section 11, "Fakes", shows the `TestClock` interface without `steady_reads()`. The method adds a record and does not change the value that `steady_now()` returns.

## r9

Result: Fixed.

The finding is correct. Design section 7 says that `subscribe` accepts capacities 1 through 4 and that the error text gives the supplied capacity. The old test checked only 1 and 4 and did not read the error text.

What changed: `Fanout.CapacityRange` subscribes with each capacity from 1 through 4. For capacities 0 and 5, it also checks that the error text contains `capacity 0` or `capacity 5`. The text in `FrameFanout::subscribe` is `subscription capacity {} is outside the range 1 to 4`, so the check passes with the current code.

## r10

Result: Fixed.

The finding is correct. `EXPECT_FALSE(watch.expired())` let the test go on after a failure. The loop then read the span of a freed payload, which is undefined behavior.

What changed: `ImageFrame.OutlivesOwnerHandle` uses `ASSERT_FALSE(watch.expired())`. The test stops before it reads the span if the frame did not keep its owner.

## Checks for the runner

1. No test case name changed. The three test executables keep the 19 cases that design section 11 lists.
2. The fan-out callback path does not change. `on_message` still does no heap allocation under the fan-out lock.
3. The new `waiting_pulls` field is read and written only under the fan-out lock. The new `TestClock` fields are read and written only under the clock mutex. The ThreadSanitizer run must show no new report.
4. `package.xml`, `camera_gateway_probe.cpp`, and `CMakeLists.txt` do not change.
