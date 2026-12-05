# Implement notes for step 4, VimbaX frame source

These notes cover the 5 files of design step 4. Paths are relative to `src/venimapping_camera/`.

## Files

### `package.xml`

The file adds one line, `<depend>sensor_msgs</depend>`, after the `rclcpp` line. No other line changes.

### `CMakeLists.txt`

The diff from the run base adds lines only, except the `ament_export_dependencies` line.

1. `find_package(sensor_msgs REQUIRED)` follows `find_package(vimbax_camera_msgs REQUIRED)`.
2. A new block with the label `# --- venimapping_camera_vimbax_frame_source ---` follows the `venimapping_camera_frame_api` block. The label line has dashes to column 80, as the other labels do.
3. The block builds `venimapping_camera_vimbax_frame_source` from `src/vimbax_frame_source.cpp`. The library links `venimapping_camera_frame_api` and `rclcpp::rclcpp` as PUBLIC, and `${sensor_msgs_TARGETS}` as PRIVATE.
4. The library reaches `src/frame_support/` through a PRIVATE include path `src/`.
5. The block has its own `install(TARGETS venimapping_camera_vimbax_frame_source EXPORT export_${PROJECT_NAME} ...)` call.
6. The block adds `test_vimbax_frame_source` with `ament_add_gtest` inside its own `if(BUILD_TESTING)` lines. The test links the library and `${sensor_msgs_TARGETS}` with the plain signature, as the other test targets do.
7. `ament_export_dependencies` adds `sensor_msgs`.
8. The shared `install(TARGETS venimapping_camera_gateway_api venimapping_camera_vimbax_gateway ...)` call, the `ament_export_targets` line, and the file header do not change.

### `include/venimapping_camera/vimbax_frame_source.hpp`

The header declares `VimbaXFrameSource`, a `final` class that implements `FrameSource`. It adds no other namespace-level name.

1. The public members are `create`, the 5 `FrameSource` overrides, the destructor, and the deleted copy and move operations.
2. The private part holds a forward declaration of the nested `Impl` block, a private constructor, and `std::unique_ptr<Impl> impl_`.
3. The header includes `rclcpp/node.hpp` for `rclcpp::Node&`, as the gateway header does. It does not include a `sensor_msgs` header.

### `src/vimbax_frame_source.cpp`

1. `image_topic` strips the trailing slashes and appends `/image_raw`, with the same rule as `gateway_support::make_client`.
2. `VimbaXFrameSource::Impl` holds the production clock, the `FrameFanout` by value, and the `rclcpp::Subscription`. The member order makes the reader go first at destruction, then the fan-out, then the clock.
3. The production clock is a class nested in `Impl`. `realtime_ns()` reads `std::chrono::system_clock`, and `steady_now()` reads `std::chrono::steady_clock`.
4. `create` returns `kSourceCreateFailed` for an empty namespace before it makes the reader. It maps each exception from the reader creation to `kSourceCreateFailed`, with the namespace and the exception text.
5. `create_reader` fixes the QoS at BEST_EFFORT, KEEP_LAST 2, VOLATILE in the default callback group. It registers a `message_lost` callback that stores `total_count` with `FrameFanout::set_transport_lost`.
6. `create_reader` sets `transport_lost` to 0 before it makes the reader. If rclcpp throws `rclcpp::UnsupportedEventTypeException`, it clears `transport_lost` and makes the reader again without the event. This follows `ros:ros2/rclcpp/rclcpp/src/rclcpp/subscription_base.cpp:162-166`.
7. The image callback takes only `std::shared_ptr<const sensor_msgs::msg::Image>`. It copies the layout, the encoding, `is_bigendian`, and `header.frame_id` into `ImageFrameFields`. The stamp is `int64(sec) * 1,000,000,000 + nanosec`. The fields `significant_bits`, `receive_seq`, and `stream_epoch` are 0.
8. The callback gives the message to `FrameFanout::on_message` as the owner, with a span over `message->data`. No pixel copy occurs.
9. `matched_publishers()` returns `get_publisher_count()` and returns 0 if that call throws. This follows `ros:ros2/rclcpp/rclcpp/src/rclcpp/subscription_base.cpp:277-288`.
10. `subscribe`, `open_admission`, `close_admission`, and `stats` forward to `FrameFanout`.

### `test/vimbax_frame_source_test.cpp`

The file holds the fixture `Adapter` and the 9 cases of the tier 2 table. The suite name in the gtest XML is `Adapter`.

1. `SetUp` calls `rclcpp::init`, and `TearDown` calls `rclcpp::shutdown`. Each case thus starts with a new DDS participant.
2. The test node is `adapter_test_<pid>` in the namespace `/acq_test_<pid>`. The adapter reads `/acq_test_<pid>/image_raw`, except in `Adapter.TopicName`.
3. The test publisher uses RELIABLE, KEEP_LAST 10, VOLATILE.
4. `Spinner` runs a `SingleThreadedExecutor` on its own thread with `spin_once(10 ms)` in a loop. Its destructor stops and joins the thread. Each case declares the spinner last, so the spinner stops before the source and the node go away.
5. The test does not set `ROS_DOMAIN_ID` or `ROS_AUTOMATIC_DISCOVERY_RANGE`.
6. Each wait polls every 5 ms up to a limit. No case uses a fixed sleep as its only wait.

| Case | Wait and limit | Checks |
|---|---|---|
| `Adapter.TopicName` | Graph shows the reader, 5 s | Namespace `"/acq_test/"` gives a reader of this node on `/acq_test/image_raw` |
| `Adapter.EmptyNamespace` | None | `create` returns `kSourceCreateFailed` |
| `Adapter.QosMatches` | `matched_publishers() == 1`, 2 s | The RELIABLE publisher matches the reader |
| `Adapter.QosIsBestEffort` | Graph shows the reader, 5 s | BEST_EFFORT, KEEP_LAST, depth 2, VOLATILE |
| `Adapter.Conversion` | Match 2 s, `take` 2 s | Width, height, step, encoding, `is_bigendian`, `tf_frame`, stamp in ns, and bytes |
| `Adapter.SequenceAcrossDiscards` | Match 2 s, discard 2 s, each `take` 2 s | Sequences 2 and 3 on the admitted frames. Totals 3 received, 2 admitted, 1 admission discard |
| `Adapter.StampBasis` | Match 2 s, discard 2 s | Stamp 12673 s gives `discarded_stamp_basis` 1, with 1 received and 0 admitted |
| `Adapter.NoPixelCopy` | Match 2 s, `take` 2 s | Own node with intra-process on. The frame span has the published address and size |
| `Adapter.TransportLostPresent` | None | `transport_lost` has a value, and the value is 0 |

`Adapter.Conversion` sets `is_bigendian` to 1. The default value is false, so a dropped field fails the check.

The cases wait for a match at both ends before the first publish. They publish one message at a time and wait for each result. Thus the KEEP_LAST 2 reader history cannot overwrite a message of a case.

## Design items that the code does not follow

No design value changes. These items differ from the design text or add a detail that the design does not give.

1. Link visibility of `sensor_msgs`. Design section 6 gives the link list but no visibility. The library links `sensor_msgs` as PRIVATE, because the installed header names no `sensor_msgs` type. The test target therefore links `${sensor_msgs_TARGETS}` itself.
2. `Adapter.TransportLostPresent` does not read the RMW name. The design says "with Cyclone DDS". A skip on another RMW is not allowed, and a read of the RMW name needs an `rmw` include that the package does not declare. The case fails with a message if the RMW rejects the event.
3. Wait limits. The design gives only the 2 s limit of `Adapter.QosMatches`. The graph waits use 5 s, because Cyclone DDS adds a local reader to the graph from its discovery thread. The message waits use 2 s. The match waits of the other cases use the same 2 s limit.
4. `Adapter.TopicName` uses the literal namespace `"/acq_test/"` of the design table, not a namespace with the process ID. The node name has the process ID, so the graph check finds the reader of this process only.
5. Destruction while the executor spins. The callbacks use the `Impl` block through `this`. The adapter does not guard a callback that runs during its destruction. The design stop order joins the executor before the adapter goes away, and the header comment states this rule.

## Parts that can fail to compile

I could not build. These parts have the highest risk.

1. `node.create_subscription<sensor_msgs::msg::Image>(topic, qos, on_message, options)` with an lvalue lambda and `rclcpp::SubscriptionOptions`. The template deduces `CallbackT` as a lambda reference and `AllocatorT` from the options. I expect it to compile, but I did not see this exact form in the rclcpp tests.
2. `Impl` is an aggregate with the member initializer `fanout{production_clock}`. `std::make_unique<Impl>()` value-initializes it. `FrameFanout` has no default constructor, so the build depends on the implicit default constructor of `Impl` using that initializer.
3. `EXPECT_EQ` on `rclcpp::ReliabilityPolicy`, `rclcpp::HistoryPolicy`, and `rclcpp::DurabilityPolicy`. These enums have no `operator<<`. gtest then prints the bytes of a value on a failure. I expect no compile error.
4. `publisher->publish(std::move(image))` with `std::unique_ptr<sensor_msgs::msg::Image>`. The overload needs the default deleter, which is the publisher deleter for `std::allocator`.
5. The designated initializers of `ImageFrameFields` name each field in declaration order. A reorder of the struct in a later step breaks this file.
6. The export of a static library with a PRIVATE `${sensor_msgs_TARGETS}` link. CMake writes `$<LINK_ONLY:...>` items into the export file. A consumer needs the `sensor_msgs` targets, and `ament_export_dependencies(... sensor_msgs)` makes the consumer find them.

## Open questions for the reviewers

1. `Adapter.QosIsBestEffort` reads the depth from the graph. The value comes from the Cyclone DDS builtin topic data of the local reader (`ros:ros2/rmw_cyclonedds/rmw_cyclonedds_cpp/src/rmw_node.cpp:924-926`, `:2290-2299`). I expect Cyclone DDS to give the full reader QoS for a local reader, but I did not confirm it in the Cyclone DDS source. If the history is absent, the case fails on the depth check.
2. Must `Adapter.TransportLostPresent` fail with a clear message when the RMW is not Cyclone DDS? That needs `rmw_get_implementation_identifier` and an `rmw` include.
3. Is PRIVATE the correct visibility for `sensor_msgs`, or must the block follow the gateway block and make each link PUBLIC?
4. Must `matched_publishers()` log the failure that it maps to 0? The design gives no log rule for the adapter, so the code does not log.
5. The namespace `"/"` gives the topic `/image_raw`. The design rejects only an empty namespace, and the gateway uses the same rule. Must the adapter also reject a namespace that is only slashes?
6. `Adapter.NoPixelCopy` waits for a DDS match before it publishes. Intra-process delivery does not need that match. The wait makes the case wait for the same state as the other cases. Is the extra wait acceptable?
