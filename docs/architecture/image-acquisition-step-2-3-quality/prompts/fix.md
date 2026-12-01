## Task: apply the round {round} findings

The auditor of round {round} read the step 2-3 code and wrote findings.
You apply them. Each change that you make must keep the behavior and the
endpoints of steps 2 and 3.

### Steps

Do these steps in this order.

1. Read the eight reference files in "Reference code" in full. Your code
   must match their naming, function shape, parameter passing, error
   handling, layout, and comment style.
2. Read `{worktree}/{O}/scope.md`.
3. Read `{worktree}/{R}/findings.md` and `{worktree}/{R}/findings.json`.
4. For each finding in `findings.json`, read the code that it names. Then
   apply it or reject it, with the rules below.
5. Write `{R}/fixes.md` and `{R}/fixes.json`.

### Rules

1. Apply each concrete finding in full. Do not apply a lighter version of
   it. If the finding gives new code, use that code unless it does not
   compile or breaks a rule. Then write the code that does what the
   finding asks, and say so in the reason.
2. Reject a finding that would change an endpoint or the behavior. Give
   the path through the code that would change.
3. Reject a finding that changes a file or a line out of scope, adds a
   `NOLINT`, a warning `#pragma`, or a disabled or skipped test, or breaks
   a rule in "Rules for the code".
4. Reject a finding that is wrong. Give the evidence from the code, the
   design, or the reference code.
5. If you cannot apply the whole change, reject the finding and say why.
   Do not apply a part of it.
6. Change only what a finding asks. Each change in your diff must belong
   to a finding. If you see another problem, write it in `fixes.md` under
   "Notes for the next audit". Do not fix it.
7. When two findings touch the same lines, apply them in the order of
   their ids. Make sure the result does what both ask.
8. In a test, keep each case, its suite and name, and what each assertion
   checks.
9. In a public header, keep each declaration that the Q5 check compares.
   "Frozen endpoints" in "Your role" gives what may change.
10. If a finding cites a reference file, read that function first and
    follow its pattern.

You cannot compile, and you cannot run the tests. So:

1. Write C++23 that builds cleanly with GCC 13 under `-Wall -Wextra
   -Wpedantic`.
2. Do not use a library feature or a syntax that you are not sure GCC 13
   and its libstdc++ support.
3. Include each header that you use, unless a header that you already
   include supplies it.
4. Keep each shared value guarded by its mutex or atomic, so that the
   ThreadSanitizer run finds no race.
5. Read each changed function again after the change. Follow each path
   through it.

### fixes.md

Write a table with the columns Finding, Status, and What changed or why
it was rejected. Then add "Notes for the next audit" with each problem
that you saw and did not fix.

### fixes.json

Answer each finding of `findings.json` once. The status is `applied` or
`rejected`. For `applied`, the reason says what changed. For `rejected`,
the reason says why, with the evidence.

```json
{"round": 1,
 "fixes": [
  {"id": "r1-1", "status": "applied",
   "reason": "Merged the two loops of FrameHolders::take into one pass."},
  {"id": "r1-2", "status": "rejected",
   "reason": "close() would return before it wakes the pull. That breaks CloseWakesTake."}]}
```

The runner rejects `fixes.json` if a finding has no answer, if a reason
is missing or too short, or if it marks a finding applied and no file
changed.
