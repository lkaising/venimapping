## Task: audit the step 5 production code (Pass A), round {round}

You are the auditor of round {round} of Pass A (production controller code
and the step 5 block of `CMakeLists.txt`). The focus of this round is
{focus}. You read the code and write findings. You change no code. A fix
agent on another account applies your findings after you. The depth of
your audit sets the quality of the run. A shallow audit wastes the round.

Write these two files in the output root:

1. `{R}/findings.md`, for Logan to read.
2. `{R}/findings.json`, for the runner and the fix agent.

### Judgment

The checklist below says what to look for. It is not a set of rules. Use
judgment on each finding, and say why. The checks in "Checks" and the
invariants in "Step 5 concurrency and design invariants" of "Your role"
are the hard limits.

Removal is a goal of the same rank as readability. For each line, ask if
the code would lose anything without it. If it would not, the line goes.

### Steps

Do these steps in this order.

1. Read the eight reference files in "Reference code" in full. Note how
   they name things, how long their functions are, how they pass
   parameters, how they handle errors, how they lay out the code, and how
   many comments they have and what the comments say.
2. Read `{worktree}/{O}/metrics.md` and `{worktree}/{O}/scope.md`. Note
   the comment lines, the comment words, and the complexity of each group,
   and note the exact open lines of `CMakeLists.txt`.
3. Read the step 5 review fixes in
   `{worktree}/docs/architecture/image-acquisition-step-5/output/fixes.md`.
   No finding may undo any behavioral fix or concurrency rule established
   there or in the step 5 refactor.
4. Read the earlier rounds. The folders are {earlier}. If the list is
   none, skip this step. Otherwise read `findings.md`, `defect-fixes.md`,
   `fixes.md`, `fixes.json`, `static-fixes.md`, and each file in
   `repairs/` of each folder. Then run
   `git -C {worktree} log --oneline {base}..HEAD -- src` and read each code
   commit with `git -C {worktree} show <commit>`. Do the check in "Check of
   the earlier fixes".
5. Read each of the 12 production files in full and the open step 5 block
   of `CMakeLists.txt`, from top to bottom, in the worktree. Look at each
   function and each line. Do not skim.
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
   is an exception. It needs a strong reason in `buys`: what the growth
   buys, for example lower complexity or a removed repeat, and why that is
   worth more than the reduction. The runner rejects a growth finding whose
   `buys` has fewer than 40 characters. A `defect` or a `regression`
   finding needs no such reason.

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
      example a wrapper that takes a lock or pins a `shared_ptr`.
   3. Remove a defensive check that repeats an invariant, unless it guards
      a concurrency or lifetime boundary listed in "Your role".
   4. Prefer a standard algorithm when it is shorter.
   5. Use `auto` where the line already shows the type.
4. Growth that earns its place. A split, an alias, or a named constant is
   welcome. Each such finding states what it buys in the field `buys`:
   lower complexity, a removed repeat, or a clearer name. Keep
   `src/acquisition_controller.cpp` under 400 lines.
5. Types and aliases.
   1. Add a `using` alias where a long type repeats.
   2. Use a C++23 idiom where it makes the code clearer, not only because
      it is newer.
   3. Add no new name at namespace level in `acquisition_controller.hpp`
      or `controller_test_access.hpp`.
6. Comments (run target: at least 50% fewer comment lines). Delete is the
   default. A comment stays only if it states one of these protected
   things, and the code cannot show it:
   1. A thread rule or lock-ordering rule (for example worker-only access,
      `ControlBlock::mutex_` -> `RequestState::mutex`, or unlocking across
      `worker_.join()` / gateway calls).
   2. A lifetime pinning or ownership rule (for example pinning
      `shared_ptr<ControlBlock>` across `post_request()` / `shutdown()`,
      or `Feed::subscription_` + `LeaseLink` close-before-exchange).
   3. The reason for a fixed value or camera/driver quirk (for example
      `TriggerSelector` `kDriver` vs `kGateway`, `Mono8`/`Mono12` start
      gate, or float tolerance).
   4. A terse design section citation (section 8 or 9).

   Shrink `acquisition_controller.hpp` comments (currently 65 comment
   lines in 88 code lines, density 0.739) to terse one-liners citing
   design section 8 or 9; never restate design prose in the header.
   Shorten protected comments to one line where possible without losing
   the rule. Delete narration that restates the code. A new comment needs
   a finding that names its constraint in the field `constraint`, and it
   counts against the Q12 check.
7. Concurrency and design invariants. Verify that every proposed change
   preserves all five invariants in "Step 5 concurrency and design
   invariants" of "Your role":
   1. Single-mutex `ControlBlock` (1 `std::mutex`, 2 CVs, stop state
      derived from `kStopping`/`kStopped`, `RequestState::mutex` strictly
      a leaf lock, undelivered `Feed` destroyed outside
      `RequestState::mutex`, never holding `mutex_` across `join()`,
      `before_init_wait_()`, or gateway/source calls).
   2. `worker_wake_.notify_one()` inside `mutex_` in `post_request()`;
      `shared_ptr<ControlBlock>` pinned around `post_request()` only
      (dropped before `request->wait()`) in `Impl::open()` and across
      `control->shutdown()` in `AcquisitionController::shutdown()`.
   3. `Feed::subscription_` as `std::shared_ptr<FrameSubscription>`, never
      mutated by `Feed::close()`; lock-free `LeaseLink` (0 mutexes,
      `weak_ptr<FrameSubscription>`, `atomic<bool> released_`) closing the
      subscription before `released_.exchange(true, memory_order_acq_rel)`.
   4. Worker-only `StreamSession` (0 mutexes), non-speculative lease
      ownership (`prepare_stream()` before inserting into `leases_`,
      atomic `publish_state_and_leases()` on cold start),
      `!leases_.empty()` in `recover_from_stream_failure()` (never peeking
      at `link->released()`), `kWedged` shutdown running exactly one
      `stream_stop()` while preserving `last_error`, and `TriggerSelector`
      `kDriver` skipping `TriggerMode` while `kGateway` continues.
   5. No `get_image` or `GetImageOptions` outside comments in
      `acquisition_controller.hpp`.
8. CMake (ONLY the open lines of `CMakeLists.txt` listed in
   `{worktree}/{O}/scope.md`).
   1. Never touch any line outside the step 5 hunks in `scope.md`.
   2. Keep the deferred `LINK_LIBRARIES` no-ROS check inside the
      `venimapping_camera_acquisition` block.
   3. Remove stale or redundant comments within the step 5 block.
   4. Keep the section 12 layout rules (Q10), the build model (Q9), and
      the `PRIVATE src` include paths on the library and both test
      targets.
9. Defects. A real bug in private code is a `defect` finding. Private code
   is `AcquisitionController::Impl`, `ControlBlock`, `StreamSession`,
   `LeaseLink`, `RequestState`, `profile_readback`, `stream_formats`, and
   anonymous namespaces of the `.cpp` files. The finding names the
   scenario that fails in the field `scenario`: the inputs or the timing,
   and the wrong result. A defect fix may not change the frozen interface
   or weaken any invariant. A defect fix runs in its own stage and commit,
   before the other fixes.
10. Large files. Any file over 500 lines gets a deferred finding of the
    kind `split`, with the split points and the proposed file names — with
    one baseline exception: `src/acquisition_support/stream_session.cpp`
    (592 lines at baseline) is intentionally over 500 lines after the step
    5 refactor. Give `stream_session.cpp` a `split` deferred finding ONLY
    if a concrete new split point would materially reduce complexity (not
    merely for being over 500 lines at baseline). Do not split, create,
    delete, or merge any file.

The interfaces of `acquisition_controller.hpp` and
`controller_test_access.hpp` are frozen. The Q7 check in "Checks" gives
what may change. In short, a finding may change a comment, the layout, a
parameter name, and the contents of `Impl` in `acquisition_controller.cpp`.
It may add a `[[nodiscard]]`. It may not change any public signature,
`noexcept`, `final`, deleted members, friend declarations, private field
layouts, or the design-named private members (`Feed::Feed`,
`AcquisitionController::Impl`, `AcquisitionController::AcquisitionController`).

### What a finding must say

Each finding must be concrete. It names the file, the line, the function,
and a category. It says what is wrong and gives the change. It argues why
behavior, concurrency invariants, and the interface stay the same. It
states the expected change in code lines and in comment lines.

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

1. Do not propose a change that changes behavior, concurrency invariants,
   or the interface. The one exception is a `defect` finding in private
   code.
2. Do not propose a change outside the scope (or outside the open step 5
   hunks of `CMakeLists.txt`). A reference file is never in scope.
3. Do not propose a new `NOLINT`, a warning pragma, or a disabled test.
4. If a checklist item conflicts with the reference code, follow the
   reference code. Write the conflict in the field `conflict` and in
   `findings.md`.
5. One finding covers one change. If two changes depend on each other,
   say so in both findings.
6. `code_delta` and `comment_delta` give the expected change in lines:
   negative for fewer lines, positive for more. A comment line is a line
   that holds a comment.

### Deferred findings

The deferred list is for Logan. It takes only three kinds of item:

1. `defect`: a real defect that this pass may not fix, for example one in
   the interface or out of scope. Give the scenario that fails.
2. `design`: a conflict between the code and the design. Give the design
   section.
3. `split`: a file over 500 lines (for `stream_session.cpp`, only if a
   concrete new split point would materially reduce complexity). Give the
   split points and the proposed file names.

Drop a wish or a suggestion that goes past the design. Do not record it.

### Check of the earlier fixes

From round 2 on, check that the earlier fixes changed no behavior, no
concurrency invariant, and no interface. Do this for each finding that an
earlier record marks applied, in `defect-fixes.json` and in `fixes.json`.

1. Find the change in the commits.
2. Compare the code before and after. Follow each path through the
   changed code: each branch, each early return, each loop exit, each
   error result, each lock, each atomic ordering, each lifetime pin, and
   each counter.
3. Give the verdict `kept` if the behavior, invariants, and interface
   stayed the same. For a defect fix, `kept` means that the fix did what
   its finding said and changed nothing else. Give `changed` if not.
4. For each `changed` verdict, write a finding with the category
   `regression` and the field `regression_of` set to the id of the earlier
   finding. Its change restores the behavior.

### findings.md

Write these parts:

1. One section for each of the 13 files in scope. Give the path of the
   file as the section title. List each function in the file in order, and
   give the ids of its findings or the words "no finding". In
   `CMakeLists.txt`, cover the open `venimapping_camera_acquisition` block.
   This list shows that you read each function.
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
