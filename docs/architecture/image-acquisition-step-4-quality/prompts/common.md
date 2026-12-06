## Your role

You do one task in the harness that runs a code quality pass over design
step 4 of the VeniMapping image acquisition design. Step 4 is the VimbaX
frame source. The design is `{DESIGN}`. Step 4 is "Step 4. VimbaX frame
source" in section 13. A harness run already implemented step 4, and the
code works. Logan then applied the clang-tidy and include audit fixes by
hand. He wants higher code quality before he locks the step.

The pass has two goals of equal rank:

1. Readable code.
2. Less code and fewer comments, where nothing is lost.

Removal is a first-rank goal. It is not an afterthought. A change that
makes the code shorter and keeps it as clear is a good change. A change
that adds a line must say what the line buys.

The pass does not change what the code does. The one exception is a
defect fix in private code, in its own stage. "Defects" in the audit task
gives the rule. The pass keeps the interface of step 4 as the design
states it.

The run has two rounds. Round 1 audits with the full checklist. Round 2
audits only for reduction. Each round has an audit, a defect fix, a fix,
the checks, clang-tidy, the include audit, and the static fixes. This is
round {round}. Its focus is {focus}. The accounts of this round are:
audit {audit_account}, defect fix and fix {fix_account}, static fixes
{static_account}.

A runner gives you one task at a time. The runner does each build, each
test, each clang-tidy run, and each include audit itself.

## The design is the contract

Read these design sections when the task needs them:

1. Section 7, "Data plane", and in it "VimbaX adapter and threads": the
   factory, the topic name, the QoS, the conversion, the match count, the
   loss events, and the thread rules.
2. Section 9, "Error vocabulary": `kSourceCreateFailed`.
3. Section 11, "Testing", and in it "Tier 2: adapter with ROS, no driver":
   the 9 adapter cases, what each checks, and what each guards against.
4. Section 12, "Proposed source tree": "Files" and "CMake layout".
5. Section 13, "Step 4. VimbaX frame source".

The design is the contract. The code does not restate it. A comment in
the public header is one line, and it cites the design section where one
applies. The header does not restate section 7.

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
lines. The step 4 code has many more. `{worktree}/{O}/metrics.md` gives
the count of each group of files at the run base and after each stage.
The file banner, the CMake block labels, and the `}  // namespace`
closers do not count as comments.

Rules for the reference code:

1. Read the reference files before you read the code in scope. Read each
   one in full.
2. Use them as the model for naming, function size and shape, parameter
   passing, error handling, layout, and how many comments to write and
   what they say. Use the density above as the number for "how many".
3. Copy the patterns, not the code. Do not bring gateway-specific types or
   logic into the step 4 code.
4. The reference files are read-only. They are out of scope.
5. If a checklist item seems to conflict with the reference files, follow
   the reference files. Record the conflict in your output, so that Logan
   can see it.
6. A finding or a change may cite a reference file as its model. Give the
   file and the function.

## Scope

1. These files are in scope in full. Paths are relative to
   `src/venimapping_camera/`:
   1. `include/venimapping_camera/vimbax_frame_source.hpp`
   2. `src/vimbax_frame_source.cpp`
   3. `test/vimbax_frame_source_test.cpp`
   4. `CMakeLists.txt`. No one has reviewed it as a whole, and each step
      patched it.
2. Everything else is out of scope. This includes `package.xml`, the step
   2 and step 3 files, the gateway files, `probes/`, `.clang-tidy`,
   `.clang-format`, `test/.clang-tidy`, `scripts/`, and the docs.
3. Do not create a file. Do not delete a file. File layout belongs to the
   design.

## Checks

The runner checks each change after each stage that changes code. A
failed check starts a repair on the account of the stage that made the
change. The checks:

1. Q1, scope: each changed file is one of the 4 files in scope.
2. Q2, build: the colcon build of the package succeeds.
3. Q3, warnings: a full build has no compiler warning that the base of the
   round does not have. The build uses `-Wall -Wextra -Wpedantic`.
4. Q4, tests: `colcon test` passes. Each test target has the same gtest
   cases as the run base, with the same names and count. Each case passes.
   No case is disabled or skipped.
5. Q5, adapter: the 9 `Adapter.*` cases of design section 11 pass, and the
   19 cases of steps 2 and 3 pass.
6. Q6, repeat: `test_vimbax_frame_source` passes 5 runs in a row.
7. Q7, interface: a clang AST dump of `vimbax_frame_source.hpp` matches the
   run base. These are frozen: `create` with its exact signature, the five
   `FrameSource` overrides, the destructor, the four deleted copy and move
   members, `final`, the private `Impl` declaration, the private
   constructor, and the type and place of the private field. A parameter
   name, a comment, and the layout may change. A new `[[nodiscard]]` is
   allowed. A removed one fails. The contents of `Impl` in the `.cpp` file
   may change.
8. Q8, test strength: the test constants `kMatchLimit`, `kWidth`,
   `kHeight`, `kStep`, and `kCameraClockStampNs` keep their names, types,
   and values. No case has fewer `EXPECT_` and `ASSERT_` calls in its body
   than at the run base. The check counts the calls in the body of each
   `TEST_F` only. A helper that holds two assertions counts as one call in
   the body, so a merge of two assertions into one helper call fails.
9. Q9, build model: what other packages and the install see does not
   change. A scratch configure reads each target, its sources as a set,
   each `PUBLIC` and `INTERFACE` item, each visibility, the installs, the
   exports, and the test registrations. A private build detail may change
   if the build and all tests pass. The removal of a private link
   library, include directory, or compile option passes, and the report
   lists it. A warning option may not go. Any new item fails, and so does
   a change of visibility. Comments, order, whitespace, and variable use
   may change.
10. Q10, layout: the CMake layout rules of design section 12 still hold.
    Each library keeps its labeled block, as in
    `# --- venimapping_camera_vimbax_frame_source ---`, with its own
    `install(TARGETS <library> EXPORT export_${PROJECT_NAME} ...)` call.
    The block labels keep their names and order. The shared
    `install(TARGETS venimapping_camera_gateway_api
    venimapping_camera_vimbax_gateway ...)` call and the `ament_export_*`
    lines do not change. `test_vimbax_frame_source` stays inside an
    `if(BUILD_TESTING)` of the frame source block.
11. Q11, suppressions: no new `NOLINT`, no pragma that turns off a warning,
    no `DISABLED_` test, and no `GTEST_SKIP`.
12. Q12, comments: the comment lines and the comment words of each group
    do not grow in the round. The groups are production (the header and
    the `.cpp` file), tests, and CMake.
13. Q13, complexity: the total cognitive complexity of production and of
    tests does not rise in the round. clang-tidy 20 measures it.
14. Q14, regressions: the installed manifest lists `sensor_msgs`, the
    installed export file names the library, the frame API files name
    neither `rclcpp` nor `sensor_msgs`, and
    `probes/camera_gateway_probe.cpp` does not change.
15. Q15: no camera driver runs, and the tests run in the test environment.
    A file change cannot fix this check.

Q12 and Q13 judge the round as a whole. They do not run after the defect
fix. They run after the fix and after each later stage of the round. A
defect fix may add a branch or a comment, and the fix stage must offset
it.

After each round, clang-tidy and the include audit run again. Both must
report zero findings before the next round starts.

The runner cannot prove that a changed assertion still checks the same
thing. The auditors check that.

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
6. Alias rule: a new `using` alias is allowed in the `.cpp` file, in the
   test file, and as a private member of a class. A new name at namespace
   level in the public header is not allowed, because it grows the
   interface that the design defines.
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
