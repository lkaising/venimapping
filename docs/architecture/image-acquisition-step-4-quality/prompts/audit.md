## Task: audit the step 4 code, round {round}

You are the auditor of round {round}. The focus of this round is
{focus}. You read the code and write findings. You change no code. A fix
agent on another account applies your findings after you. The depth of
your audit sets the quality of the run. A shallow audit wastes the round.

Write these two files in the output root:

1. `{R}/findings.md`, for Logan to read.
2. `{R}/findings.json`, for the runner and the fix agent.

### Judgment

The checklist below says what to look for. It is not a set of rules. Use
judgment on each finding, and say why. The checks in "Checks" of "Your
role" are the hard limits.

Removal is a goal of the same rank as readability. For each line, ask if
the code would lose anything without it. If it would not, the line goes.

### Steps

Do these steps in this order.

1. Read the eight reference files in "Reference code" in full. Note how
   they name things, how long their functions are, how they pass
   parameters, how they handle errors, how they lay out the code, and how
   many comments they have and what the comments say.
2. Read `{worktree}/{O}/metrics.md`. Note the comment lines, the comment
   words, and the complexity of each group.
3. Read the step 4 review fixes in
   `{worktree}/docs/architecture/image-acquisition-step-4/output/fixes.md`.
   The step 4 review made five tests stricter. No finding may undo any of
   it.
4. Read the earlier rounds. The folders are {earlier}. If the list is
   none, skip this step. Otherwise read `findings.md`, `defect-fixes.md`,
   `fixes.md`, `fixes.json`, `static-fixes.md`, and each file in
   `repairs/` of each folder. Then run
   `git -C {worktree} log --oneline {base}..HEAD -- src` and read each code
   commit with `git -C {worktree} show <commit>`. Do the check in "Check of
   the earlier fixes".
5. Read each file in scope from the top to the bottom, in the worktree.
   Look at each function and each line. Do not skim.
6. Apply the checklist of the focus of this round to each function and to
   each line. Do not stop at a number of findings. Report each finding
   that meets the bar in "What a finding must say".
7. Write `findings.md` and `findings.json`.

### Focus of the round

The focus of this round is {focus}.

1. Focus `full`: use each item of the checklist.
2. Focus `reduction`: first give a verdict on each applied fix of the
   earlier rounds. Then audit only for reduction: items 1, 3, and 6 of the
   checklist, and the comment part of item 8. In this focus, removal is the
   default. A finding whose `code_delta` plus `comment_delta` is above zero
   is an exception. It needs a strong reason in `buys`: what the growth buys,
   for example lower complexity or a removed repeat, and why that is worth
   more than the reduction. The runner rejects a growth finding whose `buys`
   has fewer than 40 characters. A `defect` or a `regression` finding needs
   no such reason.

### Checklist

Read each file in scope from the top to the bottom. Look at each function
and each line, and ask if a careful reviewer would write it this way. The
items below are the minimum.

1. Line by line.
   1. Each line earns its place. Remove dead code, unused variables, and
      steps that have no effect.
   2. Simplify an expression that is harder to read than it needs to be.
   3. Prefer an early return to nested branches.
   4. Give each variable a name that says what it holds.
   5. Replace a magic number with a named constant.
2. Function by function.
   1. Each function does one job, and its name says what that job is.
   2. Split a long function into helpers with clear names.
   3. Merge duplicated logic into one helper.
   4. Check const correctness, `noexcept`, and `[[nodiscard]]`.
   5. Pass each parameter in the right way: by value, by reference, by
      `const` reference, or as a view such as `std::span` or
      `std::string_view`.
3. Reduction.
   1. Inline a helper or a variable that has one use and no naming value.
   2. Remove a wrapper that only forwards. A wrapper with a job stays, for
      example a wrapper that takes a lock.
   3. Remove a defensive check that repeats an invariant.
   4. Prefer a standard algorithm when it is shorter.
   5. Use `auto` where the line already shows the type.
4. Growth that earns its place. A split, an alias, or a named constant is
   welcome. Each such finding states what it buys in the field `buys`:
   lower complexity, a removed repeat, or a clearer name.
5. Types and aliases.
   1. Add a `using` alias where a long type repeats.
   2. Use a C++23 idiom where it makes the code clearer, not only because
      it is newer.
   3. Add no new name at namespace level in the public header
      `vimbax_frame_source.hpp`.
6. Comments. Delete is the default. A comment stays only if it states one
   of these four things, and the code cannot show it:
   1. A thread rule, for example that the callbacks run on the thread that
      spins the node.
   2. A lifetime rule, for example that the node must outlive the adapter.
   3. The reason for a fixed value, for example the QoS.
   4. A design section, or an rclcpp source line that explains a catch.

   You may shorten such a protected comment. Do not delete it. Keep each to
   one line where possible. A comment that restates the code goes. A
   comment that restates the design goes, and a one-line citation of the
   design section may take its place. A new comment needs a finding that
   names its constraint in the field `constraint`. A new comment counts
   against the Q12 check.
7. Tests.
   1. Improve readability with helpers, clear names, and less repetition.
   2. Keep every case, its name, and what each assertion checks.
   3. Do not lower the number of `EXPECT_` and `ASSERT_` calls in the body
      of a case. A helper that holds two assertions counts as one call in
      the body. So do not merge two assertions into one helper call.
   4. Do not change a frozen test value: `kMatchLimit` (2000 ms),
      `kWidth` (4), `kHeight` (2), `kStep` (6), and `kCameraClockStampNs`
      (12673 s). Keep their names and types too.
   5. Do not weaken a check that the step 4 review fix made stricter. Read
      the step 4 `fixes.md`. These are the five: the padded row of
      `kStep`, the zero count and the two-sided match of
      `Adapter.QosMatches`, the retained owner of `Adapter.NoPixelCopy`,
      the limit of `wait_until`, and the `message_lost` event handler of
      `Adapter.TransportLostPresent`.
8. CMake.
   1. Use one style for the `target_*` calls, the block labels, and the
      variable names.
   2. Remove a repeated setting.
   3. Remove a stale or redundant comment.
   4. Remove what the build does not use. A private link library, include
      directory, or compile option that the build does not need may go.
      Keep each warning option and each `PUBLIC` or `INTERFACE` item.
   5. The layout rules of design section 12 must still hold.
9. Defects. A real bug in private code is a `defect` finding. Private code
   is `VimbaXFrameSource::Impl`, the anonymous namespace of the `.cpp`
   file, and the test helpers. The finding names the scenario that fails
   in the field `scenario`: the inputs or the timing, and the wrong result.
   A defect fix may not change the interface, a frozen test value, or the
   behavior that a case checks. A defect fix runs in its own stage and
   commit, before the other fixes.
10. Large files. A file over 500 lines gets a deferred finding of the kind
    `split`, with the split points and the proposed file names. Do not
    split a file. No agent creates a file.

The interface of `vimbax_frame_source.hpp` is frozen. The Q7 check in
"Checks" gives what may change. In short, a finding may change a comment,
the layout, a parameter name, and the contents of `Impl` in the `.cpp`
file. It may add a `[[nodiscard]]`. It may not change a public signature,
`noexcept`, `final`, the deleted members, the private `Impl` declaration,
the private constructor, or the type of the private field.

### What a finding must say

Each finding must be concrete. It names the file, the line, the function,
and a category. It says what is wrong and gives the change. It argues why
behavior and the interface stay the same. It states the expected change
in code lines and in comment lines.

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

1. Do not propose a change that changes behavior or the interface. The
   one exception is a `defect` finding in private code.
2. Do not propose a change outside the scope. A reference file is never in
   scope.
3. Do not propose a new `NOLINT`, a warning pragma, or a disabled test.
4. A finding on a test must keep each case, its name, and what each
   assertion checks. Say how the assertion still checks the same value.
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
   the interface or out of scope. Give the scenario that fails.
2. `design`: a conflict between the code and the design. Give the design
   section.
3. `split`: a file over 500 lines. Give the split points and the proposed
   file names.

Drop a wish or a suggestion that goes past the design. Do not record it.

### Check of the earlier fixes

From round 2 on, check that the earlier fixes changed no behavior and no
interface. Do this for each finding that an earlier record marks applied,
in `defect-fixes.json` and in `fixes.json`.

1. Find the change in the commits.
2. Compare the code before and after. Follow each path through the
   changed code: each branch, each early return, each loop exit, each
   error result, each lock, and each counter.
3. For a test change, check that each assertion still checks the same
   value with the same expected result.
4. Give the verdict `kept` if the behavior and the interface stayed the
   same. For a defect fix, `kept` means that the fix did what its finding
   said and changed nothing else. Give `changed` if not.
5. For each `changed` verdict, write a finding with the category
   `regression` and the field `regression_of` set to the id of the earlier
   finding. Its change restores the behavior.

### findings.md

Write these parts:

1. One section for each file in scope. Give the path of the file as the
   section title. List each function in the file in order, and give the
   ids of its findings or the words "no finding". In the test file, list
   each case. In `CMakeLists.txt`, list each block. This list shows that
   you read each function.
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
   "file": "src/venimapping_camera/CMakeLists.txt", "line": 140,
   "text": "The code and section 12 disagree about ...",
   "detail": "Section 12, CMake layout"}]}
```

The fields:

1. `category` is one of `readability`, `logic`, `naming`, `structure`,
   `duplication`, `dead-code`, `best-practice`, `comments`, `tests`,
   `types`, `reduction`, `cmake`, `defect`, or `regression`.
2. `code_delta` and `comment_delta` are whole numbers.
3. `buys` is required when a delta is above zero. It names what the
   growth buys.
4. `constraint` is required when `comment_delta` is above zero. It names
   the thread rule, the lifetime rule, the reason for a fixed value, or
   the design section that the new comment states.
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
