// -----------------------------------------------------------------------------
//  Filename: camera_feed_probe.cpp
//
//  Purpose:  Temporary probe that checks camera acquisition on one ROS node for
//            design steps 8 and 9.
//
//  Copyright (C) 2026 Logan Kaising.  All rights reserved.
// -----------------------------------------------------------------------------

#include <filesystem>
#include <fstream>

#include "rclcpp/rclcpp.hpp"
#include "sensor_msgs/msg/image.hpp"

#include "venimapping_camera/types/acquisition_error.hpp"
#include "venimapping_camera/vimbax_camera_gateway.hpp"
#include "venimapping_camera/vimbax_frame_source.hpp"

#include "acquisition_support/profile_readback.hpp"

namespace venimapping::camera {
namespace {

using namespace std::chrono_literals;
using Clock = std::chrono::steady_clock;
using Image = sensor_msgs::msg::Image;
using Parameters = rclcpp::AsyncParametersClient;
namespace fs = std::filesystem;
namespace support = acquisition_support;

constexpr auto kRemote = FeatureModule::kRemoteDevice;
constexpr std::int64_t kSecond = 1'000'000'000;
constexpr double kNormalRate = 30.0;
constexpr double kLoadRate = 69.71556;
constexpr double kFastRate = 69.7;
// The Step 8 feed lasts 30 s. A longer feed is the tier 4 unplug check (design section 11).
constexpr double kFeedSeconds = 30.0;
constexpr double kOutageLimitMs = 400.0;
constexpr std::int64_t kRmemLimit = 8'388'608;
constexpr auto kMatchLimit = 5s;
constexpr auto kWedgeRecoveryLimit = 300s;
// 50 calls on a 30 ms grid span 1.47 s of the 1.5 s RTT window.
constexpr std::size_t kRttCalls = 50;
constexpr auto kRttSpacing = 30ms;
constexpr auto kRttWindow = 1500ms;
constexpr std::int64_t kRttMinSpanNs = kSecond;
// Seven frame periods at 69.7 Hz, well below the 250 ms silence floor of the controller.
constexpr std::int64_t kRttStallLimitNs = 100'000'000;

// Returns the byte count of the well-formed UTF-8 sequence that starts text, or 0 (RFC 3629).
std::size_t utf8_sequence(std::string_view text)
{
  const auto lead = static_cast<unsigned char>(text.front());
  if (lead < 0x80) {
    return 1;
  }
  std::size_t size = 0;
  unsigned low = 0x80U;
  unsigned high = 0xBFU;
  if (lead >= 0xC2 && lead <= 0xDF) {
    size = 2;
  } else if (lead >= 0xE0 && lead <= 0xEF) {
    size = 3;
    low = lead == 0xE0 ? 0xA0U : low;
    high = lead == 0xED ? 0x9FU : high;
  } else if (lead >= 0xF0 && lead <= 0xF4) {
    size = 4;
    low = lead == 0xF0 ? 0x90U : low;
    high = lead == 0xF4 ? 0x8FU : high;
  } else {
    return 0;
  }
  if (text.size() < size) {
    return 0;
  }
  for (std::size_t i = 1; i < size; ++i) {
    const unsigned next = static_cast<unsigned char>(text.at(i));
    if (next < (i == 1 ? low : 0x80U) || next > (i == 1 ? high : 0xBFU)) {
      return 0;
    }
  }
  return size;
}

bool valid_utf8(std::string_view text)
{
  while (!text.empty()) {
    const auto size = utf8_sequence(text);
    if (size == 0) {
      return false;
    }
    text.remove_prefix(size);
  }
  return true;
}

// Keep counters and clock samples as integers through serialization.
struct Json;
using Object = std::map<std::string, Json>;
using Array = std::vector<Json>;

// Each value holds one complete JSON fragment. Only the constructors encode values.
struct Json {
  std::string text = "null";

  Json() = default;
  explicit(false) Json(std::nullptr_t) {}
  explicit(false) Json(std::integral auto value) : text(std::format("{}", value)) {}

  explicit(false) Json(double value)
  {
    if (std::isfinite(value)) {
      text = std::format("{}", value);
      if (text.find_first_of(".eE") == std::string::npos) {
        text += ".0";
      }
    }
  }

  explicit(false) Json(const std::string& value) : Json(std::string_view{value}) {}
  explicit(false) Json(const char* value) : Json(std::string_view{value}) {}

  // Each malformed UTF-8 byte becomes U+FFFD, so a report with bad input still decodes.
  explicit(false) Json(std::string_view value) : text{"\""}
  {
    while (!value.empty()) {
      const auto size = utf8_sequence(value);
      const auto ch = static_cast<unsigned char>(value.front());
      if (size == 0) {
        text += "\\ufffd";
        value.remove_prefix(1);
        continue;
      }
      if (ch == '"' || ch == '\\') {
        text += '\\';
      }
      if (ch < 32) {
        text += std::format("\\u{:04x}", ch);
      } else {
        text += value.substr(0, size);
      }
      value.remove_prefix(size);
    }
    text += '"';
  }

  explicit(false) Json(const Object& fields) : text{"{"}
  {
    for (const auto& [name, value] : fields) {
      if (text.size() > 1) {
        text += ',';
      }
      text += Json{name}.text;
      text += ':';
      text += value.text;
    }
    text += '}';
  }

  explicit(false) Json(const Array& items) : text{"["}
  {
    for (const auto& item : items) {
      if (text.size() > 1) {
        text += ',';
      }
      text += item.text;
    }
    text += ']';
  }
};

struct Failure final : std::runtime_error {
  Failure(const std::string& text, std::string category)
      : std::runtime_error(text), kind(std::move(category))
  {
  }
  std::string kind;
};

void require(bool ok, const std::string& message, const std::string& kind = "probe")
{
  if (!ok) {
    throw Failure(message, kind);
  }
}

template <typename T>
T checked(Expected<T> result, std::string_view operation)
{
  if (!result) {
    const auto& error = result.error();
    const bool profile = is_acquisition(error, AcquisitionCode::kProfileMismatch) ||
                         is_acquisition(error, AcquisitionCode::kFormatNotStreamable);
    const auto* category = error.domain() == ErrorDomain::kAcquisition ? "probe" : "driver";
    throw Failure(std::format("{} failed with {}", operation, support::describe_error(error)),
                  profile ? "profile" : category);
  }
  if constexpr (!std::is_void_v<T>) {
    return std::move(*result);
  }
}

struct Options {
  bool help = false;
  // True for an explicit --mode, also an empty one. Only an omitted flag uses the ROS mode.
  bool mode_given = false;
  std::string mode;
  std::string output;
  std::string attempt_id;
  std::string camera_namespace;
  fs::path expected_settings;
  std::optional<double> duration;
  std::string driver_log;
  AcquisitionProfile profile;

  std::string topic() const { return camera_namespace + "/image_raw"; }
};

struct Report {
  Object data{{"schema_version", 1},
              {"clean_shutdown_ok", false},
              {"status_after_close_streaming", true},
              {"status_after_close_known", false}};
  std::string error;
  std::string kind;
  // True after a post-close status call reads streaming false. The 30 Hz restore needs it.
  bool camera_stopped = false;

  // Keep the first failure and append any errors from independent cleanup steps.
  void fail(const std::string& message, const std::string& category)
  {
    if (error.empty()) {
      kind = category;
    } else {
      error += ". ";
    }
    error += message.empty() ? "Unknown probe error" : message;
  }

  bool attempt(const auto& operation)
  {
    try {
      operation();
      return true;
    } catch (const Failure& e) {
      fail(e.what(), e.kind);
    } catch (const std::exception& e) {
      fail(e.what(), "probe");
    } catch (...) {
      fail("Unknown probe exception", "probe");
    }
    return false;
  }

  int finish(const Options& options)
  {
    data["mode"] = options.mode;
    data["attempt_id"] = options.attempt_id;
    data["passed"] = error.empty();
    data["error"] = error;
    data["error_kind"] = kind;
    const Json result{data};
    if (!options.output.empty()) {
      std::ofstream file(options.output);
      file << result.text << '\n';
      file.close();
      if (!file) {
        std::cerr << "Cannot write " << options.output << '\n';
        return EXIT_FAILURE;
      }
    } else {
      std::cout << result.text << '\n';
    }
    if (!error.empty()) {
      std::cerr << error << '\n';
      return EXIT_FAILURE;
    }
    return EXIT_SUCCESS;
  }
};

std::int64_t steady_ns()
{
  return std::chrono::nanoseconds{Clock::now().time_since_epoch()}.count();
}

std::int64_t realtime_ns()
{
  timespec now{};
  require(clock_gettime(CLOCK_REALTIME, &now) == 0, "Cannot read CLOCK_REALTIME");
  return (now.tv_sec * kSecond) + now.tv_nsec;
}

// All child threads inherit this mask. Keep ROS alive for shutdown service replies.
void block_signals()
{
  sigset_t signals{};
  sigemptyset(&signals);
  sigaddset(&signals, SIGINT);
  sigaddset(&signals, SIGTERM);
  require(pthread_sigmask(SIG_BLOCK, &signals, nullptr) == 0, "Cannot block stop signals");
}

// The spin thread sets this flag when the executor returns before the probe cancels it.
std::atomic<bool>& executor_stopped()
{
  static std::atomic<bool> stopped{false};
  return stopped;
}

void check_running()
{
  sigset_t pending{};
  require(sigpending(&pending) == 0 && sigismember(&pending, SIGINT) == 0 &&
              sigismember(&pending, SIGTERM) == 0,
          "Probe interrupted");
  // Without the executor no service reply arrives, so each wait and retry loop stops here.
  require(!executor_stopped().load(), "The executor stopped");
}

void wait_until(Clock::time_point end)
{
  while (Clock::now() < end) {
    check_running();
    std::this_thread::sleep_until(std::min(end, Clock::now() + 50ms));
  }
  check_running();
}

double wait_for(const auto& ready,
                std::chrono::milliseconds limit,
                const std::string& message,
                Clock::time_point start = Clock::now())
{
  const auto deadline = start + limit;
  for (;;) {
    check_running();
    const bool done = ready();
    const auto now = Clock::now();
    require(now <= deadline, message, "driver");
    if (done) {
      return std::chrono::duration<double, std::milli>(now - start).count();
    }
    std::this_thread::sleep_until(std::min(deadline, now + 10ms));
  }
}

bool known_mode(std::string_view mode)
{
  constexpr std::array<std::string_view, 7> kModes{
      "bringup", "feed", "load", "get_image", "rtt", "stamps", "wedge"};
  return std::ranges::contains(kModes, mode);
}

void validate_mode(const std::string& mode)
{
  require(known_mode(mode), "Missing or invalid probe mode");
}

bool usable_duration(double seconds)
{
  return std::isfinite(seconds) && seconds >= 0.0;
}

double valid_duration(double seconds)
{
  require(usable_duration(seconds), "Duration must be finite and nonnegative");
  return seconds;
}

// Each CLI problem waits until the loop ends, so a later --output or --attempt-id still applies.
void parse_cli(int argc, char** argv, Options& options)
{
  const auto args = rclcpp::remove_ros_arguments(argc, argv);
  bool ros_args = false;
  fs::path params_file;
  const std::span raw{argv, static_cast<std::size_t>(argc)};
  for (std::size_t i = 1; i < raw.size(); ++i) {
    const std::string_view arg{raw[i]};
    if (arg == "--ros-args") {
      ros_args = true;
    } else if (arg == "--params-file" && i + 1 < raw.size()) {
      params_file = raw[i + 1];
    }
  }
  std::optional<Failure> problem;
  const auto note = [&problem](bool ok, const std::string& message) {
    if (!ok && !problem) {
      problem.emplace(message, "probe");
    }
    return ok;
  };
  for (std::size_t i = 1; i < args.size();) {
    const auto& flag = args.at(i++);
    if (flag == "--help") {
      options.help = true;
      continue;
    }
    const bool any_text = flag == "--attempt-id";
    // A next argument that starts with -- stays in place as the next flag.
    if (!note(i < args.size() && (any_text || !args.at(i).starts_with("--")),
              "Missing value for " + flag)) {
      continue;
    }
    const auto& value = args.at(i++);
    note(valid_utf8(value), "The value for " + flag + " is not valid UTF-8");
    if (flag == "--mode") {
      // Check each explicit mode, so a later --mode cannot hide an invalid one.
      note(!options.mode_given, "Give --mode only once");
      note(known_mode(value), "Missing or invalid probe mode");
      if (!options.mode_given) {
        options.mode = value;
      }
      options.mode_given = true;
      continue;
    }
    if (!note(any_text || !value.empty(), "Invalid value for " + flag)) {
      continue;
    }
    if (flag == "--output") {
      options.output = value;
    } else if (flag == "--attempt-id") {
      options.attempt_id = value;
    } else if (flag == "--camera-namespace") {
      options.camera_namespace = value;
    } else if (flag == "--expected-settings-file") {
      options.expected_settings = value;
    } else if (flag == "--driver-log") {
      options.driver_log = value;
    } else if (flag == "--duration") {
      double seconds = 0;
      const auto parsed = std::from_chars(value.data(), std::to_address(value.end()), seconds);
      if (note(parsed.ec == std::errc{} && parsed.ptr == std::to_address(value.end()),
               "Invalid --duration value") &&
          note(usable_duration(seconds), "Duration must be finite and nonnegative")) {
        options.duration = seconds;
      }
    } else {
      note(false, "Unknown probe flag " + flag);
    }
  }
  if (problem) {
    throw Failure(*problem);
  }
  require(options.help || options.mode_given || ros_args,
          "Specify --mode or the ROS mode parameter");
  if (options.expected_settings.empty() && !params_file.empty()) {
    options.expected_settings = params_file.parent_path() / "camera_settings.xml";
  }
}

// The profile has no built-in values, so each run uses the loaded acquisition_profile.yaml.
template <typename T>
T profile_parameter(rclcpp::Node& node, const std::string& name)
{
  try {
    return node.declare_parameter<T>("profile." + name);
  } catch (const rclcpp::exceptions::UninitializedStaticallyTypedParameterException&) {
    throw Failure("Missing profile." + name + ". Pass --params-file acquisition_profile.yaml",
                  "profile");
  }
}

// load and rtt change only the rate of the 30 Hz file (design section 11).
double mode_rate(const std::string& mode, double file_rate)
{
  const auto near = [file_rate](double rate) {
    return std::abs(file_rate - rate) <= support::kFloatTolerance;
  };
  if (mode == "load") {
    require(near(kNormalRate) || near(kLoadRate),
            std::format("load needs a profile rate of {} or {} Hz", kNormalRate, kLoadRate),
            "profile");
    return kLoadRate;
  }
  if (mode == "rtt") {
    require(near(kNormalRate) || near(kFastRate) || near(kLoadRate),
            std::format(
                "rtt needs a profile rate of {}, {} or {} Hz", kNormalRate, kFastRate, kLoadRate),
            "profile");
    return near(kLoadRate) ? kLoadRate : kFastRate;
  }
  require(near(kNormalRate),
          std::format("{} needs a profile rate of {} Hz", mode, kNormalRate),
          "profile");
  return kNormalRate;
}

void read_profile_file(rclcpp::Node& node, Options& options)
{
  auto& profile = options.profile;
  profile.pixel_format = profile_parameter<std::string>(node, "pixel_format");
  profile.width = profile_parameter<std::int64_t>(node, "width");
  profile.height = profile_parameter<std::int64_t>(node, "height");
  profile.trigger_mode = profile_parameter<std::string>(node, "trigger_mode");
  profile.frame_rate_enable = profile_parameter<bool>(node, "acquisition_frame_rate_enable");
  profile.frame_rate_hz =
      mode_rate(options.mode, profile_parameter<double>(node, "acquisition_frame_rate"));
  profile.exposure_time_us = profile_parameter<double>(node, "exposure_time");
  profile.allowed_formats = profile_parameter<std::vector<std::string>>(node, "allowed_formats");
  // The frame checks count one byte per pixel, and the rate checks need free run.
  require(profile.pixel_format == "Mono8" &&
              std::ranges::contains(profile.allowed_formats, profile.pixel_format) &&
              profile.trigger_mode == "Off" && profile.frame_rate_enable && profile.width > 0 &&
              profile.height > 0 && std::isfinite(profile.exposure_time_us) &&
              profile.exposure_time_us > 0.0,
          "The profile is not a free-run Mono8 profile with rate control",
          "profile");
}

void read_options(rclcpp::Node& node, Options& options)
{
  rcl_interfaces::msg::ParameterDescriptor descriptor;
  const auto mode =
      node.declare_parameter<std::string>("mode", "", descriptor, options.mode_given);
  if (!options.mode_given) {
    options.mode = mode;
  }
  validate_mode(options.mode);
  descriptor.dynamic_typing = true;
  const auto duration = node.declare_parameter("duration", rclcpp::ParameterValue{0.0}, descriptor);
  const auto type = duration.get_type();
  require(type == rclcpp::PARAMETER_INTEGER || type == rclcpp::PARAMETER_DOUBLE,
          "The duration parameter must be an integer or a double");
  const double seconds = valid_duration(type == rclcpp::PARAMETER_INTEGER
                                            ? static_cast<double>(duration.get<std::int64_t>())
                                            : duration.get<double>());
  options.duration = options.duration.value_or(seconds);
  const auto ns = node.declare_parameter<std::string>("camera_namespace", "/vimbax_camera");
  if (options.camera_namespace.empty()) {
    options.camera_namespace = ns;
  }
  auto& name = options.camera_namespace;
  require(!name.empty(), "Empty camera namespace");
  if (!name.starts_with('/')) {
    name.insert(0, "/");
  }
  while (name.ends_with('/')) {
    name.pop_back();
  }
  require(!name.empty(), "Empty camera namespace");
  // The stamp run uses the probe gateway and no controller profile.
  if (options.mode != "stamps") {
    read_profile_file(node, options);
  }
}

double match_wait(FrameSource& frames, std::chrono::milliseconds limit)
{
  return wait_for(
      [&] { return frames.matched_publishers() >= 1; }, limit, "No matched image_raw publisher");
}

// The T12 match time. Empty at the limit, so bring-up can still run its graph steps first.
std::optional<double> initial_match(FrameSource& frames, Clock::time_point created_at)
{
  const auto deadline = created_at + kMatchLimit;
  for (;;) {
    check_running();
    const bool done = frames.matched_publishers() >= 1;
    const auto now = Clock::now();
    if (done && now <= deadline) {
      return std::chrono::duration<double, std::milli>(now - created_at).count();
    }
    if (now >= deadline) {
      return std::nullopt;
    }
    std::this_thread::sleep_until(std::min(deadline, now + 10ms));
  }
}

Json optional_json(const std::optional<double>& value)
{
  return value ? Json{*value} : Json{nullptr};
}

struct Snapshot {
  std::int64_t steady_ns = 0;
  FrameSourceStats source;
  FrameSubscriptionStats sub;
};

constexpr auto kSnapshotLimit = 2s;

// FrameFanout::on_message records the callback time after try_admit counts the frame. A one-shot
// timer on the single executor runs between two image callbacks, so each counted frame also has
// its callback time. The probe thread waits at most 2 s for the timer.
Snapshot snapshot(rclcpp::Node& node, const FrameSource& frames, const Feed* feed)
{
  struct Shared {
    std::mutex mutex;
    bool done = false;
    std::promise<Snapshot> result;
  };
  auto shared = std::make_shared<Shared>();
  auto reply = shared->result.get_future();
  const auto timer =
      node.create_wall_timer(0ns, [shared, &frames, feed](rclcpp::TimerBase& self) {
        self.cancel();
        const std::lock_guard lock(shared->mutex);
        if (shared->done) {
          return;
        }
        shared->done = true;
        shared->result.set_value(
            Snapshot{.steady_ns = steady_ns(),
                     .source = frames.stats(),
                     .sub = feed != nullptr ? feed->stats() : FrameSubscriptionStats{}});
      });
  const auto deadline = Clock::now() + kSnapshotLimit;
  try {
    while (reply.wait_for(10ms) != std::future_status::ready) {
      check_running();
      require(Clock::now() < deadline, "No counter snapshot from the executor within 2000 ms");
    }
  } catch (...) {
    // After this the timer callback cannot read frames or feed.
    const std::lock_guard lock(shared->mutex);
    shared->done = true;
    timer->cancel();
    throw;
  }
  timer->cancel();
  return reply.get();
}

// Forwards each call to the adapter. It times the match wait of the controller start sequence,
// which is the only caller of matched_publishers through this port.
class WatchedSource final : public FrameSource {
 public:
  explicit WatchedSource(FrameSource& inner) : inner_{inner} {}

  [[nodiscard]] Expected<std::unique_ptr<FrameSubscription>> subscribe(
      const SubscribeOptions& options) override
  {
    return inner_.subscribe(options);
  }

  [[nodiscard]] std::size_t matched_publishers() const override
  {
    const auto polled = steady_ns();
    const auto count = inner_.matched_publishers();
    const std::lock_guard lock(mutex_);
    if (!wait_start_) {
      wait_start_ = polled;
    }
    if (count > 0) {
      wait_ns_ = polled - wait_start_.value_or(polled);
      wait_start_.reset();
    }
    return count;
  }

  [[nodiscard]] EpochStart open_admission(std::uint8_t significant_bits) override
  {
    return inner_.open_admission(significant_bits);
  }

  void close_admission() noexcept override { inner_.close_admission(); }

  [[nodiscard]] FrameSourceStats stats() const override { return inner_.stats(); }

  // Call before a feed_open, then read the wait of its start sequence after the reply.
  void reset()
  {
    const std::lock_guard lock(mutex_);
    wait_start_.reset();
    wait_ns_.reset();
  }

  [[nodiscard]] Json wait_ms() const
  {
    const std::lock_guard lock(mutex_);
    return wait_ns_ ? Json{static_cast<double>(*wait_ns_) / 1e6} : Json{nullptr};
  }

 private:
  FrameSource& inner_;
  mutable std::mutex mutex_;
  mutable std::optional<std::int64_t> wait_start_;
  mutable std::optional<std::int64_t> wait_ns_;
};

// Forwards each call to the controller gateway and counts its profile writes. In bring-up it
// refuses each write before the driver gets it. The FrameStart selector is part of readback.
class GuardedGateway final : public CameraGateway {
 public:
  GuardedGateway(CameraGateway& inner, bool refuse) : inner_{inner}, refuse_{refuse} {}

  [[nodiscard]] std::uint64_t writes() const { return writes_.load(); }

  [[nodiscard]] Array written() const
  {
    const std::lock_guard lock(mutex_);
    return {features_.begin(), features_.end()};
  }

  [[nodiscard]] Expected<bool> connection_status() override { return inner_.connection_status(); }
  [[nodiscard]] Expected<CameraStatus> camera_status() override { return inner_.camera_status(); }
  [[nodiscard]] Expected<void> stream_start() override { return inner_.stream_start(); }
  [[nodiscard]] Expected<void> stream_stop() override { return inner_.stream_stop(); }

  [[nodiscard]] Expected<void> settings_save(const std::string& filename) override
  {
    return inner_.settings_save(filename);
  }

  [[nodiscard]] Expected<void> settings_load(const std::string& filename) override
  {
    return write("settings_load", [&] { return inner_.settings_load(filename); });
  }

  [[nodiscard]] Expected<FeatureList> feature_list_get(FeatureModule where) override
  {
    return inner_.feature_list_get(where);
  }

  [[nodiscard]] Expected<FeatureInfoList> feature_info_list_get(const FeatureList& list,
                                                                FeatureModule where) override
  {
    return inner_.feature_info_list_get(list, where);
  }

  [[nodiscard]] Expected<FeatureAccessMode> feature_access_mode_get(const std::string& name,
                                                                    FeatureModule where) override
  {
    return inner_.feature_access_mode_get(name, where);
  }

  [[nodiscard]] Expected<std::int64_t> feature_int_get(const std::string& name,
                                                       FeatureModule where) override
  {
    return inner_.feature_int_get(name, where);
  }

  [[nodiscard]] Expected<void> feature_int_set(const std::string& name,
                                               std::int64_t value,
                                               FeatureModule where) override
  {
    return write(name, [&] { return inner_.feature_int_set(name, value, where); });
  }

  [[nodiscard]] Expected<FeatureIntInfo> feature_int_info_get(const std::string& name,
                                                              FeatureModule where) override
  {
    return inner_.feature_int_info_get(name, where);
  }

  [[nodiscard]] Expected<double> feature_float_get(const std::string& name,
                                                   FeatureModule where) override
  {
    return inner_.feature_float_get(name, where);
  }

  [[nodiscard]] Expected<void> feature_float_set(const std::string& name,
                                                 double value,
                                                 FeatureModule where) override
  {
    return write(name, [&] { return inner_.feature_float_set(name, value, where); });
  }

  [[nodiscard]] Expected<FeatureFloatInfo> feature_float_info_get(const std::string& name,
                                                                  FeatureModule where) override
  {
    return inner_.feature_float_info_get(name, where);
  }

  [[nodiscard]] Expected<std::string> feature_string_get(const std::string& name,
                                                         FeatureModule where) override
  {
    return inner_.feature_string_get(name, where);
  }

  [[nodiscard]] Expected<void> feature_string_set(const std::string& name,
                                                  const std::string& value,
                                                  FeatureModule where) override
  {
    return write(name, [&] { return inner_.feature_string_set(name, value, where); });
  }

  [[nodiscard]] Expected<std::int64_t> feature_string_info_get(const std::string& name,
                                                               FeatureModule where) override
  {
    return inner_.feature_string_info_get(name, where);
  }

  [[nodiscard]] Expected<bool> feature_bool_get(const std::string& name,
                                                FeatureModule where) override
  {
    return inner_.feature_bool_get(name, where);
  }

  [[nodiscard]] Expected<void> feature_bool_set(const std::string& name,
                                                bool value,
                                                FeatureModule where) override
  {
    return write(name, [&] { return inner_.feature_bool_set(name, value, where); });
  }

  [[nodiscard]] Expected<std::string> feature_enum_get(const std::string& name,
                                                       FeatureModule where) override
  {
    return inner_.feature_enum_get(name, where);
  }

  [[nodiscard]] Expected<void> feature_enum_set(const std::string& name,
                                                const std::string& value,
                                                FeatureModule where) override
  {
    if (name == "TriggerSelector" && value == "FrameStart") {
      return inner_.feature_enum_set(name, value, where);
    }
    return write(name, [&] { return inner_.feature_enum_set(name, value, where); });
  }

  [[nodiscard]] Expected<FeatureEnumInfo> feature_enum_info_get(const std::string& name,
                                                                FeatureModule where) override
  {
    return inner_.feature_enum_info_get(name, where);
  }

  [[nodiscard]] Expected<std::int64_t> feature_enum_as_int_get(const std::string& name,
                                                               const std::string& option,
                                                               FeatureModule where) override
  {
    return inner_.feature_enum_as_int_get(name, option, where);
  }

  [[nodiscard]] Expected<std::string> feature_enum_as_string_get(const std::string& name,
                                                                 std::int64_t value,
                                                                 FeatureModule where) override
  {
    return inner_.feature_enum_as_string_get(name, value, where);
  }

  [[nodiscard]] Expected<void> feature_command_run(const std::string& name,
                                                   FeatureModule where) override
  {
    return inner_.feature_command_run(name, where);
  }

  [[nodiscard]] Expected<bool> feature_command_is_done(const std::string& name,
                                                       FeatureModule where) override
  {
    return inner_.feature_command_is_done(name, where);
  }

  [[nodiscard]] Expected<FeatureRawValue> feature_raw_get(const std::string& name,
                                                          FeatureModule where) override
  {
    return inner_.feature_raw_get(name, where);
  }

  [[nodiscard]] Expected<void> feature_raw_set(const std::string& name,
                                               const FeatureRawValue& value,
                                               FeatureModule where) override
  {
    return write(name, [&] { return inner_.feature_raw_set(name, value, where); });
  }

  [[nodiscard]] Expected<std::int64_t> feature_raw_info_get(const std::string& name,
                                                            FeatureModule where) override
  {
    return inner_.feature_raw_info_get(name, where);
  }

 private:
  Expected<void> write(const std::string& feature, const auto& call)
  {
    writes_.fetch_add(1);
    {
      const std::lock_guard lock(mutex_);
      features_.push_back(feature);
    }
    if (refuse_) {
      return std::unexpected(acquisition_error(
          AcquisitionCode::kProfileMismatch,
          std::format("bring-up refused a corrective write to {} before the driver got it",
                      feature)));
    }
    return call();
  }

  CameraGateway& inner_;
  bool refuse_;
  std::atomic<std::uint64_t> writes_{0};
  mutable std::mutex mutex_;
  std::vector<std::string> features_;
};

struct StatusRead {
  Expected<CameraStatus> status;
  Expected<void> restored;
};

// The driver status service leaves TriggerSelector on its last entry. Restore the prior entry.
StatusRead read_status(CameraGateway& probe)
{
  const auto selector = probe.feature_enum_get("TriggerSelector", kRemote);
  if (!selector) {
    return {.status = std::unexpected(selector.error()),
            .restored = std::unexpected(selector.error())};
  }
  auto status = probe.camera_status();
  auto restored = probe.feature_enum_set("TriggerSelector", *selector, kRemote);
  return {.status = std::move(status), .restored = std::move(restored)};
}

CameraStatus checked_status(CameraGateway& probe, std::string_view operation)
{
  auto read = read_status(probe);
  auto status = checked(std::move(read.status), operation);
  checked(std::move(read.restored), "Restore TriggerSelector");
  return status;
}

std::string state_name(StreamState state)
{
  switch (state) {
    case StreamState::kIdle:
      return "kIdle";
    case StreamState::kStreaming:
      return "kStreaming";
    case StreamState::kOutage:
      return "kOutage";
    case StreamState::kConnectionUnknown:
      return "kConnectionUnknown";
    case StreamState::kStalled:
      return "kStalled";
    case StreamState::kFaulted:
      return "kFaulted";
    case StreamState::kWedged:
      return "kWedged";
    case StreamState::kShutDown:
      return "kShutDown";
  }
  return "Unknown";
}

void log_status(const ControllerStatus& status)
{
  const auto describe = [](const std::optional<Error>& error) {
    return error ? support::describe_error(*error) : std::string{"none"};
  };
  std::cout << std::format("{} ns {} epoch={} leases={} last_error={} last_reconciliation={}\n",
                           steady_ns(),
                           state_name(status.state),
                           status.epoch,
                           status.leases,
                           describe(status.last_error),
                           describe(status.last_reconciliation))
            << std::flush;
}

bool mono8(const ImageFrame& frame, const AcquisitionProfile& profile)
{
  return std::cmp_equal(frame.width(), profile.width) &&
         std::cmp_equal(frame.height(), profile.height) && frame.step() == frame.width() &&
         (frame.encoding() == "mono8" || frame.encoding() == "Mono8") &&
         frame.significant_bits() == 8 &&
         frame.pixels().size_bytes() == static_cast<std::size_t>(frame.width()) * frame.height();
}

Object frame_data(const ImageFrame& frame)
{
  return {{"width", frame.width()},
          {"height", frame.height()},
          {"pixel_format", frame.encoding() == "mono8" ? "Mono8" : frame.encoding()},
          {"receive_seq", frame.receive_seq()}};
}

rclcpp::Parameter driver_parameter(Parameters& client, const std::string& name)
{
  check_running();
  require(client.wait_for_service(2s), "Driver parameter services unavailable", "driver");
  const auto reply = client.get_parameters({name});
  require(reply.wait_for(2s) == std::future_status::ready && reply.get().size() == 1,
          "Cannot read driver parameter " + name,
          "driver");
  return reply.get().front();
}

// frames is the adapter for probe reads. The controllers use watched, which forwards to it.
struct Session {
  AcquisitionController* controller;
  FrameSource* frames;
  WatchedSource* watched;
  VimbaXCameraGateway* probe;
  // The node of the single executor. Counter snapshots run as timer callbacks on it.
  rclcpp::Node* node;
  std::optional<double> match_ms;
  AcquisitionProfile profile;

  [[nodiscard]] Snapshot counters(const Feed* feed = nullptr) const
  {
    return snapshot(*node, *frames, feed);
  }
};

struct RawArrival {
  std::int64_t stamp_ns;
  std::int64_t realtime_ns;
  std::int64_t steady_ns;
  std::uint32_t width;
  std::uint32_t height;
  std::uint32_t step;
  std::string encoding;
  std::size_t byte_size;
};

bool raw_mono8(const RawArrival& raw, const AcquisitionProfile& profile)
{
  return std::cmp_equal(raw.width, profile.width) && std::cmp_equal(raw.height, profile.height) &&
         raw.step == raw.width &&
         (raw.encoding == "mono8" || raw.encoding == "Mono8") &&
         raw.byte_size == static_cast<std::size_t>(raw.width) * raw.height;
}

// Keeps only the first raw image after arm(), with both clocks read at callback entry.
struct ArrivalRecorder {
  std::mutex mutex;
  bool armed = false;
  std::optional<RawArrival> first;

  void receive(const Image& image)
  {
    const auto steady = steady_ns();
    const auto realtime = realtime_ns();
    const auto& stamp = image.header.stamp;
    const std::lock_guard lock(mutex);
    if (armed && !first) {
      first = RawArrival{.stamp_ns = (stamp.sec * kSecond) + stamp.nanosec,
                         .realtime_ns = realtime,
                         .steady_ns = steady,
                         .width = image.width,
                         .height = image.height,
                         .step = image.step,
                         .encoding = image.encoding,
                         .byte_size = image.data.size()};
    }
  }

  void arm()
  {
    const std::lock_guard lock(mutex);
    armed = true;
  }

  std::optional<RawArrival> get()
  {
    const std::lock_guard lock(mutex);
    return first;
  }
};

struct Bringup {
  int completed = 0;
  // Step 9 stops a stream that step 7 started. Without a start it did not run.
  bool stream_opened = false;

  Array steps(const Report& report, bool stopped) const
  {
    constexpr std::array<std::string_view, 9> kNames{"use_ros_time",
                                                     "settings_file",
                                                     "image_raw.enable_pub_plugins",
                                                     "Publisher count",
                                                     "Namespace topics",
                                                     "Profile readback",
                                                     "First frame time",
                                                     "Frame layout and stamp",
                                                     "Stream stop"};
    Array result;
    int index = 0;
    for (const auto name : kNames) {
      ++index;
      const bool ok = index == 9 ? stream_opened && stopped : index <= completed;
      const bool failed = index == 9 ? stream_opened : index == completed + 1;
      const auto detail = failed ? report.error : "Did not run";
      result.emplace_back(Object{{"step", index},
                                 {"name", std::string{name}},
                                 {"passed", ok},
                                 {"detail", ok ? "Verified" : detail}});
    }
    return result;
  }

  void check_driver(Parameters& client, const Options& options, Object& data)
  {
    const bool host = driver_parameter(client, "use_ros_time").as_bool();
    data["driver_use_ros_time"] = host;
    require(host, "Driver uses device stamps", "driver");
    completed = 1;

    const fs::path path = driver_parameter(client, "settings_file").as_string();
    const bool exists = fs::is_regular_file(path);
    data["driver_settings_file"] = path.string();
    data["driver_settings_file_exists"] = exists;
    require(path.is_absolute() && exists && path.filename() == "camera_settings.xml" &&
                !options.expected_settings.empty() &&
                fs::weakly_canonical(path) == fs::weakly_canonical(options.expected_settings),
            "Driver settings_file differs from the installed camera_settings.xml",
            "driver");
    completed = 2;

    const auto plugins = driver_parameter(client, "image_raw.enable_pub_plugins").as_string_array();
    data["driver_enable_pub_plugins"] = Array(plugins.begin(), plugins.end());
    require(plugins == std::vector<std::string>{"image_transport/raw"},
            "Driver must enable only image_transport/raw",
            "driver");
    completed = 3;
  }

  void check_graph(rclcpp::Node& node, const Options& options, Object& data)
  {
    const auto topic = options.topic();
    const auto count = node.count_publishers(topic);
    data["image_raw_publisher_count"] = count;
    require(count == 1, "Expected one image_raw publisher", "driver");
    completed = 4;

    Array topics;
    bool found = false;
    bool subtopic = false;
    for (const auto& [name, types] : node.get_topic_names_and_types()) {
      if (name.starts_with(options.camera_namespace + "/")) {
        topics.emplace_back(name);
        found |= name == topic;
        subtopic |= name.starts_with(topic + "/");
      }
    }
    data["namespace_topics"] = topics;
    require(found && !subtopic, "Missing image_raw or unexpected plugin topic", "driver");
    completed = 5;
  }

  void check_profile(CameraGateway& probe, const AcquisitionProfile& profile, Object& data)
  {
    const bool streaming = checked_status(probe, "Camera status").streaming;
    data["status_before_open_streaming"] = streaming;
    require(!streaming, "Camera already streams before readback", "camera");

    // read_profile selects FrameStart immediately before it reads TriggerMode.
    const auto reading = support::read_profile(probe, [] {
      check_running();
      return true;
    });
    if (!reading) {
      const auto& error = reading.error().error;
      throw Failure(error ? support::describe_error(*error) : "Readback stopped", "driver");
    }
    data["readback_profile"] = Object{{"pixel_format", reading->pixel_format},
                                      {"width", reading->width},
                                      {"height", reading->height},
                                      {"trigger_selector", "FrameStart"},
                                      {"trigger_mode", reading->trigger_mode},
                                      {"exposure_time", reading->exposure_time_us},
                                      {"acquisition_frame_rate_enable", reading->frame_rate_enable},
                                      {"acquisition_frame_rate", reading->frame_rate_hz}};
    const auto differences = support::profile_differences(profile, *reading);
    require(differences.empty(),
            support::describe_differences(differences, profile, *reading),
            "profile");
    completed = 6;
  }

  void check_start(Session& session,
                   Object& data,
                   ArrivalRecorder& arrivals,
                   const rclcpp::SubscriptionBase& raw,
                   const GuardedGateway& guard)
  {
    require(session.match_ms.has_value(),
            "No matched image_raw publisher within 5000 ms",
            "driver");
    data["pre_open_match_wait_ms"] = match_wait(*session.frames, 1s);
    data["raw_match_wait_ms"] = wait_for([&raw] { return raw.get_publisher_count() >= 1; },
                                         1000ms,
                                         "No match for the raw first-image subscription");
    data["feed_open_ok"] = false;
    data["first_frame_ok"] = false;
    // The camera is stopped, so the next message takes this sequence number.
    const auto expected_seq = session.counters().source.frames_received + 1;
    session.watched->reset();
    arrivals.arm();
    const auto start = steady_ns();
    auto opened = session.controller->feed_open(FeedOptions{.capacity = 4, .deadline = 2s});
    data["stream_start_steady_ns"] = start;
    data["in_start_match_wait_ms"] = session.watched->wait_ms();
    data["corrective_writes"] = guard.writes();
    auto feed = checked(std::move(opened), "Bringup feed_open");
    stream_opened = true;
    data["feed_open_ok"] = true;
    require(guard.writes() == 0, "The controller made a corrective write", "profile");
    std::optional<ImageFrame> frame;
    while (!frame && steady_ns() - start < 2 * kSecond) {
      check_running();
      frame = checked(feed.take(10ms), "First frame");
    }
    const auto taken = steady_ns();
    const auto taken_realtime = realtime_ns();
    data["first_frame_taken_steady_ns"] = taken;
    if (!frame) {
      throw Failure("No first frame within 2000 ms", "camera");
    }

    // The raw and adapter callbacks share one executor thread and run in either order.
    const auto stamp = frame->host_stamp_ns();
    auto arrival = arrivals.get();
    for (const auto give_up = Clock::now() + 100ms; !arrival && Clock::now() < give_up;) {
      check_running();
      std::this_thread::sleep_for(5ms);
      arrival = arrivals.get();
    }
    data["first_frame_consumer_realtime_ns"] = taken_realtime;
    if (!arrival) {
      throw Failure("The raw reader got no first image", "camera");
    }
    data["raw_first_image"] = Object{{"host_stamp_ns", arrival->stamp_ns},
                                     {"receipt_realtime_ns", arrival->realtime_ns},
                                     {"receipt_steady_ns", arrival->steady_ns},
                                     {"width", arrival->width},
                                     {"height", arrival->height},
                                     {"step", arrival->step},
                                     {"encoding", arrival->encoding},
                                     {"byte_size", arrival->byte_size}};
    // Two best-effort readers can lose different images. The adapter then numbers a later
    // image as sequence 1 (design section 9), so only equal stamps prove the same first image.
    require(arrival->stamp_ns == stamp,
            std::format("The first raw image has stamp {}, but the first frame has stamp {}",
                        arrival->stamp_ns,
                        stamp),
            "camera");
    const auto first = arrival->steady_ns;
    const auto receipt = arrival->realtime_ns;
    data["first_frame_steady_ns"] = first;
    data["first_frame_ms"] = static_cast<double>(first - start) / 1e6;
    data["first_frame_clock"] = "callback";
    require(first - start < 2 * kSecond, "No first frame within 2000 ms", "camera");
    data["first_frame_ok"] = true;
    completed = 7;

    Object fields = frame_data(*frame);
    fields["byte_size"] = frame->pixels().size_bytes();
    fields["host_stamp_ns"] = stamp;
    fields["receipt_realtime_ns"] = receipt;
    fields["expected_receive_seq"] = expected_seq;
    fields["queue_evictions"] = feed.stats().queue_evictions;
    const bool host = std::abs(receipt - stamp) <= kSecond;
    fields["stamp_basis"] = host ? "ros_time" : "unknown";
    data["first_frame"] = fields;
    require(mono8(*frame, session.profile) && raw_mono8(*arrival, session.profile),
            "Unexpected first frame layout",
            "camera");
    // A discard or an eviction of the first raw image gives a later sequence number.
    require(frame->receive_seq() == expected_seq,
            std::format("The first delivered frame has sequence {}, not the first raw image {}",
                        frame->receive_seq(),
                        expected_seq),
            "camera");
    require(host, "First stamp differs from CLOCK_REALTIME by more than 1 s", "driver");
    completed = 8;
    feed.close();
  }
};

Object source_data(const FrameSourceStats& stats)
{
  return {{"frames_received", stats.frames_received},
          {"frames_admitted", stats.frames_admitted},
          {"discarded_layout", stats.discarded_layout},
          {"discarded_stamp_basis", stats.discarded_stamp_basis},
          {"discarded_admission", stats.discarded_admission},
          {"transport_lost", stats.transport_lost ? Json{*stats.transport_lost} : Json{nullptr}},
          {"callback_ns_max", stats.callback_ns_max},
          {"callback_ns_total", stats.callback_ns_total}};
}

Object sub_data(const FrameSubscriptionStats& stats)
{
  return {{"frames_delivered", stats.frames_delivered},
          {"queue_evictions", stats.queue_evictions},
          {"frames_cleared", stats.frames_cleared}};
}

std::int64_t counted(std::uint64_t later, std::uint64_t earlier)
{
  return static_cast<std::int64_t>(later - earlier);
}

struct FeedEvents {
  Array states;
  Array epochs;
  std::optional<double> outage_ms;
  bool epoch_two_after_outage = false;
  // True if any status read during the feed showed a state other than kStreaming.
  bool left_streaming = false;
};

// The rate interval starts after the feed_open reply. Each snapshot reads the source and the
// feed together between image callbacks, so both deltas cover the same pushes.
struct Window {
  Snapshot opened;
  Snapshot before;
  Snapshot after;
  bool streaming_at_end = false;
  std::uint32_t epoch_start = 0;
  std::uint32_t epoch_end = 0;

  void begin(const Session& session, const Feed& feed)
  {
    epoch_start = session.controller->status().epoch;
    before = session.counters(&feed);
  }

  void finish(const Session& session, const Feed& feed)
  {
    const auto status = session.controller->status();
    streaming_at_end = status.state == StreamState::kStreaming;
    epoch_end = status.epoch;
    after = session.counters(&feed);
  }

  // FrameFanout::push_frame counts each push, also one that the queue later evicts. Pushes
  // before the window are startup pushes and stay out of these counts.
  [[nodiscard]] FrameSubscriptionStats timed() const
  {
    return {.frames_delivered = after.sub.frames_delivered - before.sub.frames_delivered,
            .queue_evictions = after.sub.queue_evictions - before.sub.queue_evictions,
            .frames_cleared = after.sub.frames_cleared - before.sub.frames_cleared};
  }

  [[nodiscard]] double seconds() const
  {
    return static_cast<double>(after.steady_ns - before.steady_ns) / kSecond;
  }

  [[nodiscard]] double rate() const
  {
    const double interval = seconds();
    return interval > 0.0 ? static_cast<double>(timed().frames_delivered) / interval : 0.0;
  }

  // The rig validator reads sub_stats_end as the timed counts, so it holds the deltas.
  void record(Object& data, double target) const
  {
    const auto& start = before.source;
    const auto& end = after.source;
    data["target_rate_hz"] = target;
    data["start_steady_ns"] = before.steady_ns;
    data["end_steady_ns"] = after.steady_ns;
    data["source_stats_open"] = source_data(opened.source);
    data["source_stats_start"] = source_data(start);
    data["source_stats_end"] = source_data(end);
    data["sub_stats_start"] = sub_data(FrameSubscriptionStats{});
    data["sub_stats_end"] = sub_data(timed());
    data["sub_stats_raw_start"] = sub_data(before.sub);
    data["sub_stats_raw_end"] = sub_data(after.sub);
    data["startup"] = Object{
        {"frames_received", counted(start.frames_received, opened.source.frames_received)},
        {"frames_admitted", counted(start.frames_admitted, opened.source.frames_admitted)},
        {"frames_delivered", before.sub.frames_delivered},
        {"queue_evictions", before.sub.queue_evictions},
        {"frames_cleared", before.sub.frames_cleared}};
    data["measured_rate_hz"] = rate();
    data["streaming_at_end"] = streaming_at_end;
    data["epoch_start"] = epoch_start;
    data["epoch_end"] = epoch_end;
    data["source_epoch_start"] = start.current_epoch;
    data["source_epoch_end"] = end.current_epoch;
    const auto received = counted(end.frames_received, start.frames_received);
    const auto total = counted(end.callback_ns_total, start.callback_ns_total);
    data["callback_mean_us"] =
        received > 0 ? Json{static_cast<double>(total) / static_cast<double>(received) / 1000.0}
                     : Json{nullptr};
    // The source maximum is cumulative. It is a peak of the timed window only if it rose there.
    data["source_callback_max_us"] = static_cast<double>(end.callback_ns_max) / 1000.0;
    data["callback_max_us"] = new_peak() ? Json{static_cast<double>(end.callback_ns_max) / 1000.0}
                                         : Json{nullptr};
  }

  // Uses the same rule as the rig validator for a maximum set inside the timed window.
  [[nodiscard]] bool new_peak() const
  {
    return before.source.callback_ns_max == 0 ||
           after.source.callback_ns_max > before.source.callback_ns_max;
  }

  void verify_steady(double target, const FeedEvents& events) const
  {
    const auto& start = before.source;
    const auto& end = after.source;
    const auto sub = timed();
    const auto received = counted(end.frames_received, start.frames_received);
    const auto admitted = counted(end.frames_admitted, start.frames_admitted);
    const auto delivered = static_cast<std::int64_t>(sub.frames_delivered);
    require(received > 0 && admitted <= received && received - admitted <= 4 &&
                delivered <= received && received - delivered <= 4 &&
                sub.queue_evictions + sub.frames_cleared <= sub.frames_delivered,
            "Source and feed counts disagree",
            "camera");
    const auto total = end.callback_ns_total - start.callback_ns_total;
    require(total > 0 && end.callback_ns_max > 0 && (!new_peak() || total >= end.callback_ns_max),
            "Invalid callback time counters");
    const double hz = rate();
    require(target == kNormalRate ? hz >= 29 && hz <= 31 : hz >= 69 && hz <= 70.5,
            std::format("Feed rate outside limits at {} Hz", hz),
            "camera");
    require(opened.source.discarded_layout == end.discarded_layout &&
                opened.source.discarded_stamp_basis == end.discarded_stamp_basis &&
                opened.source.discarded_admission == end.discarded_admission,
            "Frame source discarded frames",
            "camera");
    // close_admission clears the queues at a stall, an outage, or a stream failure. A drained
    // queue clears nothing, so the epoch and state checks below also catch a restart.
    require(after.sub.frames_cleared == 0, "The controller cleared queued frames", "camera");
    require(epoch_start == epoch_end && start.current_epoch == end.current_epoch &&
                events.epochs.size() <= 1,
            std::format("The stream restarted during the feed (epoch {} to {})",
                        epoch_start,
                        epoch_end),
            "camera");
    require(streaming_at_end && !events.left_streaming,
            "The controller left kStreaming during the feed",
            "camera");
    require(end.transport_lost.has_value() && *end.transport_lost == 0,
            "Transport loss count unavailable or above 0",
            "driver");
    require(sub.queue_evictions * 100 < sub.frames_delivered,
            "Queue evictions reached 1 percent",
            "camera");
  }
};

FeedEvents consume(Session& session, Feed& feed, double seconds)
{
  FeedEvents events;
  const auto start = Clock::now();
  // Empty the startup queue before the first status log can block on stdout.
  auto initial = checked(feed.try_take(), "Startup frame");
  while (initial && checked(feed.try_take(), "Startup queue")) {
    check_running();
  }
  auto state = StreamState::kIdle;
  std::uint32_t epoch = 0;
  bool outage = false;
  while (std::chrono::duration<double>(Clock::now() - start).count() < seconds) {
    check_running();
    const auto frame =
        initial ? std::exchange(initial, std::nullopt) : checked(feed.take(20ms), "Feed take");
    const auto status = session.controller->status();
    events.left_streaming |= status.state != StreamState::kStreaming;
    if (state != status.state) {
      const auto seen = Clock::now();
      log_status(status);
      state = status.state;
      events.states.emplace_back(Object{{"state", state_name(state)},
                                        {"epoch", status.epoch},
                                        {"steady_ns", steady_ns()}});
      const auto last = session.frames->stats().last_admitted;
      if (state == StreamState::kOutage && last) {
        const auto delay = std::chrono::duration<double, std::milli>(seen - *last).count();
        std::cout << "Last admission to outage observation " << delay << " ms" << '\n'
                  << std::flush;
        if (!outage) {
          events.outage_ms = delay;
        }
      }
      outage |= state == StreamState::kOutage;
    }
    if (frame && frame->stream_epoch() != epoch) {
      epoch = frame->stream_epoch();
      events.epochs.emplace_back(Object{{"epoch", epoch},
                                        {"receive_seq", frame->receive_seq()},
                                        {"after_outage", outage}});
      events.epoch_two_after_outage |= outage && epoch == 2;
      std::cout << "First observed frame of epoch " << epoch << " at sequence "
                << frame->receive_seq() << '\n'
                << std::flush;
    }
  }
  return events;
}

// Tier 4 unplug check: an outage within 400 ms, epoch 2 after the reconnect, and an open feed.
void verify_unplug(Object& data, const FeedEvents& events, bool streaming_at_end, bool feed_open)
{
  data["unplug"] = Object{{"outage_ms", optional_json(events.outage_ms)},
                          {"outage_limit_ms", kOutageLimitMs},
                          {"epoch_two_after_outage", events.epoch_two_after_outage},
                          {"feed_open_at_end", feed_open},
                          {"streaming_at_end", streaming_at_end}};
  require(events.outage_ms.has_value(),
          "No kOutage after a frame during the unplug check",
          "camera");
  const double outage = events.outage_ms.value_or(std::numeric_limits<double>::infinity());
  require(outage <= kOutageLimitMs,
          std::format("kOutage came {} ms after the last frame", outage),
          "camera");
  require(events.epoch_two_after_outage, "No epoch 2 frame after the reconnect", "camera");
  require(feed_open, "The feed closed during the unplug check", "camera");
  require(streaming_at_end, "The controller did not return to kStreaming", "camera");
}

void measure_feed(Session& session, Object& data, double seconds, double target, bool unplug)
{
  data["match_time_ms"] = optional_json(session.match_ms);
  data["pre_open_match_wait_ms"] = match_wait(*session.frames, 1s);
  data["check"] = unplug ? "unplug" : "steady";
  Window window;
  window.opened = session.counters();
  session.watched->reset();
  auto opened = session.controller->feed_open(FeedOptions{.capacity = 4});
  data["in_start_match_wait_ms"] = session.watched->wait_ms();
  auto feed = checked(std::move(opened), "Feed open");
  window.begin(session, feed);
  // A take error such as kFeedClosed ends the feed with a failure.
  const auto events = consume(session, feed, seconds);
  window.finish(session, feed);
  // A closed subscription answers each pull with kFeedClosed.
  const bool feed_open = feed.try_take().has_value();
  feed.close();
  window.record(data, target);
  data["state_changes"] = events.states;
  data["epochs"] = events.epochs;
  data["left_streaming"] = events.left_streaming;
  if (unplug) {
    verify_unplug(data, events, window.streaming_at_end, feed_open);
  } else {
    window.verify_steady(target, events);
  }
}

struct GapResult {
  std::int64_t longest_ns = 0;
  std::uint64_t frames = 0;
  std::uint64_t sequence_skips = 0;
};

// The drain thread blocks in take and wakes at each push, so its take times follow the
// admission times. Calls, service waits and pacing waits do not stop it. A sequence skip
// means a frame that the drain did not take, so the reported gap can only be too long.
class FrameGaps {
 public:
  void frame(std::uint64_t seq)
  {
    const auto now = steady_ns();
    const std::lock_guard lock(mutex_);
    if (tracking_) {
      result_.longest_ns = std::max(result_.longest_ns, now - previous());
      result_.sequence_skips += last_seq_ > 0 && seq != last_seq_ + 1 ? 1 : 0;
      ++result_.frames;
    }
    last_ns_ = now;
    last_seq_ = seq;
  }

  void begin()
  {
    const std::lock_guard lock(mutex_);
    start_ns_ = steady_ns();
    result_ = GapResult{};
    tracking_ = true;
  }

  // The silence after the last frame counts up to the end of tracking.
  GapResult end()
  {
    const auto now = steady_ns();
    const std::lock_guard lock(mutex_);
    tracking_ = false;
    result_.longest_ns = std::max(result_.longest_ns, now - previous());
    return result_;
  }

 private:
  // A frame before tracking began starts the first gap, so a gap that spans the start is whole.
  [[nodiscard]] std::int64_t previous() const { return last_ns_ > 0 ? last_ns_ : start_ns_; }

  std::mutex mutex_;
  bool tracking_ = false;
  std::int64_t start_ns_ = 0;
  std::int64_t last_ns_ = 0;
  std::uint64_t last_seq_ = 0;
  GapResult result_;
};

// One consumer owns all pulls, including those on frames queued during feed_open.
void with_drain(Session& session,
                Object& data,
                std::uint64_t minimum,
                FrameGaps* gaps,
                const auto& measure)
{
  data["pre_open_match_wait_ms"] = match_wait(*session.frames, 1s);
  const auto baseline = session.frames->stats().frames_received;
  session.watched->reset();
  auto opened = session.controller->feed_open(FeedOptions{.capacity = 4});
  data["in_start_match_wait_ms"] = session.watched->wait_ms();
  auto feed = checked(std::move(opened), "Drain feed_open");
  std::exception_ptr failure;
  std::jthread drain([&](const std::stop_token& stop) {
    try {
      while (!stop.stop_requested()) {
        const auto frame = checked(feed.take(20ms), "Drain feed");
        if (frame && gaps != nullptr) {
          gaps->frame(frame->receive_seq());
        }
      }
    } catch (...) {
      failure = std::current_exception();
    }
  });
  wait_for(
      [&] {
        return session.controller->status().state == StreamState::kStreaming &&
               session.frames->stats().frames_received >= baseline + minimum &&
               feed.stats().frames_delivered >= minimum;
      },
      2s,
      "No active feed");
  measure();
  drain.request_stop();
  drain.join();
  feed.close();
  if (failure) {
    std::rethrow_exception(failure);
  }
}

Array image_calls(Session& session, StreamState expected)
{
  const bool cold = expected == StreamState::kIdle;
  Array calls;
  for (int index = 0; index < 10; ++index) {
    check_running();
    const auto status = session.controller->status();
    require(status.state == expected && (cold || status.leases > 0),
            "Wrong controller state before get_image",
            "camera");
    const auto before = session.frames->stats().frames_received;
    const auto start = steady_ns();
    auto result = session.controller->get_image(GetImageOptions{});
    const auto end = steady_ns();
    const auto frame = checked(std::move(result), "get_image");
    Object call = frame_data(frame);
    call["index"] = index;
    call["state_before"] = state_name(status.state);
    call["frames_received_before"] = before;
    call["request_start_ns"] = start;
    call["request_end_ns"] = end;
    require(mono8(frame, session.profile) && frame.receive_seq() > before,
            "Unexpected or stale image",
            "camera");
    require(end > start && end - start < (cold ? 2 * kSecond : 67'000'000),
            std::format("get_image call {} took {} ns", index, end - start),
            "camera");
    if (cold) {
      // The worker stops the stream after get_image returns.
      wait_for([&] { return session.controller->status().state == StreamState::kIdle; },
               5s,
               "Controller did not return to idle");
      call["state_after"] = state_name(session.controller->status().state);
      if (index < 9) {
        wait_until(Clock::now() + 2s);
      }
    } else {
      call["feed_open"] = status.leases > 0;
    }
    calls.emplace_back(call);
  }
  return calls;
}

void get_images(Session& session, Object& data)
{
  data["cold_calls"] = image_calls(session, StreamState::kIdle);
  with_drain(session, data, 1, nullptr, [&] {
    data["warm_calls"] = image_calls(session, StreamState::kStreaming);
  });
}

// Both phases use the same 30 ms grid. The pacing waits stay outside each call timer.
// A streaming phase passes gaps, which the drain thread fills with each frame it takes.
std::int64_t enum_calls(Session& session, Object& data, const std::string& phase, FrameGaps* gaps)
{
  const bool streaming = gaps != nullptr;
  Array calls;
  std::array<std::int64_t, kRttCalls> times{};
  const auto epoch = session.controller->status().epoch;
  const auto grid = Clock::now();
  if (streaming) {
    gaps->begin();
  }
  std::int64_t first_start = 0;
  std::int64_t last_end = 0;
  for (std::size_t index = 0; index < times.size(); ++index) {
    wait_until(grid + (kRttSpacing * static_cast<std::int64_t>(index)));
    const auto received = session.frames->stats().frames_received;
    if (streaming) {
      const auto status = session.controller->status();
      require(status.state == StreamState::kStreaming && status.epoch == epoch,
              "The stream left its epoch during the RTT calls",
              "camera");
    }
    const auto start = steady_ns();
    auto result = session.probe->feature_enum_get("PixelFormat", kRemote);
    const auto end = steady_ns();
    times.at(index) = end - start;
    first_start = index == 0 ? start : first_start;
    last_end = end;
    const auto value = checked(std::move(result), "Read PixelFormat");
    require(value == session.profile.pixel_format,
            "PixelFormat differs from the profile",
            "profile");
    calls.emplace_back(Object{{"start_ns", start},
                              {"end_ns", end},
                              {"value", value},
                              {"frames_received_before", received}});
  }
  data[phase + "_calls"] = calls;
  data[phase + "_span_ns"] = last_end - first_start;
  if (streaming) {
    const auto gap = gaps->end();
    data[phase + "_longest_frame_gap_ns"] = gap.longest_ns;
    data[phase + "_gap_frames"] = gap.frames;
    data[phase + "_gap_sequence_skips"] = gap.sequence_skips;
    data[phase + "_gap_clock"] = "drain_take";
    require(last_end - first_start >= kRttMinSpanNs, "The RTT calls span less than 1 s", "probe");
    require(gap.longest_ns < kRttStallLimitNs,
            std::format("No frame arrived for {} ns during the RTT calls", gap.longest_ns),
            "camera");
  }
  std::ranges::sort(times);
  const auto twice_median = times.at((kRttCalls / 2) - 1) + times.at(kRttCalls / 2);
  data[phase + "_median_ns"] = static_cast<double>(twice_median) / 2;
  // Nearest rank: ceil(0.95 * 50) is rank 48.
  data[phase + "_p95_ns"] = times.at((((kRttCalls * 95) + 99) / 100) - 1);
  return twice_median;
}

void round_trips(Session& session, Object& data)
{
  const bool active = checked_status(*session.probe, "Stopped status").streaming;
  data["stopped_streaming"] = active;
  require(!active, "Stream active before stopped calls", "camera");
  const auto baseline = session.frames->stats().frames_received;
  const auto stopped = enum_calls(session, data, "stopped", nullptr);
  const auto received = session.frames->stats().frames_received - baseline;
  data["stopped_frames_received"] = received;
  require(received == 0, "Frames arrived during stopped calls", "camera");

  FrameGaps gaps;
  with_drain(session, data, 5, &gaps, [&] {
    const auto start = steady_ns();
    const auto before = session.frames->stats().frames_received;
    const auto streaming = enum_calls(session, data, "streaming", &gaps);
    wait_until(Clock::time_point{std::chrono::nanoseconds{start}} + kRttWindow);
    const auto end = steady_ns();
    const auto count = session.frames->stats().frames_received - before;
    data["streaming_window_start_ns"] = start;
    data["streaming_window_end_ns"] = end;
    data["streaming_frames_received"] = count;
    data["step_9a_triggered"] = streaming - stopped > 10'000'000;
    const auto hz = static_cast<double>(count) * kSecond / static_cast<double>(end - start);
    require(count >= 10 && hz >= 60 && hz <= 72 &&
                session.controller->status().state == StreamState::kStreaming,
            std::format("Insufficient RTT load at {} Hz", hz),
            "camera");
  });
}

bool driver_busy(const std::optional<Error>& error)
{
  return error && error->domain() == ErrorDomain::kDriver && error->code() == -15;
}

void wedge(Session& session, Object& data)
{
  auto& controller = *session.controller;
  // A driver service timeout can span more than one status interval.
  const std::jthread monitor([&controller](const std::stop_token& stop) {
    auto next = Clock::now();
    while (!stop.stop_requested()) {
      if (Clock::now() >= next) {
        log_status(controller.status());
        next += 1s;
      }
      std::this_thread::sleep_for(50ms);
    }
  });
  auto next = Clock::now();
  data["pre_open_match_wait_ms"] = match_wait(*session.frames, 1s);
  session.watched->reset();
  auto first = controller.feed_open(FeedOptions{.capacity = 4});
  data["in_start_match_wait_ms"] = session.watched->wait_ms();
  const auto wedged = controller.status();
  log_status(wedged);
  require(!first && is_acquisition(first.error(), AcquisitionCode::kStreamWedged) &&
              wedged.state == StreamState::kWedged && wedged.epoch > 0 &&
              driver_busy(wedged.last_error) && driver_busy(wedged.last_reconciliation),
          "Expected kStreamWedged and two driver errors with code -15",
          "driver");
  data["wedged_epoch"] = wedged.epoch;
  // A nonzero epoch proves that the worker passed readback and match before stream_start.
  std::cout << "Readback and match passed. The controller opened admission for epoch "
            << wedged.epoch << ". stream_start and the reconciliation stop returned -15.\n"
            << "feed_open returned kStreamWedged. Restart the driver.\n"
            << std::flush;

  // Only a refusal of the original wedge may repeat. The first open after the wedge clears must
  // succeed (design section 11, wedge pass condition 3).
  const auto give_up = Clock::now() + kWedgeRecoveryLimit;
  int refusals = 0;
  for (;;) {
    wait_until(next + 2s);
    require(Clock::now() < give_up, "The controller stayed wedged for 300 s", "driver");
    next = Clock::now();
    auto result = controller.feed_open(FeedOptions{.capacity = 4});
    if (!result) {
      const auto status = controller.status();
      std::cout << "feed_open " << support::describe_error(result.error()) << '\n' << std::flush;
      require(is_acquisition(result.error(), AcquisitionCode::kStreamWedged) &&
                  status.epoch == wedged.epoch,
              "feed_open failed with a new error or a new epoch after the wedge: " +
                  support::describe_error(result.error()),
              "driver");
      ++refusals;
      continue;
    }
    data["wedged_refusals"] = refusals;
    std::cout << "feed_open succeeded after recovery" << '\n' << std::flush;
    auto feed = std::move(*result);
    const auto recovered = controller.status();
    require(recovered.epoch > wedged.epoch && recovered.state == StreamState::kStreaming &&
                !recovered.last_reconciliation,
            "Controller did not start a new epoch",
            "driver");
    // Frames queued before the feed_open reply arrived before the timed interval.
    std::uint64_t startup = 0;
    while (const auto frame = checked(feed.try_take(), "Recovered startup frame")) {
      check_running();
      require(mono8(*frame, session.profile) && frame->stream_epoch() == recovered.epoch,
              "Wrong frame or epoch after recovery",
              "camera");
      ++startup;
    }
    const auto start = Clock::now();
    std::uint64_t count = 0;
    while (Clock::now() - start < 10s) {
      check_running();
      if (const auto frame = checked(feed.take(50ms), "Recovered feed")) {
        require(mono8(*frame, session.profile) && frame->stream_epoch() == recovered.epoch,
                "Wrong frame or epoch after recovery",
                "camera");
        ++count;
      }
    }
    const auto seconds = std::chrono::duration<double>(Clock::now() - start).count();
    feed.close();
    const double rate = static_cast<double>(count) / seconds;
    data["recovered_epoch"] = recovered.epoch;
    data["recovered_startup_frames"] = startup;
    data["recovered_rate_hz"] = rate;
    require(rate >= 29 && rate <= 31, "Recovered feed outside 29 to 31 Hz", "camera");
    return;
  }
}

struct Stamp {
  std::int64_t device;
  std::int64_t source;
  std::int64_t receipt;
};

struct StampRun {
  std::int64_t start = 0;
  std::int64_t end = 0;
  std::vector<Stamp> samples;
};

struct Recorder {
  std::mutex mutex;
  StampRun run;
  bool recording = false;

  void receive(const Image& image, const rclcpp::MessageInfo& info)
  {
    const auto& stamp = image.header.stamp;
    const auto source = info.get_rmw_message_info().source_timestamp;
    const std::lock_guard lock(mutex);
    if (recording) {
      run.samples.push_back({(stamp.sec * kSecond) + stamp.nanosec, source, realtime_ns()});
    }
  }

  void begin()
  {
    const std::lock_guard lock(mutex);
    run.samples.reserve(2400);
    run.start = realtime_ns();
    recording = true;
  }

  StampRun finish()
  {
    const std::lock_guard lock(mutex);
    recording = false;
    run.end = realtime_ns();
    return std::exchange(run, StampRun{});
  }
};

struct Gap {
  std::int64_t time;
  std::int64_t missing;
};

std::optional<std::int64_t> decimal(std::string_view text)
{
  std::int64_t value = 0;
  const auto parsed = std::from_chars(text.begin(), text.end(), value);
  if (parsed.ec != std::errc{} || parsed.ptr != text.end() || value < 0) {
    return std::nullopt;
  }
  return value;
}

// The launch prefix can add another bracketed field before the ROS log time.
std::optional<std::int64_t> log_time(std::string_view line)
{
  while (line.contains('[')) {
    line.remove_prefix(line.find('[') + 1);
    const auto field = line.substr(0, line.find(']'));
    const auto point = field.find('.');
    if (point == std::string_view::npos || field.size() - point != 10) {
      continue;
    }
    const auto sec = decimal(field.substr(0, point));
    const auto ns = decimal(field.substr(point + 1));
    if (sec && ns && *sec <= (std::numeric_limits<std::int64_t>::max() - *ns) / kSecond) {
      return (*sec * kSecond) + *ns;
    }
  }
  return std::nullopt;
}

struct DriverLog {
  std::vector<Gap> lines;
  // Times of the driver lines "Stream started" and "Stream stopped" (vimbax_camera_node.cpp).
  std::vector<std::int64_t> starts;
  std::vector<std::int64_t> stops;
  bool valid = false;
};

DriverLog read_log(const std::string& path)
{
  DriverLog log;
  if (path.empty()) {
    return log;
  }
  std::ifstream file(path);
  bool timestamped = false;
  std::string line;
  while (std::getline(file, line)) {
    const auto time = log_time(line);
    timestamped |= time.has_value();
    if (time && line.contains("Stream started")) {
      log.starts.push_back(*time);
    }
    if (time && line.contains("Stream stopped")) {
      log.stops.push_back(*time);
    }
    const auto end = line.find(" frames missing");
    if (end == std::string::npos) {
      continue;
    }
    if (end == 0) {
      return log;
    }
    const auto start = line.find_last_not_of("0123456789", end - 1) + 1;
    const auto count = decimal(std::string_view{line}.substr(start, end - start));
    if (!time || !count || *count == 0) {
      return log;
    }
    log.lines.push_back({*time, *count});
  }
  log.valid = timestamped && file.eof() && !file.bad();
  return log;
}

struct PairEvidence {
  std::int64_t missing = 0;
  int lines = 0;
  bool shared_endpoint = false;
};

struct GapCounts {
  int device = 0;
  int matched = 0;
  int reader = 0;
  int missed = 0;
  int ambiguous = 0;
  int driver = 0;
  std::int64_t smallest = std::numeric_limits<std::int64_t>::max();
  std::int64_t largest = 0;

  void pair(std::int64_t delta, double period, const PairEvidence& evidence, bool reliable_log)
  {
    smallest = std::min(smallest, delta);
    largest = std::max(largest, delta);
    const double periods = static_cast<double>(delta) / period;
    const auto size = periods > 1.5 ? std::llround(periods) - 1 : 0;
    if (size > 0) {
      ++device;
    }
    if (delta <= 0 || evidence.lines > 1 ||
        (evidence.lines == 1 && size > 0 && evidence.missing != size)) {
      ++ambiguous;
      return;
    }
    if (!reliable_log || evidence.shared_endpoint) {
      return;
    }
    if (evidence.lines == 0) {
      if (size > 0) {
        ++reader;
      }
    } else if (size == 0) {
      ++missed;
    } else {
      ++matched;
    }
  }
};

Object analyse_stamps(const StampRun& run, const DriverLog& log, double rate)
{
  const auto& samples = run.samples;
  require(samples.size() >= 2, "Too few stamp pairs", "camera");
  const double period = kSecond / rate;
  GapCounts counts;
  Array raw;
  bool comparable = run.end > run.start;
  std::int64_t previous = 0;
  for (const auto& stamp : samples) {
    raw.emplace_back(Object{{"header_stamp_ns", stamp.device}, {"source_timestamp", stamp.source}});
    if (stamp.source <= previous || stamp.source < stamp.receipt - kSecond ||
        stamp.source > stamp.receipt + kSecond) {
      comparable = false;
    }
    previous = stamp.source;
  }

  // The log covers this run only if it holds one start line and one later stop line inside
  // the run. Another run, a missing capture, or another clock leaves the result inconclusive.
  const auto in_run = [&run](std::int64_t time) { return time >= run.start && time <= run.end; };
  const auto started = std::ranges::find_if(log.starts, in_run);
  const auto stopped = std::ranges::find_if(log.stops, in_run);
  const bool covered = std::ranges::count_if(log.starts, in_run) == 1 &&
                       std::ranges::count_if(log.stops, in_run) == 1 && *started <= *stopped;
  const bool reliable = log.valid && covered && comparable;

  // Assign a line only once. A shared endpoint cannot identify a unique pair.
  Array gaps;
  std::vector<PairEvidence> by_pair(samples.size());
  for (const auto& gap : log.lines) {
    if (gap.time < run.start || gap.time > run.end) {
      continue;
    }
    gaps.emplace_back(Object{{"time_ns", gap.time}, {"missing", gap.missing}});
    if (!comparable || gap.time < samples.front().source || gap.time > samples.back().source) {
      ++counts.ambiguous;
      continue;
    }
    ++counts.driver;
    const auto next = std::ranges::lower_bound(samples, gap.time, {}, &Stamp::source);
    const auto index = static_cast<std::size_t>(next - samples.begin());
    if (index > 0 && index + 1 < samples.size() && next->source == gap.time) {
      by_pair.at(index).shared_endpoint = true;
      by_pair.at(index + 1).shared_endpoint = true;
      ++counts.ambiguous;
      continue;
    }
    auto& evidence = by_pair.at(std::max<std::size_t>(1, index));
    ++evidence.lines;
    evidence.missing = gap.missing;
  }
  for (std::size_t i = 1; i < samples.size(); ++i) {
    counts.pair(samples.at(i).device - samples.at(i - 1).device,
                period,
                by_pair.at(i),
                reliable);
  }

  const auto spread = counts.largest - counts.smallest;
  std::string condition = "inconclusive";
  if (reliable && counts.ambiguous == 0) {
    if (rate == kNormalRate) {
      condition =
          counts.device == 0 && counts.driver == 0 && static_cast<double>(spread) <= 0.5 * period
              ? "pass"
              : "fail";
    } else if (counts.driver > 0 && counts.reader == 0) {
      condition = counts.matched == counts.driver ? "pass" : "fail";
    }
  }
  std::cout << rate << " Hz stamp condition " << condition << " driver gaps=" << counts.driver
            << " reader gaps=" << counts.reader << " ambiguous=" << counts.ambiguous << '\n'
            << std::flush;
  return {{"rate_hz", rate},
          {"condition", condition},
          {"log_available", log.valid},
          {"log_covers_run", covered},
          {"driver_stream_started_ns", covered ? Json{*started} : Json{nullptr}},
          {"driver_stream_stopped_ns", covered ? Json{*stopped} : Json{nullptr}},
          {"timestamps_comparable", comparable},
          {"delta_spread_ns", spread},
          {"device_gaps", counts.device},
          {"driver_gaps_in_interval", counts.driver},
          {"matched_driver_gaps", counts.matched},
          {"reader_gaps", counts.reader},
          {"counter_misses", counts.missed},
          {"ambiguous", counts.ambiguous},
          {"driver_gap_lines", gaps},
          {"samples", raw},
          {"start_realtime_ns", run.start},
          {"end_realtime_ns", run.end}};
}

void set_rate(CameraGateway& probe, double rate)
{
  checked(probe.feature_float_set("AcquisitionFrameRate", rate, kRemote), "Set frame rate");
}

double read_rate(CameraGateway& probe)
{
  return checked(probe.feature_float_get("AcquisitionFrameRate", kRemote), "Read frame rate");
}

StampRun record_stamps(Recorder& recorder, CameraGateway& probe, double rate, bool& need_stop)
{
  check_running();
  set_rate(probe, rate);
  require(std::abs(read_rate(probe) - rate) <= support::kFloatTolerance,
          "Incorrect rate for stamp run",
          "profile");
  check_running();
  recorder.begin();
  need_stop = true;
  checked(probe.stream_start(), "Stamp stream_start");
  wait_until(Clock::now() + 30s);
  checked(probe.stream_stop(), "Stamp stream_stop");
  need_stop = false;
  wait_until(Clock::now() + 1s);
  return recorder.finish();
}

void with_executor(const rclcpp::Node::SharedPtr& node, Report& report, const auto& operation)
{
  rclcpp::executors::SingleThreadedExecutor executor;
  executor.add_node(node);
  std::atomic<bool> finished{false};
  std::atomic<bool> cancelling{false};
  std::exception_ptr error;
  std::jthread spin([&] {
    try {
      executor.spin();
    } catch (...) {
      error = std::current_exception();
    }
    // check_running then ends each wait and retry loop of the operation.
    if (!cancelling.load()) {
      executor_stopped().store(true);
    }
    finished = true;
  });
  // A cancel before spin sets its flag would leave join blocked.
  while (!executor.is_spinning() && !finished) {
    std::this_thread::yield();
  }
  const bool spun = !finished;
  if (spun) {
    report.attempt(operation);
  } else {
    report.fail("Executor stopped before the first request", "probe");
  }
  cancelling.store(true);
  report.attempt([&] { executor.cancel(); });
  spin.join();
  const bool early = executor_stopped().exchange(false);
  if (error) {
    std::rethrow_exception(error);
  }
  require(!spun || !early, "The executor returned before the probe cancelled it");
}

void confirm_stopped(Report& report, CameraGateway& probe, bool clean)
{
  report.data["clean_shutdown_ok"] = false;
  report.data["status_after_close_known"] = false;
  report.camera_stopped = false;
  auto read = read_status(probe);
  const auto status = checked(std::move(read.status), "Post-close status");
  report.data["status_after_close_known"] = true;
  report.data["status_after_close_streaming"] = status.streaming;
  report.camera_stopped = !status.streaming;
  checked(std::move(read.restored), "Restore TriggerSelector");
  require(!status.streaming && clean, "Cannot confirm a clean stream stop", "driver");
  report.data["clean_shutdown_ok"] = true;
}

void restore_rate(Report& report, CameraGateway& probe, bool write)
{
  if (write) {
    report.attempt([&] { set_rate(probe, kNormalRate); });
  }
  report.attempt([&] {
    const double rate = read_rate(probe);
    report.data["restored_rate_hz"] = rate;
    require(std::abs(rate - kNormalRate) <= support::kFloatTolerance,
            "Camera did not return to 30 Hz",
            "profile");
  });
}

// A stop with a reconciliation error can still leave the camera stopped. Restore 30 Hz then.
void restore_if_stopped(Report& report, CameraGateway& probe)
{
  if (report.camera_stopped) {
    restore_rate(report, probe, true);
  }
}

void stamps(const rclcpp::Node::SharedPtr& node,
            const Options& options,
            CameraGateway& probe,
            Parameters& parameters,
            Report& report)
{
  Recorder recorder;
  auto reader = node->create_subscription<Image>(
      options.topic(),
      rclcpp::QoS{rclcpp::KeepLast{10}}.reliable(),
      [&recorder](const Image& image, const rclcpp::MessageInfo& info) {
        recorder.receive(image, info);
      });
  with_executor(node, report, [&] {
    report.data["match_time_ms"] = wait_for([&] { return reader->get_publisher_count() >= 1; },
                                            1000ms,
                                            "No reliable publisher for stamp run");
    require(!driver_parameter(parameters, "use_ros_time").as_bool(),
            "Stamp run requires use_ros_time=false",
            "driver");
    require(!checked_status(probe, "Initial stamp status").streaming,
            "Camera already streams before stamp run",
            "camera");
    require(checked(probe.feature_bool_get("AcquisitionFrameRateEnable", kRemote),
                    "Frame rate control"),
            "Enable frame rate control before stamp run",
            "profile");
    bool need_stop = false;
    StampRun normal;
    StampRun fast;
    const bool complete = report.attempt([&] {
      normal = record_stamps(recorder, probe, kNormalRate, need_stop);
      fast = record_stamps(recorder, probe, kFastRate, need_stop);
    });
    if (need_stop) {
      report.attempt([&] {
        checked(probe.stream_stop(), "Stamp cleanup");
        need_stop = false;
      });
    }
    report.attempt([&] { confirm_stopped(report, probe, !need_stop); });
    restore_if_stopped(report, probe);
    if (complete) {
      const auto log = read_log(options.driver_log);
      report.data["condition_1"] = analyse_stamps(normal, log, kNormalRate);
      report.data["condition_2"] = analyse_stamps(fast, log, kFastRate);
    }
  });
}

void start_worker(AcquisitionController& controller, VimbaXCameraGateway& controller_gateway)
{
  check_running();
  checked(controller.start(
              [&controller_gateway] { return controller_gateway.bind_to_current_thread(); }),
          "Start controller");
}

bool shutdown_phase(Session& session, Report& report)
{
  session.controller->shutdown();
  return report.attempt([&] {
    const auto status = session.controller->status();
    confirm_stopped(report,
                    *session.probe,
                    status.state == StreamState::kShutDown && status.leases == 0 &&
                        !status.last_reconciliation);
  });
}

void wait_for_quiet(FrameSource& frames)
{
  const auto limit = Clock::now() + 2s;
  while (Clock::now() < limit) {
    const auto before = frames.stats().frames_received;
    wait_until(Clock::now() + 150ms);
    if (before == frames.stats().frames_received) {
      return;
    }
  }
  throw Failure("Frames continued after high-rate shutdown", "driver");
}

void load(Session& high,
          VimbaXCameraGateway& recovery_gateway,
          std::unique_ptr<AcquisitionController>& recovery,
          AcquisitionProfile profile,
          Report& report)
{
  Object high_data;
  const bool measured = report.attempt(
      [&] { measure_feed(high, high_data, kFeedSeconds, profile.frame_rate_hz, false); });
  const bool stopped = shutdown_phase(high, report);
  report.data["high_rate"] = high_data;
  if (!stopped || !measured) {
    restore_if_stopped(report, *high.probe);
    return;
  }

  Object recovery_data;
  Session low = high;
  const bool recovered = report.attempt([&] {
    wait_for_quiet(*high.frames);
    profile.frame_rate_hz = kNormalRate;
    low.profile = profile;
    recovery = checked(
        AcquisitionController::create(recovery_gateway, *high.watched, {.profile = profile}),
        "Create recovery controller");
    low.controller = recovery.get();
    start_worker(*recovery, recovery_gateway);
    measure_feed(low, recovery_data, 10, profile.frame_rate_hz, false);
  });
  report.data["recovery_30hz"] = recovery_data;
  if (recovery && !shutdown_phase(low, report)) {
    restore_if_stopped(report, *high.probe);
    return;
  }
  restore_rate(report, *high.probe, !recovered);
}

void controlled(const rclcpp::Node::SharedPtr& node,
                const Options& options,
                VimbaXCameraGateway& probe,
                Parameters& parameters,
                Report& report)
{
  const auto gateway = [&] {
    return checked(VimbaXCameraGateway::create(*node, options.camera_namespace, 2s),
                   "Create controller gateway");
  };
  auto primary = gateway();
  auto secondary = options.mode == "load" ? gateway() : nullptr;
  const bool bringup = options.mode == "bringup";
  GuardedGateway guarded(*primary, bringup);
  // Bring-up keeps the first raw image clocks at callback entry (design section 10, part B).
  ArrivalRecorder arrivals;
  rclcpp::Subscription<Image>::SharedPtr raw;
  if (bringup) {
    raw = node->create_subscription<Image>(
        options.topic(),
        rclcpp::QoS{rclcpp::KeepLast{2}}.best_effort().durability_volatile(),
        [&arrivals](const Image& image) { arrivals.receive(image); });
  }
  auto created = VimbaXFrameSource::create(*node, options.camera_namespace);
  const auto created_at = Clock::now();
  auto frames = checked(std::move(created), "Create source");
  WatchedSource watched(*frames);
  // Bring-up reports a missing match at step 7, after the driver and graph steps.
  const auto match_ms = initial_match(*frames, created_at);
  report.data["match_time_ms"] = optional_json(match_ms);
  require(bringup || match_ms.has_value(), "No matched image_raw publisher", "driver");
  auto controller =
      checked(AcquisitionController::create(guarded, watched, {.profile = options.profile}),
              "Create controller");
  std::unique_ptr<AcquisitionController> recovery;
  Session session{.controller = controller.get(),
                  .frames = frames.get(),
                  .watched = &watched,
                  .probe = &probe,
                  .node = node.get(),
                  .match_ms = match_ms,
                  .profile = options.profile};
  with_executor(node, report, [&] {
    if (!report.attempt([&] { start_worker(*controller, *primary); })) {
      shutdown_phase(session, report);
      return;
    }
    if (options.mode == "load") {
      load(session, *secondary, recovery, options.profile, report);
      return;
    }

    Bringup checks;
    report.attempt([&] {
      if (bringup) {
        checks.check_driver(parameters, options, report.data);
        checks.check_graph(*node, options, report.data);
        checks.check_profile(probe, options.profile, report.data);
        checks.check_start(session, report.data, arrivals, *raw, guarded);
      } else if (options.mode == "feed") {
        const double seconds = std::max(kFeedSeconds, options.duration.value_or(0));
        measure_feed(session, report.data, seconds, kNormalRate, seconds > kFeedSeconds);
      } else if (options.mode == "get_image") {
        get_images(session, report.data);
      } else if (options.mode == "rtt") {
        round_trips(session, report.data);
      } else if (options.mode == "wedge") {
        wedge(session, report.data);
      }
    });
    const bool stopped = shutdown_phase(session, report);
    report.data["corrective_writes"] = guarded.writes();
    report.data["corrective_write_features"] = guarded.written();
    if (options.mode == "rtt") {
      restore_if_stopped(report, probe);
    }
    if (bringup) {
      report.data["part_b_steps"] = checks.steps(report, stopped);
      report.data["callback_max_us"] =
          static_cast<double>(frames->stats().callback_ns_max) / 1000.0;
    }
  });
}

// Design section 10 host check: the RMW in use and each rmem value below 8388608.
void host_check(Object& data)
{
  const std::string rmw = rmw_get_implementation_identifier();
  data["rmw_implementation"] = rmw;
  std::cout << "RMW " << rmw;
  constexpr std::array<std::string_view, 2> kKeys{"rmem_max", "rmem_default"};
  for (const auto key : kKeys) {
    std::ifstream file(std::format("/proc/sys/net/core/{}", key));
    std::string text;
    const auto value = file >> text ? decimal(text) : std::nullopt;
    const std::string name{key};
    data[name] = value ? Json{*value} : Json{nullptr};
    data[name + "_below_limit"] = value ? Json{*value < kRmemLimit} : Json{nullptr};
    std::cout << ' ' << name << '=' << (value ? std::to_string(*value) : "unavailable");
    if (value && *value < kRmemLimit) {
      std::cout << " (below " << kRmemLimit << ')';
    }
  }
  std::cout << '\n' << std::flush;
}

void run_node(Options& options, Report& report)
{
  auto node = rclcpp::Node::make_shared("camera_feed_probe");
  read_options(*node, options);
  host_check(report.data);
  check_running();
  auto probe = checked(VimbaXCameraGateway::create(*node, options.camera_namespace, 2s),
                       "Create probe gateway");
  checked(probe->bind_to_current_thread(), "Bind probe gateway");
  Parameters parameters(node, options.camera_namespace + "/vimbax_camera");
  if (options.mode == "stamps") {
    stamps(node, options, *probe, parameters, report);
  } else {
    controlled(node, options, *probe, parameters, report);
  }
}

int run(int argc, char** argv)
{
  Options options;
  Report report;
  report.attempt([&] {
    parse_cli(argc, argv, options);
    if (options.help) {
      return;
    }
    block_signals();
    rclcpp::InitOptions init;
    init.auto_initialize_logging(false);
    rclcpp::init(argc, argv, init, rclcpp::SignalHandlerOptions::None);
    report.attempt([&] { run_node(options, report); });
    rclcpp::shutdown();
    check_running();
  });
  if (options.help && report.error.empty()) {
    std::cout << "camera_feed_probe --mode bringup|feed|load|get_image|rtt|stamps|wedge\n"
                 "  [--output PATH] [--attempt-id ID] [--camera-namespace NS]\n"
                 "  [--expected-settings-file PATH] [--duration SECONDS] [--driver-log PATH]\n"
                 "  [--ros-args --params-file PROFILE.yaml -p mode:=feed -p duration:=120]\n"
                 "Use --mode or the ROS mode parameter. CLI values take priority.\n"
                 "Each mode except stamps needs the profile file. load runs at 69.71556 Hz\n"
                 "and rtt at 69.7 Hz from its 30 Hz rate. -p profile.acquisition_frame_rate\n"
                 "may also give that rate.\n"
                 "feed runs 30 s. A longer feed is the tier 4 unplug check and needs\n"
                 "kOutage within 400 ms, then epoch 2 on the same open feed.\n"
                 "Use --help to show these options without ROS startup.\n";
    return EXIT_SUCCESS;
  }
  if (options.mode == "bringup" && !report.data.contains("part_b_steps")) {
    report.data["part_b_steps"] = Bringup{}.steps(report, false);
  }
  return report.finish(options);
}

}  // namespace
}  // namespace venimapping::camera

int main(int argc, char** argv)
{
  try {
    return venimapping::camera::run(argc, argv);
  } catch (const std::exception& e) {
    std::cerr << e.what() << '\n';
    return EXIT_FAILURE;
  }
}
