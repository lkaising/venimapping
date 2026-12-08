## Task: apply {fix_part} of round {round}

The auditor of round {round} read the step 5 fakes and tests (Pass B) and
wrote findings. You apply {fix_part}: each finding whose category
{fix_categories}. Another stage of this round applies the other findings.
Each change must keep the frozen fake contracts, test strength,
deterministic synchronization, and all 80 test cases intact. A `defect`
finding is the one exception: it fixes private fake or test helper code
as its scenario says, and nothing else.

### Steps

Do these steps in this order.

1. Read the eight reference files in "Reference code" in full. Your code
   must match their naming, function shape, parameter passing, error
   handling, layout, and comment count.
2. Read `{worktree}/{R}/findings.md` and `{worktree}/{R}/findings.json`.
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
2. Reject a finding that would break any frozen fake contract (Q7),
   weaken any test assertion, rename/drop/disable any case, lower any
   iteration count or chaos churn duration (including **either** branch of
   `kLifecycleRuns = kSanitizedBuild ? 20 : 3`), drop
   `static_assert(FeedOptions{}.deadline == std::chrono::milliseconds{5000})`,
   reintroduce blind `sleep_for` calls over deterministic gates, remove
   `kWaitLimit * 2` in `DestroyWithPendingRequest`, move `exited` after
   `Rig`, weaken `~LimitedThread()` bounded join, remove
   `bind_to_current_thread()` in `bound_init()`, drop exception catching
   in `FakeFrameSource::close_admission() noexcept`, or grow
   `fake_camera_gateway.cpp` to 560 lines or more. Give the reason and
   exact evidence.
3. Reject a finding that adds a comment without a named constraint. A
   comment may state only a thread/lifetime rule, the reason for a fixed
   value or fake camera rule, or a terse design section citation.
4. In the focus `reduction`, reject a finding that adds lines net unless
   its `buys` gives a strong reason. A weak reason is not enough. Give
   your reason for each such answer.
5. Reject a finding that changes a file out of scope, adds a `NOLINT`, a
   warning pragma, or a disabled or skipped test, changes a frozen test
   constant, lowers effective assertions in any case, or breaks a rule in
   "Rules for the code".
6. Reject a finding that is wrong. Give the evidence from the code, the
   design, or the reference code.
7. If you cannot apply the whole change, reject the finding and say why.
   Do not apply a part of it.
8. Before you apply a finding, do one check that shows that the finding
   is right. Examples: read each caller, verify helper-aware assertion
   coverage, verify gate/lifetime ordering, or check the design section.
   Name that check in the field `check` of the record.
9. Change only what a finding asks. Each change in your diff must belong
   to a finding. If you see another problem, write it in `{fixes_md}`
   under "Notes for the next audit". Do not fix it.
10. When two findings touch the same lines, apply them in the order of
    their ids. Make sure the result does what both ask.
11. In a test, keep each case, its name, and what every assertion checks.
    Extracting repeated assertions into a same-file or
    `controller_test_support` helper is allowed when total effective
    assertions per case do not drop and every assertion still verifies the
    same property.
12. In `fake_frame_source.hpp` and `fake_camera_gateway.hpp`, keep every
    declaration that Q7 freezes. "Checks" in "Your role" lists what is
    frozen vs free to refactor.
13. If a finding cites a reference file, read that function first and
    follow its pattern.
14. Record the actual change in code lines and comment lines of each
    applied finding. Count them in your diff.

You cannot compile, and you cannot run the tests. So:

1. Write C++23 that builds cleanly with GCC 13 under `-Wall -Wextra
   -Wpedantic`.
2. Do not use a library feature or a syntax that you are not sure GCC 13
   and its libstdc++ support.
3. Do not remove an include that the code still needs. Do not add an
   include unless the code needs it and no header that you include
   supplies it.
4. Keep every lock, gate, thread join bound, and lifetime order intact.
5. Read each changed function and test case again after the change.
   Follow each path through it.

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
   "reason": "Extracted the repeated status assertions into expect_wedged in controller_recovery_test.cpp.",
   "check": "Verified both callers execute the same 4 EXPECT checks via expect_wedged.",
   "code_delta": -6, "comment_delta": 0},
  {"id": "r1-2", "status": "rejected",
   "reason": "Lowering kLifecycleRuns sanitized branch from 20 to 5 weakens sanitizer overlap coverage."}]}
```

The runner rejects `{fixes_json}` if a finding that this task answers has
no answer, if it answers a finding of the other stage, if a reason or a
check is missing or too short, if an applied finding has no whole-number
deltas, or if it marks a finding applied and no file changed.
