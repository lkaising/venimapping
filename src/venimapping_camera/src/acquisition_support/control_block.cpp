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

namespace {

[[nodiscard]] const ControlBlock*& active_worker() noexcept
{
  thread_local const ControlBlock* worker = nullptr;
  return worker;
}

}  // namespace

std::optional<Error> ControlBlock::launch_worker(WorkerInit init, WorkerBody body)
{
  const std::lock_guard lock{mutex_};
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
  // Hold mutex_ across thread start so shutdown() in init sees worker_id_ and kStarting.
  worker_ = std::thread{[this, run = std::move(body), worker_init = std::move(init)] {
    active_worker() = this;
    run(worker_init);
  }};
  worker_id_ = worker_.get_id();
  lifecycle_ = Lifecycle::kStarting;
  lifecycle_changed_.notify_all();
  return std::nullopt;
}

bool ControlBlock::record_init_result(const Expected<void>& result)
{
  {
    const std::lock_guard lock{mutex_};
    init_recorded_ = true;
    if (!result) {
      init_error_ = result.error();
      // Close queue under mutex_ with init_error_ so post_request() never races.
      close_and_fail_locked(feed_closed_error());
    }
  }
  lifecycle_changed_.notify_all();
  return result.has_value();
}

Expected<void> ControlBlock::await_init()
{
  Lock lock{mutex_};
  lifecycle_changed_.wait(lock, [this] { return init_recorded_; });
  assert(lifecycle_ == Lifecycle::kStarting || lifecycle_ == Lifecycle::kStopping ||
         lifecycle_ == Lifecycle::kStopped);

  if (init_error_) {
    Error error = *init_error_;
    if (lifecycle_ == Lifecycle::kStarting) {
      lifecycle_ = Lifecycle::kStopping;
      lifecycle_changed_.notify_all();
    }
    stop_wait_locked(lock);
    return std::unexpected(std::move(error));
  }
  if (lifecycle_ == Lifecycle::kStarting) {
    lifecycle_ = Lifecycle::kRunning;
    lifecycle_changed_.notify_all();
    return {};
  }
  stop_wait_locked(lock);
  return std::unexpected(feed_closed_error());
}

void ControlBlock::shutdown() noexcept
{
  Lock lock{mutex_};
  // Worker cannot join itself; inside WorkerInit only request stop.
  if (active_worker() == this && std::this_thread::get_id() == worker_id_) {
    if (lifecycle_ == Lifecycle::kStarting) {
      lifecycle_ = Lifecycle::kStopping;
      lifecycle_changed_.notify_all();
      worker_wake_.notify_one();
    }
    return;
  }

  switch (lifecycle_) {
    case Lifecycle::kCreated:
      // Close queue under mutex_ with kStopped so a concurrent shutdown() sees it closed.
      lifecycle_ = Lifecycle::kStopped;
      close_and_fail_locked(feed_closed_error());
      lifecycle_changed_.notify_all();
      return;
    case Lifecycle::kStarting:
    case Lifecycle::kRunning:
      lifecycle_ = Lifecycle::kStopping;
      lifecycle_changed_.notify_all();
      worker_wake_.notify_one();
      stop_wait_locked(lock);
      return;
    case Lifecycle::kStopping:
      stop_wait_locked(lock);
      return;
    case Lifecycle::kStopped:
      return;
  }
}

bool ControlBlock::on_worker_thread() const
{
  const std::lock_guard lock{mutex_};
  return active_worker() == this && std::this_thread::get_id() == worker_id_;
}

bool ControlBlock::is_stopping_or_stopped_locked() const noexcept
{
  return lifecycle_ == Lifecycle::kStopping || lifecycle_ == Lifecycle::kStopped;
}

void ControlBlock::stop_wait_locked(Lock& lock)
{
  if (worker_.joinable()) {
    std::thread owned = std::move(worker_);
    lock.unlock();
    owned.join();
    lock.lock();
    lifecycle_ = Lifecycle::kStopped;
    // A new thread can reuse this ID before the join owner regains mutex_.
    worker_id_ = std::thread::id{};
    lifecycle_changed_.notify_all();
    return;
  }
  lifecycle_changed_.wait(lock, [this] { return lifecycle_ == Lifecycle::kStopped; });
}

bool ControlBlock::post_request(std::shared_ptr<RequestState> request)
{
  const std::lock_guard lock{mutex_};
  if (is_stopping_or_stopped_locked() || closed_) {
    return false;
  }
  requests_.push_back(std::move(request));
  // Notify under mutex_ so a concurrent destructor cannot destroy worker_wake_ first.
  worker_wake_.notify_one();
  return true;
}

ControllerStatus ControlBlock::status() const
{
  const std::lock_guard lock{mutex_};
  ControllerStatus result = reported_;
  if (is_stopping_or_stopped_locked()) {
    result.state = StreamState::kShutDown;
  }
  return result;
}

void ControlBlock::post_release() noexcept
{
  {
    const std::lock_guard lock{mutex_};
    if (closed_) {
      return;
    }
    release_pending_ = true;
  }
  worker_wake_.notify_one();
}

bool ControlBlock::stop_requested() const
{
  const std::lock_guard lock{mutex_};
  return is_stopping_or_stopped_locked();
}

std::size_t ControlBlock::queued_requests() const
{
  const std::lock_guard lock{mutex_};
  return requests_.size();
}

void ControlBlock::fail_pending(const Error& error)
{
  const std::lock_guard lock{mutex_};
  complete_all_locked(error);
}

void ControlBlock::close_and_fail(const Error& error)
{
  const std::lock_guard lock{mutex_};
  close_and_fail_locked(error);
}

ControlBlock::Wake ControlBlock::wait_until(std::chrono::steady_clock::time_point until)
{
  Lock lock{mutex_};
  static_cast<void>(worker_wake_.wait_until(lock, until, [this] {
    return is_stopping_or_stopped_locked() || release_pending_ || !requests_.empty();
  }));
  Wake wake;
  wake.stop = is_stopping_or_stopped_locked();
  if (wake.stop) {
    return wake;
  }
  wake.releases = std::exchange(release_pending_, false);
  if (!requests_.empty()) {
    wake.request = std::move(requests_.front());
    requests_.pop_front();
  }
  return wake;
}

void ControlBlock::close_and_fail_locked(const Error& error)
{
  closed_ = true;
  release_pending_ = false;
  complete_all_locked(error);
}

void ControlBlock::complete_all_locked(const Error& error)
{
  for (const auto& request : requests_) {
    request->complete(error);
  }
  requests_.clear();
}

void ControlBlock::set_state(StreamState state)
{
  const std::lock_guard lock{mutex_};
  reported_.state = state;
}

void ControlBlock::publish_leases(std::uint32_t leases)
{
  const std::lock_guard lock{mutex_};
  reported_.leases = leases;
}

void ControlBlock::publish_state_and_leases(StreamState state, std::uint32_t leases)
{
  const std::lock_guard lock{mutex_};
  reported_.state = state;
  reported_.leases = leases;
}

void ControlBlock::record_last_error(const Error& error)
{
  const std::lock_guard lock{mutex_};
  reported_.last_error = error;
}

void ControlBlock::record_reconciliation(std::optional<Error> error)
{
  const std::lock_guard lock{mutex_};
  reported_.last_reconciliation = std::move(error);
}

void ControlBlock::record_epoch(std::uint32_t epoch)
{
  const std::lock_guard lock{mutex_};
  reported_.epoch = epoch;
}

}  // namespace venimapping::camera::detail
