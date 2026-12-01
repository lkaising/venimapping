// -----------------------------------------------------------------------------
//  Filename: image_frame.cpp
//
//  Purpose:  Implements the frame layout check and the shared frame block.
//
//  Copyright (C) 2026 Logan Kaising.  All rights reserved.
// -----------------------------------------------------------------------------

#include "venimapping_camera/image_frame.hpp"

#include <format>

#include "venimapping_camera/types/acquisition_error.hpp"

namespace venimapping::camera {

namespace {

[[nodiscard]] Expected<void> check_layout(const ImageFrameFields& fields,
                                          std::size_t payload_size)
{
  if (fields.width == 0 || fields.height == 0) {
    return std::unexpected(acquisition_error(
        AcquisitionCode::kInvalidArgument,
        std::format("frame layout {} x {} has a zero dimension", fields.width, fields.height)));
  }

  // A 32-bit product wraps for large layouts and would hide a short payload.
  const std::uint64_t required_bytes = static_cast<std::uint64_t>(fields.step) * fields.height;
  if (required_bytes > payload_size) {
    return std::unexpected(acquisition_error(
        AcquisitionCode::kInvalidArgument,
        std::format("frame layout step {} x height {} needs {} bytes, the payload has {}",
                    fields.step,
                    fields.height,
                    required_bytes,
                    payload_size)));
  }

  return {};
}

}  // namespace

Expected<ImageFrame> ImageFrame::create(ImageFrameFields fields,
                                        std::shared_ptr<const void> owner,
                                        std::span<const std::byte> pixels)
{
  return stage(std::move(fields), std::move(owner), pixels)
      .transform([](std::shared_ptr<Block> block) { return ImageFrame{std::move(block)}; });
}

auto ImageFrame::stage(ImageFrameFields fields,
                       std::shared_ptr<const void> owner,
                       std::span<const std::byte> pixels) -> Expected<std::shared_ptr<Block>>
{
  if (auto layout_check = check_layout(fields, pixels.size()); !layout_check) {
    return std::unexpected(std::move(layout_check).error());
  }

  return std::make_shared<Block>(Block{
      .fields = std::move(fields),
      .owner = std::move(owner),
      .pixels = pixels,
  });
}

}  // namespace venimapping::camera
