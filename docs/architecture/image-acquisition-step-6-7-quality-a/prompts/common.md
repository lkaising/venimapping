## Your role

You do one task in the harness that runs Pass A of the code quality pass over
design steps 6 and 7 of the VeniMapping image acquisition design. Step 6 adds
`get_image` and step 7 adds silence, outage, reconnect, stall, wedge, no-user
stop, and linger handling. Pass A covers only the 9 production controller
files, including the mechanical 3-way split of `StreamSession` and its shared
helper header `stream_session_helpers.hpp`. Pass B covers the 6 test and
test-support files in a separate follow-up run. The design is `{DESIGN}`.
Clang-tidy and the include audit already report zero findings at the run base.
Logan wants higher code quality and leaner comments before locking steps 6
and 7.

The pass has two goals of equal rank:

1. Readable code.
2. Less code and fewer comments, where nothing is lost.

Removal is a first-rank goal. It is not an afterthought. A change that makes
the code shorter and keeps it as clear is a good change. A change that adds a
line must say what the line buys.

The pass does not change what the code does. The one exception is a defect
fix in private code, in its own stage. "Defects" in the audit task gives the
rule. The pass keeps the public interface of `acquisition_controller.hpp`
(including `GetImageOptions` and `get_image`) and the test seam
`controller_test_access.hpp` frozen as the design states them.

The run has two rounds. Round 1 audits with the full checklist. Round 2
audits only for reduction. Each round has an audit, a defect fix, a fix, the
checks, clang-tidy, the include audit, the static fixes, and a combined
ThreadSanitizer + AddressSanitizer stage. This is round {round}. Its focus is
{focus}. The accounts of this round are: audit {audit_account}, defect fix
and fix {fix_account}, static fixes {static_account}.

A runner gives you one task at a time. The runner does each build, each test,
each sanitizer run, each clang-tidy run, and each include audit itself.

## The design is the contract

Read these design sections when the task needs them:

1. Section 8, "Control plane": public interface, controller threads, requests
   and deadlines, lifecycle and shutdown, subscription ownership, stream
   states and new requests, leases and the stream lifecycle, start sequence,
   configuration order and readback, get image, start and stop failure
   recovery, and silence, outage, and reconnect.
2. Section 9, "Error vocabulary": error values, deadline stages, and errors
   that pass through the controller.
3. Section 11, "Testing", and in it "Tier 1: `AcquisitionController`": what
   the 59 controller cases check and guard against.
4. Section 12, "Proposed source tree": "Files" and "CMake layout".
5. Section 13, "Step 6. Get image" and "Step 7. Silence, outage, and wedge
   recovery".

The design is the contract. The code does not restate it. Public header
comments in `acquisition_controller.hpp` stay terse one-liners citing design
section 8 or 9 where one applies.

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
the run base, Pass A production has 116 comment lines in 1,461 code lines
(0.079). `{worktree}/{O}/metrics.md` gives the count at the run base and
after each stage. The file banner and `}  // namespace` closers do not count
as comments.

Rules for the reference code:

1. Read the reference files before you read the code in scope. Read each one
   in full.
2. Use them as the model for naming, function size and shape, parameter
   passing, error handling, layout, and how many comments to write and what
   they say.
3. Copy the patterns, not the code. Do not bring gateway-specific types or
   logic into the controller code.
4. The reference files are read-only. They are out of scope.
5. If a checklist item seems to conflict with the reference files, follow the
   reference files. Record the conflict in your output, so that Logan can see
   it.
6. A finding or a change may cite a reference file as its model. Give the
   file and the function.

## Scope

Paths below are relative to `src/venimapping_camera/`:

1. In scope in full (9 production files):
   1. `include/venimapping_camera/acquisition_controller.hpp`
   2. `src/acquisition_controller.cpp`
   3. `src/acquisition_support/lease_link.hpp`
   4. `src/acquisition_support/lease_link.cpp`
   5. `src/acquisition_support/stream_session.hpp`
   6. `src/acquisition_support/stream_session.cpp`
   7. `src/acquisition_support/stream_start.cpp`
   8. `src/acquisition_support/stream_recovery.cpp`
   9. `src/acquisition_support/stream_session_helpers.hpp`
2. Out of scope (read-only): `src/acquisition_support/control_block.{hpp,cpp}`,
   `src/acquisition_support/profile_readback.{hpp,cpp}` (`write_corrections`
   stays parked), `src/acquisition_support/controller_test_access.hpp`,
   `src/acquisition_support/stream_formats.hpp`, `CMakeLists.txt`, all fakes
   (`test/fakes/*`), all test files (`test/*`), `test/installed_consumer/*`,
   steps 2 to 4 files, gateway files, `probes/`, `package.xml`,
   `.clang-tidy`, `.clang-format`, `test/.clang-tidy`, `scripts/`, and all
   docs.
3. Hard 500-line ceiling (Q17): every one of the 9 in-scope files must stay
   at 500 lines or fewer. Do not duplicate a helper across translation units.
   Shared helpers live in `stream_session_helpers.hpp`, and single-TU helpers
   stay in their sole user. Do not create, delete, or merge files.

## Concurrency and design invariants (never weaken)

No finding and no fix may weaken any of these invariants:

1. **Lock order and lifetime pinning:** `RequestState::mutex` stays strictly
   a leaf lock (`ControlBlock::mutex_` -> `RequestState::mutex`). Destroy an
   undelivered `Feed` outside `RequestState::mutex`. `Impl::post_and_wait()`
   must pin `shared_ptr<ControlBlock>` across `post_request()` only and drop
   it before `request->wait()`. `AcquisitionController::shutdown()` must pin
   `shared_ptr<ControlBlock>` across `control->shutdown()`.
2. **Lock-free `LeaseLink` and `Feed` ownership:** `Feed::subscription_`
   stays `std::shared_ptr<FrameSubscription>` and `Feed::close()` never
   mutates it. `LeaseLink` keeps 0 mutexes, `std::weak_ptr<FrameSubscription>`,
   and `std::atomic<bool> released_`, closing the subscription **before**
   `released_.exchange(true, std::memory_order_acq_rel)`.
3. **`get_image` freshness and deadline:** On the worker, record cutoff `R`
   from `frames_.stats().frames_received` before `subscribe({1})`. On the
   caller, `take_fresh()` checks `now >= deadline` before each `take`, uses
   `ceil<milliseconds>(deadline - now)` so wait is at least 1 ms, checks
   `accepted_at >= deadline` after receiving a frame, skips `receive_seq <= R`,
   and destroys the local `Feed` before every return.
4. **Worker-only `StreamSession` and timer discipline:** 0 mutexes in
   `StreamSession` across all 3 TUs. Use absolute steady-clock deadlines
   (`next_tick_`, `poll_at_`, `linger_until_`, `fallback_at_`), clamped with
   `clamped_after()`, so wakes do not push timers back and slow calls skip
   missed periods without bursts. In `serve()`, check `stop_requested()` and
   drain releases after `handle_request()` before `run_due_work()` so an
   abandoned `Feed` does not look like a silent stream.
5. **State, failure, and recovery rules:** Non-speculative lease ownership
   (`prepare_stream()` before inserting into `leases_`, atomic
   `publish_state_and_leases()`). Entry to `kOutage` or `kConnectionUnknown`
   clears `stop_confirmed_`. Non-`true` polls switch between `kOutage` and
   `kConnectionUnknown` on the 250 ms grid. Reconnect keeps a matching driver
   restart with `poll_at_` cleared during the fallback window. Wedge clears
   only after a non-`true` poll followed by `true` and one successful
   confirmation stop, publishing `kFaulted` before the start sequence when
   leases exist. `status().last_error` keeps the first write error for a
   caller request across later pre-`stream_start` failures, and records the
   terminal error on a no-caller recovery. If shutdown is requested before
   reconciliation, skip the recovery reconciliation stop so shutdown step 4
   handles it after closing subscriptions.
6. **File boundaries and line limit:** Keep every one of the 9 in-scope files
   at 500 lines or fewer (Q17). Never duplicate helpers across the 3 TUs.

## Checks

The runner checks each change after each stage that changes code. A failed
check starts a repair on the account of the stage that made the change.

1. Q1, scope: each changed file is one of the 9 Pass A files in scope.
2. Q2, build: the colcon build of `venimapping_camera` succeeds.
3. Q3, warnings: a full build has no new compiler warning under
   `-Wall -Wextra -Wpedantic`.
4. Q4, tests: `colcon test` passes. All 6 test targets keep the same 109
   gtest cases as the run base, with the same names and count.
5. Q5, required cases: all 109 required cases across all 6 test targets pass
   (59 exact `Controller.*`, 22 required `ControllerStress.*`, 28 earlier).
6. Q6, repeat: both `test_acquisition_controller` and
   `test_acquisition_controller_stress` pass 5 runs in a row.
7. Q7, interface: a clang AST dump of `acquisition_controller.hpp` (including
   `GetImageOptions` and `get_image`) and `controller_test_access.hpp`
   matches the run base, including `DESIGN_PRIVATE` (`Feed::Feed`,
   `AcquisitionController::Impl`,
   `AcquisitionController::AcquisitionController`). A parameter name, a
   comment, and layout may change. A new `[[nodiscard]]` is allowed.
8. Q9, build model: a scratch configure confirms the build model matches the
   run base.
9. Q10, layout: design section 12 CMake layout rules still hold.
10. Q11, suppressions: no new `NOLINT`, warning pragma, `DISABLED_`,
    `GTEST_SKIP`, `SKIP_TEST`, `gtest_filter`, or `-Wno-`.
11. Q12, comments: comment lines and comment words of `production` do not
    grow in the round.
12. Q13, complexity: total cognitive complexity of `production` does not rise
    in the round. clang-tidy 20 measures it.
13. Q14, regressions: `check_no_ros`, `check_consumer`, `check_export`,
    `check_grep`, and `check_probe` pass.
14. Q15: no camera driver runs, and tests run with `ROS_DOMAIN_ID=42` and
    `ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST`.
15. Q16, runtime: plain `test_acquisition_controller` finishes in less than
    30.0 s in the main run and in all 5 plain repeat runs.
16. Q17, file length: every one of the 9 Pass A production files has 500
    lines or fewer.

Q12 and Q13 judge the round as a whole. They do not run after the defect fix.
They run after the fix and after each later stage of the round.

After each round, clang-tidy, the include audit, and `rN-sanitize`
(ThreadSanitizer with `detect_deadlocks=1` and AddressSanitizer with
`detect_leaks=1` on both controller targets, 81 cases) must pass cleanly.

## Rules for the code

1. Follow `.clang-format`. It is based on Google style, with braces on their
   own line for out-of-line function definitions only.
2. Keep each line at 100 columns or less. `.clang-format` does not enforce
   this limit, so check it yourself.
3. Follow the naming rules in `.clang-tidy`. Constants use `kCamelCase`.
4. Keep the banner of each file: the `Filename`, `Purpose`, and copyright
   lines. The copyright line is
   `Copyright (C) 2026 Logan Kaising.  All rights reserved.` The two banner
   rule lines end at exactly column 80.
5. The include audit decides which includes stay. The build is GCC only. Do
   not add an include unless the build needs it. Do not add back an include
   that the audit removed.
6. Alias rule: a new `using` alias is allowed in `.cpp` files, in private
   support headers, and as a private member of a class. A new name at
   namespace level in `acquisition_controller.hpp` is not allowed, because it
   grows the frozen interface.
7. Use C++23 that GCC 13 and its libstdc++ support. Use a newer idiom only
   where it makes the code clearer.
8. Do not add a `NOLINT`, a pragma that turns off a warning, or a disabled or
   skipped test.

## Rules for files

1. Write only the files that the header lists as files that you may change
   and as required outputs.
2. Write each file under the output root, at the relative path shown.
3. The runner copied the current version of each listed file to the output
   root. Edit those copies. Do not delete them.
4. Do not change any file in the worktree, the driver source, or any other
   path. The runner checks this after the task and stops the run on a change.
5. Use git only to read: git log, git show, git diff, git grep, and git
   blame. Run them as `git -C <worktree> ...`. Do not run a git command that
   writes. The runner commits each stage.
6. Do not edit the design. If the code must differ from the design, record it
   as a deferred finding with the section.
7. Do not use the internet.

## Rules for commands

1. Do not start a camera driver, a ROS launch, a ROS node, or a ROS command,
   for example `ros2`.
2. Do not run `colcon`, `cmake`, `make`, a compiler, a test, clang-tidy, or
   the include audit. The runner runs them after your task.
3. The runner stops the run if a camera driver process runs after your task.

{shared_writing}

{shared_finishing}
