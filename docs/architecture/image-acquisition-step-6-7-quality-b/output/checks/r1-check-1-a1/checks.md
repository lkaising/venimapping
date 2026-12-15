# Checks

## Q1: PASS

6 changed files since the run base, each in scope

## Q2: PASS

colcon build --packages-select venimapping_camera ended with exit 0

## Q3: PASS

no new warning: 0 in the package files, 0 at the run base

## Q4: PASS

colcon test exit 0, test-result exit 0, Summary: 115 tests, 0 errors, 0 failures, 0 skipped, AcquisitionError, ImageFrame, Fanout, Adapter, Controller, ControllerStress results found: True; each target has its 109 baseline cases, and each passed

## Q5: PASS

each of the 109 required cases passed

## Q6: PASS

test_acquisition_controller passed 5 runs in a row; test_acquisition_controller_stress passed 5 runs in a row

## Q7: PASS

213 frozen declarations match the baseline

## Q8: PASS

the 41 frozen constants keep their types and values, and the 81 cases have 1015 EXPECT_ and ASSERT_ calls, none fewer than at the run base

## Q11: PASS

no file in scope adds a NOLINT, a pragma, or a disabled or skipped test

## Q12: PASS

no group has more comments than at the base of the round: tests 78 lines and 980 words (base 204 and 2529)

## Q13: PASS

no group is more complex than at the base of the round: tests 174 (base 220)

## Q14: PASS

src/venimapping_camera/test/installed_consumer configured and built in the scratch folder consumer/ of the run folder with no undefined symbol; src/venimapping_camera/probes/camera_gateway_probe.cpp unchanged since the run base; install/venimapping_camera/lib/venimapping_camera/camera_gateway_probe exists

## Q15: PASS

the tests run with ROS_DOMAIN_ID=42, ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST; no driver process before or after colcon test

## Q16: PASS

main 21.266 s; repeats [21.285 s, 21.265 s, 21.380 s, 21.375 s, 21.370 s] (all < 30.0 s)

