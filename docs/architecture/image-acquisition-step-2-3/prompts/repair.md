## Task: repair a failed check

The check in stage `{failed}` failed. The runner gives this result:

```text
{detail}
```

The logs of the check are in `{worktree}/{logs}/`. Read `commands.log`
first. It holds each command that the runner ran, its output, and its exit
status. The gtest result files and the test output of each target are in
the `gtest` folder of the same logs folder.

The check ids are:

1. `S2.1`: the colcon build of the package. Compiler errors are in
   `commands.log`.
2. `T1`: the colcon test and the test-result summary.
3. `S2.1w`: a compiler warning that the run base does not have.
4. `S2.2` and `S3.2`: a required gtest case that is missing, skipped,
   disabled, or failed.
5. `S2.3`: the probe source changed, or the probe did not build.
6. `S3.1`: `package.xml` names `sensor_msgs` or changed.
7. `S3.3`: a frame API file names `rclcpp` or `sensor_msgs`.
8. `S3.4`: a case of `test_frame_fanout` failed or had a ThreadSanitizer
   report. The report is in `gtest/test_frame_fanout.txt`.

Do these steps:

1. Find the cause of each failure. Use the logs, the files, and the design.
2. If one of the files that you may change causes the failure, change that
   file in the output root.
3. If the cause is outside those files, do not change a file. An example
   is a missing tool or a sanitizer that cannot start.
4. Do not change a file to make a check pass if the change contradicts the
   design. Do not remove, skip, or disable a required case.
5. Read the compile rules in the implement task again. You still cannot
   compile.

The runner runs the build, the tests, and the failed check again after
your change. If you change no file, the runner stops the run for Logan.

Write `{O}/repairs/{id}.md` with these parts:

1. The cause, with the evidence lines from the logs.
2. Each file that you changed, and what changed.
3. If you changed no file, what Logan must do.
