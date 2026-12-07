// -----------------------------------------------------------------------------
//  Filename: stream_session.hpp
//
//  Purpose:  Declares the worker-only stream engine: requests, the start sequence, the
//            failure recovery, the lease releases, and the shutdown steps.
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
                std::shared_ptr<ControlBlock> control);

  StreamSession(const StreamSession&) = delete;
  StreamSession(StreamSession&&) = delete;
  StreamSession& operator=(const StreamSession&) = delete;
  StreamSession& operator=(StreamSession&&) = delete;
  ~StreamSession() = default;

  void run(const AcquisitionController::WorkerInit& init);

 private:
  struct StartFailure {
    CheckPoint stopped_by = CheckPoint::kContinue;
    std::optional<Error> error;
  };

  using StartResult = std::expected<void, StartFailure>;
  template <typename Value>
  using StartStep = std::expected<Value, StartFailure>;

  struct StartAttempt {
    RequestState* request = nullptr;
    CheckPoint stopped_by = CheckPoint::kContinue;
    // Keeps an earlier corrective-write error from being overwritten by final mismatch.
    bool error_recorded = false;
  };

  struct SyncedProfile {
    acquisition_support::ProfileReading reading;
    std::vector<acquisition_support::ProfileValue> differences;
    acquisition_support::WriteReport writes;
  };

  [[nodiscard]] static std::unexpected<StartFailure> stopped(CheckPoint by);
  [[nodiscard]] static std::unexpected<StartFailure> failed(Error error);

  void serve();
  void run_shutdown_steps();
  void stop_for_shutdown();
  [[nodiscard]] Expected<void> run_reconciliation_stop();
  void handle_request(const std::shared_ptr<RequestState>& request);
  void answer(RequestState& request, Error error);
  [[nodiscard]] std::optional<Error> refuse(const RequestState& request) const;
  [[nodiscard]] StartResult prepare_stream(RequestState* request);
  [[nodiscard]] StartResult run_start_sequence(RequestState* request);
  [[nodiscard]] StartStep<SyncedProfile> sync_profile(StartAttempt& attempt);
  [[nodiscard]] StartStep<std::uint8_t> check_final_reading(StartAttempt& attempt,
                                                            const SyncedProfile& synced);
  [[nodiscard]] StartResult wait_for_match(StartAttempt& attempt);
  [[nodiscard]] StartResult open_and_start(StartAttempt& attempt, std::uint8_t significant_bits);
  [[nodiscard]] bool pass_check(StartAttempt& attempt) const;
  [[nodiscard]] std::unexpected<StartFailure> fail_start(StartAttempt& attempt, Error error);
  [[nodiscard]] std::unexpected<StartFailure> readback_failure(
      StartAttempt& attempt,
      acquisition_support::ReadbackStop stop);
  [[nodiscard]] Error recover_from_stream_failure(Error first);
  [[nodiscard]] CheckPoint check_point(RequestState* request) const;
  void deliver(RequestState& request, Feed feed) const;
  void fail_request(RequestState& request, StartFailure failure);
  void process_releases();
  void run_last_release();
  [[nodiscard]] Error wedged_error() const;

  void set_state(StreamState next);
  void publish_leases();

  CameraGateway& gateway_;
  FrameSource& frames_;
  const AcquisitionProfile profile_;
  const std::shared_ptr<ControlBlock> control_;

  StreamState state_ = StreamState::kIdle;
  bool stop_confirmed_ = false;
  std::vector<std::shared_ptr<LeaseLink>> leases_;
  // Recorded at open_admission for step 7 silence checks (design section 8).
  std::optional<std::chrono::steady_clock::time_point> admission_opened_at_;
};

}  // namespace venimapping::camera::detail
