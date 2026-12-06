# Checks

## test-env: PASS

the tests run with ROS_DOMAIN_ID=42, ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST

## build: PASS

colcon build --packages-select venimapping_camera ended with exit 0

## test: PASS

colcon test exit 0, test-result exit 0, Summary: 32 tests, 0 errors, 0 failures, 0 skipped, AcquisitionError, ImageFrame, Fanout, Adapter results found: True

## no-driver: PASS

no driver process before or after colcon test

## adapter-cases: PASS

each of the 9 required cases passed

## earlier-cases: PASS

each of the 19 required cases passed

## repeat: PASS

test_vimbax_frame_source passed 5 runs in a row; each run has its own gtest XML in repeat/

## manifest: PASS

ros2 pkg xml venimapping_camera -t depend lists ['rclcpp', 'sensor_msgs', 'vimbax_camera_msgs']; the diff adds only <depend>sensor_msgs</depend>

## cmake: PASS

src/venimapping_camera/CMakeLists.txt adds one venimapping_camera_vimbax_frame_source block that follows each layout rule of design section 12

## suppression: PASS

the new files have no NOLINT, no warning pragma, and no disabled or skipped test

## export: PASS

the installed export files name venimapping_camera_vimbax_frame_source, and venimapping_camera/include/venimapping_camera/venimapping_camera/vimbax_frame_source.hpp is installed

## warnings: PASS

no new warning: 0 in the package files, 0 at the run base

## ros-free: PASS

git grep printed nothing and exited 1

## probe: PASS

src/venimapping_camera/src/camera_gateway_probe.cpp unchanged since the run base; install/venimapping_camera/lib/venimapping_camera/camera_gateway_probe exists

