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

  // --- Thread ---
  // Binds the calling thread, as the VimbaX gateway does. After the bind, a CameraGateway
  // call from another thread fails the test.
  void bind_to_current_thread();

  // --- State ---
  void set_stream_state(FakeStreamState state);
  [[nodiscard]] FakeStreamState stream_state() const;
  void set_enum(const std::string& name, std::string value);
  void set_trigger_mode(const std::string& selector, std::string mode);
  void set_int(const std::string& name, std::int64_t value);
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

  // --- CameraGateway ---
  [[nodiscard]] Expected<bool> connection_status() override;
  [[nodiscard]] Expected<CameraStatus> camera_status() override;
  [[nodiscard]] Expected<void> stream_start() override;
  [[nodiscard]] Expected<void> stream_stop() override;
  [[nodiscard]] Expected<void> settings_save(const std::string& filename) override;
  [[nodiscard]] Expected<void> settings_load(const std::string& filename) override;
  [[nodiscard]] Expected<FeatureList> feature_list_get(FeatureModule feature_module) override;
  [[nodiscard]] Expected<FeatureInfoList> feature_info_list_get(
      const FeatureList& feature_list,
      FeatureModule feature_module) override;
  [[nodiscard]] Expected<FeatureAccessMode> feature_access_mode_get(
      const std::string& feature_name,
      FeatureModule feature_module) override;
  [[nodiscard]] Expected<std::int64_t> feature_int_get(const std::string& feature_name,
                                                       FeatureModule feature_module) override;
  [[nodiscard]] Expected<void> feature_int_set(const std::string& feature_name,
                                               std::int64_t value,
                                               FeatureModule feature_module) override;
  [[nodiscard]] Expected<FeatureIntInfo> feature_int_info_get(
      const std::string& feature_name,
      FeatureModule feature_module) override;
  [[nodiscard]] Expected<double> feature_float_get(const std::string& feature_name,
                                                   FeatureModule feature_module) override;
  [[nodiscard]] Expected<void> feature_float_set(const std::string& feature_name,
                                                 double value,
                                                 FeatureModule feature_module) override;
  [[nodiscard]] Expected<FeatureFloatInfo> feature_float_info_get(
      const std::string& feature_name,
      FeatureModule feature_module) override;
  [[nodiscard]] Expected<std::string> feature_string_get(const std::string& feature_name,
                                                         FeatureModule feature_module) override;
  [[nodiscard]] Expected<void> feature_string_set(const std::string& feature_name,
                                                  const std::string& value,
                                                  FeatureModule feature_module) override;
  [[nodiscard]] Expected<std::int64_t> feature_string_info_get(
      const std::string& feature_name,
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
  [[nodiscard]] Expected<FeatureEnumInfo> feature_enum_info_get(
      const std::string& feature_name,
      FeatureModule feature_module) override;
  [[nodiscard]] Expected<std::int64_t> feature_enum_as_int_get(
      const std::string& feature_name,
      const std::string& option,
      FeatureModule feature_module) override;
  [[nodiscard]] Expected<std::string> feature_enum_as_string_get(
      const std::string& feature_name,
      std::int64_t value,
      FeatureModule feature_module) override;
  [[nodiscard]] Expected<void> feature_command_run(const std::string& feature_name,
                                                   FeatureModule feature_module) override;
  [[nodiscard]] Expected<bool> feature_command_is_done(const std::string& feature_name,
                                                       FeatureModule feature_module) override;
  [[nodiscard]] Expected<FeatureRawValue> feature_raw_get(const std::string& feature_name,
                                                          FeatureModule feature_module) override;
  [[nodiscard]] Expected<void> feature_raw_set(const std::string& feature_name,
                                               const FeatureRawValue& value,
                                               FeatureModule feature_module) override;
  [[nodiscard]] Expected<std::int64_t> feature_raw_info_get(
      const std::string& feature_name,
      FeatureModule feature_module) override;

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

  mutable std::mutex mutex_;
  mutable std::condition_variable logged_;
  std::vector<std::string> calls_;
  std::vector<std::thread::id> call_threads_;
  std::vector<FeatureModule> feature_modules_;
  std::map<CallKey, std::deque<ScriptedResult>> scripts_;
  std::map<CallKey, std::chrono::milliseconds> delays_;
  std::function<void()> on_stream_start_;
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
