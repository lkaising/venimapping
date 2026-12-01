# Step 2-3 quality report

The runner writes this file from the stage results and the agent records. Each check has a fixed pass rule in `docs/architecture/image-acquisition-step-2-3-quality/` and `docs/architecture/image-acquisition-harness/`. The findings and the fix records of each round are in `docs/architecture/image-acquisition-step-2-3-quality/output/r<n>/`.

- Written: 2026-12-01T04:08:15-05:00
- Run base commit: `bcd8d2f2b95`
- Step 2-3 run base: `9a17af636b7`
- Baseline: PASS, logs in `docs/architecture/image-acquisition-step-2-3-quality/output/baseline/baseline-a1`

## Round 1

Planned accounts: audit personal, fix codex, static fixes work. Used: audit personal, fix codex, static fixes -.

### Findings

The audit on personal gave 33 findings.

| Category | Findings |
|---|---|
| best-practice | 1 |
| comments | 4 |
| duplication | 3 |
| naming | 1 |
| readability | 11 |
| structure | 4 |
| tests | 6 |
| types | 3 |

### Fixes

The fix stage on codex applied 33 findings and rejected 0.

### Static tools

- clang-tidy after the fixes: r1-tidy-1 PASS. Clang-tidy reported no findings
- Include audit after the fixes: r1-includes-1 PASS. Include audit reported no findings
- Static fixes: skipped. Neither clang-tidy nor the include audit reported a finding, so there is nothing to fix.
- clang-tidy gate: r1-tidy-gate-1 skipped. No source file changed since r1-tidy-1 reported no finding.
- Include audit gate: r1-includes-gate-1 skipped. No source file changed since r1-includes-1 reported no finding.

### Checks

The last check stage is r1-check-1, logs in `docs/architecture/image-acquisition-step-2-3-quality/output/checks/r1-check-1-a1`.

| Check | Result | Detail |
|---|---|---|
| S2.1 | PASS | colcon build --packages-select venimapping_camera ended with exit 0 |
| T1 | PASS | colcon test exit 0, test-result exit 0, Summary: 22 tests, 0 errors, 0 failures, 0 skipped, AcquisitionError, ImageFrame, Fanout results found: True |
| Q1 | PASS | 11 changed files since the run base, each in scope; error.hpp and CMakeLists.txt change only step 2-3 lines |
| S2.1w | PASS | no new warning: 0 in the package files, 0 at the run base |
| Q3 | PASS | each target has its 19 baseline cases, and each passed |
| S2.2 | PASS | each of the 2 required cases passed |
| S3.2 | PASS | each of the 17 required cases passed |
| S2.3 | PASS | src/venimapping_camera/src/camera_gateway_probe.cpp unchanged since the run base; install/venimapping_camera/lib/venimapping_camera/camera_gateway_probe exists |
| S3.1 | PASS | src/venimapping_camera/package.xml does not name sensor_msgs and is unchanged since the run base |
| S3.3 | PASS | git grep printed nothing and exited 1 |
| Q5 | PASS | 144 frozen declarations, the 15 to_string texts, and 25 frozen CMake commands match the baseline |
| Q6 | PASS | no file in scope adds a NOLINT, a pragma, or a disabled or skipped test |

### Repairs

No check failed, so no repair ran.

### ThreadSanitizer

- test_frame_fanout: r1-tsan-1 PASS. Each of the 14 required cases passed under ThreadSanitizer, with no report
- Time: r1-tsan-1 attempt 1: 26 s.

### Files changed

```text
 .../include/venimapping_camera/image_frame.hpp     |   3 +-
 .../venimapping_camera/types/acquisition_error.hpp |   2 +-
 .../include/venimapping_camera/types/error.hpp     |   3 +-
 .../src/frame_support/frame_fanout.cpp             | 243 +++++++++++----------
 .../src/frame_support/frame_fanout.hpp             |  29 ++-
 src/venimapping_camera/src/image_frame.cpp         |  48 ++--
 .../test/acquisition_error_test.cpp                |   6 +-
 src/venimapping_camera/test/fakes/test_clock.cpp   |  18 +-
 src/venimapping_camera/test/fakes/test_clock.hpp   |   2 +-
 src/venimapping_camera/test/frame_fanout_test.cpp  |  67 +++---
 src/venimapping_camera/test/image_frame_test.cpp   |  15 +-
 11 files changed, 242 insertions(+), 194 deletions(-)
```

## Round 2

Planned accounts: audit codex, fix work, static fixes personal. Used: audit codex, fix work, static fixes -.

### Findings

The audit on codex gave 25 findings.

| Category | Findings |
|---|---|
| comments | 11 |
| dead-code | 1 |
| duplication | 1 |
| logic | 1 |
| naming | 4 |
| readability | 2 |
| structure | 1 |
| tests | 4 |

The audit checked 33 fixes of earlier rounds. It found 33 that kept the behavior and 0 that changed it.

### Fixes

The fix stage on work applied 25 findings and rejected 0.

### Static tools

- clang-tidy after the fixes: r2-tidy-1 PASS. Clang-tidy reported no findings
- Include audit after the fixes: r2-includes-1 PASS. Include audit reported no findings
- Static fixes: skipped. Neither clang-tidy nor the include audit reported a finding, so there is nothing to fix.
- clang-tidy gate: r2-tidy-gate-1 skipped. No source file changed since r2-tidy-1 reported no finding.
- Include audit gate: r2-includes-gate-1 skipped. No source file changed since r2-includes-1 reported no finding.

### Checks

The last check stage is r2-check-1, logs in `docs/architecture/image-acquisition-step-2-3-quality/output/checks/r2-check-1-a1`.

| Check | Result | Detail |
|---|---|---|
| S2.1 | PASS | colcon build --packages-select venimapping_camera ended with exit 0 |
| T1 | PASS | colcon test exit 0, test-result exit 0, Summary: 22 tests, 0 errors, 0 failures, 0 skipped, AcquisitionError, ImageFrame, Fanout results found: True |
| Q1 | PASS | 13 changed files since the run base, each in scope; error.hpp and CMakeLists.txt change only step 2-3 lines |
| S2.1w | PASS | no new warning: 0 in the package files, 0 at the run base |
| Q3 | PASS | each target has its 19 baseline cases, and each passed |
| S2.2 | PASS | each of the 2 required cases passed |
| S3.2 | PASS | each of the 17 required cases passed |
| S2.3 | PASS | src/venimapping_camera/src/camera_gateway_probe.cpp unchanged since the run base; install/venimapping_camera/lib/venimapping_camera/camera_gateway_probe exists |
| S3.1 | PASS | src/venimapping_camera/package.xml does not name sensor_msgs and is unchanged since the run base |
| S3.3 | PASS | git grep printed nothing and exited 1 |
| Q5 | PASS | 144 frozen declarations, the 15 to_string texts, and 25 frozen CMake commands match the baseline |
| Q6 | PASS | no file in scope adds a NOLINT, a pragma, or a disabled or skipped test |

### Repairs

No check failed, so no repair ran.

### ThreadSanitizer

- test_frame_fanout: r2-tsan-1 PASS. Each of the 14 required cases passed under ThreadSanitizer, with no report
- Time: r2-tsan-1 attempt 1: 26 s.

### Files changed

```text
 src/venimapping_camera/CMakeLists.txt              |  3 +-
 .../include/venimapping_camera/frame_source.hpp    |  6 +-
 .../include/venimapping_camera/image_frame.hpp     |  2 +
 .../venimapping_camera/types/acquisition_error.hpp |  2 +-
 .../src/frame_support/frame_fanout.cpp             | 69 +++++++++++-----------
 .../src/frame_support/frame_fanout.hpp             |  8 +--
 .../test/acquisition_error_test.cpp                | 10 ++--
 src/venimapping_camera/test/fakes/test_clock.hpp   |  4 +-
 src/venimapping_camera/test/frame_fanout_test.cpp  | 66 +++++++++++----------
 src/venimapping_camera/test/image_frame_test.cpp   | 29 +++++----
 10 files changed, 104 insertions(+), 95 deletions(-)
```

## Round 3

Planned accounts: audit work, fix personal, static fixes codex. Used: audit work, fix personal, static fixes -.

### Findings

The audit on work gave 18 findings.

| Category | Findings |
|---|---|
| comments | 7 |
| naming | 2 |
| readability | 4 |
| tests | 4 |
| types | 1 |

The audit checked 58 fixes of earlier rounds. It found 58 that kept the behavior and 0 that changed it.

### Fixes

The fix stage on personal applied 18 findings and rejected 0.

### Static tools

- clang-tidy after the fixes: r3-tidy-1 PASS. Clang-tidy reported no findings
- Include audit after the fixes: r3-includes-1 PASS. Include audit reported no findings
- Static fixes: skipped. Neither clang-tidy nor the include audit reported a finding, so there is nothing to fix.
- clang-tidy gate: r3-tidy-gate-1 skipped. No source file changed since r3-tidy-1 reported no finding.
- Include audit gate: r3-includes-gate-1 skipped. No source file changed since r3-includes-1 reported no finding.

### Checks

The last check stage is r3-check-1, logs in `docs/architecture/image-acquisition-step-2-3-quality/output/checks/r3-check-1-a1`.

| Check | Result | Detail |
|---|---|---|
| S2.1 | PASS | colcon build --packages-select venimapping_camera ended with exit 0 |
| T1 | PASS | colcon test exit 0, test-result exit 0, Summary: 22 tests, 0 errors, 0 failures, 0 skipped, AcquisitionError, ImageFrame, Fanout results found: True |
| Q1 | PASS | 13 changed files since the run base, each in scope; error.hpp and CMakeLists.txt change only step 2-3 lines |
| S2.1w | PASS | no new warning: 0 in the package files, 0 at the run base |
| Q3 | PASS | each target has its 19 baseline cases, and each passed |
| S2.2 | PASS | each of the 2 required cases passed |
| S3.2 | PASS | each of the 17 required cases passed |
| S2.3 | PASS | src/venimapping_camera/src/camera_gateway_probe.cpp unchanged since the run base; install/venimapping_camera/lib/venimapping_camera/camera_gateway_probe exists |
| S3.1 | PASS | src/venimapping_camera/package.xml does not name sensor_msgs and is unchanged since the run base |
| S3.3 | PASS | git grep printed nothing and exited 1 |
| Q5 | PASS | 144 frozen declarations, the 15 to_string texts, and 25 frozen CMake commands match the baseline |
| Q6 | PASS | no file in scope adds a NOLINT, a pragma, or a disabled or skipped test |

### Repairs

No check failed, so no repair ran.

### ThreadSanitizer

- test_frame_fanout: r3-tsan-1 PASS. Each of the 14 required cases passed under ThreadSanitizer, with no report
- Time: r3-tsan-1 attempt 1: 26 s.

### Files changed

```text
 .../include/venimapping_camera/frame_source.hpp    |  4 +++-
 .../include/venimapping_camera/image_frame.hpp     |  4 ++--
 .../src/frame_support/frame_fanout.cpp             | 26 +++++++++++++---------
 .../src/frame_support/frame_fanout.hpp             | 10 +++++----
 src/venimapping_camera/src/image_frame.cpp         |  9 +++++---
 .../test/acquisition_error_test.cpp                |  2 +-
 src/venimapping_camera/test/fakes/test_clock.hpp   |  4 ++--
 src/venimapping_camera/test/frame_fanout_test.cpp  |  6 ++---
 src/venimapping_camera/test/image_frame_test.cpp   |  2 +-
 9 files changed, 39 insertions(+), 28 deletions(-)
```

## Final state

Total diff stat of `src/` from the run base `bcd8d2f2b95`:

```text
 src/venimapping_camera/CMakeLists.txt              |   3 +-
 .../include/venimapping_camera/frame_source.hpp    |   8 +-
 .../include/venimapping_camera/image_frame.hpp     |   5 +-
 .../venimapping_camera/types/acquisition_error.hpp |   4 +-
 .../include/venimapping_camera/types/error.hpp     |   3 +-
 .../src/frame_support/frame_fanout.cpp             | 278 +++++++++++----------
 .../src/frame_support/frame_fanout.hpp             |  35 ++-
 src/venimapping_camera/src/image_frame.cpp         |  51 ++--
 .../test/acquisition_error_test.cpp                |  16 +-
 src/venimapping_camera/test/fakes/test_clock.cpp   |  18 +-
 src/venimapping_camera/test/fakes/test_clock.hpp   |   6 +-
 src/venimapping_camera/test/frame_fanout_test.cpp  | 139 ++++++-----
 src/venimapping_camera/test/image_frame_test.cpp   |  44 ++--
 13 files changed, 339 insertions(+), 271 deletions(-)
```

The final state of each check:

The last check stage is r3-check-1, logs in `docs/architecture/image-acquisition-step-2-3-quality/output/checks/r3-check-1-a1`.

| Check | Result | Detail |
|---|---|---|
| S2.1 | PASS | colcon build --packages-select venimapping_camera ended with exit 0 |
| T1 | PASS | colcon test exit 0, test-result exit 0, Summary: 22 tests, 0 errors, 0 failures, 0 skipped, AcquisitionError, ImageFrame, Fanout results found: True |
| Q1 | PASS | 13 changed files since the run base, each in scope; error.hpp and CMakeLists.txt change only step 2-3 lines |
| S2.1w | PASS | no new warning: 0 in the package files, 0 at the run base |
| Q3 | PASS | each target has its 19 baseline cases, and each passed |
| S2.2 | PASS | each of the 2 required cases passed |
| S3.2 | PASS | each of the 17 required cases passed |
| S2.3 | PASS | src/venimapping_camera/src/camera_gateway_probe.cpp unchanged since the run base; install/venimapping_camera/lib/venimapping_camera/camera_gateway_probe exists |
| S3.1 | PASS | src/venimapping_camera/package.xml does not name sensor_msgs and is unchanged since the run base |
| S3.3 | PASS | git grep printed nothing and exited 1 |
| Q5 | PASS | 144 frozen declarations, the 15 to_string texts, and 25 frozen CMake commands match the baseline |
| Q6 | PASS | no file in scope adds a NOLINT, a pragma, or a disabled or skipped test |

- clang-tidy: r3-tidy-gate-1 skipped. No source file changed since r3-tidy-1 reported no finding.
- Include audit: r3-includes-gate-1 skipped. No source file changed since r3-includes-1 reported no finding.
- ThreadSanitizer: r3-tsan-1 PASS. Each of the 14 required cases passed under ThreadSanitizer, with no report

Repair rounds used: none.
