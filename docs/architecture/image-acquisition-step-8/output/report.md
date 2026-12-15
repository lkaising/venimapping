# Step 8 Report: Hardware Validation Through the Controller

## 1. Run Overview

- Branch: `feat/image-acquisition-step-8`
- Base commit: `d5539bbcdc085b99370922ca565ac4ab372a8c89`
- Frozen blind-review snapshot: `f2628f971de52eaea8c1630d3d3c649fe934db12`
- Verified product commit: `c617f392569e0c3acf2cde9f6ad64b9e805f4079`
- Verified `camera_feed_probe` SHA-256: `cb083a591fce35ab31ae736549783f2ec1111d90acf4ddd928add94933d69409`
- Last checkpoint: `rig-1` (`7f4d90cfa84347288ace485b053af913ff8abab4`)
- Hardware rig outcome: `PASS`
- Repair rounds used: build=0, sanitize=0, static=1, hardware=0

## 2. Stage Execution Summary

| Stage | Tool | Status | Attempts | Commit |
| --- | --- | --- | ---: | --- |
| `baseline` | `harness` | `done` | 1 | `46d04073ab8` |
| `implement` | `codex` | `done` | 1 | `2875ebcc5d9` |
| `build-1` | `harness` | `done` | 1 | `f2628f971de` |
| `review-codex` | `codex` | `done` | 1 | `e9d5c777f0f` |
| `review-claude` | `claude (personal)` | `done` | 1 | `780e0aaf793` |
| `review-gemini` | `gemini` | `done` | 1 | `70b6f81033a` |
| `fix` | `claude (work)` | `done` | 1 | `5014d5b5347` |
| `build-2` | `harness` | `done` | 1 | `831c16a7589` |
| `verify-review` | `codex` | `done` | 1 | `182b55f02ef` |
| `verify-fix` | `claude (personal)` | `done` | 1 | `89aa0872c1e` |
| `build-3` | `harness` | `done` | 1 | `ee0984af56b` |
| `sanitize-1` | `harness` | `done` | 1 | `2433c181ec1` |
| `tidy-1` | `harness` | `done` | 1 | `d4b446de4b1` |
| `repair-1` | `claude (work)` | `done` | 1 | `9b2e6e72d18` |
| `build-4` | `harness` | `done` | 1 | `65af5d09115` |
| `late-review-1` | `codex` | `done` | 1 | `4fecdd10aec` |
| `sanitize-2` | `harness` | `done` | 1 | `9167b269982` |
| `tidy-2` | `harness` | `done` | 1 | `76d9cca77bf` |
| `includes-1` | `harness` | `done` | 1 | `c617f392569` |
| `rig-1` | `harness` | `done` | 1 | `7f4d90cfa84` |
| `report` | `harness` | `running` | 1 | `-` |

## 3. Review Findings and Remediation

| Review Stage | Tool | Snapshot | Findings | Blocking | Major | Minor |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| `review-codex` | `codex` | `f2628f971de` | 10 | 0 | 8 | 2 |
| `review-claude` | `claude` | `f2628f971de` | 9 | 0 | 3 | 6 |
| `review-gemini` | `gemini` | `f2628f971de` | 9 | 0 | 5 | 4 |
| `verify-review` | `codex` | `831c16a7589` | 8 | 1 | 2 | 5 |
| `late-review-1` | `codex` | `65af5d09115` | 0 | 0 | 0 | 0 |

- `fix`: status `done`, log `docs/architecture/image-acquisition-step-8/output/fixes.md`
- `verify-fix`: status `done`, log `docs/architecture/image-acquisition-step-8/output/verify-fixes.md`

## 4. Build, Test, Sanitizer, and Static Gates

- Latest build stage: `build-4` (`PASS`)
- `test_acquisition_controller` max plain runtime: `21.381 s` (limit `< 30.0 s`)

| Check | Status | Detail |
| --- | --- | --- |
| `test-env` | `PASS` | ROS_DOMAIN_ID=42, ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST |
| `build` | `PASS` | colcon build --packages-select venimapping_camera ended with exit 0 |
| `test` | `PASS` | colcon test exit 0, test-result exit 0, Summary: 115 tests, 0 errors, 0 failures, 0 skipped, AcquisitionError, ImageFrame, Fanout, Adapter, Controller, ControllerStress results found: True |
| `no-driver` | `PASS` | no driver process before or after colcon test |
| `bringup-tests` | `PASS` | all 7 bringup config tests passed |
| `controller-cases` | `PASS` | all 59 cases passed |
| `stress-cases` | `PASS` | all 22 cases passed |
| `earlier-cases` | `PASS` | all 28 cases across 4 earlier targets passed |
| `repeat` | `PASS` | 5 repeat runs passed for each controller target |
| `controller-runtime` | `PASS` | test_acquisition_controller max runtime 21.381 s across 6 plain runs (< 30.0 s) |
| `no-ros` | `PASS` | venimapping_camera_acquisition stays ROS-free (7 TUs inspected, links=['venimapping_camera_gateway_api', 'venimapping_camera_frame_api']) |
| `consumer` | `PASS` | installed_consumer configured, built, and ran with zero undefined symbols |
| `cmake-step8` | `PASS` | CMakeLists.txt preserves base verbatim and adds only camera_feed_probe target and install |
| `suppression` | `PASS` | no compiler, tidy, or gtest suppression in step 8 files |
| `warnings` | `PASS` | 0 new compiler warnings (0 total at or below baseline) |
| `overlay-and-probe` | `PASS` | both overlays, installed config, --help, and offline probe contract passed |

- Latest sanitize stage: `sanitize-2` (`PASS`)
  - `tsan` times (informational): `{'test_acquisition_controller': 26.09, 'test_acquisition_controller_stress': 13.54}`
  - `asan` times (informational): `{'test_acquisition_controller': 26.16, 'test_acquisition_controller_stress': 13.87}`
- Latest `tidy` stage: `tidy-2` (`PASS`): clang-tidy reported no findings
- Latest `includes` stage: `includes-1` (`PASS`): include audit reported 0 in-scope findings (1 pre-existing unmodified out-of-scope base finding: src/venimapping_camera/test/fakes/fake_camera_gateway.hpp:12 #include <chrono>)
  - Pre-existing unmodified out-of-scope base findings (1): `src/venimapping_camera/test/fakes/fake_camera_gateway.hpp:12` (`#include <chrono>`)

## 5. Hardware Rig Validation

- Rig stage: `rig-1` (`PASS`)
- Attempt ID: `rig-1-a1-1797346620`
- Artifact directory: `docs/architecture/image-acquisition-step-8/output/rig/rig-1-a1`

### 5.1 Bring-Up Part A and Step 11

| Driver Launch | Status | Init Seconds | Limit (s) |
| --- | ---: | ---: | ---: |
| `driver_control` | 0 | 44.73 | 60 |
| `driver_a` | 0 | 43.73 | 60 |
| `driver_b` | 0 | 40.71 | 60 |

| Feature | Requested | Readback | Abs Diff | Live Inc | Rounding Used | Result |
| --- | ---: | ---: | ---: | ---: | --- | --- |
| `ExposureTime` | 10000.0 | 10004.707 | 4.707000 | 13.172 | True | `PASS` |
| `AcquisitionFrameRate` | 20.0 | 20.0 | 0.000000 | strict 0.001 | False | `PASS` |

### 5.2 Automated Hardware Modes

| Mode | Raw Artifact | Key Metrics |
| --- | --- | --- |
| `bringup` | `docs/architecture/image-acquisition-step-8/output/rig/rig-1-a1/probe-bringup.json` | 9/9 Part B steps, corrective_writes=0, first_frame=46.89 ms, match=0.01 ms, callback_max=5.4 us |
| `feed` | `docs/architecture/image-acquisition-step-8/output/rig/rig-1-a1/probe-feed.json` | 901 frames / 30.01 s = 30.02 Hz, discards=0, transport_lost=0, evictions=0, match=0.01 ms (in_start=0.00 ms), cb_mean=3.8 us, cb_max=167.8 us |
| `load` | `docs/architecture/image-acquisition-step-8/output/rig/rig-1-a1/probe-load.json` | high: 2093 / 30.01 s = 69.73 Hz (discards=0, lost=0, evictions=0, cb_mean=4.4 us, cb_max=170.1 us, match=0.01 ms); 30 Hz recovery: 300 / 10.00 s = 29.99 Hz (discards=0, evictions=0) |
| `get_image` | `docs/architecture/image-acquisition-step-8/output/rig/rig-1-a1/probe-get_image.json` | cold med=143.73 / p95=152.62 / max=152.62 ms; warm med=33.24 / p95=33.54 / max=33.54 ms |
| `rtt` | `docs/architecture/image-acquisition-step-8/output/rig/rig-1-a1/probe-rtt.json` | stopped med=0.663 / p95=1.127 ms; streaming med=0.651 / p95=1.056 ms; delta=-0.012 ms |

- **Step 9a Trigger** (`streaming_median - stopped_median > 5.0 ms`, informational only): `NOT TRIGGERED` (delta `-0.012 ms`)

### 5.3 Host RMW and Socket Buffers

- `RMW_IMPLEMENTATION`: `rmw_cyclonedds_cpp`
- `ROS_DOMAIN_ID`: `42`
- `ROS_AUTOMATIC_DISCOVERY_RANGE`: `LOCALHOST`
- `net.core.rmem_max`: `4194304`
- `net.core.rmem_default`: `212992`

### 5.4 Camera Baseline and Restoration

- Captured baseline: `{"AcquisitionFrameRate": 69.71556091308594, "AcquisitionFrameRateEnable": false, "ExposureTime": 4999.455, "Height": 1032, "PixelFormat": "Mono8", "TriggerMode": "Off", "TriggerSelector": "FrameStart", "Width": 1296, "extra_features": {"AcquisitionFrameRateMode": "Basic", "ExposureAuto": "Off", "ExposureMode": "Timed", "OffsetX": 0, "OffsetY": 0}}`
- Note: `AcquisitionFrameRateEnable` started `false`; `AcquisitionFrameRate` was read-only derived and was not written during restoration.
- Cleanup mutation reasons: `['xml-launch:driver_a', 'cli-write', 'xml-launch:driver_b', 'probe:bringup', 'probe:feed', 'probe:load', 'probe:get_image', 'probe:rtt']`
- Restore report: `{"baseline_derived_frame_rate_hz": 69.71556091308594, "derived_frame_rate_hz": 69.71556091308594, "extra_features_verified": {"AcquisitionFrameRateMode": "Basic", "ExposureAuto": "Off", "ExposureMode": "Timed", "OffsetX": 0, "OffsetY": 0}, "rate_control_disabled": true, "restored": ["AcquisitionFrameRateEnable"], "verified": ["PixelFormat", "Width", "Height", "TriggerMode", "ExposureTime", "AcquisitionFrameRateEnable", "TriggerSelector"]}`
- Drivers left after cleanup: `[]`
- Post-cleanup VmbC read-only verification: `ok=True`

## 6. Remaining Step 9 Operator-Assisted Work

The following exercises are outside automated Step 8 and remain for Step 9 with Logan at the hardware:

- Unplug check (`camera_feed_probe --mode feed --duration 120` or `camera_feed_probe --ros-args -p mode:=feed -p duration:=120`, pull PoE cable 10 s after 20 s, verify `kOutage` within 400 ms and epoch 2 reconnect).
- Settings load recovery check (`settings_file:=/nonexistent.xml` + profile correction via `camera_feed_probe --mode feed` or `camera_feed_probe --ros-args -p mode:=feed`).
- Timestamp basis check (`camera_feed_probe --mode stamps` or `camera_feed_probe --ros-args -p mode:=stamps` with `use_ros_time:=false` and outside RELIABLE reader at 30 Hz and 69.7 Hz).
- Host stamps restoration check (`use_ros_time:=true`).
- Controlled wedge recovery verification (`camera_feed_probe --mode wedge` or `camera_feed_probe --ros-args -p mode:=wedge`, Mono10 refusal wedge, driver restart, recovered epoch > pre-wedge epoch).
- Step 9a mitigation follow-up if the RTT trigger fired above.
- Removal of temporary `camera_feed_probe` after Step 8 and Step 9 close.
