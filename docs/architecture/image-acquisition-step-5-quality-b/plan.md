# Step 5 quality harness plan (Pass B: fakes and tests)

This harness runs Pass B of the code quality pass over design step 5 of
the VeniMapping image acquisition design: the 4 step 5 fake files and the
7 split controller test, test-support, and stress test files. Pass B runs
after Pass A (`docs/architecture/image-acquisition-step-5-quality-a/`) has
finished and been reviewed on `feat/image-acquisition-step-5-quality`.

The pass improves readability, lowers complexity, removes duplication, and
trims redundant comments in the fakes and tests while keeping every frozen
Step 5–7 fake contract, every case name (all 33 `Controller.*` and all 19
`ControllerStress.*`), every frozen test constant, every assertion
property, and deterministic gate-based synchronization intact.

The code quality is the purpose of the run. The harness only carries it.
Logan's review of `prompts/audit.md` is the only check on the depth of the
audit before the run. The dry run tests the plumbing, not the depth.

The runner code that all steps share is in
`docs/architecture/image-acquisition-harness/core/`. The code that all
quality steps share is in
`docs/architecture/image-acquisition-harness/quality/`. This folder holds
the Pass B configuration (`step.py`, `settings.json`), the prompts, and
the dry run.

## Names

1. Step name in `RUN.md`, the status text, and the commit subjects:
   `Step 5 quality (Pass B: fakes and tests)`.
2. Commit scope: `step5-quality-b` for harness records. Code commits use
   the scope `camera`, for example
   `refactor(camera): apply the round 1 quality fixes`.
3. Trailers: `Step5-Quality-B-Stage`, `-Attempt`, `-Tool`, `-Account`,
   and `-Event`.
4. Agent stage variable: `STEP5_QUALITY_B_STAGE`.
5. Branch: `feat/image-acquisition-step-5-quality`.
6. Worktree: `/home/labuser/workspace/projects/venimapping-image-acq-step-5-quality`.
7. Run folder:
   `/home/labuser/workspace/projects/venimapping-image-acq-step-5-quality-b-run`.

## Commands

Run each command from the root of the quality worktree.

1. Preflight: `PYTHONDONTWRITEBYTECODE=1 python3 docs/architecture/image-acquisition-harness/core/preflight.py docs/architecture/image-acquisition-step-5-quality-b`
2. Re-check after Pass A finishes: `PYTHONDONTWRITEBYTECODE=1 python3 docs/architecture/image-acquisition-harness/core/preflight.py docs/architecture/image-acquisition-step-5-quality-b --skip-agents`
3. Run: `PYTHONDONTWRITEBYTECODE=1 python3 docs/architecture/image-acquisition-harness/core/run.py docs/architecture/image-acquisition-step-5-quality-b`
4. Resume: the run command again.
5. Dry run: `PYTHONDONTWRITEBYTECODE=1 python3 docs/architecture/image-acquisition-step-5-quality-b/dryrun/dryrun.py <empty folder>`
6. Unit tests: `PYTHONDONTWRITEBYTECODE=1 python3 -m pytest -p no:cacheprovider docs/architecture/image-acquisition-harness/tests`

The run exits with status 0 when the pass is complete and the remote has
the last commit. It exits with 2 when it stops for Logan, and with 3 when
the pass is complete but the last push failed. No stage uses the camera.

## Decisions

1. **Two scoped passes.** Pass B cleans the 4 step 5 fake files and 7
   test/support files on top of Pass A's end commit, while verifying the
   full `venimapping_camera` package (all 6 targets, 80 cases, 5x repeat
   on both controller targets, and TSan + ASan) on every check stage.
2. **Two rounds.** Round 1 audits with the `full` checklist; Round 2
   audits with the `reduction` focus (checking every round 1 fix first,
   then auditing only for reduction).
3. **Rotation.** Claude wrote the step 5 refactor, so Pass B starts with
   Codex auditing. No tool audits its own round 1 fixes or round 1 static
   fixes.
4. **Pinned models.** `claude`: `null` (`personal` + `work` accounts);
   `codex`: `gpt-6.2-astra` (`reasoning_effort = "high"`); `gemini`:
   `agy` with `gemini-4-neon-high` (`timeout_s = 3600`).
5. **Combined sanitizers.** Each round ends with `rN-sanitize` running
   both ThreadSanitizer (`detect_deadlocks=1:second_deadlock_stack=1:halt_on_error=1`)
   and AddressSanitizer (`detect_leaks=1:strict_string_checks=1`) under
   `setarch x86_64 -R` on both `test_acquisition_controller` and
   `test_acquisition_controller_stress` (all 52 cases).
6. **Dict Q7 interface rules for fakes.** Freezes all public fake
   contracts in `fake_frame_source.hpp` and `fake_camera_gateway.hpp`
   (including `FakeStreamState` and `GatewayMethod` enumerators and the 5
   error constants) for Steps 6 and 7 while leaving private members and
   internal template helpers (`SubscriptionHooks`, `kScriptable`,
   `report_scripted_type`, `scripted_value`, `not_modeled`) free to
   refactor.
7. **Multi-file helper-aware Q8 (`8.4`).** Measures effective assertion
   counts across all 5 test `.cpp` files and shared
   `controller_test_support.{hpp,cpp}` with call multiplicity, and freezes
   all 13 constants across 3 files via per-file clang constant probes.
   `build_model = False` (since `CMakeLists.txt` is out of scope), while
   `Q8` and `Q13` still get `compile_commands.json` from `configured(ctx)`
   and preflight runs `strength_item`.
8. **Comment reduction target (`8.6`).** Run target is at least 35% fewer
   comment lines across `fakes` (baseline 0.086) and `tests` (baseline
   0.085).
9. **Large-file split rule.** Files over 500 lines get a `split` deferred
   finding, except `test/fakes/fake_camera_gateway.cpp` (553 lines),
   `test/controller_lifecycle_test.cpp` (530 lines), and
   `test/acquisition_controller_stress_test.cpp` (1,082 lines), which are
   intentionally over 500 lines after the step 5 refactor and get a `split`
   deferred finding only if a concrete new split point would materially
   reduce complexity.
10. **Out of scope.** Production files (`include/`, `src/`),
    `CMakeLists.txt`, `test/fakes/test_clock.{hpp,cpp}` (Step 3), and
    `test/installed_consumer/*` (verified mechanically by `check_consumer`).
11. **Repairs.** Up to 3 fix repairs, 3 static repairs, and 2 sanitize
    repairs per round.

| Round | Focus | Audit | Defect fix and fix | Static fixes |
|---|---|---|---|---|
| 1 | `full` | `codex` | `personal` (Claude) | `work` (Claude) |
| 2 | `reduction` | `gemini` | `codex` | `personal` (Claude) |

## Scope

Paths are relative to `src/venimapping_camera/` (11 files, all in scope in
full, `partial_files = []`):

- **Fakes (4 files):**
  1. `test/fakes/fake_camera_gateway.hpp`
  2. `test/fakes/fake_camera_gateway.cpp`
  3. `test/fakes/fake_frame_source.hpp`
  4. `test/fakes/fake_frame_source.cpp`
- **Tests (7 files):**
  5. `test/controller_test_support.hpp`
  6. `test/controller_test_support.cpp`
  7. `test/controller_start_sequence_test.cpp`
  8. `test/controller_leases_deadlines_test.cpp`
  9. `test/controller_recovery_test.cpp`
  10. `test/controller_lifecycle_test.cpp`
  11. `test/acquisition_controller_stress_test.cpp`

## Baseline metrics (verified at `841e7ae`)

| Group | Files | Lines | Code lines | Comment lines | Comment words | Density |
|---|---:|---:|---:|---:|---:|---:|
| Reference (8 gateway files, read-only) | 8 | 1,184 | 958 | 19 | 177 | `0.020` |
| Pass B `fakes` | 4 | 1,368 | 1,095 | 94 | 999 | `0.086` |
| Pass B `tests` | 7 | 2,596 | 2,060 | 175 | 1,954 | `0.085` |

## Stages

The pipeline runs `baseline`, `baseline-tidy`, `baseline-includes`, two
rounds (`r1-*`, `r2-*`), and `report`. Each round runs `audit`, `defect`,
`defect-verify`, `fix`, `check`, `tidy`, `includes`, `static`, `recheck`,
`tidy-gate`, `includes-gate`, and `sanitize` (TSan + ASan under
`setarch x86_64 -R` on both `test_acquisition_controller` and
`test_acquisition_controller_stress`).

## Checks

| Id | What the runner does | Source | Repairable |
|---|---|---|---|
| Q1 | Changed files are in Pass B's 11 files in scope. | Pass B scope rule | yes |
| Q2 | `colcon build --symlink-install --packages-select venimapping_camera` exits 0. | Design step 5 exit check | yes |
| Q3 | Full fresh build has 0 compiler warnings beyond the round base (`-Wall -Wextra -Wpedantic`). | Shared quality rule | yes |
| Q4 | `colcon test` exits 0, all 6 targets keep their 80 baseline cases by exact name and count, and every case passes. | Design step 5 exit check | yes |
| Q5 | All 80 required cases across all 6 targets pass, and `test_acquisition_controller` has no case beyond the 33 design cases. | Design section 11, Step 5 spec | yes |
| Q6 | Both `test_acquisition_controller` and `test_acquisition_controller_stress` pass 5 runs in a row (`repeat/<target>/`). | Step 5 spec | yes |
| Q7 | Clang AST snapshot freezes the Step 5–7 fake contracts in `fake_frame_source.hpp` and `fake_camera_gateway.hpp` (leaving private members and internal template helpers free to refactor). | Design section 11 (`8.2`) | yes |
| Q8 | Multi-file helper-aware test strength: all 13 frozen constants keep exact names, types, and values across 3 files, and none of the 52 `Controller.*` / `ControllerStress.*` cases drops in effective assertion count across all 5 test `.cpp` files + `controller_test_support.{hpp,cpp}`. | Step 5 spec (`8.4`) | yes |
| Q11 | Zero new `NOLINT`, non-`#pragma once` pragmas, `DISABLED_`, `GTEST_SKIP`, `SKIP_TEST`, `gtest_filter`, or `-Wno-`. | Step 5 spec rule 4 | yes |
| Q12 | Comment lines and comment words of `fakes` and `tests` do not grow in the round. (Round gate: omitted in `rN-defect-verify`.) | Step 2-3 lesson (`8.6`) | yes |
| Q13 | Total cognitive complexity of `fakes` and `tests` does not rise in the round (`clang-tidy-20`). (Round gate: omitted in `rN-defect-verify`.) | Step 2-3 lesson | yes |
| Q14 | `check_consumer` (`test/installed_consumer`) and `check_probe` (`probes/camera_gateway_probe.cpp` unchanged and probe installed). | Design step 5 exit checks | yes (not on git error) |
| Q15 | `ROS_DOMAIN_ID=42`, `ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST`, and zero `vimbax_camera_node` processes before and after tests and sanitizer runs. | Step 5 spec rule 5 | no |
| `tsan` / `asan` | `rN-sanitize`: ThreadSanitizer + AddressSanitizer on `test_acquisition_controller` and `test_acquisition_controller_stress` (all 52 cases) under `setarch x86_64 -R`. | Step 5 spec rule 5 (`8.1`) | yes (not on fatal runtime start) |

## Dry run

`dryrun/dryrun.py` pins `SOURCE_COMMIT = "841e7ae"`, runs real `clang++-20`
for Q7 (fake contracts, including `FakeStreamState` and `GatewayMethod`
enumerators) and Q8 (multi-file helper-aware assertion counts and 13
frozen constant probes via real `cmake` `compile_commands.json`), and
configures fake `claude`, `codex`, and `gemini` agents (including `gemini`
JSON output and `usage` quota checks), fake `colcon`, fake `cmake` for
`installed_consumer`, fake `clang-tidy` / `audit-includes`, and fake
complexity. It exercises unit checks, full pass, scope isolation (rejecting
production / `CMakeLists.txt` / `test_clock` edits), fake contract failure,
Q8 constant + helper-aware assertion failure, defect stage, static repair,
sanitize repair (TSan & ASan), skip rules, tool/account rotation including
Gemini, quota waits, build repair, flaky repeat, driver guard, resume, and
report generation.
