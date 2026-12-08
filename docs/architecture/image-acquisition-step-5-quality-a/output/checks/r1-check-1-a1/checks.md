# Checks

## Q1: PASS

13 changed files since the run base, each in scope; CMakeLists.txt changes only step 5 lines

## Q2: FAIL

colcon build --packages-select venimapping_camera ended with exit 2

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

## Q13: FAIL

the complexity measure failed: clang-tidy reported 5 compile errors: /home/labuser/workspace/projects/venimapping-image-acq-step-5-quality/src/venimapping_camera/src/acquisition_support/profile_readback.cpp:72:14: error: no viable conversion from returned value of type 'pair<basic_string<char, char_traits<char>, allocator<char>>, basic_string<char, char_traits<char>,

## Q15: PASS

the tests run with ROS_DOMAIN_ID=42, ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST

