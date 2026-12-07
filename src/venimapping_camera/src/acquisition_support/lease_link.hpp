// -----------------------------------------------------------------------------
//  Filename: lease_link.hpp
//
//  Purpose:  Declares the private lease link and the request state that the controller
//            worker shares with each feed and each caller, and the check point.
//
//  Copyright (C) 2026 Logan Kaising.  All rights reserved.
// -----------------------------------------------------------------------------

#pragma once

#include <condition_variable>

#include "venimapping_camera/acquisition_controller.hpp"

namespace venimapping::camera::detail {

class ControlBlock;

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
[[nodiscard]] Error busy_error(LeaseKind kind);

// The result of a request after a shutdown started or after WorkerInit failed.
[[nodiscard]] Error feed_closed_error();

// One request. The caller and the worker share it, so a caller that waits while the
// controller is destroyed still reads valid memory. Only one transition leaves kPending,
// and the side that makes it owns the cleanup.
struct RequestState {
  RequestState(LeaseKind lease_kind,
               std::size_t queue_capacity,
               std::chrono::steady_clock::time_point request_deadline);

  RequestState(const RequestState&) = delete;
  RequestState(RequestState&&) = delete;
  RequestState& operator=(const RequestState&) = delete;
  RequestState& operator=(RequestState&&) = delete;
  ~RequestState() = default;

  // The caller. Waits until the request leaves kPending or the deadline passes. At the
  // deadline, the caller abandons the request and returns kDeadlinePassed.
  [[nodiscard]] Expected<Feed> wait();
  // The worker. The deadline check and the kDelivered transition share one locked section.
  // An undelivered Feed goes away after the unlock and posts its release.
  void deliver(Feed feed);
  // A completion after the deadline gives kDeadlinePassed, so the result never arrives late.
  void complete(Error error);
  // The request part of a check point. A passed deadline abandons a pending request and
  // wakes its caller.
  [[nodiscard]] CheckPoint check_deadline();

  const LeaseKind kind;
  const std::size_t capacity;
  const std::chrono::steady_clock::time_point deadline;

  std::mutex mutex;
  std::condition_variable changed;
  // Guarded by mutex.
  RequestOutcome outcome = RequestOutcome::kPending;
  std::optional<Expected<Feed>> result;
};

// The check point of design section 8, "Requests and deadlines". A shutdown stops each
// start sequence. Otherwise the request stops when it is abandoned or its deadline has
// passed.
[[nodiscard]] CheckPoint check_point(RequestState* request, bool stop_requested);

// The lease identity. The Feed and the worker each hold one shared pointer to it. It has
// no mutex and no raw pointer: a close path locks the weak pointer, so it makes no call on
// a subscription that the Feed has destroyed, and the released flag is atomic.
class LeaseLink final {
 public:
  LeaseLink(LeaseKind kind,
            std::shared_ptr<ControlBlock> control,
            std::weak_ptr<FrameSubscription> subscription) noexcept;

  LeaseLink(const LeaseLink&) = delete;
  LeaseLink(LeaseLink&&) = delete;
  LeaseLink& operator=(const LeaseLink&) = delete;
  LeaseLink& operator=(LeaseLink&&) = delete;
  ~LeaseLink() = default;

  // Feed::close(). The subscription closes first, so the worker never reads released as
  // true while the subscription is still open. Only the call that sets released posts the
  // release, so a link posts at most one, also for two concurrent calls.
  void release() noexcept;

  // Shutdown step 2. Leaves released false, so the later Feed::close() still posts its
  // release. The exiting worker does not read it, and a closed queue drops it.
  void close_subscription() noexcept;

  [[nodiscard]] bool released() const noexcept;
  [[nodiscard]] LeaseKind kind() const noexcept;

 private:
  const std::weak_ptr<FrameSubscription> subscription_;
  std::atomic<bool> released_{false};
  // Holds the request queue, so a release can outlive the controller.
  const std::shared_ptr<ControlBlock> control_;
  const LeaseKind kind_;
};

}  // namespace venimapping::camera::detail
