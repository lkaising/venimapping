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

// Only the worker thread runs it, so it has no lock. These steps change the same
// worker-only fields, so they stay together. The shared state is in the control block.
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

  // The worker thread body. Runs init first, records its result, and then serves requests
  // until the stop request.
  void run(const AcquisitionController::WorkerInit& init);

 private:
  // A check point stop has no error: the request already has kDeadlinePassed, or it
  // gets kFeedClosed.
  struct StartFailure {
    CheckPoint stopped_by = CheckPoint::kContinue;
    std::optional<Error> error;
  };

  using StartResult = std::expected<void, StartFailure>;
  template <typename Value>
  using StartStep = std::expected<Value, StartFailure>;

  // One run of the start sequence. Its steps share it.
  struct StartAttempt {
    // Empty for a recovery with no request.
    RequestState* request = nullptr;
    // The check point that stopped the sequence, if one did.
    CheckPoint stopped_by = CheckPoint::kContinue;
    // last_error keeps the first error of this operation, so a final mismatch does not hide
    // the write error that caused it.
    bool error_recorded = false;
  };

  // The result of start sequence steps 1 to 3.
  struct SyncedProfile {
    acquisition_support::ProfileReading reading;
    // The values of the final readback that still differ from the profile.
    std::vector<acquisition_support::ProfileValue> differences;
    acquisition_support::WriteReport writes;
  };

  [[nodiscard]] static std::unexpected<StartFailure> stopped(CheckPoint by);
  [[nodiscard]] static std::unexpected<StartFailure> failed(Error error);

  void serve();
  void run_shutdown_steps();
  void stop_for_shutdown();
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
  // The check point before each call of the attempt. Records what stopped it.
  [[nodiscard]] bool pass_check(StartAttempt& attempt) const;
  // pass_check in the form that the readback and the corrective writes take.
  [[nodiscard]] acquisition_support::CallCheck call_check(StartAttempt& attempt) const;
  // Records the error in last_error unless the attempt already recorded one.
  [[nodiscard]] std::unexpected<StartFailure> fail_start(StartAttempt& attempt, Error error);
  [[nodiscard]] std::unexpected<StartFailure> readback_failure(StartAttempt& attempt,
                                                               acquisition_support::ReadbackStop stop);
  [[nodiscard]] Error recover_from_stream_failure(Error first);
  [[nodiscard]] CheckPoint check_point(RequestState* request) const;
  void deliver(RequestState& request, Feed feed) const;
  void fail_request(RequestState& request, StartFailure failure);
  void process_releases();
  void run_last_release();
  [[nodiscard]] bool has_live_lease() const;
  [[nodiscard]] Error wedged_error() const;

  // Each one also publishes to the control block.
  void set_state(StreamState next);
  void publish_leases();
  void publish_state_and_leases();

  CameraGateway& gateway_;
  FrameSource& frames_;
  const AcquisitionProfile profile_;
  const std::shared_ptr<ControlBlock> control_;

  StreamState state_ = StreamState::kIdle;
  // A new controller cannot know the driver stream state, so its stop is not confirmed.
  bool stop_confirmed_ = false;
  std::vector<std::shared_ptr<LeaseLink>> leases_;
  // The silence rule starts at the later of this time and the last admitted frame.
  std::optional<std::chrono::steady_clock::time_point> admission_opened_at_;
};

}  // namespace venimapping::camera::detail
