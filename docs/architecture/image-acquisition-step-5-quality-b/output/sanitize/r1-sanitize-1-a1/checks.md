# Checks

## tsan: PASS

each of the 52 required cases passed under ThreadSanitizer, with no report

## asan: PASS

each of the 52 required cases passed under AddressSanitizer, with no report

## Q15: PASS

the tests run with ROS_DOMAIN_ID=42, ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST; no driver process before or after the sanitizer runs

