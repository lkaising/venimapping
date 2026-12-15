# Round 1 audit findings (Pass A production)

This audit covers the 9 production controller files of steps 6 and 7 under focus `full`. The run base has 1,461 code lines, 116 comment lines, 1,406 comment words, and cognitive complexity 208.

## File function coverage

### `src/venimapping_camera/include/venimapping_camera/acquisition_controller.hpp`

1. `ControllerOptions` (struct comment): r1-1
2. `GetImageOptions` (struct comment): r1-2
3. `Feed::Feed(Feed&&)` (line 81): no finding
4. `Feed::operator=(Feed&&)` (line 82): no finding
5. `Feed::Feed(const Feed&)` (line 83, deleted): no finding
6. `Feed::operator=(const Feed&)` (line 84, deleted): no finding
7. `Feed::~Feed` (line 85): no finding
8. `Feed::take` (line 88): no finding
9. `Feed::try_take` (line 89): no finding
10. `Feed::close` (line 91): no finding
11. `Feed::stats` (line 92): no finding
12. `Feed::Feed(std::shared_ptr<FrameSubscription>, std::shared_ptr<detail::LeaseLink>)` (line 97): no finding
13. `AcquisitionController::create` (line 111): no finding
14. `AcquisitionController` deleted copy and move operations (lines 116 to 119): no finding
15. `AcquisitionController::~AcquisitionController` (line 122): no finding
16. `AcquisitionController::start` (line 125): no finding
17. `AcquisitionController::shutdown` (line 128): no finding
18. `AcquisitionController::feed_open` (line 131): no finding
19. `AcquisitionController::get_image` (line 136): r1-3
20. `AcquisitionController::status` (line 139): no finding
21. `AcquisitionController::AcquisitionController(std::unique_ptr<Impl>)` (line 146): no finding

### `src/venimapping_camera/src/acquisition_controller.cpp`

1. `deadline_after` (line 30): r1-4
2. `invalid_option` (line 45): no finding
3. `validate` (line 50): r1-5
4. `deadline_passed_error` (line 90): r1-6
5. `take_fresh` (line 98): r1-6, r1-7
6. `AcquisitionController::Impl::Impl` (line 131): no finding
7. `AcquisitionController::Impl::post_and_wait` (line 138): r1-8
8. `AcquisitionController::create` (line 156): no finding
9. `AcquisitionController::AcquisitionController` (line 168): no finding
10. `AcquisitionController::~AcquisitionController` (line 173): no finding
11. `AcquisitionController::start` (line 180): no finding
12. `AcquisitionController::shutdown` (line 194): no finding
13. `AcquisitionController::feed_open` (line 201): no finding
14. `AcquisitionController::get_image` (line 207): r1-9
15. `AcquisitionController::status` (line 221): no finding
16. `Feed::Feed(std::shared_ptr<FrameSubscription>, std::shared_ptr<detail::LeaseLink>)` (line 226): no finding
17. `Feed::Feed(Feed&&)` (line 232): no finding
18. `Feed::operator=(Feed&&)` (line 234): no finding
19. `Feed::~Feed` (line 247): no finding
20. `Feed::take` (line 252): no finding
21. `Feed::try_take` (line 261): no finding
22. `Feed::close` (line 270): no finding
23. `Feed::stats` (line 277): no finding
24. `detail::ControllerTestAccess::set_before_init_wait` (line 284): no finding
25. `detail::ControllerTestAccess::queued_requests` (line 290): no finding

### `src/venimapping_camera/src/acquisition_support/lease_link.hpp`

1. `busy_error` (line 37): no finding
2. `feed_closed_error` (line 39): no finding
3. `RequestState::RequestState` (line 43): no finding
4. `RequestState::wait` (line 47): no finding
5. `RequestState::deliver` (line 48): no finding
6. `RequestState::complete` (line 49): no finding
7. `RequestState::check_deadline` (line 50): no finding
8. `RequestState::record_cutoff` (line 53): r1-11
9. `RequestState::cutoff` (line 54): r1-10
10. `check_point` (line 68): no finding
11. `LeaseLink` (class comment, line 70): r1-12
12. `LeaseLink::LeaseLink` (line 73): no finding
13. `LeaseLink::release` (line 78): no finding
14. `LeaseLink::close_subscription` (line 79): no finding
15. `LeaseLink::released` (line 81): no finding
16. `LeaseLink::kind` (line 82): no finding

### `src/venimapping_camera/src/acquisition_support/lease_link.cpp`

1. `busy_error` (line 17): r1-13
2. `feed_closed_error` (line 26): no finding
3. `RequestState::RequestState` (line 32): no finding
4. `RequestState::wait` (line 39): r1-14
5. `RequestState::complete` (line 54): no finding
6. `RequestState::deliver` (line 59): no finding
7. `RequestState::check_deadline` (line 77): no finding
8. `RequestState::record_cutoff` (line 94): no finding
9. `RequestState::cutoff` (line 100): r1-15
10. `check_point` (line 106): no finding
11. `LeaseLink::LeaseLink` (line 117): no finding
12. `LeaseLink::release` (line 124): no finding
13. `LeaseLink::close_subscription` (line 132): no finding
14. `LeaseLink::released` (line 139): no finding
15. `LeaseLink::kind` (line 144): no finding

### `src/venimapping_camera/src/acquisition_support/stream_session.hpp`

1. `StreamSession::StreamSession` (line 21): no finding
2. `StreamSession` deleted copy and move operations and destructor (lines 27 to 31): no finding
3. `StreamSession::run` (line 33): no finding
4. `StreamSession::stopped` (line 67): r1-16
5. `StreamSession::failed` (line 68): r1-16
6. `StreamSession::serve` (line 70): no finding
7. `StreamSession::next_wake` (line 71): r1-16
8. `StreamSession::run_due_work` (line 72): no finding
9. `StreamSession::run_tick` (line 73): no finding
10. `StreamSession::check_no_user` (line 74): no finding
11. `StreamSession::check_silence` (line 75): no finding
12. `StreamSession::stop_silent_linger` (line 76): no finding
13. `StreamSession::stop_stream_to_idle` (line 77): r1-17 (adjacent new helper)
14. `StreamSession::run_stall_cycle` (line 78): no finding
15. `StreamSession::frame_since_open` (line 79): no finding
16. `StreamSession::confirm_stop` (line 81): r1-19
17. `StreamSession::run_poll` (line 82): no finding
18. `StreamSession::poll_wedge` (line 83): no finding
19. `StreamSession::run_reconnect` (line 84): no finding
20. `StreamSession::keep_driver_restart` (line 85): no finding
21. `StreamSession::run_reconnect_fallback` (line 86): no finding
22. `StreamSession::finish_recovery_start` (line 87): no finding
23. `StreamSession::enter_poll_state` (line 88): r1-18
24. `StreamSession::schedule_poll` (line 89): r1-18
25. `StreamSession::run_shutdown_steps` (line 90): no finding
26. `StreamSession::stop_for_shutdown` (line 91): no finding
27. `StreamSession::run_reconciliation_stop` (line 92): no finding
28. `StreamSession::handle_request` (line 94): r1-19
29. `StreamSession::answer` (line 95): no finding
30. `StreamSession::refuse` (line 96): no finding
31. `StreamSession::prepare_stream` (line 97): r1-16
32. `StreamSession::run_start_sequence` (line 98): no finding
33. `StreamSession::read_synced` (line 99): no finding
34. `StreamSession::finish_start_sequence` (line 101): r1-19
35. `StreamSession::correct_profile` (line 102): r1-16
36. `StreamSession::check_final_reading` (line 104): r1-16
37. `StreamSession::wait_for_match` (line 106): no finding
38. `StreamSession::open_and_start` (line 107): r1-17 (adjacent new helper)
39. `StreamSession::pass_check` (line 108): no finding
40. `StreamSession::fail_start` (line 109): r1-16
41. `StreamSession::readback_failure` (line 112): r1-18
42. `StreamSession::recover_from_stream_failure` (line 115): no finding
43. `StreamSession::check_point` (line 116): r1-18
44. `StreamSession::fail_request` (line 117): r1-16
45. `StreamSession::process_releases` (line 118): no finding
46. `StreamSession::run_last_release` (line 119): no finding
47. `StreamSession::wedged_error` (line 120): r1-18
48. `StreamSession::apply_state` (line 124): r1-19
49. `StreamSession::set_state` (line 125): r1-19
50. `StreamSession::publish_leases` (line 126): no finding

### `src/venimapping_camera/src/acquisition_support/stream_session.cpp`

1. `silence_threshold` (line 26): r1-22
2. `StreamSession::StreamSession` (line 40): no finding
3. `StreamSession::run` (line 54): no finding
4. `StreamSession::serve` (line 66): r1-25
5. `StreamSession::next_wake` (line 92): r1-22
6. `StreamSession::run_due_work` (line 103): r1-20
7. `StreamSession::run_tick` (line 135): r1-25
8. `StreamSession::stop_stream_to_idle` (line 164): r1-21
9. `StreamSession::frame_since_open` (line 177): no finding
10. `StreamSession::confirm_stop` (line 182): no finding
11. `StreamSession::run_shutdown_steps` (line 191): no finding
12. `StreamSession::stop_for_shutdown` (line 206): no finding
13. `StreamSession::handle_request` (line 227): r1-22, r1-23, r1-25
14. `StreamSession::answer` (line 275): no finding
15. `StreamSession::refuse` (line 284): r1-23
16. `StreamSession::prepare_stream` (line 306): r1-22
17. `StreamSession::check_point` (line 319): r1-23
18. `StreamSession::fail_request` (line 324): r1-22
19. `StreamSession::process_releases` (line 333): no finding
20. `StreamSession::run_last_release` (line 344): r1-25
21. `StreamSession::wedged_error` (line 373): r1-23
22. `StreamSession::apply_state` (line 379): r1-24
23. `StreamSession::set_state` (line 424): no finding
24. `StreamSession::publish_leases` (line 430): no finding

### `src/venimapping_camera/src/acquisition_support/stream_start.cpp`

1. `not_matched_error` (line 32): no finding
2. `write_note` (line 41): no finding
3. `StreamSession::stopped` (line 53): r1-26
4. `StreamSession::failed` (line 58): r1-26
5. `StreamSession::run_start_sequence` (line 63): r1-26
6. `StreamSession::read_synced` (line 73): r1-27
7. `StreamSession::finish_start_sequence` (line 86): r1-27
8. `StreamSession::correct_profile` (line 106): r1-27
9. `StreamSession::check_final_reading` (line 133): r1-28
10. `StreamSession::wait_for_match` (line 161): no finding
11. `StreamSession::open_and_start` (line 179): r1-29
12. `StreamSession::pass_check` (line 207): r1-30
13. `StreamSession::fail_start` (line 213): r1-30
14. `StreamSession::readback_failure` (line 224): r1-27

### `src/venimapping_camera/src/acquisition_support/stream_recovery.cpp`

1. `connection_lost` (line 24): r1-32
2. `connection_up` (line 29): no finding
3. `on_poll_grid` (line 36): r1-32
4. `StreamSession::check_no_user` (line 47): r1-31
5. `StreamSession::check_silence` (line 65): r1-32
6. `StreamSession::stop_silent_linger` (line 91): r1-35
7. `StreamSession::run_stall_cycle` (line 109): r1-31
8. `StreamSession::run_poll` (line 132): r1-32
9. `StreamSession::poll_wedge` (line 160): r1-33
10. `StreamSession::run_reconnect` (line 191): r1-34
11. `StreamSession::keep_driver_restart` (line 213): r1-34
12. `StreamSession::run_reconnect_fallback` (line 240): no finding
13. `StreamSession::finish_recovery_start` (line 252): r1-34
14. `StreamSession::enter_poll_state` (line 277): r1-34
15. `StreamSession::schedule_poll` (line 283): r1-34
16. `StreamSession::run_reconciliation_stop` (line 288): no finding
17. `StreamSession::recover_from_stream_failure` (line 301): r1-35

### `src/venimapping_camera/src/acquisition_support/stream_session_helpers.hpp`

1. `camera_not_found` (line 23): no finding
2. `clamped_after` (line 30): r1-36
3. `next_grid_point` (new helper after line 36): r1-37

## Findings by file

### `src/venimapping_camera/include/venimapping_camera/acquisition_controller.hpp`

#### r1-1 (line 41, `ControllerOptions`, `comments`)

- Problem: The comment on `ControllerOptions::linger` takes two lines and repeats warm `get_image` prose from design section 15.
- Change: Replace lines 41 to 42 with one line:
  ```cpp
  // Idle stream time after the last release, 0 ms or more (design section 8).
  ```
- Why safe: Comments have no runtime effect. The frozen Q7 interface stays unchanged.
- Deltas: code 0, comments -1.
- Reference: `src/venimapping_camera/include/venimapping_camera/vimbax_camera_gateway.hpp`, `VimbaXCameraGateway::connection_status`.

#### r1-2 (line 53, `GetImageOptions`, `comments`)

- Problem: The comment on `GetImageOptions::deadline` wraps onto two lines for one short scope rule.
- Change: Replace lines 53 to 54 with one line:
  ```cpp
  // Covers wait, start, and frame acceptance, not the later stream_stop (design sections 8, 9).
  ```
- Why safe: Comments have no runtime effect. The frozen Q7 interface stays unchanged.
- Deltas: code 0, comments -1.
- Reference: `src/venimapping_camera/include/venimapping_camera/vimbax_camera_gateway.hpp`, `VimbaXCameraGateway::bind_to_current_thread`.

#### r1-3 (line 133, `AcquisitionController::get_image`, `comments`)

- Problem: The `get_image` contract comment uses three lines where two lines hold the same freshness, deadline, and error rules.
- Change: Replace lines 133 to 135 with two lines:
  ```cpp
  // Any thread. Returns a frame received after the request and accepted before the deadline.
  // Expiry gives kDeadlinePassed. Other failures give the codes of design section 9.
  ```
- Why safe: Comments have no runtime effect. The text keeps step 6 fix x11 intact and leaves the Q7 AST unchanged.
- Deltas: code 0, comments -1.
- Reference: `src/venimapping_camera/include/venimapping_camera/vimbax_camera_gateway.hpp`, `VimbaXCameraGateway::camera_status`.

### `src/venimapping_camera/src/acquisition_controller.cpp`

#### r1-4 (line 30, `deadline_after`, `duplication`)

- Problem: `deadline_after` duplicates the overflow clamp of `detail::clamped_after`, defines a second `SteadyClock` alias, and checks `timeout >= room` instead of `step > room`.
- Change: Apply together with r1-36.
  1. Include `"acquisition_support/stream_session_helpers.hpp"` after `"acquisition_support/stream_session.hpp"`.
  2. Change line 28 to `using detail::SteadyClock;`.
  3. Delete line 33 and replace lines 37 to 42 with `return detail::clamped_after(now, timeout);`.
- Why safe: Non-positive timeouts still return `now` before any conversion (step 5 fix x10). Positive timeouts saturate at `SteadyClock::time_point::max()` through `noexcept` `detail::clamped_after` (r1-36), matching step 7 fix x19.
- Deltas: code -4, comments -1.
- Reference: `src/venimapping_camera/src/gateway_support/vimbax_service_calls.hpp`, `make_feature_request`.

#### r1-5 (line 75, `validate`, `duplication`)

- Problem: `validate` repeats `!std::isfinite(v) || v <= 0.0` for `frame_rate_hz` and `exposure_time_us`, adding two logical-operator points to its complexity of 13.
- Change: Add `is_positive_finite` before `validate` and call it on lines 75 and 79:
  ```cpp
  [[nodiscard]] bool is_positive_finite(double value) noexcept
  {
    return std::isfinite(value) && value > 0.0;
  }
  ```
  Replace line 75 with `if (!is_positive_finite(profile.frame_rate_hz)) {` and line 79 with `if (!is_positive_finite(profile.exposure_time_us)) {`.
- Why safe: `!(std::isfinite(v) && v > 0.0)` equals `!std::isfinite(v) || v <= 0.0` for every IEEE 754 double, including NaN, infinities, and zero. All error codes and messages stay identical.
- Deltas: code +4, comments 0.
- Buys: Removes repeated finite-positive check and drops `validate` complexity from 13 to 11 and total production complexity by 1.
- Reference: `src/venimapping_camera/src/gateway_support/vimbax_response_conversion.cpp`, `to_feature_data_type`.
- Conflict: Checklist 2.2 suggests splitting complex functions and 3.4 prefers algorithms, but `vimbax_camera_gateway.cpp::create` keeps flat guard clauses in one function and `vimbax_response_conversion.cpp` keeps short range-for loops.

#### r1-6 (line 90, `take_fresh`, `reduction`)

- Problem: `take_fresh` uses `while (true)` with two `deadline_passed_error()` returns and a single-use `accepted_at` variable, giving cognitive complexity 11.
- Change: Delete `deadline_passed_error()` (lines 90 to 94) and rewrite `take_fresh` (keeping lines 96 and 107 comments):
  ```cpp
  [[nodiscard]] Expected<ImageFrame> take_fresh(Feed& feed,
                                                std::uint64_t cutoff,
                                                SteadyClock::time_point deadline)
  {
    for (auto now = SteadyClock::now(); now < deadline; now = SteadyClock::now()) {
      // ceil keeps the wait at 1 ms or more, so take never acts as try_take here.
      auto taken = feed.take(std::chrono::ceil<std::chrono::milliseconds>(deadline - now));
      if (!taken) {
        return std::unexpected(std::move(taken).error());
      }
      auto& frame = *taken;
      if (!frame) {
        continue;
      }
      if (SteadyClock::now() >= deadline) {
        break;
      }
      if (frame->receive_seq() > cutoff) {
        return std::move(*frame);
      }
    }
    return std::unexpected(acquisition_error(
        AcquisitionCode::kDeadlinePassed,
        "the get image deadline passed before a fresh frame was accepted"));
  }
  ```
- Why safe: The loop checks `now < deadline` before every `take`, uses `ceil<milliseconds>(deadline - now)` for a wait of at least 1 ms, checks `SteadyClock::now() >= deadline` on receipt, skips `receive_seq <= cutoff`, and binds `auto& frame = *taken` so clang-tidy optional analysis stays clean (invariant 3). Complexity drops from 11 to 9.
- Deltas: code -8, comments 0.
- Reference: `src/venimapping_camera/src/vimbax_camera_gateway.cpp`, `VimbaXCameraGateway::call`.

#### r1-7 (line 97, `take_fresh`, `comments`)

- Problem: Line 97 restates design section 8 prose on queue entry time, and line 120 repeats the `R` cutoff rule already documented at `record_cutoff` in `stream_session.cpp:248`.
- Change: Delete line 97 and line 120. Keep line 96 and line 107.
- Why safe: Comments have no runtime effect, and both protected rules on lines 96 and 107 remain intact.
- Deltas: code 0, comments -2.
- Reference: `src/venimapping_camera/src/vimbax_camera_gateway.cpp`, `VimbaXCameraGateway::call`.

#### r1-8 (line 137, `AcquisitionController::Impl::post_and_wait`, `reduction`)

- Problem: `post_and_wait` uses a mutable `bool posted` flag and a manual inner block to drop `pinned` before `wait()`, and splits one lifetime rule across lines 137 and 142.
- Change: Replace lines 137 to 150 with:
  ```cpp
    // Pin ControlBlock across post_request() only; touch no Impl member during wait().
    [[nodiscard]] Expected<Feed> post_and_wait(const std::shared_ptr<RequestState>& request) const
    {
      if (const auto pinned = control; !pinned->post_request(request)) {
        return std::unexpected(detail::feed_closed_error());
      }
      return request->wait();
    }
  ```
- Why safe: The `if` init-statement variable `pinned` is destroyed at the closing brace of the `if` statement, strictly before `request->wait()` runs. Lifetime pinning and zero `Impl` access during `wait()` stay identical (invariant 1).
- Deltas: code -5, comments -1.
- Reference: `src/venimapping_camera/src/vimbax_camera_gateway.cpp`, `VimbaXCameraGateway::call`.

#### r1-9 (line 209, `AcquisitionController::get_image`, `reduction`)

- Problem: `get_image` moves `*delivered` into a redundant local `Feed` variable even though `delivered` is already a local `Expected<Feed>`, and lines 209 and 216 narrate code and RAII.
- Change: Delete lines 209, 216, and 217. Replace line 218 with `return take_fresh(*delivered, request->cutoff(), deadline);`.
- Why safe: `delivered` is destroyed before `get_image` returns, so the live `Feed` closes its subscription and posts its release at the exact same point after `take_fresh` finishes (invariant 3).
- Deltas: code -1, comments -2.
- Reference: `src/venimapping_camera/src/vimbax_camera_gateway.cpp`, `VimbaXCameraGateway::call`.

### `src/venimapping_camera/src/acquisition_support/lease_link.hpp`

#### r1-10 (line 54, `RequestState::cutoff`, `best-practice`)

- Problem: `RequestState::cutoff()` only reads `receive_cutoff` under `mutex`, but it is non-const because `mutex` is not `mutable`.
- Change: Apply together with r1-15. Change line 54 to `[[nodiscard]] std::uint64_t cutoff() const;` and line 60 to `mutable std::mutex mutex;`.
- Why safe: Making `mutex` `mutable` keeps `expired.mutex` lockable in `acquisition_controller_stress_test.cpp:522` and keeps `RequestState::mutex` a leaf lock (invariant 1).
- Deltas: code 0, comments 0.

#### r1-11 (line 51, `RequestState::record_cutoff`, `comments`)

- Problem: Lines 51 to 52 repeat the `R`-before-`subscribe` ordering rule already stated at the sole call site in `stream_session.cpp:248`.
- Change: Delete the two-line `R`-before-`subscribe` comment above `record_cutoff` (lines 51 and 52).
- Why safe: Comments have no runtime effect, and the ordering rule remains directly above `record_cutoff` and `subscribe` in `stream_session.cpp:248`.
- Deltas: code 0, comments -2.
- Reference: `src/venimapping_camera/src/gateway_support/vimbax_service_calls.hpp`, `make_client`.

#### r1-12 (line 70, `LeaseLink`, `comments`)

- Problem: Line 70 restates the `weak_ptr` member declared on line 85 and the ownership contract already stated in `acquisition_controller.hpp:78`.
- Change: Delete line 70. Keep line 77.
- Why safe: Comments have no runtime effect, and line 77 keeps the subscription-before-exchange invariant (invariant 2).
- Deltas: code 0, comments -1.
- Reference: `src/venimapping_camera/src/gateway_support/gateway_errors.hpp`, `GatewayDiagnostic`.

### `src/venimapping_camera/src/acquisition_support/lease_link.cpp`

#### r1-13 (line 19, `busy_error`, `reduction`)

- Problem: `busy_error` declares a single-use `const char* const text` variable that adds no naming clarity.
- Change: Replace lines 19 to 23 with:
  ```cpp
    return acquisition_error(
        AcquisitionCode::kRequestBusy,
        kind == LeaseKind::kGetImage
            ? "a get image is already outstanding; phase 1 allows one get image"
            : "a feed is already open; phase 1 allows one feed");
  ```
- Why safe: Returns the exact same error code and text with no behavior change.
- Deltas: code 0, comments 0.
- Reference: `src/venimapping_camera/src/gateway_support/gateway_errors.cpp`, `gateway_error`.

#### r1-14 (line 46, `RequestState::wait`, `reduction`)

- Problem: Line 46 checks `outcome == RequestOutcome::kAbandoned || !result.has_value()`, but `result` is emplaced if and only if `outcome` becomes `kDelivered`.
- Change: Replace line 46 with `if (!result) {`.
- Why safe: Every `kAbandoned` path leaves `result` empty, and `deliver()` sets `kDelivered` and emplaces `result` under `RequestState::mutex`. Checking `!result` satisfies `bugprone-unchecked-optional-access` on line 51 and reduces cognitive complexity by 1.
- Deltas: code 0, comments 0.
- Reference: `src/venimapping_camera/src/gateway_support/vimbax_response_conversion.cpp`, `to_optional_address`.

#### r1-15 (line 100, `RequestState::cutoff`, `best-practice`)

- Problem: `RequestState::cutoff()` lacks `const` on its out-of-line definition.
- Change: Apply together with r1-10. Change line 100 to `std::uint64_t RequestState::cutoff() const`.
- Why safe: Matches the `const` declaration in r1-10 and keeps the exact same lock and return value.
- Deltas: code 0, comments 0.

### `src/venimapping_camera/src/acquisition_support/stream_session.hpp`

#### r1-16 (line 67, `StreamSession`, `best-practice`)

- Problem: Several private `StreamSession` declarations omit `noexcept` or `const`, pass a nullable `RequestState*` to `prepare_stream`, or pass all of `SyncedProfile` to `correct_profile`.
- Change: Apply together with r1-22, r1-26, r1-27, r1-28, and r1-30. Update these declarations:
  1. Line 67: `[[nodiscard]] static std::unexpected<StartFailure> stopped(CheckPoint by) noexcept;`
  2. Line 68: `[[nodiscard]] static std::unexpected<StartFailure> failed(Error error, FailureStage stage) noexcept;`
  3. Line 71: `[[nodiscard]] TimePoint next_wake() const noexcept;`
  4. Line 97: `[[nodiscard]] StartResult prepare_stream(RequestState& request);`
  5. Lines 102 to 103: `[[nodiscard]] StartStep<SyncedProfile> correct_profile(StartAttempt& attempt, std::span<const acquisition_support::ProfileValue> differences);`
  6. Lines 104 to 105: `[[nodiscard]] StartStep<std::uint8_t> check_final_reading(const StartAttempt& attempt, const SyncedProfile& synced);`
  7. Lines 109 to 111: `[[nodiscard]] std::unexpected<StartFailure> fail_start(const StartAttempt& attempt, Error error, FailureStage stage);`
  8. Line 117: `void fail_request(RequestState& request, StartFailure failure) const;`
- Why safe: All `noexcept` functions touch only nothrow-movable values. `prepare_stream` has one non-null caller, `correct_profile` reads only `differences`, and `check_final_reading` and `fail_start` do not mutate `attempt`. No public interface changes.
- Deltas: code 0, comments 0.
- Reference: `src/venimapping_camera/src/gateway_support/vimbax_service_calls.hpp`, `wait_for_service`.

#### r1-17 (line 77, `StreamSession`, `duplication`)

- Problem: `StreamSession` duplicates a 6-line stop-and-confirm sequence in three methods and an 8-line admission-open sequence in two methods across translation units.
- Change: Apply together with r1-21, r1-29, r1-31, and r1-34. Add `bool stop_and_confirm();` after line 77 and `[[nodiscard]] std::optional<TimePoint> open_admission(StartAttempt& attempt, std::uint8_t significant_bits);` (wrapped within 100 columns) after line 107.
- Why safe: Both helpers stay private to worker-only `StreamSession` with zero mutexes (invariant 4). Omitting `[[nodiscard]]` on `stop_and_confirm` matches `run_reconciliation_stop` on line 92 because `check_no_user` ignores the boolean result.
- Deltas: code +3, comments 0.
- Buys: Declares two shared `StreamSession` helpers that remove a 3-way stop-and-confirm repeat and a 2-way open-admission repeat across three translation units.
- Reference: `src/venimapping_camera/include/venimapping_camera/vimbax_camera_gateway.hpp`, `VimbaXCameraGateway::call_checking_driver_error`.

#### r1-18 (line 88, `StreamSession`, `reduction`)

- Problem: Five private declarations (`enter_poll_state`, `schedule_poll`, `readback_failure`, `check_point`, and `wedged_error`) are single-use helpers or forwarding wrappers.
- Change: Apply together with r1-23, r1-24, r1-27, r1-30, r1-34, and r1-37. Delete line 88 (`enter_poll_state`), line 89 (`schedule_poll`), lines 112 to 114 (`readback_failure`), line 116 (`check_point`), and line 120 (`wedged_error`).
- Why safe: All five helpers are private to `StreamSession` and move directly to their call sites in the companion translation unit findings without behavior change.
- Deltas: code -7, comments 0.
- Reference: `src/venimapping_camera/include/venimapping_camera/vimbax_camera_gateway.hpp`, private section.

#### r1-19 (line 38, `StreamSession`, `comments`)

- Problem: Eleven comment lines in `stream_session.hpp` narrate private fields and helpers or duplicate comments already placed at the implementations.
- Change: Delete comment lines 38, 80, 93, 100, 122, 123, 132, 139, 141, 143, and 145. Keep line 18 (worker-only thread rule) and line 148 (absolute deadlines rule).
- Why safe: Comments have no runtime effect, and both concurrency and timer invariants on lines 18 and 148 stay in place.
- Deltas: code 0, comments -11.
- Reference: `src/venimapping_camera/include/venimapping_camera/vimbax_camera_gateway.hpp`, private section.

### `src/venimapping_camera/src/acquisition_support/stream_session.cpp`

#### r1-20 (line 103, `StreamSession::run_due_work`, `structure`)

- Problem: `run_due_work` (complexity 13) repeats `timer && SteadyClock::now() >= *timer` three times, duplicates grid advancement from `stream_recovery.cpp`, and re-checks the linger state invariant.
- Change: Apply together with r1-37.
  1. Add an anonymous-namespace helper before `StreamSession::StreamSession`:
     ```cpp
     [[nodiscard]] bool is_due(const std::optional<SteadyClock::time_point>& deadline) noexcept
     {
       return deadline && SteadyClock::now() >= *deadline;
     }
     ```
  2. Delete line 107 and replace line 108 with `next_tick_ = next_grid_point(next_tick_, now, kTickPeriod);`.
  3. Replace lines 114 to 120 with:
     ```cpp
       if (is_due(linger_until_)) {
         linger_until_.reset();
         frames_.close_admission();
         stop_stream_to_idle();
       }
     ```
  4. Replace line 124 with `if (is_due(fallback_at_)) {` and line 130 with `if (is_due(poll_at_)) {`.
- Why safe: Timer order (tick, linger, fallback, poll), every `stop_requested()` check, and fresh clock reads before each timer stay identical (invariant 4). `linger_until_` is set only in `run_last_release` when `state_ == kStreaming` and `leases_.empty()`, and is cleared on every lease insertion and non-`kStreaming` transition. Cognitive complexity of `run_due_work` drops from 13 to 7.
- Deltas: code +2, comments -1.
- Buys: Deduplicates three optional-deadline checks, removes a redundant linger invariant check, and cuts `run_due_work` complexity from 13 to 7.
- Reference: `src/venimapping_camera/src/gateway_support/vimbax_service_calls.cpp`, `wait_for_service`.

#### r1-21 (line 164, `StreamSession::stop_stream_to_idle`, `duplication`)

- Problem: `stop_stream_to_idle` duplicates the 6-line `stream_stop`, `recover_from_stream_failure`, and `confirm_stop` block also present in `check_no_user` and `run_stall_cycle`.
- Change: Apply together with r1-17 and r1-31. Replace lines 166 to 173 with:
  ```cpp
    if (!stop_confirmed_ && !stop_and_confirm()) {
      return;
    }
  ```
- Why safe: When `stop_confirmed_` is true, short-circuit evaluation skips `stop_and_confirm()` and enters `kIdle`. When false, `stop_and_confirm()` runs the exact same stop, recovery, and confirmation steps. Complexity drops from 3 to 2.
- Deltas: code -5, comments 0.
- Reference: `src/venimapping_camera/src/vimbax_camera_gateway.cpp`, `VimbaXCameraGateway::call_checking_driver_error`.

#### r1-22 (line 26, `silence_threshold`, `best-practice`)

- Problem: `silence_threshold` and `next_wake` omit `noexcept`, `prepare_stream` takes a nullable pointer from its sole reference caller, and `fail_request` omits `const`.
- Change: Apply together with r1-16. Add `noexcept` to `silence_threshold` (line 26) and `StreamSession::next_wake` (line 92). Change line 260 to `prepare_stream(request)`, line 306 to `prepare_stream(RequestState& request)`, line 311 to `run_start_sequence(&request)`, and line 324 to `fail_request(RequestState& request, StartFailure failure) const`.
- Why safe: Matches the updated private declarations in r1-16 and makes non-nullness and constness explicit with no behavior change.
- Deltas: code 0, comments 0.
- Reference: `src/venimapping_camera/src/gateway_support/vimbax_response_conversion.cpp`, `to_feature_data_type`.

#### r1-23 (line 284, `StreamSession::refuse`, `reduction`)

- Problem: `refuse` uses a 13-line `switch` with an unreachable `kShutDown` case, `wedged_error` has one caller, and `StreamSession::check_point` only forwards to `detail::check_point`.
- Change: Apply together with r1-18 and r1-30.
  1. Change line 233 in `handle_request` to `switch (detail::check_point(&request, control_->stop_requested())) {`.
  2. Replace lines 286 to 298 in `refuse` with:
     ```cpp
       if (state_ == StreamState::kWedged) {
         const ControllerStatus status = control_->status();
         return acquisition_support::stream_wedged_error(status.last_error, status.last_reconciliation);
       }
     ```
  3. Delete `StreamSession::check_point` (lines 319 to 322) and `StreamSession::wedged_error` (lines 373 to 377).
- Why safe: `StreamSession::state_` is never set to `kShutDown` because `ControlBlock::status()` synthesizes `kShutDown`, and `handle_request` checks `stop_requested()` via `detail::check_point` two lines before `refuse()`. Inlining `wedged_error` and removing the forwarding wrapper keep behavior identical.
- Deltas: code -18, comments 0.
- Reference: `src/venimapping_camera/src/vimbax_camera_gateway.cpp`, `VimbaXCameraGateway::check_callable_from_this_thread`.

#### r1-24 (line 379, `StreamSession::apply_state`, `reduction`)

- Problem: `apply_state` repeats `fallback_at_.reset()` in all five arms and `linger_until_.reset()` in four arms, calls 1-line cross-TU `schedule_poll()`, and carries six verbose comment lines.
- Change: Apply together with r1-18, r1-34, and r1-37. Replace lines 379 to 422 with:
  ```cpp
  void StreamSession::apply_state(StreamState next)
  {
    // Re-entering kIdle must refresh the baseline so a failed -3 stop does not repeat.
    state_ = next;
    linger_until_.reset();
    fallback_at_.reset();
    switch (next) {
      case StreamState::kIdle:
        idle_frames_baseline_ = frames_.stats().frames_received;
        poll_at_.reset();
        return;
      case StreamState::kOutage:
      case StreamState::kConnectionUnknown:
        // Stream is unknown: clear stop_confirmed_ and preserve any active 250 ms poll grid.
        stop_confirmed_ = false;
        if (!poll_at_) {
          poll_at_ = SteadyClock::now() + kPollPeriod;
        }
        return;
      case StreamState::kWedged:
        // Always start a fresh 250 ms poll grid on kWedged entry.
        wedge_saw_not_true_ = false;
        poll_at_ = SteadyClock::now() + kPollPeriod;
        return;
      case StreamState::kStreaming:
      case StreamState::kStalled:
      case StreamState::kFaulted:
      case StreamState::kShutDown:
        poll_at_.reset();
        return;
    }
  }
  ```
- Why safe: Every transition into `kStreaming` comes from `kIdle`, `kFaulted`, `kStalled`, `kOutage`, or `kConnectionUnknown`, where `linger_until_` is already empty. Every timer reset, baseline refresh, `stop_confirmed_` clear, and 250 ms poll rule stays identical (invariant 5).
- Deltas: code -9, comments -3.
- Reference: `src/venimapping_camera/src/gateway_support/vimbax_response_conversion.cpp`, `to_camera_status`.

#### r1-25 (line 80, `StreamSession::serve`, `comments`)

- Problem: Lines 145, 268, and 349 restate code or design prose, and lines 80 to 81 wrap one release-drain rule across two lines.
- Change: Replace lines 80 to 81 with `// Drain releases from an abandoned Feed before silence checks run.`. Delete line 145 in `run_tick`, line 268 in `handle_request`, and line 349 in `run_last_release`.
- Why safe: Comments have no runtime effect. Every protected ordering, ownership, and shutdown comment in `stream_session.cpp` remains intact.
- Deltas: code 0, comments -4.
- Reference: `src/venimapping_camera/src/vimbax_camera_gateway.cpp`, `VimbaXCameraGateway::call`.

### `src/venimapping_camera/src/acquisition_support/stream_start.cpp`

#### r1-26 (line 53, `StreamSession::run_start_sequence`, `types`)

- Problem: `stopped` and `failed` omit `noexcept`, `stopped` repeats defaulted `.error = std::nullopt`, and `run_start_sequence` manually unpacks `Expected` instead of chaining with C++23 `and_then`.
- Change: Apply together with r1-16. Replace lines 53 to 71 with:
  ```cpp
  auto StreamSession::stopped(CheckPoint by) noexcept -> std::unexpected<StartFailure>
  {
    return std::unexpected(StartFailure{.stopped_by = by});
  }

  auto StreamSession::failed(Error error, FailureStage stage) noexcept
      -> std::unexpected<StartFailure>
  {
    return std::unexpected(StartFailure{.error = std::move(error), .stage = stage});
  }

  auto StreamSession::run_start_sequence(RequestState* request) -> StartResult
  {
    StartAttempt attempt{.request = request};
    return read_synced(attempt).and_then(
        [&](SyncedProfile synced) { return finish_start_sequence(attempt, std::move(synced)); });
  }
  ```
- Why safe: `StartFailure::error` defaults to `std::nullopt`, `Error` move is `noexcept`, and `std::expected::and_then` propagates `StartFailure` identically while cutting `run_start_sequence` complexity from 1 to 0.
- Deltas: code -2, comments 0.
- Reference: `src/venimapping_camera/src/vimbax_camera_gateway.cpp`, `VimbaXCameraGateway::camera_status`.

#### r1-27 (line 73, `StreamSession::read_synced`, `reduction`)

- Problem: `readback_failure` has one caller (`read_synced`), `correct_profile` takes all of `SyncedProfile` when it uses only `differences`, and `CallCheck` and `ReadbackStop` aliases add boilerplate.
- Change: Apply together with r1-16 and r1-18.
  1. Delete lines 24 and 26 (`CallCheck` and `ReadbackStop`).
  2. Replace `read_synced` (lines 73 to 84) with:
     ```cpp
     auto StreamSession::read_synced(StartAttempt& attempt) -> StartStep<SyncedProfile>
     {
       auto reading = acquisition_support::read_profile(
           gateway_, [this, &attempt] { return pass_check(attempt); });
       if (reading) {
         auto differences = acquisition_support::profile_differences(profile_, *reading);
         return SyncedProfile{.reading = std::move(*reading), .differences = std::move(differences)};
       }
       auto& stop_error = reading.error().error;
       if (!stop_error) {
         return stopped(attempt.stopped_by);
       }
       return fail_start(attempt, std::move(*stop_error), FailureStage::kReadback);
     }
     ```
  3. Change line 90 to `auto corrected = correct_profile(attempt, synced.differences);`.
  4. Update `correct_profile` (lines 106 to 107) to take `std::span<const acquisition_support::ProfileValue> differences`, and replace lines 121 to 123 with `attempt.writes = acquisition_support::write_corrections(gateway_, profile_, differences, [this, &attempt] { return pass_check(attempt); });` wrapped within 100 columns.
  5. Delete `StreamSession::readback_failure` (lines 224 to 231).
- Why safe: `read_synced` keeps flat control flow (same total complexity 2) and binds `stop_error` once so clang-tidy optional analysis stays clean. Passing `differences` as `std::span` keeps write order and check points identical.
- Deltas: code -9, comments 0.
- Reference: `src/venimapping_camera/src/gateway_support/vimbax_response_conversion.cpp`, `to_feature_info_list`.

#### r1-28 (line 133, `StreamSession::check_final_reading`, `best-practice`)

- Problem: `check_final_reading` copies `const std::string text` by value twice into `acquisition_error`, takes a non-const `StartAttempt&`, and uses a single-use `ProfileReading` alias.
- Change: Apply together with r1-16. Delete line 25 (`ProfileReading`). Change line 133 to `const StartAttempt& attempt` and line 137 to `const auto& reading = synced.reading;`. Change `const std::string text` on lines 140 and 150 to `std::string text` and pass `std::move(text)` on lines 145 and 155.
- Why safe: Moving `text` into `acquisition_error` removes two string copies while keeping error codes and formatted messages identical.
- Deltas: code -1, comments 0.
- Reference: `src/venimapping_camera/src/gateway_support/gateway_errors.cpp`, `gateway_error`.

#### r1-29 (line 179, `StreamSession::open_and_start`, `duplication`)

- Problem: `open_and_start` and `keep_driver_restart` duplicate the same 8-line admission-open sequence and its check-point ordering comment.
- Change: Apply together with r1-17 and r1-34. Define `open_admission` before `open_and_start`:
  ```cpp
  auto StreamSession::open_admission(StartAttempt& attempt, std::uint8_t significant_bits)
      -> std::optional<TimePoint>
  {
    // Read frames_admitted before check point so no call separates check point from open_admission.
    admitted_at_open_ = frames_.stats().frames_admitted;
    if (!pass_check(attempt)) {
      return std::nullopt;
    }
    const TimePoint opened_at = SteadyClock::now();
    const EpochStart epoch = frames_.open_admission(significant_bits);
    admission_opened_at_ = opened_at;
    control_->record_epoch(epoch.epoch);
    return opened_at;
  }
  ```
  In `open_and_start`, replace lines 182 to 191 with:
  ```cpp
    // Open admission before stream_start: first frames arrive before its reply.
    if (!open_admission(attempt, significant_bits)) {
      return stopped(attempt.stopped_by);
    }
  ```
- Why safe: Enforces step 7 fix x6 (`frames_admitted` before check point) and step 5 fix x9 (steady time immediately before `open_admission`) in one shared helper.
- Deltas: code +8, comments 0.
- Buys: Extracts shared `open_admission` helper that removes an 8-line ordering-sensitive repeat across `stream_start.cpp` and `stream_recovery.cpp`.
- Reference: `src/venimapping_camera/src/vimbax_camera_gateway.cpp`, `VimbaXCameraGateway::call`.

#### r1-30 (line 207, `StreamSession::pass_check`, `best-practice`)

- Problem: `pass_check` calls the redundant `StreamSession::check_point` wrapper, `fail_start` takes a non-const `StartAttempt&`, and the `fail_start` comment wraps across two lines.
- Change: Apply together with r1-16, r1-18, and r1-23.
  1. Replace line 209 with `attempt.stopped_by = detail::check_point(attempt.request, control_->stop_requested());`.
  2. Change line 213 to `const StartAttempt& attempt`.
  3. Replace lines 216 to 217 with `// Requests keep the first write error in status(); recoveries record the terminal error.`.
- Why safe: Calls `detail::check_point` with identical arguments, makes read-only `attempt` `const`, and preserves step 7 fix x5 in one line.
- Deltas: code 0, comments -1.
- Reference: `src/venimapping_camera/src/vimbax_camera_gateway.cpp`, `VimbaXCameraGateway::call`.

### `src/venimapping_camera/src/acquisition_support/stream_recovery.cpp`

#### r1-31 (line 47, `StreamSession::check_no_user`, `duplication`)

- Problem: `check_no_user` and `run_stall_cycle` duplicate the 6-line stop-and-confirm sequence from `stop_stream_to_idle`, `check_no_user` checks `!leases_.empty()` redundantly in `kIdle`, and three comments narrate behavior.
- Change: Apply together with r1-17 and r1-21.
  1. Define `stop_and_confirm` before `check_no_user`:
     ```cpp
     bool StreamSession::stop_and_confirm()
     {
       auto stopped_stream = gateway_.stream_stop();
       if (!stopped_stream) {
         static_cast<void>(recover_from_stream_failure(std::move(stopped_stream).error()));
         return false;
       }
       confirm_stop();
       return true;
     }
     ```
  2. In `check_no_user`, delete line 49, change line 50 to `if (frames_.stats().frames_received <= idle_frames_baseline_) {`, and replace lines 57 to 62 with `stop_and_confirm();`.
  3. In `run_stall_cycle`, delete lines 111 and 126 and replace lines 112 to 120 with:
     ```cpp
       if (control_->stop_requested() || !stop_and_confirm()) {
         return;
       }
     ```
- Why safe: `check_no_user` runs only in `kIdle` where `leases_` is always empty. `stop_and_confirm()` runs the exact same gateway stop, failure recovery, and confirmation steps for all three callers.
- Deltas: code -1, comments -3.
- Reference: `src/venimapping_camera/src/vimbax_camera_gateway.cpp`, `VimbaXCameraGateway::call_checking_driver_error`.

#### r1-32 (line 132, `StreamSession::run_poll`, `structure`)

- Problem: `run_poll` (complexity 10) has a dead state guard repeating `apply_state`, re-checks `stop_requested()` right after `run_due_work` checked it, duplicates `on_poll_grid`, and repeats the `connection_lost` ternary from `check_silence`.
- Change: Apply together with r1-37.
  1. Delete `kPollPeriod` (line 21) and `on_poll_grid` with its comments (lines 34 to 43).
  2. Replace `connection_lost` (lines 24 to 27) with:
     ```cpp
     [[nodiscard]] StreamState disconnected_state(const Expected<bool>& connected) noexcept
     {
       const bool lost =
           connected.has_value() ? !*connected : camera_not_found(connected.error());
       return lost ? StreamState::kOutage : StreamState::kConnectionUnknown;
     }
     ```
  3. Replace line 88 in `check_silence` with `set_state(disconnected_state(connected));`.
  4. Replace `run_poll` (lines 132 to 158) with:
     ```cpp
     void StreamSession::run_poll()
     {
       if (!poll_at_) {
         return;
       }
       // A state change resets or replaces this deadline. Otherwise the poll stays on its grid.
       poll_at_ = next_grid_point(*poll_at_, SteadyClock::now(), kPollPeriod);
       const Expected<bool> connected = gateway_.connection_status();
       if (state_ == StreamState::kWedged) {
         poll_wedge(connected);
       } else if (connection_up(connected)) {
         // The driver can restart the stream after a reconnect.
         stop_confirmed_ = false;
         run_reconnect();
       } else {
         set_state(disconnected_state(connected));
       }
       if (poll_at_) {
         poll_at_ = next_grid_point(*poll_at_, SteadyClock::now(), kPollPeriod);
       }
     }
     ```
- Why safe: `apply_state` clears `poll_at_` on every state outside `kOutage`, `kConnectionUnknown`, and `kWedged`, and `run_due_work` checks `stop_requested()` immediately before `run_poll()`. Keeping `if (!poll_at_)` satisfies clang-tidy optional analysis. Complexity of `run_poll` drops from 10 to 5.
- Deltas: code -13, comments -2.
- Reference: `src/venimapping_camera/src/gateway_support/vimbax_response_conversion.cpp`, `to_feature_data_type`.

#### r1-33 (line 160, `StreamSession::poll_wedge`, `duplication`)

- Problem: `poll_wedge` duplicates `run_reconciliation_stop()` verbatim on lines 174 to 180 and uses two 2-line comments where one line each suffices.
- Change: Replace lines 172 to 180 with:
  ```cpp
    // Confirmation stop: no failure recovery or outage; preserve last_error.
    if (run_reconciliation_stop()) {
      return;
    }
  ```
  Replace lines 185 to 186 with:
  ```cpp
    // Publish kFaulted before start so status() clears kWedged before admission opens.
  ```
- Why safe: `run_reconciliation_stop()` calls `gateway_.stream_stop()`, runs `confirm_stop()` and clears `last_reconciliation` on success, or records `last_reconciliation` without touching `last_error` on failure. `stop_for_shutdown` already uses it for `kWedged`.
- Deltas: code -4, comments -2.
- Reference: `src/venimapping_camera/src/vimbax_camera_gateway.cpp`, `VimbaXCameraGateway::call_checking_driver_error`.

#### r1-34 (line 191, `StreamSession::run_reconnect`, `reduction`)

- Problem: `run_reconnect` duplicates the readback failure path of `finish_recovery_start`, `enter_poll_state` redundantly re-records `last_error`, `keep_driver_restart` duplicates `open_admission` and names unused `matched`, `schedule_poll` is a 1-line wrapper, and eight comment lines narrate step numbers.
- Change: Apply together with r1-17, r1-18, r1-24, r1-29, and r1-37.
  1. In `run_reconnect`, delete lines 193 and 207 to 209, and replace lines 196 to 202 with:
     ```cpp
       if (!first) {
         finish_recovery_start(std::unexpected(std::move(first).error()), true);
         return;
       }
     ```
  2. In `keep_driver_restart`, delete lines 215 and 225 to 226, change line 222 to `if (!wait_for_match(attempt)) {`, replace lines 227 to 234 with `const auto opened_at = open_admission(attempt, *significant_bits); if (!opened_at) { return; }`, shorten line 235 to `// Clear poll during the fallback window waiting for the first restart frame.`, and use `*opened_at` on line 237.
  3. In `finish_recovery_start`, delete line 255 and replace lines 264 to 273 with:
     ```cpp
         case FailureStage::kReadback:
           if (reconnect && failure.error) {
             set_state(camera_not_found(*failure.error) ? StreamState::kOutage
                                                        : StreamState::kConnectionUnknown);
             return;
           }
           [[fallthrough]];
         case FailureStage::kChecks:
           set_state(StreamState::kFaulted);
           return;
     ```
  4. Delete `StreamSession::enter_poll_state` (lines 277 to 281) and `StreamSession::schedule_poll` (lines 283 to 286).
- Why safe: Every `FailureStage::kReadback` error comes from `fail_start` with `request == nullptr`, which already calls `control_->record_last_error()`. Delegating `run_reconnect` failure to `finish_recovery_start` handles shutdown (`kNone`) and readback error (`kReadback`) identically. `open_admission` preserves step 7 fix x6 and step 5 fix x9, and `poll_at_` stays cleared during fallback (invariant 5).
- Deltas: code -15, comments -8.
- Reference: `src/venimapping_camera/src/vimbax_camera_gateway.cpp`, `VimbaXCameraGateway::call`.

#### r1-35 (line 99, `StreamSession::stop_silent_linger`, `comments`)

- Problem: Lines 99 and 307 repeat nearby comments and code, lines 312 to 313 wrap one shutdown rule across two lines, and lines 308 and 321 negate `leases_.empty()` in ternaries.
- Change: Delete line 99 in `stop_silent_linger` and line 307 in `recover_from_stream_failure`. Replace lines 312 to 313 with `// Let shutdown step 4 stop after closing subscriptions so consumers do not block.`. Replace line 308 with `set_state(leases_.empty() ? StreamState::kIdle : StreamState::kOutage);` and line 321 with `set_state(leases_.empty() ? StreamState::kIdle : StreamState::kFaulted);`.
- Why safe: Comment edits have no runtime effect, and positive `leases_.empty()` ternaries select the exact same `StreamState` values.
- Deltas: code 0, comments -3.
- Reference: `src/venimapping_camera/src/vimbax_camera_gateway.cpp`, `VimbaXCameraGateway::call`.

### `src/venimapping_camera/src/acquisition_support/stream_session_helpers.hpp`

#### r1-36 (line 30, `clamped_after`, `best-practice`)

- Problem: `clamped_after` runs only nothrow steady-clock arithmetic but omits `noexcept`, blocking `noexcept` callers like `deadline_after` from reusing it cleanly.
- Change: Apply together with r1-4. Update lines 30 to 31 to:
  ```cpp
  [[nodiscard]] SteadyClock::time_point clamped_after(
      SteadyClock::time_point from,
      std::chrono::duration<Rep, Period> step) noexcept
  ```
- Why safe: `duration_cast`, `time_point::max()`, subtraction, comparison, and addition on `steady_clock` durations are all `noexcept`.
- Deltas: code +1, comments 0.
- Buys: Marks `clamped_after` `noexcept` so `acquisition_controller.cpp::deadline_after` can reuse it instead of duplicating overflow clamping.
- Reference: `src/venimapping_camera/src/gateway_support/vimbax_response_conversion.cpp`, `to_feature_data_type`.

#### r1-37 (line 36, `next_grid_point`, `duplication`)

- Problem: `stream_session.cpp` and `stream_recovery.cpp` duplicate the same periodic grid advancement formula and both need the 250 ms `kPollPeriod` constant.
- Change: Apply together with r1-18, r1-20, r1-24, r1-32, and r1-34. Add `kPollPeriod` and `next_grid_point` at the bottom of `namespace venimapping::camera::detail`:
  ```cpp
  inline constexpr std::chrono::milliseconds kPollPeriod{250};

  // Advances a periodic deadline past now on its grid, skipping missed periods.
  [[nodiscard]] inline SteadyClock::time_point next_grid_point(
      SteadyClock::time_point due,
      SteadyClock::time_point now,
      std::chrono::milliseconds period) noexcept
  {
    if (due > now) {
      return due;
    }
    return due + (((now - due) / period) + 1) * period;
  }
  ```
- Why safe: Computes the exact same grid points as `stream_session.cpp:108` and `stream_recovery.cpp:36` to `43`, preserving absolute deadlines without bursts (invariant 4). Keeps `stream_session_helpers.hpp` near 50 lines, far below the 500-line ceiling of Q17.
- Deltas: code +11, comments +1.
- Buys: Consolidates duplicated periodic grid advancement and `kPollPeriod` across `stream_session.cpp` and `stream_recovery.cpp`, cutting 12 code lines and 3 comment lines at call sites.
- Constraint: Timer grid rule (checklist 6.3) documents that periodic deadlines skip missed periods on their fixed grid so slow gateway calls do not cause bursts.
- Reference: `src/venimapping_camera/src/gateway_support/vimbax_service_calls.hpp`, `make_module_request`.

## Expected total deltas

| File | Baseline lines | Code delta | Comment delta | Estimated lines |
|---|---:|---:|---:|---:|
| `include/venimapping_camera/acquisition_controller.hpp` | 152 | 0 | -3 | 149 |
| `src/acquisition_controller.cpp` | 297 | -14 | -6 | 277 |
| `src/acquisition_support/lease_link.hpp` | 91 | 0 | -3 | 88 |
| `src/acquisition_support/lease_link.cpp` | 149 | 0 | 0 | 149 |
| `src/acquisition_support/stream_session.hpp` | 155 | -4 | -11 | 140 |
| `src/acquisition_support/stream_session.cpp` | 435 | -30 | -8 | 397 |
| `src/acquisition_support/stream_start.cpp` | 233 | -4 | -1 | 228 |
| `src/acquisition_support/stream_recovery.cpp` | 325 | -33 | -18 | 274 |
| `src/acquisition_support/stream_session_helpers.hpp` | 38 | +12 | +1 | 51 |
| Total | 1875 | -73 | -49 | 1753 |

1. Expected code line delta is -73 lines (1,461 to about 1,388 code lines).
2. Expected comment line delta is -49 lines (116 to 67 comment lines, a 42.2% reduction against the 35% run target).
3. Expected cognitive complexity delta is -18 points (208 to about 190). Three of the five complexity candidates drop below 10 (`run_due_work` from 13 to 7, `take_fresh` from 11 to 9, and `run_poll` from 10 to 5), `validate` drops from 13 to 11, and `serve` stays at 12 to preserve its concurrency invariants unchanged.
4. Every in-scope file stays well below the 500-line ceiling of Q17, with `stream_session.cpp` largest at about 397 lines.

## Conflicts between the checklist and the reference code

1. Checklist 2.2 suggests splitting complex functions and checklist 3.4 prefers standard algorithms, while `vimbax_camera_gateway.cpp::create` keeps flat validation guard clauses in one function and `vimbax_response_conversion.cpp` keeps short range-for loops. In `acquisition_controller.cpp::validate` (r1-5), this audit follows the reference code by keeping flat guard clauses and the 7-line range-for loop rather than artificially splitting `validate` or replacing the loop with a longer `std::ranges::find_if` call.
2. Checklist 2.4 checks `[[nodiscard]]` on value-returning functions, while `gateway_errors.hpp` omits `[[nodiscard]]` on `Error`-returning helpers because `Error` itself is `[[nodiscard]]`. Existing `[[nodiscard]]` annotations stay as they are, and new helper `stop_and_confirm()` (r1-17) omits `[[nodiscard]]` to match `run_reconciliation_stop()` because `check_no_user()` intentionally ignores its boolean return value.

## Earlier fixes

None. This is round 1.

## Deferred findings

None. No out-of-scope defect, design conflict, or file approaching the 500-line ceiling was found.
