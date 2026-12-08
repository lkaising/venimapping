// -----------------------------------------------------------------------------
//  Filename: main.cpp
//
//  Purpose:  Creates an acquisition controller over stub ports, so the link needs the
//            symbols of the installed acquisition library.
//
//  Copyright (C) 2026 Logan Kaising.  All rights reserved.
// -----------------------------------------------------------------------------

#include <cstddef>
#include <cstdint>
#include <expected>
#include <iostream>
#include <memory>
#include <string>
#include <utility>

#include "venimapping_camera/acquisition_controller.hpp"
#include "venimapping_camera/camera_gateway.hpp"
#include "venimapping_camera/frame_source.hpp"
#include "venimapping_camera/types/acquisition_error.hpp"

namespace {

using venimapping::camera::CameraGateway;
using venimapping::camera::CameraStatus;
using venimapping::camera::EpochStart;
using venimapping::camera::Error;
using venimapping::camera::Expected;
using venimapping::camera::FeatureAccessMode;
using venimapping::camera::FeatureEnumInfo;
using venimapping::camera::FeatureFloatInfo;
using venimapping::camera::FeatureInfoList;
using venimapping::camera::FeatureIntInfo;
using venimapping::camera::FeatureList;
using venimapping::camera::FeatureModule;
using venimapping::camera::FeatureRawValue;
using venimapping::camera::FrameSource;
using venimapping::camera::FrameSourceStats;
using venimapping::camera::FrameSubscription;
using venimapping::camera::SubscribeOptions;

// The stub answers like a driver with no camera, so the consumer needs no ROS graph.
constexpr std::int32_t kNoCamera = -3;

template <typename Value>
[[nodiscard]] Expected<Value> no_camera()
{
  return std::unexpected(Error::from_driver(kNoCamera, "the stub gateway has no camera"));
}

class StubGateway final : public CameraGateway {
 public:
  StubGateway() = default;

  [[nodiscard]] Expected<bool> connection_status() override { return false; }
  [[nodiscard]] Expected<CameraStatus> camera_status() override
  {
    return no_camera<CameraStatus>();
  }
  [[nodiscard]] Expected<void> stream_start() override { return no_camera<void>(); }
  [[nodiscard]] Expected<void> stream_stop() override { return no_camera<void>(); }
  [[nodiscard]] Expected<void> settings_save(const std::string& /*filename*/) override
  {
    return no_camera<void>();
  }
  [[nodiscard]] Expected<void> settings_load(const std::string& /*filename*/) override
  {
    return no_camera<void>();
  }
  [[nodiscard]] Expected<FeatureList> feature_list_get(FeatureModule /*module*/) override
  {
    return no_camera<FeatureList>();
  }
  [[nodiscard]] Expected<FeatureInfoList> feature_info_list_get(
      const FeatureList& /*feature_list*/,
      FeatureModule /*module*/) override
  {
    return no_camera<FeatureInfoList>();
  }
  [[nodiscard]] Expected<FeatureAccessMode> feature_access_mode_get(
      const std::string& /*name*/,
      FeatureModule /*module*/) override
  {
    return no_camera<FeatureAccessMode>();
  }
  [[nodiscard]] Expected<std::int64_t> feature_int_get(const std::string& /*name*/,
                                                       FeatureModule /*module*/) override
  {
    return no_camera<std::int64_t>();
  }
  [[nodiscard]] Expected<void> feature_int_set(const std::string& /*name*/,
                                               std::int64_t /*value*/,
                                               FeatureModule /*module*/) override
  {
    return no_camera<void>();
  }
  [[nodiscard]] Expected<FeatureIntInfo> feature_int_info_get(const std::string& /*name*/,
                                                              FeatureModule /*module*/) override
  {
    return no_camera<FeatureIntInfo>();
  }
  [[nodiscard]] Expected<double> feature_float_get(const std::string& /*name*/,
                                                   FeatureModule /*module*/) override
  {
    return no_camera<double>();
  }
  [[nodiscard]] Expected<void> feature_float_set(const std::string& /*name*/,
                                                 double /*value*/,
                                                 FeatureModule /*module*/) override
  {
    return no_camera<void>();
  }
  [[nodiscard]] Expected<FeatureFloatInfo> feature_float_info_get(
      const std::string& /*name*/,
      FeatureModule /*module*/) override
  {
    return no_camera<FeatureFloatInfo>();
  }
  [[nodiscard]] Expected<std::string> feature_string_get(const std::string& /*name*/,
                                                         FeatureModule /*module*/) override
  {
    return no_camera<std::string>();
  }
  [[nodiscard]] Expected<void> feature_string_set(const std::string& /*name*/,
                                                  const std::string& /*value*/,
                                                  FeatureModule /*module*/) override
  {
    return no_camera<void>();
  }
  [[nodiscard]] Expected<std::int64_t> feature_string_info_get(const std::string& /*name*/,
                                                               FeatureModule /*module*/) override
  {
    return no_camera<std::int64_t>();
  }
  [[nodiscard]] Expected<bool> feature_bool_get(const std::string& /*name*/,
                                                FeatureModule /*module*/) override
  {
    return no_camera<bool>();
  }
  [[nodiscard]] Expected<void> feature_bool_set(const std::string& /*name*/,
                                                bool /*value*/,
                                                FeatureModule /*module*/) override
  {
    return no_camera<void>();
  }
  [[nodiscard]] Expected<std::string> feature_enum_get(const std::string& /*name*/,
                                                       FeatureModule /*module*/) override
  {
    return no_camera<std::string>();
  }
  [[nodiscard]] Expected<void> feature_enum_set(const std::string& /*name*/,
                                                const std::string& /*value*/,
                                                FeatureModule /*module*/) override
  {
    return no_camera<void>();
  }
  [[nodiscard]] Expected<FeatureEnumInfo> feature_enum_info_get(const std::string& /*name*/,
                                                                FeatureModule /*module*/) override
  {
    return no_camera<FeatureEnumInfo>();
  }
  [[nodiscard]] Expected<std::int64_t> feature_enum_as_int_get(const std::string& /*name*/,
                                                               const std::string& /*option*/,
                                                               FeatureModule /*module*/) override
  {
    return no_camera<std::int64_t>();
  }
  [[nodiscard]] Expected<std::string> feature_enum_as_string_get(
      const std::string& /*name*/,
      std::int64_t /*value*/,
      FeatureModule /*module*/) override
  {
    return no_camera<std::string>();
  }
  [[nodiscard]] Expected<void> feature_command_run(const std::string& /*name*/,
                                                   FeatureModule /*module*/) override
  {
    return no_camera<void>();
  }
  [[nodiscard]] Expected<bool> feature_command_is_done(const std::string& /*name*/,
                                                       FeatureModule /*module*/) override
  {
    return no_camera<bool>();
  }
  [[nodiscard]] Expected<FeatureRawValue> feature_raw_get(const std::string& /*name*/,
                                                          FeatureModule /*module*/) override
  {
    return no_camera<FeatureRawValue>();
  }
  [[nodiscard]] Expected<void> feature_raw_set(const std::string& /*name*/,
                                               const FeatureRawValue& /*value*/,
                                               FeatureModule /*module*/) override
  {
    return no_camera<void>();
  }
  [[nodiscard]] Expected<std::int64_t> feature_raw_info_get(const std::string& /*name*/,
                                                            FeatureModule /*module*/) override
  {
    return no_camera<std::int64_t>();
  }
};

class StubSource final : public FrameSource {
 public:
  StubSource() = default;

  [[nodiscard]] Expected<std::unique_ptr<FrameSubscription>> subscribe(
      const SubscribeOptions& /*options*/) override
  {
    return std::unexpected(venimapping::camera::acquisition_error(
        venimapping::camera::AcquisitionCode::kSourceCreateFailed, "the stub source has no image topic"));
  }
  [[nodiscard]] std::size_t matched_publishers() const override { return 0; }
  [[nodiscard]] EpochStart open_admission(std::uint8_t /*significant_bits*/) override
  {
    return EpochStart{};
  }
  void close_admission() noexcept override {}
  [[nodiscard]] FrameSourceStats stats() const override { return FrameSourceStats{}; }
};

}  // namespace

int main()
{
  StubGateway gateway;
  StubSource source;

  venimapping::camera::ControllerOptions options;
  options.profile.pixel_format = "Mono8";
  options.profile.width = 1296;
  options.profile.height = 1032;
  options.profile.trigger_mode = "Off";
  options.profile.frame_rate_enable = true;
  options.profile.frame_rate_hz = 30.0;
  options.profile.exposure_time_us = 4999.455;
  options.profile.allowed_formats = {"Mono8"};

  auto controller =
      venimapping::camera::AcquisitionController::create(gateway, source, std::move(options));
  if (!controller) {
    std::cerr << "create failed: " << controller.error().text() << '\n';
    return 1;
  }
  (*controller)->shutdown();
  const venimapping::camera::ControllerStatus status = (*controller)->status();
  return status.state == venimapping::camera::StreamState::kShutDown ? 0 : 1;
}
