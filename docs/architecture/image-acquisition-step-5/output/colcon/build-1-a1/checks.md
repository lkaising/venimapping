# Checks

## test-env: PASS

the tests run with ROS_DOMAIN_ID=42, ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST

## build: PASS

colcon build --packages-select venimapping_camera ended with exit 0

## test: PASS

colcon test exit 0, test-result exit 0, Summary: 66 tests, 0 errors, 0 failures, 0 skipped, AcquisitionError, ImageFrame, Fanout, Adapter, Controller results found: True

## no-driver: PASS

no driver process before or after colcon test

## controller-cases: PASS

each of the 33 required cases passed

## earlier-cases: PASS

each of the 28 required cases passed

## repeat: PASS

test_acquisition_controller passed 5 runs in a row; each run has its own gtest XML in repeat/

## no-ros: PASS

the configure-time check ran (line 122: get_target_property(_acquisition_links venimapping_camera_acquisition LINK_LIBRARIES)); LINK_LIBRARIES of venimapping_camera_acquisition is venimapping_camera_gateway_api;venimapping_camera_frame_api; the 2 compile commands of venimapping_camera_acquisition have no ROS include path

## consumer: PASS

src/venimapping_camera/test/installed_consumer configured and built in the scratch folder consumer/ of the run folder with no undefined symbol

## cmake: PASS

src/venimapping_camera/CMakeLists.txt adds one venimapping_camera_acquisition block that follows each layout rule of design section 12

## header-scope: PASS

the header declares no get_image and no GetImageOptions

## suppression: PASS

the new files have no NOLINT, no warning pragma, and no disabled or skipped test

## warnings: PASS

no new warning: 0 in the package files, 0 at the run base

