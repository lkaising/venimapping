# Step 4 report

The runner writes this file from the results of the checks. Each check has a fixed pass rule in `docs/architecture/image-acquisition-step-4/` and `docs/architecture/image-acquisition-harness/`.

- Written: 2026-12-05T02:25:00-05:00
- Run base commit: `b3d5bde907c`
- Warning baseline stage: logs in `docs/architecture/image-acquisition-step-4/output/warnings/baseline-a1`
- Build and test stage: build-2, logs in `docs/architecture/image-acquisition-step-4/output/colcon/build-2-a1`
- Test environment: `ROS_DOMAIN_ID=42`, `ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST`

## Exit check

| Design check | Text | Harness check | Result | Key output |
|---|---|---|---|---|
| Step 4, check 1 | `colcon test` passes on a host with no camera and no driver. The adapter test uses its own publisher. | build | PASS | colcon build --packages-select venimapping_camera ended with exit 0 |
| Step 4, check 1 | `colcon test` passes on a host with no camera and no driver. The adapter test uses its own publisher. | test | PASS | colcon test exit 0, test-result exit 0, Summary: 32 tests, 0 errors, 0 failures, 0 skipped, AcquisitionError, ImageFrame, Fanout, Adapter results found: True |
| Step 4, check 1 | `colcon test` passes on a host with no camera and no driver. The adapter test uses its own publisher. | test-env | PASS | the tests run with ROS_DOMAIN_ID=42, ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST |
| Step 4, check 1 | `colcon test` passes on a host with no camera and no driver. The adapter test uses its own publisher. | no-driver | PASS | no driver process before or after colcon test |
| Step 4, check 1 | `colcon test` passes on a host with no camera and no driver. The adapter test uses its own publisher. | adapter-cases | PASS | each of the 9 required cases passed |
| Step 4, check 2 | `ros2 pkg xml venimapping_camera` lists `sensor_msgs` | manifest | PASS | ros2 pkg xml venimapping_camera -t depend lists ['rclcpp', 'sensor_msgs', 'vimbax_camera_msgs']; the diff adds only <depend>sensor_msgs</depend> |

## Harness additions

| Check | Rule | Result | Key output |
|---|---|---|---|
| repeat | Discovery timing: the adapter test passes each run in a row | PASS | test_vimbax_frame_source passed 5 runs in a row; each run has its own gtest XML in repeat/ |
| earlier-cases | Regression: the 19 cases of steps 2 and 3 | PASS | each of the 19 required cases passed |
| cmake | Section 12 CMake layout rules and the step 4 scope | PASS | src/venimapping_camera/CMakeLists.txt adds one venimapping_camera_vimbax_frame_source block that follows each layout rule of design section 12 |
| suppression | Scope: no suppression in the new files | PASS | the new files have no NOLINT, no warning pragma, and no disabled or skipped test |
| export | The install call puts the library in the export set | PASS | the installed export files name venimapping_camera_vimbax_frame_source, and venimapping_camera/include/venimapping_camera/venimapping_camera/vimbax_frame_source.hpp is installed |
| warnings | No new compiler warning | PASS | no new warning: 0 in the package files, 0 at the run base |
| ros-free | Regression of step 3 check 3 | PASS | git grep printed nothing and exited 1 |
| probe | Regression of step 2 check 3 | PASS | src/venimapping_camera/src/camera_gateway_probe.cpp unchanged since the run base; install/venimapping_camera/lib/venimapping_camera/camera_gateway_probe exists |

## Required gtest cases

| Target | Case | Result |
|---|---|---|
| test_acquisition_error | AcquisitionError.FixedNumbers | passed |
| test_acquisition_error | AcquisitionError.Factory | passed |
| test_image_frame | ImageFrame.RejectsBadLayout | passed |
| test_image_frame | ImageFrame.CopySharesOwner | passed |
| test_image_frame | ImageFrame.OutlivesOwnerHandle | passed |
| test_frame_fanout | Fanout.SequenceFromOne | passed |
| test_frame_fanout | Fanout.ClosedAdmissionDiscards | passed |
| test_frame_fanout | Fanout.BoundaryDiscards | passed |
| test_frame_fanout | Fanout.StampBasisDiscards | passed |
| test_frame_fanout | Fanout.EpochAndBits | passed |
| test_frame_fanout | Fanout.DropOldest | passed |
| test_frame_fanout | Fanout.CapacityRange | passed |
| test_frame_fanout | Fanout.CloseWakesTake | passed |
| test_frame_fanout | Fanout.CloseAdmissionClears | passed |
| test_frame_fanout | Fanout.WrongThread | passed |
| test_frame_fanout | Fanout.SubscribeAfterPush | passed |
| test_frame_fanout | Fanout.InFlightPushAfterLink | passed |
| test_frame_fanout | Fanout.CallbackDuration | passed |
| test_frame_fanout | Fanout.SourceGone | passed |
| test_vimbax_frame_source | Adapter.TopicName | passed |
| test_vimbax_frame_source | Adapter.EmptyNamespace | passed |
| test_vimbax_frame_source | Adapter.QosMatches | passed |
| test_vimbax_frame_source | Adapter.QosIsBestEffort | passed |
| test_vimbax_frame_source | Adapter.Conversion | passed |
| test_vimbax_frame_source | Adapter.SequenceAcrossDiscards | passed |
| test_vimbax_frame_source | Adapter.StampBasis | passed |
| test_vimbax_frame_source | Adapter.NoPixelCopy | passed |
| test_vimbax_frame_source | Adapter.TransportLostPresent | passed |

## Repeated adapter runs

`test_vimbax_frame_source` ran 5 of 5 runs. The XML of each run is in `repeat/` of the build logs.

| Run | Exit | Seconds | Cases passed |
|---|---|---|---|
| 1 | 0 | 0.55 | 9 of 9 |
| 2 | 0 | 0.54 | 9 of 9 |
| 3 | 0 | 0.56 | 9 of 9 |
| 4 | 0 | 0.56 | 9 of 9 |
| 5 | 0 | 0.56 | 9 of 9 |

## Compiler warnings

Warnings in the package files: 0 in the run base build, 0 in the last build.


## Repairs

No check failed, so no repair ran.

## Reviews

Codex and Claude reviewed the step 4 changes, each without the files of the other. Claude answered each finding in stage fix (status done). The answers are in `docs/architecture/image-acquisition-step-4/output/fixes.md`. Each review lists the findings that ask for more than the design under "Out of scope" in its `.md` file.

### Codex review

Stage review-codex, status done. The review is in `docs/architecture/image-acquisition-step-4/output/review-codex.md`.

| Id | Severity | File | Finding |
|---|---|---|---|
| x1 | major | src/venimapping_camera/test/vimbax_frame_source_test.cpp | Adapter.TransportLostPresent passes if the adapter omits message_lost registration. |
| x2 | major | src/venimapping_camera/test/vimbax_frame_source_test.cpp | Adapter.QosMatches can pass with a constant count of one and no DDS match. |
| x3 | major | src/venimapping_camera/test/vimbax_frame_source_test.cpp | Adapter.Conversion passes if the adapter copies width into step. |
| x4 | major | src/venimapping_camera/test/vimbax_frame_source_test.cpp | Adapter.NoPixelCopy can pass if the frame holds a span and drops ownership of the received message. |
| x5 | major | src/venimapping_camera/test/vimbax_frame_source_test.cpp | Adapter.EmptyNamespace can pass if the factory briefly creates an image_raw reader before it returns kSourceCreateFailed. |
| x6 | minor | src/venimapping_camera/test/vimbax_frame_source_test.cpp | wait_until can accept a match first observed after the 2 s limit. |
| x7 | minor | src/venimapping_camera/src/vimbax_frame_source.cpp | The factory uses std::unexpected without a direct <expected> include. |

### Claude review

Stage review-claude, status done. The review is in `docs/architecture/image-acquisition-step-4/output/review-claude.md`.

| Id | Severity | File | Finding |
|---|---|---|---|
| c1 | minor | src/venimapping_camera/test/vimbax_frame_source_test.cpp | Adapter.Conversion uses step equal to width (both 4), so it cannot find a conversion that fills step from width or width from step. |
| c2 | minor | src/venimapping_camera/test/vimbax_frame_source_test.cpp | Adapter.TransportLostPresent passes without the message_lost registration, because the adapter sets transport_lost to 0 before it makes the reader. |
| c3 | minor | src/venimapping_camera/src/vimbax_frame_source.cpp | The source file uses std::unexpected but does not include <expected>. |

## Differences from the design

1. The build uses `--symlink-install`, as the project README does.
2. Each harness stage runs with `ROS_DOMAIN_ID=42`, `ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST`, so the tests cannot reach the driver in domain 0 or another host. The design does not name a test domain.
3. `test_vimbax_frame_source` must pass 5 more runs in a row, each read from its own gtest XML, because discovery timing can make a tier 2 case pass once and fail later.
4. A gtest case passes only when its result is in the gtest XML and passed. A missing, skipped, or disabled case fails. `test_vimbax_frame_source` must hold the 9 cases of the tier 2 table and no other case.
5. The runner counts warnings in a full build of the package in a fresh build folder in the run folder, at the run base and after each change. Only files of the package count.
6. The manifest check also requires that the `package.xml` diff adds only `<depend>sensor_msgs</depend>`. The CMake check requires that the diff only adds lines, except the `ament_export_dependencies` line.
