# Checks

## test-env: PASS

the tests run with ROS_DOMAIN_ID=42, ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST

## tsan: PASS

each of the 81 required cases passed under ThreadSanitizer, with no report (info only: controller 26.091 s, stress 13.326 s)

## asan: PASS

each of the 81 required cases passed under AddressSanitizer, with no report (info only: controller 26.152 s, stress 13.578 s)

## no-driver: PASS

no driver process before or after the sanitizer runs

