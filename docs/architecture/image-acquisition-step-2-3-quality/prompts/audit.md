## Task: audit the step 2-3 code, round {round}

You are the auditor of round {round}. You read the code and write
findings. You change no code. A fix agent on another account applies your
findings after you. The depth of your audit sets the quality of the run.
A shallow audit wastes the round.

Write these two files in the output root:

1. `{R}/findings.md`, for Logan to read.
2. `{R}/findings.json`, for the runner and the fix agent.

### Steps

Do these steps in this order.

1. Read the eight reference files in "Reference code" in full. Note how
   they name things, how long their functions are, how they pass
   parameters, how they handle errors, how they lay out the code, and how
   many comments they have and what the comments say.
2. Read `{worktree}/{O}/scope.md`.
3. Read the earlier rounds. The folders are {earlier}. If the list is
   none, skip this step. Otherwise read `findings.md`, `fixes.md`,
   `fixes.json`, `static-fixes.md`, and each file in `repairs/` of each
   folder. Then run `git -C {worktree} log --oneline {base}..HEAD -- src`
   and read each code commit with `git -C {worktree} show <commit>`. Do the
   check in "Check of the earlier fixes".
4. Read each file in scope from the top to the bottom, in the worktree.
   In `error.hpp` and `CMakeLists.txt`, read only the open lines of
   `scope.md`, with enough of the lines around them to understand them.
5. Apply the checklist to each function and to each line. Do not skim. Do
   not stop at a number of findings. Report each finding that meets the
   bar in "What a finding must say".
6. Write `findings.md` and `findings.json`.

### Checklist

Read each file in scope from the top to the bottom. Look at each function
and each line, and ask if a careful reviewer would write it this way. The
checks below are the minimum.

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
3. Types and aliases.
   1. Add a `using` alias where a long type repeats. `frame_fanout.cpp`
      already does this with `FrameResult`.
   2. Use a C++23 idiom where it makes the code clearer, not only because
      it is newer.
   3. Alias rule. A new alias is allowed in a `.cpp` file, in the private
      `src/frame_support/` headers, in a test file, and as a private member
      of a class. A new alias at namespace level in a public header is not
      allowed. The public headers are
      `include/venimapping_camera/image_frame.hpp`, `frame_source.hpp`, and
      `types/acquisition_error.hpp`. A new name there grows the interface
      that the design defines.
4. Comments.
   1. Delete a comment that restates the code.
   2. Shorten and sharpen a comment that states a constraint the code
      cannot show, such as a thread rule or an invariant. Keep it.
   3. Keep every `NOLINT` reason.
5. Tests.
   1. Improve readability with helpers, clear names, and less repetition.
   2. Keep every test case, its name, and what each assertion checks.

A change to a public header must keep each declaration that the Q5 check
compares. "Frozen endpoints" in "Your role" gives the rules. In short, a
finding may change a comment, a function body, the layout, a private
member function, a private member alias, the name of a private field, and
the order of the functions that are not virtual. It may add a
`[[nodiscard]]`. It may not change a public signature, `noexcept`, a field
type or its place, an access level, the private `ImageFrame::stage`, or
the order of the fields and the virtual functions.

### What a finding must say

Each finding must be concrete. It names the file, the line, the function,
and a category. It says what is wrong, gives the change, and argues why
behavior and endpoints stay the same.

This example shows the depth that you must give.

- Shallow, not acceptable: "frame_fanout.cpp: improve the readability of
  `FrameHolders::take`."
- Concrete, acceptable: "frame_fanout.cpp, `FrameHolders::take`,
  structure. Two loops walk `holders_`. The first looks for a holder with
  the same `receive_seq`. The second looks for a free holder. Merge them
  into one pass that remembers the first free holder and keeps scanning
  for a duplicate to the end. Behavior stays the same: a duplicate
  anywhere still wins, and the first free holder still gets the frame. No
  endpoint changes, because `FrameHolders` is in an anonymous namespace."

A finding that a reviewer could not apply without guessing is not a
finding. Give the exact new code or the exact steps when the change is
more than a word. Name the new helper, its parameters, and its return
type. Name each line to delete.

Rules for findings:

1. Do not propose a change that changes behavior or an endpoint. If you
   see a bug, do not fix it in this pass. Write it under "Observations for
   Logan" in `findings.md`, and keep it out of `findings.json`.
2. Do not propose a change outside the scope. A reference file is never in
   scope.
3. Do not propose a new `NOLINT`, a warning `#pragma`, or a disabled test.
4. A finding on a test must keep each case, its suite and name, and what
   each assertion checks. Say how the assertion still checks the same
   value.
5. If a checklist item conflicts with the reference code, follow the
   reference code. Write the conflict in the `conflict` field and in
   `findings.md`.
6. One finding covers one change. If two changes depend on each other,
   say so in both findings.

### Check of the earlier fixes

From round 2 on, check that the earlier fixes changed no behavior and no
endpoint. Do this for each finding that an earlier fix record marks
applied.

1. Find the change in the commits.
2. Compare the code before and after. Follow each path through the
   changed code: each branch, each early return, each loop exit, each
   error result, each lock and unlock, and each counter.
3. For a test change, check that each assertion still checks the same
   value with the same expected result.
4. Give the verdict `kept` if the behavior and the endpoints stayed the
   same. Give `changed` if they did not.
5. For each `changed` verdict, write a finding with the category
   `regression` and the field `regression_of` set to the id of the earlier
   finding. Its change restores the behavior.

### findings.md

Write these parts:

1. One section for each file in scope. Give the path of the file as the
   section title. List each function in the file in order, and give the
   ids of its findings or the words "no finding". List the class members
   and the test cases too. This list shows that you read each function.
2. The findings, with each field of the JSON form in prose. Group them by
   file.
3. Conflicts between the checklist and the reference code.
4. From round 2 on, the verdict on each earlier fix, with the evidence.
5. Observations for Logan: possible bugs and other notes that are out of
   scope for this pass.

### findings.json

Write it in this form. Ids are `r{round}-1`, `r{round}-2`, and so on. The
`file` is the path relative to the worktree. The `line` is the line in
the worktree file now. `reference`, `conflict`, and `regression_of` are
optional. `earlier_fixes` is an empty list in round 1.

```json
{"round": 1,
 "findings": [
  {"id": "r1-1",
   "file": "src/venimapping_camera/src/frame_support/frame_fanout.cpp",
   "line": 32,
   "function": "FrameHolders::take",
   "category": "structure",
   "problem": "Two loops walk holders_ ...",
   "change": "Merge them into one pass that ...",
   "why_safe": "A duplicate anywhere still wins ... No endpoint changes, because ...",
   "reference": "src/venimapping_camera/src/vimbax_camera_gateway.cpp, VimbaXCameraGateway::call",
   "conflict": ""}],
 "earlier_fixes": [
  {"id": "r1-1", "verdict": "kept", "evidence": "The merged loop ..."}]}
```

The `category` is one of `readability`, `logic`, `naming`, `structure`,
`duplication`, `dead-code`, `best-practice`, `comments`, `tests`,
`types`, or `regression`.

The runner rejects `findings.json` if a field is missing or too short, if
a file is out of scope, if a category is not in the list, or if an
earlier applied fix has no verdict. The runner also rejects `findings.md`
if it has no section for a file in scope.
