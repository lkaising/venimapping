## Task: fix the clang-tidy and include audit findings of round {round}

The runner ran `scripts/tidy.sh check` and `scripts/audit-includes.sh` after
the round {round} fixes. At least one of them reported a finding. You fix each
finding. Each change must keep test strength, all 41 frozen constants,
deterministic synchronization, the `< 30.0 s` plain controller runtime gate
(Q16), and all 109 test cases intact.

### Steps

1. Read the eight reference files in "Reference code". Your code must match
   their style.
2. Read `{worktree}/{R}/tidy-findings.md` and
   `{worktree}/{R}/include-findings.md`. Each one names the full tool report
   in the logs folder. Read the full report when a line is not clear.
3. Fix each finding with the rules below.
4. Write `{R}/static-fixes.md`.

### Rules for the include audit findings

1. Apply each verified include removal. Remove exactly the directive that the
   finding names, at the line that it gives. The line number is the line before
   any removal.
2. The audit verified all removals together. Apply them all, not a part.
3. Do not add a different include in place of a removed one.
4. If a removal is in a file out of scope, do not change the file. Write it in
   `static-fixes.md`. The gate after your stage then fails, and Logan decides.

### Rules for the clang-tidy findings

1. Fix each finding in the code so that the check passes and test behavior
   stays the same.
2. Do not add a `NOLINT` or a pragma. Q11 fails on a new one.
3. Follow the naming rules in `.clang-tidy`, `test/.clang-tidy`, and the
   reference code.
4. Keep all 41 frozen constants at file scope with their exact names, types,
   and values (including both branches of `kLifecycleRuns`), and keep all
   effective assertions per case intact.
5. If a finding is in a file out of scope, do not change the file. Write it in
   `static-fixes.md`.
6. Do not add a comment. Q12 fails if the comments of `tests` grow in the
   round.

You cannot compile, and you cannot run clang-tidy. Write C++23 that builds
cleanly with GCC 13 under `-Wall -Wextra -Wpedantic`.

### static-fixes.md

Write one table for the include removals and one for the clang-tidy findings.
Give the file, the line, the finding, and what you changed. Then list each
finding that you did not fix, with the reason.
