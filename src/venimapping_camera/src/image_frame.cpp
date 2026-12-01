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

Expected<ImageFrame> ImageFrame::create(ImageFrameFields fields,
                                        std::shared_ptr<const void> owner,
                                        std::span<const std::byte> pixels)
{
  auto staged = stage(std::move(fields), std::move(owner), pixels);
  if (!staged) {
    return std::unexpected(std::move(staged).error());
  }
  return ImageFrame{std::shared_ptr<const Block>{std::move(*staged)}};
}

auto ImageFrame::stage(ImageFrameFields fields,
                       std::shared_ptr<const void> owner,
                       std::span<const std::byte> pixels) -> Expected<std::shared_ptr<Block>>
{
  if (fields.width == 0 || fields.height == 0) {
    return std::unexpected(acquisition_error(
        AcquisitionCode::kInvalidArgument,
        std::format("frame layout {} x {} has a zero dimension", fields.width, fields.height)));
  }

  // A 32-bit product wraps for large layouts and would hide a short payload.
  const std::uint64_t required = static_cast<std::uint64_t>(fields.step) * fields.height;
  if (required > pixels.size()) {
    return std::unexpected(acquisition_error(
        AcquisitionCode::kInvalidArgument,
        std::format("frame layout step {} x height {} needs {} bytes, the payload has {}",
                    fields.step, fields.height, required, pixels.size())));
  }

  return std::make_shared<Block>(Block{
      .fields = std::move(fields), .owner = std::move(owner), .pixels = pixels});
}

}  // namespace venimapping::camera
