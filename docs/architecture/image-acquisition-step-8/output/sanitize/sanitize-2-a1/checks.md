# Checks

## test-env: PASS

ROS_DOMAIN_ID=42, ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST

## tsan: PASS

thread passed (81 cases, times={'test_acquisition_controller': 26.09, 'test_acquisition_controller_stress': 13.54})

## asan: PASS

address passed (81 cases, times={'test_acquisition_controller': 26.16, 'test_acquisition_controller_stress': 13.87})

## no-driver: PASS

no driver process before or after the sanitizer runs

