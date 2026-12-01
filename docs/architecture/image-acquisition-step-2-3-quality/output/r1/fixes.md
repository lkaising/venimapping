# Round 1 fixes

| Finding | Status | What changed or why it was rejected |
|---|---|---|
| r1-1 | applied | Wrapped the `Error::from_acquisition` parameter list and aligned the second parameter. |
| r1-2 | applied | Updated the `is_acquisition` comment to explain why the domain must match when two codes share a number. |
| r1-3 | applied | Updated the comment to explain why both `encoding()` and `tf_frame()` return references. |
| r1-4 | applied | Used `.transform` to move the staged block into an immutable `ImageFrame` and propagate layout errors. |
| r1-5 | applied | Moved both layout checks into `check_layout`. The helper keeps the check order and error text. |
| r1-6 | applied | Renamed `required` to `required_bytes` in `check_layout`. |
| r1-7 | applied | Put each `Block` field on its own line and added a trailing comma. |
| r1-8 | applied | Used `QueueList` to name the shared queue list, its iterator type, and the staging and detached lists. |
| r1-9 | applied | Replaced `linked` and the bare iterator with an optional iterator. Subscription close and source teardown reset it under the lock. |
| r1-10 | applied | Named token zero `kUnboundConsumer` and initialized the atomic token counter so the first thread still gets token 1. |
| r1-11 | applied | Updated the `QueueBlock::waiting_pulls` comment to say it counts pulls waiting on `pull_cv`. |
| r1-12 | applied | Ordered the deleted `FrameFanout` constructors before its deleted assignment operators, as in `camera_gateway.hpp`, `CameraGateway`. |
| r1-13 | applied | Updated the `on_message` comment to say which fields it overwrites. |
| r1-14 | applied | Combined the holder search into one pass. The fallback comment now accounts for a full holder array that contains a matching frame. |
| r1-15 | applied | Added `[[nodiscard]]` to six helpers and made `stamp_distance` `constexpr`. Wrapped its declaration to stay within 100 columns. |
| r1-16 | applied | Made `drop_oldest` use `pop_oldest` to remove the ring entry and advance the head before passing the frame to the holders. |
| r1-17 | applied | Moved each `frames_cleared` increment into `clear_queue`, beside the removal it counts. |
| r1-18 | applied | Shared the closed flag update, queue clear, and wake in `close_queue`. Both callers hold the fan-out lock. |
| r1-19 | applied | Ordered the deleted `FanoutSubscription` constructors before its deleted assignment operators, as in `camera_gateway.hpp`, `CameraGateway`. |
| r1-20 | applied | Made `take` call `try_take` for a timeout of zero or less. |
| r1-21 | applied | Made `pull_under_lock` return the frame, an empty optional, or a failure code. `pull` builds the same error text after unlocking. |
| r1-22 | applied | Put the closing brace of the subscription stats initializer on its own line and added a trailing comma. |
| r1-23 | applied | Returned the local subscription directly. The return statement moves it into `Expected`. |
| r1-24 | applied | Moved admission into `try_admit` with an early return for each discard. The helper comment describes reference release before the duration sample. |
| r1-25 | applied | Used `std::max` to clamp negative callback durations to zero after the nanosecond conversion. |
| r1-26 | applied | Used a default `std::thread::id` for the unarmed `TestClock` hold. |
| r1-27 | applied | Made `steady_now` return early for other threads. The armed thread still clears the hold and waits under the same mutex. |
| r1-28 | applied | Grouped all three domain assertions before the eleven acquisition code assertions. |
| r1-29 | applied | Removed `view` and passed each payload vector directly to the span parameter in `ImageFrame::create`. |
| r1-30 | applied | Shared `SubscribeOptions` construction in `try_subscribe` for the helper and both `CapacityRange` loops. |
| r1-31 | applied | Added a direct `FrameResult` error check and used it for both pulls after teardown in `SourceGone`. |
| r1-32 | applied | Used a test helper for the ten calls that open admission at 8 bits and discard the epoch result. |
| r1-33 | applied | Used `kWakeLimit` for the two assertions that require a wake in less than 50 ms. |

## Notes for the next audit

- `acquisition_error.hpp` line 17 remains 126 columns. The existing enum suppression follows `gateway_errors.hpp`, `GatewayDiagnostic`. The audit assigned no finding to that line.
- `acquisition_error`, `is_acquisition`, and the test helper `number` keep the explicit `std::int32_t` cast. This follows `gateway_errors.cpp`, `gateway_error`, and shows the `Error::code()` type.
- `acquisition_error` keeps its `[[nodiscard]]` attribute because Q5 requires it. `gateway_errors.cpp`, `gateway_error`, relies on the attribute on `Error`.
- `frame_fanout.cpp` gets `std::format` from the GCC 13 `<chrono>` include chain. A different standard library can require a direct include.
- A moved-from `ImageFrame` holds a null block. Its accessors dereference that block, and Q5 freezes the move rules.
- `FrameFanout::stats()` can read `frames_admitted` before a push and `last_admitted` after it. The design allows separate atomic reads.
- `Fanout.CallbackDuration` requires a positive duration across ten callbacks. A coarse steady clock can report zero for every interval.
- `TestClock::arm_hold` leaves `hold_expired_` set after a prior timeout. The current test checks one hold per clock.
- `Fanout.CapacityRange` checks successful subscriptions at capacities 1 through 4. Design section 11 lists capacities 1 and 4.
