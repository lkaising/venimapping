# Round 2 fixes

The fix applies all 25 findings of the round 2 audit. It rejects no finding. Each change keeps the behavior and the frozen endpoints of steps 2 and 3.

| Finding | Status | What changed or why it was rejected |
|---|---|---|
| r2-1 | applied | `acquisition_error.hpp`: the `AcquisitionCode` line now ends with `// NOLINT(performance-enum-size): matches Error::code()`. The line has 100 columns. Q6 compares only the token `NOLINT(performance-enum-size)`, and that token does not change. |
| r2-2 | applied | `image_frame.hpp`: added the two comment lines from the finding above `ImageFrame::create`. The declaration does not change. |
| r2-3 | applied | `frame_source.hpp`: the `SubscribeOptions::capacity` comment now gives the range 1 through 4 and the eviction of the oldest pending frame. The field and its default do not change. |
| r2-4 | applied | `frame_source.hpp`: replaced the `FrameSubscription` thread comment with the three lines from the finding. They follow the order of the checks in `pull_under_lock`: closed, then wrong thread, then bind. |
| r2-5 | applied | `frame_fanout.hpp`: renamed `QueueBlock::count` to `pending_frames`. `frame_fanout.cpp`: changed each use in `pop_oldest`, `push_frame`, `clear_queue`, the wait predicate, and the empty check of `pull_under_lock`. |
| r2-6 | applied | `frame_fanout.hpp`: renamed `QueueBlock::node` to `open_queue_position` and replaced its comment with the text from the finding. `frame_fanout.cpp`: changed the three uses in `FanoutSubscription::close`, the reset in `~FrameFanout`, and the assignment in `subscribe`. The local `node` in `subscribe` keeps its name. |
| r2-7 | applied | `frame_fanout.hpp`: replaced the `QueueBlock::waiting_pulls` comment with the text from the finding. |
| r2-8 | applied | `frame_fanout.cpp`: `FrameHolders::take` now takes `std::optional<ImageFrame> frame` by value and returns from the loop. It uses the code from the finding. `drop_oldest` is now `holders.take(pop_oldest(queue));`. A duplicate or an overflow reference now dies with the parameter at the end of the call, which is still under the fan-out lock. |
| r2-9 | applied | `frame_fanout.cpp`: `ring_slot` now returns `(queue.head + offset) % queue.ring.size()`. The ring has `kMaxQueueCapacity` slots, so each index stays the same. |
| r2-10 | applied | `frame_fanout.cpp`: deleted the two comment lines above `consumer_token`. The body does not change. |
| r2-11 | applied | `frame_fanout.cpp`: moved the second closed check of `pull_under_lock` into the deadline branch, after `--queue.waiting_pulls;`. A pull with no deadline holds the lock from the first closed check to the pop, so `closed` cannot change on that path. |
| r2-12 | applied | `frame_fanout.cpp`: replaced the allocation comment in `FrameFanout::subscribe` with the text from the finding. |
| r2-13 | applied | `frame_fanout.cpp`: `try_admit` now binds `auto& block = *staged;`, writes both fields through `block`, and emplaces `ImageFrame{std::move(block)}`. The `shared_ptr<Block>` rvalue converts to `shared_ptr<const Block>`, as it does in `ImageFrame::create`. |
| r2-14 | applied | `frame_fanout.cpp`: `record_callback_duration` uses the code from the finding. It renames `seen` to `observed_max` and adds the comment in the loop body. |
| r2-15 | applied | `test_clock.hpp`: replaced the `steady_reads` comment with the two lines from the finding. The declaration does not change. |
| r2-16 | applied | `acquisition_error_test.cpp`: deleted the compile-time comment in `AcquisitionError.FixedNumbers`. All 14 `static_assert` lines and both string checks stay. |
| r2-17 | applied | `acquisition_error_test.cpp`: added `constexpr std::int32_t kSharedCode = 5;` in `AcquisitionError.Factory`. Used it in the three factory calls and in `EXPECT_EQ(error.code(), kSharedCode)`. |
| r2-18 | applied | `image_frame_test.cpp`: `make_fields` now returns the designated initializer from the finding. The two fields that it skips, `is_bigendian` and `significant_bits`, have default member initializers, so GCC gives no `-Wmissing-field-initializers` warning. |
| r2-19 | applied | `image_frame_test.cpp`: renamed `c` to `layout_case` and put each `ImageFrame::create` argument on its own line, as `BinPackArguments: false` gives. The `EXPECT_TRUE` line moves `<< layout_case.name` to a second line, because one line would have 103 columns. |
| r2-20 | applied | `frame_fanout_test.cpp`: `make_fields` now returns the designated initializer from the finding. The skipped fields have default member initializers. |
| r2-21 | applied | `frame_fanout_test.cpp`: replaced the `wait_for` comment with the text from the finding. |
| r2-22 | applied | `frame_fanout_test.cpp`: replaced the comment above the `later` subscription in `Fanout.SequenceFromOne` with the text from the finding. |
| r2-23 | applied | `frame_fanout_test.cpp`: added `TimedPull` below `wait_for` with the code from the finding. `Fanout.CloseWakesTake` and `Fanout.SourceGone` now start `pull.run` on the consumer thread and read `pull.result` and `pull.returned_at` after the join. The `wake` line of `CloseWakesTake` now wraps after `=`, because one line would have 103 columns. |
| r2-24 | applied | `frame_fanout_test.cpp`: added `constexpr std::size_t kCallbackCount = 10;` in `Fanout.CallbackDuration`. The loop, the receipt check, and the read count check (`2 * kCallbackCount`) use it. |
| r2-25 | applied | `CMakeLists.txt`: deleted the `test` path from the `PRIVATE` include directories of `test_frame_fanout`. The quoted includes `fakes/test_clock.hpp` and `test_clock.hpp` resolve from the directory of the file that includes them. `frame_support/frame_fanout.hpp` resolves through `src`. |

## Conflict between the checklist and the reference code

1. r2-1 keeps the `NOLINT` and its reason on the enum line, as `GatewayDiagnostic` in `gateway_errors.hpp` does. The reference line has 128 columns. The step 2-3 line now has 100 columns, so it also meets the 100-column rule.

## Notes for the next audit

1. `frame_source.hpp`, `SubscribeOptions::capacity`: the new comment drops the reason for the default of 1, that newer frames have priority. The design states this reason in section 7.
2. `frame_fanout.cpp`, `FrameHolders::take`: the last comment says when an unmatched reference can occur. It does not say that this reference releases under the fan-out lock when the parameter dies. The old comment said that.
3. `frame_fanout.hpp`, `QueueBlock::waiting_pulls`: the new comment no longer names `FrameFanout::waiting_pulls()` as the reader. The comment on `FrameFanout::waiting_pulls()` still gives the test use.
4. `frame_fanout.hpp`, `kMaxQueueCapacity`: the comment explains the bound of 4 through the four frame holders. The holder array size comes from `kMaxQueueCapacity`, so the reason is circular. The design reason for 4 is in section 7.
5. `frame_fanout_test.cpp`, `TimedPull`: the helper is a `struct` with a member function. The reference code uses `struct` only for plain data, for example `TriggerInfo` and `FeatureInfo`.
6. `frame_fanout.cpp`, `try_admit`: after the move, `staged` holds a null `shared_ptr` until the function returns. This is safe, but a reader can mistake `staged` for a live block.
