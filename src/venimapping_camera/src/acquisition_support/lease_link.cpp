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

namespace {

[[nodiscard]] Error deadline_error()
{
  return acquisition_error(AcquisitionCode::kDeadlinePassed,
                           "the request deadline passed before the request had its result");
}

}  // namespace

Error busy_error(LeaseKind kind)
{
  switch (kind) {
    case LeaseKind::kFeed:
      break;
    case LeaseKind::kGetImage:
      return acquisition_error(AcquisitionCode::kRequestBusy,
                               "a get image is already outstanding; phase 1 allows one get image");
  }
  return acquisition_error(AcquisitionCode::kRequestBusy,
                           "a feed is already open; phase 1 allows one feed");
}

Error feed_closed_error()
{
  return acquisition_error(AcquisitionCode::kFeedClosed,
                           "the acquisition controller has shut down or its WorkerInit failed");
}

// --- RequestState ---------------------------------------------------------------

RequestState::RequestState(LeaseKind lease_kind,
                           std::size_t queue_capacity,
                           std::chrono::steady_clock::time_point request_deadline)
    : kind{lease_kind}, capacity{queue_capacity}, deadline{request_deadline}
{
}

Expected<Feed> RequestState::wait()
{
  std::unique_lock lock{mutex};
  const bool finished = changed.wait_until(lock, deadline, [this] {
    return outcome != RequestOutcome::kPending;
  });
  if (!finished) {
    // The worker sees kAbandoned at its next check point and destroys any Feed it built.
    outcome = RequestOutcome::kAbandoned;
    return std::unexpected(deadline_error());
  }
  if (outcome == RequestOutcome::kAbandoned || !result.has_value()) {
    return std::unexpected(deadline_error());
  }
  return std::move(*result);
}

void RequestState::deliver(Feed feed)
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
      result.emplace(std::move(feed));
    }
  }
  changed.notify_all();
  // An undelivered feed goes away here, outside the request lock, and posts its release.
}

void RequestState::complete(Error error)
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
      result.emplace(std::unexpected(std::move(error)));
    }
  }
  changed.notify_all();
}

CheckPoint RequestState::check_deadline()
{
  bool abandoned_now = false;
  {
    const std::lock_guard lock{mutex};
    if (outcome == RequestOutcome::kAbandoned) {
      return CheckPoint::kExpired;
    }
    if (std::chrono::steady_clock::now() < deadline) {
      return CheckPoint::kContinue;
    }
    if (outcome == RequestOutcome::kPending) {
      outcome = RequestOutcome::kAbandoned;
      abandoned_now = true;
    }
  }
  if (abandoned_now) {
    changed.notify_all();
  }
  return CheckPoint::kExpired;
}

CheckPoint check_point(RequestState* request, bool stop_requested)
{
  if (stop_requested) {
    return CheckPoint::kShutdown;
  }
  // A recovery with no request has no deadline, but the shutdown check above still applies.
  if (request == nullptr) {
    return CheckPoint::kContinue;
  }
  return request->check_deadline();
}

// --- LeaseLink ------------------------------------------------------------------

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
  if (const std::shared_ptr<FrameSubscription> subscription = subscription_.lock()) {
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
