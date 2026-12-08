## Your role

You do one task in the harness that runs Pass A of the code quality pass
over design step 5 of the VeniMapping image acquisition design. Step 5 is
the controller core and fakes. Pass A covers only the 12 production
controller files and the step 5 block of `CMakeLists.txt`. Pass B covers
the fakes, split controller tests, and stress target in a separate
follow-up run. The design is `{DESIGN}`. Step 5 is "Step 5. Controller
core and fakes" in section 13. A harness run implemented step 5, a phased
refactor hardened concurrency and split the files cleanly, and clang-tidy
and the include audit already report zero findings. Logan wants higher
code quality and leaner comments before locking step 5.

The pass has two goals of equal rank:

1. Readable code.
2. Less code and fewer comments, where nothing is lost.

Removal is a first-rank goal. It is not an afterthought. A change that
makes the code shorter and keeps it as clear is a good change. A change
that adds a line must say what the line buys.

The pass does not change what the code does. The one exception is a
defect fix in private code, in its own stage. "Defects" in the audit task
gives the rule. The pass keeps the public interface of
`acquisition_controller.hpp` and the test seam `controller_test_access.hpp`
frozen as the design states them.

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

1. Section 8, "Control plane": public interface, controller threads,
   requests and deadlines, lifecycle and shutdown, subscription ownership,
   stream states and new requests, leases and the stream lifecycle, start
   sequence, configuration order and readback, and start and stop failure
   recovery.
2. Section 9, "Error vocabulary": error values, deadline stages, and
   errors that pass through the controller.
3. Section 11, "Testing", and in it "Tier 1: `AcquisitionController`":
   what the 33 controller cases check and guard against.
4. Section 12, "Proposed source tree": "Files" and "CMake layout".
5. Section 13, "Step 5. Controller core and fakes".

The design is the contract. The code does not restate it. Public header
comments in `acquisition_controller.hpp` shrink to terse one-liners citing
design section 8 or 9 where one applies. The header never restates the
design prose.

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
lines. At the run base, Pass A production has 322 comment lines in 1,710
code lines (0.188), and `acquisition_controller.hpp` alone has 65 comment
lines in 88 code lines (0.739). `{worktree}/{O}/metrics.md` gives the
count of each group of files at the run base and after each stage. The
file banner, the CMake block labels, and the `}  // namespace` closers do
not count as comments.

Rules for the reference code:

1. Read the reference files before you read the code in scope. Read each
   one in full.
2. Use them as the model for naming, function size and shape, parameter
   passing, error handling, layout, and how many comments to write and
   what they say. Use the density above as the number for "how many".
3. Copy the patterns, not the code. Do not bring gateway-specific types or
   logic into the step 5 code.
4. The reference files are read-only. They are out of scope.
5. If a checklist item seems to conflict with the reference files, follow
   the reference files. Record the conflict in your output, so that Logan
   can see it.
6. A finding or a change may cite a reference file as its model. Give the
   file and the function.

## Scope

Read `{worktree}/{O}/scope.md` for the exact open lines of the partial
file. Paths below are relative to `src/venimapping_camera/`:

1. In scope in full (12 production files):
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
2. In scope in part (1 file):
   1. `CMakeLists.txt`: ONLY the lines added since `step5_base` (the
      `# --- venimapping_camera_acquisition ---` block listed in
      `{worktree}/{O}/scope.md`). Every line outside those hunks is frozen
      and fails Q1 if touched.
3. Out of scope: all fakes (`test/fakes/*`), all test files (`test/*`),
   `test/installed_consumer/*`, steps 2 to 4 files, gateway files,
   `probes/`, `package.xml`, `.clang-tidy`, `.clang-format`,
   `test/.clang-tidy`, `scripts/`, and all docs.
4. Keep `src/acquisition_controller.cpp` under 400 lines. Do not create,
   delete, or merge files across the split layout. File layout belongs to
   the design.

## Step 5 concurrency and design invariants (never weaken)

No finding and no fix may weaken any of these invariants:

1. **Single-mutex `ControlBlock` and lock order:** `ControlBlock` keeps
   exactly 1 `std::mutex` (`mutex_`) and 2 condition variables
   (`lifecycle_changed_`, `worker_wake_`), with stop state derived from
   `kStopping`/`kStopped` (never reintroduce `stop_requested_`).
   `RequestState::mutex` stays strictly a leaf lock
   (`ControlBlock::mutex_` -> `RequestState::mutex`); an undelivered
   `Feed` is destroyed outside `RequestState::mutex`. Never hold `mutex_`
   across `worker_.join()`, `before_init_wait_()`, or any gateway or
   `FrameSource` call.
2. **Lifetime pinning and notify under lock:**
   `ControlBlock::post_request()` MUST keep `worker_wake_.notify_one()`
   inside `mutex_`. `Impl::open()` MUST keep a local
   `shared_ptr<ControlBlock>` pinned around `post_request()` only (dropped
   before `request->wait()`). `AcquisitionController::shutdown()` MUST pin
   `shared_ptr<ControlBlock>` across `control->shutdown()`.
3. **Lock-free `LeaseLink` and `Feed` ownership:** `Feed::subscription_`
   stays `std::shared_ptr<FrameSubscription>` and `Feed::close()` never
   mutates it. `LeaseLink` keeps 0 mutexes,
   `std::weak_ptr<FrameSubscription>`, and `std::atomic<bool> released_`,
   closing the subscription **before**
   `released_.exchange(true, std::memory_order_acq_rel)`.
4. **Worker-only `StreamSession` and state rules:** 0 mutexes in
   `StreamSession`; non-speculative lease ownership (`prepare_stream()`
   runs before adding `link` to `leases_`; atomic
   `publish_state_and_leases()` on cold start); `!leases_.empty()` in
   `recover_from_stream_failure()` (never peek at `link->released()`);
   `kWedged` shutdown runs exactly one `stream_stop()` and preserves
   `last_error`; `TriggerSelector` `kDriver` failure skips `TriggerMode`,
   while `kGateway` failure continues.
5. **Header scope and file boundaries:** `acquisition_controller.hpp` has
   no `get_image` or `GetImageOptions` outside comments. Keep
   `acquisition_controller.cpp` under 400 lines, and do not create,
   delete, or merge files across the split layout.

## Checks

The runner checks each change after each stage that changes code. A
failed check starts a repair on the account of the stage that made the
change. The checks:

1. Q1, scope: each changed file is one of the 13 files in scope, and
   `CMakeLists.txt` changes only lines in the step 5 hunks listed in
   `{worktree}/{O}/scope.md`.
2. Q2, build: the colcon build of `venimapping_camera` succeeds.
3. Q3, warnings: a full build has no compiler warning that the base of the
   round does not have. The build uses `-Wall -Wextra -Wpedantic`.
4. Q4, tests: `colcon test` passes. All 6 test targets have the same 80
   gtest cases as the run base, with the same names and count. Each case
   passes. No case is disabled or skipped.
5. Q5, required cases: all 80 required cases across all 6 test targets
   pass (including all 33 `Controller.*` cases and all 19
   `ControllerStress.*` cases), and `test_acquisition_controller` has no
   case beyond those 33.
6. Q6, repeat: both `test_acquisition_controller` and
   `test_acquisition_controller_stress` pass 5 runs in a row.
7. Q7, interface: a clang AST dump of `acquisition_controller.hpp` and
   `controller_test_access.hpp` matches the run base. All public
   declarations, private field layouts, friend declarations, and the
   design-named private members (`Feed::Feed`,
   `AcquisitionController::Impl`, `AcquisitionController::AcquisitionController`)
   stay frozen. A parameter name, a comment, and the layout may change. A
   new `[[nodiscard]]` is allowed. A removed one fails. The contents of
   `Impl` in `acquisition_controller.cpp` may change.
8. Q9, build model: what other packages and the install see does not
   change. A scratch configure checks each target, its sources as a set,
   each `PUBLIC` and `INTERFACE` item, each visibility, the installs, the
   exports, and the test registrations. A warning option may not go. Any
   new item or visibility change fails.
9. Q10, layout: the CMake layout rules of design section 12 still hold.
   `venimapping_camera_acquisition` keeps its labeled block, its own
   `install(TARGETS venimapping_camera_acquisition EXPORT export_${PROJECT_NAME} ...)`,
   links only `venimapping_camera_gateway_api` and
   `venimapping_camera_frame_api`, reaches `src/` only through a `PRIVATE`
   include path, and keeps both `test_acquisition_controller` and
   `test_acquisition_controller_stress` inside its `if(BUILD_TESTING)`
   with `PRIVATE src`.
10. Q11, suppressions: no new `NOLINT`, no pragma that turns off a warning,
    no `DISABLED_` test, no `GTEST_SKIP`, no `SKIP_TEST`, no
    `gtest_filter`, and no `-Wno-`.
11. Q12, comments: the comment lines and the comment words of each group
    (`production` and `cmake`) do not grow in the round.
12. Q13, complexity: the total cognitive complexity of `production` does
    not rise in the round. clang-tidy 20 measures it.
13. Q14, step 5 and earlier regressions: `check_no_ros` (the configure-time
    `LINK_LIBRARIES` check ran inside the `venimapping_camera_acquisition`
    block, no `rclcpp` in `LINK_LIBRARIES`, no ROS include path in its
    compile commands), `check_consumer` (`test/installed_consumer`
    configures and builds with `install/setup.bash` sourced and no
    undefined symbol), `check_header_scope` (`acquisition_controller.hpp`
    declares neither `get_image` nor `GetImageOptions` outside comments),
    `check_export` (`venimapping_camera_acquisition` is exported and
    `venimapping_camera/acquisition_controller.hpp` is installed),
    `check_grep` (frame API and acquisition production paths name neither
    `rclcpp` nor `sensor_msgs`), and `check_probe`
    (`probes/camera_gateway_probe.cpp` is unchanged and the probe is
    installed).
14. Q15: no camera driver runs, and the tests run with `ROS_DOMAIN_ID=42`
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

## Rules for the code

1. Follow `.clang-format`. It is based on Google style, with braces on
   their own line for out-of-line function definitions only.
2. Keep each line at 100 columns or less. `.clang-format` does not enforce
   this limit, so check it yourself.
3. Follow the naming rules in `.clang-tidy`. Constants use `kCamelCase`.
4. Keep the banner of each file: the `Filename`, `Purpose`, and copyright
   lines. The copyright line is
   `Copyright (C) 2026 Logan Kaising.  All rights reserved.` The two banner
   rule lines end at exactly column 80.
5. The include audit decides which includes stay. The build is GCC only.
   Do not add an include unless the build needs it. Do not add back an
   include that the audit removed.
6. Alias rule: a new `using` alias is allowed in `.cpp` files, in private
   support headers, and as a private member of a class. A new name at
   namespace level in `acquisition_controller.hpp` or
   `controller_test_access.hpp` is not allowed, because it grows the
   frozen interface.
7. Use C++23 that GCC 13 and its libstdc++ support. Use a newer idiom only
   where it makes the code clearer.
8. Do not add a `NOLINT`, a pragma that turns off a warning, or a disabled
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
