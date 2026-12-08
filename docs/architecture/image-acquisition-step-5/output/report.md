# Step 5 report

The runner writes this file from the results of the checks. Each check has a fixed pass rule in `docs/architecture/image-acquisition-step-5/` and `docs/architecture/image-acquisition-harness/`.

- Written: 2026-12-06T04:37:20-05:00
- Run base commit: `ce729815e17`
- Warning baseline stage: logs in `docs/architecture/image-acquisition-step-5/output/warnings/baseline-a1`
- Build and test stage: build-2, logs in `docs/architecture/image-acquisition-step-5/output/colcon/build-2-a1`
- Sanitize stage: sanitize-1, logs in `docs/architecture/image-acquisition-step-5/output/sanitize/sanitize-1-a1`
- Test environment: `ROS_DOMAIN_ID=42`, `ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST`

## Exit check

| Design check | Text | Harness check | Result | Key output |
|---|---|---|---|---|
| Step 5, check 1 | `test_acquisition_controller` passes these cases, each with `feed_open` only | build | PASS | colcon build --packages-select venimapping_camera ended with exit 0 |
| Step 5, check 1 | `test_acquisition_controller` passes these cases, each with `feed_open` only | test | PASS | colcon test exit 0, test-result exit 0, Summary: 66 tests, 0 errors, 0 failures, 0 skipped, AcquisitionError, ImageFrame, Fanout, Adapter, Controller results found: True |
| Step 5, check 1 | `test_acquisition_controller` passes these cases, each with `feed_open` only | test-env | PASS | the tests run with ROS_DOMAIN_ID=42, ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST |
| Step 5, check 1 | `test_acquisition_controller` passes these cases, each with `feed_open` only | no-driver | PASS | no driver process before or after colcon test |
| Step 5, check 1 | `test_acquisition_controller` passes these cases, each with `feed_open` only | controller-cases | PASS | each of the 33 required cases passed |
| Step 5, check 2 | The acquisition target builds with no ROS include path. A configure-time check reads the `LINK_LIBRARIES` property of `venimapping_camera_acquisition` and fails on `rclcpp`. | no-ros | PASS | the configure-time check ran (line 122: get_target_property(_acquisition_links venimapping_camera_acquisition LINK_LIBRARIES)); LINK_LIBRARIES of venimapping_camera_acquisition is venimapping_camera_gateway_api;venimapping_camera_frame_api; the 2 compile commands of venimapping_camera_acquisition have no ROS include path |
| Step 5, check 3 | The suite passes under ThreadSanitizer and AddressSanitizer. | tsan | PASS | each of the 33 required cases passed under ThreadSanitizer, with no report |
| Step 5, check 3 | The suite passes under ThreadSanitizer and AddressSanitizer. | asan | PASS | each of the 33 required cases passed under AddressSanitizer, with no report |
| Step 5, check 4 | After `colcon build`, source `install/setup.bash`. Then configure and build `test/installed_consumer` into a temporary build directory. The build links with no undefined symbol. | consumer | PASS | src/venimapping_camera/test/installed_consumer configured and built in the scratch folder consumer/ of the run folder with no undefined symbol |

## Harness additions

| Check | Rule | Result | Key output |
|---|---|---|---|
| repeat | Decision D4: the controller test passes each run in a row | PASS | test_acquisition_controller passed 5 runs in a row; each run has its own gtest XML in repeat/ |
| earlier-cases | Regression: the 28 cases of steps 2 to 4 | PASS | each of the 28 required cases passed |
| cmake | Section 12 CMake layout rules and the step 5 file list | PASS | src/venimapping_camera/CMakeLists.txt adds one venimapping_camera_acquisition block that follows each layout rule of design section 12 |
| header-scope | Section 13, step 5: the header has no `get_image` and no `GetImageOptions` | PASS | the header declares no get_image and no GetImageOptions |
| suppression | Scope: no suppression in the new files | PASS | the new files have no NOLINT, no warning pragma, and no disabled or skipped test |
| warnings | No new compiler warning | PASS | no new warning: 0 in the package files, 0 at the run base |

## Required gtest cases

| Target | Case | Build | ThreadSanitizer | AddressSanitizer |
|---|---|---|---|---|
| test_acquisition_error | AcquisitionError.FixedNumbers | passed | - | - |
| test_acquisition_error | AcquisitionError.Factory | passed | - | - |
| test_image_frame | ImageFrame.RejectsBadLayout | passed | - | - |
| test_image_frame | ImageFrame.CopySharesOwner | passed | - | - |
| test_image_frame | ImageFrame.OutlivesOwnerHandle | passed | - | - |
| test_frame_fanout | Fanout.SequenceFromOne | passed | - | - |
| test_frame_fanout | Fanout.ClosedAdmissionDiscards | passed | - | - |
| test_frame_fanout | Fanout.BoundaryDiscards | passed | - | - |
| test_frame_fanout | Fanout.StampBasisDiscards | passed | - | - |
| test_frame_fanout | Fanout.EpochAndBits | passed | - | - |
| test_frame_fanout | Fanout.DropOldest | passed | - | - |
| test_frame_fanout | Fanout.CapacityRange | passed | - | - |
| test_frame_fanout | Fanout.CloseWakesTake | passed | - | - |
| test_frame_fanout | Fanout.CloseAdmissionClears | passed | - | - |
| test_frame_fanout | Fanout.WrongThread | passed | - | - |
| test_frame_fanout | Fanout.SubscribeAfterPush | passed | - | - |
| test_frame_fanout | Fanout.InFlightPushAfterLink | passed | - | - |
| test_frame_fanout | Fanout.CallbackDuration | passed | - | - |
| test_frame_fanout | Fanout.SourceGone | passed | - | - |
| test_vimbax_frame_source | Adapter.TopicName | passed | - | - |
| test_vimbax_frame_source | Adapter.EmptyNamespace | passed | - | - |
| test_vimbax_frame_source | Adapter.QosMatches | passed | - | - |
| test_vimbax_frame_source | Adapter.QosIsBestEffort | passed | - | - |
| test_vimbax_frame_source | Adapter.Conversion | passed | - | - |
| test_vimbax_frame_source | Adapter.SequenceAcrossDiscards | passed | - | - |
| test_vimbax_frame_source | Adapter.StampBasis | passed | - | - |
| test_vimbax_frame_source | Adapter.NoPixelCopy | passed | - | - |
| test_vimbax_frame_source | Adapter.TransportLostPresent | passed | - | - |
| test_acquisition_controller | Controller.ColdFeedOrder | passed | passed | passed |
| test_acquisition_controller | Controller.SelectorBeforeMode | passed | passed | passed |
| test_acquisition_controller | Controller.RemoteDeviceModule | passed | passed | passed |
| test_acquisition_controller | Controller.KeepsFramesBeforeReply | passed | passed | passed |
| test_acquisition_controller | Controller.MatchTimeout | passed | passed | passed |
| test_acquisition_controller | Controller.FormatRefusal | passed | passed | passed |
| test_acquisition_controller | Controller.FormatCorrectionBits | passed | passed | passed |
| test_acquisition_controller | Controller.WriteNeedsConfirmedStop | passed | passed | passed |
| test_acquisition_controller | Controller.CorrectiveWriteOrder | passed | passed | passed |
| test_acquisition_controller | Controller.WriteErrorReadbackDecides | passed | passed | passed |
| test_acquisition_controller | Controller.ProfileMismatch | passed | passed | passed |
| test_acquisition_controller | Controller.FloatTolerance | passed | passed | passed |
| test_acquisition_controller | Controller.Busy | passed | passed | passed |
| test_acquisition_controller | Controller.FeedOpenDeadline | passed | passed | passed |
| test_acquisition_controller | Controller.ExpiredDuringReadback | passed | passed | passed |
| test_acquisition_controller | Controller.ExpiredBeforeStart | passed | passed | passed |
| test_acquisition_controller | Controller.StartFailReconciled | passed | passed | passed |
| test_acquisition_controller | Controller.FirstErrorMinus15 | passed | passed | passed |
| test_acquisition_controller | Controller.WedgeOnStartTimeout | passed | passed | passed |
| test_acquisition_controller | Controller.WedgeOnStopFailure | passed | passed | passed |
| test_acquisition_controller | Controller.QueuedBeforeStart | passed | passed | passed |
| test_acquisition_controller | Controller.InitFailure | passed | passed | passed |
| test_acquisition_controller | Controller.ShutdownFromInit | passed | passed | passed |
| test_acquisition_controller | Controller.ShutdownBeforeStart | passed | passed | passed |
| test_acquisition_controller | Controller.StartShutdownOverlap | passed | passed | passed |
| test_acquisition_controller | Controller.InitFailureWithShutdown | passed | passed | passed |
| test_acquisition_controller | Controller.ShutdownFromInitWithWaiter | passed | passed | passed |
| test_acquisition_controller | Controller.ShutdownJoinedBeforeStartReads | passed | passed | passed |
| test_acquisition_controller | Controller.Shutdown | passed | passed | passed |
| test_acquisition_controller | Controller.DestroyWithPendingRequest | passed | passed | passed |
| test_acquisition_controller | Controller.FeedOutlivesController | passed | passed | passed |
| test_acquisition_controller | Controller.FeedDestroyDuringShutdown | passed | passed | passed |
| test_acquisition_controller | Controller.FeedMoveAssignIntoLive | passed | passed | passed |

## Repeated controller runs

`test_acquisition_controller` ran 5 of 5 runs. The XML of each run is in `repeat/` of the build logs.

| Run | Exit | Seconds | Cases passed |
|---|---|---|---|
| 1 | 0 | 17.08 | 33 of 33 |
| 2 | 0 | 17.1 | 33 of 33 |
| 3 | 0 | 17.09 | 33 of 33 |
| 4 | 0 | 17.08 | 33 of 33 |
| 5 | 0 | 17.08 | 33 of 33 |

## Compiler warnings

Warnings in the package files: 0 in the run base build, 0 in the last build.


## Repairs

No check failed, so no repair ran.

## Reviews

Codex and Claude reviewed the step 5 changes, each without the files of the other. Claude answered each finding in stage fix (status done). The answers are in `docs/architecture/image-acquisition-step-5/output/fixes.md`. Each review lists the findings that ask for more than the design under "Out of scope" in its `.md` file.

### Codex review

Stage review-codex, status done. The review is in `docs/architecture/image-acquisition-step-5/output/review-codex.md`.

| Id | Severity | File | Finding |
|---|---|---|---|
| x1 | blocking | src/venimapping_camera/src/acquisition_controller.cpp | A request can return a gateway error after shutdown has started. |
| x2 | blocking | src/venimapping_camera/src/acquisition_controller.cpp | Shutdown can wait through four gateway timeouts. |
| x3 | blocking | src/venimapping_camera/src/acquisition_controller.cpp | A failed start with driver error -3 can trigger another stop on the unreachable camera. |
| x4 | blocking | src/venimapping_camera/src/acquisition_support/lease_link.hpp | An overlapping feed request can reuse the old stream before the worker handles its last release. |
| x5 | blocking | src/venimapping_camera/src/acquisition_controller.cpp | A new request can enter the queue after the worker records an init failure. |
| x6 | minor | src/venimapping_camera/src/acquisition_controller.cpp | Worker shutdown closes the request queue before closing its live subscriptions. |
| x7 | major | src/venimapping_camera/src/acquisition_controller.cpp | A status snapshot can report a streaming controller with zero leases during shutdown. |
| x8 | major | src/venimapping_camera/src/acquisition_controller.cpp | The match loop accepts a publisher that first appears after the 1000 ms limit. |
| x9 | minor | src/venimapping_camera/src/acquisition_controller.cpp | The controller records the admission return time instead of the call time. |
| x10 | major | src/venimapping_camera/src/acquisition_controller.cpp | A large negative feed deadline can overflow during conversion to steady-clock ticks. |
| x11 | major | src/venimapping_camera/src/acquisition_support/profile_readback.cpp | A corrective selector timeout skips the required TriggerMode write even when the selector change applied. |
| x12 | minor | src/venimapping_camera/src/acquisition_support/profile_readback.cpp | Mismatch text can identify the wrong failed write. |
| x13 | major | src/venimapping_camera/test/fakes/fake_camera_gateway.cpp | Scripts can override the fake camera rules for transitional streams and locked features. |
| x14 | major | src/venimapping_camera/test/fakes/fake_camera_gateway.cpp | The gateway fake cannot return some results supplied by a method script. |
| x15 | blocking | src/venimapping_camera/test/acquisition_controller_test.cpp | The repeated feed-destruction case can hang on a shutdown or release deadlock. |
| x16 | major | src/venimapping_camera/test/acquisition_controller_test.cpp | Two recovery cases can pass when the controller returns the start error before reconciliation finishes. |
| x17 | major | src/venimapping_camera/test/acquisition_controller_test.cpp | ExpiredBeforeStart can pass when admission stays open until the last lease release. |
| x18 | major | src/venimapping_camera/test/acquisition_controller_test.cpp | WriteErrorReadbackDecides can pass when a timeout bypasses the second readback. |
| x19 | major | src/venimapping_camera/test/acquisition_controller_test.cpp | FeedOpenDeadline accepts cleanup while the delayed start call is still running. |
| x20 | major | src/venimapping_camera/test/acquisition_controller_test.cpp | ShutdownBeforeStart accepts callers that returned kFeedClosed before shutdown. |
| x21 | major | src/venimapping_camera/test/acquisition_controller_test.cpp | DestroyWithPendingRequest can destroy the controller before the caller enters feed_open. |
| x22 | major | src/venimapping_camera/test/acquisition_controller_test.cpp | Shutdown can pass when a consumer stays blocked through the entire stream_stop call. |
| x23 | minor | src/venimapping_camera/test/acquisition_controller_test.cpp | InitFailureWithShutdown accepts a different gateway error from the one WorkerInit returned. |
| x24 | minor | src/venimapping_camera/test/acquisition_controller_test.cpp | The joined-before-start case waits up to 2000 ms for a call with a 100 ms abort limit. |
| x25 | minor | src/venimapping_camera/test/acquisition_controller_test.cpp | The controller tests use std::unexpected without including <expected>. |
| x26 | minor | src/venimapping_camera/test/fakes/fake_frame_source.cpp | The fake frame source uses std::unexpected without including <expected>. |

### Claude review

Stage review-claude, status done. The review is in `docs/architecture/image-acquisition-step-5/output/review-claude.md`.

| Id | Severity | File | Finding |
|---|---|---|---|
| c1 | major | src/venimapping_camera/test/acquisition_controller_test.cpp | Controller.StartFailReconciled does not reliably fail without the reconciliation stop, because the last-release stop gives the same close_admission and stream_stop order, an empty last_reconciliation, and the state kIdle. |
| c2 | minor | src/venimapping_camera/test/acquisition_controller_test.cpp | Controller.ExpiredBeforeStart does not fail when the check point before stream_start makes no close_admission call, because the last-release close_admission also satisfies its log and admission_open checks. |
| c3 | major | src/venimapping_camera/test/fakes/fake_camera_gateway.cpp | FakeCameraGateway cannot script a false result for connection_status, so the step 7 cases WedgeCleared and SilenceToOutage cannot run, and steps 6 and 7 may not change the fake files. |
| c4 | minor | src/venimapping_camera/test/acquisition_controller_test.cpp | FeedDestroyDuringShutdown, Shutdown, and FeedMoveAssignIntoLive wait in go.wait, join, or shutdown with no limit, so a deadlock hangs the suite until the ctest timeout. |

## Differences from the design

1. The build uses `--symlink-install`, as the project README does.
2. Each harness stage runs with `ROS_DOMAIN_ID=42`, `ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST`, because `colcon test` also runs the step 4 adapter test, which makes ROS nodes. The design does not name a test domain.
3. `test_acquisition_controller` must pass 5 more runs in a row, each read from its own gtest XML, because the controller tests run in real time with a 50 ms tolerance (decision D4).
4. A gtest case passes only when its result is in the gtest XML and passed. A missing, skipped, or disabled case fails. `test_acquisition_controller` must hold the 33 step 5 cases and no other case.
5. The no-ROS check configures the package in a scratch folder of the run folder. It reads `LINK_LIBRARIES` after the whole `CMakeLists.txt` ran, the compile commands of the acquisition target, and a CMake trace that shows that the configure-time check of the step 5 block ran (decision D3).
6. The sanitizer test runs use `setarch x86_64 -R` for both sanitizers.
7. The runner counts warnings in a full build of the package in a fresh build folder in the run folder, at the run base and after each change. Only files of the package count.
