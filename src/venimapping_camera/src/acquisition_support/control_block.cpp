// -----------------------------------------------------------------------------
//  Filename: control_block.cpp
//
//  Purpose:  Implements the controller lifecycle and worker join, the request queue,
//            and the status mirror.
//
//  Copyright (C) 2026 Logan Kaising.  All rights reserved.
// -----------------------------------------------------------------------------

#include "acquisition_support/control_block.hpp"

#include <utility>

#include "venimapping_camera/types/acquisition_error.hpp"

#include "acquisition_support/lease_link.hpp"

namespace venimapping::camera::detail {

// --- Lifecycle ----------------------------------------------------------------

std::optional<Error> ControlBlock::launch_worker(WorkerInit init, WorkerBody body)
{
  const std::lock_guard lock{lifecycle_mutex_};
  switch (lifecycle_) {
    case Lifecycle::kCreated:
      break;
    case Lifecycle::kStarting:
    case Lifecycle::kRunning:
      return acquisition_error(AcquisitionCode::kInvalidArgument, "start was already called");
    case Lifecycle::kStopping:
    case Lifecycle::kStopped:
      return feed_closed_error();
  }
  if (!init) {
    return acquisition_error(AcquisitionCode::kInvalidArgument, "start needs a WorkerInit");
  }
  // The worker waits for this lock before it records its init result, so worker_id_ is
  // set before a shutdown() inside init compares it.
  worker_ = std::thread{[run = std::move(body), worker_init = std::move(init)] { run(worker_init); }};
  worker_id_ = worker_.get_id();
  lifecycle_ = Lifecycle::kStarting;
  lifecycle_changed_.notify_all();
  return std::nullopt;
}

bool ControlBlock::record_init_result(const Expected<void>& result)
{
  {
    const std::lock_guard lock{lifecycle_mutex_};
    init_result_.emplace(result);
    if (!result) {
      // In the same lifecycle section as the result, and feed_open posts in that lock too.
      // So a request either waits in the queue and gets kFeedClosed here, or finds the
      // queue closed and returns kFeedClosed at once. The gateway is not bound, so the
      // worker makes no gateway call.
      close_and_fail(feed_closed_error());
    }
  }
  lifecycle_changed_.notify_all();
  return result.has_value();
}

Expected<void> ControlBlock::await_init()
{
  std::unique_lock lock{lifecycle_mutex_};
  // The loop condition covers a result recorded before the wait.
  while (!init_result_.has_value()) {
    lifecycle_changed_.wait(lock);
  }
  // Only start moves kStarting to kRunning, and no transition goes back.
  assert(lifecycle_ == Lifecycle::kStarting || lifecycle_ == Lifecycle::kStopping ||
         lifecycle_ == Lifecycle::kStopped);

  if (!init_result_->has_value()) {
    Error error = init_result_->error();
    if (lifecycle_ == Lifecycle::kStarting) {
      lifecycle_ = Lifecycle::kStopping;
      lifecycle_changed_.notify_all();
    }
    stop_wait(lock);
    return std::unexpected(std::move(error));
  }
  if (lifecycle_ == Lifecycle::kStarting) {
    lifecycle_ = Lifecycle::kRunning;
    lifecycle_changed_.notify_all();
    return {};
  }
  // A shutdown() came first. The controller accepts no request after a shutdown starts.
  stop_wait(lock);
  return std::unexpected(feed_closed_error());
}

void ControlBlock::shutdown() noexcept
{
  std::unique_lock lock{lifecycle_mutex_};
  // The worker cannot join its own thread, so inside WorkerInit it only requests the stop.
  if (std::this_thread::get_id() == worker_id_) {
    if (lifecycle_ == Lifecycle::kStarting) {
      lifecycle_ = Lifecycle::kStopping;
      request_stop();
      lifecycle_changed_.notify_all();
    }
    return;
  }

  switch (lifecycle_) {
    case Lifecycle::kCreated:
      // No worker exists, and only the worker calls subscribe, so no queued request holds
      // a Feed or a lease. The queue closes in the same locked section as kStopped. A
      // second shutdown() that sees kStopped returns at once, and its thread can then
      // destroy the controller, so this thread must not touch it after the unlock.
      lifecycle_ = Lifecycle::kStopped;
      close_and_fail(feed_closed_error());
      lifecycle_changed_.notify_all();
      return;
    case Lifecycle::kStarting:
    case Lifecycle::kRunning:
      lifecycle_ = Lifecycle::kStopping;
      request_stop();
      lifecycle_changed_.notify_all();
      stop_wait(lock);
      return;
    case Lifecycle::kStopping:
      stop_wait(lock);
      return;
    case Lifecycle::kStopped:
      return;
  }
}

bool ControlBlock::on_worker_thread() const
{
  const std::lock_guard lock{lifecycle_mutex_};
  return std::this_thread::get_id() == worker_id_;
}

// The step that start and shutdown share. Only the thread that moves the std::thread
// object out joins and sets kStopped, so kStopped always means that the worker exited.
void ControlBlock::stop_wait(std::unique_lock<std::mutex>& lock)
{
  if (worker_.joinable()) {
    std::thread owned = std::move(worker_);
    lock.unlock();
    owned.join();
    lock.lock();
    lifecycle_ = Lifecycle::kStopped;
    // No thread is the worker after the join, so a new thread with a reused id is not
    // taken for it.
    worker_id_ = std::thread::id{};
    lifecycle_changed_.notify_all();
    return;
  }
  lifecycle_changed_.wait(lock, [this] { return lifecycle_ == Lifecycle::kStopped; });
}

// --- Callers ------------------------------------------------------------------

bool ControlBlock::post_request(std::shared_ptr<RequestState> request)
{
  const std::lock_guard lifecycle_lock{lifecycle_mutex_};
  if (lifecycle_ == Lifecycle::kStopping || lifecycle_ == Lifecycle::kStopped) {
    return false;
  }
  {
    const std::lock_guard lock{queue_mutex_};
    if (closed_) {
      return false;
    }
    requests_.push_back(std::move(request));
  }
  wake_.notify_one();
  return true;
}

ControllerStatus ControlBlock::status() const
{
  // The copy runs in the lifecycle lock. The shutdown steps change the status only after
  // kStopping, so a snapshot never shows a live state with the leases that shutdown cleared.
  const std::lock_guard lifecycle_lock{lifecycle_mutex_};
  ControllerStatus result = reported();
  if (lifecycle_ == Lifecycle::kStopping || lifecycle_ == Lifecycle::kStopped) {
    result.state = StreamState::kShutDown;
  }
  return result;
}

// --- Request queue --------------------------------------------------------------

void ControlBlock::post_release() noexcept
{
  {
    const std::lock_guard lock{queue_mutex_};
    if (closed_) {
      return;
    }
    release_pending_ = true;
  }
  wake_.notify_one();
}

void ControlBlock::request_stop() noexcept
{
  {
    const std::lock_guard lock{queue_mutex_};
    stop_requested_ = true;
  }
  wake_.notify_one();
}

bool ControlBlock::stop_requested() const
{
  const std::lock_guard lock{queue_mutex_};
  return stop_requested_;
}

std::size_t ControlBlock::queued_requests() const
{
  const std::lock_guard lock{queue_mutex_};
  return requests_.size();
}

void ControlBlock::fail_pending(const Error& error)
{
  const std::lock_guard lock{queue_mutex_};
  complete_all(error);
}

void ControlBlock::close_and_fail(const Error& error)
{
  const std::lock_guard lock{queue_mutex_};
  closed_ = true;
  release_pending_ = false;
  complete_all(error);
}

ControlBlock::Wake ControlBlock::wait_until(std::chrono::steady_clock::time_point until)
{
  std::unique_lock lock{queue_mutex_};
  static_cast<void>(wake_.wait_until(lock, until, [this] {
    return stop_requested_ || release_pending_ || !requests_.empty();
  }));
  Wake wake;
  wake.stop = stop_requested_;
  if (wake.stop) {
    return wake;
  }
  // Taken in one locked section with the request, so a release posted before a request
  // is handled before it.
  wake.releases = std::exchange(release_pending_, false);
  if (!requests_.empty()) {
    wake.request = std::move(requests_.front());
    requests_.pop_front();
  }
  return wake;
}

void ControlBlock::complete_all(const Error& error)
{
  for (const auto& request : requests_) {
    request->complete(error);
  }
  requests_.clear();
}

// --- Status -------------------------------------------------------------------

void ControlBlock::set_state(StreamState state)
{
  const std::lock_guard lock{status_mutex_};
  reported_.state = state;
}

void ControlBlock::publish_leases(std::uint32_t leases)
{
  const std::lock_guard lock{status_mutex_};
  reported_.leases = leases;
}

void ControlBlock::publish_state_and_leases(StreamState state, std::uint32_t leases)
{
  const std::lock_guard lock{status_mutex_};
  reported_.state = state;
  reported_.leases = leases;
}

void ControlBlock::record_last_error(const Error& error)
{
  const std::lock_guard lock{status_mutex_};
  reported_.last_error = error;
}

void ControlBlock::record_reconciliation(std::optional<Error> error)
{
  const std::lock_guard lock{status_mutex_};
  reported_.last_reconciliation = std::move(error);
}

void ControlBlock::record_epoch(std::uint32_t epoch)
{
  const std::lock_guard lock{status_mutex_};
  reported_.epoch = epoch;
}

ControllerStatus ControlBlock::reported() const
{
  const std::lock_guard lock{status_mutex_};
  return reported_;
}

}  // namespace venimapping::camera::detail
