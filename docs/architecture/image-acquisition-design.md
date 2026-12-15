# Image acquisition design

This document designs image acquisition for the `venimapping_camera` package. The camera is an Allied Vision Alvium G1-130 VSWIR on PoE. The `vimbax_ros2_driver` node drives it. One in-process C++ consumer reads the frames. The document says what we build, why we made each important choice, how to implement it, and how to verify it.

## 1. Summary

The design adds image acquisition to `venimapping_camera` with three new targets, no new package, and no driver patch. It keeps a split between a control plane and a data plane.

What the design proposes:

1. A ROS-free data plane. `ImageFrame` holds the received message through a shared owner, so no pixel copy occurs. `FrameSource` keeps one subscription on `<namespace>/image_raw` with BEST_EFFORT, KEEP_LAST 2. Each `FrameSubscription` has its own bounded queue, default capacity 1, drop oldest. A subscription can outlive its source, because it holds its own queue block and lock state.
2. Frame identity. Each frame carries `receive_seq`, a count per source from 1, and `stream_epoch`, which only the controller starts. An admission gate discards frames with a stamp at or below the epoch boundary.
3. A ROS-free `AcquisitionController` on one worker thread. The worker is the only gateway caller. Counted leases decide when the stream starts and stops. Each `Feed` owns its subscription alone.
4. A start sequence. The worker reads back the camera profile, corrects it only after a confirmed stop, checks the final format against the driver gate, waits for a matched reader, opens admission, and then calls `stream_start`.
5. Recovery rules. One reconciliation stop separates a wedged driver from a transient failure. A 250 ms silence threshold leads to a connection check, an outage state, and a new epoch after a reconnect. Each stream state has a rule for new requests.
6. Get image. It samples a running stream, or it starts free run when idle. It returns a frame received after the request, inside one deadline of 2000 ms. `feed_open` has its own deadline of 5000 ms.
7. A contractual error domain, `kAcquisition`, with 11 fixed codes. Driver errors pass unchanged.
8. Bring-up. The driver loads a 30 Hz Mono8 profile from a settings file on each open. `camera.yaml` pins `autostream: 0`, `buffer_count: 7`, `use_ros_time: true`, and a raw-only plugin filter.
9. Four test tiers. Unit tests run without ROS on fakes that share the real admission code. A temporary feed probe and five hardware checks run on the rig.
10. Nine implementation steps and one conditional step. Each step builds alone and has an exit check.

Phase 1 leaves out the software trigger, `CameraInfo` pairing, a ROS service for get image, device stamps, and driver patches. The section "Deferred scope" gives the trigger to start each one.

Open items:

1. Nine decisions wait for Logan (section 15). The design runs on a stated working assumption for each one.
2. The timestamp source (L1) is a working assumption. Two positions exist and no measurement separates them.
3. One empirical gate decides whether the image subscription moves to a second node and executor (section 15, "Empirical gates").

## 2. Conventions

Evidence labels:

1. `[F]` is a fact with a citation.
2. `[A]` is a working assumption. It is cheap to reverse. The text states what depends on it.
3. `[Q]` is an open question.

A label appears where a finding, assumption, or question is defined. Later references do not repeat it.

Citation forms:

1. `path:line` is a path from the project worktree root.
2. `driver:path:line` is a path from the driver root `vimbax_ros2_driver/`.
3. `ros:path:line` is a path from the ROS 2 Jazzy source root `ros2-jazzy/src/`.
4. `vimbax:path:line` is a path from `/opt/vimbax`.
5. `c1 §3.5` is section 3.5 of camera check record c1. The section "Measured camera behavior" names the three records.

Stable IDs:

1. `R1` to `R16` are requirements that Logan has not yet answered. Section 5 lists each one with its working assumption.
2. `T` and `P` IDs are technical unknowns and technical assumptions. Section 5 lists them.
3. `L1` to `L9` are the decisions for Logan (section 15).
4. Test names such as `Controller.ColdFeedOrder` are the cases in section 11.

## 3. Current state

This section gives the acquisition path at the project checkpoint and in the driver. It comes from two independent code traces that were reconciled. Its `path:line` citations refer to the code at the checkpoint, not to the current files.

### Project code

1. `[F]` No project code receives pixels. No file under `src/` contains `image_raw` or `sensor_msgs`. `venimapping_camera` does not depend on `sensor_msgs` (`src/venimapping_camera/package.xml:15-16`).
2. `[F]` `camera.launch.py` starts one process, `vimbax_camera/vimbax_camera_node`, with the node name `vimbax_camera` and the namespace from `camera_namespace`, default `/vimbax_camera` (`src/venimapping_bringup/launch/camera.launch.py:19-41`). Topics and services resolve under `/vimbax_camera`.
3. `[F]` `camera.yaml` sets only `camera_id: "0GPF3"` and `autostream: 0` under the key `/**/vimbax_camera` (`src/venimapping_bringup/config/camera.yaml:9-12`). All other driver parameters keep their defaults: `buffer_count` 7, `use_ros_time` false, `settings_file` and `camera_info_url` empty (`driver:vimbax_camera/src/vimbax_camera_node.cpp:276-305`, `:415-418`).
4. `[F]` `settings_file` and `camera_info_url` are read-only parameters. `use_ros_time` and `buffer_count` can change at run time (`driver:vimbax_camera/src/vimbax_camera_node.cpp:282-305`, `:415-418`).
5. `[F]` `CameraGateway` is a ROS-free C++23 abstract class with 30 pure virtual methods. They cover connection, status, stream start and stop, settings, and each feature type (`src/venimapping_camera/include/venimapping_camera/camera_gateway.hpp:35-138`). Each feature getter and setter takes a `FeatureModule` argument. The camera features are under `FeatureModule::kRemoteDevice` (`src/venimapping_camera/include/venimapping_camera/types/feature_module.hpp:15-21`).
6. `[F]` The gateway contract states "no clamping, fallback, retry, readback, or validation" (`src/venimapping_camera/include/venimapping_camera/camera_gateway.hpp:24-26`).
7. `[F]` Each gateway call checks the bound thread, waits for the service, and waits for the reply against one deadline (`src/venimapping_camera/src/vimbax_camera_gateway.cpp:147-211`). At the deadline, the gateway removes the pending request and returns a `kGateway` timeout (`src/venimapping_camera/src/vimbax_camera_gateway.cpp:187-201`). A setter that times out can still have been applied (`src/venimapping_camera/src/gateway_support/vimbax_service_calls.hpp:79-94`). A caller cannot cancel a call that has started.
8. `[F]` The gateway thread check detects misuse and does not synchronize. If the bound thread also spins the node, each call times out (`src/venimapping_camera/include/venimapping_camera/vimbax_camera_gateway.hpp:45-47`, `:63-64`).
9. `[F]` A nonzero driver `error.code` becomes a `kDriver` error with code and text unchanged. Gateway diagnostics 1 to 5 are for logs and tests only (`src/venimapping_camera/src/vimbax_camera_gateway.cpp:213-229`, `src/venimapping_camera/src/gateway_support/gateway_errors.hpp:15-22`).
10. `[F]` `camera_status()` leaves `TriggerSelector` on its last value (`src/venimapping_camera/include/venimapping_camera/vimbax_camera_gateway.hpp:69-71`). The controller never calls it in phase 1.
11. `[F]` `camera_gateway_probe` is the only executable and is marked temporary (`src/venimapping_camera/CMakeLists.txt:50-56`). It returns early if a setter fails, so it does not guarantee that it restores the camera (`src/venimapping_camera/probes/camera_gateway_probe.cpp:744-768`).
12. `[F]` `package.xml` declares `ament_cmake_gtest`, but the build defines no test target (`src/venimapping_camera/package.xml:18`, `src/venimapping_camera/CMakeLists.txt:18-77`). `venimapping_bringup` installs `config/` and `launch/` and has no tests (`src/venimapping_bringup/CMakeLists.txt:14`).
13. `[F]` The package installs each header under `include/` and no header under `src/` (`src/venimapping_camera/CMakeLists.txt:58-63`). Private headers live under `src/gateway_support/`.
14. `[F]` The launch `Node` sets no `output` argument (`src/venimapping_bringup/launch/camera.launch.py:35-41`). The default `output` is `log`, which also sends the process stderr to the screen (`ros:ros2/launch/launch/launch/actions/execute_process.py:217-219`).
15. `[F]` `env.sh` keeps an `RMW_IMPLEMENTATION` value that the user already set (`scripts/env.sh:127-134`).

### Driver stream lifecycle

| Call | State before | Result | Evidence |
|---|---|---|---|
| `stream_start` | `kStopped` | Start, then `kActive`, or an error | `driver:vimbax_camera/src/vimbax_camera.cpp:414-515` |
| `stream_start` | `kActive` | Success, no effect | `driver:vimbax_camera/src/vimbax_camera.cpp:516-517` |
| `stream_start` or `stream_stop` | `kStarting` or `kStopping` | -15 | `driver:vimbax_camera/src/vimbax_camera.cpp:518-519`, `:584-585` |
| `stream_stop` | `kStopped` | Success, no effect | `driver:vimbax_camera/src/vimbax_camera.cpp:582-583` |
| either | camera unavailable | -3 | `driver:vimbax_camera/src/vimbax_camera_node.cpp:1551-1553`, `:1571-1573` |

1. `[F]` Each error return in `start_streaming` leaves `kStarting`. Each error return in `stop_streaming` leaves `kStopping` (`driver:vimbax_camera/src/vimbax_camera.cpp:416-510`, `:527-575`). In that state both services return -15, and `status.streaming` is true in `kStarting` (`driver:vimbax_camera/src/vimbax_camera.cpp:1508-1513`). No service resets the state. A new camera object from a reopen starts in `kStopped` (`driver:vimbax_camera/src/vimbax_camera_node.cpp:371`, `driver:vimbax_camera/include/vimbax_camera/vimbax_camera.hpp:317`).
2. `[F]` Start and stop serialize. Both stream services share one MutuallyExclusive group, and the node functions lock `stream_state_mutex_` (`driver:vimbax_camera/src/vimbax_camera_node.cpp:650-651`, `:1554`, `:1574`, `:1589-1591`, `:1653-1655`). A -15 therefore comes only from a state that an earlier failure left behind, not from a race.
3. `[F]` Each successful start and stop takes at least 100 ms, because the command poll sleeps 100 ms (`driver:vimbax_camera/src/vimbax_camera.cpp:503`, `:529`, `:674-688`).
4. `[F]` With `autostream: 0`, only `stream_start` and the reconnect restart start the stream (`driver:vimbax_camera/src/vimbax_camera_node.cpp:588-593`, `:1538-1554`).
5. `[F]` After a reopen, the driver restarts a stream that was active or starting at the disconnect, and it ignores the result (`driver:vimbax_camera/src/vimbax_camera_node.cpp:551`, `driver:vimbax_camera/src/vimbax_camera.cpp:1508-1513`).
6. `[F]` A `buffer_count` change while the camera is disconnected calls `is_streaming()` on a null pointer (`driver:vimbax_camera/src/vimbax_camera_node.cpp:311-312`, `:554`). The driver refuses a `buffer_count` change while `is_streaming()` is true (`driver:vimbax_camera/src/vimbax_camera_node.cpp:307-321`).
7. `[F]` The driver starts its frame processing thread before `CaptureStart` and `AcquisitionStart`, which can still fail (`driver:vimbax_camera/src/vimbax_camera.cpp:458-510`). A format refusal returns before `CaptureStart` (`driver:vimbax_camera/src/vimbax_camera.cpp:427-431`, `:484`).
8. `[F]` The `stream_start` and `stream_stop` handlers take a shared lock on `camera_mutex_`. The functions they call take a second shared lock on the same `std::shared_mutex` in the same thread (`driver:vimbax_camera/src/vimbax_camera_node.cpp:1544`, `:1564`, `:1590-1591`, `:1654-1655`, `driver:vimbax_camera/include/vimbax_camera/vimbax_camera_node.hpp:114`). `[A]` C++ does not define a recursive shared lock, so a disconnect that asks for the unique lock between the two locks can hang (P4).

### Image publishing

1. `[F]` One `image_transport::CameraPublisher` publishes `image_raw` and `camera_info` with one shared header (`driver:vimbax_camera/src/vimbax_camera_node.cpp:350-364`). `camera_info` carries only width and height when the calibration size differs from the frame (`driver:vimbax_camera/src/vimbax_camera_node.cpp:1620-1628`). The plugin filter does not affect it.
2. `[F]` Publisher QoS is RELIABLE, KEEP_LAST 10, VOLATILE. No parameter changes it (`driver:vimbax_camera/src/vimbax_camera_node.cpp:354-357`). A RELIABLE publisher matches a BEST_EFFORT reader (`ros:ros2/rmw_dds_common/rmw_dds_common/src/qos.cpp:114-124`).
3. `[F]` `image_transport` advertises one subtopic for each installed plugin unless `image_raw.enable_pub_plugins` limits it (`ros:ros-perception/image_common/image_transport/src/publisher.cpp:112-155`).
4. `[F]` The driver has no snapshot service. Pixels leave the driver only on `image_raw` (`driver:vimbax_camera/src/vimbax_camera_node.cpp:660-1579`).
5. `[F]` The start gate admits Mono8, Mono12, Mono16, Bayer 8 to 16 bits, Rgb8, Bgr8, and three YUV422 formats (`driver:vimbax_camera/src/vimbax_camera.cpp:1621-1651`). A gate failure leaves `kStarting`.
6. `[F]` Mono12 publishes as `mono16`, shifted left by 4 bits. The message does not record the shift (`driver:vimbax_camera/src/vimbax_camera.cpp:1781-1806`).
7. `[F]` CycloneDDS loans only self-contained types. `sensor_msgs/Image` has unbounded fields, so each subscription gets a deserialized heap copy (`ros:ros2/rmw_cyclonedds/rmw_cyclonedds_cpp/src/rmw_node.cpp:2479`, `:2984`). The deserialization runs on the executor thread.
8. `[A]` A RELIABLE reader can make the driver block in `publish` on a slow reader. The buffer then returns late to the SDK, and the SDK drops frames (T9).

### Timestamps and frame identity

1. `[F]` With `use_ros_time: false`, `header.stamp` is the SDK frame timestamp. The G1-130 has no `DeviceTimestampFrequency`, so the driver publishes raw ticks as nanoseconds (`driver:vimbax_camera/src/vimbax_camera.cpp:1777`). The measured value is in "Measured camera behavior".
2. `[F]` With `use_ros_time: true`, `header.stamp` is `node->now()` in the frame thread, after the transform and before publish (`driver:vimbax_camera/src/vimbax_camera_node.cpp:1608-1609`).
3. `[F]` The driver reads `use_ros_time` on each frame. A change during a stream changes the time basis between two frames (`driver:vimbax_camera/src/vimbax_camera_node.cpp:1608`).
4. `[F]` `header.frame_id` names a TF frame, not a frame instance (`driver:vimbax_camera/src/vimbax_camera_node.cpp:409-412`, `:1605`). The message carries no counter, and the SDK `frameID` feeds only the gap log (`driver:vimbax_camera/src/vimbax_camera_node.cpp:1596-1603`). The CycloneDDS RMW does not fill the sequence fields of the message info (`ros:ros2/rmw_cyclonedds/rmw_cyclonedds_cpp/src/rmw_node.cpp:3274-3285`).

### Frame loss visibility

| Where a frame is lost | What shows it | Evidence |
|---|---|---|
| SDK receives an incomplete frame | WARN log. Not published. | `driver:vimbax_camera/src/vimbax_camera.cpp:1739-1742` |
| SDK has no free buffer | WARN log "N frames missing" at the next frame | `driver:vimbax_camera/src/vimbax_camera_node.cpp:1596-1601` |
| DDS sample rejected at the reader | `message_lost` event | `ros:ros2/rmw_cyclonedds/rmw_cyclonedds_cpp/src/rmw_node.cpp:3943-3955` |
| Reader KEEP_LAST history replaces an unread sample | Nothing | `ros:eclipse-cyclonedds/cyclonedds/src/core/ddsc/src/dds_rhc_default.c:854-875` |
| Project queue evicts a frame | Only a counter that the project writes | No code yet |

The overwrite branch of the reader history sets no sample-lost status. The only raise of that status in the DDS source is the rejected-sample branch (`ros:eclipse-cyclonedds/cyclonedds/src/core/ddsc/src/dds_rhc_default.c:1643-1647`). A reliable reader therefore does not move all loss into the project queue, where the project could count it.

### Commands, triggers, and connection

1. `[F]` `features/command_run` runs any command feature. The reply has no frame identity (`driver:vimbax_camera/src/vimbax_camera_node.cpp:1039-1067`).
2. `[F]` `status` writes each `TriggerSelector` value to read the trigger state, and it leaves the selector at the last value (`driver:vimbax_camera/src/vimbax_camera.cpp:1452-1473`). A `status` call between a selector write and a mode write changes the target of the mode write.
3. `[F]` No ROS event exists for frames, stream state, or connection. While the camera is unavailable, each camera service returns -3 (`driver:vimbax_camera/src/vimbax_camera_node.cpp:721-723`, `:1551-1553`). The driver logs a disconnect and a reconnect and publishes no message for them (`driver:vimbax_camera/src/vimbax_camera_node.cpp:547-549`, `:558-559`).
4. `[F]` On a reconnect, a detached thread reopens the camera and loads `settings_file`. A failed load only logs an error (`driver:vimbax_camera/src/vimbax_camera_node.cpp:390-400`, `:556-568`).
5. `[F]` The `connected` service returns `camera_ != nullptr` only (`driver:vimbax_camera/src/vimbax_camera_node.cpp:1520-1527`).
6. `[F]` If the first open fails, the driver calls `rclcpp::shutdown()` (`driver:vimbax_camera/src/vimbax_camera_node.cpp:375-382`).
7. `[A]` A power cycle resets features that the project wrote through services. Only `settings_file` values return after a reopen (R16).

## 4. Measured camera behavior

Three short checks ran on the Alvium G1-130 VSWIR, device `DEV_000A471E3D7C`, over PoE at `/vimbax_camera` with `autostream` 0. The three check records are:

1. `c1`: `docs/architecture/image-acquisition-planning/claude/camera/c1.md`. It covers formats, size, rate, stamps, start latency, and access modes.
2. `c2`: `docs/architecture/image-acquisition-planning/claude/camera/c2.md`. It covers the software trigger.
3. `c3`: `docs/architecture/image-acquisition-planning/codex/camera/c3.md`. It covers the 30 Hz rate profile.

The run log `docs/architecture/image-acquisition-planning/camera-log.md` shows that after each check the runner stopped the stream, restored and verified each listed feature, and left no driver process. This section is the only home of the measured values. Other sections cite it by name.

### Measured results

Each row is a measured result `[F]` unless the row says otherwise.

c1, formats, size, rate, stamps, start latency, and access modes:

| Question | Result | Source |
|---|---|---|
| Formats offered (T1) | The camera offers Mono8, Mono10, Mono10p, Mono12, Mono12p, Mono12Packed. The default after driver start is Mono8. Streams at Mono8 and at Mono12 ran with no error. | c1 §2.1 step 3, §3.1 |
| Size and payload (T2) | Full sensor 1296 x 1032. Mono8 1,337,472 bytes, `step` 1296. Mono12 2,674,944 bytes, `step` 2592. | c1 §3.2 |
| Free-run rate (T3) | 69.721 Hz Mono8, intervals 13 to 16 ms, 93.2 MB/s. 45.124 Hz Mono12, intervals 21 to 23 ms. `ExposureTime` 4999.455 us. | c1 §3.3 |
| Timestamp (T4) | No `DeviceTimestampFrequency`. The header stamp is camera-clock nanoseconds, about 12674 s, not comparable with host time. Drift 13 ppm or less over 42 s. | c1 §3.4 |
| Start latency (T5) | The first frame arrives about 30 ms (Mono8) and 43 ms (Mono12) after the driver starts to handle `stream_start`. The reply comes 79 ms and 69 ms later. A reader made after the reply misses 3 to 5 frames. | c1 §3.5 items 1 to 3 |
| CLI call time | 586.6 ms per call. It includes process start and discovery, so it does not predict an in-process gateway call. | c1 §3.5 item 4 |
| Calibration | No calibration file exists for this camera. | c1 §3.5 item 5 |
| Access while streaming (T7) | `PixelFormat`, `Width`, and `TriggerMode` become read only. `ExposureTime` and `AcquisitionFrameRateEnable` stay writable. `AcquisitionFrameRate` is read only while the enable is false. | c1 §3.6 |
| Initial rate state at the check (T8) | `AcquisitionFrameRateEnable` exists. At the start of c1 it read false, and `AcquisitionFrameRate` read 69.71556 Hz. Free run then gave 69.7 Hz. c1 made no power cycle, so this is the observed state at the check, not a measured power-on default. | c1 §2.1 steps 8 and 9, §3.7 item 1 |
| Driver loss log | No "frames missing" and no "Frame with status" line in about 3100 Mono8 frames and 630 Mono12 frames at `buffer_count` 7. | c1 §3.7 item 2 |

Driver gate facts for the c1 formats. These come from the driver source and not from a check. c1 did not start a stream in a format that the gate refuses (c1 §5 item 8).

1. `[F]` Formats on the gate. Of the six offered formats, only Mono8 and Mono12 pass the driver start gate (`driver:vimbax_camera/src/vimbax_camera.cpp:1621-1651`).
2. `[F]` Format refusal. A `stream_start` at an offered format that is not on the gate, for example Mono10, returns -18 (`VmbErrorNotSupported`) before `CaptureStart`. It leaves the driver in `kStarting` (`driver:vimbax_camera/src/vimbax_camera.cpp:414-431`, `vimbax:api/include/VmbC/VmbCommonTypes.h:243`).

c2, software trigger:

| Question | Result | Source |
|---|---|---|
| Trigger features (T6) | `TriggerSelector` `FrameStart`, `TriggerSource` `Software`, and the `TriggerSoftware` command exist. | c2 §3.1 |
| One command, one frame | With `TriggerMode` `On` under `FrameStart`, each of the 7 commands that gave a frame gave exactly one. Commands 1 and 6 returned error code 0 and gave no frame. Command 1 had no selector write before it. c2 attributes command 6 to a `status` call that moved the selector. | c2 §3.2, §3.3 |
| Selector writes | Command 1 had no selector write before it and gave no frame. Seven of the eight commands with a `FrameStart` write just before them gave one frame. A `status` call between a selector write and a mode write sent the mode write to the wrong selector at least 3 times in 13 windows. | c2 §3.3 items 1, 2, 5, 6 |
| Selector during a stream | `TriggerSelector` is writable during acquisition. Runner `status` calls moved it many times during both streams, and `TriggerMode` under `FrameStart` did not change. | c2 §3.3 item 7, §5 item 9 |
| CLI command timing | One `command_run` took 577.9 to 589.4 ms of CLI time. The request reached the driver about 273 to 284 ms after the CLI start. | c2 §3.4 |

`[A]` Selector dependency. c2 infers from the command outcomes that `TriggerSoftware` acts on the selector that is current when it runs (c2 §3.3 item 3). No check read the selector at the moment of each command.

c3, 30 Hz rate profile:

| Question | Result | Source |
|---|---|---|
| Rate access after enable (T8) | With `AcquisitionFrameRateEnable` true and the stream stopped, `AcquisitionFrameRate` is readable and writable. Range 1.04e-05 to 69.71556 Hz. | c3 §3 items 1, 2 |
| 30.0 Hz write | The write succeeded. The read back was 30.000001907348633 Hz. | c3 §3 item 3 |
| Delivered rate | 30.010 Hz over a window of 555 inter-message intervals, intervals 32 to 34 ms. The longest interval was 34 ms. | c3 §3 item 4 |

### Derived estimates

Each row comes from arithmetic on the measured results. No check measured it directly.

| Estimate | Derivation | Used by |
|---|---|---|
| Mono8 frame is 1.34 MB. Four distinct payloads are 5,349,888 bytes. | 1,337,472 bytes per frame, times 4 | Memory bound in the data plane |
| Cold `stream_start` reply about 110 ms after the driver starts to handle the call | 30 ms to the first frame plus 79 ms to the reply, 109 ms | Cold get image time, first-frame limit |
| In-process trigger latency about 17 to 32 ms after the command is sent | c2 reconstruction from the CLI and driver log times, and a physical floor of 5.0 ms exposure, 10.7 ms link transfer, and 1.4 to 2.3 ms DDS (c2 §3.4 items 1 to 3) | Phase 2 trigger path only |
| The trigger frame arrives about 76 to 101 ms before the `command_run` reply | c2 reconstruction from the CLI exit time less the 190 to 200 ms after the reply (c2 §3.4 item 4). The 100 ms command poll in the driver agrees with the order (`driver:vimbax_camera/src/vimbax_camera.cpp:674-688`) | Phase 2 trigger path only |
| Warm get image limit of 67 ms in the `get_image` probe mode | Two frame periods at 30 Hz, 2 / 30 Hz. c1 states the warm wait as at most two frame periods (c1 §4, row R7) | Probe pass condition |
| Five frame periods are 167 ms at 30 Hz | 5 / 30 Hz | Silence threshold of 250 ms |
| Float tolerance 0.001 against a read back error of 1.9e-6 Hz | 30.000001907348633 minus 30.0 | Profile comparison |
| Warm get image about one frame period, 33 ms at 30 Hz | 1 / 30 Hz | Get image timing |
| Without a deadline, a camera that does not answer blocks a cold `feed_open` for about 50 s | About 25 calls at the 2000 ms gateway timeout. These are 8 reads, up to 8 writes, 8 reads, and `stream_start` | `FeedOptions::deadline` |
| The first-frame limit of 2000 ms is about 18 times the 110 ms from the start of `stream_start` handling to its reply. The first frame comes before the reply. | 2000 / 110 | Bring-up check |

### Rules that rest on these measurements

| Design rule | Measurement |
|---|---|
| Format allow-list and the check before `stream_start` | Formats offered, and the driver gate facts (format refusal, formats on the gate) |
| Byte bounds and memory estimates | Size and payload, free-run rate |
| Match before start, admission before `stream_start` | Start latency |
| Stamp basis check of 1 s | Timestamp |
| Phase 1 writes no shape value during a stream | Access while streaming |
| 30 Hz profile, enable written before the rate, tolerance 0.001 | Rate access after enable, 30.0 Hz write |
| Silence floor of 250 ms | Delivered rate at 30 Hz, free-run intervals at 69.7 Hz |
| `buffer_count` 7 | Driver loss log |
| Selector write before each `TriggerMode` read | Selector writes, selector during a stream, and the selector dependency inference |
| No software trigger in phase 1 | Trigger features, one command one frame |

### Step 1 measurements on camera 0GPF3

The [Step 1 report](image-acquisition-step-1/output/report.md) and [rig results](image-acquisition-step-1/output/rig/rig-1-a1/results.json) record these observations on the Alvium G1-130 VSWIR. They apply to this rig and the files tested.

| Check | Observed result |
|---|---|
| Controlled writes | A 10000.0 µs request gave 10004.707 µs. The 4.707 µs difference was less than the reported 13.172 µs increment. A 20.0 Hz request gave 20.0 Hz. |
| Restart without power loss (P11) | In a separate restart test without a profile reload, 10004.707 µs and 20.0 Hz survived. Rate control remained enabled. This test did not cover a power cycle. |
| Default reopen (P2) | All seven profile values matched. Exposure was 4999.455 µs and rate was 30.000001907348633 Hz. The five retained settings outside the profile also matched. |
| Launch overrides | The live driver reported host stamps enabled and the installed settings path. |
| Initialization and capture | All six waits succeeded in 13.57 to 15.08 s. The control log showed the failed load on line 12 and initialization on line 19. |

### Questions that no check answered

1. `[Q]` The spread of device stamp deltas, and whether a stamp gap counter agrees with the driver loss log. The feed probe `stamps` mode measures it.
2. `[Q]` The gateway round-trip time under image load (P10). The `rtt` mode measures it.
3. `[Q]` `AcquisitionFrameRate` writability during a stream (T7). Phase 1 does not need it.
4. `[Q]` The device stamp origin and its exposure event (T4).
5. `[Q]` The match time between reader creation and the first matched publisher (T12). The `feed` mode measures it.

## 5. Requirements and working assumptions

### Requirements from Logan

No requirement below has an answer from Logan. Each row is a working assumption `[A]`. Cost to reverse is Low when one value or one file changes, Medium when a contract or a sequence changes, and High when a package or an owner changes.

| Id | Unknown | Working assumption | What depends on it | Cost to reverse |
|---|---|---|---|---|
| R1 | Frame consumers and their process | One C++ consumer in the same process, on the driver host | Package layout, port shape, consumer API, several consumers, timestamp source, caller interface, L2 | High |
| R2 | Resolution, ROI, binning | Full sensor, 1296 x 1032, no binning. Interfaces take size and `step` from each frame. | Byte bounds, bring-up profile | Low |
| R3 | Pixel format and bit depth | Mono8 in phase 1. Mono12 only if a consumer needs more than 8 bits. | Pixel interpretation, bring-up profile, format allow-list, L5 | Low |
| R4 | Feed frame rate | 30 Hz Mono8 free run. The design must also carry 69.7 Hz Mono8, 93.2 MB/s. | Subscriber QoS, queue and `buffer_count`, bring-up profile, outage threshold | Low |
| R5 | Memory budget for held frames | At most `(queue capacity + frames the consumer holds) x 1.34 MB` per subscription | Queue and `buffer_count`, `ImageFrame` contract, several consumers | Low |
| R6 | Freshness for get image | "Received after the request" is enough. | Get image freshness, get image source, deadline, L4 | Medium |
| R7 | Maximum wait for get image | Cold up to 2 s. Warm about one frame period, 33 ms at 30 Hz. | Idle behavior, get image deadline, L6 | Low for a cold limit of about 200 ms or more. A lower cold limit needs a linger (L6). |
| R8 | Get image rate and overlap | Less than once per second. It may overlap a feed and must not stop it. | Several consumers, idle behavior, get image during a feed, L6 | Low |
| R9 | Feed loss tolerance | The feed may drop frames. Newer frames have priority. Each visible drop is counted. | Subscriber QoS, queue and `buffer_count`, loss reporting, L1, L7 | High if loss must be zero |
| R10 | Time basis | Consumers need a stamp on the host clock. No PTP or hardware sync. | Timestamp source, L1 | Medium |
| R11 | Intrinsics with each frame | Not in phase 1 | Frame type, calibration | Low |
| R12 | Topology and middleware | Driver and consumers on one host with CycloneDDS | Transport, subscriber QoS, timestamp source, L2 | Medium |
| R13 | Driver fork patches | The design works without a patch. | Start and stop failure rules, driver changes, L3 | Low |
| R14 | Outage behavior | An outage does not close a feed. The feed reports it and starts a new epoch. | Frame identity, outage rules, L9 | Low |
| R15 | Other driver clients | While the project acquires, no other client writes features, calls stream services, or calls `status`. | Stream ownership, configuration, trigger association, L8 | Medium |
| R16 | Persistence of feature writes | A power cycle resets service writes. The profile must apply again after each reopen. | Configuration, outage rules | Medium |

### Technical assumptions

T1, T2, T5, T6, and T8 are closed by the camera checks (section 4). The rows below stay open or rest on a working assumption.

| Id | Assumption now | What depends on it | Cost to reverse |
|---|---|---|---|
| T3 | Free run gives 69.7 Hz Mono8 and 45.1 Hz Mono12 at `ExposureTime` 4999.455 us. A 30.0 Hz write gives 30.010 Hz. | R4, queue and `buffer_count`, outage threshold | Low |
| T4 | The device stamp origin and its exposure event stay unknown. Phase 1 does not use the device stamp. | Timestamp source, loss reporting | Low |
| T7 | `AcquisitionFrameRate` writability during a stream stays unknown. Phase 1 does not need it. | Phase 2 rate control | Low |
| T9 | A RELIABLE reader can make the driver block in `publish`. The BEST_EFFORT reader avoids it. | Subscriber QoS, queue and `buffer_count` | Low |
| T10 | The installed `image_transport` plugins are unknown. The bring-up filter removes the dependency. | Transport | Low |
| T11 | Host socket buffers are not tuned. Bring-up lists the 8 MiB values as a host check. | Subscriber QoS | Low |
| T12 | Match time is unknown. The feed start waits on the match, so no rule needs the number. | Feed start, get image idle behavior | Low |
| P1 | The camera power-on values equal the phase 1 shape values. | Configuration, outage rules | Low |
| P2 | Step 1 verified agreement between the settings and profile files on 0GPF3. Repeat the check after a controlled reopen. | Configuration | Low |
| P3 | One frame take costs a few milliseconds on the executor thread. | Threads | Low |
| P4 | The double shared lock in the driver does not hang on glibc. | Driver changes, L3 | Medium |
| P5 | A `buffer_count` change during a disconnect crashes the driver. Only the file sets it. | Queue and `buffer_count`, driver changes | Low |
| P6 | Host `CLOCK_REALTIME` does not step back during acquisition. | Timestamp source, outage rules, admission | Low |
| P7 | `get_publisher_count()` is safe from the worker while the executor spins. | Feed start, `FrameSource` contract | Low |
| P8 | `std::chrono::system_clock` reads `CLOCK_REALTIME` on the project toolchain. | Admission | Low |
| P9 | A 1 s limit between the header stamp and the receipt time catches a device-clock stamp and never rejects a host stamp. | Admission, bring-up | Low |
| P10 | Each in-process gateway call takes a few milliseconds, so the cold path is less than 500 ms. The `rtt` probe mode measures it. | Get image deadline, `FeedOptions::deadline` | Low |
| P11 | Step 1 observed exposure and rate persistence across a driver restart on 0GPF3 without a power cycle. R16 covers power loss separately. | Bring-up | Low |

## 6. Architecture overview

### Components

```mermaid
flowchart LR
    subgraph driver["vimbax_camera_node, separate process"]
        SVC["services: features, stream_start, stream_stop, connected"]
        TOPIC["topic: image_raw, BEST_EFFORT reader allowed"]
    end
    subgraph adapters["venimapping_camera adapters, ROS inside"]
        VXG["VimbaXCameraGateway, exists"]
        VXF["VimbaXFrameSource, new"]
    end
    subgraph ports["ROS-free ports"]
        CG["CameraGateway, exists"]
        FS["FrameSource, FrameSubscription, ImageFrame, new"]
        FF["FrameFanout, private, new"]
    end
    subgraph policy["ROS-free policy"]
        AC["AcquisitionController, Feed, get_image, new"]
    end
    APP["consumer thread"]
    SVC <--> VXG
    TOPIC --> VXF
    VXG -. implements .-> CG
    VXF -. implements .-> FS
    VXF --> FF
    CG --> AC
    FS --> AC
    AC --> APP
```

| Component | Role |
|---|---|
| `ImageFrame` | Immutable frame value. Shares the received message. No ROS type. |
| `FrameSource`, `FrameSubscription` | Port. One subscription per source. One bounded queue per `FrameSubscription`. Admission and epochs. |
| `FrameFanout`, `FrameFanoutClock` | Private ROS-free core of the source: queues, fan-out lock, admission, counters, and an injectable clock. The adapter and the test fake each hold one by value. |
| `VimbaXFrameSource` | Adapter. One rclcpp subscription on `<namespace>/image_raw`. |
| `AcquisitionController`, `Feed` | Policy. Leases, request deadlines, start sequence, profile readback, recovery, get image. |
| `LeaseLink` | Private shared block between a `Feed` and the worker. Gives the worker a close path and lets a release outlive the controller. |
| `AcquisitionCode` | Contractual error codes in the `kAcquisition` domain. |
| `camera.yaml`, `camera_settings.xml`, `acquisition_profile.yaml`, `camera.launch.py` | Driver parameters, camera profile, expected values. |
| `camera_feed_probe` | Temporary composition root and rig check tool. |

The control plane and the policy layer are one class, `AcquisitionController`. It uses two ports and owns neither of them: `CameraGateway` for driver services and `FrameSource` for frames. A frame push does not fit the gateway contract, which binds blocking calls to one worker thread. A separate `FrameSource` port keeps `CameraGateway` unchanged.

### Threads

| Thread | Started by | Runs | Never calls |
|---|---|---|---|
| Executor thread | composition root | `SingleThreadedExecutor::spin` on the one node: gateway replies, the image callback, the `message_lost` callback | the gateway, the controller, consumer code |
| Controller worker | `AcquisitionController::start` | The bind hook first, then gateway calls, the 100 ms tick, lease changes, and each gateway call of the shutdown | `FrameSubscription::take` or `try_take`, a join of its own thread |
| Consumer thread, one per `Feed` and one per `get_image` call | application | `Feed::take`, `Feed::try_take`, and the `get_image` take loop | the gateway, `FrameSource` |
| Any thread | | `close()`, `stats()`, `status()`, `start()`, `shutdown()` | |

1. Start order: make the node, create the gateway, create the frame source, create the controller, start the executor thread, start the controller worker.
2. Stop order: call the controller shutdown while the executor still spins. Then stop and join the executor. Then destroy the controller, the frame source, the gateway, and the node.
3. `[A]` Phase 1 uses one node and one executor thread. The feed probe measures the gateway round-trip time while stopped and while streaming at 69.7 Hz. If streaming adds more than 5 ms to the median, the composition root moves the subscription to a second node (implementation step 9a). The cost of a one-node design is that the executor thread deserializes each 1.34 MB frame before it handles a gateway reply. A second node and executor from the start would avoid that cost and add a thread that no measurement yet justifies.
4. A `shutdown()` before `start` runs on the calling thread. It completes each queued request with `kFeedClosed` and makes no gateway call.
5. One thread moves the worker `std::thread` object out and joins. Only that thread sets `kStopped`, after its join returns. Each other `start` or `shutdown()` that needs the worker to exit waits for `kStopped`. The worker never joins and never waits.
6. `start` reads the init result and the lifecycle value in one locked section. After a successful `init`, it returns success only in `kStarting`. In `kStopping` or `kStopped`, it returns `kFeedClosed` after the worker has exited.

### Build targets

All targets are in `venimapping_camera`. Each library has its own `install(TARGETS ... EXPORT export_${PROJECT_NAME})` call. Section 12, "CMake layout", gives the install and export rules.

| Target | Kind | Links |
|---|---|---|
| `venimapping_camera_gateway_api` | INTERFACE, exists | none. The error vocabulary adds headers. |
| `venimapping_camera_frame_api` | library, ROS-free | `venimapping_camera_gateway_api` |
| `venimapping_camera_vimbax_frame_source` | library | `venimapping_camera_frame_api`, `rclcpp`, `sensor_msgs` |
| `venimapping_camera_acquisition` | library, ROS-free | `venimapping_camera_gateway_api`, `venimapping_camera_frame_api` |

`[F]` The package already splits a ROS-free INTERFACE target from the ROS adapter target (`src/venimapping_camera/CMakeLists.txt:21-40`). A new package would add a manifest and an export and enforce no new rule.

## 7. Data plane

[F] The driver publishes `sensor_msgs/msg/Image` on `image_raw`. The project gateway uses services and binds blocking calls to one worker thread. (`driver:vimbax_camera/src/vimbax_camera_node.cpp:350-357,1620-1638`, `src/venimapping_camera/src/vimbax_camera_gateway.cpp:49-69`, `src/venimapping_camera/include/venimapping_camera/vimbax_camera_gateway.hpp:45-64`)

The data plane is a separate frame port with a pull interface. The controller composes `FrameSource` with `CameraGateway`. Consumers pull from `FrameSubscription` on their own threads. This keeps frame processing off the executor. The frame API and the VimbaX adapter use separate libraries in `venimapping_camera`.

[A] Phase 1 serves one local C++ consumer on the driver host with CycloneDDS. The controller allows one feed and one outstanding get image request. This assumption sets the local port and the controller queue limits (R1, R12).

[Q] Will a consumer need another process or host, calibration, or more than 8 bits (L2, R11, L5)?

### Frame and pixel ownership

`ImageFrame` is a ROS-free value in `venimapping::camera`. It exposes one `const noexcept` accessor per field. Scalar accessors return by value. `encoding()` and `tf_frame()` return `const std::string&` into the shared frame block. This avoids a string allocation, which can throw, in a `noexcept` accessor.

| Field | Type | Meaning |
|---|---|---|
| `width`, `height` | `std::uint32_t` each | Image dimensions in pixels, from the message. |
| `step` | `std::uint32_t` | Bytes per row, from the message. |
| `encoding` | `std::string` | Wire encoding, unchanged. |
| `is_bigendian` | `bool` | Pixel byte order, from the message. |
| `tf_frame` | `std::string` | Coordinate frame name from `header.frame_id`. |
| `significant_bits` | `std::uint8_t` | Source bit depth from the final verified `PixelFormat` for this epoch. |
| `host_stamp_ns` | `std::int64_t` | Driver stamp on host `CLOCK_REALTIME`, in nanoseconds since the Unix epoch. |
| `receive_seq` | `std::uint64_t` | Receive sequence for this `FrameSource`, starting at 1. |
| `stream_epoch` | `std::uint32_t` | Admission epoch for this `FrameSource`, starting at 1. |
| `pixels()` | `std::span<const std::byte>` | Read-only view into the received payload. |

`ImageFrame::create(ImageFrameFields, std::shared_ptr<const void>, std::span<const std::byte>)` returns `Expected<ImageFrame>`. It returns `kInvalidArgument` if either dimension is zero or if `step × height` exceeds the span size. Compute the product in 64 bits before the comparison.

`ImageFrame` declares `frame_support::FrameFanout` as a friend. The private `stage` factory validates the layout and allocates a mutable frame block before the fan-out lock. The public `create` factory uses the same validation and returns an immutable frame. Under the lock, only `FrameFanout` sets `stream_epoch` and `significant_bits` on its unpublished block. It then moves the sole staging handle into an `ImageFrame` with a const block and publishes that frame to the queues. The frame is immutable after `FrameFanout` publishes it.

The adapter uses the received message as the type-erased owner and points the span into its `data`. The shared frame block holds the fields, owner, and span. A frame copy increments one reference count and allocates no memory. Accessors are safe on any thread. Keep a frame copy alive while using its string references or pixel span. A retained frame stays valid after the subscription, source, and node are gone. [A] The adapter uses the default message allocator, so the payload lifetime does not depend on the node.

[F] The local CycloneDDS receive path uses a regular message because `Image` has unbounded fields. The driver can copy or shift pixels before publish. (`ros:ros2/common_interfaces/sensor_msgs/msg/Image.msg:21-26`, `ros:ros2/rmw_cyclonedds/rmw_cyclonedds_cpp/src/rmw_node.cpp:2949-2984`, `driver:vimbax_camera/src/vimbax_camera.cpp:1695-1712,1781-1806`)

The shared owner means that fan-out adds no pixel copy. A copy per consumer would add memory traffic at the 93.2 MB/s Mono8 load target (see "Measured camera behavior"). The frame passes the payload and encoding unchanged. It adds `significant_bits` because the wire encoding hides the source bit depth. [F] The driver publishes Mono12 as `mono16` with samples shifted left four bits. (`driver:vimbax_camera/src/vimbax_camera.cpp:1791-1797,1835-1844`)

[A] The initial profile uses full-sensor Mono8 at 1296 × 1032 and 30 Hz. The load target is 69.7 Hz. Profile changes affect payload size and load estimates. Each frame carries its own layout (R2 to R5). The measured payload size, rate, and load are in "Measured camera behavior".

### Source, subscription, and backpressure

`VimbaXFrameSource` keeps one ROS subscription for its lifetime, including while idle. The persistent reader removes the need to create a subscription for each get image call, and it stays matched between requests. The worker still checks for a matched publisher before each start. That check can wait up to 1000 ms, inside the request deadline (section 8, "Start sequence", step 6). A cold request can arrive before discovery ends, or after the driver publisher returns.

[F] `rclcpp::wait_for_message` has one form that waits on a subscription that the caller made, and one form that makes a new subscription for each call (`ros:ros2/rclcpp/rclcpp/include/rclcpp/wait_for_message.hpp:31-48`, `:80-103`). These lines show the scope of that API only. They do not establish a library rule against short-lived subscriptions. The reason for the lifetime reader is reuse and matching.

`FrameSource::subscribe` opens an empty project queue. The controller owns stream operations and leases. Get image opens its own capacity-1 subscription on the same source.

```cpp
struct SubscribeOptions {
  std::size_t capacity = 1;
};

struct FrameSubscriptionStats {
  std::uint64_t frames_delivered;
  std::uint64_t queue_evictions;
  std::uint64_t frames_cleared;
};

struct EpochStart {
  std::uint32_t epoch;
  std::int64_t boundary_ns;
};

struct FrameSourceStats {
  std::uint64_t frames_received;
  std::uint64_t frames_admitted;
  std::uint64_t discarded_layout;
  std::uint64_t discarded_stamp_basis;
  std::uint64_t discarded_admission;
  std::uint64_t callback_ns_max;
  std::uint64_t callback_ns_total;
  std::optional<std::uint64_t> transport_lost;
  std::optional<std::chrono::steady_clock::time_point> last_admitted;
  std::uint32_t current_epoch;
  bool admission_open;
};

class FrameSubscription {
 public:
  virtual ~FrameSubscription() = default;
  [[nodiscard]] virtual Expected<std::optional<ImageFrame>> take(
      std::chrono::milliseconds timeout) = 0;
  [[nodiscard]] virtual Expected<std::optional<ImageFrame>> try_take() = 0;
  virtual void close() noexcept = 0;
  [[nodiscard]] virtual FrameSubscriptionStats stats() const = 0;
};

class FrameSource {
 public:
  virtual ~FrameSource() = default;
  [[nodiscard]] virtual Expected<std::unique_ptr<FrameSubscription>> subscribe(
      const SubscribeOptions& options) = 0;
  [[nodiscard]] virtual std::size_t matched_publishers() const = 0;
  [[nodiscard]] virtual EpochStart open_admission(std::uint8_t significant_bits) = 0;
  virtual void close_admission() noexcept = 0;
  [[nodiscard]] virtual FrameSourceStats stats() const = 0;
};
```

`subscribe` accepts capacities 1 through 4 and returns `kInvalidArgument` outside that range. The error text gives the supplied capacity. Each admission pushes a shared frame to every open queue and increments `frames_delivered` for each push. At capacity, the queue evicts its oldest frame and counts one `queue_evictions` event. The callback never waits for space.

Capacity 1 keeps the newest pending frame. This limits backlog for the phase 1 consumer, because R9 gives newer frames priority. A larger default would let a slow consumer read frames several periods old. A default of 2 would absorb one frame period of consumer delay at the cost of staleness. The default is one constant, so a change costs little.

One subscription per source with one queue per `FrameSubscription` replaces a design with two fixed slots, one for the feed and one for get image. Both designs use one ROS subscription. The controller limit of one feed and one get image gives the same memory bound, and the per-subscription queue needs no slot assignment.

`take` returns the oldest queued frame. If the queue is empty, it waits on a condition variable with a steady-clock deadline. A timeout of zero or less acts as `try_take`. A timeout or empty `try_take` returns a successful empty optional, including during suspended admission. The first pull binds the consumer thread. A pull from another thread on an open subscription returns `kWrongThread`.

The adapter and `FakeFrameSource` each hold a `FrameFanout` by value. The adapter holds it in a private implementation block in its source file. `FrameFanout` holds shared state with the fan-out lock and the list of open queues. Each list entry holds a shared pointer to its queue block. Each concrete subscription holds a shared pointer to its queue block and another to the shared state. The queue block holds the ring, pull condition variable, closed flag, and subscription counters. The shared state and queue blocks have no references to the source or clock.

`subscribe` creates the subscription, queue storage, and list node before it takes the fan-out lock. It splices the preallocated node into the list under the lock. Any thread can call `stats` or `close`. `close` marks the queue closed, unlinks its node, counts and clears its frames, and wakes a waiting pull under the lock. Destroy detached list nodes after unlocking. Destruction of the concrete subscription calls `close`.

When the source goes away, `FrameFanout` closes and unlinks all remaining queues under the same lock. A waiting or later pull returns `kFeedClosed`. A later `close` sees the closed flag in its own queue block and returns. Subscription stats remain readable. The subscription uses its shared state and queue block throughout, so the source can disappear while a consumer waits.

Use four local frame holders when evicting or clearing entries under the fan-out lock. Each open queue holds a suffix of admitted pushes because each push reaches every open queue and each removal takes the oldest frame. With capacity at most 4, the queues can contain at most four distinct frames when the operation starts. Use `receive_seq` to match references to the same frame. Move one reference per distinct frame into a holder before removing duplicate references. Release the holders after unlocking. This covers a push, `close_admission`, subscription close, and source teardown. A pull moves its frame out before unlocking. It builds any error result after unlocking.

For the Mono8 profile, each queue retains at most `capacity × step × height` pending payload bytes. The feed and get image queues together hold at most five pending references. Those references cover at most four distinct payloads, or 5,349,888 bytes. Consumer-held frames add up to `step × height` each. Deferred release holders, DDS history, the in-flight callback, and SDK buffers can also hold payloads. Bring-up sets `buffer_count: 7` in `camera.yaml` at launch.

### Admission and loss reporting

[A] Phase 1 sets driver `use_ros_time: true` and sets `use_sim_time: false` on the driver and application node. [F] The driver then stamps each frame after the transform and before publish. The stamp marks processing time. (`driver:vimbax_camera/src/vimbax_camera.cpp:1745-1757`, `driver:vimbax_camera/src/vimbax_camera_node.cpp:1605-1618`, `ros:ros2/rcl/rcl/src/rcl/time.c:62-72`, `ros:ros2/rcutils/src/time_unix.c:58-74`) The decision L1 asks Logan to confirm the timestamp source.

`FrameFanout` manages admission and source counters. The source starts with admission closed and `current_epoch` zero. Only the controller worker opens admission. For a project start, it opens admission after the match and format checks, before `stream_start`. If it keeps a driver restart after reconnect, it opens admission after profile verification. Under the lock, `open_admission` increments the epoch, reads the `CLOCK_REALTIME` boundary, stores `significant_bits`, and opens the gate. It returns `EpochStart`. Under the same lock, `close_admission` closes the gate and clears every queue. It counts each removed frame in `frames_cleared` and leaves the subscriptions open.

The private header `src/frame_support/frame_fanout.hpp` declares `FrameFanoutClock` and `FrameFanout` in `venimapping::camera::frame_support`. `FrameFanoutClock` is an abstract class. It provides the virtual `realtime_ns() const` as `std::int64_t` and the virtual `steady_now() const` as `std::chrono::steady_clock::time_point`. Construct `FrameFanout` with a `FrameFanoutClock&`. The clock must outlive `FrameFanout`. The adapter owns the production clock and the fake borrows the test clock.

`FrameFanout` exposes `subscribe(const SubscribeOptions&)`, `open_admission(std::uint8_t)`, `close_admission()`, and `stats() const` with the port signatures. Both sources forward these methods. Each source implements `matched_publishers()` itself. `FrameFanout` also exposes `set_transport_lost(std::optional<std::uint64_t>)` for the adapter RMW event total.

The adapter forwards each converted message to `void on_message(std::shared_ptr<const void> owner, ImageFrameFields fields, std::span<const std::byte> pixels)`. The fields `receive_seq`, `stream_epoch`, and `significant_bits` arrive as zero. The fake uses the same method. Keep the staging handle and the incoming frame local reference outside the lock scope. A discard goes directly to step 7.

1. Set `receive_seq = frames_received.fetch_add(1) + 1` on the source zero-initialized `std::atomic<std::uint64_t>`.
2. Read `steady_now()` for receipt time and the duration start. Read `realtime_ns()` for the stamp check.
3. Stage the frame before taking the fan-out lock. If validation fails, count `discarded_layout`.
4. If the stamp differs from the realtime read by more than 1 s, count `discarded_stamp_basis`.
5. Under the fan-out lock, check admission. If admission is closed or the stamp is at or below the boundary, count `discarded_admission`.
6. Otherwise, finish the unpublished block with the epoch and bit depth. Push the immutable frame to each open queue. Set `last_admitted` to the steady read. Increment `frames_admitted` before unlocking.
7. Release local frame references outside the lock. Read `steady_now()` again. Add the elapsed nanoseconds to `callback_ns_total` with an atomic increment. If the duration exceeds `callback_ns_max`, use atomic compare-and-exchange to raise the maximum.

Each message takes a sequence, including messages that the fan-out discards. The first value is 1 and the sequence never resets. `stats().frames_received` loads the same atomic and gives the last sequence assigned at that load. The duration fields start at zero. `callback_ns_max` is the longest measured interval and `callback_ns_total` is their sum. Concurrent stats reads use atomic loads for these aggregates and for discard counters written outside the lock. The duration runs from the first `steady_now()` read to the read after the deferred releases. It covers fan-out work, lock wait, and deferred releases. Adapter conversion and ROS deserialization occur before this interval.

The queue link orders `subscribe` against a push because both use the fan-out lock. Only pushes after the link reach the new queue. A callback can take its sequence before `subscribe` and push after the link. Its sequence can be at or below `frames_received` at the time of `subscribe`.

For get image, the controller worker reads `R = stats().frames_received` for the request before it calls `subscribe`. The control plane skips each frame with `receive_seq <= R`. A qualifying frame has a push after the queue link and `receive_seq > R`. Capacity 1 can evict an earlier qualifying frame before the caller pulls. A test can pause the callback in its first `steady_now()` read to put a queue link between receipt and push.

The worker reads `last_admitted` on its 100 ms silence tick. The controller owns the threshold and recovery. [A] A 1 s stamp check catches the observed device clock basis (see "Measured camera behavior", timestamp). A backward host clock step can delay admission until realtime passes the boundary or recovery opens a new epoch (P6, P9).

Keep separate counts for callback discards, queue evictions, clears, and RMW events. `transport_lost` starts at zero when the RMW supports `message_lost` and stays empty without event support. Phase 1 omits `stamp_gap_frames` and the device stamp. The separate device stamp probe informs L1.

[F] The driver logs incomplete SDK frames and SDK frame ID gaps. CycloneDDS reports DDS sample loss through `message_lost`. It can overwrite an unread history entry without that event. (`driver:vimbax_camera/src/vimbax_camera.cpp:1724-1742`, `driver:vimbax_camera/src/vimbax_camera_node.cpp:1595-1603`, `ros:ros2/rmw_cyclonedds/rmw_cyclonedds_cpp/src/rmw_node.cpp:3943-3955`, `ros:eclipse-cyclonedds/cyclonedds/src/core/ddsc/src/dds_rhc_default.c:854-875`)

An admission discard counts a message that reached the callback. A consumer sequence gap measures a gap in delivery of numbered messages. Incomplete SDK receives, SDK buffer shortages, and unread DDS history overwrites can occur before sequence assignment. Loss before the first received frame of an epoch or in trigger mode can also go unseen.

### VimbaX adapter and threads

`VimbaXFrameSource::create(rclcpp::Node&, const std::string& camera_namespace)` returns `Expected<std::unique_ptr<VimbaXFrameSource>>`. The node outlives the adapter. The adapter forbids copy and move. The factory maps creation failures to `kSourceCreateFailed`.

If `camera_namespace` is empty, return `kSourceCreateFailed` before creating the ROS subscription. For a nonempty input, strip trailing slashes. Append `/image_raw`. Create one `rclcpp::Subscription<sensor_msgs::msg::Image>` in the default callback group. [F] The gateway rejects empty input and uses the same name rule for services. (`src/venimapping_camera/src/vimbax_camera_gateway.cpp:21-25`, `src/venimapping_camera/src/gateway_support/vimbax_service_calls.hpp:36-46`)

Fix QoS at BEST_EFFORT, KEEP_LAST 2, VOLATILE. [F] The driver RELIABLE, KEEP_LAST 10, VOLATILE publisher matches this reader. (`driver:vimbax_camera/src/vimbax_camera_node.cpp:354-357`, `ros:ros2/rmw/rmw/include/rmw/qos_profiles.h:51-62`, `ros:ros2/rmw_dds_common/rmw_dds_common/src/qos.cpp:114-124`) The reasons for each choice:

1. BEST_EFFORT. A RELIABLE reader can make the driver block in `publish` (T9). A RELIABLE reader also does not make loss countable, because a history overwrite raises no event either way.
2. Depth 2 and not 1. Depth 2 gives the executor one extra unread sample before DDS can overwrite it. One late take then moves the older frame into the project queue, where an eviction counts it. A depth 1 overwrite inside DDS is invisible. Depth 1 would favor the newest frame only. No reader-depth comparison exists on the rig, because the c1 and c3 checks used a depth 5 reader.
3. The project queue counts its own evictions.

A plain rclcpp reader receives raw pixels, not `image_transport`. The bring-up filter selects only the raw plugin, so extra installed plugins cannot add image topics (T10). (`ros:ros-perception/image_common/image_transport/src/publisher.cpp:112-155`)

Parse `header.stamp` as `int64(sec) × 1,000,000,000 + nanosec`. The callback takes only `std::shared_ptr<const sensor_msgs::msg::Image>`. It passes layout, stamp, owner, and byte span to `FrameFanout`. [A] Phase 1 needs only raw frames. This sets the scope of the adapter reader and leaves calibration pairing open (R11).

The adapter reports the matched publisher count from `get_publisher_count()`. It returns zero if that call fails. It registers a `message_lost` callback and records the RMW total. If the RMW rejects event registration as unsupported, create the reader without the event. (`ros:ros2/rclcpp/rclcpp/src/rclcpp/subscription_base.cpp:162-166,277-288`)

The application runs one node and one `SingleThreadedExecutor` thread for gateway replies, image callbacks, and loss events. The controller uses a separate bound worker. Consumers wait on their own threads. `FrameSource` methods are safe from any thread. In phase 1, the worker owns subscriptions and admission. The callback only contends for the fan-out lock. Under the lock, it does no heap allocation or deallocation, pixel copy, I/O, logging, or consumer work. It completes every push before it returns.

1. During shutdown, keep the executor spinning while the controller closes admission, completes any required stop, and joins its worker.
2. Stop and join the executor.
3. Destroy the adapters and node in the composition root shutdown order.

The feed probe reads the callback duration fields from source stats. It measures gateway round-trip time while stopped and while streaming Mono8 at 69.7 Hz. If streaming adds more than 5 ms to the median, the composition root passes a second node and executor to the adapter (implementation step 9a).

## 8. Control plane

The control plane is the `AcquisitionController` class. It decides when the driver stream starts and stops, which camera values it expects, and what a feed or a get image call sees during a failure. It is ROS-free. It uses two ports and owns neither of them: `CameraGateway` for driver services and `FrameSource` for frames.

### Inputs from the code

Section 3 gives the facts behind these inputs. This list numbers the ones that the rules below cite.

1. `[F]` `CameraGateway` already has every call that the controller needs: `connection_status`, `stream_start`, `stream_stop`, and the enum, int, bool, and float feature getters and setters (`src/venimapping_camera/include/venimapping_camera/camera_gateway.hpp:35-110`). The controller adds no gateway method.
2. `[F]` Each feature call takes a `FeatureModule` argument. The camera features are under `FeatureModule::kRemoteDevice` (`src/venimapping_camera/include/venimapping_camera/camera_gateway.hpp:59-110`, `src/venimapping_camera/include/venimapping_camera/types/feature_module.hpp:15-21`).
3. `[F]` The gateway does no readback, and a setter that times out can still apply (`src/venimapping_camera/include/venimapping_camera/camera_gateway.hpp:24-26`, `src/venimapping_camera/include/venimapping_camera/vimbax_camera_gateway.hpp:49`).
4. `[F]` Gateway calls block. They must come from the thread that called `bind_to_current_thread()`, and that thread must not spin the node (`src/venimapping_camera/include/venimapping_camera/vimbax_camera_gateway.hpp:45-47`, `:63-64`).
5. `[F]` The gateway sets one deadline for each call when the call starts. At the deadline, it removes the pending request and returns a `kGateway` timeout (`src/venimapping_camera/src/vimbax_camera_gateway.cpp:187-201`, `src/venimapping_camera/src/gateway_support/vimbax_service_calls.hpp:79-94`). A call is therefore bounded, but the controller cannot cancel it.
6. `[F]` `camera_status()` leaves `TriggerSelector` on its last value (`src/venimapping_camera/include/venimapping_camera/vimbax_camera_gateway.hpp:69-71`). The controller never calls it in phase 1.
7. `[F]` With `autostream: 0`, only a `stream_start` call and the reconnect restart start the stream (`src/venimapping_bringup/config/camera.yaml:12`, `driver:vimbax_camera/src/vimbax_camera_node.cpp:588-593`).
8. `[F]` A start while active and a stop while stopped succeed with no effect. A start or a stop in `kStarting` or `kStopping` returns -15, and no service resets that state (`driver:vimbax_camera/src/vimbax_camera.cpp:516-519`, `:582-585`).
9. `[F]` The driver starts its frame processing thread before `CaptureStart` and `AcquisitionStart`, which can still fail (`driver:vimbax_camera/src/vimbax_camera.cpp:458-510`).
10. `[F]` The `connected` service returns `camera_ != nullptr` (`driver:vimbax_camera/src/vimbax_camera_node.cpp:1520-1527`). A new camera object starts in `kStopped` (`driver:vimbax_camera/include/vimbax_camera/vimbax_camera.hpp:317`).
11. `[F]` `take` returns a queued frame at once. A timeout of 0 or less acts as `try_take` (section 7, "Source, subscription, and backpressure").
12. `[F]` `ImageFrame` has no steady-clock receipt time. Its only time field is `host_stamp_ns`, the driver stamp (section 7, "Frame and pixel ownership"). A consumer therefore cannot see when a frame entered its queue.

### Public interface

Header `include/venimapping_camera/acquisition_controller.hpp`, target `venimapping_camera_acquisition`. The sketch gives names and signatures. The header carries short contract comments that cite the design section.

```cpp
namespace venimapping::camera {

namespace detail {
class LeaseLink;                            // private, src/acquisition_support/lease_link.hpp
class ControllerTestAccess;                 // private, src/acquisition_support/controller_test_access.hpp
class StreamSession;                        // private, src/acquisition_support/stream_session.hpp
}

struct AcquisitionProfile {                 // values from the bringup file
  std::string pixel_format;                 // "Mono8"
  std::int64_t width;                       // 1296
  std::int64_t height;                      // 1032
  std::string trigger_mode;                 // "Off", under TriggerSelector FrameStart
  bool frame_rate_enable;                   // true
  double frame_rate_hz;                     // 30.0
  double exposure_time_us;                  // 4999.455
  std::vector<std::string> allowed_formats; // {"Mono8"}, each must be on the driver gate
};

struct ControllerOptions {
  AcquisitionProfile profile;
  std::chrono::milliseconds linger{0};      // idle stream time after the last release
};

struct FeedOptions {
  std::size_t capacity = 1;                 // 1 to 4
  std::chrono::milliseconds deadline{5000}; // caller deadline for feed_open
};

struct GetImageOptions {
  std::chrono::milliseconds deadline{2000};
};

enum class StreamState : std::uint8_t {
  kIdle, kStreaming, kOutage, kConnectionUnknown, kStalled, kFaulted, kWedged, kShutDown,
};

struct ControllerStatus {
  StreamState state;
  std::uint32_t leases;
  std::uint32_t epoch;                          // last EpochStart::epoch, 0 before the first
  std::optional<Error> last_error;              // first error of the last failed operation
  std::optional<Error> last_reconciliation;     // error of the last reconciliation or confirmation stop
};

class Feed final {                          // move-only
 public:
  Feed(Feed&&) noexcept;                    // the source becomes empty
  Feed& operator=(Feed&&) noexcept;         // closes this Feed first, then takes the source
  ~Feed();                                  // runs close()
  [[nodiscard]] Expected<std::optional<ImageFrame>> take(std::chrono::milliseconds timeout);
  [[nodiscard]] Expected<std::optional<ImageFrame>> try_take();
  void close() noexcept;                    // releases the lease at most once
  [[nodiscard]] FrameSubscriptionStats stats() const;

 private:
  friend class detail::StreamSession;
  std::shared_ptr<FrameSubscription> subscription_;   // sole persistent owner
  std::shared_ptr<detail::LeaseLink> link_;           // lease release and shutdown close
};

class AcquisitionController final {
 public:
  using WorkerInit = std::function<Expected<void>()>;

  // Fails with kInvalidArgument for a bad option, and with kFormatNotStreamable
  // if an allowed format is not on the driver gate. Starts no thread.
  [[nodiscard]] static Expected<std::unique_ptr<AcquisitionController>> create(
      CameraGateway& gateway, FrameSource& frames, ControllerOptions options);

  // Starts the worker. The worker runs init first. Returns the init result,
  // kInvalidArgument for a second call, or kFeedClosed after shutdown started.
  // A shutdown() during init gives kFeedClosed also if init succeeded.
  // A failed or shut-down start returns only after the worker has exited.
  [[nodiscard]] Expected<void> start(WorkerInit init);

  // Idempotent. Any thread. On the worker thread it only requests the stop.
  // Elsewhere it returns after the worker has exited, or at once if no worker started.
  void shutdown() noexcept;
  ~AcquisitionController();                 // runs shutdown()

  [[nodiscard]] Expected<Feed> feed_open(const FeedOptions& options);
  [[nodiscard]] Expected<ImageFrame> get_image(const GetImageOptions& options);
  [[nodiscard]] ControllerStatus status() const;

 private:
  friend class detail::ControllerTestAccess;  // test seam, implementation step 5
};

}  // namespace venimapping::camera
```

1. The controller is pinned. It is not copyable and not movable, like `CameraGateway` (`src/venimapping_camera/include/venimapping_camera/camera_gateway.hpp:29-32`).
2. `create` takes references. The composition root keeps the gateway and the frame source alive until the controller is destroyed.
3. `WorkerInit` lets the composition root bind the gateway thread without a ROS type in this header. The root passes `[&gw] { return gw.bind_to_current_thread(); }`.
4. `feed_open`, `get_image`, `status`, and `shutdown` are safe from any thread. "Lifecycle and shutdown" gives the rules for `start` and `shutdown`.
5. `Feed` holds the only persistent strong reference to its `FrameSubscription`. The `LeaseLink` holds a weak reference, so the worker can close it safely. See "Subscription ownership".
6. A `Feed` can outlive the controller. It then acts as a closed subscription, and its lease release does nothing.
7. `status()` is how a consumer sees an outage, a stall, a fault, or a wedge. `take` stays empty in those states.
8. `detail::ControllerTestAccess` is the only test seam in the controller. Its header is private, so a consumer outside the package cannot reach it. See "Controller test hooks".

### Controller threads

The controller adds no thread beyond the worker. The worker runs the request queue, all gateway calls, all `FrameSource` calls, the 100 ms tick, and the shutdown steps. It never calls `take` or `try_take`, never joins its own thread, and never waits for `kStopped`. The caller of `feed_open` or `get_image` posts a request and waits on its request state until the deadline. In `get_image`, the caller also runs `take` on the get image subscription. It makes no gateway call and no `FrameSource` call. `Feed::close`, `status`, `start`, and `shutdown` run on any thread and make no gateway call.

1. The worker is the only gateway caller. Every stream and feature call is therefore serial. A second start or a feature write cannot race a stop.
2. The worker waits on one condition variable until the earliest active deadline among the next tick, poll, linger expiry, or reconnect fallback time. Each timer uses an absolute steady-clock deadline, so a request or release wake does not push the tick back. In each loop iteration, the worker processes releases and requests before tick and timer work.
3. `shutdown()` waits for the worker to exit. The worker finishes its pending gateway call first, so the wait is bounded by about three gateway timeouts: the pending call, the stop, and one reconciliation stop.
4. `[A]` Each in-process gateway call takes a few milliseconds (P10). The CLI value in "Measured camera behavior" includes process start and discovery, so it does not apply. The feed probe records the in-process value.

### Requests and deadlines

Each `feed_open` and each `get_image` makes one request state. The caller and the worker share it through a `std::shared_ptr`.

| Field | Meaning |
|---|---|
| `deadline` | One absolute steady-clock time: the call time plus `FeedOptions::deadline` or `GetImageOptions::deadline` |
| `outcome` | `kPending`, `kDelivered`, or `kAbandoned`. One mutex guards it, and one condition variable signals it |
| `result` | The `Feed` and, for get image, the value `R`. Or an error |

1. Only one transition leaves `kPending`. The side that makes it owns the cleanup.
2. The worker delivers with `kPending` to `kDelivered`. After that, the caller owns the `Feed` and its lease.
3. The caller abandons at the deadline with `kPending` to `kAbandoned`, and returns `kDeadlinePassed`.
4. The worker abandons a request whose deadline has passed when it checks. The caller then wakes and returns `kDeadlinePassed`.
5. If the worker cannot deliver because the request is `kAbandoned`, it destroys the `Feed` that it built. The worker already added the lease before delivery, so the `Feed` destructor closes the subscription and posts the lease release. The worker handles that release in its next loop.
6. When a request deadline races with `shutdown()`, the first transition out of `kPending` decides between `kDeadlinePassed` and `kFeedClosed`. If shutdown already closed the request queue, a new request returns `kFeedClosed` at once with no deadline check.

A check point reads the outcome and the steady clock under the outcome mutex. If the outcome is `kAbandoned`, or the deadline has passed, the request stops there. The worker makes a check point at each of these places:

1. When it takes the request from the queue. An expired request gets no `subscribe` and no gateway call.
2. Before each gateway call that the request causes. This covers each of the 8 readback calls, each corrective write, the confirmed stop of start sequence step 2.1, and `stream_start`.
3. Before each 10 ms match poll.
4. Before `open_admission`.
5. At delivery. The worker makes the `kDelivered` transition only if the deadline has not passed, in the same locked section as the check.

When a check point stops a request before `stream_start`:

1. The worker makes no further call for that request.
2. If the stop comes after `open_admission` and before `stream_start`, the worker calls `close_admission()` at once. This clears each queue, so no frame of the unstarted epoch stays in a queue. The epoch number is used up. The next `open_admission` returns the next number.
3. The request is not in the lease set yet. The worker closes its local subscription and makes no `stream_stop` call.
4. The state does not change because of the stop. A start sequence in `kIdle` ends in `kIdle`, and one in `kFaulted` ends in `kFaulted`.

A gateway call that has started always runs to its end, because the gateway has no cancel (input 5). With a check before each call, the worker is free within one gateway timeout after the deadline. After a `stream_start` that succeeds, the worker adds the lease to the set before delivery. If the caller abandoned the request, the `Feed` destructor posts the release. The release rules then stop the stream on the next loop. If `stream_start` fails, the failure recovery runs first and no lease enters the set.

A start sequence that runs for a recovery with no request has no deadline. Each check point still checks for shutdown, so a shutdown stops the recovery before the next gateway call, including a reconciliation stop.

`[A]` `FeedOptions::deadline` is 5000 ms. The in-process cold path is 8 reads, up to 8 writes, 8 more reads, the match wait, and `stream_start`. At a few milliseconds per call (P10), this is less than 500 ms. With a 2000 ms gateway timeout and a camera that does not answer, the path without a deadline is about 50 s (see "Measured camera behavior", derived estimates). What depends on it: the `FeedOpenDeadline` test and the `kDeadlinePassed` row.

### Lifecycle and shutdown

The controller keeps a lifecycle value in `ControlBlock`: `kCreated`, `kStarting`, `kRunning`, `kStopping`, or `kStopped`. `ControlBlock` holds one mutex, called the control mutex. The control mutex guards the lifecycle value, the worker `std::thread`, the worker thread id, and the init result. It also guards the request queue, the release flag, the closed flag, and the `ControllerStatus` mirror.

Two condition variables share the control mutex: `lifecycle_changed` signals lifecycle changes, and `worker_wake` wakes the worker. A thread that locks both the control mutex and `RequestState::mutex` takes the control mutex first. The stop state comes directly from `kStopping` or `kStopped`, and `status().state` is `kShutDown` in both states.

| Lifecycle point | New request | Queued request |
|---|---|---|
| `kCreated`, after `create` and before `start` | Waits in the queue | Runs after `start`. If its deadline passes first, the caller returns `kDeadlinePassed` |
| `kStarting`, and `WorkerInit` fails | `kFeedClosed` at once | The worker completes it with `kFeedClosed` |
| `kRunning` | Normal rules | Normal rules |
| `shutdown()` before `start` | `kFeedClosed` at once | The `shutdown()` caller completes it with `kFeedClosed` |
| `shutdown()` after `start` | `kFeedClosed` at once | The worker completes it with `kFeedClosed` |
| `kStopped` | `kFeedClosed` at once | None |

Lifecycle transitions. No other transition exists:

| From | To | Thread | When |
|---|---|---|---|
| `kCreated` | `kStarting` | `start` | It makes the worker thread and records its id, in one locked section |
| `kCreated` | `kStopped` | `shutdown()` | No worker exists |
| `kStarting` | `kRunning` | `start` | `init` succeeded, and the value is still `kStarting` |
| `kStarting` | `kStopping` | `start` | `init` failed |
| `kStarting`, `kRunning` | `kStopping` | `shutdown()`, on any thread, also the worker | It notifies `lifecycle_changed` and `worker_wake` in the same locked section |
| `kStopping` | `kStopped` | The join owner | After its join returns |

Join rules:

1. The join owner is the thread that moves the `std::thread` object out of the controller under the control mutex. Only one thread can do that, so only one thread joins.
2. The worker never becomes the join owner. A thread compares its id with the recorded worker id first. The id stays recorded after another thread moves the object out.
3. After its join returns, the join owner locks the control mutex, sets `kStopped`, and notifies all `lifecycle_changed` waiters. No other thread leaves `kStopping`.
4. A thread that did not get the object waits on `lifecycle_changed` until the value is `kStopped`. The wait uses that predicate, so a notify before the wait is not lost.
5. So `kStopped` means that the worker has exited, or that no worker was made. A `start` or `shutdown()` that waits for the worker returns only after `kStopped`.
6. The worker never joins and never waits for `kStopped`.

The stop wait is the step that `start` and `shutdown()` share. Under the control mutex, if the object is still in the controller, move it out. Then unlock, join, lock, set `kStopped`, and notify all `lifecycle_changed` waiters. If the object is gone, wait on `lifecycle_changed` for `kStopped`. In `kStopped`, the object is gone and the predicate is already true, so the stop wait returns with no block.

The stop state needs no separate flag. A thread sets `kStopping` under the control mutex and notifies `worker_wake`. The worker waits on `worker_wake` with a predicate that checks for `kStopping` or `kStopped`, so no wake is lost. At the top of each loop, the worker checks that stop state. If a stop is active, the worker runs the shutdown steps.

`start(init)`:

1. Under the control mutex: in `kCreated`, set `kStarting`, make the worker thread, and record its id. In `kStarting` or `kRunning`, return `kInvalidArgument`. In `kStopping` or `kStopped`, return `kFeedClosed`. Neither error case makes a thread. Then unlock the control mutex.
2. If a test set the start test hook, run it. In production, this step does nothing.
3. Lock the control mutex again. Wait on `lifecycle_changed` until the init result is recorded. The wait uses that predicate, so a result recorded before the wait is not lost.
4. The worker runs `init` first, records the result under the control mutex, and notifies `lifecycle_changed`. If `init` failed, the worker makes no gateway call, because the gateway is not bound. In that same locked section, it closes the queue and completes each queued request with `kFeedClosed`. Then it exits.
5. When the step 3 wait ends, `start` still holds the control mutex. In that locked section, it reads the init result and the lifecycle value. It then acts by the table "`start` after the init result".

`start` after the init result:

| Init result | Lifecycle value | `start` does | `start` returns |
|---|---|---|---|
| Failed | `kStarting` | Sets `kStopping`, then runs the stop wait | The init error |
| Failed | `kStopping` | Runs the stop wait | The init error |
| Failed | `kStopped` | Runs the stop wait, which returns with no block | The init error |
| Succeeded | `kStarting` | Sets `kRunning` | Success |
| Succeeded | `kStopping` | Runs the stop wait | `kFeedClosed` |
| Succeeded | `kStopped` | Runs the stop wait, which returns with no block | `kFeedClosed` |

Rules for the table:

1. The table covers each value that `start` can read in step 5. Step 1 set `kStarting`. Only `start` moves `kStarting` to `kRunning`, and it has not done that yet. A `shutdown()` moves `kStarting` to `kStopping`. Only the join owner moves `kStopping` to `kStopped`. No transition goes back to `kCreated` or `kStarting`.
2. So the value in step 5 is `kStarting`, `kStopping`, or `kStopped`. A debug assertion checks this.
3. The read of the value and the set of `kRunning` or `kStopping` are in one locked section, so no `shutdown()` falls between them.
4. A `kStopping` or `kStopped` value means that a `shutdown()` came before step 5. After a successful `init`, `start` then returns `kFeedClosed` and not success, because the controller accepts no request after a shutdown starts.
5. In `kStopped`, join rule 5 applies: the worker has exited. Its shutdown steps have already completed each queued request with `kFeedClosed`.
6. Each row that does not return success runs the stop wait, and the stop wait ends only in `kStopped`. So a failed or shut-down `start` returns only after the worker has exited.

`shutdown()`:

1. If the calling thread is the worker (possible only inside `WorkerInit`): in `kStarting`, set `kStopping` and notify `lifecycle_changed` and `worker_wake`. Return in each case. No join and no wait.
2. In `kCreated`: no worker exists. Under the control mutex, set `kStopped` and close the request queue. In the same locked section, complete each queued request with `kFeedClosed` on the calling thread. No queued request holds a `Feed` or a lease, because only the worker calls `subscribe`. No gateway call runs.
3. In `kStarting` or `kRunning`: set `kStopping` and notify `lifecycle_changed` and `worker_wake`. Run the stop wait. The value change and the move of the object are in one locked section.
4. In `kStopping`: run the stop wait. The object can still be in the controller, for example after a `shutdown()` from `WorkerInit`.
5. In `kStopped`: return.

The three overlap cases that the rules close:

1. `init` fails while a `shutdown()` on thread B owns the join. `start` finds no object and waits for `kStopped`. B sets `kStopped` after its join. A third `shutdown()` also waits. No call returns before the worker exits.
2. `WorkerInit` calls `shutdown()`, and `init` then succeeds. The value is `kStopping`, and the object is still in the controller. `start` or a `shutdown()` on another thread takes it, joins, and sets `kStopped`. The other one waits for `kStopped`.
3. A `shutdown()` on thread B comes in `kStarting`, and `init` succeeds. B owns the join. The worker records the init result, sees `kStopping`, runs the shutdown steps, and exits. B sets `kStopped` before `start` gets the control mutex in step 3. `start` reads `kStopped`, the stop wait returns with no block, and `start` returns `kFeedClosed`.

Controller test hooks:

The step 1 unlock and the step 3 lock leave a point where `start` holds no lock. Case 3 needs `start` to stay at that point until B sets `kStopped`. Without a hook, a test cannot force that order, because `start` wakes when the worker records the init result. The hook makes the order exact. Pre-start queue tests also need to observe queue entry without blind sleeps.

```cpp
namespace venimapping::camera::detail {

class ControllerTestAccess final {      // src/acquisition_support/controller_test_access.hpp
 public:
  // Runs on the start thread at start step 2, with no controller lock held.
  // Call it before the thread that calls start is made.
  static void set_before_init_wait(AcquisitionController& controller,
                                   std::function<void()> hook);
  // Returns the number of requests currently waiting in the worker queue.
  [[nodiscard]] static std::size_t queued_requests(const AcquisitionController& controller);
};

}  // namespace venimapping::camera::detail
```

1. The controller keeps the start hook in one private `std::function<void()>` member. `src/acquisition_controller.cpp` defines `set_before_init_wait` and `queued_requests`, because only a friend can reach private controller state.
2. The start hook is empty in production. Step 2 then makes one check of an empty `std::function`.
3. Only `start` reads the hook. The test sets it before it makes the thread that calls `start`. The thread start orders the write before the read, so the hook needs no lock.
4. The hook runs with no controller lock held. A hook that blocks therefore blocks only `start`. The worker and each `shutdown()` caller keep running.
5. `[F]` The header is under `src/acquisition_support/`, and the package installs only the headers under `include/` (`src/venimapping_camera/CMakeLists.txt:170`). Only the package tests include it.
6. `Controller.ShutdownJoinedBeforeStartReads` uses `set_before_init_wait` (section 11).
7. `queued_requests(controller)` reads the pending request count under the control mutex. `QueuedBeforeStart`, `InitFailure`, and `ShutdownBeforeStart` wait on this count instead of a fixed sleep.

The worker shutdown steps. The worker does each gateway step, because only it may call the gateway (input 4):

1. Stop the request that runs at its next check point. Complete it and each queued request with `kFeedClosed`.
2. Close each live subscription through its `LeaseLink`. A waiting `take` in a `Feed` or in a `get_image` caller returns `kFeedClosed` at once.
3. Call `close_admission()`.
4. If the stop is not confirmed and the state is `kWedged`, call `stream_stop()` once. On success, confirm the stop and clear `last_reconciliation`. On failure, record the error in `last_reconciliation`. Never change `last_error`, and make no second stop. In any other state with an unconfirmed stop, call `stream_stop()`. If it fails with a code other than -3, make one reconciliation stop (see "Start and stop failure recovery"). Record each error in `status()`, and do not enter `kWedged`.
5. Mark the request queue as closed. Exit.

Rules for the thread that runs shutdown:

1. The destructor runs `shutdown()`. A request state is shared, so a caller that waits during destruction wakes with `kFeedClosed` and uses no freed memory.
2. The controller must not be destroyed on the worker thread, or while another thread runs `start`. Each is a program error, and a debug assertion catches the first.
3. `[A]` `WorkerInit` returns in bounded time. The phase 1 hook only binds the gateway thread. A `start` or a `shutdown()` that waits for the worker waits for `init` too.

### Subscription ownership

`Feed` holds the only persistent `std::shared_ptr<FrameSubscription>`. The worker never stores a strong reference to a delivered subscription.

`detail::LeaseLink` is a small shared block. The `Feed` and the worker each hold one `std::shared_ptr` to it. It holds:

1. A `std::weak_ptr<FrameSubscription>`, set when the worker builds the `Feed`.
2. An atomic `released` flag, false at the start.
3. A `std::shared_ptr` to the control block, which holds the request queue and its closed flag. This lets a release outlive the controller.
4. The lease kind: feed or get image.

The link has no mutex and no raw pointer. The link is the lease identity. The worker keeps the live leases as a set of links. `status().leases` is the size of that set. It reports total live leases across feeds and get image calls, not separate per-kind counts.

Rules:

1. `Feed::close()` on an empty `Feed` does nothing. A `Feed` is empty after a move from it.
2. Otherwise, `Feed::close()` calls `LeaseLink::release()`. It locks the weak pointer and calls `FrameSubscription::close()` first if the subscription still exists. It then sets `released` with an atomic exchange. It posts one release only if this call changed `released` from false to true. It never changes `Feed::subscription_` and does not wait for `stream_stop`.
3. Rule 2 closes the subscription before the worker can observe `released` as true. It posts at most one release for each link, also after an explicit close and a later destructor, and also for two concurrent `close()` calls.
4. The worker removes each released link from the set. A release whose link is not in the set does nothing. So one lease can never remove another lease.
5. The `Feed` destructor runs `close()` before it destroys `subscription_`.
6. A move construction takes both pointers. The source becomes empty. The subscription object does not move, so the weak pointer in the link stays valid.
7. A move assignment into a `Feed` from itself does nothing. Otherwise it runs `close()` on the destination, resets the destination `subscription_`, and then takes both pointers of the source. The old lease is released once.
8. On an empty `Feed`, `take` and `try_take` return `kFeedClosed`, and `stats` returns zeros.
9. Shutdown step 2 locks the weak pointer of each link in the set. If the subscription still exists, it calls `close()` through the temporary `shared_ptr`. It does not set `released`. The later `Feed::close()` posts its release to the closed queue.
10. A release posted to a closed queue does nothing. A `Feed` that outlives the controller therefore releases safely.
11. `[F]` `FrameSubscription::close()` is idempotent and safe from any thread, also after the source is gone (section 7, "Source, subscription, and backpressure").

The get image path uses the same `Feed` type inside the controller, with capacity 1. The caller holds it during its take loop and destroys it before the return. So both lease kinds have one owner at a time.

### Stream states and new requests

The worker keeps one more fact besides the state: whether the stop is confirmed. A stop is confirmed after a successful `stream_stop` reply. It stops being confirmed at `stream_start`, on entry to `kOutage` or `kConnectionUnknown`, at reconnect, and when the no-user check sees frames.

| State | Driver stream and admission | Rule for a new `feed_open` or `get_image` |
|---|---|---|
| `kIdle` | No lease. Stop confirmed or not. Admission closed | Run the start sequence |
| `kStreaming` | Running. Admission open. Includes a linger with no lease | Attach |
| `kOutage`, `kConnectionUnknown` | Unknown. Admission closed, or open and waiting for the first frame after a reconnect | Attach. `feed_open` returns the `Feed` at once. `get_image` waits for a frame until its deadline |
| `kStalled` | The one stop and start cycle ran. Admission open. No frames | Attach |
| `kFaulted` | Leases exist. A recovery start sequence failed before `stream_start`, or failed at `stream_start` with a successful reconciliation stop. Admission closed | Run the start sequence as the retry point. A failure before `stream_start` other than a failed corrective `stream_stop` returns to the request and keeps `kFaulted`. A `stream_start` or `stream_stop` failure follows failure recovery (see "Start and stop failure recovery"). |
| `kWedged` | Unknown. Admission closed | `kStreamWedged` with no gateway call |
| `kShutDown` | | `kFeedClosed` |

"Attach" means: read `R` for a get image, call `subscribe`, take the lease, and deliver. It makes no gateway call. The request then waits on its queue with the other leases.

1. Attach in `kOutage` and `kConnectionUnknown` keeps the feed open, and `take` returns empty. An open feed and a new feed see the same thing. `status()` shows the state.
2. Attach in `kStalled` means that continued silence gets no more action. Each request does not start a new cycle, because that would repeat stop and start calls on a stalled driver.
3. The worker is serial. A request that arrives during a reconnect step or a failure recovery waits in the queue. Its deadline still runs.
4. In phase 1, the controller allows one open feed and one outstanding get image. A second request of the same kind returns `kRequestBusy` with no gateway call.

### Leases and the stream lifecycle

Each open `Feed` and each outstanding `get_image` holds one lease. The worker keeps the set of links. A feed and a get image share one stream, so a close of one must not stop the other. For that reason the last release stops the stream, and a close does not always stop it.

1. When a request arrives in `kIdle` or `kFaulted`, the worker runs the start sequence before it adds the link to the set.
2. `AcquisitionController::create` accepts `options.linger >= 0 ms` and rejects a negative linger with `kInvalidArgument`. The worker clamps `now + linger` against `steady_clock::time_point::max()`.
3. When the set becomes empty and `linger` is 0, the worker calls `close_admission()`. If the stop is not confirmed, it then calls `stream_stop()`. A failed stop goes to the failure recovery. On success, the state becomes `kIdle`.
4. If `linger` is more than 0 and the state is `kStreaming`, the worker keeps the stream and admission open until the absolute linger deadline. A new lease in that time attaches and cancels the linger. At the deadline, step 3 runs. Last release from `kFaulted`, `kStalled`, `kOutage`, `kConnectionUnknown`, or `kWedged` starts no linger.
5. Last release in `kOutage` or `kConnectionUnknown`: the worker calls `close_admission()`, stops the poll and any reconnect fallback, and enters `kIdle`. It makes no stream call, because the camera may be unreachable. The stop stays unconfirmed. The no-user check catches a later driver restart.
6. Last release in `kFaulted`: step 3 runs. If the stop is already confirmed, the worker makes no gateway call. The state becomes `kIdle`.
7. Last release in `kWedged`: no gateway call. The state stays `kWedged`.

`feed_open(options)` on the worker:

1. Apply the check points and the state rule.
2. Call `FrameSource::subscribe({options.capacity})`. A bad capacity returns `kInvalidArgument` from the data plane.
3. Build the `Feed` and its `LeaseLink`, without adding the link to the set yet.
4. Attach, or run the start sequence. On failure or a check-point stop before `stream_start`, close the local subscription and give the error to the request. No lease enters the set, and no `stream_stop` runs.
5. On success, add the link to the set before delivery. After a cold start, publish `kStreaming` and the new lease count in one locked section. Then deliver the `Feed`. If the caller abandoned the request, the `Feed` destructor posts the release, and the next worker loop handles it.

### Start sequence

The worker runs these steps before each `stream_start` that it makes. Each feature call uses `FeatureModule::kRemoteDevice`. For a request, the check points in "Requests and deadlines" run before each call.

1. Read back the profile. See "Configuration order and readback".
2. If a value differs:
   1. If the stop is not confirmed, call `stream_stop()`. A failure goes to the failure recovery. This keeps each corrective write on a stopped stream.
   2. Write the values that differ, in the order of "Configuration order and readback".
   3. Read back again.
3. Call the last readback the final readback. It is the second readback if step 2 ran, else the first.
4. If the final `PixelFormat` is not in `profile.allowed_formats`, return `kFormatNotStreamable`. Make no `stream_start` call. This check comes before the mismatch check, because a wrong format wedges the driver (see "Measured camera behavior", format refusal).
5. If another value in the final readback still differs, return `kProfileMismatch`.
6. Poll `FrameSource::matched_publishers()` every 10 ms. If it stays 0 for 1000 ms, return `kSubscriptionNotMatched`. The wait is needed because a subscription made before `stream_start` does not prove a match. The publisher is VOLATILE, and `stream_start` does not wait for a matched reader.
7. Call `open_admission(significant_bits)`. The value is 8 for `Mono8` and 12 for `Mono12`, from the final `PixelFormat`. Record the returned epoch and the steady time of the call.
8. Call `stream_start()`. The stop is no longer confirmed.
9. If step 8 fails or times out, call `close_admission()` at once. It clears each queue. Then run the failure recovery.

`[F]` The first frame arrives before the `stream_start` reply, and a reader made after the reply misses 3 to 5 frames (see "Measured camera behavior", start latency). Admission opens in step 7, so those frames reach the queue.

The idle subscription stays matched for the life of the `FrameSource`. On a warm system, step 6 ends at the first poll.

A start sequence that fails at step 4, 5, or 6 made no `stream_start` call. For a caller request, the worker returns the failure error. It records that error in `status().last_error` only if no write error occurred in the sequence. For a recovery with no caller, the worker records the terminal error in `status().last_error` and enters `kFaulted`. Admission stays closed.

### Frames from an epoch whose start is pending

Between step 7 and the `stream_start` result, epoch E is pending. An open feed can take frames of E in that interval, because `take` returns a queued frame at once (input 11).

The rule for a feed that stays open:

1. Each frame of E passed the final readback and the format check for E, because steps 1 to 6 come before step 7. Its `stream_epoch` is E, and its `significant_bits` come from the final `PixelFormat`.
2. A frame of E is a camera image at the verified profile. It stays valid if the start of E fails later. A frame can only exist if the camera acquired it, for example when `stream_start` timed out but the driver started.
3. If the start of E fails, step 9 calls `close_admission()`. This removes each frame of E that the consumer did not take yet.
4. No frame admitted after step 9 carries epoch E, because each later `open_admission` increments the epoch.
5. So a consumer sees some frames of E, then empty results, then frames of a later epoch. `status()` shows the failure as `kFaulted`, `kIdle`, or `kWedged`, and `last_error` holds the start error.

The rule for get image:

1. A get image whose request caused the start gets no frame of a failed epoch. The worker delivers its `Feed` only after `stream_start` succeeds.
2. A get image that attached in `kOutage`, `kConnectionUnknown`, or `kStalled` takes frames like a feed. It can return a frame of an epoch whose recovery start fails later. Feed rule 2 applies to that frame.

Admission stays open before `stream_start`. Admission after the reply would lose 3 to 5 frames of each cold start. A held state until the reply would need a new data-plane state, and it would only delay valid frames.

### Configuration order and readback

Bring-up loads the phase 1 profile through the driver `settings_file` on each open and reopen. The controller does not trust the load. `[F]` A failed load only logs an error (`driver:vimbax_camera/src/vimbax_camera_node.cpp:390-400`). The settings file is the only way to apply values before the driver restart after a reopen, so the controller reads back and corrects, and it does not only write.

Readback, in this order. Each call passes `FeatureModule::kRemoteDevice`:

| Step | Gateway call | Compare with |
|---|---|---|
| 1 | `feature_enum_get("PixelFormat", kRemoteDevice)` | `profile.pixel_format` |
| 2 | `feature_int_get("Width", kRemoteDevice)` | `profile.width` |
| 3 | `feature_int_get("Height", kRemoteDevice)` | `profile.height` |
| 4 | `feature_enum_set("TriggerSelector", "FrameStart", kRemoteDevice)` | Write only |
| 5 | `feature_enum_get("TriggerMode", kRemoteDevice)` | `profile.trigger_mode` |
| 6 | `feature_bool_get("AcquisitionFrameRateEnable", kRemoteDevice)` | `profile.frame_rate_enable` |
| 7 | `feature_float_get("AcquisitionFrameRate", kRemoteDevice)` | `profile.frame_rate_hz`, within 0.001 |
| 8 | `feature_float_get("ExposureTime", kRemoteDevice)` | `profile.exposure_time_us`, within 0.001 |

1. `[F]` `TriggerMode` applies to the current `TriggerSelector`, and `camera_status()` moves the selector (`driver:vimbax_camera/src/vimbax_camera.cpp:1452-1473`, c2 §3.3 item 5). Step 4 makes the read in step 5 target `FrameStart`.
2. `[A]` The float tolerance is 0.001. A write of 30.0 read back as 30.000001907348633 Hz (see "Measured camera behavior").
3. A read that fails returns its error unchanged. For a caller request, the worker closes the local subscription without a lease or `stream_stop`. It records the read error in `status().last_error` only if no write error occurred in the sequence. For a recovery with no caller, the error always goes to `status().last_error`. The reconnect path then follows its step 3. Other recoveries enter `kFaulted`.
4. For a request, a check point runs before each of the 8 calls. A request that expires after step 2 makes no call for step 3.

The selector write during a stream:

1. After a reconnect, the driver can restart the stream before the readback (`driver:vimbax_camera/src/vimbax_camera_node.cpp:556-568`, `:579-593`). So readback step 4 can run during a stream.
2. `[F]` `TriggerSelector` is writable during acquisition, and the runner `status` calls that moved the selector did not change `TriggerMode` under `FrameStart` (see "Measured camera behavior", c2 rows).
3. The rule is therefore: phase 1 writes no acquisition value during a stream. The `TriggerSelector` write before a `TriggerMode` read is allowed.
4. A confirmed stop before each reconnect readback would always discard the driver restart that the reconnect path keeps. Admission stays closed until the readback matches, so no frame with an unverified profile reaches a queue.

Corrective writes, in this order, only after a confirmed stop. Each write passes `FeatureModule::kRemoteDevice`:

1. `PixelFormat`, `Width`, `Height`.
2. `TriggerSelector` = `FrameStart`, then `TriggerMode`.
3. `AcquisitionFrameRateEnable`.
4. `AcquisitionFrameRate`.
5. `ExposureTime`.

The worker writes only the values that differ. `[F]` `AcquisitionFrameRate` is read only until `AcquisitionFrameRateEnable` is true, so the enable comes first. `[F]` `PixelFormat`, `Width`, and `TriggerMode` are read only while streaming (see "Measured camera behavior", access while streaming).

Write results:

1. A write error does not stop the sequence, except for group 2. If the `TriggerSelector` write fails with a driver error (`ErrorDomain::kDriver`), the driver refused the selector change. The worker then skips the `TriggerMode` write so it does not change the wrong selector. If the `TriggerSelector` write fails with a gateway error (`ErrorDomain::kGateway`, for example a timeout), the change can still apply. The worker then runs the `TriggerMode` write. The second readback decides the result (input 3).
2. The worker records the first write error in `status().last_error` and does not return it. For a caller request, `status().last_error` keeps that write error across later pre-`stream_start` failures. For a recovery with no caller, a later terminal error replaces it. Format refusal and mismatch errors embed the write error text.
3. If the second readback matches, the sequence continues with no error.
4. If a value still differs, the result is `kFormatNotStreamable` or `kProfileMismatch`. The text names the value and the write error.
5. If a read in the second readback fails, that read error returns unchanged.
6. A request that expires between two writes makes no further write. The next start sequence reads back and corrects the rest.

### Get image

`get_image(options)` samples a running stream, or it starts free run when idle. It does not use the software trigger in phase 1, because a trigger needs `TriggerMode` `On`, which is read only during a stream, so a trigger get image would stop an open feed (R8). Requirement R6 needs only a frame received after the request. A feed and a get image share the stream, and get image has its own queue.

On the caller thread:

1. Make the request state with `deadline = steady_now + options.deadline`. Post it to the worker.
2. Wait on the request state until it leaves `kPending` or the deadline passes.
3. At the deadline, try the transition to `kAbandoned`. If it succeeds, return `kDeadlinePassed`.
4. If the worker delivered an error, return it.
5. If the worker delivered the `Feed` and `R`, run the take loop below.
6. Destroy the `Feed` before each return. This closes the subscription and posts the lease release.

The take loop:

1. Read the steady clock. If `now >= deadline`, return `kDeadlinePassed`. Make no `take` call.
2. Call `take(ceil<milliseconds>(deadline - now))`. The timeout is at least 1 ms, so the call can wait.
3. If `take` returns `kFeedClosed`, return `kFeedClosed`. If it returns empty, go to step 1.
4. If `take` returns a frame, read the steady clock again. If `now >= deadline`, drop the frame and return `kDeadlinePassed`.
5. If the frame has `receive_seq <= R`, skip it and go to step 1.
6. Else return the frame.

Deadline at frame acceptance:

1. The acceptance check in step 4 decides the result. A call that accepts a frame accepted it before the deadline (`now < deadline`). A call that reaches step 4 at or after the deadline (`now >= deadline`) returns `kDeadlinePassed`.
2. The check is exact only at acceptance, because a consumer cannot see when a frame entered its queue (input 12).
3. The cost is one dropped frame when a frame arrives just before the deadline and the caller wakes just after it. The window is the wake-up time of the caller thread.
4. The caller can retry. A warm retry gets a new frame within about one frame period, 33 ms at 30 Hz.

On the worker:

1. Apply the check points and the state rule.
2. Read `R = frames.stats().frames_received`.
3. Call `subscribe({1})` and build the `Feed` and its `LeaseLink`, without adding the link to the set yet.
4. Attach, or run the start sequence. On failure or a check-point stop before `stream_start`, close the local subscription with no lease added and no `stream_stop`.
5. On success, add the link to the set before delivery (publishing `kStreaming` and the lease count together after a cold start). Then deliver the `Feed` and `R` with the delivery check point.

Freshness:

1. The answer is a frame that the fan-out pushed to the get image subscription after it opened, with `receive_seq` greater than `frames_received` at the request. A scheme that drains the queue and takes the next frame cannot see a frame that is in flight at the request. The new subscription and the cutoff handle that case.
2. `[F]` `receive_seq = frames_received.fetch_add(1) + 1`, and `stats().frames_received` loads the same atomic (section 7, "Admission and loss reporting"). So `R` is the last sequence that existed at the request.
3. `[F]` The worker reads `R` before it calls `subscribe`. A callback can take its sequence at or before that read and push after the queue link (section 7, "Admission and loss reporting"). That frame reaches the new queue with `receive_seq <= R`, and take loop step 5 skips it. The skip applies also when that frame is the only pending frame. The caller then waits for the next frame.
4. A frame that takes its sequence after the `R` read and pushes after the queue link has `receive_seq > R`. It qualifies, also if its sequence came before the `subscribe` call.
5. `take` returns the oldest queued frame. The get image queue has capacity 1 and drops the oldest frame, so it keeps the newest pending frame. If several frames arrive before the caller takes, the caller gets the newest one. The caller accepts it only if it passes the deadline check of take loop step 4 and the sequence check of take loop step 5. Each accepted frame meets R6, "received after the request".
6. `[F]` A frame received after the request can have been exposed before it, because the driver publishes after receipt, queue wait, and transform (`driver:vimbax_camera/src/vimbax_camera.cpp:458-482`). Phase 1 accepts this (R6). L4 asks Logan.
7. Phase 1 does not make the first qualifying push the answer. A one-shot latch would do that. R6 needs only "received after the request", so phase 1 needs no latch. The first frame arrives before the start reply, so a latch would hold a frame from before the caller could take it. The rule reopens if Logan makes the first qualifying push contractual.

Deadline and stop:

1. The deadline covers the queue wait, the lease, the readback, the writes, the format check, the match, `stream_start`, and the acceptance of the first frame.
2. The `stream_stop` after delivery is outside it. A cold call returns before the stop ends. A rule that reserves part of the deadline for the stop, so that a cold success includes the stop result, is rejected. A successful stop takes at least 100 ms on the driver, and a timed-out gateway call can still apply, so the stop result does not change what the caller needs.
3. A failed stop goes to the failure recovery. The worker is serial, so the next request waits until the recovery ends.

Expected times at the 30 Hz profile:

| Case | Time | Source |
|---|---|---|
| Warm, a feed or a linger keeps the stream running | At most about one frame period, 33 ms | The stream is shared |
| Cold, idle and matched | 8 readback calls, then about 110 ms to the `stream_start` reply. The first frame arrives about 30 ms after the driver starts to handle the call. | "Measured camera behavior", start latency |
| Cold stop, after the return | At least 100 ms on the driver | `driver:vimbax_camera/src/vimbax_camera.cpp:503`, `:529`, `:674-688` |

Phase 1 has no software trigger. The `TriggerSoftware` path and `kTriggerNoFrame` wait for phase 2.

### Start and stop failure recovery

The worker keeps two results apart: the first error, from the call that failed, and the reconciliation result.

1. If a `stream_start` or a `stream_stop` fails or times out, the worker calls `close_admission()` and records the first error in `status().last_error`. This covers the start sequence, the last release, the no-user stop, the stall cycle, and the reconnect paths. It does not cover the confirmation stop in `kWedged`, which has its own rule below.
2. If the first error is -3, the camera is not reachable, so the worker skips the reconciliation stop. With a lease in the set, the state becomes `kOutage` and the outage rules apply. With no lease in the set, the state becomes `kIdle`, no stream call runs, and the stop stays unconfirmed.
3. If a caller requested shutdown before reconciliation, the worker skips the reconciliation stop here. Shutdown then closes live subscriptions first and runs the stop and reconciliation in step 4. Otherwise, the worker calls `stream_stop()` one time to reconcile.
4. If the reconciliation stop succeeds, the stop is confirmed. `status().last_reconciliation` is empty. The request that caused the recovery gets the first error unchanged. The state becomes `kIdle` with no lease, or `kFaulted` with a lease.
5. If the reconciliation stop returns -15, fails another way, or times out, the worker records that error in `status().last_reconciliation`. The state becomes `kWedged`. The request gets `kStreamWedged`. Its text names the first error and the reconciliation error.

`[F]` Each error return in `start_streaming` leaves `kStarting`, and each one in `stop_streaming` leaves `kStopping` (`driver:vimbax_camera/src/vimbax_camera.cpp:416-510`, `:527-575`). `[F]` `status.streaming` is false in `kStopping` (`driver:vimbax_camera/src/vimbax_camera.cpp:1508-1513`), so a `status` test misses that wedge. The reconciliation stop catches both states. A design that treats -15 as a race between two calls is wrong for this driver, because start and stop serialize.

A first error of -15 with a successful reconciliation stop means that the driver left the transitional state between the two calls. For example, a reconnect made a new camera object in `kStopped` (input 10). The stream is now stopped, so the request gets -15, and a retry is safe.

In `kWedged`:

1. Admission is closed. Open feeds stay open, and `take` returns empty.
2. Each lease request returns `kStreamWedged` with no gateway call.
3. The error text tells the operator to restart the driver process. The project does not restart it.
4. The worker calls `connection_status()` every 250 ms, with or without leases, starting 250 ms after entry to `kWedged`. The no-user check never runs in `kWedged`.
5. A change signal is a poll result other than `true`, followed by `true`. The result other than `true` can be `false`, -3, or a gateway error.
6. At each change signal, the worker makes exactly one confirmation `stream_stop()`. This stop is not part of the failure recovery. It causes no reconciliation stop, no outage state, and no second stop.
7. If the confirmation stop succeeds, the driver stream is stopped on the current camera object. The worker clears `kWedged`, and the stop is confirmed.
8. If the confirmation stop fails in any way, the state stays `kWedged`. This covers -15, -3, another driver error, a gateway error, and a timeout. The worker records the error in `status().last_reconciliation` and waits for the next change signal. `last_error` keeps the error that caused the wedge.
9. After the clear, with no lease, the state becomes `kIdle`. With leases, the worker publishes `kFaulted` before it runs the start sequence. That sequence reads back and waits for a match before `open_admission`. A stream failure goes to the failure recovery. A readback error or a failure at steps 4 to 6 keeps the state `kFaulted`.

A poll error alone never clears `kWedged`. A gateway timeout on a live driver followed by `true` gives a change signal, but the confirmation stop then returns -15 on the live wedge. Only a successful stop clears the state. This is direct evidence, because no service resets a wedge (input 8).

A driver reconnect alone does not clear `kWedged`. A disconnect while the driver is in `kStarting` can set the restart flag, because `is_streaming()` is true in `kStarting`. After the reopen, the driver graph notify thread attempts the restart on the new camera object and ignores its result (`driver:vimbax_camera/src/vimbax_camera_node.cpp:551`, `:561-566`, `:580-593`). A failed restart can leave a new wedge. So the project still needs a successful confirmation stop to clear `kWedged`.

`[A]` A disconnect and a driver restart each last more than 250 ms, so the poll sees a result other than `true`. If a restart is faster, the wedge stays until the next change signal. The cost is a longer `kWedged`, not a wrong clear.

### Silence, outage, and reconnect

This subsection runs only in `kStreaming` (including a linger with no lease). Silence checks never run in `kStalled`, `kFaulted`, `kOutage`, `kConnectionUnknown`, or `kWedged`. The worker checks silence on a tick. A consumer does not check the connection. A consumer does not call the gateway, and a reconnect restarts the stream with no project call, so a consumer cannot tell silence from a restart.

1. On each 100 ms tick in `kStreaming`, the worker reads `frames.stats().last_admitted`. The silence start is the later of that time and the steady time of the last `open_admission` call.
2. The threshold is `max(250 ms, 5 x frame period)`. The frame period is `1 / profile.frame_rate_hz`. At 30 Hz, five periods are 167 ms, so the threshold is 250 ms.
3. `[F]` At 30 Hz, the longest measured interval was 34 ms. At 69.7 Hz, it was 16 ms (see "Measured camera behavior"). A 250 ms gap is therefore not normal jitter. A floor of 500 ms is not needed.
4. At the threshold with active leases, the worker calls `close_admission()`, which clears the queues. It then calls `connection_status()`.
5. At the threshold during a linger with no active lease, the worker calls `close_admission()`, cancels the linger, and calls `connection_status()`. If the result is `true`, the worker calls `stream_stop()` (running failure recovery on failure) and enters `kIdle` on success. On any other result, the worker enters `kIdle` with the stop unconfirmed and makes no `stream_stop()` call.

| `connection_status()` result | New state | Worker action |
|---|---|---|
| `false`, or driver error -3 | `kOutage` | Poll `connection_status()` every 250 ms while a user remains |
| Another error | `kConnectionUnknown` | Same poll |
| `true` | `kStalled` | One stop and start cycle |

During polling, a non-`true` result switches between `kOutage` (`false` or -3) and `kConnectionUnknown` (another error). That switch keeps the 250 ms poll grid.

`[F]` No ROS event reports a disconnect, and each camera service returns -3 while the camera is unavailable (`driver:vimbax_camera/src/vimbax_camera_node.cpp:721-723`, `:1551-1553`).

When the poll returns `true`, the reconnect path runs. The stop is not confirmed, because the driver can restart the stream.

1. `[F]` The driver reopens the camera, loads `settings_file`, and then restarts a stream that was active or starting at the disconnect (`driver:vimbax_camera/src/vimbax_camera_node.cpp:556-568`, `:390-400`, `:551`). The driver ignores the restart result.
2. The worker reads back the profile. Admission stays closed.
3. If a read fails with -3, the state becomes `kOutage`. If it fails another way, the state becomes `kConnectionUnknown`. The poll continues.
4. If all values match, the worker keeps the driver restart. It runs the match wait, then records `frames_admitted` and calls `open_admission(significant_bits)` with the bit depth of the `PixelFormat` that it read. The source admits only frames with `host_stamp_ns` greater than the new boundary. After `open_admission`, the worker stops the `connection_status()` poll while waiting for the first admitted frame or the step 6 fallback deadline. If the match wait fails, the worker records `kSubscriptionNotMatched` in `status().last_error`, stays in the poll state, and resumes the poll.
5. If a value differs, the worker continues the start sequence from that first readback without a duplicate readback. Step 2.1 makes the confirmed stop before any write. A failed stop goes to the failure recovery.
6. If no frame is admitted within one more threshold after step 4, the worker calls `close_admission()` and runs the start sequence one time. That sequence reads back, waits for the match, opens a new epoch, and calls `stream_start`. A failure goes to the failure recovery, to step 3 on a readback error, or to `kFaulted` for steps 4 to 6 of the sequence.
7. On the first admitted frame (`frames_admitted` above the count recorded at `open_admission`), the state becomes `kStreaming`.
8. If silence continues after step 6 succeeds, the silence rule runs again in `kStreaming` from the new `open_admission` time.

In `kStalled`:

1. The worker calls `close_admission()` and `stream_stop()`. A failed stop goes to the failure recovery. A successful stop is confirmed.
2. The worker runs the start sequence and records `frames_admitted` at `open_admission`. A failure goes to the failure recovery, or to `kFaulted`. On success, the state stays `kStalled` until a frame is admitted.
3. Because silence checks run only in `kStreaming`, continued silence in `kStalled` triggers no more calls.
4. An admitted frame (`frames_admitted` above the count recorded at `open_admission`) returns the state to `kStreaming`. Admission is open after the cycle, so a late frame still counts.

A stream with no user:

1. The worker reads `frames_received` as its baseline at worker start and on every entry to `kIdle` (confirmed or not). It also re-reads the baseline after each confirmed stop in `kIdle` and on `kIdle -> kIdle` after a no-user stop fails with -3. Without this refresh, a -3 failure repeats on every tick.
2. The no-user check runs only in `kIdle`. It never runs in `kWedged`, during a linger, or while a lease exists.
3. On each tick in `kIdle`, the worker compares `frames_received` with the baseline. If it rose, the stop is no longer confirmed.
4. A rise means that a stream runs with no user, for example after a reconnect. The worker calls `stream_stop()`.
5. If that stop fails or times out, the failure recovery runs. It can end in `kIdle` (re-reading the baseline) or `kWedged`.
6. This check needs no gateway call while the camera is idle.

New epochs come only from `open_admission` calls. The worker calls it in the start sequence and in reconnect step 4. No stamp rule starts an epoch.

## 9. Error vocabulary

Acquisition adds one contractual error domain, `ErrorDomain::kAcquisition`, with eleven fixed codes. Driver errors still pass unchanged, and gateway diagnostics stay private. A missing frame from `take` is a successful empty result, not an error. A non-contractual diagnostic code is not enough, because a wedge, a format refusal, a passed deadline, and a closed feed need different caller actions, and a caller cannot act on a code that is not part of the contract.

### What exists today

1. `[F]` `ErrorDomain` has two values, `kDriver = 0` and `kGateway = 1`. `Error` has the factories `from_driver` and `from_gateway`, each with a nonzero code (`src/venimapping_camera/include/venimapping_camera/types/error.hpp:17-34`).
2. `[F]` `Expected<T>` is `std::expected<T, Error>` (`src/venimapping_camera/include/venimapping_camera/types/expected.hpp:17-18`).
3. `[F]` Callers classify errors by domain. Gateway diagnostics 1 to 5 are for logs and tests only (`src/venimapping_camera/src/gateway_support/gateway_errors.hpp:15-22`). Section 3 gives the pass-through rule for driver errors.

### Header changes

`types/error.hpp` gets one enum value and one factory. The factory follows the existing form.

```cpp
enum class ErrorDomain : std::uint8_t {
  kDriver = 0,
  kGateway = 1,
  kAcquisition = 2,
};

// In class Error:
[[nodiscard]] static constexpr Error from_acquisition(std::int32_t code, std::string text) noexcept
{
  assert(code != 0 && "an acquisition error code must be nonzero");
  return Error{ErrorDomain::kAcquisition, code, std::move(text)};
}
```

New installed header `types/acquisition_error.hpp`:

```cpp
namespace venimapping::camera {

enum class AcquisitionCode : std::int32_t {
  kFeedClosed = 1,
  kDeadlinePassed = 2,
  kStreamWedged = 3,
  kFormatNotStreamable = 4,
  kProfileMismatch = 5,
  kSubscriptionNotMatched = 6,
  kWrongThread = 7,
  kTriggerNoFrame = 8,          // reserved for phase 2
  kRequestBusy = 9,
  kInvalidArgument = 10,
  kSourceCreateFailed = 11,
};

[[nodiscard]] inline Error acquisition_error(AcquisitionCode code, std::string text)
{
  return Error::from_acquisition(static_cast<std::int32_t>(code), std::move(text));
}

[[nodiscard]] constexpr bool is_acquisition(const Error& error, AcquisitionCode code) noexcept
{
  return error.domain() == ErrorDomain::kAcquisition &&
         error.code() == static_cast<std::int32_t>(code);
}

[[nodiscard]] constexpr std::string_view to_string(AcquisitionCode code) noexcept;

}  // namespace venimapping::camera
```

1. The numbers are fixed. A code is never reused or renumbered. A new code takes the next free number.
2. Both headers stay ROS-free. They belong to the existing INTERFACE target `venimapping_camera_gateway_api`, so `acquisition_error` and `to_string` are `inline`.
3. The `int32_t` base matches `Error::code()`, as `GatewayDiagnostic` does (`src/venimapping_camera/src/gateway_support/gateway_errors.hpp:16`).
4. The text names the cause and the value. For example: "PixelFormat Mono10 is not in the allowed formats [Mono8]".

### Error values

| Code | Name | Layer | Returned by | Cause | Caller action |
|---|---|---|---|---|---|
| 1 | `kFeedClosed` | data plane | `take`, `try_take` | `close()` ran, the `FrameSource` is gone, or the controller shut down | Stop reading. Open a new feed if needed. |
| 1 | `kFeedClosed` | control plane | `feed_open`, `get_image`, `Feed::take` on an empty `Feed` | The request came after `shutdown()` started, or it was queued or running when shutdown ran, also before `start`. Or `WorkerInit` failed | Stop. The acquisition stack is closed. |
| 1 | `kFeedClosed` | control plane | `start` | `shutdown()` started before or during `start` | Stop. Make a new controller if needed. |
| 2 | `kDeadlinePassed` | control plane | `feed_open`, `get_image` | The request deadline passed before the call had its result. See "Deadline stages" | Retry later, or report. Read `status()` to see an outage. |
| 3 | `kStreamWedged` | control plane | `feed_open`, `get_image` | The controller is in `kWedged`, or the request caused it | The operator restarts the driver process. The controller clears the state after a confirmation stop succeeds. |
| 4 | `kFormatNotStreamable` | control plane | `feed_open`, `get_image`, `AcquisitionController::create` | The final `PixelFormat` is outside the allowed formats that are on the driver gate | Fix the settings file or the profile file. No retry. |
| 5 | `kProfileMismatch` | control plane | `feed_open`, `get_image` | A value in the final readback still differs after the corrective writes | Compare the settings file with the profile file. No retry. |
| 6 | `kSubscriptionNotMatched` | control plane | `feed_open`, `get_image` | No matched publisher after 1000 ms | Check that the driver runs under the same namespace. Retry after that. |
| 7 | `kWrongThread` | data plane | `take`, `try_take` | A call from a thread other than the first consumer thread | Fix the caller. This is a program error. |
| 8 | `kTriggerNoFrame` | control plane | Nothing in phase 1 | Reserved for the phase 2 software trigger | None in phase 1. |
| 9 | `kRequestBusy` | control plane | `feed_open`, `get_image` | A feed is already open, or a get image is already outstanding | Wait for the other request, or close the other feed. |
| 10 | `kInvalidArgument` | data plane | `subscribe`, `ImageFrame::create` | Capacity outside 1 to 4, or a bad frame layout | Fix the argument. This is a program error. |
| 10 | `kInvalidArgument` | control plane | `AcquisitionController::create`, `start`, `feed_open` | A bad option in `ControllerOptions`, a second `start` call while the worker starts or runs, or a bad `FeedOptions::capacity` passed through from `subscribe` | Fix the caller. |
| 11 | `kSourceCreateFailed` | data plane | `VimbaXFrameSource::create` | The ROS subscription could not be made, or the namespace is empty | The composition root reports and exits. |

1. The data plane returns only codes 1, 7, 10, and 11. It never returns `kDriver` or `kGateway` errors.
2. The image callback never returns an error. It counts each discard in `FrameSourceStats`.
3. `kWrongThread` and `kInvalidArgument` are program errors. A test finds them. A running system does not retry them.
4. A `shutdown()` before `start` completes each queued request with `kFeedClosed` on the calling thread, with no gateway call.

### Deadline stages

`kDeadlinePassed` has one cause: the absolute request deadline passed before the call had its result. `FeedOptions::deadline` is 5000 ms by default, and `GetImageOptions::deadline` is 2000 ms. The worker checks the outcome and the deadline before each gateway call that the request causes. The same code covers each stage:

| Stage | Who sees the deadline | What the worker does after it |
|---|---|---|
| Waiting in the worker queue, also before `start` | The caller | Takes the expired request, makes no `subscribe` and no gateway call |
| Readback, corrective writes, second readback | The caller. The worker sees it before its next gateway call | Finishes the pending gateway call. Makes no further call in the list |
| Match wait | The caller. The worker sees it at the next 10 ms poll | Makes no `open_admission` and no `stream_start` |
| After `open_admission`, before `stream_start` | The caller. The worker sees it before `stream_start` | Calls `close_admission()`, closes the local subscription, and makes no `stream_start` and no `stream_stop` |
| `stream_start` | The caller | Finishes the call. Then the lease release stops the stream, or the failure recovery runs |
| Delivery | The worker, in the same locked section as the `kDelivered` transition | Abandons the request instead of a delivery, and destroys the `Feed` |
| `get_image` only: wait for a frame with `receive_seq > R` | The caller, before each `take` and after each frame that `take` returns | The caller drops a frame that it took at or after the deadline and destroys its `Feed`, which releases the lease |

1. A `get_image` that returns a frame accepted it before its deadline. A frame that `take` returns at or after the deadline gives `kDeadlinePassed`, also if it is fresh. The caller cannot see when a frame entered its queue, so the acceptance time is the only exact check.
2. The `stream_stop` after a get image delivery is outside the deadline.
3. A gateway call keeps its own timeout. The request deadline does not shorten it. A check before each call frees the worker within one gateway timeout after the deadline.

### Errors that pass through the controller

The controller returns gateway errors from its reads and its stream calls unchanged. A caller sees these classes:

| Domain and code | Typical cause | Caller action |
|---|---|---|
| `kDriver`, -3 (`VmbErrorNotFound`) | The camera is not available. A disconnect is in progress. | Retry after `status()` leaves `kOutage`, or after a fixed wait. |
| `kDriver`, -15 (`VmbErrorInvalidCall`) | A stream call met a transitional driver state, and the reconciliation stop then succeeded | Retry. The reconciliation stop confirmed the stopped state. |
| `kDriver`, another code | The driver refused one call. | Report the code and the text. The controller has already reconciled the stream state. |
| `kGateway`, any code | The driver services do not answer, or a call timed out. | Check that the driver process runs. Retry after that. |

1. A caller must classify an error by `domain()` first and then by `code()`. A `kGateway` code number has no meaning to the caller (`src/venimapping_camera/src/gateway_support/gateway_errors.hpp:15`).
2. For a failed stream call, the controller keeps two results apart. The caller gets the first error. `status().last_error` holds the same error. `status().last_reconciliation` holds the error of the reconciliation stop, or is empty if it succeeded.
3. -15 reaches a caller only with a successful reconciliation stop. If the reconciliation stop fails, the caller gets `kStreamWedged`, and its text names both errors.
4. -18 (`VmbErrorNotSupported`) from a format refusal at start cannot occur, because the format check comes first.
5. The confirmation stop in `kWedged` runs with no request. Its error never reaches a caller. It goes to `status().last_reconciliation`, and the state stays `kWedged`.

Corrective writes do not pass through:

1. The second readback decides the result of the corrective writes, because a setter that times out can still apply (`src/venimapping_camera/include/venimapping_camera/camera_gateway.hpp:24-26`).
2. If the second readback matches, the request continues, and the write error goes only to `status().last_error`.
3. If a value still differs, the caller gets `kFormatNotStreamable` or `kProfileMismatch`. The text names the value and the write error.
4. If a read in the second readback fails, that read error passes through unchanged.

### Results that are not errors

| Result | Where | Meaning |
|---|---|---|
| Empty `std::optional` from `take` or `try_take` | data plane | No frame in the timeout. Also during an outage, a stall, a fault, a wedge, or a closed admission. |
| A queue eviction | data plane | The queue was at capacity. `queue_evictions` counts it. |
| A discard in the callback | data plane | `discarded_layout`, `discarded_stamp_basis`, or `discarded_admission` counts it. |
| `transport_lost` growth | data plane | The total count of the RMW `message_lost` event, which Cyclone DDS takes from the DDS sample lost status. |
| An outage, a stall, a fault, or a wedge with a feed open | control plane | `status().state` shows it. The feed stays open (R14). |
| A frame of an epoch whose start failed later | control plane | A valid image at the verified profile. Later frames carry a higher epoch. `status().last_error` holds the start error. |

`[F]` `transport_lost` does not count every lost sample. Cyclone DDS fills the RMW event from `dds_get_sample_lost_status` (`ros:ros2/rmw_cyclonedds/rmw_cyclonedds_cpp/src/rmw_node.cpp:3943-3955`). When the reader history is full, Cyclone DDS replaces the oldest unread sample and raises no sample lost status (`ros:eclipse-cyclonedds/cyclonedds/src/core/ddsc/src/dds_rhc_default.c:854-875`). So a slow executor with the KEEP_LAST 2 reader loses samples that `transport_lost` does not show. A gap in `receive_seq` cannot show them either, because the sequence starts in the callback.

`[A]` R14 keeps a feed open during an outage. If Logan answers L9 with "close the feed", phase 1 adds code 12, `kOutage`, which `take` returns. No other code changes.

### Caller pattern

A feed consumer reads the result in this order:

1. If the result has an error, check `is_acquisition(e, kFeedClosed)`. If true, stop the loop.
2. If the error is another code, it is a program error. Log it and stop the loop.
3. If the optional is empty, read `controller.status()` when the empty results last longer than the consumer accepts.
4. If the optional has a frame, use it. Check `stream_epoch` against the last frame to see a restart.

A `feed_open` or `get_image` caller reads the result in this order:

1. On success, use the feed or the frame.
2. On `kFeedClosed`, stop. The controller has shut down.
3. On `kRequestBusy`, `kDeadlinePassed`, `kSubscriptionNotMatched`, a `kGateway` error, driver -3, or driver -15, retry later.
4. On `kStreamWedged`, `kFormatNotStreamable`, or `kProfileMismatch`, report to the operator and do not retry.
5. On another driver code, report it. A retry is allowed after `status()` shows `kIdle` or `kFaulted`.

## 10. Bring-up

`venimapping_bringup` starts the driver with values that the acquisition code depends on. This section lists the parameter, launch, file, and namespace changes, and the checks that prove them. Section 3 gives the current launch and parameter state.

### Driver parameters

New `camera.yaml`:

```yaml
/**/vimbax_camera:
  ros__parameters:
    camera_id: "0GPF3"
    autostream: 0
    buffer_count: 7
    use_ros_time: true
    use_sim_time: false
    image_raw:
      enable_pub_plugins: ["image_transport/raw"]
```

| Key | Value | Reason |
|---|---|---|
| `autostream` | `0`, no change | `[F]` With 0, only a `stream_start` call and the reconnect restart start the stream (`driver:vimbax_camera/src/vimbax_camera_node.cpp:588-593`, `:1538-1554`). The controller owns the stream. |
| `buffer_count` | `7`, now written | The measured stream at 7 showed no frame loss in the driver log (see "Measured camera behavior"). `[A]` A run-time change during a disconnect crashes the driver (P5), so only this file sets it. |
| `use_ros_time` | `true` | `[F]` The driver then sets `header.stamp = node_->now()` after the transform and before publish (`driver:vimbax_camera/src/vimbax_camera_node.cpp:1608-1609`). `ImageFrame::host_stamp_ns` comes from that stamp. This is a working assumption. L1 asks Logan. |
| `use_sim_time` | `false` | `[F]` With sim time off, the ROS clock reads `CLOCK_REALTIME` (`ros:ros2/rcl/rcl/src/rcl/time.c:62-72`). |
| `image_raw.enable_pub_plugins` | `["image_transport/raw"]` | `[F]` `image_transport` advertises one subtopic per installed plugin unless this list limits it (`ros:ros-perception/image_common/image_transport/src/publisher.cpp:114-153`). The filter makes the topic set the same on each host. |
| `camera_info_url` | not set | No calibration exists for this camera (see "Measured camera behavior"). Phase 1 has no `CameraInfo`. |
| `settings_file` | set by the launch file | See "Camera settings file". |

1. `[F]` The parameter name for the plugin filter is the topic name relative to the node namespace, with `/` changed to `.`, plus `.enable_pub_plugins` (`ros:ros-perception/image_common/image_transport/src/publisher.cpp:114-128`). For `image_raw`, it is `image_raw.enable_pub_plugins`.
2. `[F]` `image_transport` declares that parameter on the driver node, with all installed plugins as the default (`ros:ros-perception/image_common/image_transport/src/publisher.cpp:127-128`). A wrong key in `camera.yaml` therefore leaves the default, and a read of the live parameter shows it.
3. `[F]` The driver reads `use_ros_time` on each frame, so a change during a stream changes the time basis between two frames. No project code changes it while acquisition runs.
4. `[F]` `camera_info` still publishes, because the driver uses a `CameraPublisher`. It carries only width and height. The filter does not affect it.

### Launch file

`camera.launch.py` gets two launch arguments. Both pass to the driver after `params_file`, so they win over the file.

```python
DeclareLaunchArgument(
    "use_ros_time",
    default_value="true",
    description="Host header stamps. Only the device stamp probe sets false.",
),
DeclareLaunchArgument(
    "settings_file",
    default_value=PathJoinSubstitution(
        [FindPackageShare("venimapping_bringup"), "config", "camera_settings.xml"]
    ),
    description="Camera feature file that the driver loads on each open.",
),
Node(
    package="vimbax_camera",
    executable="vimbax_camera_node",
    namespace=LaunchConfiguration("camera_namespace"),
    name="vimbax_camera",
    parameters=[
        LaunchConfiguration("params_file"),
        {
            "use_ros_time": LaunchConfiguration("use_ros_time"),
            "settings_file": LaunchConfiguration("settings_file"),
        },
    ],
),
```

1. `[F]` `launch_ros` reads a substituted parameter value as YAML, so `"true"` becomes a boolean (`ros:ros2/launch_ros/launch_ros/launch_ros/utilities/evaluate_parameters.py:71-79`).
2. Step 1 verified the parameter overrides on this launch by reading both live values. Repeat these reads in part B.
3. `settings_file` must be an absolute installed path. A YAML file cannot use `FindPackageShare`, so the launch file sets it.
4. The `use_ros_time` argument exists only for the device stamp probe run. That run uses `use_ros_time:=false` and never uses the controller.

### Camera settings file

New file `config/camera_settings.xml`. The driver loads it on each open and reopen.

1. `[F]` The driver loads `settings_file` inside `initialize_camera`. On a reconnect, it sets the restart flag only after that function returns (`driver:vimbax_camera/src/vimbax_camera_node.cpp:390-400`, `:561-566`). The file is therefore the only way to apply the profile before the driver restarts the stream.
2. `[F]` The driver saves and loads with one fixed setting: persistence type `VmbFeaturePersistNoLUT`, module flags `RemoteDevice | LocalDevice | Streams`, and 10 load iterations (`driver:vimbax_camera/src/vimbax_camera.cpp:1358-1367`).
3. `[F]` `VmbFeaturePersistNoLUT` means all features except look-up tables (`vimbax:api/include/VmbC/VmbCTypeDefinitions.h:473-475`). The SDK repeats the load up to the iteration count, because one write can change a feature that it set before (`vimbax:doc/VimbaX_Documentation/cAPIManual.html:1470-1479`).
4. Scope: the file can hold features of the camera, the local device module, and the stream module. It holds no system or interface feature. `[A]` The SDK saves each feature of those modules that it can read. The module flags alone do not prove that each feature is in the file. Review the saved file to see its content.
5. `[F]` The save service accepts only a `.xml` name (`driver:vimbax_camera/src/vimbax_camera.cpp:1335-1337`).
6. `[F]` A missing file returns -3, and the driver only logs a failed load. The driver continues (`driver:vimbax_camera/src/vimbax_camera.cpp:1312-1314`, `driver:vimbax_camera/src/vimbax_camera_node.cpp:394-399`).

A service-write-only design is the alternative. It avoids an XML file that is hard to review and a failed load that is invisible. It is rejected because only the file applies values before the driver restart after a reopen. The controller readback covers the invisible failed load for the listed profile values.

The failed-load line:

1. `[F]` The driver logs the message `Loading settings from file <path> failed with error <code> (<text>)` through `RCLCPP_ERROR` (`driver:vimbax_camera/src/vimbax_camera_node.cpp:395-398`). It is the only driver log text that contains `Loading settings from file`, and the driver logs it only on a failed load.
2. `[F]` The default console format is `[{severity}] [{time}] [{name}]: {message}` (`ros:ros2/rcutils/src/logging.c:88-89`). Console output goes to stderr by default (`ros:ros2/rcutils/src/logging.c:659-670`).
3. `[F]` `launch` puts `[<process name>] ` before each line of process output (`ros:ros2/launch/launch/launch/actions/execute_local.py:91`).
4. So the message is in the middle of the console line, after two prefixes. Each check in this document matches the text anywhere in the line, with `grep -F 'Loading settings from file'`.

The init line:

1. `[F]` The node constructor runs `initialize_camera` as one of its init steps (`driver:vimbax_camera/src/vimbax_camera_node.cpp:97`). That function tries the load and logs a failed load before it returns (`:390-400`).
2. `[F]` The node logs `Initialization done!` through `RCLCPP_INFO` only after each init step succeeded (`driver:vimbax_camera/src/vimbax_camera_node.cpp:97-134`). A search of the driver source finds that text at this one place.
3. `[F]` rcutils sends each severity to the same stream, stderr by default (`ros:ros2/rcutils/src/logging.c:659-670`). The failed-load line and the init line therefore leave the driver on one stream, in program order.
4. Step 1 observed the expected line order. The control launch in part A checks capture again. Its failed-load line must be in the file when the init line is.
5. `[F]` If the camera does not open, the driver logs a fatal line and calls `rclcpp::shutdown()` (`driver:vimbax_camera/src/vimbax_camera_node.cpp:375-382`). No init line appears, so the init wait fails.
6. `[F]` The driver also tries the load on each reconnect, from its observer thread (`driver:vimbax_camera/src/vimbax_camera_node.cpp:561-566`). The checks below make no cable change, so each launch log holds one load attempt.

The init wait makes a log check wait until the driver has tried the load. Run it on one log file:

```sh
timeout 60 sh -c 'until grep -qF "Initialization done!" "$1"; do sleep 0.5; done' sh driver_b.log
```

1. The command ends with status 0 when the init line is in the file. It ends with status 124 at the 60 s limit.
2. If the status is not 0, the check fails. Stop the check and keep the log.
3. Keep the 60 s limit. The longest of six Step 1 waits was 15.08 s. A later start can still time out.

The controller readback is a check of the seven listed profile values and the selector write only. It does not check any other feature in the file. It also cannot see a failed load when the camera already holds the listed values. The rig check below reads the failed-load line after the init wait, so it sees the load result of each launch. A controlled reopen from known different values then proves that the installed file applied.

`[A]` A change to a feature outside the profile enters through the file with no readback. Review the file diff in each change to `camera_settings.xml`.

Make the file on the rig. Do these steps with the stream stopped and the driver started without `settings_file`:

1. Write `PixelFormat` `Mono8`, `Width` 1296, and `Height` 1032.
2. Write `TriggerSelector` `FrameStart`, then write `TriggerMode` `Off`.
3. Write `AcquisitionFrameRateEnable` `true`.
4. Write `AcquisitionFrameRate` 30.0.
5. Write `ExposureTime` 4999.455.
6. Do not call the `status` service between steps 2 and 6. It moves `TriggerSelector`.
7. Call `settings/save` with an absolute `.xml` path.
8. Copy the file to `src/venimapping_bringup/config/camera_settings.xml`.
9. Run the bring-up checks in this section.

`[F]` The 30 Hz write sequence ran on this camera while stopped. The read back was 30.000001907348633 Hz, and the stream gave 30.010 Hz (see "Measured camera behavior", c3).

`[A]` The file holds values for this one camera, `0GPF3`. A new camera needs a new file.

### Acquisition profile file

New file `config/acquisition_profile.yaml`. It holds the values that the controller expects. The composition root reads it as ROS parameters and fills `AcquisitionProfile`. The controller stays ROS-free.

```yaml
/**:
  ros__parameters:
    use_sim_time: false
    profile:
      pixel_format: "Mono8"
      width: 1296
      height: 1032
      trigger_mode: "Off"
      acquisition_frame_rate_enable: true
      acquisition_frame_rate: 30.0
      exposure_time: 4999.455
      allowed_formats: ["Mono8"]
```

1. The file goes only to the application node through `--params-file`. The key `/**` therefore reaches no other node.
2. `use_sim_time: false` on the application node keeps its clock on `CLOCK_REALTIME`.
3. Step 1 verified agreement on this rig (P2). Part B checks it again before any corrections.
4. In phase 1, the application node is the feed probe, `camera_feed_probe`. It declares `camera_namespace` with the default `/vimbax_camera`, as `camera_gateway_probe` does (`src/venimapping_camera/probes/camera_gateway_probe.cpp:136`).

### Namespace

1. The launch argument `camera_namespace` stays the only source of the driver namespace.
2. The application node passes one `camera_namespace` string to `VimbaXCameraGateway::create` and to `VimbaXFrameSource::create`.
3. `[F]` Both adapters remove trailing slashes and append the leaf (`src/venimapping_camera/src/gateway_support/vimbax_service_calls.hpp:36-46`). The same string therefore gives `/vimbax_camera/image_raw` and `/vimbax_camera/stream_start`.
4. If the launch argument changes, the application node needs the same value. A wrong value gives a gateway error from the readback, or `kSubscriptionNotMatched`.

### Package changes

| File | Change |
|---|---|
| `config/camera.yaml` | New keys in "Driver parameters" |
| `config/camera_settings.xml` | New. The phase 1 camera profile |
| `config/acquisition_profile.yaml` | New. The expected values for readback |
| `launch/camera.launch.py` | Two launch arguments and the parameter override |
| `CMakeLists.txt` | An `if(BUILD_TESTING)` block with `ament_add_pytest_test` for `test/test_camera_config.py` |
| `package.xml` | `test_depend` on `ament_cmake_pytest` and `python3-yaml` |
| `test/test_camera_config.py` | New. The configuration test without a camera |

The `install(DIRECTORY config launch ...)` line already installs the new files (`src/venimapping_bringup/CMakeLists.txt:14`).

### Checks

Configuration test without a camera, `test/test_camera_config.py`:

1. Load `config/camera.yaml`. Check each value in "Driver parameters".
2. Load `config/acquisition_profile.yaml`. Check that each `allowed_formats` entry is `Mono8` or `Mono12`.
3. Call `generate_launch_description()`. Check that the arguments `use_ros_time` and `settings_file` exist with their defaults.

The Step 1 configuration tests passed with the new keys and launch arguments.

The rig check has two parts. The operator does part A, and `camera_feed_probe` with `mode:=bringup` does part B. Part A makes a controlled reopen from known different values, so a pass proves that the installed file applied.

Each launch in part A writes the console output to a file. Run each launch in its own terminal. The step 13 launch is an example:

```sh
ros2 launch venimapping_bringup camera.launch.py 2>&1 | tee driver_b.log
```

Part A, the controlled reopen:

1. Launch the driver with `settings_file:=/nonexistent.xml`. Write its console output to `driver_control.log`.
2. Run the init wait on `driver_control.log`.
3. Run `grep -F 'Loading settings from file' driver_control.log`.
4. If step 3 prints no line, the capture does not show the failed-load line. Stop the check and fix the capture.
5. Stop the driver.
6. Launch the driver with the default arguments. Write its console output to `driver_a.log`.
7. Run the init wait on `driver_a.log`.
8. With the stream stopped, write `ExposureTime` 10000.0 with the CLI.
9. Write `AcquisitionFrameRate` 20.0 with the CLI.
10. Read back `ExposureTime` and `AcquisitionFrameRate` with the CLI.
11. Record each request, readback and absolute difference. Record the live exposure increment or its unavailability. Require finite readings. Accept exposure within 0.001 µs of 10000.0 µs. For a larger difference, require a finite positive increment reported by the camera for `ExposureTime` and a difference no greater than that increment. Require the rate within 0.001 Hz of 20.0 Hz. Both readings must differ from their corresponding profile values under section 8 comparison rules. Stop on any failure.
12. Stop the driver.
13. Launch the driver again with the default arguments. Write its console output to `driver_b.log`.
14. Run the init wait on `driver_b.log`.
15. Run `grep -F 'Loading settings from file' driver_a.log driver_b.log`.
16. If step 15 prints a line, the check fails.

Notes on part A:

1. Steps 1 to 4 prove that the check can fail. A capture that misses stderr, or a match on the wrong text, stops the check at step 4.
2. Steps 2, 7, and 14 make each `grep` run after the driver tried the load. So no `grep` reads a log before its failed-load line can be in it.
3. Step 11 establishes two distinct values before the reopen. Only this exposure check allows increment rounding. Section 8 profile tolerances and part B stay unchanged.
4. `[F]` `AcquisitionFrameRate` is writable only while `AcquisitionFrameRateEnable` is true (see "Measured camera behavior", access while streaming and c3). Step 6 loads the file, which sets the enable to true.
5. Step 1 measured persistence in a separate restart test on 0GPF3 (P11, section 4). Step 11 alone proves only acceptance before restart. Always check both load logs and the reopened profile.
6. The launch in step 1 also loads no profile. The camera keeps its last values, and step 6 loads the file again.

Part B, `camera_feed_probe` with `mode:=bringup`, before any `stream_start`:

1. Read the driver parameter `use_ros_time`. Fail on `false`.
2. Read the driver parameter `settings_file`. Fail if it is not the installed path of `camera_settings.xml`, or if no file exists at that path.
3. Read the driver parameter `image_raw.enable_pub_plugins`. Fail if it is not `["image_transport/raw"]`.
4. Read the publishers of `<namespace>/image_raw` from the graph. Fail if the count is not 1.
5. List the topics under the namespace. Fail if a topic name starts with `<namespace>/image_raw/`.
6. Read back the profile through the controller readback code, with no corrective write. Fail on any difference. After part A, this proves that the file set `ExposureTime` and `AcquisitionFrameRate`.
7. Start the stream through the controller. Wait at most 2000 ms for the first frame on a raw subscription. Fail at the limit.
8. Fail if the first `header.stamp` differs from the receipt time on `CLOCK_REALTIME` by more than 1 s.
9. Stop the stream.

Notes on part B:

1. The prefix rule in step 5 finds each plugin topic, because each extra image topic from a plugin is a subtopic of `image_raw` (`ros:ros-perception/image_common/image_transport/src/publisher.cpp:142-147`). A check on an exact topic name alone would miss a plugin topic.
2. Step 4 makes step 5 fail when `image_raw` has no publisher. An empty topic list cannot pass.
3. The 2000 ms limit is far above the measured start latency (see "Measured camera behavior", derived estimates).
4. Part B runs on the driver of part A step 13, after the init wait of step 14. So each service and parameter exists when the probe starts.

Part B must observe the uncorrected reopened profile. Selecting `FrameStart` to read `TriggerMode` is part of the section 8 readback. A mismatch fails the check before the controller can correct it or start the stream.

### Host check

`[F]` The driver README asks for the Cyclone DDS tuning in the ROS DDS tuning guide (`driver:README.md:35-36`). The Cyclone DDS README gives `net.core.rmem_max=8388608` and `net.core.rmem_default=8388608` (`ros:ros2/rmw_cyclonedds/README.md:30-31`).

1. Run `sysctl net.core.rmem_max net.core.rmem_default` on the driver host.
2. If a value is less than 8388608, record it in the probe report.

No code depends on these values (T11). Phase 1 ships no project `cyclonedds.xml` and no `CYCLONEDDS_URI` setting. This host check takes their place, and no measurement shows a need for them.

`[F]` `env.sh` keeps a `RMW_IMPLEMENTATION` value that the user already set (`scripts/env.sh:127-134`). The probe report prints the RMW in use, because `transport_lost` and the loan rules depend on Cyclone DDS.

## 11. Testing

Tests come in four tiers. Each tier needs more of the system than the one before it. Each test names the failure that it guards against. For tier 1 and tier 2 tests of new code, the current codebase has no type or call under test, so a test of new code also fails to build before the code exists.

| Tier | Needs | Runs in | Target or tool |
|---|---|---|---|
| 1. Unit, no ROS | A compiler and GoogleTest | `colcon test`, each build | `test_acquisition_error`, `test_image_frame`, `test_frame_fanout`, `test_acquisition_controller`, `test_acquisition_controller_stress` |
| 2. ROS, no driver | rclcpp and Cyclone DDS | `colcon test`, each build | `test_vimbax_frame_source`, `test_camera_config.py` |
| 3. Driver and camera | The rig, with the driver launched | Manual, before a merge that changes acquisition | `camera_feed_probe` modes |
| 4. Short hardware checks | The rig and an operator | Manual, once per release of the acquisition code | Unplug, settings load, outside reader, stamp, and wedge checks |

### Test files

All test files are in `src/venimapping_camera/test/`, except the bring-up test.

| File | Purpose |
|---|---|
| `fakes/test_clock.hpp`, `.cpp` | `TestClock`, a `FrameFanoutClock` with a manual realtime value and a hold point |
| `fakes/fake_frame_source.hpp`, `.cpp` | `FakeFrameSource` over a real `FrameFanout`, with take hooks on each subscription |
| `fakes/fake_camera_gateway.hpp`, `.cpp` | `FakeCameraGateway`, a scripted `CameraGateway` |
| `acquisition_error_test.cpp` | Tier 1, error domain |
| `image_frame_test.cpp` | Tier 1, `ImageFrame` |
| `frame_fanout_test.cpp` | Tier 1, queues, admission, counters |
| `controller_test_support.hpp`, `.cpp` | Shared tier 1 controller test support: `Rig`, `Gate`, `LimitedThread`, `WorkerExitMark`, and log and timing helpers |
| `controller_start_sequence_test.cpp` | Tier 1, start sequence and profile cases with both fakes |
| `controller_leases_deadlines_test.cpp` | Tier 1, lease, `get_image`, and deadline cases |
| `controller_recovery_test.cpp` | Tier 1, failure recovery, silence, outage, reconnect, stall, and wedge cases |
| `controller_lifecycle_test.cpp` | Tier 1, lifecycle, shutdown, and `Feed` ownership cases. Includes the private `controller_test_access.hpp` for the start and queue test hooks |
| `acquisition_controller_stress_test.cpp` | Tier 1, separate stress target (`test_acquisition_controller_stress`) for concurrency, regression, uncovered-path, and chaos cases. Includes the private `controller_test_access.hpp` |
| `vimbax_frame_source_test.cpp` | Tier 2, adapter over a test publisher |
| `installed_consumer/CMakeLists.txt`, `main.cpp` | Implementation step 5 exit check. A project outside the package that links the installed targets |
| `src/venimapping_bringup/test/test_camera_config.py` | Tier 2, bring-up files (see "Bring-up") |

### Fakes

`TestClock` implements `FrameFanoutClock`.

```cpp
class TestClock final : public frame_support::FrameFanoutClock {
 public:
  // Starts at the real CLOCK_REALTIME value. Changes only through advance().
  std::int64_t realtime_ns() const override;
  // Real std::chrono::steady_clock. Blocks once on the hold thread when armed.
  std::chrono::steady_clock::time_point steady_now() const override;
  void advance(std::chrono::nanoseconds step);
  // The next steady_now() call on thread t blocks until release_hold().
  void arm_hold(std::thread::id t);
  void wait_until_held();
  void release_hold();
};
```

1. `steady_now()` reads the real steady clock. The controller compares `last_admitted` with its own `std::chrono::steady_clock::now()`, so both values must come from one clock.
2. `realtime_ns()` is manual, so the boundary and each stamp have a known order.
3. `[F]` `FrameFanout::on_message` makes its first `steady_now()` read after it assigns `receive_seq` and before it takes the fan-out lock (section 7, "Admission and loss reporting"). The hold point is therefore between sequence and lock.
4. A test that checks `callback_ns_max` must not arm the hold, because the hold time adds to the measured duration.
5. The `Fanout.*` tests use the same class and call `advance` for each step.

`FakeFrameSource` implements `FrameSource` over the private `FrameFanout`, so the fake and the adapter share one admission code path.

```cpp
class FakeFrameSource final : public FrameSource {
 public:
  explicit FakeFrameSource(TestClock& clock);   // the clock must outlive the fake
  // Without a stamp: clock.advance(1 ms), then stamp with clock.realtime_ns().
  void inject(std::uint32_t width, std::uint32_t height,
              std::optional<std::int64_t> host_stamp_ns = std::nullopt);
  void set_matched_publishers(std::size_t n);
  [[nodiscard]] std::size_t subscriptions_opened() const;
  // Stats of subscription i, also after it closed.
  [[nodiscard]] FrameSubscriptionStats subscription_stats(std::size_t i) const;

  // Take hooks on subscription i, in the order of subscribe calls.
  [[nodiscard]] bool wait_for_take_calls(std::size_t i, std::size_t n,
                                         std::chrono::milliseconds limit) const;
  [[nodiscard]] std::vector<std::uint64_t> taken_seqs(std::size_t i) const;
  void arm_take_hold(std::size_t i);
  [[nodiscard]] bool wait_until_take_held(std::size_t i, std::chrono::milliseconds limit) const;
  void release_take_hold(std::size_t i);

  // Runs after the forward of open_admission, on the calling thread.
  void on_open_admission(std::function<void(EpochStart)> callback);

  // FrameSource overrides forward to FrameFanout: subscribe, open_admission,
  // close_admission, stats. matched_publishers returns the set value.
};
```

1. A default `inject` advances the realtime value before it stamps the frame. The stamp is therefore strictly greater than each boundary read before the call. Without the advance, a stamp equal to the boundary is discarded.
2. `subscribe` wraps each subscription in a thin decorator. The decorator keeps the stats after `close()`, so a test can see what reached the get image queue.
3. The decorator counts each `take` and `try_take` call when it starts. `wait_for_take_calls(i, n, limit)` returns true when subscription i has seen n calls, or false at the limit.
4. The decorator records the `receive_seq` of each frame that a call returned. `taken_seqs(i)` gives them in order.
5. `arm_take_hold(i)` makes the next call on subscription i block before it forwards. `wait_until_take_held` and `release_take_hold` work like the `TestClock` hold. The test uses it to put the caller thread at a known point.
6. Each wait has a limit. A test fails at the limit and does not hang.

`FakeCameraGateway` implements all 30 `CameraGateway` methods.

1. It keeps a feature map with the phase 1 profile values and a stream state: stopped, active, starting, or stopping.
2. While active, a write to `PixelFormat`, `Width`, `Height`, or `TriggerMode` fails, as on the camera (see "Measured camera behavior", access while streaming).
3. In starting or stopping, `stream_start` and `stream_stop` return -15, as in the driver (`driver:vimbax_camera/src/vimbax_camera.cpp:516-519`, `:582-585`).
4. `TriggerMode` has one value per `TriggerSelector`. The fake keeps the current selector, so a read without a selector write reads the wrong entry (see "Measured camera behavior", selector dependency).
5. A feature call with a module other than `FeatureModule::kRemoteDevice` fails the test.
6. `script(method, results)` sets the next results of one method, in order. `delay(method, duration)` makes one call block.
7. `on_stream_start(callback)` runs a callback inside `stream_start`. A test uses it to inject frames before the reply, as the camera does.
8. `calls()` returns the call log as strings, for example `enum_set TriggerSelector FrameStart`. The fake adds the entry when the call starts, before any delay.
9. `camera_status()` fails the test if a controller calls it.

`WorkerExitMark` shows when the worker thread has exited. It is in `test/controller_test_support.hpp`.

```cpp
class WorkerExitMark final {
 public:
  // Call inside WorkerInit. Makes a thread_local guard on the worker thread.
  // At thread exit, the guard sleeps for delay, then sets *exited to true.
  static void arm(std::atomic<bool>* exited, std::chrono::milliseconds delay);
};
```

1. `[F]` C++ destroys the `thread_local` objects of a thread when the thread exits. The completion of the thread synchronizes with the return of `join()` (C++17 [basic.start.term], [thread.thread.member]). So `exited` is true before any join of the worker returns.
2. The delay widens the time between the end of the worker function and the thread exit. A call that returns before the worker exits then reads `exited` as false.
3. The mark needs no hook in the controller.

`detail::ControllerTestAccess` holds the private test hooks (section 8, "Lifecycle and shutdown", "Controller test hooks").

1. `set_before_init_wait` runs at `start` step 2, after the step 1 unlock and before the step 3 lock. `start` holds no controller lock there.
2. The test sets the hook before it makes the thread that calls `start`. A test that does not set the hook runs `start` as in production. Only `Controller.ShutdownJoinedBeforeStartReads` sets it.
3. `queued_requests` returns the pending request count in the worker queue, so pre-start tests wait on queue entry instead of sleeping.

`[A]` The controller tests run in real time. The thresholds are 250 ms and the tick is 100 ms, so a silence test takes about 0.5 s. The whole controller suite takes a few seconds. A fake worker clock is not needed in phase 1.

### Tier 1: error domain and frame

| Test | Checks | Guards against |
|---|---|---|
| `AcquisitionError.FixedNumbers` | `static_assert` on each `AcquisitionCode` value, 1 to 11, and `kAcquisition == 2` | A renumbered or reused code. `ErrorDomain` has two values today (`src/venimapping_camera/include/venimapping_camera/types/error.hpp:17-20`), so the test also fails to build until the domain exists. |
| `AcquisitionError.Factory` | `from_acquisition(5, "x")` has domain 2, code 5, text "x". `is_acquisition` matches only that pair. | A match on code alone, which would confuse a driver code with an acquisition code. |
| `ImageFrame.RejectsBadLayout` | Width 0, height 0, and `step * height` larger than the span return `kInvalidArgument`. One case uses `step` 65536 and `height` 65537, so a 32-bit product overflows. | A frame that reads past the end of its payload, and a 32-bit overflow that hides it. |
| `ImageFrame.CopySharesOwner` | A copy leaves the owner use count unchanged, and both copies point to the same bytes | A frame copy that duplicates the 1.34 MB payload. |
| `ImageFrame.OutlivesOwnerHandle` | The test drops its owner handle. The frame bytes stay readable. | A frame whose bytes depend on a handle that the adapter dropped. |

### Tier 1: `FrameFanout`

These tests check the data-plane contract. Each test uses a `TestClock` and calls `advance` between steps.

| Test | Checks | Guards against |
|---|---|---|
| `Fanout.SequenceFromOne` | The first `receive_seq` is 1. Each later one is 1 more. `frames_received` equals the last sequence. A discarded message also takes a number. | A sequence per subscription, or one that skips discarded messages, which hides loss from a consumer gap check. |
| `Fanout.ClosedAdmissionDiscards` | Before `open_admission`, a message counts in `discarded_admission`, and `take` returns empty | Frames that no start asked for, for example from a driver restart after a reconnect, reaching a consumer. |
| `Fanout.BoundaryDiscards` | With no `advance`, a stamp equal to the boundary is discarded. A stamp 1 ns later is admitted. | A frame of the previous epoch, still in DDS history, passing the boundary. |
| `Fanout.StampBasisDiscards` | A stamp 12673 s, like the camera clock, counts in `discarded_stamp_basis` | A device-clock stamp passing as a host stamp when `use_ros_time` is false. |
| `Fanout.EpochAndBits` | Frames after `open_admission(8)` carry epoch 1 and `significant_bits` 8. A second call gives epoch 2. | A frame with the wrong epoch or bit depth. |
| `Fanout.DropOldest` | Capacity 2, three frames. `take` gives frames 2 and 3. `queue_evictions` is 1. | A full queue that blocks the callback or drops the newest frame. |
| `Fanout.CapacityRange` | Capacity 0 and 5 return `kInvalidArgument`. 1 and 4 succeed. | A capacity above 4 that breaks the four-holder release bound. |
| `Fanout.CloseWakesTake` | A thread waits in `take(10 s)`. `close()` from another thread makes it return `kFeedClosed` within 50 ms. | A consumer that stays blocked in `take` after its subscription closes. |
| `Fanout.CloseAdmissionClears` | Two queued frames. `close_admission()` empties the queue and adds 2 to `frames_cleared`. The subscription stays open. | Frames of a closed epoch staying in a queue. |
| `Fanout.WrongThread` | A `take` from a second thread returns `kWrongThread` | Two consumer threads on one subscription. |
| `Fanout.SubscribeAfterPush` | A frame pushed before `subscribe` does not reach the new queue. The next one does. | A new queue that receives a frame from before its link. |
| `Fanout.InFlightPushAfterLink` | Arm the hold on a helper thread. The helper injects, and `wait_until_held` returns. `subscribe`, then `release_hold`. The new queue gets the held frame, and its `receive_seq` is at or below `frames_received` at `subscribe`. | A queue that drops a push after its link because the sequence of the frame came before the link. The queue link alone decides which pushes reach the queue. Request acceptance is a separate rule in the controller. |
| `Fanout.CallbackDuration` | No hold. Inject 10 frames. `callback_ns_total` is more than 0 and at least `callback_ns_max`. | Missing or zero callback duration counters. |
| `Fanout.SourceGone` | Destroy the source. `take` on the subscription returns `kFeedClosed`. A later `close()` returns. | A use of freed source state by a subscription that outlives its source. |

### Tier 1: `AcquisitionController`

Each test uses `FakeCameraGateway` and `FakeFrameSource`. A test asserts on `calls()`, on the result, and on `status()`. Times have a tolerance of 50 ms. The step column gives the implementation step that first runs the test. A step 5 test uses `feed_open` only, because `get_image` comes in step 6.

Start sequence and configuration:

| Test | Step | Checks | Guards against |
|---|---|---|---|
| `Controller.ColdFeedOrder` | 5 | Call log: 8 readback calls, then `stream_start`. The match wait and `open_admission(8)` come before `stream_start`. | A start with no readback, no match wait, or admission opened after the start reply. |
| `Controller.SelectorBeforeMode` | 5 | `enum_set TriggerSelector FrameStart` comes just before each `enum_get TriggerMode`. No `camera_status` call. | A `TriggerMode` read that targets whichever selector `camera_status` left behind. |
| `Controller.RemoteDeviceModule` | 5 | Run a cold feed with one correction. The fake sees each feature call with `kRemoteDevice`. | A feature call with the wrong `FeatureModule`, which reads a different feature set. |
| `Controller.KeepsFramesBeforeReply` | 5 | `on_stream_start` injects 3 frames before the reply. With capacity 4, the feed gets all 3. | Admission opened after the reply, which loses the 3 to 5 frames that the camera sends first. |
| `Controller.MatchTimeout` | 5 | Matched publishers 0. `feed_open` returns `kSubscriptionNotMatched` after 1000 ms, with no `open_admission` and no `stream_start`. The lease count is 0. | A start with no matched reader, which loses startup frames from the VOLATILE publisher. |
| `Controller.FormatRefusal` | 5 | The fake keeps `PixelFormat` at Mono10 and fails its write. Result `kFormatNotStreamable`. No `stream_start` call. | A direct client that starts at Mono10, gets -18, and wedges the driver in `kStarting`. |
| `Controller.FormatCorrectionBits` | 5 | The fake starts at Mono12 with the stream stopped. The log shows the `PixelFormat` write, the second readback, and `open_admission(8)`. The first frame has `significant_bits` 8. | A bit depth taken from the first readback, which labels Mono8 pixels as 12 bits. |
| `Controller.WriteNeedsConfirmedStop` | 5 | New controller, so the stop is not confirmed. `ExposureTime` differs. The log shows `stream_stop` before the first write. | A corrective write on a stream that may run. |
| `Controller.CorrectiveWriteOrder` | 5 | The fake starts with the enable false and the rate 69.71556. The log shows the enable write before the rate write. Then a second readback and a start. | A rate write before the enable, which fails because the rate is read only while the enable is false. |
| `Controller.WriteErrorReadbackDecides` | 5 | The `ExposureTime` write returns a gateway timeout, but the fake applies it. The second readback matches. The feed opens. `status().last_error` holds the timeout. | A feed that fails on a write timeout although the camera applied the value. |
| `Controller.ProfileMismatch` | 5 | The fake ignores the `ExposureTime` write. Result `kProfileMismatch`. No start. | A start with a profile that differs from the expected values. |
| `Controller.FloatTolerance` | 5 | Rate reads 30.000001907348633. No write. | A float comparison that rewrites a value that the camera already holds. |

Leases, get image, and deadlines:

| Test | Step | Checks | Guards against |
|---|---|---|---|
| `Controller.Busy` | 5, 6 | A second `feed_open` while one is open returns `kRequestBusy` with no gateway call. Step 6 adds the same check for a second `get_image`. | A second request that reaches the worker and the gateway. |
| `Controller.FeedOpenDeadline` | 5 | A `static_assert` checks that `FeedOptions{}.deadline` is 5000 ms. The runtime case uses a short deadline (for example 300 ms) while `stream_start` blocks longer (for example 500 ms). `feed_open` returns `kDeadlinePassed` at the deadline. After `stream_start` ends, the worker calls `close_admission` and `stream_stop`. Lease count 0. | A caller blocked behind a gateway call with no caller deadline. |
| `Controller.ExpiredDuringReadback` | 5 | `feature_int_get Width` blocks 400 ms. `feed_open` with a 300 ms deadline returns `kDeadlinePassed` at 300 ms. After the `Width` call ends, the log has no further feature call, no `stream_start`, and no `stream_stop`. Lease count 0. | A worker that checks the deadline only before the whole readback, so it makes the remaining calls. |
| `Controller.ExpiredBeforeStart` | 5 | `on_open_admission` sleeps 400 ms. `feed_open` with a 300 ms deadline returns `kDeadlinePassed`. The log shows one `close_admission` after `open_admission`, no `stream_start`, and no `stream_stop`. `stats().admission_open` is false. Lease count 0. State `kIdle`. | An epoch left open with no stream start. |
| `Controller.LeaseCount` | 6 | Open a feed, then a warm get image. One `stream_start`. Close the feed while the get image waits. No stop. After the get image returns, `close_admission` and then `stream_stop`. | A close that always stops the stream and cuts off the other lease. |
| `Controller.WarmFreshness` | 6 | Inject frame A, then call `get_image`. The result is a later frame, with `receive_seq` greater than A. | A get image that returns a frame that was queued before the request. |
| `Controller.InFlightFrameSkipped` | 6 | See the steps below the table | A get image that returns a frame with `receive_seq <= R`. The callback of that frame took its sequence before the worker read `R`, and it was still in flight when the queue linked. The queue accepts the push, and the controller must skip the frame. |
| `Controller.FrameAfterDeadlineRejected` | 6 | See the steps below the table | A caller that accepts a fresh frame that `take` returns after the deadline. |
| `Controller.DeadlinePassed` | 6 | `stream_start` blocks 3 s. `get_image` returns `kDeadlinePassed` at 2000 ms. Later, the worker calls `stream_stop`, and the lease count is 0. | A get image with no deadline. |
| `Controller.ExpiredInQueue` | 6 | A `feed_open` holds the worker, because `stream_start` blocks 1 s. `on_stream_start` injects one frame before the reply so the 250 ms silence threshold does not fire right after the 1 s block. A `get_image` with a 300 ms deadline returns `kDeadlinePassed` at 300 ms. After the worker takes it, `subscriptions_opened` does not rise, and the log has no new call. | A worker that runs a request that has already expired. |
| `Controller.ExpiredDuringMatch` | 6 | Matched publishers 0. `get_image` with a 300 ms deadline returns `kDeadlinePassed` at 300 ms. The worker makes no more match polls after 350 ms (300 ms plus the 50 ms tolerance). No `open_admission`, no `stream_start`. Lease count 0. | A match wait that checks the deadline only after a gateway call. |
| `Controller.StopOutsideDeadline` | 6 | `stream_stop` blocks 500 ms. A cold `get_image` returns before the stop ends. | A cold get image that waits for the stop of at least 100 ms. |

`Controller.InFlightFrameSkipped` steps:

1. Open a feed, so the stream is warm. The feed is subscription 0.
2. Arm the `TestClock` hold on a helper thread. The helper injects frame N. Call `wait_until_held`.
3. Call `get_image` on a second thread. Wait until `subscriptions_opened()` is 2, with a 1 s limit. The get image subscription is 1.
4. Call `release_hold`. Frame N goes to both queues.
5. Call `wait_for_take_calls(1, 2, 1000 ms)`. It must return true.
6. Check that `taken_seqs(1)` is `{N}`.
7. Inject frame N+1.
8. The result is N+1.

Step 5 proves that the caller took N, skipped it, and made a second `take` before N+1 exists. If the `receive_seq <= R` skip is missing, the caller returns N and makes no second call, so step 5 fails.

`Controller.FrameAfterDeadlineRejected` steps:

1. Open a feed on a local 5 Hz `Rig`, so the stream is warm. Set fake `AcquisitionFrameRate` to 5.0 before `start` for a 1000 ms silence threshold above the 350 ms wait and no corrective write. The feed is subscription 0.
2. Call `arm_take_hold(1)`. The hold applies to subscription 1 when it opens.
3. Call `get_image` with a 300 ms deadline on a second thread.
4. Call `wait_until_take_held(1, 1000 ms)`. It must return true. The caller has started its first `take`.
5. Sleep until 350 ms after the `get_image` call.
6. Inject frame M. M is fresh, with `receive_seq` greater than `R`.
7. Call `release_take_hold(1)`. The held `take` forwards and returns M at once.
8. The result is `kDeadlinePassed`. `taken_seqs(1)` is `{M}`. Lease count 1, for the feed only.

A caller that lets the `take` result decide would return M at about 350 ms, after its 300 ms deadline.

Failure recovery:

| Test | Step | Checks | Guards against |
|---|---|---|---|
| `Controller.StartFailReconciled` | 5 | `stream_start` returns -1. Then one `close_admission`, and the reconciliation stop succeeds before `feed_open` returns. No second `close_admission`. The result is the driver error -1, domain `kDriver`. `status().last_reconciliation` is empty. State `kIdle`. | A failed start that leaves the driver state unknown, because no reconciliation stop runs. |
| `Controller.FirstErrorMinus15` | 5 | `stream_start` returns -15. One `close_admission` and a reconciliation stop succeed before `feed_open` returns. The result is driver -15. State `kIdle`. | A rule that says -15 never reaches a caller. A reconnect between the two calls can make it reach one. |
| `Controller.WedgeOnStartTimeout` | 5 | `stream_start` times out. The reconciliation stop returns -15. State `kWedged`. `last_error` is the timeout, and `last_reconciliation` is -15. The next `feed_open` returns `kStreamWedged` with no new gateway call. | A treatment of -15 as a race that a retry clears. The driver stays in `kStarting` until a restart. |
| `Controller.WedgeOnStopFailure` | 5 | The last release. `stream_stop` fails, and the reconciliation stop returns -15. State `kWedged`. | A failed stop on the last release with no wedge detection. |
| `Controller.StartFailClearsQueue` | 7 | A feed is open, and no consumer takes. Silence gives `kStalled`. In the cycle, `on_stream_start` injects a frame, then `stream_start` returns -1. The reconciliation stop succeeds. The feed queue is empty, `frames_cleared` rose, and `take` returns empty. State `kFaulted`. | Admission left open after a failed start, so a queue keeps a frame of a failed epoch. |
| `Controller.ConsumerDuringFailingStart` | 7 | See the steps below the table | A frame of a failed epoch that reaches an open feed after the failure. |
| `Controller.NoUserStopFails` | 7 | No lease. Inject 3 frames. The no-user `stream_stop` returns -1, and the reconciliation stop returns -15. State `kWedged`. | A no-user stop with no failure path. |
| `Controller.WedgeCleared` | 7 | In `kWedged`, `connection_status` gives `false`, then `true`. One confirmation `stream_stop` succeeds. State `kIdle`. The next `feed_open` succeeds. | A wedge with no way out after a driver restart. |
| `Controller.WedgePollErrorKeepsWedge` | 7 | In `kWedged`, `connection_status` gives a gateway timeout, then `true`, then `true` for 1 s. The confirmation stop returns -15. Exactly one `stream_stop` follows the change signal. No `stream_start`. The next `connection_status` comes within 300 ms. State stays `kWedged`. `last_reconciliation` is -15. | A poll error that clears a live wedge, and a recovery that makes a second stop. |
| `Controller.WedgeConfirmMinus3` | 7 | In `kWedged`, a change signal comes. The confirmation stop returns -3. Exactly one `stream_stop`. State stays `kWedged`, not `kOutage`. A later change signal and a successful stop clear it. | A confirmation stop that sends its -3 to the outage rules. |

`Controller.ConsumerDuringFailingStart` steps:

1. Open a feed. Inject no frame. A consumer thread waits in `take(10 s)`. The feed is subscription 0.
2. Set `on_stream_start` for the next `stream_start` only. It injects frame F and calls `wait_for_take_calls(0, 2, 1000 ms)`, which must return true. Then that `stream_start` returns -1.
3. Silence and `connection_status` `true` give `kStalled`. The cycle runs `open_admission`, which returns epoch E, and then the scripted `stream_start`.
4. The reconciliation stop succeeds.
5. Check that the consumer got F with `stream_epoch` E and `significant_bits` 8. The second `take` call proves that the consumer took F before the start failed.
6. Check that the state is `kFaulted` and `stats().admission_open` is false.
7. Inject frame G. `discarded_admission` rises by 1. The consumer gets no frame in 300 ms.
8. Let the next `stream_start` succeed and inject a frame from `on_stream_start`. Call `get_image` to run the retry. The consumer then gets a frame with an epoch above E.

Silence, outage, and reconnect:

| Test | Step | Checks | Guards against |
|---|---|---|---|
| `Controller.SilenceToOutage` | 7 | Stop injecting frames. `connection_status` gives `false`. State `kOutage` within 400 ms. `frames_cleared` rises. `take` returns empty, not an error. | A silent feed with no outage report, because no consumer can check the connection. |
| `Controller.ConnectionUnknown` | 7 | Same, but `connection_status` returns a gateway timeout. State `kConnectionUnknown`. | An unreachable driver that is reported as a known outage. |
| `Controller.RequestDuringOutage` | 7 | A feed is open in `kOutage`. A `get_image` with a 500 ms deadline makes no gateway call other than the polls. It returns `kDeadlinePassed`. A second run: the poll gives `true` 200 ms after the request, the readback matches, and the result has epoch 2. | A request that takes the start path during an outage and calls `stream_start` on an unreachable camera. |
| `Controller.ReconnectNewEpoch` | 7 | After `kOutage`, `connection_status` gives `true`. Log: 8 readback calls, the match wait, `open_admission(8)`, and no stream call. An old-stamp frame is discarded. A new frame has epoch 2. State `kStreaming`. | A reconnect that either calls `stream_start` again or admits frames of the old epoch. |
| `Controller.ReconnectProfileChanged` | 7 | After a reconnect, `ExposureTime` differs. Log: readback, `stream_stop`, the write, readback, the match wait, `open_admission`, `stream_start`. No write comes before the stop. | A reconnect with no readback, which streams an unverified profile. |
| `Controller.ReconnectNoRestart` | 7 | After a reconnect, the readback matches, and no frame arrives. After one threshold, the log shows `close_admission`, 8 readback calls, the match wait, `open_admission(8)`, and `stream_start`. A frame injected after the start has epoch 3. | A fallback that calls `stream_start` with no readback, no match wait, and no bit depth for the new epoch. |
| `Controller.Stall` | 7 | `connection_status` gives `true` with no frames. One `stream_stop`, then the start sequence and one `stream_start`. No more calls in the next 1 s. State `kStalled`. | A stalled driver that gets repeated stop and start calls. |
| `Controller.FaultedRetry` | 7 | A reconnect finds a mismatch, and the fake ignores the write. State `kFaulted`, and the feed stays open. The fake then accepts the write. A `get_image` runs the start sequence and returns a frame. State `kStreaming`. | A `kFaulted` state with no retry point. |
| `Controller.NoUserStreamStopped` | 7 | No lease. Inject 3 frames. The worker calls `stream_stop` within 200 ms. | A driver restart after a reconnect that streams with no user. The driver restarts an active stream and ignores the result. |
| `Controller.Linger` | 7 | Linger 500 ms. Release, then a get image after 100 ms. One `stream_start` in total. | A last release that stops the stream during the linger time. |

Lifecycle and ownership:

| Test | Step | Checks | Guards against |
|---|---|---|---|
| `Controller.QueuedBeforeStart` | 5 | A `feed_open` posted before `start` waits. The test calls `start` after `queued_requests` is 1. The request returns a `Feed`, and the feed gets a frame. | A request before `start` that fails or is lost. |
| `Controller.InitFailure` | 5 | `WorkerInit` returns a gateway error. A queued `feed_open` returns `kFeedClosed`. `start` returns the init error. The fake log is empty. A later `feed_open` returns `kFeedClosed`. State `kShutDown`. | A queued caller with no result after an init failure. |
| `Controller.ShutdownFromInit` | 5 | `WorkerInit` calls `shutdown()`. `start` returns `kFeedClosed` within 100 ms with no deadlock. State `kShutDown`. | A `shutdown()` on the worker thread that joins its own thread. |
| `Controller.ShutdownBeforeStart` | 5 | Two threads post a `feed_open` with a 2000 ms deadline before `start`. The test calls `shutdown()`. Both return `kFeedClosed` within 50 ms. The fake log is empty, and `subscriptions_opened()` is 0. A later `start` returns `kFeedClosed`, and its `init` never runs. | Callers that wait for their deadline because no worker exists to complete them. |
| `Controller.StartShutdownOverlap` | 5 | `init` arms a `WorkerExitMark` with 20 ms and waits on a gate so threads B and C call `shutdown()` in `kStarting`. Run 20 times in sanitizer builds and at a reduced count in plain builds. Each call returns, and `exited` is true at each return. `start` returns `kFeedClosed`. No `std::system_error` from a second join, and no sanitizer report. | Both `start` and `shutdown` joining the worker thread. One thread must take the thread object. |
| `Controller.InitFailureWithShutdown` | 5 | See the steps below the table | A `start` that sets `kStopped` while a `shutdown()` still joins, so `start` and a later `shutdown()` return before the worker exits. Only the join owner sets `kStopped`. |
| `Controller.ShutdownFromInitWithWaiter` | 5 | See the steps below the table | A `start` that owns the join after a `shutdown()` from `WorkerInit` and sets no `kStopped`, so a second `shutdown()` waits with no end. |
| `Controller.ShutdownJoinedBeforeStartReads` | 5 | See the steps below the table | A `start` with no rule for a successful `init` when the value is `kStopped`. It must return `kFeedClosed`. |
| `Controller.Shutdown` | 5 | A thread waits in `Feed::take`. `shutdown()` makes it return `kFeedClosed` before `stream_stop` ends (for example by gating `on_stream_stop` until `take` returns). The log ends with `close_admission` and `stream_stop`, all on the worker thread. A later `feed_open` returns `kFeedClosed`. | A shutdown that leaves a consumer blocked, or that calls the gateway from a thread other than the worker. |
| `Controller.ShutdownWakesGetImage` | 6 | A feed is open, and a warm `get_image` waits for a frame. `shutdown()` makes the `get_image` return `kFeedClosed`. | A get image that waits for its full deadline after shutdown. |
| `Controller.DestroyWithPendingRequest` | 5 | `stream_start` waits at a gate. A `feed_open` waits. The test destroys the controller and opens the gate after `status().state` is `kShutDown`. The `feed_open` returns `kFeedClosed`. No error under AddressSanitizer. | A destructor that frees request state that a waiting caller still uses. |
| `Controller.FeedOutlivesController` | 5 | Destroy the controller, then close the `Feed`. No error under AddressSanitizer. | A lease release that posts to a freed worker queue. |
| `Controller.FeedDestroyDuringShutdown` | 5 | One thread destroys a `Feed` while another runs `shutdown()`, 1000 times. No error under ThreadSanitizer and AddressSanitizer. | A worker close path that uses a subscription after the `Feed` destroyed it. `Feed` holds `std::shared_ptr<FrameSubscription>` and `LeaseLink` holds `std::weak_ptr<FrameSubscription>`, so shutdown step 2 locks a temporary strong pointer or sees an expired pointer. |
| `Controller.FeedMoveAssignIntoLive` | 5 | Open feed A and close it. Open feed B, which is live. Run `B = std::move(A)`. Lease count 0. The log shows a second `stream_stop`. Then run `shutdown()`. No error under AddressSanitizer. | A move assignment that replaces a live subscription with no close, so the old link keeps a freed pointer. |
| `Controller.FeedCloseThenDestroy` | 6 | Use a local 5 Hz `Rig` (with fake `AcquisitionFrameRate` set to 5.0 before `start`, giving a 1000 ms silence threshold above the 300 ms wait and no corrective write). A feed is open, and a warm `get_image` waits. Call `close()` on the feed, then destroy it. Lease count 1. No `stream_stop` in 300 ms. Inject a frame. The `get_image` returns it. Then the lease count is 0, and `stream_stop` runs. | A second release from the destructor that removes the get image lease and stops its stream. One release for each link. |

`Controller.InitFailureWithShutdown` steps:

1. Make `exited` false and a gate.
2. `init` arms a `WorkerExitMark` with 100 ms. It waits for the gate with a 1 s limit and then returns a gateway error.
3. Thread A calls `start(init)`.
4. Thread B calls `shutdown()`. Wait until `status().state` is `kShutDown`, with a 1 s limit.
5. Open the gate.
6. When `start` on A returns, check that the result is the init error and `exited` is true.
7. After `start` returns, thread C calls `shutdown()`. When it returns, check that `exited` is true.
8. When `shutdown()` on B returns, check that `exited` is true.
9. Check that A, B, and C end within 2 s.
10. Run the test 20 times under ThreadSanitizer. No sanitizer report, and no `std::system_error`.

Step 4 makes B the join owner. B sets `kStopping` and moves the thread object out in one locked section, so `kShutDown` shows that B holds the object. A `start` that set `kStopped` at step 6 would return while B still joined. The mark sleeps 100 ms, so step 6 would read `exited` as false, and C would also return at once.

`Controller.ShutdownFromInitWithWaiter` steps:

1. Make `exited` false. Call `delay(stream_stop, 100 ms)` on the fake gateway.
2. `init` arms a `WorkerExitMark` with 20 ms. It calls `shutdown()`, which returns at once, and then returns success.
3. Thread A calls `start(init)`.
4. Wait until `calls()` holds `stream_stop`, with a 1 s limit. The worker now runs the shutdown steps, because a new controller has no confirmed stop.
5. Thread B calls `shutdown()`.
6. When `start` on A returns, check that the result is `kFeedClosed` and `exited` is true.
7. Check that `shutdown()` on B returns within 1000 ms, with `exited` true.
8. Run the test 20 times under ThreadSanitizer. No sanitizer report.

Either A or B can own the join, and both orders must pass. In most runs, A owns it, because A wakes when `init` returns, before the worker reaches `stream_stop`. A `start` that then set no `kStopped` would leave B waiting with no end. At the step 7 limit, the test reports the failure and aborts, because the stuck thread cannot be joined. This test leaves the order to the scheduler. `ShutdownJoinedBeforeStartReads` forces the order in which B sets `kStopped` before `start` reads the init result.

`Controller.ShutdownJoinedBeforeStartReads` steps:

1. Make `exited` false, `hook_ran` false, `start_returned` false, and a gate.
2. Call `ControllerTestAccess::set_before_init_wait` with a hook. The hook sets `hook_ran` and waits for the gate with a 2 s limit. At the limit, it records a test failure and returns.
3. `init` arms a `WorkerExitMark` with 20 ms and returns success.
4. Thread A calls `start(init)`. After `start` returns, A sets `start_returned`.
5. Wait until `hook_ran` is true, with a 1 s limit. A is now at `start` step 2 and holds no controller lock. The value is `kStarting`.
6. Thread B calls `shutdown()`.
7. When `shutdown()` on B returns, check that it returned within 1000 ms, that `exited` is true, and that `status().state` is `kShutDown`. Check that `start_returned` is false.
8. Open the gate.
9. Check that `start` on A returns `kFeedClosed` within 100 ms after the gate opens.
10. Check that the fake log holds one `stream_stop` and no `stream_start`. A later `feed_open` returns `kFeedClosed`. A second `start` returns `kFeedClosed`, and its `init` does not run.
11. Run the test 20 times under ThreadSanitizer. No sanitizer report, and no `std::system_error`.

Why the order is exact:

1. In step 6, B finds `kStarting`, because A cannot set `kRunning` while the hook holds it. B therefore sets `kStopping`, moves the thread object out, and joins (`shutdown()` step 3).
2. The worker records the success result before it exits. B returns only after its join returns and it sets `kStopped`. So at step 7, the init result is success and the value is `kStopped`.
3. After test step 8, A runs `start` step 3 and locks the control mutex. The init result is already recorded, so the wait ends at once. `start` reads the "Succeeded, `kStopped`" row.
4. Step 7 also proves that the worker and the join owner need nothing from `start`. B returns while A is held.

A `start` with no row for a successful `init` in `kStopped` fails step 9. A result other than `kFeedClosed` fails it, and success on a shut-down controller also fails it. If `start` does not return by the step 9 limit, the test reports the failure and aborts, because the stuck thread cannot be joined.

`[A]` The four lifecycle overlap tests run 20 times in sanitizer builds and at a reduced count (for example 2 or 3) in plain builds. With the short deadline in `FeedOpenDeadline` and gate-based synchronization, the step 5 to step 7 controller suite finishes in about 21 s in plain builds. That leaves headroom under the step 7 exit gate of less than 30 s. The gate applies to the plain main run and the 5 plain repeat runs. The report records sanitizer runtimes for information only. A separate ROS-free target `test_acquisition_controller_stress` adds concurrency, regression, and fixed-seed chaos checks under ThreadSanitizer (`detect_deadlocks=1`) and AddressSanitizer, targeting under 20 s in plain builds.

### Tier 2: adapter with ROS, no driver

`vimbax_frame_source_test.cpp` makes a node and a `SingleThreadedExecutor` on a test namespace, for example `/acq_test_<pid>`. A test publisher uses RELIABLE, KEEP_LAST 10, VOLATILE, like the driver (`driver:vimbax_camera/src/vimbax_camera_node.cpp:354-357`). No camera and no driver are needed.

| Test | Checks | Guards against |
|---|---|---|
| `Adapter.TopicName` | Namespace `"/acq_test/"` gives the topic `/acq_test/image_raw` | A double slash or a wrong leaf in the topic name. |
| `Adapter.EmptyNamespace` | Namespace `""` returns `kSourceCreateFailed` | A subscription on a bare `image_raw` topic. |
| `Adapter.QosMatches` | `matched_publishers()` reaches 1 within 2 s with the RELIABLE publisher | A reader QoS that does not match the driver publisher. |
| `Adapter.QosIsBestEffort` | The graph shows the reader with BEST_EFFORT, KEEP_LAST 2 | A default RELIABLE reader, which can block the driver in `publish` (T9). |
| `Adapter.Conversion` | A 4 x 2 `mono8` message with a host stamp. The frame has the same width, height, step, encoding, `is_bigendian`, `tf_frame`, stamp in ns, and bytes. | A field that the conversion drops or mis-scales. |
| `Adapter.SequenceAcrossDiscards` | One message before `open_admission`, two after. Sequences 1, 2, 3. Admitted frames carry 2 and 3. | A sequence that skips discarded messages. |
| `Adapter.StampBasis` | A message with stamp 12673 s. `discarded_stamp_basis` is 1. | A camera-clock stamp admitted as a host stamp. |
| `Adapter.NoPixelCopy` | A node with intra-process communication on. The test fills a `std::unique_ptr<Image>` and records `msg->data.data()`. It publishes the pointer. `frame.pixels().data()` equals the recorded address, and the span size equals `data.size()`. | A pixel copy in the adapter. The test guards the shared-owner rule. |
| `Adapter.TransportLostPresent` | With Cyclone DDS, `transport_lost` has a value | A missing RMW event registration that leaves the counter empty. |

1. `[F]` With intra-process communication, rclcpp moves a published `unique_ptr` into one `shared_ptr` when no subscription needs ownership. It gives that pointer to each const subscription with no copy (`ros:ros2/rclcpp/rclcpp/include/rclcpp/experimental/intra_process_manager.hpp:243-248`). The adapter callback takes `std::shared_ptr<const Image>`. So the received buffer is the published buffer, and the test can compare addresses.
2. `Adapter.NoPixelCopy` uses its own node. The other tests keep the DDS path.

### Tier 3: driver and camera, `camera_feed_probe`

`camera_feed_probe` is a temporary executable, like `camera_gateway_probe`. It is the phase 1 composition root. It loads `acquisition_profile.yaml` and takes the parameter `mode`.

| Mode | Steps | Pass condition | Reference or failure it catches |
|---|---|---|---|
| `bringup` | Part B of the bring-up rig check, after part A | All nine steps pass | Fails on `use_ros_time` false, no `settings_file`, and a camera-clock stamp |
| `feed` | Open a feed for 30 s at the profile. Record the rate, the counters, `callback_ns_max`, `callback_ns_total / frames_received`, and the match time. | 29 to 31 Hz. `discarded_*` all 0. `transport_lost` 0. `queue_evictions` less than 1 % of `frames_delivered`. | Reference: a CLI reader measured 30.010 Hz at this profile (see "Measured camera behavior") |
| `load` | Same as `feed` with `profile.acquisition_frame_rate:=69.71556` for 30 s, then 10 s at 30 Hz | 69 to 70.5 Hz. The camera ends at the 30 Hz profile. | Reference: 69.721 Hz measured in free run |
| `rtt` | 50 `feature_enum_get PixelFormat` calls while stopped, then 50 while streaming at 69.7 Hz. Report the median and the 95th percentile. | Report only. If the streaming median is more than 5 ms above the stopped median, the image subscription moves to a second node (step 9a). | Not measured before |
| `get_image` | 10 cold calls 2 s apart, then 10 warm calls with a feed open | Each returns a frame. Each `receive_seq` is above the value at the request. Cold times under 2 s. Warm times under 67 ms, two frame periods at 30 Hz. | Not possible with the gateway alone |
| `stamps` | Needs the driver with `use_ros_time:=false`. No controller. See "Stamp run" | Report only. The two stamp conditions, or "inconclusive" | Not measured before. Informs L1. |
| `wedge` | The probe part of the tier 4 wedge check. The probe keeps one controller alive across a driver restart | See tier 4 | Not possible with the gateway alone |

1. The probe prints the RMW name and the two `rmem` values (see "Host check").
2. The probe restores the 30 Hz profile at the end of each mode that changes it.
3. The match time starts when `VimbaXFrameSource::create` returns. It ends at the first 10 ms poll with `matched_publishers() >= 1`. The limit is 5 s. This is the T12 value. The match wait inside the start sequence is also logged, and it is near 0 on a warm system.
4. The callback time comes from `callback_ns_max` and `callback_ns_total` in `FrameSourceStats`. The interval runs from the first `steady_now()` read after sequence assignment to the read after the deferred releases.

Stamp run, `mode:=stamps`:

1. The probe makes a raw subscription with `rclcpp::MessageInfo`, RELIABLE, KEEP_LAST 10. It waits for `get_publisher_count() >= 1` for at most 1000 ms before it starts the stream. With no match, it stops and reports.
2. The gateway starts the stream at 30 Hz for 30 s and stops it. Then it starts it at 69.7 Hz for 30 s and stops it. The probe records each message from the `stream_start` request until 1 s after the `stream_stop` reply.
3. For each message, the probe records the device stamp from `header.stamp` and the `source_timestamp` from `MessageInfo`.
4. The operator writes the driver console output to a file over the same time. Each line has a `CLOCK_REALTIME` time from `rcutils_system_time_now` (`ros:ros2/rcutils/src/logging.c:89`, `:1205`).

Facts for the gap rules:

1. `[F]` The driver logs `N frames missing` in the frame callback of the frame after the gap, before it publishes that frame (`driver:vimbax_camera/src/vimbax_camera_node.cpp:1595-1603`, `:1631`).
2. `[F]` The callback runs on the one frame processing thread of the stream (`driver:vimbax_camera/src/vimbax_camera.cpp:458-510`). So the line for frame b comes after the publish of the frame before it.
3. `[F]` `stream_stop` clears the last frame id (`driver:vimbax_camera/src/vimbax_camera_node.cpp:1659`). A gap line can therefore not span the two runs.
4. `[A]` The DDS `source_timestamp` is `CLOCK_REALTIME` at the write, on the same host as the log time. If the probe sees `source_timestamp` values that are not near the log times, the run is inconclusive.

Gap rules, after the run. Apply them to each rate on its own:

1. The interval I runs from the `source_timestamp` of the first message to the `source_timestamp` of the last message that the probe received in that run.
2. A stamp pair is two messages that the probe received one after the other in that run. Each pair (a, b) has the pair interval from `a.source_timestamp` to `b.source_timestamp`. Pair intervals touch only at their end points.
3. A device gap is a pair whose device stamp delta is more than 1.5 nominal periods. Its size is the delta divided by the period, rounded, minus 1.
4. A driver gap line counts for the run if its log time is in I.
5. A line belongs to the pair whose interval holds its log time. So each line belongs to at most one pair.
6. A pair with one line and a device gap of the same size is a matched driver gap.
7. A pair with a device gap and no line is a reader gap, a loss between publish and this reader.
8. A pair with one line and no device gap is a miss of the device stamp counter.
9. Each of these is ambiguous: a line whose time equals a shared end point, a pair with more than one line, a pair with a line and a device gap of another size, and a gap line logged during the run but outside I.

Result rules. They define the two stamp conditions that L1 uses:

1. Condition 1: the 30 Hz run has no device gap and no driver gap, and the delta spread stays within 0.5 period. An ambiguous item makes it inconclusive.
2. Condition 2: in the 69.7 Hz run, each driver gap line in I is a matched driver gap, and no reader gap occurs.
3. If the 69.7 Hz run has no driver gap, condition 2 is inconclusive. It does not pass.
4. If a reader gap or an ambiguous item occurs, condition 2 is inconclusive, because each can hide a driver gap.

`[Q]` The 69.7 Hz run may give no driver gap. The tier 4 outside reader runs at the same time to add load. If no gap occurs in two runs, the report states "inconclusive", and L1 stays open.

### Tier 4: short hardware checks

Each check takes less than 5 minutes. An operator runs them in the order of the table. The driver uses the default launch arguments, so host stamps are on, except in the stamp check.

| Order | Check | Steps | Pass condition | Failure it catches |
|---|---|---|---|---|
| 1 | Unplug | 1. Start `camera_feed_probe` with `mode:=feed` and 120 s. 2. After 20 s, pull the PoE cable for 10 s. 3. Plug it in. | `status()` goes to `kOutage` within 400 ms of the last frame. After the reconnect, frames arrive with epoch 2. The feed stays open. | The driver restarts the stream after a reopen and ignores the result. With no controller, nothing reports the outage. |
| 2 | Settings load | 1. Start the driver with `settings_file:=/nonexistent.xml`, with the console output in a file. 2. Run the bring-up init wait on that file. 3. Change `ExposureTime` with the CLI. 4. Run `mode:=feed`. | The init wait ends with status 0. After it, `grep -F 'Loading settings from file' <file>` prints one line. The controller stops, corrects `ExposureTime`, and streams at 30 Hz | The driver only logs a failed load (`driver:vimbax_camera/src/vimbax_camera_node.cpp:394-399`), so the controller readback must correct the profile. |
| 3 | Outside reader and stamp run | 1. Relaunch the driver with `use_ros_time:=false`, with the console output in a file. 2. Start the outside reader. 3. Run `mode:=stamps`. 4. Stop the outside reader. | Report the stamp results with the gap rules, the driver gap lines, and the outside reader loss lines | Not measured before. Tests T9 and the stamp conditions of L1. |
| 4 | Host stamps back | 1. Stop the driver. 2. Launch it with the default arguments. 3. Run `ros2 param get /vimbax_camera/vimbax_camera use_ros_time`. | It prints `True` | Without this step, a later feed discards each frame for stamp basis |
| 5 | Wedge | See the steps below | See the steps below | The driver stays wedged, and each start returns -15 |

The outside reader is a separate RELIABLE reader process:

```sh
ros2 topic echo --qos-reliability reliable --qos-depth 10 \
  --field header.stamp /vimbax_camera/image_raw > outside_reader.log
```

1. `[F]` Jazzy `ros2 topic hz` has only `--window`, `--filter`, and `--wall-time`, and no QoS option (`ros:ros2/ros2cli/ros2topic/ros2topic/verb/hz.py:64-83`). `ros2 topic echo` takes `--qos-reliability` and `--qos-depth` (`ros:ros2/ros2cli/ros2topic/ros2topic/verb/echo.py:60`, `ros:ros2/ros2cli/ros2topic/ros2topic/api/__init__.py:223-256`).
2. `ros2 topic echo` deserializes each full 1337472-byte message in Python before it prints the field. It is therefore a slow RELIABLE reader, which is the T9 case.
3. The outside reader prints a line when it sees lost messages, unless `--no-lost-messages` is set (`ros:ros2/ros2cli/ros2topic/ros2topic/verb/echo.py:94-95`).

Check 2 also proves that the console capture shows the failed-load line. The bring-up part A uses the same capture, the same init wait, and the same `grep`.

Wedge check steps. The scripted gateway tests in tier 1 check the recovery logic (`WedgeOnStartTimeout`, `WedgeCleared`, `WedgePollErrorKeepsWedge`, `WedgeConfirmMinus3`). This check proves only what the fake cannot: the real driver wedge, and the detection of a real driver restart by one live controller.

1. Make sure that the driver runs with host stamps, after check 4.
2. With the CLI and the stream stopped, write `PixelFormat` `Mono10`.
3. Call `stream_start` with the CLI. It returns -18 and leaves `kStarting` (see "Measured camera behavior", format refusal).
4. With the CLI, write `PixelFormat` `Mono8`. Read it back.
5. If the read in step 4 is not `Mono8`, stop the check. Record that the rig cannot restore the format while wedged. The tier 1 tests then cover wedge recovery.
6. Start `camera_feed_probe` with `mode:=wedge`. It calls `feed_open` every 2 s and prints `status()` every 1 s.
7. Wait until the probe prints `kWedged`.
8. Restart the driver process with the default arguments. Do not stop the probe.
9. Wait until the probe prints a successful `feed_open`. The probe then reads the feed for 10 s and exits.

Pass condition:

1. The first `feed_open` returns `kStreamWedged`. The log shows readback, match, `open_admission`, `stream_start` with -15, and a reconciliation stop with -15.
2. After step 8, the same controller leaves `kWedged` after one confirmation stop.
3. The next `feed_open` succeeds at Mono8. The feed gives 29 to 31 Hz for 10 s, with an epoch above the epoch before the wedge.

Notes on the wedge check:

1. `[F]` The format refusal returns before `CaptureStart`, so the camera does not acquire (`driver:vimbax_camera/src/vimbax_camera.cpp:427-431`, `:484`). The driver feature setter does not check the stream state (`driver:vimbax_camera/src/vimbax_camera.cpp:964-976`). `[A]` The camera therefore accepts the `PixelFormat` write in step 4. Step 5 handles the case where it does not.
2. Step 4 makes the controller readback match. Without it, the controller would correct Mono10 by a write and hide the order of the wedge path.
3. The wedge check leaves the driver wedged until step 8. It runs last.

### Coverage by design rule

| Design rule | Tier 1 | Tier 2 | Tier 3 | Tier 4 |
|---|---|---|---|---|
| One node and executor | | | `rtt` | |
| Subscriber QoS | | `QosIsBestEffort` | `load` | Outside reader |
| Queue capacity and several consumers | `DropOldest`, `Busy` | | | |
| Frame identity and get image freshness | `SequenceFromOne`, `InFlightPushAfterLink`, `WarmFreshness`, `InFlightFrameSkipped` | `SequenceAcrossDiscards` | `get_image` | |
| Loss reporting and timestamp source | `StampBasisDiscards` | `StampBasis` | `bringup`, `stamps` | Stamp run, host stamps back |
| Pixel interpretation | `EpochAndBits`, `FormatCorrectionBits`, `ConsumerDuringFailingStart` | | | |
| Feed start | `ColdFeedOrder`, `MatchTimeout`, `ExpiredDuringMatch` | `QosMatches` | `feed` | |
| Configuration | `CorrectiveWriteOrder`, `WriteNeedsConfirmedStop`, `WriteErrorReadbackDecides`, `ProfileMismatch` | | `bringup` | Settings load |
| Start and stop failure | `Wedge*`, `StartFail*`, `FirstErrorMinus15`, `NoUserStopFails`, `ConsumerDuringFailingStart` | | `wedge` | Wedge |
| Outage | `SilenceToOutage`, `RequestDuringOutage`, `Reconnect*`, `Stall`, `FaultedRetry` | | | Unplug |
| Deadlines | `DeadlinePassed`, `ExpiredInQueue`, `ExpiredDuringReadback`, `ExpiredDuringMatch`, `ExpiredBeforeStart`, `FrameAfterDeadlineRejected`, `FeedOpenDeadline`, `StopOutsideDeadline` | | `get_image` | |
| Subscription ownership, lifecycle, and shutdown | `Shutdown`, `ShutdownWakesGetImage`, `ShutdownBeforeStart`, `StartShutdownOverlap`, `InitFailureWithShutdown`, `ShutdownFromInitWithWaiter`, `ShutdownJoinedBeforeStartReads`, `DestroyWithPendingRequest`, `FeedOutlivesController`, `FeedDestroyDuringShutdown`, `FeedMoveAssignIntoLive`, `FeedCloseThenDestroy`, `InitFailure` | | | |
| Bring-up files | | `test_camera_config.py` | `bringup` | Settings load |

## 12. Proposed source tree

All files stay in the two existing packages, `venimapping_camera` and `venimapping_bringup`. `[F]` `venimapping_camera` installs each header under `include/` and no header under `src/` (`src/venimapping_camera/CMakeLists.txt:170`). Private headers therefore go under `src/frame_support/` and `src/acquisition_support/`, like the existing `src/gateway_support/`.

### Tree

`new` marks a new file. `mod` marks a changed file. The number is the implementation step in section 13.

```text
src/
├── venimapping_bringup/
│   ├── CMakeLists.txt                          mod 1   pytest test under BUILD_TESTING
│   ├── package.xml                             mod 1   test_depend ament_cmake_pytest, python3-yaml
│   ├── config/
│   │   ├── camera.yaml                         mod 1   buffer_count, use_ros_time, use_sim_time, plugin filter
│   │   ├── camera_settings.xml                 new 1   phase 1 camera profile, loaded on each open
│   │   └── acquisition_profile.yaml            new 1   values that the controller reads back
│   ├── launch/
│   │   └── camera.launch.py                    mod 1   use_ros_time and settings_file arguments
│   └── test/
│       └── test_camera_config.py               new 1   configuration test without a camera
└── venimapping_camera/
    ├── CMakeLists.txt                          mod 2-8
    ├── package.xml                             mod 4   depend sensor_msgs
    ├── include/venimapping_camera/
    │   ├── types/error.hpp                     mod 2   kAcquisition, from_acquisition
    │   ├── types/acquisition_error.hpp         new 2   AcquisitionCode 1 to 11
    │   ├── image_frame.hpp                     new 3   ImageFrameFields, ImageFrame, friend FrameFanout, private stage
    │   ├── frame_source.hpp                    new 3   FrameSource, FrameSubscription, stats with callback duration
    │   ├── vimbax_frame_source.hpp             new 4   VimbaXFrameSource
    │   └── acquisition_controller.hpp          new 5-7 AcquisitionController, Feed, options, status, test seam friend
    ├── src/
    │   ├── image_frame.cpp                     new 3   layout check, shared frame block
    │   ├── frame_support/
    │   │   ├── frame_fanout.hpp                new 3   FrameFanoutClock, FrameFanout, shared state, queue block
    │   │   └── frame_fanout.cpp                new 3   queues, admission, counters, deferred releases
    │   ├── vimbax_frame_source.cpp             new 4   clock and FrameFanout by value, subscription, conversion
    │   ├── acquisition_controller.cpp          new 5-7 public facade, validation, Feed, ControllerTestAccess, thin Impl
    │   └── acquisition_support/
    │       ├── control_block.hpp               new 5   lifecycle state machine, worker join, request queue, status mirror
    │       ├── control_block.cpp               new 5   lifecycle transitions, stop wait, queue and status operations
    │       ├── stream_session.hpp              new 5-7 worker-only stream engine declaration
    │       ├── stream_session_helpers.hpp      new 7   shared internal steady-clock and error helpers for StreamSession TUs
    │       ├── stream_session.cpp              new 5-7 worker loop, request dispatch, leases, state, shutdown steps
    │       ├── stream_start.cpp                new 7   StreamSession start sequence, profile sync, match wait, admission
    │       ├── stream_recovery.cpp             new 7   StreamSession silence, stall, poll, reconnect, wedge, reconciliation
    │       ├── lease_link.hpp                  new 5-6 RequestState with R cutoff and lock-free LeaseLink with weak_ptr
    │       ├── lease_link.cpp                  new 5-6 RequestState wait/deliver/complete and LeaseLink release
    │       ├── controller_test_access.hpp      new 5   private test seam: set_before_init_wait and queued_requests
    │       ├── profile_readback.hpp            new 5   readback, comparison, corrective writes
    │       ├── profile_readback.cpp            new 5   eight readback calls, five write groups
    │       └── stream_formats.hpp              new 5   Mono8 and Mono12 with significant_bits
    ├── probes/
    │   └── camera_feed_probe.cpp               new 8   temporary composition root and rig modes
    └── test/
        ├── fakes/
        │   ├── test_clock.hpp, .cpp            new 3   TestClock with manual realtime and a hold point
        │   ├── fake_frame_source.hpp, .cpp     new 5   FakeFrameSource over FrameFanout
        │   └── fake_camera_gateway.hpp, .cpp   new 5   scripted CameraGateway with call log and thread-binding check
        ├── installed_consumer/
        │   ├── CMakeLists.txt                  new 5   separate project, links the installed acquisition target
        │   └── main.cpp                        new 5   calls AcquisitionController::create with stubs
        ├── acquisition_error_test.cpp          new 2
        ├── image_frame_test.cpp                new 3
        ├── frame_fanout_test.cpp               new 3
        ├── vimbax_frame_source_test.cpp        new 4
        ├── controller_test_support.hpp, .cpp   new 5-7 Rig, Gate, LimitedThread, WorkerExitMark, log helpers
        ├── controller_start_sequence_test.cpp  new 5   start sequence and profile cases
        ├── controller_leases_deadlines_test.cpp new 5-7 lease, get_image, and deadline cases
        ├── controller_recovery_test.cpp        new 5,7 failure recovery, silence, outage, and wedge cases
        ├── controller_lifecycle_test.cpp       new 5-7 lifecycle, shutdown, and Feed ownership cases
        └── acquisition_controller_stress_test.cpp new 5-7 separate stress, regression, and chaos target
```

### Files

Paths in `venimapping_camera` are relative to `src/venimapping_camera/`. The bring-up files are in the tree above and in section 10.

| File | Change | Step | Purpose |
|---|---|---|---|
| `include/venimapping_camera/image_frame.hpp` | New | 3 | `ImageFrameFields`, `ImageFrame::create`, read-only accessors, the `FrameFanout` friend, and the private `stage` factory |
| `include/venimapping_camera/frame_source.hpp` | New | 3 | The ROS-free source and subscription ports, queue options, epoch result, and stats types with both callback duration fields |
| `src/image_frame.cpp` | New | 3 | Layout validation and the shared frame block that keeps the type-erased pixel owner |
| `src/frame_support/frame_fanout.hpp` | New | 3 | `FrameFanoutClock` and `FrameFanout` in `venimapping::camera::frame_support`. The shared state and queue block of concrete subscriptions |
| `src/frame_support/frame_fanout.cpp` | New | 3 | Bounded queues, pull and close, admission checks, and counters. Storage and list nodes before the lock. Frame holders and detached nodes released after the unlock |
| `include/venimapping_camera/vimbax_frame_source.hpp` | New | 4 | The pinned VimbaX adapter type and its factory over a caller-owned node |
| `src/vimbax_frame_source.cpp` | New | 4 | The production clock and `FrameFanout` by value in a private block. Empty namespace rejected. Image conversion, publisher matches, and RMW loss events |
| `package.xml` | Change | 4 | Add `sensor_msgs` |
| `include/venimapping_camera/types/error.hpp` | Change | 2 | `ErrorDomain::kAcquisition = 2` and `Error::from_acquisition` |
| `include/venimapping_camera/types/acquisition_error.hpp` | New | 2 | `AcquisitionCode` 1 to 11, `acquisition_error`, `is_acquisition`, `to_string` |
| `include/venimapping_camera/acquisition_controller.hpp` | New | 5, 6, 7 | `AcquisitionProfile`, `ControllerOptions`, `FeedOptions` with `deadline`, `GetImageOptions`, `StreamState` with `kFaulted`, `ControllerStatus` with `last_reconciliation`, `Feed` with `shared_ptr<FrameSubscription>` and `StreamSession` friend, and `AcquisitionController` with its friend `detail::ControllerTestAccess`. Step 7 makes a comment-only edit on `ControllerOptions::linger` |
| `src/acquisition_controller.cpp` | New | 5, 6, 7 | Option validation, `AcquisitionController` public methods, `Feed` methods and move rules, `ControllerTestAccess` definitions, and thin `Impl` owning `ControlBlock` and `StreamSession`. Step 6 adds the `get_image` caller take loop here. Step 7 accepts `linger >= 0 ms`, rejects negative linger, and passes `options.linger` to `StreamSession` |
| `src/acquisition_support/control_block.hpp`, `.cpp` | New | 5 | Private. `ControlBlock`: lifecycle 5-state machine, join owner and `kStopped` transition, stop wait, `start` table, request queue with stop request, and `ControllerStatus` mirror |
| `src/acquisition_support/stream_session.hpp`, `.cpp` | New | 5, 6, 7 | Private. Worker-only stream engine (no mutexes): declaration, worker loop, request dispatch, lease set, state transitions, and shutdown steps |
| `src/acquisition_support/stream_session_helpers.hpp` | New | 7 | Private. Shared internal steady-clock and error helpers (`SteadyClock`, `kDriverCameraNotFound`, `camera_not_found`, `clamped_after`) for the `StreamSession` translation units |
| `src/acquisition_support/stream_start.cpp` | New | 7 | Private. `StreamSession` start sequence, profile sync and correction, match wait, and `open_and_start` |
| `src/acquisition_support/stream_recovery.cpp` | New | 7 | Private. `StreamSession` silence, stall cycle, outage poll, reconnect, wedge confirmation, no-user stop, and reconciliation recovery |
| `src/acquisition_support/lease_link.hpp`, `.cpp` | New | 5, 6 | Private. `RequestState` with its outcome mutex, deadline helpers, and step 6 `R` cutoff. Lock-free `LeaseLink` with `weak_ptr<FrameSubscription>`, atomic `released` flag, and shared `ControlBlock` pointer |
| `src/acquisition_support/controller_test_access.hpp` | New | 5 | Private test seam. `ControllerTestAccess::set_before_init_wait` and `ControllerTestAccess::queued_requests` |
| `src/acquisition_support/profile_readback.hpp`, `.cpp` | New | 5 | Readback, comparison, and corrective writes in the order of section 8, each with `FeatureModule::kRemoteDevice` and a check callback before each call |
| `src/acquisition_support/stream_formats.hpp` | New | 5 | Driver gate formats that this camera offers, `Mono8` and `Mono12`, and their `significant_bits` |
| `probes/camera_feed_probe.cpp` | New | 8 | Temporary. The phase 1 composition root and the rig check modes, also `wedge` |
| `test/fakes/test_clock.hpp`, `.cpp` | New | 3 | `TestClock`: real steady time, manual realtime, and a hold point in `steady_now()` |
| `test/fakes/fake_frame_source.hpp`, `.cpp` | New | 5 | `FakeFrameSource` over `FrameFanout`, with `inject`, `set_matched_publishers`, `subscriptions_opened`, `subscription_stats`, the take hooks, and `on_open_admission`. A subscription decorator keeps stats, counts and holds `take` calls, and records the taken sequences |
| `test/fakes/fake_camera_gateway.hpp`, `.cpp` | New | 5 | Feature map, per-selector `TriggerMode`, four stream states, the module check, `bind_to_current_thread` worker check, locks during a stream, `ScriptedResult::ok`, `on_stream_start`, `on_stream_stop`, and a call log that adds each entry when the call starts |
| `test/acquisition_error_test.cpp` | New | 2 | Fixed code numbers and the factory |
| `test/image_frame_test.cpp` | New | 3 | Layout checks, shared ownership, lifetime |
| `test/frame_fanout_test.cpp` | New | 3 | Sequence, admission, epoch, queue, close, hold, duration, and thread rules |
| `test/vimbax_frame_source_test.cpp` | New | 4 | Adapter over a RELIABLE test publisher, with no driver. One intra-process case for the pixel address |
| `test/controller_test_support.hpp`, `.cpp` | New | 5, 6, 7 | Shared controller test support: `Rig`, `Gate`, `LimitedThread`, `WorkerExitMark`, and log and timing helpers |
| `test/controller_start_sequence_test.cpp` | New | 5 | Start sequence and configuration cases of `test_acquisition_controller` |
| `test/controller_leases_deadlines_test.cpp` | New | 5, 6, 7 | Lease, `get_image`, and deadline cases of `test_acquisition_controller`. Step 7 adjusts `FrameAfterDeadlineRejected` and `ExpiredInQueue` for the live silence threshold |
| `test/controller_recovery_test.cpp` | New | 5, 7 | Failure recovery, silence, outage, reconnect, stall, and wedge cases of `test_acquisition_controller` |
| `test/controller_lifecycle_test.cpp` | New | 5, 6, 7 | Lifecycle, shutdown, and `Feed` ownership cases of `test_acquisition_controller`. Step 7 adjusts `FeedCloseThenDestroy` for the live silence threshold |
| `test/acquisition_controller_stress_test.cpp` | New | 5, 6, 7 | Separate ROS-free target `test_acquisition_controller_stress`: concurrency, regression, uncovered-path, and fixed-seed chaos cases. Step 6 adds `get_image` to `RandomizedChaos` and `GetImageShutdownDestroyRace`. Step 7 updates `OptionValidation` and `RandomizedChaos` and adds `SilenceThresholdScaling` and `RecoveryLingerShutdownRace` |
| `test/installed_consumer/CMakeLists.txt`, `main.cpp` | New | 5 | A separate project that finds the installed package and links `venimapping_camera::venimapping_camera_acquisition` |
| `CMakeLists.txt` | Change | 2 to 8 | See "CMake layout". Step 6 removes the fixed count from the controller test comment. Step 7 quality prep adds `src/acquisition_support/stream_start.cpp` and `src/acquisition_support/stream_recovery.cpp` to `venimapping_camera_acquisition` |

The init wait of the bring-up rig check is one shell command in section 10. It adds no file.

### CMake layout

`[F]` Today, one `install(TARGETS ...)` call installs and exports both libraries into `export_${PROJECT_NAME}`, and `ament_export_targets` exports that set (`src/venimapping_camera/CMakeLists.txt:172-176`, `src/venimapping_camera/CMakeLists.txt:180`). A target that no `install(TARGETS ... EXPORT ...)` call names is not in the installed package. The existing libraries sit in labeled blocks, for example `# --- venimapping_camera_vimbax_gateway ---` (`src/venimapping_camera/CMakeLists.txt:29-40`).

Rules for steps 2 to 8:

1. Each step adds one labeled block.
2. A library block has its own `install(TARGETS <target> EXPORT export_${PROJECT_NAME} ARCHIVE DESTINATION lib LIBRARY DESTINATION lib RUNTIME DESTINATION bin)` call. CMake accepts several calls with one export set.
3. A block adds its test targets inside its own `if(BUILD_TESTING)` lines. Step 2 adds `find_package(ament_cmake_gtest REQUIRED)` one time.
4. The shared `install(TARGETS ...)` call and the `ament_export_targets` line do not change.
5. Only step 4 edits `ament_export_dependencies`, to add `sensor_msgs`.
6. Steps 4 and 5 can merge in either order. The step that merges second rebases on the first. With rules 1 to 5, the only conflict is the insertion point of the two blocks.
7. `src/frame_support/` and `src/acquisition_support/` stay private. Test targets reach them through the package include path `src/`.

| Part of `CMakeLists.txt` | Step |
|---|---|
| `if(BUILD_TESTING)` lines, `find_package(ament_cmake_gtest)` once, test targets. `src/` on the private include path of `test_acquisition_controller` and `test_acquisition_controller_stress` | 2 to 5 |
| `venimapping_camera_frame_api` library over `venimapping_camera_gateway_api`, with its own install and export call | 3 |
| `find_package(sensor_msgs)`, `venimapping_camera_vimbax_frame_source` with `rclcpp` and `sensor_msgs` and its own install and export call, `ament_export_dependencies(sensor_msgs)` | 4 |
| `venimapping_camera_acquisition` library, links only the two ROS-free API targets, with its own install and export call | 5 |
| `camera_feed_probe` executable and its install line | 8 |

### Files that do not change

| File | Reason |
|---|---|
| `include/venimapping_camera/camera_gateway.hpp` | The gateway already has the stream and feature calls |
| `include/venimapping_camera/vimbax_camera_gateway.hpp`, `src/vimbax_camera_gateway.cpp` | Same reason. `bind_to_current_thread` reaches the worker through `WorkerInit` |
| `src/gateway_support/gateway_errors.hpp` | Gateway diagnostics stay private |
| `probes/camera_gateway_probe.cpp` | Stays as the gateway probe. It moved from `src/` to `probes/` after step 4 with no source change |
| `scripts/env.sh` | No project Cyclone DDS file in phase 1 |

## 13. Implementation sequence

The work lands in nine steps and one conditional step. Each step builds alone, passes its own exit check, and leaves no code that a later step must repair. The order puts the error codes first, because each later target returns them. It puts the ROS-free libraries before the adapter that depends on ROS.

Paths are relative to `src/venimapping_camera/` unless the row names `src/venimapping_bringup/`. Section 12 gives the CMake layout rules.

### Order and dependencies

| Step | Name | Needs step | Needs the rig |
|---|---|---|---|
| 1 | Bring-up parameters and files | none | Yes, for the settings file and the exit check |
| 2 | Acquisition error domain | none | No |
| 3 | Frame API | 2 | No |
| 4 | VimbaX frame source | 3 | No |
| 5 | Controller core and fakes | 3 | No |
| 6 | Get image | 5 | No |
| 7 | Silence, outage, and wedge recovery | 6 | No |
| 8 | Feed probe and rig checks | 1, 4, 7 | Yes |
| 9 | Hardware checks and the device stamp run | 8 | Yes |
| 9a | Conditional executor split | 8 | Yes |

1. Steps 1 and 2 can land in either order.
2. Step 4 and steps 5 to 7 can run in parallel after step 3. Both step 4 and step 5 edit `CMakeLists.txt`. The CMake layout rules join them.
3. `[F]` The gateway already has every call that the controller needs (`src/venimapping_camera/include/venimapping_camera/camera_gateway.hpp:35-110`). No step changes the gateway.
4. Each controller test runs first in the step that the step column in section 11 names. A test that calls `get_image` is never in the step 5 list, because step 6 adds `get_image`.

### Step 1. Bring-up parameters and files

Files:

- `src/venimapping_bringup/config/camera.yaml`
- `src/venimapping_bringup/config/camera_settings.xml`, new
- `src/venimapping_bringup/config/acquisition_profile.yaml`, new
- `src/venimapping_bringup/launch/camera.launch.py`
- `src/venimapping_bringup/CMakeLists.txt`
- `src/venimapping_bringup/package.xml`
- `src/venimapping_bringup/test/test_camera_config.py`, new

Work:

1. Make `camera_settings.xml` on the rig with the steps in section 10.
2. Add the parameters, the launch arguments, and the profile file.
3. Add the pytest test.

Exit check. The feed probe comes in step 8, so this check uses the CLI. It does the bring-up part A and the CLI form of part B.

1. `colcon build --packages-select venimapping_bringup` succeeds.
2. `colcon test --packages-select venimapping_bringup` passes.
3. On the rig, do part A of the bring-up rig check, steps 1 to 16. Each init wait ends with status 0 before the `grep` or the CLI step that follows it. After its init wait, the control launch log has the failed-load line. The pre-reopen readings meet section 10 part A step 11, including its exposure rounding rule. After the init wait on `driver_b.log`, `grep -F 'Loading settings from file' driver_a.log driver_b.log` prints nothing.
4. `ros2 param get /vimbax_camera/vimbax_camera use_ros_time` prints `True`.
5. `ros2 param get /vimbax_camera/vimbax_camera settings_file` prints the installed path of `camera_settings.xml`. The file exists at that path.
6. `ros2 param get /vimbax_camera/vimbax_camera image_raw.enable_pub_plugins` prints only `image_transport/raw`.
7. `ros2 topic info /vimbax_camera/image_raw` prints `Publisher count: 1`.
8. `ros2 topic list` shows no topic that starts with `/vimbax_camera/image_raw/`.
9. CLI reads of the seven profile values match `acquisition_profile.yaml`. Write `TriggerSelector` `FrameStart` before the `TriggerMode` read. After part A, a match proves that the file set `ExposureTime` and `AcquisitionFrameRate`.
10. `camera_gateway_probe` passes as before.

Exit checks 4 to 10 run on the driver from part A step 13, after its init wait.

`[F]` No project code reads image stamps today, so `use_ros_time: true` breaks nothing.

### Step 2. Acquisition error domain

Files:

- `include/venimapping_camera/types/error.hpp`
- `include/venimapping_camera/types/acquisition_error.hpp`, new
- `CMakeLists.txt`: an `if(BUILD_TESTING)` block with `find_package(ament_cmake_gtest REQUIRED)` and the target `test_acquisition_error`
- `test/acquisition_error_test.cpp`, new

Exit check:

1. `colcon build --packages-select venimapping_camera` succeeds with no new warning under `-Wall -Wextra -Wpedantic` (`src/venimapping_camera/CMakeLists.txt:14`).
2. `colcon test --packages-select venimapping_camera` runs `test_acquisition_error`, and it passes.
3. `camera_gateway_probe` builds with no source change.

The headers belong to the existing INTERFACE target, which the shared install call already exports.

### Step 3. Frame API

Files:

- `include/venimapping_camera/image_frame.hpp`, new
- `include/venimapping_camera/frame_source.hpp`, new
- `src/image_frame.cpp`, new
- `src/frame_support/frame_fanout.hpp`, `src/frame_support/frame_fanout.cpp`, new
- `CMakeLists.txt`: the block for `venimapping_camera_frame_api`, with its install and export call, and the targets `test_image_frame` and `test_frame_fanout`
- `test/fakes/test_clock.hpp`, `.cpp`, new
- `test/image_frame_test.cpp`, `test/frame_fanout_test.cpp`, new

Exit check:

1. The build succeeds without `sensor_msgs` in `package.xml`.
2. `test_image_frame` and `test_frame_fanout` pass. Section 11 lists their cases.
3. `git grep -n -E 'rclcpp|sensor_msgs' -- src/venimapping_camera/include/venimapping_camera/image_frame.hpp src/venimapping_camera/include/venimapping_camera/frame_source.hpp src/venimapping_camera/src/image_frame.cpp src/venimapping_camera/src/frame_support` prints nothing.
4. `test_frame_fanout` passes under ThreadSanitizer, with `-fsanitize=thread`.

`TestClock` lands here, because `test_frame_fanout` needs it. Step 5 uses it again.

### Step 4. VimbaX frame source

Files:

- `include/venimapping_camera/vimbax_frame_source.hpp`, new
- `src/vimbax_frame_source.cpp`, new
- `package.xml`: `<depend>sensor_msgs</depend>`
- `CMakeLists.txt`: `find_package(sensor_msgs REQUIRED)`, the block for `venimapping_camera_vimbax_frame_source` with its install and export call, `sensor_msgs` in `ament_export_dependencies`, and the target `test_vimbax_frame_source`
- `test/vimbax_frame_source_test.cpp`, new

Exit check:

1. `colcon test` passes on a host with no camera and no driver. The adapter test uses its own publisher.
2. `ros2 pkg xml venimapping_camera` lists `sensor_msgs`.

### Step 5. Controller core and fakes

Files:

- `include/venimapping_camera/acquisition_controller.hpp`, new: `AcquisitionProfile`, `ControllerOptions`, `FeedOptions` with `deadline`, `StreamState`, `ControllerStatus`, `Feed` with `shared_ptr<FrameSubscription>` and `StreamSession` friend, and `AcquisitionController` with its friend `detail::ControllerTestAccess`
- `src/acquisition_controller.cpp`, new: option validation, `AcquisitionController` public facade, `Feed` with its move rules, `ControllerTestAccess` definitions, and thin `Impl`
- `src/acquisition_support/control_block.hpp`, `.cpp`, new: the lifecycle value with its transition table, the join owner and its `kStopped` transition, the stop wait, the `start` table, the worker queue and stop request, and the status mirror
- `src/acquisition_support/stream_session.hpp`, `.cpp`, new: worker-only request handling, check points before each gateway call, lease set, `feed_open` start sequence helpers, failure recovery, and shutdown steps
- `src/acquisition_support/lease_link.hpp`, `.cpp`, new: `RequestState` and lock-free `LeaseLink`
- `src/acquisition_support/controller_test_access.hpp`, new: `set_before_init_wait` and `queued_requests`
- `src/acquisition_support/profile_readback.hpp`, `.cpp`, new
- `src/acquisition_support/stream_formats.hpp`, new
- `test/fakes/fake_frame_source.hpp`, `.cpp`, new, with the take hooks and `on_open_admission`
- `test/fakes/fake_camera_gateway.hpp`, `.cpp`, new, with a call log entry at the start of each call and `bind_to_current_thread`
- `test/controller_test_support.hpp`, `.cpp`, `test/controller_start_sequence_test.cpp`, `test/controller_leases_deadlines_test.cpp`, `test/controller_recovery_test.cpp`, `test/controller_lifecycle_test.cpp`, new, with `WorkerExitMark`
- `test/acquisition_controller_stress_test.cpp`, new: separate `test_acquisition_controller_stress` target
- `test/installed_consumer/CMakeLists.txt`, `main.cpp`, new
- `CMakeLists.txt`: the block for `venimapping_camera_acquisition`, which links only `venimapping_camera_gateway_api` and `venimapping_camera_frame_api`. The block has its own `install(TARGETS venimapping_camera_acquisition EXPORT export_${PROJECT_NAME} ...)` call and the targets `test_acquisition_controller` and `test_acquisition_controller_stress`

In this step, the header has no `get_image` and no `GetImageOptions`. Step 6 adds them. The worker tick does nothing until step 7. Later steps add declarations and change no existing signature.

`test/installed_consumer/` is a separate CMake project. It is not part of the package build. Its `CMakeLists.txt` calls `find_package(venimapping_camera REQUIRED)` and links `venimapping_camera::venimapping_camera_acquisition`. Its `main.cpp` calls `AcquisitionController::create` with a stub gateway and a stub source, so the link needs the library symbols.

`test_acquisition_controller` adds `src/` to its private include path, so it can include `acquisition_support/controller_test_access.hpp`. The installed consumer does not include that header. `[F]` The package installs only the headers under `include/` (`src/venimapping_camera/CMakeLists.txt:170`).

Exit check:

1. `test_acquisition_controller` passes these cases, each with `feed_open` only:
   1. Start sequence: `ColdFeedOrder`, `SelectorBeforeMode`, `RemoteDeviceModule`, `KeepsFramesBeforeReply`, `MatchTimeout`, `FormatRefusal`, `FormatCorrectionBits`, `WriteNeedsConfirmedStop`, `CorrectiveWriteOrder`, `WriteErrorReadbackDecides`, `ProfileMismatch`, and `FloatTolerance`.
   2. Leases and deadlines: `Busy` for feeds, `FeedOpenDeadline`, `ExpiredDuringReadback`, and `ExpiredBeforeStart`.
   3. Failure recovery: `StartFailReconciled`, `FirstErrorMinus15`, `WedgeOnStartTimeout`, and `WedgeOnStopFailure`.
   4. Lifecycle and ownership: `QueuedBeforeStart`, `InitFailure`, `ShutdownFromInit`, `ShutdownBeforeStart`, `StartShutdownOverlap`, `InitFailureWithShutdown`, `ShutdownFromInitWithWaiter`, `ShutdownJoinedBeforeStartReads`, `Shutdown`, `DestroyWithPendingRequest`, `FeedOutlivesController`, `FeedDestroyDuringShutdown`, and `FeedMoveAssignIntoLive`.
2. The acquisition target builds with no ROS include path. A configure-time check reads the `LINK_LIBRARIES` property of `venimapping_camera_acquisition` and fails on `rclcpp`.
3. The suite passes under ThreadSanitizer and AddressSanitizer.
4. After `colcon build`, source `install/setup.bash`. Then configure and build `test/installed_consumer` into a temporary build directory. The build links with no undefined symbol.

Check 4 fails if no `install(TARGETS ...)` call names the acquisition target, because `find_package` then gives no imported target and the configure step fails.

### Step 6. Get image

Files:

- `include/venimapping_camera/acquisition_controller.hpp`: `GetImageOptions` and `get_image`
- `src/acquisition_controller.cpp`: `get_image`, the caller-side take loop with `now >= deadline` before each `take` and at frame acceptance, and the skip of frames with `receive_seq <= R`
- `src/acquisition_support/stream_session.hpp`, `.cpp` and `lease_link.hpp`, `.cpp`: worker `kGetImage` attach, `R` cutoff on `RequestState`, and release of an undelivered `Feed`
- `test/controller_leases_deadlines_test.cpp` and `test/controller_lifecycle_test.cpp`: new design cases and the `get_image` check in `Busy`
- `test/controller_test_support.hpp`, `.cpp`: shared helpers for step 6 cases, if needed
- `test/acquisition_controller_stress_test.cpp`: `get_image` in `RandomizedChaos` and a repeated `get_image` shutdown/destroy race case
- `CMakeLists.txt`: remove the fixed count from the `"33 design cases"` comment only

The test fakes under `test/fakes/` stay read-only.

Exit check:

1. These cases pass: `LeaseCount`, `Busy` for get image, `WarmFreshness`, `InFlightFrameSkipped`, `FrameAfterDeadlineRejected`, `DeadlinePassed`, `ExpiredInQueue`, `ExpiredDuringMatch`, `StopOutsideDeadline`, `ShutdownWakesGetImage`, and `FeedCloseThenDestroy`.
2. All step 5 design cases and earlier suites still pass.
3. `test_acquisition_controller_stress` passes with `get_image` in `RandomizedChaos` and `ControllerStress.GetImageShutdownDestroyRace`.
4. Both `test_acquisition_controller` and `test_acquisition_controller_stress` pass 5x repeats, ThreadSanitizer, and AddressSanitizer.
5. `scripts/tidy.sh check` and `scripts/audit-includes.sh` pass with zero findings.

### Step 7. Silence, outage, and wedge recovery

Files:

- `include/venimapping_camera/acquisition_controller.hpp`: comment-only edit on `ControllerOptions::linger` (no non-comment diff)
- `src/acquisition_controller.cpp`: accept `options.linger >= 0 ms`, reject negative linger with `kInvalidArgument`, and pass `options.linger` to `StreamSession`
- `src/acquisition_support/stream_session.hpp`, `.cpp` (and optional sibling `src/acquisition_support/stream_recovery.cpp`): worker-only and mutex-free. Implements absolute deadlines for the 100 ms tick, 250 ms poll, linger expiry, and reconnect fallback. Adds the silence threshold, `kOutage`, `kConnectionUnknown`, `kStalled`, `kFaulted`, and new-request state rules. Also adds the reconnect path, wedge poll and confirmation stop, no-user stop, and linger with linger-silence handling
- `CMakeLists.txt`: add `src/acquisition_support/stream_recovery.cpp` to `add_library(venimapping_camera_acquisition ...)` only if you create that file. Otherwise leave it unchanged
- `test/controller_recovery_test.cpp`: the 16 new step 7 `Controller.*` cases
- `test/controller_leases_deadlines_test.cpp`: silence-threshold adjustments for `FrameAfterDeadlineRejected` and `ExpiredInQueue` only
- `test/controller_lifecycle_test.cpp`: silence-threshold adjustment for `FeedCloseThenDestroy` only
- `test/controller_test_support.hpp`, `.cpp`: shared helpers for step 7 cases, if needed
- `test/acquisition_controller_stress_test.cpp`: update `OptionValidation` (reject `-1 ms`, accept positive linger) and extend `RandomizedChaos` (linger on alternate rounds and `connection_status` faults). Add `ControllerStress.SilenceThresholdScaling` and `ControllerStress.RecoveryLingerShutdownRace`

The test fakes under `test/fakes/` stay read-only.

Exit check:

1. These 16 cases pass: `StartFailClearsQueue`, `ConsumerDuringFailingStart`, `NoUserStopFails`, `WedgeCleared`, `WedgePollErrorKeepsWedge`, `WedgeConfirmMinus3`, `SilenceToOutage`, `ConnectionUnknown`, `RequestDuringOutage`, `ReconnectNewEpoch`, `ReconnectProfileChanged`, `ReconnectNoRestart`, `Stall`, `FaultedRetry`, `NoUserStreamStopped`, and `Linger`.
2. All 43 step 5 and step 6 design cases and the 28 earlier cases still pass (59 exact `Controller.*` cases in `test_acquisition_controller`).
3. `test_acquisition_controller_stress` passes all 22 required `ControllerStress.*` cases, including updated `OptionValidation`, updated `RandomizedChaos`, `ControllerStress.SilenceThresholdScaling`, and `ControllerStress.RecoveryLingerShutdownRace`.
4. `test_acquisition_controller` runs in less than 30 s in the plain main `colcon test` run and in each of the 5 plain repeat runs. The report records sanitizer runtimes for information only.
5. Both `test_acquisition_controller` and `test_acquisition_controller_stress` pass 5x repeats, ThreadSanitizer, and AddressSanitizer.
6. `scripts/tidy.sh check` and `scripts/audit-includes.sh` pass with zero findings.

### Step 8. Feed probe and rig checks

Files:

- `probes/camera_feed_probe.cpp`, new: the phase 1 composition root, in the start and stop order of section 6, with the modes `bringup`, `feed`, `load`, `rtt`, `get_image`, `stamps`, and `wedge`
- `CMakeLists.txt`: the executable `camera_feed_probe`, marked temporary, and its install line, like `camera_gateway_probe` (`src/venimapping_camera/CMakeLists.txt:178`)

Exit check, on the rig, with the driver on the default launch arguments:

1. Do part A of the bring-up rig check, with each init wait. Then `mode:=bringup` passes all nine steps of part B.
2. `mode:=feed` gives 29 to 31 Hz with the counters in section 11.
3. `mode:=load` gives 69 to 70.5 Hz.
4. `mode:=get_image` passes the cold and warm limits.
5. `mode:=rtt` gives both medians and p95s. After independent review, record the measurements here with the callback and match times (T12). A streaming median more than 5 ms above the stopped median requires step 9a. Keep the single executor throughout step 8.

Implement all seven modes in this step. Run only the five above. Step 9 exercises `stamps` and `wedge` with an operator. Each mode that changes the profile restores 30 Hz. After the hardware stage, restore and verify the original rig baseline even if the stage failed or was interrupted. When rate control was disabled, restore that state and record the derived read-only rate.

### Step 9. Hardware checks and the device stamp run

Files: none. This document gets a results table.

Work, in this order:

1. Run the unplug check and the settings load check, with host stamps. The settings load check runs the init wait before its `grep`.
2. Relaunch the driver with `use_ros_time:=false`, with the console output in a file. Run the outside reader and `mode:=stamps` together, at 30 Hz and at 69.7 Hz.
3. Relaunch the driver with the default arguments. Make sure that `use_ros_time` reads `True`.
4. Run the wedge check last, with `mode:=wedge`.

Exit check:

1. The unplug, settings load, and wedge checks pass their conditions. If the rig cannot restore `Mono8` while wedged, the report says so, and the tier 1 wedge tests are the evidence.
2. The stamp results, with the gap rules, and the outside reader results are in this document as input to L1 and L7. An inconclusive or ambiguous result is recorded as inconclusive, with the item that caused it.

### Step 9a. Conditional executor split

Run this step only if the `rtt` streaming median is more than 5 ms above the stopped median.

Files:

- `probes/camera_feed_probe.cpp`: a second node and a second `SingleThreadedExecutor` thread. The probe passes the second node to `VimbaXFrameSource::create`.

Exit check:

1. `mode:=rtt` gives a streaming median within 5 ms of the stopped median.
2. Steps 8 and 9 checks pass again.

`[F]` The adapter takes the node as an argument and uses its default callback group. The split therefore changes only the composition root.

## 14. Deferred scope

Phase 1 leaves out the items below. Each has a trigger to start it and an engineering reason for the deferral.

| Item | Trigger to start it | Why it waits |
|---|---|---|
| Software trigger get image, `kTriggerNoFrame`, trigger association | Logan answers L4 with yes | R6 needs only a frame received after the request. A trigger needs `TriggerMode` `On`, which is read only during a stream, so it stops an open feed. The `TriggerSelector` race with `status` also needs a driver patch or a rule that no one calls `status`. |
| `CameraInfo` pairing | A consumer needs intrinsics (R11) | No calibration exists for this camera. `[Q]` Whether a consumer needs calibration is still open under R11. |
| `device_stamp_ns` | L1 decides how to expose the device stamp: the DDS source timestamp option, or the driver patch that publishes both stamps | Phase 1 uses the host header stamp, and no consumer reads a device stamp yet. |
| `stamp_gap_frames` | The step 9 stamp run meets both stamp conditions, and the device stamp is exposed | No check measured the device stamp delta spread, so a gap counter is unproven. |
| A ROS service for get image | Logan answers L2 with another process | R1 names one in-process consumer. |
| Driver fork patches | Logan answers L3 | The design works with an operator restart and a file-only `buffer_count`. |
| A direct VmbC adapter in place of the ROS driver | A requirement that the ROS driver cannot meet, for example zero loss (L7) | `[F]` The driver opens the camera with `VmbAccessModeExclusive` in `CameraOpen` (`driver:vimbax_camera/src/vimbax_camera.cpp:164-185`). So the driver and a direct adapter cannot share capture. A replacement adapter takes over capture and reconnect. |
| A project `cyclonedds.xml` or a `CYCLONEDDS_URI` setting in `env.sh` | A measurement that shows the project needs its own Cyclone DDS configuration | Phase 1 uses the 8 MiB kernel-buffer values as a host check instead (T11). The design has no measurement that shows a need for the file or the setting. |
| A RELIABLE subscriber with a deeper queue | Logan answers L7 with yes | A RELIABLE reader can make the driver block in `publish` (T9). |
| A second node and executor | The `rtt` streaming median is more than 5 ms above the stopped median | No measurement yet shows executor delay under image load. |
| Mono12 | Logan answers L5 with yes | R3 assumes 8 bits. A yes enables Mono12 with 12 significant bits and twice the Mono8 payload. No decision opens a format outside Mono8 and Mono12. |
| Bring-up and production linger above 0 | Logan answers L6 with yes | The controller accepts `linger >= 0` from step 7 on. Only the bring-up and production linger value stays 0 until L6, because a positive linger keeps the stream running while idle. |
| A feed that closes at an outage, with error code 12 | Logan answers L9 with close | R14 keeps the feed open. |
| `AcquisitionFrameRate` change during a stream | A consumer needs run-time rate control (T7) | Writability during a stream is unknown. Phase 1 writes no acquisition value during a stream. |

## 15. Decisions for Logan

Each question changes an interface, an owner, or a package. A question that changes only one profile value is not in this list. The recommended default is the working assumption that the design uses now.

### Empirical gates

The design runs on a default until a measurement decides it.

1. Executor split. The `rtt` mode measures the gateway round-trip time while stopped and while streaming at 69.7 Hz. If the streaming median is more than 5 ms above the stopped median, step 9a moves the image subscription to a second node and executor.
2. Stamp conditions. The `stamps` mode applies the gap rules and the result rules of section 11, "Stamp run".
   1. Condition 1 needs no device gap and no driver gap at 30 Hz, and a device stamp delta spread within 0.5 period. An ambiguous item makes it inconclusive.
   2. Condition 2 needs each driver gap line at 69.7 Hz to be a matched driver gap, with no reader gap. A run with no driver gap, a reader gap, or an ambiguous item makes it inconclusive. An inconclusive condition does not pass.
   3. If no driver gap occurs in two runs, the report states "inconclusive", and L1 stays open.
3. Camera write persistence (P11). Step 1 measured persistence of exposure and frame rate on this rig across a driver restart without power loss (section 4). Keep the controlled reopen in section 10.
4. Init wait limit. Keep 60 s based on the Step 1 observations in section 4. A slow driver start fails the check with status 124.
5. Gateway call time (P10). The `rtt` mode measures it. If the in-process call time is far above a few milliseconds, revise the cold path estimate of less than 500 ms. The 5000 ms `FeedOptions::deadline` stays the design default.

### L1. Host header stamp or camera-side loss count

- Question: Must a ROS reader of `image_raw` outside the project, for example a bag or a TF user, get a host `header.stamp`? Must the project count camera-side frame loss?
- Evidence: Both stamp sources mark a driver event on host `CLOCK_REALTIME` (`driver:vimbax_camera/src/vimbax_camera_node.cpp:1608-1609`, `ros:ros2/rmw_cyclonedds/rmw_cyclonedds_cpp/src/rmw_node.cpp:1965-1970`). No check measured the device stamp delta spread.
- Positions: one keeps `use_ros_time: true` and fills one `host_stamp_ns` from the header, with no gap counter until a probe run proves it. The other sets `use_ros_time: false`, fills `host_stamp_ns` from the DDS source timestamp, and adds an optional device stamp and a provisional `stamp_gap_frames`.
- Options and effects:
  1. An outside reader needs a host stamp. Keep `use_ros_time: true`. Camera-side loss stays invisible in phase 1.
  2. No outside reader needs it, and camera-side loss must be counted. Set `use_ros_time: false`. The adapter uses the message-info form, fills `host_stamp_ns` from the DDS source timestamp, and adds `device_stamp_ns`. `stamp_gap_frames` enters after the probe meets both stamp conditions.
  3. Both are needed. The driver must publish both stamps. This needs a driver patch that is not one of the four L3 candidates, so a yes also adds it to L3.
  4. Neither is needed. Keep `use_ros_time: true`.
- Recommended default: option 1 or 4, the current assumption. It has fewer parts, and the reversal adds one field and changes no consumer code.
- Depends on it: timestamp source, loss reporting, R9, R10.

### L2. Consumer outside the process

- Question: Will a frame consumer run in another process or on another host?
- Options and effects:
  1. No. Keep the C++ ports and `Feed`.
  2. Another process on the same host. Add a ROS service for get image, and decide whether the feed is the driver topic or a project topic. The port split reopens.
  3. Another host. Host stamps are on two clocks. R12 and the transport choice reopen, and a compressed transport becomes a choice.
- Recommended default: no.
- Depends on it: port shape, consumer API, caller interface, R1, R12.

### L3. Driver fork patches

- Question: May the project patch the driver fork? If yes, which of the four candidates?
- Options and effects:
  1. No. Keep the operator restart for a wedge and the work-arounds.
  2. Wedge reset. `kStreamWedged` can change to a project recovery without a driver restart.
  3. `buffer_count` null check. The rule "set `buffer_count` only in the file" can relax.
  4. `TriggerSelector` restore in `status`. The phase 2 trigger path loses its selector race.
  5. Double shared lock fix. P4 closes.
- Each accepted patch needs a fault-injection test of the path it changes.
- Recommended default: no patch in phase 1. If Logan accepts patches, take the wedge reset first.
- Depends on it: start and stop failure rules, trigger association, R13.

### L4. Exposure after the request

- Question: Must get image return a frame exposed after the request?
- Options and effects:
  1. No. Keep the stream sample and the `receive_seq` cutoff.
  2. Yes. The software trigger path enters phase 1. A get image then stops an open feed, which conflicts with R8. Logan must then also say which one wins.
- Recommended default: no.
- Depends on it: get image source, freshness, R6.

### L5. More than 8 bits

- Question: Does a consumer need more than 8 bits per pixel?
- Options and effects:
  1. No. The profile stays Mono8.
  2. Yes. The profile allows Mono12. `significant_bits` becomes 12, each frame doubles to 2,674,944 bytes, and the memory bound doubles.
- Recommended default: no.
- Depends on it: pixel interpretation, configuration, format allow-list, R3.

### L6. Cold get image latency and rate

- Question: Must a cold get image finish in less than about 200 ms, or run more than once per second?
- Options and effects:
  1. No. Keep the bring-up and production linger value at 0. The controller accepts `linger >= 0` from step 7 on, so this default needs no code change.
  2. Yes. Set the bring-up and production linger value above 0. The controller then keeps the stream running after the last release while idle.
- Recommended default: no.
- Depends on it: idle behavior, deadline, R7, R8.

### L7. Zero frame loss

- Question: Must the feed lose no frames?
- Options and effects:
  1. No. Keep the BEST_EFFORT reader and the drop-oldest queue.
  2. Yes. The subscriber changes to RELIABLE with a deeper queue. The driver can then block in publish (T9), and frame identity needs the SDK `frameID` from a patch.
- Recommended default: no.
- Depends on it: subscriber QoS, queue and `buffer_count`, loss reporting, R9.

### L8. Other clients during acquisition

- Question: May another client, for example `rqt` or the CLI, control the driver while the project acquires?
- Options and effects:
  1. No. Keep the counted leases and the readback.
  2. Yes. The controller cannot trust its own count. It must read `status` before each stream decision, and a `status` call moves `TriggerSelector`.
- Recommended default: no.
- Depends on it: stream ownership, configuration, trigger association, R15.

### L9. Feed at an outage

- Question: Must a feed close at an outage, or stay open and report it?
- Options and effects:
  1. Stay open. `take` returns empty during the outage, and `status()` shows it.
  2. Close. `take` returns a new outage error, code 12, and the consumer opens a new feed after the reconnect.
- Recommended default: stay open.
- Depends on it: frame identity, outage rules, R14.

