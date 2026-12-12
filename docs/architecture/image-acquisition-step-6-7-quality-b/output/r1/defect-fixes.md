# Round 1 defect fixes

This stage answers the 7 findings of round 1 whose category is `defect`. Paths start at `src/venimapping_camera/test/`. The total change is +9 code lines and 0 comment lines.

| Finding | Status | Check | Code lines | Comment lines | What changed or why it was rejected |
|---|---|---|---|---|---|
| r1-11 | applied | `FakeCameraGateway::begin_call` skips the thread check while the bound ID is empty. Grep found 2 callers. Neither calls a checked gateway method from the test thread. | +4 | 0 | `start_recording_thread` in `controller_test_support.{hpp,cpp}` takes `FakeCameraGateway& gateway` before the worker ID. It calls `gateway.bind_to_current_thread()` before it records the worker ID. `FeedOpenDeadline` and `Shutdown` pass `rig_.gateway`. `bound_init` is unchanged. |
| r1-13 | applied | 11 callers use the unchanged signature. `StopOutsideDeadline` already compares a steady duration with milliseconds in `EXPECT_LT`. | -1 | 0 | `expect_about` in `controller_test_support.cpp` compares `elapsed` directly with `expected - kTolerance` and `expected + kTolerance`. A 350.8 ms return no longer passes a 300 ms check. |
| r1-91 | applied | Section 8 keeps each state after silence for at least one 250 ms poll or until a frame. The quiet phase injects no frame. | 0 | 0 | `run_quiet_phase` wraps the unchanged state wait in `EXPECT_TRUE`. A controller that stays in `kStreaming` now fails the round. |
| r1-99 | applied | The clock sample still follows `wait_for_call`. Both margins keep their values. | -1 | 0 | `expect_silence_threshold` keeps `elapsed` as a full duration and compares it with `expected - kTolerance` and `expected + kSilenceLateMargin`. |
| r1-107 | applied | `stream_recovery.cpp` calls `connection_status` only at silence and in polls. `begin_call` logs a call and pops its delay under one lock. | +1 | 0 | The in-call branch of `run_shutdown_in_outage` asserts 1 `connection_status` entry after it arms the delay. So the delay must reach the second call. |
| r1-109 | applied | `stream_recovery.cpp` makes no `connection_status` call in the cold start or the wedge entry. The reconciliation stop ends inside `rig.open()`. | +3 | 0 | The poll path of `run_shutdown_in_wedge` arms the poll delay and queues `false` before `rig.start()`. The confirmation path arms the stop delay after the active stream assertion and then queues `false`. The finding estimated +4. The real diff is +3. |
| r1-111 | applied | `stream_call` pops the cold start delay before the callback and runs a copy of the callback outside the lock. | +3 | 0 | `run_shutdown_in_stall` installs a one-shot `on_stream_start` callback before `rig.start()`. It clears itself and calls `arm(rig)` on the worker. The later `point.arm(rig)` is gone. |

## Notes for the next audit

1. `Controller.ExpiredDuringMatch` in `controller_leases_deadlines_test.cpp:403` still truncates `last - began` with `duration_cast` before it compares with `kExpiredMatchLastPoll`. The test body owns this check, so this stage did not change it. Deferred finding r1-d1 records it.
2. The r1-107 precondition fails the run if the test thread resumes more than 250 ms after the `kOutage` entry. Before the fix, that delay let the run pass with no blocked poll. Watch the stress repeats for this failure under the sanitizers.
