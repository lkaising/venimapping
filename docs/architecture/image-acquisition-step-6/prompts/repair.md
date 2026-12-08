## Task: repair a failed check

The check in stage `{failed}` failed. The runner gives the end of the failure
detail:

```text
{detail}
```

The logs of the failed stage are in `{worktree}/{logs}/`. Read `checks.md`
first if it exists. Then read `commands.log` and any tool report in that
folder.

Where each stage writes extra logs:

1. A `build` stage writes gtest XML and output into `gtest/`, and repeated run
   XMLs into `repeat/test_acquisition_controller/` and
   `repeat/test_acquisition_controller_stress/`.
2. A `sanitize` stage writes gtest XML and output for both controller targets
   into `gtest-thread/` and `gtest-address/`. A sanitizer report appears
   between the `[ RUN      ]` line and the end line of its case.
3. A `tidy` stage copies the clang-tidy report to `report.txt` in the stage log
   folder and writes a summary table to `{worktree}/{O}/tidy-findings.md`.
4. An `includes` stage copies the include audit report to `report.txt` in the
   stage log folder and writes a summary table to
   `{worktree}/{O}/include-findings.md`.

The repairable check ids are:

1. `build`: `colcon build` failed. Read compiler errors in `commands.log`.
2. `test`: `colcon test` or `colcon test-result` failed.
3. `controller-cases`: a required `Controller.*` case is missing, skipped,
   disabled, or failed, or `test_acquisition_controller` has an extra case
   outside the 43 step 5 and step 6 design cases.
4. `stress-cases`: a required `ControllerStress.*` case is missing, skipped,
   disabled, or failed, or an extra stress case failed.
5. `chaos-get-image`: `ControllerStress.RandomizedChaos` (and helpers reachable
   from it) in `test/acquisition_controller_stress_test.cpp` does not call
   `get_image`.
6. `earlier-cases`: a case of steps 2 to 4 failed.
7. `repeat`: `test_acquisition_controller` or
   `test_acquisition_controller_stress` failed in one of the 5 repeated runs.
8. `no-ros`: the scratch configure failed, the configure-time check did not
   run, the acquisition library links `rclcpp`, or compile commands include a
   ROS path.
9. `consumer`: `test/installed_consumer` failed to configure or build against
   `install/setup.bash`, or had an undefined symbol.
10. `cmake`: `CMakeLists.txt` changed a line other than removing `"33 "` from
    the `"33 design cases"` comment.
11. `header-scope`: `acquisition_controller.hpp` is missing
    `struct GetImageOptions` or `get_image(`.
12. `suppression`: a writable file contains `NOLINT`, a warning pragma,
    `DISABLED_`, or `GTEST_SKIP`.
13. `warnings`: a new compiler warning appeared above the run base.
14. `tsan`: a case failed or ThreadSanitizer reported on either controller
    target.
15. `asan`: a case failed or AddressSanitizer reported on either controller
    target.
16. `clang-tidy`: `scripts/tidy.sh check` reported one or more findings.
17. `include audit`: `scripts/audit-includes.sh` reported one or more removable
    includes.

Do these steps:

1. Find the root cause from the logs, the summary files, the source files, and
   the design.
2. If an allowed file caused the failure, make the smallest clean change in the
   output root that fixes the root cause.
3. If the cause is outside the 12 allowed files, change no file and explain
   what Logan must do.
4. Do not contradict the design. Do not remove, skip, weaken, or disable any
   required case. Do not hide or suppress a compiler, clang-tidy, or sanitizer
   finding.
5. Keep `CMakeLists.txt` unchanged except for removing `"33 "` from the
   `"33 design cases"` comment.
6. Write C++23 that builds cleanly under GCC 13 (`-Wall -Wextra -Wpedantic`),
   passes `clang-tidy-20`, and leaves zero removable `#include` directives.

The runner reruns the full build, tests, and repeated runs after your edit.
After a sanitize or static repair, it also reruns sanitizers and the static
gates. If you change no file, the runner stops for Logan.

Write `{O}/repairs/{id}.md` with these sections:

1. The root cause with exact log or report lines.
2. Each file you changed and what changed.
3. If you changed no file, what Logan must do.
4. Any design question or conflict you found.
