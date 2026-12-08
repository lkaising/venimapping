## Task: repair a failed check

The check in stage `{failed}` failed. The runner gives the end of this
result:

```text
{detail}
```

The logs of the check are in `{worktree}/{logs}/`. Read `checks.md` first.
It holds the full result of each check. Then read `commands.log`. It holds
each command that the runner ran, its output, and its exit status. In the
logs of a build stage, the gtest result files and the test output of each
target are in the `gtest` folder, and the gtest result file of each
repeated run of `test_acquisition_controller` is in the `repeat` folder. In
the logs of a sanitize stage, the gtest result file and the test output of
`test_acquisition_controller` are in the `gtest-thread` and
`gtest-address` folders. A sanitizer report is in the test output, between
the `[ RUN      ]` line and the end line of its case.

The check ids are:

1. `build`: the colcon build of the package. Compiler errors are in
   `commands.log`.
2. `test`: the colcon test and the test-result summary.
3. `controller-cases`: a required `Controller.*` case is missing, skipped,
   disabled, or failed, or `test_acquisition_controller` has a case that
   the design does not name for step 5.
4. `earlier-cases`: a case of steps 2 to 4 no longer passes.
5. `repeat`: `test_acquisition_controller` failed in one of the repeated
   runs. The detail names the run and its cases.
6. `no-ros`: the scratch configure of the package failed, the
   configure-time check in the step 5 block did not run, the acquisition
   target links `rclcpp`, or its compile commands have a ROS include path.
7. `consumer`: `test/installed_consumer` did not configure or build with
   `install/setup.bash` sourced, or its link has an undefined symbol.
8. `cmake`: a CMake layout rule of design section 12 is broken. The detail
   names the rule.
9. `header-scope`: the header names `get_image` or `GetImageOptions`
   outside a comment.
10. `suppression`: a new file has `NOLINT`, a pragma that turns off a
    warning, or a disabled or skipped test.
11. `warnings`: a compiler warning that the run base does not have.
12. `tsan`: a required case failed or did not run under ThreadSanitizer, or
    ThreadSanitizer reported.
13. `asan`: a required case failed or did not run under AddressSanitizer,
    or AddressSanitizer reported.

A detail that says that ctest stopped a target at its timeout means that
the target ran longer than its ctest timeout and wrote no gtest XML.
The ctest `TIMEOUT` of `test_acquisition_controller` is not a design
value. The design gives none, so a repair may change it.

The checks `test-env` and `no-driver`, and a sanitizer that cannot start,
cannot fail into a repair. A file change cannot fix them.

Do these steps:

1. Find the cause of each failure. Use the logs, the files, and the design.
2. If one of the files that you may change causes the failure, change that
   file in the output root. Make the smallest change that makes the failed
   check pass.
3. If the cause is outside those files, do not change a file. An example
   is a missing tool.
4. Do not change a file to make a check pass if the change contradicts the
   design. Do not remove, skip, weaken, or disable a required case. Do not
   change a design value, a limit, or a tolerance. Do not hide or suppress
   a sanitizer report.
5. Do not add a part that the design does not name. The scope of step 5 is
   in "The scope of step 5" above.
6. Read the design sections in "Your role" for the rule that the failed
   case guards. Section 11 gives the "Checks" and "Guards against" columns
   of each case and the steps below the tables.
7. You still cannot compile. Write C++23 that builds cleanly with GCC 13
   under `-Wall -Wextra -Wpedantic`, and include each header that you use.

The runner runs the build, the tests, and each check again after your
change. After a sanitize failure, it also runs both sanitizers again. If
you change no file, the runner stops the run for Logan.

Write `{O}/repairs/{id}.md` with these parts:

1. The cause, with the evidence lines from the logs.
2. Each file that you changed, and what changed.
3. If you changed no file, what Logan must do.
4. Each place where the design is unclear or conflicts with the code, and
   what you did.
