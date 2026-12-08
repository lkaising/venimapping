## Task: implement design step 6

Read the design sections named in "Your role" before you edit any file. Read
the current step 5 files in `src/venimapping_camera/` in the worktree:

1. `include/venimapping_camera/acquisition_controller.hpp` and
   `src/acquisition_controller.cpp`.
2. `src/acquisition_support/control_block.{hpp,cpp}`,
   `stream_session.{hpp,cpp}`, and `lease_link.{hpp,cpp}`.
3. `include/venimapping_camera/frame_source.hpp` and
   `src/frame_support/frame_fanout.{hpp,cpp}`.
4. `test/fakes/test_clock.hpp`, `fake_frame_source.hpp`, and
   `fake_camera_gateway.hpp` (read-only).
5. `test/controller_test_support.{hpp,cpp}`,
   `controller_leases_deadlines_test.cpp`, `controller_lifecycle_test.cpp`, and
   `acquisition_controller_stress_test.cpp`.

## Writable files

Edit copies under the output root. Paths are relative to
`src/venimapping_camera/`. Do not add new files.

1. `include/venimapping_camera/acquisition_controller.hpp`
2. `src/acquisition_controller.cpp`
3. `src/acquisition_support/stream_session.hpp`
4. `src/acquisition_support/stream_session.cpp`
5. `src/acquisition_support/lease_link.hpp`
6. `src/acquisition_support/lease_link.cpp`
7. `test/controller_leases_deadlines_test.cpp`
8. `test/controller_lifecycle_test.cpp`
9. `test/controller_test_support.hpp`
10. `test/controller_test_support.cpp`
11. `test/acquisition_controller_stress_test.cpp`
12. `CMakeLists.txt`

For `CMakeLists.txt`, make only one edit. Replace the comment on line 141:

```cmake
  # Sanitizers slow both suites. Keep stress cases separate from the 33 design cases.
```

with:

```cmake
  # Sanitizers slow both suites. Keep stress cases separate from the design cases.
```

Make no other change to `CMakeLists.txt`. The harness fails the run on any
other line change in `CMakeLists.txt`.

## Implementation rules

1. Public header (`acquisition_controller.hpp`):
   1. Add `struct GetImageOptions` with
      `std::chrono::milliseconds deadline{2000};`.
   2. Add `[[nodiscard]] Expected<ImageFrame> get_image(const GetImageOptions& options);`
      on `AcquisitionController`.
   3. Keep every existing step 5 declaration and signature unchanged.
2. Non-positive deadlines and shutdown (`acquisition_controller.cpp`):
   1. Match `feed_open` through `deadline_after` and `post_request`.
   2. A `0` or negative `options.deadline` returns `kDeadlinePassed`, with no
      subscription opened and no gateway call.
   3. Any `get_image` call after `shutdown()` returns `kFeedClosed`, even when
      `options.deadline <= 0`.
3. Single deadline and caller take loop (`acquisition_controller.cpp`):
   1. Compute `const auto deadline = deadline_after(options.deadline);` once at
      `get_image` entry. Use that same `deadline` for `RequestState` and the
      take loop.
   2. Post a `RequestState` with `LeaseKind::kGetImage`, capacity `1`, and
      `deadline`, then wait on it.
   3. If the wait returns an error, return that error.
   4. Keep the delivered `Feed` in a local variable so it destroys before every
      return. Do not access `this` or `impl_` during or after the take loop.
   5. Run the take loop:
      1. Read `now = std::chrono::steady_clock::now()`. If `now >= deadline`,
         return `kDeadlinePassed`. Make no `take` call.
      2. Compute `wait = std::chrono::ceil<std::chrono::milliseconds>(deadline - now)`.
         Call `feed.take(wait)`. Because `now < deadline`, `wait` is at least
         1 ms.
      3. If `take` returns an error (including `kFeedClosed`), return it. If
         `take` returns empty, go to step 1.
      4. Read `accepted_at = std::chrono::steady_clock::now()`. If
         `accepted_at >= deadline`, drop the frame and return `kDeadlinePassed`.
      5. If `frame.receive_seq() <= cutoff`, skip the frame and go to step 1.
      6. Return the frame.
   6. Destroying the local `Feed` on return closes the subscription and posts
      the lease release without waiting for `stream_stop`.
4. Worker attach and `R` cutoff (`lease_link.{hpp,cpp}`, `stream_session.{hpp,cpp}`):
   1. Carry the `std::uint64_t` cutoff `R` through `RequestState`. Keep the
      3-argument `RequestState` constructor and `.mutex` and `.outcome`
      members intact.
   2. On `LeaseKind::kGetImage`, read `R = frames_.stats().frames_received`
      before calling `frames_.subscribe({1})`.
   3. Attach to an active stream or run the start sequence when idle. On failure
      or a checkpoint stop before `stream_start`, close the local subscription
      with no lease added and no `stream_stop`.
   4. On success, add the `LeaseLink` to `leases_` before delivering the `Feed`
      and `R`. If delivery fails because the caller already abandoned at the
      deadline, destroy the undelivered `Feed` outside `RequestState::mutex` so
      the link posts its lease release cleanly.

## Required test cases

All fakes under `test/fakes/` are read-only. Use the existing hooks on
`TestClock` (`arm_hold`, `wait_until_held`, `release_hold`),
`FakeFrameSource` (`arm_take_hold`, `wait_until_take_held`,
`release_take_hold`, `wait_for_take_calls`, `taken_seqs`,
`subscriptions_opened`), and `FakeCameraGateway` (`delay`, `on_stream_start`,
`on_stream_stop`, `wait_for_call`).

1. In `test/controller_leases_deadlines_test.cpp`:
   1. Extend `Controller.Busy` to keep the step 5 feed check and add the same
      check for a second `get_image` (returns `kRequestBusy` with no new
      gateway call and no new subscription while a `get_image` lease is active).
   2. Add these 8 exact cases following section 11:
      - `Controller.LeaseCount`
      - `Controller.WarmFreshness`
      - `Controller.InFlightFrameSkipped` (follow all 8 numbered steps in
        section 11)
      - `Controller.FrameAfterDeadlineRejected` (follow all 8 numbered steps in
        section 11)
      - `Controller.DeadlinePassed` (include
        `static_assert(GetImageOptions{}.deadline == std::chrono::milliseconds{2000});`
        and test the real 2000 ms default deadline against a 3 s `stream_start`
        block)
      - `Controller.ExpiredInQueue`
      - `Controller.ExpiredDuringMatch`
      - `Controller.StopOutsideDeadline`
2. In `test/controller_lifecycle_test.cpp`:
   1. Add these 2 exact cases following section 11:
      - `Controller.ShutdownWakesGetImage`
      - `Controller.FeedCloseThenDestroy`
   2. `test_acquisition_controller` must hold these 43 `Controller.*` cases and
      no other case.
3. In `test/acquisition_controller_stress_test.cpp`:
   1. Keep all 19 existing `ControllerStress.*` cases passing.
   2. Extend `ControllerStress.EmptyFeedAndBadOptions` to check `get_image` with
      `0ms` and `-5ms` deadlines (each returns `kDeadlinePassed`, opens no new
      subscription, and makes no new `stream_start`), and to check that
      `get_image` after `shutdown()` (including with `0ms` and `-5ms`
      deadlines) returns `kFeedClosed`.
   3. Update `ControllerStress.RandomizedChaos` to call `get_image` alongside
      `feed_open`. Check that `status().leases` never exceeds 2, at most 1
      lease of each kind is held at once (for feeds, track open `Feed` slots;
      `ControllerStatus` reports total leases only), and `get_image` after
      `shutdown()` returns `kFeedClosed`. The harness checks statically that
      `RandomizedChaos` (or a helper reachable from it) calls `get_image`.
   4. Add `ControllerStress.GetImageShutdownDestroyRace`: a repeated test
      racing concurrent `get_image` calls against `shutdown()` and controller
      destruction (covering both pending-request and waiting-in-take phases).
      Check that every call finishes within a bounded time with no sanitizer
      report.

## Test and build rules

1. Give every wait in a test a bounded timeout so no test hangs.
2. Do not detect a sanitizer to skip or relax a test.
3. Both `test_acquisition_controller` and `test_acquisition_controller_stress`
   run 5 times in a row and under ThreadSanitizer (`detect_deadlocks=1`) and
   AddressSanitizer (`detect_leaks=1`).
4. Do not set `ROS_DOMAIN_ID` or `ROS_AUTOMATIC_DISCOVERY_RANGE` in a test.
5. Write C++23 that compiles cleanly with GCC 13 under `-Wall -Wextra
   -Wpedantic`, passes `clang-tidy-20`, and has zero removable `#include`
   directives.

Write `{O}/implement-notes.md` with these sections:

1. Each changed file and what changed.
2. Each design choice you made where the design left a choice open.
3. Any place where the design was unclear or conflicted with the code.
4. Any part of the code that you want reviewers to inspect closely.
