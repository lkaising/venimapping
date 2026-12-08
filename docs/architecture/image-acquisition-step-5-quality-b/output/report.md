# Step 5 quality (Pass B: fakes and tests) report

The runner writes this file from the stage results and the agent records. Each check has a fixed pass rule in `docs/architecture/image-acquisition-step-5-quality-b/` and `docs/architecture/image-acquisition-harness/`. The findings and the fix records of each round are in `docs/architecture/image-acquisition-step-5-quality-b/output/r<n>/`.

- Written: 2026-12-08T07:29:43-05:00
- Run base commit: `fc18d9ae661`
- Baseline: PASS, logs in `docs/architecture/image-acquisition-step-5-quality-b/output/baseline/baseline-a1`

## Round 1

Planned accounts: audit codex, fix personal, static fixes work. Used: audit codex, fix personal, static fixes work.

### Findings

The audit on codex gave 60 findings.

| Category | Findings |
|---|---|
| best-practice | 1 |
| comments | 11 |
| defect | 9 |
| duplication | 9 |
| logic | 1 |
| naming | 1 |
| readability | 9 |
| reduction | 17 |
| structure | 1 |
| types | 1 |

### Fixes

The defect stage on personal applied 9 findings and rejected 0.

The fix stage on personal applied 51 findings and rejected 0.

| Stage | Applied | Expected code lines | Expected comment lines | Recorded code lines | Recorded comment lines |
|---|---|---|---|---|---|
| r1-defect | 9 | 14 | 0 | 14 | 0 |
| r1-fix | 51 | -61 | -182 | -39 | -182 |

Measured from the base of the round to r1-recheck-1: fakes code lines 1095 to 1083, comment lines 94 to 27; tests code lines 2060 to 2046, comment lines 175 to 60.

### Static tools

- clang-tidy after the fixes: r1-tidy-1 PASS. Clang-tidy reported 1 findings: src/venimapping_camera/test/acquisition_controller_stress_test.cpp:938 readability-math-missing-parentheses
- Include audit after the fixes: r1-includes-1 PASS. Include audit reported no findings
- Static fixes: r1-static on work, changed 1 files.
- clang-tidy gate: r1-tidy-gate-1 PASS. Clang-tidy reported no findings
- Include audit gate: r1-includes-gate-1 PASS. Include audit reported no findings

### Checks

The last check stage is r1-recheck-1, logs in `docs/architecture/image-acquisition-step-5-quality-b/output/checks/r1-recheck-1-a1`.

| Check | Result | Detail |
|---|---|---|
| Q1 | PASS | 11 changed files since the run base, each in scope |
| Q2 | PASS | colcon build --packages-select venimapping_camera ended with exit 0 |
| Q3 | PASS | no new warning: 0 in the package files, 0 at the run base |
| Q4 | PASS | colcon test exit 0, test-result exit 0, Summary: 86 tests, 0 errors, 0 failures, 0 skipped, AcquisitionError, ImageFrame, Fanout, Adapter, Controller, ControllerStress results found: True; each target has its 80 baseline cases, and each passed |
| Q5 | PASS | each of the 80 required cases passed |
| Q6 | PASS | test_acquisition_controller passed 5 runs in a row; test_acquisition_controller_stress passed 5 runs in a row |
| Q7 | PASS | 134 frozen declarations match the baseline |
| Q8 | PASS | the 13 frozen constants keep their types and values, and the 52 cases have 533 EXPECT_ and ASSERT_ calls, none fewer than at the run base |
| Q11 | PASS | no file in scope adds a NOLINT, a pragma, or a disabled or skipped test |
| Q12 | PASS | no group has more comments than at the base of the round: fakes 27 lines and 316 words (base 94 and 999), tests 60 lines and 670 words (base 175 and 1954) |
| Q13 | PASS | no group is more complex than at the base of the round: fakes 78 (base 87), tests 156 (base 206) |
| Q14 | PASS | src/venimapping_camera/test/installed_consumer configured and built in the scratch folder consumer/ of the run folder with no undefined symbol; src/venimapping_camera/probes/camera_gateway_probe.cpp unchanged since the run base; install/venimapping_camera/lib/venimapping_camera/camera_gateway_probe exists |
| Q15 | PASS | the tests run with ROS_DOMAIN_ID=42, ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST; no driver process before or after colcon test |

### Repairs

No check failed, so no repair ran.

### Sanitizers

- test_acquisition_controller, test_acquisition_controller_stress: r1-sanitize-1 PASS. Each check passed
  - tsan: PASS. Each of the 52 required cases passed under ThreadSanitizer, with no report
  - asan: PASS. Each of the 52 required cases passed under AddressSanitizer, with no report
  - Q15: PASS. The tests run with ROS_DOMAIN_ID=42, ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST; no driver process before or after the sanitizer runs
- Time: r1-sanitize-1 attempt 1: 95 s.

### Files changed

```text
 .../test/acquisition_controller_stress_test.cpp    | 376 ++++++++-------------
 .../test/controller_leases_deadlines_test.cpp      |  24 +-
 .../test/controller_lifecycle_test.cpp             | 149 ++++----
 .../test/controller_recovery_test.cpp              |  15 +-
 .../test/controller_start_sequence_test.cpp        |  11 +-
 .../test/controller_test_support.cpp               |  97 +++---
 .../test/controller_test_support.hpp               |  47 +--
 .../test/fakes/fake_camera_gateway.cpp             |  76 ++---
 .../test/fakes/fake_camera_gateway.hpp             | 154 ++++-----
 .../test/fakes/fake_frame_source.cpp               |  60 ++--
 .../test/fakes/fake_frame_source.hpp               |  13 +-
 11 files changed, 397 insertions(+), 625 deletions(-)
```

## Round 2

Planned accounts: audit gemini, fix codex, static fixes personal. Used: audit gemini, fix codex, static fixes personal.

### Findings

The audit on gemini gave 16 findings.

| Category | Findings |
|---|---|
| comments | 5 |
| dead-code | 1 |
| reduction | 10 |

The audit checked 60 fixes of earlier rounds. It found 60 that kept the behavior and 0 that changed it.

### Fixes

The defect stage was skipped. The round 2 audit has no defect findings.

The fix stage on codex applied 16 findings and rejected 0.

| Stage | Applied | Expected code lines | Expected comment lines | Recorded code lines | Recorded comment lines |
|---|---|---|---|---|---|
| r2-defect | 0 | 0 | 0 | - | - |
| r2-fix | 16 | -37 | -12 | -37 | -12 |

Measured from the base of the round to r2-recheck-1: fakes code lines 1083 to 1074, comment lines 27 to 24; tests code lines 2046 to 2034, comment lines 60 to 51.

### Static tools

- clang-tidy after the fixes: r2-tidy-1 PASS. Clang-tidy reported 9 findings: src/venimapping_camera/test/acquisition_controller_stress_test.cpp:869 modernize-use-designated-initializers; src/venimapping_camera/test/acquisition_controller_stress_test.cpp:870 modernize-use-designated-initializers; src/venimapping_camera/test/acquisition_controller_stress_test.cpp:871 modernize-use-designated-initializers; src/venimapping_camera/test/acquisitio
- Include audit after the fixes: r2-includes-1 PASS. Include audit reported no findings
- Static fixes: r2-static on personal, changed 1 files.
- clang-tidy gate: r2-tidy-gate-1 PASS. Clang-tidy reported no findings
- Include audit gate: r2-includes-gate-1 PASS. Include audit reported no findings

### Checks

The last check stage is r2-recheck-1, logs in `docs/architecture/image-acquisition-step-5-quality-b/output/checks/r2-recheck-1-a1`.

| Check | Result | Detail |
|---|---|---|
| Q1 | PASS | 11 changed files since the run base, each in scope |
| Q2 | PASS | colcon build --packages-select venimapping_camera ended with exit 0 |
| Q3 | PASS | no new warning: 0 in the package files, 0 at the run base |
| Q4 | PASS | colcon test exit 0, test-result exit 0, Summary: 86 tests, 0 errors, 0 failures, 0 skipped, AcquisitionError, ImageFrame, Fanout, Adapter, Controller, ControllerStress results found: True; each target has its 80 baseline cases, and each passed |
| Q5 | PASS | each of the 80 required cases passed |
| Q6 | PASS | test_acquisition_controller passed 5 runs in a row; test_acquisition_controller_stress passed 5 runs in a row |
| Q7 | PASS | 134 frozen declarations match the baseline |
| Q8 | PASS | the 13 frozen constants keep their types and values, and the 52 cases have 534 EXPECT_ and ASSERT_ calls, none fewer than at the run base |
| Q11 | PASS | no file in scope adds a NOLINT, a pragma, or a disabled or skipped test |
| Q12 | PASS | no group has more comments than at the base of the round: fakes 24 lines and 253 words (base 27 and 316), tests 51 lines and 600 words (base 60 and 670) |
| Q13 | PASS | no group is more complex than at the base of the round: fakes 78 (base 78), tests 146 (base 156) |
| Q14 | PASS | src/venimapping_camera/test/installed_consumer configured and built in the scratch folder consumer/ of the run folder with no undefined symbol; src/venimapping_camera/probes/camera_gateway_probe.cpp unchanged since the run base; install/venimapping_camera/lib/venimapping_camera/camera_gateway_probe exists |
| Q15 | PASS | the tests run with ROS_DOMAIN_ID=42, ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST; no driver process before or after colcon test |

### Repairs

| Stage | Account | Failed check | Result that started it |
|---|---|---|---|
| r2-fix-repair-1 | codex | r2-check-1 | Q8: ControllerStress.TakeCloseConcurrent has 14 EXPECT_ and ASSERT_ calls, not 19; last passing check: r1-sanitize-1 at 50713034e56; round 2 started at 50713034e56 |

### Sanitizers

- test_acquisition_controller, test_acquisition_controller_stress: r2-sanitize-1 PASS. Each check passed
  - tsan: PASS. Each of the 52 required cases passed under ThreadSanitizer, with no report
  - asan: PASS. Each of the 52 required cases passed under AddressSanitizer, with no report
  - Q15: PASS. The tests run with ROS_DOMAIN_ID=42, ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST; no driver process before or after the sanitizer runs
- Time: r2-sanitize-1 attempt 1: 96 s.

### Files changed

```text
 .../test/acquisition_controller_stress_test.cpp    | 127 +++++++++++----------
 .../test/controller_leases_deadlines_test.cpp      |   1 -
 .../test/controller_lifecycle_test.cpp             |  33 ++----
 .../test/controller_test_support.cpp               |  19 +--
 .../test/controller_test_support.hpp               |  12 +-
 .../test/fakes/fake_camera_gateway.cpp             |   9 +-
 .../test/fakes/fake_camera_gateway.hpp             |   8 +-
 .../test/fakes/fake_frame_source.cpp               |   8 +-
 8 files changed, 91 insertions(+), 126 deletions(-)
```

## Size, comments, and complexity

### fakes

| Stage | Code lines | Comment lines | Comment words | Code tokens | Complexity |
|---|---|---|---|---|---|
| baseline | 1095 | 94 | 999 | 8071 | 87 |
| r1-defect-verify-1 | 1099 | 94 | 999 | 8120 | 87 |
| r1-check-1 | 1083 | 27 | 316 | 8003 | 78 |
| r1-recheck-1 | 1083 | 27 | 316 | 8003 | 78 |
| r2-check-1 | 1074 | 24 | 253 | 7964 | 78 |
| r2-check-2 | 1074 | 24 | 253 | 7964 | 78 |
| r2-recheck-1 | 1074 | 24 | 253 | 7964 | 78 |

### tests

| Stage | Code lines | Comment lines | Comment words | Code tokens | Complexity |
|---|---|---|---|---|---|
| baseline | 2060 | 175 | 1954 | 18012 | 206 |
| r1-defect-verify-1 | 2070 | 175 | 1954 | 18179 | 204 |
| r1-check-1 | 2046 | 60 | 670 | 17665 | 156 |
| r1-recheck-1 | 2046 | 60 | 670 | 17667 | 156 |
| r2-check-1 | 2018 | 51 | 600 | 17555 | 146 |
| r2-check-2 | 2016 | 51 | 600 | 17537 | 146 |
| r2-recheck-1 | 2034 | 51 | 600 | 17618 | 146 |

### Lines of each file

| Stage | `acquisition_controller_stress_test.cpp` | `controller_leases_deadlines_test.cpp` | `controller_lifecycle_test.cpp` | `controller_recovery_test.cpp` | `controller_start_sequence_test.cpp` | `controller_test_support.cpp` | `controller_test_support.hpp` | `fake_camera_gateway.cpp` | `fake_camera_gateway.hpp` | `fake_frame_source.cpp` | `fake_frame_source.hpp` |
|---|---|---|---|---|---|---|---|---|---|---|---|
| baseline | 1082 | 149 | 530 | 124 | 255 | 257 | 199 | 553 | 436 | 300 | 79 |
| r1-defect-verify-1 | 1090 | 149 | 531 | 124 | 255 | 257 | 201 | 553 | 436 | 304 | 79 |
| r1-check-1 | 996 | 141 | 521 | 115 | 250 | 246 | 184 | 515 | 402 | 294 | 72 |
| r1-recheck-1 | 996 | 141 | 521 | 115 | 250 | 246 | 184 | 515 | 402 | 294 | 72 |
| r2-check-1 | 979 | 140 | 512 | 115 | 250 | 238 | 182 | 510 | 398 | 290 | 72 |
| r2-check-2 | 979 | 140 | 512 | 115 | 250 | 231 | 186 | 510 | 398 | 290 | 72 |
| r2-recheck-1 | 997 | 140 | 512 | 115 | 250 | 231 | 186 | 510 | 398 | 290 | 72 |

## Run target

The target is at least 35% fewer comment lines in the files in scope, from the run base to the end. The files had 269 comment lines at the run base and have 75 after r2-recheck-1. That is 72% fewer. The run met the target.

The reference code has 0.020 comment lines per code line.

The five most complex functions at the run base:

- churn_feeds: 36, 65 lines (`acquisition_controller_stress_test.cpp:864`)
- ControllerStress.CloseVsOpenRace: 17, 49 lines (`acquisition_controller_stress_test.cpp:464`)
- run_take_close_concurrent: 12, 57 lines (`acquisition_controller_stress_test.cpp:47`)
- run_cold_start_failure: 11, 42 lines (`acquisition_controller_stress_test.cpp:741`)
- stream_call: 11, 31 lines (`fake_camera_gateway.cpp:333`)

The five most complex functions at the end:

- churn_feeds: 21, 41 lines (`acquisition_controller_stress_test.cpp:805`)
- run_take_close_concurrent: 12, 56 lines (`acquisition_controller_stress_test.cpp:55`)
- run_cold_start_failure: 11, 39 lines (`acquisition_controller_stress_test.cpp:670`)
- ControllerStress.CloseVsOpenRace: 10, 42 lines (`acquisition_controller_stress_test.cpp:437`)
- stream_call: 9, 25 lines (`fake_camera_gateway.cpp:306`)

## Deferred findings

No audit deferred a finding.

## Final state

Total diff stat of `src/` from the run base `fc18d9ae661`:

```text
 .../test/acquisition_controller_stress_test.cpp    | 477 +++++++++------------
 .../test/controller_leases_deadlines_test.cpp      |  23 +-
 .../test/controller_lifecycle_test.cpp             | 140 +++---
 .../test/controller_recovery_test.cpp              |  15 +-
 .../test/controller_start_sequence_test.cpp        |  11 +-
 .../test/controller_test_support.cpp               | 100 ++---
 .../test/controller_test_support.hpp               |  55 +--
 .../test/fakes/fake_camera_gateway.cpp             |  85 +---
 .../test/fakes/fake_camera_gateway.hpp             | 162 +++----
 .../test/fakes/fake_frame_source.cpp               |  64 ++-
 .../test/fakes/fake_frame_source.hpp               |  13 +-
 11 files changed, 441 insertions(+), 704 deletions(-)
```

The final state of each check:

The last check stage is r2-recheck-1, logs in `docs/architecture/image-acquisition-step-5-quality-b/output/checks/r2-recheck-1-a1`.

| Check | Result | Detail |
|---|---|---|
| Q1 | PASS | 11 changed files since the run base, each in scope |
| Q2 | PASS | colcon build --packages-select venimapping_camera ended with exit 0 |
| Q3 | PASS | no new warning: 0 in the package files, 0 at the run base |
| Q4 | PASS | colcon test exit 0, test-result exit 0, Summary: 86 tests, 0 errors, 0 failures, 0 skipped, AcquisitionError, ImageFrame, Fanout, Adapter, Controller, ControllerStress results found: True; each target has its 80 baseline cases, and each passed |
| Q5 | PASS | each of the 80 required cases passed |
| Q6 | PASS | test_acquisition_controller passed 5 runs in a row; test_acquisition_controller_stress passed 5 runs in a row |
| Q7 | PASS | 134 frozen declarations match the baseline |
| Q8 | PASS | the 13 frozen constants keep their types and values, and the 52 cases have 534 EXPECT_ and ASSERT_ calls, none fewer than at the run base |
| Q11 | PASS | no file in scope adds a NOLINT, a pragma, or a disabled or skipped test |
| Q12 | PASS | no group has more comments than at the base of the round: fakes 24 lines and 253 words (base 27 and 316), tests 51 lines and 600 words (base 60 and 670) |
| Q13 | PASS | no group is more complex than at the base of the round: fakes 78 (base 78), tests 146 (base 156) |
| Q14 | PASS | src/venimapping_camera/test/installed_consumer configured and built in the scratch folder consumer/ of the run folder with no undefined symbol; src/venimapping_camera/probes/camera_gateway_probe.cpp unchanged since the run base; install/venimapping_camera/lib/venimapping_camera/camera_gateway_probe exists |
| Q15 | PASS | the tests run with ROS_DOMAIN_ID=42, ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST; no driver process before or after colcon test |

- clang-tidy: r2-tidy-gate-1 PASS. Clang-tidy reported no findings
- Include audit: r2-includes-gate-1 PASS. Include audit reported no findings
- Sanitizers: r2-sanitize-1 PASS. Each check passed
  - tsan: PASS. Each of the 52 required cases passed under ThreadSanitizer, with no report
  - asan: PASS. Each of the 52 required cases passed under AddressSanitizer, with no report
  - Q15: PASS. The tests run with ROS_DOMAIN_ID=42, ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST; no driver process before or after the sanitizer runs

Repair rounds used: r2-fix 1.
