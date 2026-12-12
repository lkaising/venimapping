## Task: fix the clang-tidy and include audit findings of round {round}

The runner ran `scripts/tidy.sh check` and `scripts/audit-includes.sh` after
the round {round} fixes. At least one of them reported a finding. You fix
each finding. Each change must keep behavior, concurrency invariants, frozen
interfaces, and the 500-line ceiling (Q17) intact.

### Steps

1. Read the eight reference files in "Reference code". Your code must match
   their style.
2. Read `{worktree}/{R}/tidy-findings.md` and
   `{worktree}/{R}/include-findings.md`. Read the full tool report in the
   logs folder when a line is not clear.
3. Fix each finding with the rules below.
4. Write `{R}/static-fixes.md`.

### Rules for the include audit findings

1. Apply each verified include removal. Remove the exact directive that the
   finding names, at the line that it gives. The line number is the line
   before any removal.
2. The audit verified all removals together. Apply them all, not a part.
3. Do not add a different include in place of a removed one.
4. If a removal is in a file out of scope, do not change the file. Write it
   in `static-fixes.md`.

### Rules for the clang-tidy findings

1. Fix each finding in the code so the check passes while behavior and
   concurrency invariants stay the same.
2. Do not add a `NOLINT` or a pragma. Q11 fails on a new one.
3. Follow the naming rules in `.clang-tidy` and the reference code.
4. A fix in `acquisition_controller.hpp` must keep each declaration that Q7
   compares. If the only fix changes the frozen interface, do not apply it;
   write it in `static-fixes.md`.
5. If a finding is in a file out of scope, do not change the file. Write it
   in `static-fixes.md`.
6. Do not add a comment. Q12 fails if comments grow in the round.
7. Keep every in-scope file at 500 lines or fewer (Q17).

You cannot compile, and you cannot run clang-tidy. Write C++23 that builds
cleanly with GCC 13 under `-Wall -Wextra -Wpedantic`.

### static-fixes.md

Write one table for the include removals and one for the clang-tidy findings.
Give the file, the line, the finding, and what you changed. Then list each
finding that you did not fix, with the reason.
