# Checks

## Q1: PASS

13 changed files since the run base, each in scope; CMakeLists.txt changes only step 5 lines

## Q2: PASS

colcon build --packages-select venimapping_camera ended with exit 0

## Q3: PASS

no new warning: 0 in the package files, 0 at the run base

## Q4: PASS

colcon test exit 0, test-result exit 0, Summary: 86 tests, 0 errors, 0 failures, 0 skipped, AcquisitionError, ImageFrame, Fanout, Adapter, Controller, ControllerStress results found: True; each target has its 80 baseline cases, and each passed

## Q5: PASS

each of the 80 required cases passed

## Q6: PASS

test_acquisition_controller passed 5 runs in a row; test_acquisition_controller_stress passed 5 runs in a row

## Q7: PASS

75 frozen declarations match the baseline

## Q9: PASS

the 14 targets, their sources, their interface and private items, the installs, the exports, and the tests match the baseline

## Q10: PASS

each library has its labeled block and its install call, the labels, the install calls, and the ament_export_* lines match the run base, and test_acquisition_controller, test_acquisition_controller_stress are inside the if(BUILD_TESTING) of its block

## Q11: PASS

no file in scope adds a NOLINT, a pragma, or a disabled or skipped test

## Q12: PASS

no group has more comments than at the base of the round: production 75 lines and 742 words (base 322 and 3351), cmake 3 lines and 28 words (base 8 and 81)

## Q13: PASS

no group is more complex than at the base of the round: production 174 (base 186)

## Q14: PASS

the configure-time check ran (line 124: get_target_property(_acquisition_links venimapping_camera_acquisition LINK_LIBRARIES)); LINK_LIBRARIES of venimapping_camera_acquisition is venimapping_camera_gateway_api;venimapping_camera_frame_api; the 5 compile commands of venimapping_camera_acquisition have no ROS include path; src/venimapping_camera/test/installed_consumer configured and built in the scratch folder consumer/ of the run folder with no undefined symbol; src/venimapping_camera/include/venimapping_camera/acquisition_controller.hpp declares none of get_image, GetImageOptions; the installed export files name venimapping_camera_acquisition, and its header is installed; git grep printed nothing and exited 1; src/venimapping_camera/probes/camera_gateway_probe.cpp unchanged since the run base; install/venimapping_camera/lib/venimapping_camera/camera_gateway_probe exists

## Q15: PASS

the tests run with ROS_DOMAIN_ID=42, ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST; no driver process before or after colcon test

