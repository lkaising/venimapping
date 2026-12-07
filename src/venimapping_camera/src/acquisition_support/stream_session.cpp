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
using acquisition_support::ProfileValue;
using acquisition_support::ReadbackStop;
using SteadyClock = std::chrono::steady_clock;

// The worker wakes at least this often, so the silence and wedge polls have a tick.
constexpr std::chrono::milliseconds kTickPeriod{100};
constexpr std::chrono::milliseconds kMatchPollPeriod{10};
// The publisher is VOLATILE and stream_start does not wait for a matched reader, so a
// start before the match loses the first frames.
constexpr std::chrono::milliseconds kMatchLimit{1000};
// VmbErrorNotFound. The camera is not reachable, so a reconciliation stop cannot reach it.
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
  return std::unexpected(StartFailure{.stopped_by = CheckPoint::kContinue, .error = std::move(error)});
}

// --- Worker loop --------------------------------------------------------------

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
  // Step 1. A request that ran got kFeedClosed at its check point or at its answer. The
  // queue stays open until step 5, and the lifecycle value kStopping refuses new requests.
  control_->fail_pending(feed_closed_error());

  // Step 2. A waiting take returns kFeedClosed at once.
  for (const auto& link : leases_) {
    link->close_subscription();
  }
  leases_.clear();
  publish_leases();

  // Step 3.
  frames_.close_admission();

  // Step 4.
  stop_for_shutdown();

  // Step 5.
  control_->close_and_fail(feed_closed_error());
}

// Shutdown step 4. Shutdown never enters kWedged, because no later request can need the
// wedge rule. With the call in flight at the stop request, shutdown waits for at most
// three gateway calls.
void StreamSession::stop_for_shutdown()
{
  if (stop_confirmed_) {
    return;
  }
  if (state_ == StreamState::kWedged) {
    // One stop, as the confirmation stop of a wedge: it causes no reconciliation stop, and
    // last_error keeps the error that caused the wedge.
    auto confirmed = gateway_.stream_stop();
    if (confirmed) {
      stop_confirmed_ = true;
      control_->record_reconciliation(std::nullopt);
      return;
    }
    control_->record_reconciliation(confirmed.error());
    return;
  }
  auto stopped_stream = gateway_.stream_stop();
  if (stopped_stream) {
    stop_confirmed_ = true;
    return;
  }
  control_->record_last_error(stopped_stream.error());
  if (is_driver_code(stopped_stream.error(), kDriverCameraNotFound)) {
    return;
  }
  auto reconciled = gateway_.stream_stop();
  if (reconciled) {
    stop_confirmed_ = true;
    control_->record_reconciliation(std::nullopt);
    return;
  }
  control_->record_reconciliation(reconciled.error());
}

// --- Requests -----------------------------------------------------------------

void StreamSession::handle_request(const std::shared_ptr<RequestState>& request)
{
  // A release posted after the worker took this request runs its last-release rules first,
  // so a new request never attaches to a stream whose last lease is gone. After a stop
  // request, shutdown step 2 closes each lease instead.
  if (!control_->stop_requested()) {
    process_releases();
  }
  // An expired request gets no subscribe and no gateway call.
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

  // The link joins the lease set only after the stream is ready. A failed or stopped start
  // therefore leaves no lease and no release stop.
  StartResult ready = prepare_stream(request.get());
  if (!ready) {
    // Closes the local subscription. The link is not in the set, so its release does nothing.
    feed.reset();
    fail_request(*request, std::move(ready.error()));
    return;
  }
  // An undelivered Feed posts its release, and the next loop handles it.
  leases_.push_back(std::move(link));
  publish_state_and_leases();
  deliver(*request, std::move(*feed));
}

// A request that ran when the stop came gets kFeedClosed, also when its last gateway call
// failed. The start sequence and the recovery keep that gateway error in last_error.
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
  // handle_request runs process_releases() first, so each link here is live, or its release
  // came after that call. A released link still blocks: its stream stops at the next loop,
  // so a new request must not attach to it.
  const bool busy = std::ranges::any_of(leases_, [&request](const std::shared_ptr<LeaseLink>& link) {
    return link->kind() == request.kind;
  });
  if (busy) {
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
      // Attach. The lease joins the running stream with no gateway call.
      return {};
    case StreamState::kWedged:
      return failed(wedged_error());
    case StreamState::kShutDown:
      return failed(feed_closed_error());
  }
  return failed(feed_closed_error());
}

// --- Start sequence -----------------------------------------------------------

auto StreamSession::run_start_sequence(RequestState* request) -> StartResult
{
  StartAttempt attempt{.request = request};
  auto synced = sync_profile(attempt);
  if (!synced) {
    return std::unexpected(std::move(synced.error()));
  }
  const auto significant_bits = check_final_reading(attempt, *synced);
  if (!significant_bits) {
    return std::unexpected(significant_bits.error());
  }
  if (auto matched = wait_for_match(attempt); !matched) {
    return matched;
  }
  return open_and_start(attempt, *significant_bits);
}

// Steps 1 to 3.
auto StreamSession::sync_profile(StartAttempt& attempt) -> StartStep<SyncedProfile>
{
  const CallCheck check = call_check(attempt);

  // Step 1.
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

  // Step 2. Each corrective write runs on a confirmed stopped stream, because PixelFormat,
  // Width, and TriggerMode are read only while streaming.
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

  // Step 3. The second readback is the final readback.
  synced.reading = std::move(*second);
  synced.differences = acquisition_support::profile_differences(profile_, synced.reading);
  return synced;
}

// Steps 4 and 5. Returns the bit depth of the final PixelFormat.
auto StreamSession::check_final_reading(StartAttempt& attempt, const SyncedProfile& synced)
    -> StartStep<std::uint8_t>
{
  // Step 4. Before the mismatch check, because a start at a refused format wedges the driver.
  const ProfileReading& reading = synced.reading;
  const auto bits = acquisition_support::significant_bits(reading.pixel_format);
  if (!acquisition_support::is_allowed(profile_, reading.pixel_format) || !bits) {
    const std::string text = std::format("PixelFormat {} is not in the allowed formats {}{}",
                                         reading.pixel_format,
                                         acquisition_support::format_list(profile_.allowed_formats),
                                         write_note(synced.writes));
    return fail_start(attempt, acquisition_error(AcquisitionCode::kFormatNotStreamable, text));
  }

  // Step 5.
  if (!synced.differences.empty()) {
    const std::string text = std::format(
        "the final readback differs from the profile: {}{}",
        acquisition_support::describe_differences(synced.differences, profile_, reading),
        write_note(synced.writes));
    return fail_start(attempt, acquisition_error(AcquisitionCode::kProfileMismatch, text));
  }
  return *bits;
}

// Step 6.
auto StreamSession::wait_for_match(StartAttempt& attempt) -> StartResult
{
  const auto give_up = SteadyClock::now() + kMatchLimit;
  while (true) {
    if (!pass_check(attempt)) {
      return stopped(attempt.stopped_by);
    }
    const auto polled_at = SteadyClock::now();
    // A late wake must not poll, because it could see a publisher that came after the limit.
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

// Steps 7 to 9.
auto StreamSession::open_and_start(StartAttempt& attempt, std::uint8_t significant_bits)
    -> StartResult
{
  // Step 7. Admission opens before stream_start, because the first frames arrive before
  // its reply. The bit depth comes from the final readback. The silence rule starts at the
  // call time, because an admitted frame can arrive before the call returns.
  if (!pass_check(attempt)) {
    return stopped(attempt.stopped_by);
  }
  const auto admission_called_at = SteadyClock::now();
  const EpochStart epoch = frames_.open_admission(significant_bits);
  admission_opened_at_ = admission_called_at;
  control_->record_epoch(epoch.epoch);

  // Step 8. A stop here clears each queue, so no frame of the unstarted epoch stays.
  if (!pass_check(attempt)) {
    frames_.close_admission();
    return stopped(attempt.stopped_by);
  }
  // A call that times out can still start the stream.
  stop_confirmed_ = false;
  auto started = gateway_.stream_start();

  // Step 9.
  if (!started) {
    return failed(recover_from_stream_failure(std::move(started.error())));
  }
  // Worker only. The caller publishes the state together with the new lease count, so
  // status() never shows kStreaming with no lease.
  state_ = StreamState::kStreaming;
  return {};
}

bool StreamSession::pass_check(StartAttempt& attempt) const
{
  attempt.stopped_by = check_point(attempt.request);
  return attempt.stopped_by == CheckPoint::kContinue;
}

CallCheck StreamSession::call_check(StartAttempt& attempt) const
{
  return [this, &attempt] { return pass_check(attempt); };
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

// --- Recovery -----------------------------------------------------------------

// One reconciliation stop separates a wedged driver from a transient failure. The driver
// leaves kStarting or kStopping after each failed call, and no service resets that state.
// The lease of the request that caused a start is not in the set yet, so each lease here
// belongs to another user.
Error StreamSession::recover_from_stream_failure(Error first)
{
  frames_.close_admission();
  control_->record_last_error(first);

  if (is_driver_code(first, kDriverCameraNotFound)) {
    // A stop cannot reach an unreachable camera. With a lease, the outage rules apply.
    // With no lease, the state becomes kIdle with no stream call, and the stop stays
    // unconfirmed.
    set_state(has_live_lease() ? StreamState::kOutage : StreamState::kIdle);
    return first;
  }

  auto reconciled = gateway_.stream_stop();
  if (reconciled) {
    stop_confirmed_ = true;
    control_->record_reconciliation(std::nullopt);
    set_state(has_live_lease() ? StreamState::kFaulted : StreamState::kIdle);
    return first;
  }

  control_->record_reconciliation(reconciled.error());
  set_state(StreamState::kWedged);
  return acquisition_support::stream_wedged_error(first, reconciled.error());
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

// --- Leases -------------------------------------------------------------------

void StreamSession::process_releases()
{
  const std::size_t before = leases_.size();
  std::erase_if(leases_, [](const std::shared_ptr<LeaseLink>& link) { return link->released(); });
  if (leases_.size() == before) {
    return;
  }
  publish_leases();
  if (leases_.empty()) {
    run_last_release();
  }
}

// A feed and another lease share one stream, so only the last release stops it.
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
      // The camera may be unreachable, so no stream call runs. The stop stays unconfirmed.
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
      // No request waits for this result. The recovery records both errors and sets the state.
      static_cast<void>(recover_from_stream_failure(std::move(stopped_stream.error())));
      return;
    }
    stop_confirmed_ = true;
  }
  set_state(StreamState::kIdle);
}

bool StreamSession::has_live_lease() const
{
  return std::ranges::any_of(leases_,
                             [](const std::shared_ptr<LeaseLink>& link) { return !link->released(); });
}

Error StreamSession::wedged_error() const
{
  const ControllerStatus reported = control_->reported();
  return acquisition_support::stream_wedged_error(reported.last_error, reported.last_reconciliation);
}

// --- Status -------------------------------------------------------------------

void StreamSession::set_state(StreamState next)
{
  state_ = next;
  control_->set_state(next);
}

void StreamSession::publish_leases()
{
  control_->publish_leases(static_cast<std::uint32_t>(leases_.size()));
}

void StreamSession::publish_state_and_leases()
{
  control_->publish_state_and_leases(state_, static_cast<std::uint32_t>(leases_.size()));
}

}  // namespace venimapping::camera::detail
