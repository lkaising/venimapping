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

enum class CheckPoint : std::uint8_t {
  kContinue,
  kExpired,
  kShutdown,
};

[[nodiscard]] Error busy_error(LeaseKind kind);

[[nodiscard]] Error feed_closed_error();

// Shared by caller and worker; only one transition leaves kPending.
struct RequestState {
  RequestState(LeaseKind lease_kind,
               std::size_t queue_capacity,
               std::chrono::steady_clock::time_point request_deadline) noexcept;

  [[nodiscard]] Expected<Feed> wait();
  void deliver(Expected<Feed> value);
  void complete(Error error);
  [[nodiscard]] CheckPoint check_deadline();
  // The worker records R before subscribe, so a get image skips frames in flight at the
  // request (design section 8, "Get image").
  void record_cutoff(std::uint64_t frames_received);
  [[nodiscard]] std::uint64_t cutoff();

  const LeaseKind kind;
  const std::size_t capacity;
  const std::chrono::steady_clock::time_point deadline;

  std::mutex mutex;
  std::condition_variable changed;
  // Guarded by mutex.
  RequestOutcome outcome = RequestOutcome::kPending;
  std::optional<Expected<Feed>> result;
  std::uint64_t receive_cutoff = 0;
};

[[nodiscard]] CheckPoint check_point(RequestState* request, bool stop_requested);

// Feed and worker own the link. The link holds a weak reference to the subscription.
class LeaseLink final {
 public:
  LeaseLink(LeaseKind kind,
            std::shared_ptr<ControlBlock> control,
            std::weak_ptr<FrameSubscription> subscription) noexcept;

  // Closes subscription before atomic released_ exchange; posts release at most once.
  void release() noexcept;
  void close_subscription() noexcept;

  [[nodiscard]] bool released() const noexcept;
  [[nodiscard]] LeaseKind kind() const noexcept;

 private:
  const std::weak_ptr<FrameSubscription> subscription_;
  std::atomic<bool> released_{false};
  const std::shared_ptr<ControlBlock> control_;
  const LeaseKind kind_;
};

}  // namespace venimapping::camera::detail
