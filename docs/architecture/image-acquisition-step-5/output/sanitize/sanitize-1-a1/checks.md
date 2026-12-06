# Checks

## test-env: PASS

the tests run with ROS_DOMAIN_ID=42, ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST

## tsan: PASS

each of the 33 required cases passed under ThreadSanitizer, with no report

## asan: PASS

each of the 33 required cases passed under AddressSanitizer, with no report

## no-driver: PASS

no driver process before or after the sanitizer runs

