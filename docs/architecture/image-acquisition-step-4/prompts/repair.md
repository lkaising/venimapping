## Task: repair a failed check

The check in stage `{failed}` failed. The runner gives the end of this
result:

```text
{detail}
```

The logs of the check are in `{worktree}/{logs}/`. Read `checks.md` first.
It holds the full result of each check. Then read `commands.log`. It holds each command that the runner ran, its output, and its exit
status. The gtest result files and the test output of each target are in
the `gtest` folder of the same logs folder. The gtest result file of each
repeated run of `test_vimbax_frame_source` is in the `repeat` folder.

The check ids are:

1. `build`: the colcon build of the package. Compiler errors are in
   `commands.log`.
2. `test`: the colcon test and the test-result summary.
3. `adapter-cases`: a required `Adapter.*` case is missing, skipped,
   disabled, or failed, or `test_vimbax_frame_source` has a case that the
   design does not name.
4. `earlier-cases`: a case of steps 2 and 3 no longer passes.
5. `repeat`: `test_vimbax_frame_source` failed in one of the repeated runs.
   The detail names the run and its cases.
6. `manifest`: `ros2 pkg xml venimapping_camera -t depend` does not list
   `sensor_msgs`, or the `package.xml` diff adds more than
   `<depend>sensor_msgs</depend>`.
7. `cmake`: a CMake layout rule of design section 12 is broken. The detail
   names the rule.
8. `suppression`: a new file has `NOLINT`, a pragma that turns off a
   warning, or a disabled or skipped test.
9. `export`: the installed export files do not name
   `venimapping_camera_vimbax_frame_source`, or the header is not installed.
10. `warnings`: a compiler warning that the run base does not have.
11. `ros-free`: a frame API file names `rclcpp` or `sensor_msgs`.
12. `probe`: the probe source changed, or the probe did not build.

The checks `test-env` and `no-driver` cannot fail into a repair. A file
change cannot fix them.

Do these steps:

1. Find the cause of each failure. Use the logs, the files, and the design.
2. If one of the files that you may change causes the failure, change that
   file in the output root. Make the smallest change that makes the failed
   check pass.
3. If the cause is outside those files, do not change a file. An example
   is a missing tool.
4. Do not change a file to make a check pass if the change contradicts the
   design. Do not remove, skip, weaken, or disable a required case. Do not
   change a design value, for example the 2 s limit of
   `Adapter.QosMatches` or the 1 s stamp limit.
5. Do not add a part that the design does not name. The scope of step 4 is
   in "The scope of step 4" above.
6. Read the compile rules in the implement task again. You still cannot
   compile. A case that fails in a later run often waits for discovery or
   for a message without a loop. Wait until the condition holds, with the
   limit of the design.

The runner runs the build, the tests, and each check again after your
change. If you change no file, the runner stops the run for Logan.

Write `{O}/repairs/{id}.md` with these parts:

1. The cause, with the evidence lines from the logs.
2. Each file that you changed, and what changed.
3. If you changed no file, what Logan must do.
