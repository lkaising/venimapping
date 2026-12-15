# Checks

## Q1: PASS

9 changed files since the run base, each in scope

## Q2: PASS

colcon build --packages-select venimapping_camera ended with exit 0

## Q3: FAIL

new compiler warnings (1): src/acquisition_support/stream_start.cpp:51 -Wmissing-field-initializers missing initializer for member ‘venimapping::camera::detail::StreamSession::StartFailure::error’

## Q4: PASS

colcon test exit 0, test-result exit 0, Summary: 115 tests, 0 errors, 0 failures, 0 skipped, AcquisitionError, ImageFrame, Fanout, Adapter, Controller, ControllerStress results found: True; each target has its 109 baseline cases, and each passed

## Q5: PASS

each of the 109 required cases passed

## Q6: PASS

test_acquisition_controller passed 5 runs in a row; test_acquisition_controller_stress passed 5 runs in a row

## Q7: PASS

79 frozen declarations match the baseline

## Q9: PASS

the 14 targets, their sources, their interface and private items, the installs, the exports, and the tests match the baseline

## Q10: PASS

each library has its labeled block and its install call, the labels, the install calls, and the ament_export_* lines match the run base, and test_acquisition_controller, test_acquisition_controller_stress are inside the if(BUILD_TESTING) of its block

## Q11: PASS

no file in scope adds a NOLINT, a pragma, or a disabled or skipped test

## Q12: PASS

no group has more comments than at the base of the round: production 67 lines and 792 words (base 116 and 1406)

## Q13: PASS

no group is more complex than at the base of the round: production 191 (base 208)

## Q14: PASS

the configure-time check ran (line 126: get_target_property(_acquisition_links venimapping_camera_acquisition LINK_LIBRARIES)); LINK_LIBRARIES of venimapping_camera_acquisition is venimapping_camera_gateway_api;venimapping_camera_frame_api; the 7 compile commands of venimapping_camera_acquisition have no ROS include path; src/venimapping_camera/test/installed_consumer configured and built in the scratch folder consumer/ of the run folder with no undefined symbol; the installed export files name venimapping_camera_acquisition, and its header is installed; git grep printed nothing and exited 1; src/venimapping_camera/probes/camera_gateway_probe.cpp unchanged since the run base; install/venimapping_camera/lib/venimapping_camera/camera_gateway_probe exists

## Q15: PASS

the tests run with ROS_DOMAIN_ID=42, ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST; no driver process before or after colcon test

## Q16: PASS

main 21.376 s; repeats [21.283 s, 21.368 s, 21.366 s, 21.266 s, 21.270 s] (all < 30.0 s)

## Q17: PASS

all 9 production files are at or below 500 lines: acquisition_controller.hpp 149, acquisition_controller.cpp 277, lease_link.hpp 88, lease_link.cpp 149, stream_session.hpp 142, stream_session.cpp 396, stream_start.cpp 228, stream_recovery.cpp 270, stream_session_helpers.hpp 53

