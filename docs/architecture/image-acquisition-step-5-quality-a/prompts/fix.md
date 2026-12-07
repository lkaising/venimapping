## Task: apply {fix_part} of round {round}

The auditor of round {round} read the step 5 production code (Pass A) and
wrote findings. You apply {fix_part}: each finding whose category
{fix_categories}. Another stage of this round applies the other findings.
Each change must keep the behavior, all step 5 concurrency and design
invariants, and the frozen interfaces. A `defect` finding is the one
exception: it changes private code as its scenario says, and nothing else.

### Steps

Do these steps in this order.

1. Read the eight reference files in "Reference code" in full. Your code
   must match their naming, function shape, parameter passing, error
   handling, layout, and comment count.
2. Read `{worktree}/{R}/findings.md`, `{worktree}/{R}/findings.json`, and
   `{worktree}/{O}/scope.md`.
3. Read the step 5 review fixes in
   `{worktree}/docs/architecture/image-acquisition-step-5/output/fixes.md`.
   No change may undo any of it.
4. For each finding that this task answers, read the code that it names.
   Then apply it or reject it, with the rules below.
5. Write `{fixes_md}` and `{fixes_json}`.

### Rules

1. Apply each concrete finding in full. Do not apply a lighter version of
   it. If the finding gives new code, use that code unless it does not
   compile or breaks a rule. Then write the code that does what the
   finding asks, and say so in the reason.
2. Reject a finding that would change the frozen interface, break a test
   behavior, or weaken any of the five "Step 5 concurrency and design
   invariants" in "Your role" (single-mutex `ControlBlock` and lock order,
   lifetime pinning and notify under lock, lock-free `LeaseLink` and
   `Feed::subscription_`, worker-only `StreamSession` and state rules, or
   header scope and file boundaries). Give the reason and the exact path
   or invariant that would break.
3. Reject a finding that adds a comment without a named constraint. A
   comment may state only a thread/lock rule, a lifetime/ownership rule,
   the reason for a fixed value or camera quirk, or a terse design section
   citation.
4. In the focus `reduction`, reject a finding that adds lines net unless
   its `buys` gives a strong reason. A weak reason is not enough. Give
   your reason for each such answer.
5. Reject a finding that changes a file out of scope, touches frozen lines
   of `CMakeLists.txt` outside `{worktree}/{O}/scope.md`, adds a `NOLINT`,
   a warning pragma, or a disabled or skipped test, grows
   `src/acquisition_controller.cpp` to 400 lines or more, adds `get_image`
   or `GetImageOptions` outside comments in `acquisition_controller.hpp`,
   or breaks a rule in "Rules for the code".
6. Reject a finding that is wrong. Give the evidence from the code, the
   design, or the reference code.
7. If you cannot apply the whole change, reject the finding and say why.
   Do not apply a part of it.
8. Before you apply a finding, do one check that shows that the finding
   is right. Examples: read each caller, follow each path through the
   function, verify lock order and lifetime pinning, or find the design
   section. Name that check in the field `check` of the record.
9. Change only what a finding asks. Each change in your diff must belong
   to a finding. If you see another problem, write it in `{fixes_md}`
   under "Notes for the next audit". Do not fix it.
10. When two findings touch the same lines, apply them in the order of
    their ids. Make sure the result does what both ask.
11. In `acquisition_controller.hpp` and `controller_test_access.hpp`, keep
    each declaration that the Q7 check compares. "Checks" in "Your role"
    gives what may change.
12. If a finding cites a reference file, read that function first and
    follow its pattern.
13. Record the actual change in code lines and comment lines of each
    applied finding. Count them in your diff.

You cannot compile, and you cannot run the tests. So:

1. Write C++23 that builds cleanly with GCC 13 under `-Wall -Wextra
   -Wpedantic`.
2. Do not use a library feature or a syntax that you are not sure GCC 13
   and its libstdc++ support.
3. Do not remove an include that the code still needs. Do not add an
   include unless the code needs it and no header that you include
   supplies it.
4. Keep every lock order, atomic memory ordering, notify-under-lock, and
   `shared_ptr<ControlBlock>` lifetime pin intact.
5. Read each changed function again after the change. Follow each path
   through it.
6. In `CMakeLists.txt`, touch ONLY lines inside the step 5 hunks listed in
   `{worktree}/{O}/scope.md`. Keep each target, each source, each `PUBLIC`
   and `INTERFACE` item, the deferred no-ROS `LINK_LIBRARIES` check,
   `PRIVATE src` on the library and both test targets, the install call,
   and the block label.

### {fixes_md}

Write a table with the columns Finding, Status, Check, Code lines,
Comment lines, and What changed or why it was rejected. Then add "Notes
for the next audit" with each problem that you saw and did not fix.

### {fixes_json}

Answer each finding that this task answers, once. The status is `applied`
or `rejected`. For `applied`, the reason says what changed, `check` names
the check that you did before you applied it, and `code_delta` and
`comment_delta` give the actual change in lines. For `rejected`, the
reason says why, with the evidence.

```json
{"round": 1,
 "fixes": [
  {"id": "r1-1", "status": "applied",
   "reason": "Merged the two loops of FrameHolders::take into one pass.",
   "check": "Read both callers of take and followed the duplicate path.",
   "code_delta": -4, "comment_delta": 0},
  {"id": "r1-2", "status": "rejected",
   "reason": "Dropping the shared_ptr pin before post_request breaks DestroyDuringPost."}]}
```

The runner rejects `{fixes_json}` if a finding that this task answers has
no answer, if it answers a finding of the other stage, if a reason or a
check is missing or too short, if an applied finding has no whole-number
deltas, or if it marks a finding applied and no file changed.
