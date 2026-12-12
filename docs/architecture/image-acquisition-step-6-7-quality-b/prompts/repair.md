## Task: repair a failed check of round {round}

The check in stage `{failed}` failed after a change of round {round}. You run
on {repair_account}. The runner gives the end of this result:

```text
{detail}
```

The logs of the check are in `{worktree}/{logs}/`. Read `checks.md` first. It
holds the full result of each check (including in the `sanitize` stage). Then
read `commands.log`. Depending on the stage, the same logs folder also holds:

1. `gtest`: gtest XML files and outputs from `colcon test`.
2. `repeat/<target>/`: gtest XML files of each repeated run
   (`repeat/test_acquisition_controller/` and
   `repeat/test_acquisition_controller_stress/`).
3. `gtest-thread/` and `gtest-address/`: in `rN-sanitize`, gtest XML files and
   outputs with any ThreadSanitizer, deadlock, AddressSanitizer, or
   LeakSanitizer reports.
4. `interface`: clang AST dump of Q7.
5. `strength`: constant probe logs (`probe_*.log`), evaluated values, and
   helper-aware assertion counts (`strength.json`) of Q8.
6. `metrics`: comment counts of Q12 and clang-tidy complexity report of Q13.

A clang-tidy or include audit stage keeps the tool report as `report.txt`.

The check ids are:

1. `Q1`: a change outside Pass B's 6 test files in scope.
2. `Q2`: the colcon build of `venimapping_camera`. Compiler errors are in
   `commands.log`.
3. `Q3`: a new compiler warning beyond the base of the round.
4. `Q4`: `colcon test` failed, or a gtest case is new, missing, renamed,
   skipped, disabled, or failed.
5. `Q5`: a required case among the 109 cases across all 6 test targets did not
   pass, or `test_acquisition_controller` has an extra case beyond 59.
6. `Q6`: `test_acquisition_controller` or
   `test_acquisition_controller_stress` failed in one of 5 repeated runs. Read
   `repeat/<target>/` for the failing run.
7. `Q7`: a frozen declaration in `fake_frame_source.hpp`,
   `fake_camera_gateway.hpp`, `acquisition_controller.hpp`, or
   `controller_test_access.hpp` differs from the run base.
8. `Q8`: one of the 41 frozen constants moved, changed name, type, or value, or
   one of the 81 `Controller.*` / `ControllerStress.*` cases has fewer
   effective assertions than at the run base. Read `strength/strength.json`.
9. `Q11`: a new `NOLINT`, warning pragma, disabled test, skipped test, gtest
   filter, or `-Wno-` flag.
10. `Q12`: `tests` has more comment lines or comment words than at the base of
    the round.
11. `Q13`: total cognitive complexity of `tests` rose above the base of the
    round.
12. `Q14`: `check_consumer` or `check_probe` failed.
13. `Q16`: plain `test_acquisition_controller` took 30.0 s or more (or wrote no
    valid runtime) in the main run or one of the 5 plain repeat runs. Read
    `gtest/` and `repeat/test_acquisition_controller/`.
14. `tsan` or `asan`: in `rN-sanitize`, a ThreadSanitizer, deadlock,
    AddressSanitizer, LeakSanitizer, build error, test failure, or timeout on
    the 81 controller + stress cases.
15. `clang-tidy` or `include audit`: a finding at the gate. The summary is
    `{worktree}/{R}/tidy-findings.md` or `{worktree}/{R}/include-findings.md`.

### Steps

1. Find the cause of each failure. Use `checks.md`, the logs, the files, and
   the commits of this round. Run
   `git -C {worktree} log --oneline {base}..HEAD -- src` and
   `git -C {worktree} show <commit>` to see each change.
2. If one of the 6 in-scope files causes the failure, change that file in the
   output root.
3. Keep the quality change if a small fix makes the check pass and keeps test
   strength and synchronization safety intact. Otherwise restore the changed
   code to its state before the change.
4. For Q8, restore any moved or modified frozen constant to file scope with its
   exact baseline definition, or restore missing assertions.
5. For Q12, remove comments until `tests` is at or below the round base. Do not
   delete a protected comment.
6. For Q13, simplify the code that raised complexity, or restore it.
7. For Q16, find what slowed down plain `test_acquisition_controller` (for
   example added sleeps or longer wait bounds) and fix or restore it.
8. For `tsan` or `asan`, verify thread safety in the tests (for example
   `exited` before `Rig`, bounded join in `~LimitedThread`, `kWaitLimit * 2` on
   `start_gate`, and thread binding in `bound_init()`).
9. If the cause is outside the 6 files in scope, change no file.
10. Do not make a check pass by changing a frozen constant, weakening an
    assertion, lowering an iteration count, removing or disabling a test case,
    or adding a `NOLINT` or pragma.

You still cannot compile. Follow the compile rules of the fix task. If you
change no file, the runner stops the run for Logan.

Write `{R}/repairs/{id}.md` with these parts:

1. The cause, with the evidence lines from the logs.
2. Each file that you changed, and what changed.
3. Each quality change that you restored, and why.
4. If you changed no file, what Logan must do.
