// -----------------------------------------------------------------------------
//  Filename: profile_readback.hpp
//
//  Purpose:  Declares the profile readback, its comparison, and the corrective writes.
//
//  Copyright (C) 2026 Logan Kaising.  All rights reserved.
// -----------------------------------------------------------------------------

#pragma once

#include "venimapping_camera/acquisition_controller.hpp"

namespace venimapping::camera::acquisition_support {

// Floats within this distance match. A 30.0 Hz write read back as 30.000001907348633 Hz.
inline constexpr double kFloatTolerance = 0.001;

struct ProfileReading {
  std::string pixel_format;
  std::int64_t width = 0;
  std::int64_t height = 0;
  std::string trigger_mode;
  bool frame_rate_enable = false;
  double frame_rate_hz = 0.0;
  double exposure_time_us = 0.0;
};

// Enumerator order is corrective write order: kFrameRateEnable must precede kFrameRate.
enum class ProfileValue : std::uint8_t {
  kPixelFormat,
  kWidth,
  kHeight,
  kTriggerMode,
  kFrameRateEnable,
  kFrameRate,
  kExposureTime,
};

// Pre-call check; false stops before the next gateway call.
using CallCheck = std::function<bool()>;

// An empty error means that the check stopped the readback.
struct ReadbackStop {
  std::optional<Error> error;
};

struct WriteReport {
  bool stopped = false;
  std::optional<Error> first_error;
  // Static-storage feature name of first_error (may be TriggerSelector).
  std::string_view first_error_feature;
};

[[nodiscard]] std::expected<ProfileReading, ReadbackStop> read_profile(CameraGateway& gateway,
                                                                       const CallCheck& check);

[[nodiscard]] std::vector<ProfileValue> profile_differences(const AcquisitionProfile& profile,
                                                            const ProfileReading& reading);

// Writes differences in order; only a kDriver TriggerSelector error skips TriggerMode.
[[nodiscard]] WriteReport write_corrections(CameraGateway& gateway,
                                            const AcquisitionProfile& profile,
                                            std::span<const ProfileValue> differences,
                                            const CallCheck& check);

[[nodiscard]] bool is_allowed(const AcquisitionProfile& profile, std::string_view pixel_format);

[[nodiscard]] std::string format_list(std::span<const std::string> values);

[[nodiscard]] std::string describe_differences(std::span<const ProfileValue> differences,
                                               const AcquisitionProfile& profile,
                                               const ProfileReading& reading);

[[nodiscard]] std::string describe_error(const Error& error);

[[nodiscard]] Error stream_wedged_error(const std::optional<Error>& first,
                                        const std::optional<Error>& reconciliation);

}  // namespace venimapping::camera::acquisition_support
