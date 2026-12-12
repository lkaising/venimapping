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

  [[nodiscard]] static std::unexpected<StartFailure> stopped(CheckPoint by) noexcept;
  [[nodiscard]] static std::unexpected<StartFailure> failed(Error error,
                                                            FailureStage stage) noexcept;

  void serve();
  [[nodiscard]] TimePoint next_wake() const noexcept;
  void run_due_work();
  void run_tick(TimePoint now);
  void check_no_user();
  void check_silence(TimePoint now);
  void stop_silent_linger();
  void stop_stream_to_idle();
  bool stop_and_confirm();
  void run_stall_cycle();
  [[nodiscard]] bool frame_since_open() const;
  void confirm_stop();
  void run_poll();
  void poll_wedge(const Expected<bool>& connected);
  void run_reconnect();
  void keep_driver_restart(StartAttempt& attempt, const SyncedProfile& synced);
  void run_reconnect_fallback();
  void finish_recovery_start(const StartResult& result, bool reconnect);
  void run_shutdown_steps();
  void stop_for_shutdown();
  std::optional<Error> run_reconciliation_stop();
  void handle_request(RequestState& request);
  void answer(RequestState& request, Expected<Feed> value) const;
  [[nodiscard]] std::optional<Error> refuse(const RequestState& request) const;
  [[nodiscard]] StartResult prepare_stream(RequestState& request);
  [[nodiscard]] StartResult run_start_sequence(RequestState* request);
  [[nodiscard]] StartStep<SyncedProfile> read_synced(StartAttempt& attempt);
  [[nodiscard]] StartResult finish_start_sequence(StartAttempt& attempt, SyncedProfile synced);
  [[nodiscard]] StartStep<SyncedProfile> correct_profile(
      StartAttempt& attempt,
      std::span<const acquisition_support::ProfileValue> differences);
  [[nodiscard]] StartStep<std::uint8_t> check_final_reading(const StartAttempt& attempt,
                                                            const SyncedProfile& synced);
  [[nodiscard]] StartResult wait_for_match(StartAttempt& attempt);
  [[nodiscard]] StartResult open_and_start(StartAttempt& attempt, std::uint8_t significant_bits);
  [[nodiscard]] std::optional<TimePoint> open_admission(StartAttempt& attempt,
                                                        std::uint8_t significant_bits);
  [[nodiscard]] bool pass_check(StartAttempt& attempt) const;
  [[nodiscard]] std::unexpected<StartFailure> fail_start(const StartAttempt& attempt,
                                                         Error error,
                                                         FailureStage stage);
  [[nodiscard]] Error recover_from_stream_failure(Error first);
  void fail_request(RequestState& request, StartFailure failure) const;
  void process_releases();
  void run_last_release();

  void apply_state(StreamState next);
  void set_state(StreamState next);
  void publish_leases();

  CameraGateway& gateway_;
  FrameSource& frames_;
  const AcquisitionProfile profile_;
  const std::chrono::milliseconds linger_;
  const std::chrono::steady_clock::duration silence_threshold_;
  const std::shared_ptr<ControlBlock> control_;

  StreamState state_ = StreamState::kIdle;
  bool stop_confirmed_ = false;
  std::vector<std::shared_ptr<LeaseLink>> leases_;
  std::optional<TimePoint> admission_opened_at_;
  std::uint64_t admitted_at_open_ = 0;
  std::uint64_t idle_frames_baseline_ = 0;
  bool wedge_saw_not_true_ = false;

  // Absolute deadlines, so a request or release wake does not push a timer back.
  TimePoint next_tick_;
  std::optional<TimePoint> poll_at_;
  std::optional<TimePoint> linger_until_;
  std::optional<TimePoint> fallback_at_;
};

}  // namespace venimapping::camera::detail
