# Checks

## test-env: PASS

the tests run with ROS_DOMAIN_ID=42, ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST

## tsan: PASS

each of the 81 required cases passed under ThreadSanitizer, with no report (info only: controller 26.102 s, stress 13.386 s)

## asan: PASS

each of the 81 required cases passed under AddressSanitizer, with no report (info only: controller 26.157 s, stress 13.673 s)

## no-driver: PASS

no driver process before or after the sanitizer runs

