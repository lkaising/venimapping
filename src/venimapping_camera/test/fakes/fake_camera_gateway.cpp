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

#include <algorithm>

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
[[nodiscard]] std::optional<Value> lookup(const FeatureMap<Value>& values, const std::string& name)
{
  const auto found = values.find(name);
  return found == values.end() ? std::nullopt : std::optional<Value>{found->second};
}

template <typename Value>
[[nodiscard]] Expected<Value> find_value(const FeatureMap<Value>& values, const std::string& name)
{
  if (auto value = lookup(values, name)) {
    return *std::move(value);
  }
  return std::unexpected(unknown_feature(name));
}

template <typename Value>
[[nodiscard]] Expected<void> store_value(FeatureMap<Value>& values,
                                         const std::string& name,
                                         const Value& value)
{
  const auto found = values.find(name);
  if (found == values.end()) {
    return std::unexpected(unknown_feature(name));
  }
  found->second = value;
  return {};
}

}  // namespace

void report_script_type_mismatch(std::string_view method)
{
  ADD_FAILURE() << "the script for " << method << " returns a value of another type";
}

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
  std::ranges::move(results, std::back_inserter(queued));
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

void FakeCameraGateway::on_stream_stop(std::function<void()> callback)
{
  const std::lock_guard lock{mutex_};
  on_stream_stop_ = std::move(callback);
}

void FakeCameraGateway::bind_to_current_thread()
{
  const std::lock_guard lock{mutex_};
  bound_thread_ = std::this_thread::get_id();
}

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
  return lookup(floats_, name);
}

std::optional<std::string> FakeCameraGateway::trigger_mode(const std::string& selector) const
{
  const std::lock_guard lock{mutex_};
  return lookup(trigger_modes_, selector);
}

std::vector<std::string> FakeCameraGateway::calls() const
{
  const std::lock_guard lock{mutex_};
  return calls_;
}

std::vector<std::chrono::steady_clock::time_point> FakeCameraGateway::call_times() const
{
  const std::lock_guard lock{mutex_};
  return call_times_;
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
    call_times_.push_back(std::chrono::steady_clock::now());
    calls_.push_back(std::move(entry));
    call_threads_.push_back(std::this_thread::get_id());
  }
  logged_.notify_all();
}

bool FakeCameraGateway::wait_for_call(const std::string& entry,
                                      std::chrono::milliseconds limit) const
{
  return wait_for_call_count(entry, 1, limit);
}

bool FakeCameraGateway::wait_for_call_count(const std::string& entry,
                                            std::size_t count,
                                            std::chrono::milliseconds limit) const
{
  std::unique_lock lock{mutex_};
  return logged_.wait_for(lock, limit, [this, &entry, count] {
    return std::cmp_greater_equal(std::ranges::count(calls_, entry), count);
  });
}

std::optional<ScriptedResult> FakeCameraGateway::begin_call(GatewayMethod method,
                                                            const std::string& feature,
                                                            std::string entry,
                                                            std::optional<FeatureModule> module)
{
  std::optional<ScriptedResult> scripted;
  std::chrono::milliseconds pause{0};
  {
    const std::lock_guard lock{mutex_};
    call_times_.push_back(std::chrono::steady_clock::now());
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
    if (const auto found = scripts_.find(key); found != scripts_.end() && !found->second.empty()) {
      ScriptedResult next = std::move(found->second.front());
      found->second.pop_front();
      return next;
    }
  }
  return std::nullopt;
}

std::chrono::milliseconds FakeCameraGateway::pop_delay(GatewayMethod method,
                                                       const std::string& feature)
{
  for (const CallKey& key : {CallKey{method, feature}, CallKey{method, std::string{}}}) {
    if (const auto found = delays_.find(key); found != delays_.end()) {
      const std::chrono::milliseconds duration = found->second;
      delays_.erase(found);
      return duration;
    }
  }
  return std::chrono::milliseconds::zero();
}

std::optional<Error> FakeCameraGateway::write_refusal(std::string_view name) const
{
  if (stream_state_ == FakeStreamState::kActive &&
      (name == kPixelFormat || name == kWidth || name == kHeight || name == kTriggerMode)) {
    return access_error(name);
  }
  if (name == kFrameRate && !bools_.find(kFrameRateEnable)->second) {
    return access_error(name);
  }
  return std::nullopt;
}

Expected<void> FakeCameraGateway::stream_call(GatewayMethod method,
                                              std::string_view entry,
                                              FakeStreamState target)
{
  const auto scripted = begin_call(method, std::string{}, std::string{entry}, std::nullopt);
  std::function<void()> callback;
  {
    const std::lock_guard lock{mutex_};
    callback = method == GatewayMethod::kStreamStart ? on_stream_start_ : on_stream_stop_;
  }
  if (callback) {
    callback();
  }

  const std::lock_guard lock{mutex_};
  const bool transitional =
      stream_state_ == FakeStreamState::kStarting || stream_state_ == FakeStreamState::kStopping;
  if (!transitional && (!scripted || scripted->apply)) {
    stream_state_ = target;
  }
  if (scripted && scripted->error) {
    return std::unexpected(*scripted->error);
  }
  if (transitional) {
    return std::unexpected(Error::from_driver(
        kVmbErrorInvalidCall, std::format("{} in a transitional stream state", entry)));
  }
  return {};
}

template <typename Value, typename Lookup>
Expected<Value> FakeCameraGateway::get_feature(GatewayMethod method,
                                               std::string_view verb,
                                               const std::string& feature_name,
                                               FeatureModule module,
                                               const Lookup& lookup)
{
  const auto scripted =
      begin_call(method, feature_name, std::format("{} {}", verb, feature_name), module);
  if (scripted && scripted->error) {
    return std::unexpected(*scripted->error);
  }
  if (auto value = scripted_value<Value>(scripted, verb)) {
    return *std::move(value);
  }
  const std::lock_guard lock{mutex_};
  return lookup();
}

template <typename Value, typename Store>
Expected<void> FakeCameraGateway::set_feature(GatewayMethod method,
                                              std::string_view verb,
                                              const std::string& feature_name,
                                              const Value& value,
                                              FeatureModule module,
                                              const Store& store)
{
  const auto scripted = begin_call(
      method, feature_name, std::format("{} {} {}", verb, feature_name, value), module);
  const std::optional<Error> scripted_error = scripted ? scripted->error : std::nullopt;
  const std::lock_guard lock{mutex_};
  // A timeout hides the camera refusal, which still prevents the write.
  if (auto refusal = write_refusal(feature_name)) {
    return std::unexpected(scripted_error.value_or(std::move(*refusal)));
  }
  if (!scripted || scripted->apply) {
    if (auto stored = store(); !stored) {
      return stored;
    }
  }
  if (scripted_error) {
    return std::unexpected(*scripted_error);
  }
  return {};
}

std::optional<ScriptedResult> FakeCameraGateway::begin_unmodeled(
    GatewayMethod method,
    std::string_view verb,
    const std::string& feature,
    std::optional<FeatureModule> module,
    std::string_view detail)
{
  std::string entry{verb};
  for (const std::string_view part : {std::string_view{feature}, detail}) {
    if (!part.empty()) {
      entry += std::format(" {}", part);
    }
  }
  return begin_call(method, feature, std::move(entry), module);
}

Expected<bool> FakeCameraGateway::connection_status()
{
  const auto scripted =
      begin_call(GatewayMethod::kConnectionStatus, {}, "connection_status", std::nullopt);
  if (scripted && scripted->error) {
    return std::unexpected(*scripted->error);
  }
  return scripted_value<bool>(scripted, "connection_status").value_or(true);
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

Expected<std::int64_t> FakeCameraGateway::feature_int_get(const std::string& feature_name,
                                                          FeatureModule feature_module)
{
  return get_feature<std::int64_t>(GatewayMethod::kFeatureIntGet, "int_get", feature_name,
                                   feature_module, [this, &feature_name] {
                                     return find_value(ints_, feature_name);
                                   });
}

Expected<void> FakeCameraGateway::feature_int_set(const std::string& feature_name,
                                                  std::int64_t value,
                                                  FeatureModule feature_module)
{
  return set_feature(GatewayMethod::kFeatureIntSet, "int_set", feature_name, value,
                     feature_module, [this, &feature_name, value] {
                       return store_value(ints_, feature_name, value);
                     });
}

Expected<double> FakeCameraGateway::feature_float_get(const std::string& feature_name,
                                                      FeatureModule feature_module)
{
  return get_feature<double>(GatewayMethod::kFeatureFloatGet, "float_get", feature_name,
                             feature_module, [this, &feature_name] {
                               return find_value(floats_, feature_name);
                             });
}

Expected<void> FakeCameraGateway::feature_float_set(const std::string& feature_name,
                                                    double value,
                                                    FeatureModule feature_module)
{
  return set_feature(GatewayMethod::kFeatureFloatSet, "float_set", feature_name, value,
                     feature_module, [this, &feature_name, value] {
                       return store_value(floats_, feature_name, value);
                     });
}

Expected<bool> FakeCameraGateway::feature_bool_get(const std::string& feature_name,
                                                   FeatureModule feature_module)
{
  return get_feature<bool>(GatewayMethod::kFeatureBoolGet, "bool_get", feature_name,
                           feature_module, [this, &feature_name] {
                             return find_value(bools_, feature_name);
                           });
}

Expected<void> FakeCameraGateway::feature_bool_set(const std::string& feature_name,
                                                   bool value,
                                                   FeatureModule feature_module)
{
  return set_feature(GatewayMethod::kFeatureBoolSet, "bool_set", feature_name, value,
                     feature_module, [this, &feature_name, value] {
                       return store_value(bools_, feature_name, value);
                     });
}

Expected<std::string> FakeCameraGateway::feature_enum_get(const std::string& feature_name,
                                                          FeatureModule feature_module)
{
  return get_feature<std::string>(
      GatewayMethod::kFeatureEnumGet, "enum_get", feature_name, feature_module,
      [this, &feature_name]() -> Expected<std::string> {
        if (feature_name != kTriggerMode) {
          return find_value(enums_, feature_name);
        }
        return find_value(trigger_modes_, enums_.find(kTriggerSelector)->second);
      });
}

Expected<void> FakeCameraGateway::feature_enum_set(const std::string& feature_name,
                                                   const std::string& value,
                                                   FeatureModule feature_module)
{
  return set_feature(GatewayMethod::kFeatureEnumSet, "enum_set", feature_name, value,
                     feature_module, [this, &feature_name, &value]() -> Expected<void> {
                       if (feature_name != kTriggerMode) {
                         return store_value(enums_, feature_name, value);
                       }
                       trigger_modes_[enums_.find(kTriggerSelector)->second] = value;
                       return {};
                     });
}

}  // namespace venimapping::camera::fakes
