# Checks

## Q1: PASS

4 changed files since the run base, each in scope

## Q2: PASS

colcon build --packages-select venimapping_camera ended with exit 0

## Q3: PASS

no new warning: 0 in the package files, 0 at the run base

## Q4: PASS

colcon test exit 0, test-result exit 0, Summary: 32 tests, 0 errors, 0 failures, 0 skipped, AcquisitionError, ImageFrame, Fanout, Adapter results found: True; each target has its 28 baseline cases, and each passed

## Q5: PASS

each of the 28 required cases passed

## Q6: PASS

test_vimbax_frame_source passed 5 runs in a row

## Q7: PASS

16 frozen declarations match the baseline

## Q8: PASS

the 5 frozen constants keep their types and values, and the 9 cases have 55 EXPECT_ and ASSERT_ calls, none fewer than at the run base

## Q9: PASS

the 11 targets, their sources, their interface items, the installs, the exports, and the tests match the baseline; removed private items: camera_gateway_probe LINK_LIBRARIES PRIVATE rclcpp::rclcpp; venimapping_camera_vimbax_gateway INCLUDE_DIRECTORIES PRIVATE <source>/src

## Q10: PASS

each library has its labeled block and its install call, the labels, the install calls, and the ament_export_* lines match the run base, and test_vimbax_frame_source is inside the if(BUILD_TESTING) of its block

## Q11: PASS

no file in scope adds a NOLINT, a pragma, or a disabled or skipped test

## Q12: PASS

no group has more comments than at the base of the round: production 10 lines and 116 words (base 31 and 345), tests 17 lines and 191 words (base 33 and 439), cmake 1 lines and 6 words (base 17 and 153)

## Q13: PASS

no group is more complex than at the base of the round: production 6 (base 6), tests 18 (base 20)

## Q14: PASS

the installed manifest lists sensor_msgs; the installed export files name venimapping_camera_vimbax_frame_source, and its header is installed; git grep printed nothing and exited 1; src/venimapping_camera/probes/camera_gateway_probe.cpp unchanged since the run base; install/venimapping_camera/lib/venimapping_camera/camera_gateway_probe exists

## Q15: PASS

the tests run with ROS_DOMAIN_ID=42, ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST; no driver process before or after colcon test

