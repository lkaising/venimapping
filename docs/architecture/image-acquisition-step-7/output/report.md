# Step 7 report

The runner writes this file from the results of the checks. Each check has a fixed pass rule in `docs/architecture/image-acquisition-step-7/` and `docs/architecture/image-acquisition-harness/`.

- Written: 2026-12-10T03:38:27-05:00
- Run base commit: `fc45ea1b338`
- Warning baseline stage: logs in `docs/architecture/image-acquisition-step-7/output/warnings/baseline-a1`
- Build and test stage: build-5, logs in `docs/architecture/image-acquisition-step-7/output/colcon/build-5-a1`
- Sanitize stage: sanitize-2, logs in `docs/architecture/image-acquisition-step-7/output/sanitize/sanitize-2-a1`
- Clang-tidy stage: tidy-2, logs in `docs/architecture/image-acquisition-step-7/output/tidy/tidy-2-a1`
- Include audit stage: includes-1, logs in `docs/architecture/image-acquisition-step-7/output/includes/includes-1-a1`
- Test environment: `ROS_DOMAIN_ID=42`, `ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST`

## Exit check

| Design check | Text | Harness check | Result | Key output |
|---|---|---|---|---|
| Step 7, check 1 and 2 | The 16 step 7 cases, all 43 step 5 and step 6 design cases, and the 28 earlier cases pass. | build | PASS | colcon build --packages-select venimapping_camera ended with exit 0 |
| Step 7, check 1 and 2 | The 16 step 7 cases, all 43 step 5 and step 6 design cases, and the 28 earlier cases pass. | test | PASS | colcon test exit 0, test-result exit 0, Summary: 115 tests, 0 errors, 0 failures, 0 skipped, AcquisitionError, ImageFrame, Fanout, Adapter, Controller, ControllerStress results found: True |
| Step 7, check 1 and 2 | The 16 step 7 cases, all 43 step 5 and step 6 design cases, and the 28 earlier cases pass. | test-env | PASS | the tests run with ROS_DOMAIN_ID=42, ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST |
| Step 7, check 1 and 2 | The 16 step 7 cases, all 43 step 5 and step 6 design cases, and the 28 earlier cases pass. | no-driver | PASS | no driver process before or after colcon test |
| Step 7, check 1 and 2 | The 16 step 7 cases, all 43 step 5 and step 6 design cases, and the 28 earlier cases pass. | controller-cases | PASS | each of the 59 required cases passed |
| Step 7, check 1 and 2 | The 16 step 7 cases, all 43 step 5 and step 6 design cases, and the 28 earlier cases pass. | earlier-cases | PASS | each of the 28 required cases passed |
| Step 7, check 3 | `test_acquisition_controller_stress` passes all 22 required cases, including updated `OptionValidation` and `RandomizedChaos`, `SilenceThresholdScaling`, and `RecoveryLingerShutdownRace`. | stress-cases | PASS | each of the 22 required cases passed |
| Step 7, check 4 | `test_acquisition_controller` finishes in less than 30 s in the plain main run and in each of the 5 plain repeat runs. | controller-runtime | PASS | main 21.379 s; repeats [21.369 s, 21.377 s, 21.365 s, 21.368 s, 21.367 s] (all < 30.0 s) |
| Step 7, check 5 | Both `test_acquisition_controller` and `test_acquisition_controller_stress` pass 5x repeats, ThreadSanitizer, and AddressSanitizer. | repeat | PASS | test_acquisition_controller passed 5 runs in a row (XML in repeat/test_acquisition_controller/); test_acquisition_controller_stress passed 5 runs in a row (XML in repeat/test_acquisition_controller_stress/) |
| Step 7, check 5 | Both `test_acquisition_controller` and `test_acquisition_controller_stress` pass 5x repeats, ThreadSanitizer, and AddressSanitizer. | tsan | PASS | each of the 81 required cases passed under ThreadSanitizer, with no report (info only: controller 26.102 s, stress 13.386 s) |
| Step 7, check 5 | Both `test_acquisition_controller` and `test_acquisition_controller_stress` pass 5x repeats, ThreadSanitizer, and AddressSanitizer. | asan | PASS | each of the 81 required cases passed under AddressSanitizer, with no report (info only: controller 26.157 s, stress 13.673 s) |
| Step 7, check 6 | `scripts/tidy.sh check` and `scripts/audit-includes.sh` pass with zero findings. | clang-tidy | PASS | clang-tidy reported no findings |
| Step 7, check 6 | `scripts/tidy.sh check` and `scripts/audit-includes.sh` pass with zero findings. | include audit | PASS | include audit reported no findings |

## Harness additions

| Check | Rule | Result | Key output |
|---|---|---|---|
| no-ros | Regression: the acquisition target builds with no ROS include path and links no `rclcpp` | PASS | the configure-time check ran (line 124: get_target_property(_acquisition_links venimapping_camera_acquisition LINK_LIBRARIES)); LINK_LIBRARIES of venimapping_camera_acquisition is venimapping_camera_gateway_api;venimapping_camera_frame_api; the 5 compile commands of venimapping_camera_acquisition have no ROS include path |
| consumer | Regression: `test/installed_consumer` configures and builds against `install/setup.bash` with no undefined symbol | PASS | src/venimapping_camera/test/installed_consumer configured and built in the scratch folder consumer/ of the run folder with no undefined symbol |
| cmake | Scope: `CMakeLists.txt` is unchanged unless optional `src/acquisition_support/stream_recovery.cpp` was added to `venimapping_camera_acquisition` | PASS | src/venimapping_camera/CMakeLists.txt matches the run base |
| header-scope | Scope: `acquisition_controller.hpp` has comment-only changes vs the run base | PASS | src/venimapping_camera/include/venimapping_camera/acquisition_controller.hpp has comment-only changes |
| suppression | Scope: no `NOLINT`, warning pragma, disabled test, or skipped test in step 7 files | PASS | the step 7 files have no NOLINT, no warning pragma, and no disabled or skipped test |
| warnings | No new compiler warning above the run base | PASS | no new warning: 0 in the package files, 0 at the run base |

## Runtime summary

The `< 30.0 s` gate applies only to plain `test_acquisition_controller` runs. Stress and sanitizer times are recorded for information only.

| Run | Target | Mode | Gtest time | Gated |
|---|---|---|---|---|
| main | `test_acquisition_controller` | plain | 21.379 s | yes (< 30.0 s) |
| repeat 1 | `test_acquisition_controller` | plain | 21.369 s | yes (< 30.0 s) |
| repeat 2 | `test_acquisition_controller` | plain | 21.377 s | yes (< 30.0 s) |
| repeat 3 | `test_acquisition_controller` | plain | 21.365 s | yes (< 30.0 s) |
| repeat 4 | `test_acquisition_controller` | plain | 21.368 s | yes (< 30.0 s) |
| repeat 5 | `test_acquisition_controller` | plain | 21.367 s | yes (< 30.0 s) |
| main | `test_acquisition_controller_stress` | plain | 11.739 s | no (info only) |
| sanitize | `test_acquisition_controller` | ThreadSanitizer | 26.102 s | no (info only) |
| sanitize | `test_acquisition_controller_stress` | ThreadSanitizer | 13.386 s | no (info only) |
| sanitize | `test_acquisition_controller` | AddressSanitizer | 26.157 s | no (info only) |
| sanitize | `test_acquisition_controller_stress` | AddressSanitizer | 13.673 s | no (info only) |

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
| test_acquisition_controller | Controller.LeaseCount | passed | passed | passed |
| test_acquisition_controller | Controller.WarmFreshness | passed | passed | passed |
| test_acquisition_controller | Controller.InFlightFrameSkipped | passed | passed | passed |
| test_acquisition_controller | Controller.FrameAfterDeadlineRejected | passed | passed | passed |
| test_acquisition_controller | Controller.DeadlinePassed | passed | passed | passed |
| test_acquisition_controller | Controller.ExpiredInQueue | passed | passed | passed |
| test_acquisition_controller | Controller.ExpiredDuringMatch | passed | passed | passed |
| test_acquisition_controller | Controller.StopOutsideDeadline | passed | passed | passed |
| test_acquisition_controller | Controller.StartFailReconciled | passed | passed | passed |
| test_acquisition_controller | Controller.FirstErrorMinus15 | passed | passed | passed |
| test_acquisition_controller | Controller.WedgeOnStartTimeout | passed | passed | passed |
| test_acquisition_controller | Controller.WedgeOnStopFailure | passed | passed | passed |
| test_acquisition_controller | Controller.StartFailClearsQueue | passed | passed | passed |
| test_acquisition_controller | Controller.ConsumerDuringFailingStart | passed | passed | passed |
| test_acquisition_controller | Controller.NoUserStopFails | passed | passed | passed |
| test_acquisition_controller | Controller.WedgeCleared | passed | passed | passed |
| test_acquisition_controller | Controller.WedgePollErrorKeepsWedge | passed | passed | passed |
| test_acquisition_controller | Controller.WedgeConfirmMinus3 | passed | passed | passed |
| test_acquisition_controller | Controller.SilenceToOutage | passed | passed | passed |
| test_acquisition_controller | Controller.ConnectionUnknown | passed | passed | passed |
| test_acquisition_controller | Controller.RequestDuringOutage | passed | passed | passed |
| test_acquisition_controller | Controller.ReconnectNewEpoch | passed | passed | passed |
| test_acquisition_controller | Controller.ReconnectProfileChanged | passed | passed | passed |
| test_acquisition_controller | Controller.ReconnectNoRestart | passed | passed | passed |
| test_acquisition_controller | Controller.Stall | passed | passed | passed |
| test_acquisition_controller | Controller.FaultedRetry | passed | passed | passed |
| test_acquisition_controller | Controller.NoUserStreamStopped | passed | passed | passed |
| test_acquisition_controller | Controller.Linger | passed | passed | passed |
| test_acquisition_controller | Controller.QueuedBeforeStart | passed | passed | passed |
| test_acquisition_controller | Controller.InitFailure | passed | passed | passed |
| test_acquisition_controller | Controller.ShutdownFromInit | passed | passed | passed |
| test_acquisition_controller | Controller.ShutdownBeforeStart | passed | passed | passed |
| test_acquisition_controller | Controller.StartShutdownOverlap | passed | passed | passed |
| test_acquisition_controller | Controller.InitFailureWithShutdown | passed | passed | passed |
| test_acquisition_controller | Controller.ShutdownFromInitWithWaiter | passed | passed | passed |
| test_acquisition_controller | Controller.ShutdownJoinedBeforeStartReads | passed | passed | passed |
| test_acquisition_controller | Controller.Shutdown | passed | passed | passed |
| test_acquisition_controller | Controller.ShutdownWakesGetImage | passed | passed | passed |
| test_acquisition_controller | Controller.DestroyWithPendingRequest | passed | passed | passed |
| test_acquisition_controller | Controller.FeedOutlivesController | passed | passed | passed |
| test_acquisition_controller | Controller.FeedDestroyDuringShutdown | passed | passed | passed |
| test_acquisition_controller | Controller.FeedMoveAssignIntoLive | passed | passed | passed |
| test_acquisition_controller | Controller.FeedCloseThenDestroy | passed | passed | passed |
| test_acquisition_controller_stress | ControllerStress.TakeCloseConcurrent | passed | passed | passed |
| test_acquisition_controller_stress | ControllerStress.ShutdownSweep | passed | passed | passed |
| test_acquisition_controller_stress | ControllerStress.OptionValidation | passed | passed | passed |
| test_acquisition_controller_stress | ControllerStress.DuplicateAndEmptyStart | passed | passed | passed |
| test_acquisition_controller_stress | ControllerStress.EmptyFeedAndBadOptions | passed | passed | passed |
| test_acquisition_controller_stress | ControllerStress.DriverNotFound | passed | passed | passed |
| test_acquisition_controller_stress | ControllerStress.CreatedConcurrentShutdown | passed | passed | passed |
| test_acquisition_controller_stress | ControllerStress.DestroyDuringPost | passed | passed | passed |
| test_acquisition_controller_stress | ControllerStress.CloseVsOpenRace | passed | passed | passed |
| test_acquisition_controller_stress | ControllerStress.RecoveryChecksShutdown | passed | passed | passed |
| test_acquisition_controller_stress | ControllerStress.TriggerSelectorDriverRefusalSkipsMode | passed | passed | passed |
| test_acquisition_controller_stress | ControllerStress.TriggerSelectorTimeoutContinues | passed | passed | passed |
| test_acquisition_controller_stress | ControllerStress.GetImageBusyMessage | passed | passed | passed |
| test_acquisition_controller_stress | ControllerStress.WedgeMessageNamesBothErrors | passed | passed | passed |
| test_acquisition_controller_stress | ControllerStress.ShutdownFalseWedgeStopsStream | passed | passed | passed |
| test_acquisition_controller_stress | ControllerStress.ShutdownDuringReconciliation | passed | passed | passed |
| test_acquisition_controller_stress | ControllerStress.ShutdownTrueWedgeKeepsLastError | passed | passed | passed |
| test_acquisition_controller_stress | ControllerStress.ColdStartFailureMatrix | passed | passed | passed |
| test_acquisition_controller_stress | ControllerStress.RandomizedChaos | passed | passed | passed |
| test_acquisition_controller_stress | ControllerStress.GetImageShutdownDestroyRace | passed | passed | passed |
| test_acquisition_controller_stress | ControllerStress.SilenceThresholdScaling | passed | passed | passed |
| test_acquisition_controller_stress | ControllerStress.RecoveryLingerShutdownRace | passed | passed | passed |

## Repeated controller runs

### `test_acquisition_controller`

`test_acquisition_controller` ran 5 of 5 runs. The XML of each run is in `repeat/test_acquisition_controller/` of the build logs.

| Run | Exit | Seconds | Cases passed |
|---|---|---|---|
| 1 | 0 | 21.88 | 59 of 59 |
| 2 | 0 | 21.87 | 59 of 59 |
| 3 | 0 | 21.88 | 59 of 59 |
| 4 | 0 | 21.87 | 59 of 59 |
| 5 | 0 | 21.88 | 59 of 59 |

### `test_acquisition_controller_stress`

`test_acquisition_controller_stress` ran 5 of 5 runs. The XML of each run is in `repeat/test_acquisition_controller_stress/` of the build logs.

| Run | Exit | Seconds | Cases passed |
|---|---|---|---|
| 1 | 0 | 12.21 | 22 of 22 |
| 2 | 0 | 12.23 | 22 of 22 |
| 3 | 0 | 12.25 | 22 of 22 |
| 4 | 0 | 12.22 | 22 of 22 |
| 5 | 0 | 12.0 | 22 of 22 |


## Static checks

| Tool | Stage | Result | Findings | Summary |
|---|---|---|---|---|
| clang-tidy | tidy-2 | PASS | 0 | `docs/architecture/image-acquisition-step-7/output/tidy-findings.md` |
| include audit | includes-1 | PASS | 0 | `docs/architecture/image-acquisition-step-7/output/include-findings.md` |

## Compiler warnings

Warnings in the package files: 0 in the run base build, 0 in the last build.


## Repairs

| Stage | Tool | Failed check | Result that started it |
|---|---|---|---|
| repair-1 | claude (work) | build-1 | build: colcon build --packages-select venimapping_camera ended with exit 2 |
| repair-2 | codex | build-2 | test: colcon test exit 1, test-result exit 1, Summary: 115 tests, 0 errors, 2 failures, 0 skipped, AcquisitionError, ImageFrame, Fanout, Adapter, Controller, ControllerStress results found: True; stress-cases: 1 of 22 required cases did not pass: ControllerStress.RandomizedChaos failed; repeat: test_acquisition_controller_stress failed in run 1 of 5 (exit 1): ControllerStress.RandomizedChaos faile |
| repair-3 | gemini | tidy-1 | clang-tidy reported 3 findings: src/venimapping_camera/src/acquisition_support/stream_session.cpp:368 bugprone-unchecked-optional-access; src/venimapping_camera/src/acquisition_support/stream_session.cpp:423 bugprone-unchecked-optional-access; src/venimapping_camera/test/acquisition_controller_stress_test.cpp:1102 misc-const-correctness |

Repair rounds used: build 2, sanitize 0, static 1.

## Reviews

Codex, Claude, and Gemini reviewed the step 7 changes, each without the files of the others. Claude answered each finding in stage fix (status done). The answers are in `docs/architecture/image-acquisition-step-7/output/fixes.md`. Each review lists findings that ask for more than the design under "Out of scope" in its `.md` file.

### Codex review

Stage review-codex, status done. The review is in `docs/architecture/image-acquisition-step-7/output/review-codex.md`.

| Id | Severity | File | Finding |
|---|---|---|---|
| x1 | blocking | src/venimapping_camera/src/acquisition_support/stream_session.cpp | A corrective stop in `kIdle` leaves the no-user frame count stale. |
| x2 | blocking | src/venimapping_camera/src/acquisition_support/stream_session.cpp | A reconnect readback failure can leave the stop confirmed after the camera disappears. |
| x3 | major | src/venimapping_camera/src/acquisition_support/stream_session.cpp | Frames that arrive after `start()` returns can disappear into the initial idle count. |
| x4 | major | src/venimapping_camera/src/acquisition_support/stream_session.cpp | Slow gateway replies stretch the 250 ms outage and wedge poll period. |
| x5 | major | src/venimapping_camera/src/acquisition_support/stream_session.cpp | A corrective write error can hide the error that put recovery into `kFaulted`. |
| x6 | major | src/venimapping_camera/src/acquisition_support/stream_session.cpp | A request can expire during the new statistics read and still open admission. |
| x7 | major | src/venimapping_camera/src/acquisition_support/stream_session.cpp | Shutdown during a failed stall stop can leave feed consumers waiting through another gateway timeout. |
| x8 | major | src/venimapping_camera/src/acquisition_support/stream_session.cpp | After a successful wedge confirmation, a live feed can receive a frame while status still reports `kWedged`. |
| x9 | blocking | src/venimapping_camera/test/acquisition_controller_stress_test.cpp | The two linger races schedule every competing action before the 20 ms deadline. |
| x10 | major | src/venimapping_camera/test/acquisition_controller_stress_test.cpp | The chaos rounds can finish without consuming any scripted connection fault. |
| x11 | minor | src/venimapping_camera/test/controller_recovery_test.cpp | `ReconnectNewEpoch` accepts an implementation that reuses the first epoch's stamp boundary. |
| x12 | minor | src/venimapping_camera/test/controller_recovery_test.cpp | `RequestDuringOutage` does not establish that the second image request attached during the outage. |
| x13 | minor | src/venimapping_camera/test/controller_recovery_test.cpp | `WedgePollErrorKeepsWedge` can pass if the timeout alone triggers the confirmation stop. |
| x14 | minor | src/venimapping_camera/test/controller_recovery_test.cpp | `Stall` can pass if the worker leaves admission closed or never returns to `kStreaming`. |
| x15 | minor | src/venimapping_camera/test/acquisition_controller_stress_test.cpp | The wedge poll teardown run can pass without an in-flight poll or a shutdown stop. |
| x16 | minor | src/venimapping_camera/test/acquisition_controller_stress_test.cpp | The stall shutdown checks accept a recovery that continues through shutdown. |
| x17 | minor | src/venimapping_camera/test/controller_recovery_test.cpp | `ConsumerDuringFailingStart` does not verify that frame F belongs to a new stall epoch. |
| x18 | minor | src/venimapping_camera/test/controller_recovery_test.cpp | `ReconnectNoRestart` can pass if a connection poll stays armed during the first-frame wait. |
| x19 | minor | src/venimapping_camera/src/acquisition_support/stream_session.cpp | The linger clamp extends one representable deadline to the maximum time point. |
| x20 | minor | src/venimapping_camera/test/controller_recovery_test.cpp | The next wedge poll can miss the 300 ms limit and still pass. |

### Claude review

Stage review-claude, status done. The review is in `docs/architecture/image-acquisition-step-7/output/review-claude.md`.

| Id | Severity | File | Finding |
|---|---|---|---|
| c1 | major | src/venimapping_camera/test/acquisition_controller_stress_test.cpp | The connection_status faults added to RandomizedChaos never reach the controller, because each 150 ms churn ends before any silence check or 250 ms poll can call connection_status. |
| c2 | major | src/venimapping_camera/test/acquisition_controller_stress_test.cpp | RecoveryLingerShutdownRace scenarios 1 and 2 use offsets of 0 to 11 ms against a 20 ms linger, so no request or teardown ever comes at or after the linger deadline. |
| c3 | minor | src/venimapping_camera/src/acquisition_support/stream_session.cpp | serve() reads the no-user baseline after record_init_result() lets start() return, so frames injected right after start() can enter the baseline and NoUserStreamStopped or NoUserStopFails can fail. |
| c4 | minor | src/venimapping_camera/src/acquisition_support/stream_session.cpp | A confirmed corrective stop in correct_profile() during a kIdle start that then fails before stream_start does not re-read the no-user baseline, so the next tick can make a second stream_stop. |
| c5 | minor | src/venimapping_camera/test/controller_recovery_test.cpp | ReconnectNewEpoch discards an old-stamp frame whose stamp equals both the epoch 1 and epoch 2 boundaries, so the check does not show that the reconnect moved the admission boundary. |

### Gemini review

Stage review-gemini, status done. The review is in `docs/architecture/image-acquisition-step-7/output/review-gemini.md`.

| Id | Severity | File | Finding |
|---|---|---|---|
| g1 | blocking | src/venimapping_camera/test/controller_recovery_test.cpp | Controller.FaultedRetry declares local variable status without const at line 586, which fails clang-tidy misc-const-correctness and scripts/tidy.sh check. |
| g2 | major | src/venimapping_camera/src/acquisition_support/stream_session.cpp | StreamSession::correct_profile() confirms a stop in kIdle without refreshing idle_frames_baseline_, so a failed start sequence triggers a spurious no-user stream_stop() on the next tick. |
| g3 | major | src/venimapping_camera/test/acquisition_controller_stress_test.cpp | RecoveryLingerShutdownRace scenarios 1 and 2 sleep run % 30 ms for run 0 to 11, which never reaches the 20 ms kRaceLinger deadline. |
| g4 | minor | src/venimapping_camera/test/controller_recovery_test.cpp | Controller.RequestDuringOutage injects a single frame after reconnect without waiting for the second get_image subscription to enter take(). |
| g5 | minor | src/venimapping_camera/test/acquisition_controller_stress_test.cpp | RecoveryLingerShutdownRace scenario 4 omits delay(GatewayMethod::kConnectionStatus, kBlockedCall) when in_confirmation is false, so teardown runs after the poll returns. |

## Differences from the design

1. The build uses `--symlink-install`, as the project README does.
2. Each harness stage runs with `ROS_DOMAIN_ID=42`, `ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST`, because `colcon test` also runs the step 4 adapter test, which makes ROS nodes.
3. Both `test_acquisition_controller` (59 exact cases) and `test_acquisition_controller_stress` (22 required cases) run 5 times in a row and under both ThreadSanitizer and AddressSanitizer.
4. The `< 30 s` runtime gate applies only to `test_acquisition_controller` in the plain main run and in each of the 5 plain repeat runs. Sanitizer runtimes are recorded for information only.
5. A gtest case passes only when its result is in the gtest XML and passed. A missing, skipped, or disabled case fails. `test_acquisition_controller` holds no case outside the 59 design cases for steps 5, 6, and 7.
6. The sanitizer test runs use `setarch x86_64 -R` with `TSAN_OPTIONS` and `ASAN_OPTIONS`.
7. Any static repair from `tidy` or `includes` reruns the full build, tests, repeated runs, sanitizers, and static gates before the report.
8. The runner counts warnings in a full build of the package in a fresh build folder in the run folder, at the run base and after each change. Only files of the package count.
