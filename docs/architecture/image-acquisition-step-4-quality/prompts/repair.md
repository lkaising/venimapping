## Task: repair a failed check of round {round}

The check in stage `{failed}` failed after a change of round {round}. You
run on {repair_account}. The runner gives the end of this result:

```text
{detail}
```

The logs of the check are in `{worktree}/{logs}/`. Read `checks.md` first.
It holds the full result of each check. Then read `commands.log`. It holds
each command that the runner ran, its output, and its exit status. The
same logs folder also holds these folders:

1. `gtest`: the gtest result file and the test output of each target.
2. `repeat`: the gtest result file of each repeated run of
   `test_vimbax_frame_source`.
3. `interface`: the clang AST dump of the Q7 check.
4. `strength`: the constant values and the assertion counts of the Q8
   check.
5. `model`: the configure output and the build model of the Q9 check.
6. `metrics`: the comment counts of the Q12 check and the clang-tidy
   complexity report of the Q13 check.

A clang-tidy or include audit stage keeps the tool report as `report.txt`.

The check ids are:

1. `Q1`: a change outside the scope.
2. `Q2`: the colcon build of the package. The compiler errors are in
   `commands.log`.
3. `Q3`: a compiler warning that the base of the round does not have.
4. `Q4`: `colcon test` failed, or a gtest case is new, missing, renamed,
   skipped, disabled, or failed.
5. `Q5`: a required `Adapter.*` case or a case of steps 2 and 3 did not
   pass.
6. `Q6`: `test_vimbax_frame_source` failed in one of 5 runs. The detail
   names the run and its cases.
7. `Q7`: a frozen declaration of `vimbax_frame_source.hpp` differs from the
   run base. The detail gives the lines that differ, with `-` for the run
   base and `+` for now.
8. `Q8`: a frozen test constant changed its name, type, or value, or a
   case has fewer `EXPECT_` and `ASSERT_` calls than at the run base.
9. `Q9`: what other packages or the install see changed. The detail names
   the target and the item.
10. `Q10`: a CMake layout rule of design section 12 broke. The detail
    names the rule.
11. `Q11`: a new `NOLINT`, warning pragma, disabled test, or skipped test.
12. `Q12`: a group has more comment lines or comment words than at the
    base of the round. The detail gives the counts.
13. `Q13`: the total cognitive complexity of a group rose above the base
    of the round. The detail gives the totals and the functions.
14. `Q14`: the installed manifest, the installed export file, the frame
    API grep, or the probe source.
15. `clang-tidy` or `include audit`: a finding at the gate. The summary is
    `{worktree}/{R}/tidy-findings.md` or `{worktree}/{R}/include-findings.md`.

### Steps

1. Find the cause of each failure. Use the logs, the files, and the
   commits of this round. Run
   `git -C {worktree} log --oneline {base}..HEAD -- src` and
   `git -C {worktree} show <commit>` to see each change.
2. If one of the files that you may change causes the failure, change that
   file in the output root.
3. Keep the quality change if a small fix makes the check pass and keeps
   the behavior. Otherwise restore the changed code to its state before
   the change. `git -C {worktree} show <commit>:<path>` gives the earlier
   text.
4. For Q12, remove comments until each group is back at the count of the
   base of the round or below. Remove a comment that restates the code or
   the design first. Do not delete a protected comment.
5. For Q13, simplify the code that the change made more complex, or
   restore it.
6. If the cause is outside the files that you may change, do not change a
   file. An example is a missing tool.
7. Do not make a check pass with a change that breaks the interface, a
   frozen test value, or a rule. Do not remove, rename, skip, or disable a
   test case. Do not remove an assertion. Do not add a `NOLINT` or a
   pragma.

You still cannot compile. Follow the compile rules of the fix task. The
runner runs the failed check again after your change. If you change no
file, the runner stops the run for Logan.

Write `{R}/repairs/{id}.md` with these parts:

1. The cause, with the evidence lines from the logs.
2. Each file that you changed, and what changed.
3. Each quality change that you restored, and why.
4. If you changed no file, what Logan must do.
