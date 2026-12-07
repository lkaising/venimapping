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
#include <thread>

#include "venimapping_camera/acquisition_controller.hpp"

namespace venimapping::camera::detail {

struct RequestState;

// Each lease link holds a shared pointer to it, so a release can outlive the controller.
// The lifecycle mutex guards the lifecycle value, the worker thread object, the worker
// id, and the init result. The queue mutex guards the queue. The status mutex guards the
// status that the worker publishes. A thread that holds more than one takes the lifecycle
// mutex first, then the queue mutex, then RequestState::mutex. The status mutex is a leaf.
class ControlBlock final {
 public:
  using WorkerInit = AcquisitionController::WorkerInit;
  using WorkerBody = std::function<void(const WorkerInit&)>;

  // What woke the worker. A stop leaves the requests queued for the shutdown steps.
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

  // --- Lifecycle, on any thread ---

  // Start step 1. In kCreated, makes the worker thread, which runs body(init), and records
  // its id, in one locked section. Otherwise returns the refusal and makes no thread.
  [[nodiscard]] std::optional<Error> launch_worker(WorkerInit init, WorkerBody body);
  // The worker, after init. A failed init closes the queue and fails each queued request in
  // the same locked section. Returns true if init succeeded.
  [[nodiscard]] bool record_init_result(const Expected<void>& result);
  // Start steps 3 to 5.
  [[nodiscard]] Expected<void> await_init();
  void shutdown() noexcept;
  [[nodiscard]] bool on_worker_thread() const;

  // --- Callers ---

  // False after a shutdown started or after the queue closed. The caller then returns
  // kFeedClosed.
  [[nodiscard]] bool post_request(std::shared_ptr<RequestState> request);
  [[nodiscard]] ControllerStatus status() const;

  // --- The request queue ---

  // The release names no link. The worker removes each link whose released flag is set,
  // so a release needs no allocation inside the noexcept Feed::close(). A release to a
  // closed queue does nothing, so a Feed that outlives the controller releases safely.
  void post_release() noexcept;
  [[nodiscard]] bool stop_requested() const;
  // The requests that wait in the queue and that no worker took yet.
  [[nodiscard]] std::size_t queued_requests() const;
  // Completes each request that no worker took, in the queue lock. The queue stays open
  // until shutdown step 5.
  void fail_pending(const Error& error);
  // Completes each request that no worker took and closes the queue, in one queue lock.
  // Each later post fails, so no request can wait in a queue that no worker reads.
  void close_and_fail(const Error& error);
  // The predicate includes each flag, so a notify before the wait is not lost.
  [[nodiscard]] Wake wait_until(std::chrono::steady_clock::time_point until);

  // --- The status that the worker writes and any thread reads ---

  void set_state(StreamState state);
  void publish_leases(std::uint32_t leases);
  // One locked section, so status() never shows the state without the lease count.
  void publish_state_and_leases(StreamState state, std::uint32_t leases);
  void record_last_error(const Error& error);
  void record_reconciliation(std::optional<Error> error);
  void record_epoch(std::uint32_t epoch);
  // The status as the worker wrote it, without the kShutDown that status() shows.
  [[nodiscard]] ControllerStatus reported() const;

 private:
  enum class Lifecycle : std::uint8_t {
    kCreated,
    kStarting,
    kRunning,
    kStopping,
    kStopped,
  };

  // Caller holds lifecycle_mutex_ in lock.
  void stop_wait(std::unique_lock<std::mutex>& lock);
  void request_stop() noexcept;
  // Caller holds queue_mutex_. The request mutex comes after the queue mutex, and no path
  // takes them in the other order.
  void complete_all(const Error& error);

  mutable std::mutex lifecycle_mutex_;
  std::condition_variable lifecycle_changed_;
  Lifecycle lifecycle_ = Lifecycle::kCreated;
  std::thread worker_;
  std::thread::id worker_id_;
  std::optional<Expected<void>> init_result_;

  mutable std::mutex queue_mutex_;
  std::condition_variable wake_;
  std::deque<std::shared_ptr<RequestState>> requests_;
  bool stop_requested_ = false;
  bool release_pending_ = false;
  bool closed_ = false;

  mutable std::mutex status_mutex_;
  ControllerStatus reported_;
};

}  // namespace venimapping::camera::detail
