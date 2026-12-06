# Step 4 quality harness plan

This harness runs a code quality pass over the code of design step 4 of the
VeniMapping image acquisition design, the VimbaX frame source. A harness
run already implemented step 4, and the code works. Logan then applied the
clang-tidy and include audit fixes by hand. The pass makes the code more
readable, and it removes code and comments where nothing is lost. It does
not change what the code does, except for a defect fix in private code.
It keeps the interface of step 4 as the design states it.

The code quality is the purpose of the run. The harness only carries it.
The audit and fix prompts tell the agents what to look for and how deep to
go. Logan's review of `prompts/audit.md` is the only check on the depth of
the audit before the run. The dry run tests the plumbing, not the depth.

The runner code that the steps share is the harness core in
`docs/architecture/image-acquisition-harness/core/`. The code that the
quality steps share is the quality module in
`docs/architecture/image-acquisition-harness/quality/`. This folder holds
the step part: `step.py` (the data of the step and its check list),
`settings.json`, the prompts, and the dry run.

## Names

1. Step name in `RUN.md`, the status text, and the commit subjects:
   `Step 4 quality`.
2. Commit scope: `step4-quality` for the harness records. Code commits use
   the scope `camera`, for example
   `refactor(camera): apply the round 1 quality fixes`.
3. Trailers: `Step4-Quality-Stage`, `-Attempt`, `-Tool`, `-Account`, and
   `-Event`.
4. Agent stage variable: `STEP4_QUALITY_STAGE`.
5. Branch: `feat/image-acquisition-step-4-quality`.
6. Worktree: `../venimapping-image-acq-step-4-quality`.
7. Run folder:
   `/home/labuser/workspace/projects/venimapping-image-acq-step-4-quality-run`.

Logan makes the branch and the worktree. The harness does not.

## Commands

Run each command from the root of the quality worktree.

1. Preflight: `python3 docs/architecture/image-acquisition-harness/core/preflight.py docs/architecture/image-acquisition-step-4-quality`
2. Run: `python3 docs/architecture/image-acquisition-harness/core/run.py docs/architecture/image-acquisition-step-4-quality`
3. Resume: the run command again.
4. Dry run: `PYTHONDONTWRITEBYTECODE=1 python3 docs/architecture/image-acquisition-step-4-quality/dryrun/dryrun.py <empty folder>`
5. Unit tests: `PYTHONDONTWRITEBYTECODE=1 python3 -m pytest -p no:cacheprovider docs/architecture/image-acquisition-harness/tests`

The run exits with status 0 when the pass is complete and the remote has
the last commit. It exits with 2 when it stops for Logan, and with 3 when
the pass is complete but the last push failed.

No stage uses the camera. The preflight shows the driver item and the
camera item as `SKIP` lines.

The metric scripts have their own command lines. Source `scripts/env.sh`
first for the second and the third.

1. Size and comments:
   `python3 docs/architecture/image-acquisition-harness/quality/metrics.py --commit <rev> --group production=<header>,<source> --group tests=<test> --group cmake=<CMakeLists.txt>`
2. Complexity:
   `python3 docs/architecture/image-acquisition-harness/quality/complexity.py --commit <rev> --group production=<header>,<source> --group tests=<test>`
3. Build model: `python3 docs/architecture/image-acquisition-harness/quality/buildmodel.py --commit <rev>`,
   and `--compare <model.json>` to compare with a saved model.

## Decisions

Logan made these decisions on 2026-12-05.

1. One task, two phases. Phase 1 moved the general parts of the step 2-3
   quality harness into the quality module and changed no behavior. Phase 2
   built this step and added the new features to the module. Reason: the
   second user of the code shows which parts vary, so the move does not
   guess.
2. A shared quality module in `image-acquisition-harness/quality/`. Each
   quality step folder holds a config of data and its prompts. Reason:
   `core/` runs any step. Quality runs are one kind of step, and steps 5
   to 8 will each have one.
3. Two rounds. Round 1 uses the full checklist. Round 2 audits only for
   reduction: dead code, comments, inlining, duplication, and wrappers.
   Reason: step 4 is about 840 lines with `CMakeLists.txt`. The step 2-3
   run on about 1300 lines found 33, 25, and 18 findings, and the round 3
   findings were small.
4. Rotation. Each stage is pinned to its account. If that account hits its
   usage limit, the run waits for it. Reason: Claude personal wrote the
   step 4 code, so Codex audits first. No account audits its own fixes of
   the round before. Each account takes each role at most once.
5. No ThreadSanitizer stage. Reason: the design asks for no sanitizer in
   step 4, and rclcpp and Cyclone DDS would need a suppressions file.
6. Test environment: `ROS_DOMAIN_ID=42` and
   `ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST`, as in step 4.
   `test_vimbax_frame_source` must pass 5 runs in a row after each change.
7. Repairs: 3 fix repairs and 3 static repairs per round. When the repairs
   of a round run out, the run stops for Logan. It does not revert the
   round. Reason: round 1 is already committed and pushed, and resume
   works.
8. Include policy: the include audit decides which includes stay. The
   build is GCC only. No prompt asks for an explicit include of each
   standard facility. Reason: Logan applied the audit removals in
   `5b33b85`. A prompt rule that asks for the includes back would fight
   the audit in each round.
9. The design is the contract. Comments in the public header shrink to one
   line each, and they cite the design section where one applies. The
   header does not restate section 7.
10. Deferred findings: the list takes only a real defect that the pass may
    not fix, with the scenario that fails, and a conflict with the design,
    with the section. A file over 500 lines adds a split finding. A wish or
    a suggestion that goes past the design is dropped, not recorded.
11. Names: see "Names".

| Round | Focus | Audit | Defect fix and fix | Static fixes |
|---|---|---|---|---|
| 1 | full checklist | Codex | Claude work | Claude personal |
| 2 | reduction | Claude personal | Codex | Claude work |

A repair runs on the account of the stage whose change it repairs: a
failed check after the defect fix or the fix goes to the fix account, and a
failed check after the static fixes goes to the static account.

## Stages

The pipeline is a baseline, the two run-base tool stages, two rounds, and
a report stage. One round has these stages, in this order.

| Stage | Tool | Work | On failure |
|---|---|---|---|
| `rN-audit` | audit account | Reads the reference code, then audits each file in scope. Writes `findings.md` and `findings.json`. Changes no code. In round 2, it also gives a verdict on each round 1 fix. | The runner stops if a record is not valid. |
| `rN-defect` | fix account | Applies each `defect` finding in its own commit, for example `fix(camera): apply the round 1 defect fixes`. Writes `defect-fixes.md` and `defect-fixes.json`. Skipped when the audit has no `defect` finding. | The runner stops on a write out of scope. |
| `rN-defect-verify` | runner | Each check except Q12 and Q13. Skipped when the defect stage changed no file. | `rN-fix-repair` and `rN-defect-verify` again. |
| `rN-fix` | fix account | Applies each other finding in full or rejects it with a reason. Writes `fixes.md` and `fixes.json`. Skipped when the audit has no other finding. | The runner stops on a write out of scope. |
| `rN-check` | runner | Builds and tests, then runs Q1 to Q15. | `rN-fix-repair` and `rN-check` again. |
| `rN-tidy` | runner | Runs `scripts/tidy.sh check` and records each finding. | The runner stops if the tool does not finish. |
| `rN-includes` | runner | Runs `scripts/audit-includes.sh` and records each verified removal. | The runner stops if the tool does not finish. |
| `rN-static` | static account | Fixes each clang-tidy finding and applies each verified include removal. Skipped and recorded when neither tool reported a finding. | The runner stops on a write out of scope. |
| `rN-recheck` | runner | The checks of `rN-check` again. | `rN-static-repair` and `rN-recheck` again. |
| `rN-tidy-gate` | runner | clang-tidy again. A finding fails the stage. | `rN-static-repair`, `rN-recheck`, and the gate again. |
| `rN-includes-gate` | runner | The include audit again. A finding fails the stage. | `rN-static-repair`, `rN-recheck`, both gates again. |

The baseline stage runs first. At the run base it counts the compiler
warnings of a full build, builds and tests in the worktree with the driver
check, runs Q5, Q6, Q10, and Q14, and records the case list of each
target, the frozen interface, the frozen test values and the assertion
counts, the build model, the measures of each group, and the design
citations of `CMakeLists.txt`. Each of its checks must pass. A failure
stops the run, because no repair can fix the run base.

`baseline-tidy` and `baseline-includes` then run clang-tidy and the include
audit at the run base. Each must report zero findings, or the run stops.

The report stage runs last and writes `output/report.md`.

The tidy and include stages run one after the other, never with a build.
The include audit sizes its parallel compiles from the free memory when it
starts, so no stage runs beside it.

### Changes to the starting layout

The task gave a starting layout. The harness keeps the rotation, the
scope, the frozen checks, and the zero-findings rule. It changes these
parts.

1. `rN-defect-verify` runs the checks after the defect stage. Reason: the
   task says that each check except Q12 and Q13 runs after `rN-defect`.
   With its own check stage, a defect fix that breaks a check is repaired
   before the fix stage starts, and the commit of the defect fix keeps a
   passed check after it. The repair shares the count of the fix repairs.
2. `baseline-tidy` and `baseline-includes` are their own stages and not
   part of the baseline stage. Reason: each gets its own checkpoint, as in
   the step 2-3 quality pass, so a resume does not run a 3-minute audit
   again.
3. The skip rules of the step 2-3 quality pass stay. A check or gate stage
   is skipped when no file under `src/` changed since the last stage of the
   same kind passed with no finding. `rN-check` looks back only at
   `baseline`, `rN-check`, and `rN-recheck`, not at `rN-defect-verify`, so
   Q12 and Q13 always judge a round that changed a file.

## Scope

The agents may change only these four files. A write to another file
fails the agent stage, and the runner imports nothing from it. Paths are
relative to `src/venimapping_camera/`.

1. `include/venimapping_camera/vimbax_frame_source.hpp`
2. `src/vimbax_frame_source.cpp`
3. `test/vimbax_frame_source_test.cpp`
4. `CMakeLists.txt`

Agents never create or delete a file. File layout belongs to the design.

## Checks

Each check is a plain function in `quality/checks.py` with an id and a
default repairable flag. `step.py` lists them. A second entry with the same
id adds its result to the first, so Q14 and Q15 each show one line.

| Id | What the runner does | Source | Repairable |
|---|---|---|---|
| Q1 | Each file changed since the run base is one of the 4 files in scope. | Logan decision (scope) | yes |
| Q2 | `colcon build --symlink-install --packages-select venimapping_camera` exits 0. | Design step 4 exit check 1 | yes |
| Q3 | A full build in a fresh folder has no warning that the base of the round does not have. | Step 2-3 quality check S2.1w | yes |
| Q4 | `colcon test` exits 0, the summary has no error or failure, and each target has the case list of the baseline by name and count. Each case passed. A disabled or skipped case fails. | Design step 4 exit check 1, step 2-3 quality check Q3 | yes |
| Q5 | The 9 `Adapter.*` cases of design section 11 passed, `test_vimbax_frame_source` has no other case, and the 19 cases of steps 2 and 3 passed. | Design section 11, step 4 checks | yes |
| Q6 | `test_vimbax_frame_source` passes 5 runs in a row, each read from its own gtest XML. | Logan decision 6 | yes |
| Q7 | The clang AST snapshot of `vimbax_frame_source.hpp` equals the baseline. | Design section 7, lesson: a mechanical check holds the interface | yes |
| Q8 | The 5 frozen test constants keep their names, types, and values, and no case has fewer `EXPECT_` and `ASSERT_` calls in its body than at the baseline. | Step 4 review fixes, lesson: a goal that the harness does not measure can be missed | yes |
| Q9 | The build model of a scratch configure equals the baseline in what other packages and the install see. | Logan decision (whole `CMakeLists.txt` in scope) | yes |
| Q10 | The CMake layout rules of design section 12 still hold. | Design section 12 | yes |
| Q11 | No new `NOLINT`, pragma other than `#pragma once`, `DISABLED_`, `GTEST_SKIP`, `SKIP_TEST`, gtest filter, or `-Wno-` flag in a file in scope. | Step 2-3 quality check Q6 | yes |
| Q12 | The comment lines and the comment words of each group do not grow in the round. | Lesson: comments grew 15% when only prose asked for fewer | yes |
| Q13 | The total cognitive complexity of each C++ group does not rise in the round. | Lesson: keep the complexity gain of step 2-3 | yes |
| Q14 | The installed manifest lists `sensor_msgs`, the installed export files name the library and the header is installed, the frame API names neither `rclcpp` nor `sensor_msgs`, and `probes/camera_gateway_probe.cpp` is unchanged and the probe is installed. | Design step 4 exit check 2, step 3 exit check 3, step 2 exit check 3 | yes, but not on a git error |
| Q15 | The stage runs with the test environment, and no driver process runs before or after `colcon test`. Q6 also checks for a driver before and after the repeated runs, and a driver there fails Q6 with no repair. | Logan decision 6, design step 4 exit check 1 | no |

The baseline stage also has W0: the full warning build at the run base
exits 0.

After a failed build, Q1, Q7, Q8, Q9, Q10, Q11, Q12, and Q13 still run,
because they read only the sources and the scratch configure. The repair
then sees each failure at once.

Q12 and Q13 judge the round as a whole. They do not run in
`rN-defect-verify`. They run at `rN-check` and at each later check of the
round. The base of the round is the baseline in round 1, and the last
passed check stage of round 1 in round 2.

### Q7: the frozen interface

Q7 reuses the AST snapshot of the step 2-3 quality pass. The header
includes `rclcpp/node.hpp`, so the dump takes the include and define flags
of `src/vimbax_frame_source.cpp` from the compile database of the scratch
configure of Q9. These are frozen: `create` with its exact signature, the
five `FrameSource` overrides, the destructor, the four deleted members,
`final`, the private `Impl` declaration, the private constructor, and the
type and place of the private field `impl_`. The contents of `Impl` in the
`.cpp` file may change. A parameter name, a comment, and the layout may
change. A new `[[nodiscard]]` passes, and a removed one fails. At the run
base the snapshot has 16 lines.

### Q8: test strength

A probe includes the test file and copies each frozen constant into a new
`constexpr` variable. clang dumps the AST of each copy with its type and
its evaluated value. So `kMatchLimit{std::chrono::seconds{2}}` keeps the
entry, and `kStep = 8` fails. The frozen constants are `kMatchLimit`
(2000 ms), `kWidth` (4), `kHeight` (2), `kStep` (6), and
`kCameraClockStampNs` (12673 s).

The assertion count reads the tokens of the test file without its
comments. It counts each `EXPECT_*` and `ASSERT_*` call in the body of each
`TEST`, `TEST_F`, and `TEST_P`. A call in a helper does not count, so the
merge of two assertions into one helper call counts as fewer. At the run
base the counts are: `TopicName` 2, `EmptyNamespace` 2, `QosMatches` 3,
`QosIsBestEffort` 6, `Conversion` 12, `SequenceAcrossDiscards` 11,
`StampBasis` 6, `NoPixelCopy` 8, and `TransportLostPresent` 5.

### Q9: the build model

Q9 configures the package with `cmake` in a scratch folder of the run
folder, with `-DBUILD_TESTING=ON` and `-DCMAKE_EXPORT_COMPILE_COMMANDS=ON`.
`quality/buildmodel.py` reads the model from four places:

1. A probe that `CMAKE_PROJECT_INCLUDE` loads. It defers a call with
   `cmake_language(DEFER)` to the end of the top `CMakeLists.txt`. The call
   reads the evaluated properties of each target: the sources, the
   scalars such as `TYPE` and `CXX_EXTENSIONS`, and each list property in
   its own form and its `INTERFACE_` form. An item in both forms is
   `PUBLIC`, an item only in the `INTERFACE_` form is `INTERFACE`, and an
   item only in the own form is `PRIVATE`. A static library lists a private
   link item as `$<LINK_ONLY:item>`, so that item is `PRIVATE`.
2. The `add_test` and `set_tests_properties` lines of the generated
   `CTestTestfile.cmake`, without the backtrace.
3. The `file(INSTALL ...)` lines of the generated `cmake_install.cmake`.
4. The imported targets and their properties in the generated export
   files, and the lists of the `ament_cmake_export_*` files.

The comparison freezes each target, its sources as a set, each scalar,
each `PUBLIC` and `INTERFACE` item, each test line, each install line, and
each export. A removed private item passes, and the report lists it. A
removed warning option fails. A new item fails, and so does a change of
visibility.

Why this method: the CMake file API (codemodel v2 of CMake 3.28) gives
each target's own compile and link settings, but not its `INTERFACE_`
properties, so it cannot tell `PUBLIC` from `PRIVATE`. Its install entries
also drop the `FILES_MATCHING` patterns. A text parse of `CMakeLists.txt`
would fail a change of variable use or order. The configure reads what
CMake evaluates, in 1.4 s, so comments, order, whitespace, and variable use
do not change the model.

### Q10: the CMake layout

From the step 4 `check_cmake`, without its "only added lines" rule:

1. The block labels keep their names and order.
2. Each `add_library` sits in the labeled block of its own name.
3. The `install` calls equal the run base, and exactly one shared
   `install(TARGETS venimapping_camera_gateway_api
   venimapping_camera_vimbax_gateway ...)` call exists.
4. The `ament_export_*` lines equal the run base.
5. `find_package(ament_cmake_gtest ...)` appears once.
6. `venimapping_camera_vimbax_frame_source` has its own
   `install(TARGETS ... EXPORT export_${PROJECT_NAME} ...)` call, links only
   the frame API, `rclcpp`, and `sensor_msgs`, and reaches `src/` only
   through a `PRIVATE` include path.
7. `test_vimbax_frame_source` is added inside an `if(BUILD_TESTING)` of the
   frame source block.

### Q12 and Q13: comments and complexity

`quality/metrics.py` measures production (the header and the `.cpp` file),
tests, and CMake as separate groups. A comment line is a line that holds a
comment, also a trailing one. Comment words are the words of the comment
text. These do not count as comments:

1. The file banner.
2. The CMake block labels, which Q10 requires.
3. The `}  // namespace ...` closers. `.clang-format` is based on Google
   style, whose `FixNamespaceComments` adds them, so an agent cannot
   remove them. This rule is a change from the task, which named only the
   banner and the labels. With it, the reference density is 0.020, the
   rough count of the task. Without it, the closers alone would be half of
   the reference comments.

`quality/complexity.py` runs clang-tidy 20 with its own configuration,
`quality/complexity.yaml`: `readability-function-cognitive-complexity` and
`readability-function-size` at threshold 0. Q13 gates on the total of each
group, not on single functions. A lambda counts on its own, as clang-tidy
reports it. CMake has no complexity measure. Two settings came from the
real tool on 2026-12-05:

1. `IgnoreMacros` is on. Without it, each gtest assertion adds about 4,
   because the macros expand to branches. `Adapter.Conversion` then scores
   48 with its 12 assertions. That measure counts assertions, which Q8
   already freezes. With it, the test bodies score 0, because their only
   branches are the assertion macros. The 48 of the step 2-3 lessons is
   this effect.
2. The build adds the gtest include path as a system path. clang-tidy
   drops each diagnostic whose name comes from a system macro, and
   `TEST_F` declares each test body. So the measure uses a copy of the
   compile database with the gtest path as a plain include path. Without
   it, a test body that gains a branch would not show in Q13.

At the run base `0e5ebb5` the totals are 6 for production and 20 for
tests. The highest are `wait_until` 5, `find_reader` 4, `create` 3,
`take_frame` 2, and `Spinner` 2.

### Not gated, but measured

1. Run target: at least 50% fewer comment lines in the files in scope,
   from the run base to the end. The report states whether the run met it.
   A miss does not fail a stage, because a target per stage invites bad
   deletions.
2. Size: code lines, comment lines, comment words, code tokens, and
   complexity of each group after each stage that measures.
3. The line count of each file in scope after each stage.
4. The reference density: 19 comment lines in 958 code lines, 0.020 per
   code line. Step 4 production has 31 in 159 at the run base, 0.195.

The check stages write `output/metrics.md` with these numbers, so each
agent can read them.

## Agent records

`findings.json` of round N:

```json
{"round": 1, "focus": "full",
 "findings": [{"id": "r1-1", "file": "<path in scope>", "line": 32,
   "function": "...", "category": "reduction",
   "problem": "...", "change": "...", "why_safe": "...",
   "code_delta": -3, "comment_delta": 0,
   "buys": "<when a delta is above 0>", "constraint": "<when comment_delta is above 0>",
   "scenario": "<for a defect>", "reference": "", "conflict": "", "regression_of": ""}],
 "earlier_fixes": [{"id": "r1-1", "verdict": "kept", "evidence": "..."}],
 "deferred": [{"id": "r1-d1", "kind": "design", "file": "...", "line": 140,
   "text": "...", "detail": "Section 12, CMake layout"}]}
```

`defect-fixes.json` and `fixes.json` of round N:

```json
{"round": 1, "fixes": [{"id": "r1-1", "status": "applied", "reason": "...",
  "check": "...", "code_delta": -3, "comment_delta": 0}]}
```

The categories are the 11 of the step 2-3 quality pass and `reduction`,
`cmake`, and `defect`. The runner checks these rules. They set a floor.
They cannot prove depth.

1. A finding names a file in scope, a line, a function, and a category
   from the list. Its problem, change, and reason have at least 20, 30,
   and 30 characters.
2. `code_delta` and `comment_delta` are whole numbers. A delta above zero
   needs `buys`. A comment delta above zero needs `constraint`. A `defect`
   finding needs `scenario`.
3. In round 2, each finding other than a `defect` or a `regression` must
   use a reduction category (`readability`, `logic`, `naming`,
   `dead-code`, `reduction`, `duplication`, `comments`, or `cmake`). A
   finding whose two deltas add up to more than zero needs a strong reason
   in `buys`, at least 40 characters, and the fix stage may reject it as
   weak. Logan decided on 2026-12-05 that round 2 does not reject growth
   outright, but growth needs a strong reason.
4. A deferred finding has the kind `defect`, `design`, or `split`, a file
   in scope, a text, and a detail.
5. In round 2, each applied fix of round 1 needs a verdict, from the defect
   stage and from the fix stage. A `changed` verdict needs a `regression`
   finding.
6. The defect stage answers each `defect` finding once, and the fix stage
   each other finding. An applied fix names its check and its two deltas.

## Shared quality module

Phase 1 moved the step 2-3 quality code into the module and changed no
behavior. The step 2-3 quality dry run gave 209/209 with the same check
names in the same order, and the same prompts, `RUN.md`, `report.md`, and
`scope.md` apart from times and hashes. Each feature that phase 2 added is
optional, and its default keeps the step 2-3 quality pass as it was. The
step 2-3 quality dry run proves this. Its one change is the "Final state"
fix in the report.

| Feature | Reason | Effect on step 2-3 quality |
|---|---|---|
| A defect stage and its check stage, and the split of the findings between the defect and fix stages | Logan decision on bugs in private code | none, `defect` is off |
| A focus for each round, with the reduction rules | Decision 3 | none, no focus |
| Line deltas, `buys`, `constraint`, `scenario`, `check`, and deferred findings | Lesson: measure the goal | none, `deltas` is off |
| Pre-checks before the build and a driver check around the tests | Decision 6 | none, no pre-check and no guard |
| Two checks with one id add to one entry | Q14 and Q15 have several parts | none, the step 2-3 ids are unique |
| Run-base clang-tidy and include audit stages | The baseline needs zero findings | none, off |
| The size, comment, and complexity measures, Q12, Q13, and `metrics.md` | Lesson: comments grew | none, no groups |
| The scratch configure, Q9, and the compile flags of the interface dump | Whole `CMakeLists.txt` in scope, a header with rclcpp | none, off |
| Q8 test strength | Step 4 review fixes | none, off |
| Q10 layout, Q5 required cases, Q6 repeat, Q14 manifest and export, Q15 test environment | Design and decisions | none, not in its check list |
| Sorted checks and `checks.md` in the logs | A readable result for the repair | none, off |
| The report sections: deltas, measures, run target, citations, deferred findings, removed private items | Task section 8 | none, off |
| The "Final state" fix | It listed the skipped gates | the last tidy and include lines change |

## Dry run

`dryrun/dryrun.py` runs the real runner against a throwaway repository and
remote with the sandbox of the harness. It takes `src/` from commit
`0e5ebb5`, so the dry run still passes after the real run changes the
code. It adds one `PRIVATE` include directory that no source needs to the
run base, so that a fix can remove one. The design comes from the same
commit, so the citations are real. The fakes:

1. `dryrun/fake_colcon.py`: the step 4 fake colcon with one change. The
   scenario can name the worktree build that starts a fake driver, so that
   a driver can start during a check stage.
2. The step 2-3 quality `fake_tools.py` for clang-tidy and the include
   audit, used as it is.
3. `dryrun/fake_complexity.py` for the complexity measure.
4. `dryrun/fake_agent.py`: an audit writes valid findings with deltas. The
   defect and fix stages delete one real comment line for each finding,
   then add the bugs and changes that the scenario names. A repair undoes
   each recorded bug and keeps the quality changes.

The interface, test strength, and build model checks run the real
`clang++-20` and `cmake` on the real files. The env script of the dry run
sources the upstream ROS install and keeps the `PATH`, so that the fake
ros2 and the fake git stay first and no real `ros2` or `colcon` runs.

The scenarios:

1. units: Q1 on a git repository, the merge of one id, the record rules,
   the layout rules, the assertion counts, the comment measure, and the
   real Q7, Q8, and Q9 on copies of the real files, with changes that the
   rules allow and changes that they forbid.
2. success: both rounds in order, each agent stage on its account, the
   skipped defect and static stages, the baseline records, the prompts,
   `metrics.md`, and the report.
3. scope: a fix that writes `package.xml` fails its stage, and nothing is
   imported. The resume runs it again on the same account. The runner
   refuses the write before Q1 can see it, so units checks Q1 itself.
4. interface: a fix changes the signature of `create`. Q7 fails, and a
   repair fixes it.
5. strength: a fix changes `kMatchLimit` in round 1, and removes an
   assertion from `Adapter.Conversion` in round 2. Q8 fails each time.
6. tests: a fix renames a case in round 1 and disables one in round 2. Q4
   fails each time.
7. model: a `PRIVATE` link moves to `PUBLIC` and fails Q9. In round 2 a fix
   reorders `CMakeLists.txt`, removes a comment, and removes the unused
   include directory. Each check passes, and the report lists the removal.
8. warning: a fix removes `-Wpedantic`. Q9 fails.
9. comments: a fix adds comment lines. Q12 fails, and a repair follows.
10. complexity: a fix raises the total complexity. Q13 fails.
11. defects: the audit has a `defect` finding and a deferred finding.
    `r1-defect` runs on the fix account and makes its own commit, its
    checks run without Q12 and Q13, and round 2 skips `r2-defect`.
12. statics: clang-tidy and the include audit each report a finding. The
    static stage runs on the third account of the round, and the gates
    pass after it.
13. quota: Codex and the pinned account of `r1-fix` hit the limit. Each
    stage waits for its own account.
14. repair: a build error fails Q2, the source checks still run, and a
    repair on the same account fixes it.
15. exhaust: the repairs of round 2 run out. The run stops with a clear
    hint, and round 1 stays.
16. flaky: `Adapter.QosMatches` fails in run 3 of 5. Q6 fails.
17. driver: a driver starts during the build of `r1-check-1`. Q15 fails,
    and the run stops with no repair.
18. resume: Ctrl-C in the middle of round 2, and a resume on the same
    account.

Each scenario also checks the commits, the trailers, `RUN.md`, a clean
worktree, the test environment of each colcon call, no driver left, no
folder named `build`, `install`, or `log` in the run folder, and the
environment of the include audit.

## Not tested by the dry run

1. Real C++ from the agents, and the depth of a real audit.
2. The real colcon, clang-tidy, and include audit inside a run. The
   real-tool checks and the preflight ran them on the real tree.
3. The real complexity measure inside a run. The real-tool checks ran it
   on the four files.
