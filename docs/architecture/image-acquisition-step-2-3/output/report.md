# Step 2-3 report

The runner writes this file from the results of the checks. Each check has a fixed pass rule in `docs/architecture/image-acquisition-step-2-3/` and `docs/architecture/image-acquisition-harness/`.

- Written: 2026-11-30T21:42:12-05:00
- Run base commit: `9a17af636b7`
- Warning baseline stage: logs in `docs/architecture/image-acquisition-step-2-3/output/warnings/baseline-a1`
- Build and test stage: build-2, logs in `docs/architecture/image-acquisition-step-2-3/output/colcon/build-2-a1`
- ThreadSanitizer stage: sanitize-1, logs in `docs/architecture/image-acquisition-step-2-3/output/sanitize/sanitize-1-a1`

## Exit check

| Design check | Text | Harness check | Result | Key output |
|---|---|---|---|---|
| Step 2, check 1 | `colcon build --packages-select venimapping_camera` succeeds with no new warning under `-Wall -Wextra -Wpedantic` | S2.1 | PASS | colcon build --packages-select venimapping_camera ended with exit 0 |
| Step 2, check 1 | `colcon build --packages-select venimapping_camera` succeeds with no new warning under `-Wall -Wextra -Wpedantic` | S2.1w | PASS | no new warning: 0 in the package files, 0 at the run base |
| Step 2, check 2 | `colcon test --packages-select venimapping_camera` runs `test_acquisition_error`, and it passes | T1 | PASS | colcon test exit 0, test-result exit 0, Summary: 22 tests, 0 errors, 0 failures, 0 skipped, AcquisitionError, ImageFrame, Fanout results found: True |
| Step 2, check 2 | `colcon test --packages-select venimapping_camera` runs `test_acquisition_error`, and it passes | S2.2 | PASS | each of the 2 required cases passed |
| Step 2, check 3 | `camera_gateway_probe` builds with no source change | S2.3 | PASS | src/venimapping_camera/src/camera_gateway_probe.cpp unchanged since the run base; install/venimapping_camera/lib/venimapping_camera/camera_gateway_probe exists |
| Step 3, check 1 | The build succeeds without `sensor_msgs` in `package.xml` | S2.1 | PASS | colcon build --packages-select venimapping_camera ended with exit 0 |
| Step 3, check 1 | The build succeeds without `sensor_msgs` in `package.xml` | S3.1 | PASS | src/venimapping_camera/package.xml does not name sensor_msgs and is unchanged since the run base |
| Step 3, check 2 | `test_image_frame` and `test_frame_fanout` pass | T1 | PASS | colcon test exit 0, test-result exit 0, Summary: 22 tests, 0 errors, 0 failures, 0 skipped, AcquisitionError, ImageFrame, Fanout results found: True |
| Step 3, check 2 | `test_image_frame` and `test_frame_fanout` pass | S3.2 | PASS | each of the 17 required cases passed |
| Step 3, check 3 | `git grep -n -E 'rclcpp|sensor_msgs'` on the frame API files prints nothing | S3.3 | PASS | git grep printed nothing and exited 1 |
| Step 3, check 4 | `test_frame_fanout` passes under ThreadSanitizer | S3.4 | PASS | each of the 14 required cases passed under ThreadSanitizer, with no report |

## Required gtest cases

| Target | Case | Build | ThreadSanitizer |
|---|---|---|---|
| test_acquisition_error | AcquisitionError.FixedNumbers | passed | - |
| test_acquisition_error | AcquisitionError.Factory | passed | - |
| test_image_frame | ImageFrame.RejectsBadLayout | passed | - |
| test_image_frame | ImageFrame.CopySharesOwner | passed | - |
| test_image_frame | ImageFrame.OutlivesOwnerHandle | passed | - |
| test_frame_fanout | Fanout.SequenceFromOne | passed | passed |
| test_frame_fanout | Fanout.ClosedAdmissionDiscards | passed | passed |
| test_frame_fanout | Fanout.BoundaryDiscards | passed | passed |
| test_frame_fanout | Fanout.StampBasisDiscards | passed | passed |
| test_frame_fanout | Fanout.EpochAndBits | passed | passed |
| test_frame_fanout | Fanout.DropOldest | passed | passed |
| test_frame_fanout | Fanout.CapacityRange | passed | passed |
| test_frame_fanout | Fanout.CloseWakesTake | passed | passed |
| test_frame_fanout | Fanout.CloseAdmissionClears | passed | passed |
| test_frame_fanout | Fanout.WrongThread | passed | passed |
| test_frame_fanout | Fanout.SubscribeAfterPush | passed | passed |
| test_frame_fanout | Fanout.InFlightPushAfterLink | passed | passed |
| test_frame_fanout | Fanout.CallbackDuration | passed | passed |
| test_frame_fanout | Fanout.SourceGone | passed | passed |

## Compiler warnings

Warnings in the package files: 0 in the run base build, 0 in the last build.


## Repairs

No check failed, so no repair ran.

## Review

Codex reviewed the step 2-3 changes in stage review. Claude answered each finding in stage fix (status done). The review is in `docs/architecture/image-acquisition-step-2-3/output/review.md`, and the answers are in `docs/architecture/image-acquisition-step-2-3/output/fixes.md`.

| Id | Severity | File | Finding |
|---|---|---|---|
| r1 | blocking | src/venimapping_camera/src/frame_support/frame_fanout.cpp | A new thread can pull from an open subscription when the runtime reuses the first consumer's thread ID. |
| r2 | blocking | src/venimapping_camera/test/frame_fanout_test.cpp | `Fanout.CloseWakesTake` can pass with a missing close notification because the test can close the subscription before `take` starts waiting. |
| r3 | major | src/venimapping_camera/test/frame_fanout_test.cpp | `Fanout.SequenceFromOne` can pass when the callback delivers only to the first open queue. |
| r4 | major | src/venimapping_camera/test/frame_fanout_test.cpp | `Fanout.BoundaryDiscards` can pass when admission rejects only stamps equal to the boundary and accepts older stamps. |
| r5 | major | src/venimapping_camera/test/frame_fanout_test.cpp | `Fanout.StampBasisDiscards` can pass when the stamp check uses a 2 s limit or accepts every future stamp. |
| r6 | major | src/venimapping_camera/test/frame_fanout_test.cpp | `Fanout.DropOldest` can stall the entire test executable if the third push waits for the consumer to make space. |
| r7 | major | src/venimapping_camera/test/fakes/test_clock.cpp | `TestClock` can release its held callback at the timeout while `Fanout.InFlightPushAfterLink` still passes. |
| r8 | major | src/venimapping_camera/test/frame_fanout_test.cpp | `Fanout.CallbackDuration` can pass when `callback_ns_total` reports the maximum duration in place of the sum. |
| r9 | major | src/venimapping_camera/test/frame_fanout_test.cpp | `Fanout.CapacityRange` can pass when `subscribe` rejects capacity 3 or omits the requested capacity from its error text. |
| r10 | minor | src/venimapping_camera/test/image_frame_test.cpp | `ImageFrame.OutlivesOwnerHandle` reads freed bytes if the frame fails to retain its owner. |

## Differences from the design

1. One run implements design steps 2 and 3. The design lands them as two steps. Step 3 needs step 2, and neither needs the rig.
2. The build uses `--symlink-install`, as the project README does.
3. The runner counts warnings in a full build of the package in a fresh build folder in the run folder, at the run base and after each change. A warning is new when its file, flag, and text are not in the run base build. Line numbers do not count, and only files of the package count.
4. A gtest case passes only when its result is in the gtest XML and passed. A missing, skipped, or disabled case fails.
5. The `package.xml` check also requires the file to be unchanged since the run base.
6. The ThreadSanitizer build adds `-fsanitize=thread -g -O1 -fno-omit-frame-pointer` to the colcon defaults, and its test runs under `setarch x86_64 -R`, because the ThreadSanitizer runtime of GCC 13 does not start with the address randomization of this kernel. A report in a case fails that case.
