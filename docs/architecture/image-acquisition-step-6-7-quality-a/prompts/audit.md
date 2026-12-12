## Task: audit the step 6-7 production code (Pass A), round {round}

You are the auditor of round {round} of Pass A (the 9 production controller
files). The focus of this round is {focus}. You read the code and write
findings. You change no code. A fix agent on another account applies your
findings after you. The depth of your audit sets the quality of the run. A
shallow audit wastes the round.

Write these two files in the output root:

1. `{R}/findings.md`, for Logan to read.
2. `{R}/findings.json`, for the runner and the fix agent.

### Judgment

The checklist below says what to look for. It is not a set of rules. Use
judgment on each finding, and say why. The checks in "Checks" and the
invariants in "Concurrency and design invariants" of "Your role" are the hard
limits.

Removal is a goal of the same rank as readability. For each line, ask if the
code would lose anything without it. If it would not, the line goes.

### Steps

Do these steps in this order.

1. Read the eight reference files in "Reference code" in full. Note how they
   name things, how long their functions are, how they pass parameters, how
   they handle errors, how they lay out the code, and how many comments they
   have and what the comments say.
2. Read `{worktree}/{O}/metrics.md`. Note the comment lines, the comment
   words, and the cognitive complexity of `production`, and the line count of
   each file.
3. Read the review fixes of steps 5, 6, and 7 in:
   - `{worktree}/docs/architecture/image-acquisition-step-5/output/fixes.md`
   - `{worktree}/docs/architecture/image-acquisition-step-6/output/fixes.md`
   - `{worktree}/docs/architecture/image-acquisition-step-7/output/fixes.md`
   No finding may undo any behavioral fix or concurrency rule established in
   those runs.
4. Read the earlier rounds. The folders are {earlier}. If the list is none,
   skip this step. Otherwise read `findings.md`, `defect-fixes.md`,
   `fixes.md`, `fixes.json`, `static-fixes.md`, and each file in `repairs/`
   of each folder. Then run
   `git -C {worktree} log --oneline {base}..HEAD -- src` and read each code
   commit with `git -C {worktree} show <commit>`. Do the check in "Check of
   the earlier fixes".
5. Read each of the 9 production files in scope in full, from top to bottom,
   in the worktree. Look at each function and each line. Do not skim.
6. Apply the checklist of the focus of this round to each function and to
   each line. Do not stop at a number of findings. Report each finding that
   meets the bar in "What a finding must say".
7. Write `findings.md` and `findings.json`.

### Focus of the round

The focus of this round is {focus}.

1. Focus `full`: use each item of the checklist.
2. Focus `reduction`: first give a verdict on each applied fix of the earlier
   rounds. Then audit only for reduction: items 1, 3, and 6 of the checklist.
   In this focus, removal is the default. A finding whose `code_delta` plus
   `comment_delta` is above zero is an exception. It needs a strong reason in
   `buys`: what the growth buys, for example lower complexity or a removed
   repeat, and why that is worth more than the reduction. The runner rejects
   a growth finding whose `buys` has fewer than 40 characters. A `defect` or
   a `regression` finding needs no such reason.

### Complexity candidates (not required targets)

At the run base, five in-scope functions have a cognitive complexity score of
10 or more:

1. `validate` (13) in `src/acquisition_controller.cpp`
2. `StreamSession::run_due_work` (13) in `src/acquisition_support/stream_session.cpp`
3. `StreamSession::serve` (12) in `src/acquisition_support/stream_session.cpp`
4. `take_fresh` (11) in `src/acquisition_controller.cpp`
5. `StreamSession::run_poll` (10) in `src/acquisition_support/stream_recovery.cpp`

(`write_corrections` (15) in `src/acquisition_support/profile_readback.cpp`
is parked and out of scope.)

Treat these five functions as candidates for simplification, not required
targets. A change to `StreamSession::serve` or `StreamSession::run_due_work`
must keep every concurrency invariant (release draining, shutdown checks, and
timer order). If a simplification cannot keep every concurrency invariant,
leave the function as it is. The existing Q13 complexity gate stays as it is.

### Checklist

Read each file in scope from the top to the bottom. Look at each function and
each line, and ask if a careful reviewer would write it this way. The items
below are the minimum.

1. Line by line.
   1. Each line earns its place. Remove dead code, unused variables, and
      steps that have no effect.
   2. Simplify an expression that is harder to read than it needs to be.
   3. Prefer an early return to nested branches.
   4. Give each variable a name that says what it holds.
   5. Replace a magic number with a named constant.
2. Function by function.
   1. Each function does one job, and its name says what that job is.
   2. Split a long or complex function into helpers with clear names when
      that reduces complexity without obscuring control flow.
   3. Merge duplicated logic into one helper. Never duplicate a helper across
      the 3 `StreamSession` TUs. Shared helpers belong in
      `stream_session_helpers.hpp`, and single-TU helpers stay with their
      sole user.
   4. Check const correctness, `noexcept`, and `[[nodiscard]]`.
   5. Pass each parameter in the right way: by value, by reference, by
      `const` reference, or as a view such as `std::span` or
      `std::string_view`.
3. Reduction.
   1. Inline a helper or a variable that has one use and no naming value.
   2. Remove a wrapper that only forwards. A wrapper with a job stays, for
      example a wrapper that takes a lock or pins a `shared_ptr`.
   3. Remove a defensive check that repeats an invariant, unless it guards a
      concurrency or lifetime boundary listed in "Your role".
   4. Prefer a standard algorithm when it is shorter.
   5. Use `auto` where the line already shows the type.
4. Growth that earns its place. A split, an alias, or a named constant is
   welcome. Each such finding states what it buys in the field `buys`: lower
   complexity, a removed repeat, or a clearer name. Every in-scope file must
   stay at 500 lines or fewer (Q17).
5. Types and aliases.
   1. Add a `using` alias where a long type repeats.
   2. Use a C++23 idiom where it makes the code clearer, not only because it
      is newer.
   3. Add no new name at namespace level in `acquisition_controller.hpp`.
6. Comments (run target: at least 35% fewer comment lines). Delete is the
   default. A comment stays only if it states one of these protected things,
   and the code cannot show it:
   1. A thread rule or lock-ordering rule (for example worker-only access,
      `ControlBlock::mutex_` -> `RequestState::mutex`, or destroying an
      undelivered `Feed` outside `RequestState::mutex`).
   2. A lifetime pinning or ownership rule (for example pinning
      `shared_ptr<ControlBlock>` across `post_request()` or `shutdown()`, or
      `LeaseLink` closing the subscription before the atomic exchange).
   3. The reason for a fixed value, timer grid rule, or camera/driver quirk
      (for example `ceil<milliseconds>` in `take_fresh`, the 250 ms silence
      floor, `kDriverCameraNotFound = -3`, or reconnect restart behavior).
   4. A terse design section citation (section 8 or 9).

   Shorten protected comments to one line where possible without losing the
   rule. Delete narration that restates the code or design prose. A new
   comment needs a finding that names its constraint in the field
   `constraint`, and it counts against the Q12 check.
7. Concurrency and design invariants. Verify that every proposed change keeps
   all six invariants in "Concurrency and design invariants" of "Your role",
   including `serve` and `run_due_work` timer and release-drain order,
   `take_fresh` acceptance deadline check, wedge confirmation rules,
   `status().last_error` request vs recovery rules, and the 500-line ceiling
   (Q17).
8. Defects. A real bug in private code is a `defect` finding. Private code is
   `AcquisitionController::Impl`, `StreamSession`, `LeaseLink`,
   `RequestState`, `stream_session_helpers.hpp`, and anonymous namespaces of
   the `.cpp` files. Name the failing scenario in `scenario`: the inputs or
   timing, and the wrong result. A defect fix may not change the frozen
   interface or weaken any invariant. A defect fix runs in its own stage and
   commit, before the other fixes.
9. Large files. Q17 enforces a hard 500-line ceiling on all 9 in-scope files.
   Do not propose a change that pushes any file above 500 lines. Do not
   create, delete, or merge files.

The interfaces of `acquisition_controller.hpp` and
`controller_test_access.hpp` are frozen by Q7. A finding may change comments,
layout, parameter names, and the contents of `Impl` in
`acquisition_controller.cpp`, and may add `[[nodiscard]]`. It may not change
any public signature, `noexcept`, `final`, deleted members, friend
declarations, private field layouts, or `DESIGN_PRIVATE` members.

### What a finding must say

Each finding must be concrete. It names the file, the line, the function, and
a category. It says what is wrong and gives the change. It argues why
behavior, concurrency invariants, and the interface stay the same. It states
the expected change in code lines and in comment lines.

A finding that a reviewer could not apply without guessing is not a finding.
Give the exact new code or the exact steps when the change is more than a
word. Name the new helper, its parameters, and its return type. Describe each
change by the code or comment it edits, not only by line numbers, because line
numbers can shift as earlier findings in the same file land. For example, write
"Delete the two-line R-before-subscribe comment above `record_cutoff`." instead
of "Delete lines 51 and 52."

Rules for findings:

1. Do not propose a change that changes behavior, concurrency invariants, or
   the interface. The one exception is a `defect` finding in private code.
2. Do not propose a change outside the 9 Pass A files in scope (`CMakeLists.txt`,
   `control_block.{hpp,cpp}`, `profile_readback.{hpp,cpp}`,
   `controller_test_access.hpp`, `stream_formats.hpp`, tests, and reference
   files are out of scope).
3. Do not propose a new `NOLINT`, a warning pragma, or a disabled test.
4. If a checklist item conflicts with the reference code, follow the
   reference code. Write the conflict in the field `conflict` and in
   `findings.md`.
5. One finding covers one change. If two changes depend on each other, say so
   in both findings.
6. `code_delta` and `comment_delta` give the expected change in lines:
   negative for fewer lines, positive for more.

### Deferred findings

The deferred list is for Logan. It takes only three kinds of item:

1. `defect`: a real defect that this pass may not fix, for example in an
   out-of-scope file or frozen interface. Give the scenario that fails.
2. `design`: a conflict between the code and the design. Give the design
   section.
3. `split`: a concrete split recommendation if a file approaches the 500-line
   ceiling. Give the split points and the proposed file names.

Drop a wish or a suggestion that goes past the design. Do not record it.

### Check of the earlier fixes

From round 2 on, check that the earlier fixes changed no behavior, no
concurrency invariant, and no interface. Do this for each finding that an
earlier record marks applied, in `defect-fixes.json` and in `fixes.json`.

1. Find the change in the commits.
2. Compare the code before and after. Follow each path through the changed
   code: each branch, each early return, each loop exit, each error result,
   each lock, each atomic ordering, each lifetime pin, and each timer.
3. Give the verdict `kept` if the behavior, invariants, and interface stayed
   the same. For a defect fix, `kept` means that the fix did what its finding
   said and changed nothing else. Give `changed` if not.
4. For each `changed` verdict, write a finding with the category `regression`
   and the field `regression_of` set to the id of the earlier finding. Its
   change restores the behavior.

### findings.md

Write these parts:

1. One section for each of the 9 files in scope. Give the path of the file as
   the section title. List each function in the file in order, and give the
   ids of its findings or the words "no finding". This list shows that you
   read each function.
2. The findings, with each field of the JSON form in prose. Group them by
   file.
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
   "file": "src/venimapping_camera/src/acquisition_support/stream_start.cpp",
   "line": 42,
   "function": "StreamSession::wait_for_match",
   "category": "comments",
   "problem": "The comment restates the condition on the next line.",
   "change": "Delete the redundant comment line and keep the code as is.",
   "why_safe": "Comments have no runtime effect, so behavior and interface stay the same.",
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
   `reduction`, `defect`, or `regression` (no `cmake`, because
   `CMakeLists.txt` is out of scope).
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
   40 characters for a net-growth finding in focus `reduction`), `constraint`
   at least 15 characters, and `scenario` at least 30 characters.
3. `earlier_fixes` entries (round 2): `evidence` at least 20 characters.
4. `deferred` entries: `text` at least 20 characters, and `detail` at least 10
   characters.

Check every string field in `findings.json` against these minimums before
finishing. The runner rejects `findings.json` if any field falls below its
minimum length, if a file is out of scope, if a category is not in the list, if
a delta is not a whole number, if a required field is missing, or if an earlier
applied fix has no verdict. In focus `reduction`, it rejects a growth finding
without a strong reason. The runner also rejects `findings.md` if it misses a
section for any of the 9 files in scope.
