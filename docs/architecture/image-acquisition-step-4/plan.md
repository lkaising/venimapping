# Step 4 harness plan

This harness implements and verifies design step 4 of the image acquisition
design in one run with no person present. The step is "Step 4. VimbaX frame
source" in section 13 of `docs/architecture/image-acquisition-design.md`.
One command starts the run, and the same command resumes it.

The runner code that the steps share is the harness core in
`docs/architecture/image-acquisition-harness/`. This folder holds the step 4
part: `step.py` (the step config and the stage handlers), `checks.py`,
`report.py`, `settings.json`, the prompts, and the dry run.

Step 4 runs alone. It does not run together with step 5.

## Names

1. Step name in `RUN.md`, the status text, and the commit subjects:
   `Step 4`.
2. Commit scope: `step4`. Code commits use the scope `camera`, as the other
   commits of `venimapping_camera` do.
3. Trailers: `Step4-Stage`, `Step4-Attempt`, `Step4-Tool`, `Step4-Account`,
   and `Step4-Event`.
4. Agent stage variable: `STEP4_STAGE`.
5. Branch: `feat/image-acquisition-step-4`.
6. Run folder: `/home/labuser/workspace/projects/venimapping-image-acq-step-4-run`,
   outside the worktree. The runner makes it when it starts. The preflight
   does not make it.

## Commands

Run each command from the worktree root,
`/home/labuser/workspace/projects/venimapping-image-acq-step-4`.

1. Preflight: `python3 docs/architecture/image-acquisition-harness/core/preflight.py docs/architecture/image-acquisition-step-4`
2. Run: `python3 docs/architecture/image-acquisition-harness/core/run.py docs/architecture/image-acquisition-step-4`
3. Resume: the run command again.
4. Dry run: `PYTHONDONTWRITEBYTECODE=1 python3 docs/architecture/image-acquisition-step-4/dryrun/dryrun.py <empty folder>`

The run exits with status 0 when the step is complete and the remote has the
last commit. It exits with 2 when it stops for Logan, and with 3 when the
step is complete but the last push failed.

No stage uses the camera. The preflight shows the driver item and the camera
item as `SKIP` lines for this step.

## Stages

The pipeline is linear. Each stage starts after the stage before it is done.

```text
baseline -> implement -> build -> review-codex -> review-claude -> fix -> build -> report
```

| Stage | Tool | Work |
|---|---|---|
| baseline | runner | Counts the compiler warnings of a full build of `venimapping_camera` at the run base |
| implement | Claude | Writes the 5 files of design step 4 |
| build-1 | runner | Checks the test environment, builds and tests the package with a driver check around the tests, and runs the exit checks |
| review-codex | Codex | Reviews the step 4 diff and writes `review-codex.md` and `review-codex.json` |
| review-claude | Claude | Reviews the same diff on its own and writes `review-claude.md` and `review-claude.json` |
| fix | Claude | Answers each finding of both reviews in `fixes.md` and changes the files |
| build-2 | runner | Runs the build checks again on the fixed files |
| report | runner | Writes `report.md` from the check results |

A failed build adds a `repair` stage and a `build` stage after it. Section
"Repairs" gives the rules.

There is no clang-tidy stage, no include audit stage, and no sanitizer
stage. A separate quality run follows step 4, as it did for steps 2 and 3.
The design asks for no sanitizer in step 4.

## Tools and accounts

| Kind | Tool | Account |
|---|---|---|
| implement | Claude | the next account in the cycle |
| review-codex | Codex | none |
| review-claude | Claude | the next account in the cycle |
| fix | Claude | the next account in the cycle |
| repair | Claude, Codex, Claude, by the repair count of the run | the next account in the cycle for a Claude repair |

No Claude kind is pinned to an account. Each Claude stage takes the next
account in the cycle `personal -> work -> personal -> ...`, which
`agents.pick_account` gives. If the next account is paused on quota, the
stage uses the other account. A Codex quota pause makes the Codex stage
wait for Codex.

The rules and their reasons:

1. The author of the code answers the reviews, as in step 2-3. The fix task
   must accept or reject each finding with a reason.
2. Codex gives an independent review. The Claude review is a cheap extra
   check from a fresh session.
3. Both reviews run after the first passing build, one after the other.
   Each review is blind. Its prompt names only its own files and forbids
   it to open the other review. The rendered prompt of `review-claude`
   does not name the files of `review-codex`.
4. The repair tool alternates over the repairs of the run: repair 1 uses
   Claude, repair 2 uses Codex, and repair 3 uses Claude, whichever build
   failed. Most first repairs are compile errors in Claude's own code. If
   that repair does not hold, the next try comes from another model.

With no repair, the cycle gives implement `personal`, review-claude `work`,
and fix `personal`. The dry run checks this from the `Step4-Tool` and
`Step4-Account` trailers.

## File write rules

The implement, repair, and fix tasks may write exactly these 5 files, plus
their notes in the output folder. Paths are relative to
`src/venimapping_camera/`.

1. `include/venimapping_camera/vimbax_frame_source.hpp`, new
2. `src/vimbax_frame_source.cpp`, new
3. `test/vimbax_frame_source_test.cpp`, new
4. `package.xml`, changed
5. `CMakeLists.txt`, changed

Any other path stops the run, and the runner imports nothing from that task.
The implement kind sets `new_files` to the 3 new files and `changed_files`
to `package.xml` and `CMakeLists.txt`. So the implement stage fails if a
file is missing or unchanged.

Each review task writes only its own two files in the output folder:
`review-codex.md` and `review-codex.json`, or `review-claude.md` and
`review-claude.json`.

Harness stages write only to the output folder. The warning build folder is
`warnings/` in the run folder, outside the worktree. No folder is named
`build`, `install`, or `log`, because the project `.gitignore` ignores those
names.

## Scope

The design sets the scope of step 4. The checks never ask for more than the
design names, and the prompts stop the agents from adding more.

The step 4 code contains only these parts:

1. `VimbaXFrameSource` with `create`, the `FrameSource` overrides, a
   destructor, and deleted copy and move. Section 7 names no other public
   member. A test reads the topic name, the QoS, and the publisher match
   from the ROS graph.
2. The 9 `Adapter.*` cases of the tier 2 table in section 11. No other test
   case.
3. One new dependency, `sensor_msgs`.

Out of scope, as the prompts say:

1. Each item of section 14, "Deferred scope", most likely `CameraInfo`
   pairing, `device_stamp_ns`, `stamp_gap_frames`, a RELIABLE reader, a
   second node or callback group, and a project Cyclone DDS file.
2. The message-info form of the image callback. It belongs to option 2 of
   decision L1, which is open.
3. ROS parameters, launch files, or a QoS value that a caller can change.
4. A change to any file outside the 5 files.
5. A change to a design value, for example the 2 s match limit of
   `Adapter.QosMatches` or the 1 s stamp limit.

A review lists a finding that asks for more than the design under an "Out
of scope" heading in its own `.md` file, and leaves it out of its `.json`
file. Logan reads these lists after the run. The fix task rejects a finding
that goes past the scope, with the design section that sets it. A repair
makes the failed check pass with the smallest change.

## Test environment

Step 4 is the first step whose tests make ROS nodes. `scripts/env.sh` sets
`RMW_IMPLEMENTATION=rmw_cyclonedds_cpp`. The ROS setup that it sources sets
`ROS_AUTOMATIC_DISCOVERY_RANGE=SUBNET`, and nothing sets `ROS_DOMAIN_ID`, so
it is 0. The driver on the rig uses domain 0 on this host. A test in domain
0 can match the real driver, and with `SUBNET` it can also match other
hosts on the network.

So `settings.json` has a `test_env` key:

```json
"test_env": {"ROS_DOMAIN_ID": "42", "ROS_AUTOMATIC_DISCOVERY_RANGE": "LOCALHOST"}
```

The runner sets both variables in the environment of each harness stage,
after it sources `env.sh`. The preflight uses the same values. Agent tasks
do not get them, because they run no ROS command. Both variables are
needed. `LOCALHOST` alone keeps domain 0, which the local driver uses. A new
domain alone still reaches the network.

Domain 42: no file on this host sets a domain, and nothing else uses 42.
Its DDS ports start at 7400 + 250 x 42 = 17900, below the ephemeral port
range 32768 to 60999 of this host. The design names no test domain.

The `test-env` check fails the build stage before the build if either
variable is wrong, and no repair follows. The preflight item "DDS delivers
in the test environment" shows that a publisher and a subscriber in two
processes match and deliver one message in this environment, and that no
other node runs in the test domain.

## Repeated test runs

Discovery timing can make a tier 2 case pass once and fail later. So the
`repeat` check runs `test_vimbax_frame_source` `test_repeat_runs` times
more, 5 by default, after the colcon test. Each run must pass.

The core function `build.repeat_test` runs one `colcon test` with
`--ctest-args -R ^test_vimbax_frame_source$` for each run, and reads the
case results of that run from its own gtest XML. It deletes the XML before
each run, so a stale file cannot count, and keeps a copy as
`repeat/test_vimbax_frame_source.run<n>.gtest.xml` in the build logs. It
stops at the first run that fails and names that run and its cases. A
`ctest --repeat until-fail:<n>` run would leave only the XML of its last
run, so a failure in run 3 of 5 would not show in the case results. The
dry run scenario `flaky` proves that a failure in run 3 shows.

## Exit checks

Each check is a plain Python function with a default `repairable` flag. A
failure can return its own flag. The build stage runs them in this order.

| Id | What the harness does | Design check | Repairable |
|---|---|---|---|
| `test-env` | The stage environment has `ROS_DOMAIN_ID` other than 0 and `ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST`, equal to `test_env` | Check 1, "no camera and no driver" | no |
| `build` | `colcon build --packages-select venimapping_camera` exits 0 | Check 1 needs a build | yes |
| `test` | `colcon test` exits 0, and `colcon test-result` shows no error or failure | Check 1 | yes |
| `no-driver` | No `vimbax_camera_node` process runs right before or right after `colcon test` | Check 1, "no camera and no driver" | no |
| `adapter-cases` | Each of the 9 `Adapter.*` cases has a result in the gtest XML, and it passed. A missing, skipped, or disabled case fails. `test_vimbax_frame_source` has no other case. | Check 1, and the scope | yes |
| `earlier-cases` | The 19 step 2-3 cases still pass | Harness addition | yes |
| `repeat` | `test_vimbax_frame_source` passes `test_repeat_runs` runs in a row, each read from its own gtest XML. The driver check runs before the first run and after the last. | Harness addition | yes, not on a driver |
| `manifest` | `ros2 pkg prefix` gives the worktree overlay, `ros2 pkg xml venimapping_camera -t depend` lists `sensor_msgs`, and the `package.xml` diff from the run base adds only `<depend>sensor_msgs</depend>` | Check 2, and the scope | yes, not on a git error |
| `cmake` | Each CMake rule of section 12 for step 4 holds | Harness addition | yes, not on a git error |
| `suppression` | The 3 new files have no `NOLINT`, no pragma that turns off a warning, no `DISABLED_` test, and no `GTEST_SKIP` | Harness addition | yes |
| `export` | The installed export files name `venimapping_camera_vimbax_frame_source`, and the installed include tree has `vimbax_frame_source.hpp` | Harness addition | yes |
| `warnings` | No warning in the fresh warning build that the baseline does not have | Harness addition | yes |
| `ros-free` | The step 3 `git grep -n -E 'rclcpp|sensor_msgs'` on the frame API files prints nothing | Harness addition | yes, not on a git error |
| `probe` | `camera_gateway_probe.cpp` did not change since the run base, and the probe is installed | Harness addition | yes, not on a git error |

The design checks, from section 13, "Step 4. VimbaX frame source":

1. Check 1: "`colcon test` passes on a host with no camera and no driver.
   The adapter test uses its own publisher." The ids `test-env`, `build`,
   `test`, `no-driver`, and `adapter-cases` prove it.
2. Check 2: "`ros2 pkg xml venimapping_camera` lists `sensor_msgs`." The id
   `manifest` proves it.

The harness additions and their reasons:

1. `earlier-cases`: regression. Step 4 changes `CMakeLists.txt`, so a
   change can drop or break an earlier test target.
2. `repeat`: discovery timing. See "Repeated test runs".
3. `cmake`: the rules of section 12, "CMake layout", and the scope. The
   check reads the current and the run base `CMakeLists.txt`:
   1. The only new labeled block is `# --- venimapping_camera_vimbax_frame_source ---`.
   2. The shared `install(TARGETS venimapping_camera_gateway_api venimapping_camera_vimbax_gateway ...)`
      call and the `ament_export_targets` line equal the run base.
   3. An `install(TARGETS venimapping_camera_vimbax_frame_source EXPORT export_${PROJECT_NAME} ...)`
      call exists.
   4. The only new `find_package` is `find_package(sensor_msgs REQUIRED)`.
   5. `ament_export_dependencies` names the run base items and
      `sensor_msgs`.
   6. The diff from the run base only adds lines, except the
      `ament_export_dependencies` line.
   7. The new library is `add_library(venimapping_camera_vimbax_frame_source src/vimbax_frame_source.cpp ...)`.
      It links only `venimapping_camera_frame_api`, `rclcpp`, and
      `sensor_msgs`, and reaches `src/` only through a `PRIVATE` include
      path.
   8. `ament_add_gtest(test_vimbax_frame_source ...)` is inside an
      `if(BUILD_TESTING)` of the new block.
4. `suppression`: the scope. A suppression hides a defect that a check
   would find.
5. `export`: proves that the install call of the new library works, which
   the design needs for a later consumer.
6. `warnings`: as in step 2-3. The warning count of the run base is the
   baseline.
7. `ros-free`: regression of step 3 check 3. Step 4 adds `rclcpp` and
   `sensor_msgs` to the package, and they must stay out of the frame API.
8. `probe`: regression of step 2 check 3.

The `cmake`, `suppression`, and `ros-free` checks read only the sources, so
they also run after a failed build.

## Repairs

1. A failed build adds `repair` and `build`, with `max_build_repairs` 3.
   The count is run-wide.
2. A repair that changes no file stops the run.
3. A failure that no file change can fix stops the run with a hint and no
   repair: a missing tool, a driver process during the tests, and a test
   environment without the two variables.
4. The fourth build failure stops the run with the hint for its check.

## Stop and resume

The runner commits a checkpoint after each stage attempt, with the `Step4-*`
trailers, and pushes it. A stop writes the reason and the next action to
`RUN.md` and to `final-status.txt` in the run folder. The run command
resumes from the last checkpoint. An interrupted agent is stopped, and its
stage runs again.

## Core changes

Each change is additive. A step that does not use a new key runs the same
code path as before. The step 1, step 2-3, and step 2-3 quality dry runs
prove this, with the same check names in the same order, and the same
rendered prompts and committed `RUN.md` and `report.md` versions.

1. Test environment: the optional settings key `test_env`, a map of
   variables. `Runner.env()` and the preflight environment apply it with
   `common.apply_test_env` after they source `env.sh`. Agent environments
   do not get it.
2. Repeated test runs: `build.repeat_test`. See "Repeated test runs".
3. Driver check around the tests: `build.driver_guard` wraps the process
   check that the runner uses after an agent task. `build_and_test` takes
   an optional guard and runs it right before and right after
   `colcon test`. A problem fails the guard check, and a file change cannot
   repair it.
4. More than one review: the kind key `review` marks a review kind. The kind
   named `review` keeps its meaning. `review_file` names the findings file
   of a kind, and `id_prefix` makes each finding id the prefix and a
   number, `x` for Codex and `c` for Claude. `review.findings` returns the
   findings of each review stage, and `review.check_fixes` needs an answer
   for each one. The runner skips the fix only when no review has a
   finding, and decides it after the last review stage.
5. Repair tool cycle: the kind key `tool_cycle`, for example
   `["claude", "codex"]`. `state.add_stage` gives each new stage of the
   kind the next tool of the cycle, by the number of stages of the kind in
   the run. A Claude entry takes its account as an unpinned Claude stage
   does. A Codex repair has the same writes, notes, and "must change a
   file" rule. The step 2-3 quality run already ran Codex on a code-writing
   kind, so no other change was needed.
6. Dry-run sources from a commit: an entry of `sources` in
   `sandbox.setup` can name a commit as its third item. The folder then
   comes from `git archive` of that commit. Without it, `setup` copies the
   working tree as before.
7. Preflight DDS item, run only when the settings have `test_env`. See
   "Test environment".

## Dry run

`dryrun/dryrun.py` runs the real runner against a throwaway repository and
remote. It copies the harness, this folder, and `src/venimapping_camera`
from commit `99c5929`, so the dry run still passes after the real run adds
the step 4 files. The fakes:

1. `fake_agent.py` writes the 5 step 4 files from the run base, with the
   markers of the bugs that the scenario names. A review writes its own two
   files, and the fix answers each finding of both reviews.
2. `fake_colcon.py` builds, writes the warning build in a fresh build
   base, writes per-case gtest XML for each test and each repeated run,
   and answers `test-result`. It writes the export file and the installed
   header from the install calls. It records the `ROS_DOMAIN_ID` and
   `ROS_AUTOMATIC_DISCOVERY_RANGE` that it sees. A scenario can make it
   start a fake driver during the build.
3. `fake_ros2.py` answers `ros2 pkg prefix` and `ros2 pkg xml` from the
   installed manifest. The task named three dry run files. This fourth file
   keeps the fake ROS verbs apart from the fake colcon.

The scenarios:

1. `units`: the CMake check on the real run base file, with a good block
   and with each broken rule, the suppression patterns, the test
   environment, the review id prefix, the findings of both reviews, the
   repair tool cycle, and the source copy from the commit.
2. `success`: the whole pipeline, the tool and account of each stage from
   the trailers, the prompts, the blind rule, and the test environment.
3. `adapterfail`: a failed `Adapter.*` case, a Claude repair, and a passing
   rebuild.
4. `missing`: a test file without `Adapter.NoPixelCopy`.
5. `flaky`: `Adapter.QosMatches` passes in run 1 and fails in run 3 of 5.
6. `warning`: a new compiler warning that a repair removes.
7. `manifest`: `sensor_msgs` as a `build_depend`, not a `depend`.
8. `cmake`: an edit of the shared `install(TARGETS ...)` call.
9. `noinstall`: no install call for the new library.
10. `forbidden`: a task writes `frame_fanout.cpp` and the probe source.
11. `driver`: a driver process starts during the build stage.
12. `quota`: a Codex quota pause, a Claude `work` quota pause that moves to
    `personal`, an interrupted agent, and the resume.
13. `exhaust`: 3 repairs on Claude, Codex, and Claude, then a stop.
14. `cycle`: repair 1 on Claude after build-1, and repair 2 on Codex after
    the fix breaks build-2.
15. `findings`: a duplicate and a conflict across the two reviews, and a
    `fixes.md` without an answer for `c2`.
16. `onereview` and `nofindings`: the fix runs when one review has a
    finding and is skipped when none has.
17. `badid`: a review id without its prefix.
18. `noenv`: a settings file without `test_env`.
19. `extra`, `nolint`, and `extradep`: an extra case, a `NOLINT`, and an
    extra dependency.

Each scenario checks the outcome, the stage order, the commits, the
`Step4-*` trailers with one commit for each stage attempt, `RUN.md`, a clean
worktree, and a run folder with no folder named `build`, `install`, or
`log`.

## Not tested by the dry run

1. DDS and the test environment under the real `colcon test`. The task
   that built this harness ran a real check: a small gtest with two nodes
   in a scratch copy of the package passed each repeated run with
   `test_env` and failed its variable assertion without it.
2. The real `ros2 pkg xml` and the real CMake file with a step 4 block.
   Real checks ran the manifest and CMake checks on the package at the
   harness commit and on a changed copy.
3. The quality of the agent work. The dry run tests the plumbing.
