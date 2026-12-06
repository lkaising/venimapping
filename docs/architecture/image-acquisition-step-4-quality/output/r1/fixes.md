# Step 4 quality fixes, round 1

The round 1 audit has no `defect` finding. This task answers all 57 findings and applies each one. Paths are relative to `src/venimapping_camera/`.

| Finding | Status | Check | Code lines | Comment lines | What changed or why it was rejected |
|---|---|---|---:|---:|---|
| r1-1 | applied | Design section 7 lines 528-530 say to stop and join the executor before destruction. | 0 | -6 | `vimbax_frame_source.hpp`: the class comment is now one line that cites section 7. |
| r1-2 | applied | Design section 7 line 510 gives the node lifetime and the error code. | 0 | -1 | The `create` comment is now one line that cites section 7. |
| r1-3 | applied | The `Impl` lambdas capture `this` of the heap `Impl`, not the wrapper. | 0 | -1 | Deleted the comment above the four deleted members. The declarations stay. |
| r1-4 | applied | The catch in `matched_publishers` returns 0, as section 7 line 524 says. | 0 | -1 | Deleted the header comment. The catch keeps the r1-20 comment. |
| r1-5 | applied | The forward declaration and `std::unique_ptr<Impl>` show the pimpl. | 0 | -1 | Deleted the comment above `struct Impl`. |
| r1-6 | applied | `image_topic` was the only use of `kImageLeaf`. | -1 | 0 | `image_topic` returns `std::format("{}/image_raw", camera_namespace)`. |
| r1-7 | applied | Design section 7 line 517 gives the depth 2 reason. | 0 | -1 | The `kReaderDepth` comment is one line. |
| r1-8 | applied | `image_topic` uses the same loop as `make_client` in `vimbax_service_calls.hpp`. | 0 | -1 | Deleted the gateway comparison comment. |
| r1-9 | applied | `Clock` is used only as the `production_clock` member. | 0 | -1 | Deleted the linkage comment above `class Clock`. |
| r1-10 | applied | Design section 7 line 476 sets both `use_ros_time` and `use_sim_time`. | 0 | -1 | The `realtime_ns` comment cites section 7. |
| r1-11 | applied | Six spellings of `sensor_msgs::msg::Image`. `ConstSharedPtr` is the rosidl alias of `std::shared_ptr<const Image>`. | 0 | 0 | Added the `Image` alias in the anonymous namespace and used it in 6 places. The first `create_subscription` call now fits on one line, so the net is 0 and not +1. |
| r1-12 | applied | `FrameFanout` borrows the clock, and the reader callbacks use `fanout`. | 0 | -1 | One comment states both member order rules. |
| r1-13 | applied | `set_transport_lost` has one overload, with `std::optional<std::uint64_t>`. | 0 | 0 | `fanout.set_transport_lost(0)`. |
| r1-14 | applied | Jazzy `subscription_base.cpp` lines 162-166 add the handler outside the catches. | 0 | -2 | The catch comment is one line that cites the rclcpp lines. |
| r1-15 | applied | `int64 + uint32` gives `int64`, so the sum does not change. | 0 | 0 | Added `whole_seconds_ns`. `.host_stamp_ns` is one line. |
| r1-16 | applied | `image_frame.hpp` lines 29-32 give the three fields a default of 0. | -3 | 0 | Deleted the three zero designators in `on_image`. |
| r1-17 | applied | The message moves into `fanout.on_message` as the span owner. | 0 | -1 | The span comment is one line that cites section 7. |
| r1-18 | applied | `std::as_bytes` of a const vector span gives `std::span<const std::byte>`. | 0 | 0 | `const auto pixels`. |
| r1-19 | applied | `VimbaXCameraGateway::create` has no comment on its empty check. | 0 | -2 | Deleted the two comments above the empty namespace check. |
| r1-20 | applied | Design section 7 line 524 gives the zero fallback. | 0 | -1 | The catch comment is one line that cites section 7. |
| r1-21 | applied | The section 11 row for `Adapter.QosMatches` gives 2 s. | 0 | 0 | The `kMatchLimit` comment cites section 11. |
| r1-22 | applied | Review fix x3 chose 6 for the padded row. | 0 | -1 | The `kStep` comment is one line. |
| r1-23 | applied | Both name builders show `getpid()`. | 0 | -1 | Deleted the comment above `test_namespace`. |
| r1-24 | applied | Seven `make_source` calls passed `test_namespace()`. | +1 | 0 | Default argument `test_namespace()`. Seven calls are now `make_source(*node)`. The one-line signature is 102 columns, so each parameter has its own line. |
| r1-25 | applied | `call_checking_driver_error` tests `Expected` with `if (!response)`. | 0 | 0 | `if (!result)` in three helpers. |
| r1-26 | applied | `make_driver_publisher` sets the QoS that the comment listed. | 0 | -1 | Deleted the comment. |
| r1-27 | applied | Review fix x6 gives the deadline rule. | 0 | -1 | The `wait_until` comment is one line that cites section 11. |
| r1-28 | applied | Both `std::min` arguments are steady clock time points in nanoseconds. | -1 | 0 | `deadline`, `checked_at`, and no `next_check`. |
| r1-29 | applied | NoPixelCopy passes 2 readers and the other cases pass 1. | 0 | -1 | The `wait_for_match` comment is one line. |
| r1-30 | applied | Both callers use only the first match. | -1 | -1 | `find_graph_reader` with `std::ranges::find_if` and a ternary return. |
| r1-31 | applied | `std::string` assigns from a type that converts to `std::string_view`. | 0 | 0 | `image->header.frame_id = kTfFrame`. |
| r1-32 | applied | Each case declares the `Spinner` after the source. | 0 | -1 | The `Spinner` comment is one line that cites section 7. |
| r1-33 | applied | The `kSpinSlice` comment gives the stop reason. | 0 | -1 | Deleted the constructor comment. |
| r1-34 | applied | The constructor always assigns `thread_`, and nothing moves or detaches it. | -2 | 0 | `~Spinner` calls `thread_.join()` with no `joinable()` test. |
| r1-35 | applied | `found` had one use, and the topic appeared twice. | 0 | 0 | `topic` constant and `wait_until` inside `EXPECT_TRUE`. |
| r1-36 | applied | Review fix x2 checks stay in the case. | 0 | -2 | Deleted the two `QosMatches` comments. |
| r1-37 | applied | `matched` had one use. | 0 | 0 | `EXPECT_TRUE(wait_for_match(...))`. The message needs 4 lines at 100 columns, so the net is 0 and not -1. |
| r1-38 | applied | `test_topic()` ran in each poll and in the message. | 0 | 0 | `topic` constant in `QosIsBestEffort`. |
| r1-39 | applied | Each `epoch` had one use. `SequenceAcrossDiscards` uses its `epoch` twice and did not change. | -2 | 0 | `open_admission` goes straight into `admitted_stamp`. |
| r1-40 | applied | The `StampBasis` counter checks show the reason. | 0 | -1 | Deleted the comment. |
| r1-41 | applied | Jazzy `intra_process_manager.hpp` lines 243-248 share one message with const readers. | 0 | -4 | One comment above `delivered` and one short comment before the weak check. |
| r1-42 | applied | `seen` had four uses, all for the observer. | +1 | 0 | `observer_received`. The wait line would be 101 columns, so it takes 3 lines. |
| r1-43 | applied | `pixels()` returns `std::span<const std::byte>`, the type of `std::as_bytes`. | -1 | 0 | `published_pixels` span. The two `EXPECT_EQ` calls stay. |
| r1-44 | applied | Review fix x1 separates the counter and the handler. | 0 | -1 | The comment is one line that cites section 11. |
| r1-45 | applied | Jazzy `callback_group.hpp` lines 147-152 pass a `SubscriptionBase::SharedPtr`. | -1 | 0 | `group` binding and a generic lambda. |
| r1-46 | applied | The file also builds the frame API, the frame source, and tests. | 0 | 0 | New banner purpose. Banner lines do not count. |
| r1-47 | applied | The INTERFACE target shows the header-only contract. | 0 | -2 | Deleted the block comment. |
| r1-48 | applied | The gateway header includes the PUBLIC dependencies. | 0 | -3 | Deleted the block comment. |
| r1-49 | applied | Only `src/vimbax_camera_gateway.cpp` includes `gateway_support/` headers, and GCC finds them next to the includer. | -2 | 0 | Deleted the gateway PRIVATE `src` include directory. Q9 lists this private removal. |
| r1-50 | applied | No target links the probe. | 0 | -1 | Deleted the probe comment. |
| r1-51 | applied | The gateway links `rclcpp::rclcpp` PUBLIC. | -2 | 0 | The probe links only `venimapping_camera_vimbax_gateway`. Q9 lists this private removal. |
| r1-52 | applied | Jazzy `ament_add_gtest_executable.cmake` lines 53-59 use the plain signature. | 0 | -2 | One comment line in the `test_acquisition_error` block. |
| r1-53 | applied | Both targets set the `src` include path. | 0 | -2 | Deleted the block comment. |
| r1-54 | applied | The line is 88 columns. | -1 | 0 | One-line PUBLIC link call. |
| r1-55 | applied | The link items show the visibility rules. | 0 | -4 | Deleted the block comment. |
| r1-56 | applied | The line is 79 columns. | -1 | 0 | One-line `add_library`. |
| r1-57 | applied | `install(DIRECTORY include/ ...)` shows the rule. | 0 | -2 | Deleted the block comment. |

## Totals

| Group | Code lines | Comment lines |
|---|---:|---:|
| Production | -4 | -21 |
| Tests | -6 | -16 |
| CMake | -6 | -16 |

## Differences from the expected deltas

1. r1-11 gives 0 code lines and not +1. The alias makes the first `create_subscription` call fit on one line.
2. r1-24 gives +1 code line and not 0. The signature with the default is 102 columns. Each parameter has its own line, as in `VimbaXCameraGateway::create` in `vimbax_camera_gateway.hpp`.
3. r1-37 gives 0 code lines and not -1. The failure message needs 4 lines at 100 columns.
4. r1-42 gives +1 code line and not 0. The renamed wait line is 101 columns.

## Notes for the next audit

1. `vimbax_frame_source.cpp`, `Impl::create_reader`: the `on_message` lambda now fits on one line of 90 columns. That removes 2 code lines.
2. `vimbax_frame_source.cpp`, `Impl::create_reader`: the comment "BEST_EFFORT, because a RELIABLE reader can block the driver in publish (T9)." repeats design section 7. It can cite section 7 or go.
3. `vimbax_frame_source_test.cpp`: the comment "The driver publisher depth." above `kDriverDepth` repeats the name.
4. `vimbax_frame_source_test.cpp`: `TransportLostPresent` uses `const std::string topic = test_topic();` and `QosIsBestEffort` now uses `const auto topic = test_topic();`. One form for both is clearer.
5. `vimbax_frame_source.cpp` does not include `<expected>`. Step 4 review fix x7 added it, and the include audit removed it before this round. The include audit decides, so this task did not add it back.
6. I did not compile, run the tests, or run clang-format. The tool policy of this session blocked a read-only `clang-format --dry-run`. I checked the 100-column limit with a search for lines longer than 100 characters.
