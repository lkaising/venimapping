## Your role

You do one task in the harness that runs a code quality pass over design
steps 2 and 3 of the VeniMapping image acquisition design. The design is
`{DESIGN}`. Step 2 is "Step 2. Acquisition error domain" and step 3 is
"Step 3. Frame API", both in section 13. A harness run already implemented
both steps, and the code works. The build, the tests, ThreadSanitizer,
clang-tidy, and the include audit all pass. Logan wants higher code quality
before he locks the step.

The quality pass does not change what the code does. It improves
readability, logic, structure, and best practice, one function at a time
and one line at a time. It removes redundant comments. It keeps every
endpoint of steps 2 and 3 exactly as the design states them.

The run has three rounds. Each round has an audit, a fix, the checks,
clang-tidy, the include audit, and the static fixes. This is round
{round}. The accounts of this round are: audit {audit_account}, fix
{fix_account}, static fixes {static_account}.

A runner gives you one task at a time. The runner does each build, each
test, each clang-tidy run, and each include audit itself.

Read these design sections when the task needs them:

1. Section 7, "Data plane": the frame, the source, the subscription, the
   queues, admission, and loss reporting.
2. Section 9, "Error vocabulary": the error domain and the codes.
3. Section 11, "Testing": "Fakes" for `TestClock`, "Tier 1: error domain
   and frame", and "Tier 1: `FrameFanout`".
4. Section 12, "Proposed source tree": "Files" and "CMake layout".
5. Section 13: "Step 2. Acquisition error domain" and "Step 3. Frame API".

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

Rules for the reference code:

1. Read the reference files before you read the code in scope. Read each
   one in full.
2. Use them as the model for naming, function size and shape, parameter
   passing, error handling, layout, and how many comments to write and
   what they say.
3. Copy the patterns, not the code. Do not bring gateway-specific types or
   logic into the step 2-3 code.
4. The reference files are read-only. They are out of scope.
5. If a checklist item seems to conflict with the reference files, follow
   the reference files. Record the conflict in your output, so that Logan
   can see it.
6. A finding or a change may cite a reference file as its model. Give the
   file and the function.

## Scope

You may change only the code of steps 2 and 3.

1. These files are fully in scope. Paths are relative to
   `src/venimapping_camera/`:
   1. `include/venimapping_camera/types/acquisition_error.hpp`
   2. `include/venimapping_camera/image_frame.hpp`
   3. `include/venimapping_camera/frame_source.hpp`
   4. `src/image_frame.cpp`
   5. `src/frame_support/frame_fanout.hpp`
   6. `src/frame_support/frame_fanout.cpp`
   7. `test/acquisition_error_test.cpp`
   8. `test/image_frame_test.cpp`
   9. `test/frame_fanout_test.cpp`
   10. `test/fakes/test_clock.hpp`
   11. `test/fakes/test_clock.cpp`
2. In `include/venimapping_camera/types/error.hpp` and `CMakeLists.txt`,
   only the lines that step 2-3 added are in scope. Read
   `{worktree}/{O}/scope.md`. It lists these lines with their numbers and
   text. Each other line of these two files is frozen.
3. Everything else is out of scope. This includes the camera gateway
   files, `camera_gateway_probe.cpp`, `package.xml`, `.clang-tidy`,
   `.clang-format`, `test/.clang-tidy`, `scripts/`, and the docs.

## Frozen endpoints

The runner checks each change after each stage that changes code. A
failed check starts a repair. The checks:

1. Q1, scope: each changed file is in scope, and `error.hpp` and
   `CMakeLists.txt` change only the open lines of `scope.md`.
2. S2.1 and S2.1w, build: the colcon build succeeds with no new compiler
   warning under `-Wall -Wextra -Wpedantic`.
3. T1, Q3, S2.2, and S3.2, tests: each test target has the same gtest
   cases as the run base, with the same names and count. Each case passes.
   No case is added, removed, renamed, disabled, or skipped.
4. S2.3, S3.1, and S3.3, design exit checks: `camera_gateway_probe` builds
   with no source change, `package.xml` does not change, and the frame API
   files name neither `rclcpp` nor `sensor_msgs`, also not in a comment.
5. Q5, interface: a clang AST dump of the public headers must match the
   run base. The public headers are `types/error.hpp`,
   `types/acquisition_error.hpp`, `image_frame.hpp`, and
   `frame_source.hpp`. The check resolves each type to the type that it
   names, so an alias and its type compare the same.
   1. These must not change: each public and protected declaration, its
      return and parameter types, `const`, `noexcept`, `virtual`,
      `constexpr`, `inline`, `static`, and access, the enum names and
      values, the struct fields with their order and default values, the
      friend, the copy and move rules of each class, and the order of the
      fields and of the virtual functions.
   2. A private field may change its name, but not its type or its place.
      The private `ImageFrame::stage` and its signature stay, because the
      design names it.
   3. These may change: a private member function, a private member alias,
      a parameter name, a comment, a function body, the layout, and the
      order of the functions that are not virtual. A new `[[nodiscard]]` is
      allowed. A removed one fails.
   4. In `frame_fanout.hpp`, all of `FrameFanoutClock` is frozen, and the
      `FrameFanout` members that design section 7 names: the constructor,
      the destructor, copy and move, `subscribe`, `open_admission`,
      `close_admission`, `stats`, `set_transport_lost`, and `on_message`.
      `waiting_pulls()`, the queue capacity constants, `QueueBlock`, and
      `SharedState` may change. The Fanout tests must still detect a
      waiting pull in a deterministic way, and capacity 1 to 4 must still
      be the accepted range.
   5. In `test_clock.hpp`, the `TestClock` class line and the members that
      design section 11 names are frozen. The other helpers may change.
   6. The text that `to_string` gives for each code, and for a value
      outside the codes, must not change.
   7. In `CMakeLists.txt`, what a consumer sees must not change: the
      targets and their sources, the installs, the exports, the
      `find_package` calls, each link library of a library target, and the
      `PUBLIC` and `INTERFACE` properties of a library target. A `PRIVATE`
      property and the test wiring may change.
6. Q6, suppressions: a change may not add a `NOLINT`, a `#pragma` other
   than `#pragma once`, a `DISABLED_` test, a `GTEST_SKIP`, or a `-Wno-`
   flag.
7. S3.4: `test_frame_fanout` passes under ThreadSanitizer, once per round.
8. clang-tidy and the include audit report zero findings before the next
   round starts.

The runner cannot prove that a changed test assertion still checks the
same thing. The auditors check that.

## Rules for the code

1. Follow `.clang-format`. It is based on Google style, with braces on
   their own line for out-of-line function definitions only.
2. Keep each line at 100 columns or less. `.clang-format` does not enforce
   this limit, so check it yourself.
3. Follow the naming rules in `.clang-tidy`. Constants use `kCamelCase`.
4. Keep the file banner of each file: the Filename, Purpose, and Copyright
   lines. The two banner rule lines end at exactly column 80.
5. An interface class deletes copy and move and has a protected default
   constructor, as `CameraGateway` does.
6. The include audit decides which includes stay. Do not add back an
   include that the audit removed unless the build needs it. A new use of
   a standard facility that no header supplies gets its own include.
7. Alias rule: a new `using` alias is allowed in a `.cpp` file, in the
   private `src/frame_support/` headers, in a test file, and as a private
   member of a class. A new alias at namespace level in a public header is
   not allowed, because a new name there grows the interface that the
   design defines. A private member alias may name a return or parameter
   type in a public header, because the interface check compares the type
   that the alias names.
8. Use C++23 that GCC 13 and its libstdc++ support. Use a newer idiom only
   where it makes the code clearer.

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
   blame. Run them as `git -C <worktree> ...`. Do not run a git command that
   writes. The runner commits each stage.
6. Do not use the internet.

## Rules for commands

1. Do not start a camera driver, a ROS launch, a ROS node, or any ROS
   command, for example `ros2`.
2. Do not run `colcon`, `cmake`, `make`, a compiler, clang-tidy, or the
   include audit. The runner runs them after your task.
3. The runner stops the run if a camera driver process runs after your
   task.

{shared_writing}

{shared_finishing}
