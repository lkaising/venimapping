// -----------------------------------------------------------------------------
//  Filename: lease_link.cpp
//
//  Purpose:  Implements the request state, the check point, and the lease link.
//
//  Copyright (C) 2026 Logan Kaising.  All rights reserved.
// -----------------------------------------------------------------------------

#include "acquisition_support/lease_link.hpp"

#include "venimapping_camera/types/acquisition_error.hpp"

#include "acquisition_support/control_block.hpp"

namespace venimapping::camera::detail {

Error busy_error(LeaseKind kind)
{
  const char* const text =
      kind == LeaseKind::kGetImage
          ? "a get image is already outstanding; phase 1 allows one get image"
          : "a feed is already open; phase 1 allows one feed";
  return acquisition_error(AcquisitionCode::kRequestBusy, text);
}

Error feed_closed_error()
{
  return acquisition_error(AcquisitionCode::kFeedClosed,
                           "the acquisition controller has shut down or its WorkerInit failed");
}

RequestState::RequestState(LeaseKind lease_kind,
                           std::size_t queue_capacity,
                           std::chrono::steady_clock::time_point request_deadline) noexcept
    : kind{lease_kind}, capacity{queue_capacity}, deadline{request_deadline}
{
}

Expected<Feed> RequestState::wait()
{
  std::unique_lock lock{mutex};
  if (!changed.wait_until(
          lock, deadline, [this] { return outcome != RequestOutcome::kPending; })) {
    outcome = RequestOutcome::kAbandoned;
  }
  if (outcome == RequestOutcome::kAbandoned || !result.has_value()) {
    return std::unexpected(acquisition_error(
        AcquisitionCode::kDeadlinePassed,
        "the request deadline passed before the request had its result"));
  }
  return std::move(*result);
}

void RequestState::complete(Error error)
{
  deliver(std::unexpected(std::move(error)));
}

void RequestState::deliver(Expected<Feed> value)
{
  {
    const std::lock_guard lock{mutex};
    if (outcome != RequestOutcome::kPending) {
      return;
    }
    if (std::chrono::steady_clock::now() >= deadline) {
      outcome = RequestOutcome::kAbandoned;
    } else {
      outcome = RequestOutcome::kDelivered;
      result.emplace(std::move(value));
    }
  }
  changed.notify_all();
  // An undelivered Feed inside value goes away here, outside RequestState::mutex.
}

CheckPoint RequestState::check_deadline()
{
  std::unique_lock lock{mutex};
  if (outcome == RequestOutcome::kAbandoned) {
    return CheckPoint::kExpired;
  }
  if (std::chrono::steady_clock::now() < deadline) {
    return CheckPoint::kContinue;
  }
  if (outcome == RequestOutcome::kPending) {
    outcome = RequestOutcome::kAbandoned;
    lock.unlock();
    changed.notify_all();
  }
  return CheckPoint::kExpired;
}

void RequestState::record_cutoff(std::uint64_t frames_received)
{
  const std::lock_guard lock{mutex};
  receive_cutoff = frames_received;
}

std::uint64_t RequestState::cutoff()
{
  const std::lock_guard lock{mutex};
  return receive_cutoff;
}

CheckPoint check_point(RequestState* request, bool stop_requested)
{
  if (stop_requested) {
    return CheckPoint::kShutdown;
  }
  if (request == nullptr) {
    return CheckPoint::kContinue;
  }
  return request->check_deadline();
}

LeaseLink::LeaseLink(LeaseKind kind,
                     std::shared_ptr<ControlBlock> control,
                     std::weak_ptr<FrameSubscription> subscription) noexcept
    : subscription_{std::move(subscription)}, control_{std::move(control)}, kind_{kind}
{
}

void LeaseLink::release() noexcept
{
  close_subscription();
  if (!released_.exchange(true, std::memory_order_acq_rel)) {
    control_->post_release();
  }
}

void LeaseLink::close_subscription() noexcept
{
  if (const auto subscription = subscription_.lock()) {
    subscription->close();
  }
}

bool LeaseLink::released() const noexcept
{
  return released_.load(std::memory_order_acquire);
}

LeaseKind LeaseLink::kind() const noexcept
{
  return kind_;
}

}  // namespace venimapping::camera::detail
