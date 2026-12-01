// -----------------------------------------------------------------------------
//  Filename: image_frame.hpp
//
//  Purpose:  Defines the immutable image frame that shares the received payload.
//
//  Copyright (C) 2026 Logan Kaising.  All rights reserved.
// -----------------------------------------------------------------------------

#pragma once

#include <memory>
#include <span>

#include "venimapping_camera/types/expected.hpp"

namespace venimapping::camera {

namespace frame_support {
class FrameFanout;
}  // namespace frame_support

struct ImageFrameFields {
  std::uint32_t width = 0;
  std::uint32_t height = 0;
  std::uint32_t step = 0;
  std::string encoding;
  bool is_bigendian = false;
  std::string tf_frame;
  std::uint8_t significant_bits = 0;
  std::int64_t host_stamp_ns = 0;
  std::uint64_t receive_seq = 0;
  std::uint32_t stream_epoch = 0;
};

// Copies share one block, so a copy costs one reference count and no pixel copy.
// Keep a copy alive while you use a string reference or the pixel span.
class ImageFrame final {
 public:
  // The frame retains owner and reads pixels without copying the bytes.
  // Make sure the span stays valid while a frame copy holds it.
  [[nodiscard]] static Expected<ImageFrame> create(ImageFrameFields fields,
                                                   std::shared_ptr<const void> owner,
                                                   std::span<const std::byte> pixels);

  [[nodiscard]] std::uint32_t width() const noexcept { return block_->fields.width; }
  [[nodiscard]] std::uint32_t height() const noexcept { return block_->fields.height; }
  [[nodiscard]] std::uint32_t step() const noexcept { return block_->fields.step; }
  // encoding() and tf_frame() return references, because a string copy can throw
  // in a noexcept accessor.
  [[nodiscard]] const std::string& encoding() const noexcept { return block_->fields.encoding; }
  [[nodiscard]] bool is_bigendian() const noexcept { return block_->fields.is_bigendian; }
  [[nodiscard]] const std::string& tf_frame() const noexcept { return block_->fields.tf_frame; }
  [[nodiscard]] std::uint8_t significant_bits() const noexcept
  {
    return block_->fields.significant_bits;
  }
  [[nodiscard]] std::int64_t host_stamp_ns() const noexcept { return block_->fields.host_stamp_ns; }
  [[nodiscard]] std::uint64_t receive_seq() const noexcept { return block_->fields.receive_seq; }
  [[nodiscard]] std::uint32_t stream_epoch() const noexcept { return block_->fields.stream_epoch; }
  [[nodiscard]] std::span<const std::byte> pixels() const noexcept { return block_->pixels; }

 private:
  // FrameFanout sets the epoch and bit depth on a staged block before it publishes the frame.
  friend class frame_support::FrameFanout;

  struct Block {
    ImageFrameFields fields;
    std::shared_ptr<const void> owner;
    std::span<const std::byte> pixels;
  };

  // Validates and allocates before the fan-out lock, so the lock section does not allocate.
  [[nodiscard]] static Expected<std::shared_ptr<Block>> stage(ImageFrameFields fields,
                                                              std::shared_ptr<const void> owner,
                                                              std::span<const std::byte> pixels);

  explicit ImageFrame(std::shared_ptr<const Block> block) noexcept : block_{std::move(block)} {}

  std::shared_ptr<const Block> block_;
};

}  // namespace venimapping::camera
