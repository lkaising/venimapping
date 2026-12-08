## Task: audit the step 5 fakes and tests (Pass B), round {round}

You are the auditor of round {round} of Pass B (step 5 fakes, split
controller tests, and stress test target). The focus of this round is
{focus}. You read the code and write findings. You change no code. A fix
agent on another account applies your findings after you. The depth of
your audit sets the quality of the run. A shallow audit wastes the round.

Write these two files in the output root:

1. `{R}/findings.md`, for Logan to read.
2. `{R}/findings.json`, for the runner and the fix agent.

### Judgment

The checklist below says what to look for. It is not a set of rules. Use
judgment on each finding, and say why. The checks in "Checks" and the
rules in "Step 5 fake and test guardrails" of "Your role" are the hard
limits.

Removal is a goal of the same rank as readability. For each line, ask if
the code would lose anything without it. If it would not, the line goes.

### Steps

Do these steps in this order.

1. Read the eight reference files in "Reference code" in full. Note how
   they name things, how long their functions are, how they pass
   parameters, how they handle errors, how they lay out the code, and how
   many comments they have and what the comments say.
2. Read `{worktree}/{O}/metrics.md`. Note the comment lines, the comment
   words, and the complexity of `fakes` and `tests`.
3. Read the step 5 review fixes in
   `{worktree}/docs/architecture/image-acquisition-step-5/output/fixes.md`.
   No finding may undo any stricter test check or fake rule established
   there or in the step 5 refactor.
4. Read the earlier rounds. The folders are {earlier}. If the list is
   none, skip this step. Otherwise read `findings.md`, `defect-fixes.md`,
   `fixes.md`, `fixes.json`, `static-fixes.md`, and each file in
   `repairs/` of each folder. Then run
   `git -C {worktree} log --oneline {base}..HEAD -- src` and read each code
   commit with `git -C {worktree} show <commit>`. Do the check in "Check of
   the earlier fixes".
5. Read each of the 11 files in scope from the top to the bottom, in the
   worktree. Look at each function, fake method, helper, and test case. Do
   not skim.
6. Apply the checklist of the focus of this round to each function and to
   each line. Do not stop at a number of findings. Report each finding
   that meets the bar in "What a finding must say".
7. Write `findings.md` and `findings.json`.

### Focus of the round

The focus of this round is {focus}.

1. Focus `full`: use each item of the checklist.
2. Focus `reduction`: first give a verdict on each applied fix of the
   earlier rounds. Then audit only for reduction: items 1, 3, and 6 of the
   checklist. In this focus, removal is the default. A finding whose
   `code_delta` plus `comment_delta` is above zero is an exception. It
   needs a strong reason in `buys`: what the growth buys, for example
   lower complexity or a removed repeat, and why that is worth more than
   the reduction. The runner rejects a growth finding whose `buys` has
   fewer than 40 characters. A `defect` or a `regression` finding needs no
   such reason.

### Checklist

Read each file in scope from the top to the bottom. Look at each function,
test case, and line, and ask if a careful reviewer would write it this
way. The items below are the minimum.

1. Line by line.
   1. Each line earns its place. Remove dead code, unused variables, and
      steps that have no effect.
   2. Simplify an expression that is harder to read than it needs to be.
   3. Prefer an early return to nested branches.
   4. Give each variable a name that says what it holds.
   5. Replace a magic number with a named constant where helpful (never
      rename or change a frozen constant).
2. Function by function.
   1. Each function does one job, and its name says what that job is.
   2. Split a long function or complex helper into helpers with clear
      names.
   3. Merge duplicated logic or duplicated test assertion sequences into a
      same-file or `controller_test_support` helper (keeping total
      effective assertions per case at or above baseline).
   4. Check const correctness, `noexcept`, and `[[nodiscard]]`.
   5. Pass each parameter in the right way: by value, by reference, by
      `const` reference, or as a view such as `std::span` or
      `std::string_view`.
3. Reduction.
   1. Inline a helper or a variable that has one use and no naming value.
   2. Remove a wrapper that only forwards. A wrapper with a job stays, for
      example a wrapper that takes a lock or bounds a thread join.
   3. Remove a defensive check that repeats an invariant, unless it guards
      a test safety or lifetime boundary listed in "Your role".
   4. Prefer a standard algorithm when it is shorter.
   5. Use `auto` where the line already shows the type.
4. Growth that earns its place. A split, an alias, or a named constant is
   welcome. Each such finding states what it buys in the field `buys`:
   lower complexity, a removed repeat, or a clearer name. Keep
   `test/fakes/fake_camera_gateway.cpp` under 560 lines.
5. Types and aliases.
   1. Add a `using` alias where a long type repeats.
   2. Use a C++23 idiom where it makes the code clearer, not only because
      it is newer.
   3. Keep all frozen fake types, enums, constants, and public methods in
      `fake_frame_source.hpp` and `fake_camera_gateway.hpp` unchanged.
6. Comments (run target: at least 35% fewer comment lines across `fakes`
   and `tests`). Delete is the default. A comment stays only if it states
   one of these protected things, and the code cannot show it:
   1. A thread, lock, or lifetime ordering rule (for example declaring
      `std::atomic<bool> exited` before `Rig`, bounded join in
      `~LimitedThread`, or `FakeCameraGateway` thread binding).
   2. The reason for a fixed value or camera/driver simulation rule (for
      example why `FakeCameraGateway` starts `TriggerSelector` on
      `AcquisitionStart`, or why `kLifecycleRuns` is 20 under sanitizers).
   3. A terse design section citation (section 8, 9, or 11).

   Shorten protected comments to one line where possible without losing
   the rule. Delete narration that restates the test setup or code. A new
   comment needs a finding that names its constraint in the field
   `constraint`, and it counts against the Q12 check.
7. Tests and fakes guardrails.
   1. Keep all 33 `Controller.*` names verbatim and all 19
      `ControllerStress.*` names verbatim (including `DestroyDuringPost`
      and `WedgeMessageNamesBothErrors`).
   2. Keep all 13 frozen constants (`kTolerance`, `kWaitLimit`,
      `kFrameWidth`, `kFrameHeight`, `kLifecycleRuns`, `kDestroyRuns`,
      `kTakeCloseRuns`, `kCreatedShutdownRuns`, `kDestroyDuringPostRuns`,
      `kCloseOpenRuns`, `kChaosSeed`, `kChaosRounds`, `kChaosChurn`) with
      exact names, types, and values — including **both branches** of
      `kLifecycleRuns = kSanitizedBuild ? 20 : 3`.
   3. Helper-aware Q8: extracting repeated assertions into a same-file or
      `controller_test_support` helper is allowed when total effective
      assertions per case do not drop and every assertion still verifies
      the same property.
   4. Keep `static_assert(FeedOptions{}.deadline == std::chrono::milliseconds{5000})`
      in `Controller.FeedOpenDeadline` and keep plain
      `test_acquisition_controller` fast (< 8.0 s).
   5. Do not reintroduce blind `sleep_for` calls where `Gate`,
      `queued_requests()`, `on_stream_start()`, `on_stream_stop()`, or
      `wait_for_call_count()` are used.
   6. Preserve `kWaitLimit * 2` on `start_gate` in
      `DestroyWithPendingRequest`, `std::atomic<bool> exited` before
      `Rig` in all 4 `WorkerExitMark` helpers, bounded join in
      `~LimitedThread()`, `FakeCameraGateway::bind_to_current_thread()` in
      `bound_init()`, and exception-catching
      `FakeFrameSource::close_admission() noexcept`.
   7. Keep `test/fakes/fake_camera_gateway.cpp` under 560 lines and keep
      all frozen Step 6–7 fake methods intact.
8. Defects. A real bug in fake internals or test helper code is a
   `defect` finding. The finding names the scenario that fails in the
   field `scenario`: the inputs or the timing, and the wrong result. A
   defect fix may not weaken any test assertion, lower any repeat/churn
   count, or change any frozen fake signature. A defect fix runs in its
   own stage and commit, before the other fixes.
9. Large files. Any file over 500 lines gets a deferred finding of the
   kind `split`, with the split points and the proposed file names — with
   three baseline exceptions that are intentionally over 500 lines after
   the step 5 refactor: `test/fakes/fake_camera_gateway.cpp` (553 lines),
   `test/controller_lifecycle_test.cpp` (530 lines), and
   `test/acquisition_controller_stress_test.cpp` (1,082 lines). Give those
   three files a `split` deferred finding ONLY if a concrete new split
   point would materially reduce complexity (not merely for being over 500
   lines at baseline). Do not split, create, delete, or merge any file.

The frozen fake contracts in `fake_frame_source.hpp` and
`fake_camera_gateway.hpp` are checked by Q7. Private members and internal
template helpers (`SubscriptionHooks`, `kScriptable`,
`report_scripted_type`, `scripted_value`, `not_modeled`) may be
refactored freely.

### What a finding must say

Each finding must be concrete. It names the file, the line, the function,
and a category. It says what is wrong and gives the change. It argues why
behavior, test strength, deterministic synchronization, and frozen fake
contracts stay the same. It states the expected change in code lines and
in comment lines.

This example shows the depth that you must give. It comes from the step 2
and 3 quality pass.

- Shallow, not acceptable: "frame_fanout.cpp: improve the readability of
  `FrameHolders::take`."
- Concrete, acceptable: "frame_fanout.cpp, `FrameHolders::take`,
  structure. Two loops walk `holders_`. The first looks for a holder with
  the same `receive_seq`. The second looks for a free holder. Merge them
  into one pass that remembers the first free holder and keeps scanning
  for a duplicate to the end. Behavior stays the same: a duplicate
  anywhere still wins, and the first free holder still gets the frame. No
  endpoint changes, because `FrameHolders` is in an anonymous namespace.
  Expected change: 4 fewer code lines, no comment line."

A finding that a reviewer could not apply without guessing is not a
finding. Give the exact new code or the exact steps when the change is
more than a word. Name the new helper, its parameters, and its return
type. Name each line to delete.

Rules for findings:

1. Do not propose a change that weakens a test, lowers an iteration count,
   reintroduces blind sleeps, or breaks a frozen fake contract. The one
   exception is a `defect` finding in private fake/test code.
2. Do not propose a change outside Pass B's 11 files in scope (production
   files, `CMakeLists.txt`, `test_clock.{hpp,cpp}`, and
   `installed_consumer/` are out of scope). A reference file is never in
   scope.
3. Do not propose a new `NOLINT`, a warning pragma, or a disabled test.
4. A finding on a test must keep each case, its name, and what each
   assertion checks. Say how the assertion still checks the same property.
5. If a checklist item conflicts with the reference code, follow the
   reference code. Write the conflict in the field `conflict` and in
   `findings.md`.
6. One finding covers one change. If two changes depend on each other,
   say so in both findings.
7. `code_delta` and `comment_delta` give the expected change in lines:
   negative for fewer lines, positive for more. A comment line is a line
   that holds a comment.

### Deferred findings

The deferred list is for Logan. It takes only three kinds of item:

1. `defect`: a real defect that this pass may not fix, for example one in
   production code, `CMakeLists.txt`, or a frozen fake interface. Give the
   scenario that fails.
2. `design`: a conflict between the code and the design. Give the design
   section.
3. `split`: a file over 500 lines (for `fake_camera_gateway.cpp`,
   `controller_lifecycle_test.cpp`, and
   `acquisition_controller_stress_test.cpp`, only if a concrete new split
   point would materially reduce complexity). Give the split points and
   the proposed file names.

Drop a wish or a suggestion that goes past the design. Do not record it.

### Check of the earlier fixes

From round 2 on, check that the earlier fixes weakened no test, no
iteration count (including both branches of `kLifecycleRuns`), no
synchronization safety rule, and no frozen fake contract. Do this for each
finding that an earlier record marks applied, in `defect-fixes.json` and
in `fixes.json`.

1. Find the change in the commits.
2. Compare the code before and after. Follow each path through the
   changed code: each branch, each early return, each loop exit, each
   lock, and each synchronization gate.
3. For a test change, check that every assertion (including inside any
   extracted helper) still checks the same value with the same expected
   result, and that both branches of `kLifecycleRuns` remain `20 : 3`.
4. Give the verdict `kept` if the behavior, test strength, and fake
   contracts stayed the same. For a defect fix, `kept` means that the fix
   did what its finding said and changed nothing else. Give `changed` if
   not.
5. For each `changed` verdict, write a finding with the category
   `regression` and the field `regression_of` set to the id of the earlier
   finding. Its change restores the behavior.

### findings.md

Write these parts:

1. One section for each of the 11 files in scope. Give the path of the
   file as the section title. List each function or test case in the file
   in order, and give the ids of its findings or the words "no finding".
   This list shows that you read each function and test case.
2. The findings, with each field of the JSON form in prose. Group them by
   file.
3. The total of the expected deltas: code lines and comment lines.
4. Conflicts between the checklist and the reference code.
5. From round 2 on, the verdict on each earlier fix, with the evidence.
6. The deferred findings.

### findings.json

Write it in this form. Ids are `r{round}-1`, `r{round}-2`, and so on, and
`r{round}-d1`, `r{round}-d2`, and so on for the deferred findings. The
`file` is the path relative to the worktree. The `line` is the line in
the worktree file now. `earlier_fixes` is an empty list in round 1. The
example shows the form only. Its values come from the step 2 and 3 pass.

```json
{"round": 1,
 "focus": "full",
 "findings": [
  {"id": "r1-1",
   "file": "src/venimapping_camera/src/frame_support/frame_fanout.cpp",
   "line": 32,
   "function": "FrameHolders::take",
   "category": "structure",
   "problem": "Two loops walk holders_ ...",
   "change": "Merge them into one pass that ...",
   "why_safe": "A duplicate anywhere still wins ... No endpoint changes, because ...",
   "code_delta": -4,
   "comment_delta": 0,
   "buys": "",
   "constraint": "",
   "scenario": "",
   "reference": "src/venimapping_camera/src/vimbax_camera_gateway.cpp, VimbaXCameraGateway::call",
   "conflict": "",
   "regression_of": ""}],
 "earlier_fixes": [
  {"id": "r1-1", "verdict": "kept", "evidence": "The merged loop ..."}],
 "deferred": [
  {"id": "r1-d1", "kind": "design",
   "file": "src/venimapping_camera/test/fakes/fake_camera_gateway.cpp", "line": 140,
   "text": "The fake and section 11 disagree about ...",
   "detail": "Section 11, Fakes"}]}
```

The fields:

1. `category` is one of `readability`, `logic`, `naming`, `structure`,
   `duplication`, `dead-code`, `best-practice`, `comments`, `tests`,
   `types`, `reduction`, `defect`, or `regression` (no `cmake`, because
   `CMakeLists.txt` is out of scope in Pass B).
2. `code_delta` and `comment_delta` are whole numbers.
3. `buys` is required when a delta is above zero. It names what the
   growth buys.
4. `constraint` is required when `comment_delta` is above zero. It names
   the thread/lifetime rule, the reason for a fixed value, or the design
   section that the new comment states.
5. `scenario` is required for a `defect` finding.
6. `reference`, `conflict`, and `regression_of` are optional.
7. A deferred finding has the `kind` `defect`, `design`, or `split`. Its
   `detail` gives the scenario that fails, the design section, or the
   split points and the file names.

The runner rejects `findings.json` if a field is missing or too short, if
a file is out of scope, if a category is not in the list, if a delta is
not a whole number, if a field that a delta requires is missing, or if an
earlier applied fix has no verdict. In the focus `reduction`, it also
rejects a growth finding without a strong reason. The runner also
rejects `findings.md` if it has no section for a file in scope.
