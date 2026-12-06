# Step 4 quality audit, round 1

## src/venimapping_camera/include/venimapping_camera/vimbax_frame_source.hpp

### Review index

- Line 17, `VimbaXFrameSource class` (r1-1).
- Line 28, `VimbaXFrameSource::create` (r1-2).
- Line 32, `VimbaXFrameSource::~VimbaXFrameSource` (no finding).
- Line 35, `VimbaXFrameSource copy constructor` (r1-3).
- Line 36, `VimbaXFrameSource move constructor` (r1-3).
- Line 37, `VimbaXFrameSource copy assignment` (r1-3).
- Line 38, `VimbaXFrameSource move assignment` (r1-3).
- Line 40, `VimbaXFrameSource::subscribe` (no finding).
- Line 43, `VimbaXFrameSource::matched_publishers` (r1-4).
- Line 44, `VimbaXFrameSource::open_admission` (no finding).
- Line 45, `VimbaXFrameSource::close_admission` (no finding).
- Line 46, `VimbaXFrameSource::stats` (no finding).
- Line 50, `VimbaXFrameSource::Impl declaration` (r1-5).
- Line 52, `VimbaXFrameSource private constructor` (no finding).

### Findings

#### r1-1 · comments · Line 17, `VimbaXFrameSource class`

Seven lines above the class repeat the reader lifetime, QoS, and executor rules of section 7.

Replace lines 17 to 23 with `// Stop and join the node's executor before destruction. See design section 7.`

The comment keeps the shutdown action at the class. The source still explains the reasons for BEST_EFFORT and reader depth 2.

Expected line change is 0 code and -6 comment.

Section 7 requires the executor to stop and join before adapter destruction.

Reference model is `src/venimapping_camera/include/venimapping_camera/vimbax_camera_gateway.hpp`, `VimbaXCameraGateway`.

#### r1-2 · comments · Line 26, `VimbaXFrameSource::create`

The factory comment mixes the caller's node lifetime duty with callback group and error details from the design.

Replace lines 26 to 27 with `// The node must outlive the adapter. See design section 7.`

The declaration keeps the caller's lifetime duty. Section 7 gives the callback group and section 9 gives the creation error.

Expected line change is 0 code and -1 comment.

The caller-owned node must outlive the adapter.

Reference model is `src/venimapping_camera/include/venimapping_camera/vimbax_camera_gateway.hpp`, `VimbaXCameraGateway::create`.

The gateway factory uses three comment lines for lifetime and creation outcomes. The explicit step 4 header rule allows one line. Keep the reference's caller lifetime emphasis and cite section 7.

#### r1-3 · comments · Line 34, `VimbaXFrameSource deleted special members`

The comment describes the wrapper's address. The callbacks capture the heap-allocated `Impl`. The four deleted declarations already show the restriction.

Delete the comment above the four deleted special members. Keep all four declarations in place.

Section 7 pins the adapter. The declarations enforce that rule, and the class comment covers executor shutdown.

Expected line change is 0 code and -1 comment.

#### r1-4 · comments · Line 42, `VimbaXFrameSource::matched_publishers`

The header repeats the zero fallback specified in section 7 and shown by the return in the catch.

Delete the comment above `matched_publishers`. Keep the explanation at the catch as specified by r1-20.

The declaration and zero fallback stay the same. The catch keeps the reason the worker can use zero.

Expected line change is 0 code and -1 comment.

#### r1-5 · comments · Line 49, `VimbaXFrameSource::Impl declaration`

The comment explains where to find a pimpl definition. The forward declaration and `std::unique_ptr<Impl>` already show the arrangement.

Delete the comment above `struct Impl;`. Keep the declaration and member in their current positions.

The installed header still hides the fan-out and subscription types. The private constructor and field keep their types.

Expected line change is 0 code and -1 comment.

## src/venimapping_camera/src/vimbax_frame_source.cpp

### Review index

- Line 24, `kReaderDepth` (r1-7).
- Line 31, `image_topic` (r1-6, r1-8).
- Line 44, `VimbaXFrameSource::Impl::Clock` (r1-9).
- Line 46, `VimbaXFrameSource::Impl::Clock::realtime_ns` (r1-10).
- Line 55, `VimbaXFrameSource::Impl::Clock::steady_now` (no finding).
- Line 61, `VimbaXFrameSource::Impl declarations and members` (r1-11, r1-12).
- Line 71, `VimbaXFrameSource::Impl::create_reader` (r1-11, r1-13, r1-14).
- Line 77, `Image callback lambda` (r1-11).
- Line 82, `Loss event callback lambda` (no finding).
- Line 100, `VimbaXFrameSource::Impl::on_image` (r1-11, r1-15, r1-16, r1-17, r1-18).
- Line 123, `VimbaXFrameSource::create` (r1-19).
- Line 153, `VimbaXFrameSource private constructor` (no finding).
- Line 158, `VimbaXFrameSource::~VimbaXFrameSource` (no finding).
- Line 160, `VimbaXFrameSource::subscribe` (no finding).
- Line 166, `VimbaXFrameSource::matched_publishers` (r1-20).
- Line 177, `VimbaXFrameSource::open_admission` (no finding).
- Line 182, `VimbaXFrameSource::close_admission` (no finding).
- Line 187, `VimbaXFrameSource::stats` (no finding).

### Findings

#### r1-6 · reduction · Line 22, `image_topic`

`kImageLeaf` only supplies `image_raw` to this function. The name sends the reader away from the format string to find the topic leaf.

Delete the `kImageLeaf` definition. Return `std::format("{}/image_raw", camera_namespace)` after the trailing slash loop.

The format keeps the same separator and leaf. The loop still strips all trailing slashes, including for a namespace made only of slashes.

Expected line change is -1 code and 0 comment.

Reference model is `src/venimapping_camera/src/gateway_support/vimbax_service_calls.hpp`, `make_client`.

Checklist 3 favors removing one-use names and shorter algorithms. The reference keeps a leaf parameter for many services and strips slashes with a direct loop. This adapter has one leaf, so inline it and keep the loop.

#### r1-7 · comments · Line 24, `kReaderDepth`

The second depth comment repeats the loss accounting rules of section 7. The first comment gives the reason for the fixed depth.

Replace lines 24 to 25 with `// Depth 2 gives the executor one extra unread DDS sample. See design section 7.`

The comment keeps the reason for depth 2. The constant and the BEST_EFFORT rule in `create_reader` stay in place.

Expected line change is 0 code and -1 comment.

Section 7 selects depth 2 to allow one more unread DDS sample.

#### r1-8 · comments · Line 30, `image_topic`

The gateway comparison names neither the rule nor a constraint. The suffix loop and format show the name rule directly.

Delete the comment above `image_topic`. Keep the loop and the factory's empty namespace check.

The same namespaces still produce the same ROS topic strings. The function remains private to the source file.

Expected line change is 0 code and -1 comment.

Reference model is `src/venimapping_camera/src/gateway_support/vimbax_service_calls.hpp`, `make_client`.

#### r1-9 · comments · Line 43, `VimbaXFrameSource::Impl::Clock`

The comment discusses a possible anonymous namespace placement. `Clock` already sits inside `Impl`, where the implementation uses it.

Delete the comment above `class Clock`. Keep the nested type and its base class.

The type keeps its scope and linkage. The clock and fan-out still use the same virtual calls.

Expected line change is 0 code and -1 comment.

#### r1-10 · comments · Line 48, `VimbaXFrameSource::Impl::Clock::realtime_ns`

The comment makes the driver clock depend only on `use_ros_time`. Section 7 also sets `use_sim_time` to false.

Replace lines 48 to 49 with `// See design section 7 for the host CLOCK_REALTIME stamp basis.`

The citation preserves the reason for `system_clock` and leads to both driver settings. The epoch and return units stay the same.

Expected line change is 0 code and -1 comment.

Section 7 uses the host CLOCK_REALTIME basis for the driver stamp and admission boundary.

#### r1-11 · types · Line 62, `VimbaXFrameSource::Impl image types`

The source spells the ROS image type in six places. The three callback pointer types also spell out identical ownership.

Define `using Image = sensor_msgs::msg::Image;` in the `.cpp` anonymous namespace. Use `Image` in `Subscription` and both `create_subscription` calls. Use `Image::ConstSharedPtr` in the declaration, definition, and lambda parameter for the image callback.

The Jazzy message alias names `std::shared_ptr<const Image>`. rclcpp still selects the const shared message callback, and no public name changes.

Expected line change is 1 code and 0 comment.

One alias removes six long message type spellings and gives the same name to the callback, reader field, and creation calls.

Reference model is `src/venimapping_camera/include/venimapping_camera/vimbax_camera_gateway.hpp`, `VimbaXCameraGateway private ClientPtr alias`.

#### r1-12 · comments · Line 64, `VimbaXFrameSource::Impl member order`

Two comments explain the destruction order of three adjacent members. One line can state both lifetime rules at the declaration group.

Replace the comment at line 64 with `// The clock outlives the fan-out. Destroy the reader before the fan-out.` Delete the comment at line 67.

The comment keeps both lifetime rules. The order of `production_clock`, `fanout`, and `subscription` stays the same.

Expected line change is 0 code and -1 comment.

FrameFanout borrows the clock. The reader uses fan-out state in its callbacks.

#### r1-13 · reduction · Line 87, `VimbaXFrameSource::Impl::create_reader`

The zero initialization spells `std::uint64_t` again. The only `set_transport_lost` signature already fixes the optional total type.

Use `fanout.set_transport_lost(0);` at the same point before subscription creation. Keep the `std::nullopt` call in the catch.

The argument still constructs a present `std::optional<std::uint64_t>` with value zero. The event registration and update order stay the same.

Expected line change is 0 code and 0 comment.

#### r1-14 · comments · Line 92, `VimbaXFrameSource::Impl::create_reader`

Three lines under the catch repeat the retry path and describe support behavior without pointing to the rclcpp code.

Replace lines 92 to 94 with `// Jazzy propagates unsupported message_lost registration. See subscription_base.cpp:162-166.`

The citation explains the catch. The same exception still clears the count and retries with the default event options.

Expected line change is 0 code and -2 comment.

Jazzy registers the supplied message_lost handler outside the catches for unsupported default events.

Reference model is `ros2/rclcpp/rclcpp/src/rclcpp/subscription_base.cpp:136-166`, `SubscriptionBase::bind_event_callbacks`.

#### r1-15 · readability · Line 102, `VimbaXFrameSource::Impl::on_image`

The timestamp expression casts both message parts and continues across two aggregate lines. Only seconds need a cast before multiplication.

After binding `stamp`, add `const auto whole_seconds_ns = static_cast<std::int64_t>(stamp.sec) * kNanosecondsPerSecond;`. Set `.host_stamp_ns = whole_seconds_ns + stamp.nanosec,` on one line.

Both stamp components still add in `std::int64_t`. That type represents every `uint32_t` nanosecond and the scaled range of `int32_t` seconds.

Expected line change is 0 code and 0 comment.

Reference model is `src/venimapping_camera/src/gateway_support/vimbax_response_conversion.cpp`, `to_camera_status`.

Checklist 2 favors splitting long functions. The reference keeps the field projection together in `to_camera_status`. Keep the image field projection together in `on_image`.

#### r1-16 · reduction · Line 110, `VimbaXFrameSource::Impl::on_image`

The three fields that the fan-out fills already default to zero in `ImageFrameFields`. This aggregate repeats each default.

Delete the designated initializers for `significant_bits`, `receive_seq`, and `stream_epoch`. Keep the other field initializers.

The default member initializers still supply zero at the call boundary. The fan-out still writes the sequence, epoch, and bit depth.

Expected line change is -3 code and 0 comment.

#### r1-17 · comments · Line 117, `VimbaXFrameSource::Impl::on_image`

The two lines restate the span construction and call. The rule worth keeping is that the message owns the bytes for the frame's lifetime.

Use `// The received message keeps the frame's pixel span alive. See design section 7.`

The comment keeps the ownership rule. The span still points into the message passed to the fan-out.

Expected line change is 0 code and -1 comment.

A retained frame shares the received message owner and can outlive the reader and node.

#### r1-18 · types · Line 119, `VimbaXFrameSource::Impl::on_image`

`std::as_bytes` already shows that this expression returns a read-only byte span. The declaration repeats the whole type.

Use `const auto pixels = std::as_bytes(std::span{message->data});`. Keep the span creation before the call that moves the message.

The deduced span has the same byte type and dynamic extent. It still reads the same message data before the owner moves.

Expected line change is 0 code and 0 comment.

#### r1-19 · comments · Line 127, `VimbaXFrameSource::create`

Two lines explain the empty namespace guard that the condition, diagnostic, and topic builder already show.

Delete the two comments above the empty namespace check. Keep the check before `Impl` allocation and reader creation.

Empty input still returns the same acquisition code and diagnostic. No reader can be made on that path.

Expected line change is 0 code and -2 comment.

Reference model is `src/venimapping_camera/src/vimbax_camera_gateway.cpp`, `VimbaXCameraGateway::create`.

#### r1-20 · comments · Line 171, `VimbaXFrameSource::matched_publishers`

The catch comment takes two lines to explain how the worker uses zero. Section 7 already specifies the fallback.

Use `// Zero keeps the worker in its match wait. See design section 7.` in place of lines 171 to 172. Keep this explanation at the catch when applying r1-4.

The worker still sees zero when the count throws. Successful counts still pass through without changes.

Expected line change is 0 code and -1 comment.

Section 7 uses zero when the RMW publisher count fails.

## src/venimapping_camera/test/vimbax_frame_source_test.cpp

### Review index

- Line 24, `kMatchLimit` (r1-21).
- Line 41, `kStep` (r1-22).
- Line 51, `Adapter::SetUp` (no finding).
- Line 52, `Adapter::TearDown` (no finding).
- Line 56, `test_namespace` (r1-23).
- Line 61, `test_node_name` (no finding).
- Line 66, `test_topic` (no finding).
- Line 71, `make_node` (no finding).
- Line 76, `make_source` (r1-24, r1-25).
- Line 88, `make_driver_publisher` (r1-26).
- Line 95, `subscribe` (r1-25).
- Line 108, `wait_until` (r1-27, r1-28).
- Line 127, `wait_for_match` (r1-29).
- Line 131, `Two-sided match predicate` (r1-29).
- Line 137, `find_reader` (r1-30).
- Line 148, `host_now_ns` (no finding).
- Line 156, `admitted_stamp` (no finding).
- Line 161, `make_image` (r1-31).
- Line 194, `Spinner class` (r1-32).
- Line 196, `Spinner::Spinner` (r1-33).
- Line 200, `Executor thread lambda` (r1-33).
- Line 207, `Spinner::~Spinner` (r1-34).
- Line 215, `Spinner copy constructor` (no finding).
- Line 216, `Spinner move constructor` (no finding).
- Line 217, `Spinner copy assignment` (no finding).
- Line 218, `Spinner move assignment` (no finding).
- Line 226, `Adapter.TopicName` (r1-30, r1-35).
- Line 232, `TopicName graph predicate` (r1-30, r1-35).
- Line 238, `Adapter.EmptyNamespace` (no finding).
- Line 247, `Adapter.QosMatches` (r1-24, r1-36, r1-37).
- Line 263, `Adapter.QosIsBestEffort` (r1-24, r1-30, r1-38).
- Line 270, `QosIsBestEffort graph predicate` (r1-30, r1-38).
- Line 283, `Adapter.Conversion` (r1-22, r1-24, r1-39).
- Line 314, `Adapter.SequenceAcrossDiscards` (r1-24).
- Line 326, `SequenceAcrossDiscards discard predicate` (no finding).
- Line 346, `Adapter.StampBasis` (r1-24, r1-40).
- Line 358, `StampBasis discard predicate` (no finding).
- Line 368, `Adapter.NoPixelCopy` (r1-24, r1-39, r1-41, r1-42, r1-43).
- Line 386, `NoPixelCopy observer callback` (r1-42).
- Line 405, `NoPixelCopy observer predicate` (r1-42).
- Line 414, `Adapter.TransportLostPresent` (r1-24, r1-44, r1-45).
- Line 430, `TransportLostPresent reader predicate` (r1-45).

### Findings

#### r1-21 · comments · Line 23, `kMatchLimit`

The match limit comment repeats how the other cases call `wait_for_match`. It can point to the requirement that fixes the value.

Use `// Design section 11 gives Adapter.QosMatches its 2 s limit.` above `kMatchLimit`. Keep the declaration as written.

Every caller still uses 2000 ms for the match check. The comment points to the case that fixes the limit.

Expected line change is 0 code and 0 comment.

Design section 11 requires the adapter to reach a match within 2 s.

#### r1-22 · comments · Line 39, `kStep`

The padded row reason spans two lines. The width, height, step, and payload length are readable in the declarations and `make_image`.

Replace lines 39 to 40 with `// Step 6 differs from width, height, and every whole multiple of width.`

The reason for the fixed value stays next to `kStep`. `Adapter.Conversion` still compares the received step with the sent step of 6.

Expected line change is 0 code and -1 comment.

The padded stride of 6 catches substituting width or an integer multiple of width.

#### r1-23 · comments · Line 55, `test_namespace`

The comment describes what the `getpid()` suffix does. Both generated names expose the suffix directly.

Delete the comment above `test_namespace`. Keep the PID in both name builders.

Nodes and topics still use the same process-specific names. The graph lookups keep their existing name and namespace checks.

Expected line change is 0 code and -1 comment.

#### r1-24 · duplication · Line 76, `make_source`

Seven cases repeat `test_namespace()` when calling the same helper. `Adapter.TopicName` supplies the one distinct input.

Default the helper's `const std::string& camera_namespace` parameter to `test_namespace()`. Replace each `make_source(*node, test_namespace())` with `make_source(*node)`. Keep the explicit `"/acq_test/"` argument in `Adapter.TopicName`.

Each call still passes the same namespace to `create`. All source assertions still check the same result for the same node.

Expected line change is 0 code and 0 comment.

#### r1-25 · readability · Line 80, `make_source, subscribe, take_frame`

The helpers spell `.has_value()` for the outer `Expected` while the reference uses a direct boolean guard for the same type.

Replace `if (!result.has_value())` at lines 80, 98, and 182 with `if (!result)`. Keep the nested optional check in `take_frame`.

`Expected::operator bool` tests the same state. The helpers still emit the same diagnostics and give the same results to each case.

Expected line change is 0 code and 0 comment.

Reference model is `src/venimapping_camera/src/vimbax_camera_gateway.cpp`, `VimbaXCameraGateway::call_checking_driver_error`.

#### r1-26 · comments · Line 87, `make_driver_publisher`

The publisher comment repeats the policies already set by the helper. The `kDriverDepth` comment already identifies the source of the fixed depth.

Delete the comment above `make_driver_publisher`. Keep the comment at `kDriverDepth` and keep the explicit reliability and durability calls.

The publisher still offers RELIABLE, KEEP_LAST 10, VOLATILE. The match checks still use the same publisher QoS.

Expected line change is 0 code and -1 comment.

#### r1-27 · comments · Line 105, `wait_until`

The comments describe the polling loop and the late-result rule. The loop already shows the poll and the bounded sleep.

Use `// A successful poll must finish by the deadline. See design section 11.` in place of lines 105 to 106.

The comment keeps the 2 s completion rule from the review fix. The predicate evaluation, late-result check, and sleep cap keep their order.

Expected line change is 0 code and -1 comment.

Section 11 and review fix x6 require match completion by the deadline.

#### r1-28 · reduction · Line 110, `wait_until`

`next_check` names an addition used once. The names `give_up` and `checked` make the two clock values harder to scan.

Use `const auto deadline = std::chrono::steady_clock::now() + limit;` and `const auto checked_at = std::chrono::steady_clock::now();`. Use `if (checked_at > deadline)`. Replace the last two loop lines with `std::this_thread::sleep_until(std::min(checked_at + kPollPeriod, deadline));`.

The clock read still follows the predicate. A late true result still fails, equality still passes, and the sleep still caps at the same deadline.

Expected line change is -1 code and 0 comment.

Reference model is `src/venimapping_camera/src/gateway_support/vimbax_service_calls.cpp`, `wait_for_service`.

#### r1-29 · comments · Line 125, `wait_for_match`

The helper comment describes which reader count the parameter includes. The exact count is already clear from the publisher-side equality.

Replace lines 125 to 126 with `// Wait for both ends before publishing to the BEST_EFFORT reader.`

The comment keeps the discovery rule for the first publish. The helper still requires one matched publisher and the same exact reader count.

Expected line change is 0 code and -1 comment.

Wait for both ends to discover the match before publishing a sample a BEST_EFFORT reader could miss.

#### r1-30 · reduction · Line 136, `find_reader`

The helper nests a filter and a return inside a loop. Its comment supplies the graph name missing from the function name.

Rename it to `find_graph_reader` at the definition and both calls. Delete the comment. Keep the parameter and return types. Store the query result in `const auto readers`. Assign `const auto reader = std::ranges::find_if(readers, [&node](const auto& info) { return info.node_name() == node.get_name() && info.node_namespace() == node.get_namespace(); });` with a multiline lambda. Return `reader == readers.end() ? std::nullopt : std::optional{*reader}`.

The algorithm copies the same first matching endpoint into the result. `TopicName` and `QosIsBestEffort` still check the same graph endpoint for the same node.

Expected line change is -1 code and -1 comment.

#### r1-31 · reduction · Line 166, `make_image`

`frame_id` is a string that can assign from `kTfFrame` directly. An explicit temporary string adds a construction and move assignment.

Use `image->header.frame_id = kTfFrame;`. Keep `kTfFrame`, the payload loop, and the padded row dimensions as written.

String assignment still copies the same characters into the image. The conversion assertion still compares the same sent and received frame identifiers.

Expected line change is 0 code and 0 comment.

#### r1-32 · comments · Line 192, `Spinner class`

The class comment explains its implementation and the source lifetime rule in two lines. The executor and thread members already show the implementation.

Use `// Destroy the spinner before the source. See design section 7.` as the class comment.

Each case still joins the executor before source destruction. The comment keeps the test declaration order clear.

Expected line change is 0 code and -1 comment.

The spinner must join before the source and its callback state go away.

#### r1-33 · comments · Line 199, `Spinner::Spinner`

The constructor comment repeats the stop response reason already given at `kSpinSlice`. The loop shows the timeout argument.

Delete the comment before the thread assignment. Keep the `kSpinSlice` comment and the `spin_once` call.

The executor still polls the same stop flag between calls with the same timeout.

Expected line change is 0 code and -1 comment.

#### r1-34 · dead-code · Line 210, `Spinner::~Spinner`

A fully constructed spinner always owns a joinable thread. Its constructor assigns the thread, and the class has no way to detach or move it.

Replace the `if (thread_.joinable())` block with `thread_.join();` after `stop_.store(true)`.

If thread creation throws, the destructor of `Spinner` does not run. An exited thread still needs a join. Every constructed spinner follows the same stop and join order.

Expected line change is -2 code and 0 comment.

#### r1-35 · tests · Line 232, `Adapter.TopicName`

The case repeats `/acq_test/image_raw` and stores a boolean that has one use. The wait and the diagnostic can share the expected topic.

Declare `const std::string topic{"/acq_test/image_raw"};` before the wait. Put `wait_until(kGraphLimit, [&node, &topic] { return find_graph_reader(*node, topic).has_value(); })` inside `EXPECT_TRUE`. Keep the diagnostic prefix and stream `topic` after it. Use `find_reader` if the helper rename has not yet landed.

The case still passes `/acq_test/` to the factory. The expectation still tests whether the same node has a reader at `/acq_test/image_raw` by the same deadline.

Expected line change is 0 code and 0 comment.

#### r1-36 · comments · Line 252, `Adapter.QosMatches`

The first comment repeats the zero assertion before construction. The second repeats the reason for both sides in `wait_for_match`.

Delete the comments at lines 252 and 256. Keep the zero assertion before publisher creation. Keep `wait_for_match` after publisher creation.

The case still starts from zero and requires one match at both ends within `kMatchLimit`. All three assertions and both diagnostic counts stay in the case.

Expected line change is 0 code and -2 comment.

#### r1-37 · reduction · Line 257, `Adapter.QosMatches`

The `matched` bool has one use. The helper name already says what the result means.

Replace the declaration and `EXPECT_TRUE(matched)` with `EXPECT_TRUE(wait_for_match(*source, *publisher))`. Keep the same diagnostic stream.

The test still waits once. It still expects the two-sided match within 2000 ms and prints both counts if the expectation fails.

Expected line change is -1 code and 0 comment.

#### r1-38 · tests · Line 269, `Adapter.QosIsBestEffort`

The graph poll rebuilds the process-specific topic on each attempt. The failure message builds the same string again.

Declare `const auto topic = test_topic();` before `reader`. Capture `topic` by reference in the poll and pass it to the graph helper. Put the diagnostic text and `<< topic` on the line that closes `ASSERT_TRUE`.

The same topic and node identity select the endpoint. The assertion still requires a graph result by `kGraphLimit`. All four QoS expectations keep their values.

Expected line change is 0 code and 0 comment.

#### r1-39 · reduction · Line 294, `Adapter.Conversion, Adapter.NoPixelCopy`

Both cases store an `EpochStart` for one call to `admitted_stamp`. Admission is already named in the nested call.

In `Conversion`, use `const std::int64_t stamp = admitted_stamp(source->open_admission(kSignificantBits));`. In `NoPixelCopy`, use `auto image = make_image(admitted_stamp(source->open_admission(kSignificantBits)));`. Delete the single-use `epoch` declarations in both cases.

Each case opens admission once before taking the host stamp. The conversion checks keep their sent fields, and the pixel case still publishes the same owned buffer.

Expected line change is -2 code and 0 comment.

#### r1-40 · comments · Line 355, `Adapter.StampBasis`

The comment repeats the open admission call and the discard reason that the assertions already identify.

Delete the comment before `open_admission`. Keep the call, the camera-clock stamp, and all counter checks.

The case still expects one stamp-basis discard, one receipt, zero admissions, and zero admission discards.

Expected line change is 0 code and -1 comment.

#### r1-41 · comments · Line 370, `Adapter.NoPixelCopy`

Six lines explain three related facts about shared delivery, retaining the frame, and joining before the weak reference read.

Replace lines 370, 374 to 375, and 380 to 381 with one comment above `delivered`. Use `// Both intra-process readers share one message. The weak pointer checks frame ownership.` Replace line 409 with `// Read delivered after the spinner joins.`

The comments keep the shared delivery and thread rules. Scope, observer, two-reader match, byte checks, and the final weak ownership expectation all stay in place.

Expected line change is 0 code and -4 comment.

Const intra-process readers share the message owner. The spinner joins before the main thread reads the observer's weak pointer.

Reference model is `ros2/rclcpp/rclcpp/include/rclcpp/experimental/intra_process_manager.hpp:243-248`, `IntraProcessManager::do_intra_process_publish`.

#### r1-42 · naming · Line 382, `Adapter.NoPixelCopy`

`seen` does not say which reader has received the message. The adapter and observer can finish their callbacks at different times.

Rename the atomic to `observer_received` in its declaration, the observer callback capture and store, and the wait capture and load.

The same observer still stores true after assigning the weak pointer. The wait still requires its delivery by `kMessageLimit`.

Expected line change is 0 code and 0 comment.

#### r1-43 · reduction · Line 397, `Adapter.NoPixelCopy`

The case records the pointer and size in two separate variables. A byte span captures both with the same types the frame accessors expose.

Use `const auto published_pixels = std::as_bytes(std::span{image->data});` before the move to the publisher. Compare `frame->pixels().data()` with `published_pixels.data()`. Compare `frame->pixels().size()` with `published_pixels.size()`.

The tests still compare the same address and byte count. The saved span owns no message and the case reads no bytes through it. The weak owner check stays after teardown.

Expected line change is -1 code and 0 comment.

#### r1-44 · comments · Line 425, `Adapter.TransportLostPresent`

The comment restates part of the adapter construction to explain a missing registration. The useful distinction is between a counter and a handler.

Use `// A zero count does not prove message_lost registration. See design section 11.` above the reader lookup.

The case still checks that the count is present and zero. It still requires the actual `RCL_SUBSCRIPTION_MESSAGE_LOST` handler.

Expected line change is 0 code and -1 comment.

Section 11 and review fix x1 require evidence of message_lost registration separate from the counter.

#### r1-45 · readability · Line 428, `Adapter.TransportLostPresent`

The chained lookup obscures which callback group the case searches. It also repeats the subscription pointer type in the lambda.

Bind `const auto group = node->get_node_base_interface()->get_default_callback_group();`. Then use `const auto reader = group->find_subscription_ptrs_if([&topic](const auto& candidate) { return topic == candidate->get_topic_name(); });` with a multiline lambda.

The case still searches the default group by the same topic. It still checks for a non-null result and tests the same handler key.

Expected line change is -1 code and 0 comment.

Reference model is `ros2/rclcpp/rclcpp/include/rclcpp/callback_group.hpp:147-152`, `CallbackGroup::find_subscription_ptrs_if`.

## src/venimapping_camera/CMakeLists.txt

### Review index

- Line 4, `Package banner` (r1-46).
- Line 9, `Package setup and dependencies` (no finding).
- Line 23, `venimapping_camera_gateway_api block` (r1-47).
- Line 33, `venimapping_camera_vimbax_gateway block` (r1-48, r1-49).
- Line 51, `camera_gateway_probe block` (r1-50, r1-51).
- Line 59, `test_acquisition_error block` (r1-52).
- Line 71, `venimapping_camera_frame_api block` (r1-53, r1-54).
- Line 102, `venimapping_camera_vimbax_frame_source block` (r1-55, r1-56).
- Line 133, `Install block` (r1-57).

### Findings

#### r1-46 · comments · Line 4, `Package banner`

The purpose line lists the gateway and probe. It omits the frame API, VimbaX frame source, and tests that this file also builds.

Set the purpose text to `Builds the camera APIs, Vimba X adapters, probe, and tests.` Keep the filename, copyright, and both banner rules as written.

Only the banner description changes. The runner excludes banner lines from the comment counts.

Expected line change is 0 code and 0 comment.

#### r1-47 · comments · Line 24, `venimapping_camera_gateway_api block`

The block note repeats the interface target and says the VimbaX header needs a different library. The next block already links and builds that library.

Delete lines 24 to 25. Keep the block label, interface definition, and public include paths.

The same ROS-free headers and C++23 requirement reach interface consumers. The VimbaX gateway linkage stays as configured.

Expected line change is 0 code and -2 comment.

#### r1-48 · comments · Line 34, `venimapping_camera_vimbax_gateway block`

The block comment repeats the library name and lists public types already shown by the header includes and link visibility.

Delete lines 34 to 36. Keep the label and the public link list.

The gateway header still gets the same rclcpp and VimbaX service headers through the existing public dependencies.

Expected line change is 0 code and -3 comment.

Reference model is `src/venimapping_camera/include/venimapping_camera/vimbax_camera_gateway.hpp`, `VimbaXCameraGateway public header`.

#### r1-49 · cmake · Line 44, `venimapping_camera_vimbax_gateway block`

The gateway's private `src` search path repeats the first search location for its quoted includes. Its four source files resolve private headers next to the includer.

Delete the gateway's `target_include_directories` call at lines 44 to 45. Keep the `src` include paths on the frame API, frame source, and fan-out test.

GCC finds `gateway_support/...` from the gateway source directory. It finds the support headers next to the support sources. The exported include directories and link items stay the same.

Expected line change is -2 code and 0 comment.

#### r1-50 · comments · Line 52, `camera_gateway_probe block`

The label identifies the probe and the target rules expose its links. The comment repeats that role without a build constraint.

Delete the comment above `add_executable(camera_gateway_probe ...)`. Keep the block label and install call.

The probe stays in the same target and install directory.

Expected line change is 0 code and -1 comment.

#### r1-51 · cmake · Line 55, `camera_gateway_probe block`

The probe lists `rclcpp::rclcpp` directly and also gets it from the gateway's public link interface.

Use `target_link_libraries(camera_gateway_probe PRIVATE venimapping_camera_vimbax_gateway)`. Keep `rclcpp::rclcpp` in the gateway's public link list.

The gateway still propagates the rclcpp includes and link library to the probe. The probe source, install entry, and public model stay the same.

Expected line change is -2 code and 0 comment.

#### r1-52 · comments · Line 60, `test_acquisition_error block`

The first part repeats target ownership and the shared install. The last part gives a CMake signature rule that the plain calls alone do not explain.

Replace lines 60 to 62 with `# ament_add_gtest uses the plain target_link_libraries signature.` Keep all plain test link calls.

The explanation still prevents mixing link signatures on a gtest target. The target links and test registrations stay as configured.

Expected line change is 0 code and -2 comment.

Ament starts each gtest target with the plain link signature. All later link calls to that target must use the same signature.

Reference model is `ament/ament_cmake/ament_cmake_gtest/cmake/ament_add_gtest_executable.cmake:50-59`, `_ament_add_gtest_executable`.

#### r1-53 · comments · Line 72, `venimapping_camera_frame_api block`

The block comment repeats the private include path that both the library and its fan-out test set below.

Delete lines 72 to 73. Keep the private include paths on both targets.

`frame_support/frame_fanout.hpp` still resolves from the package `src` directory for both targets. The frame API stays ROS-free.

Expected line change is 0 code and -2 comment.

#### r1-54 · cmake · Line 81, `venimapping_camera_frame_api block`

The public link call wraps its sole dependency. It fits on one line like the other one-item target calls in this block.

Use `target_link_libraries(venimapping_camera_frame_api PUBLIC venimapping_camera_gateway_api)`.

The argument list and visibility stay the same. The frame API keeps its own install and export call.

Expected line change is -1 code and 0 comment.

#### r1-55 · comments · Line 103, `venimapping_camera_vimbax_frame_source block`

Four lines repeat the target label, link visibility, and private include path. The installed header and private source show where the two ROS dependencies appear.

Delete lines 103 to 106. Keep the label, the public rclcpp link, the private sensor_msgs link, and the private `src` include path.

Consumers see the same installed declarations and dependencies. The adapter and test keep the ROS message libraries they use.

Expected line change is 0 code and -4 comment.

#### r1-56 · cmake · Line 108, `venimapping_camera_vimbax_frame_source block`

The frame source library has one source on a separate line. The probe and single-source test declarations put that argument on the same line.

Use `add_library(venimapping_camera_vimbax_frame_source src/vimbax_frame_source.cpp)`. Keep it inside its labeled block.

The source list, library type, and build and install model stay the same.

Expected line change is -1 code and 0 comment.

#### r1-57 · comments · Line 134, `Install block`

The comment repeats the `include/` filter and names one private source folder. The install rule itself gives the exact directory and pattern.

Delete lines 134 to 135. Keep the block label, all install calls, and all `ament_export_*` calls.

The installed header set, shared library install call, and exported dependencies keep the same arguments.

Expected line change is 0 code and -2 comment.

## Expected deltas

| Group | Base code lines | Code change | Expected code lines | Base comment lines | Comment change | Expected comment lines |
|---|---:|---:|---:|---:|---:|---:|
| Production | 159 | -3 | 156 | 31 | -21 | 10 |
| Tests | 345 | -9 | 336 | 33 | -16 | 17 |
| CMake | 93 | -6 | 87 | 17 | -16 | 1 |
| Total | 597 | -18 | 579 | 81 | -53 | 28 |

The base metrics give 345 production comment words, 439 test comment words, and 153 CMake comment words. All three groups should lose comment words.

The reference has 19 comment lines in 958 code lines. The proposed production changes bring the adapter to 10 comment lines in 156 code lines.

The base complexity is 6 for production and 20 for tests. Production keeps its branch structure. The test changes simplify the graph lookup and spinner teardown.

## Test strength

The audit kept all nine section 11 cases and checked each assertion against the worktree. The proposed changes keep the five frozen constants.

| Step 4 review fix | Check that stays in place |
|---|---|
| x3 and c1 | `Conversion` sends a 4 by 2 image with 6 bytes per row and compares the received step to 6. |
| x2 | `QosMatches` checks zero before publisher creation, then requires a count of one at each end within 2 s. |
| x4 | `NoPixelCopy` waits for both readers and the observer callback. It compares the original address and size, then checks the weak owner after teardown. |
| x6 | `wait_until` samples the clock after the predicate and rejects a late success. It caps the sleep at the deadline. |
| x1 and c2 | `TransportLostPresent` checks present zero and the actual `RCL_SUBSCRIPTION_MESSAGE_LOST` handler in the default callback group. |

The nine case bodies have 2, 2, 3, 6, 12, 11, 6, 8, and 5 `EXPECT_` and `ASSERT_` calls in file order.

## Checklist and reference conflicts

- r1-2 covers factory comment length and what the caller needs at the declaration.
- r1-6 covers the slash loop and the single topic leaf.
- r1-15 covers keeping the field projection in one function.

## Deferred findings

No deferred findings. The largest file in scope is the 439-line adapter test.
