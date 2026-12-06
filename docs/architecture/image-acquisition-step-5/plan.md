# Step 5 harness plan

This harness implements and verifies design step 5 of the image acquisition
design in one run with no person present. The step is "Step 5. Controller
core and fakes" in section 13 of `docs/architecture/image-acquisition-design.md`.
One command starts the run, and the same command resumes it.

The runner code that the steps share is the harness core in
`docs/architecture/image-acquisition-harness/`. This folder holds the step 5
part: `step.py` (the step config and the stage handlers), `checks.py`,
`report.py`, `settings.json`, the prompts, and the dry run.

The design is the specification. The harness checks that the step 5 exit
check of the design passes and that the work stays inside the scope of the
design. The design's own tests of section 11, the sanitizers, and the
reviews check the controller behavior. The harness does not.

## Decisions

Logan made these decisions.

1. Step 5 runs alone. Steps 6 and 7 come in later runs, and this harness
   builds nothing for them. A quality run follows step 5, as it did for
   steps 2-3 and 4. So step 5 has no clang-tidy stage and no include audit
   stage.
2. Names follow step 4, so that the runner and the dry run read the same
   trailers. See "Names".
3. D1, tools and accounts: Claude implements and fixes. Codex and Claude
   review one after the other, each blind to the other. The repair tool
   alternates over the repairs of the run. Reason: as in step 4, the author
   answers the reviews, Codex gives an independent review, and a second
   repair comes from the other model when the first one does not hold.
4. D2, one implement stage with an agent time limit of 7200 s. Reason: the
   design makes step 5 one step, so one task writes all 15 files, and both
   reviews see the whole step. Step 5 is several times larger than step 4,
   whose implement stage took 11 minutes with a 3600 s limit.
5. Sanitizers: the design asks for ThreadSanitizer and AddressSanitizer in
   exit check 3. The sanitize stage follows the step 2-3 pattern. A failure
   that a file change can fix adds `repair`, `build`, and `sanitize`, with
   `max_sanitize_repairs` 2. A sanitizer that cannot start is not
   repairable.
6. D3, the configure-time check of exit check 2 lives in the package, in
   the step 5 block of `CMakeLists.txt`. Reason: the design does not say
   where it lives, and in the package each later build keeps the rule. The
   agents write it. The harness checks that the configure step ran it, and
   it checks the result itself: the target links no `rclcpp`, and its
   compile commands have no ROS include path. A real-tool check proved that
   such a check stops the configure step on `rclcpp`.
7. D4, repeated runs: `test_acquisition_controller` must pass
   `test_repeat_runs` runs in a row, 5, in the normal build. Reason: the
   controller tests run in real time with a 50 ms tolerance, so a timing
   case can pass once and fail later. The sanitizer runs do not repeat.
8. D5, the test environment of step 4 stays. Reason: `colcon test` of the
   package also runs `test_vimbax_frame_source`, which makes ROS nodes.
9. `max_build_repairs` is 4. Reason: the build after implement and the
   build after fix share one count, and step 5 is several times larger
   than step 4.
10. Codex runs `gpt-6.2-astra` with reasoning effort `high`, pinned in
    `settings.json`. Reason: without a pin, Codex takes the default of
    `~/.codex/config.toml`, which the Codex desktop app can change. The
    preflight asks the pinned model, so a wrong name stops the preflight.

## Names

1. Step name in `RUN.md`, the status text, and the commit subjects:
   `Step 5`.
2. Commit scope: `step5`. Code commits use the scope `camera`.
3. Trailers: `Step5-Stage`, `Step5-Attempt`, `Step5-Tool`, `Step5-Account`,
   and `Step5-Event`.
4. Agent stage variable: `STEP5_STAGE`.
5. Branch: `feat/image-acquisition-step-5`.
6. Run folder: `/home/labuser/workspace/projects/venimapping-image-acq-step-5-run`,
   outside the worktree. The runner makes it when it starts. The preflight
   does not make it.

## Commands

Run each command from the worktree root,
`/home/labuser/workspace/projects/venimapping-image-acq-step-5`.

1. Preflight: `python3 docs/architecture/image-acquisition-harness/core/preflight.py docs/architecture/image-acquisition-step-5`
2. Run: `python3 docs/architecture/image-acquisition-harness/core/run.py docs/architecture/image-acquisition-step-5`
3. Resume: the run command again.
4. Dry run: `PYTHONDONTWRITEBYTECODE=1 python3 docs/architecture/image-acquisition-step-5/dryrun/dryrun.py <empty folder>`

The run exits with status 0 when the step is complete and the remote has the
last commit. It exits with 2 when it stops for Logan, and with 3 when the
step is complete but the last push failed.

No stage uses the camera. The preflight shows the driver item and the camera
item as `SKIP` lines for this step.

## Stages

The pipeline is linear. Each stage starts after the stage before it is done.

```text
baseline -> implement -> build -> review-codex -> review-claude -> fix -> build -> sanitize -> report
```

| Stage | Tool | Work |
|---|---|---|
| baseline | runner | Counts the compiler warnings of a full build of `venimapping_camera` at the run base |
| implement | Claude | Writes the 15 files of design step 5, with a 7200 s agent time limit |
| build-1 | runner | Checks the test environment, builds and tests the package with a driver check around the tests, and runs the build checks |
| review-codex | Codex | Reviews the step 5 diff and writes `review-codex.md` and `review-codex.json` |
| review-claude | Claude | Reviews the same diff on its own and writes `review-claude.md` and `review-claude.json` |
| fix | Claude | Answers each finding of both reviews in `fixes.md` and changes the files |
| build-2 | runner | Runs the build checks again on the fixed files |
| sanitize-1 | runner | Builds the package with ThreadSanitizer and with AddressSanitizer and runs `test_acquisition_controller` under each |
| report | runner | Writes `report.md` from the check results |

The sanitize stage comes after the last build, so the final code passes
both sanitizers. One stage runs both sanitizers. Reason: a repair after a
sanitizer failure can change the behavior under the other sanitizer. With
two stages, a repair after the AddressSanitizer stage would leave the
ThreadSanitizer result of the old code. One stage runs both again after
each repair, and both reports reach one repair.

## Tools and accounts

| Kind | Tool | Account |
|---|---|---|
| implement | Claude | the next account in the cycle |
| review-codex | Codex | none |
| review-claude | Claude | the next account in the cycle |
| fix | Claude | the next account in the cycle |
| repair | Claude, Codex, Claude, by the repair count of the run | the next account in the cycle for a Claude repair |

No Claude kind is pinned to an account. Each Claude stage takes the next
account in the cycle that `agents.pick_account` gives. With no repair, the
cycle gives implement `personal`, review-claude `work`, and fix
`personal`. The dry run checks this from the `Step5-Tool` and
`Step5-Account` trailers.

Each review is blind. Its prompt names only its own files and forbids it to
open the other review. The rendered prompt of `review-claude` does not name
the files of `review-codex`.

## File write rules

The implement, repair, and fix tasks may write exactly these 15 files, plus
their notes in the output folder. Paths are relative to
`src/venimapping_camera/`.

1. `include/venimapping_camera/acquisition_controller.hpp`, new
2. `src/acquisition_controller.cpp`, new
3. `src/acquisition_support/lease_link.hpp`, new
4. `src/acquisition_support/controller_test_access.hpp`, new
5. `src/acquisition_support/profile_readback.hpp`, new
6. `src/acquisition_support/profile_readback.cpp`, new
7. `src/acquisition_support/stream_formats.hpp`, new
8. `test/fakes/fake_frame_source.hpp`, new
9. `test/fakes/fake_frame_source.cpp`, new
10. `test/fakes/fake_camera_gateway.hpp`, new
11. `test/fakes/fake_camera_gateway.cpp`, new
12. `test/acquisition_controller_test.cpp`, new
13. `test/installed_consumer/CMakeLists.txt`, new
14. `test/installed_consumer/main.cpp`, new
15. `CMakeLists.txt`, changed

Any other path stops the run, and the runner imports nothing from that task.
The implement kind sets `new_files` to the 14 new files and `changed_files`
to `CMakeLists.txt`. So the implement stage fails if a file is missing or
unchanged.

Each review task writes only its own two files in the output folder.

Harness stages write only to the output folder. The warning build, the two
sanitizer builds, the no-ROS configure, and the installed consumer build go
in the run folder, outside the worktree: `warnings/`, `sanitize-thread/`,
`sanitize-address/`, `no-ros/`, and `consumer/`. No folder is named
`build`, `install`, or `log`, because the project `.gitignore` ignores those
names.

## Scope

In scope: the 15 files, with the content that sections 12 and 13 give them,
and the 33 step 5 cases of `test_acquisition_controller`.

Out of scope, as the prompts say with the design text for each item:

1. `get_image`, `GetImageOptions`, and each case of steps 6 and 7 (section
   13, step 5, and the step column of section 11).
2. Worker tick behavior: "The worker tick does nothing until step 7."
3. Each item of section 14, "Deferred scope".
4. A change to a file outside the 15 files.
5. A change to a design value, for example a deadline, a limit, a
   tolerance, a repeat count, or a profile value.

The prompts point to the design sections and do not restate them. They
quote only what the harness checks: the file list, the case names, the
CMake rules, the exit check, and the scope sentences. Where the design is
silent, the prompts say that the choice is the agent's. Where it is unclear,
the agents record the problem in their notes.

A review lists a finding that asks for more than the design under an "Out
of scope" heading in its own `.md` file, and leaves it out of its `.json`
file. The fix task rejects such a finding and cites the design. A repair
makes the failed check pass with the smallest change.

## Test environment

As in step 4, `settings.json` has
`"test_env": {"ROS_DOMAIN_ID": "42", "ROS_AUTOMATIC_DISCOVERY_RANGE": "LOCALHOST"}`.
The runner sets both variables in the environment of each harness stage,
also the sanitize stage. Agent tasks do not get them. The `test-env` check
fails the build stage and the sanitize stage before any test if a variable
is wrong, with no repair. A driver check runs right before and right after
`colcon test`, before the first and after the last repeated run, and before
and after the sanitizer runs. A driver process stops the run with no repair.
Step 4 `plan.md` gives the reasons for the domain and the range.

## Sanitizers

1. Each sanitizer build goes in `<run>/sanitize-<sanitizer>/b` and `.../i`.
   Each attempt deletes the folder first, so each attempt is a full build.
   The flags are those of the step 2-3 sanitize stage, with the colcon
   defaults passed first: `-fsanitize=<sanitizer> -g -O1
   -fno-omit-frame-pointer` for the compiler and both linker flags, and
   `-DBUILD_TESTING=ON`.
2. Only `test_acquisition_controller` runs, with a ctest filter. Exit check
   3 names "the suite", and no ROS node runs in this stage.
3. Both sanitizer test runs use `sanitize.prefix`, `setarch x86_64 -R`.
   ThreadSanitizer needs it on this kernel. AddressSanitizer starts with and
   without it. Reason for one prefix: the preflight sanitizer items and the
   run use the same command form, and the core needs no change. Address
   randomization does not change what AddressSanitizer finds.
4. ThreadSanitizer writes a report and keeps the case running.
   AddressSanitizer stops the process at its first report, so the gtest XML
   is missing. In both cases the runner reads the test output and gives
   each report to the case between its `[ RUN      ]` line and its end
   line. A report fails the check. A missing or failed case fails it too.
5. A `FATAL: ...Sanitizer` line means that a runtime cannot start. No file
   change can fix that, so the run stops with a hint.

## Ctest timeouts

`ament_add_gtest` gives each test target a ctest `TIMEOUT` of 60 s by
default. The design gives no timeout, so the implement prompt leaves the
choice to the agent and asks for the choice in its notes. When ctest stops
a target at its timeout, the target writes no gtest XML, and its cases look
missing. The core now names such a target in the check detail, for the
colcon test, each repeated run, and each sanitizer run, so that the repair
and Logan see the cause.

ament `run_test.py` writes a failed `<package>.<target>.gtest.missing_result`
case before the test runs, and gtest replaces the file when it ends. A
target that ctest stops or that AddressSanitizer aborts keeps that case.
The real-tool checks showed both. The `controller-cases`, `tsan`, and
`asan` checks do not count it as an extra case. They say that the target
wrote no gtest result.

## Exit checks

Each check is a plain Python function with a default `repairable` flag. A
failure can return its own flag. The build stage runs the checks in this
order: `test-env`, `build`, `test`, `no-driver`, `controller-cases`,
`earlier-cases`, `repeat`, `no-ros`, `consumer`, `cmake`, `header-scope`,
`suppression`, `warnings`. The sanitize stage runs `test-env`, `tsan`,
`asan`, and `no-driver`.

| Id | What the harness does | Source | Repairable |
|---|---|---|---|
| `test-env` | The stage environment has `ROS_DOMAIN_ID` other than 0 and `ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST`, equal to `test_env` | As in step 4 (tool check) | no |
| `build` | `colcon build --packages-select venimapping_camera` exits 0 | Exit check 1 needs a build | yes |
| `test` | `colcon test` exits 0, and `colcon test-result` shows no error or failure | Exit check 1 | yes |
| `no-driver` | No `vimbax_camera_node` process before or after `colcon test` | As in step 4 (tool check) | no |
| `controller-cases` | Each of the 33 cases has a result in the gtest XML, and it passed. A missing, skipped, or disabled case fails. `test_acquisition_controller` has no other case. | Exit check 1, and the scope of section 13 | yes |
| `earlier-cases` | The 28 cases of steps 2 to 4 still pass | Harness addition, regression guard for steps 2 to 4 | yes |
| `repeat` | `test_acquisition_controller` passes `test_repeat_runs` runs in a row, each read from its own gtest XML | Harness addition, decision D4 | yes, not on a driver |
| `no-ros` | A scratch configure of the package ran a command in the step 5 block that reads `LINK_LIBRARIES` of `venimapping_camera_acquisition`. `LINK_LIBRARIES` holds no `rclcpp`. The compile commands of the target have no include path under a ROS prefix. | Exit check 2 and decision D3 | yes, not on a missing tool |
| `consumer` | With `install/setup.bash` sourced, `test/installed_consumer` configures and builds into `consumer/` in the run folder, with no undefined symbol | Exit check 4 | yes, not on a missing tool |
| `cmake` | The rules of section 12 hold against the run base `CMakeLists.txt` | Harness addition, scope guard from section 12 | yes, not on a git error |
| `header-scope` | `acquisition_controller.hpp` names no `get_image` and no `GetImageOptions` outside a comment | Section 13, step 5 | yes |
| `suppression` | The 14 new files have no `NOLINT`, no pragma that turns off a warning, no `DISABLED_` test, and no `GTEST_SKIP` | Harness addition, the code rule of steps 2 to 4 | yes |
| `warnings` | No warning in the fresh warning build that the baseline does not have | Harness addition, as in steps 2 to 4 | yes |
| `tsan` | A ThreadSanitizer build. Each of the 33 cases passes, no other case fails, and the output has no ThreadSanitizer report | Exit check 3 | yes, not if it cannot start |
| `asan` | The same with AddressSanitizer | Exit check 3 | yes, not if it cannot start |

The design checks, from section 13, "Step 5. Controller core and fakes":

1. Check 1: "`test_acquisition_controller` passes these cases, each with
   `feed_open` only". The ids `build`, `test`, `test-env`, `no-driver`, and
   `controller-cases` prove it.
2. Check 2: "The acquisition target builds with no ROS include path. A
   configure-time check reads the `LINK_LIBRARIES` property of
   `venimapping_camera_acquisition` and fails on `rclcpp`." The id `no-ros`
   proves it.
3. Check 3: "The suite passes under ThreadSanitizer and AddressSanitizer."
   The ids `tsan` and `asan` prove it.
4. Check 4: "After `colcon build`, source `install/setup.bash`. Then
   configure and build `test/installed_consumer` into a temporary build
   directory. The build links with no undefined symbol." The id `consumer`
   proves it. The design also says: "Check 4 fails if no `install(TARGETS
   ...)` call names the acquisition target, because `find_package` then
   gives no imported target and the configure step fails." A real-tool
   check proved this.
5. Section 13, step 5: "In this step, the header has no `get_image` and no
   `GetImageOptions`." The id `header-scope` proves it.

The `cmake` check reads the current and the run base `CMakeLists.txt`. Each
rule comes from section 12, "CMake layout", rules 1 to 7 and the step 5 rows
of its table:

1. The only new labeled block is `# --- venimapping_camera_acquisition ---`
   (rule 1).
2. The block holds `add_library(venimapping_camera_acquisition src/acquisition_controller.cpp ...)`
   and its own `install(TARGETS venimapping_camera_acquisition EXPORT export_${PROJECT_NAME} ...)`
   call (rule 2).
3. The library links only `venimapping_camera_gateway_api` and
   `venimapping_camera_frame_api` (the step 5 row).
4. `ament_add_gtest(test_acquisition_controller ...)` is inside an
   `if(BUILD_TESTING)` of the block, and the target has `src/` on its
   `PRIVATE` include path (rule 3 and the step 5 row).
5. The shared install call, the `ament_export_targets` line, and the
   `ament_export_dependencies` line equal the run base (rules 4 and 5).
6. No new `install` call other than the library install call, and no
   `src/` on a non-`PRIVATE` include path of the library, so
   `src/acquisition_support/` stays private (rule 7).
7. No new `find_package`, and the diff from the run base only adds lines.
   The step 5 row names no `find_package`, and rule 1 makes each step add
   one block.

The `no-ros` check configures `src/venimapping_camera` with the real cmake
in `no-ros/` of the run folder, with the colcon defaults,
`CMAKE_EXPORT_COMPILE_COMMANDS=ON`, and a CMake trace of the package
`CMakeLists.txt` (`--trace-source`, `--trace-expand`, `--trace-format=json-v1`).
A small CMake file that `CMAKE_PROJECT_INCLUDE` adds defers one call to the
end of the configure, and that call writes `LINK_LIBRARIES` of the target.
The check fails when the configure step fails, also when the configure-time
check of the package stops it. A ROS include path is a path under a prefix
of `AMENT_PREFIX_PATH` in the stage environment, or under `/opt/ros/`. The
design does not define the term. The `no-ros` and the source checks need no
package build, so they also run after a failed build.

Step 4 checks that step 5 drops, with the reason:

1. `manifest`: step 5 changes no `package.xml`. The write list of each agent
   kind does not hold `package.xml`, so a write of it stops the run before
   any import. The task asked for a check that `package.xml` equals the run
   base. The write list already guarantees it, so the harness has no such
   check. The dry run scenario `manifest` proves that a changed
   `package.xml` stops the run.
2. `export`: the `consumer` check of exit check 4 needs the imported target
   from the export files, so it covers the export.
3. `ros-free`: the frame API files are outside the write list.
4. `probe`: the probe source is outside the write list, and the `cmake`
   check keeps each existing line, also the probe lines.

## Repairs

1. A failed build adds `repair` and `build`, with `max_build_repairs` 4.
2. A failed sanitize stage that a file change can fix adds `repair`,
   `build`, and `sanitize`, with `max_sanitize_repairs` 2. Each limit has
   its own run-wide count.
3. A repair that changes no file stops the run.
4. A failure that no file change can fix stops the run with a hint and no
   repair: a missing tool, a driver process during the tests, a test
   environment without its variables, and a sanitizer that cannot start.
5. A build failure after the last repair round stops the run with the hint
   for its check.

## Stop and resume

The runner commits a checkpoint after each stage attempt, with the `Step5-*`
trailers, and pushes it. A stop writes the reason and the next action to
`RUN.md` and to `final-status.txt` in the run folder. The run command
resumes from the last checkpoint. An interrupted agent is stopped, and its
stage runs again.

## Core changes

Each change is additive. A step that does not use a new key runs the same
code path as before. The earlier dry runs prove this: each one gives the same
count and the same check names, rendered prompts, and committed `RUN.md` and
`report.md` versions as before the change.

1. Agent time limit of a kind: the optional kind key `timeout_s`.
   `Runner.invoke` passes it to `agents.invoke` in place of the tool limit
   of the settings. Decision D2 needs it for the implement kind.
2. Ctest timeouts: `build.ctest_timeouts` reads the ctest lines of a test
   that ran past its `TIMEOUT`. `build_and_test` adds the target to the
   `test` detail and to `timeouts` in its result. `repeat_test` adds
   `timeouts` to the run, and `sanitizer_test` to its result. Each key is
   there only when a timeout happened, so the results of the earlier steps
   do not change.
3. Installed consumer: `build.installed_consumer` deletes a scratch folder,
   then configures and builds a separate CMake project into it with a setup
   file sourced first, and returns the exits, the CMake errors, and the
   undefined symbols. Exit check 4 needs it. It is generic, so steps 6 and 7
   can run it again as a regression guard.
4. `build.cmake_errors` returns each `CMake Error` line with the indented
   message lines below it. The consumer and the no-ROS checks put it in
   their detail, so that a repair sees the cause, for example the target
   name that the consumer could not find.

The sanitizer runs needed no core change. `build.sanitizer_test` already
takes the sanitizer name and a prefix, the preflight already runs one item
for each entry of `sanitizers`, and the run-wide repair count of a kind
already separates `build` and `sanitize`.

## Dry run

`dryrun/dryrun.py` runs the real runner against a throwaway repository and
remote. It copies the harness, this folder, and `src/venimapping_camera`
from commit `d2c0c64`, so the dry run still passes after the real run adds
the step 5 files. The env script of the dry run puts a fake ROS prefix in
`AMENT_PREFIX_PATH`. The fakes:

1. `fake_agent.py` writes the 15 step 5 files from the run base, with the
   markers of the bugs that the scenario names. A review writes its own two
   files, and the fix answers each finding of both reviews.
2. `fake_colcon.py` builds, writes the warning build in a fresh build base,
   fails at configure when the step 5 block links `rclcpp` past its
   configure-time check, writes per-case gtest XML for each test, each
   repeated run, and each sanitizer run, writes sanitizer reports and ctest
   timeouts from markers, and answers `test-result`. It writes the export
   file, the installed headers, and `install/setup.bash`. It records the
   `ROS_DOMAIN_ID` and `ROS_AUTOMATIC_DISCOVERY_RANGE` that it sees.
3. `fake_cmake.py` answers the three cmake calls of the harness: the no-ROS
   configure with its trace, link dump, and compile commands, and the
   configure and the build of the installed consumer. The consumer
   configure fails as the real one does when the export file has no
   acquisition target. The fake colcon imports its CMake reading, so the
   build and the no-ROS check fail in the same case. A fake cmake is the
   simplest way, because the harness calls cmake directly for two checks.

The scenarios:

1. `units`: the CMake check on the real run base file with a good block and
   with each broken rule, the suppression patterns, the header scope
   reading, the compile command and trace reading, the test environment,
   the kind time limit, the ctest timeout reading, the review id prefix,
   the findings of both reviews, the two repair counts, the repair tool
   cycle, and the source copy from the commit.
2. `success`: the whole pipeline, the tool and account of each stage from
   the trailers, the prompts, the blind rule, the sanitizer runs under the
   prefix, the consumer folder, and the test environment of each build and
   sanitizer stage.
3. `controllerfail`: a failed controller case, a Claude repair, and a
   passing rebuild.
4. `missing` and `extra`: a test file without `Controller.Busy`, and one
   with `Controller.WarmFreshness` of step 6.
5. `flaky`: `Controller.MatchTimeout` passes in run 1 and fails in run 3.
6. `earlier`: a step 5 change that breaks `Fanout.DropOldest`.
7. `tsan` and `asan`: a report on one case, then `repair`, `build`, and
   `sanitize`.
8. `tsanfatal`: ThreadSanitizer cannot start. The run stops with a hint and
   no repair, and the resume completes.
9. `timeout` and `sanitimeout`: ctest stops the target in the colcon test
   and in the ThreadSanitizer run. The detail says so.
10. `noinstall` and `undefined`: no install call for the library, and an
    undefined symbol in the consumer link.
11. `rclcpp` and `nocheck`: the library links `rclcpp` with and without the
    configure-time check.
12. `getimage`: the header declares `get_image` and `GetImageOptions`.
13. `sharedinstall` and `manifest`: a changed shared install call, and a fix
    task that changes `package.xml`.
14. `forbidden`: a task writes `test_clock.cpp` and `camera_gateway.hpp`.
15. `driver`: a driver process starts during the build stage.
16. `findings`, `onereview`, `nofindings`, and `badid`: the review cases of
    step 4. The blind rule is in `success`.
17. `quota`: a Codex quota pause, a Claude `work` quota pause that moves to
    `personal`, an interrupted agent, and the resume.
18. `exhaust`, `cycle`, and `nochange`: 3 repairs on Claude, Codex, and
    Claude, then a stop. Repair 2 on Codex after the fix breaks build-2. A
    repair that changes no file.
19. `noenv`: a settings file without `test_env`.
20. `warning` and `nolint`: a new compiler warning and a `NOLINT`.

Each scenario checks the outcome, the stage order, the commits, the
`Step5-*` trailers with one commit for each stage attempt, `RUN.md`, a clean
worktree, and a run folder with no folder named `build`, `install`, or
`log`. `sandbox.main` adds the classifier and parser checks.

## Not tested by the dry run

The fakes write their own output, so the task that built this harness ran
real-tool checks with the real `colcon` and `cmake`, in a scratch copy of
the package at `d2c0c64` outside the worktree, with `scripts/env.sh`
sourced and `test_env` set. The copy had a stand-in step 5 block: a small
ROS-free `venimapping_camera_acquisition` with its own install call and a
configure-time check, a test target `test_acquisition_controller`, and a
consumer project.

1. Sanitizers, with `build.sanitizer_test` under `setarch x86_64 -R`. With
   a data race and a heap use after free in two cases, ThreadSanitizer
   reported the race on its case, and AddressSanitizer reported the use
   after free on its case and aborted. Without the faults, both runs passed
   each case with no report. Each full sanitizer build of the package took
   about 25 s with ThreadSanitizer and 34 s with AddressSanitizer on this
   workstation. A second target with `TIMEOUT 3` showed that
   `build.ctest_timeouts` reads the real ctest line.
2. Installed consumer: `check_consumer` passed with the install call. It
   failed at configure without it, with the CMake error that names
   `venimapping_camera::venimapping_camera_acquisition`.
3. No-ROS check: `check_no_ros` passed on the stand-in block. With
   `rclcpp::rclcpp` linked, the configure-time check stopped the configure
   step, and the harness check failed. Without the configure-time check, the
   harness check failed on the missing read, the `rclcpp` link, and the ROS
   include paths.
4. CMake check: a changed shared install call failed `check_cmake`, and the
   detail names the call.

## Design questions

The harness does not resolve these. The prompts tell the agents to record
such problems in their notes.

1. Section 11, "Fakes", item 2 says that a write to `PixelFormat`, `Width`,
   `Height`, or `TriggerMode` fails while the stream is active. Section 4,
   "Access while streaming", and section 8, "Configuration order and
   readback", name only `PixelFormat`, `Width`, and `TriggerMode`. The
   harness checks none of it. The fake follows section 11, and the reviews
   judge it.
2. Section 11 says of the lifecycle tests: "If the suite is too slow, lower
   the repeat counts first." The task forbids a change to a repeat count.
   The implement prompt quotes both texts and tells the agent to keep the
   counts, because it cannot measure the suite.
3. Section 11 gives repeat counts "under ThreadSanitizer", but the harness
   runs the suite once under each sanitizer and 1 + 5 times in the normal
   build. The design does not say whether a test repeats in each build. The
   prompt leaves the form to the agent.
4. The design gives no ctest timeout for `test_acquisition_controller`.
   `ament_add_gtest` sets 60 s. Nobody measured the suite under a
   sanitizer. The prompt leaves the timeout to the agent, and the harness
   names a ctest timeout in the check detail.
5. Exit check 2 does not define "ROS include path". The harness uses a
   path under a prefix of `AMENT_PREFIX_PATH` or `/opt/ros/`.
6. The design does not say where the configure-time check of exit check 2
   lives. Logan decided: in the step 5 block (decision D3).
7. Section 13, step 5, lists `StreamState` and `ControllerOptions` in the
   header but does not say whether the step 7 values of `StreamState` or
   `linger` are declared in step 5. "Later steps add declarations and
   change no existing signature." The prompt leaves the choice to the
   agent.
