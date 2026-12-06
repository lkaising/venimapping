# Step 4 quality fixes, round 2

| Finding | Status | Check | Code lines | Comment lines | What changed or why it was rejected |
|---|---|---|---:|---:|---|
| r2-1 | applied | Compared the banner with the one-line Purpose in `vimbax_camera_gateway.cpp`. | 0 | 0 | Put the adapter Purpose on one line. The banner is outside the code and comment counts. |
| r2-2 | applied | Read the QoS reasons in design section 7 and found the sole use of `kReaderDepth` in `create_reader`. | 0 | -1 | Replaced the two QoS comments with one section 7 citation above the reader QoS. |
| r2-3 | applied | Checked that GCC 13 libstdc++ defines `system_clock::duration` as `std::chrono::nanoseconds`. | -2 | 0 | Used direct nanosecond construction in `realtime_ns` to return the same count in one line. |
| r2-4 | applied | Read the ROS QoS setters and both `create_subscription` paths, including the retry without the loss event. | -1 | 0 | Initialized a const QoS value in one line. Both reader paths get BEST_EFFORT, KEEP_LAST 2, and VOLATILE. |
| r2-5 | applied | Read the lambda and its two calls through `create_subscription`. Checked the repo's clang-format settings. | -2 | 0 | Put the callback on one line. It still moves the same const shared pointer into `on_image`. |
| r2-6 | applied | Checked the RMW `size_t` field and the mutex-protected `std::optional<std::uint64_t>` setter in `FrameFanout`. | 0 | 0 | Passed the RMW total directly to `set_transport_lost`. The optional still holds the same count. |
| r2-7 | applied | Read the signed seconds and unsigned nanoseconds types in `Time.msg` and checked the 64-bit product and sum. | -1 | 0 | Put the stamp arithmetic in `host_stamp_ns`. The signed 64-bit multiplier widens the seconds before multiplication. |
| r2-8 | applied | Compared the test banner with the one-line Purpose in `gateway_support/vimbax_service_calls.cpp`. | 0 | 0 | Put the test Purpose on one line and kept the RELIABLE test publisher and driver-free setup in the text. |
| r2-9 | applied | Read both uses of `kDriverDepth` in the test publisher and the `NoPixelCopy` observer reader. | 0 | -1 | Removed the comment that repeats `kDriverDepth`. Both uses still set KEEP_LAST 10. |
| r2-10 | applied | Read `Adapter::SetUp` and `Adapter::TearDown`, which pair `rclcpp::init` with `rclcpp::shutdown`. | 0 | -1 | Removed the fixture comment that describes the init and shutdown calls. |
| r2-11 | applied | Found one `test_node_name` caller and compared the name, namespace, and options passed to the node. | -3 | 0 | Moved the PID-based name into `make_node` and removed the single-use function. |
| r2-12 | applied | Followed the success and error paths through gtest's `EXPECT_TRUE` and GCC 13's rvalue `expected::value_or`. | -3 | 0 | Used `EXPECT_TRUE` and `value_or` in `make_source`. Success moves the source pointer. A failure reports the error once and returns null. |
| r2-13 | applied | Read the `reliable` and `durability_volatile` setters and checked the test publisher profile against design section 11. | -1 | 0 | Initialized the test publisher QoS in one line with RELIABLE, KEEP_LAST 10, and VOLATILE. |
| r2-14 | applied | Read the subscription result type and followed both result paths. Checked the caller assertions for the returned pointer. | -3 | 0 | Used `EXPECT_TRUE` and `value_or` in the test `subscribe` helper. Success moves the subscription pointer. A failure reports the error once and returns null. |
| r2-15 | applied | Checked the GCC 13 clock duration and traced `host_now_ns` to `admitted_stamp` and `SequenceAcrossDiscards`. | -2 | 0 | Used direct nanosecond construction in `host_now_ns` to keep the epoch count in one line. |
| r2-16 | applied | Read `admitted_stamp` and confirmed that `std::max` already makes the stamp exceed the epoch boundary. | 0 | -1 | Removed the comment above `admitted_stamp`. The formula still selects the larger of host time and boundary plus one. |
| r2-17 | applied | Read GCC 13's range fill and checked the 12 bytes and the padded rows required by review fix x3. | -2 | 0 | Replaced the index loop with `std::ranges::iota`. The payload still contains bytes `0x10` through `0x1B`. Moved the existing comment above the call. |
| r2-18 | applied | Followed the error, empty result, and frame paths through `take_frame` and its callers. | -2 | 0 | Used `EXPECT_TRUE` for the empty result check. The early return still reports an error once without checking the optional. |
| r2-19 | applied | Checked `jthread` shutdown, executor member order, deleted executor copy operations, and every `Spinner` lifetime. | -10 | 0 | Used `std::jthread` to stop and join the spin thread before executor destruction. The executor member prevents copying or moving `Spinner`. |
| r2-20 | applied | Checked the task's GCC-only rule and the three warning options that GCC already received. | -2 | 0 | Removed the compiler guard around the existing warning options. |
| r2-21 | applied | Compared the three private include paths with CMake 3.20 relative path resolution and design section 12. | -3 | 0 | Used relative `src` in the three PRIVATE include calls. Each path still resolves to the package's `src` directory. |
| r2-22 | applied | Compared the header install arguments, including the trailing directory slash and the `*.hpp` pattern. | -1 | 0 | Put the header install call on one line. The source, destination, and pattern are identical. |
| r2-23 | applied | Checked the probe install arguments and the separate gateway library install call against the section 12 layout. | -1 | 0 | Put the probe install call on one line. Its destination is still `lib/${PROJECT_NAME}`. |

## Notes for the next audit

- The `image_topic` slash loop follows `make_client` in `vimbax_service_calls.hpp` and the shared name rule in design section 7.
  The shorter expression that the audit considered relies on unsigned wraparound for all-slash input.
- The header keeps the executor rule above the class and the node lifetime rule above `create`.
  This follows `vimbax_camera_gateway.hpp`, which puts each rule at the declaration it governs.
