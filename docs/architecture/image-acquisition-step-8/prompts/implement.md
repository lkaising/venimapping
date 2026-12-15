## Task: Implement the Step 8 Camera Feed Probe

Implement `src/venimapping_camera/probes/camera_feed_probe.cpp` and add only the temporary `camera_feed_probe` executable target and its install line to `src/venimapping_camera/CMakeLists.txt`.

Also write `{O}/implement-notes.md` (at least `{limit_implement_notes_min_chars}` characters, documenting all seven modes `bringup`, `feed`, `load`, `get_image`, `rtt`, `stamps`, and `wedge`, the CLI flags, the single-node thread order, the JSON output contract, and offline checks run).

Failure behavior: malformed output gets at most 1 retry with feedback. Scope violations, forbidden edits, suppressions, or invalid CMake edits stop the run immediately without retry.

### 1. Strict File and CMake Scope

- Writable product files:
  - `src/venimapping_camera/probes/camera_feed_probe.cpp`
  - `src/venimapping_camera/CMakeLists.txt`
- Required stage output:
  - `{O}/implement-notes.md` (minimum `{limit_implement_notes_min_chars}` characters, mentioning all 7 mode names)
- In `CMakeLists.txt`, preserve every existing line verbatim. Never use CMake bracket comments (`#[[` or `]]`). Add only one labeled block for `camera_feed_probe`:
  - `add_executable(camera_feed_probe probes/camera_feed_probe.cpp)`
  - optional `target_compile_features(camera_feed_probe PRIVATE cxx_std_23)`
  - optional `target_include_directories(camera_feed_probe PRIVATE src)` (to include `"acquisition_support/profile_readback.hpp"`)
  - `target_link_libraries(camera_feed_probe PRIVATE ...)` linking only existing in-package targets and already-found dependencies (`venimapping_camera_acquisition`, `venimapping_camera_vimbax_gateway`, `venimapping_camera_vimbax_frame_source`, `rclcpp::rclcpp`, `${vimbax_camera_msgs_TARGETS}`, `${sensor_msgs_TARGETS}`)
  - `install(TARGETS camera_feed_probe DESTINATION lib/${PROJECT_NAME})`
- Do not add `find_package`, `ament_export_*`, or edits to `package.xml`. Do not depend on `ament_index_cpp`.

### 2. Exact C++ API and Design Section 6 Architecture

Read `{DESIGN}` sections 4, 6, 8, 10, 11, and 13. Inspect `src/venimapping_camera/include/venimapping_camera/acquisition_controller.hpp`, `src/venimapping_camera/include/venimapping_camera/frame_source.hpp`, `src/venimapping_camera/include/venimapping_camera/image_frame.hpp`, `src/venimapping_camera/probes/camera_gateway_probe.cpp`, `src/venimapping_camera/src/vimbax_camera_gateway.cpp`, `src/venimapping_camera/src/vimbax_frame_source.cpp`, `src/venimapping_camera/src/frame_support/frame_fanout.cpp`, `src/venimapping_camera/src/acquisition_support/profile_readback.hpp`, and `src/venimapping_bringup/config/acquisition_profile.yaml`.

Use the exact public C++ API names from the headers:

- Controller types (`acquisition_controller.hpp`): `AcquisitionProfile` (`pixel_format`, `width`, `height`, `trigger_mode`, `frame_rate_enable`, `frame_rate_hz`, `exposure_time_us`, `allowed_formats`), `ControllerOptions` (`profile`, `linger`), `FeedOptions` (`capacity`, `deadline`), `GetImageOptions` (`deadline`), `Feed`, `AcquisitionController`, `ControllerStatus`, `StreamState`.
- Controller methods: `AcquisitionController::create(gateway, frames, options)`, `controller->start(worker_init)`, `controller->feed_open(feed_options)`, `controller->get_image(get_image_options)`, `controller->status()`, `controller->shutdown()`, `feed.take(timeout)`, `feed.try_take()`, `feed.close()`, `feed.stats()`.
- Source and frame stats (`frame_source.hpp`, `image_frame.hpp`): `FrameSourceStats` has exact fields `frames_received`, `frames_admitted`, `discarded_layout`, `discarded_stamp_basis`, `discarded_admission`, `callback_ns_max`, `callback_ns_total`, `transport_lost` (`std::optional<std::uint64_t>`), `last_admitted`, `current_epoch`, `admission_open`. `FrameSubscriptionStats` has `frames_delivered`, `queue_evictions`, `frames_cleared`. `ImageFrame` has `width()`, `height()`, `step()`, `encoding()`, `is_bigendian()`, `tf_frame()`, `significant_bits()`, `host_stamp_ns()`, `receive_seq()`, `stream_epoch()`, `pixels()`.

Follow exact Design section 6 construction and reverse shutdown order with ONE `rclcpp::Node` and ONE `rclcpp::executors::SingleThreadedExecutor`:

1. Validate CLI arguments offline BEFORE `rclcpp::init`. Support `--help` (exit 0 and list all seven mode names: `bringup`, `feed`, `load`, `get_image`, `rtt`, `stamps`, `wedge`). `--mode` is the primary CLI flag. If `--mode` is provided with an empty or invalid value, or if neither `--mode` nor `--ros-args` is provided, fail fast offline with a nonzero exit code without creating a ROS node or opening hardware. If `--mode` is omitted and `--ros-args` is present, resolve ROS parameter `mode` right after `rclcpp::Node` creation and fail fast with a nonzero exit code before constructing gateways or opening hardware if `mode` is empty or invalid.
2. Call `rclcpp::init` and create one `rclcpp::Node`. Never re-declare `use_sim_time`, because `rclcpp::Node` already declares it.
3. Log the host check (Design section 10 and section 11 Tier 3 note 1): print the active RMW (`RMW_IMPLEMENTATION` or `rmw_get_implementation_identifier()`) and read `/proc/sys/net/core/rmem_max` and `/proc/sys/net/core/rmem_default` without modifying them.
4. Read ROS parameters from `--params-file` (`profile.pixel_format`, `profile.width`, `profile.height`, `profile.trigger_mode`, `profile.acquisition_frame_rate_enable`, `profile.acquisition_frame_rate`, `profile.exposure_time`, `profile.allowed_formats`) plus `camera_namespace` (default `/vimbax_camera`), `mode` (string, default `""`, fallback when `--mode` is omitted with `--ros-args`), and `duration` (declared with `rcl_interfaces::msg::ParameterDescriptor` with `dynamic_typing = true` and default `0.0` so both ROS integer `-p duration:=120` and ROS double `-p duration:=120.0` work without throwing `InvalidParameterTypeException`, accepting `PARAMETER_INTEGER` or `PARAMETER_DOUBLE` and failing fast with a nonzero exit code on any other type or negative value). Validate the resolved mode immediately and fail fast with a nonzero exit code before opening hardware if empty or invalid.
5. Construct a dedicated `VimbaXCameraGateway` for each `AcquisitionController` instance (`VimbaXCameraGateway::bind_to_current_thread()` fails with `kThreadContractViolation` if called more than once on one gateway instance, see `src/venimapping_camera/src/vimbax_camera_gateway.cpp:147-157`), `VimbaXFrameSource` (reusable across `load` phases), a separate probe-owned `VimbaXCameraGateway` (for direct `bringup` pre-readback, `status` checks, `rtt` `feature_enum_get`, `load`/`rtt` 30 Hz readback, or `stamps` stream control), and any `rclcpp::AsyncParametersClient` on the same single `rclcpp::Node` BEFORE starting the executor thread. For `load` mode, either pre-construct a separate Phase 2 controller `VimbaXCameraGateway` on the single node before executor startup, or stop and join the executor thread between Phase 1 and Phase 2 before constructing a fresh Phase 2 gateway and restarting the executor. Never call `SyncParametersClient` on a node added to `SingleThreadedExecutor`, because `SyncParametersClient` calls `spin_node_until_future_complete` and throws when the node is already in an executor. Never call `bind_to_current_thread()` twice on one gateway instance. Bind the probe-owned gateway once on the main thread.
6. Construct `AcquisitionController::create(controller_gateway, frame_source, options)`.
7. Add the node to `SingleThreadedExecutor` and start the executor spin thread.
8. Call `controller->start([&controller_gateway]() { return controller_gateway.bind_to_current_thread(); })` AFTER the executor spin thread is running.
9. Record `status_after_close_streaming` via the probe-owned gateway `camera_status()` AFTER `controller->shutdown()` completes and BEFORE cancelling the executor thread (never call `camera_status()` between a `TriggerSelector` write and a `TriggerMode` read).
10. Shut down in strict reverse order: close every `Feed`, call `controller->shutdown()`, cancel executor and join the executor thread, destroy controller, gateways, parameters client, frame source, node, and call `rclcpp::shutdown()`.

### 3. CLI Flags and All Seven Modes

Strip ROS arguments with `rclcpp::remove_ros_arguments` and support:

- `--help` (exit 0 offline and list all 7 modes)
- `--mode <bringup|feed|load|get_image|rtt|stamps|wedge>` (primary CLI flag, overrides ROS parameter `mode`. When `--mode` is omitted and `--ros-args` is passed, fall back to ROS parameter `mode` so Design section 11 Step 9 operator commands such as `--ros-args -p mode:=feed`, `--ros-args -p mode:=stamps`, and `--ros-args -p mode:=wedge` work cleanly, still failing fast before opening hardware if empty or invalid)
- `--output <path>` (writes the structured JSON output file when provided, always passed by the Step 8 runner for `bringup`, `feed`, `load`, `get_image`, and `rtt`. Optional for interactive Step 9 operator runs where the probe logs its summary to stdout)
- `--attempt-id <string>` (echoed verbatim into `attempt_id`)
- `--camera-namespace <ns>` (optional override, default `/vimbax_camera`)
- `--expected-settings-file <path>` (optional for `bringup` step 2, defaulting to sibling `camera_settings.xml` next to `--params-file` when omitted)
- `--duration <seconds>` (optional override for `feed`, supporting 120 s for Step 9 unplug check, overriding optional dynamic-typed ROS parameter `duration` such as `-p duration:=120` or `-p duration:=120.0` when both are provided)
- `--driver-log <path>` (optional driver console log path for `stamps` gap-rule correlation)

Note on `match_time_ms` and `in_start_match_wait_ms`: start timing `match_time_ms` right after `VimbaXFrameSource::create` returns and poll `matched_publishers() >= 1` every 10 ms up to `{limit_match_time_limit_ms}` ms (T12). For `in_start_match_wait_ms`, measure how long `matched_publishers() >= 1` waits right before calling `controller->feed_open` (near 0 ms once already matched).

Note on `FeedOptions::capacity` and startup-frame evictions: Design section 8 (`image-acquisition-design.md:929`) records that 3 to 5 frames arrive between `open_admission()` and the `stream_start()` reply before `feed_open()` returns the `Feed` to the consumer. With default `FeedOptions::capacity = 1`, those startup frames trigger 2 to 4 queue evictions before the consumer loop starts, which can reach `>= 1.0%` on the 10 s `load.recovery_30hz` window (~300 frames) and fail the strict `< 1%` eviction gate. Always pass `FeedOptions{.capacity = 4}` (the maximum valid queue capacity per `acquisition_controller.hpp:47`) for `feed` and both `load` phases (`high_rate` and `recovery_30hz`), and drain frames immediately after `feed_open()` returns.

Note on `FrameSourceStats` and `FrameSubscriptionStats` snapshot order: `FrameFanout::push_frame` increments `frames_delivered` on every push into the queue, including frames later evicted or cleared. In `feed` and each `load` phase, read `source_stats_start` before `feed_open` (while idle and quiet), record `start_steady_ns` immediately after `feed_open` returns, run the consumer take loop for at least the required monotonic duration, then stop taking and read `end_steady_ns`, `sub_stats_end = feed.stats()`, and `source_stats_end = frame_source->stats()` BEFORE calling `feed.close()` and `controller->shutdown()`. Reading `source_stats_end` after `feed.close()` causes trailing `discarded_admission` frames during `stream_stop()`. Between `load` Phase 1 shutdown and Phase 2 `source_stats_start`, wait briefly (for example 150 ms until `frames_received` stops changing) so no trailing Phase 1 frame enters Phase 2.

Implement all seven modes faithfully to Design sections 10, 11, and 13:

1. `bringup` (Design section 10 Part B, all 9 ordered steps before any corrective write):
   - Record ordered `part_b_steps` (array of 9 objects `{"step": 1..9, "name": "...", "passed": true|false, "detail": "..."}`):
     - Step 1: read driver parameter `use_ros_time` via `rclcpp::AsyncParametersClient` on `<ns>/vimbax_camera` (`driver_use_ros_time: true`).
     - Step 2: read driver parameter `settings_file`, verify it matches `--expected-settings-file` (or sibling installed `camera_settings.xml`) and exists on disk (`driver_settings_file`, `driver_settings_file_exists: true`).
     - Step 3: read driver parameter `image_raw.enable_pub_plugins`, confirm exact `["image_transport/raw"]` (`driver_enable_pub_plugins`).
     - Step 4: read graph publishers on `<ns>/image_raw` (`node->count_publishers`), confirm `image_raw_publisher_count: 1`.
     - Step 5: list topics under `<ns>` (`node->get_topic_names_and_types`), record `namespace_topics`, fail if any topic starts with `<ns>/image_raw/`.
     - Step 6: check `probe_gateway.camera_status()` first (`status_before_open_streaming: false`), then run `acquisition_support::read_profile(probe_gateway, ...)` BEFORE any `stream_start`, verify `profile_differences(profile, reading).empty()` with `corrective_writes: 0`, and emit `readback_profile` with exact keys below (`trigger_selector: "FrameStart"`).
     - Step 7: record `match_time_ms` (`<= {limit_match_time_limit_ms}` ms) and `in_start_match_wait_ms`. Start stream via `controller->feed_open` (`feed_open_ok: true`), record raw monotonic `stream_start_steady_ns` and `first_frame_steady_ns` (`first_frame_ok: true`), fail if `(first_frame_steady_ns - stream_start_steady_ns) >= {limit_bringup_first_frame_limit_ms} ms`.
     - Step 8: verify first frame geometry (`{limit_profile_width}x{limit_profile_height}`, `Mono8`/`mono8`, `byte_size == width * height`), `stamp_basis: "ros_time"`, record raw integer `host_stamp_ns` and `receipt_realtime_ns` on `CLOCK_REALTIME` inside `first_frame`, fail if `abs(receipt_realtime_ns - host_stamp_ns) > 1000000000`.
     - Step 9: close feed, call `controller->shutdown()` (`clean_shutdown_ok: true`), check `probe_gateway.camera_status()` while executor spins (`status_after_close_streaming: false`), record `callback_max_us`.
2. `feed` (Design section 11):
   - Open feed with `FeedOptions{.capacity = 4}` at `{limit_profile_frame_rate_hz}` Hz for at least `{limit_feed_duration_s}` monotonic seconds (or `--duration` / ROS parameter `duration` when passed, supporting 120 s for Tier 4 unplug).
   - Pass rules: monotonic duration `>= {limit_feed_duration_s}` s, `frames_delivered / duration_s` in `[{limit_feed_rate_min_hz}, {limit_feed_rate_max_hz}]` Hz, all three discard deltas (`discarded_layout`, `discarded_stamp_basis`, `discarded_admission`) equal 0, `transport_lost` non-null with delta 0, `queue_evictions < {limit_eviction_ratio_limit} * frames_delivered`, `match_time_ms <= {limit_match_time_limit_ms}`.
3. `load` (Design section 11 and 13):
   - The runner invokes `load` with `-p profile.acquisition_frame_rate:={limit_load_rate_hz}`.
   - Phase 1 (`high_rate`): stream via the Phase 1 `AcquisitionController` (with its dedicated Phase 1 `VimbaXCameraGateway` and `FeedOptions{.capacity = 4}`) at the configured `{limit_load_rate_hz}` Hz for at least `{limit_load_duration_s}` monotonic seconds (`[{limit_load_rate_min_hz}, {limit_load_rate_max_hz}]` Hz). Close feed, shut down Phase 1 controller, and wait briefly for trailing frames to stop before Phase 2.
   - Phase 2 (`recovery_30hz`): create a Phase 2 `AcquisitionController` at `{limit_profile_frame_rate_hz}` Hz bound to a SEPARATE Phase 2 `VimbaXCameraGateway` instance (either pre-constructed on the single node before executor startup, or constructed after stopping and joining the executor thread between phases before restarting it, because `bind_to_current_thread()` fails with `kThreadContractViolation` on a second call to the same gateway). Open the feed with `FeedOptions{.capacity = 4}`, stream for at least `{limit_load_recovery_duration_s}` monotonic seconds (`[{limit_load_recovery_rate_min_hz}, {limit_load_recovery_rate_max_hz}]` Hz) with its own separate counter window, close feed, shut down Phase 2 controller, read back `restored_rate_hz` via probe-owned gateway (within `{limit_float_tolerance}` of `{limit_profile_frame_rate_hz}`), and verify `clean_shutdown_ok: true` and `status_after_close_streaming: false`.
4. `get_image` (Design section 11):
   - Cold phase: `{limit_get_image_cold_calls}` calls spaced `{limit_get_image_cold_spacing_s}` s apart. Before each call confirm `controller->status().state == StreamState::kIdle`, read `frames_received_before = frame_source->stats().frames_received`, record `request_start_ns`, call `controller->get_image(GetImageOptions{})`, and immediately record `request_end_ns` (do NOT include the asynchronous post-return `stream_stop()` in `request_end_ns`). Then poll `controller->status().state` until `StreamState::kIdle` to confirm `state_after: "kIdle"`, and sleep `{limit_get_image_cold_spacing_s}` s before the next cold call so `next.request_start_ns - prev.request_end_ns >= {limit_get_image_cold_spacing_s} s`. Require `(request_end_ns - request_start_ns) < {limit_get_image_cold_limit_ms}` ms and `receive_seq > frames_received_before`.
   - Warm phase: open feed at `{limit_profile_frame_rate_hz}` Hz, drain frames on a dedicated consumer thread, wait until `frames_received >= 1` and `controller->status().state == StreamState::kStreaming`, then run `{limit_get_image_warm_calls}` calls recording `state_before: "kStreaming"`, `feed_open: true`, `frames_received_before`, `request_start_ns`, `request_end_ns`, `receive_seq` (`> frames_received_before`). Require `< {limit_get_image_warm_limit_ms}` ms.
   - Stop drain thread, close feed, shut down controller, and verify stopped status.
5. `rtt` (Design section 11 and 13):
   - The runner invokes `rtt` with `-p profile.acquisition_frame_rate:={limit_rtt_streaming_rate_hz}`.
   - Stopped phase: verify `stopped_streaming: false` via probe-owned gateway and record `frames_before_stopped = frame_source->stats().frames_received`. Run `{limit_rtt_stopped_calls}` `feature_enum_get("PixelFormat", kRemoteDevice)` calls via probe-owned gateway, recording `stopped_calls` array of `{"start_ns", "end_ns", "value"}` and `stopped_frames_received = frame_source->stats().frames_received - frames_before_stopped` (must be 0).
   - Streaming phase: open feed at `{limit_rtt_streaming_rate_hz}` Hz while draining frames on a consumer thread. Wait until at least 5 frames arrive to confirm active 69.7 Hz flow. Record `streaming_window_start_ns` and `frames_win_start = frame_source->stats().frames_received`. Execute `{limit_rtt_streaming_calls}` `feature_enum_get("PixelFormat", kRemoteDevice)` calls recording `streaming_calls`. Continue draining if needed until `(steady_now - streaming_window_start_ns) >= 1.5 s` (strictly `>= {limit_rtt_streaming_min_window_s} s` so frame rate verification has negligible quantization noise). Record `streaming_window_end_ns` and `streaming_frames_received = frame_source->stats().frames_received - frames_win_start`.
   - Stop drain thread, close feed, shut down controller, restore `AcquisitionFrameRate` to `{limit_profile_frame_rate_hz}` Hz via probe-owned gateway, read back `restored_rate_hz`, and confirm `clean_shutdown_ok: true` and `status_after_close_streaming: false`.
6. `stamps` (Design section 11 "Stamp run", operator-assisted Step 9 mode):
   - Do NOT use `AcquisitionController`. Create a raw subscription with `rclcpp::MessageInfo`, RELIABLE, KEEP_LAST 10. Wait up to 1000 ms for `get_publisher_count() >= 1`.
   - Use the gateway to run 30 s at 30 Hz (recording from `stream_start` until 1 s after `stream_stop`), then 30 s at 69.7 Hz (recording until 1 s after `stream_stop`), then restore 30 Hz.
   - For each message record `header.stamp` (device stamp) and `MessageInfo.source_timestamp`. Apply the Design section 11 gap rules and Condition 1 / Condition 2 / inconclusive rules (correlating optional `--driver-log` gap lines when supplied).
7. `wedge` (Design section 11 Tier 4 "Wedge check steps", operator-assisted Step 9 mode):
   - Keep ONE `AcquisitionController` alive across a driver restart.
   - Call `feed_open` every 2 s and print `status()` every 1 s so the operator observes `kWedged` (with `last_error` and `last_reconciliation`) and recovery after restarting the driver process.
   - Once `feed_open` succeeds after recovery, stream for 10 s at 29 to 31 Hz, verify recovered epoch exceeds pre-wedge epoch, close cleanly, and exit.

### 4. Exact JSON Output Schemas (Automated Modes)

Every automated mode (`bringup`, `feed`, `load`, `get_image`, `rtt`) writes finite, valid JSON (atomic temp-file rename or flushed before exit) to `--output <path>` with exact integer nanoseconds and never `NaN` or `Infinity`.

Common top-level keys required on EVERY mode:

- `"schema_version": 1`
- `"mode": "<mode>"`
- `"attempt_id": "<attempt_id>"`
- `"passed": true|false`
- `"error": ""` (empty when `passed` is `true`, non-empty when `passed` is `false`)
- `"error_kind": ""` (empty when `passed` is `true`, one of `"hardware"`, `"driver"`, `"camera"`, `"profile"`, `"probe"` when `passed` is `false`)
- `"clean_shutdown_ok": true|false`
- `"status_after_close_streaming": false|true`

Exact mode-specific keys required by `checks.py`:

- `bringup`:
  - `"part_b_steps"`: array of 9 objects `{"step": 1..9, "name": "...", "passed": true, "detail": "..."}`
  - `"driver_use_ros_time"`: `true`
  - `"driver_settings_file"`: `"<installed path>"`
  - `"driver_settings_file_exists"`: `true`
  - `"driver_enable_pub_plugins"`: `["image_transport/raw"]`
  - `"image_raw_publisher_count"`: `1`
  - `"namespace_topics"`: array of topic strings under `<ns>`
  - `"status_before_open_streaming"`: `false`
  - `"readback_profile"`: `{"pixel_format": "Mono8", "width": 1296, "height": 1032, "trigger_selector": "FrameStart", "trigger_mode": "Off", "exposure_time": 4999.455, "acquisition_frame_rate_enable": true, "acquisition_frame_rate": 30.0}`
  - `"corrective_writes"`: `0`
  - `"feed_open_ok"`: `true`
  - `"first_frame_ok"`: `true`
  - `"stream_start_steady_ns"`: integer ns
  - `"first_frame_steady_ns"`: integer ns
  - `"first_frame"`: `{"width": 1296, "height": 1032, "pixel_format": "Mono8", "byte_size": 1337472, "receive_seq": <int>=1, "stamp_basis": "ros_time", "host_stamp_ns": <int>, "receipt_realtime_ns": <int>}`
  - `"match_time_ms"`: float `>= 0.0`
  - `"in_start_match_wait_ms"`: float `>= 0.0`
  - `"callback_max_us"`: float `>= 0.0`
- Counter window object (top-level for `feed`, nested `"high_rate"` and `"recovery_30hz"` with `"target_rate_hz"` for `load`):
  - `"start_steady_ns"`, `"end_steady_ns"`: integer ns
  - `"source_stats_start"`, `"source_stats_end"`: `{"frames_received", "frames_admitted", "discarded_layout", "discarded_stamp_basis", "discarded_admission", "transport_lost", "callback_ns_max", "callback_ns_total"}` (all non-null non-negative ints)
  - `"sub_stats_end"`: `{"frames_delivered", "queue_evictions", "frames_cleared"}` (non-negative ints)
  - `"match_time_ms"`, `"in_start_match_wait_ms"`: float `>= 0.0`
- `load`: `"high_rate"` (window with `"target_rate_hz": {limit_load_rate_hz}`), `"recovery_30hz"` (window with `"target_rate_hz": {limit_profile_frame_rate_hz}`), `"restored_rate_hz"` (float).
- `get_image`:
  - `"cold_calls"`: 10 objects `{"index": 0..9, "state_before": "kIdle", "state_after": "kIdle", "request_start_ns": <int>, "request_end_ns": <int>, "frames_received_before": <int>, "receive_seq": <int>, "width": 1296, "height": 1032, "pixel_format": "Mono8"}`
  - `"warm_calls"`: 10 objects `{"index": 0..9, "state_before": "kStreaming", "feed_open": true, "request_start_ns": <int>, "request_end_ns": <int>, "frames_received_before": <int>, "receive_seq": <int>, "width": 1296, "height": 1032, "pixel_format": "Mono8"}`
- `rtt`:
  - `"stopped_streaming"`: `false`
  - `"stopped_frames_received"`: `0`
  - `"stopped_calls"`: 50 objects `{"start_ns": <int>, "end_ns": <int>, "value": "Mono8"}`
  - `"streaming_window_start_ns"`, `"streaming_window_end_ns"`: integer ns (`end - start >= {limit_rtt_streaming_min_window_s} s`)
  - `"streaming_frames_received"`: integer `>= 10`
  - `"streaming_calls"`: 50 objects `{"start_ns": <int>, "end_ns": <int>, "value": "Mono8"}`
  - `"restored_rate_hz"`: float

### 5. Clean Code and Static Hygiene

- Compile cleanly with `-Wall -Wextra -Wpedantic` and C++23 with zero new warnings.
- Pass `clang-tidy` (`scripts/tidy.sh check`) and include audit (`scripts/audit-includes.sh`) with zero in-scope findings and zero unused includes.
- Handle SIGINT and SIGTERM cleanly so shutdown stops any active stream.
- Write clean C++ with zero suppressions.
