# Round 1 audit findings

The audit read the eight reference files in full, `output/scope.md`, design sections 7, 9, 11, 12, and 13, and each file in scope from the top to the bottom. Round 1 has no earlier fixes. Paths are relative to the worktree. Line numbers are the lines at the checkpoint `c2d1367`.

The findings are in `findings.json` with the same ids. This file gives the function lists, each finding in prose, the conflicts, and the observations.

## Patterns taken from the reference code

1. Helpers in an anonymous namespace are `[[nodiscard]]`, and `constexpr` where they can be (`vimbax_response_conversion.cpp`, `to_optional_address` and `to_feature_data_type`).
2. A function returns early on each error (`VimbaXCameraGateway::create`, `VimbaXCameraGateway::check_callable_from_this_thread`).
3. A result that maps a value uses `.transform` (`VimbaXCameraGateway::camera_status` and its siblings).
4. A check that can fail is a separate `Expected<void>` helper, and the caller forwards its error with `if (auto check = ...; !check)` (`VimbaXCameraGateway::call` with `check_callable_from_this_thread`).
5. A negative duration clamps with `std::max(..., zero())` (`gateway_support::wait_for_service`).
6. A thread that is not set is `std::thread::id{}`, not an empty optional (`VimbaXCameraGateway::bound_thread_`).
7. A designated initializer puts one field on each line, with a trailing comma and the closing `};` on its own line (`to_camera_status`, `to_feature_info_list`).
8. An interface class lists the deleted copy constructor, move constructor, copy assignment, and move assignment in that order, then the destructor (`CameraGateway`, which rule 5 names).
9. Comments state a thread rule, a lifetime rule, or a driver fact. They do not restate the code. A function with an obvious job has no comment.
10. Parameters that do not fit on one line go one per line, aligned under the first (`VimbaXCameraGateway` constructor, `gateway_support::make_client`).

## `src/venimapping_camera/include/venimapping_camera/types/error.hpp`

Only the open lines 20 and 37 to 42 are in scope.

| Member | Findings |
|---|---|
| `ErrorDomain::kAcquisition` (line 20) | no finding |
| `Error::from_acquisition` (lines 37 to 41) | r1-1 |

## `src/venimapping_camera/include/venimapping_camera/types/acquisition_error.hpp`

| Function or member | Findings |
|---|---|
| `enum class AcquisitionCode` and its 11 values | no finding. Line 17 is 125 columns. See "Conflicts". |
| `acquisition_error` | no finding. See "Conflicts" about `std::to_underlying`. |
| `is_acquisition` | r1-2 |
| `to_string` | no finding |

## `src/venimapping_camera/include/venimapping_camera/image_frame.hpp`

| Function or member | Findings |
|---|---|
| forward declaration `frame_support::FrameFanout` | no finding |
| `struct ImageFrameFields` and its 10 fields | no finding |
| class comment of `ImageFrame` | no finding |
| `ImageFrame::create` | no finding |
| `width`, `height`, `step` | no finding |
| `encoding` and its comment | r1-3 |
| `is_bigendian`, `tf_frame`, `significant_bits`, `host_stamp_ns`, `receive_seq`, `stream_epoch`, `pixels` | no finding |
| friend `frame_support::FrameFanout` and its comment | no finding |
| `struct Block` | no finding |
| `ImageFrame::stage` | no finding |
| private constructor `ImageFrame(std::shared_ptr<const Block>)` | no finding |
| field `block_` | no finding |

## `src/venimapping_camera/include/venimapping_camera/frame_source.hpp`

| Function or member | Findings |
|---|---|
| `struct SubscribeOptions` | no finding |
| `struct FrameSubscriptionStats` | no finding |
| `struct EpochStart` | no finding |
| `struct FrameSourceStats` | no finding |
| `FrameSubscription`: deleted copy and move, destructor, `take`, `try_take`, `close`, `stats`, protected constructor | no finding |
| `FrameSource`: deleted copy and move, destructor, `subscribe`, `matched_publishers`, `open_admission`, `close_admission`, `stats`, protected constructor | no finding |

## `src/venimapping_camera/src/image_frame.cpp`

| Function | Findings |
|---|---|
| `ImageFrame::create` | r1-4 |
| `ImageFrame::stage` | r1-5, r1-6, r1-7 |

## `src/venimapping_camera/src/frame_support/frame_fanout.hpp`

| Function or member | Findings |
|---|---|
| `kMinQueueCapacity`, `kMaxQueueCapacity` | no finding |
| `FrameFanoutClock` (frozen) | no finding |
| `QueueBlock` constructor | no finding |
| `QueueBlock::capacity`, `ring`, `head`, `count`, `pull_cv`, `closed` | no finding |
| `QueueBlock::linked`, `QueueBlock::node` | r1-8, r1-9 |
| `QueueBlock::consumer` | r1-10 |
| `QueueBlock::waiting_pulls` | r1-11 |
| `QueueBlock::frames_delivered`, `queue_evictions`, `frames_cleared` | no finding |
| `SharedState` | r1-8 |
| `FrameFanout` class comment | no finding |
| `FrameFanout` constructor and destructor declarations | no finding |
| `FrameFanout` deleted copy and move | r1-12 |
| `subscribe`, `open_admission`, `close_admission`, `stats`, `set_transport_lost` | no finding |
| `waiting_pulls` | no finding |
| `on_message` and its comment | r1-13, r1-24 |
| `record_callback_duration` | no finding in the header. See r1-25. |
| fields `clock_`, `state_`, the guarded fields, the atomic counters | no finding |

## `src/venimapping_camera/src/frame_support/frame_fanout.cpp`

| Function or member | Findings |
|---|---|
| `kStampBasisLimitNs` | no finding |
| alias `FrameResult` | no finding |
| `FrameHolders` class comment | no finding |
| `FrameHolders::take` | r1-14 |
| `FrameHolders::holders_` | no finding |
| `ring_slot` | r1-15 |
| `ring_at` | r1-15 |
| `drop_oldest` | r1-16 |
| `push_frame` | no finding |
| `clear_queue` | r1-15, r1-17 |
| `pop_oldest` | r1-15, r1-16 |
| `stamp_distance` | r1-15 |
| `deadline_after` | r1-15 |
| `consumer_token` | r1-10, r1-15 |
| `enum class PullFailure` | r1-21 |
| `FanoutSubscription` constructor | no finding |
| `FanoutSubscription` destructor | no finding |
| `FanoutSubscription` deleted copy and move | r1-19 |
| `FanoutSubscription::take` | r1-20 |
| `FanoutSubscription::try_take` | no finding |
| `FanoutSubscription::close` | r1-9, r1-17, r1-18 |
| `FanoutSubscription::stats` | r1-22 |
| `FanoutSubscription::pull` | r1-10, r1-21 |
| `FanoutSubscription::state_`, `queue_` | no finding |
| `FrameFanout::FrameFanout` | no finding |
| `FrameFanout::~FrameFanout` | r1-9, r1-17, r1-18 |
| `FrameFanout::subscribe` | r1-8, r1-9, r1-23 |
| `FrameFanout::open_admission` | no finding |
| `FrameFanout::close_admission` | r1-17 |
| `FrameFanout::stats` | no finding |
| `FrameFanout::set_transport_lost` | no finding |
| `FrameFanout::waiting_pulls` | no finding |
| `FrameFanout::on_message` | r1-24 |
| `FrameFanout::record_callback_duration` | r1-25 |

## `src/venimapping_camera/test/fakes/test_clock.hpp`

| Function or member | Findings |
|---|---|
| `class TestClock final : public frame_support::FrameFanoutClock` (frozen) | no finding |
| `kWaitLimit` | no finding |
| `TestClock()` | no finding |
| `realtime_ns`, `steady_now`, `advance`, `arm_hold`, `wait_until_held`, `release_hold` (frozen) | no finding |
| `hold_expired`, `steady_reads` | no finding |
| fields `mutex_`, `changed_`, `realtime_ns_`, `held_`, `released_`, `hold_expired_`, `steady_reads_` | no finding |
| field `hold_thread_` | r1-26 |

## `src/venimapping_camera/test/fakes/test_clock.cpp`

| Function | Findings |
|---|---|
| `TestClock::TestClock` | no finding |
| `TestClock::realtime_ns` | no finding |
| `TestClock::steady_now` | r1-27 |
| `TestClock::advance` | no finding |
| `TestClock::arm_hold` | no finding. r1-26 changes one line. |
| `TestClock::wait_until_held` | no finding |
| `TestClock::release_hold` | no finding |
| `TestClock::hold_expired` | no finding |
| `TestClock::steady_reads` | no finding |

## `src/venimapping_camera/test/acquisition_error_test.cpp`

| Function or test case | Findings |
|---|---|
| `number` | no finding |
| `AcquisitionError.FixedNumbers` | r1-28 |
| `AcquisitionError.Factory` | no finding |

## `src/venimapping_camera/test/image_frame_test.cpp`

| Function or test case | Findings |
|---|---|
| `make_fields` | no finding |
| `make_payload` | no finding |
| `view` | r1-29 |
| `ImageFrame.RejectsBadLayout` | r1-29 |
| `ImageFrame.CopySharesOwner` | r1-29 |
| `ImageFrame.OutlivesOwnerHandle` | r1-29 |

## `src/venimapping_camera/test/frame_fanout_test.cpp`

| Function or test case | Findings |
|---|---|
| constants `kWidth`, `kHeight`, `kStep`, `kCameraClockStampNs`, `kStampBasisLimitNs` | no finding |
| `make_fields` | no finding |
| `inject_at` | no finding |
| `inject` | no finding |
| `subscribe` | r1-30 |
| `try_take_frame` | no finding |
| `is_error` | r1-31 |
| `wait_for` | no finding |
| `Fanout.SequenceFromOne` | r1-32 |
| `Fanout.ClosedAdmissionDiscards` | no finding |
| `Fanout.BoundaryDiscards` | no finding |
| `Fanout.StampBasisDiscards` | no finding |
| `Fanout.EpochAndBits` | no finding |
| `Fanout.DropOldest` | r1-32 |
| `Fanout.CapacityRange` | r1-30 |
| `Fanout.CloseWakesTake` | r1-33 |
| `Fanout.CloseAdmissionClears` | r1-32 |
| `Fanout.WrongThread` | r1-32 |
| `Fanout.SubscribeAfterPush` | r1-32 |
| `Fanout.InFlightPushAfterLink` | r1-32 |
| `Fanout.CallbackDuration` | r1-32 |
| `Fanout.SourceGone` | r1-31, r1-32, r1-33 |

## `src/venimapping_camera/CMakeLists.txt`

Only the open lines 58 to 101 are in scope.

| Block | Findings |
|---|---|
| `test_acquisition_error` block, lines 58 to 68 | no finding |
| `venimapping_camera_frame_api` library, lines 70 to 81 | no finding |
| `install(TARGETS venimapping_camera_frame_api ...)`, lines 83 to 87 | no finding |
| `test_image_frame` and `test_frame_fanout`, lines 89 to 100 | no finding |

## Findings

### `types/error.hpp`

#### r1-1, `Error::from_acquisition`, line 37, readability

1. Problem: line 37 is 101 columns. The project limit is 100.
2. Change: break the parameter list after `code,` and align `std::string text` under `std::int32_t code`. The new text is:

   ```cpp
     [[nodiscard]] static constexpr Error from_acquisition(std::int32_t code,
                                                           std::string text) noexcept
   ```

3. Why it is safe: only the layout changes. The declaration, `noexcept`, and the body stay. Q1 accepts it, because line 37 is open and the new line is next to it.
4. Reference: `vimbax_camera_gateway.hpp`, `VimbaXCameraGateway::call`, which aligns a wrapped parameter under the first.

### `types/acquisition_error.hpp`

#### r1-2, `is_acquisition`, line 36, comments

1. Problem: the comment says that the domain check "comes first". The order of the two operands of `&&` has no effect on the result. The real rule is that both must match.
2. Change: replace line 36 with `// A driver or gateway code can have the same number, so the domain must match too.`
3. Why it is safe: only a comment changes.

### `image_frame.hpp`

#### r1-3, `ImageFrame::encoding`, line 46, comments

1. Problem: the comment `// A reference, because a string copy can throw in a noexcept accessor.` sits above `encoding()` only. The same reason applies to `tf_frame()` three lines below, and the comment does not say so.
2. Change: replace line 46 with these two lines:

   ```cpp
     // encoding() and tf_frame() return references, because a string copy can throw
     // in a noexcept accessor.
   ```

3. Why it is safe: only a comment changes. Q5 ignores comments.

### `src/image_frame.cpp`

#### r1-4, `ImageFrame::create`, line 21, readability

1. Problem: `create` unpacks the `Expected` by hand, forwards the error, and converts the block with an explicit `std::shared_ptr<const Block>{...}`. That is a `.transform`, which the reference uses for each mapped result.
2. Change: replace the body (lines 21 to 25) with:

   ```cpp
     return stage(std::move(fields), std::move(owner), pixels)
         .transform([](std::shared_ptr<Block> block) { return ImageFrame{std::move(block)}; });
   ```

3. Why it is safe: on an error, `transform` on an rvalue moves the error into the new `Expected<ImageFrame>`, as `std::unexpected(std::move(staged).error())` does. On success the lambda gets the moved block and the private constructor converts `std::shared_ptr<Block>` to `std::shared_ptr<const Block>`. The lambda is a local class of a member function, so it can name `Block` and call the private constructor. The signature of `create` does not change.
4. Reference: `vimbax_camera_gateway.cpp`, `VimbaXCameraGateway::camera_status`.

#### r1-5, `ImageFrame::stage`, line 32, structure

1. Problem: `stage` does two jobs: it checks the layout and it allocates the block. The design calls the check "the same validation" for both factories. A named check makes the shape "check, then allocate" visible.
2. Change:
   1. Add an anonymous namespace after `namespace venimapping::camera {` with this helper. Move lines 32 to 45 into it without a change to the conditions or the texts:

      ```cpp
      namespace {

      [[nodiscard]] Expected<void> check_layout(const ImageFrameFields& fields,
                                                std::size_t payload_size)
      {
        if (fields.width == 0 || fields.height == 0) {
          return std::unexpected(acquisition_error(
              AcquisitionCode::kInvalidArgument,
              std::format("frame layout {} x {} has a zero dimension", fields.width, fields.height)));
        }

        // A 32-bit product wraps for large layouts and would hide a short payload.
        const std::uint64_t required = static_cast<std::uint64_t>(fields.step) * fields.height;
        if (required > payload_size) {
          return std::unexpected(acquisition_error(
              AcquisitionCode::kInvalidArgument,
              std::format("frame layout step {} x height {} needs {} bytes, the payload has {}",
                          fields.step, fields.height, required, payload_size)));
        }

        return {};
      }

      }  // namespace
      ```

   2. Replace lines 32 to 45 of `stage` with:

      ```cpp
        if (auto layout = check_layout(fields, pixels.size()); !layout) {
          return std::unexpected(std::move(layout).error());
        }
      ```

3. Why it is safe: the two checks run in the same order with the same codes and the same texts. `payload_size` is `pixels.size()`, so the comparison and the formatted value stay the same. `stage` keeps its signature. `check_layout` is in an anonymous namespace, so no endpoint changes.
4. Reference: `vimbax_camera_gateway.cpp`, `VimbaXCameraGateway::call` with `check_callable_from_this_thread`.
5. Dependency: r1-6 renames `required` in whichever function holds it.

#### r1-6, `ImageFrame::stage`, line 39, naming

1. Problem: the local `required` does not say what it counts.
2. Change: rename `required` to `required_bytes` at its declaration, in the comparison, and in the `std::format` arguments. If r1-5 is applied, rename it in `check_layout`.
3. Why it is safe: a local name changes. The value and the text stay.

#### r1-7, `ImageFrame::stage`, line 47, readability

1. Problem: the `Block` initializer puts three designators on one line and closes with `});` after the last one. The reference puts one designator on each line, with a trailing comma.
2. Change: replace lines 47 and 48 with:

   ```cpp
     return std::make_shared<Block>(Block{
         .fields = std::move(fields),
         .owner = std::move(owner),
         .pixels = pixels,
     });
   ```

3. Why it is safe: only the layout changes.
4. Reference: `vimbax_response_conversion.cpp`, `to_camera_status`.

### `src/frame_support/frame_fanout.hpp`

#### r1-8, `QueueBlock` and `SharedState`, line 52, types

1. Problem: `std::list<std::shared_ptr<QueueBlock>>` is written five times: `frame_fanout.hpp` lines 52 and 66, and `frame_fanout.cpp` lines 170, 254, and 278.
2. Change:
   1. Before `struct QueueBlock` (line 39), add:

      ```cpp
      struct QueueBlock;
      using QueueList = std::list<std::shared_ptr<QueueBlock>>;
      ```

   2. Write `QueueList::iterator` on line 52, `QueueList queues;` on line 66, and `QueueList detached;` or `QueueList staging;` on `frame_fanout.cpp` lines 170, 254, and 278.
3. Why it is safe: the alias names the same type. `frame_fanout.hpp` is a private header, and the alias rule allows a new alias there. `QueueBlock` and `SharedState` may change.
4. Reference: the existing `FrameResult` alias in `frame_fanout.cpp`.
5. Dependency: r1-9 changes line 52 again.

#### r1-9, `QueueBlock::linked` and `QueueBlock::node`, line 50, types

1. Problem: `bool linked` and the iterator `node` hold one fact in two fields. The comment "Valid while linked" states an invariant that the type can hold.
2. Change:
   1. Replace lines 50 to 52 with:

      ```cpp
        // Empty while the queue is not in SharedState::queues.
        std::optional<QueueList::iterator> node;
      ```

      Without r1-8, write `std::optional<std::list<std::shared_ptr<QueueBlock>>::iterator>`.
   2. In `FanoutSubscription::close` (lines 178 to 181), write:

      ```cpp
            if (queue.node) {
              detached.splice(detached.end(), state_->queues, *queue.node);
              queue.node.reset();
            }
      ```

   3. In `FrameFanout::~FrameFanout`, replace `queue->linked = false;` (line 259) with `queue->node.reset();`.
   4. In `FrameFanout::subscribe`, keep `queue->node = node;` (line 287) and delete `queue->linked = true;` (line 288).
3. Why it is safe: `node` is engaged exactly when `linked` was true. `subscribe` sets both together, `close` clears both together, and the destructor clears both together. Each read of `linked` becomes a read of `node.has_value()`. The splice gets the same iterator. `QueueBlock` may change.

#### r1-10, `QueueBlock::consumer`, line 55, readability

1. Problem: the number 0 means "no consumer thread" in three places: the default of `QueueBlock::consumer`, the check `queue.consumer != 0` in `FanoutSubscription::pull` (line 207), and the `+ 1` in `consumer_token` (line 131) that keeps tokens above 0.
2. Change:
   1. Before `struct QueueBlock`, add:

      ```cpp
      // The consumer token of a queue that no pull has bound.
      inline constexpr std::uint64_t kUnboundConsumer = 0;
      ```

   2. Line 55: `std::uint64_t consumer = kUnboundConsumer;`. On line 54, replace "Zero until the first pull binds the consumer thread." with "kUnboundConsumer until the first pull binds the consumer thread."
   3. Line 207: `queue.consumer != kUnboundConsumer && queue.consumer != self`. If r1-21 is applied, change the same check in `pull_under_lock`.
   4. In `consumer_token`, write `static std::atomic<std::uint64_t> next_token{kUnboundConsumer + 1};` and `thread_local const std::uint64_t token = next_token.fetch_add(1);`. Replace "Zero stays free for an unbound queue." in the comment with "Tokens start above kUnboundConsumer."
3. Why it is safe: the first token is still 1 and each next token is 1 more. The check compares with the same value 0. `kUnboundConsumer` is a new name in a private header, which the rules allow.

#### r1-11, `QueueBlock::waiting_pulls`, line 56, comments

1. Problem: the comment "A test closes the queue only after a pull waits, so the wake path must run." describes a test plan, not the field. `FrameFanout::waiting_pulls()` already states the test use.
2. Change: replace line 56 with `// Pulls that wait on pull_cv now. FrameFanout::waiting_pulls() sums them.`
3. Why it is safe: only a comment changes.

#### r1-12, `FrameFanout` copy and move, line 77, readability

1. Problem: `FrameFanout` lists the deleted members as copy constructor, copy assignment, move constructor, move assignment. `FrameFanoutClock` in the same file, the two ports, and `CameraGateway` list copy constructor, move constructor, copy assignment, move assignment.
2. Change: reorder lines 77 to 80 to:

   ```cpp
     FrameFanout(const FrameFanout&) = delete;
     FrameFanout(FrameFanout&&) = delete;
     FrameFanout& operator=(const FrameFanout&) = delete;
     FrameFanout& operator=(FrameFanout&&) = delete;
   ```

3. Why it is safe: the four declarations stay the same. They are not virtual, and Q5 allows a new order for functions that are not virtual.
4. Reference: `camera_gateway.hpp`, `CameraGateway`, lines 29 to 33.

#### r1-13, `FrameFanout::on_message`, line 95, comments

1. Problem: "receive_seq, stream_epoch, and significant_bits in fields arrive as zero." reads as a precondition. The code does not need it, because `on_message` overwrites all three.
2. Change: replace line 95 with `// Overwrites receive_seq, stream_epoch, and significant_bits in fields.`
3. Why it is safe: only a comment changes.

### `src/frame_support/frame_fanout.cpp`

#### r1-14, `FrameHolders::take`, line 31, structure

1. Problem: two loops walk `holders_`. The first looks for a holder with the same `receive_seq`. The second looks for a free holder. Each path ends with `slot.reset()`. The holders fill from the front and never empty before the destructor, so the filled holders are a prefix. One pass that stops at the first free holder or at a duplicate is enough.
2. Change: replace lines 36 to 51 with:

   ```cpp
       // Holders fill from the front and stay full, so the first free holder ends the search.
       for (auto& holder : holders_) {
         if (!holder) {
           holder = std::move(slot);
           break;
         }
         if (holder->receive_seq() == slot->receive_seq()) {
           break;
         }
       }
       // Only a broken suffix rule leaves no free holder. A release under the lock is still correct.
       slot.reset();
   ```

3. Why it is safe: `take` is the only function that writes `holders_`, and it writes only the first free holder. So every filled holder comes before every free holder. A duplicate can only sit in the filled prefix, and the new loop reads the whole prefix before it reaches the first free holder. When there is a duplicate, the slot resets as before. When there is none, the first free holder gets the frame as before. When every holder is full and none matches, the slot resets under the lock as before. `slot.reset()` on a moved-from frame releases nothing. `FrameHolders` is in an anonymous namespace, so no endpoint changes.

#### r1-15, anonymous namespace helpers, line 58, best-practice

1. Problem: the helpers that return a value have no `[[nodiscard]]`. The reference marks each such helper `[[nodiscard]]`, and `constexpr` where it can be.
2. Change:
   1. Add `[[nodiscard]]` to `ring_slot` (line 58), `ring_at` (line 63), `pop_oldest` (line 98), `stamp_distance` (line 106), `deadline_after` (line 114), and `consumer_token` (line 128).
   2. Make `stamp_distance` `[[nodiscard]] constexpr std::uint64_t stamp_distance(std::int64_t stamp, std::int64_t realtime) noexcept`.
   3. If r1-17 is not applied, also add `[[nodiscard]]` to `clear_queue` (line 88).
   4. Do not make `ring_slot` `constexpr`. Its parameter `QueueBlock` holds a `std::condition_variable` and is not a literal type.
3. Why it is safe: an attribute and `constexpr` do not change what the functions do. Each call site uses the result now. The helpers are in an anonymous namespace, so no endpoint changes.
4. Reference: `vimbax_response_conversion.cpp`, `to_optional_address` and `to_feature_data_type`.

#### r1-16, `drop_oldest`, line 68, duplication

1. Problem: `drop_oldest` and `pop_oldest` both read the slot at offset 0, advance `head`, and decrement `count`.
2. Change:
   1. Move `pop_oldest` (lines 98 to 104) above `drop_oldest`.
   2. Replace the body of `drop_oldest` with:

      ```cpp
        std::optional<ImageFrame> oldest = pop_oldest(queue);
        holders.take(oldest);
      ```

3. Why it is safe: before, `holders.take` emptied the ring slot itself, then `head` and `count` moved. Now `pop_oldest` empties the ring slot with `std::exchange`, moves `head` and `count`, and `holders.take` gets the frame from the local. The ring slot ends empty in both forms, and the holder gets the same frame. On a duplicate, the local releases one reference that is not the last, because a holder keeps the same frame. Both functions stay `noexcept` and in the anonymous namespace.

#### r1-17, `clear_queue`, line 88, duplication

1. Problem: each of the three callers writes `queue.frames_cleared += clear_queue(queue, holders);` (lines 182, 260, and 310). The counter belongs to the clear.
2. Change: make `clear_queue` count the frames itself and return `void`:

   ```cpp
   void clear_queue(QueueBlock& queue, FrameHolders& holders) noexcept
   {
     while (queue.count > 0) {
       drop_oldest(queue, holders);
       ++queue.frames_cleared;
     }
   }
   ```

   Then write `clear_queue(queue, holders);` on line 182, and `clear_queue(*queue, holders);` on lines 260 and 310.
3. Why it is safe: `frames_cleared` grows by the same number of removed frames. Each caller holds the fan-out lock for the whole call, so no reader sees a value between the steps.
4. Dependency: r1-18 uses this form. r1-15 adds `[[nodiscard]]` to `clear_queue` only if this finding is not applied.

#### r1-18, `FanoutSubscription::close` and `FrameFanout::~FrameFanout`, line 177, duplication

1. Problem: `close` (lines 177 to 183) and the destructor (lines 258 to 261) both set `closed`, clear the queue, count the cleared frames, and wake every pull.
2. Change:
   1. After `clear_queue`, add:

      ```cpp
      // The caller holds the fan-out lock and unlinks the queue node itself.
      void close_queue(QueueBlock& queue, FrameHolders& holders) noexcept
      {
        queue.closed = true;
        clear_queue(queue, holders);
        queue.pull_cv.notify_all();
      }
      ```

   2. In `close`, delete `queue.closed = true;` (line 177), keep the unlink, and replace lines 182 and 183 with `close_queue(queue, holders);`.
   3. In the destructor, keep the unlink line, and replace lines 258, 260, and 261 with `close_queue(*queue, holders);`.
3. Why it is safe: each step still runs under the same lock. The order of `closed = true` and the unlink changes, but no other thread can see the queue between them. The early return on `queue.closed` in `close` still comes before any change. `close_queue` is in the anonymous namespace.
4. Dependency: this needs r1-17. Without r1-17, write `queue.frames_cleared += clear_queue(queue, holders);` in `close_queue`. With r1-9, the unlink uses `node`.

#### r1-19, `FanoutSubscription` copy and move, line 152, readability

1. Problem: the deleted members use the order copy constructor, copy assignment, move constructor, move assignment. The port `FrameSubscription` that this class implements uses copy constructor, move constructor, copy assignment, move assignment.
2. Change: reorder lines 152 to 155 to:

   ```cpp
     FanoutSubscription(const FanoutSubscription&) = delete;
     FanoutSubscription(FanoutSubscription&&) = delete;
     FanoutSubscription& operator=(const FanoutSubscription&) = delete;
     FanoutSubscription& operator=(FanoutSubscription&&) = delete;
   ```

3. Why it is safe: the declarations stay. The class is in an anonymous namespace.
4. Reference: `camera_gateway.hpp`, `CameraGateway`.

#### r1-20, `FanoutSubscription::take`, line 160, readability

1. Problem: for a timeout of zero or less, `take` calls `pull(std::nullopt)`, which repeats the body of `try_take`. The design says "A timeout of zero or less acts as `try_take`."
2. Change: replace line 160 with `return try_take();`.
3. Why it is safe: `try_take` returns `pull(std::nullopt)`, so the call does the same work. The class is `final`, so the call cannot reach another override.

#### r1-21, `FanoutSubscription::pull`, line 197, structure

1. Problem: `pull` keeps two out variables, `frame` and `failure`, through a nested `if` chain under the lock, then a `switch` with a `kNone` case that only breaks. The function is 41 lines.
2. Change:
   1. Remove `kNone` from `PullFailure`. Below the enum, add:

      ```cpp
      using LockedPull = std::expected<std::optional<ImageFrame>, PullFailure>;

      [[nodiscard]] Error to_pull_error(PullFailure failure)
      {
        switch (failure) {
          case PullFailure::kClosed:
            return acquisition_error(AcquisitionCode::kFeedClosed, "the frame subscription is closed");
          case PullFailure::kWrongThread:
            return acquisition_error(
                AcquisitionCode::kWrongThread,
                "a frame subscription pull came from a thread other than its consumer thread");
        }
        std::unreachable();
      }
      ```

   2. Replace `pull` with two private member functions:

      ```cpp
        [[nodiscard]] FrameResult pull(std::optional<std::chrono::steady_clock::time_point> deadline)
        {
          // Error results allocate their text, so they are built after the unlock.
          return pull_under_lock(deadline).transform_error(to_pull_error);
        }

        [[nodiscard]] LockedPull pull_under_lock(
            std::optional<std::chrono::steady_clock::time_point> deadline)
        {
          const std::uint64_t self = consumer_token();
          std::unique_lock lock{state_->mutex};
          QueueBlock& queue = *queue_;
          if (queue.closed) {
            return std::unexpected(PullFailure::kClosed);
          }
          if (queue.consumer != 0 && queue.consumer != self) {
            return std::unexpected(PullFailure::kWrongThread);
          }

          queue.consumer = self;
          if (deadline.has_value()) {
            ++queue.waiting_pulls;
            static_cast<void>(queue.pull_cv.wait_until(
                lock, *deadline, [&queue] { return queue.closed || queue.count > 0; }));
            --queue.waiting_pulls;
          }

          if (queue.closed) {
            return std::unexpected(PullFailure::kClosed);
          }
          if (queue.count == 0) {
            return std::optional<ImageFrame>{};
          }
          return pop_oldest(queue);
        }
      ```

3. Why it is safe:
   1. Each branch gives the same result as before: closed before the bind gives `kClosed`, a bound other thread gives `kWrongThread`, closed after the wait gives `kClosed`, an empty queue gives an empty optional, and otherwise the oldest frame.
   2. The token is read before the lock, as before. The bind, the wait, and the `waiting_pulls` counts are the same.
   3. The frame moves out under the lock. The lock ends when `pull_under_lock` returns, and `transform_error` builds the error text after that, as the design requires.
   4. The two error texts are the same strings.
   5. `std::unreachable` is in `<utility>`, which the file already includes. `std::expected` comes from `expected.hpp`.
   6. All names are in the anonymous namespace or private to `FanoutSubscription`.
4. Reference: `vimbax_camera_gateway.cpp`, `VimbaXCameraGateway::check_callable_from_this_thread` for the early returns, and `VimbaXCameraGateway::camera_status` for the mapped result.
5. Dependency: with r1-10, write `kUnboundConsumer` for `0`.

#### r1-22, `FanoutSubscription::stats`, line 190, readability

1. Problem: the designated initializer closes with `};` on the last field line and has no trailing comma. The reference closes it on its own line.
2. Change: write lines 190 to 193 as:

   ```cpp
       return FrameSubscriptionStats{
           .frames_delivered = queue_->frames_delivered,
           .queue_evictions = queue_->queue_evictions,
           .frames_cleared = queue_->frames_cleared,
       };
   ```

3. Why it is safe: only the layout changes.
4. Reference: `vimbax_response_conversion.cpp`, `to_camera_status`.

#### r1-23, `FrameFanout::subscribe`, line 290, readability

1. Problem: `return Expected<std::unique_ptr<FrameSubscription>>{std::move(subscription)};` names the return type again and moves by hand.
2. Change: replace line 290 with `return subscription;`.
3. Why it is safe: a returned local moves implicitly, also into a converting constructor of `std::expected`. The same `unique_ptr` goes into the same success value.
4. Reference: `vimbax_camera_gateway.cpp`, `VimbaXCameraGateway::create`, which returns the `unique_ptr` straight into the `Expected`.

#### r1-24, `FrameFanout::on_message`, line 351, structure

1. Problem: `on_message` uses an extra block scope with a three-way `if` chain and the lock inside the last branch. The scope exists only so that the locals release before `record_callback_duration`. A private helper with early returns does the same thing with a flat shape.
2. Change:
   1. In `frame_fanout.hpp`, after `record_callback_duration`, add:

      ```cpp
        // Counts one discard or pushes the frame to each queue. Its locals release each
        // payload after the unlock and before on_message reads the end time.
        void try_admit(std::shared_ptr<const void> owner,
                       ImageFrameFields fields,
                       std::span<const std::byte> pixels,
                       std::chrono::steady_clock::time_point received_at);
      ```

   2. Replace the body of `on_message` with:

      ```cpp
        // Each message takes a number, also a discarded one, so a consumer gap shows the loss.
        fields.receive_seq = frames_received_.fetch_add(1) + 1;
        const auto started = clock_.steady_now();
        try_admit(std::move(owner), std::move(fields), pixels, started);
        record_callback_duration(started);
      ```

   3. Add after `on_message`:

      ```cpp
      void FrameFanout::try_admit(std::shared_ptr<const void> owner,
                                  ImageFrameFields fields,
                                  std::span<const std::byte> pixels,
                                  std::chrono::steady_clock::time_point received_at)
      {
        const std::int64_t realtime = clock_.realtime_ns();
        const std::int64_t stamp = fields.host_stamp_ns;

        auto staged = ImageFrame::stage(std::move(fields), std::move(owner), pixels);
        if (!staged) {
          discarded_layout_.fetch_add(1);
          return;
        }

        if (stamp_distance(stamp, realtime) > kStampBasisLimitNs) {
          discarded_stamp_basis_.fetch_add(1);
          return;
        }

        // Declared before the lock, so each payload release happens after the unlock.
        std::optional<ImageFrame> incoming;
        FrameHolders holders;
        const std::lock_guard lock{state_->mutex};
        if (!admission_open_ || stamp <= boundary_ns_) {
          discarded_admission_.fetch_add(1);
          return;
        }

        (*staged)->fields.stream_epoch = current_epoch_;
        (*staged)->fields.significant_bits = significant_bits_;
        incoming.emplace(ImageFrame{std::shared_ptr<const ImageFrame::Block>{std::move(*staged)}});
        for (const auto& queue : state_->queues) {
          push_frame(*queue, *incoming, holders);
        }
        last_admitted_ = received_at;
        frames_admitted_.fetch_add(1);
      }
      ```

3. Why it is safe:
   1. The clock reads keep their order: the sequence, then `steady_now`, then `realtime_ns`, then the stage. So the `TestClock` hold still sits between the sequence and the lock, and `Fanout.CallbackDuration` still sees two steady reads per message.
   2. The three discard checks run in the same order with the same counters.
   3. `staged`, `incoming`, and `holders` are declared before `lock`, so C++ destroys them after the lock on every return path. Each payload release still happens after the unlock and before the second `steady_now` read.
   4. `try_admit` is a member of `FrameFanout`, so the friend access to `stage`, `Block`, and the private constructor still holds.
   5. `try_admit` is a new private member function, which Q5 allows. `on_message` keeps its signature.
4. Reference: `vimbax_camera_gateway.cpp`, `VimbaXCameraGateway::create` for the early returns.
5. Dependency: r1-13 changes the comment above `on_message` in the same header.

#### r1-25, `FrameFanout::record_callback_duration`, line 391, readability

1. Problem: the clamp of a negative duration is a ternary on `count()` that spans two lines.
2. Change: replace lines 393 to 396 with:

   ```cpp
     const auto elapsed = std::max(
         std::chrono::duration_cast<std::chrono::nanoseconds>(clock_.steady_now() - started),
         std::chrono::nanoseconds::zero());
     const auto elapsed_ns = static_cast<std::uint64_t>(elapsed.count());
   ```

3. Why it is safe: the cast to nanoseconds happens first, as before. A positive count stays and any other count becomes 0, as in the ternary. `std::max` reaches the file through the standard headers that it already includes. The test file uses `std::max` with no `<algorithm>` include. If the build needs it, add `#include <algorithm>`.
4. Reference: `vimbax_service_calls.cpp`, `gateway_support::wait_for_service`.

### `test/fakes/test_clock.hpp`

#### r1-26, `TestClock::hold_thread_`, line 44, types

1. Problem: `std::optional<std::thread::id>` holds two "no thread" states: an empty optional and `std::thread::id{}`. `std::thread::id{}` already means "no thread", and the reference uses it for that.
2. Change:
   1. Line 44: `mutable std::thread::id hold_thread_;`
   2. `test_clock.cpp` line 32: `if (hold_thread_ == std::this_thread::get_id()) {`
   3. `test_clock.cpp` line 33: `hold_thread_ = std::thread::id{};`
   4. `arm_hold` stays `hold_thread_ = t;`.
3. Why it is safe: `std::this_thread::get_id()` never equals `std::thread::id{}`, so an unarmed clock never holds, as with an empty optional. An armed clock holds on the same thread once, then clears. The field is private and not one of the frozen `TestClock` members.
4. Reference: `vimbax_camera_gateway.hpp` and `.cpp`, `VimbaXCameraGateway::bound_thread_` and `check_callable_from_this_thread`.
5. Dependency: r1-27 changes the same condition.

### `test/fakes/test_clock.cpp`

#### r1-27, `TestClock::steady_now`, line 32, readability

1. Problem: the hold path nests inside an `if` that covers the rest of the function.
2. Change: replace lines 32 to 41 with an early return:

   ```cpp
     if (!hold_thread_.has_value() || *hold_thread_ != std::this_thread::get_id()) {
       return now;
     }

     hold_thread_.reset();
     held_ = true;
     changed_.notify_all();
     // The limit lets the held thread go on if a test never releases it.
     if (!changed_.wait_for(lock, kWaitLimit, [this] { return released_; })) {
       hold_expired_ = true;
     }
     return now;
   ```

   With r1-26, the condition is `if (hold_thread_ != std::this_thread::get_id()) {` and the reset is `hold_thread_ = std::thread::id{};`.
3. Why it is safe: the condition is the negation of the old one, so each thread takes the same path. `steady_reads_` still records `now` before the check. Both paths return the same `now`.
4. Reference: `vimbax_camera_gateway.cpp`, `VimbaXCameraGateway::check_callable_from_this_thread`.

### `test/acquisition_error_test.cpp`

#### r1-28, `AcquisitionError.FixedNumbers`, line 37, tests

1. Problem: the domain asserts are split. `kAcquisition` is on line 24, before the code asserts, and `kDriver` and `kGateway` are on lines 37 and 38, after them.
2. Change: move lines 37 and 38 up to directly after line 24. Keep one blank line between the three domain asserts and the 11 code asserts. Delete the blank line 36 that then stays.
3. Why it is safe: `static_assert` lines are checked at compile time in any order. The same 14 asserts stay with the same values. The test case and its two `EXPECT_EQ` lines do not change.

### `test/image_frame_test.cpp`

#### r1-29, `view`, line 38, tests

1. Problem: `view` builds a `std::span<const std::byte>` from `data()` and `size()`. `ImageFrame::create` takes a `std::span<const std::byte>`, and a `std::vector<std::byte>` converts to it implicitly.
2. Change:
   1. Delete `view` (lines 38 to 41).
   2. Replace each `view(*payload)` with `*payload` (lines 60, 71, 78, and 100) and `view(*wide)` with `*wide` (line 67).
3. Why it is safe: the implicit conversion makes a span with the same `data()` and `size()`. So `RejectsBadLayout` checks the same payload sizes, `CopySharesOwner` still compares `frame.pixels().data()` with `payload->data()`, and `OutlivesOwnerHandle` still reads the same 16 bytes. No assertion changes.

### `test/frame_fanout_test.cpp`

#### r1-30, `subscribe` and `Fanout.CapacityRange`, line 59, tests

1. Problem: three places build a `SubscribeOptions`, set `capacity`, and call `fanout.subscribe`: the `subscribe` helper (lines 61 to 63) and the two loops of `CapacityRange` (lines 305 to 307 and 315 to 317).
2. Change:
   1. Above `subscribe`, add:

      ```cpp
      Expected<std::unique_ptr<FrameSubscription>> try_subscribe(FrameFanout& fanout,
                                                                 std::size_t capacity)
      {
        return fanout.subscribe(SubscribeOptions{.capacity = capacity});
      }
      ```

   2. In `subscribe`, replace lines 61 to 63 with `auto result = try_subscribe(fanout, capacity);`.
   3. In `CapacityRange`, replace each three-line group with `const auto result = try_subscribe(fanout, capacity);`.
3. Why it is safe: `SubscribeOptions` has one field, so the designated initializer sets the same value. Each `ASSERT_FALSE`, `EXPECT_TRUE`, and `EXPECT_NE` in `CapacityRange` reads the same `result`. The literals 0, 5, and 1 to 4 stay, so the test still guards the range 1 to 4 and not the constants.

#### r1-31, `is_error` and `Fanout.SourceGone`, line 81, tests

1. Problem: `is_error` takes only `std::optional<FrameResult>`. So `SourceGone` (lines 536 to 541) declares an empty optional and calls `emplace` twice, only to pass a result that is already on the test thread.
2. Change:
   1. Replace `is_error` with two overloads:

      ```cpp
      bool is_error(const FrameResult& result, AcquisitionCode code)
      {
        return !result.has_value() && is_acquisition(result.error(), code);
      }

      bool is_error(const std::optional<FrameResult>& result, AcquisitionCode code)
      {
        return result.has_value() && is_error(*result, code);
      }
      ```

   2. Replace lines 536 to 541 with:

      ```cpp
        EXPECT_TRUE(is_error(subscription->take(100ms), AcquisitionCode::kFeedClosed));
        EXPECT_TRUE(is_error(subscription->try_take(), AcquisitionCode::kFeedClosed));
      ```

3. Why it is safe: the optional overload computes the same expression as before. In `SourceGone`, the old optional was always engaged after `emplace`, so the old check reduces to "no value and the error is `kFeedClosed`", which the new overload checks. `take` still runs before `try_take`. Overload resolution picks the `FrameResult` overload for a `FrameResult` and the optional overload for the optionals of the other tests, because `std::optional<ImageFrame>` cannot be made from a `std::optional<FrameResult>`.

#### r1-32, repeated `open_admission(8)`, line 106, tests

1. Problem: 10 calls write `static_cast<void>(fanout.open_admission(8));` with the magic bit depth 8 and a cast to drop the result: lines 106, 132, 266, 357, 368, 381, 427, 446, 475, and 510 (`fanout->`).
2. Change:
   1. After the constants, add `constexpr std::uint8_t kSignificantBits = 8;`.
   2. After `inject`, add:

      ```cpp
      // For a case that does not read the epoch start.
      void open_admission(FrameFanout& fanout)
      {
        static_cast<void>(fanout.open_admission(kSignificantBits));
      }
      ```

   3. Replace each listed call with `open_admission(fanout);`, or `open_admission(*fanout);` on line 510.
   4. Keep the direct calls that read the `EpochStart` (lines 181, 207, 237, and 246) and the literals 8 and 12 in `EpochAndBits`.
3. Why it is safe: each case calls `FrameFanout::open_admission` with the same value 8 at the same point and drops the result, as before. No assertion changes.

#### r1-33, wake limit in `CloseWakesTake` and `SourceGone`, line 348, tests

1. Problem: the wake limit 50 is a magic number in two cases (lines 348 and 534). Design section 11 states it as "within 50 ms".
2. Change:
   1. After the constants, add `constexpr std::chrono::milliseconds kWakeLimit{50};`.
   2. Replace `EXPECT_LT(wake.count(), 50);` on lines 348 and 534 with `EXPECT_LT(wake.count(), kWakeLimit.count());`.
3. Why it is safe: both sides are counts in milliseconds, so the check compares the same two numbers. The failure message still prints integers.

## Conflicts between the checklist and the reference code

1. C++23 idiom and `std::to_underlying`. The checklist asks for a C++23 idiom where it is clearer. `acquisition_error`, `is_acquisition`, and the test helper `number` use `static_cast<std::int32_t>(code)`. The reference `gateway_errors.cpp`, `gateway_error`, is the direct model of `acquisition_error`, and it uses `static_cast<std::int32_t>(diagnostic)`. The audit follows the reference and keeps `static_cast`. The explicit `std::int32_t` also names the type of `Error::code()`, which a `std::to_underlying` call would hide.
2. 100-column limit and the `NOLINT` line. `acquisition_error.hpp` line 17 is 125 columns. The reference `gateway_errors.hpp` line 16 has the same long `NOLINT` line. A `NOLINT` covers only its own line, and Q6 counts a `NOLINT` by its form, so a move to `NOLINTNEXTLINE` would fail Q6. The audit follows the reference and keeps the line.
3. `[[nodiscard]]` on `acquisition_error`. The reference `gateway_error` has no `[[nodiscard]]`, because `Error` is a `[[nodiscard]]` class. `acquisition_error` has one. Q5 fails a removed `[[nodiscard]]`, so it stays. No finding.

## Verdicts on earlier fixes

Round 1 has no earlier fixes.

## Observations for Logan

1. `frame_fanout.cpp` calls `std::format` (line 272) and does not include `<format>`. It builds because GCC 13 `<chrono>` includes `<format>`. The include audit only removes includes, and it would mark a new `<format>` include as removable. So this audit gives no finding. A move to another standard library can break this file.
2. `ImageFrame` has an implicit move constructor. A moved-from frame has a null `block_`, and each accessor then dereferences a null pointer. No code in steps 2 and 3 reads a moved-from frame, and `FrameHolders` resets each moved-from slot. A change of the move rules would fail Q5, so this pass cannot fix it.
3. `QueueBlock::linked` equals `!closed` at each point where a subscription can call `close`. Only an exception from `std::mutex::lock` in `subscribe` can separate them, and `close` would then lock in a `noexcept` function. r1-9 keeps the check as a defensive guard.
4. `FrameFanout::stats` loads the atomic counters before the lock and the guarded fields under it. The result is not one snapshot. For example, one `stats` call can get `frames_admitted` from before a push and `last_admitted` from after it. Design section 7 accepts per-field atomics, so this is a note only.
5. `Fanout.CallbackDuration` expects `callback_ns_total > 0` over 10 real `steady_clock` intervals. On a clock with a coarse tick, all 10 intervals can be zero. On the Linux rig the tick is 1 ns, so the case is stable there.
6. The design table in section 11 says that `Fanout.CapacityRange` checks capacities 1 and 4. The test checks 1, 2, 3, and 4. The test is stricter than the design text.
