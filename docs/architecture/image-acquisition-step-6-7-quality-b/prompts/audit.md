## Task: audit the step 6-7 tests (Pass B), round {round}

You are the auditor of round {round} of Pass B (the 6 controller test and
test-support files). The focus of this round is {focus}. You read the code and
write findings. You change no code. A fix agent on another account applies your
findings after you. The depth of your audit sets the quality of the run. A
shallow audit wastes the round.

Write these two files in the output root:

1. `{R}/findings.md`, for Logan to read.
2. `{R}/findings.json`, for the runner and the fix agent.

### Judgment

The checklist below says what to look for. It is not a set of rules. Use
judgment on each finding, and say why. The checks in "Checks" and the rules in
"Step 6-7 test guardrails" of "Your role" are the hard limits.

Removal is a goal of the same rank as readability. For each line, ask if the
code would lose anything without it. If it would not, the line goes.

### Steps

Do these steps in this order.

1. Read the eight reference files in "Reference code" in full. Note how they
   name things, how long their functions are, how they pass parameters, how
   they handle errors, how they lay out the code, and how many comments they
   have and what the comments say.
2. Read `{worktree}/{O}/metrics.md`. Note the comment lines, the comment words,
   and the cognitive complexity of `tests`.
3. Read the review fixes of steps 5, 6, and 7 in:
   - `{worktree}/docs/architecture/image-acquisition-step-5/output/fixes.md`
   - `{worktree}/docs/architecture/image-acquisition-step-6/output/fixes.md`
   - `{worktree}/docs/architecture/image-acquisition-step-7/output/fixes.md`
   No finding may undo any stricter test check or synchronization rule
   established in those runs.
4. Read the earlier rounds. The folders are {earlier}. If the list is none,
   skip this step. Otherwise read `findings.md`, `defect-fixes.md`, `fixes.md`,
   `fixes.json`, `static-fixes.md`, and each file in `repairs/` of each folder.
   Then run `git -C {worktree} log --oneline {base}..HEAD -- src` and read each
   code commit with `git -C {worktree} show <commit>`. Do the check in "Check
   of the earlier fixes".
5. Read each of the 6 files in scope from top to bottom, in the worktree. Look
   at each helper and test case. Do not skim.
6. Apply the checklist of the focus of this round to each function and to each
   line. Do not stop at a number of findings. Report each finding that meets
   the bar in "What a finding must say".
7. Write `findings.md` and `findings.json`.

### Focus of the round

The focus of this round is {focus}.

1. Focus `full`: use each item of the checklist.
2. Focus `reduction`: first give a verdict on each applied fix of the earlier
   rounds. Then audit only for reduction: items 1, 3, and 6 of the checklist.
   In this focus, removal is the default. A finding whose `code_delta` plus
   `comment_delta` is above zero is an exception. It needs a strong reason in
   `buys`: what the growth buys, for example lower complexity or a removed
   repeat, and why that is worth more than the reduction. The runner rejects a
   growth finding whose `buys` has fewer than 40 characters. A `defect` or a
   `regression` finding needs no such reason.

### Frozen file-scope constants (out of scope to move or change)

All 41 frozen constants listed under Q8 in "Your role" stay at file scope with
their exact names, types, and values because Q8 freezes them. That includes the
11 timing constants hoisted to file scope before this pass:
`kFrameAfterDeadlineInject` (350 ms), `kExpiredMatchLastPoll` (350 ms),
`kExpiredMatchQuietTime` (200 ms), `kStopOutsideBlock` (500 ms),
`kWedgeNextPoll` (300 ms), `kTwoPollPeriods` (500 ms), `kLiveWedgeTime`
(1000 ms), `kStallQuietTime` (1000 ms), `kLingerDuration` (500 ms),
`kLingerImageDelay` (100 ms), and `kNoStopWindow` (300 ms). A finding that
moves any of these constants back into a function, renames one, or changes its
value is out of scope.

### Checklist

Read each file in scope from top to bottom. Look at each function, test case,
and line, and ask if a careful reviewer would write it this way. The items
below are the minimum.

1. Line by line.
   1. Each line earns its place. Remove dead code, unused variables, and steps
      that have no effect.
   2. Simplify an expression that is harder to read than it needs to be.
   3. Prefer an early return to nested branches.
   4. Give each variable a name that says what it holds.
   5. Replace a magic number with a named constant where helpful (never rename,
      move, or change any of the 41 frozen constants).
2. Function by function.
   1. Each function does one job, and its name says what that job is.
   2. Split a long function or complex helper into helpers with clear names.
   3. Merge duplicated logic or duplicated test assertion sequences into a
      same-file or `controller_test_support` helper (keeping total effective
      assertions per case at or above baseline).
   4. Check const correctness, `noexcept`, and `[[nodiscard]]`.
   5. Pass each parameter in the right way: by value, by reference, by `const`
      reference, or as a view such as `std::span` or `std::string_view`.
3. Reduction.
   1. Inline a helper or a variable that has one use and no naming value.
   2. Remove a wrapper that only forwards. A wrapper with a job stays, for
      example a wrapper that takes a lock or bounds a thread join.
   3. Remove a defensive check that repeats an invariant, unless it guards a
      test safety or lifetime boundary listed in "Your role".
   4. Prefer a standard algorithm when it is shorter.
   5. Use `auto` where the line already shows the type.
4. Growth that earns its place. A split, an alias, or a named constant is
   welcome. Each such finding states what it buys in `buys`: lower complexity,
   a removed repeat, or a clearer name.
5. Types and aliases.
   1. Add a `using` alias where a long type repeats.
   2. Use a C++23 idiom where it makes the code clearer, not only because it is
      newer.
6. Comments (run target: at least 35% fewer comment lines across `tests`).
   Delete is the default. A comment stays only if it states one of these
   protected things, and the code cannot show it:
   1. A thread, lock, or lifetime ordering rule (for example declaring
      `std::atomic<bool> exited` before `Rig`, bounded join in
      `~LimitedThread`, or thread binding in `bound_init()`).
   2. The reason for a fixed value or timing rule (for example why
      `kLifecycleRuns` is 20 under sanitizers, why `kSlowRateHz` is 5.0, or
      why `WedgeOnStartTimeout` ignores 250 ms `connection_status` polls).
   3. A terse design section citation (section 8, 9, or 11).

   Shorten protected comments to one line where possible without losing the
   rule. Delete narration that restates the test setup or code. A new comment
   needs a finding that names its constraint in `constraint`, and it counts
   against Q12.
7. Test guardrails.
   1. Keep all 59 `Controller.*` names verbatim and all 22
      `ControllerStress.*` names verbatim.
   2. Keep all 41 frozen constants at file scope with exact names, types, and
      values, including **both branches** of
      `kLifecycleRuns = kSanitizedBuild ? 20 : 3`.
   3. Helper-aware Q8: extracting repeated assertions into a same-file or
      `controller_test_support` helper is allowed when total effective
      assertions per case do not drop and every assertion checks the same
      property.
   4. Keep both `static_assert` defaults (`FeedOptions{}.deadline == 5000 ms`
      and `GetImageOptions{}.deadline == 2000 ms`) and keep plain
      `test_acquisition_controller` under 30.0 s (Q16).
   5. Do not reintroduce blind `sleep_for` calls where deterministic gates or
      wait helpers are used.
   6. Keep `kWaitLimit * 2` on `start_gate` in `DestroyWithPendingRequest`,
      `std::atomic<bool> exited` before `Rig` in every `WorkerExitMark`,
      bounded join in `~LimitedThread()`, `bind_to_current_thread()` in
      `bound_init()`, and the `WedgeOnStartTimeout` `connection_status` poll
      allowance.
8. Defects. A real bug in test helper code is a `defect` finding. Name the
   failing scenario in `scenario`: the inputs or timing, and the wrong result.
   A defect fix may not weaken any assertion or lower any repeat or churn
   count. A defect fix runs in its own stage and commit, before the other
   fixes.
9. Large files. Test file layout stays unchanged. The three test files over 500
   lines (`test/controller_recovery_test.cpp` 730 lines,
   `test/controller_lifecycle_test.cpp` 565 lines, and
   `test/acquisition_controller_stress_test.cpp` 1,575 lines) are intentional
   exceptions. Do not propose splitting them and do not emit a `split` deferred
   finding merely because they exceed 500 lines. Do not split, create, delete,
   or merge any file.

### What a finding must say

Each finding must be concrete. It names the file, the line, the function, and a
category. It says what is wrong and gives the change. It argues why behavior,
test strength, deterministic synchronization, and the `< 30.0 s` runtime gate
stay the same. It states the expected change in code lines and in comment
lines.

A finding that a reviewer could not apply without guessing is not a finding.
Give the exact new code or the exact steps when the change is more than a word.
Name the new helper, its parameters, and its return type. Describe each change
by the code or comment it edits, not only by line numbers, because line numbers
can shift as earlier findings in the same file land. For example, write "Delete
the comment explaining the gate setup above `expect_start_fail_reconciled`."
instead of "Delete lines 26 and 27."

Rules for findings:

1. Do not propose a change that weakens a test, lowers an iteration count,
   moves or changes any of the 41 frozen constants, or reintroduces blind
   sleeps. The one exception is a `defect` finding in private test helper code.
2. Do not propose a change outside the 6 Pass B files in scope (`test/fakes/*`,
   `controller_start_sequence_test.cpp`, `installed_consumer/`, `CMakeLists.txt`,
   all production files, and reference files are out of scope).
3. Do not propose a new `NOLINT`, a warning pragma, or a disabled test.
4. A finding on a test must keep each case, its name, and what each assertion
   checks. Say how the assertion still checks the same property.
5. If a checklist item conflicts with the reference code, follow the reference
   code. Write the conflict in `conflict` and in `findings.md`.
6. One finding covers one change. If two changes depend on each other, say so
   in both findings.
7. `code_delta` and `comment_delta` give the expected change in lines: negative
   for fewer lines, positive for more.

### Deferred findings

The deferred list is for Logan. It takes only three kinds of item:

1. `defect`: a real defect that this pass may not fix, for example in
   production code, fakes, `controller_start_sequence_test.cpp`, or
   `CMakeLists.txt`. Give the scenario that fails.
2. `design`: a conflict between the code and the design. Give the design
   section.
3. `split`: only if a non-whitelisted file exceeds 500 lines.

Drop a wish or a suggestion that goes past the design. Do not record it.

### Check of the earlier fixes

From round 2 on, check that the earlier fixes weakened no test, no frozen
constant (including both branches of `kLifecycleRuns`), and no synchronization
safety rule. Do this for each finding that an earlier record marks applied, in
`defect-fixes.json` and in `fixes.json`.

1. Find the change in the commits.
2. Compare the code before and after. Follow each path through the changed
   code: each branch, each early return, each loop exit, each lock, and each
   synchronization gate.
3. Check that every assertion (including inside any extracted helper) checks
   the same value with the same expected result, and that both branches of
   `kLifecycleRuns` remain `20 : 3`.
4. Give the verdict `kept` if test strength and synchronization stayed the
   same. For a defect fix, `kept` means that the fix did what its finding said
   and changed nothing else. Give `changed` if not.
5. For each `changed` verdict, write a finding with the category `regression`
   and `regression_of` set to the id of the earlier finding. Its change
   restores the behavior.

### findings.md

Write these parts:

1. One section for each of the 6 files in scope. Give the path of the file as
   the section title. List each helper or test case in the file in order, and
   give the ids of its findings or the words "no finding". This list shows that
   you read each function and test case.
2. The findings, with each field of the JSON form in prose. Group them by file.
3. The total of the expected deltas: code lines and comment lines.
4. Conflicts between the checklist and the reference code.
5. From round 2 on, the verdict on each earlier fix, with the evidence.
6. The deferred findings.

### findings.json

Write it in this form. Ids are `r{round}-1`, `r{round}-2`, and so on, and
`r{round}-d1`, `r{round}-d2`, and so on for the deferred findings. The `file`
is the path relative to the worktree. The `line` is the line in the worktree
file now. `earlier_fixes` is an empty list in round 1.

```json
{"round": 1,
 "focus": "full",
 "findings": [
  {"id": "r1-1",
   "file": "src/venimapping_camera/test/controller_recovery_test.cpp",
   "line": 26,
   "function": "expect_start_fail_reconciled",
   "category": "comments",
   "problem": "The comment restates the gate setup on the next line.",
   "change": "Delete the redundant comment line and keep the code as is.",
   "why_safe": "Comments have no runtime effect, so test strength and timing stay the same.",
   "code_delta": 0,
   "comment_delta": -1,
   "buys": "",
   "constraint": "",
   "scenario": "",
   "reference": "src/venimapping_camera/src/vimbax_camera_gateway.cpp, VimbaXCameraGateway::call",
   "conflict": "",
   "regression_of": ""}],
 "earlier_fixes": [
  {"id": "r1-1", "verdict": "kept", "evidence": "Deleted one comment line only."}],
 "deferred": []}
```

The fields:

1. `category` is one of `readability`, `logic`, `naming`, `structure`,
   `duplication`, `dead-code`, `best-practice`, `comments`, `tests`, `types`,
   `reduction`, `defect`, or `regression` (no `cmake`, because `CMakeLists.txt`
   is out of scope).
2. `code_delta` and `comment_delta` are whole numbers.
3. `buys` is required when a delta is above zero.
4. `constraint` is required when `comment_delta` is above zero.
5. `scenario` is required for a `defect` finding.
6. `reference`, `conflict`, and `regression_of` are optional.
7. A deferred finding has the `kind` `defect`, `design`, or `split`.

Minimum string lengths enforced by the runner (after stripping whitespace):

1. Finding fields: `function` at least 2 characters, `problem` at least 20
   characters, `change` at least 30 characters, and `why_safe` at least 30
   characters.
2. Required conditional finding fields: `buys` at least 15 characters (at least
   40 characters for a net-growth finding in focus `reduction`), `constraint` at
   least 15 characters, and `scenario` at least 30 characters.
3. `earlier_fixes` entries (round 2): `evidence` at least 20 characters.
4. `deferred` entries: `text` at least 20 characters, and `detail` at least 10
   characters.

Check every string field in `findings.json` against these minimums before
finishing. The runner rejects `findings.json` if any field falls below its
minimum length, if a file is out of scope, if a category is not in the list, if
a delta is not a whole number, if a required field is missing, or if an earlier
applied fix has no verdict. In focus `reduction`, it rejects a growth finding
without a strong reason. The runner also rejects `findings.md` if it misses a
section for any of the 6 files in scope.
