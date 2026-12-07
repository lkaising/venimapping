// -----------------------------------------------------------------------------
//  Filename: stream_formats.hpp
//
//  Purpose:  Defines the driver gate formats that this camera offers and their bit depth.
//
//  Copyright (C) 2026 Logan Kaising.  All rights reserved.
// -----------------------------------------------------------------------------

#pragma once

#include <array>
#include <cstdint>
#include <optional>
#include <string_view>

namespace venimapping::camera::acquisition_support {

struct StreamFormat {
  std::string_view pixel_format;
  std::uint8_t significant_bits = 0;
};

// Only these camera formats pass the driver start gate; Mono12 publishes as mono16.
inline constexpr std::array<StreamFormat, 2> kStreamFormats{{
    {.pixel_format = "Mono8", .significant_bits = 8},
    {.pixel_format = "Mono12", .significant_bits = 12},
}};

[[nodiscard]] constexpr std::optional<std::uint8_t> significant_bits(
    std::string_view pixel_format) noexcept
{
  for (const StreamFormat& format : kStreamFormats) {
    if (format.pixel_format == pixel_format) {
      return format.significant_bits;
    }
  }
  return std::nullopt;
}

}  // namespace venimapping::camera::acquisition_support
