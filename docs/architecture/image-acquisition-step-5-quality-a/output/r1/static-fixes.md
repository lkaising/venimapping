# Round 1 static fixes

The runner reports are `output/r1/tidy-findings.md` (4 clang-tidy findings) and
`output/r1/include-findings.md` (no findings). This stage fixes all 4 clang-tidy findings. It
adds no `NOLINT`, no pragma, and no comment. It changes no file outside the 2 flagged files and
their private headers.

## Include removals

| File | Line | Finding | Change |
|---|---|---|---|
| None | None | The include audit reported no findings. | No change. |

## clang-tidy findings

| File | Line | Finding | Change |
|---|---|---|---|
| `src/acquisition_support/control_block.cpp` | 66 | `bugprone-unchecked-optional-access` on `init_result_->has_value()` | Replaced `std::optional<Expected<void>> init_result_` with `bool init_recorded_` and `std::optional<Error> init_error_` in `control_block.hpp`. `await_init()` waits on `init_recorded_` and tests `if (init_error_)`. |
| `src/acquisition_support/control_block.cpp` | 67 | `bugprone-unchecked-optional-access` on `init_result_->error()` | Same change. The copy reads `*init_error_` inside the `if (init_error_)` branch, so the access is checked. |
| `src/acquisition_support/stream_session.cpp` | 143 | `bugprone-unused-return-value` on `static_cast<void>(run_reconciliation_stop())` | `run_reconciliation_stop()` now returns `std::optional<Error>`, the error of the stop or `std::nullopt`. The call is a plain statement without the cast. |
| `src/acquisition_support/stream_session.cpp` | 153 | `bugprone-unused-return-value` on `static_cast<void>(run_reconciliation_stop())` | Same change. |

## Reasons for the changes

1. clang-tidy 20 cannot see that the predicate of `lifecycle_changed_.wait()` checks
   `init_result_`. The run base used a `while` loop, which clang-tidy understood. That loop adds
   1 to the cognitive complexity and 2 lines. The flag and the optional error keep the
   complexity the same and add 1 line.
2. `record_init_result()` sets `init_recorded_` and `init_error_` in the same section under
   `mutex_` that closes the queue. `init_error_` never changes after that. The copy in
   `await_init()` occurs before `stop_wait_locked()` releases `mutex_`, as before.
3. `bugprone-unused-return-value` checks each `std::expected` result by default, and a cast
   to `void` does not satisfy it. `std::optional<Error>` is not a checked type. Two of the 3
   callers ignore the result, so the declaration drops `[[nodiscard]]`. The reference header
   `vimbax_camera_gateway.hpp` puts `[[nodiscard]]` on results that each caller must read.
4. `recover_from_stream_failure()` now reads `if (const auto stop_error = run_reconciliation_stop())`
   and passes `stop_error` to `stream_wedged_error()`, which takes `const std::optional<Error>&`.
   The kWedged state, the `record_reconciliation()` call, and `stop_confirmed_` do not change.

## Invariants

1. `ControlBlock` keeps 1 mutex and 2 condition variables. No new lock and no new wait.
2. In `kWedged`, shutdown still makes exactly 1 `stream_stop()` call and keeps `last_error`.
3. `acquisition_controller.hpp` and `controller_test_access.hpp` do not change.

## Findings not fixed

None.
