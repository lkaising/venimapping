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

// false and -3 are a known outage. Another error leaves the connection unknown.
[[nodiscard]] StreamState disconnected_state(const Expected<bool>& connected) noexcept
{
  const bool lost =
      connected.has_value() ? !*connected : camera_not_found(connected.error());
  return lost ? StreamState::kOutage : StreamState::kConnectionUnknown;
}

[[nodiscard]] bool connection_up(const Expected<bool>& connected) noexcept
{
  return connected.has_value() && *connected;
}

}  // namespace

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

void StreamSession::check_no_user()
{
  if (frames_.stats().frames_received <= idle_frames_baseline_) {
    return;
  }
  stop_confirmed_ = false;
  if (control_->stop_requested()) {
    return;
  }
  stop_and_confirm();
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
  set_state(disconnected_state(connected));
}

void StreamSession::stop_silent_linger()
{
  linger_until_.reset();
  if (control_->stop_requested()) {
    return;
  }
  const Expected<bool> connected = gateway_.connection_status();
  if (!connection_up(connected)) {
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
  if (control_->stop_requested() || !stop_and_confirm()) {
    return;
  }
  const StartResult started = run_start_sequence(nullptr);
  if (!started) {
    finish_recovery_start(started, false);
    return;
  }
  if (frame_since_open()) {
    set_state(StreamState::kStreaming);
  }
}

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
  // Confirmation stop: no failure recovery or outage; preserve last_error.
  if (run_reconciliation_stop()) {
    return;
  }
  if (leases_.empty()) {
    set_state(StreamState::kIdle);
    return;
  }
  // Publish kFaulted before start so status() clears kWedged before admission opens.
  set_state(StreamState::kFaulted);
  finish_recovery_start(run_start_sequence(nullptr), false);
}

void StreamSession::run_reconnect()
{
  StartAttempt attempt{.request = nullptr};
  auto first = read_synced(attempt);
  if (!first) {
    finish_recovery_start(std::unexpected(std::move(first).error()), true);
    return;
  }
  if (first->differences.empty()) {
    keep_driver_restart(attempt, *first);
    return;
  }
  finish_recovery_start(finish_start_sequence(attempt, std::move(*first)), true);
}

void StreamSession::keep_driver_restart(StartAttempt& attempt, const SyncedProfile& synced)
{
  const auto significant_bits = check_final_reading(attempt, synced);
  if (!significant_bits) {
    finish_recovery_start(std::unexpected(significant_bits.error()), true);
    return;
  }
  // A match failure keeps the poll state, and run_poll keeps the poll deadline.
  if (!wait_for_match(attempt)) {
    return;
  }
  const auto opened_at = open_admission(attempt, *significant_bits);
  if (!opened_at) {
    return;
  }
  // Clear poll during the fallback window waiting for the first restart frame.
  poll_at_.reset();
  fallback_at_ = clamped_after(*opened_at, silence_threshold_);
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
        set_state(camera_not_found(*failure.error) ? StreamState::kOutage
                                                   : StreamState::kConnectionUnknown);
        return;
      }
      [[fallthrough]];
    case FailureStage::kChecks:
      set_state(StreamState::kFaulted);
      return;
  }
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
    set_state(leases_.empty() ? StreamState::kIdle : StreamState::kOutage);
    return first;
  }
  if (control_->stop_requested()) {
    // Let shutdown step 4 stop after closing subscriptions so consumers do not block.
    return first;
  }

  if (const auto stop_error = run_reconciliation_stop()) {
    set_state(StreamState::kWedged);
    return acquisition_support::stream_wedged_error(first, stop_error);
  }
  set_state(leases_.empty() ? StreamState::kIdle : StreamState::kFaulted);
  return first;
}

}  // namespace venimapping::camera::detail
