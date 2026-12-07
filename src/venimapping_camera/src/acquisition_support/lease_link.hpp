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

  RequestState(const RequestState&) = delete;
  RequestState(RequestState&&) = delete;
  RequestState& operator=(const RequestState&) = delete;
  RequestState& operator=(RequestState&&) = delete;
  ~RequestState() = default;

  [[nodiscard]] Expected<Feed> wait();
  // Checks deadline under mutex; destroys an undelivered Feed after unlock.
  void deliver(Feed feed);
  void complete(Error error);
  [[nodiscard]] CheckPoint check_deadline();

  const LeaseKind kind;
  const std::size_t capacity;
  const std::chrono::steady_clock::time_point deadline;

  std::mutex mutex;
  std::condition_variable changed;
  // Guarded by mutex.
  RequestOutcome outcome = RequestOutcome::kPending;
  std::optional<Expected<Feed>> result;

 private:
  void finish(Expected<Feed> value);
};

[[nodiscard]] CheckPoint check_point(RequestState* request, bool stop_requested);

// Lock-free lease identity shared by Feed and worker via weak_ptr and atomic released_.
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

  // Closes subscription before atomic released_ exchange; posts release at most once.
  void release() noexcept;

  // Shutdown step 2: closes subscription without setting released_.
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
