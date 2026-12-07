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

  [[nodiscard]] static StartResult stopped(CheckPoint by);
  [[nodiscard]] static StartResult failed(Error error);

  void serve();
  void run_shutdown_steps();
  void stop_for_shutdown();
  void handle_request(const std::shared_ptr<RequestState>& request);
  void answer(RequestState& request, Error error);
  [[nodiscard]] std::optional<Error> refuse(const RequestState& request) const;
  [[nodiscard]] StartResult prepare_stream(RequestState* request);
  [[nodiscard]] StartResult run_start_sequence(RequestState* request);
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
