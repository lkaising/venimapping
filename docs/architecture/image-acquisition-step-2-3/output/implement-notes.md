# Step 2-3 implement notes

These notes cover the implement task for design steps 2 and 3. Paths are relative to `src/venimapping_camera/` unless a line names another root.

## Files

### Step 2

| File | What it holds |
|---|---|
| `include/venimapping_camera/types/error.hpp` | `ErrorDomain::kAcquisition = 2` and `Error::from_acquisition`, in the form of the two existing factories. No other line changed. |
| `include/venimapping_camera/types/acquisition_error.hpp` | `AcquisitionCode` 1 to 11 with an `std::int32_t` base, `acquisition_error`, `is_acquisition`, and a `constexpr` `to_string` with one case for each code. |
| `test/acquisition_error_test.cpp` | `AcquisitionError.FixedNumbers` with a `static_assert` for each code, `kAcquisition == 2`, and the two existing domain values. `AcquisitionError.Factory` checks `from_acquisition(5, "x")`, a domain mismatch with a driver error and a gateway error of code 5, and `acquisition_error`. |
| `CMakeLists.txt` | Block `test_acquisition_error`: one `if(BUILD_TESTING)` section with `find_package(ament_cmake_gtest REQUIRED)` and the target `test_acquisition_error` over `venimapping_camera_gateway_api`. |

### Step 3

| File | What it holds |
|---|---|
| `include/venimapping_camera/image_frame.hpp` | `ImageFrameFields`, `ImageFrame::create`, the eleven accessors, the friend `frame_support::FrameFanout`, the private `Block`, and the private `stage` factory. |
| `include/venimapping_camera/frame_source.hpp` | `SubscribeOptions`, `FrameSubscriptionStats`, `EpochStart`, `FrameSourceStats`, `FrameSubscription`, and `FrameSource`, as in design section 7. |
| `src/image_frame.cpp` | `create` and `stage`. `stage` rejects a zero dimension and a 64-bit `step * height` above the span size with `kInvalidArgument`. It allocates the block with one `std::make_shared` call. |
| `src/frame_support/frame_fanout.hpp` | `FrameFanoutClock`, `QueueBlock`, `SharedState`, `FrameFanout`, and the capacity limits 1 and 4. |
| `src/frame_support/frame_fanout.cpp` | The concrete subscription, the four frame holders, the ring of 4 slots for each queue, `on_message` in the seven steps of section 7, admission, stats, and source teardown. |
| `test/fakes/test_clock.hpp`, `test/fakes/test_clock.cpp` | `TestClock` with manual realtime from the real `CLOCK_REALTIME` start value, real steady time, and one hold point in `steady_now()`. |
| `test/image_frame_test.cpp` | `ImageFrame.RejectsBadLayout`, `ImageFrame.CopySharesOwner`, and `ImageFrame.OutlivesOwnerHandle`. |
| `test/frame_fanout_test.cpp` | The 14 `Fanout.*` cases of section 11. |
| `CMakeLists.txt` | Block `venimapping_camera_frame_api`: the library over `venimapping_camera_gateway_api`, its own `install(TARGETS ... EXPORT export_${PROJECT_NAME} ...)` call, and the targets `test_image_frame` and `test_frame_fanout`. Only `test_frame_fanout` gets `src/` and `test/` on its private include path. |

The two new CMake blocks are after the `camera_gateway_probe` block and before the `Install` block. The shared `install(TARGETS ...)` call, `ament_export_targets`, and `ament_export_dependencies` did not change.

## Lock and release rules in `FrameFanout`

1. One `std::mutex` in `SharedState` is the fan-out lock. It guards the queue list, each `QueueBlock`, and the admission fields of `FrameFanout`.
2. `subscribe` makes the queue block, the list node, and the subscription before it takes the lock. Under the lock, it only splices the node.
3. A push, `close_admission`, a subscription `close`, and the `FrameFanout` destructor move removed frames into `FrameHolders`. `FrameHolders` keeps one reference for each distinct `receive_seq` in four slots. The holders and detached list nodes are locals that the code declares before the lock scope. Thus they release after the unlock.
4. A pull moves its frame out under the lock. It makes the `kFeedClosed` or `kWrongThread` error after the unlock, because the error text allocates.
5. `on_message` keeps the staged block, the incoming frame, and the holders in a scope that ends after the lock scope. Then it reads `steady_now()` again and adds the duration with an atomic add and a compare-and-exchange loop.
6. Each source counter is a `std::atomic<std::uint64_t>`. The callback writes most of them outside the lock. The admission fields, `last_admitted`, and `transport_lost` stay under the lock.
7. Lock order is the fan-out lock, then the `TestClock` lock, in `open_admission` only. No path takes them in the opposite order.

## Design items that differ or that the design does not set

1. `TestClock::wait_until_held()` keeps the design signature, which has no limit parameter. It waits at most `TestClock::kWaitLimit`, 5 s. At the limit it throws `std::runtime_error`, and GoogleTest records a failure for the case. The held `steady_now()` call also continues after 5 s if no `release_hold()` comes. Thus a broken case fails and does not hang. The tests use `std::jthread`, so an exception does not leave a joinable thread.
2. The design does not name the namespace of `TestClock`. The code uses `venimapping::camera::fakes`, after the folder name.
3. The design does not give the text of `to_string`. The code returns the enumerator name, for example `"kFeedClosed"`, and `"unknown"` for a value outside 1 to 11.
4. The design does not show the definition of `ImageFrameFields`. The code uses the field names and types of the section 7 table, with zero and empty default values. A default value lets `on_message` callers leave `receive_seq`, `stream_epoch`, and `significant_bits` at zero.
5. The design does not say if source teardown counts `frames_cleared`. The code counts each frame that teardown removes, as `close` does. `Fanout.SourceGone` expects `frames_cleared` 1.
6. `ament_add_gtest` calls `target_link_libraries` with the plain signature (`ament_cmake_gtest/cmake/ament_add_gtest_executable.cmake:53-59` in the ROS 2 Jazzy source). CMake does not accept a keyword signature on the same target. So the test targets use the plain signature. The library targets keep `PUBLIC` and `PRIVATE`.
7. `QueueBlock` and `SharedState` are structs in the private header, as the "Files" table in section 12 says. The concrete subscription class is in an unnamed namespace in `frame_fanout.cpp`, because no other file needs it.
8. The header of `CMakeLists.txt` still says that the file builds the gateway API, the Vimba X gateway, and the probe. The comment of the `Install` block still names only `src/gateway_support/`. The task rules say to keep the file header. I did not change either comment.
9. `types/error.hpp` uses `std::move` with no `<utility>` include at the run base. I did not add the include, because steps 2 and 3 do not need it.
10. `take` with a very long timeout uses `time_point::max()` as the deadline. A plain `now + timeout` would overflow the time point.
11. If the four holders are full, `FrameHolders` releases the next frame under the lock. The suffix rule of section 7 makes this path unreachable. The fallback keeps the code correct if the rule breaks.

## Code that I am not sure compiles or runs cleanly

1. `ImageFrame::stage` returns `Expected<std::shared_ptr<Block>>`, and `Block` is a private nested type. `std::make_shared<Block>` and `std::expected` use `Block` as a template argument, so access checks do not apply. I expect GCC 13 to accept this. The out-of-class definition uses a trailing return type, so `Block` resolves in class scope.
2. `ImageFrame::create` is declared inside `ImageFrame` with the return type `Expected<ImageFrame>`, while `ImageFrame` is still incomplete. A declaration does not instantiate `std::expected`, so this compiles in GCC.
3. Several returns construct `std::expected` from a converted value, for example `Expected<std::unique_ptr<FrameSubscription>>{std::move(subscription)}`. I used explicit construction to avoid a `-Wredundant-move` warning and implicit-move rules.
4. ThreadSanitizer: libstdc++ waits on a `steady_clock` deadline with `pthread_cond_clockwait`. I expect the GCC 13 `libtsan` to intercept that call. If it does not, ThreadSanitizer can report a false race in `Fanout.CloseWakesTake` and `Fanout.InFlightPushAfterLink`. A change to a `system_clock` deadline would avoid it, but a host clock step would then change the wait.
5. `ASSERT_NE(subscription, nullptr)` prints a `std::unique_ptr` on failure. GoogleTest 1.11 and later has a printer for it. An older version prints raw bytes, which still compiles.
6. `Fanout.CloseWakesTake` sleeps 20 ms before `close()`, so the consumer is most likely in the wait. If `close()` comes first, `take` still returns `kFeedClosed` at once, so the case passes either way. The 50 ms limit is the design value. A heavily loaded host under ThreadSanitizer is the only risk that I see to that limit.

## Open questions for the reviewer

1. Is the enumerator name the right text for `to_string`, or does Logan want a phrase such as "feed closed"?
2. Must source teardown count `frames_cleared`? The design says this only for `close`.
3. Must `ImageFrame::create` also reject a null owner, or a `step` below `width` for a known encoding? The design names only the zero dimension and the short payload.
4. Is a 5 s internal limit with an exception acceptable for `TestClock`, or does the design intend `wait_until_held` to take a limit and return `bool`, as `FakeFrameSource::wait_until_take_held` does?
5. Must the `CMakeLists.txt` purpose line and the `Install` comment name the frame API and `src/frame_support/`? The task rule kept them unchanged.
