# Round 2 reduction audit

## Round 1 verdicts

Commit `558aaa2` applied all 37 fixes. Commit `d93a99b` repaired the initializer in r1-26. The runner skipped the defect and static fix stages.

The comparison runs from `e69bfad` to `97e8d74`. Three fixes changed behavior or lifetime. The other 34 kept the contract.

The first priority is r2-28. A worker can start a blocking poll after shutdown begins and delay subscription closure. Findings r2-2 and r2-3 cover the request saturation boundary and the rejected post lifetime.

| Earlier fix | Verdict | Evidence |
|---|---|---|
| r1-1 | kept | Only the linger comment changed. ControllerOptions still defaults linger to zero and validate still rejects negative linger. |
| r1-2 | kept | Only the deadline comment changed. The 2000 ms default still covers the queue, start and acceptance. The later stop remains outside it. |
| r1-3 | kept | Only the get_image comment changed. It still limits kDeadlinePassed to expiry and cites section 9 for other failures. |
| r1-4 | changed | The old request clamp saturated at equality with the remaining whole milliseconds. The shared clamp adds that duration exactly. The difference can be a fractional millisecond. Both still return now for nonpositive inputs. See r2-2. |
| r1-5 | kept | Both tests reject nonfinite values before comparison. Both reject signed zeros and negative finite values. The rate check still precedes exposure with the same diagnostics. |
| r1-6 | kept | The loop checks time before every take and rounds the wait up. It propagates errors and retries empty results. Late frames reach the same deadline error. Only a timely sequence above R returns. |
| r1-7 | kept | Only comments changed. The worker still records R before subscribe. The caller still checks acceptance time before the sequence. |
| r1-8 | changed | The old block dropped pinned before either branch. The if initializer drops it before wait but keeps it through feed_closed_error construction on rejection. See r2-3. |
| r1-9 | kept | The local expected owns the delivered Feed throughout take_fresh. Each return destroys that owner before the caller resumes. Delivery errors still bypass take_fresh. |
| r1-10 | kept | Mutable mutex permits const access. The caller still takes only the request lock to read R. The control lock remains outermost during queue completion. |
| r1-11 | kept | Only the declaration comment changed. The sole worker call still records frames_received before it links a capacity-one subscription. |
| r1-12 | kept | The deleted comment had no ownership effect. LeaseLink still locks a weak subscription and closes it before the acquire-release exchange. Only the first exchange posts. |
| r1-13 | kept | The conditional still selects the same two string literals by lease kind. Both paths pass kRequestBusy to acquisition_error. |
| r1-14 | kept | Only delivery fills result under the request lock, including error delivery. Caller timeout, worker expiry and late delivery leave it empty. The predicate still excludes pending requests. |
| r1-15 | kept | The const definition locks the same mutex and returns the same receive_cutoff. It acquires no control lock and moves no Feed. |
| r1-16 | kept | The eight private declarations match their definitions. The sole request passes by reference. Corrections borrow live differences. The clock operations and Error moves use nonthrowing operations. |
| r1-17 | kept | Both new members run on the worker. Stop failure still invokes recovery. Admission still samples the count before the check and the time before opening. Neither member adds a lock. |
| r1-18 | kept | Direct calls replace all five private declarations. The replacements retain the stop sample, wedge snapshot, read error handling, poll classification and grid scheduling. |
| r1-19 | kept | Only private comments changed. The class still confines stream state to the worker and stores absolute deadlines. It has no mutex. |
| r1-20 | kept | The worker still reads each due timer in tick, linger, fallback and poll order with intervening stop checks. Only empty streaming sessions arm linger. State entry and lease insertion cancel it. |
| r1-21 | kept | A confirmed stop skips the gateway. Otherwise success confirms before idle entry. Failure runs recovery and returns without overwriting its state. |
| r1-22 | kept | Threshold saturation and earliest wake selection still use clock arithmetic. prepare_stream passes the same request address. Const fail_request preserves error, shutdown and expiry paths. |
| r1-23 | kept | ControlBlock synthesizes kShutDown only in the snapshot. The worker still checks shutdown and expiry before refusal. Wedge diagnostics still precede the busy check. |
| r1-24 | kept | Streaming entry has no pending linger. Idle reentry refreshes the baseline. Both disconnect states invalidate confirmation and retain the poll grid. Wedge resets the signal and grid. The remaining states disarm polling. |
| r1-25 | kept | Only comments changed. After handle_request the worker still checks shutdown, drains releases, checks shutdown again and then runs timers. |
| r1-26 | kept | Commit d93a99b restored the explicit nullopt for stopped. Error moves preserve the stage. and_then passes failures through and calls finish_start_sequence once on success. |
| r1-27 | kept | Read failure still distinguishes a stopped check from a gateway error. Differences use the same reading. The vector outlives the span through all writes. Each call retains its check. |
| r1-28 | kept | Format refusal still precedes mismatch. Both branches move the complete diagnostic into the same acquisition error. Success still returns the final bit depth. |
| r1-29 | kept | Both paths sample the count, check, sample time, open and record the epoch in order. A failed check skips opening. On the start path, a failed second check closes admission. |
| r1-30 | kept | The direct check still samples shutdown before request expiry. A caller keeps its first write error in status. A recovery records its terminal error. |
| r1-31 | kept | Only idle ticks call check_no_user, and idle owns no lease. Shutdown still short-circuits a stall stop. Stop failure runs recovery once. Success refreshes the idle baseline or permits one stall start. |
| r1-32 | changed | The old run_poll sampled shutdown again after the due check. A shutdown between the two samples now permits connection_status. Poll classification and grid advancement otherwise match. See r2-28. |
| r1-33 | kept | Only a non-true poll followed by true permits one confirmation stop. Failure updates only last_reconciliation. Success clears it and publishes idle or faulted before any restart. |
| r1-34 | kept | A stopped read returns without a state change. fail_start already records each recovery read error. Driver -3 selects outage. Other read errors select unknown. Matching restarts suspend polling until frame or fallback. Differences reuse the first read. |
| r1-35 | kept | The reversed predicates keep idle for no leases and outage or faulted for live leases. Shutdown still skips reconciliation. A failed reconciliation still wedges. |
| r1-36 | kept | Only noexcept and layout changed in clamped_after. Its arithmetic uses integral clock durations. Equality still adds the exact step. Larger steps saturate. |
| r1-37 | kept | Future deadlines stay fixed. Due deadlines advance by one plus the whole missed periods. The tick keeps 100 ms. Both poll updates keep 250 ms without a catch-up burst. |

In the public header, commit `558aaa2` changed only comments. Neither commit changed the test seam. The shutdown pin, request leaf lock and subscription close before atomic exchange remain in place.

## Expected changes

| Production file | Current lines | Code change | Comment change | Estimated lines |
|---|---:|---:|---:|---:|
| `acquisition_controller.hpp` | 149 | 0 | -2 | 147 |
| `acquisition_controller.cpp` | 277 | 0 | -1 | 276 |
| `lease_link.hpp` | 88 | 0 | 0 | 88 |
| `lease_link.cpp` | 149 | -11 | 0 | 138 |
| `stream_session.hpp` | 142 | -1 | 0 | 141 |
| `stream_session.cpp` | 396 | -8 | -4 | 384 |
| `stream_start.cpp` | 228 | -2 | 0 | 226 |
| `stream_recovery.cpp` | 270 | -13 | -5 | 252 |
| `stream_session_helpers.hpp` | 53 | -2 | 0 | 51 |
| Total | 1752 | -37 | -12 | 1703 |

The estimates keep blank lines constant. Round 1 ended with 1,390 code lines, 67 comment lines, 792 comment words and cognitive complexity 191.

The 37 findings would leave 1,353 code lines and 55 comment lines. That removes 61 of the original 116 comment lines (52.6%). The largest file stays below 400 lines.

The request clamp and the restored poll check each add a decision. The minimum in next_wake removes a loop and a nested decision. The runner measures Q12 and Q13 after the fixes.

## Checklist and gateway references

No conflict affects these findings. The eight gateway files use 19 comment lines in 958 code lines. Their comments explain thread limits, ownership and driver behavior.

The flat guards in `VimbaXCameraGateway::create` support keeping the order in `validate`. A search algorithm would still need the first bad format for its diagnostic.

The poll due check separates two shutdown samples. Checklist item 3 protects that boundary. The drain before request dispatch handles prior releases. The drain after dispatch handles an abandoned `Feed` before silence checks.

Line numbers refer to `97e8d74`. Each table lists the declarations or definitions in source order. Each finding gives the change and its effect on the contract.

## src/venimapping_camera/include/venimapping_camera/acquisition_controller.hpp

| Line | Function or member | Findings |
|---:|---|---|
| 79 | `Feed::Feed(Feed&&)` | no finding |
| 80 | `Feed::operator=(Feed&&)` | no finding |
| 81 | `Feed::Feed(const Feed&) [deleted]` | no finding |
| 82 | `Feed::operator=(const Feed&) [deleted]` | no finding |
| 83 | `Feed::~Feed` | no finding |
| 86 | `Feed::take` | no finding |
| 87 | `Feed::try_take` | no finding |
| 89 | `Feed::close` | no finding |
| 90 | `Feed::stats` | no finding |
| 95 | `Feed::Feed(subscription, link)` | no finding |
| 109 | `AcquisitionController::create` | no finding |
| 114 | `AcquisitionController::AcquisitionController(const AcquisitionController&) [deleted]` | no finding |
| 115 | `AcquisitionController::AcquisitionController(AcquisitionController&&) [deleted]` | no finding |
| 116 | `AcquisitionController::operator=(const AcquisitionController&) [deleted]` | no finding |
| 117 | `AcquisitionController::operator=(AcquisitionController&&) [deleted]` | no finding |
| 120 | `AcquisitionController::~AcquisitionController` | no finding |
| 123 | `AcquisitionController::start` | no finding |
| 126 | `AcquisitionController::shutdown` | no finding |
| 129 | `AcquisitionController::feed_open` | r2-1 |
| 133 | `AcquisitionController::get_image` | r2-1 |
| 136 | `AcquisitionController::status` | r2-1 |
| 143 | `AcquisitionController::AcquisitionController(std::unique_ptr<Impl>)` | no finding |

### r2-1 · `AcquisitionController::feed_open`

Line 128 · category comments · code 0 · comments -2

Three adjacent comments repeat the same thread permission. The get_image comment also repeats the error table.

1. Above feed_open, use `// Any thread may call feed_open, get_image and status (design sections 8 and 9).`
2. Above get_image, use `// The frame must arrive after the request. Only expiry gives kDeadlinePassed (section 9).`
3. Delete the separate any-thread comment above status.

The shared line covers all three calls. GetImageOptions still covers acceptance. The get_image line keeps freshness and step 6 x11. Only comments change in the frozen header.

Section 8 permits all three calls from any thread. Section 9 limits kDeadlinePassed to expiry.

## src/venimapping_camera/src/acquisition_controller.cpp

| Line | Function or member | Findings |
|---:|---|---|
| 31 | `deadline_after` | r2-2 |
| 40 | `invalid_option` | no finding |
| 45 | `is_positive_finite` | no finding |
| 50 | `validate` | no finding |
| 91 | `take_fresh` | no finding |
| 120 | `AcquisitionController::Impl::Impl` | no finding |
| 127 | `AcquisitionController::Impl::post_and_wait` | r2-3 |
| 139 | `AcquisitionController::create` | no finding |
| 151 | `AcquisitionController::AcquisitionController` | no finding |
| 156 | `AcquisitionController::~AcquisitionController` | no finding |
| 163 | `AcquisitionController::start` | no finding |
| 177 | `AcquisitionController::shutdown` | no finding |
| 184 | `AcquisitionController::feed_open` | no finding |
| 190 | `AcquisitionController::get_image` | r2-4 |
| 201 | `AcquisitionController::status` | no finding |
| 206 | `Feed::Feed(subscription, link)` | no finding |
| 212 | `Feed::Feed(Feed&&)` | no finding |
| 214 | `Feed::operator=(Feed&&)` | r2-5 |
| 227 | `Feed::~Feed` | no finding |
| 232 | `Feed::take` | no finding |
| 241 | `Feed::try_take` | no finding |
| 250 | `Feed::close` | no finding |
| 257 | `Feed::stats` | no finding |
| 264 | `ControllerTestAccess::set_before_init_wait` | no finding |
| 270 | `ControllerTestAccess::queued_requests` | no finding |

### r2-2 · `deadline_after`

Line 37 · category regression · code +2 · comments 0 · regression of r1-4

r1-4 changed the request saturation boundary from `>=` to `>` after truncation to milliseconds. This can shorten the absolute deadline by less than 1 ms.

Suppose the remaining clock range is N whole milliseconds plus 400 microseconds. For a positive N ms request, r1-4 expires 400 microseconds earlier than the run base.

1. Keep the nonpositive guard.
2. Replace the clamped_after return with these lines.

```cpp
  const auto limit = SteadyClock::time_point::max();
  const auto room = std::chrono::duration_cast<std::chrono::milliseconds>(limit - now);
  return timeout >= room ? limit : now + timeout;
```

Below room the sum fits. At or above room the result matches the run base. The shared timer clamp retains strict `>` for step 7 x19. Both callers still use one deadline. No lock or public declaration changes.

Two extra lines restore the original request boundary while preserving exact equality for linger and fallback.

### r2-3 · `AcquisitionController::Impl::post_and_wait`

Line 129 · category regression · code 0 · comments 0 · regression of r1-8

The if initializer holds the strong reference through the rejection return expression. Invariant 1 limits this pin to post_request.

A closed queue rejects a post during teardown. The old local block released the pin before error construction. The new if initializer releases it afterward.

1. Replace the if initializer and condition with this line.
2. Keep the two returns and the pin comment.

```cpp
    if (!std::shared_ptr{control}->post_request(request)) {
```

The temporary pins ControlBlock through post_request. C++ destroys it at the end of the condition, before error construction or wait. Neither path reads Impl again. Lock order and the public interface stay intact.

### r2-4 · `AcquisitionController::get_image`

Line 194 · category reduction · code -2 · comments 0

The delivery branch only moves the error into another expected. The success path only calls take_fresh.

Replace the delivered declaration through the final return with this expression.

```cpp
  return impl_->post_and_wait(request).and_then([&](Feed&& feed) {
    return take_fresh(feed, request->cutoff(), deadline);
  });
```

The rvalue expected propagates the same Error. Its Feed lives through the synchronous callback and dies before return. The callback uses only caller locals. The cutoff read, acceptance checks, release and public signature stay intact.

The gateway model is `src/venimapping_camera/src/vimbax_camera_gateway.cpp`, `VimbaXCameraGateway::camera_status`.

### r2-5 · `Feed::operator=`

Line 219 · category comments · code 0 · comments -1

The comment repeats the close and reset order in adjacent statements.

1. Delete the comment starting with `close() runs first`.
2. Keep close(), the explicit reset and both moves.

Self-move still returns immediately. Assignment still closes and resets the old subscription before moving either pointer. The comment edit leaves ownership and the public signature intact.

## src/venimapping_camera/src/acquisition_support/lease_link.hpp

| Line | Function or member | Findings |
|---:|---|---|
| 37 | `busy_error` | no finding |
| 39 | `feed_closed_error` | no finding |
| 43 | `RequestState::RequestState` | no finding |
| 47 | `RequestState::wait` | no finding |
| 48 | `RequestState::deliver` | no finding |
| 49 | `RequestState::complete` | no finding |
| 50 | `RequestState::check_deadline` | no finding |
| 51 | `RequestState::record_cutoff` | no finding |
| 52 | `RequestState::cutoff` | no finding |
| 66 | `check_point` | no finding |
| 70 | `LeaseLink::LeaseLink` | no finding |
| 75 | `LeaseLink::release` | no finding |
| 76 | `LeaseLink::close_subscription` | no finding |
| 78 | `LeaseLink::released` | r2-6 |
| 79 | `LeaseLink::kind` | r2-6 |

### r2-6 · `LeaseLink::released`

Line 78 · category reduction · code 0 · comments 0

The two trivial observers repeat their signatures in lease_link.cpp. Each definition fits on one line in the private class.

1. Apply with r2-8.
2. Replace both declarations with these inline definitions.

```cpp
  [[nodiscard]] bool released() const noexcept { return released_.load(std::memory_order_acquire); }
  [[nodiscard]] LeaseKind kind() const noexcept { return kind_; }
```

The same acquire load observes the release exchange. The other getter reads the same immutable kind. No lock, member layout or public signature changes.

## src/venimapping_camera/src/acquisition_support/lease_link.cpp

| Line | Function or member | Findings |
|---:|---|---|
| 17 | `busy_error` | no finding |
| 26 | `feed_closed_error` | no finding |
| 32 | `RequestState::RequestState` | no finding |
| 39 | `RequestState::wait` | no finding |
| 54 | `RequestState::complete` | no finding |
| 59 | `RequestState::deliver` | no finding |
| 77 | `RequestState::check_deadline` | no finding |
| 94 | `RequestState::record_cutoff` | no finding |
| 100 | `RequestState::cutoff` | no finding |
| 106 | `check_point` | r2-7 |
| 117 | `LeaseLink::LeaseLink` | no finding |
| 124 | `LeaseLink::release` | no finding |
| 132 | `LeaseLink::close_subscription` | no finding |
| 139 | `LeaseLink::released` | r2-8 |
| 144 | `LeaseLink::kind` | r2-8 |

### r2-7 · `check_point`

Line 111 · category reduction · code -3 · comments 0

The null-request guard and final return select two values after the shutdown guard.

1. Keep the shutdown return first.
2. Replace the null check and final return with `return request == nullptr ? CheckPoint::kContinue : request->check_deadline();`.

The conditional evaluates only the selected branch. Recovery still skips the request mutex. A live request still checks its deadline once under the leaf lock. No signature changes.

### r2-8 · `LeaseLink::released`

Line 139 · category reduction · code -8 · comments 0

The two observer bodies can move to the class without changing their declarations or adding lines there.

1. Apply with r2-6.
2. Delete both complete out-of-line definitions of LeaseLink::released and LeaseLink::kind after close_subscription.

The private class now supplies both definitions. The exchange order, acquire load, lease identity and frozen headers stay intact.

## src/venimapping_camera/src/acquisition_support/stream_session.hpp

| Line | Function or member | Findings |
|---:|---|---|
| 21 | `StreamSession::StreamSession(gateway, frames, profile, linger, control)` | no finding |
| 27 | `StreamSession::StreamSession(const StreamSession&) [deleted]` | no finding |
| 28 | `StreamSession::StreamSession(StreamSession&&) [deleted]` | no finding |
| 29 | `StreamSession::operator=(const StreamSession&) [deleted]` | no finding |
| 30 | `StreamSession::operator=(StreamSession&&) [deleted]` | no finding |
| 31 | `StreamSession::~StreamSession` | no finding |
| 33 | `StreamSession::run` | no finding |
| 66 | `StreamSession::stopped` | no finding |
| 67 | `StreamSession::failed` | no finding |
| 70 | `StreamSession::serve` | no finding |
| 71 | `StreamSession::next_wake` | no finding |
| 72 | `StreamSession::run_due_work` | no finding |
| 73 | `StreamSession::run_tick` | no finding |
| 74 | `StreamSession::check_no_user` | no finding |
| 75 | `StreamSession::check_silence` | no finding |
| 76 | `StreamSession::stop_silent_linger` | no finding |
| 77 | `StreamSession::stop_stream_to_idle` | no finding |
| 78 | `StreamSession::stop_and_confirm` | no finding |
| 79 | `StreamSession::run_stall_cycle` | no finding |
| 80 | `StreamSession::frame_since_open` | no finding |
| 81 | `StreamSession::confirm_stop` | no finding |
| 82 | `StreamSession::run_poll` | no finding |
| 83 | `StreamSession::poll_wedge` | no finding |
| 84 | `StreamSession::run_reconnect` | no finding |
| 85 | `StreamSession::keep_driver_restart` | no finding |
| 86 | `StreamSession::run_reconnect_fallback` | no finding |
| 87 | `StreamSession::finish_recovery_start` | no finding |
| 88 | `StreamSession::run_shutdown_steps` | no finding |
| 89 | `StreamSession::stop_for_shutdown` | no finding |
| 90 | `StreamSession::run_reconciliation_stop` | no finding |
| 91 | `StreamSession::handle_request` | no finding |
| 92 | `StreamSession::answer` | no finding |
| 93 | `StreamSession::refuse` | no finding |
| 94 | `StreamSession::prepare_stream` | no finding |
| 95 | `StreamSession::run_start_sequence` | no finding |
| 96 | `StreamSession::read_synced` | no finding |
| 97 | `StreamSession::finish_start_sequence` | no finding |
| 98 | `StreamSession::correct_profile` | no finding |
| 101 | `StreamSession::check_final_reading` | no finding |
| 103 | `StreamSession::wait_for_match` | no finding |
| 104 | `StreamSession::open_and_start` | no finding |
| 105 | `StreamSession::open_admission` | r2-9 |
| 107 | `StreamSession::pass_check` | no finding |
| 108 | `StreamSession::fail_start` | no finding |
| 111 | `StreamSession::recover_from_stream_failure` | no finding |
| 112 | `StreamSession::fail_request` | no finding |
| 113 | `StreamSession::process_releases` | no finding |
| 114 | `StreamSession::run_last_release` | no finding |
| 116 | `StreamSession::apply_state` | no finding |
| 117 | `StreamSession::set_state` | no finding |
| 118 | `StreamSession::publish_leases` | no finding |
| 130 | `StreamSession::admission_opened_at_ [member]` | r2-10 |

### r2-9 · `StreamSession::open_admission`

Line 105 · category reduction · code -1 · comments 0

The helper returns a second copy of the opening time. The worker already stores the same value for this epoch.

1. Apply with r2-10, r2-22, r2-26 and r2-33.
2. Replace the two-line declaration with `[[nodiscard]] bool open_admission(StartAttempt& attempt, std::uint8_t significant_bits);`.

The two private callers need a success flag. The worker owns the timestamp and cannot open another epoch between return and fallback scheduling. No public signature or lock changes.

### r2-10 · `StreamSession::check_silence (admission_opened_at_ member)`

Line 130 · category reduction · code 0 · comments 0

An empty admission time has no consumer. Only kStreaming checks silence. Each path into that state has already opened admission.

1. Apply with r2-9, r2-22, r2-26 and r2-33.
2. Replace `std::optional<TimePoint> admission_opened_at_;` with `TimePoint admission_opened_at_{};`.

Cold and retry starts open first. Stall recovery and both reconnect paths also open before streaming. Linger keeps the same epoch. Only the worker reads this private field. The frozen types do not contain it.

## src/venimapping_camera/src/acquisition_support/stream_session.cpp

| Line | Function or member | Findings |
|---:|---|---|
| 26 | `silence_threshold` | no finding |
| 38 | `is_due` | no finding |
| 45 | `StreamSession::StreamSession` | no finding |
| 59 | `StreamSession::run` | no finding |
| 71 | `StreamSession::serve` | no finding |
| 96 | `StreamSession::next_wake` | r2-11 |
| 107 | `StreamSession::run_due_work` | no finding |
| 136 | `StreamSession::run_tick` | r2-12 |
| 164 | `StreamSession::stop_stream_to_idle` | no finding |
| 172 | `StreamSession::frame_since_open` | no finding |
| 177 | `StreamSession::confirm_stop` | no finding |
| 186 | `StreamSession::run_shutdown_steps` | no finding |
| 201 | `StreamSession::stop_for_shutdown` | r2-13 |
| 222 | `StreamSession::handle_request` | r2-14, r2-15, r2-16 |
| 269 | `StreamSession::answer` | no finding |
| 278 | `StreamSession::refuse` | no finding |
| 291 | `StreamSession::prepare_stream` | r2-17 |
| 304 | `StreamSession::fail_request` | no finding |
| 313 | `StreamSession::process_releases` | no finding |
| 324 | `StreamSession::run_last_release` | no finding |
| 352 | `StreamSession::apply_state` | r2-18, r2-19 |
| 385 | `StreamSession::set_state` | no finding |
| 391 | `StreamSession::publish_leases` | no finding |

### r2-11 · `StreamSession::next_wake`

Line 98 · category reduction · code -3 · comments 0

The loop copies three optional timers and branches on each one to compute a minimum.

Replace the body with a minimum over the four absolute deadlines.

```cpp
  return std::min({next_tick_,
                   poll_at_.value_or(TimePoint::max()),
                   linger_until_.value_or(TimePoint::max()),
                   fallback_at_.value_or(TimePoint::max())});
```

An absent timer contributes the largest time point. The tick always participates. Ties and saturated deadlines give the same result. No clock read, timer update, lock or interface changes.

### r2-12 · `StreamSession::run_tick`

Line 145 · category duplication · code 0 · comments -1

The stalled and reconnect paths repeat the first-frame transition. The fallback guard can express the step 7 comment directly.

1. Replace the `kStalled` through `kConnectionUnknown` arms and the step 7 comment with this group.
2. Keep the other cases unchanged.

```cpp
    case StreamState::kOutage:
    case StreamState::kConnectionUnknown:
      if (!fallback_at_) {
        return;
      }
      [[fallthrough]];
    case StreamState::kStalled:
      if (frame_since_open()) {
        set_state(StreamState::kStreaming);
      }
      return;
```

Both disconnect states skip stats outside fallback. A stalled stream checks every tick. Each eligible path reads stats once and publishes only on a rise. Timer order, worker ownership and public types stay intact.

### r2-13 · `StreamSession::stop_for_shutdown`

Line 207 · category comments · code 0 · comments -1

The wedge comment describes the single call and immediate return. The branch has no last_error write.

1. Delete the line beginning `kWedged runs one confirmation stop`.
2. Keep the call and its return.

The branch still calls run_reconciliation_stop once and never writes last_error. Shutdown order and the interface stay intact.

### r2-14 · `StreamSession::handle_request`

Line 224 · category comments · code 0 · comments -1

The drain comment narrates the adjacent shutdown check and release processing. The separate serve comment explains the abandoned Feed case.

1. Delete the line starting `Drain pending releases`.
2. Keep both stop_requested samples and the release drain before the first check point.

The worker still processes a release after dequeue before it checks the state or busy condition. No interface changes.

### r2-15 · `StreamSession::handle_request`

Line 246 · category reduction · code 0 · comments 0

The subscribe call spells out its sole options type around a designated initializer.

Use `auto subscribed = frames_.subscribe({.capacity = request.capacity});` after the cutoff block.

FrameSource has one subscribe overload. Its const reference binds to the same temporary through the call. Capacity, the R sample, lock order and the public interface stay intact.

### r2-16 · `StreamSession::handle_request`

Line 255 · category reduction · code -1 · comments 0

The ready result stays in scope through publication and delivery. Only the failure branch reads it.

1. Replace the ready declaration and following if with `if (auto ready = prepare_stream(request); !ready) {`.
2. Keep feed.reset() before fail_request.

Preparation still precedes insertion. Failure closes the local subscription before answering. On success, ready holds no Feed or error. The worker still publishes state and count together. No interface changes.

The gateway model is `src/venimapping_camera/src/vimbax_camera_gateway.cpp`, `VimbaXCameraGateway::call`.

### r2-17 · `StreamSession::prepare_stream`

Line 296 · category reduction · code -3 · comments 0

The local started result only guards a success action and then passes through unchanged.

1. Keep the attach guard.
2. Move the publication comment directly above the new return statement.
3. Replace the started declaration through its return with this expression.

```cpp
  return run_start_sequence(&request).transform(
      [this] { apply_state(StreamState::kStreaming); });
```

Only success runs the synchronous void callback. Failure forwards StartFailure unchanged. apply_state updates private state only. The worker still inserts the lease before publishing both values together. The interface stays intact.

The gateway model is `src/venimapping_camera/src/vimbax_camera_gateway.cpp`, `VimbaXCameraGateway::stream_start`.

### r2-18 · `StreamSession::apply_state`

Line 359 · category duplication · code -1 · comments 0

The idle arm duplicates the poll reset and return of the nonpolling states.

1. Move the kIdle arm directly above kStreaming.
2. Keep its baseline read.
3. Replace its poll reset and return with `[[fallthrough]];`.
4. Leave the shared reset and return after kShutDown.

In this switch, only idle entry refreshes the baseline, including idle reentry. The poll reset follows that read. Outage, unknown and wedge still return before this group. State publication and the interface stay intact.

### r2-19 · `StreamSession::apply_state`

Line 372 · category comments · code 0 · comments -1

The wedge comment repeats the new deadline assignment and the period in kPollPeriod.

1. Delete the comment starting `Always start a fresh`.
2. Keep the signal reset and unconditional assignment of the first wedge deadline.

Wedge entry still waits a full period for a new sample. The two other poll states keep their existing grid. No interface changes.

## src/venimapping_camera/src/acquisition_support/stream_start.cpp

| Line | Function or member | Findings |
|---:|---|---|
| 28 | `not_matched_error` | no finding |
| 37 | `write_note` | no finding |
| 49 | `StreamSession::stopped` | no finding |
| 54 | `StreamSession::failed` | no finding |
| 60 | `StreamSession::run_start_sequence` | r2-20 |
| 67 | `StreamSession::read_synced` | no finding |
| 82 | `StreamSession::finish_start_sequence` | no finding |
| 102 | `StreamSession::correct_profile` | no finding |
| 129 | `StreamSession::check_final_reading` | r2-21 |
| 157 | `StreamSession::wait_for_match` | no finding |
| 175 | `StreamSession::open_admission` | r2-22 |
| 190 | `StreamSession::open_and_start` | no finding |
| 212 | `StreamSession::pass_check` | no finding |
| 218 | `StreamSession::fail_start` | no finding |

### r2-20 · `StreamSession::run_start_sequence`

Line 64 · category reduction · code 0 · comments 0

The and_then callback constructs a SyncedProfile parameter only to move it into another by-value parameter.

1. In the and_then callback, change `SyncedProfile synced` to `SyncedProfile&& synced`.
2. Keep the move into finish_start_sequence.

The temporary expected supplies an rvalue reference and lives through the synchronous call. The receiving function still owns its value. Failure bypasses the callback. No reference escapes or crosses a thread. No interface changes.

### r2-21 · `StreamSession::check_final_reading`

Line 136 · category reduction · code 0 · comments 0

Both local diagnostic declarations repeat the string type that std::format returns.

1. In the format refusal and mismatch branches, use `auto text = std::format(`.
2. Align the continuation lines.
3. Keep both moves into acquisition_error.

Both expressions return an owning std::string. The worker keeps the same error order and write note. Neither branch changes a lifetime boundary or public signature.

### r2-22 · `StreamSession::open_admission`

Line 175 · category reduction · code -2 · comments 0

The helper copies opened_at into a member and returns the same value. Neither caller needs a distinct time sample.

1. Apply with r2-9, r2-10, r2-26 and r2-33.
2. Use `bool StreamSession::open_admission(StartAttempt& attempt, std::uint8_t significant_bits)`.
3. Return false on a failed check.
4. Replace the local opened_at declaration with `admission_opened_at_ = SteadyClock::now();`.
5. Delete `admission_opened_at_ = opened_at;` after the source call.
6. Return true after record_epoch.

The worker still reads frames_admitted before pass_check. It samples time immediately before the source call. No other thread reads the member. A failed check leaves the prior time intact. open_and_start already tests success. The public interface stays intact.

## src/venimapping_camera/src/acquisition_support/stream_recovery.cpp

| Line | Function or member | Findings |
|---:|---|---|
| 22 | `disconnected_state` | r2-23, r2-24 |
| 29 | `connection_up` | r2-25 |
| 36 | `StreamSession::stop_and_confirm` | no finding |
| 47 | `StreamSession::check_no_user` | no finding |
| 59 | `StreamSession::check_silence` | r2-26, r2-25 |
| 85 | `StreamSession::stop_silent_linger` | r2-25, r2-27 |
| 102 | `StreamSession::run_stall_cycle` | no finding |
| 117 | `StreamSession::run_poll` | r2-28, r2-29, r2-30, r2-25 |
| 139 | `StreamSession::poll_wedge` | r2-25 |
| 164 | `StreamSession::run_reconnect` | r2-31 |
| 179 | `StreamSession::keep_driver_restart` | r2-32, r2-33, r2-34 |
| 199 | `StreamSession::run_reconnect_fallback` | r2-35 |
| 211 | `StreamSession::finish_recovery_start` | no finding |
| 235 | `StreamSession::run_reconciliation_stop` | no finding |
| 248 | `StreamSession::recover_from_stream_failure` | no finding |

### r2-23 · `disconnected_state`

Line 21 · category comments · code 0 · comments -1

The comment repeats the two state choices. The shared camera_not_found helper already documents driver -3.

1. Delete the comment starting `false and -3`.
2. Keep the driver-domain check and the comment at kDriverCameraNotFound.

Both clients still distinguish false and driver -3 from other errors. No state, timer or interface changes.

### r2-24 · `disconnected_state`

Line 24 · category reduction · code -1 · comments 0

The two-line conditional tests has_value explicitly where the expected already supplies the same boolean test.

Replace the two-line lost initializer with `const bool lost = connected ? !*connected : camera_not_found(connected.error());`.

The expected tests for a value, including false. Only the error arm calls error(). Both client paths retain the same state and timer selection. No lock or public declaration changes.

### r2-25 · `connection_up`

Line 29 · category reduction · code -4 · comments 0

The helper spells out the standard expected operation for a false result on error.

1. Apply this change before r2-27.
2. Delete connection_up.
3. In check_silence, stop_silent_linger, run_poll and poll_wedge, replace `connection_up(connected)` with `connected.value_or(false)`.
4. Keep each outer negation.

Only a successful true result passes. False and errors still take the other branch. The original expected remains available for outage classification. Wedge signal tracking, gateway calls and public types stay intact.

### r2-26 · `StreamSession::check_silence`

Line 61 · category reduction · code -2 · comments 0

The absent opening time fallback cannot run during streaming. The optional last frame needs only one fallback to the epoch opening time.

1. Apply with r2-9, r2-10, r2-22 and r2-33.
2. Replace the silence_start initialization and last_admitted branch with these lines.

```cpp
  const auto last = frames_.stats().last_admitted;
  const auto silence_start = std::max(admission_opened_at_, last.value_or(admission_opened_at_));
```

Every streaming path has an opening time. An empty or earlier frame time selects it. A later frame wins. The local copies the maximum before temporary destruction. The worker keeps one stats read, clamping and both shutdown checks. No public type changes.

### r2-27 · `StreamSession::stop_silent_linger`

Line 91 · category reduction · code -1 · comments 0

The local connected has one use. Unlike the active-lease path, silent linger never needs the error classification.

1. Apply after r2-25.
2. Replace the connected declaration and the following condition with `if (!gateway_.connection_status().value_or(false)) {`.

The worker makes one call between the same shutdown checks. False and errors still enter idle without stopping. Only true can reach stop_stream_to_idle. The temporary owns no lease or lock. The interface stays intact.

### r2-28 · `StreamSession::run_poll`

Line 119 · category regression · code 0 · comments 0 · regression of r1-32

r1-32 removed a synchronized shutdown check between the poll due test and connection_status. The earlier sample in run_due_work cannot observe a later shutdown.

The worker sees a due poll and pauses before run_poll. Shutdown sets kStopping. On resume the worker can block in connection_status before closing subscriptions.

1. Restore `if (control_->stop_requested() || !poll_at_) {` at run_poll entry.
2. Keep the return, both grid updates and the outer stop check.

ControlBlock reads the stop state under its mutex before grid advancement. It releases that mutex before the gateway call. Normal polls, wedge confirmation and fallback keep their order. No public declaration changes.

The second check observes a shutdown that starts between the outer check and entry to run_poll.

### r2-29 · `StreamSession::run_poll`

Line 122 · category comments · code 0 · comments -1

The comment says a state change resets or replaces the deadline. An outage to unknown transition keeps the active grid.

1. Delete the comment beginning `A state change resets`.
2. Keep the grid rule at next_grid_point and the transition rule at apply_state.

Both advances still skip missed periods. A matching restart still clears the deadline. The shutdown guard and interface stay intact.

### r2-30 · `StreamSession::run_poll`

Line 128 · category dead-code · code -1 · comments -1

The reconnect branch clears stop_confirmed_ a second time. Every non-wedge poll starts in outage or unknown, where apply_state already cleared it.

1. Delete the driver restart comment and `stop_confirmed_ = false;` directly before run_reconnect.
2. Keep the unconditional clear in apply_state for both poll states.

Only the worker changes confirmation. Both poll states clear it on entry. Neither grid advancement nor connection_status sets it. After a corrective stop, any continuing poll path reenters apply_state. Shutdown exits the loop. Wedge polls use another branch. No interface changes.

### r2-31 · `StreamSession::run_reconnect`

Line 166 · category reduction · code 0 · comments 0

The reconnect attempt repeats the null request initializer from StartAttempt.

1. Replace `StartAttempt attempt{.request = nullptr};` with `StartAttempt attempt{};`.
2. Keep the explicit request initializer in run_start_sequence.

All three members have defaults. The null request still selects recovery diagnostics and shutdown-only checks. No lock, callback lifetime or public declaration changes.

### r2-32 · `StreamSession::keep_driver_restart`

Line 186 · category comments · code 0 · comments -1

The match comment describes an early return before any poll change. run_poll and next_grid_point already show how the worker advances that timer.

1. Delete the comment starting `A match failure keeps`.
2. Preserve the early return on match failure.

Failure leaves the poll active and admission closed. The match error still reaches status. No lock or interface changes.

### r2-33 · `StreamSession::keep_driver_restart`

Line 190 · category reduction · code -4 · comments 0

Two adjacent failure guards have the same exit. The local optional opened_at also repeats the worker timestamp for one use.

1. Apply with r2-9, r2-10, r2-22 and r2-26.
2. Replace both early returns for match and opening failure, including the opened_at declaration, with this guard.

```cpp
  if (!wait_for_match(attempt) || !open_admission(attempt, *significant_bits)) {
    return;
  }
```

3. Keep the poll reset after the guard.
4. Use `fallback_at_ = clamped_after(admission_opened_at_, silence_threshold_);`.

Short-circuit evaluation checks the match before opening. Either failure leaves polling intact. Success clears polling and starts fallback from the same pre-open sample. Only the worker accesses that sample. No public type changes.

### r2-34 · `StreamSession::keep_driver_restart`

Line 194 · category comments · code 0 · comments -1

The comment narrates the adjacent poll reset and fallback assignment. The fallback frame check explains when the worker keeps the restart.

1. Delete the line starting `Clear poll during`.
2. Keep poll_at_.reset() directly before fallback scheduling.

A successful opening still suspends the 250 ms poll throughout fallback. The opening time, shutdown order and public interface stay intact.

### r2-35 · `StreamSession::run_reconnect_fallback`

Line 201 · category comments · code 0 · comments 0

The step number adds a design lookup to the reason for checking frames at fallback expiry.

Replace the step 7 comment with `// A frame since the last tick lets the worker keep the driver restart.`

The shorter line keeps the timing reason. The frame check still precedes admission closure and the one fallback start. No public or concurrency rule changes.

The worker must check for a frame between the last tick and fallback expiry.

## src/venimapping_camera/src/acquisition_support/stream_session_helpers.hpp

| Line | Function or member | Findings |
|---:|---|---|
| 23 | `camera_not_found` | no finding |
| 30 | `clamped_after` | r2-36 |
| 42 | `next_grid_point` | r2-37 |

### r2-36 · `clamped_after`

Line 29 · category reduction · code -2 · comments 0

The helper decomposes a duration into Rep and Period only to rebuild the original type as Step.

1. Replace the template, signature, opening brace and local Step alias with this code.
2. Keep the room calculation and return unchanged.

```cpp
template <typename Step>
[[nodiscard]] SteadyClock::time_point clamped_after(SteadyClock::time_point from,
                                                   Step step) noexcept
{
```

By-value deduction keeps milliseconds for linger and clock ticks for silence and fallback. duration_cast still uses the exact input duration type. The strict comparison, absolute deadlines and public API stay intact.

### r2-37 · `next_grid_point`

Line 50 · category reduction · code 0 · comments 0

The parentheses around the quotient add a grouping level without changing precedence.

Use `return due + ((now - due) / period + 1) * period;` after the future-deadline guard.

Subtraction still precedes integer division. The worker increments the period count before multiplication. Exact and missed grid points, clock reads and public types stay intact.

## Deferred findings

None. The audit found no separate defect outside the permitted scope, unresolved design conflict or file near the 500-line ceiling.
