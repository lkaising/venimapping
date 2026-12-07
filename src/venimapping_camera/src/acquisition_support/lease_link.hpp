// -----------------------------------------------------------------------------
//  Filename: lease_link.hpp
//
//  Purpose:  Declares the private lease link, the request state, and the request
//            queue that the controller worker shares with each feed and each caller.
//
//  Copyright (C) 2026 Logan Kaising.  All rights reserved.
// -----------------------------------------------------------------------------

#pragma once

#include <condition_variable>
#include <deque>
#include <utility>

#include "venimapping_camera/acquisition_controller.hpp"
#include "venimapping_camera/types/acquisition_error.hpp"

namespace venimapping::camera::detail {

enum class LeaseKind : std::uint8_t {
  kFeed,
  kGetImage,
};

enum class RequestOutcome : std::uint8_t {
  kPending,
  kDelivered,
  kAbandoned,
};

// The result of a check point. A stop has no error: the request already has
// kDeadlinePassed, or it gets kFeedClosed.
enum class CheckPoint : std::uint8_t {
  kContinue,
  kExpired,
  kShutdown,
};

// The kRequestBusy error for a second request of one kind. Phase 1 allows one open feed
// and one outstanding get image.
[[nodiscard]] inline Error busy_error(LeaseKind kind)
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

// One request. The caller and the worker share it, so a caller that waits while the
// controller is destroyed still reads valid memory. Only one transition leaves kPending,
// and the side that makes it owns the cleanup.
struct RequestState {
  RequestState(LeaseKind lease_kind,
               std::size_t queue_capacity,
               std::chrono::steady_clock::time_point request_deadline)
      : kind{lease_kind}, capacity{queue_capacity}, deadline{request_deadline}
  {
  }

  RequestState(const RequestState&) = delete;
  RequestState(RequestState&&) = delete;
  RequestState& operator=(const RequestState&) = delete;
  RequestState& operator=(RequestState&&) = delete;
  ~RequestState() = default;

  const LeaseKind kind;
  const std::size_t capacity;
  const std::chrono::steady_clock::time_point deadline;

  std::mutex mutex;
  std::condition_variable changed;
  // Guarded by mutex.
  RequestOutcome outcome = RequestOutcome::kPending;
  std::optional<Expected<Feed>> result;
};

// A completion after the deadline gives kDeadlinePassed, so the result never arrives late.
inline void complete_request(RequestState& request, Error error)
{
  {
    const std::lock_guard lock{request.mutex};
    if (request.outcome != RequestOutcome::kPending) {
      return;
    }
    if (std::chrono::steady_clock::now() >= request.deadline) {
      request.outcome = RequestOutcome::kAbandoned;
    } else {
      request.outcome = RequestOutcome::kDelivered;
      request.result.emplace(std::unexpected(std::move(error)));
    }
  }
  request.changed.notify_all();
}

// The check point of design section 8, "Requests and deadlines". A shutdown stops each
// start sequence. Otherwise the request stops when it is abandoned or its deadline has
// passed. A passed deadline abandons a pending request and wakes its caller.
[[nodiscard]] inline CheckPoint check_point(RequestState* request, bool stop_requested)
{
  if (stop_requested) {
    return CheckPoint::kShutdown;
  }
  // A recovery with no request has no deadline, but the shutdown check above still applies.
  if (request == nullptr) {
    return CheckPoint::kContinue;
  }
  bool abandoned_now = false;
  {
    const std::lock_guard lock{request->mutex};
    if (request->outcome == RequestOutcome::kAbandoned) {
      return CheckPoint::kExpired;
    }
    if (std::chrono::steady_clock::now() < request->deadline) {
      return CheckPoint::kContinue;
    }
    if (request->outcome == RequestOutcome::kPending) {
      request->outcome = RequestOutcome::kAbandoned;
      abandoned_now = true;
    }
  }
  if (abandoned_now) {
    request->changed.notify_all();
  }
  return CheckPoint::kExpired;
}

// The worker queue. Each lease link holds it too, so a release can outlive the controller.
class RequestQueue final {
 public:
  // What woke the worker. A stop leaves the requests queued for the shutdown steps.
  struct Wake {
    bool stop = false;
    bool releases = false;
    std::shared_ptr<RequestState> request;
  };

  RequestQueue() = default;
  RequestQueue(const RequestQueue&) = delete;
  RequestQueue(RequestQueue&&) = delete;
  RequestQueue& operator=(const RequestQueue&) = delete;
  RequestQueue& operator=(RequestQueue&&) = delete;
  ~RequestQueue() = default;

  // False once the queue is closed. The caller then returns kFeedClosed itself.
  [[nodiscard]] bool post(std::shared_ptr<RequestState> request)
  {
    {
      const std::lock_guard lock{mutex_};
      if (closed_) {
        return false;
      }
      requests_.push_back(std::move(request));
    }
    wake_.notify_one();
    return true;
  }

  // The release names no link. The worker removes each link whose released flag is set,
  // so a release needs no allocation inside the noexcept Feed::close(). A release to a
  // closed queue does nothing, so a Feed that outlives the controller releases safely.
  void post_release() noexcept
  {
    {
      const std::lock_guard lock{mutex_};
      if (closed_) {
        return;
      }
      release_pending_ = true;
    }
    wake_.notify_one();
  }

  void request_stop() noexcept
  {
    {
      const std::lock_guard lock{mutex_};
      stop_requested_ = true;
    }
    wake_.notify_one();
  }

  [[nodiscard]] bool stop_requested() const
  {
    const std::lock_guard lock{mutex_};
    return stop_requested_;
  }

  // Completes each request that no worker took, in the queue lock. The queue stays open
  // until shutdown step 5.
  void fail_pending(const Error& error)
  {
    const std::lock_guard lock{mutex_};
    complete_all(error);
  }

  // Completes each request that no worker took and closes the queue, in one queue lock.
  // Each later post fails, so no request can wait in a queue that no worker reads.
  void close_and_fail(const Error& error)
  {
    const std::lock_guard lock{mutex_};
    closed_ = true;
    release_pending_ = false;
    complete_all(error);
  }

  // The predicate includes each flag, so a notify before the wait is not lost.
  [[nodiscard]] Wake wait_until(std::chrono::steady_clock::time_point until)
  {
    std::unique_lock lock{mutex_};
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

 private:
  // Caller holds mutex_. The request mutex comes after the queue mutex, and no path takes
  // them in the other order.
  void complete_all(const Error& error)
  {
    for (const auto& request : requests_) {
      complete_request(*request, error);
    }
    requests_.clear();
  }

  mutable std::mutex mutex_;
  std::condition_variable wake_;
  std::deque<std::shared_ptr<RequestState>> requests_;
  bool stop_requested_ = false;
  bool release_pending_ = false;
  bool closed_ = false;
};

// The lease identity. The Feed and the worker each hold one shared pointer to it. It has
// no mutex and no raw pointer: a close path locks the weak pointer, so it makes no call on
// a subscription that the Feed has destroyed, and the released flag is atomic.
class LeaseLink final {
 public:
  LeaseLink(LeaseKind kind,
            std::shared_ptr<RequestQueue> queue,
            std::weak_ptr<FrameSubscription> subscription) noexcept
      : subscription_{std::move(subscription)}, queue_{std::move(queue)}, kind_{kind}
  {
  }

  LeaseLink(const LeaseLink&) = delete;
  LeaseLink(LeaseLink&&) = delete;
  LeaseLink& operator=(const LeaseLink&) = delete;
  LeaseLink& operator=(LeaseLink&&) = delete;
  ~LeaseLink() = default;

  // Feed::close(). The subscription closes first, so the worker never reads released as
  // true while the subscription is still open. Only the call that sets released posts the
  // release, so a link posts at most one, also for two concurrent calls.
  void release() noexcept
  {
    close_subscription();
    if (!released_.exchange(true, std::memory_order_acq_rel)) {
      queue_->post_release();
    }
  }

  // Shutdown step 2. Leaves released false, so the later Feed::close() still posts its
  // release. The exiting worker does not read it, and a closed queue drops it.
  void close_subscription() noexcept
  {
    if (const std::shared_ptr<FrameSubscription> subscription = subscription_.lock()) {
      subscription->close();
    }
  }

  [[nodiscard]] bool released() const noexcept
  {
    return released_.load(std::memory_order_acquire);
  }

  [[nodiscard]] LeaseKind kind() const noexcept { return kind_; }

 private:
  const std::weak_ptr<FrameSubscription> subscription_;
  std::atomic<bool> released_{false};
  const std::shared_ptr<RequestQueue> queue_;
  const LeaseKind kind_;
};

}  // namespace venimapping::camera::detail
