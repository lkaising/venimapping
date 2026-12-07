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
#include <variant>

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

// One value per CameraGateway method.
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

// The driver stream states. Start and stop return -15 in kStarting and kStopping, and
// no service resets those states.
enum class FakeStreamState : std::uint8_t {
  kStopped,
  kActive,
  kStarting,
  kStopping,
};

// The value types that a CameraGateway method returns, other than the info structs.
using ScriptedValue = std::variant<bool, std::int64_t, double, std::string>;

// The result of one scripted call. apply says whether a setter changes the feature map
// and whether a stream call changes the stream state, because a timed-out call can apply.
// The camera rules still apply: a locked feature, a read-only rate, and a transitional
// stream state turn a scripted success into the camera error.
struct ScriptedResult {
  std::optional<Error> error;
  bool apply = false;
  // The return value of a successful getter or connection_status().
  std::optional<ScriptedValue> value;

  // The call fails and changes nothing.
  [[nodiscard]] static ScriptedResult fail(Error failure)
  {
    ScriptedResult result;
    result.error = std::move(failure);
    return result;
  }
  // The call fails, but the camera applied it.
  [[nodiscard]] static ScriptedResult fail_applied(Error failure)
  {
    ScriptedResult result;
    result.error = std::move(failure);
    result.apply = true;
    return result;
  }
  // The call succeeds and the camera applies it, as with no script. A test uses it to let
  // one call through before a scripted failure of the same method.
  [[nodiscard]] static ScriptedResult ok()
  {
    ScriptedResult result;
    result.apply = true;
    return result;
  }
  // The call succeeds and changes nothing. A void method that the fake does not model
  // succeeds too.
  [[nodiscard]] static ScriptedResult ignore() { return ScriptedResult{}; }
  // The call succeeds and returns returned, for example false from connection_status().
  // The type must match the return type of the method.
  [[nodiscard]] static ScriptedResult returns(ScriptedValue returned)
  {
    ScriptedResult result;
    result.value = std::move(returned);
    return result;
  }
};

template <typename Value>
inline constexpr bool kScriptable =
    std::is_same_v<Value, bool> || std::is_same_v<Value, std::int64_t> ||
    std::is_same_v<Value, double> || std::is_same_v<Value, std::string>;

// Fails the test, because the script for method returns a value of another type.
void report_scripted_type(std::string_view method);

// The scripted return value, or nothing when the script gives none.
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
  report_scripted_type(method);
  return std::nullopt;
}

// The result of a method that the fake does not model. Without a script it is an error, so
// an unexpected call shows in the result. A script supplies the result.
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
      return *value;
    }
  }
  return std::unexpected(Error::from_driver(
      kVmbErrorInternalFault, std::format("the fake gateway does not model {}", method)));
}

// Starts with the phase 1 profile values, the stream stopped, and TriggerSelector on
// AcquisitionStart, so a TriggerMode read without a selector write reads the wrong entry.
// Each feature call must use FeatureModule::kRemoteDevice, and camera_status() fails the
// test. Each call adds its log entry when it starts, before any delay.
class FakeCameraGateway final : public CameraGateway {
 public:
  FakeCameraGateway();
  ~FakeCameraGateway() override = default;

  FakeCameraGateway(const FakeCameraGateway&) = delete;
  FakeCameraGateway(FakeCameraGateway&&) = delete;
  FakeCameraGateway& operator=(const FakeCameraGateway&) = delete;
  FakeCameraGateway& operator=(FakeCameraGateway&&) = delete;

  // --- Script ---
  // The next results of one method, in order, for any feature.
  void script(GatewayMethod method, std::vector<ScriptedResult> results);
  // The next results of one method for one feature. These come before the method results.
  void script(GatewayMethod method, const std::string& feature, std::vector<ScriptedResult> results);
  // The next call of the method blocks for duration.
  void delay(GatewayMethod method, std::chrono::milliseconds duration);
  void delay(GatewayMethod method, const std::string& feature, std::chrono::milliseconds duration);
  // Runs inside each stream_start after the delay and before the result, so a test can
  // inject frames before the reply, as the camera does.
  void on_stream_start(std::function<void()> callback);
  // Runs inside each stream_stop after the delay and before the result, so a test can hold
  // a stop at a known point.
  void on_stream_stop(std::function<void()> callback);

  // --- Thread ---
  // Binds the calling thread, as the VimbaX gateway does. After the bind, a CameraGateway
  // call from another thread fails the test.
  void bind_to_current_thread();

  // --- State ---
  void set_stream_state(FakeStreamState state);
  [[nodiscard]] FakeStreamState stream_state() const;
  void set_enum(const std::string& name, std::string value);
  void set_trigger_mode(const std::string& selector, std::string mode);
  void set_float(const std::string& name, double value);
  void set_bool(const std::string& name, bool value);
  [[nodiscard]] std::optional<double> float_value(const std::string& name) const;
  // The TriggerMode entry of selector, also when selector is not the current selector.
  [[nodiscard]] std::optional<std::string> trigger_mode(const std::string& selector) const;

  // --- Log ---
  // For example "enum_set TriggerSelector FrameStart".
  [[nodiscard]] std::vector<std::string> calls() const;
  // The thread of each entry of calls(), in the same order.
  [[nodiscard]] std::vector<std::thread::id> call_threads() const;
  // The module of each feature call, in call order.
  [[nodiscard]] std::vector<FeatureModule> feature_modules() const;
  // Adds an entry that is not a gateway call, so one log orders source and gateway calls.
  void note(std::string entry);
  // True when calls() holds entry, false at the limit.
  [[nodiscard]] bool wait_for_call(const std::string& entry, std::chrono::milliseconds limit) const;
  // True when calls() holds entry count times or more, false at the limit.
  [[nodiscard]] bool wait_for_call_count(const std::string& entry,
                                         std::size_t count,
                                         std::chrono::milliseconds limit) const;

  // --- CameraGateway, modeled ---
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

  // --- CameraGateway, not modeled. The controller makes none of these calls ---
  [[nodiscard]] Expected<void> settings_save(const std::string& filename) override
  {
    return unmodeled<void>(GatewayMethod::kSettingsSave, "settings_save", {}, std::nullopt, filename);
  }
  [[nodiscard]] Expected<void> settings_load(const std::string& filename) override
  {
    return unmodeled<void>(GatewayMethod::kSettingsLoad, "settings_load", {}, std::nullopt, filename);
  }
  [[nodiscard]] Expected<FeatureList> feature_list_get(FeatureModule feature_module) override
  {
    return unmodeled<FeatureList>(GatewayMethod::kFeatureListGet, "feature_list_get", {}, feature_module);
  }
  [[nodiscard]] Expected<FeatureInfoList> feature_info_list_get(const FeatureList& feature_list,
                                                                FeatureModule feature_module) override
  {
    return unmodeled<FeatureInfoList>(GatewayMethod::kFeatureInfoListGet, "feature_info_list_get", {},
                                      feature_module, std::to_string(feature_list.names.size()));
  }
  [[nodiscard]] Expected<FeatureAccessMode> feature_access_mode_get(const std::string& feature_name,
                                                                    FeatureModule feature_module) override
  {
    return unmodeled<FeatureAccessMode>(GatewayMethod::kFeatureAccessModeGet, "access_mode_get",
                                        feature_name, feature_module);
  }
  [[nodiscard]] Expected<FeatureIntInfo> feature_int_info_get(const std::string& feature_name,
                                                              FeatureModule feature_module) override
  {
    return unmodeled<FeatureIntInfo>(GatewayMethod::kFeatureIntInfoGet, "int_info_get", feature_name,
                                     feature_module);
  }
  [[nodiscard]] Expected<FeatureFloatInfo> feature_float_info_get(const std::string& feature_name,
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
    return unmodeled<void>(GatewayMethod::kFeatureStringSet, "string_set", feature_name, feature_module,
                           value);
  }
  [[nodiscard]] Expected<std::int64_t> feature_string_info_get(const std::string& feature_name,
                                                               FeatureModule feature_module) override
  {
    return unmodeled<std::int64_t>(GatewayMethod::kFeatureStringInfoGet, "string_info_get",
                                   feature_name, feature_module);
  }
  [[nodiscard]] Expected<FeatureEnumInfo> feature_enum_info_get(const std::string& feature_name,
                                                                FeatureModule feature_module) override
  {
    return unmodeled<FeatureEnumInfo>(GatewayMethod::kFeatureEnumInfoGet, "enum_info_get",
                                      feature_name, feature_module);
  }
  [[nodiscard]] Expected<std::int64_t> feature_enum_as_int_get(const std::string& feature_name,
                                                               const std::string& option,
                                                               FeatureModule feature_module) override
  {
    return unmodeled<std::int64_t>(GatewayMethod::kFeatureEnumAsIntGet, "enum_as_int_get",
                                   feature_name, feature_module, option);
  }
  [[nodiscard]] Expected<std::string> feature_enum_as_string_get(const std::string& feature_name,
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
  // Logs a call that the fake does not model, as "verb feature detail".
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
  // Empty until bind_to_current_thread().
  std::thread::id bound_thread_;

  FakeStreamState stream_state_ = FakeStreamState::kStopped;
  std::map<std::string, std::string, std::less<>> enums_;
  // TriggerMode has one value per TriggerSelector, as on the camera.
  std::map<std::string, std::string, std::less<>> trigger_modes_;
  std::map<std::string, std::int64_t, std::less<>> ints_;
  std::map<std::string, double, std::less<>> floats_;
  std::map<std::string, bool, std::less<>> bools_;
};

}  // namespace venimapping::camera::fakes
