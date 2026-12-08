// -----------------------------------------------------------------------------
//  Filename: fake_camera_gateway.hpp
//
//  Purpose:  Declares the scripted camera gateway with a feature map, stream states,
//            and a call log.
//
//  Copyright (C) 2026 Logan Kaising.  All rights reserved.
// -----------------------------------------------------------------------------

#pragma once

#include <condition_variable>
#include <deque>
#include <format>
#include <functional>
#include <map>

#include "venimapping_camera/camera_gateway.hpp"

namespace venimapping::camera::fakes {

// Vimba X codes that the driver passes through unchanged.
inline constexpr std::int32_t kVmbErrorInternalFault = -1;
inline constexpr std::int32_t kVmbErrorNotFound = -3;
inline constexpr std::int32_t kVmbErrorInvalidAccess = -6;
inline constexpr std::int32_t kVmbErrorInvalidCall = -15;
// GatewayDiagnostic::kResponseTimeout. The test does not link the gateway library.
inline constexpr std::int32_t kGatewayResponseTimeout = 2;

[[nodiscard]] Error fake_driver_error(std::int32_t code);
[[nodiscard]] Error fake_gateway_timeout();

enum class GatewayMethod : std::uint8_t {
  kConnectionStatus,
  kCameraStatus,
  kStreamStart,
  kStreamStop,
  kSettingsSave,
  kSettingsLoad,
  kFeatureListGet,
  kFeatureInfoListGet,
  kFeatureAccessModeGet,
  kFeatureIntGet,
  kFeatureIntSet,
  kFeatureIntInfoGet,
  kFeatureFloatGet,
  kFeatureFloatSet,
  kFeatureFloatInfoGet,
  kFeatureStringGet,
  kFeatureStringSet,
  kFeatureStringInfoGet,
  kFeatureBoolGet,
  kFeatureBoolSet,
  kFeatureEnumGet,
  kFeatureEnumSet,
  kFeatureEnumInfoGet,
  kFeatureEnumAsIntGet,
  kFeatureEnumAsStringGet,
  kFeatureCommandRun,
  kFeatureCommandIsDone,
  kFeatureRawGet,
  kFeatureRawSet,
  kFeatureRawInfoGet,
};

// Transitional states refuse start and stop with -15 unless a scripted error hides the refusal.
enum class FakeStreamState : std::uint8_t {
  kStopped,
  kActive,
  kStarting,
  kStopping,
};

using ScriptedValue = std::variant<bool, std::int64_t, double, std::string>;

// A timeout can apply a change. Camera write locks still take precedence over scripted success.
struct ScriptedResult {
  std::optional<Error> error;
  bool apply = false;
  std::optional<ScriptedValue> value;

  [[nodiscard]] static ScriptedResult fail(Error failure)
  {
    return {.error = std::move(failure), .apply = false, .value = {}};
  }
  [[nodiscard]] static ScriptedResult fail_applied(Error failure)
  {
    return {.error = std::move(failure), .apply = true, .value = {}};
  }
  [[nodiscard]] static ScriptedResult ok()
  {
    return {.error = {}, .apply = true, .value = {}};
  }
  [[nodiscard]] static ScriptedResult ignore() { return ScriptedResult{}; }
  [[nodiscard]] static ScriptedResult returns(ScriptedValue returned)
  {
    return {.error = {}, .apply = false, .value = std::move(returned)};
  }
};

template <typename Value>
inline constexpr bool kScriptable =
    std::is_same_v<Value, bool> || std::is_same_v<Value, std::int64_t> ||
    std::is_same_v<Value, double> || std::is_same_v<Value, std::string>;

void report_script_type_mismatch(std::string_view method);

template <typename Value>
[[nodiscard]] std::optional<Value> scripted_value(const std::optional<ScriptedResult>& scripted,
                                                  std::string_view method)
{
  static_assert(kScriptable<Value>);
  if (!scripted || !scripted->value) {
    return std::nullopt;
  }
  if (const auto* value = std::get_if<Value>(&*scripted->value)) {
    return *value;
  }
  report_script_type_mismatch(method);
  return std::nullopt;
}

template <typename Value>
[[nodiscard]] Expected<Value> not_modeled(const std::optional<ScriptedResult>& scripted,
                                          std::string_view method)
{
  if (scripted && scripted->error) {
    return std::unexpected(*scripted->error);
  }
  if constexpr (std::is_void_v<Value>) {
    if (scripted) {
      return {};
    }
  } else if constexpr (kScriptable<Value>) {
    if (auto value = scripted_value<Value>(scripted, method)) {
      return *std::move(value);
    }
  }
  return std::unexpected(Error::from_driver(
      kVmbErrorInternalFault, std::format("the fake gateway does not model {}", method)));
}

template <typename Value>
using FeatureMap = std::map<std::string, Value, std::less<>>;

// AcquisitionStart exposes a missing FrameStart write. Log calls before their delay.
class FakeCameraGateway final : public CameraGateway {
 public:
  FakeCameraGateway();
  ~FakeCameraGateway() override = default;

  FakeCameraGateway(const FakeCameraGateway&) = delete;
  FakeCameraGateway(FakeCameraGateway&&) = delete;
  FakeCameraGateway& operator=(const FakeCameraGateway&) = delete;
  FakeCameraGateway& operator=(FakeCameraGateway&&) = delete;

  void script(GatewayMethod method, std::vector<ScriptedResult> results);
  // The next results of one method for one feature. These come before the method results.
  void script(
      GatewayMethod method,
      const std::string& feature,
      std::vector<ScriptedResult> results);
  void delay(GatewayMethod method, std::chrono::milliseconds duration);
  void delay(GatewayMethod method, const std::string& feature, std::chrono::milliseconds duration);
  // Both callbacks run after the delay and before the stream reply.
  void on_stream_start(std::function<void()> callback);
  void on_stream_stop(std::function<void()> callback);

  // After binding, gateway calls must come from the worker.
  void bind_to_current_thread();

  void set_stream_state(FakeStreamState state);
  [[nodiscard]] FakeStreamState stream_state() const;
  void set_enum(const std::string& name, std::string value);
  void set_trigger_mode(const std::string& selector, std::string mode);
  void set_float(const std::string& name, double value);
  void set_bool(const std::string& name, bool value);
  [[nodiscard]] std::optional<double> float_value(const std::string& name) const;
  [[nodiscard]] std::optional<std::string> trigger_mode(const std::string& selector) const;

  [[nodiscard]] std::vector<std::string> calls() const;
  [[nodiscard]] std::vector<std::thread::id> call_threads() const;
  [[nodiscard]] std::vector<FeatureModule> feature_modules() const;
  // Adds an entry that is not a gateway call, so one log orders source and gateway calls.
  void note(std::string entry);
  [[nodiscard]] bool wait_for_call(const std::string& entry, std::chrono::milliseconds limit) const;
  [[nodiscard]] bool wait_for_call_count(const std::string& entry,
                                         std::size_t count,
                                         std::chrono::milliseconds limit) const;

  [[nodiscard]] Expected<bool> connection_status() override;
  [[nodiscard]] Expected<CameraStatus> camera_status() override;
  [[nodiscard]] Expected<void> stream_start() override;
  [[nodiscard]] Expected<void> stream_stop() override;
  [[nodiscard]] Expected<std::int64_t> feature_int_get(const std::string& feature_name,
                                                       FeatureModule feature_module) override;
  [[nodiscard]] Expected<void> feature_int_set(const std::string& feature_name,
                                               std::int64_t value,
                                               FeatureModule feature_module) override;
  [[nodiscard]] Expected<double> feature_float_get(const std::string& feature_name,
                                                   FeatureModule feature_module) override;
  [[nodiscard]] Expected<void> feature_float_set(const std::string& feature_name,
                                                 double value,
                                                 FeatureModule feature_module) override;
  [[nodiscard]] Expected<bool> feature_bool_get(const std::string& feature_name,
                                                FeatureModule feature_module) override;
  [[nodiscard]] Expected<void> feature_bool_set(const std::string& feature_name,
                                                bool value,
                                                FeatureModule feature_module) override;
  [[nodiscard]] Expected<std::string> feature_enum_get(const std::string& feature_name,
                                                       FeatureModule feature_module) override;
  [[nodiscard]] Expected<void> feature_enum_set(const std::string& feature_name,
                                                const std::string& value,
                                                FeatureModule feature_module) override;

  [[nodiscard]] Expected<void> settings_save(const std::string& filename) override
  {
    return unmodeled<void>(
        GatewayMethod::kSettingsSave, "settings_save", {}, std::nullopt, filename);
  }
  [[nodiscard]] Expected<void> settings_load(const std::string& filename) override
  {
    return unmodeled<void>(
        GatewayMethod::kSettingsLoad, "settings_load", {}, std::nullopt, filename);
  }
  [[nodiscard]] Expected<FeatureList> feature_list_get(FeatureModule feature_module) override
  {
    return unmodeled<FeatureList>(
        GatewayMethod::kFeatureListGet, "feature_list_get", {}, feature_module);
  }
  [[nodiscard]] Expected<FeatureInfoList> feature_info_list_get(
      const FeatureList& feature_list,
      FeatureModule feature_module) override
  {
    return unmodeled<FeatureInfoList>(GatewayMethod::kFeatureInfoListGet,
                                      "feature_info_list_get", {}, feature_module,
                                      std::to_string(feature_list.names.size()));
  }
  [[nodiscard]] Expected<FeatureAccessMode> feature_access_mode_get(
      const std::string& feature_name,
      FeatureModule feature_module) override
  {
    return unmodeled<FeatureAccessMode>(GatewayMethod::kFeatureAccessModeGet, "access_mode_get",
                                        feature_name, feature_module);
  }
  [[nodiscard]] Expected<FeatureIntInfo> feature_int_info_get(const std::string& feature_name,
                                                              FeatureModule feature_module) override
  {
    return unmodeled<FeatureIntInfo>(GatewayMethod::kFeatureIntInfoGet, "int_info_get",
                                     feature_name, feature_module);
  }
  [[nodiscard]] Expected<FeatureFloatInfo> feature_float_info_get(
      const std::string& feature_name,
      FeatureModule feature_module) override
  {
    return unmodeled<FeatureFloatInfo>(GatewayMethod::kFeatureFloatInfoGet, "float_info_get",
                                       feature_name, feature_module);
  }
  [[nodiscard]] Expected<std::string> feature_string_get(const std::string& feature_name,
                                                         FeatureModule feature_module) override
  {
    return unmodeled<std::string>(GatewayMethod::kFeatureStringGet, "string_get", feature_name,
                                  feature_module);
  }
  [[nodiscard]] Expected<void> feature_string_set(const std::string& feature_name,
                                                  const std::string& value,
                                                  FeatureModule feature_module) override
  {
    return unmodeled<void>(GatewayMethod::kFeatureStringSet, "string_set", feature_name,
                           feature_module, value);
  }
  [[nodiscard]] Expected<std::int64_t> feature_string_info_get(
      const std::string& feature_name,
      FeatureModule feature_module) override
  {
    return unmodeled<std::int64_t>(GatewayMethod::kFeatureStringInfoGet, "string_info_get",
                                   feature_name, feature_module);
  }
  [[nodiscard]] Expected<FeatureEnumInfo> feature_enum_info_get(
      const std::string& feature_name,
      FeatureModule feature_module) override
  {
    return unmodeled<FeatureEnumInfo>(GatewayMethod::kFeatureEnumInfoGet, "enum_info_get",
                                      feature_name, feature_module);
  }
  [[nodiscard]] Expected<std::int64_t> feature_enum_as_int_get(
      const std::string& feature_name,
      const std::string& option,
      FeatureModule feature_module) override
  {
    return unmodeled<std::int64_t>(GatewayMethod::kFeatureEnumAsIntGet, "enum_as_int_get",
                                   feature_name, feature_module, option);
  }
  [[nodiscard]] Expected<std::string> feature_enum_as_string_get(
      const std::string& feature_name,
      std::int64_t value,
      FeatureModule feature_module) override
  {
    return unmodeled<std::string>(GatewayMethod::kFeatureEnumAsStringGet, "enum_as_string_get",
                                  feature_name, feature_module, std::to_string(value));
  }
  [[nodiscard]] Expected<void> feature_command_run(const std::string& feature_name,
                                                   FeatureModule feature_module) override
  {
    return unmodeled<void>(GatewayMethod::kFeatureCommandRun, "command_run", feature_name,
                           feature_module);
  }
  [[nodiscard]] Expected<bool> feature_command_is_done(const std::string& feature_name,
                                                       FeatureModule feature_module) override
  {
    return unmodeled<bool>(GatewayMethod::kFeatureCommandIsDone, "command_is_done", feature_name,
                           feature_module);
  }
  [[nodiscard]] Expected<FeatureRawValue> feature_raw_get(const std::string& feature_name,
                                                          FeatureModule feature_module) override
  {
    return unmodeled<FeatureRawValue>(GatewayMethod::kFeatureRawGet, "raw_get", feature_name,
                                      feature_module);
  }
  [[nodiscard]] Expected<void> feature_raw_set(const std::string& feature_name,
                                               const FeatureRawValue& value,
                                               FeatureModule feature_module) override
  {
    return unmodeled<void>(GatewayMethod::kFeatureRawSet, "raw_set", feature_name, feature_module,
                           std::to_string(value.bytes.size()));
  }
  [[nodiscard]] Expected<std::int64_t> feature_raw_info_get(const std::string& feature_name,
                                                            FeatureModule feature_module) override
  {
    return unmodeled<std::int64_t>(GatewayMethod::kFeatureRawInfoGet, "raw_info_get", feature_name,
                                   feature_module);
  }

 private:
  using CallKey = std::pair<GatewayMethod, std::string>;

  // Logs the call, takes its scripted result, and runs its delay outside the lock.
  [[nodiscard]] std::optional<ScriptedResult> begin_call(GatewayMethod method,
                                                         const std::string& feature,
                                                         std::string entry,
                                                         std::optional<FeatureModule> module);
  // Caller holds mutex_.
  [[nodiscard]] std::optional<ScriptedResult> pop_script(GatewayMethod method,
                                                         const std::string& feature);
  [[nodiscard]] std::chrono::milliseconds pop_delay(GatewayMethod method,
                                                    const std::string& feature);
  // Caller holds mutex_. The camera error for a write to name in the current state.
  [[nodiscard]] std::optional<Error> write_refusal(std::string_view name) const;
  [[nodiscard]] bool locked_while_streaming(std::string_view name) const;
  [[nodiscard]] Expected<void> stream_call(GatewayMethod method,
                                           std::string_view entry,
                                           FakeStreamState target);
  // The getters and setters of the four feature types. lookup and store run in mutex_.
  template <typename Value, typename Lookup>
  [[nodiscard]] Expected<Value> get_feature(GatewayMethod method,
                                            std::string_view verb,
                                            const std::string& feature_name,
                                            FeatureModule module,
                                            const Lookup& lookup);
  template <typename Value, typename Store>
  [[nodiscard]] Expected<void> set_feature(GatewayMethod method,
                                           std::string_view verb,
                                           const std::string& feature_name,
                                           const Value& value,
                                           FeatureModule module,
                                           const Store& store);
  [[nodiscard]] std::optional<ScriptedResult> begin_unmodeled(GatewayMethod method,
                                                              std::string_view verb,
                                                              const std::string& feature,
                                                              std::optional<FeatureModule> module,
                                                              std::string_view detail);
  template <typename Value>
  [[nodiscard]] Expected<Value> unmodeled(GatewayMethod method,
                                          std::string_view verb,
                                          const std::string& feature,
                                          std::optional<FeatureModule> module,
                                          std::string_view detail = {})
  {
    return not_modeled<Value>(begin_unmodeled(method, verb, feature, module, detail), verb);
  }

  mutable std::mutex mutex_;
  mutable std::condition_variable logged_;
  std::vector<std::string> calls_;
  std::vector<std::thread::id> call_threads_;
  std::vector<FeatureModule> feature_modules_;
  std::map<CallKey, std::deque<ScriptedResult>> scripts_;
  std::map<CallKey, std::chrono::milliseconds> delays_;
  std::function<void()> on_stream_start_;
  std::function<void()> on_stream_stop_;
  std::thread::id bound_thread_;

  FakeStreamState stream_state_ = FakeStreamState::kStopped;
  FeatureMap<std::string> enums_;
  // TriggerMode has one value per TriggerSelector, as on the camera.
  FeatureMap<std::string> trigger_modes_;
  FeatureMap<std::int64_t> ints_;
  FeatureMap<double> floats_;
  FeatureMap<bool> bools_;
};

}  // namespace venimapping::camera::fakes
