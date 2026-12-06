# Step 4 quality audit, round 2

Focus: reduction. This audit uses checklist items 1, 3, and 6, and the comment part of item 8. Paths are relative to the worktree. Line numbers are those of the worktree at checkpoint `940dbdb`.

The audit finds 23 changes. Together they remove 39 code lines and 4 comment lines. No finding adds a line, a comment, or a branch. No finding changes a `TEST_F` body, a frozen test constant, or a declaration of the public header. All 57 round 1 fixes get the verdict `kept`. There are no deferred findings.

## src/venimapping_camera/include/venimapping_camera/vimbax_frame_source.hpp

### Review index

- Line 17, class comment of `VimbaXFrameSource`: no finding. It states the thread rule (stop and join the executor first) and cites section 7.
- Line 21, `VimbaXFrameSource::create`: no finding. Its comment states the node lifetime rule and cites section 7.
- Line 25, `~VimbaXFrameSource`: no finding.
- Lines 27 to 30, the 4 deleted copy and move members: no finding. Q7 freezes them.
- Line 32, `subscribe`: no finding.
- Line 34, `matched_publishers`: no finding.
- Line 35, `open_admission`: no finding.
- Line 36, `close_admission`: no finding.
- Line 37, `stats`: no finding.
- Line 40, `struct Impl` declaration: no finding.
- Line 42, private constructor: no finding.
- Line 44, `impl_`: no finding.

The header has 2 comment lines, and each is a protected rule with a citation. A merge of the 2 lines is in "Conflicts with the reference code".

## src/venimapping_camera/src/vimbax_frame_source.cpp

### Review index

- Lines 4 and 5, file banner: r2-1.
- Line 22, `Image` alias: no finding. It has 6 uses.
- Line 25, `kReaderDepth`: r2-2.
- Line 27, `kNanosecondsPerSecond`: no finding. r2-7 depends on its `std::int64_t` type.
- Line 29, `image_topic`: no finding. See "Conflicts with the reference code".
- Line 43, `Impl::Clock::realtime_ns`: r2-3. Its comment cites section 7 and stays.
- Line 51, `Impl::Clock::steady_now`: no finding.
- Lines 57 to 63, `Impl` declarations and members: no finding. The lifetime comment on line 60 stays.
- Line 66, `Impl::create_reader`: r2-2, r2-4, r2-5, r2-6. The thread comment on line 81 and the rclcpp citation on line 86 stay.
- Line 92, `Impl::on_image`: r2-7. The lifetime comment on line 106 stays. `pixels` must stay a variable, because the order of evaluation of function arguments is not specified and `std::move(message)` can empty `message` first.
- Line 111, `VimbaXFrameSource::create`: no finding.
- Line 139, private constructor: no finding.
- Line 144, `~VimbaXFrameSource`: no finding.
- Line 146, `subscribe`: no finding.
- Line 152, `matched_publishers`: no finding. The comment on line 157 gives the reason for the fixed value 0.
- Line 162, `open_admission`: no finding.
- Line 167, `close_admission`: no finding.
- Line 172, `stats`: no finding.

### Findings

#### r2-1 · reduction · line 4, file banner

The Purpose line takes 2 lines and lists the parts of the file. Each reference banner has a 1-line Purpose.

Change: replace lines 4 and 5 with `//  Purpose:  Implements the frame source adapter over the Vimba X driver image_raw topic.` (90 columns). Keep the Filename line, the copyright line, and both rule lines.

Why it is safe: only banner text changes. The text matches the header Purpose, with "Implements" in place of "Declares".

Expected change: 0 code lines and 0 comment lines. The file loses 1 banner line, which the runner counts as neither.

Reference: `src/venimapping_camera/src/vimbax_camera_gateway.cpp`, file banner.

#### r2-2 · comments · line 24, `kReaderDepth` and `Impl::create_reader`

Two comments restate the QoS reasons of section 7. Line 24 gives the depth 2 reason. Line 68 gives the BEST_EFFORT reason. Both describe the one QoS that `create_reader` builds.

Change:

1. Delete the comment on line 24. Keep `constexpr std::size_t kReaderDepth = 2;`.
2. Replace the comment on line 68 with `  // See design section 7 for why the reader is BEST_EFFORT with depth 2.`

Why it is safe: only comments change. The reason for each fixed value stays as a 1-line citation of the section that gives both reasons, as checklist item 6 allows. r2-4 changes the line below this comment, but the two findings do not depend on each other.

Expected change: 0 code lines and -1 comment line. The comment words go from 26 to 13.

#### r2-3 · reduction · line 46, `Impl::Clock::realtime_ns`

The return statement takes 3 lines for a `duration_cast` to nanoseconds.

Change: replace lines 46 to 48 with:

```cpp
      return std::chrono::nanoseconds{std::chrono::system_clock::now().time_since_epoch()}.count();
```

The line is 99 columns. Keep the comment on line 45.

Why it is safe: in libstdc++, `system_clock::duration` is `std::chrono::nanoseconds`. So the conversion is the identity and the value is the same. The brace form converts only when it loses no precision, so a different clock gives a build error, not a wrong value. The override signature does not change.

Expected change: -2 code lines, 0 comment lines.

#### r2-4 · reduction · line 69, `Impl::create_reader`

The QoS takes a declaration and a separate chain of setters. The setters return `QoS&`, so one `const` declaration holds the value.

Change: replace lines 69 and 70 with:

```cpp
  const auto qos = rclcpp::QoS{rclcpp::KeepLast{kReaderDepth}}.best_effort().durability_volatile();
```

The line is 99 columns.

Why it is safe: `best_effort()` and `durability_volatile()` return `QoS&` (rclcpp `qos.hpp` lines 185-186 and 204-205). `const auto` copies the finished value before the temporary ends. Both `create_subscription` calls take `const rclcpp::QoS&` and get the same BEST_EFFORT, KEEP_LAST 2, VOLATILE profile. `performance-unnecessary-copy-initialization` checks only a const reference return, so it does not report this copy.

Expected change: -1 code line, 0 comment lines.

#### r2-5 · reduction · line 72, `Impl::create_reader`

The `on_message` lambda has a 1-statement body on 3 lines. The round 1 fix record also noted this.

Change: replace lines 72 to 74 with:

```cpp
  auto on_message = [this](Image::ConstSharedPtr message) { on_image(std::move(message)); };
```

The line is 92 columns.

Why it is safe: only the layout changes. `.clang-format` has `ColumnLimit: 0` and the Google short lambda rule, so it keeps the 1-line form.

Expected change: -2 code lines, 0 comment lines.

#### r2-6 · dead-code · line 78, `message_lost` callback in `Impl::create_reader`

`static_cast<std::uint64_t>(info.total_count)` has no effect. `total_count` is `size_t` (rmw `events_statuses/message_lost.h` line 30). `size_t` converts to `std::optional<std::uint64_t>` with no narrowing.

Change: replace line 78 with `    fanout.set_transport_lost(info.total_count);`.

Why it is safe: on the LP64 Linux build, `size_t` and `std::uint64_t` are the same type. The optional gets the same value. r1-13 already passes an `int` to the same parameter.

Expected change: 0 code lines, 0 comment lines.

#### r2-7 · reduction · line 95, `Impl::on_image`

`whole_seconds_ns` has one use, and its cast has no effect. `kNanosecondsPerSecond` is `std::int64_t`, so `stamp.sec` converts to `std::int64_t` before the multiplication.

Change:

1. Delete line 95.
2. Replace line 103 with `      .host_stamp_ns = (stamp.sec * kNanosecondsPerSecond) + stamp.nanosec,`.

Keep the parentheses, because `readability-math-missing-parentheses` asks for them.

Why it is safe: the usual arithmetic conversions turn the `int32` seconds into `int64` before the product. They turn the `uint32` nanoseconds into `int64` before the sum. Each input gives the same `host_stamp_ns`, and no `int32` seconds value can overflow. `bugprone-implicit-widening-of-multiplication-result` does not apply, because the product is already `int64`.

Expected change: -1 code line, 0 comment lines.

## src/venimapping_camera/test/vimbax_frame_source_test.cpp

### Review index

- Lines 4 and 5, file banner: r2-8.
- Lines 23 to 45, constants: r2-9 for `kDriverDepth`. The other comments give the reason for a fixed value and stay. The 5 frozen constants do not change.
- Line 48, `Adapter` fixture with `SetUp` and `TearDown`: r2-10.
- Line 54, `test_namespace`: no finding.
- Line 59, `test_node_name`: r2-11.
- Line 64, `test_topic`: no finding. It has 4 uses.
- Line 69, `make_node`: r2-11.
- Line 74, `make_source`: r2-12.
- Line 86, `make_driver_publisher`: r2-13.
- Line 93, `subscribe`: r2-14.
- Line 105, `wait_until`: no finding. It holds review fix x6, and a shorter form merges the two exits into one harder condition.
- Line 122, `wait_for_match`: no finding. Its comment gives the discovery timing rule of a BEST_EFFORT reader.
- Line 131, `find_graph_reader`: no finding.
- Line 141, `host_now_ns`: r2-15.
- Line 149, `admitted_stamp`: r2-16.
- Line 154, `make_image`: r2-17.
- Line 172, `take_frame`: r2-18.
- Line 186, `Spinner` with its constructor, destructor, and deleted members: r2-19.
- Line 215, `Adapter.TopicName`: no finding.
- Line 227, `Adapter.EmptyNamespace`: no finding.
- Line 236, `Adapter.QosMatches`: no finding.
- Line 250, `Adapter.QosIsBestEffort`: no finding.
- Line 270, `Adapter.Conversion`: no finding.
- Line 300, `Adapter.SequenceAcrossDiscards`: no finding.
- Line 332, `Adapter.StampBasis`: no finding.
- Line 353, `Adapter.NoPixelCopy`: no finding. The `observer_received` atomic must stay, because a read of `delivered` from the main thread while the spinner runs is a data race.
- Line 394, `Adapter.TransportLostPresent`: no finding.

No finding changes a `TEST_F` body. Each case keeps its name and its assertions, and the counts stay 2, 2, 3, 6, 12, 11, 6, 8, and 5 in file order.

### Findings

#### r2-8 · reduction · line 4, file banner

The Purpose line takes 2 lines. Each reference banner has a 1-line Purpose.

Change: replace lines 4 and 5 with `//  Purpose:  Tests the Vimba X frame source adapter with a RELIABLE test publisher and no driver.` (98 columns). Keep the Filename line, the copyright line, and both rule lines.

Why it is safe: only banner text changes. "No driver" also means no camera, so no fact goes.

Expected change: 0 code lines and 0 comment lines. The file loses 1 banner line.

Reference: `src/venimapping_camera/src/gateway_support/vimbax_service_calls.cpp`, file banner.

#### r2-9 · comments · line 32, `kDriverDepth`

The comment `// The driver publisher depth.` repeats the name. The round 1 fix record also noted this.

Change: delete line 32. Keep `constexpr std::size_t kDriverDepth = 10;`.

Why it is safe: only a comment goes. The test publisher and the observer reader keep KEEP_LAST 10.

Expected change: 0 code lines, -1 comment line.

#### r2-10 · comments · line 47, `Adapter` fixture

The comment says that each init has its own shutdown. `SetUp` and `TearDown` on the next lines show that. It states no thread rule, lifetime rule, fixed value, or design section.

Change: delete line 47.

Why it is safe: only a comment goes. Each case still runs `rclcpp::init` and `rclcpp::shutdown`.

Expected change: 0 code lines, -1 comment line.

#### r2-11 · reduction · line 59, `test_node_name` and `make_node`

`test_node_name` has one use, in `make_node`. It is a 4-line function for one `std::format` call.

Change:

1. Delete lines 59 to 63, which are `test_node_name` and the blank line after it.
2. Make the body of `make_node` these 2 lines, and keep its signature:

```cpp
  const auto name = std::format("adapter_test_{}", ::getpid());
  return std::make_shared<rclcpp::Node>(name, test_namespace(), options);
```

Why it is safe: the node gets the same name, `adapter_test_<pid>`, with the same namespace and options. The local `name` keeps the meaning that the function name gave. No case calls `test_node_name`.

Expected change: -3 code lines, 0 comment lines.

#### r2-12 · reduction · line 79, `make_source`

An `if` block with `ADD_FAILURE` and `return nullptr` takes 4 lines. One `EXPECT_TRUE` records the same failure, and `value_or` gives the same null result.

Change: replace lines 79 to 83 with:

```cpp
  EXPECT_TRUE(result.has_value()) << "VimbaXFrameSource::create failed: " << result.error().text();
  return std::move(result).value_or(nullptr);
```

The first line is 99 columns. Keep line 78 and the signature.

Why it is safe:

1. On an error, `EXPECT_TRUE` records one nonfatal failure, as `ADD_FAILURE` did. `value_or` returns `nullptr`.
2. gtest streams the message only when the check fails, so `error()` runs only on an error.
3. On success there is no failure, and the `unique_ptr` moves out.
4. Each case still checks the pointer with its own `ASSERT_NE`. Q8 counts only `TEST_F` bodies, and they do not change.

The `if` goes, so the cognitive complexity of the tests falls by 1.

Expected change: -3 code lines, 0 comment lines.

#### r2-13 · reduction · line 88, `make_driver_publisher`

The QoS takes a declaration and a separate setter chain.

Change: replace lines 88 and 89 with:

```cpp
  const auto qos = rclcpp::QoS{rclcpp::KeepLast{kDriverDepth}}.reliable().durability_volatile();
```

The line is 96 columns. Keep the return line.

Why it is safe: the same argument as r2-4 applies. The test publisher keeps RELIABLE, KEEP_LAST 10, VOLATILE, as section 11 requires.

Expected change: -1 code line, 0 comment lines.

#### r2-14 · reduction · line 96, `subscribe`

The helper has the same 4-line failure block as `make_source`.

Change: replace lines 96 to 100 with:

```cpp
  EXPECT_TRUE(result.has_value()) << "subscribe failed: " << result.error().text();
  return std::move(result).value_or(nullptr);
```

Keep line 95 and the signature.

Why it is safe: the same argument as r2-12 applies. An error gives one nonfatal failure and `nullptr`. Success gives the subscription. The cognitive complexity of the tests falls by 1.

Expected change: -3 code lines, 0 comment lines.

#### r2-15 · reduction · line 143, `host_now_ns`

The return statement is the same 3-line `duration_cast` as r2-3.

Change: replace lines 143 to 145 with:

```cpp
  return std::chrono::nanoseconds{std::chrono::system_clock::now().time_since_epoch()}.count();
```

The line is 95 columns.

Why it is safe: the same argument as r2-3 applies. Each stamp that the cases publish is the same.

Expected change: -2 code lines, 0 comment lines.

#### r2-16 · comments · line 148, `admitted_stamp`

The comment `// Admission needs a stamp above the epoch boundary.` repeats the function name and the expression `epoch.boundary_ns + 1`.

Change: delete line 148.

Why it is safe: only a comment goes.

Expected change: 0 code lines, -1 comment line.

#### r2-17 · reduction · line 165, `make_image`

A 4-line index loop with a cast fills the bytes 0x10, 0x11, and so on. `std::ranges::iota` does the same fill in one line.

Change: replace lines 165 to 168 with:

```cpp
  // Distinct bytes, so a reordered or shifted payload fails the comparison.
  std::ranges::iota(image->data, std::uint8_t{0x10});
```

Keep the `resize` on line 164.

Why it is safe:

1. `iota` writes 0x10 + i to element i. This gives the same 12 bytes, 0x10 to 0x1B, as the loop.
2. libstdc++ 13 defines `std::ranges::iota` for C++23 in `bits/ranges_algo.h`. That header already gives `std::ranges::find_if` to this file, so no include is added.
3. `kStep`, `kHeight`, and the padded row of review fix x3 do not change.

The loop goes, so the cognitive complexity of the tests falls by 1.

Expected change: -2 code lines, 0 comment lines. The protected comment moves above the call.

#### r2-18 · reduction · line 179, `take_frame`

The second check is an `if` block with only an `ADD_FAILURE`.

Change: replace lines 179 to 181 with:

```cpp
  EXPECT_TRUE(result->has_value()) << "no frame within " << kMessageLimit.count() << " ms";
```

The line is 91 columns. Keep the first `if` block, because its early return stops a second failure on the error path.

Why it is safe: an empty result still records one nonfatal failure and returns the empty optional. An error still records one failure and returns `std::nullopt`. A frame gives no failure. The cases still `ASSERT_TRUE` that the frame has a value. The cognitive complexity of the tests falls by 1.

Expected change: -2 code lines, 0 comment lines.

#### r2-19 · reduction · line 186, `Spinner`

`Spinner` builds a manual stop flag and join from `std::atomic<bool>` and `std::thread`. `std::jthread` has the stop request and the join in its destructor.

Change:

1. Change line 191 to `    thread_ = std::jthread{[this](const std::stop_token& stop) {`.
2. Change line 192 to `      while (!stop.stop_requested()) {`.
3. Delete the destructor and the blank line after it, lines 198 to 203.
4. Delete the 4 deleted copy and move members and the blank line after them, lines 204 to 208.
5. Delete `std::atomic<bool> stop_{false};` on line 211.
6. Change line 212 to `  std::jthread thread_;`.

Keep the class comment and `executor_`. The result is:

```cpp
// Destroy the spinner before the source. See design section 7.
class Spinner final {
 public:
  explicit Spinner(const std::shared_ptr<rclcpp::Node>& node)
  {
    executor_.add_node(node);
    thread_ = std::jthread{[this](const std::stop_token& stop) {
      while (!stop.stop_requested()) {
        executor_.spin_once(kSpinSlice);
      }
    }};
  }

 private:
  rclcpp::executors::SingleThreadedExecutor executor_;
  std::jthread thread_;
};
```

Why it is safe:

1. `thread_` is the last member, so it is destroyed first. Its destructor calls `request_stop` and then `join`, before `executor_` goes. The old destructor did the same steps in the same order.
2. The loop still checks for a stop between `spin_once` calls of `kSpinSlice`, so the `kSpinSlice` comment stays true.
3. `SingleThreadedExecutor` has `RCLCPP_DISABLE_COPY` (rclcpp `single_threaded_executor.hpp` line 69). So `Spinner` stays not copyable and not movable, and the `[this]` capture stays valid.
4. With no special member declared, `cppcoreguidelines-special-member-functions` has nothing to report. With the deleted members and no destructor, it would report.
5. `rclcpp/timer.hpp` includes `<thread>`, which defines `std::jthread`. No include is added.

Expected change: -10 code lines, 0 comment lines.

## src/venimapping_camera/CMakeLists.txt

### Review index

- Lines 1 to 7, banner: no finding.
- Lines 9 to 21, package setup and `find_package` calls: r2-20.
- Line 23, `venimapping_camera_gateway_api` block: no finding.
- Line 31, `venimapping_camera_vimbax_gateway` block: no finding. Its `target_compile_features(... PUBLIC cxx_std_23)` repeats the feature that `venimapping_camera_gateway_api` gives. The frame API and the frame source blocks repeat it in the same way. Q9 keeps each PUBLIC item, so these 3 calls stay.
- Line 44, `camera_gateway_probe` block: no finding. Its install call is in the Install block, r2-23.
- Line 49, `test_acquisition_error` block: no finding. The 1 comment line explains why each test target uses the plain link signature. Without it, a PRIVATE keyword on a gtest target fails the configure.
- Line 59, `venimapping_camera_frame_api` block with `test_image_frame` and `test_frame_fanout`: r2-21.
- Line 87, `venimapping_camera_vimbax_frame_source` block with `test_vimbax_frame_source`: r2-21.
- Line 113, Install block with `ament_export_targets`, `ament_export_dependencies`, and `ament_package`: r2-22, r2-23.

### Findings

#### r2-20 · cmake · line 14, package setup

The `if` around `add_compile_options` tests for GCC or Clang. The build is GCC only, so the test is always true.

Change: replace lines 14 to 16 with `add_compile_options(-Wall -Wextra -Wpedantic)`.

Why it is safe: under GCC each target gets the same 3 warning options as before. No warning option goes, and no PUBLIC or INTERFACE item changes.

Expected change: -2 code lines, 0 comment lines.

#### r2-21 · cmake · line 65, frame API and frame source blocks

Three PRIVATE include calls spell `"${CMAKE_CURRENT_SOURCE_DIR}/src"` over 2 lines. `target_include_directories` already resolves a relative path against the current source directory.

Change:

1. Replace lines 65 and 66 with `target_include_directories(venimapping_camera_frame_api PRIVATE src)`.
2. Replace lines 82 and 83 with `  target_include_directories(test_frame_fanout PRIVATE src)`.
3. Replace lines 91 and 92 with `target_include_directories(venimapping_camera_vimbax_frame_source PRIVATE src)`.

Why it is safe: since CMake 3.13, `target_include_directories` puts `CMAKE_CURRENT_SOURCE_DIR` before a relative path when it stores the property. This file needs 3.20. Each `INCLUDE_DIRECTORIES` value stays the same absolute path, and each stays PRIVATE. The layout rule 7 of section 12 still holds.

Expected change: -3 code lines, 0 comment lines.

#### r2-22 · cmake · line 115, header install

The `install(DIRECTORY ...)` call takes 2 lines and fits on 1.

Change: replace lines 115 and 116 with `install(DIRECTORY include/ DESTINATION include/${PROJECT_NAME} FILES_MATCHING PATTERN "*.hpp")` (94 columns).

Why it is safe: only whitespace changes. The same headers install to the same place.

Expected change: -1 code line, 0 comment lines.

#### r2-23 · cmake · line 124, probe install

The probe install call takes 2 lines and fits on 1.

Change: replace lines 124 and 125 with `install(TARGETS camera_gateway_probe DESTINATION lib/${PROJECT_NAME})` (69 columns).

Why it is safe: only whitespace changes. This is not the shared install call of the two gateway libraries, so the Q10 rule for that call does not apply.

Expected change: -1 code line, 0 comment lines.

## Expected deltas

| Group | Code lines now | Code change | Expected code lines | Comment lines now | Comment change | Expected comment lines |
|---|---:|---:|---:|---:|---:|---:|
| Production | 155 | -6 | 149 | 10 | -1 | 9 |
| Tests | 339 | -26 | 313 | 17 | -3 | 14 |
| CMake | 87 | -7 | 80 | 1 | 0 | 1 |
| Total | 581 | -39 | 542 | 28 | -4 | 24 |

The comment words of production fall from 116 to about 103. The comment words of tests fall from 191 to about 165. CMake comment words do not change.

Cognitive complexity of production stays at 6, because no production finding adds or removes a branch. Cognitive complexity of tests falls from 18 to about 14. r2-12, r2-14, r2-17, and r2-18 each remove 1. The r1 metrics show that the check gives 0 to code in gtest macros, so the new `EXPECT_TRUE` calls add nothing.

After this round, production has 9 comment lines in 149 code lines, or 0.060 per code line. The reference has 0.020. Each production comment that stays states a thread rule, a lifetime rule, a reason for a fixed value, or a design or rclcpp citation.

## Conflicts with the reference code

1. `image_topic` in `vimbax_frame_source.cpp`. Checklist item 3.4 favors a shorter standard algorithm. `camera_namespace.substr(0, camera_namespace.find_last_not_of('/') + 1)` removes the loop, but it depends on `npos + 1` being 0. The reference `make_client` in `vimbax_service_calls.hpp` strips the slashes with the same `while` loop, and design section 7 says that both use the same name rule. I followed the reference and made no finding.
2. The 2 comments of `vimbax_frame_source.hpp`. Checklist item 6 makes removal the default, and both comments cite section 7, so one merged line above the class would save 1 comment line. The reference `vimbax_camera_gateway.hpp` puts the thread rule above the class and the node lifetime rule above `create`. I followed the reference and made no finding.

## Verdicts on the earlier fixes

Round 1 has no `defect-fixes` record, no `static-fixes.md`, and no `repairs/` folder. `fixes.json` marks r1-1 to r1-57 applied. One code commit holds them: `a0b6ffc refactor(camera): apply the round 1 quality fixes`. I read each hunk of that commit and followed each changed path. The r1 checks Q1 to Q15 all passed. Q7 matched 16 frozen declarations, and Q8 found the same assertion counts as at the base.

| Fix | Verdict | Evidence |
|---|---|---|
| r1-1 | kept | Only the class comment in the header changed, from 7 lines to 1. Q7 passed. |
| r1-2 | kept | Only the comment above `create` changed. The declaration is the same. |
| r1-3 | kept | Only the comment above the deleted members went. The 4 declarations stay. |
| r1-4 | kept | Only the comment above `matched_publishers` went. |
| r1-5 | kept | Only the comment above `struct Impl` went. |
| r1-6 | kept | `kImageLeaf` held `image_raw` and had one use. The new format string gives the same topic for each input, also for an all-slash input. |
| r1-7 | kept | Only the `kReaderDepth` comment changed. The value is still 2. |
| r1-8 | kept | Only the comment above `image_topic` went. |
| r1-9 | kept | Only the comment above `class Clock` went. |
| r1-10 | kept | Only the comment in `realtime_ns` changed. |
| r1-11 | kept | `Image::ConstSharedPtr` is the rosidl alias of `std::shared_ptr<const Image>`. Each use names the same type as before. |
| r1-12 | kept | Only comments changed. The member order, and so the destruction order, is the same. |
| r1-13 | kept | `set_transport_lost` takes `std::optional<std::uint64_t>` (`frame_fanout.hpp` line 96). `0` makes the same present zero. The call is still before `create_subscription`. |
| r1-14 | kept | Only the catch comment changed. The catch type and both calls are the same. |
| r1-15 | kept | The `uint32` nanoseconds convert to `int64` before the sum, so the sum is the same as with the old second cast. |
| r1-16 | kept | `image_frame.hpp` lines 29, 31, and 32 give the 3 removed fields a default of 0, the same value the designators gave. |
| r1-17 | kept | Only the comment above `pixels` changed. |
| r1-18 | kept | `const auto` deduces `std::span<const std::byte>`, the old type. The span is still made before the move. |
| r1-19 | kept | Only comments went. The empty check returns the same error before `make_unique<Impl>`. |
| r1-20 | kept | Only the catch comment changed. The catch still returns 0. |
| r1-21 | kept | Only the comment changed. `kMatchLimit` is still 2000 ms (`strength.json`). |
| r1-22 | kept | Only the comment changed. `kStep` is still 6, so review fix x3 holds. |
| r1-23 | kept | Only the comment above `test_namespace` went. |
| r1-24 | kept | The default argument runs at each call and gives the same string as the old explicit argument. `TopicName` still passes `/acq_test/`. |
| r1-25 | kept | `operator bool` of `std::expected` returns `has_value()`, so each helper takes the same branch. |
| r1-26 | kept | Only the comment above `make_driver_publisher` went. |
| r1-27 | kept | Only the comment above `wait_until` changed. |
| r1-28 | kept | Only renames and an inlined `next_check`. The clock read still follows `ready()`, a late true still fails, and the sleep still stops at the deadline. Review fix x6 holds. |
| r1-29 | kept | Only the comment above `wait_for_match` changed. The two-sided predicate of review fix x2 is the same. |
| r1-30 | kept | `std::ranges::find_if` returns the first endpoint that the old loop returned. No match gives `std::nullopt`. |
| r1-31 | kept | Assignment from `std::string_view` copies the same characters as the old temporary string. |
| r1-32 | kept | Only the `Spinner` class comment changed. |
| r1-33 | kept | Only the comment in the `Spinner` constructor went. |
| r1-34 | kept | The constructor always assigns a started thread, and nothing moves or detaches it. So `joinable()` was always true, and `join()` runs on the same paths. |
| r1-35 | kept | `TopicName` waits for the same reader by the same limit, and it still has 2 assertions. |
| r1-36 | kept | Only comments went. The zero `ASSERT_EQ` is still before the publisher exists, so review fix x2 holds. |
| r1-37 | kept | `EXPECT_TRUE` holds the same `wait_for_match` call with the same message. The case still has 3 assertions. |
| r1-38 | kept | `test_topic()` depends only on `getpid()`, so the stored value equals each old call. |
| r1-39 | kept | `open_admission` still runs before `admitted_stamp` reads the clock. |
| r1-40 | kept | Only the comment in `StampBasis` went. |
| r1-41 | kept | Only comments changed. The scope and the weak owner check of review fix x4 are the same. |
| r1-42 | kept | `seen` became `observer_received` in all 4 uses. |
| r1-43 | kept | `published_pixels.data()` is the old `published_address`, and its `size()` is the old `published_size` for a `uint8` vector. Both `EXPECT_EQ` calls compare the same values. |
| r1-44 | kept | Only the comment changed. The handler check of review fix x1 is the same. |
| r1-45 | kept | The case searches the same callback group with the same topic predicate. `const auto&` binds the same `SubscriptionBase::SharedPtr`. |
| r1-46 | kept | Only the CMake banner text changed. |
| r1-47 | kept | Only a block comment went. |
| r1-48 | kept | Only a block comment went. |
| r1-49 | kept | A private include directory went. Q2 passed and Q9 listed only this private removal. No PUBLIC or INTERFACE item changed. |
| r1-50 | kept | Only a block comment went. |
| r1-51 | kept | The probe still gets `rclcpp::rclcpp` through the PUBLIC link of the gateway. Q9 listed only this private removal. |
| r1-52 | kept | Only the block comment changed. The test link calls are the same. |
| r1-53 | kept | Only a block comment went. Both PRIVATE include calls stay. |
| r1-54 | kept | Only whitespace changed. |
| r1-55 | kept | Only a block comment went. |
| r1-56 | kept | Only whitespace changed. |
| r1-57 | kept | Only a block comment went. All install and `ament_export_*` calls are the same. |

No fix changed behavior or the interface, so this round has no `regression` finding.

## Deferred findings

None. The largest file in scope is `vimbax_frame_source_test.cpp` with 417 lines, below the 500-line limit for a `split` finding. The audit found no defect outside the private code and no conflict between the code and the design.
