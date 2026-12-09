# Step 6 report

The runner writes this file from the results of the checks. Each check has a fixed pass rule in `docs/architecture/image-acquisition-step-6/` and `docs/architecture/image-acquisition-harness/`.

- Written: 2026-12-09T02:56:46-05:00
- Run base commit: `de04e354236`
- Warning baseline stage: logs in `docs/architecture/image-acquisition-step-6/output/warnings/baseline-a1`
- Build and test stage: build-2, logs in `docs/architecture/image-acquisition-step-6/output/colcon/build-2-a1`
- Sanitize stage: sanitize-1, logs in `docs/architecture/image-acquisition-step-6/output/sanitize/sanitize-1-a1`
- Clang-tidy stage: tidy-1, logs in `docs/architecture/image-acquisition-step-6/output/tidy/tidy-1-a1`
- Include audit stage: includes-1, logs in `docs/architecture/image-acquisition-step-6/output/includes/includes-1-a1`
- Test environment: `ROS_DOMAIN_ID=42`, `ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST`

## Exit check

| Design check | Text | Harness check | Result | Key output |
|---|---|---|---|---|
| Step 6, check 1 and 2 | The 11 step 6 cases, all 33 step 5 design cases, and the 28 earlier cases pass. | build | PASS | colcon build --packages-select venimapping_camera ended with exit 0 |
| Step 6, check 1 and 2 | The 11 step 6 cases, all 33 step 5 design cases, and the 28 earlier cases pass. | test | PASS | colcon test exit 0, test-result exit 0, Summary: 97 tests, 0 errors, 0 failures, 0 skipped, AcquisitionError, ImageFrame, Fanout, Adapter, Controller, ControllerStress results found: True |
| Step 6, check 1 and 2 | The 11 step 6 cases, all 33 step 5 design cases, and the 28 earlier cases pass. | test-env | PASS | the tests run with ROS_DOMAIN_ID=42, ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST |
| Step 6, check 1 and 2 | The 11 step 6 cases, all 33 step 5 design cases, and the 28 earlier cases pass. | no-driver | PASS | no driver process before or after colcon test |
| Step 6, check 1 and 2 | The 11 step 6 cases, all 33 step 5 design cases, and the 28 earlier cases pass. | controller-cases | PASS | each of the 43 required cases passed |
| Step 6, check 1 and 2 | The 11 step 6 cases, all 33 step 5 design cases, and the 28 earlier cases pass. | earlier-cases | PASS | each of the 28 required cases passed |
| Step 6, check 3 | `test_acquisition_controller_stress` passes with `get_image` in `RandomizedChaos` and `ControllerStress.GetImageShutdownDestroyRace`. | stress-cases | PASS | each of the 20 required cases passed |
| Step 6, check 3 | `test_acquisition_controller_stress` passes with `get_image` in `RandomizedChaos` and `ControllerStress.GetImageShutdownDestroyRace`. | chaos-get-image | PASS | ControllerStress.RandomizedChaos in src/venimapping_camera/test/acquisition_controller_stress_test.cpp calls get_image |
| Step 6, check 4 | Both `test_acquisition_controller` and `test_acquisition_controller_stress` pass 5x repeats, ThreadSanitizer, and AddressSanitizer. | repeat | PASS | test_acquisition_controller passed 5 runs in a row (XML in repeat/test_acquisition_controller/); test_acquisition_controller_stress passed 5 runs in a row (XML in repeat/test_acquisition_controller_stress/) |
| Step 6, check 4 | Both `test_acquisition_controller` and `test_acquisition_controller_stress` pass 5x repeats, ThreadSanitizer, and AddressSanitizer. | tsan | PASS | each of the 63 required cases passed under ThreadSanitizer, with no report |
| Step 6, check 4 | Both `test_acquisition_controller` and `test_acquisition_controller_stress` pass 5x repeats, ThreadSanitizer, and AddressSanitizer. | asan | PASS | each of the 63 required cases passed under AddressSanitizer, with no report |
| Step 6, check 5 | `scripts/tidy.sh check` and `scripts/audit-includes.sh` pass with zero findings. | clang-tidy | PASS | clang-tidy reported no findings |
| Step 6, check 5 | `scripts/tidy.sh check` and `scripts/audit-includes.sh` pass with zero findings. | include audit | PASS | include audit reported no findings |

## Harness additions

| Check | Rule | Result | Key output |
|---|---|---|---|
| no-ros | Regression: the acquisition target builds with no ROS include path and links no `rclcpp` | PASS | the configure-time check ran (line 124: get_target_property(_acquisition_links venimapping_camera_acquisition LINK_LIBRARIES)); LINK_LIBRARIES of venimapping_camera_acquisition is venimapping_camera_gateway_api;venimapping_camera_frame_api; the 5 compile commands of venimapping_camera_acquisition have no ROS include path |
| consumer | Regression: `test/installed_consumer` configures and builds against `install/setup.bash` with no undefined symbol | PASS | src/venimapping_camera/test/installed_consumer configured and built in the scratch folder consumer/ of the run folder with no undefined symbol |
| cmake | Scope: `CMakeLists.txt` is unchanged or only removes the fixed `33` count from the design cases comment | PASS | src/venimapping_camera/CMakeLists.txt only removed the fixed '33' count from the design cases comment |
| header-scope | Section 13, step 6: `acquisition_controller.hpp` declares `GetImageOptions` and `get_image` | PASS | src/venimapping_camera/include/venimapping_camera/acquisition_controller.hpp declares GetImageOptions and get_image |
| suppression | Scope: no `NOLINT`, warning pragma, disabled test, or skipped test in step 6 files | PASS | the step 6 files have no NOLINT, no warning pragma, and no disabled or skipped test |
| warnings | No new compiler warning above the run base | PASS | no new warning: 0 in the package files, 0 at the run base |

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

## Repeated controller runs

### `test_acquisition_controller`

`test_acquisition_controller` ran 5 of 5 runs. The XML of each run is in `repeat/test_acquisition_controller/` of the build logs.

| Run | Exit | Seconds | Cases passed |
|---|---|---|---|
| 1 | 0 | 9.49 | 43 of 43 |
| 2 | 0 | 9.53 | 43 of 43 |
| 3 | 0 | 9.54 | 43 of 43 |
| 4 | 0 | 9.49 | 43 of 43 |
| 5 | 0 | 9.48 | 43 of 43 |

### `test_acquisition_controller_stress`

`test_acquisition_controller_stress` ran 5 of 5 runs. The XML of each run is in `repeat/test_acquisition_controller_stress/` of the build logs.

| Run | Exit | Seconds | Cases passed |
|---|---|---|---|
| 1 | 0 | 4.94 | 20 of 20 |
| 2 | 0 | 4.95 | 20 of 20 |
| 3 | 0 | 4.95 | 20 of 20 |
| 4 | 0 | 4.92 | 20 of 20 |
| 5 | 0 | 4.93 | 20 of 20 |


## Static checks

| Tool | Stage | Result | Findings | Summary |
|---|---|---|---|---|
| clang-tidy | tidy-1 | PASS | 0 | `docs/architecture/image-acquisition-step-6/output/tidy-findings.md` |
| include audit | includes-1 | PASS | 0 | `docs/architecture/image-acquisition-step-6/output/include-findings.md` |

## Compiler warnings

Warnings in the package files: 0 in the run base build, 0 in the last build.


## Repairs

No check failed, so no repair ran.

## Reviews

Codex, Claude, and Gemini reviewed the step 6 changes, each without the files of the others. Claude answered each finding in stage fix (status done). The answers are in `docs/architecture/image-acquisition-step-6/output/fixes.md`. Each review lists findings that ask for more than the design under "Out of scope" in its `.md` file.

### Codex review

Stage review-codex, status done. The review is in `docs/architecture/image-acquisition-step-6/output/review-codex.md`.

| Id | Severity | File | Finding |
|---|---|---|---|
| x1 | major | src/venimapping_camera/test/acquisition_controller_stress_test.cpp | RandomizedChaos accepts two image leases when no feed is open. |
| x2 | major | src/venimapping_camera/test/controller_leases_deadlines_test.cpp | FrameAfterDeadlineRejected can inject its frame before the caller's deadline. |
| x3 | major | src/venimapping_camera/test/controller_leases_deadlines_test.cpp | ExpiredDuringMatch can pass with match polls after 310 ms. |
| x4 | major | src/venimapping_camera/test/controller_leases_deadlines_test.cpp | DeadlinePassed can hang on the missing deadline it must detect. |
| x5 | major | src/venimapping_camera/test/acquisition_controller_stress_test.cpp | A stuck image caller can block RandomizedChaos teardown indefinitely. |
| x6 | minor | src/venimapping_camera/test/acquisition_controller_stress_test.cpp | The cold destruction race can pass after both requests have left the worker queue. |
| x7 | minor | src/venimapping_camera/test/controller_lifecycle_test.cpp | FeedCloseThenDestroy can miss a destructor that posts a second release. |
| x8 | minor | src/venimapping_camera/test/controller_leases_deadlines_test.cpp | StopOutsideDeadline can reject a caller that returned before the stop ended. |
| x9 | minor | src/venimapping_camera/test/acquisition_controller_stress_test.cpp | The shutdown check in RandomizedChaos passes even if no image call starts after shutdown. |
| x10 | minor | src/venimapping_camera/test/acquisition_controller_stress_test.cpp | EmptyFeedAndBadOptions can miss gateway calls from requests with nonpositive deadlines. |
| x11 | minor | src/venimapping_camera/include/venimapping_camera/acquisition_controller.hpp | The public contract tells callers that every unsuccessful get_image returns kDeadlinePassed. |

### Claude review

Stage review-claude, status done. The review is in `docs/architecture/image-acquisition-step-6/output/review-claude.md`.

| Id | Severity | File | Finding |
|---|---|---|---|
| c1 | minor | src/venimapping_camera/test/acquisition_controller_stress_test.cpp | ControllerStress.RandomizedChaos never checks for a single get_image lease, so two concurrent get_image leases with no live feed pass; a sound check is to fail when two successful get_image calls return the same receive_seq. |
| c2 | minor | src/venimapping_camera/test/controller_leases_deadlines_test.cpp | Controller.WarmFreshness makes only one get_image call after frame A, so a get image queue that is made at the first call and kept after it still passes the test. |
| c3 | minor | src/venimapping_camera/test/controller_leases_deadlines_test.cpp | Controller.DeadlinePassed calls get_image on the test thread with no bound, so with its guarded fault (no deadline) the test hangs in take instead of failing with a message. |

### Gemini review

Stage review-gemini, status done. The review is in `docs/architecture/image-acquisition-step-6/output/review-gemini.md`.

| Id | Severity | File | Finding |
|---|---|---|---|
| g1 | minor | src/venimapping_camera/test/controller_leases_deadlines_test.cpp | Controller.FrameAfterDeadlineRejected sleeps relative to thread construction instead of take entry, so a 50 ms thread start delay can accept frame M. |
| g2 | minor | src/venimapping_camera/test/controller_lifecycle_test.cpp | Controller.FeedCloseThenDestroy calls feed->close() and feed.reset() back to back, so a second destructor release can coalesce into release_pending_. |

## Differences from the design

1. The build uses `--symlink-install`, as the project README does.
2. Each harness stage runs with `ROS_DOMAIN_ID=42`, `ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST`, because `colcon test` also runs the step 4 adapter test, which makes ROS nodes.
3. Both `test_acquisition_controller` (43 exact cases) and `test_acquisition_controller_stress` (20 required cases) run 5 times in a row and under both ThreadSanitizer and AddressSanitizer.
4. A gtest case passes only when its result is in the gtest XML and passed. A missing, skipped, or disabled case fails. `test_acquisition_controller` holds no case outside the 43 design cases for steps 5 and 6.
5. The sanitizer test runs use `setarch x86_64 -R` with `TSAN_OPTIONS` and `ASAN_OPTIONS`.
6. Any static repair from `tidy` or `includes` reruns the full build, tests, repeated runs, sanitizers, and static gates before the report.
7. The runner counts warnings in a full build of the package in a fresh build folder in the run folder, at the run base and after each change. Only files of the package count.
