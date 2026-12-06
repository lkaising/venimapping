// -----------------------------------------------------------------------------
//  Filename: vimbax_frame_source.hpp
//
//  Purpose:  Declares the frame source adapter over the Vimba X driver image_raw topic.
//
//  Copyright (C) 2026 Logan Kaising.  All rights reserved.
// -----------------------------------------------------------------------------

#pragma once

#include "rclcpp/node.hpp"

#include "venimapping_camera/frame_source.hpp"

namespace venimapping::camera {

// Stop and join the node's executor before destruction. See design section 7.
class VimbaXFrameSource final : public FrameSource {
 public:
  // The node must outlive the adapter. See design section 7.
  [[nodiscard]] static Expected<std::unique_ptr<VimbaXFrameSource>> create(
      rclcpp::Node& node,
      const std::string& camera_namespace);

  ~VimbaXFrameSource() override;

  VimbaXFrameSource(const VimbaXFrameSource&) = delete;
  VimbaXFrameSource(VimbaXFrameSource&&) = delete;
  VimbaXFrameSource& operator=(const VimbaXFrameSource&) = delete;
  VimbaXFrameSource& operator=(VimbaXFrameSource&&) = delete;

  [[nodiscard]] Expected<std::unique_ptr<FrameSubscription>> subscribe(
      const SubscribeOptions& options) override;
  [[nodiscard]] std::size_t matched_publishers() const override;
  [[nodiscard]] EpochStart open_admission(std::uint8_t significant_bits) override;
  void close_admission() noexcept override;
  [[nodiscard]] FrameSourceStats stats() const override;

 private:
  struct Impl;

  explicit VimbaXFrameSource(std::unique_ptr<Impl> impl) noexcept;

  std::unique_ptr<Impl> impl_;
};

}  // namespace venimapping::camera
