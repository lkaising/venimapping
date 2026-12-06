# Step 4 quality report

The runner writes this file from the stage results and the agent records. Each check has a fixed pass rule in `docs/architecture/image-acquisition-step-4-quality/` and `docs/architecture/image-acquisition-harness/`. The findings and the fix records of each round are in `docs/architecture/image-acquisition-step-4-quality/output/r<n>/`.

- Written: 2026-12-05T22:38:32-05:00
- Run base commit: `f593b709b25`
- Baseline: PASS, logs in `docs/architecture/image-acquisition-step-4-quality/output/baseline/baseline-a1`

## Round 1

Planned accounts: audit codex, fix work, static fixes personal. Used: audit codex, fix work, static fixes -.

### Findings

The audit on codex gave 57 findings.

| Category | Findings |
|---|---|
| cmake | 4 |
| comments | 34 |
| dead-code | 1 |
| duplication | 1 |
| naming | 1 |
| readability | 3 |
| reduction | 9 |
| tests | 2 |
| types | 2 |

### Fixes

The defect stage was skipped. The round 1 audit has no defect findings.

The fix stage on work applied 57 findings and rejected 0.

| Stage | Applied | Expected code lines | Expected comment lines | Recorded code lines | Recorded comment lines |
|---|---|---|---|---|---|
| r1-defect | 0 | 0 | 0 | - | - |
| r1-fix | 57 | -18 | -53 | -16 | -53 |

Measured from the base of the round to r1-check-1: production code lines 159 to 155, comment lines 31 to 10; tests code lines 345 to 339, comment lines 33 to 17; cmake code lines 93 to 87, comment lines 17 to 1.

### Static tools

- clang-tidy after the fixes: r1-tidy-1 PASS. Clang-tidy reported no findings
- Include audit after the fixes: r1-includes-1 PASS. Include audit reported no findings
- Static fixes: skipped. Neither clang-tidy nor the include audit reported a finding, so there is nothing to fix.
- clang-tidy gate: r1-tidy-gate-1 skipped. No source file changed since r1-tidy-1 reported no finding.
- Include audit gate: r1-includes-gate-1 skipped. No source file changed since r1-includes-1 reported no finding.

### Checks

The last check stage is r1-check-1, logs in `docs/architecture/image-acquisition-step-4-quality/output/checks/r1-check-1-a1`.

| Check | Result | Detail |
|---|---|---|
| Q1 | PASS | 4 changed files since the run base, each in scope |
| Q2 | PASS | colcon build --packages-select venimapping_camera ended with exit 0 |
| Q3 | PASS | no new warning: 0 in the package files, 0 at the run base |
| Q4 | PASS | colcon test exit 0, test-result exit 0, Summary: 32 tests, 0 errors, 0 failures, 0 skipped, AcquisitionError, ImageFrame, Fanout, Adapter results found: True; each target has its 28 baseline cases, and each passed |
| Q5 | PASS | each of the 28 required cases passed |
| Q6 | PASS | test_vimbax_frame_source passed 5 runs in a row |
| Q7 | PASS | 16 frozen declarations match the baseline |
| Q8 | PASS | the 5 frozen constants keep their types and values, and the 9 cases have 55 EXPECT_ and ASSERT_ calls, none fewer than at the run base |
| Q9 | PASS | the 11 targets, their sources, their interface items, the installs, the exports, and the tests match the baseline; removed private items: camera_gateway_probe LINK_LIBRARIES PRIVATE rclcpp::rclcpp; venimapping_camera_vimbax_gateway INCLUDE_DIRECTORIES PRIVATE <source>/src |
| Q10 | PASS | each library has its labeled block and its install call, the labels, the install calls, and the ament_export_* lines match the run base, and test_vimbax_frame_source is inside the if(BUILD_TESTING) of its block |
| Q11 | PASS | no file in scope adds a NOLINT, a pragma, or a disabled or skipped test |
| Q12 | PASS | no group has more comments than at the base of the round: production 10 lines and 116 words (base 31 and 345), tests 17 lines and 191 words (base 33 and 439), cmake 1 lines and 6 words (base 17 and 153) |
| Q13 | PASS | no group is more complex than at the base of the round: production 6 (base 6), tests 18 (base 20) |
| Q14 | PASS | the installed manifest lists sensor_msgs; the installed export files name venimapping_camera_vimbax_frame_source, and its header is installed; git grep printed nothing and exited 1; src/venimapping_camera/probes/camera_gateway_probe.cpp unchanged since the run base; install/venimapping_camera/lib/venimapping_camera/camera_gateway_probe exists |
| Q15 | PASS | the tests run with ROS_DOMAIN_ID=42, ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST; no driver process before or after colcon test |

### Repairs

No check failed, so no repair ran.

### Files changed

```text
 src/venimapping_camera/CMakeLists.txt              |  32 +----
 .../venimapping_camera/vimbax_frame_source.hpp     |  14 +-
 src/venimapping_camera/src/vimbax_frame_source.cpp |  51 +++-----
 .../test/vimbax_frame_source_test.cpp              | 144 +++++++++------------
 4 files changed, 86 insertions(+), 155 deletions(-)
```

## Round 2

Planned accounts: audit personal, fix codex, static fixes work. Used: audit personal, fix codex, static fixes -.

### Findings

The audit on personal gave 23 findings.

| Category | Findings |
|---|---|
| cmake | 4 |
| comments | 4 |
| dead-code | 1 |
| reduction | 14 |

The audit checked 57 fixes of earlier rounds. It found 57 that kept the behavior and 0 that changed it.

### Fixes

The defect stage was skipped. The round 2 audit has no defect findings.

The fix stage on codex applied 23 findings and rejected 0.

| Stage | Applied | Expected code lines | Expected comment lines | Recorded code lines | Recorded comment lines |
|---|---|---|---|---|---|
| r2-defect | 0 | 0 | 0 | - | - |
| r2-fix | 23 | -39 | -4 | -39 | -4 |

Measured from the base of the round to r2-check-2: production code lines 155 to 149, comment lines 10 to 9; tests code lines 339 to 313, comment lines 17 to 14; cmake code lines 87 to 81, comment lines 1 to 1.

### Static tools

- clang-tidy after the fixes: r2-tidy-1 PASS. Clang-tidy reported no findings
- Include audit after the fixes: r2-includes-1 PASS. Include audit reported no findings
- Static fixes: skipped. Neither clang-tidy nor the include audit reported a finding, so there is nothing to fix.
- clang-tidy gate: r2-tidy-gate-1 skipped. No source file changed since r2-tidy-1 reported no finding.
- Include audit gate: r2-includes-gate-1 skipped. No source file changed since r2-includes-1 reported no finding.

### Checks

The last check stage is r2-check-2, logs in `docs/architecture/image-acquisition-step-4-quality/output/checks/r2-check-2-a1`.

| Check | Result | Detail |
|---|---|---|
| Q1 | PASS | 4 changed files since the run base, each in scope |
| Q2 | PASS | colcon build --packages-select venimapping_camera ended with exit 0 |
| Q3 | PASS | no new warning: 0 in the package files, 0 at the run base |
| Q4 | PASS | colcon test exit 0, test-result exit 0, Summary: 32 tests, 0 errors, 0 failures, 0 skipped, AcquisitionError, ImageFrame, Fanout, Adapter results found: True; each target has its 28 baseline cases, and each passed |
| Q5 | PASS | each of the 28 required cases passed |
| Q6 | PASS | test_vimbax_frame_source passed 5 runs in a row |
| Q7 | PASS | 16 frozen declarations match the baseline |
| Q8 | PASS | the 5 frozen constants keep their types and values, and the 9 cases have 55 EXPECT_ and ASSERT_ calls, none fewer than at the run base |
| Q9 | PASS | the 11 targets, their sources, their interface items, the installs, the exports, and the tests match the baseline; removed private items: camera_gateway_probe LINK_LIBRARIES PRIVATE rclcpp::rclcpp; venimapping_camera_vimbax_gateway INCLUDE_DIRECTORIES PRIVATE <source>/src |
| Q10 | PASS | each library has its labeled block and its install call, the labels, the install calls, and the ament_export_* lines match the run base, and test_vimbax_frame_source is inside the if(BUILD_TESTING) of its block |
| Q11 | PASS | no file in scope adds a NOLINT, a pragma, or a disabled or skipped test |
| Q12 | PASS | no group has more comments than at the base of the round: production 9 lines and 103 words (base 10 and 116), tests 14 lines and 164 words (base 17 and 191), cmake 1 lines and 6 words (base 1 and 6) |
| Q13 | PASS | no group is more complex than at the base of the round: production 6 (base 6), tests 14 (base 18) |
| Q14 | PASS | the installed manifest lists sensor_msgs; the installed export files name venimapping_camera_vimbax_frame_source, and its header is installed; git grep printed nothing and exited 1; src/venimapping_camera/probes/camera_gateway_probe.cpp unchanged since the run base; install/venimapping_camera/lib/venimapping_camera/camera_gateway_probe exists |
| Q15 | PASS | the tests run with ROS_DOMAIN_ID=42, ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST; no driver process before or after colcon test |

### Repairs

| Stage | Account | Failed check | Result that started it |
|---|---|---|---|
| r2-fix-repair-1 | codex | r2-check-1 | Q10: venimapping_camera_vimbax_frame_source must reach src/ only through a PRIVATE include path; its include calls are [['PRIVATE', 'src']]; last passing check: r1-check-1 at 34e22441c15; round 2 started at 940dbdb25a9 |

### Files changed

```text
 src/venimapping_camera/CMakeLists.txt              | 16 ++----
 src/venimapping_camera/src/vimbax_frame_source.cpp | 22 +++-----
 .../test/vimbax_frame_source_test.cpp              | 63 ++++++----------------
 3 files changed, 27 insertions(+), 74 deletions(-)
```

## Size, comments, and complexity

### production

| Stage | Code lines | Comment lines | Comment words | Code tokens | Complexity |
|---|---|---|---|---|---|
| baseline | 159 | 31 | 345 | 1137 | 6 |
| r1-check-1 | 155 | 10 | 116 | 1068 | 6 |
| r2-check-1 | 149 | 9 | 103 | 1042 | 6 |
| r2-check-2 | 149 | 9 | 103 | 1042 | 6 |

### tests

| Stage | Code lines | Comment lines | Comment words | Code tokens | Complexity |
|---|---|---|---|---|---|
| baseline | 345 | 33 | 439 | 2903 | 20 |
| r1-check-1 | 339 | 17 | 191 | 2844 | 18 |
| r2-check-1 | 313 | 14 | 164 | 2736 | 14 |
| r2-check-2 | 313 | 14 | 164 | 2736 | 14 |

### cmake

| Stage | Code lines | Comment lines | Comment words | Code tokens |
|---|---|---|---|---|
| baseline | 93 | 17 | 153 | 213 |
| r1-check-1 | 87 | 1 | 6 | 208 |
| r2-check-1 | 80 | 1 | 6 | 201 |
| r2-check-2 | 81 | 1 | 6 | 201 |

### Lines of each file

| Stage | `CMakeLists.txt` | `vimbax_frame_source.hpp` | `vimbax_frame_source.cpp` | `vimbax_frame_source_test.cpp` |
|---|---|---|---|---|
| baseline | 152 | 57 | 192 | 439 |
| r1-check-1 | 130 | 47 | 177 | 417 |
| r2-check-1 | 123 | 47 | 169 | 384 |
| r2-check-2 | 124 | 47 | 169 | 384 |

## Run target

The target is at least 50% fewer comment lines in the files in scope, from the run base to the end. The files had 81 comment lines at the run base and have 24 after r2-check-2. That is 70% fewer. The run met the target.

The reference code has 0.020 comment lines per code line.

The five most complex functions at the run base:

- wait_until: 5, 14 lines (`vimbax_frame_source_test.cpp:108`)
- find_reader: 4, 7 lines (`vimbax_frame_source_test.cpp:137`)
- create: 3, 25 lines (`vimbax_frame_source.cpp:123`)
- take_frame: 2, 10 lines (`vimbax_frame_source_test.cpp:179`)
- Spinner: 2, 8 lines (`vimbax_frame_source_test.cpp:196`)

The five most complex functions at the end:

- wait_until: 5, 13 lines (`vimbax_frame_source_test.cpp:91`)
- create: 3, 23 lines (`vimbax_frame_source.cpp:103`)
- find_graph_reader: 2, 6 lines (`vimbax_frame_source_test.cpp:117`)
- Spinner: 2, 7 lines (`vimbax_frame_source_test.cpp:167`)
- image_topic: 1, 6 lines (`vimbax_frame_source.cpp:27`)

## Design citations of `CMakeLists.txt`

The design cites `src/venimapping_camera/CMakeLists.txt` by line number 13 times. Each row gives the cited lines at the run base and the lines of the same text now. Use it to update the design.

| Design line | Citation | First cited text at the run base | Lines now |
|---|---|---|---|
| 71 | `CMakeLists.txt:50-56` | `# --- camera_gateway_probe -----------------------------------------------------` | the text changed; its first line is at 8, 11, 13, 15, 20, 22, 28, 30, 41, 43, 46, 49, 52, 56, 58, 65, 71, 75, 82, 84, 95, 101, 108, 110, 112, 118, 120, 123 |
| 72 | `CMakeLists.txt:18-77` | `find_package(ament_cmake REQUIRED)` | the text changed; its first line is at 16 |
| 72 | `CMakeLists.txt:14` | `if(CMAKE_COMPILER_IS_GNUCXX OR CMAKE_CXX_COMPILER_ID MATCHES "Clang")` | the text changed; its first line is gone |
| 73 | `CMakeLists.txt:58-63` | `# --- test_acquisition_error ---------------------------------------------------` | the text changed; its first line is at 8, 11, 13, 15, 20, 22, 28, 30, 41, 43, 46, 49, 52, 56, 58, 65, 71, 75, 82, 84, 95, 101, 108, 110, 112, 118, 120, 123 |
| 355 | `CMakeLists.txt:22-48` | `# --- venimapping_camera_gateway_api -------------------------------------------` | the text changed; its first line is at 8, 11, 13, 15, 20, 22, 28, 30, 41, 43, 46, 49, 52, 56, 58, 65, 71, 75, 82, 84, 95, 101, 108, 110, 112, 118, 120, 123 |
| 806 | `CMakeLists.txt:58-63` | `# --- test_acquisition_error ---------------------------------------------------` | the text changed; its first line is at 8, 11, 13, 15, 20, 22, 28, 30, 41, 43, 46, 49, 52, 56, 58, 65, 71, 75, 82, 84, 95, 101, 108, 110, 112, 118, 120, 123 |
| 1462 | `CMakeLists.txt:14` | `if(CMAKE_COMPILER_IS_GNUCXX OR CMAKE_CXX_COMPILER_ID MATCHES "Clang")` | the text changed; its first line is gone |
| 2019 | `CMakeLists.txt:58-63` | `# --- test_acquisition_error ---------------------------------------------------` | the text changed; its first line is at 8, 11, 13, 15, 20, 22, 28, 30, 41, 43, 46, 49, 52, 56, 58, 65, 71, 75, 82, 84, 95, 101, 108, 110, 112, 118, 120, 123 |
| 2116 | `CMakeLists.txt:65-74` | `find_package(ament_cmake_gtest REQUIRED)` | the text changed; its first line is at 51 |
| 2116 | `CMakeLists.txt:32-48` | `# --- venimapping_camera_vimbax_gateway ----------------------------------------` | the text changed; its first line is at 8, 11, 13, 15, 20, 22, 28, 30, 41, 43, 46, 49, 52, 56, 58, 65, 71, 75, 82, 84, 95, 101, 108, 110, 112, 118, 120, 123 |
| 2218 | `CMakeLists.txt:14-16` | `if(CMAKE_COMPILER_IS_GNUCXX OR CMAKE_CXX_COMPILER_ID MATCHES "Clang")` | the text changed; its first line is gone |
| 2280 | `CMakeLists.txt:58-63` | `# --- test_acquisition_error ---------------------------------------------------` | the text changed; its first line is at 8, 11, 13, 15, 20, 22, 28, 30, 41, 43, 46, 49, 52, 56, 58, 65, 71, 75, 82, 84, 95, 101, 108, 110, 112, 118, 120, 123 |
| 2326 | `CMakeLists.txt:146-147` | `install(TARGETS camera_gateway_probe` | the text changed; its first line is gone |

## Deferred findings

No audit deferred a finding.

## Removed private build items

The build model check of r2-check-2 lists these private items, which the run base has and the end does not:

- camera_gateway_probe LINK_LIBRARIES PRIVATE rclcpp::rclcpp
- venimapping_camera_vimbax_gateway INCLUDE_DIRECTORIES PRIVATE <source>/src

## Final state

Total diff stat of `src/` from the run base `f593b709b25`:

```text
 src/venimapping_camera/CMakeLists.txt              |  48 +----
 .../venimapping_camera/vimbax_frame_source.hpp     |  14 +-
 src/venimapping_camera/src/vimbax_frame_source.cpp |  65 +++----
 .../test/vimbax_frame_source_test.cpp              | 201 ++++++++-------------
 4 files changed, 106 insertions(+), 222 deletions(-)
```

The final state of each check:

The last check stage is r2-check-2, logs in `docs/architecture/image-acquisition-step-4-quality/output/checks/r2-check-2-a1`.

| Check | Result | Detail |
|---|---|---|
| Q1 | PASS | 4 changed files since the run base, each in scope |
| Q2 | PASS | colcon build --packages-select venimapping_camera ended with exit 0 |
| Q3 | PASS | no new warning: 0 in the package files, 0 at the run base |
| Q4 | PASS | colcon test exit 0, test-result exit 0, Summary: 32 tests, 0 errors, 0 failures, 0 skipped, AcquisitionError, ImageFrame, Fanout, Adapter results found: True; each target has its 28 baseline cases, and each passed |
| Q5 | PASS | each of the 28 required cases passed |
| Q6 | PASS | test_vimbax_frame_source passed 5 runs in a row |
| Q7 | PASS | 16 frozen declarations match the baseline |
| Q8 | PASS | the 5 frozen constants keep their types and values, and the 9 cases have 55 EXPECT_ and ASSERT_ calls, none fewer than at the run base |
| Q9 | PASS | the 11 targets, their sources, their interface items, the installs, the exports, and the tests match the baseline; removed private items: camera_gateway_probe LINK_LIBRARIES PRIVATE rclcpp::rclcpp; venimapping_camera_vimbax_gateway INCLUDE_DIRECTORIES PRIVATE <source>/src |
| Q10 | PASS | each library has its labeled block and its install call, the labels, the install calls, and the ament_export_* lines match the run base, and test_vimbax_frame_source is inside the if(BUILD_TESTING) of its block |
| Q11 | PASS | no file in scope adds a NOLINT, a pragma, or a disabled or skipped test |
| Q12 | PASS | no group has more comments than at the base of the round: production 9 lines and 103 words (base 10 and 116), tests 14 lines and 164 words (base 17 and 191), cmake 1 lines and 6 words (base 1 and 6) |
| Q13 | PASS | no group is more complex than at the base of the round: production 6 (base 6), tests 14 (base 18) |
| Q14 | PASS | the installed manifest lists sensor_msgs; the installed export files name venimapping_camera_vimbax_frame_source, and its header is installed; git grep printed nothing and exited 1; src/venimapping_camera/probes/camera_gateway_probe.cpp unchanged since the run base; install/venimapping_camera/lib/venimapping_camera/camera_gateway_probe exists |
| Q15 | PASS | the tests run with ROS_DOMAIN_ID=42, ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST; no driver process before or after colcon test |

- clang-tidy: r2-tidy-1 PASS. Clang-tidy reported no findings
- Include audit: r2-includes-1 PASS. Include audit reported no findings

Repair rounds used: r2-fix 1.
