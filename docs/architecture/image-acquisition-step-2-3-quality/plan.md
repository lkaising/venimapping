# Step 2-3 quality harness plan

This harness runs a code quality pass over the code of design steps 2 and 3
of the VeniMapping image acquisition design, with no person present. Step 2
is the acquisition error domain, and step 3 is the frame API. A harness run
already implemented both steps, and the code passes the build, the tests,
ThreadSanitizer, clang-tidy, and the include audit. The pass improves
readability, logic, structure, and best practice. It does not change what
the code does, and it keeps each endpoint of steps 2 and 3.

The runner code that the steps share is the harness core in
`docs/architecture/image-acquisition-harness/`. The code that the quality
steps share is the quality module in
`docs/architecture/image-acquisition-harness/quality/`: the checks, the
agent records, the report, the stage handlers, the skip rules, and the
preflight items. This folder holds the step part: `step.py` (the data of
the step and its check list), `settings.json`, the prompts, and the dry
run.

The quality module came from this folder on 2026-12-05, when step 4
quality became its second user. The move changed no behavior. The dry run
gives the same checks in the same order, and the same prompts, `RUN.md`,
and `report.md` apart from times, hashes, PIDs, and durations. The step
2-3 exit checks that this step reuses moved into the quality module too,
so this folder no longer loads the step 2-3 `checks.py` by its path.

The code quality is the purpose of the run. The harness only carries it.
The audit and fix prompts tell the agents what to look for and how deep to
go. Logan's review of `prompts/audit.md` is the only check on the depth of
the audit before the run. The dry run tests the plumbing, not the depth.

## Names

1. Step name in `RUN.md`, the status text, and the commit subjects:
   `Step 2-3 quality`.
2. Commit scope: `step2-3-quality` for the harness records. Code commits use
   the scope `camera`, for example
   `refactor(camera): apply the round 1 quality fixes`.
3. Trailers: `Step2-3-Quality-Stage`, `-Attempt`, `-Tool`, `-Account`, and
   `-Event`.
4. Agent stage variable: `STEP2_3_QUALITY_STAGE`.
5. Branch: `feat/image-acquisition-step-2-3-quality`.
6. Worktree: `../venimapping-image-acq-step-2-3-quality`.
7. Run folder: `/home/labuser/workspace/projects/venimapping-image-acq-step-2-3-quality-run`.

Logan makes the branch and the worktree. The harness does not.

## Commands

Run each command from the root of the quality worktree.

1. Preflight: `python3 docs/architecture/image-acquisition-harness/core/preflight.py docs/architecture/image-acquisition-step-2-3-quality`
2. Run: `python3 docs/architecture/image-acquisition-harness/core/run.py docs/architecture/image-acquisition-step-2-3-quality`
3. Resume: the run command again.
4. Dry run: `PYTHONDONTWRITEBYTECODE=1 python3 docs/architecture/image-acquisition-step-2-3-quality/dryrun/dryrun.py <empty folder>`
5. Core unit tests: `PYTHONDONTWRITEBYTECODE=1 python3 -m pytest -p no:cacheprovider docs/architecture/image-acquisition-harness/tests`

The run exits with status 0 when the pass is complete and the remote has
the last commit. It exits with 2 when it stops for Logan, and with 3 when
the pass is complete but the last push failed.

No stage uses the camera. The preflight shows the driver item and the
camera item as `SKIP` lines.

## Accounts

There are three accounts: Claude personal, Codex, and Claude work. Each
round uses all three in a fixed rotation.

| Round | Audit | Fix | Static fixes |
|---|---|---|---|
| 1 | Claude personal | Codex | Claude work |
| 2 | Codex | Claude work | Claude personal |
| 3 | Claude work | Claude personal | Codex |

A repair runs on the account of the stage whose change it repairs: a
failed check after the fix goes to the fix account, and a failed check
after the static fixes goes to the static account. A ThreadSanitizer
failure goes to the fix account, because the static fixes only remove
includes and fix clang-tidy findings.

Each Claude stage kind names its account with the core key `account`. On a
quota error the stage waits for that account to reset and runs on it
again. It does not move to the other Claude account. Codex has one
account, so a Codex stage waits for Codex.

## Stages

The pipeline is a baseline stage, three rounds, and a report stage. One
round has these stages, in this order.

| Stage | Tool | Work | On failure |
|---|---|---|---|
| `rN-audit` | audit account | Reads the reference code, then audits each file in scope. Writes `findings.md` and `findings.json`. Changes no code. From round 2 on, also gives a verdict on each earlier applied fix. | The runner stops if a record is not valid. |
| `rN-fix` | fix account | Applies each finding in full or rejects it with a reason. Writes `fixes.md` and `fixes.json`. Skipped when the audit has no findings. | The runner stops on a write out of scope. |
| `rN-check` | runner | Builds and tests, then runs Q1 to Q6 and the step 2-3 exit checks. | `rN-fix-repair` and `rN-check` again. |
| `rN-tidy` | runner | Runs `scripts/tidy.sh check` and records each finding. | The runner stops if the tool does not finish. |
| `rN-includes` | runner | Runs `scripts/audit-includes.sh` and records each verified removal. | The runner stops if the tool does not finish. |
| `rN-static` | static account | Fixes each clang-tidy finding and applies each verified include removal. Skipped and recorded when neither tool reported a finding. | The runner stops on a write out of scope. |
| `rN-recheck` | runner | The checks of `rN-check` again. | `rN-static-repair` and `rN-recheck` again. |
| `rN-tidy-gate` | runner | clang-tidy again. A finding fails the stage. | `rN-static-repair`, `rN-recheck`, and the gate again. |
| `rN-includes-gate` | runner | The include audit again. A finding fails the stage. | `rN-static-repair`, `rN-recheck`, both gates again. |
| `rN-tsan` | runner | Builds with ThreadSanitizer and runs `test_frame_fanout`. | `rN-fix-repair`, `rN-check`, both gates, and `rN-tsan` again. |

The baseline stage runs first. At the run base it counts the compiler
warnings of a full build, builds and tests in the worktree, records the
gtest case list of each target, records the frozen interface, and writes
`output/scope.md`. Each of its checks must pass. A failure stops the run,
because no repair can fix the run base.

The report stage runs last and writes `output/report.md`.

The tidy and include stages run one after the other, never with a build.
The include audit sizes its parallel compiles from the free memory when it
starts, so no stage runs beside it.

## Changes to the starting layout

The task gave a starting layout for one round. The harness keeps the
rotation, the scope, the frozen endpoints, and the zero-findings rule. It
changes these parts.

1. The tidy run and the include audit are separate stages, and each
   round has them twice: once after the fix, where a finding is input for
   the static stage, and once after the static fixes, where a finding fails
   the gate. Separate stages give each 3-minute audit its own checkpoint,
   so a resume does not run it again.
2. A check, gate, or ThreadSanitizer stage is skipped when no file under
   `src/` changed since the last stage of the same kind passed with no
   finding. The runner records the reason. Without this rule, a round whose
   static stage is skipped would run a build, clang-tidy, and the include
   audit again on unchanged code, about 6 minutes for no new result. The
   rule compares git commits, so it cannot skip after a change.
3. The fix stage is skipped and recorded when the audit has no findings.
4. A gate failure adds the static repair, the checks, and the gate again.
   An include gate failure also adds the clang-tidy gate again, because the
   repair can change what clang-tidy sees. Both gates must report zero
   findings before the next round starts.
5. The repairs of a round share one count for each account: the fix
   repairs, the static repairs, and the ThreadSanitizer repairs. The
   limits are `max_fix_repairs` (3), `max_static_repairs` (3), and
   `max_sanitize_repairs` (2), for each round.
6. The warning check of a round compares with the base of the round: the
   last passed check of the round before, or the baseline in round 1.
7. The runner checks the agent records. A finding must name a file in
   scope, a line, a function, and a category from a fixed list. Its
   problem, change, and reason must have at least 20, 30, and 30
   characters. `findings.md` must have a section for each file in scope.
   From round 2 on, each earlier applied fix needs a verdict, and a
   `changed` verdict needs a `regression` finding. A fix record must answer
   each finding once, and an applied finding needs a changed file. These
   rules set a floor. They cannot prove depth.

## Scope

The agents may change only these files. A write to another file fails the
agent stage, and the runner imports nothing from it.

1. In full: the 11 files of `STEP2_NEW` and `STEP3_NEW` in `step.py`.
2. In part: `include/venimapping_camera/types/error.hpp` and
   `CMakeLists.txt`. Only the lines that step 2-3 added are open. The
   baseline stage finds them with `git diff -U0 9a17af636b7 <run base>` and
   lists them in `output/scope.md`. The Q1 check reads the diff from the
   run base. A changed or deleted line must be an open line. A new line
   must be next to an open line.

At the run base `393d887`, the open lines are line 20 of `error.hpp`
(`kAcquisition = 2,`), lines 37 to 42 of `error.hpp` (`from_acquisition`),
and lines 58 to 101 of `CMakeLists.txt` (the `test_acquisition_error` block
and the `venimapping_camera_frame_api` block).

## Checks

Each check stage runs these checks. The S ids are the step 2-3 exit checks.
The quality module holds them, and `step.py` lists them.

| Check | What the runner does | Section 5 item |
|---|---|---|
| S2.1 | `colcon build --symlink-install --packages-select venimapping_camera` exits 0 | 2 |
| T1 | `colcon test` exits 0, the summary has no error or failure, and the three suites have results | 3 |
| Q1 | Each file changed since the run base is in scope. In `error.hpp` and `CMakeLists.txt`, each changed line is open | 1 |
| S2.1w | A full build in a fresh folder has no warning that the base of the round does not have | 2 |
| Q3 | Each test target has the case list of the baseline, by name and count, and each case passed. A disabled or skipped case fails | 3 |
| S2.2, S3.2 | The 19 cases of design section 11 passed | 3 |
| S2.3 | The probe source is unchanged since the run base, and the probe exists | 4 |
| S3.1 | `package.xml` does not name `sensor_msgs` and did not change | 4 |
| S3.3 | The `rclcpp|sensor_msgs` grep of step 3 prints nothing | 4 |
| Q5 | The frozen interface matches the baseline | 5 |
| Q6 | No file in scope adds a `NOLINT`, a `#pragma` other than `#pragma once`, a `DISABLED_` test, a `GTEST_SKIP`, a `SKIP_TEST`, a gtest filter, or a `-Wno-` flag | 6 |
| S3.4 | `test_frame_fanout` passes under ThreadSanitizer with `setarch x86_64 -R`, once per round | 4 |

After a failed build, Q1, S3.1, S3.3, Q5, and Q6 still run, because they
read only the sources. The repair then sees each failure at once.

A `NOLINT` counts by its form and its check list, not its reason. So a
sharper reason on a kept `NOLINT` passes, and a new or wider one fails.

## Frozen interface

Q5 makes a clang AST dump of each interface header alone, with
`clang++-20 -std=c++23 -Xclang -ast-dump=json -Xclang -ast-dump-filter=venimapping`.
It keeps the declarations of the header itself and writes one line for
each. A second clang run resolves each return and parameter type: a probe
declares one alias for each type next to the header, with access checks
off, and reads the type that clang resolves it to. So an alias and the
type that it names compare the same. The check fails on a difference and
prints the lines that differ.

A function line holds the kind, the qualified name, the access, the
resolved return and parameter types, the qualifiers such as `const` and
`noexcept`, the flags `static`, `virtual`, `pure`, `inline`, `constexpr`,
`explicit`, deleted, and defaulted, the other attributes, and the default
arguments. A field line holds its type and default value. A comment, a
function body, a parameter name, and the layout do not count.

### Rules

Logan decided these rules on 2026-12-01.

1. Private members. A private member function, a private member alias,
   and a private constructor may change. A private field may change its
   name, but its type and its place stay, so the object layout stays. A
   private nested record keeps its field types and their order. The
   private `ImageFrame::stage` and its signature stay frozen, and so does
   the friend `FrameFanout`, because design section 7 names both and
   `FrameFanout` calls `stage`.
2. Order. The fields and the virtual functions keep their order. The
   other functions compare as a sorted list, so their order may change.
3. Attributes. A new `[[nodiscard]]` passes. A removed one fails. The
   S2.1w warning check shows a caller in the package that drops a
   `[[nodiscard]]` result. `noexcept` is part of the function type, so a
   change fails.
4. Aliases. An alias in a public return or parameter type passes when it
   names the same type. A new alias at namespace level in a public header
   fails, because it grows the interface.
5. `FrameFanout::waiting_pulls()` may change. The harness cannot prove
   that a new way to detect a waiting pull is deterministic. The Fanout
   tests must pass, and the audit of the next round checks the change.
6. The `TestClock` helpers that design section 11 does not name may change.
7. The queue capacity constants may change their name and place. The test
   `Fanout.CapacityRange` guards the range 1 to 4.
8. The `to_string` texts stay exact, also the fallback `unknown`.
9. CMake. What a consumer sees stays: the target commands and their
   sources as a set, the installs, the exports, the `find_package` calls,
   each link library of a library target, and the `PUBLIC` and `INTERFACE`
   properties of a library target. A `PRIVATE` property, the order of the
   sources, and the test wiring may change, if the build and the tests
   pass. The scope check still limits a change to the step 2-3 lines.
10. `QueueBlock` and `SharedState` may change. The Fanout tests and
    ThreadSanitizer guard the locking, the ownership, and the queues.

### Frozen list

1. `types/error.hpp`: `ErrorDomain : std::uint8_t` with `kDriver = 0`,
   `kGateway = 1`, `kAcquisition = 2`. `class [[nodiscard]] Error final`
   with `from_driver`, `from_gateway`, and `from_acquisition`, each
   `[[nodiscard]] static constexpr Error (std::int32_t, std::string)
   noexcept`, and `domain()`, `code()`, and `text()`, each
   `[[nodiscard]] constexpr ... const noexcept`. The types and order of the
   private fields. The Q1 scope check also freezes each line of this file
   outside the step 2-3 lines.
2. `types/acquisition_error.hpp`: `AcquisitionCode : std::int32_t` with the
   11 names and the values 1 to 11. `acquisition_error`, `is_acquisition`,
   and `to_string` with their signatures.
3. `image_frame.hpp`: the forward declaration of
   `frame_support::FrameFanout`. `ImageFrameFields` with its 10 fields in
   order, their types, and their defaults. `ImageFrame final` with
   `create`, the 10 accessors `width` to `pixels`, each `... const
   noexcept` with its return type, the friend `FrameFanout`, the private
   `stage`, the layout of `Block`, and the type of the private field.
4. `frame_source.hpp`: `SubscribeOptions` with `capacity = 1`.
   `FrameSubscriptionStats` (3 fields), `EpochStart` (2 fields), and
   `FrameSourceStats` (11 fields), each in order with its default.
   `FrameSubscription` and `FrameSource`: deleted copy and move, a virtual
   defaulted destructor, a protected default constructor, and the pure
   virtual methods in their order, with their signatures.
5. `src/frame_support/frame_fanout.hpp`: all of `FrameFanoutClock`. The
   `FrameFanout` members that design section 7 names: the `explicit`
   constructor from `FrameFanoutClock&`, the destructor, deleted copy and
   move, `subscribe`, `open_admission`, `close_admission`, `stats`,
   `set_transport_lost`, and `on_message`.
6. `test/fakes/test_clock.hpp`: `TestClock final : public
   FrameFanoutClock` and `realtime_ns`, `steady_now`, `advance`,
   `arm_hold`, `wait_until_held`, and `release_hold`.
7. The copy, move, trivial, aggregate, and abstract facts of each class in
   the public headers, from the AST `definitionData`.
8. The text that `to_string` gives for each value from -1 to 13. A probe
   program prints them. The tests check only two of the 11 texts.
9. The CMake commands of rule 9.
10. The gtest case list of each target, by Q3.

### Limits of the check

1. A reference or a pointer keeps its `const` and its `&` or `*` as
   written. The type inside it resolves.
2. The check resolves types with access checks off. It reads only the
   declarations, not the code that uses them.

## Include audit environment

The include audit refuses to start when a variable points into the
checkout (`check_environment()` in `scripts/support/audit_includes.py`).
In a harness stage this happens. The runner gets its environment from
`scripts/env.sh`. After the first build, `env.sh` adds this worktree's
`install/` overlay, and the runner itself runs in the worktree. A probe on
2026-12-01 found 7 variables that point into the checkout:
`AMENT_PREFIX_PATH`, `CMAKE_PREFIX_PATH`, `COLCON_PREFIX_PATH`,
`LD_LIBRARY_PATH`, `COLCON_DEFAULTS_FILE`, `PWD`, and `OLDPWD`.

`scripts/audit-includes.sh` starts its scratch environment with `env -i`
and a short list of variables, so it drops these today. The harness does
not depend on that. `statics.audit_environment` leaves out each variable
with a path under the worktree, by its own path and by its real path, and
drops the worktree parts of `PATH`. The include stage writes the names
that it left out to `commands.log`. A real audit with this environment on
2026-12-01 gave `Result VERIFIED` and 0 removable includes in 152 s. The
dry run fake audit refuses the same variables that the real one does, and
each scenario checks that it got none.

## Agent records

`findings.json` of round N:

```json
{"round": 1,
 "findings": [{"id": "r1-1", "file": "<path in scope>", "line": 32,
   "function": "FrameHolders::take", "category": "structure",
   "problem": "...", "change": "...", "why_safe": "...",
   "reference": "<optional>", "conflict": "<optional>",
   "regression_of": "<optional>"}],
 "earlier_fixes": [{"id": "r1-1", "verdict": "kept", "evidence": "..."}]}
```

`fixes.json` of round N:

```json
{"round": 1, "fixes": [{"id": "r1-1", "status": "applied", "reason": "..."}]}
```

The categories are `readability`, `logic`, `naming`, `structure`,
`duplication`, `dead-code`, `best-practice`, `comments`, `tests`, `types`,
and `regression`.

## Core changes

Each change is additive. A step that does not use a new key runs the same
code path as before. The step 1 and step 2-3 dry runs prove this, with the
same check names in the same order.

1. `account` on a Claude kind pins its stages to that account.
   `Runner.wake_time` then waits for that account's pause, and
   `pause_on_quota` keeps the stage on that account. `check_pins` stops the
   run before its first stage if a kind names an unknown account or pins a
   non-Claude kind. `RUN.md` shows `claude (<account>)` for a pinned kind.
2. `repair` on a kind gives it the meaning of the kind named `repair`: it
   gets the failure parameters, and a stage that changes no file stops the
   run.
3. `repair_limit` and `repair_counter` on a harness kind name its limit key
   and its count. The defaults are `max_<kind>_repairs` and the kind.
4. `values` on a kind adds placeholder values for its prompt, outputs, and
   commit. Stage parameters still win.
5. `skip` on a kind is a function that can skip the stage before it
   starts. The runner marks it `skipped`, keeps the reason as its result,
   writes an event, and commits `RUN.md`.
6. `check_outputs` on an agent kind is a function that checks the outputs
   after the generic checks pass.
7. `preflight_items` on `StepConfig` lists more preflight items. They run
   after the build and sanitizer items. The default is an empty list.
8. `core/statics.py` is new. It holds the clang-tidy and include audit
   stage handlers, their report parsers, and `audit_environment`. A kind
   with `gate` fails on a finding. A kind with `summary` writes a findings
   summary at a fixed path.
9. `core/runner.py`, `core/stepconfig.py`, and `core/preflight.py` are now
   ruff formatted and pass `ruff check`. The ruff fixes add explicit
   `check=False`, parentheses, and a `noqa` for the runner lock, and they
   change no behavior. To see only the real change, run
   `diff <(git show HEAD:<file> | ruff format --stdin-filename <file> -) <file>`.

`tests/test_core_additions.py` has the unit tests of items 1 to 8.

## Dry run

`dryrun/dryrun.py` runs the real runner against a throwaway repository and
remote. It copies the harness, this folder, the step 2-3 folder, and
`src/venimapping_camera`. It makes a stand-in commit of `error.hpp` and
`CMakeLists.txt` as they were at `9a17af636b7`, so Q1 finds the real step
2-3 lines. The fakes:

1. The step 2-3 fake colcon, used as it is. It builds the case list from
   the real test files.
2. `fake_tools.py tidy` reports each `DRYRUN-TIDY` marker in the format of
   `scripts/tidy.sh`.
3. `fake_tools.py includes` reports each `DRYRUN-INCLUDE` line as removable
   in the format of the real report. It refuses a variable that points
   into the checkout, as the real audit does.
4. `fake_agent.py` writes valid records, adds a comment for each applied
   finding, and adds the bugs that the scenario names. A repair restores
   each marked file from the run base.
5. The env script of the dry run adds the worktree overlay after a build,
   as `scripts/env.sh` does.

The interface check and the `to_string` probe run the real `clang++-20` on
the real headers.

The scenarios:

1. units: the report parsers, the audit environment, the scope lines, the
   suppression count, the CMake commands, the agent records, and the
   interface rules on a copy of the real headers. One copy makes each
   change that the rules allow, together, and keeps the interface. Each of
   18 other copies makes one change that the rules forbid, and each fails
   the check. Each copy must parse, so a compile error cannot pass as a
   found change.
2. success: three rounds in order, each agent stage on its account, the
   static stages skipped and recorded, the report, and the prompts.
3. scope: a fix that writes a gateway file fails its stage. The resume
   runs it again on Codex.
4. frozen: a fix that edits a frozen line of `error.hpp` fails Q1, and a
   repair on Codex fixes it.
5. interface: a fix that changes `ImageFrame::width` fails Q5, and a repair
   fixes it.
6. tests: a renamed case fails Q3 and S3.2 in round 1. A disabled case
   fails Q3, S3.2, and Q6 in round 2.
7. tidy: a clang-tidy finding starts the static stage on Claude work, and
   each check after it passes.
8. include: a removable include starts the static stage on Claude personal,
   and the include gate after it passes.
9. gate: a static stage that leaves a finding fails the gate, and a static
   repair on Codex fixes it.
10. quota: `r1-audit` hits the limit of Claude personal and waits for it,
    with Claude work free. `r1-fix` waits for Codex.
11. repair: a build error fails S2.1, the source checks still run, and a
    repair on Codex fixes it.
12. race: a ThreadSanitizer report adds a repair, the checks, both gates,
    and ThreadSanitizer again.
13. records: a shallow finding fails the audit stage.
14. resume: Ctrl-C in the middle of round 2, and a resume on the same
    account.

Each scenario also checks the commits, the trailers, `RUN.md`, a clean
worktree, no driver left, no folder named `build`, `install`, or `log` in
the run folder, and the audit environment.

## Not tested by the dry run

1. Real C++ from the agents, and the depth of a real audit.
2. The real clang-tidy and include audit inside a run. Both ran once on
   the real tree on 2026-12-01 with zero findings, and the parsers read
   both reports.
3. A real ThreadSanitizer report. The step 2-3 run tested that path.

## Run control

Logan decided these on 2026-12-01.

1. ThreadSanitizer runs after each round that changes a source file. A
   round with no source change skips it. The report gives the time of
   each ThreadSanitizer attempt, so that Logan can revisit this choice
   after the first real run.
2. When the repairs of a round run out, the run stops. The failed result
   and the stop reason name the last passed check with its commit and the
   commit where the round started. Logan then compares the code with
   `git diff <commit> HEAD -- src` and decides to fix the files, allow
   more repairs, or drop the round.
