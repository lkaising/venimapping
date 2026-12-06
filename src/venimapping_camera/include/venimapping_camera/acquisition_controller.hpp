// -----------------------------------------------------------------------------
//  Filename: acquisition_controller.hpp
//
//  Purpose:  Declares the acquisition controller, its options and status, and the
//            feed that owns one frame subscription.
//
//  Copyright (C) 2026 Logan Kaising.  All rights reserved.
// -----------------------------------------------------------------------------

#pragma once

#include <chrono>
#include <cstddef>
#include <cstdint>
#include <functional>
#include <memory>
#include <optional>
#include <string>
#include <vector>

#include "venimapping_camera/camera_gateway.hpp"
#include "venimapping_camera/frame_source.hpp"
#include "venimapping_camera/image_frame.hpp"
#include "venimapping_camera/types/error.hpp"
#include "venimapping_camera/types/expected.hpp"

namespace venimapping::camera {

class AcquisitionController;

namespace detail {
// Private, src/acquisition_support/lease_link.hpp.
class LeaseLink;
// Private, src/acquisition_support/controller_test_access.hpp.
class ControllerTestAccess;
}  // namespace detail

// The values that the start sequence reads back and corrects. The bring-up file
// acquisition_profile.yaml gives them. The driver settings file loads the same values
// on each open, but a failed load only logs an error, so the controller checks them.
struct AcquisitionProfile {
  std::string pixel_format;
  std::int64_t width = 0;
  std::int64_t height = 0;
  // Read and written under TriggerSelector FrameStart, because TriggerMode applies to
  // the current selector and camera_status() moves it.
  std::string trigger_mode;
  bool frame_rate_enable = false;
  double frame_rate_hz = 0.0;
  double exposure_time_us = 0.0;
  // Each entry must be on the driver start gate. A stream_start at a format off the
  // gate returns -18 and leaves the driver wedged in kStarting.
  std::vector<std::string> allowed_formats;
};

struct ControllerOptions {
  AcquisitionProfile profile;
  // Idle stream time after the last release. create() accepts only 0, because this
  // controller stops the stream at the last release.
  std::chrono::milliseconds linger{0};
};

struct FeedOptions {
  // 1 to 4. FrameSource::subscribe returns kInvalidArgument outside that range.
  std::size_t capacity = 1;
  // One absolute deadline from the call time. Without it, a camera that does not answer
  // blocks a cold feed_open for about 50 s of gateway timeouts.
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

struct ControllerStatus {
  StreamState state = StreamState::kIdle;
  std::uint32_t leases = 0;
  // The last EpochStart::epoch, 0 before the first.
  std::uint32_t epoch = 0;
  // The first error of the last failed operation. A corrective write error stays here
  // also when the second readback matches, because a timed-out setter can still apply.
  std::optional<Error> last_error;
  // The error of the last reconciliation or confirmation stop. Empty after a successful
  // reconciliation stop.
  std::optional<Error> last_reconciliation;
};

// Owns one frame subscription alone. Move-only. A Feed can outlive its controller:
// it then acts as a closed subscription, and its lease release does nothing.
class Feed final {
 public:
  // The source becomes empty. The subscription object does not move, so the pointer
  // that the worker holds in the lease link stays valid.
  Feed(Feed&& other) noexcept;
  // Closes this Feed first, then takes the source. The old lease is released once.
  Feed& operator=(Feed&& other) noexcept;
  Feed(const Feed&) = delete;
  Feed& operator=(const Feed&) = delete;
  // Runs close() before the subscription goes away.
  ~Feed();

  // An empty result is a timeout, also during an outage or a wedge. status() shows why.
  // The first pull binds the consumer thread. An empty Feed returns kFeedClosed.
  [[nodiscard]] Expected<std::optional<ImageFrame>> take(std::chrono::milliseconds timeout);
  [[nodiscard]] Expected<std::optional<ImageFrame>> try_take();
  // Closes the subscription and posts the lease release at most once. It does not wait
  // for stream_stop, so any thread can call it.
  void close() noexcept;
  // Zeros on an empty Feed.
  [[nodiscard]] FrameSubscriptionStats stats() const;

 private:
  friend class AcquisitionController;

  Feed(std::unique_ptr<FrameSubscription> subscription,
       std::shared_ptr<detail::LeaseLink> link) noexcept;

  std::unique_ptr<FrameSubscription> subscription_;
  // The lease release and the shutdown close path. See design section 8.
  std::shared_ptr<detail::LeaseLink> link_;
};

// Decides when the driver stream starts and stops, checks the camera profile before each
// start, and recovers from start and stop failures. One worker thread makes every gateway
// call and every FrameSource call, so stream and feature calls never overlap.
//
// Not copyable and not movable, because the worker thread holds a pointer to it. The
// composition root keeps the gateway and the frame source alive until the controller
// is destroyed.
class AcquisitionController final {
 public:
  // Runs first on the worker thread. The composition root binds the gateway thread here,
  // so this header needs no ROS type. It must return in bounded time, because start()
  // and shutdown() wait for it.
  using WorkerInit = std::function<Expected<void>()>;

  // Fails with kInvalidArgument for a bad option, and with kFormatNotStreamable if an
  // allowed format is not on the driver gate. Starts no thread.
  [[nodiscard]] static Expected<std::unique_ptr<AcquisitionController>> create(
      CameraGateway& gateway,
      FrameSource& frames,
      ControllerOptions options);

  AcquisitionController(const AcquisitionController&) = delete;
  AcquisitionController(AcquisitionController&&) = delete;
  AcquisitionController& operator=(const AcquisitionController&) = delete;
  AcquisitionController& operator=(AcquisitionController&&) = delete;

  // Runs shutdown(). Do not destroy the controller on the worker thread or while another
  // thread runs start().
  ~AcquisitionController();

  // Starts the worker. The worker runs init first. Returns the init result,
  // kInvalidArgument for a second call or an empty init, or kFeedClosed after shutdown
  // started. A shutdown() during init gives kFeedClosed also if init succeeded.
  // A failed or shut-down start returns only after the worker has exited.
  [[nodiscard]] Expected<void> start(WorkerInit init);

  // Idempotent. Any thread. On the worker thread it only requests the stop. Elsewhere it
  // returns after the worker has exited, or at once if no worker started. Each waiting
  // or queued request returns kFeedClosed.
  void shutdown() noexcept;

  // Any thread. Waits until the worker delivers the Feed or the deadline passes. A request
  // made before start() waits in the queue. Phase 1 allows one open feed, so a second
  // one returns kRequestBusy.
  [[nodiscard]] Expected<Feed> feed_open(const FeedOptions& options);

  // Any thread. The only way a consumer sees an outage, a stall, a fault, or a wedge,
  // because take() stays empty in those states.
  [[nodiscard]] ControllerStatus status() const;

 private:
  // The only test seam. Its header is private, so a consumer outside the package cannot
  // reach it.
  friend class detail::ControllerTestAccess;

  struct Impl;

  explicit AcquisitionController(std::unique_ptr<Impl> impl) noexcept;

  // Only the controller builds a Feed, because the Feed and the worker share its link.
  [[nodiscard]] static Feed make_feed(std::unique_ptr<FrameSubscription> subscription,
                                      std::shared_ptr<detail::LeaseLink> link) noexcept;

  std::unique_ptr<Impl> impl_;
  // Runs on the start thread with no controller lock held. Empty in production.
  std::function<void()> before_init_wait_;
};

}  // namespace venimapping::camera
