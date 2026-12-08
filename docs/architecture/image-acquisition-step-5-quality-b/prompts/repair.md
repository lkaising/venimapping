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
4. `interface`: the clang AST dump of the Q7 fake contract check.
5. `strength`: the constant probe logs (`probe_*.log`), evaluated values,
   and helper-aware assertion counts (`strength.json`) of the Q8 check.
6. `metrics`: the comment counts of the Q12 check and the clang-tidy
   complexity report of the Q13 check.

A clang-tidy or include audit stage keeps the tool report as `report.txt`.

The check ids are:

1. `Q1`: a change outside Pass B's 11 files in scope.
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
7. `Q7`: a frozen fake declaration in `fake_frame_source.hpp` or
   `fake_camera_gateway.hpp` differs from the run base. The detail gives
   the lines that differ, with `-` for the run base and `+` for now.
8. `Q8`: one of the 13 frozen test constants changed its name, type, or
   value, or one of the 52 `Controller.*` / `ControllerStress.*` cases has
   fewer effective assertions (direct + helper-aware) than at the run base.
   Read `strength/strength.json`.
9. `Q11`: a new `NOLINT`, warning pragma, disabled test, skipped test,
   gtest filter, or `-Wno-` flag.
10. `Q12`: a group (`fakes` or `tests`) has more comment lines or comment
    words than at the base of the round. The detail gives the counts.
11. `Q13`: the total cognitive complexity of `fakes` or `tests` rose above
    the base of the round. The detail gives the totals and the functions.
12. `Q14`: `test/installed_consumer` configure/build or
    `probes/camera_gateway_probe.cpp` / installed probe check.
13. `tsan` or `asan`: in `rN-sanitize`, a ThreadSanitizer (including lock
    order inversion / deadlock under `detect_deadlocks=1`),
    AddressSanitizer, LeakSanitizer, build error, test failure, or timeout
    in `test_acquisition_controller` or
    `test_acquisition_controller_stress`. Read `checks.md`,
    `gtest-thread/`, and `gtest-address/`.
14. `clang-tidy` or `include audit`: a finding at the gate. The summary is
    `{worktree}/{R}/tidy-findings.md` or `{worktree}/{R}/include-findings.md`.

### Steps

1. Find the cause of each failure. Use `checks.md`, the logs, the files,
   and the commits of this round. Run
   `git -C {worktree} log --oneline {base}..HEAD -- src` and
   `git -C {worktree} show <commit>` to see each change.
2. If one of the files that you may change causes the failure, change that
   file in the output root.
3. Keep the quality change if a small fix makes the check pass and keeps
   test strength, synchronization safety, and fake contracts intact.
   Otherwise restore the changed code to its state before the change.
   `git -C {worktree} show <commit>:<path>` gives the earlier text.
4. For Q12, remove comments until each group is back at the count of the
   base of the round or below. Remove a comment that restates the code or
   the design first. Do not delete a protected comment.
5. For Q13, simplify the code that the change made more complex, or
   restore it.
6. For `tsan` or `asan`, verify thread safety in the fakes and tests
   (for example `exited` declared before `Rig`, bounded join in
   `~LimitedThread`, `kWaitLimit * 2` on `start_gate`, and proper locking
   in `FakeCameraGateway` / `FakeFrameSource`).
7. If the cause is outside the files that you may change, do not change a
   file. An example is a missing tool or a running driver process.
8. Do not make a check pass with a change that breaks a frozen fake
   contract, changes a frozen test constant, weakens an assertion, lowers
   an iteration count, or breaks a rule. Do not remove, rename, skip, or
   disable a test case. Do not add a `NOLINT` or a pragma.

You still cannot compile. Follow the compile rules of the fix task. The
runner runs the failed check again after your change. If you change no
file, the runner stops the run for Logan.

Write `{R}/repairs/{id}.md` with these parts:

1. The cause, with the evidence lines from the logs.
2. Each file that you changed, and what changed.
3. Each quality change that you restored, and why.
4. If you changed no file, what Logan must do.
