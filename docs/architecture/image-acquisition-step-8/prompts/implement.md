## Task: Implement the Step 8 Camera Feed Probe

Implement `src/venimapping_camera/probes/camera_feed_probe.cpp` and add only the temporary `camera_feed_probe` executable target and its install line to `src/venimapping_camera/CMakeLists.txt`.

Also write `{O}/implement-notes.md` describing the CLI interface, all seven modes, single-node thread architecture, JSON output contract, and offline checks performed.

### 1. Strict File and CMake Scope

- Writable product files:
  - `src/venimapping_camera/probes/camera_feed_probe.cpp`
  - `src/venimapping_camera/CMakeLists.txt`
- In `CMakeLists.txt`, preserve every existing line verbatim. Never use CMake bracket comments (`#[[` or `]]`). Add only:
  - `add_executable(camera_feed_probe probes/camera_feed_probe.cpp)`
  - optional `target_compile_features(camera_feed_probe PRIVATE cxx_std_23)`
  - optional `target_include_directories(camera_feed_probe PRIVATE src)` (to include `"acquisition_support/profile_readback.hpp"`)
  - `target_link_libraries(camera_feed_probe PRIVATE ...)` linking only existing in-package targets and already-found dependencies (`venimapping_camera_acquisition`, `venimapping_camera_vimbax_gateway`, `venimapping_camera_vimbax_frame_source`, `rclcpp::rclcpp`, `${vimbax_camera_msgs_TARGETS}`, `${sensor_msgs_TARGETS}`)
  - `install(TARGETS camera_feed_probe DESTINATION lib/${PROJECT_NAME})`
- Do not add `find_package`, `ament_export_*`, or changes to `package.xml`. Do not depend on `ament_index_cpp`.

### 2. Exact C++ API and Design Section 6 Architecture

Read `{DESIGN}` sections 4, 6, 8, 10, 11, and 13, and inspect `src/venimapping_camera/include/venimapping_camera/acquisition_controller.hpp`, `src/venimapping_camera/include/venimapping_camera/frame_source.hpp`, `src/venimapping_camera/probes/camera_gateway_probe.cpp`, `src/venimapping_camera/src/vimbax_camera_gateway.cpp`, `src/venimapping_camera/src/vimbax_frame_source.cpp`, `src/venimapping_camera/src/acquisition_support/profile_readback.hpp`, and `src/venimapping_bringup/config/acquisition_profile.yaml`.

Use the exact public C++ API names from `acquisition_controller.hpp`:

- Types: `AcquisitionProfile` (fields `pixel_format`, `width`, `height`, `trigger_mode`, `frame_rate_enable`, `frame_rate_hz`, `exposure_time_us`, `allowed_formats`), `ControllerOptions` (`profile`, `linger`), `FeedOptions` (`capacity`, `deadline`), `GetImageOptions` (`deadline`), `Feed`, `AcquisitionController`, `ControllerStatus`, `StreamState`.
- Methods: `AcquisitionController::create(gateway, frames, options)`, `controller->start(worker_init)`, `controller->feed_open(feed_options)`, `controller->get_image(get_image_options)`, `controller->status()`, `controller->shutdown()`, `feed.take(timeout)`, `feed.try_take()`, `feed.close()`, `feed.stats()`.

Follow exact Design section 6 construction and reverse shutdown order with ONE `rclcpp::Node` and ONE `rclcpp::executors::SingleThreadedExecutor`:

1. Validate CLI arguments offline BEFORE `rclcpp::init`. Support `--help` (exit 0 and list all seven mode names: `bringup`, `feed`, `load`, `get_image`, `rtt`, `stamps`, `wedge`). Missing or invalid `--mode` must fail fast with a nonzero exit code without creating a ROS node or touching hardware.
2. Call `rclcpp::init` and construct one `rclcpp::Node` (never re-declare `use_sim_time`, because `rclcpp::Node` declares it automatically).
3. Read ROS parameters from `--params-file` (`profile.pixel_format`, `profile.width`, `profile.height`, `profile.trigger_mode`, `profile.acquisition_frame_rate_enable`, `profile.acquisition_frame_rate`, `profile.exposure_time`, `profile.allowed_formats`) plus `camera_namespace` (default `/vimbax_camera`).
4. Construct `VimbaXCameraGateway`, `VimbaXFrameSource`, and any separate probe-owned `VimbaXCameraGateway` (for direct `bringup` pre-readback, `rtt` `feature_enum_get`, or `stamps` stream start/stop) on the same single `rclcpp::Node` BEFORE starting the executor thread. Never call `bind_to_current_thread()` twice on one gateway instance. Bind the probe-owned gateway once on the main thread.
5. Construct `AcquisitionController::create(controller_gateway, frame_source, options)`.
6. Add the node to `SingleThreadedExecutor` and start the executor spin thread.
7. Call `controller->start([&controller_gateway]() { return controller_gateway.bind_to_current_thread(); })` AFTER the executor spin thread is running.
8. Shut down in strict reverse order: close every `Feed`, call `controller->shutdown()`, cancel executor and join the executor thread, destroy controller, gateways, frame source, node, and call `rclcpp::shutdown()`.

### 3. CLI Flags and All Seven Modes

Support CLI flags (stripping ROS args via `rclcpp::remove_ros_arguments`):

- `--help` (exit 0 offline and list all 7 modes)
- `--mode <bringup|feed|load|get_image|rtt|stamps|wedge>` (required)
- `--output <path>` (required for automated JSON output)
- `--attempt-id <string>` (echoed verbatim into `attempt_id`)
- `--camera-namespace <ns>` (optional override, default `/vimbax_camera`)
- `--duration <seconds>` (optional override, supporting 120 s for Step 9 unplug check)
- `--driver-log <path>` (optional driver console log path for `stamps` gap-rule correlation)

Implement all seven modes faithfully to Design sections 10, 11, and 13:

1. `bringup` (Design section 10 Part B, all 9 ordered steps before any corrective write):
   - Record ordered `part_b_steps` (array of 9 objects `{step: 1..9, name, passed, detail}`):
     - Step 1: read driver parameter `use_ros_time` via `SyncParametersClient` on `<ns>/vimbax_camera` (`driver_use_ros_time: true`).
     - Step 2: read driver parameter `settings_file`, confirm it matches the installed `camera_settings.xml` path and exists on disk (`driver_settings_file`, `driver_settings_file_exists: true`).
     - Step 3: read driver parameter `image_raw.enable_pub_plugins`, confirm exact `["image_transport/raw"]` (`driver_enable_pub_plugins`).
     - Step 4: read graph publishers on `<ns>/image_raw`, confirm count equals 1 (`image_raw_publisher_count: 1`).
     - Step 5: list topics under `<ns>`, record `namespace_topics`, fail if any topic starts with `<ns>/image_raw/`.
     - Step 6: confirm `status_before_open_streaming: false`, run `acquisition_support::read_profile` via probe-owned gateway, verify `profile_differences(profile, reading).empty()` with `corrective_writes: 0` BEFORE any `stream_start`, record `readback_profile`.
     - Step 7: record `match_time_ms` (from `VimbaXFrameSource::create` to first 10 ms poll with `matched_publishers() >= 1`, limit `{limit_match_time_limit_ms}` ms) and `in_start_match_wait_ms`. Start stream via `controller->feed_open`, record raw `stream_start_steady_ns` and `first_frame_steady_ns`, fail if `(first_frame_steady_ns - stream_start_steady_ns) >= {limit_bringup_first_frame_limit_ms} ms`.
     - Step 8: verify first frame geometry (`{limit_profile_width}x{limit_profile_height}`, `{limit_profile_pixel_format}`), `stamp_basis: "ros_time"`, record raw integer `host_stamp_ns` and `receipt_realtime_ns` on `CLOCK_REALTIME`, fail if `abs(receipt_realtime_ns - host_stamp_ns) > 1000000000`.
     - Step 9: close feed, shut down cleanly (`clean_shutdown_ok: true`), verify `status_after_close_streaming: false`, record `callback_max_us`.
2. `feed` (Design section 11):
   - Open feed at `{limit_profile_frame_rate_hz}` Hz for at least `{limit_feed_duration_s}` monotonic seconds (or `--duration` when given, supporting 120 s for Tier 4 unplug check).
   - Record raw `start_steady_ns`, `end_steady_ns`, `source_stats_start` and `source_stats_end` (all fields: `frames_received`, `frames_admitted`, `discarded_admission`, `discarded_boundary`, `discarded_stamp_basis`, non-null integer `transport_lost`, `callback_ns_max`, `callback_ns_total`), `sub_stats_end` (`frames_delivered`, `queue_evictions`, `frames_cleared`), `match_time_ms` (`<= {limit_match_time_limit_ms}` ms), `in_start_match_wait_ms`, `clean_shutdown_ok`, `status_after_close_streaming`.
   - Pass rules: duration `>= {limit_feed_duration_s}` s, rate `[{limit_feed_rate_min_hz}, {limit_feed_rate_max_hz}]` Hz, all discard deltas 0, `transport_lost` delta 0, `queue_evictions < {limit_eviction_ratio_limit} * frames_delivered`.
3. `load` (Design section 11 and 13):
   - Phase 1 (`high_rate`): stream via `AcquisitionController` with `profile.acquisition_frame_rate = {limit_load_rate_hz}` Hz for at least `{limit_load_duration_s}` monotonic seconds, targeting measured rate `[{limit_load_rate_min_hz}, {limit_load_rate_max_hz}]` Hz. Record full raw counter window (`target_rate_hz`, `start_steady_ns`, `end_steady_ns`, `source_stats_start`, `source_stats_end`, `sub_stats_end`, `match_time_ms`, `in_start_match_wait_ms`). Close feed and shut down phase 1 controller.
   - Phase 2 (`recovery_30hz`): switch to `{limit_profile_frame_rate_hz}` Hz profile, stream for at least `{limit_load_recovery_duration_s}` monotonic seconds (`[{limit_load_recovery_rate_min_hz}, {limit_load_recovery_rate_max_hz}]` Hz) with its own separate raw counter window, restore and verify `restored_rate_hz` within `{limit_float_tolerance}` of `{limit_profile_frame_rate_hz}`, and confirm stopped status (`clean_shutdown_ok`, `status_after_close_streaming`).
4. `get_image` (Design section 11):
   - Cold phase: `{limit_get_image_cold_calls}` calls spaced `{limit_get_image_cold_spacing_s}` s apart (wait at least `{limit_get_image_cold_spacing_s}` s after confirming `kIdle`). Record contiguous `index` (`0..9`), `state_before: "kIdle"`, `state_after: "kIdle"`, raw monotonic `request_start_ns` and `request_end_ns`, `frames_received_before`, `receive_seq` (must be `> frames_received_before`), `width`, `height`, `pixel_format`. Limit: `(request_end_ns - request_start_ns) < {limit_get_image_cold_limit_ms}` ms.
   - Warm phase: open feed at `{limit_profile_frame_rate_hz}` Hz, drain feed on a consumer thread while running `{limit_get_image_warm_calls}` calls. Record contiguous `index` (`0..9`), `state_before: "kStreaming"`, `feed_open: true`, raw monotonic `request_start_ns`, `request_end_ns`, `frames_received_before`, `receive_seq` (`> frames_received_before`), `width`, `height`, `pixel_format`. Limit: `< {limit_get_image_warm_limit_ms}` ms.
   - Close feed and confirm stopped status.
5. `rtt` (Design section 11 and 13):
   - Stopped phase: verify `stopped_streaming: false` and `stopped_frames_received: 0`, execute `{limit_rtt_stopped_calls}` `feature_enum_get("PixelFormat")` calls via probe-owned gateway, recording `stopped_calls` array of `{start_ns, end_ns, value}` (monotonic integer nanoseconds).
   - Streaming phase: open feed at `{limit_rtt_streaming_rate_hz}` Hz while draining frames on a consumer thread, wait for active frames, record `streaming_window_start_ns`, execute `{limit_rtt_streaming_calls}` `feature_enum_get("PixelFormat")` calls recording `streaming_calls` array of `{start_ns, end_ns, value}`, record `streaming_window_end_ns` and `streaming_frames_received` inside that window.
   - Restore `{limit_profile_frame_rate_hz}` Hz before exiting, read back `restored_rate_hz`, confirm `clean_shutdown_ok: true` and `status_after_close_streaming: false`.
6. `stamps` (Design section 11 "Stamp run", operator-assisted Step 9 mode):
   - Do NOT use `AcquisitionController`. Create a raw subscription with `rclcpp::MessageInfo`, RELIABLE, KEEP_LAST 10. Wait up to 1000 ms for `get_publisher_count() >= 1`.
   - Use the gateway to run 30 s at 30 Hz (recording from `stream_start` until 1 s after `stream_stop`), then 30 s at 69.7 Hz (recording until 1 s after `stream_stop`), then restore 30 Hz.
   - For each message record `header.stamp` (device stamp) and `MessageInfo.source_timestamp`. Apply the Design section 11 gap rules and Condition 1 / Condition 2 / inconclusive rules (correlating optional `--driver-log` gap lines if supplied).
7. `wedge` (Design section 11 Tier 4 "Wedge check steps", operator-assisted Step 9 mode):
   - Keep ONE `AcquisitionController` alive across a driver restart.
   - Call `feed_open` every 2 s and print `status()` every 1 s so the operator sees `kWedged` (with `last_error` and `last_reconciliation`) and then observes recovery after restarting the driver process.
   - Once `feed_open` succeeds after recovery, stream for 10 s at 29 to 31 Hz, verify recovered epoch exceeds pre-wedge epoch, close cleanly, and exit.

### 4. Exact JSON Contract

Every automated mode (`bringup`, `feed`, `load`, `get_image`, `rtt`) writes valid JSON (atomic write or flushed before exit) to `--output <path>` with:

- `"schema_version": 1`
- `"mode": "<mode>"`
- `"attempt_id": "<attempt_id>"`
- `"passed": true|false`
- `"error": ""` (must be empty when `passed` is `true`, non-empty when `passed` is `false`)
- `"error_kind": ""` (must be empty when `passed` is `true`, and `"hardware"`, `"driver"`, `"camera"`, `"profile"`, or `"probe"` when `passed` is `false`)

Emit exact integer nanoseconds for timestamps and counters. Never emit `NaN` or `Infinity`.

### 5. Clean Code and Static Hygiene

- Compile cleanly with `-Wall -Wextra -Wpedantic` and C++23 with zero new warnings.
- Pass `clang-tidy` (`scripts/tidy.sh check`) and include audit (`scripts/audit-includes.sh`) with zero findings and zero unused includes.
- Handle SIGINT and SIGTERM cleanly so shutdown stops any active stream.
- Write clean C++ with zero suppressions.
