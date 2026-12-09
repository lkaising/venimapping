# Step 6 harness plan

This harness implements and verifies design step 6 of the image acquisition
design in one run with no person present. The step is "Step 6. Get image" in
section 13 of `docs/architecture/image-acquisition-design.md`. One command
starts the run, and the same command resumes it.

The runner code that the steps share is the harness core in
`docs/architecture/image-acquisition-harness/`. This folder holds the step 6
part: `step.py`, `checks.py`, `report.py`, `settings.json`, the prompts, and
the dry run.

The design is the specification. The harness checks that the step 6 exit check
passes and that the work stays inside the step 6 scope.

## Decisions

Logan made these decisions for step 6.

1. Scope: step 6 may edit 12 files, with no new files. The test fakes under
   `test/fakes/` stay read-only. `CMakeLists.txt` may change only to remove
   the `"33"` count from the `"33 design cases"` comment. Step 7 features stay
   out of scope.
2. Installed consumer: `test/installed_consumer/main.cpp` stays read-only. The
   build stage runs the installed consumer check as a regression guard.
3. Take-loop deadline rule: `get_image` computes `deadline` once at call entry.
   Both take-loop checks use `now >= deadline`. Each `take` call uses
   `std::chrono::ceil<std::chrono::milliseconds>(deadline - now)` so a positive
   sub-millisecond remainder waits at least 1 ms.
4. Repeated runs, sanitizers, and stress coverage: both
   `test_acquisition_controller` (43 exact cases) and
   `test_acquisition_controller_stress` (20 required cases) run 5 times in a
   row and under ThreadSanitizer and AddressSanitizer. `RandomizedChaos` adds
   `get_image` with at most 2 leases total and at most 1 per kind.
   `ControllerStress.GetImageShutdownDestroyRace` tests repeated `get_image`
   races against `shutdown()` and controller destruction.
5. Static gates: `scripts/tidy.sh check` and `scripts/audit-includes.sh` run as
   zero-finding gates before the report, using `core/statics.py`. Repairs are
   allowed up to `max_static_repairs` (3). Any static repair reruns the full
   build, tests, repeated runs, sanitizers, and static gates.
6. Tools and models: Claude runs pinned to `claude-opus-5-5` for implement,
   review, and fix, with a 3600 s implement timeout. Three blind reviewers run
   in sequence: Codex (`gpt-6.2-astra`, reasoning effort `high`), Claude
   (`claude-opus-5-5`), and Gemini (`agy`, `gemini-4-neon-xhigh`). Repairs
   cycle through Claude, Codex, and Gemini.

## Names

1. Step name in `RUN.md`, the status text, and the commit subjects: `Step 6`.
2. Commit scope: `step6`. Code commits use the scope `camera`.
3. Trailers: `Step6-Stage`, `Step6-Attempt`, `Step6-Tool`, `Step6-Account`, and
   `Step6-Event`.
4. Agent stage variable: `STEP6_STAGE`.
5. Branch: `feat/image-acquisition-step-6`.
6. Run folder: `/home/labuser/workspace/projects/venimapping-image-acq-step-6-run`,
   outside the worktree. The runner makes it when it starts. The preflight does
   not make it.

## Commands

Run each command from the worktree root,
`/home/labuser/workspace/projects/venimapping-image-acq-step-6`.

1. Preflight: `python3 docs/architecture/image-acquisition-harness/core/preflight.py docs/architecture/image-acquisition-step-6`
2. Run: `python3 docs/architecture/image-acquisition-harness/core/run.py docs/architecture/image-acquisition-step-6`
3. Resume: run the run command again.
4. Dry run: `PYTHONDONTWRITEBYTECODE=1 python3 docs/architecture/image-acquisition-step-6/dryrun/dryrun.py <empty folder>`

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
| implement | Claude | Implements step 6 in the 12 allowed files with a 3600 s limit |
| build-1 | runner | Checks test env, builds and tests the package, runs 5x repeats, no-ROS, consumer, CMake, header, suppression, and warning checks |
| review-codex | Codex | Reviews the step 6 diff blindly and writes `review-codex.md` and `review-codex.json` (`x` ids) |
| review-claude | Claude | Reviews the same diff blindly and writes `review-claude.md` and `review-claude.json` (`c` ids) |
| review-gemini | Gemini | Reviews the same diff blindly and writes `review-gemini.md` and `review-gemini.json` (`g` ids) |
| fix | Claude | Answers every finding of all three reviews in `fixes.md` and edits files |
| build-2 | runner | Runs the build and repeat checks again on the fixed files |
| sanitize-1 | runner | Runs ThreadSanitizer and AddressSanitizer on both controller targets |
| tidy-1 | runner | Runs `scripts/tidy.sh check` as a zero-finding gate |
| includes-1 | runner | Runs `scripts/audit-includes.sh` in a checkout-free env as a zero-finding gate |
| report | runner | Writes `report.md` from all stage results |

## Tools and accounts

| Kind | Tool | Account |
|---|---|---|
| implement | Claude (`claude-opus-5-5`) | next account in cycle |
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

1. `include/venimapping_camera/acquisition_controller.hpp`
2. `src/acquisition_controller.cpp`
3. `src/acquisition_support/stream_session.hpp`
4. `src/acquisition_support/stream_session.cpp`
5. `src/acquisition_support/lease_link.hpp`
6. `src/acquisition_support/lease_link.cpp`
7. `test/controller_leases_deadlines_test.cpp`
8. `test/controller_lifecycle_test.cpp`
9. `test/controller_test_support.hpp`
10. `test/controller_test_support.cpp`
11. `test/acquisition_controller_stress_test.cpp`
12. `CMakeLists.txt` (only to remove `"33"` from the `"33 design cases"` comment)

Any write outside this list stops the run before import. All files under
`test/fakes/`, `test/installed_consumer/`, `control_block.*`,
`profile_readback.*`, `controller_start_sequence_test.cpp`,
`controller_recovery_test.cpp`, and `package.xml` are read-only.

## Exit checks

| Id | What the harness checks | Repairable |
|---|---|---|
| `test-env` | `ROS_DOMAIN_ID` is a nonzero digit and `ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST`, matching `test_env` | no |
| `build` | `colcon build --packages-select venimapping_camera` exits 0 | yes |
| `test` | `colcon test` exits 0 and `colcon test-result` shows 0 errors and 0 failures | yes |
| `no-driver` | No `vimbax_camera_node` process runs before or after tests | no |
| `controller-cases` | All 43 exact `Controller.*` cases pass in `test_acquisition_controller`, with no extra case | yes |
| `stress-cases` | All 20 required `ControllerStress.*` cases pass in `test_acquisition_controller_stress`, with no failing extra case | yes |
| `chaos-get-image` | `ControllerStress.RandomizedChaos` (or a helper reachable from it) calls `get_image` | yes |
| `earlier-cases` | All 28 cases of steps 2 to 4 pass | yes |
| `repeat` | Both `test_acquisition_controller` and `test_acquisition_controller_stress` pass 5 runs in a row | yes, not on a driver |
| `no-ros` | Configure-time check runs, `LINK_LIBRARIES` has no `rclcpp`, compile commands have no ROS include path | yes, not on a missing tool |
| `consumer` | `test/installed_consumer` configures and builds against `install/setup.bash` with no undefined symbol | yes, not on a missing tool |
| `cmake` | `CMakeLists.txt` is unchanged or only removes `"33"` from the `"33 design cases"` comment | yes, not on a git error |
| `header-scope` | `acquisition_controller.hpp` declares `struct GetImageOptions` and `get_image(` outside comments | yes |
| `suppression` | None of the 12 writable files contains `NOLINT`, warning pragmas, `DISABLED_`, or `GTEST_SKIP` | yes |
| `warnings` | Zero new compiler warnings above the run base | yes |
| `tsan` | All 63 cases across both controller targets pass under ThreadSanitizer (`setarch x86_64 -R`, `TSAN_OPTIONS`) with no report | yes, not if it cannot start |
| `asan` | All 63 cases across both controller targets pass under AddressSanitizer (`setarch x86_64 -R`, `ASAN_OPTIONS`) with no report | yes, not if it cannot start |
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
from commit `156f9de` with fake `claude`, `codex`, `gemini` (`agy`), `colcon`,
`cmake`, `tidy`, and `includes` tools. It verifies unit checks, the 12-stage
success path, all 3 blind reviewers, multi-target repeats and sanitizers,
static-gate repair cascades back through `build` and `sanitize`, 3-tool repair
cycling, quota handling (including Gemini `usage`), CMake single-comment
enforcement, forbidden edits, and non-repairable stops.
