# Checks

## test-env: PASS

the tests run with ROS_DOMAIN_ID=42, ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST

## build: FAIL

colcon build --packages-select venimapping_camera ended with exit 2

## no-ros: PASS

the configure-time check ran (line 124: get_target_property(_acquisition_links venimapping_camera_acquisition LINK_LIBRARIES)); LINK_LIBRARIES of venimapping_camera_acquisition is venimapping_camera_gateway_api;venimapping_camera_frame_api; the 5 compile commands of venimapping_camera_acquisition have no ROS include path

## cmake: PASS

src/venimapping_camera/CMakeLists.txt matches the run base

## header-scope: PASS

src/venimapping_camera/include/venimapping_camera/acquisition_controller.hpp has comment-only changes

## suppression: PASS

the step 7 files have no NOLINT, no warning pragma, and no disabled or skipped test

