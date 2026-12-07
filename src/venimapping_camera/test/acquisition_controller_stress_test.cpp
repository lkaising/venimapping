// -----------------------------------------------------------------------------
//  Filename: acquisition_controller_stress_test.cpp
//
//  Purpose:  Tests the controller under concurrent calls, at option and lifecycle
//            edges, and in a fixed-seed chaos run against the fake gateway and source.
//
//  Copyright (C) 2026 Logan Kaising.  All rights reserved.
// -----------------------------------------------------------------------------

#include <gtest/gtest.h>

#include <random>
#include <thread>

#include "acquisition_support/lease_link.hpp"
#include "acquisition_support/profile_readback.hpp"
#include "fakes/fake_camera_gateway.hpp"
#include "fakes/fake_frame_source.hpp"
#include "venimapping_camera/acquisition_controller.hpp"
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
using FrameResult = Expected<std::optional<ImageFrame>>;

// The default limit of each wait, so a broken case fails and does not hang.
constexpr std::chrono::milliseconds kWaitLimit{2000};
// Long enough that the test sees the call in flight and calls shutdown() during it.
constexpr std::chrono::milliseconds kBlockedCall{200};
constexpr std::uint32_t kFrameWidth = 8;
constexpr std::uint32_t kFrameHeight = 4;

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

// The fake gateway then fails each gateway call that does not come from the worker thread.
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

[[nodiscard]] bool is_error(const std::optional<Error>& error, ErrorDomain domain, std::int32_t code)
{
  return error.has_value() && error->domain() == domain && error->code() == code;
}

[[nodiscard]] std::vector<std::string> gateway_only(const std::vector<std::string>& log)
{
  std::vector<std::string> calls;
  for (const std::string& entry : log) {
    if (!entry.starts_with("source ")) {
      calls.push_back(entry);
    }
  }
  return calls;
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

// Sleeps 1 ms between unsuccessful checks.
template <typename Ready>
[[nodiscard]] bool wait_for(Ready ready, std::chrono::milliseconds limit = kWaitLimit)
{
  const auto give_up = std::chrono::steady_clock::now() + limit;
  while (!ready()) {
    if (std::chrono::steady_clock::now() >= give_up) {
      return false;
    }
    std::this_thread::sleep_for(1ms);
  }
  return true;
}

// Busy work of a varying length, so two threads meet at a different point of a race in
// each run.
void spin(int iterations)
{
  std::atomic<int> count{0};
  while (count.fetch_add(1, std::memory_order_relaxed) < iterations) {
    std::atomic_signal_fence(std::memory_order_seq_cst);
  }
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

  // For a thread that must not start its work before the others.
  void pass()
  {
    if (!wait_for(kWaitLimit)) {
      ADD_FAILURE() << "the start gate did not open";
    }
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

// The fakes, wired so that one log orders source and gateway calls, and one controller
// over them. The controller is declared last, so it shuts down before the fakes go away.
struct Rig {
  explicit Rig(ControllerOptions options = phase1_options())
  {
    source.set_event_sink([this](std::string event) { gateway.note(std::move(event)); });
    source.set_matched_publishers(1);
    auto created = AcquisitionController::create(gateway, source, std::move(options));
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

// Through references, so the compiler sees no self-move when both name one Feed.
void move_assign(Feed& target, Feed& source)
{
  target = std::move(source);
}

// --- Concurrent take, close, stats, and shutdown --------------------------------------

constexpr int kTakeCloseRuns = 200;

void run_take_close_concurrent(int run)
{
  Rig rig;
  ASSERT_TRUE(rig.start());
  auto opened = rig.open(FeedOptions{.capacity = 2});
  ASSERT_TRUE(opened.has_value()) << describe(opened);
  Feed& feed = *opened;

  Gate go;
  std::optional<FrameResult> last;
  std::size_t frames = 0;
  // close() and shutdown() each end the subscription, so the loop ends.
  LimitedThread consumer{[&] {
    go.pass();
    while (true) {
      FrameResult taken = feed.take(20ms);
      if (!taken.has_value()) {
        last.emplace(std::move(taken));
        return;
      }
      frames += taken->has_value() ? 1U : 0U;
    }
  }};
  LimitedThread producer{[&] {
    go.pass();
    for (int i = 0; i < 4; ++i) {
      rig.source.inject(kFrameWidth, kFrameHeight);
    }
  }};
  LimitedThread reader{[&] {
    go.pass();
    for (int i = 0; i < 20; ++i) {
      static_cast<void>(feed.stats());
    }
  }};
  LimitedThread closer{[&] {
    go.pass();
    spin(run * 40);
    feed.close();
  }};
  LimitedThread stopper{[&] {
    go.pass();
    spin((kTakeCloseRuns - run) * 40);
    rig.controller->shutdown();
  }};
  go.open();
  consumer.join_within(kWaitLimit, "Feed::take");
  producer.join_within(kWaitLimit, "inject");
  reader.join_within(kWaitLimit, "Feed::stats");
  closer.join_within(kWaitLimit, "Feed::close");
  stopper.join_within(kWaitLimit, "shutdown");

  EXPECT_TRUE(is_code(last, AcquisitionCode::kFeedClosed));
  EXPECT_LE(frames, 4U);
  const ControllerStatus status = rig.status();
  EXPECT_EQ(status.state, StreamState::kShutDown);
  EXPECT_EQ(status.leases, 0U);
  EXPECT_TRUE(is_code(feed.try_take(), AcquisitionCode::kFeedClosed));
}

TEST(ControllerStress, TakeCloseConcurrent)
{
  for (int run = 0; run < kTakeCloseRuns; ++run) {
    SCOPED_TRACE(std::format("run {}", run));
    ASSERT_NO_FATAL_FAILURE(run_take_close_concurrent(run));
  }
}

// --- Shutdown at each blocking point ---------------------------------------------------

struct SweepPoint {
  std::string_view name;
  // Makes the worker block at the point. Runs before start.
  std::function<void(Rig&)> arm;
  // The log entry that shows the worker at the point.
  std::string entry;
};

void run_shutdown_at(const SweepPoint& point)
{
  Rig rig;
  point.arm(rig);
  ASSERT_TRUE(rig.start());
  std::optional<Expected<Feed>> result;
  LimitedThread opener{[&] { result.emplace(rig.open()); }};
  ASSERT_TRUE(rig.gateway.wait_for_call(point.entry, kWaitLimit))
      << "the worker did not reach " << point.name;

  LimitedThread stopper{[&] { rig.controller->shutdown(); }};
  stopper.join_within(kWaitLimit, "shutdown");
  opener.join_within(kWaitLimit, "feed_open");

  ASSERT_TRUE(result.has_value());
  EXPECT_TRUE(is_code(*result, AcquisitionCode::kFeedClosed)) << describe(*result);
  const ControllerStatus status = rig.status();
  EXPECT_EQ(status.state, StreamState::kShutDown);
  EXPECT_EQ(status.leases, 0U);
  EXPECT_EQ(rig.gateway.stream_state(), FakeStreamState::kStopped);
  EXPECT_TRUE(is_code(rig.open(), AcquisitionCode::kFeedClosed));
}

void run_shutdown_at_last_release()
{
  Rig rig;
  ASSERT_TRUE(rig.start());
  auto feed = rig.open();
  ASSERT_TRUE(feed.has_value()) << describe(feed);
  rig.gateway.delay(GatewayMethod::kStreamStop, kBlockedCall);
  feed->close();
  ASSERT_TRUE(rig.gateway.wait_for_call("stream_stop", kWaitLimit));

  LimitedThread stopper{[&] { rig.controller->shutdown(); }};
  stopper.join_within(kWaitLimit, "shutdown");

  // The release stop succeeded, so the shutdown steps make no second stop.
  EXPECT_EQ(count_entry(rig.gateway_calls(), "stream_stop"), 1U);
  const ControllerStatus status = rig.status();
  EXPECT_EQ(status.state, StreamState::kShutDown);
  EXPECT_EQ(status.leases, 0U);
  EXPECT_EQ(rig.gateway.stream_state(), FakeStreamState::kStopped);
  EXPECT_TRUE(is_code(rig.open(), AcquisitionCode::kFeedClosed));
  EXPECT_TRUE(is_code(feed->try_take(), AcquisitionCode::kFeedClosed));
}

TEST(ControllerStress, ShutdownSweep)
{
  const std::vector<SweepPoint> points{
      {.name = "the readback",
       .arm = [](Rig& rig) { rig.gateway.delay(GatewayMethod::kFeatureIntGet, "Width", kBlockedCall); },
       .entry = "int_get Width"},
      {.name = "a corrective write",
       .arm =
           [](Rig& rig) {
             rig.gateway.set_float("ExposureTime", 5000.0);
             rig.gateway.delay(GatewayMethod::kFeatureFloatSet, "ExposureTime", kBlockedCall);
           },
       .entry = "float_set ExposureTime 4999.455"},
      {.name = "the match wait",
       .arm = [](Rig& rig) { rig.source.set_matched_publishers(0); },
       .entry = "source matched_publishers"},
      {.name = "stream_start",
       .arm = [](Rig& rig) { rig.gateway.delay(GatewayMethod::kStreamStart, kBlockedCall); },
       .entry = "stream_start"},
  };
  for (const SweepPoint& point : points) {
    SCOPED_TRACE(point.name);
    ASSERT_NO_FATAL_FAILURE(run_shutdown_at(point));
  }
  SCOPED_TRACE("the last-release stream_stop");
  ASSERT_NO_FATAL_FAILURE(run_shutdown_at_last_release());
}

// --- Options and lifecycle edges -------------------------------------------------------

struct BadOptions {
  std::string_view name;
  std::function<void(ControllerOptions&)> change;
  AcquisitionCode code;
};

TEST(ControllerStress, OptionValidation)
{
  constexpr double kNan = std::numeric_limits<double>::quiet_NaN();
  constexpr double kInfinity = std::numeric_limits<double>::infinity();
  const std::vector<BadOptions> cases{
      {.name = "no allowed format",
       .change = [](ControllerOptions& o) { o.profile.allowed_formats.clear(); },
       .code = AcquisitionCode::kInvalidArgument},
      {.name = "an allowed format off the driver gate",
       .change = [](ControllerOptions& o) { o.profile.allowed_formats = {"Mono8", "Mono10"}; },
       .code = AcquisitionCode::kFormatNotStreamable},
      {.name = "a pixel format that is not allowed",
       .change = [](ControllerOptions& o) { o.profile.pixel_format = "Mono12"; },
       .code = AcquisitionCode::kInvalidArgument},
      {.name = "width 0",
       .change = [](ControllerOptions& o) { o.profile.width = 0; },
       .code = AcquisitionCode::kInvalidArgument},
      {.name = "a negative height",
       .change = [](ControllerOptions& o) { o.profile.height = -1; },
       .code = AcquisitionCode::kInvalidArgument},
      {.name = "no trigger mode",
       .change = [](ControllerOptions& o) { o.profile.trigger_mode.clear(); },
       .code = AcquisitionCode::kInvalidArgument},
      {.name = "frame rate 0",
       .change = [](ControllerOptions& o) { o.profile.frame_rate_hz = 0.0; },
       .code = AcquisitionCode::kInvalidArgument},
      {.name = "a frame rate that is not a number",
       .change = [kNan](ControllerOptions& o) { o.profile.frame_rate_hz = kNan; },
       .code = AcquisitionCode::kInvalidArgument},
      {.name = "a negative exposure",
       .change = [](ControllerOptions& o) { o.profile.exposure_time_us = -1.0; },
       .code = AcquisitionCode::kInvalidArgument},
      {.name = "an infinite exposure",
       .change = [kInfinity](ControllerOptions& o) { o.profile.exposure_time_us = kInfinity; },
       .code = AcquisitionCode::kInvalidArgument},
      {.name = "a linger",
       .change = [](ControllerOptions& o) { o.linger = 1ms; },
       .code = AcquisitionCode::kInvalidArgument},
  };

  TestClock clock;
  FakeCameraGateway gateway;
  FakeFrameSource source{clock};
  for (const BadOptions& bad : cases) {
    ControllerOptions options = phase1_options();
    bad.change(options);
    const auto created = AcquisitionController::create(gateway, source, std::move(options));
    EXPECT_TRUE(is_code(created, bad.code)) << bad.name << ": " << describe(created);
  }
  const auto created = AcquisitionController::create(gateway, source, phase1_options());
  EXPECT_TRUE(created.has_value()) << describe(created);
  // create() starts no thread, so it makes no gateway call and no source call.
  EXPECT_TRUE(gateway.calls().empty());
  EXPECT_EQ(source.subscriptions_opened(), 0U);
}

TEST(ControllerStress, DuplicateAndEmptyStart)
{
  Rig rig;
  const auto empty = rig.controller->start(AcquisitionController::WorkerInit{});
  EXPECT_TRUE(is_code(empty, AcquisitionCode::kInvalidArgument)) << describe(empty);
  EXPECT_EQ(rig.status().state, StreamState::kIdle);

  // The refused start made no worker, so the controller still starts.
  ASSERT_TRUE(rig.start());
  std::atomic<bool> second_ran{false};
  const auto second = rig.controller->start([&second_ran] {
    second_ran.store(true);
    return Expected<void>{};
  });
  EXPECT_TRUE(is_code(second, AcquisitionCode::kInvalidArgument)) << describe(second);
  EXPECT_FALSE(second_ran.load());

  const auto feed = rig.open();
  EXPECT_TRUE(feed.has_value()) << describe(feed);
}

TEST(ControllerStress, EmptyFeedAndBadOptions)
{
  Rig rig;
  ASSERT_TRUE(rig.start());
  auto opened = rig.open();
  ASSERT_TRUE(opened.has_value()) << describe(opened);

  // A moved-from Feed is empty: its pulls fail, its stats are zeros, and its close does
  // not release the lease that moved away.
  Feed live{std::move(*opened)};
  Feed& empty = *opened;
  EXPECT_TRUE(is_code(empty.take(0ms), AcquisitionCode::kFeedClosed));
  EXPECT_TRUE(is_code(empty.try_take(), AcquisitionCode::kFeedClosed));
  EXPECT_EQ(empty.stats().frames_delivered, 0U);
  empty.close();
  EXPECT_TRUE(is_code(rig.open(), AcquisitionCode::kRequestBusy));

  // A self-move changes nothing, so the lease stays live.
  move_assign(live, live);
  rig.source.inject(kFrameWidth, kFrameHeight);
  const auto taken = live.take(1000ms);
  ASSERT_TRUE(taken.has_value()) << describe(taken);
  EXPECT_TRUE(taken->has_value());
  EXPECT_TRUE(is_code(rig.open(), AcquisitionCode::kRequestBusy));
  EXPECT_EQ(rig.status().leases, 1U);

  live.close();
  ASSERT_TRUE(wait_for([&rig] { return rig.status().leases == 0U; }));
  const std::size_t opened_before = rig.source.subscriptions_opened();

  // An expired deadline makes no subscribe and no gateway call.
  EXPECT_TRUE(is_code(rig.open(FeedOptions{.deadline = 0ms}), AcquisitionCode::kDeadlinePassed));
  EXPECT_TRUE(is_code(rig.open(FeedOptions{.deadline = -5ms}), AcquisitionCode::kDeadlinePassed));
  // The data plane refuses a capacity outside 1 to 4.
  EXPECT_TRUE(is_code(rig.open(FeedOptions{.capacity = 0}), AcquisitionCode::kInvalidArgument));
  EXPECT_TRUE(is_code(rig.open(FeedOptions{.capacity = 5}), AcquisitionCode::kInvalidArgument));
  // The worker is serial, so it finished the expired requests before the refused ones.
  EXPECT_EQ(rig.source.subscriptions_opened(), opened_before);
  EXPECT_EQ(count_entry(rig.gateway_calls(), "stream_start"), 1U);
}

// --- Driver error -3 --------------------------------------------------------------------

void run_minus3_at_stream_start()
{
  Rig rig;
  rig.gateway.script(GatewayMethod::kStreamStart,
                     {ScriptedResult::fail(fake_driver_error(fakes::kVmbErrorNotFound))});
  ASSERT_TRUE(rig.start());

  const auto failed = rig.open();

  EXPECT_TRUE(is_driver(failed, fakes::kVmbErrorNotFound)) << describe(failed);
  // The camera is not reachable, so no stop runs, and the last release enters kIdle.
  ASSERT_TRUE(wait_for([&rig] {
    const ControllerStatus status = rig.status();
    return status.leases == 0U && status.state == StreamState::kIdle;
  }));
  ControllerStatus status = rig.status();
  EXPECT_TRUE(is_error(status.last_error, ErrorDomain::kDriver, fakes::kVmbErrorNotFound));
  EXPECT_FALSE(status.last_reconciliation.has_value());

  const auto retry = rig.open();
  ASSERT_TRUE(retry.has_value()) << describe(retry);
  const auto calls = rig.gateway_calls();
  EXPECT_EQ(count_entry(calls, "stream_stop"), 0U);
  EXPECT_EQ(count_entry(calls, "stream_start"), 2U);
  status = rig.status();
  EXPECT_EQ(status.state, StreamState::kStreaming);
  EXPECT_EQ(status.leases, 1U);
}

void run_minus3_at_last_release()
{
  Rig rig;
  ASSERT_TRUE(rig.start());
  auto feed = rig.open();
  ASSERT_TRUE(feed.has_value()) << describe(feed);
  rig.gateway.script(GatewayMethod::kStreamStop,
                     {ScriptedResult::fail(fake_driver_error(fakes::kVmbErrorNotFound))});

  feed->close();

  ASSERT_TRUE(wait_for([&rig] {
    const ControllerStatus status = rig.status();
    return status.leases == 0U && status.state == StreamState::kIdle &&
           count_entry(rig.gateway_calls(), "stream_stop") == 1U;
  }));
  // The worker is serial, so a new feed runs after each step of the recovery. A
  // reconciliation stop would show before the new stream_start.
  const auto retry = rig.open();
  ASSERT_TRUE(retry.has_value()) << describe(retry);
  EXPECT_EQ(count_entry(rig.gateway_calls(), "stream_stop"), 1U);
  const ControllerStatus status = rig.status();
  EXPECT_TRUE(is_error(status.last_error, ErrorDomain::kDriver, fakes::kVmbErrorNotFound));
  EXPECT_FALSE(status.last_reconciliation.has_value());
}

void run_minus3_at_shutdown()
{
  Rig rig;
  ASSERT_TRUE(rig.start());
  auto feed = rig.open();
  ASSERT_TRUE(feed.has_value()) << describe(feed);
  rig.gateway.script(GatewayMethod::kStreamStop,
                     {ScriptedResult::fail(fake_driver_error(fakes::kVmbErrorNotFound))});

  rig.controller->shutdown();

  EXPECT_EQ(count_entry(rig.gateway_calls(), "stream_stop"), 1U);
  const ControllerStatus status = rig.status();
  EXPECT_EQ(status.state, StreamState::kShutDown);
  EXPECT_TRUE(is_error(status.last_error, ErrorDomain::kDriver, fakes::kVmbErrorNotFound));
  EXPECT_FALSE(status.last_reconciliation.has_value());
}

TEST(ControllerStress, DriverNotFound)
{
  {
    SCOPED_TRACE("-3 at stream_start");
    ASSERT_NO_FATAL_FAILURE(run_minus3_at_stream_start());
  }
  {
    SCOPED_TRACE("-3 at the last-release stream_stop");
    ASSERT_NO_FATAL_FAILURE(run_minus3_at_last_release());
  }
  SCOPED_TRACE("-3 at the shutdown stream_stop");
  ASSERT_NO_FATAL_FAILURE(run_minus3_at_shutdown());
}

// --- Regressions: lifecycle and leases ----------------------------------------------------

// Each run makes one race window. A sanitizer build needs many runs to hit it.
constexpr int kCreatedShutdownRuns = 5000;

// Thread A shuts down a controller that never started. This thread sees kShutDown, so its
// own shutdown() in the destructor returns at once, and the controller goes away while A
// may still be inside shutdown(). A must not touch the controller after it publishes
// kShutDown.
TEST(ControllerStress, CreatedConcurrentShutdown)
{
  for (int run = 0; run < kCreatedShutdownRuns; ++run) {
    Rig rig;
    ASSERT_NE(rig.controller, nullptr);
    AcquisitionController* const controller = rig.controller.get();
    std::jthread other{[controller] { controller->shutdown(); }};
    while (controller->status().state != StreamState::kShutDown) {
      std::atomic_signal_fence(std::memory_order_seq_cst);
    }
    rig.controller.reset();
  }
}

constexpr int kCloseOpenRuns = 4000;

// Feed::close() on one thread races a feed_open() on another. The new request must not
// attach to a stream whose last lease is gone, so it is either busy or makes a new start,
// and status() never shows two leases.
TEST(ControllerStress, CloseVsOpenRace)
{
  int two_leases = 0;
  int attached = 0;
  int busy = 0;
  for (int run = 0; run < kCloseOpenRuns; ++run) {
    Rig rig;
    ASSERT_TRUE(rig.start());
    auto first = rig.open();
    ASSERT_TRUE(first.has_value()) << describe(first);

    std::atomic<bool> go{false};
    std::atomic<bool> done{false};
    std::atomic<std::uint32_t> most_leases{0};
    std::jthread watcher{[&] {
      while (!done.load()) {
        const std::uint32_t leases = rig.status().leases;
        if (leases > most_leases.load()) {
          most_leases.store(leases);
        }
      }
    }};
    std::jthread closer{[&] {
      while (!go.load()) {
        std::atomic_signal_fence(std::memory_order_seq_cst);
      }
      spin((run % 200) * 20);
      first->close();
    }};
    go.store(true);
    const auto second = rig.open();
    closer.join();
    done.store(true);
    watcher.join();

    EXPECT_LE(most_leases.load(), 1U) << "run " << run;
    two_leases += most_leases.load() > 1U ? 1 : 0;
    if (!second.has_value()) {
      EXPECT_TRUE(is_code(second, AcquisitionCode::kRequestBusy)) << describe(second);
      ++busy;
      continue;
    }
    // A new start sequence ends with a second stream_start.
    attached += count_entry(rig.gateway_calls(), "stream_start") == 1U ? 1 : 0;
  }
  EXPECT_EQ(two_leases, 0) << "status() showed two leases in " << two_leases << " of "
                           << kCloseOpenRuns << " runs";
  EXPECT_EQ(attached, 0) << "a new feed attached to a stream whose last lease was gone in "
                         << attached << " of " << kCloseOpenRuns << " runs";
  RecordProperty("busy", busy);
}

// --- Regressions: check point, corrective writes, and error texts --------------------------

[[nodiscard]] std::string_view check_name(detail::CheckPoint point)
{
  switch (point) {
    case detail::CheckPoint::kContinue:
      return "kContinue";
    case detail::CheckPoint::kExpired:
      return "kExpired";
    case detail::CheckPoint::kShutdown:
      return "kShutdown";
  }
  return "unknown";
}

TEST(ControllerStress, RecoveryChecksShutdown)
{
  // A recovery start sequence has no request and no deadline. A shutdown still stops it
  // before its next gateway call, so shutdown stays bounded.
  EXPECT_EQ(check_name(detail::check_point(nullptr, true)), "kShutdown");
  EXPECT_EQ(check_name(detail::check_point(nullptr, false)), "kContinue");

  const auto now = std::chrono::steady_clock::now();
  detail::RequestState pending{detail::LeaseKind::kFeed, 1, now + std::chrono::hours{1}};
  EXPECT_EQ(check_name(detail::check_point(&pending, true)), "kShutdown");
  EXPECT_EQ(check_name(detail::check_point(&pending, false)), "kContinue");

  // A passed deadline abandons a pending request, so its caller wakes with kDeadlinePassed.
  detail::RequestState expired{detail::LeaseKind::kFeed, 1, now};
  EXPECT_EQ(check_name(detail::check_point(&expired, false)), "kExpired");
  {
    const std::lock_guard lock{expired.mutex};
    EXPECT_EQ(expired.outcome, detail::RequestOutcome::kAbandoned);
  }
  EXPECT_EQ(check_name(detail::check_point(&expired, false)), "kExpired");
}

// The readback selector write did not apply, so TriggerMode reads the AcquisitionStart entry.
// The corrective selector write then fails with a driver error: the camera refused the
// change, and a mode write would change the AcquisitionStart entry.
TEST(ControllerStress, TriggerSelectorDriverRefusalSkipsMode)
{
  Rig rig;
  rig.gateway.script(GatewayMethod::kFeatureEnumSet,
                     "TriggerSelector",
                     {ScriptedResult::ignore(),
                      ScriptedResult::fail(fake_driver_error(fakes::kVmbErrorInvalidAccess))});
  ASSERT_TRUE(rig.start());

  const auto feed = rig.open();

  // The second readback writes the selector again and reads the FrameStart entry.
  ASSERT_TRUE(feed.has_value()) << describe(feed);
  EXPECT_EQ(rig.gateway.trigger_mode("AcquisitionStart"), std::optional<std::string>{"On"});
  EXPECT_EQ(count_entry(rig.gateway_calls(), "enum_set TriggerMode Off"), 0U);
  const ControllerStatus status = rig.status();
  EXPECT_TRUE(is_error(status.last_error, ErrorDomain::kDriver, fakes::kVmbErrorInvalidAccess));
  EXPECT_EQ(status.state, StreamState::kStreaming);
}

// A selector write that times out can still apply, so the mode write runs, and the second
// readback decides.
TEST(ControllerStress, TriggerSelectorTimeoutContinues)
{
  Rig rig;
  rig.gateway.set_trigger_mode("FrameStart", "On");
  ScriptedResult applied;
  applied.apply = true;
  rig.gateway.script(GatewayMethod::kFeatureEnumSet,
                     "TriggerSelector",
                     {applied, ScriptedResult::fail_applied(fake_gateway_timeout())});
  ASSERT_TRUE(rig.start());

  const auto feed = rig.open();

  ASSERT_TRUE(feed.has_value()) << describe(feed);
  const auto calls = rig.gateway_calls();
  const auto write = std::ranges::find(calls, "enum_set TriggerMode Off");
  ASSERT_NE(write, calls.end());
  ASSERT_NE(write, calls.begin());
  EXPECT_EQ(*(write - 1), "enum_set TriggerSelector FrameStart");
  EXPECT_EQ(rig.gateway.trigger_mode("FrameStart"), std::optional<std::string>{"Off"});
  const ControllerStatus status = rig.status();
  EXPECT_TRUE(is_error(status.last_error, ErrorDomain::kGateway, fakes::kGatewayResponseTimeout));
  EXPECT_EQ(status.state, StreamState::kStreaming);
}

TEST(ControllerStress, GetImageBusyMessage)
{
  const Error feed = detail::busy_error(detail::LeaseKind::kFeed);
  const Error get_image = detail::busy_error(detail::LeaseKind::kGetImage);
  EXPECT_TRUE(is_acquisition(feed, AcquisitionCode::kRequestBusy));
  EXPECT_TRUE(is_acquisition(get_image, AcquisitionCode::kRequestBusy));
  EXPECT_NE(feed.text().find("feed"), std::string::npos) << feed.text();
  EXPECT_NE(get_image.text().find("get image"), std::string::npos) << get_image.text();
  EXPECT_EQ(get_image.text().find("feed"), std::string::npos) << get_image.text();

  // The controller refuses a second feed with the same text.
  Rig rig;
  ASSERT_TRUE(rig.start());
  const auto first = rig.open();
  ASSERT_TRUE(first.has_value()) << describe(first);
  const auto second = rig.open();
  ASSERT_TRUE(is_code(second, AcquisitionCode::kRequestBusy)) << describe(second);
  EXPECT_EQ(second.error().text(), feed.text());
}

// The failed start and each later refusal in kWedged give one text with both errors.
TEST(ControllerStress, WedgeMessageNamesBothErrors)
{
  const Error first = fake_gateway_timeout();
  const Error stop = fake_driver_error(fakes::kVmbErrorInvalidCall);
  const Error wedged = acquisition_support::stream_wedged_error(first, stop);
  EXPECT_TRUE(is_acquisition(wedged, AcquisitionCode::kStreamWedged));
  for (const std::string& part : {acquisition_support::describe_error(first),
                                  acquisition_support::describe_error(stop),
                                  std::string{"restart the driver process"}}) {
    EXPECT_NE(wedged.text().find(part), std::string::npos) << wedged.text();
  }
  const Error unknown = acquisition_support::stream_wedged_error(std::nullopt, std::nullopt);
  EXPECT_NE(unknown.text().find("an unknown error"), std::string::npos) << unknown.text();

  Rig rig;
  rig.gateway.script(GatewayMethod::kStreamStart, {ScriptedResult::fail(first)});
  rig.gateway.script(GatewayMethod::kStreamStop, {ScriptedResult::fail(stop)});
  ASSERT_TRUE(rig.start());
  const auto failed = rig.open();
  ASSERT_TRUE(is_code(failed, AcquisitionCode::kStreamWedged)) << describe(failed);
  EXPECT_EQ(failed.error().text(), wedged.text());
  const auto refused = rig.open();
  ASSERT_TRUE(is_code(refused, AcquisitionCode::kStreamWedged)) << describe(refused);
  EXPECT_EQ(refused.error().text(), wedged.text());
}

// --- Regressions: shutdown step 4 in kWedged ------------------------------------------------

// stream_start timed out but started the stream, and the reconciliation stop timed out, so
// the controller is in kWedged while the stream runs. Shutdown still stops it, once.
TEST(ControllerStress, ShutdownFalseWedgeStopsStream)
{
  Rig rig;
  rig.gateway.script(GatewayMethod::kStreamStart, {ScriptedResult::fail_applied(fake_gateway_timeout())});
  rig.gateway.script(GatewayMethod::kStreamStop, {ScriptedResult::fail(fake_gateway_timeout())});
  ASSERT_TRUE(rig.start());
  const auto feed = rig.open();
  ASSERT_TRUE(is_code(feed, AcquisitionCode::kStreamWedged)) << describe(feed);
  ASSERT_EQ(rig.status().state, StreamState::kWedged);
  ASSERT_EQ(rig.gateway.stream_state(), FakeStreamState::kActive);

  rig.controller->shutdown();

  EXPECT_EQ(rig.gateway.stream_state(), FakeStreamState::kStopped);
  // The reconciliation stop and one shutdown stop.
  EXPECT_EQ(count_entry(rig.gateway_calls(), "stream_stop"), 2U);
  const ControllerStatus status = rig.status();
  EXPECT_TRUE(is_error(status.last_error, ErrorDomain::kGateway, fakes::kGatewayResponseTimeout));
  EXPECT_FALSE(status.last_reconciliation.has_value());
}

// shutdown() comes while the reconciliation stop of a failed start is in flight. That stop
// fails, so the controller enters kWedged, and shutdown step 4 makes one more stop at most.
TEST(ControllerStress, ShutdownDuringReconciliation)
{
  Rig rig;
  rig.gateway.script(GatewayMethod::kStreamStart,
                     {ScriptedResult::fail(fake_driver_error(fakes::kVmbErrorInternalFault))});
  rig.gateway.script(GatewayMethod::kStreamStop,
                     {ScriptedResult::fail(fake_gateway_timeout()),
                      ScriptedResult::fail(fake_gateway_timeout()),
                      ScriptedResult::fail(fake_gateway_timeout())});
  rig.gateway.delay(GatewayMethod::kStreamStop, kBlockedCall);
  ASSERT_TRUE(rig.start());
  std::optional<Expected<Feed>> result;
  LimitedThread opener{[&] { result.emplace(rig.open()); }};
  ASSERT_TRUE(rig.gateway.wait_for_call("stream_stop", kWaitLimit));

  LimitedThread stopper{[&] { rig.controller->shutdown(); }};
  stopper.join_within(kWaitLimit, "shutdown");
  opener.join_within(kWaitLimit, "feed_open");

  EXPECT_TRUE(is_code(result, AcquisitionCode::kFeedClosed));
  EXPECT_LE(count_entry(rig.gateway_calls(), "stream_stop"), 2U);
  const ControllerStatus status = rig.status();
  EXPECT_TRUE(is_error(status.last_error, ErrorDomain::kDriver, fakes::kVmbErrorInternalFault));
  EXPECT_TRUE(is_error(status.last_reconciliation, ErrorDomain::kGateway, fakes::kGatewayResponseTimeout));
}

// The driver stays in kStarting after a failed start, so each stop returns -15. Shutdown
// makes one stop, records -15 as the reconciliation error, and keeps the start error.
TEST(ControllerStress, ShutdownTrueWedgeKeepsLastError)
{
  Rig rig;
  rig.gateway.on_stream_start([&rig] { rig.gateway.set_stream_state(FakeStreamState::kStarting); });
  rig.gateway.script(GatewayMethod::kStreamStart, {ScriptedResult::fail(fake_gateway_timeout())});
  ASSERT_TRUE(rig.start());
  const auto feed = rig.open();
  ASSERT_TRUE(is_code(feed, AcquisitionCode::kStreamWedged)) << describe(feed);
  ASSERT_EQ(rig.status().state, StreamState::kWedged);

  rig.controller->shutdown();

  // The reconciliation stop and one shutdown stop.
  EXPECT_EQ(count_entry(rig.gateway_calls(), "stream_stop"), 2U);
  const ControllerStatus status = rig.status();
  EXPECT_EQ(status.state, StreamState::kShutDown);
  EXPECT_TRUE(is_error(status.last_error, ErrorDomain::kGateway, fakes::kGatewayResponseTimeout));
  EXPECT_TRUE(is_error(status.last_reconciliation, ErrorDomain::kDriver, fakes::kVmbErrorInvalidCall));
}

// --- Regressions: non-speculative lease ownership ------------------------------------------

// Long enough that a status watcher sees a lease published before the start sequence.
constexpr std::chrono::milliseconds kSlowRead{20};

struct ColdFailure {
  std::string_view name;
  // Makes the first cold start fail. Runs before start.
  std::function<void(Rig&)> arm;
  std::function<bool(const Expected<Feed>&)> failed_as_expected;
  // Lets the retry succeed.
  std::function<void(Rig&)> heal;
  std::size_t starts_after_retry;
};

// A cold start that fails before or at stream_start leaves no lease and makes no stop. A
// controller that stops a stream it never started would wedge here, because each stop
// times out.
void run_cold_start_failure(const ColdFailure& failure)
{
  Rig rig;
  failure.arm(rig);
  rig.gateway.script(GatewayMethod::kStreamStop,
                     {ScriptedResult::fail(fake_gateway_timeout()),
                      ScriptedResult::fail(fake_gateway_timeout())});
  ASSERT_TRUE(rig.start());

  std::atomic<bool> done{false};
  std::atomic<int> lease_seen{0};
  std::atomic<int> outage_seen{0};
  std::atomic<int> wedge_seen{0};
  std::jthread watcher{[&] {
    while (!done.load()) {
      const ControllerStatus status = rig.status();
      lease_seen += status.leases > 0U ? 1 : 0;
      outage_seen += status.state == StreamState::kOutage ? 1 : 0;
      wedge_seen += status.state == StreamState::kWedged ? 1 : 0;
    }
  }};
  const auto failed = rig.open();
  done.store(true);
  watcher.join();

  EXPECT_TRUE(failure.failed_as_expected(failed)) << describe(failed);
  EXPECT_EQ(lease_seen.load(), 0) << "status() showed a lease of the failed request";
  EXPECT_EQ(outage_seen.load(), 0) << "status() showed kOutage";
  EXPECT_EQ(wedge_seen.load(), 0) << "status() showed kWedged";
  ControllerStatus status = rig.status();
  EXPECT_EQ(status.state, StreamState::kIdle);
  EXPECT_EQ(status.leases, 0U);

  // The worker is serial, so the retry runs after each step of the failed request.
  failure.heal(rig);
  const auto retry = rig.open();
  EXPECT_TRUE(retry.has_value()) << describe(retry);
  const auto calls = rig.gateway_calls();
  EXPECT_EQ(count_entry(calls, "stream_stop"), 0U);
  EXPECT_EQ(count_entry(calls, "stream_start"), failure.starts_after_retry);
  status = rig.status();
  EXPECT_EQ(status.state, StreamState::kStreaming);
  EXPECT_EQ(status.leases, 1U);
}

TEST(ControllerStress, ColdStartFailureMatrix)
{
  const auto slow_failing_read = [](Error error) {
    return [error](Rig& rig) {
      rig.gateway.delay(GatewayMethod::kFeatureEnumGet, "PixelFormat", kSlowRead);
      rig.gateway.script(GatewayMethod::kFeatureEnumGet, "PixelFormat", {ScriptedResult::fail(error)});
    };
  };
  const auto nothing = [](Rig&) {};
  const std::vector<ColdFailure> failures{
      {.name = "a readback timeout",
       .arm = slow_failing_read(fake_gateway_timeout()),
       .failed_as_expected =
           [](const Expected<Feed>& result) {
             return !result.has_value() && result.error().domain() == ErrorDomain::kGateway &&
                    result.error().code() == fakes::kGatewayResponseTimeout;
           },
       .heal = nothing,
       .starts_after_retry = 1},
      {.name = "a readback -3",
       .arm = slow_failing_read(fake_driver_error(fakes::kVmbErrorNotFound)),
       .failed_as_expected =
           [](const Expected<Feed>& result) { return is_driver(result, fakes::kVmbErrorNotFound); },
       .heal = nothing,
       .starts_after_retry = 1},
      {.name = "a match timeout",
       .arm = [](Rig& rig) { rig.source.set_matched_publishers(0); },
       .failed_as_expected =
           [](const Expected<Feed>& result) {
             return is_code(result, AcquisitionCode::kSubscriptionNotMatched);
           },
       .heal = [](Rig& rig) { rig.source.set_matched_publishers(1); },
       .starts_after_retry = 1},
      {.name = "a stream_start -3",
       .arm =
           [](Rig& rig) {
             rig.gateway.delay(GatewayMethod::kFeatureEnumGet, "PixelFormat", kSlowRead);
             rig.gateway.script(GatewayMethod::kStreamStart,
                                {ScriptedResult::fail(fake_driver_error(fakes::kVmbErrorNotFound))});
           },
       .failed_as_expected =
           [](const Expected<Feed>& result) { return is_driver(result, fakes::kVmbErrorNotFound); },
       .heal = nothing,
       .starts_after_retry = 2},
  };
  for (const ColdFailure& failure : failures) {
    SCOPED_TRACE(failure.name);
    ASSERT_NO_FATAL_FAILURE(run_cold_start_failure(failure));
  }
}

// --- Fixed-seed chaos --------------------------------------------------------------------

constexpr std::uint32_t kChaosSeed = 20261207;
constexpr int kChaosRounds = 8;
// Wall time of the churn in one round. No check reads a time.
constexpr std::chrono::milliseconds kChaosChurn{150};

// One controller and the shared flags of the threads that churn it.
struct ChaosRound {
  Rig rig;
  std::atomic<bool> stop{false};
  // Set after a shutdown() call returned. A later call must then see a closed controller.
  std::atomic<bool> shut_down{false};
  std::atomic<int> state_after_shutdown{0};
  std::atomic<int> leases_over_one{0};
  std::atomic<int> open_after_shutdown{0};
  std::atomic<int> take_after_shutdown{0};
};

[[nodiscard]] int pick(std::mt19937& random, int low, int high)
{
  return std::uniform_int_distribution<int>{low, high}(random);
}

// Opens feeds with short deadlines and bad capacities, then takes, reads stats, closes,
// moves, and destroys them. Each Feed stays on this thread, so a take never sees
// kWrongThread.
void churn_feeds(ChaosRound& round, std::uint32_t seed)
{
  std::mt19937 random{seed};
  std::array<std::optional<Feed>, 2> feeds;
  while (!round.stop.load()) {
    const bool closed_before = round.shut_down.load();
    std::optional<Feed>& slot = feeds.at(static_cast<std::size_t>(pick(random, 0, 1)));
    switch (pick(random, 0, 7)) {
      case 0:
      case 1: {
        // Mostly a valid capacity. 0 and 5 make the data plane refuse the subscribe.
        const int capacity = pick(random, 0, 15);
        const FeedOptions options{
            .capacity = capacity == 15 ? 5U : static_cast<std::size_t>(capacity == 0 ? 0 : 1 + (capacity % 4)),
            .deadline = std::chrono::milliseconds{pick(random, -1, 200)}};
        auto opened = round.rig.controller->feed_open(options);
        if (closed_before && !is_code(opened, AcquisitionCode::kFeedClosed)) {
          ++round.open_after_shutdown;
        }
        if (opened) {
          // Into a live slot this is a move assignment, which releases the old lease.
          slot = std::move(*opened);
        }
        break;
      }
      case 2:
        if (slot) {
          const auto taken = slot->take(std::chrono::milliseconds{pick(random, 0, 10)});
          if (closed_before && !is_code(taken, AcquisitionCode::kFeedClosed)) {
            ++round.take_after_shutdown;
          }
        }
        break;
      case 3:
        if (slot) {
          static_cast<void>(slot->try_take());
        }
        break;
      case 4:
        if (slot) {
          static_cast<void>(slot->stats());
        }
        break;
      case 5:
        if (slot) {
          slot->close();
        }
        break;
      case 6:
        // The source stays engaged as an empty Feed.
        feeds.at(0) = std::move(feeds.at(1));
        break;
      default:
        slot.reset();
        break;
    }
  }
}

void inject_frames(ChaosRound& round)
{
  while (!round.stop.load()) {
    round.rig.source.inject(kFrameWidth, kFrameHeight);
    std::this_thread::sleep_for(1ms);
  }
}

// Each fault applies to the next matching call only.
void inject_faults(ChaosRound& round, std::uint32_t seed)
{
  std::mt19937 random{seed};
  FakeCameraGateway& gateway = round.rig.gateway;
  while (!round.stop.load()) {
    // Stop faults are rare, because two in a row wedge the controller for the rest of the round.
    switch (pick(random, 0, 15)) {
      case 0:
        gateway.script(GatewayMethod::kStreamStart,
                       {ScriptedResult::fail(fake_driver_error(fakes::kVmbErrorInternalFault))});
        break;
      case 1:
        gateway.script(GatewayMethod::kStreamStart,
                       {ScriptedResult::fail(fake_driver_error(fakes::kVmbErrorNotFound))});
        break;
      case 2:
        gateway.script(GatewayMethod::kStreamStart,
                       {ScriptedResult::fail(fake_driver_error(fakes::kVmbErrorInvalidCall))});
        break;
      case 3:
        gateway.script(GatewayMethod::kStreamStart, {ScriptedResult::fail_applied(fake_gateway_timeout())});
        break;
      case 4:
        gateway.script(GatewayMethod::kStreamStop, {ScriptedResult::fail(fake_gateway_timeout())});
        break;
      case 5:
        gateway.script(GatewayMethod::kStreamStop,
                       {ScriptedResult::fail(fake_driver_error(fakes::kVmbErrorNotFound))});
        break;
      case 6:
        gateway.script(GatewayMethod::kStreamStop,
                       {ScriptedResult::fail(fake_driver_error(fakes::kVmbErrorInternalFault))});
        break;
      case 7:
        gateway.script(GatewayMethod::kFeatureEnumGet, "PixelFormat",
                       {ScriptedResult::fail(fake_gateway_timeout())});
        break;
      case 8:
        gateway.script(GatewayMethod::kFeatureEnumGet, "PixelFormat",
                       {ScriptedResult::fail(fake_driver_error(fakes::kVmbErrorNotFound))});
        break;
      case 9:
      case 10:
        // The next start sequence makes a corrective write.
        gateway.set_float("ExposureTime", 5000.0);
        break;
      case 11:
      case 12:
        gateway.delay(GatewayMethod::kStreamStart, std::chrono::milliseconds{pick(random, 1, 20)});
        break;
      default:
        gateway.delay(GatewayMethod::kFeatureIntGet, "Width", std::chrono::milliseconds{pick(random, 1, 20)});
        break;
    }
    std::this_thread::sleep_for(std::chrono::milliseconds{pick(random, 4, 16)});
  }
}

// kShutDown is final: once a status shows it, each later status shows it too. Phase 1
// allows one feed, so status.leases <= 1 always.
void watch_status(ChaosRound& round)
{
  bool shut_down_seen = false;
  while (!round.stop.load()) {
    const ControllerStatus status = round.rig.status();
    if (shut_down_seen && status.state != StreamState::kShutDown) {
      ++round.state_after_shutdown;
    }
    if (status.leases > 1U) {
      ++round.leases_over_one;
    }
    shut_down_seen = shut_down_seen || status.state == StreamState::kShutDown;
    std::this_thread::yield();
  }
}

void run_chaos_round(int index)
{
  const auto seed = static_cast<std::uint32_t>(kChaosSeed + (static_cast<std::uint32_t>(index) * 16U));
  std::mt19937 random{seed};
  ChaosRound round;
  ASSERT_NE(round.rig.controller, nullptr);
  {
    std::vector<std::jthread> users;
    users.emplace_back([&round, seed] { churn_feeds(round, seed + 1U); });
    users.emplace_back([&round, seed] { churn_feeds(round, seed + 2U); });
    users.emplace_back([&round] { inject_frames(round); });
    users.emplace_back([&round, seed] { inject_faults(round, seed + 3U); });
    users.emplace_back([&round] { watch_status(round); });

    // In half of the rounds, two threads also call shutdown() around start(), so their
    // calls can overlap on a controller that never started.
    std::vector<std::jthread> stoppers;
    const auto stop_after = [&round](std::chrono::milliseconds delay) {
      std::this_thread::sleep_for(delay);
      round.rig.controller->shutdown();
      round.shut_down.store(true);
    };
    if (pick(random, 0, 1) == 1) {
      stoppers.emplace_back(stop_after, std::chrono::milliseconds{pick(random, 0, 15)});
      stoppers.emplace_back(stop_after, std::chrono::milliseconds{pick(random, 0, 15)});
    }
    // Requests made before start wait in the queue.
    std::this_thread::sleep_for(std::chrono::milliseconds{pick(random, 0, 20)});
    const auto started = round.rig.controller->start(bound_init(round.rig.gateway));
    EXPECT_TRUE(started.has_value() || is_code(started, AcquisitionCode::kFeedClosed))
        << describe(started);
    std::this_thread::sleep_for(kChaosChurn);
    // Two more shutdown() calls overlap with the one on this thread.
    stoppers.emplace_back(stop_after, 0ms);
    stoppers.emplace_back(stop_after, 0ms);
    stop_after(0ms);
    for (std::jthread& stopper : stoppers) {
      stopper.join();
    }
    // The users keep calling into the shut-down controller for a short time.
    std::this_thread::sleep_for(20ms);
    round.stop.store(true);
    for (std::jthread& user : users) {
      user.join();
    }
  }
  // Each thread that used the controller has joined, so it can go away after this.
  EXPECT_EQ(round.state_after_shutdown.load(), 0) << "a status left kShutDown";
  EXPECT_EQ(round.leases_over_one.load(), 0) << "a status showed more than one lease";
  EXPECT_EQ(round.open_after_shutdown.load(), 0) << "a feed_open after shutdown did not fail";
  EXPECT_EQ(round.take_after_shutdown.load(), 0) << "a take after shutdown did not fail";
  const ControllerStatus status = round.rig.status();
  EXPECT_EQ(status.state, StreamState::kShutDown);
  EXPECT_EQ(status.leases, 0U);
}

TEST(ControllerStress, RandomizedChaos)
{
  for (int index = 0; index < kChaosRounds; ++index) {
    SCOPED_TRACE(std::format("round {}", index));
    ASSERT_NO_FATAL_FAILURE(run_chaos_round(index));
  }
}

}  // namespace
}  // namespace venimapping::camera
