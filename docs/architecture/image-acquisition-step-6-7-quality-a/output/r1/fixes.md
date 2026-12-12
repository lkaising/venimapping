# Round 1 fixes (Pass A production)

This file answers the 37 findings of round 1. No finding has the category `defect`, so this task answers all of them. All 37 are applied. Paths are relative to `src/venimapping_camera/`.

The diff changes 9 files. The total change is -71 code lines and -49 comment lines. The audit expected -73 and -49. The difference comes from r1-16 (+2), r1-27 (+1), and r1-34 (-1), where the 100-column limit or my diff count differs from the finding.

| Finding | Status | Check | Code lines | Comment lines | What changed or why it was rejected |
|---|---|---|---:|---:|---|
| r1-1 | applied | Read the linger rule of design section 8. The new line keeps the range and the citation. | 0 | -1 | The `ControllerOptions::linger` comment is one line. |
| r1-2 | applied | `get_image` uses one deadline for the request and `take_fresh`. The later `stream_stop` runs outside it. | 0 | -1 | The `GetImageOptions::deadline` comment is one line. |
| r1-3 | applied | Compared the text with step 6 fix x11. `kDeadlinePassed` stays limited to expiry. | 0 | -1 | The `get_image` comment is two lines. |
| r1-4 | applied | A non-positive timeout returns `now` before any conversion (step 5 x10). A positive timeout saturates with `step > room` (step 7 x19). | -4 | -1 | `deadline_after` calls `detail::clamped_after`. The file includes `stream_session_helpers.hpp` and uses `detail::SteadyClock`. |
| r1-5 | applied | The new test gives the same result as the old test for NaN, both infinities, zero, and negative values. | +4 | 0 | New `is_positive_finite` serves the `frame_rate_hz` and `exposure_time_us` checks. Codes and texts do not change. |
| r1-6 | applied | Followed each loop path against invariant 3: deadline check before each `take`, `ceil` wait, acceptance check, and skip of `receive_seq <= R`. | -8 | 0 | `deadline_passed_error` is gone. `take_fresh` is the `for` loop of the finding. |
| r1-7 | applied | The R cutoff reason stays above `record_cutoff` in `handle_request`. | 0 | -2 | Deleted two comments in `take_fresh`. |
| r1-8 | applied | `pinned` in the `if` init-statement is destroyed when the `if` statement ends, before `request->wait()` (invariant 1). | -5 | -1 | `post_and_wait` has no `posted` flag and no inner block. The two comments are one. |
| r1-9 | applied | `delivered` holds the live `Feed` and is destroyed when `get_image` returns, at the same point as the old local. | -1 | -2 | `take_fresh` gets `*delivered`. The local `Feed` and two comments are gone. |
| r1-10 | applied | The stress test at line 522 still locks `expired.mutex`. The leaf lock order does not change. | 0 | 0 | `RequestState::mutex` is `mutable`, and `cutoff()` is `const`. |
| r1-11 | applied | `handle_request` calls `record_cutoff` before `subscribe` and keeps its reason comment. | 0 | -2 | Deleted the comment above `record_cutoff`. |
| r1-12 | applied | The `weak_ptr` member and the `Feed` comment show the same ownership. The invariant 2 comment stays. | 0 | -1 | Deleted the comment above `LeaseLink`. |
| r1-13 | applied | Both literals decay to `const char*` in the conditional operator, as before. | 0 | 0 | `busy_error` passes the text directly. |
| r1-14 | applied | `deliver` emplaces `result` only with `kDelivered`. Each `kAbandoned` path leaves it empty. | 0 | 0 | `wait` checks `if (!result)`. |
| r1-15 | applied | `cutoff()` only locks `mutex` and reads `receive_cutoff`. | 0 | 0 | The definition of `cutoff()` is `const`. |
| r1-16 | applied | Read every caller of the eight declarations. Each new `const`, reference, or `span` matches its use. | +2 | 0 | Updated the eight declarations. `failed()` and `correct_profile()` need wrapping at 100 columns, so the delta is +2. |
| r1-17 | applied | Both helpers are private worker-only members with no lock. `check_no_user` ignores the result. | +3 | 0 | Declared `stop_and_confirm` and `open_admission`. |
| r1-18 | applied | Searched the three TUs and the tests for each name. The companion findings replace every call. | -7 | 0 | Deleted five private declarations. |
| r1-19 | applied | The rules of the deleted comments also show at their implementations. | 0 | -11 | Deleted 11 comment lines in `stream_session.hpp`. |
| r1-20 | applied | Only `kStreaming` with no leases sets `linger_until_`. Each lease insertion and state entry clears it. | +2 | -1 | `run_due_work` uses `is_due` and `next_grid_point`, with no linger state check. Timer order and stop checks stay. |
| r1-21 | applied | Followed both values of `stop_confirmed_`. The steps stay the same. | -5 | 0 | `stop_stream_to_idle` calls `stop_and_confirm`. |
| r1-22 | applied | `fail_request` calls only `const` members. `handle_request` is the only `prepare_stream` caller. | 0 | 0 | Added `noexcept` and `const`. `prepare_stream` takes a reference. |
| r1-23 | applied | Only `ControlBlock::status()` writes `kShutDown`, so `state_` is never `kShutDown`. | -18 | 0 | `refuse` checks `kWedged` with an `if`. `StreamSession::check_point` and `wedged_error` are gone. |
| r1-24 | applied | Each transition into `kStreaming` finds `linger_until_` empty, because only `kStreaming` holds a linger deadline. | -9 | -3 | Wrote `apply_state` as the finding gives. The first comment says "a failed no-user stop", because a reconciled failure also re-enters `kIdle`. |
| r1-25 | applied | `serve` still drains releases after `handle_request` and before `run_due_work` (invariant 4). | 0 | -4 | Shortened one comment and deleted three. |
| r1-26 | applied | `Error` moves are `noexcept`. GCC 13 has `std::expected::and_then` for the same error type. | -2 | 0 | `stopped` and `failed` are `noexcept`. `run_start_sequence` uses `and_then`. |
| r1-27 | applied | The `span` refers to `synced.differences`, which lives until `correct_profile` returns. Write order and check points stay. | -8 | 0 | Deleted two aliases and `readback_failure`. The new `correct_profile` signature needs three lines, so the delta is -8. |
| r1-28 | applied | `acquisition_error` takes `std::string` by value, so `std::move` removes a copy. | -1 | 0 | Deleted `ProfileReading`. `attempt` is `const`. Each text moves. |
| r1-29 | applied | The helper reads `frames_admitted` before the check point (step 7 x6) and the steady time just before `open_admission` (step 5 x9). | +8 | 0 | New `StreamSession::open_admission` serves `open_and_start`. |
| r1-30 | applied | The comment keeps step 7 fix x5. `fail_start` only reads `attempt`. | 0 | -1 | `pass_check` calls `detail::check_point`. `fail_start` takes `const StartAttempt&`. |
| r1-31 | applied | A lease joins only after `kStreaming` is set or in a state other than `kIdle`, so `kIdle` has no leases. | -1 | -3 | New `stop_and_confirm` serves `check_no_user` and `run_stall_cycle`. Deleted three comments. |
| r1-32 | applied | `apply_state` clears `poll_at_` outside the three poll states. `run_due_work` checks `stop_requested()` just before `run_poll`. | -13 | -2 | New `disconnected_state`. `run_poll` uses `next_grid_point`. `kPollPeriod` and `on_poll_grid` are gone from this file. |
| r1-33 | applied | `run_reconciliation_stop` makes the same stop and records the same values, with no `last_error` write. | -4 | -2 | `poll_wedge` calls `run_reconciliation_stop`. |
| r1-34 | applied | Each `kReadback` failure comes from `fail_start` with a null request, which records `last_error`. | -16 | -8 | Rewrote `run_reconnect`, `keep_driver_restart`, and `finish_recovery_start`. Deleted `enter_poll_state` and `schedule_poll`. My diff count is -16, not -15. |
| r1-35 | applied | Each changed ternary selects the same state. | 0 | -3 | Deleted two comments and merged one. |
| r1-36 | applied | The steady-clock operations in `clamped_after` do not throw. | +1 | 0 | `clamped_after` is `noexcept`. |
| r1-37 | applied | The formula gives the same grid points as the old tick update and `on_poll_grid`. | +11 | +1 | New `kPollPeriod` and `next_grid_point` in `stream_session_helpers.hpp`. |

## Conflicts with the reference code

None found. The reference code uses `std::move(x).error()`, and the new code in r1-6, r1-31, and r1-34 follows it.

## Notes for the next audit

1. `stream_session_helpers.hpp`, `clamped_after`: the old aligned layout plus `noexcept` ends at exactly column 100. That layout saves the line that r1-36 added.
2. `stream_session.cpp`, `apply_state`: the new `kWedged` comment repeats the code. The old comment gave the reason: the first poll after the wedge is a fresh sample.
3. `stream_recovery.cpp`, `run_poll`: the `if (!poll_at_)` guard cannot fire, because `run_due_work` calls `run_poll` only when `is_due(poll_at_)` is true. It stays only for the clang-tidy optional analysis.
4. `stream_session.hpp`: the member `open_admission` has the same name as `FrameSource::open_admission`. A name such as `open_epoch` keeps the two apart.
5. `stream_start.cpp`, `fail_start`: the function changes no member, so it can be `const`.
6. Mixed style: `finish_start_sequence`, `correct_profile`, `open_and_start`, `handle_request`, and `get_image` still use `std::move(x.error())`. The reference code uses `std::move(x).error()`.
7. `stream_session.cpp`, `handle_request`: the first comment repeats the `stop_requested()` condition below it.
8. `acquisition_controller.hpp`, `GetImageOptions`: the r1-2 text says "wait", not "the queue wait". A future edit can name the queue again and stay on one line.
