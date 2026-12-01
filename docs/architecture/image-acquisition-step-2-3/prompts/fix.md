## Task: answer the review findings

Codex reviewed the step 2-3 changes. Read `{worktree}/{O}/review.md` and
`{worktree}/{O}/review.json`. For each finding, do one of these:

1. If the finding is correct, change the file in the output root.
2. If the finding is not correct, keep the file. Give the reason, with
   evidence from the design or the code.
3. If the finding is about a file that you may not change, write "Not
   fixed" and the reason. The runner records it for Logan.

You still cannot compile. Follow the compile rules of the implement task.
The runner runs the build, the tests, and the ThreadSanitizer run after
your changes.

Write `{O}/fixes.md` with one entry for each finding. Give the id, one of
Fixed, Rejected, or Not fixed, what changed, and the evidence.
