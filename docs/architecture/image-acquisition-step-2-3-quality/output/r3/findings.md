# Round 3 audit findings

Paths are relative to the worktree. Line numbers are the lines at the checkpoint `9989f11d260b`. The ids in this file are the ids in `findings.json`.

The audit read the eight reference files in full, `output/scope.md`, design sections 7, 9, 11, 12, and 13, the round 1 and round 2 records, and the two code commits `0b03e7d` and `7e6117a`. Rounds 1 and 2 have no `static-fixes.md` and no `repairs/` folder, because both static stages were skipped. Then the audit read each file in scope from the top to the bottom.

## Patterns taken from the reference code

1. A local that holds the result of a check is named after the check: `thread_check` and `service_check` in `VimbaXCameraGateway::call`.
2. A local that holds a thread value says which thread: `bound` and `current` in `VimbaXCameraGateway::check_callable_from_this_thread`.
3. A wrapped `std::format` call puts each argument on its own line (`VimbaXCameraGateway::create`). This also follows `BinPackArguments: false` in `.clang-format`.
4. A long type that repeats gets an alias with a short name: `gateway_support::Clock` and `gateway_support::Deadline` in `vimbax_service_calls.hpp`.
5. A comment states one lifetime rule, thread rule, or meaning of an unusual value, and names the handle or field that it is about (`VimbaXCameraGateway::create`, `VimbaXCameraGateway::camera_status`).
6. A designated initializer puts one field on each line with a trailing comma (`to_camera_status`).

## `src/venimapping_camera/include/venimapping_camera/types/error.hpp`

Only the open lines are in scope. At the checkpoint they are line 20 and lines 37 to 42. Round 1 added line 38.

| Member | Findings |
|---|---|
| `ErrorDomain::kAcquisition` (line 20) | no finding |
| `Error::from_acquisition` (lines 37 to 42) | no finding |

## `src/venimapping_camera/include/venimapping_camera/types/acquisition_error.hpp`

| Function or member | Findings |
|---|---|
| comment on the code numbers (lines 15 and 16) | no finding |
| `enum class AcquisitionCode` and its `NOLINT` reason (line 17) | no finding |
| `kFeedClosed`, `kDeadlinePassed`, `kStreamWedged`, `kFormatNotStreamable`, `kProfileMismatch`, `kSubscriptionNotMatched` | no finding |
| `kWrongThread`, `kTriggerNoFrame` and its comment, `kRequestBusy`, `kInvalidArgument`, `kSourceCreateFailed` | no finding |
| `acquisition_error` | no finding. See "Conflicts" items 1 and 2. |
| `is_acquisition` and its comment | no finding |
| `to_string` and the comment on the `"unknown"` path | no finding |

## `src/venimapping_camera/include/venimapping_camera/image_frame.hpp`

| Function or member | Findings |
|---|---|
| forward declaration `frame_support::FrameFanout` | no finding |
| `struct ImageFrameFields` and its 10 fields | no finding |
| class comment of `ImageFrame` | no finding |
| `ImageFrame::create` and its comment | r3-1 |
| `width`, `height`, `step` | no finding |
| comment on the string accessors, `encoding`, `is_bigendian`, `tf_frame` | no finding |
| `significant_bits`, `host_stamp_ns`, `receive_seq`, `stream_epoch`, `pixels` | no finding |
| friend `frame_support::FrameFanout` and its comment | no finding |
| `struct Block` and its fields `fields`, `owner`, `pixels` | no finding |
| `ImageFrame::stage` and its comment | no finding |
| private constructor `ImageFrame(std::shared_ptr<const Block>)` | no finding |
| field `block_` | no finding |

## `src/venimapping_camera/include/venimapping_camera/frame_source.hpp`

| Function or member | Findings |
|---|---|
| `SubscribeOptions::capacity` and its comment | r3-2 |
| `FrameSubscriptionStats`: `frames_delivered`, `queue_evictions`, `frames_cleared` | no finding |
| `EpochStart`: `epoch`, `boundary_ns` | no finding |
| `FrameSourceStats`: `frames_received`, `frames_admitted`, `discarded_layout`, `discarded_stamp_basis`, `discarded_admission`, `callback_ns_max`, `callback_ns_total` | no finding |
| `FrameSourceStats::transport_lost` | r3-3 |
| `FrameSourceStats`: `last_admitted`, `current_epoch`, `admission_open` | no finding |
| class comment of `FrameSubscription` | no finding |
| `FrameSubscription`: deleted copy and move, destructor | no finding |
| `FrameSubscription::take`, `try_take`, `close`, `stats` | no finding |
| `FrameSubscription` protected constructor | no finding |
| class comment of `FrameSource` | no finding |
| `FrameSource`: deleted copy and move, destructor | no finding |
| `FrameSource::subscribe`, `matched_publishers`, `open_admission`, `close_admission`, `stats` | no finding |
| `FrameSource` protected constructor | no finding |

## `src/venimapping_camera/src/image_frame.cpp`

| Function | Findings |
|---|---|
| `check_layout` (anonymous namespace) | r3-4 |
| `ImageFrame::create` | no finding |
| `ImageFrame::stage` | r3-5 |

## `src/venimapping_camera/src/frame_support/frame_fanout.hpp`

| Function or member | Findings |
|---|---|
| `kMinQueueCapacity` | no finding |
| `kMaxQueueCapacity` and its comment | r3-6 |
| `FrameFanoutClock`: comment, deleted copy and move, destructor, `realtime_ns`, `steady_now`, protected constructor (frozen) | no finding |
| forward declaration `QueueBlock`, alias `QueueList` | no finding |
| `kUnboundConsumer` | no finding |
| `QueueBlock` constructor | no finding |
| `QueueBlock::capacity`, `ring`, `head`, `pending_frames`, `pull_cv`, `closed` | no finding |
| `QueueBlock::open_queue_position`, `consumer` | no finding |
| `QueueBlock::waiting_pulls` | r3-7 |
| `QueueBlock::frames_delivered`, `queue_evictions`, `frames_cleared` | no finding |
| `SharedState::mutex`, `queues` | no finding |
| class comment of `FrameFanout` | no finding |
| `FrameFanout` constructor, destructor and its comment | no finding |
| `FrameFanout` deleted copy and move | no finding |
| `subscribe`, `open_admission`, `close_admission`, `stats` | no finding |
| `set_transport_lost` and its comment | no finding |
| `waiting_pulls` and its comment | no finding |
| `on_message` and its comment | no finding |
| `record_callback_duration` | r3-8 |
| `try_admit` and its comment | r3-8 |
| fields `clock_`, `state_` | no finding |
| guarded fields `admission_open_`, `current_epoch_`, `boundary_ns_`, `significant_bits_`, `last_admitted_`, `transport_lost_` | no finding |
| atomic fields `frames_received_`, `frames_admitted_`, `discarded_layout_`, `discarded_stamp_basis_`, `discarded_admission_`, `callback_ns_max_`, `callback_ns_total_` | no finding |

## `src/venimapping_camera/src/frame_support/frame_fanout.cpp`

| Function or member | Findings |
|---|---|
| `kStampBasisLimitNs` and its comment | no finding |
| alias `FrameResult` | no finding |
| class comment of `FrameHolders` | no finding |
| `FrameHolders::take` | r3-9 |
| `FrameHolders::holders_` | no finding |
| `ring_slot` | no finding |
| `ring_at` | no finding. See "Observations for Logan" item 7. |
| `pop_oldest` | no finding |
| `drop_oldest` | no finding |
| `push_frame` | no finding |
| `clear_queue` | no finding |
| `close_queue` | no finding |
| `stamp_distance` | no finding |
| `deadline_after` | no finding |
| `consumer_token` | no finding |
| `enum class PullFailure` | no finding |
| alias `LockedPull` | r3-18 adds `PullDeadline` after it |
| `to_pull_error` | no finding. See "Conflicts" item 3. |
| class comment of `FanoutSubscription` | no finding |
| `FanoutSubscription` constructor, destructor, deleted copy and move | no finding |
| `FanoutSubscription::take` | no finding |
| `FanoutSubscription::try_take` | no finding |
| `FanoutSubscription::close` | no finding |
| `FanoutSubscription::stats` | no finding |
| `FanoutSubscription::pull` | r3-18 |
| `FanoutSubscription::pull_under_lock` | r3-10, r3-18 |
| `FanoutSubscription::state_`, `queue_` | no finding |
| `FrameFanout::FrameFanout` | no finding |
| `FrameFanout::~FrameFanout` | no finding |
| `FrameFanout::subscribe` | r3-11, r3-12 |
| `FrameFanout::open_admission` | no finding |
| `FrameFanout::close_admission` | no finding |
| `FrameFanout::stats` | no finding. See "Conflicts" item 4. |
| `FrameFanout::set_transport_lost` | no finding |
| `FrameFanout::waiting_pulls` | no finding |
| `FrameFanout::on_message` | no finding |
| `FrameFanout::try_admit` | no finding |
| `FrameFanout::record_callback_duration` | no finding |

## `src/venimapping_camera/test/fakes/test_clock.hpp`

| Function or member | Findings |
|---|---|
| `class TestClock final : public frame_support::FrameFanoutClock` (frozen) | no finding |
| `kWaitLimit` and its comment | no finding |
| `TestClock()` | no finding |
| `realtime_ns`, `steady_now`, `advance`, `arm_hold`, `wait_until_held`, `release_hold` (frozen) | no finding |
| `hold_expired` and its comment | no finding |
| `steady_reads` and its comment | r3-13 |
| comment on the `mutable` fields | no finding |
| fields `mutex_`, `changed_`, `realtime_ns_`, `hold_thread_`, `held_`, `released_`, `hold_expired_`, `steady_reads_` | no finding |

## `src/venimapping_camera/test/fakes/test_clock.cpp`

| Function | Findings |
|---|---|
| `TestClock::TestClock` | no finding |
| `TestClock::realtime_ns` | no finding |
| `TestClock::steady_now` | no finding |
| `TestClock::advance` | no finding |
| `TestClock::arm_hold` | no finding. See "Observations for Logan" item 3. |
| `TestClock::wait_until_held` | no finding |
| `TestClock::release_hold` | no finding |
| `TestClock::hold_expired` | no finding |
| `TestClock::steady_reads` | no finding |

## `src/venimapping_camera/test/acquisition_error_test.cpp`

| Function or test case | Findings |
|---|---|
| `number` | no finding |
| `AcquisitionError.FixedNumbers` | no finding |
| `AcquisitionError.Factory` | r3-14 |

## `src/venimapping_camera/test/image_frame_test.cpp`

| Function or test case | Findings |
|---|---|
| `make_fields` | no finding |
| `make_payload` | no finding |
| `ImageFrame.RejectsBadLayout` and its local `Case` | r3-15 |
| `ImageFrame.CopySharesOwner` and its `NOLINTNEXTLINE` reason | no finding |
| `ImageFrame.OutlivesOwnerHandle` | no finding |

## `src/venimapping_camera/test/frame_fanout_test.cpp`

| Function or test case | Findings |
|---|---|
| using declarations, alias `FrameResult` | no finding |
| constants `kWidth`, `kHeight`, `kStep`, `kCameraClockStampNs`, `kStampBasisLimitNs`, `kSignificantBits`, `kWakeLimit` | no finding |
| `make_fields` | no finding |
| `inject_at` | r3-16 |
| `inject` | no finding |
| `open_admission` | no finding |
| `try_subscribe` | no finding |
| `subscribe` | no finding |
| `try_take_frame` | no finding |
| `is_error(const FrameResult&, AcquisitionCode)` | no finding |
| `is_error(const std::optional<FrameResult>&, AcquisitionCode)` | no finding |
| `wait_for` | no finding |
| `TimedPull` and `TimedPull::run` | no finding |
| `Fanout.SequenceFromOne` | no finding |
| `Fanout.ClosedAdmissionDiscards` | no finding |
| `Fanout.BoundaryDiscards` | r3-17 |
| `Fanout.StampBasisDiscards` | r3-17 |
| `Fanout.EpochAndBits` | no finding |
| `Fanout.DropOldest` | no finding |
| `Fanout.CapacityRange` | no finding |
| `Fanout.CloseWakesTake` | no finding |
| `Fanout.CloseAdmissionClears` | no finding |
| `Fanout.WrongThread` | no finding |
| `Fanout.SubscribeAfterPush` | no finding |
| `Fanout.InFlightPushAfterLink` | no finding |
| `Fanout.CallbackDuration` | no finding |
| `Fanout.SourceGone` | no finding |

## `src/venimapping_camera/CMakeLists.txt`

Only the open lines are in scope. At the checkpoint they are lines 58 to 100. Round 2 removed one line from the `test_frame_fanout` block.

| Block | Findings |
|---|---|
| `test_acquisition_error` block and its comment, lines 58 to 68 | no finding |
| `venimapping_camera_frame_api` library and its comment, lines 70 to 81 | no finding |
| `install(TARGETS venimapping_camera_frame_api ...)`, lines 83 to 87 | no finding |
| `test_image_frame` and `test_frame_fanout`, lines 89 to 99 | no finding |

## Findings

### `src/venimapping_camera/include/venimapping_camera/image_frame.hpp`

#### r3-1, `ImageFrame::create`, line 39, comments

1. Problem: lines 39 and 40 say that the frame retains `owner`, then ask the caller to keep the span valid "while a frame copy holds it". The real rule is that `owner` must keep the bytes of `pixels` alive, because a frame copy keeps only `owner`. The current text puts the rule on the span and does not say which handle keeps the bytes.
2. Change: replace lines 39 and 40 with:

   ```cpp
     // owner must keep the bytes of pixels alive. Each frame copy keeps owner and does not
     // copy the bytes.
   ```

3. Why it is safe: only a comment changes. Q5 ignores comments. The declaration of `create` stays the same. The text names neither `rclcpp` nor `sensor_msgs`.
4. Reference: `vimbax_camera_gateway.hpp`, `VimbaXCameraGateway::create`, whose comment states one lifetime rule: "node must outlive the gateway".

### `src/venimapping_camera/include/venimapping_camera/frame_source.hpp`

#### r3-2, `SubscribeOptions::capacity`, line 18, comments

1. Problem: round 2 replaced the reason for the default of 1 with the valid range. The default is a design decision. Section 7 gives its reason: newer frames have priority. The r2 fix record lists this loss as a note for this audit.
2. Change: replace line 18 with:

   ```cpp
     // Valid values are 1 to 4. A full queue evicts its oldest frame. The default of 1
     // keeps only the newest pending frame, because newer frames have priority.
   ```

3. Why it is safe: only a comment changes. The field, its type, its place, and its default 1 stay the same.

#### r3-3, `FrameSourceStats::transport_lost`, line 41, comments

1. Problem: an empty `transport_lost` means that the RMW has no `message_lost` event support. A caller of `FrameSource::stats()` cannot see this from the type. Only the private comment on `FrameFanout::set_transport_lost` states it.
2. Change: add this line directly above line 41:

   ```cpp
     // Empty when the RMW has no message_lost event support. Otherwise it starts at zero.
   ```

3. Why it is safe: only a comment is added. The field type, its place, and its default stay the same. The text repeats design section 7 and names neither `rclcpp` nor `sensor_msgs`.
4. Reference: `vimbax_camera_gateway.hpp`, `VimbaXCameraGateway::camera_status`, whose comment states what a placeholder field value means.

### `src/venimapping_camera/src/image_frame.cpp`

#### r3-4, `check_layout`, line 33, readability

1. Problem: the `std::format` call on lines 33 and 34 packs four arguments onto one line after the format string. `.clang-format` sets `BinPackArguments: false`, and the reference puts each argument of a wrapped `std::format` call on its own line. The round 2 fix used the same rule for `ImageFrame::create` in `image_frame_test.cpp`.
2. Change: replace lines 33 and 34 with:

   ```cpp
           std::format("frame layout step {} x height {} needs {} bytes, the payload has {}",
                       fields.step,
                       fields.height,
                       required_bytes,
                       payload_size)));
   ```

3. Why it is safe: only the layout changes. The format string and the four arguments keep their order, so the error text is the same. `check_layout` is in an anonymous namespace.
4. Reference: `vimbax_camera_gateway.cpp`, `VimbaXCameraGateway::create`, the `std::format` call for the timeout error.

#### r3-5, `ImageFrame::stage`, line 54, naming

1. Problem: the local `layout` holds the `Expected<void>` result of `check_layout`, not a layout.
2. Change: rename `layout` to `layout_check` on line 54 (both places) and on line 55:

   ```cpp
     if (auto layout_check = check_layout(fields, pixels.size()); !layout_check) {
       return std::unexpected(std::move(layout_check).error());
     }
   ```

3. Why it is safe: only a local name changes. The check, the forwarded error, and the allocation on success stay the same. The private declaration of `stage` does not change.
4. Reference: `vimbax_camera_gateway.cpp`, `VimbaXCameraGateway::call`, the locals `thread_check` and `service_check`.

### `src/venimapping_camera/src/frame_support/frame_fanout.hpp`

#### r3-6, `kMaxQueueCapacity`, line 19, comments

1. Problem: the comment says that four is the bound of the four frame holders. `FrameHolders` takes its size from `kMaxQueueCapacity`, so the reason is circular. The r2 fix record lists this as a note. The comment does not say what the constant controls in the code: the slot count of each ring and of `FrameHolders`.
2. Change: replace line 19 with:

   ```cpp
   // Each ring and FrameHolders have this many slots, so a push or a clear under the lock
   // never allocates and can keep each distinct frame until the unlock.
   ```

3. Why it is safe: only a comment changes. The value stays 4, so the accepted capacity range stays 1 to 4.

#### r3-7, `QueueBlock::waiting_pulls`, line 61, comments

1. Problem: the comment says when another thread sees a nonzero count, but not what the field counts. It also says "after a timed pull releases the mutex". The pull takes the count back before it releases the mutex again, so the exact rule is "while a pull waits".
2. Change: replace line 61 with:

   ```cpp
     // Timed pulls inside pull_cv.wait_until. A reader under the mutex sees a nonzero count
     // only while a pull waits, because a pull with a ready frame never unlocks.
   ```

3. Why it is safe: only a comment changes. The increment and the decrement stay under the same lock, so the deterministic waiting check of `Fanout.CloseWakesTake` and `Fanout.SourceGone` stays the same.

#### r3-8, `FrameFanout::record_callback_duration` and `FrameFanout::try_admit`, line 106, readability

1. Problem: the private section declares `record_callback_duration` before `try_admit`. `on_message` calls `try_admit` first, and `frame_fanout.cpp` defines `on_message`, `try_admit`, and `record_callback_duration` in that order.
2. Change: move lines 108 to 112 (the `try_admit` comment and declaration) to directly after ` private:` on line 105. Put one blank line after them, then line 106. The new private functions read:

   ```cpp
    private:
     // Releases local frame references outside the lock, before on_message reads the end time.
     void try_admit(std::shared_ptr<const void> owner,
                    ImageFrameFields fields,
                    std::span<const std::byte> pixels,
                    std::chrono::steady_clock::time_point received_at);

     void record_callback_duration(std::chrono::steady_clock::time_point started);
   ```

3. Why it is safe: only the order of two private functions that are not virtual changes. Their signatures stay the same. `frame_fanout.hpp` is not a Q5 header, and these two functions are not frozen members. The fields keep their order.

### `src/venimapping_camera/src/frame_support/frame_fanout.cpp`

#### r3-9, `FrameHolders::take`, line 46, comments

1. Problem: the last comment says when a full array without a match occurs. It no longer says that `frame` then releases under the fan-out lock when the parameter dies. That release breaks the rule of the class comment, and the round 1 text said that this is still correct. The r2 fix record lists this loss as a note.
2. Change: replace line 46 with:

   ```cpp
       // Only a broken suffix rule gets here. frame then releases under the lock, which is
       // slow but correct.
   ```

3. Why it is safe: only a comment changes. The loop, its two returns, and the parameter lifetime stay the same.

#### r3-10, `FanoutSubscription::pull_under_lock`, line 218, naming

1. Problem: the local `self` holds the consumer token of the calling thread. The name suggests the object and does not say that the value is a token.
2. Change: rename `self` to `caller_token` on line 218 (`const std::uint64_t caller_token = consumer_token();`), line 224 (`queue.consumer != caller_token`), and line 228 (`queue.consumer = caller_token;`).
3. Why it is safe: only a local name changes. The token is still read before the lock, the check compares the same values, and the bind stores the same token.
4. Reference: `vimbax_camera_gateway.cpp`, `VimbaXCameraGateway::check_callable_from_this_thread`, the locals `bound` and `current`.

#### r3-11, `FrameFanout::subscribe`, line 275, readability

1. Problem: the `std::format` call on lines 275 and 276 packs `options.capacity` on the line of the format string and the two limits on the next line. This breaks `BinPackArguments: false` and the reference layout.
2. Change: replace lines 275 and 276 with:

   ```cpp
           std::format("subscription capacity {} is outside the range {} to {}",
                       options.capacity,
                       kMinQueueCapacity,
                       kMaxQueueCapacity)));
   ```

3. Why it is safe: only the layout changes. The text is the same, so `Fanout.CapacityRange` still finds "capacity 0" and "capacity 5" in it.
4. Reference: `vimbax_camera_gateway.cpp`, `VimbaXCameraGateway::create`.

#### r3-12, `FrameFanout::subscribe`, line 281, readability

1. Problem: lines 281 and 282 make an empty `staging` list and then `push_back` the one queue.
2. Change: replace lines 281 and 282 with `QueueList staging{queue};`. Keep line 283 as it is.
3. Why it is safe: the initializer-list constructor of `std::list` copies `queue` into one new node, as `push_back(queue)` did. The allocation and the `shared_ptr` copy still happen before the lock. `node` still points to that node, and the splice under the lock takes the same node.

#### r3-18, `FanoutSubscription::pull` and `FanoutSubscription::pull_under_lock`, line 209, types

1. Problem: `std::optional<std::chrono::steady_clock::time_point>` is written in full on line 209 and line 216. It forces `pull_under_lock` onto two lines. The meaning of an empty value, a pull that does not wait, shows only at the `try_take` call site.
2. Change:
   1. After line 139 (`using LockedPull = ...;`), add one blank line and:

      ```cpp
      // Empty for a pull that does not wait.
      using PullDeadline = std::optional<std::chrono::steady_clock::time_point>;
      ```

   2. Line 209: `[[nodiscard]] FrameResult pull(PullDeadline deadline)`.
   3. Lines 215 and 216: `[[nodiscard]] LockedPull pull_under_lock(PullDeadline deadline)`.
3. Why it is safe: the alias names the same type. `try_take` still passes `std::nullopt`, and `take` still passes the time point from `deadline_after`, which converts to the optional as before. The alias is in the anonymous namespace of a `.cpp` file, which the alias rule allows.
4. Reference: `vimbax_service_calls.hpp`, the alias `gateway_support::Deadline`.
5. Dependency: r3-10 changes other lines of `pull_under_lock`. The two findings do not overlap.

### `src/venimapping_camera/test/fakes/test_clock.hpp`

#### r3-13, `TestClock::steady_reads`, line 35, comments

1. Problem: the comment "Samples in the order they were appended under the mutex. Serial calls preserve sample order for duration checks." does not say which samples. "Serial" does not say that the calls come from one thread.
2. Change: replace lines 35 and 36 with:

   ```cpp
     // Each steady_now() result, in the order that the calls took the mutex. Calls from one
     // thread keep their call order.
   ```

3. Why it is safe: only a comment changes. `steady_reads` is not a member that design section 11 names. `Fanout.CallbackDuration` injects on one thread, so it pairs the same reads.

### `src/venimapping_camera/test/acquisition_error_test.cpp`

#### r3-14, `AcquisitionError.Factory`, line 46, tests

1. Problem: `kSharedCode` is the literal 5. Line 52 expects `is_acquisition(error, AcquisitionCode::kProfileMismatch)` to be true. This works only because 5 is the number of `kProfileMismatch`, and the code does not show the link.
2. Change: replace line 46 with `constexpr std::int32_t kSharedCode = number(AcquisitionCode::kProfileMismatch);`.
3. Why it is safe: `number` is `constexpr`, and the `static_assert` on line 31 fixes its value for `kProfileMismatch` at 5. So `kSharedCode` is still 5. The three factory calls get 5, `EXPECT_EQ(error.code(), kSharedCode)` still expects 5, and each `is_acquisition` assertion reads the same errors. The case and its assertion count stay the same.

### `src/venimapping_camera/test/image_frame_test.cpp`

#### r3-15, `ImageFrame.RejectsBadLayout`, line 48, tests

1. Problem: `const std::array<Case, 3> cases` states the element count by hand. A new case needs two edits.
2. Change: replace line 48 with `const std::array cases{`. Keep lines 49 to 52.
3. Why it is safe: the `std::array` deduction guide gives `std::array<Case, 3>` from three `Case` values. The loop reads the same three cases in the same order. Each `ASSERT_FALSE` and `EXPECT_TRUE` checks the same result with the same case name.

### `src/venimapping_camera/test/frame_fanout_test.cpp`

#### r3-16, `inject_at`, line 50, tests

1. Problem: line 50 builds the span from `payload->data()` and `payload->size()`. A `std::vector<std::byte>` converts to `std::span<const std::byte>` directly. Round 1 removed the same pattern from `image_frame_test.cpp` (r1-29).
2. Change: replace line 50 with `const std::span<const std::byte> pixels{*payload};`.
3. Why it is safe: the range constructor gives the same `data()` and `size()`. The span is still made before `payload` moves into `on_message`, so it points to the same bytes. Each `Fanout` case gets the same frames.

#### r3-17, `Fanout.BoundaryDiscards` and `Fanout.StampBasisDiscards`, line 210, tests

1. Problem: line 210 and line 236 call `fanout.open_admission(8)` with the magic bit depth 8. Neither case checks the bit depth. `kSignificantBits` on line 32 already names this value.
2. Change: on lines 210 and 236, write `const EpochStart epoch = fanout.open_admission(kSignificantBits);`. Keep the literals 8 and 12 in `Fanout.EpochAndBits`, because that case asserts them.
3. Why it is safe: `kSignificantBits` is 8, so `open_admission` gets the same value at the same point. Both cases still read the `EpochStart`, and each assertion reads the same boundary and counters.

## Conflicts between the checklist and the reference code

1. C++23 idiom and `std::to_underlying`. `acquisition_error`, `is_acquisition`, and the test helper `number` use `static_cast<std::int32_t>(code)`. The reference `gateway_errors.cpp`, `gateway_error`, uses the same cast, and design section 9 shows it. The audit follows the reference and gives no finding.
2. `NOLINT` reasons. Checklist item 4.3 says to keep every `NOLINT` reason. r2-1 shortened the reason on line 17 of `acquisition_error.hpp` to "matches Error::code()" to fit 100 columns. The reference `gateway_errors.hpp` line 16 keeps the long reason at 128 columns. The short reason keeps the same fact, so the audit gives the verdict `kept` and no finding.
3. `[[nodiscard]]` on a function that returns `Error`. The reference `gateway_error` has no `[[nodiscard]]`, because `Error` is a `[[nodiscard]]` class. `to_pull_error` in `frame_fanout.cpp` has one. The attribute has no effect, and each other anonymous-namespace helper in the file has it. The audit gives no finding, so that the helpers stay uniform.
4. Designated initializers. The reference `to_camera_status` builds its result with one designated initializer. `FrameFanout::stats` assigns fields one by one. A designated initializer there would omit `transport_lost` and `last_admitted`, which must be read under the lock. These two `std::optional` fields have no default member initializer, so GCC can warn under `-Wmissing-field-initializers`, which `-Wextra` turns on. A new warning fails S2.1w. The audit gives no finding.

## Verdicts on earlier fixes

Commit `0b03e7d` holds the 33 round 1 fixes. Commit `7e6117a` holds the 25 round 2 fixes. No static fix and no repair changed code in rounds 1 and 2. The audit compared the code before and after each change and followed each branch, early return, loop exit, error result, lock, and counter. All 58 fixes kept the behavior and the endpoints. `findings.json` gives the evidence for each id. These notes cover the fixes with the most paths.

| Finding | Verdict | Evidence |
|---|---|---|
| r1-1 to r1-3 | kept | Layout and comments only. The declaration and expression tokens are the same. |
| r1-4 | kept | `transform` on the rvalue forwards the same `Error`. On success the lambda moves the `shared_ptr<Block>` into the private constructor, which converts it to `shared_ptr<const Block>`. |
| r1-5, r1-6, r1-7 | kept | `check_layout` runs the same two checks in the same order with the same texts. `stage` allocates only after a pass. |
| r1-8, r1-9 | kept | `QueueList` names the same list type. The optional iterator is engaged and reset at the same points under the lock where `linked` changed. |
| r1-10 | kept | A start of 1 with `fetch_add(1)` gives 1, 2, and so on, the same as a start of 0 with `+ 1`. |
| r1-11 to r1-13 | kept | Comments and the order of deleted members only. |
| r1-14 | kept | Only `take` writes `holders_`, and no holder empties early, so the occupied holders are a prefix. One pass finds a duplicate or the first free holder as two passes did. |
| r1-15 | kept | Attributes and `constexpr` only. Each caller uses the result. |
| r1-16, r1-17, r1-18 | kept | All steps run under the same lock. The ring slot ends empty, the holder gets the same frame, and `frames_cleared` grows by one per removed frame. `close` still returns early on `closed`. |
| r1-19, r1-20 | kept | Member order only. `try_take` calls `pull(std::nullopt)`, the call that the old `take` branch made. |
| r1-21 | kept | `pull_under_lock` keeps the order closed, wrong thread, bind, wait, closed, empty, pop. The `unique_lock` dies before `transform_error` builds the error text. |
| r1-22, r1-23 | kept | Layout only, and an implicit move into the same `Expected`. |
| r1-24 | kept | Clock reads keep their order. Each discard returns after its own counter. `staged`, `incoming`, and `holders` die after the unlock and before the second `steady_now` read. |
| r1-25 | kept | `std::max` after the cast gives the same result as the ternary. |
| r1-26, r1-27 | kept | `std::thread::id{}` never matches a running thread. The early return negates the old condition, and the sample is still recorded first. |
| r1-28 to r1-33 | kept | Each test assertion reads the same value with the same expected result. |
| r2-1 to r2-4 | kept | Comments only. See "Conflicts" item 2 about r2-1. |
| r2-5, r2-6 | kept | Field renames. Each use changed and stays under the same lock. |
| r2-7 | kept | Comment only. r3-7 sharpens it. |
| r2-8 | kept | The by-value parameter dies at the end of the call inside `drop_oldest`, under the fan-out lock, as `slot.reset()` did. The loop returns at the same points. |
| r2-9 | kept | `ring.size()` equals `kMaxQueueCapacity`, so each index is the same. |
| r2-10 | kept | Comment deletion only. |
| r2-11 | kept | Without a deadline, the lock stays held from the first closed check to the pop, so `closed` cannot change. With a deadline, the check still follows the wait. |
| r2-12 to r2-16 | kept | A reference to the same staged block, a local rename, and comments only. |
| r2-17 to r2-24 | kept | Each test assertion reads the same value with the same expected result. `TimedPull::run` keeps the order take, clock read, store. |
| r2-25 | kept | Test wiring only. The quoted includes resolve beside the including file, and the library targets, installs, and exports did not change. |

## Observations for Logan

These notes are out of scope for this pass. They are not in `findings.json`.

1. `ImageFrame` has an implicit move constructor. A moved-from frame has a null `block_`, and each accessor then dereferences a null pointer. No code in steps 2 and 3 reads a moved-from frame. Q5 freezes the move rules.
2. `FrameFanout::stats` loads the atomic counters before the lock and the guarded fields under it. One call can pair `frames_admitted` from before a push with `last_admitted` from after it. Design section 7 accepts per-field atomic reads.
3. `TestClock::arm_hold` does not reset `hold_expired_`. After one expired hold, `hold_expired()` stays true for a later hold that `release_hold()` ends. Each current test arms the hold once.
4. `frame_fanout.cpp` uses `std::format` and `std::max` with no direct `<format>` or `<algorithm>`. `frame_source.hpp` uses `std::optional` with no direct `<optional>`. GCC 13 headers supply them now. The include audit only removes includes, so a move to another standard library can break the build.
5. `Fanout.CallbackDuration` expects a positive `callback_ns_total` over 10 real `steady_clock` intervals. A clock with a coarse tick can give 0 for all 10.
6. `Fanout.DropOldest` closes the subscription after its polling deadline and then joins the producer. A faulty producer that waits for space while it holds the fan-out mutex would also block that close.
7. `ring_at` calls `std::array::at` in a `noexcept` function. The modulus in `ring_slot` keeps the index in range, so `at` never throws. If it threw, the program would terminate. `operator[]` would fail the `cppcoreguidelines-pro-bounds-constant-array-index` check, so the audit gives no finding.
8. `pop_oldest` needs `pending_frames > 0`. Each caller checks this before the call, but the function has no check of its own. An `assert` would change debug behavior, so this pass cannot add it.
9. `FanoutSubscription::close` and `FrameFanout::close_admission` are `noexcept` and lock a `std::mutex`. A `std::system_error` from `lock` would terminate the program. The design requires both to be `noexcept`.
10. The design table in section 11 says that `Fanout.CapacityRange` checks capacities 1 and 4. The test checks 1, 2, 3, and 4, which is stricter than the design text.
