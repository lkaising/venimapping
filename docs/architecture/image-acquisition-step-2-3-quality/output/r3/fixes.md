# Round 3 fixes

Paths are relative to `src/venimapping_camera/`. This fix applies all 18 findings of `r3/findings.json`. No finding is rejected. No change touches `types/error.hpp` or `CMakeLists.txt`.

| Finding | Status | What changed or why it was rejected |
|---|---|---|
| r3-1 | applied | `include/venimapping_camera/image_frame.hpp`: the comment above `ImageFrame::create` now says that `owner` must keep the bytes of `pixels` alive, and that each frame copy keeps `owner` and does not copy the bytes. The declaration is the same. |
| r3-2 | applied | `include/venimapping_camera/frame_source.hpp`: the comment on `SubscribeOptions::capacity` now gives the range 1 to 4, the eviction of the oldest frame, and the reason for the default of 1. Design section 7 (line 458) gives that reason. The field and its default are the same. |
| r3-3 | applied | `include/venimapping_camera/frame_source.hpp`: added a comment above `FrameSourceStats::transport_lost` that says when the value is empty and that it starts at zero otherwise. Design section 7 (line 502) states this rule. The field, its type, and its place are the same. |
| r3-4 | applied | `src/image_frame.cpp`, `check_layout`: the `std::format` call now puts each of its four arguments on its own line. The format string and the order of the arguments are the same, so the error text is the same. |
| r3-5 | applied | `src/image_frame.cpp`, `ImageFrame::stage`: renamed the local `layout` to `layout_check` in the `if` initializer, the condition, and the `std::unexpected` line. The model is `thread_check` in `VimbaXCameraGateway::call`. |
| r3-6 | applied | `src/frame_support/frame_fanout.hpp`: the comment on `kMaxQueueCapacity` now says that each ring and `FrameHolders` have this many slots. It also says that this keeps a push or a clear under the lock free of allocation. The value stays 4. |
| r3-7 | applied | `src/frame_support/frame_fanout.hpp`: the comment on `QueueBlock::waiting_pulls` now says what the field counts and that a reader under the mutex sees a nonzero count only while a pull waits. The increment and the decrement are the same. |
| r3-8 | applied | `src/frame_support/frame_fanout.hpp`: moved the `try_admit` comment and declaration above `record_callback_duration` in the private section of `FrameFanout`. The two signatures and the order of the fields are the same. |
| r3-9 | applied | `src/frame_support/frame_fanout.cpp`, `FrameHolders::take`: the last comment now also says that `frame` then releases under the lock, which is slow but correct. The loop and its returns are the same. |
| r3-10 | applied | `src/frame_support/frame_fanout.cpp`, `FanoutSubscription::pull_under_lock`: renamed the local `self` to `caller_token` in its declaration, in the wrong-thread check, and in the bind. The token is still read before the lock. |
| r3-11 | applied | `src/frame_support/frame_fanout.cpp`, `FrameFanout::subscribe`: the `std::format` call now puts `options.capacity`, `kMinQueueCapacity`, and `kMaxQueueCapacity` each on its own line. The text is the same, so `Fanout.CapacityRange` still finds "capacity 0" and "capacity 5". |
| r3-12 | applied | `src/frame_support/frame_fanout.cpp`, `FrameFanout::subscribe`: replaced the empty `staging` list and its `push_back(queue)` with `QueueList staging{queue};`. The initializer-list constructor makes one node with a copy of `queue` before the lock, so `node` and the splice are the same. |
| r3-13 | applied | `test/fakes/test_clock.hpp`: the comment on `steady_reads` now says that it holds each `steady_now()` result in the order that the calls took the mutex, and that calls from one thread keep their order. |
| r3-14 | applied | `test/acquisition_error_test.cpp`, `AcquisitionError.Factory`: `kSharedCode` is now `number(AcquisitionCode::kProfileMismatch)`. The `static_assert` in `FixedNumbers` fixes this value at 5, so each assertion checks the same values. |
| r3-15 | applied | `test/image_frame_test.cpp`, `ImageFrame.RejectsBadLayout`: `const std::array<Case, 3> cases{` is now `const std::array cases{`. The deduction guide of `std::array` gives `std::array<Case, 3>` from the three `Case` values. |
| r3-16 | applied | `test/frame_fanout_test.cpp`, `inject_at`: the span is now `const std::span<const std::byte> pixels{*payload};`. The range constructor gives the same `data()` and `size()`, and the span is still made before `payload` moves. |
| r3-17 | applied | `test/frame_fanout_test.cpp`: `Fanout.BoundaryDiscards` and `Fanout.StampBasisDiscards` now call `fanout.open_admission(kSignificantBits)`. `kSignificantBits` is 8. `Fanout.EpochAndBits` keeps its literals 8 and 12. |
| r3-18 | applied | `src/frame_support/frame_fanout.cpp`: added `PullDeadline` with the comment "Empty for a pull that does not wait." after `LockedPull`. `pull` and `pull_under_lock` now take `PullDeadline deadline`, and `pull_under_lock` fits on one line. This change came after r3-10 in the same function. The model is `gateway_support::Deadline` in `vimbax_service_calls.hpp`. |

## Checks done without a compiler

1. A Grep for lines over 100 columns in `src/venimapping_camera/` found no match.
2. A `std::list` brace initializer with one `std::shared_ptr<QueueBlock>` selects the initializer-list constructor. That constructor makes a list of one element.
3. The `std::span<const std::byte>` range constructor takes the `std::vector<std::byte>` lvalue. The extent is dynamic, so the constructor is not explicit.
4. `number` is `constexpr` and is defined above `AcquisitionError.Factory`, so `kSharedCode` stays a constant expression.
5. No change adds a `NOLINT`, a `#pragma`, a disabled test, or a skipped test.

## Notes for the next audit

1. `QueueBlock::ring` in `src/frame_support/frame_fanout.hpp` has the comment "Fixed storage, so a push under the lock never allocates." After r3-6, the comment on `kMaxQueueCapacity` states the same fact. One of the two comments can go.
2. After r3-15, `test/image_frame_test.cpp` uses class template argument deduction on `std::array` with no direct `<array>` include. The include comes through other headers now. Observation 4 of the round 3 audit gives the same kind of risk for other files.
3. The comment on `PullDeadline` and the call `pull(std::nullopt)` in `FanoutSubscription::try_take` now state the same rule. The audit can decide if `try_take` needs no further comment.
