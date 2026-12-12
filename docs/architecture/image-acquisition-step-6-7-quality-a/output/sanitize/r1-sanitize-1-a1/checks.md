# Checks

## tsan: PASS

each of the 81 required cases passed under ThreadSanitizer, with no report (info only: test_acquisition_controller 26.110 s, test_acquisition_controller_stress 13.522 s)

## asan: PASS

each of the 81 required cases passed under AddressSanitizer, with no report (info only: test_acquisition_controller 26.161 s, test_acquisition_controller_stress 13.534 s)

## Q15: PASS

the tests run with ROS_DOMAIN_ID=42, ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST; no driver process before or after the sanitizer runs

