// -----------------------------------------------------------------------------
//  Filename: stream_session.cpp
//
//  Purpose:  Implements the worker loop, the requests, the start sequence, the start and
//            stop failure recovery, the lease releases, and the shutdown steps.
//
//  Copyright (C) 2026 Logan Kaising.  All rights reserved.
// -----------------------------------------------------------------------------

#include "acquisition_support/stream_session.hpp"

#include <algorithm>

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
constexpr std::chrono::milliseconds kMatchPollPeriod{10};
// Publisher is VOLATILE; wait for a match before stream_start (design section 8).
constexpr std::chrono::milliseconds kMatchLimit{1000};
// VmbErrorNotFound: camera unreachable.
constexpr std::int32_t kDriverCameraNotFound = -3;

[[nodiscard]] bool is_driver_code(const Error& error, std::int32_t code) noexcept
{
  return error.domain() == ErrorDomain::kDriver && error.code() == code;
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
  const std::string_view feature =
      writes.first_error_feature.empty() ? std::string_view{"a"} : writes.first_error_feature;
  return std::format("; the {} write failed with {}",
                     feature,
                     acquisition_support::describe_error(*writes.first_error));
}

}  // namespace

StreamSession::StreamSession(CameraGateway& gateway,
                             FrameSource& frames,
                             AcquisitionProfile profile,
                             std::shared_ptr<ControlBlock> control)
    : gateway_{gateway}, frames_{frames}, profile_{std::move(profile)}, control_{std::move(control)}
{
}

auto StreamSession::stopped(CheckPoint by) -> std::unexpected<StartFailure>
{
  return std::unexpected(StartFailure{.stopped_by = by, .error = std::nullopt});
}

auto StreamSession::failed(Error error) -> std::unexpected<StartFailure>
{
  return std::unexpected(
      StartFailure{.stopped_by = CheckPoint::kContinue, .error = std::move(error)});
}

void StreamSession::run(const AcquisitionController::WorkerInit& init)
{
  const Expected<void> result = init();
  if (!control_->record_init_result(result)) {
    return;
  }
  serve();
}

void StreamSession::serve()
{
  while (true) {
    const ControlBlock::Wake wake = control_->wait_until(SteadyClock::now() + kTickPeriod);
    if (wake.stop) {
      run_shutdown_steps();
      return;
    }
    if (wake.releases) {
      process_releases();
    }
    if (wake.request) {
      handle_request(wake.request);
    }
  }
}

void StreamSession::run_shutdown_steps()
{
  // Design section 8 shutdown order: close leases before stop_for_shutdown().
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

void StreamSession::handle_request(const std::shared_ptr<RequestState>& request)
{
  // Drain pending releases before state/busy checks unless shutting down.
  if (!control_->stop_requested()) {
    process_releases();
  }
  switch (check_point(request.get())) {
    case CheckPoint::kContinue:
      break;
    case CheckPoint::kExpired:
      return;
    case CheckPoint::kShutdown:
      request->complete(feed_closed_error());
      return;
  }
  if (auto refusal = refuse(*request)) {
    answer(*request, std::move(*refusal));
    return;
  }

  auto subscribed = frames_.subscribe(SubscribeOptions{.capacity = request->capacity});
  if (!subscribed) {
    answer(*request, std::move(subscribed.error()));
    return;
  }
  std::shared_ptr<FrameSubscription> subscription{std::move(*subscribed)};
  auto link = std::make_shared<LeaseLink>(request->kind, control_, subscription);
  std::optional<Feed> feed{Feed{std::move(subscription), link}};

  // Non-speculative lease: insert link only after prepare_stream() succeeds.
  StartResult ready = prepare_stream(request.get());
  if (!ready) {
    feed.reset();
    fail_request(*request, std::move(ready.error()));
    return;
  }
  leases_.push_back(std::move(link));
  control_->publish_state_and_leases(state_, static_cast<std::uint32_t>(leases_.size()));
  deliver(*request, std::move(*feed));
}

// Shutdown supersedes a request error with kFeedClosed (design section 8).
void StreamSession::answer(RequestState& request, Error error)
{
  if (control_->stop_requested()) {
    request.complete(feed_closed_error());
    return;
  }
  request.complete(std::move(error));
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
  if (std::ranges::any_of(leases_, [&request](const auto& link) {
        return link->kind() == request.kind;
      })) {
    return busy_error(request.kind);
  }
  return std::nullopt;
}

auto StreamSession::prepare_stream(RequestState* request) -> StartResult
{
  switch (state_) {
    case StreamState::kIdle:
    case StreamState::kFaulted:
      return run_start_sequence(request);
    case StreamState::kStreaming:
    case StreamState::kOutage:
    case StreamState::kConnectionUnknown:
    case StreamState::kStalled:
      return {};
    case StreamState::kWedged:
      return failed(wedged_error());
    case StreamState::kShutDown:
      return failed(feed_closed_error());
  }
  return failed(feed_closed_error());
}

auto StreamSession::run_start_sequence(RequestState* request) -> StartResult
{
  StartAttempt attempt{.request = request};
  auto synced = sync_profile(attempt);
  if (!synced) {
    return std::unexpected(std::move(synced.error()));
  }
  auto significant_bits = check_final_reading(attempt, *synced);
  if (!significant_bits) {
    return std::unexpected(std::move(significant_bits.error()));
  }
  if (auto matched = wait_for_match(attempt); !matched) {
    return matched;
  }
  return open_and_start(attempt, *significant_bits);
}

auto StreamSession::sync_profile(StartAttempt& attempt) -> StartStep<SyncedProfile>
{
  const CallCheck check = [this, &attempt] { return pass_check(attempt); };

  auto first = acquisition_support::read_profile(gateway_, check);
  if (!first) {
    return readback_failure(attempt, std::move(first.error()));
  }
  SyncedProfile synced;
  synced.reading = std::move(*first);
  synced.differences = acquisition_support::profile_differences(profile_, synced.reading);
  if (synced.differences.empty()) {
    return synced;
  }

  // Confirm stop before writes: PixelFormat, Width, and TriggerMode lock while streaming.
  if (!stop_confirmed_) {
    if (!pass_check(attempt)) {
      return stopped(attempt.stopped_by);
    }
    auto stopped_stream = gateway_.stream_stop();
    if (!stopped_stream) {
      return failed(recover_from_stream_failure(std::move(stopped_stream.error())));
    }
    stop_confirmed_ = true;
  }
  synced.writes =
      acquisition_support::write_corrections(gateway_, profile_, synced.differences, check);
  if (synced.writes.first_error) {
    control_->record_last_error(*synced.writes.first_error);
    attempt.error_recorded = true;
  }
  if (synced.writes.stopped) {
    return stopped(attempt.stopped_by);
  }
  auto second = acquisition_support::read_profile(gateway_, check);
  if (!second) {
    return readback_failure(attempt, std::move(second.error()));
  }

  synced.reading = std::move(*second);
  synced.differences = acquisition_support::profile_differences(profile_, synced.reading);
  return synced;
}

auto StreamSession::check_final_reading(StartAttempt& attempt, const SyncedProfile& synced)
    -> StartStep<std::uint8_t>
{
  // Check format before mismatch: starting at an unsupported format wedges the driver.
  const ProfileReading& reading = synced.reading;
  const auto bits = acquisition_support::significant_bits(reading.pixel_format);
  if (!acquisition_support::is_allowed(profile_, reading.pixel_format) || !bits) {
    const std::string text = std::format("PixelFormat {} is not in the allowed formats {}{}",
                                         reading.pixel_format,
                                         acquisition_support::format_list(profile_.allowed_formats),
                                         write_note(synced.writes));
    return fail_start(attempt, acquisition_error(AcquisitionCode::kFormatNotStreamable, text));
  }

  if (!synced.differences.empty()) {
    const std::string text = std::format(
        "the final readback differs from the profile: {}{}",
        acquisition_support::describe_differences(synced.differences, profile_, reading),
        write_note(synced.writes));
    return fail_start(attempt, acquisition_error(AcquisitionCode::kProfileMismatch, text));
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
    // Do not poll after give_up.
    if (polled_at > give_up) {
      return fail_start(attempt, not_matched_error());
    }
    if (frames_.matched_publishers() > 0) {
      return {};
    }
    if (polled_at >= give_up) {
      return fail_start(attempt, not_matched_error());
    }
    std::this_thread::sleep_until(std::min(polled_at + kMatchPollPeriod, give_up));
  }
}

auto StreamSession::open_and_start(StartAttempt& attempt, std::uint8_t significant_bits)
    -> StartResult
{
  // Open admission before stream_start: first frames arrive before its reply.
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
    return failed(recover_from_stream_failure(std::move(started.error())));
  }
  // Caller publishes kStreaming and the new lease count together under one lock.
  state_ = StreamState::kStreaming;
  return {};
}

bool StreamSession::pass_check(StartAttempt& attempt) const
{
  attempt.stopped_by = check_point(attempt.request);
  return attempt.stopped_by == CheckPoint::kContinue;
}

auto StreamSession::fail_start(StartAttempt& attempt, Error error) -> std::unexpected<StartFailure>
{
  if (!attempt.error_recorded) {
    control_->record_last_error(error);
  }
  return failed(std::move(error));
}

auto StreamSession::readback_failure(StartAttempt& attempt, ReadbackStop stop)
    -> std::unexpected<StartFailure>
{
  if (!stop.error) {
    return stopped(attempt.stopped_by);
  }
  return fail_start(attempt, std::move(*stop.error));
}

// Reconcile once to detect kStarting/kStopping wedge; current request is not in leases_.
Error StreamSession::recover_from_stream_failure(Error first)
{
  frames_.close_admission();
  control_->record_last_error(first);

  if (is_driver_code(first, kDriverCameraNotFound)) {
    // Camera unreachable (-3): skip stop, leave stop unconfirmed.
    set_state(!leases_.empty() ? StreamState::kOutage : StreamState::kIdle);
    return first;
  }

  if (const auto reconciled = run_reconciliation_stop(); !reconciled) {
    set_state(StreamState::kWedged);
    return acquisition_support::stream_wedged_error(first, reconciled.error());
  }
  set_state(!leases_.empty() ? StreamState::kFaulted : StreamState::kIdle);
  return first;
}

CheckPoint StreamSession::check_point(RequestState* request) const
{
  return detail::check_point(request, control_->stop_requested());
}

void StreamSession::deliver(RequestState& request, Feed feed) const
{
  if (control_->stop_requested()) {
    request.complete(feed_closed_error());
    return;
  }
  request.deliver(std::move(feed));
}

void StreamSession::fail_request(RequestState& request, StartFailure failure)
{
  switch (failure.stopped_by) {
    case CheckPoint::kContinue:
      if (failure.error) {
        answer(request, std::move(*failure.error));
      }
      return;
    case CheckPoint::kExpired:
      return;
    case CheckPoint::kShutdown:
      request.complete(feed_closed_error());
      return;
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
    case StreamState::kIdle:
    case StreamState::kStreaming:
    case StreamState::kStalled:
    case StreamState::kFaulted:
      break;
    case StreamState::kOutage:
    case StreamState::kConnectionUnknown:
      // Camera may be unreachable; leave stop unconfirmed.
      frames_.close_admission();
      set_state(StreamState::kIdle);
      return;
    case StreamState::kWedged:
    case StreamState::kShutDown:
      return;
  }

  frames_.close_admission();
  if (!stop_confirmed_) {
    auto stopped_stream = gateway_.stream_stop();
    if (!stopped_stream) {
      static_cast<void>(recover_from_stream_failure(std::move(stopped_stream.error())));
      return;
    }
    stop_confirmed_ = true;
  }
  set_state(StreamState::kIdle);
}

Error StreamSession::wedged_error() const
{
  const ControllerStatus status = control_->status();
  return acquisition_support::stream_wedged_error(status.last_error, status.last_reconciliation);
}

void StreamSession::set_state(StreamState next)
{
  state_ = next;
  control_->set_state(next);
}

void StreamSession::publish_leases()
{
  control_->publish_leases(static_cast<std::uint32_t>(leases_.size()));
}

}  // namespace venimapping::camera::detail
