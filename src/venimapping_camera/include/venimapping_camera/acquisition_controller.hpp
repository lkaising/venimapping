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

// See design section 8 for the FrameStart selector and the driver format gate.
struct AcquisitionProfile {
  std::string pixel_format;
  std::int64_t width = 0;
  std::int64_t height = 0;
  std::string trigger_mode;
  bool frame_rate_enable = false;
  double frame_rate_hz = 0.0;
  double exposure_time_us = 0.0;
  std::vector<std::string> allowed_formats;
};

struct ControllerOptions {
  AcquisitionProfile profile;
  // Idle stream time after the last release, 0 ms or more. A positive value keeps a
  // streaming stream running for a warm get image (design sections 8 and 15, L6).
  std::chrono::milliseconds linger{0};
};

struct FeedOptions {
  // Capacity 1 to 4. The deadline starts at call entry (design section 8).
  std::size_t capacity = 1;
  std::chrono::milliseconds deadline{5000};
};

struct GetImageOptions {
  // Covers the queue wait, the start sequence, and frame acceptance, not the later
  // stream_stop (design sections 8 and 9).
  std::chrono::milliseconds deadline{2000};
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

// Status and error rules follow design sections 8 and 9.
struct ControllerStatus {
  StreamState state = StreamState::kIdle;
  std::uint32_t leases = 0;
  std::uint32_t epoch = 0;
  std::optional<Error> last_error;
  std::optional<Error> last_reconciliation;
};

// Sole persistent subscription owner. A Feed may outlive its controller (design section 8).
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

// The worker calls both ports. Keep both alive until controller destruction (design section 8).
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

  // Worker initialization and overlapping shutdown follow design section 8.
  [[nodiscard]] Expected<void> start(WorkerInit init);

  // Any thread, idempotent; awaits worker exit except on worker thread (design section 8).
  void shutdown() noexcept;

  // Any thread. See design sections 8 and 9 for deadlines and refusals.
  [[nodiscard]] Expected<Feed> feed_open(const FeedOptions& options);

  // Any thread. A returned frame came after the request and was accepted before the
  // deadline. Expiry gives kDeadlinePassed. Refusals, shutdown, and stream errors give
  // the other codes of design section 9.
  [[nodiscard]] Expected<ImageFrame> get_image(const GetImageOptions& options);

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
