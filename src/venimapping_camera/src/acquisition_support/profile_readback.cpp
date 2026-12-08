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

constexpr FeatureModule kModule = FeatureModule::kRemoteDevice;

const std::string kPixelFormatName = "PixelFormat";
const std::string kWidthName = "Width";
const std::string kHeightName = "Height";
const std::string kTriggerSelectorName = "TriggerSelector";
const std::string kFrameStart = "FrameStart";
const std::string kTriggerModeName = "TriggerMode";
const std::string kFrameRateEnableName = "AcquisitionFrameRateEnable";
const std::string kFrameRateName = "AcquisitionFrameRate";
const std::string kExposureTimeName = "ExposureTime";

template <typename Target, typename Call>
[[nodiscard]] bool run_readback_call(ReadbackStop& stop,
                                     const CallCheck& check,
                                     Target target,
                                     const Call& call)
{
  if (!check()) {
    return false;
  }
  auto result = call();
  if (!result) {
    stop.error = std::move(result.error());
    return false;
  }
  if constexpr (!std::is_null_pointer_v<Target>) {
    *target = std::move(*result);
  }
  return true;
}

[[nodiscard]] bool floats_match(double read, double expected) noexcept
{
  return std::abs(read - expected) <= kFloatTolerance;
}

template <typename Value>
[[nodiscard]] std::string diff_text(std::string_view feature,
                                    const Value& read,
                                    const Value& expected)
{
  return std::format("{} reads {} and the profile expects {}", feature, read, expected);
}

[[nodiscard]] std::string describe_difference(ProfileValue value,
                                              const AcquisitionProfile& profile,
                                              const ProfileReading& reading)
{
  switch (value) {
    case ProfileValue::kPixelFormat:
      return diff_text(kPixelFormatName, reading.pixel_format, profile.pixel_format);
    case ProfileValue::kWidth:
      return diff_text(kWidthName, reading.width, profile.width);
    case ProfileValue::kHeight:
      return diff_text(kHeightName, reading.height, profile.height);
    case ProfileValue::kTriggerMode:
      return diff_text(kTriggerModeName, reading.trigger_mode, profile.trigger_mode);
    case ProfileValue::kFrameRateEnable:
      return diff_text(kFrameRateEnableName, reading.frame_rate_enable, profile.frame_rate_enable);
    case ProfileValue::kFrameRate:
      return diff_text(kFrameRateName, reading.frame_rate_hz, profile.frame_rate_hz);
    case ProfileValue::kExposureTime:
      return diff_text(kExposureTimeName, reading.exposure_time_us, profile.exposure_time_us);
  }
  return "unknown differs";
}

}  // namespace

std::expected<ProfileReading, ReadbackStop> read_profile(CameraGateway& gateway,
                                                         const CallCheck& check)
{
  ProfileReading reading;
  ReadbackStop stop;
  const auto read = [&](auto& target, auto getter, const std::string& feature) {
    return run_readback_call(stop, check, &target, [&] {
      return (gateway.*getter)(feature, kModule);
    });
  };
  const bool complete =
      read(reading.pixel_format, &CameraGateway::feature_enum_get, kPixelFormatName) &&
      read(reading.width, &CameraGateway::feature_int_get, kWidthName) &&
      read(reading.height, &CameraGateway::feature_int_get, kHeightName) &&
      // Select FrameStart before reading TriggerMode; allowed while streaming.
      run_readback_call(stop, check, nullptr, [&gateway] {
        return gateway.feature_enum_set(kTriggerSelectorName, kFrameStart, kModule);
      }) &&
      read(reading.trigger_mode, &CameraGateway::feature_enum_get, kTriggerModeName) &&
      read(reading.frame_rate_enable, &CameraGateway::feature_bool_get, kFrameRateEnableName) &&
      read(reading.frame_rate_hz, &CameraGateway::feature_float_get, kFrameRateName) &&
      read(reading.exposure_time_us, &CameraGateway::feature_float_get, kExposureTimeName);
  if (complete) {
    return reading;
  }
  return std::unexpected(std::move(stop));
}

std::vector<ProfileValue> profile_differences(const AcquisitionProfile& profile,
                                              const ProfileReading& reading)
{
  std::vector<ProfileValue> differences;
  const auto add_if = [&differences](ProfileValue value, bool differs) {
    if (differs) {
      differences.push_back(value);
    }
  };
  add_if(ProfileValue::kPixelFormat, reading.pixel_format != profile.pixel_format);
  add_if(ProfileValue::kWidth, reading.width != profile.width);
  add_if(ProfileValue::kHeight, reading.height != profile.height);
  add_if(ProfileValue::kTriggerMode, reading.trigger_mode != profile.trigger_mode);
  // The camera permits a rate write only after frame rate is enabled.
  add_if(ProfileValue::kFrameRateEnable, reading.frame_rate_enable != profile.frame_rate_enable);
  add_if(ProfileValue::kFrameRate, !floats_match(reading.frame_rate_hz, profile.frame_rate_hz));
  add_if(ProfileValue::kExposureTime,
         !floats_match(reading.exposure_time_us, profile.exposure_time_us));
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
        // kDriver refusal skips TriggerMode; kGateway timeout may still apply so continue.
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

std::string format_list(std::span<const std::string> values)
{
  std::string text = "[";
  std::string_view separator;
  for (const auto& value : values) {
    text += separator;
    text += value;
    separator = ", ";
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
