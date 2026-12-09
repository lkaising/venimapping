## Task: answer the review findings

You implemented step 7. Codex, Claude, and Gemini reviewed your changes, each
blind to the others. Read all three reviews:

1. `{worktree}/{O}/review-codex.md` and `{worktree}/{O}/review-codex.json`
   (ids `x1`, `x2`, ...).
2. `{worktree}/{O}/review-claude.md` and `{worktree}/{O}/review-claude.json`
   (ids `c1`, `c2`, ...).
3. `{worktree}/{O}/review-gemini.md` and `{worktree}/{O}/review-gemini.json`
   (ids `g1`, `g2`, ...).

Answer every finding in all three JSON files by its id. For each finding, do
one of these:

1. If the finding is correct, change the allowed file in the output root.
2. If the finding is wrong, keep the file and cite evidence from the design or
   the code.
3. If the finding asks for more than step 7 scope, reject it and cite the
   design section that sets the scope.
4. If the finding requires editing a read-only file, write `Not fixed` and give
   the reason.

Multiple reviews can report the same issue. Answer every id and cross-reference
the matching ids. If two findings conflict, choose the one that matches the
design, reject the other, and cite the design section.

Do not remove, skip, weaken, or disable any required case. Do not change any
step 5 or step 6 signature. Never shorten design-specified durations
(`Controller.Stall` 1 s, `Controller.WedgePollErrorKeepsWedge` 1 s,
`Controller.Linger` 500 ms, or the 300 ms windows) to pass the `< 30 s`
controller runtime gate. Never loosen the 50 ms timing tolerance (`kTolerance`)
either. Keep `acquisition_controller.hpp` comment-only and keep `CMakeLists.txt`
restricted to optional `stream_recovery.cpp`.

Write C++23 that compiles cleanly with GCC 13 under `-Wall -Wextra -Wpedantic`,
passes `clang-tidy-20`, and keeps zero removable `#include` directives. The
runner runs the build, tests, 5x repeats, plain runtime check, both sanitizers,
`tidy.sh`, and `audit-includes.sh` after your changes.

Write `{O}/fixes.md` with one entry per finding id. Give the id, one of
`Fixed`, `Rejected`, or `Not fixed`, what changed, and the evidence. Start each
entry with a line that starts with its id, for example `- x1: Fixed. ...`. An
id mentioned only inside another entry does not count as an answer. If the
design is unclear or conflicts with the code, add a "Design questions" section
at the end.
