// -----------------------------------------------------------------------------
//  Filename: stream_session.cpp
//
//  Purpose:  Implements the worker loop, request dispatch, lease releases, state
//            transitions, and shutdown steps of StreamSession.
//
//  Copyright (C) 2026 Logan Kaising.  All rights reserved.
// -----------------------------------------------------------------------------

#include "acquisition_support/stream_session.hpp"

#include <algorithm>

#include "acquisition_support/control_block.hpp"
#include "acquisition_support/stream_session_helpers.hpp"

namespace venimapping::camera::detail {

namespace {

constexpr std::chrono::milliseconds kTickPeriod{100};
// Measured frame gaps stay far below 250 ms, so a shorter gap is not silence.
constexpr std::chrono::milliseconds kSilenceFloor{250};
constexpr double kSilencePeriods = 5.0;

[[nodiscard]] SteadyClock::duration silence_threshold(double frame_rate_hz) noexcept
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

[[nodiscard]] bool is_due(const std::optional<SteadyClock::time_point>& deadline) noexcept
{
  return deadline && SteadyClock::now() >= *deadline;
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
      // Drain releases from an abandoned Feed before silence checks run.
      if (!control_->stop_requested()) {
        process_releases();
      }
    }
    if (!control_->stop_requested()) {
      run_due_work();
    }
  }
}

auto StreamSession::next_wake() const noexcept -> TimePoint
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
    next_tick_ = next_grid_point(next_tick_, now, kTickPeriod);
    run_tick(now);
  }
  if (control_->stop_requested()) {
    return;
  }
  if (is_due(linger_until_)) {
    linger_until_.reset();
    frames_.close_admission();
    stop_stream_to_idle();
  }
  if (control_->stop_requested()) {
    return;
  }
  if (is_due(fallback_at_)) {
    run_reconnect_fallback();
  }
  if (control_->stop_requested()) {
    return;
  }
  if (is_due(poll_at_)) {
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

void StreamSession::stop_stream_to_idle()
{
  if (!stop_confirmed_ && !stop_and_confirm()) {
    return;
  }
  set_state(StreamState::kIdle);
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
  switch (detail::check_point(&request, control_->stop_requested())) {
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

  StartResult ready = prepare_stream(request);
  if (!ready) {
    feed.reset();
    fail_request(request, std::move(ready.error()));
    return;
  }
  // The link joins the set before delivery, so an abandoned Feed posts a release it can match.
  leases_.push_back(std::move(link));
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
  if (state_ == StreamState::kWedged) {
    const ControllerStatus status = control_->status();
    return acquisition_support::stream_wedged_error(status.last_error, status.last_reconciliation);
  }
  // Check leases_ without peeking at released(): a later close stops on the next loop.
  if (std::ranges::contains(leases_, request.kind, &LeaseLink::kind)) {
    return busy_error(request.kind);
  }
  return std::nullopt;
}

auto StreamSession::prepare_stream(RequestState& request) -> StartResult
{
  if (state_ != StreamState::kIdle && state_ != StreamState::kFaulted) {
    return {};
  }
  StartResult started = run_start_sequence(&request);
  if (started) {
    // The caller publishes kStreaming and the new lease count together under one lock.
    apply_state(StreamState::kStreaming);
  }
  return started;
}

void StreamSession::fail_request(RequestState& request, StartFailure failure) const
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

void StreamSession::apply_state(StreamState next)
{
  // Re-entering kIdle must refresh the baseline so a failed no-user stop does not repeat.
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
