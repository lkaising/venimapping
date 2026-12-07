# Round 1 audit findings

Round 1 audits all 12 production controller files and the step 5 block of `CMakeLists.txt` with focus `full`. Every finding preserves the frozen interfaces of `acquisition_controller.hpp` and `controller_test_access.hpp`, all five concurrency and design invariants, and the build and install model.

## src/venimapping_camera/include/venimapping_camera/acquisition_controller.hpp

Functions and declarations in order:

- `detail` forward declarations: `r1-1`
- `AcquisitionProfile`, `ControllerOptions`, `FeedOptions`, `StreamState`, `ControllerStatus`: `r1-2`
- `Feed::Feed(Feed&&)`: `r1-3`
- `Feed::operator=(Feed&&)`: `r1-3`
- `Feed::~Feed`: `r1-3`
- `Feed::take`: `r1-3`
- `Feed::try_take`: `r1-3`
- `Feed::close`: `r1-3`
- `Feed::stats`: `r1-3`
- `Feed::Feed(subscription, link)`: `r1-3`
- `AcquisitionController::create`: `r1-4`
- `AcquisitionController::~AcquisitionController`: `r1-4`
- `AcquisitionController::start`: `r1-4`
- `AcquisitionController::shutdown`: `r1-4`
- `AcquisitionController::feed_open`: `r1-4`
- `AcquisitionController::status`: `r1-4`
- `AcquisitionController::AcquisitionController`: `r1-4`

### r1-1

- File and line: `src/venimapping_camera/include/venimapping_camera/acquisition_controller.hpp`, line 22 (`detail` forward declarations).
- Category: `comments`.
- Problem: Lines 22, 24, and 26 list private `src/acquisition_support/` file paths for forward declarations in `namespace detail`. An installed public header does not need internal file paths.
- Change: Delete comment lines 22, 24, and 26.
- Safety: This change deletes comments only. The AST, frozen interface, behavior, and invariants stay the same.
- Expected delta: 0 code lines, -3 comment lines.
- Reference: `src/venimapping_camera/include/venimapping_camera/vimbax_camera_gateway.hpp`, `VimbaXCameraGateway`.

### r1-2

- File and line: `src/venimapping_camera/include/venimapping_camera/acquisition_controller.hpp`, line 30 (`AcquisitionProfile`, `ControllerOptions`, `FeedOptions`, `ControllerStatus`).
- Category: `comments`.
- Problem: Lines 30 to 84 contain 19 comment lines that restate design sections 8 and 9 prose on option structs and status fields.
- Change: Shrink the struct and field comments to 7 terse one-liners:
  1. Replace lines 30 to 32 with `// Expected camera profile read back and corrected before start (design section 8).`.
  2. Replace lines 37 to 38 with `// Under TriggerSelector FrameStart.`.
  3. Replace lines 43 to 44 with `// Must be on the driver start gate (design section 8).`.
  4. Replace lines 50 to 51 with `// Idle time after last release; create() requires 0 in step 5.`.
  5. Replace line 56 with `// 1 to 4.`.
  6. Replace lines 58 to 59 with `// Caller deadline from call time (design section 8).`.
  7. Delete lines 77, 79 to 80, and 82 to 83, and add `// Snapshot of stream state, leases, epoch, and last errors (design sections 8, 9).` above `struct ControllerStatus`.
- Safety: This change edits comments only. The AST, frozen interface, behavior, and invariants stay the same.
- Expected delta: 0 code lines, -12 comment lines.
- Reference: `src/venimapping_camera/include/venimapping_camera/vimbax_camera_gateway.hpp`, `VimbaXCameraGateway`.

### r1-3

- File and line: `src/venimapping_camera/include/venimapping_camera/acquisition_controller.hpp`, line 87 (`Feed`).
- Category: `comments`.
- Problem: Lines 87 to 123 contain 15 comment lines on `Feed` that restate move rules, destructor behavior, and private `LeaseLink` details from design section 8.
- Change: Shrink `Feed` comments to 3 terse one-liners:
  1. Replace lines 87 to 89 with `// Move-only sole owner of one FrameSubscription; may outlive controller (design section 8).`.
  2. Delete lines 92 to 93, 95, 99, 109, 113, 119 to 120, and 122.
  3. Replace lines 102 to 103 with `// Empty means timeout or no frames; first pull binds consumer thread (design section 8).`.
  4. Replace lines 106 to 107 with `// Any thread, idempotent; does not wait for stream_stop.`.
- Safety: This change edits comments only. The AST, frozen interface, behavior, and invariants stay the same.
- Expected delta: 0 code lines, -12 comment lines.
- Reference: `src/venimapping_camera/include/venimapping_camera/vimbax_camera_gateway.hpp`, `VimbaXCameraGateway`.

### r1-4

- File and line: `src/venimapping_camera/include/venimapping_camera/acquisition_controller.hpp`, line 126 (`AcquisitionController`).
- Category: `comments`.
- Problem: Lines 126 to 187 contain 28 comment lines on `AcquisitionController` that restate design sections 8 and 9 prose across multi-line blocks and private members.
- Change: Shrink `AcquisitionController` comments to 9 terse lines:
  1. Replace lines 126 to 132 with `// Serializes gateway and FrameSource calls on one worker thread (design section 8).` and `// Caller keeps gateway and frames alive until destruction.`.
  2. Replace lines 135 to 137 with `// Runs first on worker thread; must return in bounded time (design section 8).`.
  3. Replace lines 140 to 141 with `// Validates options without starting a thread (design sections 8, 9).`.
  4. Replace lines 152 to 153 with `// Runs shutdown(); do not destroy on worker thread or during start().`.
  5. Replace lines 156 to 159 with `// Starts worker; awaits worker exit on error or concurrent shutdown (design section 8).`.
  6. Replace lines 162 to 164 with `// Any thread, idempotent; awaits worker exit except on worker thread (design section 8).`.
  7. Replace lines 167 to 169 with `// Any thread; waits for delivery or deadline; one open feed in phase 1 (design section 8).`.
  8. Replace lines 172 to 173 with `// Any thread (design section 8).`.
  9. Delete lines 177 to 178 and line 186.
- Safety: This change edits comments only. The AST, frozen interface, behavior, and invariants stay the same.
- Expected delta: 0 code lines, -19 comment lines.
- Reference: `src/venimapping_camera/include/venimapping_camera/vimbax_camera_gateway.hpp`, `VimbaXCameraGateway`.

## src/venimapping_camera/src/acquisition_controller.cpp

Functions in order:

- File scope section dividers: `r1-7`
- `deadline_after`: `r1-5`
- `invalid_option`: no finding
- `validate`: `r1-6`
- `AcquisitionController::Impl::Impl`: no finding
- `AcquisitionController::Impl` special members and fields: `r1-8`, `r1-9`
- `AcquisitionController::Impl::open`: `r1-9`
- `AcquisitionController::create`: no finding
- `AcquisitionController::AcquisitionController`: no finding
- `AcquisitionController::~AcquisitionController`: no finding
- `AcquisitionController::start`: `r1-10`
- `AcquisitionController::shutdown`: `r1-11`
- `AcquisitionController::feed_open`: no finding
- `AcquisitionController::status`: no finding
- `Feed::Feed(subscription, link)`: no finding
- `Feed::Feed(Feed&&)`: `r1-12`
- `Feed::operator=(Feed&&)`: no finding
- `Feed::~Feed`: no finding
- `Feed::take`: no finding
- `Feed::try_take`: no finding
- `Feed::close`: no finding
- `Feed::stats`: no finding
- `ControllerTestAccess::set_before_init_wait`: no finding
- `ControllerTestAccess::queued_requests`: no finding

### r1-5

- File and line: `src/venimapping_camera/src/acquisition_controller.cpp`, line 29 (`deadline_after`).
- Category: `best-practice`.
- Problem: `deadline_after` only calls `SteadyClock::now()` and duration arithmetic, which are `noexcept`, yet it omits `noexcept`. Lines 32 to 33 and 37 also use 3 comment lines for one overflow guard.
- Change: Add `noexcept` to `deadline_after` on line 29. Replace lines 32 to 33 with `// Clamp non-positive or huge timeouts to prevent steady_clock overflow.` and delete line 37.
- Safety: `SteadyClock::now()`, `duration_cast`, and comparisons are `noexcept`. The helper is in an anonymous namespace, so behavior and public interface stay the same.
- Expected delta: 0 code lines, -2 comment lines.
- Reference: `src/venimapping_camera/src/gateway_support/vimbax_response_conversion.cpp`, `to_feature_data_type`.

### r1-6

- File and line: `src/venimapping_camera/src/acquisition_controller.cpp`, line 64 (`validate`).
- Category: `comments`.
- Problem: Comment line 64 and lines 85 to 86 restate the adjacent checks and error strings for `pixel_format` and `linger`.
- Change: Delete comment lines 64, 85, and 86.
- Safety: This change deletes comments only. Behavior, invariants, and interface stay the same.
- Expected delta: 0 code lines, -3 comment lines.
- Reference: `src/venimapping_camera/src/vimbax_camera_gateway.cpp`, `VimbaXCameraGateway::create`.

### r1-7

- File and line: `src/venimapping_camera/src/acquisition_controller.cpp`, line 97 (file scope).
- Category: `comments`.
- Problem: Four 3-line comment banners (lines 97 to 99, 139 to 141, 200 to 202, and 266 to 268) divide sections of a 285-line file. The 574-line reference file `vimbax_camera_gateway.cpp` uses no section dividers.
- Change: Delete lines 97 to 99, 139 to 141, 200 to 202, and 266 to 268.
- Safety: This change deletes comments only. Behavior, invariants, and interface stay the same.
- Expected delta: 0 code lines, -12 comment lines.
- Reference: `src/venimapping_camera/src/vimbax_camera_gateway.cpp`, `VimbaXCameraGateway`.

### r1-8

- File and line: `src/venimapping_camera/src/acquisition_controller.cpp`, line 108 (`AcquisitionController::Impl`).
- Category: `reduction`.
- Problem: Lines 108 to 112 declare four deleted copy and move members plus a defaulted destructor. `detail::StreamSession` already deletes copy and move, so Rule of Zero gives the same type traits without those 5 lines.
- Change: Delete lines 108 to 112 in `struct AcquisitionController::Impl`.
- Safety: `Impl` is private to `acquisition_controller.cpp`. Because `StreamSession` deletes copy and move, `Impl` stays non-copyable and non-movable with identical destruction semantics.
- Expected delta: -5 code lines, 0 comment lines.

### r1-9

- File and line: `src/venimapping_camera/src/acquisition_controller.cpp`, line 114 (`AcquisitionController::Impl`).
- Category: `comments`.
- Problem: `Impl` has 5 comment lines. Line 114 restates `feed_open`, line 133 repeats `ControlBlock` ownership from `control_block.hpp`, and lines 122 to 123 wrap one lifetime-pinning rule across two lines.
- Change: Delete lines 114 and 133. Replace lines 122 to 123 with `// Pin ControlBlock across post_request() only; drop before wait().`. Keep line 135.
- Safety: This change edits comments only. It keeps the protected Invariant 2 pinning rule and the worker-only rule on `session`.
- Expected delta: 0 code lines, -3 comment lines.

### r1-10

- File and line: `src/venimapping_camera/src/acquisition_controller.cpp`, line 169 (`AcquisitionController::start`).
- Category: `reduction`.
- Problem: Lines 169 to 174 introduce a single-use reference `session` and a separate `refused` variable before the `if` check. Line 175 is also wordy.
- Change: Replace lines 169 to 175 with:

```cpp
  if (auto refused = impl_->control->launch_worker(
          std::move(init),
          [this](const WorkerInit& worker_init) { impl_->session.run(worker_init); })) {
    return std::unexpected(std::move(*refused));
  }
  // Run test hook with no lock held.
```

- Safety: `~AcquisitionController` joins the worker thread before `impl_` or `this` is destroyed, so capturing `this` is safe. Behavior, lock order, and interface stay the same.
- Expected delta: -1 code line, 0 comment lines.
- Reference: `src/venimapping_camera/src/vimbax_camera_gateway.cpp`, `VimbaXCameraGateway::call`.

### r1-11

- File and line: `src/venimapping_camera/src/acquisition_controller.cpp`, line 184 (`AcquisitionController::shutdown`).
- Category: `comments`.
- Problem: Lines 184 to 185 take two lines to state the `ControlBlock` pinning rule in `shutdown()`.
- Change: Replace lines 184 to 185 with `// Pin ControlBlock across shutdown() against a concurrent destructor.`.
- Safety: This change edits comments only and keeps the protected Invariant 2 lifetime-pinning rule.
- Expected delta: 0 code lines, -1 comment line.

### r1-12

- File and line: `src/venimapping_camera/src/acquisition_controller.cpp`, line 210 (`Feed::Feed`).
- Category: `reduction`.
- Problem: Lines 210 to 213 manually move `subscription_` and `link_` in the out-of-line move constructor, which duplicates the compiler-generated memberwise move.
- Change: Replace lines 210 to 213 with `Feed::Feed(Feed&& other) noexcept = default;`.
- Safety: Both members are `std::shared_ptr`, so `= default` moves them identically and leaves `other` empty. The declaration in `acquisition_controller.hpp` does not change, so the Q7 AST stays identical.
- Expected delta: -3 code lines, 0 comment lines.

## src/venimapping_camera/src/acquisition_support/control_block.hpp

Functions in order:

- `ControlBlock` class comments and private aliases: `r1-13`, `r1-15`
- `ControlBlock::launch_worker`: `r1-13`
- `ControlBlock::record_init_result`: `r1-13`
- `ControlBlock::await_init`: `r1-13`
- `ControlBlock::shutdown`: no finding
- `ControlBlock::on_worker_thread`: no finding
- `ControlBlock::post_request`: `r1-13`
- `ControlBlock::status`: no finding
- `ControlBlock::post_release`: `r1-13`
- `ControlBlock::stop_requested`: no finding
- `ControlBlock::queued_requests`: `r1-13`
- `ControlBlock::fail_pending`: `r1-13`
- `ControlBlock::close_and_fail`: `r1-13`
- `ControlBlock::wait_until`: `r1-13`
- `ControlBlock::set_state`: no finding
- `ControlBlock::publish_leases`: no finding
- `ControlBlock::publish_state_and_leases`: `r1-13`
- `ControlBlock::record_last_error`: no finding
- `ControlBlock::record_reconciliation`: no finding
- `ControlBlock::record_epoch`: no finding
- `ControlBlock::reported`: `r1-14`
- `ControlBlock::is_stopping_or_stopped_locked`: no finding
- `ControlBlock::stop_wait_locked`: no finding
- `ControlBlock::close_and_fail_locked`: no finding
- `ControlBlock::complete_all_locked`: `r1-13`

### r1-13

- File and line: `src/venimapping_camera/src/acquisition_support/control_block.hpp`, line 21 (`ControlBlock`).
- Category: `comments`.
- Problem: `control_block.hpp` has 31 comment lines, mostly section dividers and multi-line prose that restate method names and design section 8 steps.
- Change: Replace lines 21 to 25 with `// Shared with LeaseLink so releases can outlive the controller. One mutex_ guards all state` and `// with two CVs; lock order is mutex_ -> RequestState::mutex.`. Delete lines 31, 45, 47 to 48, 50 to 51, 53, 58, 60 to 61, 65, 67 to 69, 72, 74 to 75, 77 to 78, 80, 83, 87, and 112. Keep lines 107 and 109. Line 92 is removed with `reported()` in `r1-14`.
- Safety: This change edits comments only. It keeps the ownership rule, single-mutex and lock-order rules, `_locked` precondition, and unlock-around-join rule.
- Expected delta: 0 code lines, -26 comment lines.
- Reference: `src/venimapping_camera/src/gateway_support/vimbax_service_calls.hpp`, `wait_for_service`.

### r1-14

- File and line: `src/venimapping_camera/src/acquisition_support/control_block.hpp`, line 92 (`ControlBlock::reported`).
- Category: `dead-code`.
- Problem: `ControlBlock::reported()` has one caller (`StreamSession::wedged_error`), which reads only `last_error` and `last_reconciliation`. `ControlBlock::status()` returns the exact same `last_error` and `last_reconciliation`.
- Change: Delete comment line 92 and declaration line 93 (`[[nodiscard]] ControllerStatus reported() const;`). Depends on `r1-17` (`control_block.cpp`) and `r1-39` (`stream_session.cpp`).
- Safety: `ControlBlock` is private to `acquisition_support` and no test calls `reported()`. `status()` returns identical `last_error` and `last_reconciliation` under `mutex_`.
- Expected delta: -1 code line, -1 comment line.

### r1-15

- File and line: `src/venimapping_camera/src/acquisition_support/control_block.hpp`, line 104 (`ControlBlock`).
- Category: `reduction`.
- Problem: Line 104 declares `using Mutex = std::mutex;`, which aliases a short standard type used only twice in the class.
- Change: Delete line 104, change line 105 to `using Lock = std::unique_lock<std::mutex>;`, and change line 115 to `mutable std::mutex mutex_;`.
- Safety: `Mutex` is a private alias inside `ControlBlock`. The underlying `std::mutex` type and single-mutex invariant stay identical.
- Expected delta: -1 code line, 0 comment lines.

## src/venimapping_camera/src/acquisition_support/control_block.cpp

Functions in order:

- File scope section dividers: `r1-19`
- `ControlBlock::launch_worker`: `r1-16`, `r1-19`
- `ControlBlock::record_init_result`: `r1-19`
- `ControlBlock::await_init`: `r1-18`, `r1-19`
- `ControlBlock::shutdown`: `r1-19`
- `ControlBlock::on_worker_thread`: no finding
- `ControlBlock::is_stopping_or_stopped_locked`: no finding
- `ControlBlock::stop_wait_locked`: `r1-19`
- `ControlBlock::post_request`: `r1-19`
- `ControlBlock::status`: `r1-19`
- `ControlBlock::post_release`: no finding
- `ControlBlock::stop_requested`: no finding
- `ControlBlock::queued_requests`: no finding
- `ControlBlock::fail_pending`: no finding
- `ControlBlock::close_and_fail`: no finding
- `ControlBlock::wait_until`: `r1-19`
- `ControlBlock::close_and_fail_locked`: no finding
- `ControlBlock::complete_all_locked`: no finding
- `ControlBlock::set_state`: no finding
- `ControlBlock::publish_leases`: no finding
- `ControlBlock::publish_state_and_leases`: no finding
- `ControlBlock::record_last_error`: no finding
- `ControlBlock::record_reconciliation`: no finding
- `ControlBlock::record_epoch`: no finding
- `ControlBlock::reported`: `r1-17`

### r1-16

- File and line: `src/venimapping_camera/src/acquisition_support/control_block.cpp`, line 40 (`ControlBlock::launch_worker`).
- Category: `readability`.
- Problem: Line 40 is 102 columns wide, which breaks the 100-column limit.
- Change: Wrap line 40 across two lines:

```cpp
  worker_ = std::thread{
      [run = std::move(body), worker_init = std::move(init)] { run(worker_init); }};
```

- Safety: Formatting-only change. Worker creation, `worker_id_` capture, and `mutex_` lock scope stay identical.
- Expected delta: +1 code line, 0 comment lines.
- Buys: Brings line 40 from 102 columns within the 100-column style rule.

### r1-17

- File and line: `src/venimapping_camera/src/acquisition_support/control_block.cpp`, line 302 (`ControlBlock::reported`).
- Category: `dead-code`.
- Problem: `ControlBlock::reported()` duplicates `ControlBlock::status()` for a single caller that does not read `state`.
- Change: Delete `ControlBlock::reported()` on lines 302 to 306. Depends on `r1-14` (`control_block.hpp`) and `r1-39` (`stream_session.cpp`).
- Safety: No test or other production code calls `reported()`. `status()` returns identical `last_error` and `last_reconciliation` under `mutex_`.
- Expected delta: -5 code lines, 0 comment lines.

### r1-18

- File and line: `src/venimapping_camera/src/acquisition_support/control_block.cpp`, line 67 (`ControlBlock::await_init`).
- Category: `reduction`.
- Problem: Lines 68 to 70 write a manual `while` loop around `lifecycle_changed_.wait(lock)` with comment line 67 explaining it, while `stop_wait_locked` on line 159 uses the predicate overload.
- Change: Delete line 67 and replace lines 68 to 70 with `lifecycle_changed_.wait(lock, [this] { return init_result_.has_value(); });`.
- Safety: `std::condition_variable::wait(lock, pred)` executes the exact same loop under `lock`. Wake semantics and lock state stay identical.
- Expected delta: -2 code lines, -1 comment line.

### r1-19

- File and line: `src/venimapping_camera/src/acquisition_support/control_block.cpp`, line 20 (`ControlBlock`).
- Category: `comments`.
- Problem: `control_block.cpp` has 27 remaining comment lines (after `r1-18`): 4 section dividers, 8 narration lines, and 15 multi-line lines for 6 protected lock rules. Lines 38 to 39 also misstate why `shutdown()` inside `init` sees `worker_id_` (`shutdown()` takes `mutex_`).
- Change: Delete section dividers on lines 20, 162, 189, and 263 and narration lines 71, 89, 143 to 144, 179 to 180, and 238 to 239. Tighten the 6 protected comments to one line each:
  1. Lines 38 to 39: `// Hold mutex_ across thread start so shutdown() in init sees worker_id_ and kStarting.`
  2. Lines 53 to 56: `// Close queue under mutex_ with init_result_ so post_request() never races.`
  3. Line 97: `// Worker cannot join itself; inside WorkerInit only request stop.`
  4. Lines 109 to 112: `// Close queue under mutex_ with kStopped so a concurrent shutdown() sees it closed.`
  5. Lines 153 to 154: `// Clear worker_id_ after join so a reused OS thread id cannot match.`
  6. Lines 171 to 172: `// Notify under mutex_ so a concurrent destructor cannot destroy worker_wake_ first.`
- Safety: This change edits comments only. Every protected thread, lock-order, and Invariant 1 and 2 rule remains documented.
- Expected delta: 0 code lines, -21 comment lines.
- Reference: `src/venimapping_camera/src/vimbax_camera_gateway.cpp`, `VimbaXCameraGateway`.

## src/venimapping_camera/src/acquisition_support/lease_link.hpp

Functions in order:

- `busy_error`: `r1-20`
- `feed_closed_error`: `r1-20`
- `RequestState::RequestState`: `r1-21`
- `RequestState::wait`: `r1-20`
- `RequestState::deliver`: `r1-20`
- `RequestState::complete`: `r1-20`
- `RequestState::check_deadline`: `r1-20`
- `RequestState::finish` (new private helper): `r1-22`
- `check_point`: `r1-20`
- `LeaseLink::LeaseLink`: no finding
- `LeaseLink::release`: `r1-20`
- `LeaseLink::close_subscription`: `r1-20`
- `LeaseLink::released`: no finding
- `LeaseLink::kind`: no finding

### r1-20

- File and line: `src/venimapping_camera/src/acquisition_support/lease_link.hpp`, line 31 (`RequestState`, `LeaseLink`).
- Category: `comments`.
- Problem: `lease_link.hpp` has 28 comment lines, many restating method names or wrapping single concurrency rules across 2 to 3 lines.
- Change: Delete lines 31 to 32, 39 to 40, 43, 60 to 61, 66, 68 to 69, 83 to 85, and 118. Replace lines 46 to 48 with `// Shared by caller and worker; only one transition leaves kPending.`. Replace lines 63 to 64 with `// Checks deadline under mutex; destroys an undelivered Feed after unlock.`. Keep line 78. Replace lines 88 to 90 with `// Lock-free lease identity shared by Feed and worker via weak_ptr and atomic released_.`. Replace lines 103 to 105 with `// Closes subscription before atomic released_ exchange; posts release at most once.`. Replace lines 108 to 109 with `// Shutdown step 2: closes subscription without setting released_.`.
- Safety: This change edits comments only. It preserves all protected lock, lifetime, and Invariant 3 rules.
- Expected delta: 0 code lines, -22 comment lines.
- Reference: `src/venimapping_camera/src/gateway_support/gateway_errors.hpp`, `GatewayDiagnostic`.

### r1-21

- File and line: `src/venimapping_camera/src/acquisition_support/lease_link.hpp`, line 50 (`RequestState::RequestState`).
- Category: `best-practice`.
- Problem: `RequestState`'s constructor initializes only scalar, `time_point`, `mutex`, `condition_variable`, and empty `optional` members, yet omits `noexcept`.
- Change: Add `noexcept` to the `RequestState` constructor declaration on line 52. Depends on `r1-24` (`lease_link.cpp`).
- Safety: All member initializers are `noexcept`. Callers in `acquisition_controller.cpp` and `acquisition_controller_stress_test.cpp` remain compatible.
- Expected delta: 0 code lines, 0 comment lines.

### r1-22

- File and line: `src/venimapping_camera/src/acquisition_support/lease_link.hpp`, line 80 (`RequestState::finish`).
- Category: `duplication`.
- Problem: `RequestState::deliver` and `RequestState::complete` in `lease_link.cpp` duplicate the exact same locking, deadline, transition, and notify logic.
- Change: After line 80 (`std::optional<Expected<Feed>> result;`), add a `private:` section declaring `void finish(Expected<Feed> value);`. Depends on `r1-26` (`lease_link.cpp`).
- Safety: All existing public members of `RequestState` stay public for `acquisition_controller_stress_test.cpp`. `RequestState::mutex` remains a leaf lock.
- Expected delta: +2 code lines, 0 comment lines.
- Buys: Supports deduplicating `RequestState::deliver` and `RequestState::complete` in `lease_link.cpp` (`r1-26`), removing 8 code lines and 3 cognitive complexity.

## src/venimapping_camera/src/acquisition_support/lease_link.cpp

Functions in order:

- File scope section dividers: `r1-28`
- `deadline_error`: no finding
- `busy_error`: `r1-23`
- `feed_closed_error`: no finding
- `RequestState::RequestState`: `r1-24`
- `RequestState::wait`: `r1-25`
- `RequestState::deliver`: `r1-26`
- `RequestState::complete`: `r1-26`
- `RequestState::check_deadline`: `r1-27`
- `check_point`: `r1-28`
- `LeaseLink::LeaseLink`: no finding
- `LeaseLink::release`: no finding
- `LeaseLink::close_subscription`: no finding
- `LeaseLink::released`: no finding
- `LeaseLink::kind`: no finding

### r1-23

- File and line: `src/venimapping_camera/src/acquisition_support/lease_link.cpp`, line 27 (`busy_error`).
- Category: `reduction`.
- Problem: `busy_error` uses a 10-line `switch` with a break-to-fallthrough pattern to pick between two string literals for a two-enumerator enum.
- Change: Replace lines 29 to 37 with:

```cpp
  const char* const text =
      kind == LeaseKind::kGetImage
          ? "a get image is already outstanding; phase 1 allows one get image"
          : "a feed is already open; phase 1 allows one feed";
  return acquisition_error(AcquisitionCode::kRequestBusy, text);
```

- Safety: Returns the exact same `AcquisitionCode::kRequestBusy` and text for `kGetImage`, `kFeed`, and any other cast value. Lowers cognitive complexity by 1.
- Expected delta: -4 code lines, 0 comment lines.

### r1-24

- File and line: `src/venimapping_camera/src/acquisition_support/lease_link.cpp`, line 48 (`RequestState::RequestState`).
- Category: `best-practice`.
- Problem: `RequestState::RequestState` omits `noexcept` even though every member initializer is `noexcept`.
- Change: Add `noexcept` to `RequestState::RequestState` on line 50. Depends on `r1-21` (`lease_link.hpp`).
- Safety: Every initialized member has a `noexcept` constructor. Behavior and layout stay identical.
- Expected delta: 0 code lines, 0 comment lines.

### r1-25

- File and line: `src/venimapping_camera/src/acquisition_support/lease_link.cpp`, line 55 (`RequestState::wait`).
- Category: `reduction`.
- Problem: Lines 58 to 68 bind a single-use `bool finished` and repeat `return std::unexpected(deadline_error());` on two consecutive branches even though the first sets `outcome` to `kAbandoned`.
- Change: Delete comment line 62 and replace lines 58 to 68 with:

```cpp
  if (!changed.wait_until(
          lock, deadline, [this] { return outcome != RequestOutcome::kPending; })) {
    outcome = RequestOutcome::kAbandoned;
  }
  if (outcome == RequestOutcome::kAbandoned || !result.has_value()) {
    return std::unexpected(deadline_error());
  }
```

- Safety: On timeout, `outcome` becomes `kAbandoned` and the next `if` returns `deadline_error()` immediately. Every branch returns the exact same result under the same lock.
- Expected delta: -2 code lines, -1 comment line.

### r1-26

- File and line: `src/venimapping_camera/src/acquisition_support/lease_link.cpp`, line 72 (`RequestState::deliver`, `RequestState::complete`).
- Category: `duplication`.
- Problem: `RequestState::deliver` (lines 72 to 88) and `RequestState::complete` (lines 90 to 105) duplicate the exact same mutex lock, `kPending` check, deadline check, transition, and `notify_all()` sequence.
- Change: Forward `deliver` and `complete` to a private `RequestState::finish(Expected<Feed> value)`:

```cpp
void RequestState::deliver(Feed feed)
{
  finish(std::move(feed));
}

void RequestState::complete(Error error)
{
  finish(std::unexpected(std::move(error)));
}

void RequestState::finish(Expected<Feed> value)
{
  {
    const std::lock_guard lock{mutex};
    if (outcome != RequestOutcome::kPending) {
      return;
    }
    if (std::chrono::steady_clock::now() >= deadline) {
      outcome = RequestOutcome::kAbandoned;
    } else {
      outcome = RequestOutcome::kDelivered;
      result.emplace(std::move(value));
    }
  }
  changed.notify_all();
  // An undelivered Feed inside value goes away here, outside RequestState::mutex.
}
```

Depends on `r1-22` (`lease_link.hpp`).
- Safety: Invariant 1 holds strictly because `lock_guard` destroys before parameter `value` on both early return and deadline expiry, so an undelivered `Feed` always destroys outside `RequestState::mutex`. `complete(Error)` never holds a `Feed`, so it never calls `Feed::~Feed` under `ControlBlock::mutex_`. Lowers cognitive complexity by 3.
- Expected delta: -8 code lines, 0 comment lines.

### r1-27

- File and line: `src/venimapping_camera/src/acquisition_support/lease_link.cpp`, line 107 (`RequestState::check_deadline`).
- Category: `reduction`.
- Problem: Lines 109 to 125 use a `bool abandoned_now` flag, an extra inner block, and a second `if` check just to unlock `mutex` before calling `changed.notify_all()`.
- Change: Replace the body of `RequestState::check_deadline` with:

```cpp
CheckPoint RequestState::check_deadline()
{
  std::unique_lock lock{mutex};
  if (outcome == RequestOutcome::kAbandoned) {
    return CheckPoint::kExpired;
  }
  if (std::chrono::steady_clock::now() < deadline) {
    return CheckPoint::kContinue;
  }
  if (outcome == RequestOutcome::kPending) {
    outcome = RequestOutcome::kAbandoned;
    lock.unlock();
    changed.notify_all();
  }
  return CheckPoint::kExpired;
}
```

- Safety: `lock.unlock()` runs strictly before `changed.notify_all()`, preserving unlock-before-notify semantics and every return value. Lowers cognitive complexity by 1.
- Expected delta: -5 code lines, 0 comment lines.

### r1-28

- File and line: `src/venimapping_camera/src/acquisition_support/lease_link.cpp`, line 46 (file scope, `check_point`).
- Category: `comments`.
- Problem: Section dividers on lines 46 and 141 and the narration comment on line 134 add noise without documenting a hidden constraint.
- Change: Delete comment lines 46, 134, and 141.
- Safety: This change deletes comments only. Behavior, invariants, and interface stay the same.
- Expected delta: 0 code lines, -3 comment lines.
- Reference: `src/venimapping_camera/src/vimbax_camera_gateway.cpp`, `VimbaXCameraGateway`.

## src/venimapping_camera/src/acquisition_support/stream_session.hpp

Functions in order:

- `StreamSession` class, `StartFailure`, `StartAttempt`, `SyncedProfile`, members: `r1-32`
- `StreamSession::StreamSession`: no finding
- `StreamSession::run`: `r1-32`
- `StreamSession::stopped`: no finding
- `StreamSession::failed`: no finding
- `StreamSession::serve`: no finding
- `StreamSession::run_shutdown_steps`: no finding
- `StreamSession::stop_for_shutdown`: no finding
- `StreamSession::run_reconciliation_stop` (new private helper): `r1-29`
- `StreamSession::handle_request`: no finding
- `StreamSession::answer`: no finding
- `StreamSession::refuse`: no finding
- `StreamSession::prepare_stream`: no finding
- `StreamSession::run_start_sequence`: no finding
- `StreamSession::sync_profile`: no finding
- `StreamSession::check_final_reading`: no finding
- `StreamSession::wait_for_match`: no finding
- `StreamSession::open_and_start`: no finding
- `StreamSession::pass_check`: `r1-32`
- `StreamSession::call_check`: `r1-30`
- `StreamSession::fail_start`: `r1-32`
- `StreamSession::readback_failure`: `r1-31`
- `StreamSession::recover_from_stream_failure`: no finding
- `StreamSession::check_point`: no finding
- `StreamSession::deliver`: no finding
- `StreamSession::fail_request`: no finding
- `StreamSession::process_releases`: no finding
- `StreamSession::run_last_release`: no finding
- `StreamSession::wedged_error`: no finding
- `StreamSession::set_state`: `r1-32`
- `StreamSession::publish_leases`: no finding
- `StreamSession::publish_state_and_leases`: `r1-30`

### r1-29

- File and line: `src/venimapping_camera/src/acquisition_support/stream_session.hpp`, line 72 (`StreamSession::run_reconciliation_stop`).
- Category: `duplication`.
- Problem: `stop_for_shutdown()` and `recover_from_stream_failure()` in `stream_session.cpp` repeat the exact same reconciliation `stream_stop()`, `stop_confirmed_`, and `record_reconciliation()` logic three times.
- Change: Declare `[[nodiscard]] Expected<void> run_reconciliation_stop();` after `stop_for_shutdown()` on line 72. Depends on `r1-34` (`stream_session.cpp`).
- Safety: Private worker-only member on `StreamSession`. Keeps 0 mutexes and changes no public interface or invariant.
- Expected delta: +1 code line, 0 comment lines.
- Buys: Supports removing three copies of the reconciliation stop block in `stream_session.cpp` (`r1-34`), cutting 5 code lines and 2 cognitive complexity.

### r1-30

- File and line: `src/venimapping_camera/src/acquisition_support/stream_session.hpp`, line 86 (`StreamSession::call_check`, `StreamSession::publish_state_and_leases`).
- Category: `reduction`.
- Problem: `call_check` (line 86) and `publish_state_and_leases` (line 102) are single-use one-line forwarding wrappers.
- Change: Delete comment line 85, declaration line 86 (`call_check`), and declaration line 102 (`publish_state_and_leases`). Depends on `r1-37` (`stream_session.cpp`).
- Safety: Both are private helpers with one call site each. Inlining them keeps `ControlBlock::publish_state_and_leases()` atomic on cold start (Invariant 4).
- Expected delta: -2 code lines, -1 comment line.

### r1-31

- File and line: `src/venimapping_camera/src/acquisition_support/stream_session.hpp`, line 90 (`StreamSession::readback_failure`).
- Category: `readability`.
- Problem: Line 90 is 103 columns wide, which breaks the 100-column limit.
- Change: Wrap lines 89 to 90 across three lines:

```cpp
  [[nodiscard]] std::unexpected<StartFailure> readback_failure(
      StartAttempt& attempt,
      acquisition_support::ReadbackStop stop);
```

- Safety: Formatting-only change. Function signature and behavior stay identical.
- Expected delta: +1 code line, 0 comment lines.
- Buys: Brings line 90 from 103 columns within the 100-column style rule.

### r1-32

- File and line: `src/venimapping_camera/src/acquisition_support/stream_session.hpp`, line 17 (`StreamSession`).
- Category: `comments`.
- Problem: `stream_session.hpp` has 18 remaining comment lines (after `r1-30`) that mostly restate private struct and method names.
- Change: Replace lines 17 to 18 with `// Worker-thread only (no mutexes); shared state lives in ControlBlock.`. Delete lines 32 to 33, 37 to 38, 48, 50, 52, 59, 62, 83, 87, 99, and 110. Replace lines 54 to 55 with `// Keeps an earlier corrective-write error from being overwritten by final mismatch.`. Replace line 113 with `// Recorded at open_admission for step 7 silence checks (design section 8).`.
- Safety: This change edits comments only. It preserves the worker-only thread rule, `error_recorded` rule, and step-7 note for `admission_opened_at_`.
- Expected delta: 0 code lines, -15 comment lines.

## src/venimapping_camera/src/acquisition_support/stream_session.cpp

Functions in order:

- File scope constants and section dividers: `r1-40`
- `is_driver_code`: no finding
- `not_matched_error`: no finding
- `write_note`: no finding
- `StreamSession::StreamSession`: no finding
- `StreamSession::stopped`: no finding
- `StreamSession::failed`: `r1-33`
- `StreamSession::run`: no finding
- `StreamSession::serve`: no finding
- `StreamSession::run_shutdown_steps`: `r1-40`
- `StreamSession::stop_for_shutdown`: `r1-34`
- `StreamSession::handle_request`: `r1-37`, `r1-40`
- `StreamSession::answer`: `r1-40`
- `StreamSession::refuse`: `r1-35`, `r1-40`
- `StreamSession::prepare_stream`: `r1-40`
- `StreamSession::run_start_sequence`: `r1-36`
- `StreamSession::sync_profile`: `r1-37`, `r1-40`
- `StreamSession::check_final_reading`: `r1-40`
- `StreamSession::wait_for_match`: `r1-40`
- `StreamSession::open_and_start`: `r1-40`
- `StreamSession::pass_check`: no finding
- `StreamSession::call_check`: `r1-37`
- `StreamSession::fail_start`: no finding
- `StreamSession::readback_failure`: no finding
- `StreamSession::recover_from_stream_failure`: `r1-34`, `r1-40`
- `StreamSession::check_point`: no finding
- `StreamSession::deliver`: no finding
- `StreamSession::fail_request`: no finding
- `StreamSession::process_releases`: `r1-38`
- `StreamSession::run_last_release`: `r1-40`
- `StreamSession::wedged_error`: `r1-39`
- `StreamSession::set_state`: no finding
- `StreamSession::publish_leases`: no finding
- `StreamSession::publish_state_and_leases`: `r1-37`

### r1-33

- File and line: `src/venimapping_camera/src/acquisition_support/stream_session.cpp`, line 80 (`StreamSession::failed`).
- Category: `readability`.
- Problem: Line 80 is 103 columns wide, which breaks the 100-column limit.
- Change: Wrap line 80 across two lines:

```cpp
  return std::unexpected(
      StartFailure{.stopped_by = CheckPoint::kContinue, .error = std::move(error)});
```

- Safety: Formatting-only change. Return value and move semantics stay identical.
- Expected delta: +1 code line, 0 comment lines.
- Buys: Brings line 80 from 103 columns within the 100-column style rule.

### r1-34

- File and line: `src/venimapping_camera/src/acquisition_support/stream_session.cpp`, line 137 (`StreamSession::stop_for_shutdown`, `StreamSession::recover_from_stream_failure`).
- Category: `duplication`.
- Problem: `stop_for_shutdown()` (lines 145 to 152 and 163 to 169) and `recover_from_stream_failure()` (lines 477 to 485) repeat the same `stream_stop()`, `stop_confirmed_`, and `record_reconciliation()` block three times.
- Change: Define `run_reconciliation_stop()` and call it from `stop_for_shutdown()` and `recover_from_stream_failure()`:

```cpp
Expected<void> StreamSession::run_reconciliation_stop()
{
  auto stopped = gateway_.stream_stop();
  if (stopped) {
    stop_confirmed_ = true;
    control_->record_reconciliation(std::nullopt);
    return {};
  }
  control_->record_reconciliation(stopped.error());
  return stopped;
}

void StreamSession::stop_for_shutdown()
{
  if (stop_confirmed_) {
    return;
  }
  if (state_ == StreamState::kWedged) {
    // kWedged runs one confirmation stop and preserves last_error.
    static_cast<void>(run_reconciliation_stop());
    return;
  }
  const auto stopped_stream = gateway_.stream_stop();
  if (stopped_stream) {
    stop_confirmed_ = true;
    return;
  }
  control_->record_last_error(stopped_stream.error());
  if (!is_driver_code(stopped_stream.error(), kDriverCameraNotFound)) {
    static_cast<void>(run_reconciliation_stop());
  }
}
```

In `recover_from_stream_failure()`, replace lines 477 to 487 with:

```cpp
  if (const auto reconciled = run_reconciliation_stop(); !reconciled) {
    set_state(StreamState::kWedged);
    return acquisition_support::stream_wedged_error(first, reconciled.error());
  }
  set_state(!leases_.empty() ? StreamState::kFaulted : StreamState::kIdle);
  return first;
```

Delete comment lines 134 to 136 and 143 to 144. Depends on `r1-29` (`stream_session.hpp`).
- Safety: Every branch executes the exact same gateway calls, `stop_confirmed_` updates, error recordings, and state transitions. Preserves Invariant 4 (`kWedged` shutdown makes one stop without changing `last_error`, and recovery checks `!leases_.empty()`) while lowering cognitive complexity by 2.
- Expected delta: -5 code lines, -4 comment lines.

### r1-35

- File and line: `src/venimapping_camera/src/acquisition_support/stream_session.cpp`, line 250 (`StreamSession::refuse`).
- Category: `reduction`.
- Problem: Line 250 is 101 columns wide and introduces a single-use `bool busy` variable checked immediately on line 253.
- Change: Replace lines 250 to 255 with:

```cpp
  if (std::ranges::any_of(leases_, [&request](const auto& link) {
        return link->kind() == request.kind;
      })) {
    return busy_error(request.kind);
  }
```

- Safety: Runs the exact same predicate over `leases_` without peeking at `link->released()` (Invariant 4) and brings the line within 100 columns.
- Expected delta: -1 code line, 0 comment lines.

### r1-36

- File and line: `src/venimapping_camera/src/acquisition_support/stream_session.cpp`, line 288 (`StreamSession::run_start_sequence`).
- Category: `best-practice`.
- Problem: `const` on line 288 prevents moving `significant_bits.error()` on line 290, copying `StartFailure` and its `Error` string, unlike `synced` on lines 284 to 286.
- Change: Change line 288 to `auto significant_bits = check_final_reading(attempt, *synced);` and line 290 to `return std::unexpected(std::move(significant_bits.error()));`.
- Safety: `significant_bits` is unused after returning its error. Matches `synced` four lines earlier with identical behavior.
- Expected delta: 0 code lines, 0 comment lines.
- Reference: `src/venimapping_camera/src/vimbax_camera_gateway.cpp`, `VimbaXCameraGateway::call`.

### r1-37

- File and line: `src/venimapping_camera/src/acquisition_support/stream_session.cpp`, line 301 (`StreamSession::sync_profile`, `StreamSession::handle_request`, `StreamSession::call_check`, `StreamSession::publish_state_and_leases`).
- Category: `reduction`.
- Problem: `call_check` (lines 436 to 439) and `publish_state_and_leases` (lines 587 to 590) are single-use one-line forwarding wrappers.
- Change: On line 301, replace `call_check(attempt)` with `[this, &attempt] { return pass_check(attempt); }` and delete lines 436 to 439. On line 217, replace `publish_state_and_leases();` with `control_->publish_state_and_leases(state_, static_cast<std::uint32_t>(leases_.size()));` and delete lines 587 to 590. Depends on `r1-30` (`stream_session.hpp`).
- Safety: Both call sites execute the exact same operations. Cold start still publishes state and lease count in one atomic `ControlBlock` lock (Invariant 4).
- Expected delta: -8 code lines, 0 comment lines.

### r1-38

- File and line: `src/venimapping_camera/src/acquisition_support/stream_session.cpp`, line 524 (`StreamSession::process_releases`).
- Category: `reduction`.
- Problem: Lines 524 to 528 save `leases_.size()` in `before` and compare sizes after `std::erase_if`, instead of checking the erased count that C++20/23 `std::erase_if` returns.
- Change: Replace lines 524 to 528 with:

```cpp
  if (std::erase_if(leases_, [](const auto& link) { return link->released(); }) == 0U) {
    return;
  }
```

- Safety: `std::erase_if` returns the exact number of erased links, which is `0U` if and only if `leases_.size()` did not change.
- Expected delta: -2 code lines, 0 comment lines.

### r1-39

- File and line: `src/venimapping_camera/src/acquisition_support/stream_session.cpp`, line 568 (`StreamSession::wedged_error`).
- Category: `readability`.
- Problem: Line 570 calls the redundant `ControlBlock::reported()` and line 571 is 101 columns wide, exceeding the 100-column limit.
- Change: Replace lines 570 to 571 with:

```cpp
  const ControllerStatus status = control_->status();
  return acquisition_support::stream_wedged_error(status.last_error, status.last_reconciliation);
```

Depends on `r1-14` (`control_block.hpp`) and `r1-17` (`control_block.cpp`).
- Safety: `control_->status()` returns the exact same `last_error` and `last_reconciliation` fields under `mutex_`, and line 571 drops from 101 to 97 columns.
- Expected delta: 0 code lines, 0 comment lines.

### r1-40

- File and line: `src/venimapping_camera/src/acquisition_support/stream_session.cpp`, line 28 (`StreamSession`).
- Category: `comments`.
- Problem: `stream_session.cpp` has 59 remaining comment lines (after `r1-34`): 6 section dividers, 22 step-narration or obvious lines, and 31 multi-line lines for protected rules.
- Change: Delete section dividers on lines 83, 172, 279, 458, 520, and 574. Delete narration lines 28, 113 to 114, 117, 124, 127, 130, 182, 210, 215, 269, 298, 303, 341, 347, 362, 373, 396, 411, 420, 535, and 559, and add `// Design section 8 shutdown order: close leases before stop_for_shutdown().` at the top of `run_shutdown_steps()`. Tighten the protected comments to one line each:
  1. Lines 31 to 32: `// Publisher is VOLATILE; wait for a match before stream_start (design section 8).`
  2. Line 34: `// VmbErrorNotFound: camera unreachable.`
  3. Lines 176 to 178: `// Drain pending releases before state/busy checks unless shutting down.`
  4. Lines 206 to 207: `// Non-speculative lease: insert link only after prepare_stream() succeeds.`
  5. Lines 221 to 222: `// Shutdown supersedes a request error with kFeedClosed (design section 8).`
  6. Lines 247 to 249: `// Check leases_ without peeking at released(): a later close stops on the next loop.`
  7. Lines 315 to 316: `// Confirm stop before writes: PixelFormat, Width, and TriggerMode lock while streaming.`
  8. Line 351: `// Check format before mismatch: starting at an unsupported format wedges the driver.`
  9. Line 382: `// Do not poll after give_up.`
  10. Lines 400 to 402: `// Open admission before stream_start: first frames arrive before its reply.`
  11. Keep line 416.
  12. Lines 424 to 425: `// Caller publishes kStreaming and the new lease count together under one lock.`
  13. Lines 460 to 463: `// Reconcile once to detect kStarting/kStopping wedge; current request is not in leases_.`
  14. Lines 470 to 472: `// Camera unreachable (-3): skip stop, leave stop unconfirmed.`
  15. Line 546: `// Camera may be unreachable; leave stop unconfirmed.`
- Safety: This change edits comments only. Every protected driver quirk, shutdown order rule, and Invariant 4 rule remains documented in terse one-liners.
- Expected delta: 0 code lines, -43 comment lines.
- Reference: `src/venimapping_camera/src/vimbax_camera_gateway.cpp`, `VimbaXCameraGateway`.

## src/venimapping_camera/src/acquisition_support/profile_readback.hpp

Functions in order:

- `ProfileValue`, `CallCheck`, `WriteReport`: `r1-43`
- `read_profile`: `r1-43`
- `profile_differences`: `r1-43`
- `write_corrections`: `r1-43`
- `feature_name`: `r1-41`
- `is_allowed`: `r1-42`
- `format_list`: `r1-42`, `r1-43`
- `describe_differences`: `r1-43`
- `describe_error`: `r1-43`
- `stream_wedged_error`: `r1-43`

### r1-41

- File and line: `src/venimapping_camera/src/acquisition_support/profile_readback.hpp`, line 81 (`feature_name`).
- Category: `dead-code`.
- Problem: `feature_name(ProfileValue)` is declared in `profile_readback.hpp` but called only once inside `describe_difference` in `profile_readback.cpp`, which already switches on the same `ProfileValue`.
- Change: Delete line 81 (`[[nodiscard]] std::string_view feature_name(ProfileValue value) noexcept;`). Depends on `r1-46` (`profile_readback.cpp`).
- Safety: `profile_readback.hpp` is private to `acquisition_support` and no test or other production file calls `feature_name()`.
- Expected delta: -1 code line, 0 comment lines.

### r1-42

- File and line: `src/venimapping_camera/src/acquisition_support/profile_readback.hpp`, line 83 (`is_allowed`, `format_list`).
- Category: `best-practice`.
- Problem: `is_allowed` takes `const std::string&` and `format_list` takes `const std::vector<std::string>&`, while sibling functions in the same header take `std::span` and `stream_formats.hpp` takes `std::string_view`.
- Change: Change line 83 to `[[nodiscard]] bool is_allowed(const AcquisitionProfile& profile, std::string_view pixel_format);` and line 86 to `[[nodiscard]] std::string format_list(std::span<const std::string> values);`. Depends on `r1-47` (`profile_readback.cpp`).
- Safety: Both functions are private to `acquisition_support` and all callers pass `std::string` and `std::vector<std::string>`, which convert implicitly with no behavior change.
- Expected delta: 0 code lines, 0 comment lines.
- Reference: `src/venimapping_camera/src/gateway_support/vimbax_service_calls.hpp`, `make_feature_request`.

### r1-43

- File and line: `src/venimapping_camera/src/acquisition_support/profile_readback.hpp`, line 28 (file scope).
- Category: `comments`.
- Problem: `profile_readback.hpp` has 28 comment lines that repeat function contracts and examples across multi-line blocks.
- Change: Keep lines 15 and 44. Delete lines 50, 52 to 53, 61 to 64, 68, 85, 88, 93 to 94, and 97 to 99. Replace lines 28 to 29 with `// Enumerator order is corrective write order: kFrameRateEnable must precede kFrameRate.`. Replace lines 40 to 41 with `// Pre-call check; false stops before the next gateway call.`. Replace lines 55 to 57 with `// Static-storage feature name of first_error (may be TriggerSelector).`. Replace lines 72 to 75 with `// Writes differences in order; only a kDriver TriggerSelector error skips TriggerMode.`.
- Safety: This change edits comments only. It keeps the float tolerance reason, write order rule, static-storage view lifetime rule, and Invariant 4 `TriggerSelector` rule.
- Expected delta: 0 code lines, -22 comment lines.
- Reference: `src/venimapping_camera/src/gateway_support/vimbax_response_conversion.hpp`, `to_camera_status`.

## src/venimapping_camera/src/acquisition_support/profile_readback.cpp

Functions in order:

- File scope constants: `r1-48`
- `checked_call`: `r1-44`
- `read_into`: `r1-44`
- `select_frame_start`: `r1-44`
- `floats_match`: no finding
- `mismatch`: `r1-45`
- `describe_difference`: `r1-46`
- `read_profile`: `r1-44`
- `profile_differences`: `r1-48`
- `write_corrections`: `r1-48`
- `feature_name`: `r1-46`
- `is_allowed`: `r1-47`
- `format_list`: `r1-47`
- `describe_differences`: no finding
- `describe_error`: no finding
- `stream_wedged_error`: no finding

### r1-44

- File and line: `src/venimapping_camera/src/acquisition_support/profile_readback.cpp`, line 34 (`checked_call`, `read_into`, `select_frame_start`, `read_profile`).
- Category: `structure`.
- Problem: `checked_call`, `read_into`, and `select_frame_start` (45 code lines, 6 comment lines) wrap each gateway call in `std::expected<Value, ReadbackStop>` only to unpack it immediately into `stop` and `bool`.
- Change: Replace lines 33 to 85 with one template helper:

```cpp
template <typename Target, typename Call>
[[nodiscard]] bool run_readback_call(std::optional<ReadbackStop>& stop,
                                     const CallCheck& check,
                                     Target target,
                                     const Call& call)
{
  if (!check()) {
    stop = ReadbackStop{};
    return false;
  }
  auto result = call();
  if (!result) {
    stop = ReadbackStop{std::move(result.error())};
    return false;
  }
  if constexpr (!std::is_null_pointer_v<Target>) {
    *target = std::move(*result);
  }
  return true;
}
```

In `read_profile()`, delete comment lines 130 and 157, update the 7 value calls to `run_readback_call(stop, check, &reading.<field>, lambda)`, and replace `select_frame_start(gateway, stop, check)` with:

```cpp
      // Select FrameStart before reading TriggerMode; allowed while streaming.
      run_readback_call(stop, check, nullptr, [&gateway] {
        return gateway.feature_enum_set(kTriggerSelectorName, kFrameStart, kModule);
      }) &&
```

- Safety: Runs `check()` before each gateway call, stores the first stop or error, short-circuits on the first `false` via `&&`, and runs the exact same 8 calls in order with `kModule`. Lowers cognitive complexity by 3.
- Expected delta: -25 code lines, -7 comment lines.

### r1-45

- File and line: `src/venimapping_camera/src/acquisition_support/profile_readback.cpp`, line 93 (`mismatch`).
- Category: `readability`.
- Problem: Line 93 is 102 columns wide, which breaks the 100-column limit.
- Change: Wrap line 93 across three lines:

```cpp
[[nodiscard]] std::string mismatch(std::string_view feature,
                                   const Value& read,
                                   const Value& expected)
```

- Safety: Formatting-only change. Function signature and behavior stay identical.
- Expected delta: +2 code lines, 0 comment lines.
- Buys: Brings line 93 from 102 columns within the 100-column style rule.

### r1-46

- File and line: `src/venimapping_camera/src/acquisition_support/profile_readback.cpp`, line 98 (`describe_difference`, `feature_name`).
- Category: `duplication`.
- Problem: `describe_difference` calls `feature_name(value)` (a 7-way `switch` over `ProfileValue`) and then immediately executes a second 7-way `switch` over the same `ProfileValue`. `feature_name` has no other caller.
- Change: In `describe_difference` (lines 98 to 121), delete line 102 and comment line 119, pass `kPixelFormatName`, `kWidthName`, `kHeightName`, `kTriggerModeName`, `kFrameRateEnableName`, `kFrameRateName`, and `kExposureTimeName` directly to `mismatch(...)`, and return `"unknown differs"` on the fallback line. Delete `feature_name` on lines 254 to 273. Depends on `r1-41` (`profile_readback.hpp`).
- Safety: Produces the exact same mismatch strings for every enumerator and `"unknown differs"` for any out-of-range cast value. Removes a duplicate switch and lowers cognitive complexity by 1.
- Expected delta: -21 code lines, -1 comment line.

### r1-47

- File and line: `src/venimapping_camera/src/acquisition_support/profile_readback.cpp`, line 275 (`is_allowed`, `format_list`).
- Category: `best-practice`.
- Problem: `is_allowed` and `format_list` definitions take `const std::string&` and `const std::vector<std::string>&` instead of `std::string_view` and `std::span<const std::string>`.
- Change: Update line 275 to `bool is_allowed(const AcquisitionProfile& profile, std::string_view pixel_format)` and line 280 to `std::string format_list(std::span<const std::string> values)`. Depends on `r1-42` (`profile_readback.hpp`).
- Safety: `std::ranges::find` and indexed iteration work identically on `std::string_view` and `std::span<const std::string>`.
- Expected delta: 0 code lines, 0 comment lines.
- Reference: `src/venimapping_camera/src/gateway_support/vimbax_service_calls.hpp`, `make_feature_request`.

### r1-48

- File and line: `src/venimapping_camera/src/acquisition_support/profile_readback.cpp`, line 21 (file scope, `profile_differences`, `write_corrections`).
- Category: `comments`.
- Problem: Remaining comments in `profile_readback.cpp` wrap two protected rules across 5 lines (lines 21 to 22 and 223 to 225), refer to removed `feature_name()`, and repeat `kFloatTolerance` on line 180.
- Change: Shorten line 18 to `// Camera features live under kRemoteDevice.`. Replace lines 21 to 22 with `// Static storage: WriteReport::first_error_feature holds string_view into these.`. Delete line 180. Replace lines 223 to 225 with `// kDriver refusal skips TriggerMode; kGateway timeout may still apply so continue.`.
- Safety: This change edits comments only. It preserves the `kRemoteDevice` quirk, static-storage view lifetime rule, and Invariant 4 `TriggerSelector` rule.
- Expected delta: 0 code lines, -4 comment lines.

## src/venimapping_camera/src/acquisition_support/controller_test_access.hpp

Functions in order:

- `ControllerTestAccess::set_before_init_wait`: `r1-49`
- `ControllerTestAccess::queued_requests`: `r1-49`

### r1-49

- File and line: `src/venimapping_camera/src/acquisition_support/controller_test_access.hpp`, line 16 (`ControllerTestAccess`).
- Category: `comments`.
- Problem: `controller_test_access.hpp` has 7 comment lines for two static test-seam methods, repeating design section 8 rationale.
- Change: Delete lines 16 to 17. Replace lines 20 to 22 with `// Runs in start() with no lock held; call before starting the start() thread (section 8).`. Replace lines 26 to 27 with `// Returns pending request count under ControlBlock::mutex_ (design section 8).`.
- Safety: This change edits comments only. The Q7 AST of `controller_test_access.hpp` stays identical and both lock and ordering rules remain documented.
- Expected delta: 0 code lines, -5 comment lines.

## src/venimapping_camera/src/acquisition_support/stream_formats.hpp

Functions and constants in order:

- `kStreamFormats`: `r1-50`
- `significant_bits`: `r1-50`

### r1-50

- File and line: `src/venimapping_camera/src/acquisition_support/stream_formats.hpp`, line 23 (`kStreamFormats`, `significant_bits`).
- Category: `comments`.
- Problem: Lines 23 to 25 use three lines for the driver gate quirk, and line 31 restates the `std::optional` return of `significant_bits`.
- Change: Replace lines 23 to 25 with `// Only Mono8 and Mono12 pass the driver start gate; Mono12 publishes as mono16.` and delete line 31.
- Safety: This change edits comments only. It preserves the driver start-gate and `Mono12`-as-`mono16` quirk.
- Expected delta: 0 code lines, -3 comment lines.

## src/venimapping_camera/CMakeLists.txt

Open block in order:

- `venimapping_camera_acquisition` block (lines 109 to 171): `r1-51`

### r1-51

- File and line: `src/venimapping_camera/CMakeLists.txt`, line 110 (`venimapping_camera_acquisition` block).
- Category: `cmake`.
- Problem: Lines 110, 133, 143 to 144, and 158 to 160 hold 7 comment lines in the open step 5 block. Line 110 repeats `venimapping_camera_require_ros_free_acquisition`, line 133 restates `cmake_language(DEFER CALL)`, and the two test timeout notes span 5 lines.
- Change: Within lines 109 to 171 only, delete lines 110 and 133, replace lines 143 to 144 with `# Sanitizer builds need more than 60 s for repeated lifecycle cases.`, and replace lines 158 to 160 with `# Separate target keeps test_acquisition_controller exact; sanitizer race loops need 900 s.`. Keep line 109 and all CMake commands unchanged.
- Safety: This change edits comments only inside the open step 5 hunks (lines 109 to 171). Q1 scope, Q9 build model, Q10 section 12 layout, and Q14 no-ROS and export checks stay identical.
- Expected delta: 0 code lines, -5 comment lines.

## Expected total deltas

| Group | Code line delta | Comment line delta |
|---|---|---|
| `production` | -94 | -247 |
| `cmake` | 0 | -5 |
| Total | -94 | -252 |

In `production`, comment lines drop from 322 to 75 (76.7% reduction), exceeding the 50% target while keeping protected thread, lock-order, lifetime-pinning, and driver-quirk comments.

## Conflicts with reference code

None.

## Earlier fix verdicts

Round 1 has no earlier rounds, so `earlier_fixes` is empty.

## Deferred findings

None. `src/venimapping_camera/src/acquisition_support/stream_session.cpp` is 592 lines at baseline and covered by the baseline exception in checklist item 10. Its functions share worker-only state and are short, so no new split point in step 5 would materially reduce complexity.
