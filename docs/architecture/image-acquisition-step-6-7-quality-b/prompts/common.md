## Your role

You do one task in the harness that runs Pass B of the code quality pass over
design steps 6 and 7 of the VeniMapping image acquisition design. Pass A
already cleaned the 9 production controller files. Pass B covers only the 6
controller test and test-support files. The design is `{DESIGN}`. Logan wants
higher code quality, lower complexity, and leaner comments in the tests without
weakening a single test case, assertion, timing bound, race loop, or
synchronization gate.

The pass has two goals of equal rank:

1. Readable code.
2. Less code and fewer comments, where nothing is lost.

Removal is a first-rank goal. It is not an afterthought. A change that makes
the code shorter and keeps it as clear is a good change. A change that adds a
line must say what the line buys.

The pass does not change what the tests check. The one exception is a defect
fix in private test helper code, in its own stage. "Defects" in the audit task
gives the rule. The pass keeps every case name, all 41 frozen constants, every
assertion property, deterministic gate-based synchronization, and the
`< 30.0 s` plain controller runtime gate (Q16) intact.

The run has two rounds. Round 1 audits with the full checklist. Round 2 audits
only for reduction. Each round has an audit, a defect fix, a fix, the checks,
clang-tidy, the include audit, the static fixes, and a combined
ThreadSanitizer + AddressSanitizer stage. This is round {round}. Its focus is
{focus}. The accounts of this round are: audit {audit_account}, defect fix and
fix {fix_account}, static fixes {static_account}.

A runner gives you one task at a time. The runner does each build, each test,
each sanitizer run, each clang-tidy run, and each include audit itself.

## The design is the contract

Read these design sections when the task needs them:

1. Section 8, "Control plane": the controller rules that the tests verify.
2. Section 9, "Error vocabulary": the error codes and domains that the tests
   check.
3. Section 11, "Testing": "Test files", "Fakes", and "Tier 1:
   `AcquisitionController`" (all 59 `Controller.*` cases and what each guards
   against).
4. Section 12, "Proposed source tree": "Files".
5. Section 13, steps 5, 6, and 7.

The design is the contract. The code does not restate it.

## Reference code

Logan edited these files by hand until they met his standard. They show what
good code looks like in this project. The first two are the main reference.
Paths are relative to the worktree.

1. `src/venimapping_camera/include/venimapping_camera/vimbax_camera_gateway.hpp`
2. `src/venimapping_camera/src/vimbax_camera_gateway.cpp`
3. `src/venimapping_camera/src/gateway_support/gateway_errors.hpp`
4. `src/venimapping_camera/src/gateway_support/gateway_errors.cpp`
5. `src/venimapping_camera/src/gateway_support/vimbax_response_conversion.hpp`
6. `src/venimapping_camera/src/gateway_support/vimbax_response_conversion.cpp`
7. `src/venimapping_camera/src/gateway_support/vimbax_service_calls.hpp`
8. `src/venimapping_camera/src/gateway_support/vimbax_service_calls.cpp`

The reference code has {reference_comment_lines} comment lines in
{reference_code_lines} code lines. That is {reference_density} comment lines
per code line, or about one comment line in {reference_ratio} code lines. At
Commit 3 (`96ca110`), Pass B `tests` has 204 comment lines in 3,184 code lines
(density 0.064). `{worktree}/{O}/metrics.md` gives the count at the run base
and after each stage. The file banner and `}  // namespace` closers do not
count as comments.

Rules for the reference code:

1. Read the reference files before you read the code in scope. Read each one in
   full.
2. Use them as the model for naming, function size and shape, parameter
   passing, error handling, layout, and how many comments to write and what
   they say. Use the density above as the number for "how many".
3. Copy the patterns, not the code. Do not bring gateway-specific types or
   logic into the tests.
4. The reference files are read-only. They are out of scope.
5. If a checklist item seems to conflict with the reference files, follow the
   reference files. Record the conflict in your output so Logan can see it.
6. A finding or change may cite a reference file as its model. Give the file
   and the function.

## Scope

1. In scope in full (6 files). Paths are relative to `src/venimapping_camera/`:
   1. `test/controller_test_support.hpp`
   2. `test/controller_test_support.cpp`
   3. `test/controller_leases_deadlines_test.cpp`
   4. `test/controller_recovery_test.cpp`
   5. `test/controller_lifecycle_test.cpp`
   6. `test/acquisition_controller_stress_test.cpp`
2. Out of scope (read-only): all files under `test/fakes/`,
   `test/controller_start_sequence_test.cpp`, `test/installed_consumer/*`,
   `CMakeLists.txt`, all production files (`include/`, `src/`), earlier tests,
   `probes/`, `package.xml`, `.clang-tidy`, `.clang-format`, `test/.clang-tidy`,
   `scripts/`, and all docs.
3. Do not create, delete, or merge files. Test file layout stays unchanged.

## Step 6-7 test guardrails (never weaken)

No finding and no fix may weaken any of these rules:

1. **No weakened tests or race loops:** Keep all 59 `Controller.*` names
   verbatim and all 22 `ControllerStress.*` names verbatim. Never lower
   iteration counts, quiet times, or chaos churn durations — including **both
   branches** of `kLifecycleRuns = kSanitizedBuild ? 20 : 3` (the non-sanitized
   Q8 probe evaluates only `3`, so lowering `20` would bypass Q8 and weaken
   sanitizer coverage). Never weaken `EXPECT_`, `ASSERT_`, or `ADD_FAILURE`
   checks. Keep both `static_assert` default checks in
   `controller_leases_deadlines_test.cpp`:
   `static_assert(FeedOptions{}.deadline == std::chrono::milliseconds{5000})`
   and
   `static_assert(GetImageOptions{}.deadline == std::chrono::milliseconds{2000})`.
2. **All 41 frozen constants stay at file scope:** The 41 constants listed
   under Q8 below (including the 11 hoisted timing constants) must stay at file
   scope with their exact names, types, and values because Q8 freezes them. Do
   not move any of them back into a function.
3. **Deterministic synchronization and test safety:** Do not reintroduce blind
   `sleep_for` calls where `Gate`, `queued_requests()`, `on_stream_start()`,
   `on_stream_stop()`, or `wait_for_call_count()` are used. Keep `kWaitLimit * 2`
   on `start_gate` in `DestroyWithPendingRequest`, `std::atomic<bool> exited`
   declared before `Rig` in every `WorkerExitMark` helper, bounded join in
   `~LimitedThread()`, `FakeCameraGateway::bind_to_current_thread()` in
   `bound_init()`, and the `WedgeOnStartTimeout` check that allows unrelated
   250 ms `connection_status` polls while rejecting any stream or feature call.
4. **Plain controller runtime gate (Q16):** Keep plain
   `test_acquisition_controller` under 30.0 s in the main run and in all 5
   plain repeat runs (baseline ~21.3 s).
5. **Helper-aware Q8 assertion rule:** Extracting repeated assertions into a
   same-file or `controller_test_support` helper is allowed when total
   effective assertions per case do not drop and every assertion verifies the
   exact same property.

## Checks

The runner checks each change after each stage that changes code. A failed
check starts a repair on the account of the stage that made the change.

1. Q1, scope: each changed file is one of the 6 Pass B files in scope.
2. Q2, build: the colcon build of `venimapping_camera` succeeds.
3. Q3, warnings: a full build has 0 compiler warnings beyond the round base
   (`-Wall -Wextra -Wpedantic`).
4. Q4, tests: `colcon test` passes. All 6 test targets keep their 109 baseline
   gtest cases with the same names and count. No case is disabled or skipped.
5. Q5, required cases: all 109 required cases across all 6 test targets pass
   (all 59 `Controller.*` and all 22 `ControllerStress.*`), and
   `test_acquisition_controller` has no case beyond those 59.
6. Q6, repeat: both `test_acquisition_controller` and
   `test_acquisition_controller_stress` pass 5 runs in a row.
7. Q7, frozen contracts: a clang AST dump of `fake_frame_source.hpp`,
   `fake_camera_gateway.hpp`, `acquisition_controller.hpp`, and
   `controller_test_access.hpp` matches the run base (all 4 files are read-only
   in Pass B; `controller_test_support.hpp` stays unfrozen).
8. Q8, multi-file helper-aware test strength: all 41 frozen constants stay at
   file scope with their exact names, types, and evaluated values:
   - `controller_test_support.hpp` (5): `kTolerance`, `kWaitLimit`,
     `kFrameWidth`, `kFrameHeight`, `kSlowRateHz`
   - `controller_leases_deadlines_test.cpp` (4): `kFrameAfterDeadlineInject`,
     `kExpiredMatchLastPoll`, `kExpiredMatchQuietTime`, `kStopOutsideBlock`
   - `controller_recovery_test.cpp` (8): `kHeldResults`, `kOutageReport`,
     `kWedgeNextPoll`, `kTwoPollPeriods`, `kLiveWedgeTime`, `kStallQuietTime`,
     `kLingerDuration`, `kLingerImageDelay`
   - `controller_lifecycle_test.cpp` (3): `kLifecycleRuns`, `kDestroyRuns`,
     `kNoStopWindow`
   - `acquisition_controller_stress_test.cpp` (21): `kBlockedCall`,
     `kTakeCloseRuns`, `kCreatedShutdownRuns`, `kDestroyDuringPostRuns`,
     `kCloseOpenRuns`, `kSlowRead`, `kChaosSeed`, `kChaosRounds`,
     `kChaosChurn`, `kChaosRoundLimit`, `kQuietOpenAttempts`,
     `kQuietCallLimit`, `kChaosLinger`, `kImageRaceRuns`, `kImageRaceDeadline`,
     `kSilenceLateMargin`, `kClampedQuietTime`, `kRaceLinger`,
     `kLingerRaceRuns`, `kRaceFramePeriod`, `kRaceStep`
   Across all 5 test `.cpp` files and `controller_test_support.{hpp,cpp}`, none
   of the 81 `Controller.*` + `ControllerStress.*` cases may drop in effective
   assertion count.
9. Q11, suppressions: no new `NOLINT`, no warning pragma, no `DISABLED_` test,
   no `GTEST_SKIP`, no `SKIP_TEST`, no `gtest_filter`, and no `-Wno-`.
10. Q12, comments: the comment lines and comment words of `tests` do not grow
    in the round.
11. Q13, complexity: the total cognitive complexity of `tests` does not rise in
    the round (`clang-tidy-20`).
12. Q14, regressions: `check_consumer` and `check_probe` pass.
13. Q15: `ROS_DOMAIN_ID=42`, `ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST`, and 0
    `vimbax_camera_node` processes. A file change cannot fix this check.
14. Q16, runtime: plain `test_acquisition_controller` finishes in less than
    30.0 s in the main run and in all 5 plain repeat runs.

Q12 and Q13 judge the round as a whole. They do not run after the defect fix.
They run after the fix and after each later stage of the round.

After each round, clang-tidy, the include audit, and `rN-sanitize`
(ThreadSanitizer + AddressSanitizer on both controller targets, 81 cases) run
and must pass cleanly before the next round starts.

The runner cannot prove that a changed assertion checks the same property or
that the sanitized branch of `kLifecycleRuns` stayed at 20. The auditors and
fix agents enforce those rules.

## Rules for the code

1. Follow `.clang-format`. It is based on Google style, with braces on their
   own line for out-of-line function definitions only.
2. Keep each line at 100 columns or less. `.clang-format` does not enforce this
   limit, so check it yourself.
3. Follow the naming rules in `.clang-tidy` and `test/.clang-tidy`. Constants
   use `kCamelCase`.
4. Keep the banner of each file: the `Filename`, `Purpose`, and copyright
   lines. The copyright line is
   `Copyright (C) 2026 Logan Kaising.  All rights reserved.` The two banner
   rule lines end at column 80.
5. The include audit decides which includes stay. The build is GCC only. Do not
   add an include unless the build needs it. Do not add back a removed include.
6. Use C++23 that GCC 13 and its libstdc++ support. Use a newer idiom only
   where it makes the code clearer.
7. Do not add a `NOLINT`, a warning pragma, or a disabled or skipped test.

## Rules for files

1. Write only the files that the header lists as files that you may change and
   as required outputs.
2. Write each file under the output root, at the relative path shown.
3. The runner copied the current version of each listed file to the output
   root. Edit those copies. Do not delete them.
4. Do not change any file in the worktree, the driver source, or any other
   path. The runner checks this after the task and stops the run on a change.
5. Use git only to read: git log, git show, git diff, git grep, and git blame.
   Run them as `git -C <worktree> ...`. Do not run a git command that writes.
6. Do not edit the design. If the code must differ from the design, record it
   as a deferred finding with the section.
7. Do not use the internet.

## Rules for commands

1. Do not start a camera driver, a ROS launch, a ROS node, or a ROS command
   such as `ros2`.
2. Do not run `colcon`, `cmake`, `make`, a compiler, a test, clang-tidy, or the
   include audit. The runner runs them after your task.
3. The runner stops the run if a camera driver process runs after your task.

{shared_writing}

{shared_finishing}
