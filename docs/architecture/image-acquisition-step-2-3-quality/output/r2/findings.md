# Round 2 audit findings

Line numbers refer to worktree checkpoint `94fc84a666ec`. The audit covers both steps and their 19 test cases.

The gateway references use short functions, early returns, and an error helper that moves diagnostic text. They pass small values by value and borrow larger inputs. Their comments explain thread rules and lifetimes. The audit follows those patterns.

## `src/venimapping_camera/include/venimapping_camera/types/error.hpp`

The open worktree lines are 20 and 37 to 43. Round 1 added the parameter continuation on line 38.

| Function, member, or block | Findings |
|---|---|
| `ErrorDomain::kAcquisition` | no finding |
| `Error::from_acquisition` | no finding |

## `src/venimapping_camera/include/venimapping_camera/types/acquisition_error.hpp`

| Function, member, or block | Findings |
|---|---|
| `AcquisitionCode` | r2-1 |
| `AcquisitionCode::kFeedClosed, kDeadlinePassed, kStreamWedged, kFormatNotStreamable, kProfileMismatch, kSubscriptionNotMatched` | no finding |
| `AcquisitionCode::kWrongThread, kTriggerNoFrame, kRequestBusy, kInvalidArgument, kSourceCreateFailed` | no finding |
| `acquisition_error` | no finding |
| `is_acquisition` | no finding |
| `to_string` | no finding |

### r2-1 · `AcquisitionCode` · line 17 · comments

The enum declaration is 126 columns. The suppression reason repeats the enum base.

Replace line 17 with the declaration below.

```cpp
enum class AcquisitionCode : std::int32_t {  // NOLINT(performance-enum-size): matches Error::code()
```

The new line has 100 columns. The same check stays suppressed on the same declaration. The reason still links the enum base to `Error::code()`.

Reference. `src/venimapping_camera/src/gateway_support/gateway_errors.hpp`, `GatewayDiagnostic`.

Checklist conflict. The reference uses a longer reason on its enum line. Keep its same-line suppression and retain its reason in fewer words.

## `src/venimapping_camera/include/venimapping_camera/image_frame.hpp`

| Function, member, or block | Findings |
|---|---|
| `frame_support::FrameFanout forward declaration` | no finding |
| `ImageFrameFields` | no finding |
| `ImageFrameFields::width, height, step, encoding, is_bigendian, tf_frame, significant_bits, host_stamp_ns, receive_seq, stream_epoch` | no finding |
| `ImageFrame class and implicit copy and move operations` | no finding |
| `ImageFrame::create` | r2-2 |
| `ImageFrame::width` | no finding |
| `ImageFrame::height` | no finding |
| `ImageFrame::step` | no finding |
| `ImageFrame::encoding` | no finding |
| `ImageFrame::is_bigendian` | no finding |
| `ImageFrame::tf_frame` | no finding |
| `ImageFrame::significant_bits` | no finding |
| `ImageFrame::host_stamp_ns` | no finding |
| `ImageFrame::receive_seq` | no finding |
| `ImageFrame::stream_epoch` | no finding |
| `ImageFrame::pixels` | no finding |
| `ImageFrame friend frame_support::FrameFanout` | no finding |
| `ImageFrame::Block` | no finding |
| `ImageFrame::Block::fields, owner, pixels` | no finding |
| `ImageFrame::stage` | no finding |
| `ImageFrame::ImageFrame` | no finding |
| `ImageFrame::block_` | no finding |

### r2-2 · `ImageFrame::create` · line 39 · comments

The declaration leaves the relation between `owner` and `pixels` implicit. The span alone cannot keep the bytes alive.

Add these two lines above line 39.

```cpp
  // The frame retains owner and reads pixels without copying the bytes.
  // Make sure the span stays valid while a frame copy holds it.
```

The comment describes the existing shared block. The factory still checks the same layout and stores the same owner and span.

## `src/venimapping_camera/include/venimapping_camera/frame_source.hpp`

| Function, member, or block | Findings |
|---|---|
| `SubscribeOptions` | no finding |
| `SubscribeOptions::capacity` | r2-3 |
| `FrameSubscriptionStats` | no finding |
| `FrameSubscriptionStats::frames_delivered, queue_evictions, frames_cleared` | no finding |
| `EpochStart` | no finding |
| `EpochStart::epoch, boundary_ns` | no finding |
| `FrameSourceStats` | no finding |
| `FrameSourceStats::frames_received, frames_admitted, discarded_layout, discarded_stamp_basis, discarded_admission, callback_ns_max, callback_ns_total, transport_lost, last_admitted, current_epoch, admission_open` | no finding |
| `FrameSubscription class comment` | r2-4 |
| `FrameSubscription::FrameSubscription(const FrameSubscription&)` | no finding |
| `FrameSubscription::FrameSubscription(FrameSubscription&&)` | no finding |
| `FrameSubscription::operator=(const FrameSubscription&)` | no finding |
| `FrameSubscription::operator=(FrameSubscription&&)` | no finding |
| `FrameSubscription::~FrameSubscription` | no finding |
| `FrameSubscription::take` | r2-4 |
| `FrameSubscription::try_take` | r2-4 |
| `FrameSubscription::close` | no finding |
| `FrameSubscription::stats` | no finding |
| `FrameSubscription::FrameSubscription()` | no finding |
| `FrameSource class comment` | no finding |
| `FrameSource::FrameSource(const FrameSource&)` | no finding |
| `FrameSource::FrameSource(FrameSource&&)` | no finding |
| `FrameSource::operator=(const FrameSource&)` | no finding |
| `FrameSource::operator=(FrameSource&&)` | no finding |
| `FrameSource::~FrameSource` | no finding |
| `FrameSource::subscribe` | no finding |
| `FrameSource::matched_publishers` | no finding |
| `FrameSource::open_admission` | no finding |
| `FrameSource::close_admission` | no finding |
| `FrameSource::stats` | no finding |
| `FrameSource::FrameSource()` | no finding |

### r2-3 · `SubscribeOptions::capacity` · line 18 · comments

The capacity comment explains the default but omits the valid range. Callers must look up why a larger queue fails.

Replace line 18 with the comment below.

```cpp
  // Valid values are 1 through 4. At capacity, a push evicts the oldest pending frame.
```

Section 7 and `FrameFanout::subscribe` give the same limits. `push_frame` already evicts the oldest entry. The field, default, and validation stay the same.

### r2-4 · `FrameSubscription::take and FrameSubscription::try_take` · line 47 · comments

The class comment promises `kWrongThread` for a pull from another thread. A closed subscription returns `kFeedClosed` before it checks the thread.

Replace line 47 with these three lines.

```cpp
// A pull on a closed subscription returns kFeedClosed.
// The first pull on an open subscription binds the consumer thread.
// A pull on an open subscription from another thread returns kWrongThread.
```

The comment follows the closed and binding checks in `pull_under_lock`. The declarations and the comment about empty results stay the same.

## `src/venimapping_camera/src/image_frame.cpp`

| Function, member, or block | Findings |
|---|---|
| `check_layout` | no finding |
| `ImageFrame::create` | no finding |
| `ImageFrame::stage` | no finding |

## `src/venimapping_camera/src/frame_support/frame_fanout.hpp`

| Function, member, or block | Findings |
|---|---|
| `kMinQueueCapacity, kMaxQueueCapacity` | no finding |
| `FrameFanoutClock class comment` | no finding |
| `FrameFanoutClock::FrameFanoutClock(const FrameFanoutClock&)` | no finding |
| `FrameFanoutClock::FrameFanoutClock(FrameFanoutClock&&)` | no finding |
| `FrameFanoutClock::operator=(const FrameFanoutClock&)` | no finding |
| `FrameFanoutClock::operator=(FrameFanoutClock&&)` | no finding |
| `FrameFanoutClock::~FrameFanoutClock` | no finding |
| `FrameFanoutClock::realtime_ns` | no finding |
| `FrameFanoutClock::steady_now` | no finding |
| `FrameFanoutClock::FrameFanoutClock()` | no finding |
| `QueueBlock forward declaration, QueueList, kUnboundConsumer` | no finding |
| `QueueBlock::QueueBlock` | no finding |
| `QueueBlock::capacity, ring, head` | no finding |
| `QueueBlock::count` | r2-5 |
| `QueueBlock::pull_cv, closed` | no finding |
| `QueueBlock::node` | r2-6 |
| `QueueBlock::consumer` | no finding |
| `QueueBlock::waiting_pulls` | r2-7 |
| `QueueBlock::frames_delivered, queue_evictions, frames_cleared` | no finding |
| `SharedState::mutex, queues` | no finding |
| `FrameFanout class comment` | no finding |
| `FrameFanout::FrameFanout(FrameFanoutClock&)` | no finding |
| `FrameFanout::~FrameFanout` | no finding |
| `FrameFanout::FrameFanout(const FrameFanout&)` | no finding |
| `FrameFanout::FrameFanout(FrameFanout&&)` | no finding |
| `FrameFanout::operator=(const FrameFanout&)` | no finding |
| `FrameFanout::operator=(FrameFanout&&)` | no finding |
| `FrameFanout::subscribe` | no finding |
| `FrameFanout::open_admission` | no finding |
| `FrameFanout::close_admission` | no finding |
| `FrameFanout::stats` | no finding |
| `FrameFanout::set_transport_lost` | no finding |
| `FrameFanout::waiting_pulls` | no finding |
| `FrameFanout::on_message` | no finding |
| `FrameFanout::record_callback_duration` | no finding |
| `FrameFanout::try_admit` | no finding |
| `FrameFanout::clock_, state_` | no finding |
| `FrameFanout::admission_open_, current_epoch_, boundary_ns_, significant_bits_, last_admitted_, transport_lost_` | no finding |
| `FrameFanout::frames_received_, frames_admitted_, discarded_layout_, discarded_stamp_basis_, discarded_admission_, callback_ns_max_, callback_ns_total_` | no finding |

### r2-5 · `QueueBlock::count` · line 53 · naming

The name `count` does not identify which frames it counts. The queue also counts delivered, cleared, and evicted frames.

1. Rename `count` to `pending_frames` at line 53.
2. Replace `queue.count` at lines 68, 81, 85, 86, 93, 236, and 243 in `frame_fanout.cpp`.

The field stays zero-initialized. Each pop subtracts one and each push adds one. The full check, append index, clear loop, and pull checks use the same value under the fan-out lock.

### r2-6 · `QueueBlock::node` · line 57 · naming

The field named `node` stores an iterator, and the detached list can also hold the node. The name can identify which list the iterator is for.

1. Rename `node` to `open_queue_position` at line 57.
2. Update the three uses at lines 194 to 196 in `frame_fanout.cpp`.
3. Update the reset at line 267 and the assignment at line 294 in `frame_fanout.cpp`.
4. Replace line 56 with `// Points into SharedState::queues while the queue is linked.`

The optional iterator keeps its type. Each assignment, test, dereference, and reset stays under the same fan-out lock.

### r2-7 · `QueueBlock::waiting_pulls` · line 61 · comments

The comment calls every increment a blocked pull. A timed pull with a ready frame can return from the predicate wait without unlocking.

Replace line 61 with the comment below.

```cpp
  // Another thread sees a nonzero count only after a timed pull releases the mutex to wait.
```

A ready pull holds the mutex through the decrement. The test observes the count under that mutex, so its deterministic waiting check stays the same.

## `src/venimapping_camera/src/frame_support/frame_fanout.cpp`

| Function, member, or block | Findings |
|---|---|
| `kStampBasisLimitNs, FrameResult` | no finding |
| `FrameHolders class comment` | no finding |
| `FrameHolders::take` | r2-8 |
| `FrameHolders::holders_` | no finding |
| `ring_slot` | r2-9 |
| `ring_at` | no finding |
| `pop_oldest` | r2-5 |
| `drop_oldest` | r2-8 |
| `push_frame` | r2-5 |
| `clear_queue` | r2-5 |
| `close_queue` | no finding |
| `stamp_distance` | no finding |
| `deadline_after` | no finding |
| `consumer_token` | r2-10 |
| `PullFailure::kClosed, kWrongThread` | no finding |
| `LockedPull` | no finding |
| `to_pull_error` | no finding |
| `FanoutSubscription class comment` | no finding |
| `FanoutSubscription::FanoutSubscription` | no finding |
| `FanoutSubscription::~FanoutSubscription` | no finding |
| `FanoutSubscription::FanoutSubscription(const FanoutSubscription&)` | no finding |
| `FanoutSubscription::FanoutSubscription(FanoutSubscription&&)` | no finding |
| `FanoutSubscription::operator=(const FanoutSubscription&)` | no finding |
| `FanoutSubscription::operator=(FanoutSubscription&&)` | no finding |
| `FanoutSubscription::take` | no finding |
| `FanoutSubscription::try_take` | no finding |
| `FanoutSubscription::close` | r2-6 |
| `FanoutSubscription::stats` | no finding |
| `FanoutSubscription::pull` | no finding |
| `FanoutSubscription::pull_under_lock` | r2-5, r2-11 |
| `FanoutSubscription::state_, queue_` | no finding |
| `FrameFanout::FrameFanout` | no finding |
| `FrameFanout::~FrameFanout` | r2-6 |
| `FrameFanout::subscribe` | r2-6, r2-12 |
| `FrameFanout::open_admission` | no finding |
| `FrameFanout::close_admission` | no finding |
| `FrameFanout::stats` | no finding |
| `FrameFanout::set_transport_lost` | no finding |
| `FrameFanout::waiting_pulls` | no finding |
| `FrameFanout::on_message` | no finding |
| `FrameFanout::try_admit` | r2-13 |
| `FrameFanout::record_callback_duration` | r2-14 |

### r2-8 · `FrameHolders::take and drop_oldest` · line 31 · structure

`drop_oldest` creates a local optional so `take` can consume it by reference. `take` must reset that optional on each nonempty path.

1. Replace lines 31 to 48 with this function.

   ```cpp
     void take(std::optional<ImageFrame> frame) noexcept
     {
       if (!frame) {
         return;
       }
       // Occupied holders come first, so no duplicate can follow an empty holder.
       for (auto& holder : holders_) {
         if (!holder) {
           holder = std::move(frame);
           return;
         }
         if (holder->receive_seq() == frame->receive_seq()) {
           return;
         }
       }
       // A full array without a match can only occur if the queue suffix rule fails.
     }
   ```

2. Replace lines 74 and 75 with `holders.take(pop_oldest(queue));`.

An empty argument still returns at once. The first free holder still takes the reference. The argument releases a duplicate before the caller unlocks. The full-array fallback also releases its reference under the lock. The holders still release retained references after the unlock. Both functions are internal.

Reference. `src/venimapping_camera/src/vimbax_camera_gateway.cpp`, `VimbaXCameraGateway::call and VimbaXCameraGateway::call_checking_driver_error`.

### r2-9 · `ring_slot` · line 56 · readability

The index wraps at `kMaxQueueCapacity`, which also limits the capacity a subscription can request. The modulus is the physical size of the ring.

Replace line 56 with `return (queue.head + offset) % queue.ring.size();`.

The ring has `kMaxQueueCapacity` slots. The expression gives the same index at every accepted capacity, including when a short queue crosses the end.

### r2-10 · `consumer_token` · line 129 · comments

The comment says the counter never repeats, but the unsigned counter wraps. `QueueBlock::consumer` already explains why the code uses tokens.

Delete lines 129 and 130. Keep the thread ID reuse comment on `QueueBlock::consumer`.

The counter still starts at `kUnboundConsumer + 1` and uses the same atomic increment. Per-thread initialization and queue binding keep the same behavior.

### r2-11 · `FanoutSubscription::pull_under_lock` · line 240 · logic

The pull checks for close a second time even when it has no deadline. The mutex can only be released at the wait.

Move lines 240 to 242 into the deadline branch. Put them directly after `--queue.waiting_pulls;` and before the closing brace on line 238.

A pull without a deadline keeps the mutex from the first check to the pop. A timed pull checks for close after the wait. Both errors still reach `transform_error` after unlock. The wait, counter, and both success results stay the same.

### r2-12 · `FrameFanout::subscribe` · line 283 · comments

The comment says the locked section only splices the node. It also saves the iterator so a later close can detach the queue.

Replace line 283 with the comment below.

```cpp
  // Allocate the queue, list node, and subscription before taking the fan-out lock.
```

The comment names the allocations outside the lock. Splice and iterator assignment keep their current order under the lock.

### r2-13 · `FrameFanout::try_admit` · line 396 · readability

The success path dereferences the expected block three times and spells out the shared pointer conversion. Both field writes and the move use the same staged handle.

Replace lines 396 to 398 with these four lines.

```cpp
  auto& block = *staged;
  block->fields.stream_epoch = current_epoch_;
  block->fields.significant_bits = significant_bits_;
  incoming.emplace(ImageFrame{std::move(block)});
```

The reference adds no owner. The private constructor accepts the same rvalue conversion to a const block that `ImageFrame::create` uses. Keep `incoming` and `holders` above the lock so both still release their references after unlocking.

### r2-14 · `FrameFanout::record_callback_duration` · line 413 · naming

The name `seen` gives no indication that it holds the observed maximum. The empty loop leaves the update of that value implicit.

Replace lines 413 to 415 with this code.

```cpp
  std::uint64_t observed_max = callback_ns_max_.load();
  while (elapsed_ns > observed_max &&
         !callback_ns_max_.compare_exchange_weak(observed_max, elapsed_ns)) {
    // A failed exchange refreshes observed_max before the next comparison.
  }
```

The loop still stops after a successful update or after it observes a maximum at least as large as the sample. The atomic operations and their memory ordering stay the same.

## `src/venimapping_camera/test/fakes/test_clock.hpp`

| Function, member, or block | Findings |
|---|---|
| `TestClock class declaration` | no finding |
| `TestClock::kWaitLimit` | no finding |
| `TestClock::TestClock` | no finding |
| `TestClock::realtime_ns` | no finding |
| `TestClock::steady_now` | no finding |
| `TestClock::advance` | no finding |
| `TestClock::arm_hold` | no finding |
| `TestClock::wait_until_held` | no finding |
| `TestClock::release_hold` | no finding |
| `TestClock::hold_expired` | no finding |
| `TestClock::steady_reads` | r2-15 |
| `TestClock::mutex_, changed_, realtime_ns_, hold_thread_, held_, released_, hold_expired_, steady_reads_` | no finding |

### r2-15 · `TestClock::steady_reads` · line 35 · comments

The comment promises call order. `steady_now` reads the clock before it locks, so concurrent calls can append in a different order.

Replace lines 35 and 36 with these two lines.

```cpp
  // Samples in the order they were appended under the mutex.
  // Serial calls preserve sample order for duration checks.
```

The accessor still returns the same vector copy under the mutex. `Fanout.CallbackDuration` injects frames on one thread and pairs the same two samples per callback.

## `src/venimapping_camera/test/fakes/test_clock.cpp`

| Function, member, or block | Findings |
|---|---|
| `TestClock::TestClock` | no finding |
| `TestClock::realtime_ns` | no finding |
| `TestClock::steady_now` | no finding |
| `TestClock::advance` | no finding |
| `TestClock::arm_hold` | no finding |
| `TestClock::wait_until_held` | no finding |
| `TestClock::release_hold` | no finding |
| `TestClock::hold_expired` | no finding |
| `TestClock::steady_reads` | no finding |

## `src/venimapping_camera/test/acquisition_error_test.cpp`

| Function, member, or block | Findings |
|---|---|
| `number` | no finding |
| `AcquisitionError.FixedNumbers` | r2-16 |
| `AcquisitionError.Factory` | r2-17 |

### r2-16 · `AcquisitionError.FixedNumbers` · line 23 · comments

The comment explains that a failed `static_assert` fails the build. The assertions already show the compile-time checks.

Delete line 23. Keep the domain and acquisition code assertions in their current groups.

The test keeps all 14 static assertions and both string comparisons. Their operands and expected values stay the same.

### r2-17 · `AcquisitionError.Factory` · line 47 · tests

Four literals use the number 5. The test relies on those values remaining equal across all three error domains.

1. Add `constexpr std::int32_t kSharedCode = 5;` before line 47.
2. Use `kSharedCode` in the calls to `from_acquisition`, `from_driver`, and `from_gateway`.
3. Use `kSharedCode` as the expected operand of `EXPECT_EQ(error.code(), 5)`.

The literal 5 still supplies all three factory codes and the expected code. The domain checks, messages, and both same-number rejection assertions keep their inputs.

## `src/venimapping_camera/test/image_frame_test.cpp`

| Function, member, or block | Findings |
|---|---|
| `make_fields` | r2-18 |
| `make_payload` | no finding |
| `ImageFrame.RejectsBadLayout` | r2-18, r2-19 |
| `ImageFrame.RejectsBadLayout local Case::name, width, height, step` | no finding |
| `ImageFrame.CopySharesOwner` | r2-18 |
| `ImageFrame.OutlivesOwnerHandle` | r2-18 |

### r2-18 · `make_fields` · line 19 · tests

The test helper assigns six fields after default construction. A designated initializer shows the field values in one expression.

Replace lines 19 to 26 with this return statement.

```cpp
  return ImageFrameFields{
      .width = width,
      .height = height,
      .step = step,
      .encoding = "mono8",
      .tf_frame = "camera_optical_frame",
      .host_stamp_ns = 1'000'000'000,
  };
```

All six field values and the defaults of the other fields stay the same. Layout, pointer, owner count, encoding, and lifetime assertions still get the same inputs.

Reference. `src/venimapping_camera/src/gateway_support/vimbax_response_conversion.cpp`, `to_camera_status`.

### r2-19 · `ImageFrame.RejectsBadLayout` · line 53 · naming

The loop uses `c` for each layout case. The short name makes the field reads and failure messages harder to scan.

Rename `c` to `layout_case` on lines 53 to 57. Wrap the `ImageFrame::create` arguments on separate lines, starting after the opening parenthesis.

The same layout values, owner, and span go to `create`. Each assertion keeps its expected result and the same case name on failure.

## `src/venimapping_camera/test/frame_fanout_test.cpp`

| Function, member, or block | Findings |
|---|---|
| `TestClock, FrameFanout, std::chrono_literals, FrameResult` | no finding |
| `kWidth, kHeight, kStep, kCameraClockStampNs, kStampBasisLimitNs, kSignificantBits, kWakeLimit` | no finding |
| `make_fields` | r2-20 |
| `inject_at` | no finding |
| `inject` | no finding |
| `open_admission` | no finding |
| `try_subscribe` | no finding |
| `subscribe` | no finding |
| `try_take_frame` | no finding |
| `is_error(const FrameResult&, AcquisitionCode)` | no finding |
| `is_error(const std::optional<FrameResult>&, AcquisitionCode)` | no finding |
| `wait_for` | r2-21 |
| `Fanout.SequenceFromOne` | r2-22 |
| `Fanout.ClosedAdmissionDiscards` | no finding |
| `Fanout.BoundaryDiscards` | no finding |
| `Fanout.StampBasisDiscards` | no finding |
| `Fanout.EpochAndBits` | no finding |
| `Fanout.DropOldest` | no finding |
| `Fanout.CapacityRange` | no finding |
| `Fanout.CloseWakesTake` | r2-23 |
| `Fanout.CloseAdmissionClears` | no finding |
| `Fanout.WrongThread` | no finding |
| `Fanout.SubscribeAfterPush` | no finding |
| `Fanout.InFlightPushAfterLink` | no finding |
| `Fanout.CallbackDuration` | r2-24 |
| `Fanout.SourceGone` | r2-23 |

### r2-20 · `make_fields` · line 37 · tests

The test helper assigns six fields after default construction. A designated initializer shows the field values in one expression.

Replace lines 37 to 44 with this return statement.

```cpp
  return ImageFrameFields{
      .width = width,
      .height = kHeight,
      .step = kStep,
      .encoding = "mono8",
      .tf_frame = "camera_optical_frame",
      .host_stamp_ns = stamp,
  };
```

All six field values and the defaults of the other fields stay the same. Assertions on layout discards, stamps, sequence, epoch, and bit depth still receive the same frames.

Reference. `src/venimapping_camera/src/gateway_support/vimbax_response_conversion.cpp`, `to_camera_status`.

### r2-21 · `wait_for` · line 103 · comments

The comment gives each poll the TestClock limit. The helper sets one deadline per call and sleeps 1 ms between unsuccessful checks.

Replace line 103 with the comment below.

```cpp
// Uses one TestClock wait limit per call. Sleeps 1 ms between unsuccessful checks.
```

The helper still checks readiness before the deadline test. Each test keeps its polling predicate, deadline, and failure condition.

### r2-22 · `Fanout.SequenceFromOne` · line 134 · comments

The comment says the later queue shows a per-subscription sequence. The assertions check that both queues see the source sequence.

Replace line 134 with the comment below.

```cpp
  // This queue links after frame 2. A per-subscription counter would restart at 1.
```

Both queue links and all pushes and pulls stay in place. Both first reads after the layout discard must still give sequence 4.

### r2-23 · `Fanout.CloseWakesTake and Fanout.SourceGone` · line 342 · duplication

Both tests implement the same timed pull and record its return time before storing its result. The read order matters to the wake measurement.

1. Add this helper below `wait_for`.

   ```cpp
   struct TimedPull {
     std::optional<FrameResult> result;
     std::chrono::steady_clock::time_point returned_at;

     void run(FrameSubscription& subscription)
     {
       auto taken = subscription.take(10s);
       returned_at = std::chrono::steady_clock::now();
       result.emplace(std::move(taken));
     }
   };
   ```

2. Replace lines 342 to 348 with `TimedPull pull;` and
   `std::jthread consumer{[&] { pull.run(*subscription); }};`.
3. Replace lines 529 to 535 with `TimedPull pull;` and
   `std::jthread consumer{[&] { pull.run(*waiting_subscription); }};`.
4. In lines 359 and 544, check `is_error(pull.result, AcquisitionCode::kFeedClosed)`.
5. In lines 360 and 546, use `pull.returned_at` as the left operand of the subtraction.

Both threads still take with a 10 s timeout and record the clock before moving the result. Both tests wait for one blocked pull before close or teardown. Each join still precedes the reads. Both error checks and both strict 50 ms comparisons read the same values.

### r2-24 · `Fanout.CallbackDuration` · line 490 · tests

The loop and its two count assertions use separate literals for the callback count and the clock reads. Each callback must give two reads.

1. Add `constexpr std::size_t kCallbackCount = 10;` before line 490.
2. Replace the loop header with `for (std::size_t i = 0; i < kCallbackCount; ++i) {`.
3. Use `kCallbackCount` as the expected value at line 495.
4. Use `2 * kCallbackCount` as the expected value at line 503.

The test still injects 10 callbacks and checks for 10 receipts and 20 reads. The sum, maximum, interval order, and positive duration checks stay the same.

## `src/venimapping_camera/CMakeLists.txt`

The open lines are 58 to 101.

| Function, member, or block | Findings |
|---|---|
| `test_acquisition_error block, lines 58 to 68` | no finding |
| `venimapping_camera_frame_api library and properties, lines 70 to 81` | no finding |
| `venimapping_camera_frame_api install, lines 83 to 87` | no finding |
| `test_image_frame, lines 90 to 91` | no finding |
| `test_frame_fanout, lines 93 to 99` | r2-25 |

### r2-25 · `test_frame_fanout private include directories` · line 98 · dead-code

The test directory is on the target include path even though each test source quotes its local header. The source directory is the only cross-directory include path these test sources need.

Delete line 98. Move the closing parenthesis to the end of the source directory argument on line 97.

`frame_fanout_test.cpp` finds `fakes/test_clock.hpp` beside the test source. `test_clock.cpp` finds `test_clock.hpp` in its own directory. The remaining path resolves `frame_support/frame_fanout.hpp`. Test sources, links, and consumer properties stay the same.

## Conflicts between the checklist and the reference code

1. The `GatewayDiagnostic` suppression and its reason sit on the enum line. The same placement puts `AcquisitionCode` over 100 columns with the current reason. r2-1 keeps the placement and fits the reason on that line.

2. The checklist favors a C++23 idiom where it helps. The direct factory model, `gateway_errors.cpp`, `gateway_error`, explicitly casts the diagnostic to the type of `Error::code()`. Section 9 specifies the same cast. The audit keeps it in `acquisition_error`, `is_acquisition`, and the test helper `number`.

3. `gateway_errors.hpp` declares `gateway_error` without an explicit `[[nodiscard]]` because the return type has it. The frozen declaration of `acquisition_error` includes the attribute. The audit keeps it under Q5.

## Verdicts on earlier fixes

Commit `0b03e7d9e198` contains all 33 applied fixes. Round 1 has no static-fix record or repairs. The source diff from the run base to the checkpoint contains that one code commit.

| Finding | Verdict | Evidence |
|---|---|---|
| r1-1 | kept | The new line wraps the same parameter list. The nonzero assertion, acquisition domain, code, and moved text are identical. |
| r1-2 | kept | The comment adds the gateway example. `is_acquisition` still checks the acquisition domain before comparing the same numeric code. |
| r1-3 | kept | The comment names both string accessors. Both still return the same const references and every accessor keeps its declaration. |
| r1-4 | kept | The rvalue transform forwards the same staged error. On success it moves the same shared pointer into the const block of the returned frame. |
| r1-5 | kept | The helper rejects either zero dimension before testing the 64-bit product against the same span length. Both failures keep the same code and text. Only a successful check reaches the allocation. |
| r1-6 | kept | The name now includes the unit. The multiplication, comparison, and formatted value still use the same 64-bit byte count. |
| r1-7 | kept | The layout keeps the same three initializers and order. The block still takes both moved arguments and the same pixel span. |
| r1-8 | kept | The alias names the same list of shared queue blocks. Staging, detaching, and queue iteration use the same node and iterator types. |
| r1-9 | kept | The iterator engages at splice under the mutex. Close and teardown reset it under that mutex. The unlinked case still skips the splice and the already closed case still returns. |
| r1-10 | kept | Starting the atomic at 1 gives the same token sequence as adding 1 after the fetch, including unsigned wrap. The unbound check still compares with 0. |
| r1-11 | kept | Only the comment changes. The increment and decrement still surround the predicate wait under the same mutex. |
| r1-12 | kept | The deleted copy and move declarations only change order. The constructor, destructor, and design-named functions keep their types and qualifiers. |
| r1-13 | kept | The comment describes the overwrites. Sequence assignment still happens for every message. Epoch and bit depth are still written only on admission. |
| r1-14 | kept | Occupied holders form a prefix and never clear during the operation. The loop finds the same duplicate or first free holder. Empty input still returns. A full array with no match still resets the input under the lock. |
| r1-15 | kept | The six attributes and the constexpr stamp helper keep the same runtime expressions. Every caller uses the returned value. All affected functions are internal. |
| r1-16 | kept | The pop removes the same oldest reference and advances the same head and count. It now advances before transferring the reference under the same mutex. Empty, duplicate, retained, and fallback paths keep their release location relative to unlock. |
| r1-17 | kept | An empty queue adds zero. Each removed frame adds one to the same counter before the same unlock. All three callers keep the same mutex and final counter value. |
| r1-18 | kept | Close still returns immediately if already closed. Iterator handling, the closed flag, clear, and wake all happen under the same mutex. Detached nodes and holders still die after unlock. |
| r1-19 | kept | The concrete subscription changes the order of four deleted declarations. It forbids the same copy and move operations. Its virtual overrides keep their order. |
| r1-20 | kept | Zero and negative timeouts call `try_take`, which still calls `pull(std::nullopt)`. Positive timeouts still compute a deadline and pass it to `pull`. |
| r1-21 | kept | The order stays closed, wrong thread, bind, optional wait, closed again, then empty or pop. The wait predicate and counter brackets stay under the same mutex. Both failures map to the same error text after unlock. Success still moves out the same frame. |
| r1-22 | kept | Subscription stats still read the delivered, evicted, and cleared counts under the same mutex. The initializer changes only its layout. |
| r1-23 | kept | The returned local moves into the same expected success result. Invalid capacity still returns the same error before allocation. The node links under the lock before success returns. |
| r1-24 | kept | Receipt still assigns sequence, reads steady time, reads realtime, and stages in that order. Layout, stamp basis, and admission count the first failure only. Success writes the same metadata, queues, and counters. The lock releases before the local frame references and the final time sample. |
| r1-25 | kept | Both forms convert to nanoseconds before clamping. A positive count survives and a negative or zero count gives zero. The total increment and maximum loop keep the same sample. |
| r1-26 | kept | An empty optional and a default thread ID both miss every running thread. Arming with a real ID and clearing the hold still select the same next call under the same mutex. |
| r1-27 | kept | Each call still logs its sample before testing the armed thread. Other threads return the same sample. The armed call clears the hold, notifies, waits for release, and records expiration through the same predicate and deadline. |
| r1-28 | kept | The same three domain and eleven code assertions compare the same numbers. Both string comparisons and the case name stay the same. |
| r1-29 | kept | The implicit const span uses the same vector data and size as the removed helper. The invalid, overflow, and exact layouts still use the same bytes. The owner count, pointer, encoding, lifetime, and byte checks keep their operands. |
| r1-30 | kept | The initializer sets the same capacity field. The helper and test submit the same capacities. The case still checks the rejection, code, and capacity text for 0 and 5. It still expects success for 1 through 4. |
| r1-31 | kept | The optional helper still requires an engaged optional and an acquisition error with the expected code. The two later pulls in SourceGone had engaged wrappers. The direct overload checks the same errors in the same order. |
| r1-32 | kept | All ten replacements still open admission with 8 bits at the same point and discard the epoch result. The four calls that read the epoch remain direct. Their assertions stay intact. |
| r1-33 | kept | Both wake tests still truncate elapsed time to milliseconds before comparing its count with 50. Both comparisons remain strict and keep the same failure operands. |

## Observations for Logan

1. `ImageFrame` moves leave the old instance with a null block. Calling an accessor on that instance dereferences the null block. The current call sites use frames before moving them or use the destination. Q5 freezes the move rules.

2. `FrameFanout::stats` can pair a `frames_admitted` count from before a push with a `last_admitted` time from after the push. Section 7 allows separate atomic reads. A caller that needs a single snapshot would need a different contract.

3. `TestClock::arm_hold` keeps a prior `hold_expired_` value. After one expired hold, `hold_expired()` stays true even when a later hold ends through `release_hold()`. The current hold test arms only once.

4. `Fanout.DropOldest` closes the subscription after its polling deadline and then joins the producer. A faulty producer that waits for space while holding the fan-out mutex would also block that close. The polling deadline alone cannot bound failure in that case.

5. `Fanout.CallbackDuration` requires a positive maximum and total across ten real steady-clock intervals. A clock with coarse ticks can report zero for all ten intervals. A change to this assertion would alter the test contract.

6. `frame_fanout.cpp` uses `std::format` through the GCC 13 header chain. A different standard library can require a direct include. The round 1 include audit reported zero findings.
