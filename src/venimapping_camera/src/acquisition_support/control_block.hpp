// -----------------------------------------------------------------------------
//  Filename: control_block.hpp
//
//  Purpose:  Declares the control block that the controller callers, its worker, and
//            each lease link share: the lifecycle, the request queue, and the status.
//
//  Copyright (C) 2026 Logan Kaising.  All rights reserved.
// -----------------------------------------------------------------------------

#pragma once

#include <condition_variable>
#include <deque>

#include "venimapping_camera/acquisition_controller.hpp"

namespace venimapping::camera::detail {

struct RequestState;

// Shared with LeaseLink so releases can outlive the controller. One mutex_ guards all state
// with two CVs; lock order is mutex_ -> RequestState::mutex.
class ControlBlock final {
 public:
  using WorkerInit = AcquisitionController::WorkerInit;
  using WorkerBody = std::function<void(const WorkerInit&)>;

  struct Wake {
    bool stop = false;
    bool releases = false;
    std::shared_ptr<RequestState> request;
  };

  ControlBlock() = default;
  ControlBlock(const ControlBlock&) = delete;
  ControlBlock(ControlBlock&&) = delete;
  ControlBlock& operator=(const ControlBlock&) = delete;
  ControlBlock& operator=(ControlBlock&&) = delete;
  ~ControlBlock() = default;

  [[nodiscard]] std::optional<Error> launch_worker(WorkerInit init, WorkerBody body);
  [[nodiscard]] bool record_init_result(const Expected<void>& result);
  [[nodiscard]] Expected<void> await_init();
  void shutdown() noexcept;
  [[nodiscard]] bool on_worker_thread() const;

  [[nodiscard]] bool post_request(std::shared_ptr<RequestState> request);
  [[nodiscard]] ControllerStatus status() const;

  void post_release() noexcept;
  [[nodiscard]] bool stop_requested() const;
  [[nodiscard]] std::size_t queued_requests() const;
  void fail_pending(const Error& error);
  void close_and_fail(const Error& error);
  [[nodiscard]] Wake wait_until(std::chrono::steady_clock::time_point until);

  void set_state(StreamState state);
  void publish_leases(std::uint32_t leases);
  void publish_state_and_leases(StreamState state, std::uint32_t leases);
  void record_last_error(const Error& error);
  void record_reconciliation(std::optional<Error> error);
  void record_epoch(std::uint32_t epoch);

 private:
  enum class Lifecycle : std::uint8_t {
    kCreated,
    kStarting,
    kRunning,
    kStopping,
    kStopped,
  };

  using Lock = std::unique_lock<std::mutex>;

  // Private helpers assume the caller already holds mutex_.
  [[nodiscard]] bool is_stopping_or_stopped_locked() const noexcept;
  // Unlocks mutex_ around worker_.join() and around waiting for kStopped.
  void stop_wait_locked(Lock& lock);
  void close_and_fail_locked(const Error& error);
  void complete_all_locked(const Error& error);

  mutable std::mutex mutex_;
  std::condition_variable lifecycle_changed_;
  std::condition_variable worker_wake_;
  Lifecycle lifecycle_ = Lifecycle::kCreated;
  std::thread worker_;
  std::thread::id worker_id_;
  bool init_recorded_ = false;
  std::optional<Error> init_error_;
  std::deque<std::shared_ptr<RequestState>> requests_;
  bool release_pending_ = false;
  bool closed_ = false;
  ControllerStatus reported_;
};

}  // namespace venimapping::camera::detail
