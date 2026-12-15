# Step 6-7 quality harness plan (Pass B: tests)

This harness runs Pass B of the code quality pass over design steps 6 and 7
of the VeniMapping image acquisition design. Pass B covers the 6 controller
test and test-support files. It runs after Pass A
(`docs/architecture/image-acquisition-step-6-7-quality-a/`) finishes and pushes
its last commit to `origin/feat/image-acquisition-step-6-7-quality`.

The pass makes the tests clearer, lowers complexity, removes duplication, and
trims redundant comments. It keeps all 59 `Controller.*` cases, all 22
`ControllerStress.*` cases, all 41 frozen constants (including the 11 timing
constants hoisted in Commit 2b), every assertion property, every frozen fake
and controller contract, deterministic gate-based synchronization, and the
`< 30.0 s` plain controller runtime gate (Q16) intact.

The shared runner code is in
`docs/architecture/image-acquisition-harness/core/`. The shared quality code is
in `docs/architecture/image-acquisition-harness/quality/`. This folder holds
the Pass B configuration (`step.py`, `settings.json`), the prompts, and the dry
run.

## Names

1. Step name: `Step 6-7 quality (Pass B: tests)`.
2. Commit scope: `step6-7-quality-b` for harness records. Code commits use
   `camera`.
3. Trailers: `Step6-7-Quality-B-Stage`, `-Attempt`, `-Tool`, `-Account`, and
   `-Event`.
4. Agent stage variable: `STEP6_7_QUALITY_B_STAGE`.
5. Branch: `feat/image-acquisition-step-6-7-quality`.
6. Worktree:
   `/home/labuser/workspace/projects/venimapping-image-acq-step-6-7-quality`.
7. Run folder:
   `/home/labuser/workspace/projects/venimapping-image-acq-step-6-7-quality-b-run`.

## Commands

Run each command from the root of the quality worktree.

1. Preflight: `PYTHONDONTWRITEBYTECODE=1 python3 docs/architecture/image-acquisition-harness/core/preflight.py docs/architecture/image-acquisition-step-6-7-quality-b`
2. Re-check after Pass A finishes: `PYTHONDONTWRITEBYTECODE=1 python3 docs/architecture/image-acquisition-harness/core/preflight.py docs/architecture/image-acquisition-step-6-7-quality-b --skip-agents`
3. Run: `PYTHONDONTWRITEBYTECODE=1 python3 docs/architecture/image-acquisition-harness/core/run.py docs/architecture/image-acquisition-step-6-7-quality-b`
4. Resume: run the same run command again.
5. Dry run: `PYTHONDONTWRITEBYTECODE=1 python3 docs/architecture/image-acquisition-step-6-7-quality-b/dryrun/dryrun.py <empty folder>`
6. Unit tests: `PYTHONDONTWRITEBYTECODE=1 python3 -m pytest -p no:cacheprovider docs/architecture/image-acquisition-harness/tests`

The run exits 0 when the pass completes and the remote has the last commit. It
exits 2 when it stops for Logan, and 3 when the last push fails. No stage uses
the camera.

## Decisions

1. **Scoped test pass.** Pass B cleans the 6 test and test-support files on top
   of Pass A's end commit. Every check stage verifies the full
   `venimapping_camera` package (all 6 targets, 109 required cases, 5x repeat
   on both controller targets, plain `< 30.0 s` runtime, and TSan + ASan on 81
   cases).
2. **Test layout stays unchanged.** Do not split test files. The three test
   files over 500 lines (`controller_recovery_test.cpp` 730 lines,
   `controller_lifecycle_test.cpp` 565 lines, and
   `acquisition_controller_stress_test.cpp` 1,575 lines) are intentional
   exceptions.
3. **Two rounds and rotation.** Round 1 uses focus `full`. Round 2 uses focus
   `reduction`. No tool audits its own round 1 fixes or static fixes.
4. **Pinned models.** `claude` uses `claude-opus-5-5` (`personal` and `work`).
   `codex` uses `gpt-6.3-astra` (`reasoning_effort = "high"`). `gemini` uses
   `agy` with `gemini-4-neon-xhigh`. All agent timeouts are 3600 s.
5. **Combined sanitizers.** Each round ends with `rN-sanitize` running
   ThreadSanitizer (`detect_deadlocks=1:second_deadlock_stack=1:halt_on_error=1`)
   and AddressSanitizer (`detect_leaks=1:strict_string_checks=1`) under
   `setarch x86_64 -R` on both `test_acquisition_controller` and
   `test_acquisition_controller_stress` (81 cases).
6. **Q7 freezes both fake and controller headers.** Clang AST freezes the
   read-only fake contracts (`fake_frame_source.hpp` and
   `fake_camera_gateway.hpp`) and the read-only controller headers
   (`acquisition_controller.hpp` and `controller_test_access.hpp`), totaling
   213 declarations. `controller_test_support.hpp` stays unfrozen because it is
   in scope.
7. **Multi-file helper-aware Q8.** Measures effective assertion counts across
   all 5 test `.cpp` files and `controller_test_support.{hpp,cpp}` for all 81
   cases, and freezes all 41 constants across 5 files (including the 11 timing
   constants hoisted to file scope in Commit 2b).
8. **Opt-in runtime gate (`Q16`).** `test_acquisition_controller` must finish
   in less than 30.0 s in the plain main run and in all 5 plain repeat runs.
   Stress and sanitizer runtimes are recorded for information only.
9. **Comment reduction target.** At least 35% fewer comment lines across Pass
   B's 6 test files from the run base to the end. Q12 enforces no increase per
   round.
10. **Bounded output-check retry.** `output_retries` is 1 in `settings.json`.
    If an agent stage fails only a record or completeness output check, the
    runner seeds the next attempt with the allowed files from the failed
    attempt and asks the agent to fix only the listed problems. Boundary
    violations still stop the run at once.

| Round | Focus | Audit | Defect fix and fix | Static fixes |
|---|---|---|---|---|
| 1 | `full` | `codex` | `personal` (Claude) | `work` (Claude) |
| 2 | `reduction` | `gemini` | `codex` | `personal` (Claude) |

## Scope

Paths are relative to `src/venimapping_camera/`. All 6 files are in scope in
full (`partial_files = []`):

1. `test/controller_test_support.hpp`
2. `test/controller_test_support.cpp`
3. `test/controller_leases_deadlines_test.cpp`
4. `test/controller_recovery_test.cpp`
5. `test/controller_lifecycle_test.cpp`
6. `test/acquisition_controller_stress_test.cpp`

Read-only in Pass B: all files under `test/fakes/`,
`test/controller_start_sequence_test.cpp`, `test/installed_consumer/*`,
`CMakeLists.txt`, all production files (`include/`, `src/`), `probes/`,
`package.xml`, steps 2 to 4 tests, scripts, and docs.

## Baseline metrics (verified at Commit 3 `96ca110`)

| Group | Files | Lines | Code lines | Comment lines | Comment words | Density | Complexity |
|---|---:|---:|---:|---:|---:|---:|---:|
| Reference (8 gateway files, read-only) | 8 | 1,184 | 958 | 19 | 177 | `0.020` | - |
| Pass B `tests` | 6 | 3,854 | 3,184 | 204 | 2,529 | `0.064` | 220 |

## Checks

| Id | What the runner does | Repairable |
|---|---|---|
| Q1 | Changed files stay within the 6 Pass B test files. | yes |
| Q2 | `colcon build --symlink-install --packages-select venimapping_camera` exits 0. | yes |
| Q3 | Full fresh build has 0 new compiler warnings (`-Wall -Wextra -Wpedantic`). | yes |
| Q4 | `colcon test` exits 0 and all 6 targets keep their 109 baseline cases by name and count. | yes |
| Q5 | All 109 required cases pass and `test_acquisition_controller` holds no case beyond its 59 design cases. | yes |
| Q6 | Both `test_acquisition_controller` and `test_acquisition_controller_stress` pass 5 runs in a row. | yes |
| Q7 | Clang AST freezes `fake_frame_source.hpp`, `fake_camera_gateway.hpp`, `acquisition_controller.hpp`, and `controller_test_access.hpp`. | yes |
| Q8 | All 41 frozen constants keep exact names, types, and values, and none of the 81 cases drops in effective assertion count. | yes |
| Q11 | Zero new `NOLINT`, non-`#pragma once` pragmas, `DISABLED_`, `GTEST_SKIP`, `SKIP_TEST`, `gtest_filter`, or `-Wno-`. | yes |
| Q12 | Comment lines and comment words of `tests` do not grow in the round. | yes |
| Q13 | Total cognitive complexity of `tests` does not rise in the round. | yes |
| Q14 | `check_consumer` and `check_probe` pass. | yes (not on git error) |
| Q15 | `ROS_DOMAIN_ID=42`, `ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST`, and zero `vimbax_camera_node` processes. | no |
| Q16 | Plain `test_acquisition_controller` finishes in less than 30.0 s in the main run and all 5 repeat runs. | yes |
| `tsan` / `asan` | `rN-sanitize`: TSan and ASan pass all 81 controller + stress cases under `setarch x86_64 -R`. | yes (not on fatal runtime start) |
