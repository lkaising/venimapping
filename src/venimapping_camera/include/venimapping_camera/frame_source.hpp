// -----------------------------------------------------------------------------
//  Filename: frame_source.hpp
//
//  Purpose:  Defines the frame source and frame subscription ports and their stats.
//
//  Copyright (C) 2026 Logan Kaising.  All rights reserved.
// -----------------------------------------------------------------------------

#pragma once

#include <chrono>

#include "venimapping_camera/image_frame.hpp"

namespace venimapping::camera {

struct SubscribeOptions {
  // Valid values are 1 to 4. A full queue evicts its oldest frame. The default of 1
  // keeps only the newest pending frame, because newer frames have priority.
  std::size_t capacity = 1;
};

struct FrameSubscriptionStats {
  std::uint64_t frames_delivered = 0;
  std::uint64_t queue_evictions = 0;
  std::uint64_t frames_cleared = 0;
};

struct EpochStart {
  std::uint32_t epoch = 0;
  std::int64_t boundary_ns = 0;
};

struct FrameSourceStats {
  std::uint64_t frames_received = 0;
  std::uint64_t frames_admitted = 0;
  std::uint64_t discarded_layout = 0;
  std::uint64_t discarded_stamp_basis = 0;
  std::uint64_t discarded_admission = 0;
  std::uint64_t callback_ns_max = 0;
  std::uint64_t callback_ns_total = 0;
  // Empty when the RMW has no message_lost event support. Otherwise it starts at zero.
  std::optional<std::uint64_t> transport_lost;
  std::optional<std::chrono::steady_clock::time_point> last_admitted;
  std::uint32_t current_epoch = 0;
  bool admission_open = false;
};

// A pull on a closed subscription returns kFeedClosed.
// The first pull on an open subscription binds the consumer thread.
// A pull on an open subscription from another thread returns kWrongThread.
// A timeout or an empty try_take is a successful empty optional, not an error.
class FrameSubscription {
 public:
  FrameSubscription(const FrameSubscription&) = delete;
  FrameSubscription(FrameSubscription&&) = delete;
  FrameSubscription& operator=(const FrameSubscription&) = delete;
  FrameSubscription& operator=(FrameSubscription&&) = delete;
  virtual ~FrameSubscription() = default;

  [[nodiscard]] virtual Expected<std::optional<ImageFrame>> take(
      std::chrono::milliseconds timeout) = 0;
  [[nodiscard]] virtual Expected<std::optional<ImageFrame>> try_take() = 0;
  virtual void close() noexcept = 0;
  [[nodiscard]] virtual FrameSubscriptionStats stats() const = 0;

 protected:
  FrameSubscription() = default;
};

// Each method is safe to call from any thread.
class FrameSource {
 public:
  FrameSource(const FrameSource&) = delete;
  FrameSource(FrameSource&&) = delete;
  FrameSource& operator=(const FrameSource&) = delete;
  FrameSource& operator=(FrameSource&&) = delete;
  virtual ~FrameSource() = default;

  [[nodiscard]] virtual Expected<std::unique_ptr<FrameSubscription>> subscribe(
      const SubscribeOptions& options) = 0;
  [[nodiscard]] virtual std::size_t matched_publishers() const = 0;
  [[nodiscard]] virtual EpochStart open_admission(std::uint8_t significant_bits) = 0;
  virtual void close_admission() noexcept = 0;
  [[nodiscard]] virtual FrameSourceStats stats() const = 0;

 protected:
  FrameSource() = default;
};

}  // namespace venimapping::camera
