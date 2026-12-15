# Round 2 controller test fixes

| Finding | Status | Check | Code lines | Comment lines | What changed or why it was rejected |
|---|---|---|---:|---:|---|
| r2-1 | applied | I compared `PendingResult` with both `is_code` overloads. | 0 | 0 | I renamed the template parameter to `Value` and kept `std::optional<Expected<Value>>`. |
| r2-2 | applied | I verified that `FeedOpenDeadline` and `Shutdown` pass members of the same `Rig`. | -4 | 0 | I declared `start_recording_thread` below `Rig` and passed `rig_` at both calls. The worker binds `rig.gateway` before it records its ID. |
| r2-3 | applied | I checked that both `entries_between` signatures fit within 100 columns. | -4 | 0 | I put each signature on one line and kept both slice bounds. |
| r2-4 | rejected | I compared all four callers and the `gateway_error` pattern with design sections 11 and 12. | 0 | 0 | Section 11, lines 1663 to 1671, specifies `WorkerExitMark::arm` in `test/controller_test_support.hpp`. Section 12, line 2144, also places the class in shared support. A local free function would remove that interface. |
| r2-5 | applied | I checked the aggregate defaults in `acquisition_controller.hpp`, lines 45 to 54. | -1 | 0 | I used `{}` for both `Rig` option defaults. `open` keeps 5000 ms and `get_image` keeps 2000 ms. |
| r2-6 | applied | I traced the first match, repeated matches, empty logs and offsets at or beyond the end. | -2 | 0 | I replaced the loop in `find_entry` with `std::ranges::find`. The search starts at the smaller of `from` and `log.size()`. |
| r2-7 | applied | I checked both inclusive bounds and the two messages in `expect_about`. | -2 | 0 | I put each message on its assertion line. Both checks still use the full duration and `kTolerance`. |
| r2-8 | applied | I compared the feed and image result types with `is_code` and `describe`. | 0 | 0 | I renamed the template parameter of `expect_deadline` to `Value` and kept the const reference. |
| r2-9 | applied | I confirmed that all five calls finish before the clock sample and use `elapsed` only once. | -5 | 0 | I passed `SteadyClock::now() - began` directly to `expect_deadline` in three feed cases and two image cases. |
| r2-10 | applied | I found the same log ordering comment in `ExpiredDuringReadback` and `ExpiredBeforeStart`. | 0 | -1 | I removed only the copy in `ExpiredBeforeStart`. The next subscription still ends the log interval. |
| r2-11 | applied | I checked that the single `CallLog` element contains no comma that could split the macro arguments. | -1 | 0 | I removed the outer parentheses in `ExpiredBeforeStart`. One `EXPECT_EQ` still requires exactly one `source close_admission` entry. |
| r2-12 | applied | I checked the single use of `kDeadline` and the 350 ms injection delay after the hold. | -1 | 0 | I passed `300ms` directly to `ImageCaller` in `FrameAfterDeadlineRejected`. |
| r2-13 | applied | I matched the error code, diagnostic and both duration bounds against `expect_deadline` and `expect_about`. | -2 | 0 | I called `expect_deadline` after the result check in `DeadlinePassed`. The 2000 ms default check and the 4000 ms join limit remain. |
| r2-14 | applied | I traced the match event through the mutex, timestamp, log and shutdown barrier. | -1 | 0 | I compared the event directly with `source matched_publishers` and removed `kPoll` from the callback capture. |
| r2-15 | applied | I checked the trivial copy operations and zero initialization of `steady_clock::time_point` in libstdc++ 13. | -1 | 0 | I stored the confirmation stop time directly in `std::atomic<SteadyClock::time_point>`. Both timing checks still use the callback time. |
| r2-16 | applied | I verified that only the last reconciliation check reads the second snapshot after `kIdle`. | -1 | 0 | I made the first snapshot const in `WedgeConfirmMinus3` and read fresh status in the last assertion. |
| r2-17 | applied | I traced the 10 Hz value through `Rig(double)` to the profile and fake gateway. | -1 | 0 | I used `Rig slow{10.0}` in `ReconnectNoRestart` and kept both fallback checks. |
| r2-18 | applied | I checked the frame period, stop flag and bounded join in `Linger`. | -2 | 0 | I passed `10ms` directly to `feed_frames` and removed the period capture. |
| r2-19 | applied | I checked that `controller` still refers to `*rig.controller` after both joins. | 0 | 0 | I used `rig.open()` for the `kFeedClosed` check in `run_shutdown_joined_before_start_reads`. |
| r2-20 | applied | I verified that both assignments read local `constexpr double` values by value. | -3 | 0 | I removed both captures in `OptionValidation` and put the infinite exposure assignment on one line. |
| r2-21 | applied | I checked both `Rig` forwarding methods and the order of the two random draws. | -2 | 0 | I used `Rig` for the chaos feed and both image calls. The braced options still draw capacity before deadline. |
| r2-22 | applied | I mapped all 13 fault indices to their methods, results and features before reordering the fields. | -26 | 0 | I put each fault on one line in method, result and feature order. Only indices 7 and 8 use `PixelFormat`. |
| r2-23 | applied | I confirmed that `FeedOptions::capacity` defaults to 1 in `acquisition_controller.hpp`, line 47. | 0 | 0 | I omitted the explicit capacity in `run_quiet_phase` and kept the `kWaitLimit` deadline. |
| r2-24 | applied | I checked the strict and relaxed result conditions and measured both lines with their diagnostics. | -2 | 0 | I joined each second result diagnostic to its assertion. Only the relaxed branch accepts `kRequestBusy`. |
| r2-25 | applied | I checked the empty threshold branch and its failure message in `expect_silence_threshold`. | 0 | -1 | I removed the duplicate comment from `SilenceCase` and kept all five rates. |
| r2-26 | applied | I checked all 12 offsets from 0 to 33 ms and the stop wait after 20 ms. | -1 | 0 | I passed `kRaceStep * run` directly to `release_for_linger` in `run_linger_vs_shutdown`. |
| r2-27 | applied | I verified that the outage script queues 40 false replies and compared the name in `RequestDuringOutage`. | 0 | 0 | I renamed `kNotTrue` to `kFalseReplies` in the declaration and the outage script. |

I applied 26 findings and rejected one. The six files now contain 3100 code lines and 76 comment lines, down from 3162 and 78.

I compared all 59 `Controller` names, 22 `ControllerStress` names and 41 frozen declarations with the checkpoint. All match. The runner will check the build, tests and 30.0 s runtime limit.

## Notes for the next audit

The three open round 1 findings concern test bodies. This stage leaves those checks unchanged.

1. In `ExpiredDuringMatch`, `duration_cast` rounds 350.8 ms down to 350 ms. The comparison accepts that poll past the section 11 limit (r1-d1).
2. In `ExpiredDuringReadback`, the filtered log hides the next subscription. An extra `enum_get PixelFormat` after the width read can pass the next entry check (r1-d2).
3. In `WedgePollErrorKeepsWedge`, the caller records `wedged_at` after `enter_wedge` returns. A 60 ms scheduling delay can make 500 ms appear as 440 ms, below the 450 ms minimum (r1-d3).
