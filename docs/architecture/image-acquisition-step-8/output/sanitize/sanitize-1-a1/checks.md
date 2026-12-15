# Checks

## test-env: PASS

ROS_DOMAIN_ID=42, ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST

## tsan: PASS

thread passed (81 cases, times={'test_acquisition_controller': 26.1, 'test_acquisition_controller_stress': 13.12})

## asan: PASS

address passed (81 cases, times={'test_acquisition_controller': 26.2, 'test_acquisition_controller_stress': 14.0})

## no-driver: PASS

no driver process before or after the sanitizer runs

