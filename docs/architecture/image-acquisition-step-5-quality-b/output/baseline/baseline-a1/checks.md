# Checks

## W0: PASS

0 warnings in the package files at the run base; full build exit 0

## Q2: PASS

colcon build --packages-select venimapping_camera ended with exit 0

## Q4: PASS

colcon test exit 0, test-result exit 0, Summary: 86 tests, 0 errors, 0 failures, 0 skipped, AcquisitionError, ImageFrame, Fanout, Adapter, Controller, ControllerStress results found: True

## Q5: PASS

each of the 80 required cases passed

## Q6: PASS

test_acquisition_controller passed 5 runs in a row; test_acquisition_controller_stress passed 5 runs in a row

## Q7: PASS

134 frozen declarations

## Q8: PASS

frozen constants: kTolerance const std::chrono::duration<long, std::ratio<1, 1000>> = value: Struct field: Int 50; kWaitLimit const std::chrono::duration<long, std::ratio<1, 1000>> = value: Struct field: Int 2000; kFrameWidth const unsigned int = value: Int 8; kFrameHeight const unsigned int = value: Int 4; kLifecycleRuns const int = value: Int 3; kDestroyRuns const int = value: Int 1000; kTakeCloseRuns const int = value: Int 200; kCreatedShutdownRuns const int = value: Int 5000; kDestroyDuringPostRuns const int = value: Int 10000; kCloseOpenRuns const int = value: Int 4000; kChaosSeed const unsigned int = value: Int 20261207; kChaosRounds const int = value: Int 8; kChaosChurn const std::chrono::duration<long, std::ratio<1, 1000>> = value: Struct field: Int 150; EXPECT_ and ASSERT_ calls: Controller.ColdFeedOrder 14, Controller.SelectorBeforeMode 7, Controller.RemoteDeviceModule 6, Controller.KeepsFramesBeforeReply 9, Controller.MatchTimeout 8, Controller.FormatRefusal 6, Controller.FormatCorrectionBits 11, Controller.WriteNeedsConfirmedStop 7, Controller.CorrectiveWriteOrder 4, Controller.WriteErrorReadbackDecides 10, Controller.ProfileMismatch 5, Controller.FloatTolerance 4, Controller.Busy 7, Controller.FeedOpenDeadline 12, Controller.ExpiredDuringReadback 12, Controller.ExpiredBeforeStart 15, Controller.StartFailReconciled 16, Controller.FirstErrorMinus15 16, Controller.WedgeOnStartTimeout 14, Controller.WedgeOnStopFailure 10, Controller.QueuedBeforeStart 9, Controller.InitFailure 9, Controller.ShutdownFromInit 4, Controller.ShutdownBeforeStart 12, Controller.StartShutdownOverlap 12, Controller.InitFailureWithShutdown 17, Controller.ShutdownFromInitWithWaiter 9, Controller.ShutdownJoinedBeforeStartReads 16, Controller.Shutdown 12, Controller.DestroyWithPendingRequest 9, Controller.FeedOutlivesController 5, Controller.FeedDestroyDuringShutdown 9, Controller.FeedMoveAssignIntoLive 13, ControllerStress.TakeCloseConcurrent 19, ControllerStress.ShutdownSweep 24, ControllerStress.OptionValidation 4, ControllerStress.DuplicateAndEmptyStart 7, ControllerStress.EmptyFeedAndBadOptions 18, ControllerStress.DriverNotFound 29, ControllerStress.CreatedConcurrentShutdown 1, ControllerStress.DestroyDuringPost 2, ControllerStress.CloseVsOpenRace 7, ControllerStress.RecoveryChecksShutdown 7, ControllerStress.TriggerSelectorDriverRefusalSkipsMode 7, ControllerStress.TriggerSelectorTimeoutContinues 9, ControllerStress.GetImageBusyMessage 10, ControllerStress.WedgeMessageNamesBothErrors 9, ControllerStress.ShutdownFalseWedgeStopsStream 9, ControllerStress.ShutdownDuringReconciliation 9, ControllerStress.ShutdownTrueWedgeKeepsLastError 8, ControllerStress.ColdStartFailureMatrix 14, ControllerStress.RandomizedChaos 9

## Q12: PASS

comment lines and words: fakes 94 and 999, tests 175 and 1954

## Q13: PASS

total cognitive complexity: fakes 87, tests 206

## Q14: PASS

src/venimapping_camera/test/installed_consumer configured and built in the scratch folder consumer/ of the run folder with no undefined symbol; src/venimapping_camera/probes/camera_gateway_probe.cpp unchanged since the run base; install/venimapping_camera/lib/venimapping_camera/camera_gateway_probe exists

## Q15: PASS

the tests run with ROS_DOMAIN_ID=42, ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST; no driver process before or after colcon test

