// -----------------------------------------------------------------------------
//  Filename: camera_feed_probe.cpp
//
//  Purpose:  Checks camera acquisition on one ROS node for design steps 8 and 9.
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

  explicit(false) Json(std::string_view value) : text{"\""}
  {
    for (const char ch : value) {
      if (ch == '"' || ch == '\\') {
        text += '\\';
      }
      if (static_cast<unsigned char>(ch) < 32) {
        text += std::format("\\u{:04x}", static_cast<unsigned char>(ch));
      } else {
        text += ch;
      }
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

void check_running()
{
  sigset_t pending{};
  require(sigpending(&pending) == 0 && sigismember(&pending, SIGINT) == 0 &&
              sigismember(&pending, SIGTERM) == 0,
          "Probe interrupted");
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

void validate_mode(const std::string& mode)
{
  constexpr std::array<std::string_view, 7> kModes{
      "bringup", "feed", "load", "get_image", "rtt", "stamps", "wedge"};
  require(std::ranges::contains(kModes, mode), "Missing or invalid probe mode");
}

double valid_duration(double seconds)
{
  require(std::isfinite(seconds) && seconds >= 0.0, "Duration must be finite and nonnegative");
  return seconds;
}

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
  for (std::size_t i = 1; i < args.size();) {
    const auto& flag = args.at(i++);
    if (flag == "--help") {
      options.help = true;
      continue;
    }
    require(i < args.size(), "Missing value for " + flag);
    const auto& value = args.at(i++);
    require(flag == "--attempt-id" || (!value.starts_with("--") && !value.empty()),
            "Invalid value for " + flag);
    if (flag == "--mode") {
      validate_mode(value);
      options.mode = value;
    } else if (flag == "--output") {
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
      require(parsed.ec == std::errc{} && parsed.ptr == std::to_address(value.end()),
              "Invalid --duration value");
      options.duration = valid_duration(seconds);
    } else {
      throw Failure("Unknown probe flag " + flag, "probe");
    }
  }
  require(options.help || !options.mode.empty() || ros_args,
          "Specify --mode or the ROS mode parameter");
  if (options.expected_settings.empty() && !params_file.empty()) {
    options.expected_settings = params_file.parent_path() / "camera_settings.xml";
  }
}

void read_options(rclcpp::Node& node, Options& options)
{
  rcl_interfaces::msg::ParameterDescriptor descriptor;
  const auto mode =
      node.declare_parameter<std::string>("mode", "", descriptor, !options.mode.empty());
  if (options.mode.empty()) {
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

  auto& profile = options.profile;
  profile.pixel_format = node.declare_parameter<std::string>("profile.pixel_format", "Mono8");
  profile.width = node.declare_parameter<std::int64_t>("profile.width", 1296);
  profile.height = node.declare_parameter<std::int64_t>("profile.height", 1032);
  profile.trigger_mode = node.declare_parameter<std::string>("profile.trigger_mode", "Off");
  profile.frame_rate_enable = node.declare_parameter("profile.acquisition_frame_rate_enable", true);
  double target = kNormalRate;
  if (options.mode == "load") {
    target = kLoadRate;
  } else if (options.mode == "rtt") {
    target = kFastRate;
  }
  profile.frame_rate_hz = node.declare_parameter("profile.acquisition_frame_rate", target);
  profile.exposure_time_us = node.declare_parameter("profile.exposure_time", 4999.455);
  profile.allowed_formats =
      node.declare_parameter<std::vector<std::string>>("profile.allowed_formats", {"Mono8"});
  require(profile.frame_rate_enable &&
              std::abs(profile.frame_rate_hz - target) <= support::kFloatTolerance &&
              profile.width == 1296 && profile.height == 1032 && profile.pixel_format == "Mono8" &&
              profile.trigger_mode == "Off" &&
              std::abs(profile.exposure_time_us - 4999.455) <= support::kFloatTolerance &&
              std::ranges::contains(profile.allowed_formats, "Mono8"),
          "The profile differs from the requested rig mode",
          "profile");
}

void host_check()
{
  std::cout << "RMW " << rmw_get_implementation_identifier();
  for (const auto* path : {"/proc/sys/net/core/rmem_max", "/proc/sys/net/core/rmem_default"}) {
    std::ifstream file(path);
    std::string value;
    std::cout << ' ' << path << '=' << (file >> value ? value : "unavailable");
  }
  std::cout << '\n' << std::flush;
}

double match_wait(FrameSource& frames, std::chrono::milliseconds limit)
{
  return wait_for(
      [&] { return frames.matched_publishers() >= 1; }, limit, "No matched image_raw publisher");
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

bool mono8(const ImageFrame& frame)
{
  return frame.width() == 1296 && frame.height() == 1032 && frame.step() == frame.width() &&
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

struct Session {
  AcquisitionController* controller;
  FrameSource* frames;
  VimbaXCameraGateway* probe;
  double match_ms;
};

struct Bringup {
  int completed = 0;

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
      const bool ok = index == 9 ? stopped : index <= completed;
      const bool failed = index == completed + 1 || index == 9;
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
    const bool streaming = checked(probe.camera_status(), "Camera status").streaming;
    data["status_before_open_streaming"] = streaming;
    require(!streaming, "Camera already streams before readback", "camera");

    // read_profile selects FrameStart immediately before it reads TriggerMode.
    data["corrective_writes"] = 0;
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

  void check_start(Session& session, Object& data)
  {
    data["match_time_ms"] = session.match_ms;
    data["in_start_match_wait_ms"] = match_wait(*session.frames, 1s);
    data["feed_open_ok"] = false;
    data["first_frame_ok"] = false;
    const auto start = steady_ns();
    auto opened = session.controller->feed_open(FeedOptions{.capacity = 4, .deadline = 2s});
    data["stream_start_steady_ns"] = start;
    auto feed = checked(std::move(opened), "Bringup feed_open");
    data["feed_open_ok"] = true;
    std::optional<ImageFrame> frame;
    while (!frame && steady_ns() - start < 2 * kSecond) {
      check_running();
      frame = checked(feed.take(10ms), "First frame");
    }
    const auto first = steady_ns();
    const auto receipt = realtime_ns();
    data["first_frame_steady_ns"] = first;
    if (!frame || first - start >= 2 * kSecond) {
      throw Failure("No first frame within 2000 ms", "camera");
    }
    data["first_frame_ok"] = true;
    completed = 7;

    Object fields = frame_data(*frame);
    fields["byte_size"] = frame->pixels().size_bytes();
    fields["host_stamp_ns"] = frame->host_stamp_ns();
    fields["receipt_realtime_ns"] = receipt;
    const bool host = std::abs(receipt - frame->host_stamp_ns()) <= kSecond;
    fields["stamp_basis"] = host ? "ros_time" : "unknown";
    data["first_frame"] = fields;
    require(mono8(*frame) && frame->receive_seq() >= 1, "Unexpected first frame layout", "camera");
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

struct Window {
  FrameSourceStats before;
  FrameSourceStats after;
  FrameSubscriptionStats sub;
  std::int64_t start = 0;
  std::int64_t end = 0;

  void record(Object& data, double target) const
  {
    data["target_rate_hz"] = target;
    data["start_steady_ns"] = start;
    data["end_steady_ns"] = end;
    data["source_stats_start"] = source_data(before);
    data["source_stats_end"] = source_data(after);
    data["sub_stats_end"] = Object{{"frames_delivered", sub.frames_delivered},
                                   {"queue_evictions", sub.queue_evictions},
                                   {"frames_cleared", sub.frames_cleared}};
    const auto received = after.frames_received - before.frames_received;
    const auto admitted = after.frames_admitted - before.frames_admitted;
    const double seconds = static_cast<double>(end - start) / kSecond;
    const double rate = static_cast<double>(sub.frames_delivered) / seconds;
    data["measured_rate_hz"] = rate;
    require(received > 0 && admitted <= received && received - admitted <= 4 &&
                sub.frames_delivered <= received && received - sub.frames_delivered <= 4 &&
                sub.queue_evictions + sub.frames_cleared <= sub.frames_delivered,
            "Source and feed counts disagree",
            "camera");
    const auto total = after.callback_ns_total - before.callback_ns_total;
    data["callback_mean_us"] = static_cast<double>(total) / static_cast<double>(received) / 1000.0;
    data["callback_max_us"] = static_cast<double>(after.callback_ns_max) / 1000.0;
    require(total > 0 && after.callback_ns_max > 0 &&
                (after.callback_ns_max == before.callback_ns_max || total >= after.callback_ns_max),
            "Invalid callback time counters");
    require(target == kNormalRate ? rate >= 29 && rate <= 31 : rate >= 69 && rate <= 70.5,
            std::format("Feed rate outside limits at {} Hz", rate),
            "camera");
    require(before.discarded_layout == after.discarded_layout &&
                before.discarded_stamp_basis == after.discarded_stamp_basis &&
                before.discarded_admission == after.discarded_admission,
            "Frame source discarded frames",
            "camera");
    require(before.transport_lost && before.transport_lost == after.transport_lost,
            "Transport loss count unavailable or changed",
            "driver");
    require(sub.queue_evictions * 100 < sub.frames_delivered,
            "Queue evictions reached 1 percent",
            "camera");
  }
};

void consume(Session& session, Feed& feed, double seconds)
{
  const auto start = Clock::now();
  // Empty the startup queue before the first status log can block on stdout.
  auto initial = checked(feed.try_take(), "Startup frame");
  while (initial && checked(feed.try_take(), "Startup queue")) {
    check_running();
  }
  auto state = StreamState::kIdle;
  std::uint32_t epoch = 0;
  while (std::chrono::duration<double>(Clock::now() - start).count() < seconds) {
    check_running();
    const auto frame =
        initial ? std::exchange(initial, std::nullopt) : checked(feed.take(20ms), "Feed take");
    const auto status = session.controller->status();
    if (state != status.state) {
      log_status(status);
      state = status.state;
      if (state == StreamState::kOutage) {
        if (const auto last = session.frames->stats().last_admitted) {
          std::cout << "Last admission to outage observation "
                    << std::chrono::duration<double, std::milli>(Clock::now() - *last).count()
                    << " ms" << '\n'
                    << std::flush;
        }
      }
    }
    if (frame && frame->stream_epoch() != epoch) {
      epoch = frame->stream_epoch();
      std::cout << "First observed frame of epoch " << epoch << " at sequence "
                << frame->receive_seq() << '\n'
                << std::flush;
    }
  }
}

void measure_feed(Session& session, Object& data, double seconds, double target)
{
  data["match_time_ms"] = session.match_ms;
  data["in_start_match_wait_ms"] = match_wait(*session.frames, 1s);
  Window window;
  window.before = session.frames->stats();
  auto opened = session.controller->feed_open(FeedOptions{.capacity = 4});
  window.start = steady_ns();
  auto feed = checked(std::move(opened), "Feed open");
  consume(session, feed, seconds);
  // Include pushes during start. Exclude traffic during stream_stop.
  window.end = steady_ns();
  window.sub = feed.stats();
  window.after = session.frames->stats();
  feed.close();
  window.record(data, target);
}

// One consumer owns all pulls, including those on frames queued during feed_open.
void with_drain(Session& session, Object& data, std::uint64_t minimum, const auto& measure)
{
  data["in_start_match_wait_ms"] = match_wait(*session.frames, 1s);
  const auto baseline = session.frames->stats().frames_received;
  auto feed = checked(session.controller->feed_open(FeedOptions{.capacity = 4}), "Drain feed_open");
  std::exception_ptr failure;
  std::jthread drain([&](const std::stop_token& stop) {
    try {
      while (!stop.stop_requested()) {
        checked(feed.take(20ms), "Drain feed");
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
    require(mono8(frame) && frame.receive_seq() > before, "Unexpected or stale image", "camera");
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
  with_drain(session, data, 1, [&] {
    data["warm_calls"] = image_calls(session, StreamState::kStreaming);
  });
}

std::int64_t enum_calls(CameraGateway& probe, Object& data, const std::string& phase)
{
  Array calls;
  std::array<std::int64_t, 50> times{};
  for (auto& elapsed : times) {
    check_running();
    const auto start = steady_ns();
    auto result = probe.feature_enum_get("PixelFormat", kRemote);
    const auto end = steady_ns();
    elapsed = end - start;
    const auto value = checked(std::move(result), "Read PixelFormat");
    require(value == "Mono8", "PixelFormat differs from Mono8", "profile");
    calls.emplace_back(Object{{"start_ns", start}, {"end_ns", end}, {"value", value}});
  }
  data[phase + "_calls"] = calls;
  std::ranges::sort(times);
  const auto twice_median = times.at(24) + times.at(25);
  data[phase + "_median_ns"] = static_cast<double>(twice_median) / 2;
  data[phase + "_p95_ns"] = times.at(47);
  return twice_median;
}

void round_trips(Session& session, Object& data)
{
  const bool active = checked(session.probe->camera_status(), "Stopped status").streaming;
  data["stopped_streaming"] = active;
  require(!active, "Stream active before stopped calls", "camera");
  const auto baseline = session.frames->stats().frames_received;
  const auto stopped = enum_calls(*session.probe, data, "stopped");
  const auto received = session.frames->stats().frames_received - baseline;
  data["stopped_frames_received"] = received;
  require(received == 0, "Frames arrived during stopped calls", "camera");

  with_drain(session, data, 5, [&] {
    const auto start = steady_ns();
    const auto before = session.frames->stats().frames_received;
    const auto streaming = enum_calls(*session.probe, data, "streaming");
    wait_until(Clock::time_point{std::chrono::nanoseconds{start}} + 1500ms);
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
  data["in_start_match_wait_ms"] = match_wait(*session.frames, 1s);
  auto first = controller.feed_open(FeedOptions{.capacity = 4});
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

  for (;;) {
    wait_until(next + 2s);
    next = Clock::now();
    auto result = controller.feed_open(FeedOptions{.capacity = 4});
    if (!result) {
      std::cout << "feed_open " << support::describe_error(result.error()) << '\n' << std::flush;
      continue;
    }
    std::cout << "feed_open succeeded after recovery" << '\n' << std::flush;
    auto feed = std::move(*result);
    const auto start = Clock::now();
    const auto recovered = controller.status();
    require(recovered.epoch > wedged.epoch && recovered.state == StreamState::kStreaming &&
                !recovered.last_reconciliation,
            "Controller did not start a new epoch",
            "driver");
    std::uint64_t count = 0;
    while (Clock::now() - start < 10s) {
      check_running();
      if (const auto frame = checked(feed.take(50ms), "Recovered feed")) {
        require(mono8(*frame) && frame->stream_epoch() == recovered.epoch,
                "Wrong frame or epoch after recovery",
                "camera");
        ++count;
      }
    }
    const auto seconds = std::chrono::duration<double>(Clock::now() - start).count();
    feed.close();
    const double rate = static_cast<double>(count) / seconds;
    data["recovered_epoch"] = recovered.epoch;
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
                log.valid && comparable);
  }

  const auto spread = counts.largest - counts.smallest;
  std::string condition = "inconclusive";
  if (log.valid && comparable && counts.ambiguous == 0) {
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
  std::exception_ptr error;
  std::jthread spin([&] {
    try {
      executor.spin();
    } catch (...) {
      error = std::current_exception();
    }
    finished = true;
  });
  // A cancel before spin sets its flag would leave join blocked.
  while (!executor.is_spinning() && !finished) {
    std::this_thread::yield();
  }
  if (finished) {
    report.fail("Executor stopped before the first request", "probe");
  } else {
    report.attempt(operation);
  }
  report.attempt([&] { executor.cancel(); });
  spin.join();
  if (error) {
    std::rethrow_exception(error);
  }
}

void confirm_stopped(Report& report, CameraGateway& probe, bool clean)
{
  report.data["clean_shutdown_ok"] = false;
  report.data["status_after_close_known"] = false;
  const auto status = checked(probe.camera_status(), "Post-close status");
  report.data["status_after_close_known"] = true;
  report.data["status_after_close_streaming"] = status.streaming;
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
    require(!checked(probe.camera_status(), "Initial stamp status").streaming,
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
    if (report.attempt([&] { confirm_stopped(report, probe, !need_stop); })) {
      restore_rate(report, probe, true);
    }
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
  const bool measured =
      report.attempt([&] { measure_feed(high, high_data, 30, profile.frame_rate_hz); });
  const bool stopped = shutdown_phase(high, report);
  report.data["high_rate"] = high_data;
  if (!stopped) {
    return;
  }
  if (!measured) {
    restore_rate(report, *high.probe, true);
    return;
  }

  Object recovery_data;
  Session low = high;
  const bool recovered = report.attempt([&] {
    wait_for_quiet(*high.frames);
    profile.frame_rate_hz = kNormalRate;
    recovery =
        checked(AcquisitionController::create(recovery_gateway, *high.frames, {.profile = profile}),
                "Create recovery controller");
    low.controller = recovery.get();
    start_worker(*recovery, recovery_gateway);
    measure_feed(low, recovery_data, 10, profile.frame_rate_hz);
  });
  if (recovery && !shutdown_phase(low, report)) {
    return;
  }
  report.data["recovery_30hz"] = recovery_data;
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
  auto created = VimbaXFrameSource::create(*node, options.camera_namespace);
  const auto created_at = Clock::now();
  auto frames = checked(std::move(created), "Create source");
  const double match_ms = wait_for([&] { return frames->matched_publishers() >= 1; },
                                   5s,
                                   "No matched image_raw publisher",
                                   created_at);
  report.data["match_time_ms"] = match_ms;
  auto controller =
      checked(AcquisitionController::create(*primary, *frames, {.profile = options.profile}),
              "Create controller");
  std::unique_ptr<AcquisitionController> recovery;
  Session session{.controller = controller.get(),
                  .frames = frames.get(),
                  .probe = &probe,
                  .match_ms = match_ms};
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
      if (options.mode == "bringup") {
        checks.check_driver(parameters, options, report.data);
        checks.check_graph(*node, options, report.data);
        checks.check_profile(probe, options.profile, report.data);
        checks.check_start(session, report.data);
      } else if (options.mode == "feed") {
        measure_feed(
            session, report.data, std::max(30.0, options.duration.value_or(0)), kNormalRate);
      } else if (options.mode == "get_image") {
        get_images(session, report.data);
      } else if (options.mode == "rtt") {
        round_trips(session, report.data);
      } else if (options.mode == "wedge") {
        wedge(session, report.data);
      }
    });
    const bool stopped = shutdown_phase(session, report);
    if (options.mode == "rtt" && stopped) {
      restore_rate(report, probe, true);
    }
    if (options.mode == "bringup") {
      report.data["part_b_steps"] = checks.steps(report, stopped);
      report.data["callback_max_us"] =
          static_cast<double>(frames->stats().callback_ns_max) / 1000.0;
    }
  });
}

void run_node(Options& options, Report& report)
{
  auto node = rclcpp::Node::make_shared("camera_feed_probe");
  read_options(*node, options);
  host_check();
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
