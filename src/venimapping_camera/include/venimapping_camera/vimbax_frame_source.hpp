// -----------------------------------------------------------------------------
//  Filename: vimbax_frame_source.hpp
//
//  Purpose:  Declares the frame source adapter over the Vimba X driver image_raw topic.
//
//  Copyright (C) 2026 Logan Kaising.  All rights reserved.
// -----------------------------------------------------------------------------

#pragma once

#include <cstddef>
#include <cstdint>
#include <memory>
#include <string>

#include "rclcpp/node.hpp"

#include "venimapping_camera/frame_source.hpp"
#include "venimapping_camera/types/expected.hpp"

namespace venimapping::camera {

// Keeps one reader on <namespace>/image_raw for its whole life, so the reader stays
// matched between requests. The QoS is fixed at BEST_EFFORT, KEEP_LAST 2, VOLATILE,
// because a RELIABLE reader can block the driver in publish.
//
// The image and message_lost callbacks run on the thread that spins the node.
// Stop that thread before the adapter is destroyed, because the callbacks use the
// adapter state.
class VimbaXFrameSource final : public FrameSource {
 public:
  // node must outlive the adapter. The reader uses the default callback group of node.
  // Each failure, also an empty camera_namespace, returns kSourceCreateFailed.
  [[nodiscard]] static Expected<std::unique_ptr<VimbaXFrameSource>> create(
      rclcpp::Node& node,
      const std::string& camera_namespace);

  ~VimbaXFrameSource() override;

  // The callbacks keep the address of the adapter state.
  VimbaXFrameSource(const VimbaXFrameSource&) = delete;
  VimbaXFrameSource(VimbaXFrameSource&&) = delete;
  VimbaXFrameSource& operator=(const VimbaXFrameSource&) = delete;
  VimbaXFrameSource& operator=(VimbaXFrameSource&&) = delete;

  [[nodiscard]] Expected<std::unique_ptr<FrameSubscription>> subscribe(
      const SubscribeOptions& options) override;
  // Zero also when the middleware cannot give the count.
  [[nodiscard]] std::size_t matched_publishers() const override;
  [[nodiscard]] EpochStart open_admission(std::uint8_t significant_bits) override;
  void close_admission() noexcept override;
  [[nodiscard]] FrameSourceStats stats() const override;

 private:
  // Defined in the source file, so the installed header names no private type of the package.
  struct Impl;

  explicit VimbaXFrameSource(std::unique_ptr<Impl> impl) noexcept;

  std::unique_ptr<Impl> impl_;
};

}  // namespace venimapping::camera
