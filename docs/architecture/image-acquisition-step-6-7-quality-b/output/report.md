# Step 6-7 quality (Pass B: tests) report

The runner writes this file from the stage results and the agent records. Each check has a fixed pass rule in `docs/architecture/image-acquisition-step-6-7-quality-b/` and `docs/architecture/image-acquisition-harness/`. The findings and the fix records of each round are in `docs/architecture/image-acquisition-step-6-7-quality-b/output/r<n>/`.

- Written: 2026-12-12T04:56:23-05:00
- Run base commit: `8e35975ab3d`
- Baseline: PASS, logs in `docs/architecture/image-acquisition-step-6-7-quality-b/output/baseline/baseline-a1`

## Round 1

Planned accounts: audit codex, fix personal, static fixes work. Used: audit codex, fix personal, static fixes work.

### Findings

The audit on codex gave 112 findings.

| Category | Findings |
|---|---|
| best-practice | 3 |
| comments | 52 |
| dead-code | 1 |
| defect | 7 |
| duplication | 13 |
| logic | 2 |
| naming | 7 |
| readability | 1 |
| reduction | 19 |
| structure | 4 |
| types | 3 |

### Fixes

The defect stage on personal applied 7 findings and rejected 0.

The fix stage on personal applied 103 findings and rejected 2.

| Finding | File | Category | Reason for the rejection |
|---|---|---|---|
| r1-35 | src/venimapping_camera/test/controller_recovery_test.cpp | types | A Feed& feed_ data member triggers cppcoreguidelines-avoid-const-or-ref-data-members. The root .clang-tidy enables cppcoreguidelines-* and the rules forbid NOLINT, so the change adds a clang-tidy warning. The guard keeps its raw pointer. |
| r1-86 | src/venimapping_camera/test/acquisition_controller_stress_test.cpp | reduction | The table builds under GCC -Wextra only because every row names .feature, as StallPoint does with .after = {}. Omitting it needs std::string feature{}. readability-redundant-member-init in clang-tidy 18 and later flags that redundant in-class initializer, and NOLINT is forbidden. |

| Stage | Applied | Expected code lines | Expected comment lines | Recorded code lines | Recorded comment lines |
|---|---|---|---|---|---|
| r1-defect | 7 | 10 | 0 | 9 | 0 |
| r1-fix | 103 | -33 | -126 | -29 | -126 |

Measured from the base of the round to r1-recheck-1: tests code lines 3184 to 3162, comment lines 204 to 78.

### Static tools

- clang-tidy after the fixes: r1-tidy-1 PASS. Clang-tidy reported 2 findings: src/venimapping_camera/test/controller_lifecycle_test.cpp:22 misc-redundant-expression; src/venimapping_camera/test/acquisition_controller_stress_test.cpp:830 readability-math-missing-parentheses
- Include audit after the fixes: r1-includes-1 PASS. Include audit reported no findings
- Static fixes: r1-static on work, changed 2 files.
- clang-tidy gate: r1-tidy-gate-1 PASS. Clang-tidy reported no findings
- Include audit gate: r1-includes-gate-1 PASS. Include audit reported no findings

### Checks

The last check stage is r1-recheck-1, logs in `docs/architecture/image-acquisition-step-6-7-quality-b/output/checks/r1-recheck-1-a1`.

| Check | Result | Detail |
|---|---|---|
| Q1 | PASS | 6 changed files since the run base, each in scope |
| Q2 | PASS | colcon build --packages-select venimapping_camera ended with exit 0 |
| Q3 | PASS | no new warning: 0 in the package files, 0 at the run base |
| Q4 | PASS | colcon test exit 0, test-result exit 0, Summary: 115 tests, 0 errors, 0 failures, 0 skipped, AcquisitionError, ImageFrame, Fanout, Adapter, Controller, ControllerStress results found: True; each target has its 109 baseline cases, and each passed |
| Q5 | PASS | each of the 109 required cases passed |
| Q6 | PASS | test_acquisition_controller passed 5 runs in a row; test_acquisition_controller_stress passed 5 runs in a row |
| Q7 | PASS | 213 frozen declarations match the baseline |
| Q8 | PASS | the 41 frozen constants keep their types and values, and the 81 cases have 1015 EXPECT_ and ASSERT_ calls, none fewer than at the run base |
| Q11 | PASS | no file in scope adds a NOLINT, a pragma, or a disabled or skipped test |
| Q12 | PASS | no group has more comments than at the base of the round: tests 78 lines and 980 words (base 204 and 2529) |
| Q13 | PASS | no group is more complex than at the base of the round: tests 174 (base 220) |
| Q14 | PASS | src/venimapping_camera/test/installed_consumer configured and built in the scratch folder consumer/ of the run folder with no undefined symbol; src/venimapping_camera/probes/camera_gateway_probe.cpp unchanged since the run base; install/venimapping_camera/lib/venimapping_camera/camera_gateway_probe exists |
| Q15 | PASS | the tests run with ROS_DOMAIN_ID=42, ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST; no driver process before or after colcon test |
| Q16 | PASS | main 21.268 s; repeats [21.380 s, 21.384 s, 21.395 s, 21.368 s, 21.365 s] (all < 30.0 s) |

### Repairs

No check failed, so no repair ran.

### Sanitizers

- test_acquisition_controller, test_acquisition_controller_stress: r1-sanitize-1 PASS. Each check passed
  - tsan: PASS. Each of the 81 required cases passed under ThreadSanitizer, with no report (info only: test_acquisition_controller 26.078 s, test_acquisition_controller_stress 13.152 s)
  - asan: PASS. Each of the 81 required cases passed under AddressSanitizer, with no report (info only: test_acquisition_controller 26.157 s, test_acquisition_controller_stress 13.555 s)
  - Q15: PASS. The tests run with ROS_DOMAIN_ID=42, ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST; no driver process before or after the sanitizer runs
- Time: r1-sanitize-1 attempt 1: 142 s.

### Files changed

```text
 .../test/acquisition_controller_stress_test.cpp    | 436 +++++++++------------
 .../test/controller_leases_deadlines_test.cpp      | 103 ++---
 .../test/controller_lifecycle_test.cpp             |  78 ++--
 .../test/controller_recovery_test.cpp              | 137 +++----
 .../test/controller_test_support.cpp               | 117 +++---
 .../test/controller_test_support.hpp               |  88 ++---
 6 files changed, 407 insertions(+), 552 deletions(-)
```

## Round 2

Planned accounts: audit gemini, fix codex, static fixes personal. Used: audit gemini, fix codex, static fixes personal.

### Findings

The audit on gemini gave 27 findings.

| Category | Findings |
|---|---|
| comments | 2 |
| naming | 3 |
| reduction | 22 |

The audit checked 110 fixes of earlier rounds. It found 110 that kept the behavior and 0 that changed it.

### Fixes

The defect stage was skipped. The round 2 audit has no defect findings.

The fix stage on codex applied 26 findings and rejected 1.

| Finding | File | Category | Reason for the rejection |
|---|---|---|---|
| r2-4 | src/venimapping_camera/test/controller_test_support.hpp | reduction | Section 11, lines 1663 to 1671, specifies `WorkerExitMark::arm` in `test/controller_test_support.hpp`. Section 12, line 2144, also places the class in shared support. A local free function would remove that interface. |

| Stage | Applied | Expected code lines | Expected comment lines | Recorded code lines | Recorded comment lines |
|---|---|---|---|---|---|
| r2-defect | 0 | 0 | 0 | - | - |
| r2-fix | 26 | -62 | -2 | -62 | -2 |

Measured from the base of the round to r2-recheck-1: tests code lines 3162 to 3095, comment lines 78 to 76.

### Static tools

- clang-tidy after the fixes: r2-tidy-1 PASS. Clang-tidy reported 13 findings: src/venimapping_camera/test/acquisition_controller_stress_test.cpp:953 modernize-use-designated-initializers; src/venimapping_camera/test/acquisition_controller_stress_test.cpp:954 modernize-use-designated-initializers; src/venimapping_camera/test/acquisition_controller_stress_test.cpp:955 modernize-use-designated-initializers; src/venimapping_camera/test/acquisiti
- Include audit after the fixes: r2-includes-1 PASS. Include audit reported no findings
- Static fixes: r2-static on personal, changed 1 files.
- clang-tidy gate: r2-tidy-gate-1 PASS. Clang-tidy reported no findings
- Include audit gate: r2-includes-gate-1 PASS. Include audit reported no findings

### Checks

The last check stage is r2-recheck-1, logs in `docs/architecture/image-acquisition-step-6-7-quality-b/output/checks/r2-recheck-1-a1`.

| Check | Result | Detail |
|---|---|---|
| Q1 | PASS | 6 changed files since the run base, each in scope |
| Q2 | PASS | colcon build --packages-select venimapping_camera ended with exit 0 |
| Q3 | PASS | no new warning: 0 in the package files, 0 at the run base |
| Q4 | PASS | colcon test exit 0, test-result exit 0, Summary: 115 tests, 0 errors, 0 failures, 0 skipped, AcquisitionError, ImageFrame, Fanout, Adapter, Controller, ControllerStress results found: True; each target has its 109 baseline cases, and each passed |
| Q5 | PASS | each of the 109 required cases passed |
| Q6 | PASS | test_acquisition_controller passed 5 runs in a row; test_acquisition_controller_stress passed 5 runs in a row |
| Q7 | PASS | 213 frozen declarations match the baseline |
| Q8 | PASS | the 41 frozen constants keep their types and values, and the 81 cases have 1015 EXPECT_ and ASSERT_ calls, none fewer than at the run base |
| Q11 | PASS | no file in scope adds a NOLINT, a pragma, or a disabled or skipped test |
| Q12 | PASS | no group has more comments than at the base of the round: tests 76 lines and 960 words (base 78 and 980) |
| Q13 | PASS | no group is more complex than at the base of the round: tests 172 (base 174) |
| Q14 | PASS | src/venimapping_camera/test/installed_consumer configured and built in the scratch folder consumer/ of the run folder with no undefined symbol; src/venimapping_camera/probes/camera_gateway_probe.cpp unchanged since the run base; install/venimapping_camera/lib/venimapping_camera/camera_gateway_probe exists |
| Q15 | PASS | the tests run with ROS_DOMAIN_ID=42, ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST; no driver process before or after colcon test |
| Q16 | PASS | main 21.271 s; repeats [21.277 s, 21.277 s, 21.271 s, 21.384 s, 21.381 s] (all < 30.0 s) |

### Repairs

No check failed, so no repair ran.

### Sanitizers

- test_acquisition_controller, test_acquisition_controller_stress: r2-sanitize-1 PASS. Each check passed
  - tsan: PASS. Each of the 81 required cases passed under ThreadSanitizer, with no report (info only: test_acquisition_controller 26.077 s, test_acquisition_controller_stress 13.478 s)
  - asan: PASS. Each of the 81 required cases passed under AddressSanitizer, with no report (info only: test_acquisition_controller 26.155 s, test_acquisition_controller_stress 13.538 s)
  - Q15: PASS. The tests run with ROS_DOMAIN_ID=42, ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST; no driver process before or after the sanitizer runs
- Time: r2-sanitize-1 attempt 1: 142 s.

### Files changed

```text
 .../test/acquisition_controller_stress_test.cpp    | 96 +++++++---------------
 .../test/controller_leases_deadlines_test.cpp      | 37 +++------
 .../test/controller_lifecycle_test.cpp             |  4 +-
 .../test/controller_recovery_test.cpp              | 19 ++---
 .../test/controller_test_support.cpp               | 32 +++-----
 .../test/controller_test_support.hpp               | 19 ++---
 6 files changed, 69 insertions(+), 138 deletions(-)
```

## Size, comments, and complexity

### tests

| Stage | Code lines | Comment lines | Comment words | Code tokens | Complexity |
|---|---|---|---|---|---|
| baseline | 3184 | 204 | 2529 | 29067 | 220 |
| r1-defect-verify-1 | 3193 | 204 | 2529 | 29086 | 221 |
| r1-check-1 | 3165 | 78 | 980 | 28137 | 174 |
| r1-recheck-1 | 3162 | 78 | 980 | 28119 | 174 |
| r2-check-1 | 3100 | 76 | 960 | 27885 | 172 |
| r2-recheck-1 | 3095 | 76 | 960 | 27880 | 172 |

### Lines of each file

| Stage | `acquisition_controller_stress_test.cpp` | `controller_leases_deadlines_test.cpp` | `controller_lifecycle_test.cpp` | `controller_recovery_test.cpp` | `controller_test_support.cpp` | `controller_test_support.hpp` |
|---|---|---|---|---|---|---|
| baseline | 1575 | 444 | 565 | 730 | 306 | 234 |
| r1-defect-verify-1 | 1581 | 444 | 565 | 730 | 308 | 235 |
| r1-check-1 | 1531 | 423 | 542 | 689 | 295 | 232 |
| r1-recheck-1 | 1531 | 423 | 539 | 689 | 295 | 232 |
| r2-check-1 | 1496 | 412 | 539 | 684 | 287 | 227 |
| r2-recheck-1 | 1491 | 412 | 539 | 684 | 287 | 227 |

## Run target

The target is at least 35% fewer comment lines in the files in scope, from the run base to the end. The files had 204 comment lines at the run base and have 76 after r2-recheck-1. That is 63% fewer. The run met the target.

The reference code has 0.020 comment lines per code line.

The five most complex functions at the run base:

- churn_feeds: 22, 53 lines (`acquisition_controller_stress_test.cpp:889`)
- run_get_image_shutdown_destroy: 13, 88 lines (`acquisition_controller_stress_test.cpp:1171`)
- run_take_close_concurrent: 12, 56 lines (`acquisition_controller_stress_test.cpp:55`)
- run_cold_start_failure: 11, 39 lines (`acquisition_controller_stress_test.cpp:697`)
- ControllerStress.CloseVsOpenRace: 10, 42 lines (`acquisition_controller_stress_test.cpp:464`)

The five most complex functions at the end:

- run_get_image_shutdown_destroy: 11, 68 lines (`acquisition_controller_stress_test.cpp:1145`)
- churn_feeds: 10, 44 lines (`acquisition_controller_stress_test.cpp:886`)
- run_take_close_concurrent: 9, 57 lines (`acquisition_controller_stress_test.cpp:54`)
- watch_status: 7, 13 lines (`acquisition_controller_stress_test.cpp:990`)
- run_quiet_phase: 7, 29 lines (`acquisition_controller_stress_test.cpp:1006`)

## Runtime summary

The `< 30.0 s` gate applies only to plain `test_acquisition_controller` runs. Other targets and sanitizer times are recorded for information only.

| Run | Target | Mode | Gtest time | Gated |
|---|---|---|---|---|
| main | `test_acquisition_controller` | plain | 21.271 s | yes (< 30.0 s) |
| repeat 1 | `test_acquisition_controller` | plain | 21.277 s | yes (< 30.0 s) |
| repeat 2 | `test_acquisition_controller` | plain | 21.277 s | yes (< 30.0 s) |
| repeat 3 | `test_acquisition_controller` | plain | 21.271 s | yes (< 30.0 s) |
| repeat 4 | `test_acquisition_controller` | plain | 21.384 s | yes (< 30.0 s) |
| repeat 5 | `test_acquisition_controller` | plain | 21.381 s | yes (< 30.0 s) |
| main | `test_acquisition_controller_stress` | plain | 11.684 s | no (info only) |
| sanitize | `test_acquisition_controller` | ThreadSanitizer | 26.077 s | no (info only) |
| sanitize | `test_acquisition_controller_stress` | ThreadSanitizer | 13.478 s | no (info only) |
| sanitize | `test_acquisition_controller` | AddressSanitizer | 26.155 s | no (info only) |
| sanitize | `test_acquisition_controller_stress` | AddressSanitizer | 13.538 s | no (info only) |

## Deferred findings

| Id | Kind | File | Line | Finding | Detail |
|---|---|---|---|---|---|
| r1-d1 | defect | `controller_leases_deadlines_test.cpp` | 403 | `Controller.ExpiredDuringMatch` accepts a last poll after the 350 ms limit in section 11. | A poll at 350.8 ms becomes 350 ms after `duration_cast`. The inclusive comparison passes. The test body owns this comparison. Only private helper defects qualify for this pass. |
| r1-d2 | design | `controller_leases_deadlines_test.cpp` | 125 | Section 11 requires no further feature call for the expired request in `Controller.ExpiredDuringReadback`. | An extra `enum_get PixelFormat` immediately after `Width` passes the next-entry check. The filtered log hides the next subscription boundary. Both stream counts can still match. Checking the full interval would change the test body. |
| r1-d3 | defect | `controller_recovery_test.cpp` | 333 | `Controller.WedgePollErrorKeepsWedge` can reject two correctly spaced polls when the observer runs late. | Section 11 requires a timeout followed by true. If the caller resumes 60 ms after wedge entry, a confirmation at 500 ms measures only 440 ms. That fails the 450 ms minimum. The case samples `wedged_at` after `enter_wedge` returns. Changing the time origin would change the test body. |

## Final state

Total diff stat of `src/` from the run base `8e35975ab3d`:

```text
 .../test/acquisition_controller_stress_test.cpp    | 508 +++++++++------------
 .../test/controller_leases_deadlines_test.cpp      | 122 ++---
 .../test/controller_lifecycle_test.cpp             |  80 ++--
 .../test/controller_recovery_test.cpp              | 150 +++---
 .../test/controller_test_support.cpp               | 127 +++---
 .../test/controller_test_support.hpp               |  91 ++--
 6 files changed, 432 insertions(+), 646 deletions(-)
```

The final state of each check:

The last check stage is r2-recheck-1, logs in `docs/architecture/image-acquisition-step-6-7-quality-b/output/checks/r2-recheck-1-a1`.

| Check | Result | Detail |
|---|---|---|
| Q1 | PASS | 6 changed files since the run base, each in scope |
| Q2 | PASS | colcon build --packages-select venimapping_camera ended with exit 0 |
| Q3 | PASS | no new warning: 0 in the package files, 0 at the run base |
| Q4 | PASS | colcon test exit 0, test-result exit 0, Summary: 115 tests, 0 errors, 0 failures, 0 skipped, AcquisitionError, ImageFrame, Fanout, Adapter, Controller, ControllerStress results found: True; each target has its 109 baseline cases, and each passed |
| Q5 | PASS | each of the 109 required cases passed |
| Q6 | PASS | test_acquisition_controller passed 5 runs in a row; test_acquisition_controller_stress passed 5 runs in a row |
| Q7 | PASS | 213 frozen declarations match the baseline |
| Q8 | PASS | the 41 frozen constants keep their types and values, and the 81 cases have 1015 EXPECT_ and ASSERT_ calls, none fewer than at the run base |
| Q11 | PASS | no file in scope adds a NOLINT, a pragma, or a disabled or skipped test |
| Q12 | PASS | no group has more comments than at the base of the round: tests 76 lines and 960 words (base 78 and 980) |
| Q13 | PASS | no group is more complex than at the base of the round: tests 172 (base 174) |
| Q14 | PASS | src/venimapping_camera/test/installed_consumer configured and built in the scratch folder consumer/ of the run folder with no undefined symbol; src/venimapping_camera/probes/camera_gateway_probe.cpp unchanged since the run base; install/venimapping_camera/lib/venimapping_camera/camera_gateway_probe exists |
| Q15 | PASS | the tests run with ROS_DOMAIN_ID=42, ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST; no driver process before or after colcon test |
| Q16 | PASS | main 21.271 s; repeats [21.277 s, 21.277 s, 21.271 s, 21.384 s, 21.381 s] (all < 30.0 s) |

- clang-tidy: r2-tidy-gate-1 PASS. Clang-tidy reported no findings
- Include audit: r2-includes-gate-1 PASS. Include audit reported no findings
- Sanitizers: r2-sanitize-1 PASS. Each check passed
  - tsan: PASS. Each of the 81 required cases passed under ThreadSanitizer, with no report (info only: test_acquisition_controller 26.077 s, test_acquisition_controller_stress 13.478 s)
  - asan: PASS. Each of the 81 required cases passed under AddressSanitizer, with no report (info only: test_acquisition_controller 26.155 s, test_acquisition_controller_stress 13.538 s)
  - Q15: PASS. The tests run with ROS_DOMAIN_ID=42, ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST; no driver process before or after the sanitizer runs

Repair rounds used: none.
