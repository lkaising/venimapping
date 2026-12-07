## Task: repair a failed check of round {round}

The check in stage `{failed}` failed after a change of round {round}. You
run on {repair_account}. The runner gives the end of this result:

```text
{detail}
```

The logs of the check are in `{worktree}/{logs}/`. Read `checks.md` first.
It holds the full result of each check (including in the `sanitize`
stage). Then read `commands.log`. It holds each command that the runner
ran, its output, and its exit status. Depending on the stage, the same
logs folder also holds these folders:

1. `gtest`: the gtest result file and the test output of each target from
   `colcon test`.
2. `repeat/<target>/`: the gtest result files of each repeated run, in
   separate per-target folders (`repeat/test_acquisition_controller/` and
   `repeat/test_acquisition_controller_stress/`).
3. `gtest-thread/` and `gtest-address/`: in a `sanitize` stage
   (`rN-sanitize`), the gtest result files and full test outputs (with any
   ThreadSanitizer, deadlock, AddressSanitizer, or LeakSanitizer reports)
   of `test_acquisition_controller` and
   `test_acquisition_controller_stress` under each sanitizer.
4. `interface`: the clang AST dump of the Q7 check.
5. `model`: the configure output and the build model of the Q9 check.
6. `metrics`: the comment counts of the Q12 check and the clang-tidy
   complexity report of the Q13 check.

A clang-tidy or include audit stage keeps the tool report as `report.txt`.

The check ids are:

1. `Q1`: a change outside the scope, or a change in `CMakeLists.txt`
   outside the open step 5 hunks listed in `{worktree}/{O}/scope.md`.
2. `Q2`: the colcon build of `venimapping_camera`. The compiler errors are
   in `commands.log`.
3. `Q3`: a compiler warning that the base of the round does not have.
4. `Q4`: `colcon test` failed, or a gtest case is new, missing, renamed,
   skipped, disabled, or failed.
5. `Q5`: a required case among the 80 cases across all 6 test targets did
   not pass, or `test_acquisition_controller` has an extra case.
6. `Q6`: `test_acquisition_controller` or
   `test_acquisition_controller_stress` failed in one of 5 repeated runs.
   Read `repeat/<target>/` for the failing run.
7. `Q7`: a frozen declaration of `acquisition_controller.hpp` or
   `controller_test_access.hpp` differs from the run base. The detail
   gives the lines that differ, with `-` for the run base and `+` for now.
8. `Q9`: what other packages or the install see changed. The detail names
   the target and the item.
9. `Q10`: a CMake layout rule of design section 12 broke. The detail names
   the rule.
10. `Q11`: a new `NOLINT`, warning pragma, disabled test, skipped test,
    gtest filter, or `-Wno-` flag.
11. `Q12`: a group (`production` or `cmake`) has more comment lines or
    comment words than at the base of the round. The detail gives the
    counts.
12. `Q13`: the total cognitive complexity of `production` rose above the
    base of the round. The detail gives the totals and the functions.
13. `Q14`: one of Pass A's step 5 or earlier regression checks failed:
    `no-ros` (configure-time `LINK_LIBRARIES` check in the
    `venimapping_camera_acquisition` block, `rclcpp` in `LINK_LIBRARIES`,
    or ROS include paths on its compile commands), `consumer`
    (`test/installed_consumer` configure or build failed or has undefined
    symbols), `header-scope` (`acquisition_controller.hpp` names
    `get_image` or `GetImageOptions` outside comments), `export`
    (`venimapping_camera_acquisition` missing from exports or
    `acquisition_controller.hpp` not installed), `grep` (`rclcpp` or
    `sensor_msgs` found in frame API or acquisition production paths), or
    `probe` (`probes/camera_gateway_probe.cpp` changed or probe missing).
14. `tsan` or `asan`: in `rN-sanitize`, a ThreadSanitizer (including lock
    order inversion / deadlock under `detect_deadlocks=1`),
    AddressSanitizer, LeakSanitizer, build error, test failure, or timeout
    in `test_acquisition_controller` or
    `test_acquisition_controller_stress`. Read `checks.md`,
    `gtest-thread/`, and `gtest-address/`.
15. `clang-tidy` or `include audit`: a finding at the gate. The summary is
    `{worktree}/{R}/tidy-findings.md` or `{worktree}/{R}/include-findings.md`.

### Steps

1. Find the cause of each failure. Use `checks.md`, the logs, the files,
   and the commits of this round. Run
   `git -C {worktree} log --oneline {base}..HEAD -- src` and
   `git -C {worktree} show <commit>` to see each change.
2. If one of the files that you may change causes the failure, change that
   file in the output root.
3. Keep the quality change if a small fix makes the check pass and keeps
   the behavior and concurrency invariants. Otherwise restore the changed
   code to its state before the change.
   `git -C {worktree} show <commit>:<path>` gives the earlier text.
4. For Q12, remove comments until each group is back at the count of the
   base of the round or below. Remove a comment that restates the code or
   the design first. Do not delete a protected comment.
5. For Q13, simplify the code that the change made more complex, or
   restore it.
6. For `tsan` or `asan`, verify every invariant in "Step 5 concurrency and
   design invariants" of "Your role" (single-mutex `ControlBlock`, lock
   order `ControlBlock::mutex_` -> `RequestState::mutex`, notify under
   lock, `shared_ptr<ControlBlock>` pinning, `LeaseLink` close before
   atomic exchange, and worker-only `StreamSession`).
7. If the cause is outside the files that you may change, do not change a
   file. An example is a missing tool or a running driver process.
8. Do not make a check pass with a change that breaks the frozen
   interface, weakens an invariant, or breaks a rule. Do not add a
   `NOLINT` or a pragma.

You still cannot compile. Follow the compile rules of the fix task. The
runner runs the failed check again after your change. If you change no
file, the runner stops the run for Logan.

Write `{R}/repairs/{id}.md` with these parts:

1. The cause, with the evidence lines from the logs.
2. Each file that you changed, and what changed.
3. Each quality change that you restored, and why.
4. If you changed no file, what Logan must do.
