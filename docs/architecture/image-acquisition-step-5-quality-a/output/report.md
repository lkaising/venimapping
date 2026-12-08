# Step 5 quality (Pass A: production) report

The runner writes this file from the stage results and the agent records. Each check has a fixed pass rule in `docs/architecture/image-acquisition-step-5-quality-a/` and `docs/architecture/image-acquisition-harness/`. The findings and the fix records of each round are in `docs/architecture/image-acquisition-step-5-quality-a/output/r<n>/`.

- Written: 2026-12-07T17:34:49-05:00
- Run base commit: `b3fa85f2e83`
- Step 5 base commit: `d2c0c64`
- Baseline: PASS, logs in `docs/architecture/image-acquisition-step-5-quality-a/output/baseline/baseline-a1`

## Round 1

Planned accounts: audit gemini, fix work, static fixes personal. Used: audit gemini, fix work, static fixes personal.

### Findings

The audit on gemini gave 51 findings.

| Category | Findings |
|---|---|
| best-practice | 6 |
| cmake | 1 |
| comments | 18 |
| dead-code | 3 |
| duplication | 5 |
| readability | 5 |
| reduction | 12 |
| structure | 1 |

### Fixes

The defect stage was skipped. The round 1 audit has no defect findings.

The fix stage on work applied 51 findings and rejected 0.

| Stage | Applied | Expected code lines | Expected comment lines | Recorded code lines | Recorded comment lines |
|---|---|---|---|---|---|
| r1-defect | 0 | 0 | 0 | - | - |
| r1-fix | 51 | -94 | -252 | -94 | -252 |

Measured from the base of the round to r1-recheck-1: production code lines 1710 to 1618, comment lines 322 to 75; cmake code lines 130 to 130, comment lines 8 to 3.

### Static tools

- clang-tidy after the fixes: r1-tidy-1 PASS. Clang-tidy reported 4 findings: src/venimapping_camera/src/acquisition_support/control_block.cpp:66 bugprone-unchecked-optional-access; src/venimapping_camera/src/acquisition_support/control_block.cpp:67 bugprone-unchecked-optional-access; src/venimapping_camera/src/acquisition_support/stream_session.cpp:143 bugprone-unused-return-value; src/venimapping_camera/src/acquisition_support/stream_sessio
- Include audit after the fixes: r1-includes-1 PASS. Include audit reported no findings
- Static fixes: r1-static on personal, changed 4 files.
- clang-tidy gate: r1-tidy-gate-1 PASS. Clang-tidy reported no findings
- Include audit gate: r1-includes-gate-1 PASS. Include audit reported no findings

### Checks

The last check stage is r1-recheck-1, logs in `docs/architecture/image-acquisition-step-5-quality-a/output/checks/r1-recheck-1-a1`.

| Check | Result | Detail |
|---|---|---|
| Q1 | PASS | 13 changed files since the run base, each in scope; CMakeLists.txt changes only step 5 lines |
| Q2 | PASS | colcon build --packages-select venimapping_camera ended with exit 0 |
| Q3 | PASS | no new warning: 0 in the package files, 0 at the run base |
| Q4 | PASS | colcon test exit 0, test-result exit 0, Summary: 86 tests, 0 errors, 0 failures, 0 skipped, AcquisitionError, ImageFrame, Fanout, Adapter, Controller, ControllerStress results found: True; each target has its 80 baseline cases, and each passed |
| Q5 | PASS | each of the 80 required cases passed |
| Q6 | PASS | test_acquisition_controller passed 5 runs in a row; test_acquisition_controller_stress passed 5 runs in a row |
| Q7 | PASS | 75 frozen declarations match the baseline |
| Q9 | PASS | the 14 targets, their sources, their interface and private items, the installs, the exports, and the tests match the baseline |
| Q10 | PASS | each library has its labeled block and its install call, the labels, the install calls, and the ament_export_* lines match the run base, and test_acquisition_controller, test_acquisition_controller_stress are inside the if(BUILD_TESTING) of its block |
| Q11 | PASS | no file in scope adds a NOLINT, a pragma, or a disabled or skipped test |
| Q12 | PASS | no group has more comments than at the base of the round: production 75 lines and 742 words (base 322 and 3351), cmake 3 lines and 28 words (base 8 and 81) |
| Q13 | PASS | no group is more complex than at the base of the round: production 174 (base 186) |
| Q14 | PASS | the configure-time check ran (line 124: get_target_property(_acquisition_links venimapping_camera_acquisition LINK_LIBRARIES)); LINK_LIBRARIES of venimapping_camera_acquisition is venimapping_camera_gateway_api;venimapping_camera_frame_api; the 5 compile commands of venimapping_camera_acquisition have no ROS include path; src/venimapping_camera/test/installed_consumer configured and built in the s |
| Q15 | PASS | the tests run with ROS_DOMAIN_ID=42, ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST; no driver process before or after colcon test |

### Repairs

| Stage | Account | Failed check | Result that started it |
|---|---|---|---|
| r1-fix-repair-1 | work | r1-check-1 | ges-select venimapping_camera ended with exit 2; Q13: the complexity measure failed: clang-tidy reported 5 compile errors: /home/labuser/workspace/projects/venimapping-image-acq-step-5-quality/src/venimapping_camera/src/acquisition_support/profile_readback.cpp:72:14: error: no viable conversion from returned value of type 'pair<basic_string<char, char_traits<char>, allocator<char>>, basic_string<c |

### Sanitizers

- test_acquisition_controller, test_acquisition_controller_stress: r1-sanitize-1 PASS. Each check passed
  - tsan: PASS. Each of the 52 required cases passed under ThreadSanitizer, with no report
  - asan: PASS. Each of the 52 required cases passed under AddressSanitizer, with no report
  - Q15: PASS. The tests run with ROS_DOMAIN_ID=42, ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST; no driver process before or after the sanitizer runs
- Time: r1-sanitize-1 attempt 1: 96 s.

### Files changed

```text
 src/venimapping_camera/CMakeLists.txt              |   9 +-
 .../venimapping_camera/acquisition_controller.hpp  |  84 +++-------
 .../src/acquisition_controller.cpp                 |  53 ++-----
 .../src/acquisition_support/control_block.cpp      |  58 ++-----
 .../src/acquisition_support/control_block.hpp      |  44 +-----
 .../acquisition_support/controller_test_access.hpp |   9 +-
 .../src/acquisition_support/lease_link.cpp         |  75 +++------
 .../src/acquisition_support/lease_link.hpp         |  37 ++---
 .../src/acquisition_support/profile_readback.cpp   | 131 +++++-----------
 .../src/acquisition_support/profile_readback.hpp   |  36 +----
 .../src/acquisition_support/stream_formats.hpp     |   5 +-
 .../src/acquisition_support/stream_session.cpp     | 172 ++++++---------------
 .../src/acquisition_support/stream_session.hpp     |  30 +---
 13 files changed, 185 insertions(+), 558 deletions(-)
```

## Round 2

Planned accounts: audit codex, fix gemini, static fixes work. Used: audit codex, fix gemini, static fixes -.

### Findings

The audit on codex gave 48 findings.

| Category | Findings |
|---|---|
| comments | 21 |
| defect | 1 |
| duplication | 3 |
| reduction | 23 |

The audit checked 51 fixes of earlier rounds. It found 51 that kept the behavior and 0 that changed it.

### Fixes

The defect stage on gemini applied 1 findings and rejected 0.

The fix stage on gemini applied 47 findings and rejected 0.

| Stage | Applied | Expected code lines | Expected comment lines | Recorded code lines | Recorded comment lines |
|---|---|---|---|---|---|
| r2-defect | 1 | 5 | 0 | 9 | 0 |
| r2-fix | 47 | -105 | -17 | -104 | -17 |

Measured from the base of the round to r2-check-1: production code lines 1618 to 1523, comment lines 75 to 59; cmake code lines 130 to 130, comment lines 3 to 2.

### Static tools

- clang-tidy after the fixes: r2-tidy-1 PASS. Clang-tidy reported no findings
- Include audit after the fixes: r2-includes-1 PASS. Include audit reported no findings
- Static fixes: skipped. Neither clang-tidy nor the include audit reported a finding, so there is nothing to fix.
- clang-tidy gate: r2-tidy-gate-1 skipped. No source file changed since r2-tidy-1 reported no finding.
- Include audit gate: r2-includes-gate-1 skipped. No source file changed since r2-includes-1 reported no finding.

### Checks

The last check stage is r2-check-1, logs in `docs/architecture/image-acquisition-step-5-quality-a/output/checks/r2-check-1-a1`.

| Check | Result | Detail |
|---|---|---|
| Q1 | PASS | 13 changed files since the run base, each in scope; CMakeLists.txt changes only step 5 lines |
| Q2 | PASS | colcon build --packages-select venimapping_camera ended with exit 0 |
| Q3 | PASS | no new warning: 0 in the package files, 0 at the run base |
| Q4 | PASS | colcon test exit 0, test-result exit 0, Summary: 86 tests, 0 errors, 0 failures, 0 skipped, AcquisitionError, ImageFrame, Fanout, Adapter, Controller, ControllerStress results found: True; each target has its 80 baseline cases, and each passed |
| Q5 | PASS | each of the 80 required cases passed |
| Q6 | PASS | test_acquisition_controller passed 5 runs in a row; test_acquisition_controller_stress passed 5 runs in a row |
| Q7 | PASS | 75 frozen declarations match the baseline |
| Q9 | PASS | the 14 targets, their sources, their interface and private items, the installs, the exports, and the tests match the baseline |
| Q10 | PASS | each library has its labeled block and its install call, the labels, the install calls, and the ament_export_* lines match the run base, and test_acquisition_controller, test_acquisition_controller_stress are inside the if(BUILD_TESTING) of its block |
| Q11 | PASS | no file in scope adds a NOLINT, a pragma, or a disabled or skipped test |
| Q12 | PASS | no group has more comments than at the base of the round: production 59 lines and 622 words (base 75 and 742), cmake 2 lines and 19 words (base 3 and 28) |
| Q13 | PASS | no group is more complex than at the base of the round: production 167 (base 174) |
| Q14 | PASS | the configure-time check ran (line 124: get_target_property(_acquisition_links venimapping_camera_acquisition LINK_LIBRARIES)); LINK_LIBRARIES of venimapping_camera_acquisition is venimapping_camera_gateway_api;venimapping_camera_frame_api; the 5 compile commands of venimapping_camera_acquisition have no ROS include path; src/venimapping_camera/test/installed_consumer configured and built in the s |
| Q15 | PASS | the tests run with ROS_DOMAIN_ID=42, ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST; no driver process before or after colcon test |

### Repairs

No check failed, so no repair ran.

### Sanitizers

- test_acquisition_controller, test_acquisition_controller_stress: r2-sanitize-1 PASS. Each check passed
  - tsan: PASS. Each of the 52 required cases passed under ThreadSanitizer, with no report
  - asan: PASS. Each of the 52 required cases passed under AddressSanitizer, with no report
  - Q15: PASS. The tests run with ROS_DOMAIN_ID=42, ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST; no driver process before or after the sanitizer runs
- Time: r2-sanitize-1 attempt 1: 90 s.

### Files changed

```text
 src/venimapping_camera/CMakeLists.txt              |   3 +-
 .../venimapping_camera/acquisition_controller.hpp  |  20 ++--
 .../src/acquisition_controller.cpp                 |   9 +-
 .../src/acquisition_support/control_block.cpp      |  39 ++++---
 .../src/acquisition_support/control_block.hpp      |   7 --
 .../acquisition_support/controller_test_access.hpp |   1 -
 .../src/acquisition_support/lease_link.cpp         |  25 ++---
 .../src/acquisition_support/lease_link.hpp         |  22 +---
 .../src/acquisition_support/profile_readback.cpp   |  94 ++++++----------
 .../src/acquisition_support/profile_readback.hpp   |   4 -
 .../src/acquisition_support/stream_formats.hpp     |  20 +---
 .../src/acquisition_support/stream_session.cpp     | 120 +++++++--------------
 .../src/acquisition_support/stream_session.hpp     |   9 +-
 13 files changed, 125 insertions(+), 248 deletions(-)
```

## Size, comments, and complexity

### production

| Stage | Code lines | Comment lines | Comment words | Code tokens | Complexity |
|---|---|---|---|---|---|
| baseline | 1710 | 322 | 3351 | 10852 | 186 |
| r1-check-1 | 1616 | 75 | 742 | 10298 | 174 |
| r1-check-2 | 1616 | 75 | 742 | 10298 | 174 |
| r1-recheck-1 | 1618 | 75 | 742 | 10284 | 174 |
| r2-defect-verify-1 | 1627 | 75 | 743 | 10333 | 176 |
| r2-check-1 | 1523 | 59 | 622 | 9697 | 167 |

### cmake

| Stage | Code lines | Comment lines | Comment words | Code tokens |
|---|---|---|---|---|
| baseline | 130 | 8 | 81 | 298 |
| r1-check-1 | 130 | 3 | 28 | 298 |
| r1-check-2 | 130 | 3 | 28 | 298 |
| r1-recheck-1 | 130 | 3 | 28 | 298 |
| r2-defect-verify-1 | 130 | 3 | 28 | 298 |
| r2-check-1 | 130 | 2 | 19 | 298 |

### Lines of each file

| Stage | `CMakeLists.txt` | `acquisition_controller.hpp` | `acquisition_controller.cpp` | `control_block.cpp` | `control_block.hpp` | `controller_test_access.hpp` | `lease_link.cpp` | `lease_link.hpp` | `profile_readback.cpp` | `profile_readback.hpp` | `stream_formats.hpp` | `stream_session.cpp` | `stream_session.hpp` |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| baseline | 187 | 190 | 285 | 308 | 128 | 31 | 175 | 123 | 338 | 103 | 43 | 592 | 117 |
| r1-check-1 | 182 | 144 | 250 | 275 | 95 | 26 | 150 | 104 | 281 | 79 | 40 | 518 | 101 |
| r1-check-2 | 182 | 144 | 250 | 275 | 95 | 26 | 150 | 104 | 281 | 79 | 40 | 518 | 101 |
| r1-recheck-1 | 182 | 144 | 250 | 276 | 96 | 26 | 150 | 104 | 281 | 79 | 40 | 518 | 101 |
| r2-defect-verify-1 | 182 | 144 | 250 | 288 | 96 | 26 | 150 | 104 | 281 | 79 | 40 | 518 | 101 |
| r2-check-1 | 181 | 140 | 247 | 283 | 89 | 25 | 137 | 86 | 257 | 75 | 30 | 476 | 98 |

## Run target

The target is at least 50% fewer comment lines in the files in scope, from the run base to the end. The files had 330 comment lines at the run base and have 61 after r2-check-1. That is 82% fewer. The run met the target.

The reference code has 0.020 comment lines per code line.

The five most complex functions at the run base:

- write_corrections: 15, 58 lines (`profile_readback.cpp:190`)
- validate: 13, 41 lines (`acquisition_controller.cpp:51`)
- sync_profile: 10, 45 lines (`stream_session.cpp:299`)
- wait_for_match: 9, 19 lines (`stream_session.cpp:374`)
- profile_differences: 7, 25 lines (`profile_readback.cpp:161`)

The five most complex functions at the end:

- write_corrections: 15, 56 lines (`profile_readback.cpp:137`)
- validate: 13, 38 lines (`acquisition_controller.cpp:50`)
- sync_profile: 10, 41 lines (`stream_session.cpp:247`)
- wait_for_match: 8, 15 lines (`stream_session.cpp:315`)
- serve: 7, 14 lines (`stream_session.cpp:86`)

## Design citations of `CMakeLists.txt`

The design cites `src/venimapping_camera/CMakeLists.txt` by line number 14 times. Each row gives the cited lines at the run base and the lines of the same text now. Use it to update the design.

| Design line | Citation | First cited text at the run base | Lines now |
|---|---|---|---|
| 71 | `CMakeLists.txt:50-56` | `if(BUILD_TESTING)` | 50-56 |
| 72 | `CMakeLists.txt:18-77` | `find_package(vimbax_camera_msgs REQUIRED)` | 18-77 |
| 72 | `CMakeLists.txt:14` | `add_compile_options(-Wall -Wextra -Wpedantic)` | 14 |
| 73 | `CMakeLists.txt:58-63` | `add_library(venimapping_camera_frame_api` | 58-63 |
| 355 | `CMakeLists.txt:21-40` | `# --- venimapping_camera_gateway_api -------------------------------------------` | 21-40 |
| 812 | `CMakeLists.txt:111` | `(no text: blank lines or past the end)` | several places: 8, 11, 13, 15, 20, 22, 28, 30, 41, 43, 46, 49, 52, 56, 58, 65, 71, 75, 82, 84, 95, 101, 108, 110, 122, 133, 139, 154, 165, 167, 169, 175, 177, 180 |
| 1470 | `CMakeLists.txt:14` | `add_compile_options(-Wall -Wextra -Wpedantic)` | 14 |
| 2031 | `CMakeLists.txt:111` | `(no text: blank lines or past the end)` | several places: 8, 11, 13, 15, 20, 22, 28, 30, 41, 43, 46, 49, 52, 56, 58, 65, 71, 75, 82, 84, 95, 101, 108, 110, 122, 133, 139, 154, 165, 167, 169, 175, 177, 180 |
| 2145 | `CMakeLists.txt:113-117` | `src/acquisition_controller.cpp` | 112-116 |
| 2145 | `CMakeLists.txt:121` | `venimapping_camera_gateway_api` | several places: 38, 120 |
| 2145 | `CMakeLists.txt:29-40` | `# --- venimapping_camera_vimbax_gateway ----------------------------------------` | 29-40 |
| 2247 | `CMakeLists.txt:14` | `add_compile_options(-Wall -Wextra -Wpedantic)` | 14 |
| 2312 | `CMakeLists.txt:111` | `(no text: blank lines or past the end)` | several places: 8, 11, 13, 15, 20, 22, 28, 30, 41, 43, 46, 49, 52, 56, 58, 65, 71, 75, 82, 84, 95, 101, 108, 110, 122, 133, 139, 154, 165, 167, 169, 175, 177, 180 |
| 2359 | `CMakeLists.txt:119` | `target_include_directories(venimapping_camera_acquisition PRIVATE src)` | 118 |

## Deferred findings

| Id | Kind | File | Line | Finding | Detail |
|---|---|---|---|---|---|
| r2-d1 | design | `acquisition_controller.hpp` | 107 | Section 8 says the public header carries the full comments. The quality pass requires terse citations there. | Design section 8, Public interface, first paragraph. Keep the short header citations for this pass. Logan can reconcile the documentation instruction separately. |

## Removed private build items

The run removed no private build item.

## Final state

Total diff stat of `src/` from the run base `b3fa85f2e83`:

```text
 src/venimapping_camera/CMakeLists.txt              |   8 +-
 .../venimapping_camera/acquisition_controller.hpp  |  80 ++----
 .../src/acquisition_controller.cpp                 |  62 +----
 .../src/acquisition_support/control_block.cpp      |  89 +++----
 .../src/acquisition_support/control_block.hpp      |  51 +---
 .../acquisition_support/controller_test_access.hpp |   8 +-
 .../src/acquisition_support/lease_link.cpp         |  90 ++-----
 .../src/acquisition_support/lease_link.hpp         |  47 +---
 .../src/acquisition_support/profile_readback.cpp   | 197 +++++----------
 .../src/acquisition_support/profile_readback.hpp   |  34 +--
 .../src/acquisition_support/stream_formats.hpp     |  25 +-
 .../src/acquisition_support/stream_session.cpp     | 272 ++++++---------------
 .../src/acquisition_support/stream_session.hpp     |  37 +--
 13 files changed, 252 insertions(+), 748 deletions(-)
```

The final state of each check:

The last check stage is r2-check-1, logs in `docs/architecture/image-acquisition-step-5-quality-a/output/checks/r2-check-1-a1`.

| Check | Result | Detail |
|---|---|---|
| Q1 | PASS | 13 changed files since the run base, each in scope; CMakeLists.txt changes only step 5 lines |
| Q2 | PASS | colcon build --packages-select venimapping_camera ended with exit 0 |
| Q3 | PASS | no new warning: 0 in the package files, 0 at the run base |
| Q4 | PASS | colcon test exit 0, test-result exit 0, Summary: 86 tests, 0 errors, 0 failures, 0 skipped, AcquisitionError, ImageFrame, Fanout, Adapter, Controller, ControllerStress results found: True; each target has its 80 baseline cases, and each passed |
| Q5 | PASS | each of the 80 required cases passed |
| Q6 | PASS | test_acquisition_controller passed 5 runs in a row; test_acquisition_controller_stress passed 5 runs in a row |
| Q7 | PASS | 75 frozen declarations match the baseline |
| Q9 | PASS | the 14 targets, their sources, their interface and private items, the installs, the exports, and the tests match the baseline |
| Q10 | PASS | each library has its labeled block and its install call, the labels, the install calls, and the ament_export_* lines match the run base, and test_acquisition_controller, test_acquisition_controller_stress are inside the if(BUILD_TESTING) of its block |
| Q11 | PASS | no file in scope adds a NOLINT, a pragma, or a disabled or skipped test |
| Q12 | PASS | no group has more comments than at the base of the round: production 59 lines and 622 words (base 75 and 742), cmake 2 lines and 19 words (base 3 and 28) |
| Q13 | PASS | no group is more complex than at the base of the round: production 167 (base 174) |
| Q14 | PASS | the configure-time check ran (line 124: get_target_property(_acquisition_links venimapping_camera_acquisition LINK_LIBRARIES)); LINK_LIBRARIES of venimapping_camera_acquisition is venimapping_camera_gateway_api;venimapping_camera_frame_api; the 5 compile commands of venimapping_camera_acquisition have no ROS include path; src/venimapping_camera/test/installed_consumer configured and built in the s |
| Q15 | PASS | the tests run with ROS_DOMAIN_ID=42, ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST; no driver process before or after colcon test |

- clang-tidy: r2-tidy-1 PASS. Clang-tidy reported no findings
- Include audit: r2-includes-1 PASS. Include audit reported no findings
- Sanitizers: r2-sanitize-1 PASS. Each check passed
  - tsan: PASS. Each of the 52 required cases passed under ThreadSanitizer, with no report
  - asan: PASS. Each of the 52 required cases passed under AddressSanitizer, with no report
  - Q15: PASS. The tests run with ROS_DOMAIN_ID=42, ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST; no driver process before or after the sanitizer runs

Repair rounds used: r1-fix 1.
