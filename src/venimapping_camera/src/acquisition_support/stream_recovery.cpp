// -----------------------------------------------------------------------------
//  Filename: stream_recovery.cpp
//
//  Purpose:  Implements the StreamSession silence, stall, outage poll, reconnect,
//            wedge confirmation, no-user stop, and reconciliation recovery paths.
//
//  Copyright (C) 2026 Logan Kaising.  All rights reserved.
// -----------------------------------------------------------------------------

#include "acquisition_support/stream_session.hpp"

#include <utility>

#include "acquisition_support/control_block.hpp"
#include "acquisition_support/stream_session_helpers.hpp"

namespace venimapping::camera::detail {

namespace {

constexpr std::chrono::milliseconds kPollPeriod{250};

// false and -3 are a known outage. Another error leaves the connection unknown.
[[nodiscard]] bool connection_lost(const Expected<bool>& connected) noexcept
{
  return connected.has_value() ? !*connected : camera_not_found(connected.error());
}

[[nodiscard]] bool connection_up(const Expected<bool>& connected) noexcept
{
  return connected.has_value() && *connected;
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

}  // namespace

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

}  // namespace venimapping::camera::detail
