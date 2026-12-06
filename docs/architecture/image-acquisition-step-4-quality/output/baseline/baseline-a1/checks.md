# Checks

## W0: PASS

0 warnings in the package files at the run base; full build exit 0

## Q2: PASS

colcon build --packages-select venimapping_camera ended with exit 0

## Q4: PASS

colcon test exit 0, test-result exit 0, Summary: 32 tests, 0 errors, 0 failures, 0 skipped, AcquisitionError, ImageFrame, Fanout, Adapter results found: True

## Q5: PASS

each of the 28 required cases passed

## Q6: PASS

test_vimbax_frame_source passed 5 runs in a row

## Q7: PASS

16 frozen declarations

## Q8: PASS

frozen constants: kMatchLimit const std::chrono::duration<long, std::ratio<1, 1000>> = value: Struct field: Int 2000; kWidth const unsigned int = value: Int 4; kHeight const unsigned int = value: Int 2; kStep const unsigned int = value: Int 6; kCameraClockStampNs const long = value: Int 12673000000000; EXPECT_ and ASSERT_ calls: Adapter.TopicName 2, Adapter.EmptyNamespace 2, Adapter.QosMatches 3, Adapter.QosIsBestEffort 6, Adapter.Conversion 12, Adapter.SequenceAcrossDiscards 11, Adapter.StampBasis 6, Adapter.NoPixelCopy 8, Adapter.TransportLostPresent 5

## Q9: PASS

the build model has 11 targets, 8 test lines, and 25 install lines

## Q10: PASS

each library has its labeled block and its install call, the labels, the install calls, and the ament_export_* lines match the run base, and test_vimbax_frame_source is inside the if(BUILD_TESTING) of its block

## Q12: PASS

comment lines and words: production 31 and 345, tests 33 and 439, cmake 17 and 153

## Q13: PASS

total cognitive complexity: production 6, tests 20

## Q14: PASS

the installed manifest lists sensor_msgs; the installed export files name venimapping_camera_vimbax_frame_source, and its header is installed; git grep printed nothing and exited 1; src/venimapping_camera/probes/camera_gateway_probe.cpp unchanged since the run base; install/venimapping_camera/lib/venimapping_camera/camera_gateway_probe exists

## Q15: PASS

the tests run with ROS_DOMAIN_ID=42, ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST; no driver process before or after colcon test

