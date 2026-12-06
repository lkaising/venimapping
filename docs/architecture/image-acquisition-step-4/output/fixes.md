# Step 4 review fixes

This file answers each finding of `review-codex.json` (x1 to x7) and `review-claude.json` (c1 to c3). Paths are relative to the output root. The test file is `src/venimapping_camera/test/vimbax_frame_source_test.cpp`.

## Answers to the Codex review

- x1: Fixed. `Adapter.TransportLostPresent` now also finds the adapter reader and checks its `message_lost` event handler. This is the same problem as c2.
  1. Change: the case keeps the check that `transport_lost` is 0. It then finds the reader on `test_topic()` through `find_subscription_ptrs_if` on the default callback group of the test node. It expects `get_event_handlers()` to contain `RCL_SUBSCRIPTION_MESSAGE_LOST`. The test file adds the includes `rcl/event.h`, `rclcpp/callback_group.hpp`, `rclcpp/node_interfaces/node_base_interface.hpp`, and `rclcpp/subscription_base.hpp`.
  2. Evidence: `Impl::create_reader` in `src/venimapping_camera/src/vimbax_frame_source.cpp` calls `set_transport_lost(0)` before `create_subscription`. Thus the old check passed without the registration. rclcpp adds the handler only when the options hold a `message_lost_callback` (`ros:ros2/rclcpp/rclcpp/src/rclcpp/subscription_base.cpp:162-166`). The tier 2 row in section 11 guards against "a missing RMW event registration".
  3. Scope: the check uses the test node and the public rclcpp API. It adds no public member to `VimbaXFrameSource`.

- x2: Fixed. `Adapter.QosMatches` now proves that the count starts at 0 and that DDS matched both ends.
  1. Change: the case asserts `matched_publishers() == 0` before it makes the publisher. It then calls `wait_for_match`, which needs `matched_publishers() == 1` and `get_subscription_count() == 1` within `kMatchLimit`. The failure message shows both counts.
  2. Evidence: section 11 says that `matched_publishers()` "reaches 1 within 2 s". A constant 1 does not reach 1. The old predicate read only `matched_publishers()`, so a constant 1 passed.
  3. The 2 s limit did not change.

- x3: Fixed. The test message now has a padded row: width 4, height 2, `step` 6, and 12 data bytes. This is the same problem as c1.
  1. Change: `kStep` is 6 in place of 4. `make_image` sizes `data` from `kStep`, so each case uses the padded layout.
  2. Evidence: with width 4 and `step` 4, `EXPECT_EQ(frame->step(), sent.step)` passed if the conversion copied `width` into `step`. `ImageFrame::create` accepts a padded row, because it checks only `step × height` against the span size (`src/venimapping_camera/src/image_frame.cpp:29-30` in the worktree). Section 11 guards `Adapter.Conversion` against "a field that the conversion drops or mis-scales".
  3. Value: x3 suggested 6 and c1 suggested 8. I chose 6, because 8 equals 2 × width. A conversion that computes `step` as `width × 2` would also give 8 and pass. 6 is not a whole multiple of 4.

- x4: Fixed. `Adapter.NoPixelCopy` now checks that the retained frame keeps the received message alive after the node and the source are gone.
  1. Change: the case adds a second const shared reader on the same intra-process node. That reader stores only a `std::weak_ptr<const Image>` to the message. The node, the source, the publisher, both readers, and the `Spinner` now live in an inner scope. The frame lives outside it. After the scope ends, the case expects the weak reference to be live. `wait_for_match` now takes the reader count, and this case waits for 2 readers. The case also waits until the second reader got the message.
  2. Evidence: section 7 says that "a retained frame stays valid after the subscription, source, and node are gone". Section 11 says that `Adapter.NoPixelCopy` "guards the shared-owner rule". The old checks compared only the address and the size. Thus an adapter that gave an empty owner passed.
  3. Evidence for the same pointer: rclcpp gives one shared pointer to each subscription that does not need ownership (`ros:ros2/rclcpp/rclcpp/include/rclcpp/experimental/intra_process_manager.hpp:243-248`). Both readers take `std::shared_ptr<const Image>`, so the address check still holds.
  4. Scope: the extra reader is a test reader only. The adapter keeps one reader in the default callback group, as section 7 requires. The case count stays at 9.

- x5: Rejected. The design fixes the check of `Adapter.EmptyNamespace` as the error code only, and the code already rejects empty input before it makes a reader.
  1. Evidence from the design: the section 11 row for `Adapter.EmptyNamespace` checks "Namespace `""` returns `kSourceCreateFailed`". It guards against "a subscription on a bare `image_raw` topic". The current check catches a factory that makes that subscription and returns success.
  2. Evidence from the code: `VimbaXFrameSource::create` returns `kSourceCreateFailed` before it makes `Impl` or calls `create_reader`. Section 7 requires this order, and the code meets it.
  3. Scope: the suggested probe waits on the notify guard condition of the default callback group. rclcpp makes that guard condition only on the first request (`ros:ros2/rclcpp/rclcpp/src/rclcpp/callback_group.cpp:129-140`). Each new entity in the group triggers it. Section 11 names no such check, and the step 4 task limits each case to the checks of the tier 2 table.

- x6: Fixed. `wait_until` now accepts a check only if the check ends by the limit.
  1. Change: each loop runs the check and then reads `steady_clock`. If that time is after the limit, the result is false, also when the check passed. The poll sleep uses `sleep_until(std::min(next_check, give_up))`, so it does not go past the limit.
  2. Evidence: the old loop slept 5 ms after a deadline check and then ran the check again. A match first seen up to 5 ms after the 2 s limit of section 11 passed.

- x7: Fixed. `src/venimapping_camera/src/vimbax_frame_source.cpp` now includes `<expected>` in its standard include group. This is the same problem as c3.
  1. Evidence: `VimbaXFrameSource::create` returns `std::unexpected` 3 times. The file got `<expected>` only through `venimapping_camera/types/expected.hpp`. Code rule 2 needs an explicit include for each standard facility.

## Answers to the Claude review

- c1: Fixed. The test message now has `step` 6, width 4, and height 2, with 12 data bytes. This is the same problem as x3. See x3 for the change and the evidence.
  1. Value: c1 suggested `step` 8 with 16 bytes. I used 6 from x3, because 8 equals 2 × width. A conversion that sets `step` to `width × 2` would also give 8 and pass the check.

- c2: Fixed. `Adapter.TransportLostPresent` now checks that the adapter reader holds a `RCL_SUBSCRIPTION_MESSAGE_LOST` event handler. This is the same problem as x1. See x1 for the change and the evidence.
  1. The fix follows the c2 suggestion. It finds the reader through the default callback group of the test node and adds no public member.

- c3: Fixed. `src/venimapping_camera/src/vimbax_frame_source.cpp` now includes `<expected>`. This is the same problem as x7. See x7 for the evidence.

## Notes for the runner

1. I did not compile or run the tests. The runner builds the package and runs the tests after this task.
2. The changes touch only `vimbax_frame_source.cpp` and `vimbax_frame_source_test.cpp`. `package.xml`, `CMakeLists.txt`, and `vimbax_frame_source.hpp` did not change.
3. The test file still has the 9 `Adapter.*` cases of section 11 and no other case.
