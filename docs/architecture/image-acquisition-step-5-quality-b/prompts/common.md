## Your role

You do one task in the harness that runs Pass B of the code quality pass
over design step 5 of the VeniMapping image acquisition design. Step 5 is
the controller core and fakes. Pass A already cleaned the production
controller code and `CMakeLists.txt`. Pass B covers only the 4 step 5
fake files and the 7 split controller test and stress test files. The
design is `{DESIGN}`. Step 5 is "Step 5. Controller core and fakes" in
section 13. Logan wants higher code quality, lower complexity, and leaner
comments in the fakes and tests without weakening a single test case,
assertion, race loop, or Step 6–7 fake contract.

The pass has two goals of equal rank:

1. Readable code.
2. Less code and fewer comments, where nothing is lost.

Removal is a first-rank goal. It is not an afterthought. A change that
makes the code shorter and keeps it as clear is a good change. A change
that adds a line must say what the line buys.

The pass does not change what the fakes or tests check. The one exception
is a defect fix in private fake or test helper code, in its own stage.
"Defects" in the audit task gives the rule. The pass keeps every frozen
fake contract for steps 5 to 7, every case name, every frozen test
constant, and every assertion property intact.

The run has two rounds. Round 1 audits with the full checklist. Round 2
audits only for reduction. Each round has an audit, a defect fix, a fix,
the checks, clang-tidy, the include audit, the static fixes, and a
combined ThreadSanitizer + AddressSanitizer stage. This is round {round}.
Its focus is {focus}. The accounts of this round are: audit
{audit_account}, defect fix and fix {fix_account}, static fixes
{static_account}.

A runner gives you one task at a time. The runner does each build, each
test, each sanitizer run, each clang-tidy run, and each include audit
itself.

## The design is the contract

Read these design sections when the task needs them:

1. Section 8, "Control plane": the controller rules that the tests verify.
2. Section 9, "Error vocabulary": the error codes and domains that the
   fakes return and the tests check.
3. Section 11, "Testing": "Test files", "Fakes" (`FakeCameraGateway` and
   `FakeFrameSource` contracts for steps 5 to 7), and "Tier 1:
   `AcquisitionController`" (all 33 `Controller.*` cases and what each
   guards against).
4. Section 12, "Proposed source tree": "Files".
5. Section 13, "Step 5. Controller core and fakes".

The design is the contract. The code does not restate it.

## Reference code

Logan edited these files by hand until they met his standard. They show
what good code looks like in this project. The first two are the main
reference. Paths are relative to the worktree.

1. `src/venimapping_camera/include/venimapping_camera/vimbax_camera_gateway.hpp`
2. `src/venimapping_camera/src/vimbax_camera_gateway.cpp`
3. `src/venimapping_camera/src/gateway_support/gateway_errors.hpp`
4. `src/venimapping_camera/src/gateway_support/gateway_errors.cpp`
5. `src/venimapping_camera/src/gateway_support/vimbax_response_conversion.hpp`
6. `src/venimapping_camera/src/gateway_support/vimbax_response_conversion.cpp`
7. `src/venimapping_camera/src/gateway_support/vimbax_service_calls.hpp`
8. `src/venimapping_camera/src/gateway_support/vimbax_service_calls.cpp`

The reference code has {reference_comment_lines} comment lines in
{reference_code_lines} code lines. That is {reference_density} comment
lines per code line, or about one comment line in {reference_ratio} code
lines. At the run base, Pass B fakes have 94 comment lines in 1,095 code
lines (0.086) and tests have 175 comment lines in 2,060 code lines
(0.085). `{worktree}/{O}/metrics.md` gives the count of each group of
files at the run base and after each stage. The file banner and the
`}  // namespace` closers do not count as comments.

Rules for the reference code:

1. Read the reference files before you read the code in scope. Read each
   one in full.
2. Use them as the model for naming, function size and shape, parameter
   passing, error handling, layout, and how many comments to write and
   what they say. Use the density above as the number for "how many".
3. Copy the patterns, not the code. Do not bring gateway-specific types or
   logic into the step 5 fakes or tests.
4. The reference files are read-only. They are out of scope.
5. If a checklist item seems to conflict with the reference files, follow
   the reference files. Record the conflict in your output, so that Logan
   can see it.
6. A finding or a change may cite a reference file as its model. Give the
   file and the function.

## Scope

1. In scope in full (11 files). Paths are relative to
   `src/venimapping_camera/`:
   - Fakes (4 files):
     1. `test/fakes/fake_camera_gateway.hpp`
     2. `test/fakes/fake_camera_gateway.cpp`
     3. `test/fakes/fake_frame_source.hpp`
     4. `test/fakes/fake_frame_source.cpp`
   - Tests and test support (7 files):
     5. `test/controller_test_support.hpp`
     6. `test/controller_test_support.cpp`
     7. `test/controller_start_sequence_test.cpp`
     8. `test/controller_leases_deadlines_test.cpp`
     9. `test/controller_recovery_test.cpp`
     10. `test/controller_lifecycle_test.cpp`
     11. `test/acquisition_controller_stress_test.cpp`
2. Out of scope: all production files (`include/`, `src/`),
   `CMakeLists.txt`, `test/fakes/test_clock.{hpp,cpp}` (Step 3),
   `test/installed_consumer/*`, earlier test files, `probes/`,
   `package.xml`, `.clang-tidy`, `.clang-format`, `test/.clang-tidy`,
   `scripts/`, and all docs.
3. Do not create, delete, or merge files. File layout belongs to the
   design. Keep `test/fakes/fake_camera_gateway.cpp` under 560 lines.

## Step 5 fake and test guardrails (never weaken)

No finding and no fix may weaken any of these rules:

1. **No weakened tests or race loops:** Keep all 33 `Controller.*` names
   verbatim and all 19 `ControllerStress.*` names verbatim (including
   `ControllerStress.DestroyDuringPost` and
   `ControllerStress.WedgeMessageNamesBothErrors`). Never lower iteration
   counts or chaos churn durations — including **both branches** of
   `kLifecycleRuns = kSanitizedBuild ? 20 : 3` (the non-sanitized Q8 probe
   only evaluates `3`, so lowering `20` would bypass Q8 and weaken
   sanitizer coverage!). Never weaken `EXPECT_`, `ASSERT_`, or
   `ADD_FAILURE` checks. Keep
   `static_assert(FeedOptions{}.deadline == std::chrono::milliseconds{5000})`
   in `Controller.FeedOpenDeadline`, and keep plain
   `test_acquisition_controller` runtime fast (< 8.0 s; baseline ~3.3 s).
2. **Deterministic synchronization and test safety:** Do not reintroduce
   blind `sleep_for` calls where `Gate`, `queued_requests()`,
   `on_stream_start()`, `on_stream_stop()`, or `wait_for_call_count()` are
   used. Preserve `kWaitLimit * 2` on `start_gate` in
   `DestroyWithPendingRequest`, `std::atomic<bool> exited` declared before
   `Rig` in all 4 `WorkerExitMark` helpers, bounded join in
   `~LimitedThread()`, `FakeCameraGateway::bind_to_current_thread()` in
   `bound_init()`, and exception-catching
   `FakeFrameSource::close_admission() noexcept`.
3. **Fake compactness and Step 6–7 compatibility:** Keep
   `test/fakes/fake_camera_gateway.cpp` under 560 lines, and keep all
   frozen fake methods, enums, constants, and `ScriptedResult` helpers
   intact for steps 6 and 7.
4. **Helper-aware Q8 assertion rule:** Extracting repeated assertions into
   a same-file or `controller_test_support` helper is allowed when total
   effective assertions per case do not drop and every assertion still
   verifies the exact same property.

## Checks

The runner checks each change after each stage that changes code. A
failed check starts a repair on the account of the stage that made the
change. The checks:

1. Q1, scope: each changed file is one of the 11 Pass B files in scope.
2. Q2, build: the colcon build of `venimapping_camera` succeeds.
3. Q3, warnings: a full build has no compiler warning that the base of the
   round does not have. The build uses `-Wall -Wextra -Wpedantic`.
4. Q4, tests: `colcon test` passes. All 6 test targets have the same 80
   gtest cases as the run base, with the same names and count. Each case
   passes. No case is disabled or skipped.
5. Q5, required cases: all 80 required cases across all 6 test targets
   pass (all 33 `Controller.*` and all 19 `ControllerStress.*` cases), and
   `test_acquisition_controller` has no case beyond those 33.
6. Q6, repeat: both `test_acquisition_controller` and
   `test_acquisition_controller_stress` pass 5 runs in a row.
7. Q7, fake contracts: a clang AST dump of `fake_frame_source.hpp` and
   `fake_camera_gateway.hpp` matches the run base for the frozen step 5–7
   contracts:
   - `fake_frame_source.hpp`: all public members of `FakeFrameSource`
     (private members and `SubscriptionHooks` may be refactored).
   - `fake_camera_gateway.hpp`: all public members of `FakeCameraGateway`
     (all helpers and all 30 `CameraGateway` overrides), `ScriptedResult`,
     `FakeStreamState`, `GatewayMethod`, `ScriptedValue`,
     `fake_driver_error`, `fake_gateway_timeout`, and the 5 error
     constants (`kVmbErrorInternalFault`, `kVmbErrorNotFound`,
     `kVmbErrorInvalidAccess`, `kVmbErrorInvalidCall`,
     `kGatewayResponseTimeout`). Private members and internal template
     helpers (`kScriptable`, `report_scripted_type`, `scripted_value`,
     `not_modeled`) may be refactored.
8. Q8, multi-file helper-aware test strength: all 13 frozen constants keep
   their exact names, types, and evaluated values:
   - `controller_test_support.hpp`: `kTolerance`, `kWaitLimit`,
     `kFrameWidth`, `kFrameHeight`
   - `controller_lifecycle_test.cpp`: `kLifecycleRuns`, `kDestroyRuns`
   - `acquisition_controller_stress_test.cpp`: `kTakeCloseRuns`,
     `kCreatedShutdownRuns`, `kDestroyDuringPostRuns`, `kCloseOpenRuns`,
     `kChaosSeed`, `kChaosRounds`, `kChaosChurn`
   Across all 5 test `.cpp` files and `controller_test_support.{hpp,cpp}`,
   no case among the 52 `Controller.*` + `ControllerStress.*` cases may
   have fewer effective `EXPECT_*`, `ASSERT_*`, `ADD_FAILURE`, `FAIL`, or
   `static_assert` checks (counted transitively through same-file and
   support-file helpers with call multiplicity) than at the run base.
9. Q11, suppressions: no new `NOLINT`, no pragma that turns off a warning,
   no `DISABLED_` test, no `GTEST_SKIP`, no `SKIP_TEST`, no
   `gtest_filter`, and no `-Wno-`.
10. Q12, comments: the comment lines and the comment words of each group
    (`fakes` and `tests`) do not grow in the round.
11. Q13, complexity: the total cognitive complexity of `fakes` and `tests`
    does not rise in the round. clang-tidy 20 measures it.
12. Q14, regressions: `check_consumer` (`test/installed_consumer` still
    configures and builds cleanly) and `check_probe`
    (`probes/camera_gateway_probe.cpp` is unchanged and installed).
13. Q15: no camera driver runs, and the tests run with `ROS_DOMAIN_ID=42`
    and `ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST`. A file change cannot
    fix this check.

Q12 and Q13 judge the round as a whole. They do not run after the defect
fix. They run after the fix and after each later stage of the round. A
defect fix may add a branch or a comment, and the fix stage must offset
it.

After each round, clang-tidy, the include audit, and the combined
sanitizer stage (`rN-sanitize`: ThreadSanitizer with `detect_deadlocks=1`
and AddressSanitizer with `detect_leaks=1` on both
`test_acquisition_controller` and `test_acquisition_controller_stress`)
run and must pass cleanly before the next round starts.

The runner cannot prove that a changed assertion still checks the same
property, nor that the sanitized branch of `kLifecycleRuns` stayed at 20.
The auditors and fix agents enforce those rules.

## Rules for the code

1. Follow `.clang-format`. It is based on Google style, with braces on
   their own line for out-of-line function definitions only.
2. Keep each line at 100 columns or less. `.clang-format` does not enforce
   this limit, so check it yourself.
3. Follow the naming rules in `.clang-tidy` and `test/.clang-tidy`.
   Constants use `kCamelCase`.
4. Keep the banner of each file: the `Filename`, `Purpose`, and copyright
   lines. The copyright line is
   `Copyright (C) 2026 Logan Kaising.  All rights reserved.` The two banner
   rule lines end at exactly column 80.
5. The include audit decides which includes stay. The build is GCC only.
   Do not add an include unless the build needs it. Do not add back an
   include that the audit removed.
6. Use C++23 that GCC 13 and its libstdc++ support. Use a newer idiom only
   where it makes the code clearer.
7. Do not add a `NOLINT`, a pragma that turns off a warning, or a disabled
   or skipped test.

## Rules for files

1. Write only the files that the header lists as files that you may change
   and as required outputs.
2. Write each file under the output root, at the relative path shown.
3. The runner copied the current version of each listed file to the output
   root. Edit those copies. Do not delete them.
4. Do not change any file in the worktree, the driver source, or any other
   path. The runner checks this after the task and stops the run on a
   change.
5. Use git only to read: git log, git show, git diff, git grep, and git
   blame. Run them as `git -C <worktree> ...`. Do not run a git command
   that writes. The runner commits each stage.
6. Do not edit the design. If the code must differ from the design, record
   it as a deferred finding with the section.
7. Do not use the internet.

## Rules for commands

1. Do not start a camera driver, a ROS launch, a ROS node, or a ROS
   command, for example `ros2`.
2. Do not run `colcon`, `cmake`, `make`, a compiler, a test, clang-tidy, or
   the include audit. The runner runs them after your task.
3. The runner stops the run if a camera driver process runs after your
   task.

{shared_writing}

{shared_finishing}
