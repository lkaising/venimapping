# Step 6-7 quality (Pass A: production) report

The runner writes this file from the stage results and the agent records. Each check has a fixed pass rule in `docs/architecture/image-acquisition-step-6-7-quality-a/` and `docs/architecture/image-acquisition-harness/`. The findings and the fix records of each round are in `docs/architecture/image-acquisition-step-6-7-quality-a/output/r<n>/`.

- Written: 2026-12-12T02:44:49-05:00
- Run base commit: `e69bfad5f6a`
- Baseline: PASS, logs in `docs/architecture/image-acquisition-step-6-7-quality-a/output/baseline/baseline-a1`

## Round 1

Planned accounts: audit gemini, fix work, static fixes personal. Used: audit gemini, fix work, static fixes -.

### Findings

The audit on gemini gave 37 findings.

| Category | Findings |
|---|---|
| best-practice | 7 |
| comments | 9 |
| duplication | 8 |
| reduction | 10 |
| structure | 2 |
| types | 1 |

### Fixes

The defect stage was skipped. The round 1 audit has no defect findings.

The fix stage on work applied 37 findings and rejected 0.

| Stage | Applied | Expected code lines | Expected comment lines | Recorded code lines | Recorded comment lines |
|---|---|---|---|---|---|
| r1-defect | 0 | 0 | 0 | - | - |
| r1-fix | 37 | -73 | -49 | -71 | -49 |

Measured from the base of the round to r1-check-2: production code lines 1461 to 1390, comment lines 116 to 67.

### Static tools

- clang-tidy after the fixes: r1-tidy-1 PASS. Clang-tidy reported no findings
- Include audit after the fixes: r1-includes-1 PASS. Include audit reported no findings
- Static fixes: skipped. Neither clang-tidy nor the include audit reported a finding, so there is nothing to fix.
- clang-tidy gate: r1-tidy-gate-1 skipped. No source file changed since r1-tidy-1 reported no finding.
- Include audit gate: r1-includes-gate-1 skipped. No source file changed since r1-includes-1 reported no finding.

### Checks

The last check stage is r1-check-2, logs in `docs/architecture/image-acquisition-step-6-7-quality-a/output/checks/r1-check-2-a1`.

| Check | Result | Detail |
|---|---|---|
| Q1 | PASS | 9 changed files since the run base, each in scope |
| Q2 | PASS | colcon build --packages-select venimapping_camera ended with exit 0 |
| Q3 | PASS | no new warning: 0 in the package files, 0 at the run base |
| Q4 | PASS | colcon test exit 0, test-result exit 0, Summary: 115 tests, 0 errors, 0 failures, 0 skipped, AcquisitionError, ImageFrame, Fanout, Adapter, Controller, ControllerStress results found: True; each target has its 109 baseline cases, and each passed |
| Q5 | PASS | each of the 109 required cases passed |
| Q6 | PASS | test_acquisition_controller passed 5 runs in a row; test_acquisition_controller_stress passed 5 runs in a row |
| Q7 | PASS | 79 frozen declarations match the baseline |
| Q9 | PASS | the 14 targets, their sources, their interface and private items, the installs, the exports, and the tests match the baseline |
| Q10 | PASS | each library has its labeled block and its install call, the labels, the install calls, and the ament_export_* lines match the run base, and test_acquisition_controller, test_acquisition_controller_stress are inside the if(BUILD_TESTING) of its block |
| Q11 | PASS | no file in scope adds a NOLINT, a pragma, or a disabled or skipped test |
| Q12 | PASS | no group has more comments than at the base of the round: production 67 lines and 792 words (base 116 and 1406) |
| Q13 | PASS | no group is more complex than at the base of the round: production 191 (base 208) |
| Q14 | PASS | the configure-time check ran (line 126: get_target_property(_acquisition_links venimapping_camera_acquisition LINK_LIBRARIES)); LINK_LIBRARIES of venimapping_camera_acquisition is venimapping_camera_gateway_api;venimapping_camera_frame_api; the 7 compile commands of venimapping_camera_acquisition have no ROS include path; src/venimapping_camera/test/installed_consumer configured and built in the s |
| Q15 | PASS | the tests run with ROS_DOMAIN_ID=42, ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST; no driver process before or after colcon test |
| Q16 | PASS | main 21.377 s; repeats [21.280 s, 21.377 s, 21.265 s, 21.268 s, 21.381 s] (all < 30.0 s) |
| Q17 | PASS | all 9 production files are at or below 500 lines: acquisition_controller.hpp 149, acquisition_controller.cpp 277, lease_link.hpp 88, lease_link.cpp 149, stream_session.hpp 142, stream_session.cpp 396, stream_start.cpp 228, stream_recovery.cpp 270, stream_session_helpers.hpp 53 |

### Repairs

| Stage | Account | Failed check | Result that started it |
|---|---|---|---|
| r1-fix-repair-1 | work | r1-check-1 | Q3: new compiler warnings (1): src/acquisition_support/stream_start.cpp:51 -Wmissing-field-initializers missing initializer for member ‘venimapping::camera::detail::StreamSession::StartFailure::error’; last passing check: baseline at ddd71c3e00a; round 1 started at e69bfad5f6a |

### Sanitizers

- test_acquisition_controller, test_acquisition_controller_stress: r1-sanitize-1 PASS. Each check passed
  - tsan: PASS. Each of the 81 required cases passed under ThreadSanitizer, with no report (info only: test_acquisition_controller 26.110 s, test_acquisition_controller_stress 13.522 s)
  - asan: PASS. Each of the 81 required cases passed under AddressSanitizer, with no report (info only: test_acquisition_controller 26.161 s, test_acquisition_controller_stress 13.534 s)
  - Q15: PASS. The tests run with ROS_DOMAIN_ID=42, ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST; no driver process before or after the sanitizer runs
- Time: r1-sanitize-1 attempt 1: 142 s.

### Files changed

```text
 .../venimapping_camera/acquisition_controller.hpp  |  11 +-
 .../src/acquisition_controller.cpp                 |  68 ++++-------
 .../src/acquisition_support/lease_link.cpp         |  10 +-
 .../src/acquisition_support/lease_link.hpp         |   7 +-
 .../src/acquisition_support/stream_recovery.cpp    | 127 ++++++---------------
 .../src/acquisition_support/stream_session.cpp     | 103 ++++++-----------
 .../src/acquisition_support/stream_session.hpp     |  41 +++----
 .../acquisition_support/stream_session_helpers.hpp |  19 ++-
 .../src/acquisition_support/stream_start.cpp       | 105 ++++++++---------
 9 files changed, 184 insertions(+), 307 deletions(-)
```

## Round 2

Planned accounts: audit codex, fix gemini, static fixes work. Used: audit codex, fix gemini, static fixes work.

### Findings

The audit on codex gave 37 findings.

| Category | Findings |
|---|---|
| comments | 10 |
| dead-code | 1 |
| duplication | 2 |
| reduction | 21 |
| regression | 3 |

The audit checked 37 fixes of earlier rounds. It found 34 that kept the behavior and 3 that changed it.

### Fixes

The defect stage was skipped. The round 2 audit has no defect findings.

The fix stage on gemini applied 37 findings and rejected 0.

| Stage | Applied | Expected code lines | Expected comment lines | Recorded code lines | Recorded comment lines |
|---|---|---|---|---|---|
| r2-defect | 0 | 0 | 0 | - | - |
| r2-fix | 37 | -37 | -12 | -37 | -12 |

Measured from the base of the round to r2-recheck-1: production code lines 1390 to 1353, comment lines 67 to 55.

### Static tools

- clang-tidy after the fixes: r2-tidy-1 PASS. Clang-tidy reported 1 findings: src/venimapping_camera/src/acquisition_support/stream_session.hpp:129 readability-redundant-member-init
- Include audit after the fixes: r2-includes-1 PASS. Include audit reported no findings
- Static fixes: r2-static on work, changed 1 files.
- clang-tidy gate: r2-tidy-gate-1 PASS. Clang-tidy reported no findings
- Include audit gate: r2-includes-gate-1 PASS. Include audit reported no findings

### Checks

The last check stage is r2-recheck-1, logs in `docs/architecture/image-acquisition-step-6-7-quality-a/output/checks/r2-recheck-1-a1`.

| Check | Result | Detail |
|---|---|---|
| Q1 | PASS | 9 changed files since the run base, each in scope |
| Q2 | PASS | colcon build --packages-select venimapping_camera ended with exit 0 |
| Q3 | PASS | no new warning: 0 in the package files, 0 at the run base |
| Q4 | PASS | colcon test exit 0, test-result exit 0, Summary: 115 tests, 0 errors, 0 failures, 0 skipped, AcquisitionError, ImageFrame, Fanout, Adapter, Controller, ControllerStress results found: True; each target has its 109 baseline cases, and each passed |
| Q5 | PASS | each of the 109 required cases passed |
| Q6 | PASS | test_acquisition_controller passed 5 runs in a row; test_acquisition_controller_stress passed 5 runs in a row |
| Q7 | PASS | 79 frozen declarations match the baseline |
| Q9 | PASS | the 14 targets, their sources, their interface and private items, the installs, the exports, and the tests match the baseline |
| Q10 | PASS | each library has its labeled block and its install call, the labels, the install calls, and the ament_export_* lines match the run base, and test_acquisition_controller, test_acquisition_controller_stress are inside the if(BUILD_TESTING) of its block |
| Q11 | PASS | no file in scope adds a NOLINT, a pragma, or a disabled or skipped test |
| Q12 | PASS | no group has more comments than at the base of the round: production 55 lines and 653 words (base 67 and 792) |
| Q13 | PASS | no group is more complex than at the base of the round: production 185 (base 191) |
| Q14 | PASS | the configure-time check ran (line 126: get_target_property(_acquisition_links venimapping_camera_acquisition LINK_LIBRARIES)); LINK_LIBRARIES of venimapping_camera_acquisition is venimapping_camera_gateway_api;venimapping_camera_frame_api; the 7 compile commands of venimapping_camera_acquisition have no ROS include path; src/venimapping_camera/test/installed_consumer configured and built in the s |
| Q15 | PASS | the tests run with ROS_DOMAIN_ID=42, ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST; no driver process before or after colcon test |
| Q16 | PASS | main 21.379 s; repeats [21.273 s, 21.272 s, 21.368 s, 21.378 s, 21.270 s] (all < 30.0 s) |
| Q17 | PASS | all 9 production files are at or below 500 lines: acquisition_controller.hpp 147, acquisition_controller.cpp 276, lease_link.hpp 88, lease_link.cpp 136, stream_session.hpp 141, stream_session.cpp 384, stream_start.cpp 226, stream_recovery.cpp 251, stream_session_helpers.hpp 51 |

### Repairs

No check failed, so no repair ran.

### Sanitizers

- test_acquisition_controller, test_acquisition_controller_stress: r2-sanitize-1 PASS. Each check passed
  - tsan: PASS. Each of the 81 required cases passed under ThreadSanitizer, with no report (info only: test_acquisition_controller 26.085 s, test_acquisition_controller_stress 13.272 s)
  - asan: PASS. Each of the 81 required cases passed under AddressSanitizer, with no report (info only: test_acquisition_controller 26.169 s, test_acquisition_controller_stress 13.640 s)
  - Q15: PASS. The tests run with ROS_DOMAIN_ID=42, ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST; no driver process before or after the sanitizer runs
- Time: r2-sanitize-1 attempt 1: 142 s.

### Files changed

```text
 .../venimapping_camera/acquisition_controller.hpp  |  6 +--
 .../src/acquisition_controller.cpp                 | 15 ++++---
 .../src/acquisition_support/lease_link.cpp         | 15 +------
 .../src/acquisition_support/lease_link.hpp         |  4 +-
 .../src/acquisition_support/stream_recovery.cpp    | 43 ++++++-------------
 .../src/acquisition_support/stream_session.cpp     | 48 ++++++++--------------
 .../src/acquisition_support/stream_session.hpp     |  5 +--
 .../acquisition_support/stream_session_helpers.hpp | 10 ++---
 .../src/acquisition_support/stream_start.cpp       | 22 +++++-----
 9 files changed, 58 insertions(+), 110 deletions(-)
```

## Size, comments, and complexity

### production

| Stage | Code lines | Comment lines | Comment words | Code tokens | Complexity |
|---|---|---|---|---|---|
| baseline | 1461 | 116 | 1406 | 9068 | 208 |
| r1-check-1 | 1390 | 67 | 792 | 8595 | 191 |
| r1-check-2 | 1390 | 67 | 792 | 8602 | 191 |
| r2-check-1 | 1353 | 55 | 653 | 8479 | 185 |
| r2-recheck-1 | 1353 | 55 | 653 | 8477 | 185 |

### Lines of each file

| Stage | `acquisition_controller.hpp` | `acquisition_controller.cpp` | `lease_link.cpp` | `lease_link.hpp` | `stream_recovery.cpp` | `stream_session.cpp` | `stream_session.hpp` | `stream_session_helpers.hpp` | `stream_start.cpp` |
|---|---|---|---|---|---|---|---|---|---|
| baseline | 152 | 297 | 149 | 91 | 325 | 435 | 155 | 38 | 233 |
| r1-check-1 | 149 | 277 | 149 | 88 | 270 | 396 | 142 | 53 | 228 |
| r1-check-2 | 149 | 277 | 149 | 88 | 270 | 396 | 142 | 53 | 228 |
| r2-check-1 | 147 | 276 | 136 | 88 | 251 | 384 | 141 | 51 | 226 |
| r2-recheck-1 | 147 | 276 | 136 | 88 | 251 | 384 | 141 | 51 | 226 |

## Run target

The target is at least 35% fewer comment lines in the files in scope, from the run base to the end. The files had 116 comment lines at the run base and have 55 after r2-recheck-1. That is 53% fewer. The run met the target.

The reference code has 0.020 comment lines per code line.

The five most complex functions at the run base:

- validate: 13, 37 lines (`acquisition_controller.cpp:50`)
- run_due_work: 13, 29 lines (`stream_session.cpp:103`)
- serve: 12, 23 lines (`stream_session.cpp:66`)
- take_fresh: 11, 25 lines (`acquisition_controller.cpp:98`)
- run_poll: 10, 25 lines (`stream_recovery.cpp:132`)

The five most complex functions at the end:

- serve: 12, 22 lines (`stream_session.cpp:71`)
- validate: 11, 37 lines (`acquisition_controller.cpp:52`)
- take_fresh: 9, 21 lines (`acquisition_controller.cpp:93`)
- finish_recovery_start: 8, 21 lines (`stream_recovery.cpp:192`)
- wait_for_match: 8, 15 lines (`stream_start.cpp:157`)

## Runtime summary

The `< 30.0 s` gate applies only to plain `test_acquisition_controller` runs. Other targets and sanitizer times are recorded for information only.

| Run | Target | Mode | Gtest time | Gated |
|---|---|---|---|---|
| main | `test_acquisition_controller` | plain | 21.379 s | yes (< 30.0 s) |
| repeat 1 | `test_acquisition_controller` | plain | 21.273 s | yes (< 30.0 s) |
| repeat 2 | `test_acquisition_controller` | plain | 21.272 s | yes (< 30.0 s) |
| repeat 3 | `test_acquisition_controller` | plain | 21.368 s | yes (< 30.0 s) |
| repeat 4 | `test_acquisition_controller` | plain | 21.378 s | yes (< 30.0 s) |
| repeat 5 | `test_acquisition_controller` | plain | 21.270 s | yes (< 30.0 s) |
| main | `test_acquisition_controller_stress` | plain | 11.597 s | no (info only) |
| sanitize | `test_acquisition_controller` | ThreadSanitizer | 26.085 s | no (info only) |
| sanitize | `test_acquisition_controller_stress` | ThreadSanitizer | 13.272 s | no (info only) |
| sanitize | `test_acquisition_controller` | AddressSanitizer | 26.169 s | no (info only) |
| sanitize | `test_acquisition_controller_stress` | AddressSanitizer | 13.640 s | no (info only) |

## Deferred findings

No audit deferred a finding.

## Removed private build items

The run removed no private build item.

## Final state

Total diff stat of `src/` from the run base `e69bfad5f6a`:

```text
 .../venimapping_camera/acquisition_controller.hpp  |  13 +-
 .../src/acquisition_controller.cpp                 |  77 ++++-------
 .../src/acquisition_support/lease_link.cpp         |  25 +---
 .../src/acquisition_support/lease_link.hpp         |  11 +-
 .../src/acquisition_support/stream_recovery.cpp    | 150 ++++++---------------
 .../src/acquisition_support/stream_session.cpp     | 145 +++++++-------------
 .../src/acquisition_support/stream_session.hpp     |  42 ++----
 .../acquisition_support/stream_session_helpers.hpp |  19 ++-
 .../src/acquisition_support/stream_start.cpp       | 103 +++++++-------
 9 files changed, 205 insertions(+), 380 deletions(-)
```

The final state of each check:

The last check stage is r2-recheck-1, logs in `docs/architecture/image-acquisition-step-6-7-quality-a/output/checks/r2-recheck-1-a1`.

| Check | Result | Detail |
|---|---|---|
| Q1 | PASS | 9 changed files since the run base, each in scope |
| Q2 | PASS | colcon build --packages-select venimapping_camera ended with exit 0 |
| Q3 | PASS | no new warning: 0 in the package files, 0 at the run base |
| Q4 | PASS | colcon test exit 0, test-result exit 0, Summary: 115 tests, 0 errors, 0 failures, 0 skipped, AcquisitionError, ImageFrame, Fanout, Adapter, Controller, ControllerStress results found: True; each target has its 109 baseline cases, and each passed |
| Q5 | PASS | each of the 109 required cases passed |
| Q6 | PASS | test_acquisition_controller passed 5 runs in a row; test_acquisition_controller_stress passed 5 runs in a row |
| Q7 | PASS | 79 frozen declarations match the baseline |
| Q9 | PASS | the 14 targets, their sources, their interface and private items, the installs, the exports, and the tests match the baseline |
| Q10 | PASS | each library has its labeled block and its install call, the labels, the install calls, and the ament_export_* lines match the run base, and test_acquisition_controller, test_acquisition_controller_stress are inside the if(BUILD_TESTING) of its block |
| Q11 | PASS | no file in scope adds a NOLINT, a pragma, or a disabled or skipped test |
| Q12 | PASS | no group has more comments than at the base of the round: production 55 lines and 653 words (base 67 and 792) |
| Q13 | PASS | no group is more complex than at the base of the round: production 185 (base 191) |
| Q14 | PASS | the configure-time check ran (line 126: get_target_property(_acquisition_links venimapping_camera_acquisition LINK_LIBRARIES)); LINK_LIBRARIES of venimapping_camera_acquisition is venimapping_camera_gateway_api;venimapping_camera_frame_api; the 7 compile commands of venimapping_camera_acquisition have no ROS include path; src/venimapping_camera/test/installed_consumer configured and built in the s |
| Q15 | PASS | the tests run with ROS_DOMAIN_ID=42, ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST; no driver process before or after colcon test |
| Q16 | PASS | main 21.379 s; repeats [21.273 s, 21.272 s, 21.368 s, 21.378 s, 21.270 s] (all < 30.0 s) |
| Q17 | PASS | all 9 production files are at or below 500 lines: acquisition_controller.hpp 147, acquisition_controller.cpp 276, lease_link.hpp 88, lease_link.cpp 136, stream_session.hpp 141, stream_session.cpp 384, stream_start.cpp 226, stream_recovery.cpp 251, stream_session_helpers.hpp 51 |

- clang-tidy: r2-tidy-gate-1 PASS. Clang-tidy reported no findings
- Include audit: r2-includes-gate-1 PASS. Include audit reported no findings
- Sanitizers: r2-sanitize-1 PASS. Each check passed
  - tsan: PASS. Each of the 81 required cases passed under ThreadSanitizer, with no report (info only: test_acquisition_controller 26.085 s, test_acquisition_controller_stress 13.272 s)
  - asan: PASS. Each of the 81 required cases passed under AddressSanitizer, with no report (info only: test_acquisition_controller 26.169 s, test_acquisition_controller_stress 13.640 s)
  - Q15: PASS. The tests run with ROS_DOMAIN_ID=42, ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST; no driver process before or after the sanitizer runs

Repair rounds used: r1-fix 1.
