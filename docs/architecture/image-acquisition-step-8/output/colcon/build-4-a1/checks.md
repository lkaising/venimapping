# Checks

## test-env: PASS

ROS_DOMAIN_ID=42, ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST

## build: PASS

colcon build --packages-select venimapping_camera ended with exit 0

## test: PASS

colcon test exit 0, test-result exit 0, Summary: 115 tests, 0 errors, 0 failures, 0 skipped, AcquisitionError, ImageFrame, Fanout, Adapter, Controller, ControllerStress results found: True

## no-driver: PASS

no driver process before or after colcon test

## bringup-tests: PASS

all 7 bringup config tests passed

## controller-cases: PASS

all 59 cases passed

## stress-cases: PASS

all 22 cases passed

## earlier-cases: PASS

all 28 cases across 4 earlier targets passed

## repeat: PASS

5 repeat runs passed for each controller target

## controller-runtime: PASS

test_acquisition_controller max runtime 21.381 s across 6 plain runs (< 30.0 s)

## no-ros: PASS

venimapping_camera_acquisition stays ROS-free (7 TUs inspected, links=['venimapping_camera_gateway_api', 'venimapping_camera_frame_api'])

## consumer: PASS

installed_consumer configured, built, and ran with zero undefined symbols

## cmake-step8: PASS

CMakeLists.txt preserves base verbatim and adds only camera_feed_probe target and install

## suppression: PASS

no compiler, tidy, or gtest suppression in step 8 files

## warnings: PASS

0 new compiler warnings (0 total at or below baseline)

## overlay-and-probe: PASS

both overlays, installed config, --help, and offline probe contract passed

