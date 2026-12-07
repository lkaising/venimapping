// -----------------------------------------------------------------------------
//  Filename: profile_readback.cpp
//
//  Purpose:  Implements the eight readback calls, the comparison with the profile, and
//            the five corrective write groups.
//
//  Copyright (C) 2026 Logan Kaising.  All rights reserved.
// -----------------------------------------------------------------------------

#include "acquisition_support/profile_readback.hpp"

#include "venimapping_camera/types/acquisition_error.hpp"

namespace venimapping::camera::acquisition_support {

namespace {

// The camera features are under kRemoteDevice. Another module reads a different feature set.
constexpr FeatureModule kModule = FeatureModule::kRemoteDevice;

// The gateway takes each name as a std::string. feature_name() and
// WriteReport::first_error_feature point into these, so they have static storage.
const std::string kPixelFormatName = "PixelFormat";
const std::string kWidthName = "Width";
const std::string kHeightName = "Height";
const std::string kTriggerSelectorName = "TriggerSelector";
const std::string kFrameStart = "FrameStart";
const std::string kTriggerModeName = "TriggerMode";
const std::string kFrameRateEnableName = "AcquisitionFrameRateEnable";
const std::string kFrameRateName = "AcquisitionFrameRate";
const std::string kExposureTimeName = "ExposureTime";

// Runs the check, then the call. A failed call keeps its error unchanged.
template <typename Call>
[[nodiscard]] auto checked_call(const CallCheck& check, const Call& call)
    -> std::expected<typename std::invoke_result_t<const Call&>::value_type, ReadbackStop>
{
  using Value = typename std::invoke_result_t<const Call&>::value_type;
  if (!check()) {
    return std::unexpected(ReadbackStop{});
  }
  auto result = call();
  if (!result) {
    return std::unexpected(ReadbackStop{std::move(result.error())});
  }
  if constexpr (std::is_void_v<Value>) {
    return {};
  } else {
    return std::move(*result);
  }
}

// One readback call. Moves its value into target. After a stop, it keeps the stop in stop
// and returns false, so the readback makes no further call.
template <typename Target, typename Call>
[[nodiscard]] bool read_into(Target& target,
                             std::optional<ReadbackStop>& stop,
                             const CallCheck& check,
                             const Call& call)
{
  auto value = checked_call(check, call);
  if (!value) {
    stop = std::move(value.error());
    return false;
  }
  target = std::move(*value);
  return true;
}

// Readback step 4, a write that returns no value. TriggerMode applies to the current
// selector, and camera_status() leaves the selector on its last value. The selector write
// is allowed during a stream.
[[nodiscard]] bool select_frame_start(CameraGateway& gateway,
                                      std::optional<ReadbackStop>& stop,
                                      const CallCheck& check)
{
  auto selected = checked_call(check, [&gateway] {
    return gateway.feature_enum_set(kTriggerSelectorName, kFrameStart, kModule);
  });
  if (!selected) {
    stop = std::move(selected.error());
    return false;
  }
  return true;
}

[[nodiscard]] bool floats_match(double read, double expected) noexcept
{
  return std::abs(read - expected) <= kFloatTolerance;
}

template <typename Value>
[[nodiscard]] std::string mismatch(std::string_view feature, const Value& read, const Value& expected)
{
  return std::format("{} reads {} and the profile expects {}", feature, read, expected);
}

[[nodiscard]] std::string describe_difference(ProfileValue value,
                                              const AcquisitionProfile& profile,
                                              const ProfileReading& reading)
{
  const std::string_view feature = feature_name(value);
  switch (value) {
    case ProfileValue::kPixelFormat:
      return mismatch(feature, reading.pixel_format, profile.pixel_format);
    case ProfileValue::kWidth:
      return mismatch(feature, reading.width, profile.width);
    case ProfileValue::kHeight:
      return mismatch(feature, reading.height, profile.height);
    case ProfileValue::kTriggerMode:
      return mismatch(feature, reading.trigger_mode, profile.trigger_mode);
    case ProfileValue::kFrameRateEnable:
      return mismatch(feature, reading.frame_rate_enable, profile.frame_rate_enable);
    case ProfileValue::kFrameRate:
      return mismatch(feature, reading.frame_rate_hz, profile.frame_rate_hz);
    case ProfileValue::kExposureTime:
      return mismatch(feature, reading.exposure_time_us, profile.exposure_time_us);
  }
  // A value cast from a raw number can lie outside the enumerators.
  return std::format("{} differs", feature);
}

}  // namespace

std::expected<ProfileReading, ReadbackStop> read_profile(CameraGateway& gateway,
                                                         const CallCheck& check)
{
  ProfileReading reading;
  std::optional<ReadbackStop> stop;
  // && ends the readback at the first step that stops, so no call follows a stop.
  const bool complete =
      read_into(reading.pixel_format, stop, check, [&gateway] {
        return gateway.feature_enum_get(kPixelFormatName, kModule);
      }) &&
      read_into(reading.width, stop, check, [&gateway] {
        return gateway.feature_int_get(kWidthName, kModule);
      }) &&
      read_into(reading.height, stop, check, [&gateway] {
        return gateway.feature_int_get(kHeightName, kModule);
      }) &&
      select_frame_start(gateway, stop, check) &&
      read_into(reading.trigger_mode, stop, check, [&gateway] {
        return gateway.feature_enum_get(kTriggerModeName, kModule);
      }) &&
      read_into(reading.frame_rate_enable, stop, check, [&gateway] {
        return gateway.feature_bool_get(kFrameRateEnableName, kModule);
      }) &&
      read_into(reading.frame_rate_hz, stop, check, [&gateway] {
        return gateway.feature_float_get(kFrameRateName, kModule);
      }) &&
      read_into(reading.exposure_time_us, stop, check, [&gateway] {
        return gateway.feature_float_get(kExposureTimeName, kModule);
      });
  if (complete) {
    return reading;
  }
  // The step that returned false set stop.
  return std::unexpected(std::move(stop).value_or(ReadbackStop{}));
}

std::vector<ProfileValue> profile_differences(const AcquisitionProfile& profile,
                                              const ProfileReading& reading)
{
  std::vector<ProfileValue> differences;
  if (reading.pixel_format != profile.pixel_format) {
    differences.push_back(ProfileValue::kPixelFormat);
  }
  if (reading.width != profile.width) {
    differences.push_back(ProfileValue::kWidth);
  }
  if (reading.height != profile.height) {
    differences.push_back(ProfileValue::kHeight);
  }
  if (reading.trigger_mode != profile.trigger_mode) {
    differences.push_back(ProfileValue::kTriggerMode);
  }
  if (reading.frame_rate_enable != profile.frame_rate_enable) {
    differences.push_back(ProfileValue::kFrameRateEnable);
  }
  // An exact comparison would rewrite a rate that the camera already holds.
  if (!floats_match(reading.frame_rate_hz, profile.frame_rate_hz)) {
    differences.push_back(ProfileValue::kFrameRate);
  }
  if (!floats_match(reading.exposure_time_us, profile.exposure_time_us)) {
    differences.push_back(ProfileValue::kExposureTime);
  }
  return differences;
}

WriteReport write_corrections(CameraGateway& gateway,
                              const AcquisitionProfile& profile,
                              std::span<const ProfileValue> differences,
                              const CallCheck& check)
{
  WriteReport report;
  const auto note = [&report](std::string_view feature, const Expected<void>& result) {
    if (!result && !report.first_error) {
      report.first_error = result.error();
      report.first_error_feature = feature;
    }
  };

  for (const ProfileValue value : differences) {
    if (!check()) {
      report.stopped = true;
      return report;
    }
    switch (value) {
      case ProfileValue::kPixelFormat:
        note(kPixelFormatName,
             gateway.feature_enum_set(kPixelFormatName, profile.pixel_format, kModule));
        break;
      case ProfileValue::kWidth:
        note(kWidthName, gateway.feature_int_set(kWidthName, profile.width, kModule));
        break;
      case ProfileValue::kHeight:
        note(kHeightName, gateway.feature_int_set(kHeightName, profile.height, kModule));
        break;
      case ProfileValue::kTriggerMode: {
        const Expected<void> selected =
            gateway.feature_enum_set(kTriggerSelectorName, kFrameStart, kModule);
        note(kTriggerSelectorName, selected);
        // A driver error means that the camera refused the selector change, so a mode write
        // would change the mode of another selector. A gateway error, for example a timeout,
        // can still apply, so the mode write runs. The second readback decides the result.
        if (!selected && selected.error().domain() == ErrorDomain::kDriver) {
          break;
        }
        if (!check()) {
          report.stopped = true;
          return report;
        }
        note(kTriggerModeName,
             gateway.feature_enum_set(kTriggerModeName, profile.trigger_mode, kModule));
        break;
      }
      case ProfileValue::kFrameRateEnable:
        note(kFrameRateEnableName,
             gateway.feature_bool_set(kFrameRateEnableName, profile.frame_rate_enable, kModule));
        break;
      case ProfileValue::kFrameRate:
        note(kFrameRateName,
             gateway.feature_float_set(kFrameRateName, profile.frame_rate_hz, kModule));
        break;
      case ProfileValue::kExposureTime:
        note(kExposureTimeName,
             gateway.feature_float_set(kExposureTimeName, profile.exposure_time_us, kModule));
        break;
    }
  }
  return report;
}

std::string_view feature_name(ProfileValue value) noexcept
{
  switch (value) {
    case ProfileValue::kPixelFormat:
      return kPixelFormatName;
    case ProfileValue::kWidth:
      return kWidthName;
    case ProfileValue::kHeight:
      return kHeightName;
    case ProfileValue::kTriggerMode:
      return kTriggerModeName;
    case ProfileValue::kFrameRateEnable:
      return kFrameRateEnableName;
    case ProfileValue::kFrameRate:
      return kFrameRateName;
    case ProfileValue::kExposureTime:
      return kExposureTimeName;
  }
  return "unknown";
}

bool is_allowed(const AcquisitionProfile& profile, const std::string& pixel_format)
{
  return std::ranges::find(profile.allowed_formats, pixel_format) != profile.allowed_formats.end();
}

std::string format_list(const std::vector<std::string>& values)
{
  std::string text = "[";
  for (std::size_t i = 0; i < values.size(); ++i) {
    if (i > 0) {
      text += ", ";
    }
    text += values[i];
  }
  text += "]";
  return text;
}

std::string describe_differences(std::span<const ProfileValue> differences,
                                 const AcquisitionProfile& profile,
                                 const ProfileReading& reading)
{
  std::string text;
  for (const ProfileValue value : differences) {
    if (!text.empty()) {
      text += "; ";
    }
    text += describe_difference(value, profile, reading);
  }
  return text;
}

std::string describe_error(const Error& error)
{
  std::string_view domain = "unknown";
  switch (error.domain()) {
    case ErrorDomain::kDriver:
      domain = "driver";
      break;
    case ErrorDomain::kGateway:
      domain = "gateway";
      break;
    case ErrorDomain::kAcquisition:
      domain = "acquisition";
      break;
  }
  return std::format("{} error {} ({})", domain, error.code(), error.text());
}

Error stream_wedged_error(const std::optional<Error>& first,
                          const std::optional<Error>& reconciliation)
{
  const auto describe = [](const std::optional<Error>& error) {
    return error ? describe_error(*error) : std::string{"an unknown error"};
  };
  return acquisition_error(
      AcquisitionCode::kStreamWedged,
      std::format("the driver stream is wedged: the stream call failed with {}, and the "
                  "reconciliation stop failed with {}; restart the driver process",
                  describe(first),
                  describe(reconciliation)));
}

}  // namespace venimapping::camera::acquisition_support
