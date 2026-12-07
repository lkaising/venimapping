# Step 5 quality harness plan (Pass A: production)

This harness runs Pass A of the code quality pass over design step 5 of
the VeniMapping image acquisition design (`AcquisitionController` and its
supporting production files, plus the step 5 block of `CMakeLists.txt`).
Pass B (`docs/architecture/image-acquisition-step-5-quality-b/`) runs
after Pass A finishes and covers the step 5 fakes, the split controller
tests, and the stress test target.

The pass makes the code more readable and trims redundant comments and
code where nothing is lost. It does not change what the code does, except
for a `defect` fix in private code in its own stage and commit. It keeps
the public interface of `acquisition_controller.hpp`, the private test
seam `controller_test_access.hpp`, and all step 5 concurrency invariants
frozen.

The code quality is the purpose of the run. The harness only carries it.
Logan's review of `prompts/audit.md` is the only check on the depth of the
audit before the run. The dry run tests the plumbing, not the depth.

The runner code that all steps share is in
`docs/architecture/image-acquisition-harness/core/`. The code that all
quality steps share is in
`docs/architecture/image-acquisition-harness/quality/`. This folder holds
the Pass A configuration (`step.py`, `settings.json`), the prompts, and
the dry run.

## Names

1. Step name in `RUN.md`, the status text, and the commit subjects:
   `Step 5 quality (Pass A: production)`.
2. Commit scope: `step5-quality-a` for harness records. Code commits use
   the scope `camera`, for example
   `refactor(camera): apply the round 1 quality fixes`.
3. Trailers: `Step5-Quality-A-Stage`, `-Attempt`, `-Tool`, `-Account`,
   and `-Event`.
4. Agent stage variable: `STEP5_QUALITY_A_STAGE`.
5. Branch: `feat/image-acquisition-step-5-quality`.
6. Worktree: `/home/labuser/workspace/projects/venimapping-image-acq-step-5-quality`.
7. Run folder:
   `/home/labuser/workspace/projects/venimapping-image-acq-step-5-quality-a-run`.

## Commands

Run each command from the root of the quality worktree.

1. Preflight: `PYTHONDONTWRITEBYTECODE=1 python3 docs/architecture/image-acquisition-harness/core/preflight.py docs/architecture/image-acquisition-step-5-quality-a`
2. Run: `PYTHONDONTWRITEBYTECODE=1 python3 docs/architecture/image-acquisition-harness/core/run.py docs/architecture/image-acquisition-step-5-quality-a`
3. Resume: the run command again.
4. Dry run: `PYTHONDONTWRITEBYTECODE=1 python3 docs/architecture/image-acquisition-step-5-quality-a/dryrun/dryrun.py <empty folder>`
5. Unit tests: `PYTHONDONTWRITEBYTECODE=1 python3 -m pytest -p no:cacheprovider docs/architecture/image-acquisition-harness/tests`

The run exits with status 0 when the pass is complete and the remote has
the last commit. It exits with 2 when it stops for Logan, and with 3 when
the pass is complete but the last push failed. No stage uses the camera.

## Decisions

1. **Two scoped passes.** Step 5 has 23 C++ files (~6,400 lines) plus
   `CMakeLists.txt`. Splitting into Pass A (12 production files + partial
   `CMakeLists.txt`) and Pass B (4 fakes + 7 test files) keeps each audit
   deep and focused while verifying the full `venimapping_camera` package
   (all 6 targets, 80 cases, 5x repeat on both controller targets, and
   TSan + ASan) on every check stage.
2. **Two rounds per pass.** Round 1 audits with the `full` checklist.
   Round 2 audits with the `reduction` focus (checking every round 1 fix
   first, then auditing only for reduction).
3. **Rotation.** Claude wrote the step 5 refactor, so Pass A starts with
   Gemini auditing. No tool audits its own round 1 fixes or round 1 static
   fixes. Each stage is pinned to its account/tool and waits on quota
   instead of drifting.
4. **Pinned models.** `claude`: `null` (`personal` + `work` accounts);
   `codex`: `gpt-6.2-astra` (`reasoning_effort = "high"`); `gemini`:
   `agy` with `gemini-4-neon-high` (`timeout_s = 3600`).
5. **Combined sanitizers.** Each round ends with `rN-sanitize` running
   both ThreadSanitizer (`detect_deadlocks=1:second_deadlock_stack=1:halt_on_error=1`)
   and AddressSanitizer (`detect_leaks=1:strict_string_checks=1`) under
   `setarch x86_64 -R` on both `test_acquisition_controller` and
   `test_acquisition_controller_stress` (all 52 cases).
6. **Test environment.** `ROS_DOMAIN_ID=42` and
   `ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST` on every build, test, and
   sanitizer stage, with `vimbax_camera_node` guarded before and after.
7. **Baseline statics.** `scripts/tidy.sh check` reports 0 findings and
   `scripts/audit-includes.sh` reports VERIFIED with 0 removable includes
   at `841e7ae`, so `baseline_statics=True` gates both at the run base.
8. **Comment reduction target (`8.6`).** Run target is at least 50% fewer
   comment lines across Pass A's files in scope (baseline production has
   322 comment lines in 1,710 code lines = 0.188 vs reference 0.020;
   `acquisition_controller.hpp` alone has 65 in 88 = 0.739). Public header
   comments shrink to terse one-liners citing design section 8 or 9.
9. **Large-file split rule.** Files over 500 lines get a `split` deferred
   finding, except `src/acquisition_support/stream_session.cpp` (592 lines
   at baseline), which is intentionally over 500 lines after the step 5
   refactor and gets a `split` deferred finding only if a concrete new
   split point would materially reduce complexity.
10. **Out-of-scope consumer and Step 3 clock.**
    `test/installed_consumer/{CMakeLists.txt,main.cpp}` is a standalone
    consumer project (not in `venimapping_camera`'s `compile_commands.json`)
    and is verified mechanically by `check_consumer`.
    `test/fakes/test_clock.{hpp,cpp}` already passed Step 2-3 quality and
    stays out of scope.
11. **Repairs.** Up to 3 fix repairs, 3 static repairs, and 2 sanitize
    repairs per round.

| Round | Focus | Audit | Defect fix and fix | Static fixes |
|---|---|---|---|---|
| 1 | `full` | `gemini` | `work` (Claude) | `personal` (Claude) |
| 2 | `reduction` | `codex` | `gemini` | `work` (Claude) |

## Scope

Paths are relative to `src/venimapping_camera/`:

- **In scope in full (12 production files):**
  1. `include/venimapping_camera/acquisition_controller.hpp`
  2. `src/acquisition_controller.cpp`
  3. `src/acquisition_support/control_block.hpp`
  4. `src/acquisition_support/control_block.cpp`
  5. `src/acquisition_support/stream_session.hpp`
  6. `src/acquisition_support/stream_session.cpp`
  7. `src/acquisition_support/lease_link.hpp`
  8. `src/acquisition_support/lease_link.cpp`
  9. `src/acquisition_support/profile_readback.hpp`
  10. `src/acquisition_support/profile_readback.cpp`
  11. `src/acquisition_support/controller_test_access.hpp`
  12. `src/acquisition_support/stream_formats.hpp`
- **In scope in part (1 file):**
  - `CMakeLists.txt`: ONLY the lines added since `step5_base` (`d2c0c64`),
    which is the `# --- venimapping_camera_acquisition ---` block (lines
    109 to 171 at `841e7ae`). `baseline` writes the exact open lines to
    `output/scope.md`.
- **Out of scope:** all fakes, all test files, `test/installed_consumer/`,
  steps 2 to 4 files, gateway files, `probes/`, `package.xml`, docs, and
  scripts.

## Baseline metrics (verified at `841e7ae`)

| Group | Files | Lines | Code lines | Comment lines | Comment words | Density |
|---|---:|---:|---:|---:|---:|---:|
| Reference (8 gateway files, read-only) | 8 | 1,184 | 958 | 19 | 177 | `0.020` |
| Pass A `production` | 12 | 2,433 | 1,710 | 322 | 3,351 | `0.188` |
| Pass A `cmake` (`CMakeLists.txt` total; partial lines 109–171) | 1 | 187 | 130 | 8 | 81 | `0.062` |

## Stages

The pipeline runs `baseline`, `baseline-tidy`, `baseline-includes`, two
rounds (`r1-*`, `r2-*`), and `report`. Each round runs:

| Stage | Tool | Work | On failure |
|---|---|---|---|
| `rN-audit` | audit account | Audits all 13 files in scope; writes `findings.md` and `findings.json`. Round 2 also gives a verdict on each round 1 applied fix. | Stops if record is invalid. |
| `rN-defect` | fix account | Applies `defect` findings in their own commit (`fix(camera): ...`). Skipped if none. | Stops on out-of-scope write. |
| `rN-defect-verify` | runner | All checks except Q12 and Q13. Skipped if `rN-defect` changed no file. | `rN-fix-repair` and `rN-defect-verify`. |
| `rN-fix` | fix account | Applies or rejects all non-defect findings. Skipped if none. | Stops on out-of-scope write. |
| `rN-check` | runner | Builds and tests, then runs Q1 to Q7 and Q9 to Q15. | `rN-fix-repair` and `rN-check`. |
| `rN-tidy` | runner | Runs `scripts/tidy.sh check`. | Stops if tool does not finish. |
| `rN-includes` | runner | Runs `scripts/audit-includes.sh`. | Stops if tool does not finish. |
| `rN-static` | static account | Fixes clang-tidy and verified include removals. Skipped if 0 findings. | Stops on out-of-scope write. |
| `rN-recheck` | runner | Re-runs all checks after static fixes. | `rN-static-repair` and `rN-recheck`. |
| `rN-tidy-gate` | runner | Re-runs clang-tidy; any finding fails. | `rN-static-repair`, `rN-recheck`, `rN-tidy-gate`. |
| `rN-includes-gate` | runner | Re-runs include audit; any finding fails. | `rN-static-repair`, `rN-recheck`, both gates. |
| `rN-sanitize` | runner | Runs TSan (`detect_deadlocks=1`) and ASan (`detect_leaks=1`) under `setarch x86_64 -R` on `test_acquisition_controller` and `test_acquisition_controller_stress` (52 cases) with Q15 env and driver guard. | `rN-fix-repair`, `rN-check`, both static gates, `rN-sanitize`. |

## Checks

| Id | What the runner does | Source | Repairable |
|---|---|---|---|
| Q1 | Changed files are in the 12 production files or the step 5 hunks of `CMakeLists.txt` (relative to `step5_base`). | Pass A scope rule | yes |
| Q2 | `colcon build --symlink-install --packages-select venimapping_camera` exits 0. | Design step 5 exit check | yes |
| Q3 | Full fresh build has 0 compiler warnings beyond the round base (`-Wall -Wextra -Wpedantic`). | Shared quality rule | yes |
| Q4 | `colcon test` exits 0, all 6 targets keep their 80 baseline cases by exact name and count, and every case passes. | Design step 5 exit check | yes |
| Q5 | All 80 required cases across all 6 targets pass, and `test_acquisition_controller` has no case beyond the 33 design cases. | Design section 11, Step 5 spec | yes |
| Q6 | Both `test_acquisition_controller` and `test_acquisition_controller_stress` pass 5 runs in a row (`repeat/<target>/`). | Step 5 spec | yes |
| Q7 | Clang AST snapshot of `acquisition_controller.hpp` and `controller_test_access.hpp` matches the baseline (including `DESIGN_PRIVATE`: `Feed::Feed`, `AcquisitionController::Impl`, `AcquisitionController::AcquisitionController`). | Design sections 8 & 11 | yes |
| Q9 | Scratch CMake configure build model matches the baseline in all public/interface targets, sources, installs, exports, warning flags, and test registrations. | Shared quality rule | yes |
| Q10 | Section 12 CMake layout rules hold for `venimapping_camera_acquisition`, its links (`gateway_api`, `frame_api`), `PRIVATE src`, and both test targets inside `if(BUILD_TESTING)` with `PRIVATE src`. | Design section 12 (`8.3`) | yes |
| Q11 | Zero new `NOLINT`, non-`#pragma once` pragmas, `DISABLED_`, `GTEST_SKIP`, `SKIP_TEST`, `gtest_filter`, or `-Wno-`. | Step 5 spec rule 4 | yes |
| Q12 | Comment lines and comment words of `production` and `cmake` do not grow in the round. (Round gate: omitted in `rN-defect-verify`.) | Step 2-3 lesson (`8.6`) | yes |
| Q13 | Total cognitive complexity of `production` does not rise in the round (`clang-tidy-20`). (Round gate: omitted in `rN-defect-verify`.) | Step 2-3 lesson | yes |
| Q14 | `check_no_ros`, `check_consumer` (`test/installed_consumer`), `check_header_scope` (no `get_image`/`GetImageOptions` outside comments), `check_export`, `check_grep` (frame API + acquisition production free of `rclcpp`/`sensor_msgs`), and `check_probe`. | Design step 5 exit checks (`8.2`) | yes (not on git error) |
| Q15 | `ROS_DOMAIN_ID=42`, `ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST`, and zero `vimbax_camera_node` processes before and after tests and sanitizer runs. | Step 5 spec rule 5 | no |
| `tsan` / `asan` | `rN-sanitize`: ThreadSanitizer + AddressSanitizer on `test_acquisition_controller` and `test_acquisition_controller_stress` (all 52 cases) under `setarch x86_64 -R`. | Step 5 spec rule 5 (`8.1`) | yes (not on fatal runtime start) |

## Dry run

`dryrun/dryrun.py` pins `SOURCE_COMMIT = "841e7ae"`, builds the `step5_base`
stand-in commit for `CMakeLists.txt` from `"d2c0c64"`, configures fake
`claude`, `codex`, and `gemini` agents (including `gemini` JSON output and
`usage` quota checks), fake `colcon` (multi-source `ament_add_gtest` +
TSan/ASan reports + repeat runs + decoy driver), fake `cmake` for
`installed_consumer` while running real `cmake` for `Q9`/`Q14 no-ros` and
real `clang++-20` for `Q7`. It exercises unit checks, full pass, partial
`CMakeLists.txt` enforcement, defect stage, fix repair, static repair,
sanitize repair (TSan & ASan), skip rules, tool/account rotation including
Gemini, quota waits, exhaust, flaky repeats, driver guard, resume, and
report generation.
