# Step 2-3 harness plan

This harness implements and verifies design steps 2 and 3 of the image
acquisition design in one run with no person present. The steps are "Step 2.
Acquisition error domain" and "Step 3. Frame API" in section 13 of
`docs/architecture/image-acquisition-design.md`. One command starts the run,
and the same command resumes it.

The runner code that the steps share is the harness core in
`docs/architecture/image-acquisition-harness/`. This folder holds the step
2-3 part: `step.py` (the step config and the stage handlers), `checks.py`,
`report.py`, `settings.json`, the prompts, and the dry run.

## One run for two design steps

The design lands steps 2 and 3 as two steps. Logan decided to merge them into
one run. Step 3 needs step 2, because each later target returns the
acquisition error codes. Neither step needs the rig. So one run with one
review costs less than two runs, and it changes no rule of the design. The
design stays as it is. The report lists the merge as a difference from the
design.

The names of the merged step:

1. Step name in `RUN.md`, the status text, and the commit subjects:
   `Step 2-3`.
2. Commit scope: `step2-3`. Code commits use the scope `camera`, as the
   other commits of `venimapping_camera` do.
3. Trailers: `Step2-3-Stage`, `Step2-3-Attempt`, `Step2-3-Tool`,
   `Step2-3-Account`, and `Step2-3-Event`.
4. Agent stage variable: `STEP2_3_STAGE`.
5. Branch: `feat/image-acquisition-step-2-3`.
6. Run folder: `/home/labuser/workspace/projects/venimapping-image-acq-step-2-3-run`,
   outside the worktree.

## Commands

Run each command from the worktree root,
`/home/labuser/workspace/projects/venimapping-image-acq-step-2-3`.

1. Preflight: `python3 docs/architecture/image-acquisition-harness/core/preflight.py docs/architecture/image-acquisition-step-2-3`
2. Run: `python3 docs/architecture/image-acquisition-harness/core/run.py docs/architecture/image-acquisition-step-2-3`
3. Resume: the run command again.
4. Dry run: `python3 docs/architecture/image-acquisition-step-2-3/dryrun/dryrun.py <empty folder>`

The run exits with status 0 when the step is complete and the remote has the
last commit. It exits with 2 when it stops for Logan, and with 3 when the
step is complete but the last push failed.

No stage uses the camera. The preflight shows the driver item and the camera
item as `SKIP` lines for this step.

## Stages

The pipeline is linear. Each stage starts after the stage before it is done.

| Stage | Tool | Work | Reason |
|---|---|---|---|
| baseline | runner | Counts the compiler warnings of a full build of `venimapping_camera` at the run base | Step 2 check 1 asks for no new warning. A new warning needs a count from before the change, with the same compiler, flags, and environment. |
| implement | Claude | Writes the 13 files of design steps 2 and 3 | The code needs judgment. Claude has two accounts, so a quota pause on one account does not stop the run. |
| build | runner | `colcon build` and `colcon test`, then the build exit checks | Each exit check has a fixed pass rule. Code runs them. |
| review | Codex | Reviews the changes against the design, the CMake rules, and the case names | The second tool finds defects that the implementer misses. |
| fix | Claude | Answers each review finding | The runner skips the stage if the review has no findings. |
| build | runner | Builds, tests, and checks again | The fix can break the build. |
| sanitize | runner | Builds the package with `-fsanitize=thread` and runs `test_frame_fanout` | Step 3 check 4. It runs on the final files. |
| report | runner | Writes `output/report.md` | The report comes from the check results, so it cannot claim a result that no check gave. |

The runner adds stages only after a failed check:

1. A failed build stage adds a repair stage (Claude) and a new build stage.
   The limit is 3 repair rounds, `max_build_repairs`.
2. A failed sanitize stage that a file change can fix adds a repair stage, a
   build stage, and a new sanitize stage. The limit is 2 repair rounds,
   `max_sanitize_repairs`.
3. A repair stage that changes no file stops the run. Its notes say what
   Logan must do.
4. A failure that no file change can fix stops the run with a hint. Examples
   are a missing tool, a package that does not build at the run base, and a
   ThreadSanitizer runtime that cannot start.

The limits are higher than the limits of step 1. The agents write C++
without a compiler, and the step has 19 test cases.

## File write rules

1. An agent task writes only to its own output root, outside the worktree.
   The runner copies the current version of each listed file there first.
   After the task, the runner copies the changed files into the worktree and
   commits them.
2. The implement, repair, and fix tasks may change only these 13 files, in
   `src/venimapping_camera/`: `include/venimapping_camera/types/error.hpp`,
   `CMakeLists.txt`, and the 11 new files
   `include/venimapping_camera/types/acquisition_error.hpp`,
   `test/acquisition_error_test.cpp`,
   `include/venimapping_camera/image_frame.hpp`,
   `include/venimapping_camera/frame_source.hpp`, `src/image_frame.cpp`,
   `src/frame_support/frame_fanout.hpp`,
   `src/frame_support/frame_fanout.cpp`, `test/fakes/test_clock.hpp`,
   `test/fakes/test_clock.cpp`, `test/image_frame_test.cpp`, and
   `test/frame_fanout_test.cpp`. Each task also writes one notes file in the
   output folder.
3. The implement stage fails if one of the 11 new files is missing, or if
   `error.hpp` or `CMakeLists.txt` did not change.
4. The review task writes only `output/review.md` and `output/review.json`.
5. `package.xml` and `src/camera_gateway_probe.cpp` are not in the list. A
   file outside the list stops the run, and the runner imports nothing from
   that task. A changed file in the worktree, a changed driver checkout, or
   a deleted file also stops the run.
6. Runner stages write only under `output/`. The warning build and the
   sanitizer build go in the run folder, outside the worktree.
7. No task may start a driver, a ROS launch, a ROS node, or a ROS command,
   and no task may run `colcon`. The runner stops the run if a process named
   `vimbax_camera_node` runs after a task.

## Exit checks

Each check is a function with a default `repairable` flag. A failure can
return its own flag.

| Check | What the runner does | Stage | Repairable | Design check |
|---|---|---|---|---|
| S2.1 | `colcon build --symlink-install --packages-select venimapping_camera` exits 0 | build | yes | Step 2 check 1, step 3 check 1 |
| T1 | `colcon test` exits 0, `colcon test-result` shows no error or failure, and the three suites have results | build | yes | Step 2 check 2, step 3 check 2 |
| S2.1w | A full build in a fresh build folder has no warning that the baseline does not have | build | yes | Step 2 check 1 |
| S2.2 | `AcquisitionError.FixedNumbers` and `AcquisitionError.Factory` have a result in `test_acquisition_error.gtest.xml`, and it is passed | build | yes | Step 2 check 2 |
| S3.2 | The 3 `ImageFrame` cases and the 14 `Fanout` cases have a result in their gtest XML, and it is passed | build | yes | Step 3 check 2 |
| S2.3 | `git diff --quiet <base> -- src/venimapping_camera/src/camera_gateway_probe.cpp`, and the probe exists at `install/venimapping_camera/lib/venimapping_camera/camera_gateway_probe` | build | yes | Step 2 check 3 |
| S3.1 | `package.xml` does not name `sensor_msgs` and did not change since the run base | build | yes | Step 3 check 1 |
| S3.3 | The `git grep` of step 3 check 3 prints nothing and exits 1 | build | yes, but not on a git error | Step 3 check 3 |
| S3.4 | A ThreadSanitizer build, then each `Fanout` case passes under `setarch x86_64 -R` with no sanitizer report | sanitize | yes, but not when the runtime cannot start | Step 3 check 4 |

The design checks, from section 13:

1. Step 2 check 1: "`colcon build --packages-select venimapping_camera`
   succeeds with no new warning under `-Wall -Wextra -Wpedantic`
   (`src/venimapping_camera/CMakeLists.txt:14-16`)."
2. Step 2 check 2: "`colcon test --packages-select venimapping_camera` runs
   `test_acquisition_error`, and it passes."
3. Step 2 check 3: "`camera_gateway_probe` builds with no source change."
4. Step 3 check 1: "The build succeeds without `sensor_msgs` in
   `package.xml`."
5. Step 3 check 2: "`test_image_frame` and `test_frame_fanout` pass.
   Section 11 lists their cases."
6. Step 3 check 3: "`git grep -n -E 'rclcpp|sensor_msgs' -- ...` prints
   nothing."
7. Step 3 check 4: "`test_frame_fanout` passes under ThreadSanitizer, with
   `-fsanitize=thread`."

The 19 required cases come from section 11, "Tier 1: error domain and frame"
and "Tier 1: `FrameFanout`". A case is missing when the gtest XML has no
result for it. A missing, skipped, disabled, or failed case fails its check,
so a test that the code leaves out cannot pass.

After a failed `S2.1`, the build stage still runs `S3.1` and `S3.3`, because
they read only the sources. The repair task then sees each failure at once.

## Warning baseline

The baseline stage measures the warnings at the run base commit, before the
implement stage. The preflight could measure them too, but its result is not
in the run state, and it can come from another commit or another day. The
baseline stage uses the same compiler, flags, and environment as the later
builds. Its result is in the state and in its checkpoint commit, so a
resumed run uses it again.

The rules:

1. Each count comes from a full build of the package in a fresh build folder
   in the run folder, `<run>/warnings/b` and `<run>/warnings/i`. An
   incremental build in the worktree compiles only the changed files, so it
   would miss the warnings of the other files.
2. The runner reads the compiler lines from the colcon output with
   `--event-handlers console_cohesion+`. A warning line has the form
   `<file>:<line>:<col>: warning: <text> [-W<flag>]`.
3. The same file, line, column, flag, and text count once. A header warning
   repeats for each file that includes the header.
4. A warning is new when the build has more copies of its file, flag, and
   text than the baseline has. Line and column numbers do not count, so a
   warning that only moved is not new.
5. Only files of the package count. The test targets compile gtest from its
   vendor sources, and the run base has no test target to compare.

## ThreadSanitizer

1. The sanitizer build goes in `<run>/sanitize-thread/b` and `.../i`. Each
   attempt deletes the folder first, so each attempt is a full build.
2. `--cmake-args` on the command line replaces `build.cmake-args` of
   `.devcontainer/colcon-defaults.yaml`. The runner reads the defaults from
   the file that `COLCON_DEFAULTS_FILE` names and passes them first. Then
   it adds `-DCMAKE_CXX_FLAGS=-fsanitize=thread -g -O1
   -fno-omit-frame-pointer`, the same flag for the executable and shared
   linker flags, and `-DBUILD_TESTING=ON`.
3. On this kernel, GCC 13 ThreadSanitizer binaries stop at start with
   `FATAL: ThreadSanitizer: unexpected memory mapping`. `setarch x86_64 -R`
   turns off address randomization for the test and its children, with no
   root and no sysctl change. The prefix is `sanitize.prefix` in
   `settings.json`, so the preflight and the run use the same value.
   Changing `vm.mmap_rnd_bits` needs root and is Logan's decision.
4. ThreadSanitizer writes a data race report and keeps the case running. The
   gtest XML then still says passed. So the runner reads the test output in
   `ament_cmake_gtest/test_frame_fanout.txt` and gives each report to the
   case between its `[ RUN      ]` line and its end line. A report fails
   its case. A report outside each case fails the check.
5. A `FATAL: ThreadSanitizer` line means that the runtime cannot start. No
   file change can fix that, so the run stops with a hint.

The sanitizer name is a parameter of the core function. A later step can
build with AddressSanitizer through the same function.

## Stop and resume

1. Each stage ends with a checkpoint commit and a push. A commit carries the
   trailers `Step2-3-Stage`, `Step2-3-Attempt`, and `Step2-3-Tool`, and
   `Step2-3-Account` for a Claude task. A RUN.md record carries
   `Step2-3-Event`.
2. `output/RUN.md` is the status file. It gives the status, the stop reason,
   what Logan must do, the resume command, each stage, the tool pauses, and
   the last errors. It has no camera section, because no stage uses the
   camera.
3. A run lock in the run folder stops a second runner.
4. A quota error pauses that tool until the reported reset. Claude launches
   alternate between the two accounts and skip a paused account. A transient
   error retries after 30, 90, and 270 s.
5. A stage that a crash or a signal cut short runs again. An interrupted
   agent is killed on the next start. A stage that the runner committed but
   did not record is adopted from its commit.
6. On a stop, the runner commits `RUN.md`, writes `final-status.txt` in the
   run folder, and exits with status 2.
7. At the end, the runner pushes and checks that the remote branch has the
   last commit. The runner pushes only
   `HEAD:refs/heads/feat/image-acquisition-step-2-3`, never with force.

## Core changes for a step without a camera

1. `stepconfig.uses_camera(step)` tells if a pipeline stage uses the
   camera. Without one, the preflight skips the driver item and the camera
   item with a `SKIP` line, and `RUN.md` has no camera section.
2. The driver process name has the fallback `vimbax_camera_node` when the
   settings have no camera section. The runner still stops a run when an
   agent task starts a driver, at the end of each agent task and at the end
   of the run. A step without a camera stage is the case where an agent has
   the least reason to start one, so the check stays.
3. The preflight test tool item reads `test_modules`, `test_versions`, and
   `test_packages` of the step config. The defaults keep the step 1 list.
   Step 2-3 needs `ament_cmake_gtest`.
4. `build.gtest_results`, `build.case_check`, `build.colcon_cmake_args`,
   `build.warning_build`, `build.parse_warnings`, `build.new_warnings`,
   `build.sanitizer_test`, and `build.sanitizer_reports` are new. The build
   stage of step 1 does not use them.
5. The preflight has a sanitizer item for each name in `sanitizers` of the
   step config. It builds a small threaded program in the preflight scratch
   folder and runs it with and without the prefix.

## Dry run

`dryrun/dryrun.py` runs the real runner against a throwaway repository and
remote. It copies the harness, this folder, and `src/venimapping_camera`
into the repository. The fake `colcon` prints a warning for each
`DRYRUN-WARN` marker in the package files, fails a build on `BUILD_ERROR`,
and writes a gtest XML file and an output file for each `ament_add_gtest`
target, with the cases from the `TEST` lines. `DRYRUN-FAIL`, `DRYRUN-SKIP`,
and `DRYRUN-RACE` markers set a case result or a ThreadSanitizer report. A
ThreadSanitizer test that does not run under `setarch -R` gets the `FATAL`
line, as on this workstation. The fake agent writes the 13 files with the
markers that the scenario names.

The checks:

1. The classifier and parser checks of the harness core.
2. units: the warning parser, the warning comparison, the gtest reader, the
   case check, the sanitizer report attribution, and the colcon defaults
   reader.
3. success: the full pipeline, a warning of the run base that moves, a
   vendor warning, the colcon defaults in the sanitizer build, the `setarch`
   prefix, the prompts, and the report.
4. gtestfail: a failed case, its repair, and a passing build.
5. missing: a missing case and a skipped case fail the build.
6. race: a ThreadSanitizer report in one `Fanout` case adds repair, build,
   and sanitize.
7. warning: a new compiler warning, and its repair.
8. grep: a frame API file that includes `rclcpp`.
9. forbidden: a task that writes `package.xml` and the probe source, and
   the resume.
10. interrupt: an interrupted agent, a quota pause on both Claude accounts,
    and the resume.
11. exhaust: repeated build failures use the 3 repair rounds.
12. nochange: a repair that changes no file.
13. tsanfatal: a ThreadSanitizer runtime that cannot start, and the resume.
14. decoy: an agent that starts a driver, with no camera section in the
    settings.

Each scenario also checks the commits, the trailers, `RUN.md`, a clean
worktree, no driver left, and no folder named `build`, `install`, or `log`
in the run folder.

## Not tested by the dry run

1. Real C++ from the agents. The fakes write markers, not code.
2. The real ThreadSanitizer report format. The parser looks for
   `WARNING: ThreadSanitizer:` between the gtest case lines.
3. The real compiler output. A check before the first run built a copy of
   the package with the real colcon, added one unused variable, and the
   comparison reported that one warning.
