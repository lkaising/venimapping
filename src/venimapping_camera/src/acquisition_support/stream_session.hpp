// -----------------------------------------------------------------------------
//  Filename: stream_session.hpp
//
//  Purpose:  Declares the worker-only stream engine: requests, the start sequence, the
//            failure recovery, the lease releases, the timers, silence, outage, reconnect,
//            wedge, linger, and the shutdown steps.
//
//  Copyright (C) 2026 Logan Kaising.  All rights reserved.
// -----------------------------------------------------------------------------

#pragma once

#include "acquisition_support/lease_link.hpp"
#include "acquisition_support/profile_readback.hpp"

namespace venimapping::camera::detail {

// Worker-thread only (no mutexes); shared state lives in ControlBlock.
class StreamSession final {
 public:
  StreamSession(CameraGateway& gateway,
                FrameSource& frames,
                AcquisitionProfile profile,
                std::chrono::milliseconds linger,
                std::shared_ptr<ControlBlock> control);

  StreamSession(const StreamSession&) = delete;
  StreamSession(StreamSession&&) = delete;
  StreamSession& operator=(const StreamSession&) = delete;
  StreamSession& operator=(StreamSession&&) = delete;
  ~StreamSession() = default;

  void run(const AcquisitionController::WorkerInit& init);

 private:
  using TimePoint = std::chrono::steady_clock::time_point;

  // A recovery start needs the stage, because each stage leads to a different state.
  enum class FailureStage : std::uint8_t {
    kNone,
    kReadback,
    kChecks,
    kRecovered,
  };

  struct StartFailure {
    CheckPoint stopped_by = CheckPoint::kContinue;
    std::optional<Error> error;
    FailureStage stage = FailureStage::kNone;
  };

  using StartResult = std::expected<void, StartFailure>;
  template <typename Value>
  using StartStep = std::expected<Value, StartFailure>;

  struct StartAttempt {
    RequestState* request = nullptr;
    CheckPoint stopped_by = CheckPoint::kContinue;
    acquisition_support::WriteReport writes{};
  };

  struct SyncedProfile {
    acquisition_support::ProfileReading reading;
    std::vector<acquisition_support::ProfileValue> differences;
  };

  [[nodiscard]] static std::unexpected<StartFailure> stopped(CheckPoint by);
  [[nodiscard]] static std::unexpected<StartFailure> failed(Error error, FailureStage stage);

  void serve();
  [[nodiscard]] TimePoint next_wake() const;
  void run_due_work();
  void run_tick(TimePoint now);
  void check_no_user();
  void check_silence(TimePoint now);
  void stop_silent_linger();
  void stop_stream_to_idle();
  void run_stall_cycle();
  [[nodiscard]] bool frame_since_open() const;
  // Each confirmed stop goes through here, so a stop in kIdle also refreshes the baseline.
  void confirm_stop();
  void run_poll();
  void poll_wedge(const Expected<bool>& connected);
  void run_reconnect();
  void keep_driver_restart(StartAttempt& attempt, const SyncedProfile& synced);
  void run_reconnect_fallback();
  void finish_recovery_start(const StartResult& result, bool reconnect);
  void enter_poll_state(const Error& error);
  void schedule_poll();
  void run_shutdown_steps();
  void stop_for_shutdown();
  std::optional<Error> run_reconciliation_stop();
  // Shared by feed_open and get image, so both kinds keep one attach and start rule.
  void handle_request(RequestState& request);
  void answer(RequestState& request, Expected<Feed> value) const;
  [[nodiscard]] std::optional<Error> refuse(const RequestState& request) const;
  [[nodiscard]] StartResult prepare_stream(RequestState* request);
  [[nodiscard]] StartResult run_start_sequence(RequestState* request);
  [[nodiscard]] StartStep<SyncedProfile> read_synced(StartAttempt& attempt);
  // Continues from a first readback, so a reconnect makes no duplicate readback.
  [[nodiscard]] StartResult finish_start_sequence(StartAttempt& attempt, SyncedProfile synced);
  [[nodiscard]] StartStep<SyncedProfile> correct_profile(StartAttempt& attempt,
                                                         const SyncedProfile& first);
  [[nodiscard]] StartStep<std::uint8_t> check_final_reading(StartAttempt& attempt,
                                                            const SyncedProfile& synced);
  [[nodiscard]] StartResult wait_for_match(StartAttempt& attempt);
  [[nodiscard]] StartResult open_and_start(StartAttempt& attempt, std::uint8_t significant_bits);
  [[nodiscard]] bool pass_check(StartAttempt& attempt) const;
  [[nodiscard]] std::unexpected<StartFailure> fail_start(StartAttempt& attempt,
                                                         Error error,
                                                         FailureStage stage);
  [[nodiscard]] std::unexpected<StartFailure> readback_failure(
      StartAttempt& attempt,
      acquisition_support::ReadbackStop stop);
  [[nodiscard]] Error recover_from_stream_failure(Error first);
  [[nodiscard]] CheckPoint check_point(RequestState* request) const;
  void fail_request(RequestState& request, StartFailure failure);
  void process_releases();
  void run_last_release();
  [[nodiscard]] Error wedged_error() const;

  // apply_state keeps the timers and the no-user baseline in step with the state.
  // set_state also publishes the state.
  void apply_state(StreamState next);
  void set_state(StreamState next);
  void publish_leases();

  CameraGateway& gateway_;
  FrameSource& frames_;
  const AcquisitionProfile profile_;
  const std::chrono::milliseconds linger_;
  // max(250 ms, 5 frame periods), clamped for a very low frame rate (design section 8).
  const std::chrono::steady_clock::duration silence_threshold_;
  const std::shared_ptr<ControlBlock> control_;

  StreamState state_ = StreamState::kIdle;
  bool stop_confirmed_ = false;
  std::vector<std::shared_ptr<LeaseLink>> leases_;
  // Silence counts from here when no frame came after the last open_admission.
  std::optional<TimePoint> admission_opened_at_;
  // A count above this shows a frame of the new epoch, which ends a stall or a reconnect wait.
  std::uint64_t admitted_at_open_ = 0;
  // A rise above this in kIdle shows a stream that no lease asked for.
  std::uint64_t idle_frames_baseline_ = 0;
  // A wedge clears only after a poll result other than true and then a true result.
  bool wedge_saw_not_true_ = false;

  // Absolute deadlines, so a request or release wake does not push a timer back.
  TimePoint next_tick_;
  std::optional<TimePoint> poll_at_;
  std::optional<TimePoint> linger_until_;
  std::optional<TimePoint> fallback_at_;
};

}  // namespace venimapping::camera::detail
