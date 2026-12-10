// -----------------------------------------------------------------------------
//  Filename: stream_session.cpp
//
//  Purpose:  Implements the worker loop, the requests, the start sequence, the start and
//            stop failure recovery, the lease releases, the timers, silence, outage,
//            reconnect, wedge, linger, and the shutdown steps.
//
//  Copyright (C) 2026 Logan Kaising.  All rights reserved.
// -----------------------------------------------------------------------------

#include "acquisition_support/stream_session.hpp"

#include <algorithm>
#include <utility>

#include "venimapping_camera/types/acquisition_error.hpp"

#include "acquisition_support/control_block.hpp"
#include "acquisition_support/stream_formats.hpp"

namespace venimapping::camera::detail {

namespace {

using acquisition_support::CallCheck;
using acquisition_support::ProfileReading;
using acquisition_support::ReadbackStop;
using SteadyClock = std::chrono::steady_clock;

constexpr std::chrono::milliseconds kTickPeriod{100};
constexpr std::chrono::milliseconds kPollPeriod{250};
constexpr std::chrono::milliseconds kMatchPollPeriod{10};
// Publisher is VOLATILE; wait for a match before stream_start (design section 8).
constexpr std::chrono::milliseconds kMatchLimit{1000};
// Measured frame gaps stay far below 250 ms, so a shorter gap is not silence.
constexpr std::chrono::milliseconds kSilenceFloor{250};
constexpr double kSilencePeriods = 5.0;
// VmbErrorNotFound: camera unreachable.
constexpr std::int32_t kDriverCameraNotFound = -3;

[[nodiscard]] bool camera_not_found(const Error& error) noexcept
{
  return error.domain() == ErrorDomain::kDriver && error.code() == kDriverCameraNotFound;
}

// false and -3 are a known outage. Another error leaves the connection unknown.
[[nodiscard]] bool connection_lost(const Expected<bool>& connected) noexcept
{
  return connected.has_value() ? !*connected : camera_not_found(connected.error());
}

[[nodiscard]] bool connection_up(const Expected<bool>& connected) noexcept
{
  return connected.has_value() && *connected;
}

[[nodiscard]] SteadyClock::duration silence_threshold(double frame_rate_hz)
{
  // A very small positive rate makes five periods longer than a steady duration can hold.
  const std::chrono::duration<double> five_periods{kSilencePeriods / frame_rate_hz};
  const std::chrono::duration<double> longest{SteadyClock::duration::max()};
  if (five_periods >= longest) {
    return SteadyClock::duration::max();
  }
  return std::max<SteadyClock::duration>(
      kSilenceFloor, std::chrono::duration_cast<SteadyClock::duration>(five_periods));
}

// Saturates at time_point::max(), so a huge linger or threshold cannot overflow.
template <typename Rep, typename Period>
[[nodiscard]] SteadyClock::time_point clamped_after(SteadyClock::time_point from,
                                                   std::chrono::duration<Rep, Period> step)
{
  using Step = std::chrono::duration<Rep, Period>;
  const auto room = std::chrono::duration_cast<Step>(SteadyClock::time_point::max() - from);
  return step > room ? SteadyClock::time_point::max() : from + step;
}

// Keeps the poll on its 250 ms grid, so a slow reply does not stretch the period. A missed
// period is skipped, so no burst of polls follows a slow call.
[[nodiscard]] SteadyClock::time_point on_poll_grid(SteadyClock::time_point due,
                                                   SteadyClock::time_point now)
{
  if (due > now) {
    return due;
  }
  return due + (((now - due) / kPollPeriod) + 1) * kPollPeriod;
}

[[nodiscard]] Error not_matched_error()
{
  return acquisition_error(
      AcquisitionCode::kSubscriptionNotMatched,
      std::format("no matched image publisher after {} ms; check that the driver runs under "
                  "the same namespace",
                  kMatchLimit.count()));
}

[[nodiscard]] std::string write_note(const acquisition_support::WriteReport& writes)
{
  if (!writes.first_error) {
    return {};
  }
  return std::format("; the {} write failed with {}",
                     writes.first_error_feature,
                     acquisition_support::describe_error(*writes.first_error));
}

}  // namespace

StreamSession::StreamSession(CameraGateway& gateway,
                             FrameSource& frames,
                             AcquisitionProfile profile,
                             std::chrono::milliseconds linger,
                             std::shared_ptr<ControlBlock> control)
    : gateway_{gateway},
      frames_{frames},
      profile_{std::move(profile)},
      linger_{linger},
      silence_threshold_{silence_threshold(profile_.frame_rate_hz)},
      control_{std::move(control)}
{
}

auto StreamSession::stopped(CheckPoint by) -> std::unexpected<StartFailure>
{
  return std::unexpected(StartFailure{.stopped_by = by, .error = std::nullopt});
}

auto StreamSession::failed(Error error, FailureStage stage) -> std::unexpected<StartFailure>
{
  return std::unexpected(StartFailure{.error = std::move(error), .stage = stage});
}

void StreamSession::run(const AcquisitionController::WorkerInit& init)
{
  const Expected<void> initialized = init();
  if (initialized) {
    // start() returns after the record, so a frame injected after start() rises above this.
    idle_frames_baseline_ = frames_.stats().frames_received;
  }
  if (control_->record_init_result(initialized)) {
    serve();
  }
}

void StreamSession::serve()
{
  next_tick_ = SteadyClock::now() + kTickPeriod;
  while (true) {
    const ControlBlock::Wake wake = control_->wait_until(next_wake());
    if (wake.stop) {
      run_shutdown_steps();
      return;
    }
    if (wake.releases) {
      process_releases();
    }
    if (wake.request) {
      handle_request(*wake.request);
      // An abandoned Feed posts its release inside handle_request. A silence check before
      // this drain would treat the unstarted lease as a silent stream.
      if (!control_->stop_requested()) {
        process_releases();
      }
    }
    if (!control_->stop_requested()) {
      run_due_work();
    }
  }
}

auto StreamSession::next_wake() const -> TimePoint
{
  TimePoint earliest = next_tick_;
  for (const auto& timer : {poll_at_, linger_until_, fallback_at_}) {
    if (timer) {
      earliest = std::min(earliest, *timer);
    }
  }
  return earliest;
}

void StreamSession::run_due_work()
{
  const TimePoint now = SteadyClock::now();
  if (now >= next_tick_) {
    // Skip missed ticks after a slow gateway call, so no burst of ticks follows it.
    next_tick_ += ((now - next_tick_) / kTickPeriod + 1) * kTickPeriod;
    run_tick(now);
  }
  if (control_->stop_requested()) {
    return;
  }
  if (linger_until_ && SteadyClock::now() >= *linger_until_) {
    linger_until_.reset();
    if (state_ == StreamState::kStreaming && leases_.empty()) {
      frames_.close_admission();
      stop_stream_to_idle();
    }
  }
  if (control_->stop_requested()) {
    return;
  }
  if (fallback_at_ && SteadyClock::now() >= *fallback_at_) {
    run_reconnect_fallback();
  }
  if (control_->stop_requested()) {
    return;
  }
  if (poll_at_ && SteadyClock::now() >= *poll_at_) {
    run_poll();
  }
}

void StreamSession::run_tick(TimePoint now)
{
  switch (state_) {
    case StreamState::kIdle:
      check_no_user();
      return;
    case StreamState::kStreaming:
      check_silence(now);
      return;
    case StreamState::kStalled:
      // Admission stays open after the cycle, so a late frame still ends the stall.
      if (frame_since_open()) {
        set_state(StreamState::kStreaming);
      }
      return;
    case StreamState::kOutage:
    case StreamState::kConnectionUnknown:
      // Reconnect step 7: a fallback deadline means admission is open for the driver restart.
      if (fallback_at_ && frame_since_open()) {
        set_state(StreamState::kStreaming);
      }
      return;
    case StreamState::kFaulted:
    case StreamState::kWedged:
    case StreamState::kShutDown:
      return;
  }
}

void StreamSession::check_no_user()
{
  // A driver reconnect can restart a stream that no lease asked for.
  if (!leases_.empty() || frames_.stats().frames_received <= idle_frames_baseline_) {
    return;
  }
  stop_confirmed_ = false;
  if (control_->stop_requested()) {
    return;
  }
  auto stopped_stream = gateway_.stream_stop();
  if (!stopped_stream) {
    static_cast<void>(recover_from_stream_failure(std::move(stopped_stream.error())));
    return;
  }
  confirm_stop();
}

void StreamSession::check_silence(TimePoint now)
{
  TimePoint silence_start = admission_opened_at_.value_or(now);
  if (const auto last_admitted = frames_.stats().last_admitted) {
    silence_start = std::max(silence_start, *last_admitted);
  }
  if (now < clamped_after(silence_start, silence_threshold_)) {
    return;
  }
  frames_.close_admission();
  if (leases_.empty()) {
    stop_silent_linger();
    return;
  }
  if (control_->stop_requested()) {
    return;
  }
  const Expected<bool> connected = gateway_.connection_status();
  if (connection_up(connected)) {
    set_state(StreamState::kStalled);
    run_stall_cycle();
    return;
  }
  set_state(connection_lost(connected) ? StreamState::kOutage : StreamState::kConnectionUnknown);
}

void StreamSession::stop_silent_linger()
{
  linger_until_.reset();
  if (control_->stop_requested()) {
    return;
  }
  const Expected<bool> connected = gateway_.connection_status();
  if (!connection_up(connected)) {
    // The camera may be unreachable. The no-user check catches a later driver restart.
    set_state(StreamState::kIdle);
    return;
  }
  if (control_->stop_requested()) {
    return;
  }
  stop_stream_to_idle();
}

void StreamSession::stop_stream_to_idle()
{
  if (!stop_confirmed_) {
    auto stopped_stream = gateway_.stream_stop();
    if (!stopped_stream) {
      static_cast<void>(recover_from_stream_failure(std::move(stopped_stream.error())));
      return;
    }
    confirm_stop();
  }
  set_state(StreamState::kIdle);
}

void StreamSession::run_stall_cycle()
{
  // Admission closed before connection_status, so the stop cannot leave stale frames.
  if (control_->stop_requested()) {
    return;
  }
  auto stopped_stream = gateway_.stream_stop();
  if (!stopped_stream) {
    static_cast<void>(recover_from_stream_failure(std::move(stopped_stream.error())));
    return;
  }
  confirm_stop();
  const StartResult started = run_start_sequence(nullptr);
  if (!started) {
    finish_recovery_start(started, false);
    return;
  }
  // One cycle only: silence checks do not run in kStalled, so continued silence calls nothing.
  if (frame_since_open()) {
    set_state(StreamState::kStreaming);
  }
}

bool StreamSession::frame_since_open() const
{
  return frames_.stats().frames_admitted > admitted_at_open_;
}

void StreamSession::confirm_stop()
{
  stop_confirmed_ = true;
  // Frames from before the stop must not look like a stream with no user.
  if (state_ == StreamState::kIdle) {
    idle_frames_baseline_ = frames_.stats().frames_received;
  }
}

void StreamSession::run_poll()
{
  if (state_ != StreamState::kOutage && state_ != StreamState::kConnectionUnknown &&
      state_ != StreamState::kWedged) {
    poll_at_.reset();
    return;
  }
  if (control_->stop_requested() || !poll_at_) {
    return;
  }
  // A state change resets or replaces this deadline. Otherwise the poll stays on its grid.
  poll_at_ = on_poll_grid(*poll_at_, SteadyClock::now());
  const Expected<bool> connected = gateway_.connection_status();
  if (state_ == StreamState::kWedged) {
    poll_wedge(connected);
  } else if (connection_up(connected)) {
    // The driver can restart the stream after a reconnect.
    stop_confirmed_ = false;
    run_reconnect();
  } else {
    set_state(connection_lost(connected) ? StreamState::kOutage
                                         : StreamState::kConnectionUnknown);
  }
  if (poll_at_) {
    poll_at_ = on_poll_grid(*poll_at_, SteadyClock::now());
  }
}

void StreamSession::poll_wedge(const Expected<bool>& connected)
{
  if (!connection_up(connected)) {
    wedge_saw_not_true_ = true;
    return;
  }
  if (!std::exchange(wedge_saw_not_true_, false)) {
    return;
  }
  if (control_->stop_requested()) {
    return;
  }
  // The confirmation stop is not a failure recovery: no reconciliation, no outage, and
  // last_error keeps the error that caused the wedge.
  auto confirmed = gateway_.stream_stop();
  if (!confirmed) {
    control_->record_reconciliation(std::move(confirmed.error()));
    return;
  }
  confirm_stop();
  control_->record_reconciliation(std::nullopt);
  if (leases_.empty()) {
    set_state(StreamState::kIdle);
    return;
  }
  // The kFaulted row matches a cleared wedge with leases: a confirmed stop, closed admission,
  // and a start sequence to run. So status() stops showing kWedged before admission opens.
  set_state(StreamState::kFaulted);
  finish_recovery_start(run_start_sequence(nullptr), false);
}

void StreamSession::run_reconnect()
{
  // Reconnect step 2: one readback with admission closed.
  StartAttempt attempt{.request = nullptr};
  auto first = read_synced(attempt);
  if (!first) {
    const StartFailure& failure = first.error();
    if (failure.error) {
      enter_poll_state(*failure.error);
    }
    return;
  }
  if (first->differences.empty()) {
    keep_driver_restart(attempt, *first);
    return;
  }
  // Reconnect step 5: the confirmed stop in the start sequence comes before any write. The
  // worker is serial, so the armed poll cannot run during the sequence. The result state
  // then resets the poll or keeps it.
  finish_recovery_start(finish_start_sequence(attempt, std::move(*first)), true);
}

void StreamSession::keep_driver_restart(StartAttempt& attempt, const SyncedProfile& synced)
{
  // Reconnect step 4.
  const auto significant_bits = check_final_reading(attempt, synced);
  if (!significant_bits) {
    finish_recovery_start(std::unexpected(significant_bits.error()), true);
    return;
  }
  // A match failure keeps the poll state, and run_poll keeps the poll deadline.
  if (const auto matched = wait_for_match(attempt); !matched) {
    return;
  }
  // The count read comes before the check point, so no call separates the check point from
  // open_admission.
  admitted_at_open_ = frames_.stats().frames_admitted;
  if (!pass_check(attempt)) {
    return;
  }
  const TimePoint opened_at = SteadyClock::now();
  const EpochStart epoch = frames_.open_admission(*significant_bits);
  admission_opened_at_ = opened_at;
  control_->record_epoch(epoch.epoch);
  // Step 6 replaces the poll while the worker waits for the first frame of the restart.
  poll_at_.reset();
  fallback_at_ = clamped_after(opened_at, silence_threshold_);
}

void StreamSession::run_reconnect_fallback()
{
  // Step 7 comes first, so a frame that arrived since the last tick keeps the restart.
  if (frame_since_open()) {
    set_state(StreamState::kStreaming);
    return;
  }
  fallback_at_.reset();
  frames_.close_admission();
  finish_recovery_start(run_start_sequence(nullptr), true);
}

void StreamSession::finish_recovery_start(const StartResult& result, bool reconnect)
{
  if (result) {
    // Step 8 of the reconnect: silence runs again from the new open_admission time.
    set_state(StreamState::kStreaming);
    return;
  }
  const StartFailure& failure = result.error();
  switch (failure.stage) {
    case FailureStage::kNone:
    case FailureStage::kRecovered:
      return;
    case FailureStage::kReadback:
      if (reconnect && failure.error) {
        enter_poll_state(*failure.error);
        return;
      }
      set_state(StreamState::kFaulted);
      return;
    case FailureStage::kChecks:
      set_state(StreamState::kFaulted);
      return;
  }
}

void StreamSession::enter_poll_state(const Error& error)
{
  control_->record_last_error(error);
  set_state(camera_not_found(error) ? StreamState::kOutage : StreamState::kConnectionUnknown);
}

void StreamSession::schedule_poll()
{
  poll_at_ = SteadyClock::now() + kPollPeriod;
}

void StreamSession::run_shutdown_steps()
{
  control_->fail_pending(feed_closed_error());

  for (const auto& link : leases_) {
    link->close_subscription();
  }
  leases_.clear();
  publish_leases();

  frames_.close_admission();
  stop_for_shutdown();
  control_->close_and_fail(feed_closed_error());
}

std::optional<Error> StreamSession::run_reconciliation_stop()
{
  auto stopped = gateway_.stream_stop();
  if (stopped) {
    confirm_stop();
    control_->record_reconciliation(std::nullopt);
    return std::nullopt;
  }
  control_->record_reconciliation(stopped.error());
  return std::move(stopped).error();
}

void StreamSession::stop_for_shutdown()
{
  if (stop_confirmed_) {
    return;
  }
  if (state_ == StreamState::kWedged) {
    // kWedged runs one confirmation stop and preserves last_error.
    run_reconciliation_stop();
    return;
  }
  const auto stopped_stream = gateway_.stream_stop();
  if (stopped_stream) {
    confirm_stop();
    return;
  }
  control_->record_last_error(stopped_stream.error());
  if (!camera_not_found(stopped_stream.error())) {
    run_reconciliation_stop();
  }
}

void StreamSession::handle_request(RequestState& request)
{
  // Drain pending releases before state/busy checks unless shutting down.
  if (!control_->stop_requested()) {
    process_releases();
  }
  switch (check_point(&request)) {
    case CheckPoint::kContinue:
      break;
    case CheckPoint::kExpired:
      return;
    case CheckPoint::kShutdown:
      request.complete(feed_closed_error());
      return;
  }
  if (auto refusal = refuse(request)) {
    answer(request, std::unexpected(std::move(*refusal)));
    return;
  }

  if (request.kind == LeaseKind::kGetImage) {
    // A callback can take its sequence before this read and push after the queue link.
    request.record_cutoff(frames_.stats().frames_received);
  }
  auto subscribed = frames_.subscribe(SubscribeOptions{.capacity = request.capacity});
  if (!subscribed) {
    answer(request, std::unexpected(std::move(subscribed.error())));
    return;
  }
  std::shared_ptr<FrameSubscription> subscription{std::move(*subscribed)};
  auto link = std::make_shared<LeaseLink>(request.kind, control_, subscription);
  std::optional<Feed> feed{Feed{std::move(subscription), link}};

  StartResult ready = prepare_stream(&request);
  if (!ready) {
    feed.reset();
    fail_request(request, std::move(ready.error()));
    return;
  }
  // The link joins the set before delivery, so an abandoned Feed posts a release it can match.
  leases_.push_back(std::move(link));
  // A new lease during a linger keeps the running stream.
  linger_until_.reset();
  control_->publish_state_and_leases(state_, static_cast<std::uint32_t>(leases_.size()));
  answer(request, std::move(*feed));
}

// An undelivered Feed in value is destroyed on return, outside RequestState::mutex.
void StreamSession::answer(RequestState& request, Expected<Feed> value) const
{
  if (control_->stop_requested()) {
    request.complete(feed_closed_error());
    return;
  }
  request.deliver(std::move(value));
}

std::optional<Error> StreamSession::refuse(const RequestState& request) const
{
  switch (state_) {
    case StreamState::kWedged:
      return wedged_error();
    case StreamState::kShutDown:
      return feed_closed_error();
    case StreamState::kIdle:
    case StreamState::kStreaming:
    case StreamState::kOutage:
    case StreamState::kConnectionUnknown:
    case StreamState::kStalled:
    case StreamState::kFaulted:
      break;
  }
  // Check leases_ without peeking at released(): a later close stops on the next loop.
  if (std::ranges::contains(leases_, request.kind, &LeaseLink::kind)) {
    return busy_error(request.kind);
  }
  return std::nullopt;
}

auto StreamSession::prepare_stream(RequestState* request) -> StartResult
{
  if (state_ != StreamState::kIdle && state_ != StreamState::kFaulted) {
    return {};
  }
  StartResult started = run_start_sequence(request);
  if (started) {
    // The caller publishes kStreaming and the new lease count together under one lock.
    apply_state(StreamState::kStreaming);
  }
  return started;
}

auto StreamSession::run_start_sequence(RequestState* request) -> StartResult
{
  StartAttempt attempt{.request = request};
  auto first = read_synced(attempt);
  if (!first) {
    return std::unexpected(std::move(first.error()));
  }
  return finish_start_sequence(attempt, std::move(*first));
}

auto StreamSession::read_synced(StartAttempt& attempt) -> StartStep<SyncedProfile>
{
  const CallCheck check = [this, &attempt] { return pass_check(attempt); };
  auto reading = acquisition_support::read_profile(gateway_, check);
  if (!reading) {
    return readback_failure(attempt, std::move(reading.error()));
  }
  SyncedProfile synced;
  synced.reading = std::move(*reading);
  synced.differences = acquisition_support::profile_differences(profile_, synced.reading);
  return synced;
}

auto StreamSession::finish_start_sequence(StartAttempt& attempt, SyncedProfile synced)
    -> StartResult
{
  if (!synced.differences.empty()) {
    auto corrected = correct_profile(attempt, synced);
    if (!corrected) {
      return std::unexpected(std::move(corrected.error()));
    }
    synced = std::move(*corrected);
  }
  auto significant_bits = check_final_reading(attempt, synced);
  if (!significant_bits) {
    return std::unexpected(std::move(significant_bits.error()));
  }
  if (auto matched = wait_for_match(attempt); !matched) {
    return matched;
  }
  return open_and_start(attempt, *significant_bits);
}

auto StreamSession::correct_profile(StartAttempt& attempt, const SyncedProfile& first)
    -> StartStep<SyncedProfile>
{
  // Confirm stop before writes: PixelFormat, Width, and TriggerMode lock while streaming.
  if (!stop_confirmed_) {
    if (!pass_check(attempt)) {
      return stopped(attempt.stopped_by);
    }
    auto stopped_stream = gateway_.stream_stop();
    if (!stopped_stream) {
      return failed(recover_from_stream_failure(std::move(stopped_stream.error())),
                    FailureStage::kRecovered);
    }
    confirm_stop();
  }
  const CallCheck check = [this, &attempt] { return pass_check(attempt); };
  attempt.writes =
      acquisition_support::write_corrections(gateway_, profile_, first.differences, check);
  if (attempt.writes.first_error) {
    control_->record_last_error(*attempt.writes.first_error);
  }
  if (attempt.writes.stopped) {
    return stopped(attempt.stopped_by);
  }
  return read_synced(attempt);
}

auto StreamSession::check_final_reading(StartAttempt& attempt, const SyncedProfile& synced)
    -> StartStep<std::uint8_t>
{
  // Check format before mismatch: starting at an unsupported format wedges the driver.
  const ProfileReading& reading = synced.reading;
  const auto bits = acquisition_support::significant_bits(reading.pixel_format);
  if (!std::ranges::contains(profile_.allowed_formats, reading.pixel_format) || !bits) {
    const std::string text = std::format("PixelFormat {} is not in the allowed formats {}{}",
                                         reading.pixel_format,
                                         acquisition_support::format_list(profile_.allowed_formats),
                                         write_note(attempt.writes));
    return fail_start(attempt,
                      acquisition_error(AcquisitionCode::kFormatNotStreamable, text),
                      FailureStage::kChecks);
  }

  if (!synced.differences.empty()) {
    const std::string text = std::format(
        "the final readback differs from the profile: {}{}",
        acquisition_support::describe_differences(synced.differences, profile_, reading),
        write_note(attempt.writes));
    return fail_start(attempt,
                      acquisition_error(AcquisitionCode::kProfileMismatch, text),
                      FailureStage::kChecks);
  }
  return *bits;
}

auto StreamSession::wait_for_match(StartAttempt& attempt) -> StartResult
{
  const auto give_up = SteadyClock::now() + kMatchLimit;
  while (true) {
    if (!pass_check(attempt)) {
      return stopped(attempt.stopped_by);
    }
    const auto polled_at = SteadyClock::now();
    if (polled_at <= give_up && frames_.matched_publishers() > 0) {
      return {};
    }
    if (polled_at >= give_up) {
      return fail_start(attempt, not_matched_error(), FailureStage::kChecks);
    }
    std::this_thread::sleep_until(std::min(polled_at + kMatchPollPeriod, give_up));
  }
}

auto StreamSession::open_and_start(StartAttempt& attempt, std::uint8_t significant_bits)
    -> StartResult
{
  // Open admission before stream_start: first frames arrive before its reply. The count read
  // comes before the check point, so no call separates the check point from open_admission.
  admitted_at_open_ = frames_.stats().frames_admitted;
  if (!pass_check(attempt)) {
    return stopped(attempt.stopped_by);
  }
  const auto admission_called_at = SteadyClock::now();
  const EpochStart epoch = frames_.open_admission(significant_bits);
  admission_opened_at_ = admission_called_at;
  control_->record_epoch(epoch.epoch);

  if (!pass_check(attempt)) {
    frames_.close_admission();
    return stopped(attempt.stopped_by);
  }
  // A call that times out can still start the stream.
  stop_confirmed_ = false;
  auto started = gateway_.stream_start();
  if (!started) {
    return failed(recover_from_stream_failure(std::move(started.error())),
                  FailureStage::kRecovered);
  }
  return {};
}

bool StreamSession::pass_check(StartAttempt& attempt) const
{
  attempt.stopped_by = check_point(attempt.request);
  return attempt.stopped_by == CheckPoint::kContinue;
}

auto StreamSession::fail_start(StartAttempt& attempt, Error error, FailureStage stage)
    -> std::unexpected<StartFailure>
{
  // A request gets this error, and status() keeps the write error. A recovery has no caller,
  // so its terminal error, which names the write error, goes to status().
  if (!attempt.writes.first_error || attempt.request == nullptr) {
    control_->record_last_error(error);
  }
  return failed(std::move(error), stage);
}

auto StreamSession::readback_failure(StartAttempt& attempt, ReadbackStop stop)
    -> std::unexpected<StartFailure>
{
  if (!stop.error) {
    return stopped(attempt.stopped_by);
  }
  return fail_start(attempt, std::move(*stop.error), FailureStage::kReadback);
}

// Reconcile once to detect kStarting/kStopping wedge; current request is not in leases_.
Error StreamSession::recover_from_stream_failure(Error first)
{
  frames_.close_admission();
  control_->record_last_error(first);

  if (camera_not_found(first)) {
    // Camera unreachable (-3): skip stop, leave stop unconfirmed.
    set_state(!leases_.empty() ? StreamState::kOutage : StreamState::kIdle);
    return first;
  }
  if (control_->stop_requested()) {
    // Shutdown step 4 makes the stop and its reconciliation after step 2 closes each
    // subscription, so no consumer waits through one more gateway call.
    return first;
  }

  if (const auto stop_error = run_reconciliation_stop()) {
    set_state(StreamState::kWedged);
    return acquisition_support::stream_wedged_error(first, stop_error);
  }
  set_state(!leases_.empty() ? StreamState::kFaulted : StreamState::kIdle);
  return first;
}

CheckPoint StreamSession::check_point(RequestState* request) const
{
  return detail::check_point(request, control_->stop_requested());
}

void StreamSession::fail_request(RequestState& request, StartFailure failure)
{
  if (failure.error) {
    answer(request, std::unexpected(std::move(*failure.error)));
  } else if (failure.stopped_by == CheckPoint::kShutdown) {
    request.complete(feed_closed_error());
  }
}

void StreamSession::process_releases()
{
  if (std::erase_if(leases_, [](const auto& link) { return link->released(); }) == 0U) {
    return;
  }
  publish_leases();
  if (leases_.empty()) {
    run_last_release();
  }
}

void StreamSession::run_last_release()
{
  switch (state_) {
    case StreamState::kStreaming:
      if (linger_ > std::chrono::milliseconds::zero()) {
        // Stream and admission stay open, so a get image soon after stays warm.
        linger_until_ = clamped_after(SteadyClock::now(), linger_);
        return;
      }
      break;
    case StreamState::kIdle:
    case StreamState::kStalled:
    case StreamState::kFaulted:
      break;
    case StreamState::kOutage:
    case StreamState::kConnectionUnknown:
      // Camera may be unreachable; leave stop unconfirmed. Entry to kIdle ends the poll.
      frames_.close_admission();
      set_state(StreamState::kIdle);
      return;
    case StreamState::kWedged:
    case StreamState::kShutDown:
      return;
  }

  frames_.close_admission();
  stop_stream_to_idle();
}

Error StreamSession::wedged_error() const
{
  const ControllerStatus status = control_->status();
  return acquisition_support::stream_wedged_error(status.last_error, status.last_reconciliation);
}

void StreamSession::apply_state(StreamState next)
{
  // No early return for next == state_: a kIdle re-entry must refresh the baseline, or a
  // failed no-user stop repeats on every tick.
  state_ = next;
  switch (next) {
    case StreamState::kIdle:
      idle_frames_baseline_ = frames_.stats().frames_received;
      poll_at_.reset();
      linger_until_.reset();
      fallback_at_.reset();
      return;
    case StreamState::kStreaming:
      poll_at_.reset();
      fallback_at_.reset();
      return;
    case StreamState::kOutage:
    case StreamState::kConnectionUnknown:
      // The driver stream is unknown here. A last release then leaves the stop unconfirmed,
      // so shutdown still stops a stream that a reconnect restarted.
      stop_confirmed_ = false;
      linger_until_.reset();
      fallback_at_.reset();
      // A poll result that keeps a poll state keeps the 250 ms grid of run_poll.
      if (!poll_at_) {
        schedule_poll();
      }
      return;
    case StreamState::kWedged:
      // The first poll waits 250 ms, so the poll that follows the wedge is a fresh sample.
      linger_until_.reset();
      fallback_at_.reset();
      wedge_saw_not_true_ = false;
      schedule_poll();
      return;
    case StreamState::kStalled:
    case StreamState::kFaulted:
    case StreamState::kShutDown:
      poll_at_.reset();
      linger_until_.reset();
      fallback_at_.reset();
      return;
  }
}

void StreamSession::set_state(StreamState next)
{
  apply_state(next);
  control_->set_state(next);
}

void StreamSession::publish_leases()
{
  control_->publish_leases(static_cast<std::uint32_t>(leases_.size()));
}

}  // namespace venimapping::camera::detail
