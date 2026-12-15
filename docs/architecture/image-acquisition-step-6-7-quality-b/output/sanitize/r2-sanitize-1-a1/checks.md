# Checks

## tsan: PASS

each of the 81 required cases passed under ThreadSanitizer, with no report (info only: test_acquisition_controller 26.077 s, test_acquisition_controller_stress 13.478 s)

## asan: PASS

each of the 81 required cases passed under AddressSanitizer, with no report (info only: test_acquisition_controller 26.155 s, test_acquisition_controller_stress 13.538 s)

## Q15: PASS

the tests run with ROS_DOMAIN_ID=42, ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST; no driver process before or after the sanitizer runs

