// -----------------------------------------------------------------------------
//  Filename: acquisition_controller.hpp
//
//  Purpose:  Declares the acquisition controller, its options and status, and the
//            feed that owns one frame subscription.
//
//  Copyright (C) 2026 Logan Kaising.  All rights reserved.
// -----------------------------------------------------------------------------

#pragma once

#include <functional>

#include "venimapping_camera/camera_gateway.hpp"
#include "venimapping_camera/frame_source.hpp"

namespace venimapping::camera {

class AcquisitionController;

namespace detail {
class LeaseLink;
class ControllerTestAccess;
class StreamSession;
}  // namespace detail

// Expected camera profile read back and corrected before start (design section 8).
struct AcquisitionProfile {
  std::string pixel_format;
  std::int64_t width = 0;
  std::int64_t height = 0;
  // Under TriggerSelector FrameStart.
  std::string trigger_mode;
  bool frame_rate_enable = false;
  double frame_rate_hz = 0.0;
  double exposure_time_us = 0.0;
  // Must be on the driver start gate (design section 8).
  std::vector<std::string> allowed_formats;
};

struct ControllerOptions {
  AcquisitionProfile profile;
  // Idle time after last release; create() requires 0 in step 5.
  std::chrono::milliseconds linger{0};
};

struct FeedOptions {
  // 1 to 4.
  std::size_t capacity = 1;
  // Caller deadline from call time (design section 8).
  std::chrono::milliseconds deadline{5000};
};

enum class StreamState : std::uint8_t {
  kIdle,
  kStreaming,
  kOutage,
  kConnectionUnknown,
  kStalled,
  kFaulted,
  kWedged,
  kShutDown,
};

// Snapshot of stream state, leases, epoch, and last errors (design sections 8, 9).
struct ControllerStatus {
  StreamState state = StreamState::kIdle;
  std::uint32_t leases = 0;
  std::uint32_t epoch = 0;
  std::optional<Error> last_error;
  std::optional<Error> last_reconciliation;
};

// Move-only sole owner of one FrameSubscription; may outlive controller (design section 8).
class Feed final {
 public:
  Feed(Feed&& other) noexcept;
  Feed& operator=(Feed&& other) noexcept;
  Feed(const Feed&) = delete;
  Feed& operator=(const Feed&) = delete;
  ~Feed();

  // Empty means timeout or no frames; first pull binds consumer thread (design section 7).
  [[nodiscard]] Expected<std::optional<ImageFrame>> take(std::chrono::milliseconds timeout);
  [[nodiscard]] Expected<std::optional<ImageFrame>> try_take();
  // Any thread, idempotent; does not wait for stream_stop.
  void close() noexcept;
  [[nodiscard]] FrameSubscriptionStats stats() const;

 private:
  friend class detail::StreamSession;

  Feed(std::shared_ptr<FrameSubscription> subscription,
       std::shared_ptr<detail::LeaseLink> link) noexcept;

  std::shared_ptr<FrameSubscription> subscription_;
  std::shared_ptr<detail::LeaseLink> link_;
};

// Serializes gateway and FrameSource calls on one worker thread (design section 8).
// Caller keeps gateway and frames alive until destruction.
class AcquisitionController final {
 public:
  // Runs first on worker thread; must return in bounded time (design section 8).
  using WorkerInit = std::function<Expected<void>()>;

  // Validates options without starting a thread (design sections 8, 9).
  [[nodiscard]] static Expected<std::unique_ptr<AcquisitionController>> create(
      CameraGateway& gateway,
      FrameSource& frames,
      ControllerOptions options);

  AcquisitionController(const AcquisitionController&) = delete;
  AcquisitionController(AcquisitionController&&) = delete;
  AcquisitionController& operator=(const AcquisitionController&) = delete;
  AcquisitionController& operator=(AcquisitionController&&) = delete;

  // Runs shutdown(); do not destroy on worker thread or during start().
  ~AcquisitionController();

  // Starts worker; awaits worker exit on error or concurrent shutdown (design section 8).
  [[nodiscard]] Expected<void> start(WorkerInit init);

  // Any thread, idempotent; awaits worker exit except on worker thread (design section 8).
  void shutdown() noexcept;

  // Any thread; waits for delivery or deadline; one open feed in phase 1 (design section 8).
  [[nodiscard]] Expected<Feed> feed_open(const FeedOptions& options);

  // Any thread (design section 8).
  [[nodiscard]] ControllerStatus status() const;

 private:
  friend class detail::ControllerTestAccess;

  struct Impl;

  explicit AcquisitionController(std::unique_ptr<Impl> impl) noexcept;

  std::unique_ptr<Impl> impl_;
  std::function<void()> before_init_wait_;
};

}  // namespace venimapping::camera
