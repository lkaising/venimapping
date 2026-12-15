# Step 6-7 quality harness plan (Pass A: production)

This harness runs Pass A of the code quality pass over design steps 6 and 7
of the VeniMapping image acquisition design. Pass A covers the 9 production
controller files, including the mechanical 3-way split of `StreamSession` and
the shared helper header `stream_session_helpers.hpp`. Pass B
(`docs/architecture/image-acquisition-step-6-7-quality-b/`) runs after Pass A
finishes and covers the 6 test and test-support files.

The pass makes the code more readable and trims redundant comments and code
where nothing is lost. It does not change what the code does, except for a
`defect` fix in private code in its own stage and commit. It keeps the public
interface of `acquisition_controller.hpp`, the private test seam
`controller_test_access.hpp`, all concurrency invariants, the 500-line file
ceiling (Q17), and the `< 30.0 s` plain controller runtime gate (Q16) intact.

The shared runner code is in
`docs/architecture/image-acquisition-harness/core/`. The shared quality code
is in `docs/architecture/image-acquisition-harness/quality/`. This folder
holds the Pass A configuration (`step.py`, `settings.json`), the prompts, the
mechanical split proof script (`verify_stream_session_split.py`), and the dry
run.

## Names

1. Step name: `Step 6-7 quality (Pass A: production)`.
2. Commit scope: `step6-7-quality-a` for harness records. Code commits use
   `camera`.
3. Trailers: `Step6-7-Quality-A-Stage`, `-Attempt`, `-Tool`, `-Account`, and
   `-Event`.
4. Agent stage variable: `STEP6_7_QUALITY_A_STAGE`.
5. Branch: `feat/image-acquisition-step-6-7-quality`.
6. Worktree:
   `/home/labuser/workspace/projects/venimapping-image-acq-step-6-7-quality`.
7. Run folder:
   `/home/labuser/workspace/projects/venimapping-image-acq-step-6-7-quality-a-run`.

## Commands

Run each command from the root of the quality worktree.

1. Preflight: `PYTHONDONTWRITEBYTECODE=1 python3 docs/architecture/image-acquisition-harness/core/preflight.py docs/architecture/image-acquisition-step-6-7-quality-a`
2. Run: `PYTHONDONTWRITEBYTECODE=1 python3 docs/architecture/image-acquisition-harness/core/run.py docs/architecture/image-acquisition-step-6-7-quality-a`
3. Resume: run the same run command again.
4. Dry run: `PYTHONDONTWRITEBYTECODE=1 python3 docs/architecture/image-acquisition-step-6-7-quality-a/dryrun/dryrun.py <empty folder>`
5. Unit tests: `PYTHONDONTWRITEBYTECODE=1 python3 -m pytest -p no:cacheprovider docs/architecture/image-acquisition-harness/tests`
6. Mechanical split proof: `python3 docs/architecture/image-acquisition-step-6-7-quality-a/verify_stream_session_split.py --before e48414c --after 96ca110 --check-citations`

The run exits 0 when the pass completes and the remote has the last commit.
It exits 2 when it stops for Logan, and 3 when the last push fails. No stage
uses the camera.

## Decisions

1. **Two scoped passes.** Pass A cleans the 9 production files touched by
   steps 6 and 7. Pass B cleans the 6 test and test-support files after Pass
   A finishes. Every check stage still verifies the full `venimapping_camera`
   package (all 6 targets, 109 required cases, 5x repeat on both controller
   targets, plain `< 30.0 s` runtime, and TSan + ASan on 81 cases).
2. **Mechanical 3-way split before quality.** `StreamSession` moved cleanly
   into `stream_session.cpp`, `stream_start.cpp`, `stream_recovery.cpp`, and
   `stream_session_helpers.hpp` in Commit 3 (`96ca110`) with
   `stream_session.hpp` untouched. Every file sits below 500 lines, and Q17
   enforces `<= 500` lines across all 9 Pass A files on every check stage.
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
6. **Opt-in runtime gate (`Q16`).** `test_acquisition_controller` must finish
   in less than 30.0 s in the plain main run and in all 5 plain repeat runs.
   Stress and sanitizer runtimes are recorded for information only.
7. **Comment reduction target.** At least 35% fewer comment lines across Pass
   A's 9 production files from the run base to the end. Q12 enforces no
   increase per round.
8. **Complexity candidates.** Five in-scope functions have cognitive
   complexity 10 or more (`validate` 13, `StreamSession::run_due_work` 13,
   `StreamSession::serve` 12, `take_fresh` 11, `StreamSession::run_poll` 10).
   The audit lists them as candidates, not required targets. Any change to
   `serve` or `run_due_work` must keep every concurrency invariant.
9. **Bounded output-check retry.** `output_retries` is 1 in `settings.json`.
   If an agent stage fails only a record or completeness output check, the
   runner seeds the next attempt with the allowed files from the failed attempt
   and asks the agent to fix only the listed problems. Boundary violations
   still stop the run at once.

| Round | Focus | Audit | Defect fix and fix | Static fixes |
|---|---|---|---|---|
| 1 | `full` | `gemini` | `work` (Claude) | `personal` (Claude) |
| 2 | `reduction` | `codex` | `gemini` | `work` (Claude) |

## Scope

Paths are relative to `src/venimapping_camera/`. All 9 files are in scope in
full (`partial_files = []`):

1. `include/venimapping_camera/acquisition_controller.hpp`
2. `src/acquisition_controller.cpp`
3. `src/acquisition_support/lease_link.hpp`
4. `src/acquisition_support/lease_link.cpp`
5. `src/acquisition_support/stream_session.hpp`
6. `src/acquisition_support/stream_session.cpp`
7. `src/acquisition_support/stream_start.cpp`
8. `src/acquisition_support/stream_recovery.cpp`
9. `src/acquisition_support/stream_session_helpers.hpp`

Read-only in Pass A: `control_block.{hpp,cpp}`, `profile_readback.{hpp,cpp}`
(`write_corrections` stays parked), `controller_test_access.hpp`,
`stream_formats.hpp`, `CMakeLists.txt`, all fakes and tests,
`test/installed_consumer/`, `probes/`, `package.xml`, steps 2 to 4 files,
scripts, and docs.

## Baseline metrics (verified at Commit 3 `96ca110`)

| Group | Files | Lines | Code lines | Comment lines | Comment words | Density | Complexity |
|---|---:|---:|---:|---:|---:|---:|---:|
| Reference (8 gateway files, read-only) | 8 | 1,184 | 958 | 19 | 177 | `0.020` | - |
| Pass A `production` | 9 | 1,875 | 1,461 | 116 | 1,406 | `0.079` | 208 |

## Checks

| Id | What the runner does | Repairable |
|---|---|---|
| Q1 | Changed files stay within the 9 Pass A production files. | yes |
| Q2 | `colcon build --symlink-install --packages-select venimapping_camera` exits 0. | yes |
| Q3 | Full fresh build has 0 new compiler warnings (`-Wall -Wextra -Wpedantic`). | yes |
| Q4 | `colcon test` exits 0 and all 6 targets keep their 109 baseline cases by name and count. | yes |
| Q5 | All 109 required cases pass and `test_acquisition_controller` holds no case beyond its 59 design cases. | yes |
| Q6 | Both `test_acquisition_controller` and `test_acquisition_controller_stress` pass 5 runs in a row. | yes |
| Q7 | Clang AST snapshot of `acquisition_controller.hpp` (including `GetImageOptions` and `get_image`) and `controller_test_access.hpp` matches the run base. | yes |
| Q9 | Scratch CMake configure build model matches the run base. | yes |
| Q10 | Design section 12 CMake layout rules hold for `venimapping_camera_acquisition` and both test targets. | yes |
| Q11 | Zero new `NOLINT`, non-`#pragma once` pragmas, `DISABLED_`, `GTEST_SKIP`, `SKIP_TEST`, `gtest_filter`, or `-Wno-`. | yes |
| Q12 | Comment lines and comment words of `production` do not grow in the round. | yes |
| Q13 | Total cognitive complexity of `production` does not rise in the round. | yes |
| Q14 | `check_no_ros`, `check_consumer`, `check_export`, `check_grep`, and `check_probe` pass. | yes (not on git error) |
| Q15 | `ROS_DOMAIN_ID=42`, `ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST`, and zero `vimbax_camera_node` processes. | no |
| Q16 | Plain `test_acquisition_controller` finishes in less than 30.0 s in the main run and all 5 repeat runs. | yes |
| Q17 | Every in-scope Pass A production file has 500 lines or fewer. | yes |
| `tsan` / `asan` | `rN-sanitize`: TSan and ASan pass all 81 controller + stress cases under `setarch x86_64 -R`. | yes (not on fatal runtime start) |
