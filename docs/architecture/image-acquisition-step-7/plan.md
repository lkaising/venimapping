# Step 7 harness plan

This harness implements and verifies design step 7 of the image acquisition
design in one run with no person present. The step is "Step 7. Silence, outage,
and wedge recovery" in section 13 of
`docs/architecture/image-acquisition-design.md`. One command starts the run, and
the same command resumes it.

The runner code that the steps share is the harness core in
`docs/architecture/image-acquisition-harness/`. This folder holds the step 7
part: `step.py`, `checks.py`, `report.py`, `settings.json`, the prompts, and
the dry run.

The design is the specification. The harness checks that the step 7 exit check
passes and that the work stays inside the step 7 scope.

## Decisions

Logan made these decisions for step 7.

1. Scope: step 7 may edit up to 12 files under `src/venimapping_camera/` (11
   existing files plus optional `src/acquisition_support/stream_recovery.cpp`).
   `acquisition_controller.hpp` allows comment-only edits, enforced with zero
   non-comment diff. `CMakeLists.txt` may change only to add optional
   `src/acquisition_support/stream_recovery.cpp` to
   `venimapping_camera_acquisition`. `StreamSession` stays worker-only and
   mutex-free. All fakes under `test/fakes/` and `test/installed_consumer/` stay
   read-only.
2. Step 5 and step 6 test adjustments: three existing cases adjust for the live
   250 ms silence threshold, each with a one-line comment stating the reason.
   `FrameAfterDeadlineRejected` and `FeedCloseThenDestroy` use a local 5 Hz
   `Rig` and call `gateway.set_float("AcquisitionFrameRate", 5.0)` before
   `start()` so no corrective write or `stream_stop` appears. `ExpiredInQueue`
   injects one frame in `on_stream_start`.
3. State-machine rules and linger: `create` accepts `linger >= 0 ms`, rejects
   negative linger with `kInvalidArgument`, and clamps `now + linger` against
   `steady_clock::time_point::max()`. The worker re-reads `frames_received` at
   worker start, on every entry to `kIdle`, and after confirmed stops in
   `kIdle`. The no-user check runs only in `kIdle`, never in `kWedged`. Silence
   checks run only in `kStreaming` (including linger). Reconnect step 4 stops
   the `connection_status` poll after `open_admission` until step-3 readback
   failure or step-4 match failure. Tick, poll, linger, and fallback use
   absolute deadlines, and releases and requests run before tick work in each
   loop. Silence during linger runs `close_admission`, cancels linger, calls
   `connection_status`, stops only on `true`, and enters `kIdle` unconfirmed
   otherwise.
4. Stress coverage: `test_acquisition_controller_stress` holds 22 required
   cases. `OptionValidation` rejects `-1 ms` and accepts positive linger.
   `RandomizedChaos` adds linger on alternate rounds and `connection_status`
   results to the fault injector, with no frame pauses of 250 ms or more. Two
   new cases are `SilenceThresholdScaling` and `RecoveryLingerShutdownRace`,
   targeting total stress runtime under 20 s in plain builds.
5. Runtime gate and verification: `controller-runtime` enforces `< 30.0 s` on
   `test_acquisition_controller.gtest.xml` in the plain main run and all 5 plain
   repeat runs. Sanitizer runtimes are recorded in the report for information
   only. Prompts forbid shortening design-specified durations or loosening the
   50 ms tolerance to pass the gate. Both controller targets (59 exact design
   cases and 22 required stress cases) run 5x repeats, ThreadSanitizer, and
   AddressSanitizer, plus zero-finding `tidy.sh` and `audit-includes.sh` gates.
6. Tools and timeouts: Claude (`claude-opus-5-5`, rotating `personal` and
   `work`), Codex (`gpt-6.2-astra`, reasoning effort `high`), and Gemini
   (`agy`, `gemini-4-neon-xhigh`). Implement timeout is 5400 s. Review, fix,
   and repair timeouts stay 3600 s. Repairs cycle through Claude, Codex, and
   Gemini with limits 4 (build), 2 (sanitize), and 3 (static).

## Names

1. Step name in `RUN.md`, the status text, and the commit subjects: `Step 7`.
2. Commit scope: `step7`. Code commits use the scope `camera`.
3. Trailers: `Step7-Stage`, `Step7-Attempt`, `Step7-Tool`, `Step7-Account`, and
   `Step7-Event`.
4. Agent stage variable: `STEP7_STAGE`.
5. Branch: `feat/image-acquisition-step-7`.
6. Run folder: `/home/labuser/workspace/projects/venimapping-image-acq-step-7-run`,
   outside the worktree. The runner makes it when it starts. The preflight does
   not make it.

## Commands

Run each command from the worktree root,
`/home/labuser/workspace/projects/venimapping-image-acq-step-7`.

1. Preflight: `python3 docs/architecture/image-acquisition-harness/core/preflight.py docs/architecture/image-acquisition-step-7`
2. Run: `python3 docs/architecture/image-acquisition-harness/core/run.py docs/architecture/image-acquisition-step-7`
3. Resume: run the run command again.
4. Dry run: `PYTHONDONTWRITEBYTECODE=1 python3 docs/architecture/image-acquisition-step-7/dryrun/dryrun.py <empty folder>`

The run exits with status 0 when the step is complete and the remote has the
last commit. It exits with 2 when it stops for Logan, and with 3 when the step
is complete but the last push failed.

No stage uses the camera. The preflight prints `SKIP` for the driver and camera
items and verifies `scripts/tidy.sh check` and `scripts/audit-includes.sh` at
the run base.

## Stages

The pipeline is linear. Each stage starts after the stage before it finishes.

```text
baseline -> implement -> build -> review-codex -> review-claude -> review-gemini -> fix -> build -> sanitize -> tidy -> includes -> report
```

| Stage | Tool | Work |
|---|---|---|
| baseline | runner | Counts compiler warnings of a full `venimapping_camera` build at the run base |
| implement | Claude | Implements step 7 in the 12 allowed files with a 5400 s limit |
| build-1 | runner | Checks test env, builds and tests the package, runs 5x repeats, plain runtime gate, no-ROS, consumer, CMake, header, suppression, and warning checks |
| review-codex | Codex | Reviews the step 7 diff blindly and writes `review-codex.md` and `review-codex.json` (`x` ids) |
| review-claude | Claude | Reviews the same diff blindly and writes `review-claude.md` and `review-claude.json` (`c` ids) |
| review-gemini | Gemini | Reviews the same diff blindly and writes `review-gemini.md` and `review-gemini.json` (`g` ids) |
| fix | Claude | Answers every finding of all three reviews in `fixes.md` and edits files |
| build-2 | runner | Runs the build, repeat, and plain runtime checks again on the fixed files |
| sanitize-1 | runner | Runs ThreadSanitizer and AddressSanitizer on both controller targets and records times for info |
| tidy-1 | runner | Runs `scripts/tidy.sh check` as a zero-finding gate |
| includes-1 | runner | Runs `scripts/audit-includes.sh` in a checkout-free env as a zero-finding gate |
| report | runner | Writes `report.md` from all stage results |

## Tools and accounts

| Kind | Tool | Account |
|---|---|---|
| implement | Claude (`claude-opus-5-5`, 5400 s) | next account in cycle |
| review-codex | Codex (`gpt-6.2-astra`, `high`) | none |
| review-claude | Claude (`claude-opus-5-5`) | next account in cycle |
| review-gemini | Gemini (`gemini-4-neon-xhigh`) | none |
| fix | Claude (`claude-opus-5-5`) | next account in cycle |
| repair | Claude, Codex, Gemini cycle over the run | next account in cycle for a Claude repair |

No Claude kind is pinned to an account. With no repair, `agents.pick_account`
assigns implement to `personal`, `review-claude` to `work`, and `fix` to
`personal`.

Each review is blind. Its prompt names only its own files and forbids opening
any other review file or `fixes.md`.

## File write rules

The implement, repair, and fix tasks may write only these 12 files, plus their
notes in the output folder. Paths are relative to `src/venimapping_camera/`.

1. `include/venimapping_camera/acquisition_controller.hpp` (comment-only edit)
2. `src/acquisition_controller.cpp`
3. `src/acquisition_support/stream_session.hpp`
4. `src/acquisition_support/stream_session.cpp`
5. `src/acquisition_support/stream_recovery.cpp` (optional new file)
6. `CMakeLists.txt` (only adding `src/acquisition_support/stream_recovery.cpp` to `venimapping_camera_acquisition` if created)
7. `test/controller_recovery_test.cpp`
8. `test/controller_leases_deadlines_test.cpp`
9. `test/controller_lifecycle_test.cpp`
10. `test/controller_test_support.hpp`
11. `test/controller_test_support.cpp`
12. `test/acquisition_controller_stress_test.cpp`

Any write outside this list stops the run before import. All files under
`test/fakes/`, `test/installed_consumer/`, `control_block.*`, `lease_link.*`,
`profile_readback.*`, `stream_formats.hpp`, `controller_test_access.hpp`,
`controller_start_sequence_test.cpp`, and `package.xml` are read-only.

## Exit checks

| Id | What the harness checks | Repairable |
|---|---|---|
| `test-env` | `ROS_DOMAIN_ID` is a nonzero digit and `ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST`, matching `test_env` | no |
| `build` | `colcon build --packages-select venimapping_camera` exits 0 | yes |
| `test` | `colcon test` exits 0 and `colcon test-result` shows 0 errors and 0 failures | yes |
| `no-driver` | No `vimbax_camera_node` process runs before or after tests | no |
| `controller-cases` | All 59 exact `Controller.*` cases pass in `test_acquisition_controller`, with no extra case | yes |
| `stress-cases` | All 22 required `ControllerStress.*` cases pass in `test_acquisition_controller_stress`, with no failing extra case | yes |
| `earlier-cases` | All 28 cases of steps 2 to 4 pass | yes |
| `repeat` | Both `test_acquisition_controller` and `test_acquisition_controller_stress` pass 5 runs in a row | yes, not on a driver |
| `controller-runtime` | `test_acquisition_controller.gtest.xml` `time < 30.0 s` in plain main and all 5 plain repeat runs | yes |
| `no-ros` | Configure-time check runs, `LINK_LIBRARIES` has no `rclcpp`, compile commands have no ROS include path | yes, not on a missing tool |
| `consumer` | `test/installed_consumer` configures and builds against `install/setup.bash` with no undefined symbol | yes, not on a missing tool |
| `cmake` | `CMakeLists.txt` is unchanged unless optional `stream_recovery.cpp` was added to `venimapping_camera_acquisition` | yes, not on a git error |
| `header-scope` | `acquisition_controller.hpp` has zero non-comment diff vs the run base | yes, not on a git error |
| `suppression` | None of the 12 writable files contains `NOLINT`, warning pragmas, `DISABLED_`, or `GTEST_SKIP` | yes |
| `warnings` | Zero new compiler warnings above the run base | yes |
| `tsan` | All 81 cases across both controller targets pass under ThreadSanitizer (`setarch x86_64 -R`, `TSAN_OPTIONS`) with no report | yes, not if it cannot start |
| `asan` | All 81 cases across both controller targets pass under AddressSanitizer (`setarch x86_64 -R`, `ASAN_OPTIONS`) with no report | yes, not if it cannot start |
| `clang-tidy` | `scripts/tidy.sh check` finishes with 0 findings | yes, not on tool error |
| `include audit` | `scripts/audit-includes.sh` finishes `VERIFIED` with 0 removable includes | yes, not on tool error |

## Repairs

1. A failed `build` adds `repair` and `build` (`max_build_repairs`: 4).
2. A failed `sanitize` adds `repair`, `build`, and `sanitize` (`max_sanitize_repairs`: 2).
3. A failed `tidy` adds `repair`, `build`, `sanitize`, and `tidy` (`max_static_repairs`: 3, shared `static` counter).
4. A failed `includes` adds `repair`, `build`, `sanitize`, `tidy`, and `includes` (same `static` counter).
5. A repair that changes no file stops the run.
6. Non-repairable failures stop the run with a hint: `test-env`, `no-driver`, missing tools, fatal sanitizer start, or a static tool run that fails to finish.

## Dry run

`dryrun/dryrun.py` tests the real runner in a throwaway repository populated
from commit `75996ec` with fake `claude`, `codex`, `gemini` (`agy`), `colcon`,
`cmake`, `tidy`, and `includes` tools. It verifies unit checks, the 12-stage
success path, all 3 blind reviewers, optional `stream_recovery.cpp` plus CMake
enforcement, comment-only header enforcement, plain `< 30 s` runtime gate
(main and repeat) plus non-gated sanitizer timing, multi-target repeats and
sanitizers, static-gate repair cascades back through `build` and `sanitize`,
3-tool repair cycling, quota handling (including Gemini `usage`), forbidden
edits, and non-repairable stops.
