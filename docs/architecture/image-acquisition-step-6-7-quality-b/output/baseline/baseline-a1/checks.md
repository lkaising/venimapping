# Checks

## W0: PASS

0 warnings in the package files at the run base; full build exit 0

## Q2: PASS

colcon build --packages-select venimapping_camera ended with exit 0

## Q4: PASS

colcon test exit 0, test-result exit 0, Summary: 115 tests, 0 errors, 0 failures, 0 skipped, AcquisitionError, ImageFrame, Fanout, Adapter, Controller, ControllerStress results found: True

## Q5: PASS

each of the 109 required cases passed

## Q6: PASS

test_acquisition_controller passed 5 runs in a row; test_acquisition_controller_stress passed 5 runs in a row

## Q7: PASS

213 frozen declarations

## Q8: PASS

frozen constants: kTolerance const std::chrono::duration<long, std::ratio<1, 1000>> = value: Struct field: Int 50; kWaitLimit const std::chrono::duration<long, std::ratio<1, 1000>> = value: Struct field: Int 2000; kFrameWidth const unsigned int = value: Int 8; kFrameHeight const unsigned int = value: Int 4; kSlowRateHz const double = value: Float 5.000000e+00; kFrameAfterDeadlineInject const std::chrono::duration<long, std::ratio<1, 1000>> = value: Struct field: Int 350; kExpiredMatchLastPoll const std::chrono::duration<long, std::ratio<1, 1000>> = value: Struct field: Int 350; kExpiredMatchQuietTime const std::chrono::duration<long, std::ratio<1, 1000>> = value: Struct field: Int 200; kStopOutsideBlock const std::chrono::duration<long, std::ratio<1, 1000>> = value: Struct field: Int 500; kHeldResults const unsigned long = value: Int 8; kOutageReport const std::chrono::duration<long, std::ratio<1, 1000>> = value: Struct field: Int 400; kWedgeNextPoll const std::chrono::duration<long, std::ratio<1, 1000>> = value: Struct field: Int 300; kTwoPollPeriods const std::chrono::duration<long, std::ratio<1, 1000>> = value: Struct field: Int 500; kLiveWedgeTime const std::chrono::duration<long, std::ratio<1, 1000>> = value: Struct field: Int 1000; kStallQuietTime const std::chrono::duration<long, std::ratio<1, 1000>> = value: Struct field: Int 1000; kLingerDuration const std::chrono::duration<long, std::ratio<1, 1000>> = value: Struct field: Int 500; kLingerImageDelay const std::chrono::duration<long, std::ratio<1, 1000>> = value: Struct field: Int 100; kLifecycleRuns const int = value: Int 3; kDestroyRuns const int = value: Int 1000; kNoStopWindow const std::chrono::duration<long, std::ratio<1, 1000>> = value: Struct field: Int 300; kBlockedCall const std::chrono::duration<long, std::ratio<1, 1000>> = value: Struct field: Int 200; kTakeCloseRuns const int = value: Int 200; kCreatedShutdownRuns const int = value: Int 5000; kDestroyDuringPostRuns const int = value: Int 10000; kCloseOpenRuns const int = value: Int 4000; kSlowRead const std::chrono::duration<long, std::ratio<1, 1000>> = value: Struct field: Int 20; kChaosSeed const unsigned int = value: Int 20261207; kChaosRounds const int = value: Int 8; kChaosChurn const std::chrono::duration<long, std::ratio<1, 1000>> = value: Struct field: Int 150; kChaosRoundLimit const std::chrono::duration<long, std::ratio<1, 1000>> = value: Struct field: Int 20000; kQuietOpenAttempts const int = value: Int 40; kQuietCallLimit const std::chrono::duration<long, std::ratio<1, 1000>> = value: Struct field: Int 3000; kChaosLinger const std::chrono::duration<long, std::ratio<1, 1000>> = value: Struct field: Int 30; kImageRaceRuns const int = value: Int 120; kImageRaceDeadline const std::chrono::duration<long, std::ratio<1, 1000>> = value: Struct field: Int 5000; kSilenceLateMargin const std::chrono::duration<long, std::ratio<1, 1000>> = value: Struct field: Int 250; kClampedQuietTime const std::chrono::duration<long, std::ratio<1, 1000>> = value: Struct field: Int 400; kRaceLinger const std::chrono::duration<long, std::ratio<1, 1000>> = value: Struct field: Int 20; kLingerRaceRuns const int = value: Int 12; kRaceFramePeriod const std::chrono::duration<long, std::ratio<1, 1000>> = value: Struct field: Int 2; kRaceStep const std::chrono::duration<long, std::ratio<1, 1000>> = value: Struct field: Int 3; EXPECT_ and ASSERT_ calls: Controller.ColdFeedOrder 14, Controller.SelectorBeforeMode 7, Controller.RemoteDeviceModule 6, Controller.KeepsFramesBeforeReply 9, Controller.MatchTimeout 8, Controller.FormatRefusal 6, Controller.FormatCorrectionBits 11, Controller.WriteNeedsConfirmedStop 7, Controller.CorrectiveWriteOrder 4, Controller.WriteErrorReadbackDecides 10, Controller.ProfileMismatch 5, Controller.FloatTolerance 4, Controller.Busy 16, Controller.FeedOpenDeadline 12, Controller.ExpiredDuringReadback 12, Controller.ExpiredBeforeStart 15, Controller.LeaseCount 19, Controller.WarmFreshness 13, Controller.InFlightFrameSkipped 12, Controller.FrameAfterDeadlineRejected 10, Controller.DeadlinePassed 13, Controller.ExpiredInQueue 12, Controller.ExpiredDuringMatch 10, Controller.StopOutsideDeadline 9, Controller.StartFailReconciled 16, Controller.FirstErrorMinus15 16, Controller.WedgeOnStartTimeout 15, Controller.WedgeOnStopFailure 10, Controller.StartFailClearsQueue 13, Controller.ConsumerDuringFailingStart 27, Controller.NoUserStopFails 8, Controller.WedgeCleared 14, Controller.WedgePollErrorKeepsWedge 18, Controller.WedgeConfirmMinus3 14, Controller.SilenceToOutage 9, Controller.ConnectionUnknown 9, Controller.RequestDuringOutage 24, Controller.ReconnectNewEpoch 15, Controller.ReconnectProfileChanged 8, Controller.ReconnectNoRestart 30, Controller.Stall 13, Controller.FaultedRetry 13, Controller.NoUserStreamStopped 5, Controller.Linger 12, Controller.QueuedBeforeStart 9, Controller.InitFailure 9, Controller.ShutdownFromInit 4, Controller.ShutdownBeforeStart 12, Controller.StartShutdownOverlap 12, Controller.InitFailureWithShutdown 17, Controller.ShutdownFromInitWithWaiter 9, Controller.ShutdownJoinedBeforeStartReads 16, Controller.Shutdown 12, Controller.ShutdownWakesGetImage 11, Controller.DestroyWithPendingRequest 9, Controller.FeedOutlivesController 5, Controller.FeedDestroyDuringShutdown 9, Controller.FeedMoveAssignIntoLive 13, Controller.FeedCloseThenDestroy 13, ControllerStress.TakeCloseConcurrent 19, ControllerStress.ShutdownSweep 24, ControllerStress.OptionValidation 5, ControllerStress.DuplicateAndEmptyStart 7, ControllerStress.EmptyFeedAndBadOptions 23, ControllerStress.DriverNotFound 29, ControllerStress.CreatedConcurrentShutdown 2, ControllerStress.DestroyDuringPost 3, ControllerStress.CloseVsOpenRace 8, ControllerStress.RecoveryChecksShutdown 7, ControllerStress.TriggerSelectorDriverRefusalSkipsMode 7, ControllerStress.TriggerSelectorTimeoutContinues 9, ControllerStress.GetImageBusyMessage 10, ControllerStress.WedgeMessageNamesBothErrors 9, ControllerStress.ShutdownFalseWedgeStopsStream 9, ControllerStress.ShutdownDuringReconciliation 9, ControllerStress.ShutdownTrueWedgeKeepsLastError 8, ControllerStress.ColdStartFailureMatrix 14, ControllerStress.RandomizedChaos 18, ControllerStress.GetImageShutdownDestroyRace 20, ControllerStress.SilenceThresholdScaling 10, ControllerStress.RecoveryLingerShutdownRace 68

## Q12: PASS

comment lines and words: tests 204 and 2529

## Q13: PASS

total cognitive complexity: tests 220

## Q14: PASS

src/venimapping_camera/test/installed_consumer configured and built in the scratch folder consumer/ of the run folder with no undefined symbol; src/venimapping_camera/probes/camera_gateway_probe.cpp unchanged since the run base; install/venimapping_camera/lib/venimapping_camera/camera_gateway_probe exists

## Q15: PASS

the tests run with ROS_DOMAIN_ID=42, ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST; no driver process before or after colcon test

## Q16: PASS

main 21.371 s; repeats [21.367 s, 21.370 s, 21.366 s, 21.275 s, 21.293 s] (all < 30.0 s)

