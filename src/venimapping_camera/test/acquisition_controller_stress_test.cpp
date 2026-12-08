// -----------------------------------------------------------------------------
//  Filename: acquisition_controller_stress_test.cpp
//
//  Purpose:  Tests the controller under concurrent calls, at option and lifecycle
//            edges, and in a fixed-seed chaos run against the fake gateway and source.
//
//  Copyright (C) 2026 Logan Kaising.  All rights reserved.
// -----------------------------------------------------------------------------

#include <random>

#include "acquisition_support/controller_test_access.hpp"
#include "acquisition_support/lease_link.hpp"
#include "acquisition_support/profile_readback.hpp"
#include "controller_test_support.hpp"

namespace venimapping::camera::test_support {
namespace {

using namespace std::chrono_literals;

// Long enough that the test sees the call in flight and calls shutdown() during it.
constexpr std::chrono::milliseconds kBlockedCall{200};

// Vary the delay before the competing calls in each run.
void spin(int iterations)
{
  std::atomic<int> count{0};
  while (count.fetch_add(1, std::memory_order_relaxed) < iterations) {
    std::atomic_signal_fence(std::memory_order_seq_cst);
  }
}

// Through references, so the compiler sees no self-move when both name one Feed.
void move_assign(Feed& target, Feed& source)
{
  target = std::move(source);
}

template <typename Ready>
void spin_until(Ready ready, std::string_view what)
{
  const auto give_up = SteadyClock::now() + kWaitLimit;
  for (std::uint32_t misses = 1; !ready(); ++misses) {
    std::atomic_signal_fence(std::memory_order_seq_cst);
    if (misses % 1024U == 0U && SteadyClock::now() >= give_up) {
      ADD_FAILURE() << what << " did not happen within " << kWaitLimit.count() << " ms";
      std::abort();
    }
  }
}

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

struct SweepPoint {
  std::string_view name;
  std::function<void(Rig&)> arm;
  std::string entry;
};

void expect_stopped_after_shutdown(const Rig& rig)
{
  const ControllerStatus status = rig.status();
  EXPECT_EQ(status.state, StreamState::kShutDown);
  EXPECT_EQ(status.leases, 0U);
  EXPECT_EQ(rig.gateway.stream_state(), FakeStreamState::kStopped);
  EXPECT_TRUE(is_code(rig.open(), AcquisitionCode::kFeedClosed));
}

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
  expect_stopped_after_shutdown(rig);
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

  EXPECT_EQ(count_entry(rig.gateway_calls(), "stream_stop"), 1U);
  expect_stopped_after_shutdown(rig);
  EXPECT_TRUE(is_code(feed->try_take(), AcquisitionCode::kFeedClosed));
}

TEST(ControllerStress, ShutdownSweep)
{
  const std::vector<SweepPoint> points{
      {.name = "the readback",
       .arm =
           [](Rig& rig) {
             rig.gateway.delay(GatewayMethod::kFeatureIntGet, "Width", kBlockedCall);
           },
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

struct BadOptions {
  std::string_view name;
  std::function<void(ControllerOptions&)> change;
  AcquisitionCode code = AcquisitionCode::kInvalidArgument;
};

TEST(ControllerStress, OptionValidation)
{
  constexpr double kNan = std::numeric_limits<double>::quiet_NaN();
  constexpr double kInfinity = std::numeric_limits<double>::infinity();
  const std::vector<BadOptions> cases{
      {.name = "no allowed format",
       .change = [](ControllerOptions& o) { o.profile.allowed_formats.clear(); }},
      {.name = "an allowed format off the driver gate",
       .change = [](ControllerOptions& o) { o.profile.allowed_formats = {"Mono8", "Mono10"}; },
       .code = AcquisitionCode::kFormatNotStreamable},
      {.name = "a pixel format that is not allowed",
       .change = [](ControllerOptions& o) { o.profile.pixel_format = "Mono12"; }},
      {.name = "width 0",
       .change = [](ControllerOptions& o) { o.profile.width = 0; }},
      {.name = "a negative height",
       .change = [](ControllerOptions& o) { o.profile.height = -1; }},
      {.name = "no trigger mode",
       .change = [](ControllerOptions& o) { o.profile.trigger_mode.clear(); }},
      {.name = "frame rate 0",
       .change = [](ControllerOptions& o) { o.profile.frame_rate_hz = 0.0; }},
      {.name = "a frame rate that is not a number",
       .change = [kNan](ControllerOptions& o) { o.profile.frame_rate_hz = kNan; }},
      {.name = "a negative exposure",
       .change = [](ControllerOptions& o) { o.profile.exposure_time_us = -1.0; }},
      {.name = "an infinite exposure",
       .change = [kInfinity](ControllerOptions& o) { o.profile.exposure_time_us = kInfinity; }},
      {.name = "a linger",
       .change = [](ControllerOptions& o) { o.linger = 1ms; }},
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
  EXPECT_TRUE(gateway.calls().empty());
  EXPECT_EQ(source.subscriptions_opened(), 0U);
}

TEST(ControllerStress, DuplicateAndEmptyStart)
{
  Rig rig;
  const auto empty = rig.controller->start(AcquisitionController::WorkerInit{});
  EXPECT_TRUE(is_code(empty, AcquisitionCode::kInvalidArgument)) << describe(empty);
  EXPECT_EQ(rig.status().state, StreamState::kIdle);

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

  Feed live{std::move(*opened)};
  Feed& empty = *opened;
  EXPECT_TRUE(is_code(empty.take(0ms), AcquisitionCode::kFeedClosed));
  EXPECT_TRUE(is_code(empty.try_take(), AcquisitionCode::kFeedClosed));
  EXPECT_EQ(empty.stats().frames_delivered, 0U);
  empty.close();
  EXPECT_TRUE(is_code(rig.open(), AcquisitionCode::kRequestBusy));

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

  EXPECT_TRUE(is_code(rig.open(FeedOptions{.deadline = 0ms}), AcquisitionCode::kDeadlinePassed));
  EXPECT_TRUE(is_code(rig.open(FeedOptions{.deadline = -5ms}), AcquisitionCode::kDeadlinePassed));
  // The data plane refuses a capacity outside 1 to 4.
  EXPECT_TRUE(is_code(rig.open(FeedOptions{.capacity = 0}), AcquisitionCode::kInvalidArgument));
  EXPECT_TRUE(is_code(rig.open(FeedOptions{.capacity = 5}), AcquisitionCode::kInvalidArgument));
  EXPECT_EQ(rig.source.subscriptions_opened(), opened_before);
  EXPECT_EQ(count_entry(rig.gateway_calls(), "stream_start"), 1U);
}

void run_minus3_at_stream_start()
{
  Rig rig;
  rig.gateway.script(GatewayMethod::kStreamStart,
                     {ScriptedResult::fail(fake_driver_error(fakes::kVmbErrorNotFound))});
  ASSERT_TRUE(rig.start());

  const auto failed = rig.open();

  EXPECT_TRUE(is_driver(failed, fakes::kVmbErrorNotFound)) << describe(failed);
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

// Each run makes one race window. A sanitizer build needs many runs to hit it.
constexpr int kCreatedShutdownRuns = 5000;

// After publishing kShutDown, callers can race destruction and must stop using the controller.
TEST(ControllerStress, CreatedConcurrentShutdown)
{
  for (int run = 0; run < kCreatedShutdownRuns; ++run) {
    Rig rig;
    ASSERT_NE(rig.controller, nullptr);
    AcquisitionController* const controller = rig.controller.get();
    const std::jthread other{[controller] { controller->shutdown(); }};
    spin_until([controller] { return controller->status().state == StreamState::kShutDown; },
               "the kShutDown status");
    rig.controller.reset();
  }
}

// ControlBlock::post_request() must notify worker_wake_ inside mutex_ and Impl::open()
// must pin ControlBlock across post_request(), or the destructor frees ControlBlock first.
constexpr int kDestroyDuringPostRuns = 10000;

TEST(ControllerStress, DestroyDuringPost)
{
  for (int run = 0; run < kDestroyDuringPostRuns; ++run) {
    Rig rig;
    ASSERT_NE(rig.controller, nullptr);
    AcquisitionController* const controller = rig.controller.get();
    std::optional<Expected<Feed>> result;
    std::jthread caller{[&] { result.emplace(controller->feed_open(FeedOptions{})); }};
    spin_until(
        [controller] { return detail::ControllerTestAccess::queued_requests(*controller) == 1U; },
        "the queued request");
    rig.controller.reset();
    caller.join();
    ASSERT_TRUE(is_code(result, AcquisitionCode::kFeedClosed)) << "run " << run;
  }
}

constexpr int kCloseOpenRuns = 4000;

// A close racing an open must leave at most one lease.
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
    std::uint32_t most_leases = 0;
    std::jthread watcher{[&](const std::stop_token& stop) {
      while (!stop.stop_requested()) {
        most_leases = std::max(most_leases, rig.status().leases);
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
    watcher.request_stop();
    watcher.join();

    EXPECT_LE(most_leases, 1U) << "run " << run;
    two_leases += most_leases > 1U ? 1 : 0;
    if (!second.has_value()) {
      EXPECT_TRUE(is_code(second, AcquisitionCode::kRequestBusy)) << describe(second);
      ++busy;
      continue;
    }
    attached += count_entry(rig.gateway_calls(), "stream_start") == 1U ? 1 : 0;
  }
  EXPECT_EQ(two_leases, 0) << "status() showed two leases in " << two_leases << " of "
                           << kCloseOpenRuns << " runs";
  EXPECT_EQ(attached, 0) << "a new feed attached to a stream whose last lease was gone in "
                         << attached << " of " << kCloseOpenRuns << " runs";
  RecordProperty("busy", busy);
}

TEST(ControllerStress, RecoveryChecksShutdown)
{
  EXPECT_EQ(detail::check_point(nullptr, true), detail::CheckPoint::kShutdown);
  EXPECT_EQ(detail::check_point(nullptr, false), detail::CheckPoint::kContinue);

  const auto now = std::chrono::steady_clock::now();
  detail::RequestState pending{detail::LeaseKind::kFeed, 1, now + std::chrono::hours{1}};
  EXPECT_EQ(detail::check_point(&pending, true), detail::CheckPoint::kShutdown);
  EXPECT_EQ(detail::check_point(&pending, false), detail::CheckPoint::kContinue);

  detail::RequestState expired{detail::LeaseKind::kFeed, 1, now};
  EXPECT_EQ(detail::check_point(&expired, false), detail::CheckPoint::kExpired);
  {
    const std::lock_guard lock{expired.mutex};
    EXPECT_EQ(expired.outcome, detail::RequestOutcome::kAbandoned);
  }
  EXPECT_EQ(detail::check_point(&expired, false), detail::CheckPoint::kExpired);
}

// A refused selector write leaves TriggerMode targeting AcquisitionStart.
TEST(ControllerStress, TriggerSelectorDriverRefusalSkipsMode)
{
  Rig rig;
  rig.gateway.script(GatewayMethod::kFeatureEnumSet,
                     "TriggerSelector",
                     {ScriptedResult::ignore(),
                      ScriptedResult::fail(fake_driver_error(fakes::kVmbErrorInvalidAccess))});
  ASSERT_TRUE(rig.start());

  const auto feed = rig.open();

  ASSERT_TRUE(feed.has_value()) << describe(feed);
  EXPECT_EQ(rig.gateway.trigger_mode("AcquisitionStart"), std::optional<std::string>{"On"});
  EXPECT_EQ(count_entry(rig.gateway_calls(), "enum_set TriggerMode Off"), 0U);
  const ControllerStatus status = rig.status();
  EXPECT_TRUE(is_error(status.last_error, ErrorDomain::kDriver, fakes::kVmbErrorInvalidAccess));
  EXPECT_EQ(status.state, StreamState::kStreaming);
}

// A timed-out selector write can still reach the camera.
TEST(ControllerStress, TriggerSelectorTimeoutContinues)
{
  Rig rig;
  rig.gateway.set_trigger_mode("FrameStart", "On");
  rig.gateway.script(GatewayMethod::kFeatureEnumSet,
                     "TriggerSelector",
                     {ScriptedResult::ok(), ScriptedResult::fail_applied(fake_gateway_timeout())});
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
  EXPECT_TRUE(feed.text().contains("feed")) << feed.text();
  EXPECT_TRUE(get_image.text().contains("get image")) << get_image.text();
  EXPECT_FALSE(get_image.text().contains("feed")) << get_image.text();

  Rig rig;
  ASSERT_TRUE(rig.start());
  const auto first = rig.open();
  ASSERT_TRUE(first.has_value()) << describe(first);
  const auto second = rig.open();
  ASSERT_TRUE(is_code(second, AcquisitionCode::kRequestBusy)) << describe(second);
  EXPECT_EQ(second.error().text(), feed.text());
}

TEST(ControllerStress, WedgeMessageNamesBothErrors)
{
  const Error first = fake_gateway_timeout();
  const Error stop = fake_driver_error(fakes::kVmbErrorInvalidCall);
  const Error wedged = acquisition_support::stream_wedged_error(first, stop);
  EXPECT_TRUE(is_acquisition(wedged, AcquisitionCode::kStreamWedged));
  for (const std::string& part : {acquisition_support::describe_error(first),
                                  acquisition_support::describe_error(stop),
                                  std::string{"restart the driver process"}}) {
    EXPECT_TRUE(wedged.text().contains(part)) << wedged.text();
  }
  const Error unknown = acquisition_support::stream_wedged_error(std::nullopt, std::nullopt);
  EXPECT_TRUE(unknown.text().contains("an unknown error")) << unknown.text();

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

// An applied timeout can leave a live stream behind kWedged.
TEST(ControllerStress, ShutdownFalseWedgeStopsStream)
{
  Rig rig;
  rig.gateway.script(GatewayMethod::kStreamStart,
                     {ScriptedResult::fail_applied(fake_gateway_timeout())});
  rig.gateway.script(GatewayMethod::kStreamStop, {ScriptedResult::fail(fake_gateway_timeout())});
  ASSERT_TRUE(rig.start());
  const auto feed = rig.open();
  ASSERT_TRUE(is_code(feed, AcquisitionCode::kStreamWedged)) << describe(feed);
  ASSERT_EQ(rig.status().state, StreamState::kWedged);
  ASSERT_EQ(rig.gateway.stream_state(), FakeStreamState::kActive);

  rig.controller->shutdown();

  EXPECT_EQ(rig.gateway.stream_state(), FakeStreamState::kStopped);
  EXPECT_EQ(count_entry(rig.gateway_calls(), "stream_stop"), 2U);
  const ControllerStatus status = rig.status();
  EXPECT_TRUE(is_error(status.last_error, ErrorDomain::kGateway, fakes::kGatewayResponseTimeout));
  EXPECT_FALSE(status.last_reconciliation.has_value());
}

// Request shutdown while the reconciliation stop is in flight.
TEST(ControllerStress, ShutdownDuringReconciliation)
{
  Rig rig;
  rig.gateway.script(GatewayMethod::kStreamStart,
                     {ScriptedResult::fail(fake_driver_error(fakes::kVmbErrorInternalFault))});
  rig.gateway.script(GatewayMethod::kStreamStop,
                     std::vector<ScriptedResult>(3, ScriptedResult::fail(fake_gateway_timeout())));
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
  EXPECT_TRUE(is_error(status.last_reconciliation, ErrorDomain::kGateway,
                       fakes::kGatewayResponseTimeout));
}

// A driver stuck in kStarting refuses each stop with -15.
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

  EXPECT_EQ(count_entry(rig.gateway_calls(), "stream_stop"), 2U);
  const ControllerStatus status = rig.status();
  EXPECT_EQ(status.state, StreamState::kShutDown);
  EXPECT_TRUE(is_error(status.last_error, ErrorDomain::kGateway, fakes::kGatewayResponseTimeout));
  EXPECT_TRUE(is_error(status.last_reconciliation, ErrorDomain::kDriver,
                       fakes::kVmbErrorInvalidCall));
}

// Long enough that a status watcher sees a lease published before the start sequence.
constexpr std::chrono::milliseconds kSlowRead{20};

struct ColdFailure {
  std::string_view name;
  std::function<void(Rig&)> arm;
  std::function<bool(const Expected<Feed>&)> failed_as_expected;
  std::function<void(Rig&)> heal = [](Rig&) {};
  std::size_t starts_after_retry = 1;
};

// A spurious stop consumes the scripted timeout and can wedge the retry.
void run_cold_start_failure(const ColdFailure& failure)
{
  Rig rig;
  failure.arm(rig);
  rig.gateway.script(GatewayMethod::kStreamStop,
                     std::vector<ScriptedResult>(2, ScriptedResult::fail(fake_gateway_timeout())));
  ASSERT_TRUE(rig.start());

  int lease_seen = 0;
  int outage_seen = 0;
  int wedge_seen = 0;
  std::jthread watcher{[&](const std::stop_token& stop) {
    while (!stop.stop_requested()) {
      const ControllerStatus status = rig.status();
      lease_seen += status.leases > 0U ? 1 : 0;
      outage_seen += status.state == StreamState::kOutage ? 1 : 0;
      wedge_seen += status.state == StreamState::kWedged ? 1 : 0;
    }
  }};
  const auto failed = rig.open();
  watcher.request_stop();
  watcher.join();

  EXPECT_TRUE(failure.failed_as_expected(failed)) << describe(failed);
  EXPECT_EQ(lease_seen, 0) << "status() showed a lease of the failed request";
  EXPECT_EQ(outage_seen, 0) << "status() showed kOutage";
  EXPECT_EQ(wedge_seen, 0) << "status() showed kWedged";
  ControllerStatus status = rig.status();
  EXPECT_EQ(status.state, StreamState::kIdle);
  EXPECT_EQ(status.leases, 0U);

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
  const auto slow_failing_read = [](const Error& error) {
    return [error](Rig& rig) {
      rig.gateway.delay(GatewayMethod::kFeatureEnumGet, "PixelFormat", kSlowRead);
      rig.gateway.script(GatewayMethod::kFeatureEnumGet, "PixelFormat",
                         {ScriptedResult::fail(error)});
    };
  };
  const std::vector<ColdFailure> failures{
      {.name = "a readback timeout",
       .arm = slow_failing_read(fake_gateway_timeout()),
       .failed_as_expected =
           [](const Expected<Feed>& result) {
             return !result.has_value() && result.error().domain() == ErrorDomain::kGateway &&
                    result.error().code() == fakes::kGatewayResponseTimeout;
           }},
      {.name = "a readback -3",
       .arm = slow_failing_read(fake_driver_error(fakes::kVmbErrorNotFound)),
       .failed_as_expected =
           [](const Expected<Feed>& result) {
             return is_driver(result, fakes::kVmbErrorNotFound);
           }},
      {.name = "a match timeout",
       .arm = [](Rig& rig) { rig.source.set_matched_publishers(0); },
       .failed_as_expected =
           [](const Expected<Feed>& result) {
             return is_code(result, AcquisitionCode::kSubscriptionNotMatched);
           },
       .heal = [](Rig& rig) { rig.source.set_matched_publishers(1); }},
      {.name = "a stream_start -3",
       .arm =
           [](Rig& rig) {
             rig.gateway.delay(GatewayMethod::kFeatureEnumGet, "PixelFormat", kSlowRead);
             rig.gateway.script(
                 GatewayMethod::kStreamStart,
                 {ScriptedResult::fail(fake_driver_error(fakes::kVmbErrorNotFound))});
           },
       .failed_as_expected =
           [](const Expected<Feed>& result) { return is_driver(result, fakes::kVmbErrorNotFound); },
       .starts_after_retry = 2},
  };
  for (const ColdFailure& failure : failures) {
    SCOPED_TRACE(failure.name);
    ASSERT_NO_FATAL_FAILURE(run_cold_start_failure(failure));
  }
}

constexpr std::uint32_t kChaosSeed = 20261207;
constexpr int kChaosRounds = 8;
// Wall time of the churn in one round. No check reads a time.
constexpr std::chrono::milliseconds kChaosChurn{150};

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

void open_chaos_feed(ChaosRound& round,
                     std::optional<Feed>& slot,
                     std::mt19937& random,
                     bool closed_before)
{
  const int roll = pick(random, 0, 15);
  std::size_t capacity = 0;
  if (roll == 15) {
    capacity = 5U;
  } else if (roll != 0) {
    capacity = static_cast<std::size_t>(1 + (roll % 4));
  }
  const FeedOptions options{
      .capacity = capacity,
      .deadline = std::chrono::milliseconds{pick(random, -1, 200)}};
  auto opened = round.rig.controller->feed_open(options);
  if (closed_before && !is_code(opened, AcquisitionCode::kFeedClosed)) {
    ++round.open_after_shutdown;
  }
  if (opened) {
    slot = std::move(*opened);
  }
}

// Each Feed stays on its consumer thread to preserve its pull binding.
void churn_feeds(ChaosRound& round, std::uint32_t seed)
{
  std::mt19937 random{seed};
  std::array<std::optional<Feed>, 2> feeds;
  while (!round.stop.load()) {
    const bool closed_before = round.shut_down.load();
    std::optional<Feed>& slot = feeds.at(static_cast<std::size_t>(pick(random, 0, 1)));
    const int operation = pick(random, 0, 7);
    switch (operation) {
      case 0:
      case 1:
        open_chaos_feed(round, slot, random, closed_before);
        break;
      case 2:
      case 3:
        if (slot) {
          const auto taken = operation == 2
                                 ? slot->take(std::chrono::milliseconds{pick(random, 0, 10)})
                                 : slot->try_take();
          if (closed_before && !is_code(taken, AcquisitionCode::kFeedClosed)) {
            ++round.take_after_shutdown;
          }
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

void inject_faults(ChaosRound& round, std::uint32_t seed)
{
  constexpr std::array kStartErrors{
      fakes::kVmbErrorInternalFault, fakes::kVmbErrorNotFound, fakes::kVmbErrorInvalidCall};
  std::mt19937 random{seed};
  FakeCameraGateway& gateway = round.rig.gateway;
  while (!round.stop.load()) {
    // Stop faults are rare, because two in a row wedge the controller for the rest of the round.
    const int fault = pick(random, 0, 15);
    switch (fault) {
      case 0:
      case 1:
      case 2:
        gateway.script(GatewayMethod::kStreamStart,
                       {ScriptedResult::fail(fake_driver_error(
                           kStartErrors.at(static_cast<std::size_t>(fault))))});
        break;
      case 3:
        gateway.script(GatewayMethod::kStreamStart,
                       {ScriptedResult::fail_applied(fake_gateway_timeout())});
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
        gateway.set_float("ExposureTime", 5000.0);
        break;
      case 11:
      case 12:
        gateway.delay(GatewayMethod::kStreamStart, std::chrono::milliseconds{pick(random, 1, 20)});
        break;
      default:
        gateway.delay(GatewayMethod::kFeatureIntGet, "Width",
                      std::chrono::milliseconds{pick(random, 1, 20)});
        break;
    }
    std::this_thread::sleep_for(std::chrono::milliseconds{pick(random, 4, 16)});
  }
}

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
  const std::uint32_t seed = kChaosSeed + (static_cast<std::uint32_t>(index) * 16U);
  std::mt19937 random{seed};
  ChaosRound round;
  ASSERT_NE(round.rig.controller, nullptr);
  {
    std::vector<std::jthread> users;
    const std::unique_ptr<std::atomic<bool>, void (*)(std::atomic<bool>*)> stop_users{
        &round.stop, [](std::atomic<bool>* stop) { stop->store(true); }};
    users.emplace_back([&round, seed] { churn_feeds(round, seed + 1U); });
    users.emplace_back([&round, seed] { churn_feeds(round, seed + 2U); });
    users.emplace_back([&round] { inject_frames(round); });
    users.emplace_back([&round, seed] { inject_faults(round, seed + 3U); });
    users.emplace_back([&round] { watch_status(round); });

    // Randomly race two shutdown callers against start.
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
    std::this_thread::sleep_for(std::chrono::milliseconds{pick(random, 0, 20)});
    const auto started = round.rig.controller->start(bound_init(round.rig.gateway));
    EXPECT_TRUE(started.has_value() || is_code(started, AcquisitionCode::kFeedClosed))
        << describe(started);
    std::this_thread::sleep_for(kChaosChurn);
    stoppers.emplace_back(stop_after, 0ms);
    stoppers.emplace_back(stop_after, 0ms);
    stop_after(0ms);
    for (std::jthread& stopper : stoppers) {
      stopper.join();
    }
    // The users keep calling into the shut-down controller for a short time.
    std::this_thread::sleep_for(20ms);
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
}  // namespace venimapping::camera::test_support
