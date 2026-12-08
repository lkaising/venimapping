// -----------------------------------------------------------------------------
//  Filename: stream_formats.hpp
//
//  Purpose:  Defines the driver gate formats that this camera offers and their bit depth.
//
//  Copyright (C) 2026 Logan Kaising.  All rights reserved.
// -----------------------------------------------------------------------------

#pragma once

#include <cstdint>
#include <optional>
#include <string_view>

namespace venimapping::camera::acquisition_support {

// Only these camera formats pass the driver start gate; Mono12 publishes as mono16.
[[nodiscard]] constexpr std::optional<std::uint8_t> significant_bits(
    std::string_view pixel_format) noexcept
{
  if (pixel_format == "Mono8") {
    return std::uint8_t{8};
  }
  if (pixel_format == "Mono12") {
    return std::uint8_t{12};
  }
  return std::nullopt;
}

}  // namespace venimapping::camera::acquisition_support
