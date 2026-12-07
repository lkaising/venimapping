## Task: fix the clang-tidy and include audit findings of round {round}

The runner ran `scripts/tidy.sh check` and `scripts/audit-includes.sh`
after the round {round} fixes. At least one of them reported a finding.
You fix each finding. Each change must keep the frozen fake contracts,
test strength, deterministic synchronization, and all 80 test cases
intact.

### Steps

1. Read the eight reference files in "Reference code". Your code must
   match their style.
2. Read `{worktree}/{R}/tidy-findings.md` and
   `{worktree}/{R}/include-findings.md`. Each one names the full tool
   report in the logs folder. Read the full report when a line is not
   clear.
3. Fix each finding with the rules below.
4. Write `{R}/static-fixes.md`.

### Rules for the include audit findings

1. Apply each verified include removal. Remove exactly the directive that
   the finding names, at the line that it gives. The line number is the
   line before any removal.
2. The audit verified all removals together. Apply them all, not a part.
3. Do not add a different include in place of a removed one.
4. If a removal is in a file out of scope, do not change the file. Write
   it in `static-fixes.md`. The gate after your stage then fails, and
   Logan decides.

### Rules for the clang-tidy findings

1. Fix each finding in the code. Change the code so that the check passes
   and the test behavior and fake contracts stay the same.
2. Do not add a `NOLINT` or a pragma. The Q11 check fails on a new one.
3. Follow the naming rules in `.clang-tidy`, `test/.clang-tidy`, and the
   reference code.
4. A fix in `fake_frame_source.hpp` or `fake_camera_gateway.hpp` must keep
   every frozen declaration that the Q7 check compares. If the only fix
   changes a frozen fake declaration, do not apply it; write it in
   `static-fixes.md`, so that Logan can decide.
5. Keep all 13 frozen test constants (and both branches of
   `kLifecycleRuns`) and all effective assertions per case intact.
6. If a finding is in a file out of scope, do not change the file. Write
   it in `static-fixes.md`.
7. Do not add a comment. The Q12 check fails if the comments of a group
   grow in the round.

You cannot compile, and you cannot run clang-tidy. Write C++23 that builds
cleanly with GCC 13 under `-Wall -Wextra -Wpedantic`.

### static-fixes.md

Write one table for the include removals and one for the clang-tidy
findings. Give the file, the line, the finding, and what you changed. Then
list each finding that you did not fix, with the reason.
