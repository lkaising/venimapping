## Task: repair a failed check of round {round}

The check in stage `{failed}` failed after a change of round {round}. You
run on {repair_account}. The runner gives this result:

```text
{detail}
```

The logs of the check are in `{worktree}/{logs}/`. Read `commands.log`
first. It holds each command that the runner ran, its output, and its exit
status. The gtest result files are in the `gtest` folder of the same logs
folder. The interface dump and the to_string probe of a check stage are in
its `interface` folder. A clang-tidy or include audit stage keeps the
tool report as `report.txt`.

The check ids are:

1. `Q1`: a change outside the scope, or a frozen line of `error.hpp` or
   `CMakeLists.txt`. `{worktree}/{O}/scope.md` lists the open lines.
2. `S2.1`: the colcon build of the package. The compiler errors are in
   `commands.log`.
3. `T1`: the colcon test and the test-result summary.
4. `S2.1w`: a compiler warning that the base of the round does not have.
5. `Q3`, `S2.2`, and `S3.2`: a gtest case that is new, missing, renamed,
   skipped, disabled, or failed.
6. `S2.3`: the probe source changed, or the probe did not build.
7. `S3.1`: `package.xml` names `sensor_msgs` or changed.
8. `S3.3`: a frame API file names `rclcpp` or `sensor_msgs`.
9. `Q5`: a frozen declaration, a `to_string` text, or a frozen CMake
   command differs from the run base. The detail gives the lines that
   differ, with `-` for the run base and `+` for now.
10. `Q6`: a new `NOLINT`, `#pragma`, disabled test, skipped test, or
    `-Wno-` flag.
11. `S3.4`: a case of `test_frame_fanout` failed or had a ThreadSanitizer
    report. The report is in `gtest/test_frame_fanout.txt`.
12. `clang-tidy` or `include audit`: a finding at the gate. The summary is
    `{worktree}/{R}/tidy-findings.md` or `{worktree}/{R}/include-findings.md`.

### Steps

1. Find the cause of each failure. Use the logs, the files, and the
   commits of this round. Run `git -C {worktree} log --oneline {base}..HEAD
   -- src` and `git -C {worktree} show <commit>` to see each change.
2. If one of the files that you may change causes the failure, change that
   file in the output root.
3. Keep the quality change if a small fix makes the check pass and keeps
   the behavior. Otherwise restore the changed code to its state before
   the change. `git -C {worktree} show <commit>:<path>` gives the earlier
   text.
4. If the cause is outside the files that you may change, do not change a
   file. An example is a missing tool or a sanitizer that cannot start.
5. Do not make a check pass with a change that breaks a frozen endpoint or
   a rule. Do not remove, rename, skip, or disable a test case. Do not add
   a `NOLINT` or a `#pragma`.

You still cannot compile. Follow the compile rules of the fix task. The
runner runs the failed check again after your change. If you change no
file, the runner stops the run for Logan.

Write `{R}/repairs/{id}.md` with these parts:

1. The cause, with the evidence lines from the logs.
2. Each file that you changed, and what changed.
3. Each quality change that you restored, and why.
4. If you changed no file, what Logan must do.
