# Step 8 camera feed probe

## Command line

`camera_feed_probe --help` lists seven modes before ROS starts.
The probe checks `--mode` before ROS starts.
Without `--mode`, the probe requires `--ros-args` and checks the ROS parameter `mode` immediately after node creation.
An invalid mode stops the probe before gateway creation.

| Option | Effect |
| --- | --- |
| `--ros-args --params-file PATH` | Loads the eight profile parameters from `acquisition_profile.yaml`. |
| `--camera-namespace NS` | Overrides `camera_namespace`, which defaults to `/vimbax_camera`. |
| `--expected-settings-file PATH` | Sets the expected driver path. The default is `camera_settings.xml` beside the profile file. |
| `--duration SECONDS` | Overrides the integer or double ROS parameter `duration`. The feed window lasts at least 30 s. |
| `--driver-log PATH` | Supplies the ROS console timestamps and missing frame counts for `stamps`. |
| `--attempt-id ID` | Copies the ID into `attempt_id`. |
| `--output PATH` | Writes and closes the JSON file before exit. Without this option, the probe prints JSON to standard output. |

## Measurements

| Mode | Measurement |
| --- | --- |
| `bringup` | Nine ordered checks cover driver parameters, graph, uncorrected profile, first frame, host stamp and shutdown. A profile difference prevents the start. |
| `feed` | A four-frame queue receives 30 Hz images. The probe logs state changes, outage delay and the first sequence of each epoch. |
| `load` | The runner sets `profile.acquisition_frame_rate:=69.71556` for 30 s. A second controller runs at 30 Hz for 10 s after 150 ms of quiet. |
| `get_image` | Ten cold calls leave at least 2 s between requests. Ten warm calls share a stream with a separate feed consumer. |
| `rtt` | The runner sets `profile.acquisition_frame_rate:=69.7`. The probe times 50 stopped and 50 streaming `PixelFormat` reads and reports the median and p95. |
| `stamps` | A reliable depth-10 reader records device and DDS timestamps at 30 and 69.7 Hz. Each 30 s run includes another second after stop. |
| `wedge` | One controller survives the driver restart. The probe logs status every second and retries every 2 s. Recovery requires a higher epoch and 29 to 31 Hz for 10 s. |

The 120 s unplug check uses `--ros-args -p mode:=feed -p duration:=120`.
An unplug can fail the continuous rate check even when the log shows recovery.
Cold call timing ends before the worker stops the stream.
The streaming RTT window lasts at least 1.5 s.
A median increase above 5 ms sets `step_9a_triggered`.

The stamp check requires `use_ros_time=false` on the driver.
It assigns each driver gap line to one adjacent DDS timestamp pair.
Missing log evidence, ambiguous pairs or incompatible clocks make the result inconclusive.
Condition 1 requires no gaps and a delta spread within half a period.
Condition 2 requires at least one driver gap and matching device counts.
A reader gap makes condition 2 inconclusive.
Each condition has its own result because the stamp run measures both conditions without gating the probe on either result.

## Single-node thread order

1. The main thread creates one node, the gateways, the asynchronous parameter client and the frame source.
2. The main thread binds the probe gateway once. Each controller has a separate gateway.
3. The probe times the first publisher match from frame source creation with 10 ms polls and a 5 s limit.
4. The main thread creates the controller before it starts the single-threaded executor.
5. After the executor starts spinning, the controller worker binds its gateway once.
6. The probe stops each consumer and closes each feed before controller shutdown.
7. The main thread checks camera status after shutdown while the executor still handles replies.
8. The main thread cancels and joins the executor before it destroys the controllers, adapters, client and node.
9. The main thread calls `rclcpp::shutdown()` last.

The load phases share the frame source and executor.
The probe creates both load gateways before the executor starts.
The stamp run uses the probe gateway and a raw subscription without a controller.
The probe checks for pending SIGINT and SIGTERM signals so ROS can still handle stop replies.

## JSON contract

Schema version 1 includes `mode`, `attempt_id`, `passed`, `error`, `error_kind`, `clean_shutdown_ok` and `status_after_close_streaming`.
Success leaves both error fields empty.
Failure records the error and its category.
If the status call fails, `status_after_close_known` stays false.
The probe records integer nanoseconds and uses only finite JSON numbers.

The feed window records source counters before opening the feed.
The probe records the end time, subscription counters and source counters before closing the feed.
Delivery counts include pushes that the queue later evicts or clears.
The load result separates `high_rate` and `recovery_30hz`.
The load, RTT and stamp checks read back the restored 30 Hz rate.

## Offline checks

GCC 13 compiled and linked the probe in memory with C++23 and the existing camera libraries.
The compile used `-Wall -Wextra -Wpedantic`.
Clang-tidy 20 found no probe issues with the repository configuration.
Removing any one of the eight includes caused a syntax check to fail.
The Step 8 CMake and suppression checks passed.
Compile-time checks covered timestamp parsing, the 1.5-period threshold, gap rounding, ambiguous evidence and missing logs.

The full tidy and include scripts write outside the three allowed files.
I ran the probe checks directly.
The sandbox denied execution of the in-memory binary.
Automatic approval review rejected the offline retry with `approval request failed`.
The harness still needs to run the CLI and hardware checks.
I did not start the driver or open the camera.
