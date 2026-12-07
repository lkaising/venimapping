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

// The order is the corrective write order. PixelFormat, Width, and TriggerMode are read
// only while streaming, and AcquisitionFrameRate is read only until the enable is true.
enum class ProfileValue : std::uint8_t {
  kPixelFormat,
  kWidth,
  kHeight,
  kTriggerMode,
  kFrameRateEnable,
  kFrameRate,
  kExposureTime,
};

// Runs before each gateway call. False stops the work before that call, because the
// gateway cannot cancel a call that has started.
using CallCheck = std::function<bool()>;

// An empty error means that the check stopped the readback.
struct ReadbackStop {
  std::optional<Error> error;
};

struct WriteReport {
  // The check stopped the writes before a call.
  bool stopped = false;
  // The first write error. The second readback decides the result, because a setter that
  // times out can still apply.
  std::optional<Error> first_error;
  // The feature of the setter that gave first_error. The TriggerSelector write corrects
  // TriggerMode, so the profile value alone would name the wrong write. Points to a
  // string with static storage.
  std::string_view first_error_feature;
};

// Eight calls with FeatureModule::kRemoteDevice: PixelFormat, Width, Height, the
// TriggerSelector FrameStart write, TriggerMode, AcquisitionFrameRateEnable,
// AcquisitionFrameRate, ExposureTime. A failed call ends the readback with its error
// unchanged.
[[nodiscard]] std::expected<ProfileReading, ReadbackStop> read_profile(CameraGateway& gateway,
                                                                       const CallCheck& check);

// In ProfileValue order.
[[nodiscard]] std::vector<ProfileValue> profile_differences(const AcquisitionProfile& profile,
                                                            const ProfileReading& reading);

// Writes each value in differences, in ProfileValue order. A write error does not stop the
// writes. Only a driver error of the TriggerSelector write skips the TriggerMode write,
// because the camera refused the selector change. differences must come from
// profile_differences.
[[nodiscard]] WriteReport write_corrections(CameraGateway& gateway,
                                            const AcquisitionProfile& profile,
                                            std::span<const ProfileValue> differences,
                                            const CallCheck& check);

[[nodiscard]] std::string_view feature_name(ProfileValue value) noexcept;

[[nodiscard]] bool is_allowed(const AcquisitionProfile& profile, const std::string& pixel_format);

// For example "[Mono8, Mono12]".
[[nodiscard]] std::string format_list(const std::vector<std::string>& values);

// For example "ExposureTime reads 5000 and the profile expects 4999.455".
[[nodiscard]] std::string describe_differences(std::span<const ProfileValue> differences,
                                               const AcquisitionProfile& profile,
                                               const ProfileReading& reading);

// For example "driver error -15 (text)". Error texts name the domain, because a caller
// classifies an error by domain first.
[[nodiscard]] std::string describe_error(const Error& error);

// The kStreamWedged error of a failed stream call and the failed reconciliation stop after
// it. The failed start and each later refusal in kWedged give the same text. An empty
// error reads "an unknown error".
[[nodiscard]] Error stream_wedged_error(const std::optional<Error>& first,
                                        const std::optional<Error>& reconciliation);

}  // namespace venimapping::camera::acquisition_support
