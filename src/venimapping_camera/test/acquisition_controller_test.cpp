// -----------------------------------------------------------------------------
//  Filename: acquisition_controller_test.cpp
//
//  Purpose:  Tests the controller start sequence, leases, deadlines, failure recovery,
//            lifecycle, and feed ownership against the fake gateway and frame source.
//
//  Copyright (C) 2026 Logan Kaising.  All rights reserved.
// -----------------------------------------------------------------------------

#include <gtest/gtest.h>

#include <algorithm>
#include <thread>

#include "acquisition_support/controller_test_access.hpp"
#include "fakes/fake_camera_gateway.hpp"
#include "fakes/fake_frame_source.hpp"
#include "venimapping_camera/types/acquisition_error.hpp"

namespace venimapping::camera {
namespace {

using fakes::fake_driver_error;
using fakes::fake_gateway_timeout;
using fakes::FakeCameraGateway;
using fakes::FakeFrameSource;
using fakes::FakeStreamState;
using fakes::GatewayMethod;
using fakes::ScriptedResult;
using fakes::TestClock;
using namespace std::chrono_literals;
using SteadyClock = std::chrono::steady_clock;
using FrameResult = Expected<std::optional<ImageFrame>>;

// Section 11 gives the controller timing checks a tolerance of 50 ms.
constexpr std::chrono::milliseconds kTolerance{50};
// The default limit of each wait, so a broken case fails and does not hang.
constexpr std::chrono::milliseconds kWaitLimit{2000};
constexpr std::uint32_t kFrameWidth = 8;
constexpr std::uint32_t kFrameHeight = 4;
// Section 11 repeats each lifecycle overlap case, so a rare order shows under
// ThreadSanitizer.
constexpr int kLifecycleRuns = 20;
constexpr int kDestroyRuns = 1000;

// --- Helpers -------------------------------------------------------------------

ControllerOptions phase1_options()
{
  ControllerOptions options;
  options.profile.pixel_format = "Mono8";
  options.profile.width = 1296;
  options.profile.height = 1032;
  options.profile.trigger_mode = "Off";
  options.profile.frame_rate_enable = true;
  options.profile.frame_rate_hz = 30.0;
  options.profile.exposure_time_us = 4999.455;
  options.profile.allowed_formats = {"Mono8"};
  return options;
}

// The production root binds the gateway thread here. The fake gateway then fails each
// gateway call that does not come from the worker thread.
AcquisitionController::WorkerInit bound_init(FakeCameraGateway& gateway)
{
  return [&gateway] {
    gateway.bind_to_current_thread();
    return Expected<void>{};
  };
}

template <typename Value>
[[nodiscard]] std::string describe(const Expected<Value>& result)
{
  if (result.has_value()) {
    return "success";
  }
  const Error& error = result.error();
  return std::format("domain {} code {}: {}",
                     static_cast<int>(error.domain()),
                     error.code(),
                     error.text());
}

template <typename Value>
[[nodiscard]] bool is_code(const Expected<Value>& result, AcquisitionCode code)
{
  return !result.has_value() && is_acquisition(result.error(), code);
}

template <typename Value>
[[nodiscard]] bool is_code(const std::optional<Expected<Value>>& result, AcquisitionCode code)
{
  return result.has_value() && is_code(*result, code);
}

template <typename Value>
[[nodiscard]] bool is_driver(const Expected<Value>& result, std::int32_t code)
{
  return !result.has_value() && result.error().domain() == ErrorDomain::kDriver &&
         result.error().code() == code;
}

[[nodiscard]] bool is_source_event(std::string_view entry)
{
  return entry.starts_with("source ");
}

[[nodiscard]] std::vector<std::string> gateway_only(const std::vector<std::string>& log)
{
  std::vector<std::string> calls;
  for (const std::string& entry : log) {
    if (!is_source_event(entry)) {
      calls.push_back(entry);
    }
  }
  return calls;
}

[[nodiscard]] std::optional<std::size_t> find_entry(const std::vector<std::string>& log,
                                                    std::string_view entry,
                                                    std::size_t from = 0)
{
  for (std::size_t i = from; i < log.size(); ++i) {
    if (log[i] == entry) {
      return i;
    }
  }
  return std::nullopt;
}

[[nodiscard]] std::size_t count_entry(const std::vector<std::string>& log, std::string_view entry)
{
  std::size_t count = 0;
  for (const std::string& item : log) {
    if (item == entry) {
      ++count;
    }
  }
  return count;
}

// The entries strictly between first and last.
[[nodiscard]] std::vector<std::string> entries_between(const std::vector<std::string>& log,
                                                       std::size_t first,
                                                       std::size_t last)
{
  if (first >= last || last > log.size()) {
    return {};
  }
  return {log.begin() + static_cast<std::ptrdiff_t>(first) + 1,
          log.begin() + static_cast<std::ptrdiff_t>(last)};
}

// The eight calls of design section 8, "Configuration order and readback".
[[nodiscard]] std::vector<std::string> readback_calls()
{
  return {
      "enum_get PixelFormat",
      "int_get Width",
      "int_get Height",
      "enum_set TriggerSelector FrameStart",
      "enum_get TriggerMode",
      "bool_get AcquisitionFrameRateEnable",
      "float_get AcquisitionFrameRate",
      "float_get ExposureTime",
  };
}

[[nodiscard]] std::vector<std::string> joined(std::vector<std::vector<std::string>> parts)
{
  std::vector<std::string> all;
  for (auto& part : parts) {
    for (auto& entry : part) {
      all.push_back(std::move(entry));
    }
  }
  return all;
}

void expect_about(SteadyClock::duration elapsed, std::chrono::milliseconds expected)
{
  const auto measured = std::chrono::duration_cast<std::chrono::milliseconds>(elapsed);
  EXPECT_GE(measured.count(), (expected - kTolerance).count())
      << "expected about " << expected.count() << " ms";
  EXPECT_LE(measured.count(), (expected + kTolerance).count())
      << "expected about " << expected.count() << " ms";
}

// Sleeps 1 ms between unsuccessful checks.
template <typename Ready>
[[nodiscard]] bool wait_for(Ready ready, std::chrono::milliseconds limit = kWaitLimit)
{
  const auto give_up = SteadyClock::now() + limit;
  while (!ready()) {
    if (SteadyClock::now() >= give_up) {
      return false;
    }
    std::this_thread::sleep_for(1ms);
  }
  return true;
}

class Gate final {
 public:
  void open()
  {
    {
      const std::lock_guard lock{mutex_};
      open_ = true;
    }
    changed_.notify_all();
  }

  [[nodiscard]] bool wait_for(std::chrono::milliseconds limit)
  {
    std::unique_lock lock{mutex_};
    return changed_.wait_for(lock, limit, [this] { return open_; });
  }

 private:
  std::mutex mutex_;
  std::condition_variable changed_;
  bool open_ = false;
};

// Runs one controller call on its own thread. A stuck call cannot be joined, so
// join_within reports it and stops the process instead of hanging the suite.
class LimitedThread final {
 public:
  explicit LimitedThread(std::function<void()> body)
      : thread_{[this, work = std::move(body)] {
          work();
          done_.open();
        }}
  {
  }

  LimitedThread(const LimitedThread&) = delete;
  LimitedThread(LimitedThread&&) = delete;
  LimitedThread& operator=(const LimitedThread&) = delete;
  LimitedThread& operator=(LimitedThread&&) = delete;
  ~LimitedThread() = default;

  void join_within(std::chrono::milliseconds limit, std::string_view what)
  {
    if (!done_.wait_for(limit)) {
      ADD_FAILURE() << what << " did not return within " << limit.count() << " ms";
      static_cast<void>(std::fflush(stdout));
      static_cast<void>(std::fflush(stderr));
      std::abort();
    }
    thread_.join();
  }

 private:
  // Declared before the thread, so it exists when the body ends.
  Gate done_;
  std::jthread thread_;
};

// Shows when the worker thread has exited. C++ destroys the thread_local guard when its
// thread exits, and the thread completion synchronizes with the return of join(), so
// exited is true before any join of the worker returns. The delay widens the gap between
// the end of the worker function and the thread exit.
class WorkerExitMark final {
 public:
  // Call inside WorkerInit.
  static void arm(std::atomic<bool>* exited, std::chrono::milliseconds delay)
  {
    thread_local Guard guard;
    guard.exited = exited;
    guard.delay = delay;
  }

 private:
  struct Guard {
    Guard() = default;
    Guard(const Guard&) = delete;
    Guard(Guard&&) = delete;
    Guard& operator=(const Guard&) = delete;
    Guard& operator=(Guard&&) = delete;

    ~Guard()
    {
      if (exited == nullptr) {
        return;
      }
      std::this_thread::sleep_for(delay);
      exited->store(true);
    }

    std::atomic<bool>* exited = nullptr;
    std::chrono::milliseconds delay{0};
  };
};

// The fakes, wired so that one log orders source and gateway calls, and one controller
// over them. The controller is declared last, so it shuts down before the fakes go away.
struct Rig {
  Rig()
  {
    source.set_event_sink([this](std::string event) { gateway.note(std::move(event)); });
    source.set_matched_publishers(1);
    auto created = AcquisitionController::create(gateway, source, phase1_options());
    if (created) {
      controller = std::move(*created);
    } else {
      ADD_FAILURE() << "create failed: " << created.error().text();
    }
  }

  Rig(const Rig&) = delete;
  Rig(Rig&&) = delete;
  Rig& operator=(const Rig&) = delete;
  Rig& operator=(Rig&&) = delete;
  ~Rig() = default;

  [[nodiscard]] bool start()
  {
    if (!controller) {
      return false;
    }
    const Expected<void> started = controller->start(bound_init(gateway));
    if (!started) {
      ADD_FAILURE() << "start failed: " << describe(started);
      return false;
    }
    return true;
  }

  [[nodiscard]] Expected<Feed> open(const FeedOptions& options = FeedOptions{}) const
  {
    return controller->feed_open(options);
  }

  [[nodiscard]] ControllerStatus status() const { return controller->status(); }

  [[nodiscard]] std::vector<std::string> gateway_calls() const
  {
    return gateway_only(gateway.calls());
  }

  TestClock clock;
  FakeCameraGateway gateway;
  FakeFrameSource source{clock};
  std::unique_ptr<AcquisitionController> controller;
};

class Controller : public ::testing::Test {
 protected:
  Rig rig_;
};

// --- Start sequence and configuration -------------------------------------------

TEST_F(Controller, ColdFeedOrder)
{
  ASSERT_TRUE(rig_.start());
  const auto feed = rig_.open();
  ASSERT_TRUE(feed.has_value()) << describe(feed);

  EXPECT_EQ(rig_.gateway_calls(), joined({readback_calls(), {"stream_start"}}));

  const auto log = rig_.gateway.calls();
  const auto last_read = find_entry(log, "float_get ExposureTime");
  const auto match = find_entry(log, "source matched_publishers");
  const auto admission = find_entry(log, "source open_admission 8");
  const auto start = find_entry(log, "stream_start");
  ASSERT_TRUE(last_read.has_value());
  ASSERT_TRUE(match.has_value());
  ASSERT_TRUE(admission.has_value());
  ASSERT_TRUE(start.has_value());
  EXPECT_LT(*last_read, *match);
  EXPECT_LT(*match, *admission);
  EXPECT_LT(*admission, *start);

  const ControllerStatus status = rig_.status();
  EXPECT_EQ(status.state, StreamState::kStreaming);
  EXPECT_EQ(status.leases, 1U);
  EXPECT_EQ(status.epoch, 1U);
}

TEST_F(Controller, SelectorBeforeMode)
{
  // A correction makes a second readback, so the rule covers both TriggerMode reads.
  rig_.gateway.set_float("ExposureTime", 5000.0);
  ASSERT_TRUE(rig_.start());
  const auto feed = rig_.open();
  ASSERT_TRUE(feed.has_value()) << describe(feed);

  const auto calls = rig_.gateway_calls();
  EXPECT_EQ(count_entry(calls, "enum_get TriggerMode"), 2U);
  for (std::size_t i = 0; i < calls.size(); ++i) {
    if (calls[i] != "enum_get TriggerMode") {
      continue;
    }
    ASSERT_GT(i, 0U);
    EXPECT_EQ(calls[i - 1], "enum_set TriggerSelector FrameStart") << "call " << i;
  }
  EXPECT_EQ(count_entry(calls, "camera_status"), 0U);
}

TEST_F(Controller, RemoteDeviceModule)
{
  rig_.gateway.set_float("ExposureTime", 5000.0);
  ASSERT_TRUE(rig_.start());
  const auto feed = rig_.open();
  ASSERT_TRUE(feed.has_value()) << describe(feed);

  // 8 reads, one corrective write, and 8 reads again.
  const auto modules = rig_.gateway.feature_modules();
  EXPECT_EQ(modules.size(), 17U);
  EXPECT_TRUE(std::ranges::all_of(
      modules, [](FeatureModule module) { return module == FeatureModule::kRemoteDevice; }));
  EXPECT_EQ(count_entry(rig_.gateway_calls(), "float_set ExposureTime 4999.455"), 1U);
}

TEST_F(Controller, KeepsFramesBeforeReply)
{
  // The camera sends its first frames before the stream_start reply.
  rig_.gateway.on_stream_start([this] {
    for (int i = 0; i < 3; ++i) {
      rig_.source.inject(kFrameWidth, kFrameHeight);
    }
  });
  ASSERT_TRUE(rig_.start());
  auto feed = rig_.open(FeedOptions{.capacity = 4});
  ASSERT_TRUE(feed.has_value()) << describe(feed);

  for (std::uint64_t seq = 1; seq <= 3; ++seq) {
    const auto taken = feed->try_take();
    ASSERT_TRUE(taken.has_value()) << describe(taken);
    ASSERT_TRUE(taken->has_value()) << "frame " << seq << " is missing";
    EXPECT_EQ((*taken)->receive_seq(), seq);
    EXPECT_EQ((*taken)->stream_epoch(), 1U);
  }
  const auto empty = feed->try_take();
  ASSERT_TRUE(empty.has_value()) << describe(empty);
  EXPECT_FALSE(empty->has_value());
}

TEST_F(Controller, MatchTimeout)
{
  rig_.source.set_matched_publishers(0);
  ASSERT_TRUE(rig_.start());

  const auto began = SteadyClock::now();
  const auto feed = rig_.open();
  const auto elapsed = SteadyClock::now() - began;

  EXPECT_TRUE(is_code(feed, AcquisitionCode::kSubscriptionNotMatched)) << describe(feed);
  expect_about(elapsed, 1000ms);
  const auto log = rig_.gateway.calls();
  EXPECT_FALSE(find_entry(log, "source open_admission 8").has_value());
  EXPECT_EQ(count_entry(log, "stream_start"), 0U);
  EXPECT_TRUE(wait_for([this] { return rig_.status().leases == 0U; }));
}

TEST_F(Controller, FormatRefusal)
{
  rig_.gateway.set_enum("PixelFormat", "Mono10");
  rig_.gateway.script(GatewayMethod::kFeatureEnumSet,
                      "PixelFormat",
                      {ScriptedResult::fail(fake_driver_error(fakes::kVmbErrorInvalidAccess))});
  ASSERT_TRUE(rig_.start());

  const auto feed = rig_.open();

  ASSERT_TRUE(is_code(feed, AcquisitionCode::kFormatNotStreamable)) << describe(feed);
  EXPECT_NE(feed.error().text().find("Mono10"), std::string::npos) << feed.error().text();
  const auto calls = rig_.gateway_calls();
  EXPECT_EQ(count_entry(calls, "enum_set PixelFormat Mono8"), 1U);
  EXPECT_EQ(count_entry(calls, "stream_start"), 0U);
}

TEST_F(Controller, FormatCorrectionBits)
{
  rig_.gateway.set_enum("PixelFormat", "Mono12");
  rig_.gateway.set_stream_state(FakeStreamState::kStopped);
  ASSERT_TRUE(rig_.start());
  auto feed = rig_.open();
  ASSERT_TRUE(feed.has_value()) << describe(feed);

  const auto log = rig_.gateway.calls();
  const auto write = find_entry(log, "enum_set PixelFormat Mono8");
  ASSERT_TRUE(write.has_value());
  const auto second_read = find_entry(log, "enum_get PixelFormat", *write + 1);
  const auto admission = find_entry(log, "source open_admission 8");
  ASSERT_TRUE(second_read.has_value());
  ASSERT_TRUE(admission.has_value());
  EXPECT_LT(*second_read, *admission);
  EXPECT_FALSE(find_entry(log, "source open_admission 12").has_value());

  rig_.source.inject(kFrameWidth, kFrameHeight);
  const auto taken = feed->take(1000ms);
  ASSERT_TRUE(taken.has_value()) << describe(taken);
  ASSERT_TRUE(taken->has_value());
  EXPECT_EQ((*taken)->significant_bits(), std::uint8_t{8});
}

TEST_F(Controller, WriteNeedsConfirmedStop)
{
  // A new controller does not know the driver state, so its stop is not confirmed.
  rig_.gateway.set_float("ExposureTime", 5000.0);
  ASSERT_TRUE(rig_.start());
  const auto feed = rig_.open();
  ASSERT_TRUE(feed.has_value()) << describe(feed);

  const auto calls = rig_.gateway_calls();
  const auto stop = find_entry(calls, "stream_stop");
  const auto write = find_entry(calls, "float_set ExposureTime 4999.455");
  ASSERT_TRUE(stop.has_value());
  ASSERT_TRUE(write.has_value());
  EXPECT_LT(*stop, *write);
  // The selector write of the readback is the only write that may come before the stop.
  for (std::size_t i = 0; i < *stop; ++i) {
    const bool corrective =
        calls[i].find("_set ") != std::string::npos && calls[i] != "enum_set TriggerSelector FrameStart";
    EXPECT_FALSE(corrective) << "write before the stop: " << calls[i];
  }
}

TEST_F(Controller, CorrectiveWriteOrder)
{
  rig_.gateway.set_bool("AcquisitionFrameRateEnable", false);
  rig_.gateway.set_float("AcquisitionFrameRate", 69.71556);
  ASSERT_TRUE(rig_.start());
  const auto feed = rig_.open();
  ASSERT_TRUE(feed.has_value()) << describe(feed);

  EXPECT_EQ(rig_.gateway_calls(),
            joined({readback_calls(),
                    {"stream_stop",
                     "bool_set AcquisitionFrameRateEnable true",
                     "float_set AcquisitionFrameRate 30"},
                    readback_calls(),
                    {"stream_start"}}));
}

TEST_F(Controller, WriteErrorReadbackDecides)
{
  rig_.gateway.set_float("ExposureTime", 5000.0);
  rig_.gateway.script(GatewayMethod::kFeatureFloatSet,
                      "ExposureTime",
                      {ScriptedResult::fail_applied(fake_gateway_timeout())});
  ASSERT_TRUE(rig_.start());

  const auto feed = rig_.open();

  ASSERT_TRUE(feed.has_value()) << describe(feed);
  // The second readback, and not the setter result, lets the start go on.
  EXPECT_EQ(rig_.gateway_calls(),
            joined({readback_calls(),
                    {"stream_stop", "float_set ExposureTime 4999.455"},
                    readback_calls(),
                    {"stream_start"}}));
  const auto applied = rig_.gateway.float_value("ExposureTime");
  ASSERT_TRUE(applied.has_value());
  EXPECT_DOUBLE_EQ(*applied, 4999.455);
  const ControllerStatus status = rig_.status();
  ASSERT_TRUE(status.last_error.has_value());
  EXPECT_EQ(status.last_error->domain(), ErrorDomain::kGateway);
  EXPECT_EQ(status.last_error->code(), fakes::kGatewayResponseTimeout);
  EXPECT_EQ(status.state, StreamState::kStreaming);
}

TEST_F(Controller, ProfileMismatch)
{
  rig_.gateway.set_float("ExposureTime", 5000.0);
  rig_.gateway.script(GatewayMethod::kFeatureFloatSet, "ExposureTime", {ScriptedResult::ignore()});
  ASSERT_TRUE(rig_.start());

  const auto feed = rig_.open();

  ASSERT_TRUE(is_code(feed, AcquisitionCode::kProfileMismatch)) << describe(feed);
  EXPECT_NE(feed.error().text().find("ExposureTime"), std::string::npos) << feed.error().text();
  EXPECT_EQ(count_entry(rig_.gateway_calls(), "stream_start"), 0U);
}

TEST_F(Controller, FloatTolerance)
{
  // The camera read back a 30.0 Hz write as this value.
  rig_.gateway.set_float("AcquisitionFrameRate", 30.000001907348633);
  ASSERT_TRUE(rig_.start());
  const auto feed = rig_.open();
  ASSERT_TRUE(feed.has_value()) << describe(feed);

  EXPECT_EQ(rig_.gateway_calls(), joined({readback_calls(), {"stream_start"}}));
}

// --- Leases and deadlines --------------------------------------------------------

TEST_F(Controller, Busy)
{
  ASSERT_TRUE(rig_.start());
  const auto first = rig_.open();
  ASSERT_TRUE(first.has_value()) << describe(first);
  const std::size_t calls_before = rig_.gateway_calls().size();
  const std::size_t opened_before = rig_.source.subscriptions_opened();

  const auto second = rig_.open();

  EXPECT_TRUE(is_code(second, AcquisitionCode::kRequestBusy)) << describe(second);
  EXPECT_EQ(rig_.gateway_calls().size(), calls_before);
  EXPECT_EQ(rig_.source.subscriptions_opened(), opened_before);
  EXPECT_EQ(rig_.status().leases, 1U);
}

TEST_F(Controller, FeedOpenDeadline)
{
  // The fake logs stream_start when the call starts. This entry marks the end of the call,
  // because on_stream_start runs after the delay.
  constexpr std::string_view kStartEnded = "test stream_start delay ended";
  rig_.gateway.delay(GatewayMethod::kStreamStart, 6000ms);
  rig_.gateway.on_stream_start([this, kStartEnded] { rig_.gateway.note(std::string{kStartEnded}); });
  std::thread::id worker_thread;
  const auto started = rig_.controller->start([&worker_thread] {
    worker_thread = std::this_thread::get_id();
    return Expected<void>{};
  });
  ASSERT_TRUE(started.has_value()) << describe(started);

  const auto began = SteadyClock::now();
  const auto feed = rig_.open();
  const auto elapsed = SteadyClock::now() - began;

  EXPECT_TRUE(is_code(feed, AcquisitionCode::kDeadlinePassed)) << describe(feed);
  expect_about(elapsed, 5000ms);

  // stream_start ends about 1 s later. Then the release rules close admission and stop.
  const bool stopped = wait_for(
      [this, kStartEnded] {
        const auto log = rig_.gateway.calls();
        const auto ended = find_entry(log, kStartEnded);
        if (!ended) {
          return false;
        }
        const auto close = find_entry(log, "source close_admission", *ended);
        return close.has_value() && find_entry(log, "stream_stop", *close).has_value() &&
               rig_.status().leases == 0U;
      },
      3000ms);
  ASSERT_TRUE(stopped) << "no close_admission and stream_stop after the stream_start call ended";

  const auto log = rig_.gateway.calls();
  const auto threads = rig_.gateway.call_threads();
  ASSERT_EQ(threads.size(), log.size());
  const auto ended = find_entry(log, kStartEnded);
  ASSERT_TRUE(ended.has_value());
  const auto close = find_entry(log, "source close_admission", *ended);
  ASSERT_TRUE(close.has_value());
  const auto stop = find_entry(log, "stream_stop", *close);
  ASSERT_TRUE(stop.has_value());
  EXPECT_EQ(threads[*close], worker_thread);
  EXPECT_EQ(threads[*stop], worker_thread);
}

TEST_F(Controller, ExpiredDuringReadback)
{
  rig_.gateway.delay(GatewayMethod::kFeatureIntGet, "Width", 400ms);
  ASSERT_TRUE(rig_.start());

  const auto began = SteadyClock::now();
  const auto feed = rig_.open(FeedOptions{.deadline = 300ms});
  const auto elapsed = SteadyClock::now() - began;

  EXPECT_TRUE(is_code(feed, AcquisitionCode::kDeadlinePassed)) << describe(feed);
  expect_about(elapsed, 300ms);
  EXPECT_EQ(rig_.status().leases, 0U);

  // The worker is serial, so the next feed runs after the expired request has ended. The
  // expired request held no lease, so no release stop comes between the two.
  const auto next = rig_.open();
  ASSERT_TRUE(next.has_value()) << describe(next);
  const auto calls = rig_.gateway_calls();
  const auto width = find_entry(calls, "int_get Width");
  ASSERT_TRUE(width.has_value());
  ASSERT_LT(*width + 1, calls.size());
  // After the Width call, the next gateway call is the first read of the next feed.
  EXPECT_EQ(calls[*width + 1], "enum_get PixelFormat") << "a call came after the deadline";
  EXPECT_EQ(count_entry(calls, "stream_stop"), 0U);
  EXPECT_EQ(count_entry(calls, "stream_start"), 1U);
}

TEST_F(Controller, ExpiredBeforeStart)
{
  rig_.source.on_open_admission([](EpochStart) { std::this_thread::sleep_for(400ms); });
  ASSERT_TRUE(rig_.start());

  const auto began = SteadyClock::now();
  const auto feed = rig_.open(FeedOptions{.deadline = 300ms});
  const auto elapsed = SteadyClock::now() - began;

  EXPECT_TRUE(is_code(feed, AcquisitionCode::kDeadlinePassed)) << describe(feed);
  expect_about(elapsed, 300ms);

  // The check point before stream_start closes admission at once.
  ASSERT_TRUE(rig_.gateway.wait_for_call("source close_admission", kWaitLimit));
  EXPECT_FALSE(rig_.source.stats().admission_open);
  const ControllerStatus status = rig_.status();
  EXPECT_EQ(status.state, StreamState::kIdle);
  EXPECT_EQ(status.leases, 0U);

  // The worker is serial, so the next feed runs after the expired request has ended. The
  // expired request held no lease, so no release closes admission again or stops the stream.
  rig_.source.on_open_admission({});
  const auto next = rig_.open();
  ASSERT_TRUE(next.has_value()) << describe(next);
  const auto log = rig_.gateway.calls();
  const auto admission = find_entry(log, "source open_admission 8");
  ASSERT_TRUE(admission.has_value());
  const auto next_subscribe = find_entry(log, "source subscribe 1", *admission);
  ASSERT_TRUE(next_subscribe.has_value());
  EXPECT_EQ(entries_between(log, *admission, *next_subscribe),
            (std::vector<std::string>{"source close_admission"}));
  EXPECT_EQ(count_entry(log, "stream_stop"), 0U);
  EXPECT_EQ(count_entry(log, "stream_start"), 1U);
}

// --- Failure recovery ------------------------------------------------------------

// The reconciliation stop of a failed start runs before feed_open returns. The stop blocks,
// so a controller that leaves the stop to the last release returns before this delay.
constexpr std::chrono::milliseconds kReconciliationDelay{300};

// A start that fails with a driver code, then a reconciliation stop that succeeds.
void expect_start_fail_reconciled(Rig& rig, std::int32_t code)
{
  rig.gateway.script(GatewayMethod::kStreamStart, {ScriptedResult::fail(fake_driver_error(code))});
  rig.gateway.delay(GatewayMethod::kStreamStop, kReconciliationDelay);
  ASSERT_TRUE(rig.start());

  const auto began = SteadyClock::now();
  const auto feed = rig.open();
  const auto elapsed = SteadyClock::now() - began;

  EXPECT_TRUE(is_driver(feed, code)) << describe(feed);
  EXPECT_GE(elapsed, kReconciliationDelay - kTolerance)
      << "feed_open returned before the reconciliation stop ended";
  EXPECT_EQ(count_entry(rig.gateway_calls(), "stream_stop"), 1U);
  const ControllerStatus status = rig.status();
  EXPECT_FALSE(status.last_reconciliation.has_value());
  EXPECT_EQ(status.state, StreamState::kIdle);
  EXPECT_EQ(status.leases, 0U);

  // The worker is serial, so the next feed runs after the failed request has ended. The
  // failed request held no lease, so no release closes admission a second time.
  const auto next = rig.open();
  ASSERT_TRUE(next.has_value()) << describe(next);
  const auto log = rig.gateway.calls();
  const auto start = find_entry(log, "stream_start");
  ASSERT_TRUE(start.has_value());
  const auto next_subscribe = find_entry(log, "source subscribe 1", *start);
  ASSERT_TRUE(next_subscribe.has_value());
  EXPECT_EQ(entries_between(log, *start, *next_subscribe),
            (std::vector<std::string>{"source close_admission", "stream_stop"}));
}

TEST_F(Controller, StartFailReconciled)
{
  expect_start_fail_reconciled(rig_, fakes::kVmbErrorInternalFault);
}

TEST_F(Controller, FirstErrorMinus15)
{
  expect_start_fail_reconciled(rig_, fakes::kVmbErrorInvalidCall);
}

TEST_F(Controller, WedgeOnStartTimeout)
{
  rig_.gateway.script(GatewayMethod::kStreamStart, {ScriptedResult::fail(fake_gateway_timeout())});
  rig_.gateway.script(GatewayMethod::kStreamStop,
                      {ScriptedResult::fail(fake_driver_error(fakes::kVmbErrorInvalidCall))});
  ASSERT_TRUE(rig_.start());

  const auto feed = rig_.open();

  EXPECT_TRUE(is_code(feed, AcquisitionCode::kStreamWedged)) << describe(feed);
  ASSERT_TRUE(wait_for([this] { return rig_.status().leases == 0U; }));
  const ControllerStatus status = rig_.status();
  EXPECT_EQ(status.state, StreamState::kWedged);
  ASSERT_TRUE(status.last_error.has_value());
  EXPECT_EQ(status.last_error->domain(), ErrorDomain::kGateway);
  EXPECT_EQ(status.last_error->code(), fakes::kGatewayResponseTimeout);
  ASSERT_TRUE(status.last_reconciliation.has_value());
  EXPECT_EQ(status.last_reconciliation->domain(), ErrorDomain::kDriver);
  EXPECT_EQ(status.last_reconciliation->code(), fakes::kVmbErrorInvalidCall);

  const std::size_t calls_before = rig_.gateway_calls().size();
  const std::size_t opened_before = rig_.source.subscriptions_opened();
  const auto again = rig_.open();
  EXPECT_TRUE(is_code(again, AcquisitionCode::kStreamWedged)) << describe(again);
  EXPECT_EQ(rig_.gateway_calls().size(), calls_before);
  EXPECT_EQ(rig_.source.subscriptions_opened(), opened_before);
}

TEST_F(Controller, WedgeOnStopFailure)
{
  ASSERT_TRUE(rig_.start());
  auto feed = rig_.open();
  ASSERT_TRUE(feed.has_value()) << describe(feed);
  rig_.gateway.script(GatewayMethod::kStreamStop,
                      {ScriptedResult::fail(fake_driver_error(fakes::kVmbErrorInternalFault)),
                       ScriptedResult::fail(fake_driver_error(fakes::kVmbErrorInvalidCall))});

  feed->close();

  ASSERT_TRUE(wait_for([this] { return rig_.status().state == StreamState::kWedged; }));
  const ControllerStatus status = rig_.status();
  EXPECT_EQ(status.leases, 0U);
  ASSERT_TRUE(status.last_error.has_value());
  EXPECT_EQ(status.last_error->code(), fakes::kVmbErrorInternalFault);
  ASSERT_TRUE(status.last_reconciliation.has_value());
  EXPECT_EQ(status.last_reconciliation->code(), fakes::kVmbErrorInvalidCall);
  EXPECT_EQ(count_entry(rig_.gateway_calls(), "stream_stop"), 2U);
}

// --- Lifecycle and ownership -------------------------------------------------------

TEST_F(Controller, QueuedBeforeStart)
{
  std::optional<Expected<Feed>> result;
  std::atomic<bool> returned{false};
  LimitedThread caller{[&] {
    result.emplace(rig_.open());
    returned.store(true);
  }};

  std::this_thread::sleep_for(200ms);
  EXPECT_FALSE(returned.load()) << "the request did not wait for start";
  ASSERT_TRUE(rig_.start());
  caller.join_within(kWaitLimit, "the queued feed_open");

  ASSERT_TRUE(result.has_value());
  ASSERT_TRUE(result->has_value()) << describe(*result);
  rig_.source.inject(kFrameWidth, kFrameHeight);
  const auto taken = (*result)->take(1000ms);
  ASSERT_TRUE(taken.has_value()) << describe(taken);
  EXPECT_TRUE(taken->has_value());
}

TEST_F(Controller, InitFailure)
{
  std::optional<Expected<Feed>> queued;
  LimitedThread caller{[&] { queued.emplace(rig_.open()); }};
  // Lets the request reach the queue. A request that comes after the failure gets
  // kFeedClosed too.
  std::this_thread::sleep_for(50ms);

  const auto started =
      rig_.controller->start([]() -> Expected<void> { return std::unexpected(fake_gateway_timeout()); });

  ASSERT_FALSE(started.has_value());
  EXPECT_EQ(started.error().domain(), ErrorDomain::kGateway);
  EXPECT_EQ(started.error().code(), fakes::kGatewayResponseTimeout);
  caller.join_within(kWaitLimit, "the queued feed_open");
  EXPECT_TRUE(is_code(queued, AcquisitionCode::kFeedClosed));
  EXPECT_TRUE(rig_.gateway.calls().empty());
  EXPECT_TRUE(is_code(rig_.open(), AcquisitionCode::kFeedClosed));
  EXPECT_EQ(rig_.status().state, StreamState::kShutDown);
}

TEST_F(Controller, ShutdownFromInit)
{
  AcquisitionController& controller = *rig_.controller;
  std::optional<Expected<void>> started;

  const auto began = SteadyClock::now();
  LimitedThread caller{[&] {
    started.emplace(controller.start([&controller] {
      controller.shutdown();
      return Expected<void>{};
    }));
  }};
  caller.join_within(kWaitLimit, "start with a shutdown inside WorkerInit");
  const auto elapsed = SteadyClock::now() - began;

  EXPECT_TRUE(is_code(started, AcquisitionCode::kFeedClosed));
  EXPECT_LT(elapsed, 100ms);
  EXPECT_EQ(controller.status().state, StreamState::kShutDown);
}

TEST_F(Controller, ShutdownBeforeStart)
{
  struct Waiter {
    std::atomic<bool> entered{false};
    std::atomic<bool> returned{false};
    std::optional<Expected<Feed>> result;
    SteadyClock::time_point returned_at;
  };
  Waiter first;
  Waiter second;
  const auto wait_in = [this](Waiter& waiter) {
    waiter.entered.store(true);
    auto result = rig_.open(FeedOptions{.deadline = 2000ms});
    waiter.returned_at = SteadyClock::now();
    waiter.result.emplace(std::move(result));
    waiter.returned.store(true);
  };
  LimitedThread first_caller{[&] { wait_in(first); }};
  LimitedThread second_caller{[&] { wait_in(second); }};
  // Each caller posts its request right after it sets entered. The controller has no hook
  // that shows a queued request, so the sleep lets both posts finish.
  ASSERT_TRUE(wait_for([&first, &second] { return first.entered.load() && second.entered.load(); },
                       1000ms));
  std::this_thread::sleep_for(50ms);
  EXPECT_FALSE(first.returned.load()) << "the first caller returned before shutdown";
  EXPECT_FALSE(second.returned.load()) << "the second caller returned before shutdown";

  const auto shutdown_at = SteadyClock::now();
  rig_.controller->shutdown();
  first_caller.join_within(kWaitLimit, "the first queued feed_open");
  second_caller.join_within(kWaitLimit, "the second queued feed_open");

  for (const Waiter* waiter : {&first, &second}) {
    EXPECT_TRUE(is_code(waiter->result, AcquisitionCode::kFeedClosed));
    EXPECT_TRUE(waiter->returned_at >= shutdown_at) << "a caller returned before shutdown";
    EXPECT_LT(waiter->returned_at - shutdown_at, kTolerance);
  }
  EXPECT_TRUE(rig_.gateway.calls().empty());
  EXPECT_EQ(rig_.source.subscriptions_opened(), 0U);

  std::atomic<bool> init_ran{false};
  const auto started = rig_.controller->start([&init_ran] {
    init_ran.store(true);
    return Expected<void>{};
  });
  EXPECT_TRUE(is_code(started, AcquisitionCode::kFeedClosed)) << describe(started);
  EXPECT_FALSE(init_ran.load());
}

void run_start_shutdown_overlap()
{
  Rig rig;
  ASSERT_NE(rig.controller, nullptr);
  AcquisitionController& controller = *rig.controller;
  std::atomic<bool> exited{false};
  std::atomic<bool> exited_at_start{false};
  std::atomic<bool> exited_at_b{false};
  std::atomic<bool> exited_at_c{false};
  Gate init_entered;
  std::optional<Expected<void>> started;

  LimitedThread thread_a{[&] {
    started.emplace(controller.start([&] {
      WorkerExitMark::arm(&exited, 20ms);
      init_entered.open();
      std::this_thread::sleep_for(50ms);
      return Expected<void>{};
    }));
    exited_at_start.store(exited.load());
  }};
  // B and C must find kStarting, so they wait until the worker runs init.
  EXPECT_TRUE(init_entered.wait_for(1000ms));
  std::this_thread::sleep_for(10ms);
  LimitedThread thread_b{[&] {
    controller.shutdown();
    exited_at_b.store(exited.load());
  }};
  LimitedThread thread_c{[&] {
    controller.shutdown();
    exited_at_c.store(exited.load());
  }};

  thread_a.join_within(kWaitLimit, "start");
  thread_b.join_within(kWaitLimit, "shutdown on B");
  thread_c.join_within(kWaitLimit, "shutdown on C");
  EXPECT_TRUE(is_code(started, AcquisitionCode::kFeedClosed));
  EXPECT_TRUE(exited_at_start.load());
  EXPECT_TRUE(exited_at_b.load());
  EXPECT_TRUE(exited_at_c.load());
}

TEST_F(Controller, StartShutdownOverlap)
{
  for (int run = 0; run < kLifecycleRuns; ++run) {
    SCOPED_TRACE(std::format("run {}", run));
    ASSERT_NO_FATAL_FAILURE(run_start_shutdown_overlap());
  }
}

void run_init_failure_with_shutdown()
{
  Rig rig;
  ASSERT_NE(rig.controller, nullptr);
  AcquisitionController& controller = *rig.controller;
  std::atomic<bool> exited{false};
  std::atomic<bool> exited_at_a{false};
  std::atomic<bool> exited_at_b{false};
  std::atomic<bool> exited_at_c{false};
  Gate init_entered;
  Gate gate;
  std::optional<Expected<void>> started;
  const Error init_error = fake_gateway_timeout();

  const auto began = SteadyClock::now();
  LimitedThread thread_a{[&] {
    started.emplace(controller.start([&]() -> Expected<void> {
      WorkerExitMark::arm(&exited, 100ms);
      init_entered.open();
      if (!gate.wait_for(1000ms)) {
        ADD_FAILURE() << "the init gate did not open";
      }
      return std::unexpected(init_error);
    }));
    exited_at_a.store(exited.load());
  }};
  // B must find kStarting, so it waits until the worker runs init.
  EXPECT_TRUE(init_entered.wait_for(1000ms));
  LimitedThread thread_b{[&] {
    controller.shutdown();
    exited_at_b.store(exited.load());
  }};
  // B sets kStopping and moves the thread object out in one locked section, so kShutDown
  // shows that B owns the join.
  EXPECT_TRUE(wait_for([&controller] { return controller.status().state == StreamState::kShutDown; },
                       1000ms));
  gate.open();

  thread_a.join_within(kWaitLimit, "start");
  ASSERT_TRUE(started.has_value());
  ASSERT_FALSE(started->has_value());
  EXPECT_EQ(started->error().domain(), init_error.domain());
  EXPECT_EQ(started->error().code(), init_error.code());
  EXPECT_EQ(started->error().text(), init_error.text());
  EXPECT_TRUE(exited_at_a.load());

  LimitedThread thread_c{[&] {
    controller.shutdown();
    exited_at_c.store(exited.load());
  }};
  thread_c.join_within(kWaitLimit, "shutdown on C");
  EXPECT_TRUE(exited_at_c.load());
  thread_b.join_within(kWaitLimit, "shutdown on B");
  EXPECT_TRUE(exited_at_b.load());
  EXPECT_LT(SteadyClock::now() - began, 2000ms);
}

TEST_F(Controller, InitFailureWithShutdown)
{
  for (int run = 0; run < kLifecycleRuns; ++run) {
    SCOPED_TRACE(std::format("run {}", run));
    ASSERT_NO_FATAL_FAILURE(run_init_failure_with_shutdown());
  }
}

void run_shutdown_from_init_with_waiter()
{
  Rig rig;
  ASSERT_NE(rig.controller, nullptr);
  AcquisitionController& controller = *rig.controller;
  std::atomic<bool> exited{false};
  std::atomic<bool> exited_at_a{false};
  std::atomic<bool> exited_at_b{false};
  std::optional<Expected<void>> started;
  rig.gateway.delay(GatewayMethod::kStreamStop, 100ms);

  LimitedThread thread_a{[&] {
    started.emplace(controller.start([&] {
      WorkerExitMark::arm(&exited, 20ms);
      controller.shutdown();
      return Expected<void>{};
    }));
    exited_at_a.store(exited.load());
  }};
  // A new controller has no confirmed stop, so the shutdown steps call stream_stop.
  EXPECT_TRUE(rig.gateway.wait_for_call("stream_stop", 1000ms));

  const auto b_began = SteadyClock::now();
  SteadyClock::time_point b_returned;
  LimitedThread thread_b{[&] {
    controller.shutdown();
    exited_at_b.store(exited.load());
    b_returned = SteadyClock::now();
  }};

  thread_a.join_within(kWaitLimit, "start");
  EXPECT_TRUE(is_code(started, AcquisitionCode::kFeedClosed));
  EXPECT_TRUE(exited_at_a.load());
  thread_b.join_within(1000ms, "shutdown on B");
  EXPECT_LT(b_returned - b_began, 1000ms);
  EXPECT_TRUE(exited_at_b.load());
}

TEST_F(Controller, ShutdownFromInitWithWaiter)
{
  for (int run = 0; run < kLifecycleRuns; ++run) {
    SCOPED_TRACE(std::format("run {}", run));
    ASSERT_NO_FATAL_FAILURE(run_shutdown_from_init_with_waiter());
  }
}

void run_shutdown_joined_before_start_reads()
{
  Rig rig;
  ASSERT_NE(rig.controller, nullptr);
  AcquisitionController& controller = *rig.controller;
  std::atomic<bool> exited{false};
  std::atomic<bool> hook_ran{false};
  std::atomic<bool> start_returned{false};
  Gate gate;
  std::optional<Expected<void>> started;
  SteadyClock::time_point start_returned_at;

  detail::ControllerTestAccess::set_before_init_wait(controller, [&] {
    hook_ran.store(true);
    if (!gate.wait_for(2000ms)) {
      ADD_FAILURE() << "the start hook gate did not open";
    }
  });
  LimitedThread thread_a{[&] {
    started.emplace(controller.start([&] {
      WorkerExitMark::arm(&exited, 20ms);
      return Expected<void>{};
    }));
    start_returned_at = SteadyClock::now();
    start_returned.store(true);
  }};
  // A is at start step 2 and holds no controller lock. The value is kStarting.
  EXPECT_TRUE(wait_for([&hook_ran] { return hook_ran.load(); }, 1000ms));

  const auto b_began = SteadyClock::now();
  LimitedThread thread_b{[&controller] { controller.shutdown(); }};
  thread_b.join_within(1000ms, "shutdown on B");
  EXPECT_LT(SteadyClock::now() - b_began, 1000ms);
  EXPECT_TRUE(exited.load());
  EXPECT_EQ(controller.status().state, StreamState::kShutDown);
  EXPECT_FALSE(start_returned.load());

  // Section 11 aborts at the 100 ms limit of step 9, with its 50 ms timing tolerance.
  constexpr std::chrono::milliseconds kStartAfterGate{100};
  const auto gate_opened_at = SteadyClock::now();
  gate.open();
  thread_a.join_within(kStartAfterGate + kTolerance, "start after the gate opened");
  EXPECT_LT(start_returned_at - gate_opened_at, kStartAfterGate);
  EXPECT_TRUE(is_code(started, AcquisitionCode::kFeedClosed));

  EXPECT_EQ(rig.gateway_calls(), std::vector<std::string>{"stream_stop"});
  EXPECT_TRUE(is_code(controller.feed_open(FeedOptions{}), AcquisitionCode::kFeedClosed));
  std::atomic<bool> second_init_ran{false};
  const auto second = controller.start([&second_init_ran] {
    second_init_ran.store(true);
    return Expected<void>{};
  });
  EXPECT_TRUE(is_code(second, AcquisitionCode::kFeedClosed)) << describe(second);
  EXPECT_FALSE(second_init_ran.load());
}

TEST_F(Controller, ShutdownJoinedBeforeStartReads)
{
  for (int run = 0; run < kLifecycleRuns; ++run) {
    SCOPED_TRACE(std::format("run {}", run));
    ASSERT_NO_FATAL_FAILURE(run_shutdown_joined_before_start_reads());
  }
}

TEST_F(Controller, Shutdown)
{
  std::thread::id worker_thread;
  const auto started = rig_.controller->start([&worker_thread] {
    worker_thread = std::this_thread::get_id();
    return Expected<void>{};
  });
  ASSERT_TRUE(started.has_value()) << describe(started);
  auto feed = rig_.open();
  ASSERT_TRUE(feed.has_value()) << describe(feed);

  std::optional<FrameResult> taken;
  SteadyClock::time_point taken_at;
  LimitedThread consumer{[&] {
    taken.emplace(feed->take(10s));
    taken_at = SteadyClock::now();
  }};
  ASSERT_TRUE(rig_.source.wait_for_take_calls(0, 1, 1000ms));

  // The stop of shutdown step 4 blocks. A consumer that stays blocked until after the stop
  // returns at least this long after the shutdown call.
  constexpr std::chrono::milliseconds kStopDelay{500};
  rig_.gateway.delay(GatewayMethod::kStreamStop, kStopDelay);
  const auto shutdown_at = SteadyClock::now();
  LimitedThread stopper{[this] { rig_.controller->shutdown(); }};
  consumer.join_within(1000ms, "Feed::take");
  stopper.join_within(kStopDelay + kWaitLimit, "shutdown");

  EXPECT_TRUE(is_code(taken, AcquisitionCode::kFeedClosed));
  EXPECT_LT(taken_at - shutdown_at, kStopDelay / 2) << "take returned only after the stop";
  const auto log = rig_.gateway.calls();
  ASSERT_GE(log.size(), 2U);
  EXPECT_EQ(log[log.size() - 2], "source close_admission");
  EXPECT_EQ(log.back(), "stream_stop");
  const auto threads = rig_.gateway.call_threads();
  for (std::size_t i = 0; i < threads.size(); ++i) {
    EXPECT_EQ(threads[i], worker_thread) << "not on the worker thread: " << log[i];
  }
  EXPECT_TRUE(is_code(rig_.open(), AcquisitionCode::kFeedClosed));
}

TEST_F(Controller, DestroyWithPendingRequest)
{
  rig_.gateway.delay(GatewayMethod::kStreamStart, 1000ms);
  ASSERT_TRUE(rig_.start());
  // The caller keeps its own pointer, because the test resets the owner.
  AcquisitionController* const controller = rig_.controller.get();

  std::optional<Expected<Feed>> result;
  LimitedThread caller{[&] { result.emplace(controller->feed_open(FeedOptions{})); }};
  // Only the worker calls stream_start, and only for this request, so the entry shows that
  // the caller waits inside feed_open.
  if (!rig_.gateway.wait_for_call("stream_start", 1000ms)) {
    // The caller holds a raw pointer, so the controller must outlive it.
    caller.join_within(FeedOptions{}.deadline + kWaitLimit, "feed_open");
    FAIL() << "the request did not reach stream_start";
  }

  rig_.controller.reset();
  caller.join_within(kWaitLimit, "feed_open");

  EXPECT_TRUE(is_code(result, AcquisitionCode::kFeedClosed));
}

TEST_F(Controller, FeedOutlivesController)
{
  ASSERT_TRUE(rig_.start());
  auto feed = rig_.open();
  ASSERT_TRUE(feed.has_value()) << describe(feed);

  rig_.controller.reset();

  EXPECT_TRUE(is_code(feed->try_take(), AcquisitionCode::kFeedClosed));
  feed->close();
  feed->close();
  EXPECT_EQ(feed->stats().frames_delivered, 0U);
}

void run_feed_destroy_during_shutdown()
{
  Rig rig;
  ASSERT_TRUE(rig.start());
  auto opened = rig.open();
  ASSERT_TRUE(opened.has_value()) << describe(opened);
  std::optional<Feed> feed{std::move(*opened)};

  // Both threads wait for one gate, so the destruction and the shutdown overlap.
  Gate go;
  LimitedThread destroyer{[&] {
    if (!go.wait_for(kWaitLimit)) {
      ADD_FAILURE() << "the destroy gate did not open";
    }
    feed.reset();
  }};
  LimitedThread stopper{[&] {
    if (!go.wait_for(kWaitLimit)) {
      ADD_FAILURE() << "the shutdown gate did not open";
    }
    rig.controller->shutdown();
  }};
  go.open();
  destroyer.join_within(kWaitLimit, "Feed destruction");
  stopper.join_within(kWaitLimit, "shutdown");

  EXPECT_EQ(rig.status().state, StreamState::kShutDown);
}

TEST_F(Controller, FeedDestroyDuringShutdown)
{
  for (int run = 0; run < kDestroyRuns; ++run) {
    SCOPED_TRACE(std::format("run {}", run));
    ASSERT_NO_FATAL_FAILURE(run_feed_destroy_during_shutdown());
  }
}

TEST_F(Controller, FeedMoveAssignIntoLive)
{
  ASSERT_TRUE(rig_.start());
  auto feed_a = rig_.open();
  ASSERT_TRUE(feed_a.has_value()) << describe(feed_a);
  feed_a->close();
  ASSERT_TRUE(wait_for([this] {
    return rig_.status().leases == 0U && count_entry(rig_.gateway_calls(), "stream_stop") == 1U;
  }));

  auto feed_b = rig_.open();
  ASSERT_TRUE(feed_b.has_value()) << describe(feed_b);
  EXPECT_EQ(rig_.status().leases, 1U);

  *feed_b = std::move(*feed_a);

  EXPECT_TRUE(wait_for([this] {
    return rig_.status().leases == 0U && count_entry(rig_.gateway_calls(), "stream_stop") == 2U;
  })) << "the move assignment did not release the live lease once";
  LimitedThread stopper{[this] { rig_.controller->shutdown(); }};
  stopper.join_within(kWaitLimit, "shutdown");
  EXPECT_TRUE(is_code(feed_b->try_take(), AcquisitionCode::kFeedClosed));
  EXPECT_TRUE(is_code(feed_a->try_take(), AcquisitionCode::kFeedClosed));
}

}  // namespace
}  // namespace venimapping::camera
