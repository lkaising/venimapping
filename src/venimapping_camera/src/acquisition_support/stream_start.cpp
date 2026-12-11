// -----------------------------------------------------------------------------
//  Filename: stream_start.cpp
//
//  Purpose:  Implements the StreamSession start sequence: profile readback and
//            correction, final checks, match wait, and admission open and start.
//
//  Copyright (C) 2026 Logan Kaising.  All rights reserved.
// -----------------------------------------------------------------------------

#include "acquisition_support/stream_session.hpp"

#include <algorithm>

#include "venimapping_camera/types/acquisition_error.hpp"

#include "acquisition_support/control_block.hpp"
#include "acquisition_support/stream_formats.hpp"
#include "acquisition_support/stream_session_helpers.hpp"

namespace venimapping::camera::detail {

namespace {

using acquisition_support::CallCheck;
using acquisition_support::ProfileReading;
using acquisition_support::ReadbackStop;

constexpr std::chrono::milliseconds kMatchPollPeriod{10};
// Publisher is VOLATILE; wait for a match before stream_start (design section 8).
constexpr std::chrono::milliseconds kMatchLimit{1000};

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

auto StreamSession::stopped(CheckPoint by) -> std::unexpected<StartFailure>
{
  return std::unexpected(StartFailure{.stopped_by = by, .error = std::nullopt});
}

auto StreamSession::failed(Error error, FailureStage stage) -> std::unexpected<StartFailure>
{
  return std::unexpected(StartFailure{.error = std::move(error), .stage = stage});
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

}  // namespace venimapping::camera::detail
