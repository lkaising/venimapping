## Task: implement design step 4

Read the design sections in "Your role". Read the current files in
`src/venimapping_camera/` in the worktree, the reference code, and the
frame API of step 3: `include/venimapping_camera/frame_source.hpp`,
`include/venimapping_camera/image_frame.hpp`, and
`src/frame_support/frame_fanout.hpp`. `FrameFanout` already has
`on_message(owner, fields, pixels)` and `set_transport_lost(total)`, so step
4 changes no step 3 file.

Then write these 5 files in the output root. Paths are relative to
`src/venimapping_camera/`. No other file changes.

1. `include/venimapping_camera/vimbax_frame_source.hpp`, new.
2. `src/vimbax_frame_source.cpp`, new.
3. `test/vimbax_frame_source_test.cpp`, new.
4. `package.xml`: add `<depend>sensor_msgs</depend>`. Add no other line,
   and change no other line.
5. `CMakeLists.txt`: see the CMake rules below.

## The adapter

Section 7 gives the adapter. These items are the most important:

1. The factory is
   `VimbaXFrameSource::create(rclcpp::Node&, const std::string& camera_namespace)`.
   It returns `Expected<std::unique_ptr<VimbaXFrameSource>>`. The node
   outlives the adapter. The adapter forbids copy and move. The factory
   maps each creation failure to `kSourceCreateFailed`.
2. An empty namespace returns `kSourceCreateFailed` before the factory
   makes the subscription. For other input, strip the trailing slashes and
   append `/image_raw`.
3. The reader QoS is BEST_EFFORT, KEEP_LAST 2, VOLATILE. A caller cannot
   change it.
4. The callback takes only `std::shared_ptr<const sensor_msgs::msg::Image>`.
   It uses the message as the owner and points the pixel span into its
   `data`, with no pixel copy. The stamp is
   `int64(sec) * 1,000,000,000 + nanosec`.
5. The adapter holds the production clock and `FrameFanout` by value in a
   private block in its source file.

The ROS 2 Jazzy source is at `/home/labuser/workspace/upstream/ros2-jazzy/src`.
Two facts from it decide the error paths:

1. `rclcpp/rclcpp/src/rclcpp/subscription_base.cpp:162-166`: rclcpp
   registers a user `message_lost_callback` outside the `try` block that
   catches `UnsupportedEventTypeException`. On an RMW without the event,
   the subscription creation throws. The design says to create the reader
   without the event in that case. So the adapter must catch the exception
   and create the subscription again without the callback.
2. `rclcpp/rclcpp/src/rclcpp/subscription_base.cpp:277-288`:
   `get_publisher_count()` throws on an rcl error. It does not return 0.
   The design says that `matched_publishers()` returns 0 when the call
   fails. So the adapter must catch the exception.

## Rules for `CMakeLists.txt`

These rules come from design section 12, "CMake layout". The runner checks
each one.

1. Step 4 adds one labeled block for
   `venimapping_camera_vimbax_frame_source`, with the label line
   `# --- venimapping_camera_vimbax_frame_source ---`. The library links
   `venimapping_camera_frame_api`, `rclcpp`, and `sensor_msgs`, and nothing
   else. Use `rclcpp::rclcpp` and `${sensor_msgs_TARGETS}`, as the gateway
   block does for its message package.
2. The block has its own
   `install(TARGETS venimapping_camera_vimbax_frame_source EXPORT export_${PROJECT_NAME} ARCHIVE DESTINATION lib LIBRARY DESTINATION lib RUNTIME DESTINATION bin)`
   call.
3. The block adds `test_vimbax_frame_source` with `ament_add_gtest` inside
   its own `if(BUILD_TESTING)` lines. The runner reads the gtest result file
   of the target by this name.
4. Step 4 adds `find_package(sensor_msgs REQUIRED)`. It adds no other
   `find_package`.
5. Step 4 is the only step that edits `ament_export_dependencies`. It adds
   `sensor_msgs`.
6. The shared
   `install(TARGETS venimapping_camera_gateway_api venimapping_camera_vimbax_gateway ...)`
   call and the `ament_export_targets` line do not change.
7. `src/frame_support/` stays private. The new library reaches it through
   a private include path `src/`, as `venimapping_camera_frame_api` does.
8. The diff from the run base only adds lines. The one exception is the
   `ament_export_dependencies` line. Do not change the file header or an
   existing block.

## The test cases

`test/vimbax_frame_source_test.cpp` makes a node and a
`SingleThreadedExecutor` on a test namespace, for example
`/acq_test_<pid>`. A test publisher uses RELIABLE, KEEP_LAST 10, VOLATILE,
like the driver. No camera and no driver are needed.

The runner checks these 9 gtest cases by name. Each one must exist with this
exact suite and case name, must run, and must pass. A missing, skipped, or
disabled case fails the run. The target holds no other case.

1. `Adapter.TopicName`: namespace `"/acq_test/"` gives the topic
   `/acq_test/image_raw`.
2. `Adapter.EmptyNamespace`: namespace `""` returns `kSourceCreateFailed`.
3. `Adapter.QosMatches`: `matched_publishers()` reaches 1 within 2 s with
   the RELIABLE publisher.
4. `Adapter.QosIsBestEffort`: the graph shows the reader with BEST_EFFORT,
   KEEP_LAST 2.
5. `Adapter.Conversion`: a 4 x 2 `mono8` message with a host stamp. The
   frame has the same width, height, step, encoding, `is_bigendian`,
   `tf_frame`, stamp in ns, and bytes.
6. `Adapter.SequenceAcrossDiscards`: one message before `open_admission`,
   two after. Sequences 1, 2, 3. Admitted frames carry 2 and 3.
7. `Adapter.StampBasis`: a message with stamp 12673 s.
   `discarded_stamp_basis` is 1.
8. `Adapter.NoPixelCopy`: a node with intra-process communication on. The
   test fills a `std::unique_ptr<Image>` and records `msg->data.data()`. It
   publishes the pointer. `frame.pixels().data()` equals the recorded
   address, and the span size equals `data.size()`. This case uses its own
   node. The other cases keep the DDS path.
9. `Adapter.TransportLostPresent`: with Cyclone DDS, `transport_lost` has a
   value.

Rules for the tests:

1. Do not set `ROS_DOMAIN_ID` or `ROS_AUTOMATIC_DISCOVERY_RANGE` in a test.
   The runner sets both before each test, so that the tests cannot reach
   the driver or another host.
2. Each test cleans up its nodes and executor threads. Each test that calls
   `rclcpp::init` also calls `rclcpp::shutdown`.
3. Each wait has a limit, so that a test fails at its limit and does not
   hang. Keep the limits of the design, for example 2 s in
   `Adapter.QosMatches`.
4. The runner runs `test_vimbax_frame_source` once in `colcon test` and
   then more times in a row. `test_repeat_runs` in `{H}/settings.json`
   gives the count. Each run must pass. So a case that waits
   for discovery or for a message must wait until the condition holds, with
   a limit. A fixed sleep is not enough.

## Compile rules

You cannot compile, and you cannot run the tests. So:

1. Write C++23 that builds cleanly with GCC 13 under `-Wall -Wextra
   -Wpedantic`. For example, mark unused parameters, compare signed and
   unsigned values with care, and give each switch over an enum a case for
   each value.
2. Do not use a library feature or a syntax that you are not sure GCC 13,
   its libstdc++, and rclcpp of ROS 2 Jazzy support. Check each rclcpp call
   in the ROS source.
3. Include each header that you use.

Write `{O}/implement-notes.md` with these parts:

1. Each file, and what it holds.
2. Each design item that you could not follow, and the reason.
3. Each part of the code that you are not sure compiles, and why.
4. The open questions for the reviewers.
