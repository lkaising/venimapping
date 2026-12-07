// -----------------------------------------------------------------------------
//  Filename: fake_camera_gateway.cpp
//
//  Purpose:  Implements the scripted camera gateway with a feature map, stream states,
//            and a call log.
//
//  Copyright (C) 2026 Logan Kaising.  All rights reserved.
// -----------------------------------------------------------------------------

#include "fake_camera_gateway.hpp"

#include <gtest/gtest.h>

#include <format>

namespace venimapping::camera::fakes {

namespace {

constexpr std::string_view kPixelFormat = "PixelFormat";
constexpr std::string_view kWidth = "Width";
constexpr std::string_view kHeight = "Height";
constexpr std::string_view kTriggerSelector = "TriggerSelector";
constexpr std::string_view kTriggerMode = "TriggerMode";
constexpr std::string_view kFrameRateEnable = "AcquisitionFrameRateEnable";
constexpr std::string_view kFrameRate = "AcquisitionFrameRate";

[[nodiscard]] Error unknown_feature(std::string_view name)
{
  ADD_FAILURE() << "the fake gateway has no feature " << name;
  return Error::from_driver(kVmbErrorInternalFault,
                            std::format("the fake gateway has no feature {}", name));
}

[[nodiscard]] Error access_error(std::string_view name)
{
  return Error::from_driver(kVmbErrorInvalidAccess,
                            std::format("{} is not writable in the current camera state", name));
}

template <typename Value>
inline constexpr bool kScriptable =
    std::is_same_v<Value, bool> || std::is_same_v<Value, std::int64_t> ||
    std::is_same_v<Value, double> || std::is_same_v<Value, std::string>;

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
  ADD_FAILURE() << "the script for " << method << " returns a value of another type";
  return std::nullopt;
}

// The controller has no use for these calls. Without a script the fake returns an error,
// so an unexpected call shows in the result. A script supplies the result.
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

[[nodiscard]] Expected<void> scripted_error_or_success(const std::optional<ScriptedResult>& scripted)
{
  if (scripted && scripted->error) {
    return std::unexpected(*scripted->error);
  }
  return {};
}

// A scripted error still returns, because a gateway timeout hides the camera answer. The
// camera refusal leaves the value unchanged and replaces a scripted success.
[[nodiscard]] Expected<void> refused_write(const std::optional<ScriptedResult>& scripted,
                                           Error refusal)
{
  if (scripted && scripted->error) {
    return std::unexpected(*scripted->error);
  }
  return std::unexpected(std::move(refusal));
}

}  // namespace

Error fake_driver_error(std::int32_t code)
{
  return Error::from_driver(code, std::format("fake driver error {}", code));
}

Error fake_gateway_timeout()
{
  return Error::from_gateway(kGatewayResponseTimeout,
                             "fake gateway timeout: the driver did not answer in time");
}

FakeCameraGateway::FakeCameraGateway()
    : enums_{{std::string{kPixelFormat}, "Mono8"},
             {std::string{kTriggerSelector}, "AcquisitionStart"}},
      trigger_modes_{{"FrameStart", "Off"}, {"AcquisitionStart", "On"}},
      ints_{{std::string{kWidth}, 1296}, {std::string{kHeight}, 1032}},
      floats_{{std::string{kFrameRate}, 30.0}, {"ExposureTime", 4999.455}},
      bools_{{std::string{kFrameRateEnable}, true}}
{
}

// --- Script --------------------------------------------------------------------

void FakeCameraGateway::script(GatewayMethod method, std::vector<ScriptedResult> results)
{
  script(method, std::string{}, std::move(results));
}

void FakeCameraGateway::script(GatewayMethod method,
                               const std::string& feature,
                               std::vector<ScriptedResult> results)
{
  const std::lock_guard lock{mutex_};
  auto& queued = scripts_[CallKey{method, feature}];
  for (auto& result : results) {
    queued.push_back(std::move(result));
  }
}

void FakeCameraGateway::delay(GatewayMethod method, std::chrono::milliseconds duration)
{
  delay(method, std::string{}, duration);
}

void FakeCameraGateway::delay(GatewayMethod method,
                              const std::string& feature,
                              std::chrono::milliseconds duration)
{
  const std::lock_guard lock{mutex_};
  delays_[CallKey{method, feature}] = duration;
}

void FakeCameraGateway::on_stream_start(std::function<void()> callback)
{
  const std::lock_guard lock{mutex_};
  on_stream_start_ = std::move(callback);
}

// --- Thread --------------------------------------------------------------------

void FakeCameraGateway::bind_to_current_thread()
{
  const std::lock_guard lock{mutex_};
  bound_thread_ = std::this_thread::get_id();
}

// --- State ---------------------------------------------------------------------

void FakeCameraGateway::set_stream_state(FakeStreamState state)
{
  const std::lock_guard lock{mutex_};
  stream_state_ = state;
}

FakeStreamState FakeCameraGateway::stream_state() const
{
  const std::lock_guard lock{mutex_};
  return stream_state_;
}

void FakeCameraGateway::set_enum(const std::string& name, std::string value)
{
  const std::lock_guard lock{mutex_};
  enums_[name] = std::move(value);
}

void FakeCameraGateway::set_trigger_mode(const std::string& selector, std::string mode)
{
  const std::lock_guard lock{mutex_};
  trigger_modes_[selector] = std::move(mode);
}

void FakeCameraGateway::set_int(const std::string& name, std::int64_t value)
{
  const std::lock_guard lock{mutex_};
  ints_[name] = value;
}

void FakeCameraGateway::set_float(const std::string& name, double value)
{
  const std::lock_guard lock{mutex_};
  floats_[name] = value;
}

void FakeCameraGateway::set_bool(const std::string& name, bool value)
{
  const std::lock_guard lock{mutex_};
  bools_[name] = value;
}

std::optional<double> FakeCameraGateway::float_value(const std::string& name) const
{
  const std::lock_guard lock{mutex_};
  const auto found = floats_.find(name);
  if (found == floats_.end()) {
    return std::nullopt;
  }
  return found->second;
}

std::optional<std::string> FakeCameraGateway::trigger_mode(const std::string& selector) const
{
  const std::lock_guard lock{mutex_};
  const auto found = trigger_modes_.find(selector);
  if (found == trigger_modes_.end()) {
    return std::nullopt;
  }
  return found->second;
}

// --- Log -----------------------------------------------------------------------

std::vector<std::string> FakeCameraGateway::calls() const
{
  const std::lock_guard lock{mutex_};
  return calls_;
}

std::vector<std::thread::id> FakeCameraGateway::call_threads() const
{
  const std::lock_guard lock{mutex_};
  return call_threads_;
}

std::vector<FeatureModule> FakeCameraGateway::feature_modules() const
{
  const std::lock_guard lock{mutex_};
  return feature_modules_;
}

void FakeCameraGateway::note(std::string entry)
{
  {
    const std::lock_guard lock{mutex_};
    calls_.push_back(std::move(entry));
    call_threads_.push_back(std::this_thread::get_id());
  }
  logged_.notify_all();
}

bool FakeCameraGateway::wait_for_call(const std::string& entry,
                                      std::chrono::milliseconds limit) const
{
  std::unique_lock lock{mutex_};
  return logged_.wait_for(lock, limit, [this, &entry] {
    return std::ranges::find(calls_, entry) != calls_.end();
  });
}

// --- Call plumbing --------------------------------------------------------------

std::optional<ScriptedResult> FakeCameraGateway::begin_call(GatewayMethod method,
                                                            const std::string& feature,
                                                            std::string entry,
                                                            std::optional<FeatureModule> module)
{
  std::optional<ScriptedResult> scripted;
  std::chrono::milliseconds pause{0};
  {
    const std::lock_guard lock{mutex_};
    calls_.push_back(std::move(entry));
    call_threads_.push_back(std::this_thread::get_id());
    if (bound_thread_ != std::thread::id{} && bound_thread_ != std::this_thread::get_id()) {
      ADD_FAILURE() << "gateway call \"" << calls_.back()
                    << "\" came from a thread other than the bound worker thread";
    }
    if (module) {
      feature_modules_.push_back(*module);
      if (*module != FeatureModule::kRemoteDevice) {
        ADD_FAILURE() << "feature call \"" << calls_.back() << "\" uses module "
                      << static_cast<int>(*module) << " and not kRemoteDevice";
      }
    }
    scripted = pop_script(method, feature);
    pause = pop_delay(method, feature);
  }
  logged_.notify_all();
  // The delay runs outside the lock, so the log stays readable while a call blocks.
  if (pause > std::chrono::milliseconds::zero()) {
    std::this_thread::sleep_for(pause);
  }
  return scripted;
}

std::optional<ScriptedResult> FakeCameraGateway::pop_script(GatewayMethod method,
                                                            const std::string& feature)
{
  for (const CallKey& key : {CallKey{method, feature}, CallKey{method, std::string{}}}) {
    const auto found = scripts_.find(key);
    if (found == scripts_.end() || found->second.empty()) {
      continue;
    }
    ScriptedResult next = std::move(found->second.front());
    found->second.pop_front();
    return next;
  }
  return std::nullopt;
}

std::chrono::milliseconds FakeCameraGateway::pop_delay(GatewayMethod method,
                                                       const std::string& feature)
{
  for (const CallKey& key : {CallKey{method, feature}, CallKey{method, std::string{}}}) {
    const auto found = delays_.find(key);
    if (found == delays_.end()) {
      continue;
    }
    const std::chrono::milliseconds duration = found->second;
    delays_.erase(found);
    return duration;
  }
  return std::chrono::milliseconds::zero();
}

std::optional<Error> FakeCameraGateway::write_refusal(std::string_view name) const
{
  if (locked_while_streaming(name)) {
    return access_error(name);
  }
  // AcquisitionFrameRate is read only while AcquisitionFrameRateEnable is false.
  if (name == kFrameRate) {
    const auto enable = bools_.find(kFrameRateEnable);
    if (enable == bools_.end() || !enable->second) {
      return access_error(name);
    }
  }
  return std::nullopt;
}

bool FakeCameraGateway::locked_while_streaming(std::string_view name) const
{
  return stream_state_ == FakeStreamState::kActive &&
         (name == kPixelFormat || name == kWidth || name == kHeight || name == kTriggerMode);
}

Expected<void> FakeCameraGateway::stream_call(GatewayMethod method,
                                              std::string_view entry,
                                              FakeStreamState target)
{
  const auto scripted = begin_call(method, std::string{}, std::string{entry}, std::nullopt);
  if (method == GatewayMethod::kStreamStart) {
    std::function<void()> callback;
    {
      const std::lock_guard lock{mutex_};
      callback = on_stream_start_;
    }
    if (callback) {
      callback();
    }
  }

  const std::lock_guard lock{mutex_};
  const bool transitional =
      stream_state_ == FakeStreamState::kStarting || stream_state_ == FakeStreamState::kStopping;
  if (scripted && scripted->error) {
    if (scripted->apply && !transitional) {
      stream_state_ = target;
    }
    return std::unexpected(*scripted->error);
  }
  // The driver answers -15 in a transitional state, also where a script expects success.
  if (transitional) {
    return std::unexpected(Error::from_driver(
        kVmbErrorInvalidCall, std::format("{} in a transitional stream state", entry)));
  }
  // A scripted success with no apply is a call that the camera ignored. A start while
  // active and a stop while stopped succeed with no effect.
  if (!scripted || scripted->apply) {
    stream_state_ = target;
  }
  return {};
}

// --- CameraGateway --------------------------------------------------------------

Expected<bool> FakeCameraGateway::connection_status()
{
  const auto scripted =
      begin_call(GatewayMethod::kConnectionStatus, std::string{}, "connection_status", std::nullopt);
  if (scripted && scripted->error) {
    return std::unexpected(*scripted->error);
  }
  if (auto connected = scripted_value<bool>(scripted, "connection_status")) {
    return *connected;
  }
  return true;
}

Expected<CameraStatus> FakeCameraGateway::camera_status()
{
  const auto scripted =
      begin_call(GatewayMethod::kCameraStatus, std::string{}, "camera_status", std::nullopt);
  ADD_FAILURE() << "camera_status() was called; it moves TriggerSelector to its last value";
  return not_modeled<CameraStatus>(scripted, "camera_status");
}

Expected<void> FakeCameraGateway::stream_start()
{
  return stream_call(GatewayMethod::kStreamStart, "stream_start", FakeStreamState::kActive);
}

Expected<void> FakeCameraGateway::stream_stop()
{
  return stream_call(GatewayMethod::kStreamStop, "stream_stop", FakeStreamState::kStopped);
}

Expected<void> FakeCameraGateway::settings_save(const std::string& filename)
{
  const auto scripted = begin_call(GatewayMethod::kSettingsSave,
                                   std::string{},
                                   std::format("settings_save {}", filename),
                                   std::nullopt);
  return not_modeled<void>(scripted, "settings_save");
}

Expected<void> FakeCameraGateway::settings_load(const std::string& filename)
{
  const auto scripted = begin_call(GatewayMethod::kSettingsLoad,
                                   std::string{},
                                   std::format("settings_load {}", filename),
                                   std::nullopt);
  return not_modeled<void>(scripted, "settings_load");
}

Expected<FeatureList> FakeCameraGateway::feature_list_get(FeatureModule feature_module)
{
  const auto scripted =
      begin_call(GatewayMethod::kFeatureListGet, std::string{}, "feature_list_get", feature_module);
  return not_modeled<FeatureList>(scripted, "feature_list_get");
}

Expected<FeatureInfoList> FakeCameraGateway::feature_info_list_get(
    const FeatureList& feature_list,
    FeatureModule feature_module)
{
  const auto scripted = begin_call(GatewayMethod::kFeatureInfoListGet,
                                   std::string{},
                                   std::format("feature_info_list_get {}", feature_list.names.size()),
                                   feature_module);
  return not_modeled<FeatureInfoList>(scripted, "feature_info_list_get");
}

Expected<FeatureAccessMode> FakeCameraGateway::feature_access_mode_get(
    const std::string& feature_name,
    FeatureModule feature_module)
{
  const auto scripted = begin_call(GatewayMethod::kFeatureAccessModeGet,
                                   feature_name,
                                   std::format("access_mode_get {}", feature_name),
                                   feature_module);
  return not_modeled<FeatureAccessMode>(scripted, "feature_access_mode_get");
}

Expected<std::int64_t> FakeCameraGateway::feature_int_get(const std::string& feature_name,
                                                          FeatureModule feature_module)
{
  const auto scripted = begin_call(GatewayMethod::kFeatureIntGet,
                                   feature_name,
                                   std::format("int_get {}", feature_name),
                                   feature_module);
  if (scripted && scripted->error) {
    return std::unexpected(*scripted->error);
  }
  if (auto value = scripted_value<std::int64_t>(scripted, "feature_int_get")) {
    return *value;
  }
  const std::lock_guard lock{mutex_};
  const auto found = ints_.find(feature_name);
  if (found == ints_.end()) {
    return std::unexpected(unknown_feature(feature_name));
  }
  return found->second;
}

Expected<void> FakeCameraGateway::feature_int_set(const std::string& feature_name,
                                                  std::int64_t value,
                                                  FeatureModule feature_module)
{
  const auto scripted = begin_call(GatewayMethod::kFeatureIntSet,
                                   feature_name,
                                   std::format("int_set {} {}", feature_name, value),
                                   feature_module);
  const std::lock_guard lock{mutex_};
  if (auto refusal = write_refusal(feature_name)) {
    return refused_write(scripted, std::move(*refusal));
  }
  if (scripted && !scripted->apply) {
    return scripted_error_or_success(scripted);
  }
  const auto found = ints_.find(feature_name);
  if (found == ints_.end()) {
    return std::unexpected(unknown_feature(feature_name));
  }
  found->second = value;
  return scripted_error_or_success(scripted);
}

Expected<FeatureIntInfo> FakeCameraGateway::feature_int_info_get(const std::string& feature_name,
                                                                 FeatureModule feature_module)
{
  const auto scripted = begin_call(GatewayMethod::kFeatureIntInfoGet,
                                   feature_name,
                                   std::format("int_info_get {}", feature_name),
                                   feature_module);
  return not_modeled<FeatureIntInfo>(scripted, "feature_int_info_get");
}

Expected<double> FakeCameraGateway::feature_float_get(const std::string& feature_name,
                                                      FeatureModule feature_module)
{
  const auto scripted = begin_call(GatewayMethod::kFeatureFloatGet,
                                   feature_name,
                                   std::format("float_get {}", feature_name),
                                   feature_module);
  if (scripted && scripted->error) {
    return std::unexpected(*scripted->error);
  }
  if (auto value = scripted_value<double>(scripted, "feature_float_get")) {
    return *value;
  }
  const std::lock_guard lock{mutex_};
  const auto found = floats_.find(feature_name);
  if (found == floats_.end()) {
    return std::unexpected(unknown_feature(feature_name));
  }
  return found->second;
}

Expected<void> FakeCameraGateway::feature_float_set(const std::string& feature_name,
                                                    double value,
                                                    FeatureModule feature_module)
{
  const auto scripted = begin_call(GatewayMethod::kFeatureFloatSet,
                                   feature_name,
                                   std::format("float_set {} {}", feature_name, value),
                                   feature_module);
  const std::lock_guard lock{mutex_};
  if (auto refusal = write_refusal(feature_name)) {
    return refused_write(scripted, std::move(*refusal));
  }
  if (scripted && !scripted->apply) {
    return scripted_error_or_success(scripted);
  }
  const auto found = floats_.find(feature_name);
  if (found == floats_.end()) {
    return std::unexpected(unknown_feature(feature_name));
  }
  found->second = value;
  return scripted_error_or_success(scripted);
}

Expected<FeatureFloatInfo> FakeCameraGateway::feature_float_info_get(
    const std::string& feature_name,
    FeatureModule feature_module)
{
  const auto scripted = begin_call(GatewayMethod::kFeatureFloatInfoGet,
                                   feature_name,
                                   std::format("float_info_get {}", feature_name),
                                   feature_module);
  return not_modeled<FeatureFloatInfo>(scripted, "feature_float_info_get");
}

Expected<std::string> FakeCameraGateway::feature_string_get(const std::string& feature_name,
                                                            FeatureModule feature_module)
{
  const auto scripted = begin_call(GatewayMethod::kFeatureStringGet,
                                   feature_name,
                                   std::format("string_get {}", feature_name),
                                   feature_module);
  return not_modeled<std::string>(scripted, "feature_string_get");
}

Expected<void> FakeCameraGateway::feature_string_set(const std::string& feature_name,
                                                     const std::string& value,
                                                     FeatureModule feature_module)
{
  const auto scripted = begin_call(GatewayMethod::kFeatureStringSet,
                                   feature_name,
                                   std::format("string_set {} {}", feature_name, value),
                                   feature_module);
  return not_modeled<void>(scripted, "feature_string_set");
}

Expected<std::int64_t> FakeCameraGateway::feature_string_info_get(
    const std::string& feature_name,
    FeatureModule feature_module)
{
  const auto scripted = begin_call(GatewayMethod::kFeatureStringInfoGet,
                                   feature_name,
                                   std::format("string_info_get {}", feature_name),
                                   feature_module);
  return not_modeled<std::int64_t>(scripted, "feature_string_info_get");
}

Expected<bool> FakeCameraGateway::feature_bool_get(const std::string& feature_name,
                                                   FeatureModule feature_module)
{
  const auto scripted = begin_call(GatewayMethod::kFeatureBoolGet,
                                   feature_name,
                                   std::format("bool_get {}", feature_name),
                                   feature_module);
  if (scripted && scripted->error) {
    return std::unexpected(*scripted->error);
  }
  if (auto value = scripted_value<bool>(scripted, "feature_bool_get")) {
    return *value;
  }
  const std::lock_guard lock{mutex_};
  const auto found = bools_.find(feature_name);
  if (found == bools_.end()) {
    return std::unexpected(unknown_feature(feature_name));
  }
  return found->second;
}

Expected<void> FakeCameraGateway::feature_bool_set(const std::string& feature_name,
                                                   bool value,
                                                   FeatureModule feature_module)
{
  const auto scripted = begin_call(GatewayMethod::kFeatureBoolSet,
                                   feature_name,
                                   std::format("bool_set {} {}", feature_name, value),
                                   feature_module);
  const std::lock_guard lock{mutex_};
  if (auto refusal = write_refusal(feature_name)) {
    return refused_write(scripted, std::move(*refusal));
  }
  if (scripted && !scripted->apply) {
    return scripted_error_or_success(scripted);
  }
  const auto found = bools_.find(feature_name);
  if (found == bools_.end()) {
    return std::unexpected(unknown_feature(feature_name));
  }
  found->second = value;
  return scripted_error_or_success(scripted);
}

Expected<std::string> FakeCameraGateway::feature_enum_get(const std::string& feature_name,
                                                          FeatureModule feature_module)
{
  const auto scripted = begin_call(GatewayMethod::kFeatureEnumGet,
                                   feature_name,
                                   std::format("enum_get {}", feature_name),
                                   feature_module);
  if (scripted && scripted->error) {
    return std::unexpected(*scripted->error);
  }
  if (auto value = scripted_value<std::string>(scripted, "feature_enum_get")) {
    return *value;
  }
  const std::lock_guard lock{mutex_};
  if (feature_name == kTriggerMode) {
    // The mode of the current selector, which is the wrong entry without a selector write.
    const auto selector = enums_.find(kTriggerSelector);
    if (selector != enums_.end()) {
      const auto mode = trigger_modes_.find(selector->second);
      if (mode != trigger_modes_.end()) {
        return mode->second;
      }
    }
    return std::unexpected(unknown_feature(feature_name));
  }
  const auto found = enums_.find(feature_name);
  if (found == enums_.end()) {
    return std::unexpected(unknown_feature(feature_name));
  }
  return found->second;
}

Expected<void> FakeCameraGateway::feature_enum_set(const std::string& feature_name,
                                                   const std::string& value,
                                                   FeatureModule feature_module)
{
  const auto scripted = begin_call(GatewayMethod::kFeatureEnumSet,
                                   feature_name,
                                   std::format("enum_set {} {}", feature_name, value),
                                   feature_module);
  const std::lock_guard lock{mutex_};
  if (auto refusal = write_refusal(feature_name)) {
    return refused_write(scripted, std::move(*refusal));
  }
  if (scripted && !scripted->apply) {
    return scripted_error_or_success(scripted);
  }
  if (feature_name == kTriggerMode) {
    trigger_modes_[enums_[std::string{kTriggerSelector}]] = value;
  } else if (const auto found = enums_.find(feature_name); found != enums_.end()) {
    found->second = value;
  } else {
    return std::unexpected(unknown_feature(feature_name));
  }
  return scripted_error_or_success(scripted);
}

Expected<FeatureEnumInfo> FakeCameraGateway::feature_enum_info_get(
    const std::string& feature_name,
    FeatureModule feature_module)
{
  const auto scripted = begin_call(GatewayMethod::kFeatureEnumInfoGet,
                                   feature_name,
                                   std::format("enum_info_get {}", feature_name),
                                   feature_module);
  return not_modeled<FeatureEnumInfo>(scripted, "feature_enum_info_get");
}

Expected<std::int64_t> FakeCameraGateway::feature_enum_as_int_get(const std::string& feature_name,
                                                                  const std::string& option,
                                                                  FeatureModule feature_module)
{
  const auto scripted = begin_call(GatewayMethod::kFeatureEnumAsIntGet,
                                   feature_name,
                                   std::format("enum_as_int_get {} {}", feature_name, option),
                                   feature_module);
  return not_modeled<std::int64_t>(scripted, "feature_enum_as_int_get");
}

Expected<std::string> FakeCameraGateway::feature_enum_as_string_get(
    const std::string& feature_name,
    std::int64_t value,
    FeatureModule feature_module)
{
  const auto scripted = begin_call(GatewayMethod::kFeatureEnumAsStringGet,
                                   feature_name,
                                   std::format("enum_as_string_get {} {}", feature_name, value),
                                   feature_module);
  return not_modeled<std::string>(scripted, "feature_enum_as_string_get");
}

Expected<void> FakeCameraGateway::feature_command_run(const std::string& feature_name,
                                                      FeatureModule feature_module)
{
  const auto scripted = begin_call(GatewayMethod::kFeatureCommandRun,
                                   feature_name,
                                   std::format("command_run {}", feature_name),
                                   feature_module);
  return not_modeled<void>(scripted, "feature_command_run");
}

Expected<bool> FakeCameraGateway::feature_command_is_done(const std::string& feature_name,
                                                          FeatureModule feature_module)
{
  const auto scripted = begin_call(GatewayMethod::kFeatureCommandIsDone,
                                   feature_name,
                                   std::format("command_is_done {}", feature_name),
                                   feature_module);
  return not_modeled<bool>(scripted, "feature_command_is_done");
}

Expected<FeatureRawValue> FakeCameraGateway::feature_raw_get(const std::string& feature_name,
                                                             FeatureModule feature_module)
{
  const auto scripted = begin_call(GatewayMethod::kFeatureRawGet,
                                   feature_name,
                                   std::format("raw_get {}", feature_name),
                                   feature_module);
  return not_modeled<FeatureRawValue>(scripted, "feature_raw_get");
}

Expected<void> FakeCameraGateway::feature_raw_set(const std::string& feature_name,
                                                  const FeatureRawValue& value,
                                                  FeatureModule feature_module)
{
  const auto scripted = begin_call(GatewayMethod::kFeatureRawSet,
                                   feature_name,
                                   std::format("raw_set {} {}", feature_name, value.bytes.size()),
                                   feature_module);
  return not_modeled<void>(scripted, "feature_raw_set");
}

Expected<std::int64_t> FakeCameraGateway::feature_raw_info_get(const std::string& feature_name,
                                                               FeatureModule feature_module)
{
  const auto scripted = begin_call(GatewayMethod::kFeatureRawInfoGet,
                                   feature_name,
                                   std::format("raw_info_get {}", feature_name),
                                   feature_module);
  return not_modeled<std::int64_t>(scripted, "feature_raw_info_get");
}

}  // namespace venimapping::camera::fakes
