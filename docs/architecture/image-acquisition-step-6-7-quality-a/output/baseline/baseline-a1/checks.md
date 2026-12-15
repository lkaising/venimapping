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

79 frozen declarations

## Q9: PASS

the build model has 14 targets, 12 test lines, and 26 install lines

## Q10: PASS

each library has its labeled block and its install call, the labels, the install calls, and the ament_export_* lines match the run base, and test_acquisition_controller, test_acquisition_controller_stress are inside the if(BUILD_TESTING) of its block

## Q12: PASS

comment lines and words: production 116 and 1406

## Q13: PASS

total cognitive complexity: production 208

## Q14: PASS

the configure-time check ran (line 126: get_target_property(_acquisition_links venimapping_camera_acquisition LINK_LIBRARIES)); LINK_LIBRARIES of venimapping_camera_acquisition is venimapping_camera_gateway_api;venimapping_camera_frame_api; the 7 compile commands of venimapping_camera_acquisition have no ROS include path; src/venimapping_camera/test/installed_consumer configured and built in the scratch folder consumer/ of the run folder with no undefined symbol; the installed export files name venimapping_camera_acquisition, and its header is installed; git grep printed nothing and exited 1; src/venimapping_camera/probes/camera_gateway_probe.cpp unchanged since the run base; install/venimapping_camera/lib/venimapping_camera/camera_gateway_probe exists

## Q15: PASS

the tests run with ROS_DOMAIN_ID=42, ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST; no driver process before or after colcon test

## Q16: PASS

main 21.264 s; repeats [21.371 s, 21.368 s, 21.368 s, 21.269 s, 21.371 s] (all < 30.0 s)

## Q17: PASS

all 9 production files are at or below 500 lines: acquisition_controller.hpp 152, acquisition_controller.cpp 297, lease_link.hpp 91, lease_link.cpp 149, stream_session.hpp 155, stream_session.cpp 435, stream_start.cpp 233, stream_recovery.cpp 325, stream_session_helpers.hpp 38

