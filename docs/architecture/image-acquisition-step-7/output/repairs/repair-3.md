# Repair 3: tidy-1

## Root cause

Stage `tidy-1` failed because `scripts/tidy.sh check` reported 3 `clang-tidy-20` findings in 2 step 7 files.
The report in `docs/architecture/image-acquisition-step-7/output/tidy/tidy-1-a1/report.txt`, lines 37 to 42 and 59 to 62, shows these findings:

```text
/home/labuser/workspace/projects/venimapping-image-acq-step-7/src/venimapping_camera/src/acquisition_support/stream_session.cpp:368:28: warning: unchecked access to optional value [bugprone-unchecked-optional-access]
  368 |   poll_at_ = on_poll_grid(*poll_at_, SteadyClock::now());
      |                            ^
/home/labuser/workspace/projects/venimapping-image-acq-step-7/src/venimapping_camera/src/acquisition_support/stream_session.cpp:423:25: warning: unchecked access to optional value [bugprone-unchecked-optional-access]
  423 |       enter_poll_state(*first.error().error);
      |                         ^
/home/labuser/workspace/projects/venimapping-image-acq-step-7/src/venimapping_camera/test/acquisition_controller_stress_test.cpp:1102:5: warning: variable 'watcher' of type 'std::jthread' can be declared 'const' [misc-const-correctness]
 1102 |     std::jthread watcher{watch_status, std::ref(round)};
      |     ^
      |                  const 
```

The command log in `docs/architecture/image-acquisition-step-7/output/tidy/tidy-1-a1/commands.log`, lines 9 to 16, records 2 `bugprone-unchecked-optional-access` findings and 1 `misc-const-correctness` finding.

Each finding has a local cause:

1. `StreamSession::run_poll()` dereferences `*poll_at_` on line 368 without a local check on `poll_at_`. Only its caller `StreamSession::run_due_work()` checked `poll_at_`, and the analyzer checks each function on its own.
2. `StreamSession::run_reconnect()` calls `first.error().error` in the `if` test on line 422 and calls `first.error().error` again on line 423. The analyzer does not link two separate `first.error()` calls on `std::expected` to the same checked `std::optional<Error>`.
3. `run_chaos_round()` declares `std::jthread watcher` without `const` on line 1102. The scope never mutates `watcher`, and its destructor runs on a `const` object.

## Changed files

1. `src/venimapping_camera/src/acquisition_support/stream_session.cpp`:
   In `StreamSession::run_poll()`, line 364 now checks `control_->stop_requested() || !poll_at_` before returning.
   This local check proves that `poll_at_` holds a value before line 368 reads `*poll_at_`.
   In `StreamSession::run_reconnect()`, line 422 now binds `const StartFailure& failure = first.error()` once, checks `failure.error`, and passes `*failure.error` to `enter_poll_state()`.
   `StreamSession::finish_recovery_start()`, lines 484 to 492, uses the same local reference pattern with zero findings.
2. `src/venimapping_camera/test/acquisition_controller_stress_test.cpp`:
   In `run_chaos_round()`, line 1102 now declares `const std::jthread watcher{watch_status, std::ref(round)}`.
   `ControllerStress.CreatedConcurrentShutdown`, line 434, uses the same `const std::jthread` declaration with zero findings.

Neither edit changes `#include` directives, gateway call order, poll timing, or `StreamSession` mutex-free worker ownership.

## Action for Logan

This repair changes 2 allowed files, so Logan needs to take no action.

## Design questions and conflicts

This repair found no design question or conflict.
Both edited files keep all design-specified names, states, poll rules, and chaos assertions unchanged.
