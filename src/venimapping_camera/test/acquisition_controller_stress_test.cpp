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
      {.name = "a negative linger",
       .change = [](ControllerOptions& o) { o.linger = -1ms; }},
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
  // The worker clamps the linger deadline, so even the largest linger is valid.
  for (const std::chrono::milliseconds linger : {1ms, 500ms, std::chrono::milliseconds::max()}) {
    const auto lingering =
        AcquisitionController::create(gateway, source, options_with_linger(linger));
    EXPECT_TRUE(lingering.has_value()) << linger.count() << " ms: " << describe(lingering);
  }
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
  // The data plane refuses a capacity outside 1 to 4. The serial worker answers this
  // refusal after the stop of the last release, so the log is complete here.
  EXPECT_TRUE(is_code(rig.open(FeedOptions{.capacity = 0}), AcquisitionCode::kInvalidArgument));
  const auto log_before = rig.gateway.calls();
  const std::size_t opened_before = rig.source.subscriptions_opened();

  EXPECT_TRUE(is_code(rig.open(FeedOptions{.deadline = 0ms}), AcquisitionCode::kDeadlinePassed));
  EXPECT_TRUE(is_code(rig.open(FeedOptions{.deadline = -5ms}), AcquisitionCode::kDeadlinePassed));
  for (const std::chrono::milliseconds deadline : {0ms, -5ms}) {
    const auto image = rig.get_image(GetImageOptions{.deadline = deadline});
    EXPECT_TRUE(is_code(image, AcquisitionCode::kDeadlinePassed))
        << deadline.count() << " ms: " << describe(image);
  }
  EXPECT_TRUE(is_code(rig.open(FeedOptions{.capacity = 5}), AcquisitionCode::kInvalidArgument));
  // The serial worker took the expired requests before it answered this refusal. Only the
  // refused subscribe follows the earlier log.
  auto expected_log = log_before;
  expected_log.emplace_back("source subscribe 5");
  EXPECT_EQ(rig.gateway.calls(), expected_log) << "an expired request caused a call";
  EXPECT_EQ(rig.source.subscriptions_opened(), opened_before);
  EXPECT_EQ(count_entry(rig.gateway_calls(), "stream_start"), 1U);

  rig.controller->shutdown();
  for (const std::chrono::milliseconds deadline : {GetImageOptions{}.deadline, 0ms, -5ms}) {
    const auto image = rig.get_image(GetImageOptions{.deadline = deadline});
    EXPECT_TRUE(is_code(image, AcquisitionCode::kFeedClosed))
        << deadline.count() << " ms after shutdown: " << describe(image);
  }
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
  // The serial worker finishes recovery before the retry, exposing any extra stop.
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
      spin_until([&go] { return go.load(); }, "the close-vs-open start signal");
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
// A round takes about 250 ms, and a quiet round about 1 s more. The limit allows a slow
// sanitizer build.
constexpr std::chrono::milliseconds kChaosRoundLimit{20000};
// Enough attempts to use up the faults that stay queued after the fault thread stops.
constexpr int kQuietOpenAttempts = 40;
// The silence threshold, the start, and one poll period, with room for a sanitizer build.
constexpr std::chrono::milliseconds kQuietCallLimit{3000};
// Shorter than a round, so each lingering round sees linger expiry and attach in the linger.
constexpr std::chrono::milliseconds kChaosLinger{30};

struct ChaosRound {
  explicit ChaosRound(ControllerOptions options) : rig{std::move(options)} {}

  Rig rig;
  // Set after a shutdown() call returned. A later call must then see a closed controller.
  std::atomic<bool> shut_down{false};
  std::atomic<int> state_after_shutdown{0};
  // One feed and one get image can each hold a lease.
  std::atomic<int> leases_over_two{0};
  // Live feed slots across both churn threads. A slot leaves the count before its close, so
  // the count never runs ahead of the leases that the controller holds.
  std::atomic<int> live_feeds{0};
  std::atomic<int> feeds_over_one{0};
  std::atomic<int> open_after_shutdown{0};
  std::atomic<int> take_after_shutdown{0};
  std::atomic<int> image_after_shutdown{0};
  // A get image lease ends before its call returns, and the worker reads the next R after
  // that release. So two results with one receive_seq show two get image leases at once.
  std::mutex image_mutex;
  std::vector<std::uint64_t> image_seqs;
  std::atomic<int> images_over_one{0};
};

struct FeedSlot {
  std::optional<Feed> feed;
  bool live = false;
};

[[nodiscard]] int pick(std::mt19937& random, int low, int high)
{
  return std::uniform_int_distribution<int>{low, high}(random);
}

// Call before the slot closes its Feed, so a new grant cannot be counted first.
void leave_live_count(ChaosRound& round, FeedSlot& slot)
{
  if (std::exchange(slot.live, false)) {
    --round.live_feeds;
  }
}

void open_chaos_feed(ChaosRound& round,
                     FeedSlot& slot,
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
    if (round.live_feeds.fetch_add(1) + 1 > 1) {
      ++round.feeds_over_one;
    }
    leave_live_count(round, slot);
    slot.feed = std::move(*opened);
    slot.live = true;
  }
}

void chaos_get_image(ChaosRound& round, std::mt19937& random, bool closed_before)
{
  const GetImageOptions options{.deadline = std::chrono::milliseconds{pick(random, -1, 60)}};
  const auto image = round.rig.controller->get_image(options);
  if (closed_before && !is_code(image, AcquisitionCode::kFeedClosed)) {
    ++round.image_after_shutdown;
  }
  if (image) {
    const std::uint64_t seq = image->receive_seq();
    const std::lock_guard lock{round.image_mutex};
    if (std::ranges::find(round.image_seqs, seq) != round.image_seqs.end()) {
      ++round.images_over_one;
    }
    round.image_seqs.push_back(seq);
  }
}

// Each Feed and each get_image stays on its consumer thread to preserve its pull binding.
void churn_feeds(const std::stop_token& stop, ChaosRound& round, std::uint32_t seed)
{
  std::mt19937 random{seed};
  std::array<FeedSlot, 2> feeds;
  while (!stop.stop_requested()) {
    const bool closed_before = round.shut_down.load();
    FeedSlot& slot = feeds.at(static_cast<std::size_t>(pick(random, 0, 1)));
    const int operation = pick(random, 0, 8);
    switch (operation) {
      case 0:
      case 1:
        open_chaos_feed(round, slot, random, closed_before);
        break;
      case 2:
      case 3:
        if (slot.feed) {
          const auto taken = operation == 2
                                 ? slot.feed->take(std::chrono::milliseconds{pick(random, 0, 10)})
                                 : slot.feed->try_take();
          if (closed_before && !is_code(taken, AcquisitionCode::kFeedClosed)) {
            ++round.take_after_shutdown;
          }
        }
        break;
      case 4:
        if (slot.feed) {
          static_cast<void>(slot.feed->stats());
        }
        break;
      case 5:
        if (slot.feed) {
          leave_live_count(round, slot);
          slot.feed->close();
        }
        break;
      case 6:
        // The move assignment closes the Feed in slot 0 first.
        leave_live_count(round, feeds.at(0));
        feeds.at(0).feed = std::move(feeds.at(1).feed);
        feeds.at(0).live = std::exchange(feeds.at(1).live, false);
        break;
      case 7:
        chaos_get_image(round, random, closed_before);
        break;
      default:
        leave_live_count(round, slot);
        slot.feed.reset();
        break;
    }
  }
  // The other churn thread can open a feed as soon as these slots release theirs.
  for (auto& slot : feeds) {
    leave_live_count(round, slot);
  }
}

void inject_frames(const std::stop_token& stop, ChaosRound& round)
{
  while (!stop.stop_requested()) {
    round.rig.source.inject(kFrameWidth, kFrameHeight);
    std::this_thread::sleep_for(1ms);
  }
}

void inject_faults(const std::stop_token& stop, ChaosRound& round, std::uint32_t seed)
{
  struct ScriptedFault {
    GatewayMethod method;
    std::string feature;
    ScriptedResult result;
  };
  const auto driver_fail = [](std::int32_t code) {
    return ScriptedResult::fail(fake_driver_error(code));
  };
  const auto timeout_fail = ScriptedResult::fail(fake_gateway_timeout());
  const std::array<ScriptedFault, 13> faults{{
      {.method = GatewayMethod::kStreamStart,
       .feature = {},
       .result = driver_fail(fakes::kVmbErrorInternalFault)},
      {.method = GatewayMethod::kStreamStart,
       .feature = {},
       .result = driver_fail(fakes::kVmbErrorNotFound)},
      {.method = GatewayMethod::kStreamStart,
       .feature = {},
       .result = driver_fail(fakes::kVmbErrorInvalidCall)},
      {.method = GatewayMethod::kStreamStart,
       .feature = {},
       .result = ScriptedResult::fail_applied(fake_gateway_timeout())},
      {.method = GatewayMethod::kStreamStop,
       .feature = {},
       .result = timeout_fail},
      {.method = GatewayMethod::kStreamStop,
       .feature = {},
       .result = driver_fail(fakes::kVmbErrorNotFound)},
      {.method = GatewayMethod::kStreamStop,
       .feature = {},
       .result = driver_fail(fakes::kVmbErrorInternalFault)},
      {.method = GatewayMethod::kFeatureEnumGet,
       .feature = "PixelFormat",
       .result = timeout_fail},
      {.method = GatewayMethod::kFeatureEnumGet,
       .feature = "PixelFormat",
       .result = driver_fail(fakes::kVmbErrorNotFound)},
      // Silence checks, polls, and the wedge change signal read these.
      {.method = GatewayMethod::kConnectionStatus,
       .feature = {},
       .result = ScriptedResult::returns(false)},
      {.method = GatewayMethod::kConnectionStatus,
       .feature = {},
       .result = driver_fail(fakes::kVmbErrorNotFound)},
      {.method = GatewayMethod::kConnectionStatus,
       .feature = {},
       .result = timeout_fail},
      {.method = GatewayMethod::kConnectionStatus,
       .feature = {},
       .result = ScriptedResult::returns(true)},
  }};
  std::mt19937 random{seed};
  FakeCameraGateway& gateway = round.rig.gateway;
  while (!stop.stop_requested()) {
    // Stop faults are rare, because two in a row wedge the controller for the rest of the round.
    switch (const int fault = pick(random, 0, 19); fault) {
      case 13:
      case 14:
        gateway.set_float("ExposureTime", 5000.0);
        break;
      case 15:
      case 16:
        gateway.delay(GatewayMethod::kStreamStart, std::chrono::milliseconds{pick(random, 1, 20)});
        break;
      case 17:
      case 18:
      case 19:
        gateway.delay(GatewayMethod::kFeatureIntGet, "Width",
                      std::chrono::milliseconds{pick(random, 1, 20)});
        break;
      default: {
        const auto& entry = faults.at(static_cast<std::size_t>(fault));
        gateway.script(entry.method, entry.feature, {entry.result});
        break;
      }
    }
    std::this_thread::sleep_for(std::chrono::milliseconds{pick(random, 4, 16)});
  }
}

void watch_status(const std::stop_token& stop, ChaosRound& round)
{
  bool shut_down_seen = false;
  while (!stop.stop_requested()) {
    const ControllerStatus status = round.rig.status();
    if (shut_down_seen && status.state != StreamState::kShutDown) {
      ++round.state_after_shutdown;
    }
    if (status.leases > 2U) {
      ++round.leases_over_two;
    }
    shut_down_seen = shut_down_seen || status.state == StreamState::kShutDown;
    std::this_thread::yield();
  }
}

// Silence with a held feed and no frames reaches connection_status, and so does a wedge
// poll. Either call takes a scripted connection fault from the queue.
void run_quiet_phase(Rig& rig)
{
  // Two more results keep the queue long enough for the first call and one poll.
  rig.gateway.script(GatewayMethod::kConnectionStatus,
                     {ScriptedResult::returns(false), ScriptedResult::returns(false)});
  const std::size_t calls_before = count_entry(rig.gateway_calls(), "connection_status");
  std::optional<Feed> held;
  for (int attempt = 0; attempt < kQuietOpenAttempts && !held; ++attempt) {
    auto opened = rig.open(FeedOptions{.capacity = 1, .deadline = kWaitLimit});
    if (opened) {
      held = std::move(*opened);
    } else if (is_code(opened, AcquisitionCode::kStreamWedged)) {
      // A wedge polls with no lease.
      break;
    }
  }
  ASSERT_TRUE(rig.gateway.wait_for_call_count("connection_status", calls_before + 1,
                                              kQuietCallLimit))
      << "no silence check or poll used a scripted connection fault";
  // The state changes after the reply. Silence always leaves kStreaming.
  StreamState state = rig.status().state;
  EXPECT_TRUE(wait_for([&rig, &state] {
    state = rig.status().state;
    return state != StreamState::kStreaming;
  }));
  // A poll state polls again within 250 ms, so a scripted poll result also gets used.
  if (state == StreamState::kOutage || state == StreamState::kConnectionUnknown ||
      state == StreamState::kWedged) {
    EXPECT_TRUE(rig.gateway.wait_for_call_count("connection_status", calls_before + 2,
                                                kQuietCallLimit))
        << "no poll in state " << static_cast<int>(state);
  }
}

void run_chaos_round(int index)
{
  const std::uint32_t seed = kChaosSeed + (static_cast<std::uint32_t>(index) * 16U);
  std::mt19937 random{seed};
  // Alternate rounds linger, so the release, linger, and attach paths meet the faults. Each
  // linger round also ends quiet, so the scripted connection faults reach the worker.
  const bool quiet = index % 2 == 1;
  ChaosRound round{quiet ? options_with_linger(kChaosLinger) : phase1_options()};
  ASSERT_NE(round.rig.controller, nullptr);
  {
    std::vector<std::jthread> users;
    users.emplace_back(churn_feeds, std::ref(round), seed + 1U);
    users.emplace_back(churn_feeds, std::ref(round), seed + 2U);
    users.emplace_back(inject_frames, std::ref(round));
    users.emplace_back(inject_faults, std::ref(round), seed + 3U);
    const std::jthread watcher{watch_status, std::ref(round)};

    std::vector<std::jthread> stoppers;
    const auto stop_after = [&round](std::chrono::milliseconds delay) {
      std::this_thread::sleep_for(delay);
      round.rig.controller->shutdown();
      round.shut_down.store(true);
    };
    // A quiet round needs a running controller after the churn.
    if (!quiet && pick(random, 0, 1) == 1) {
      stoppers.emplace_back(stop_after, std::chrono::milliseconds{pick(random, 0, 15)});
      stoppers.emplace_back(stop_after, std::chrono::milliseconds{pick(random, 0, 15)});
    }
    std::this_thread::sleep_for(std::chrono::milliseconds{pick(random, 0, 20)});
    const auto started = round.rig.controller->start(bound_init(round.rig.gateway));
    EXPECT_TRUE(started.has_value() || is_code(started, AcquisitionCode::kFeedClosed))
        << describe(started);
    std::this_thread::sleep_for(kChaosChurn);
    if (quiet) {
      // The churn, the frames, and new faults stop. The destructors join each thread.
      users.clear();
      ASSERT_NO_FATAL_FAILURE(run_quiet_phase(round.rig));
    }
    stoppers.emplace_back(stop_after, 0ms);
    stoppers.emplace_back(stop_after, 0ms);
    stop_after(0ms);
    stoppers.clear();
    // The churn threads can miss the time after shutdown, so each round makes this call.
    const auto late_image = round.rig.controller->get_image(GetImageOptions{});
    EXPECT_TRUE(is_code(late_image, AcquisitionCode::kFeedClosed)) << describe(late_image);
    // The users keep calling into the shut-down controller for a short time.
    std::this_thread::sleep_for(20ms);
  }
  // Each thread that used the controller has joined, so it can go away after this.
  EXPECT_EQ(round.state_after_shutdown.load(), 0) << "a status left kShutDown";
  EXPECT_EQ(round.leases_over_two.load(), 0) << "a status showed more than two leases";
  EXPECT_EQ(round.feeds_over_one.load(), 0) << "two feeds were open at once";
  EXPECT_EQ(round.live_feeds.load(), 0) << "a feed slot stayed in the count after thread exit";
  EXPECT_EQ(round.open_after_shutdown.load(), 0) << "a feed_open after shutdown did not fail";
  EXPECT_EQ(round.take_after_shutdown.load(), 0) << "a take after shutdown did not fail";
  EXPECT_EQ(round.image_after_shutdown.load(), 0) << "a get_image after shutdown did not fail";
  EXPECT_EQ(round.images_over_one.load(), 0) << "two get_image calls returned one frame";
  const ControllerStatus status = round.rig.status();
  EXPECT_EQ(status.state, StreamState::kShutDown);
  EXPECT_EQ(status.leases, 0U);
}

TEST(ControllerStress, RandomizedChaos)
{
  for (int index = 0; index < kChaosRounds; ++index) {
    // A stuck call fails the round at this join limit, and does not hang the test.
    LimitedThread round_thread{[index] {
      SCOPED_TRACE(std::format("round {}", index));
      run_chaos_round(index);
    }};
    round_thread.join_within(kChaosRoundLimit, "the chaos round");
    ASSERT_FALSE(HasFatalFailure()) << "round " << index;
  }
}

constexpr int kImageRaceRuns = 120;
// Far beyond the join limit, so only the shutdown can end a call in time.
constexpr std::chrono::milliseconds kImageRaceDeadline{5000};

struct ImageRaceCall {
  std::atomic<bool> returned{false};
  std::optional<Expected<ImageFrame>> result;
};

void run_get_image_shutdown_destroy(int run)
{
  // Even runs race a request that the worker still runs, odd runs a caller inside take.
  const bool pending = run % 2 == 0;
  // Half of the runs overlap a shutdown() on another thread with the destructor.
  const bool explicit_shutdown = (run / 2) % 2 == 0;
  Rig rig;
  // The first request stays in stream_start until the teardown has begun, so both
  // requests are still with the worker when the teardown starts.
  const auto start_gate = std::make_shared<Gate>();
  if (pending) {
    rig.gateway.on_stream_start(
        [start_gate] { start_gate->pass(kWaitLimit, "the stream_start gate did not open"); });
  }
  ASSERT_TRUE(rig.start());
  std::optional<Expected<Feed>> warm;
  if (!pending) {
    warm.emplace(rig.open());
    ASSERT_TRUE(warm->has_value()) << describe(*warm);
  }
  AcquisitionController* const controller = rig.controller.get();
  ImageRaceCall first;
  ImageRaceCall second;
  const auto call = [controller](ImageRaceCall& target) {
    target.result.emplace(controller->get_image(GetImageOptions{.deadline = kImageRaceDeadline}));
    target.returned.store(true);
  };

  LimitedThread first_caller{[&] { call(first); }};
  if (pending) {
    ASSERT_TRUE(rig.gateway.wait_for_call("stream_start", kWaitLimit));
  } else {
    // The warm feed is subscription 0, so the get_image takes on subscription 1.
    ASSERT_TRUE(rig.source.wait_for_take_calls(1, 1, kWaitLimit));
  }
  LimitedThread second_caller{[&] { call(second); }};
  if (pending) {
    // The worker waits in stream_start, so the second request stays in the queue.
    spin_until(
        [controller] { return detail::ControllerTestAccess::queued_requests(*controller) == 1U; },
        "the queued second get_image");
  } else {
    // A queued or returned second call no longer needs the controller object to begin.
    spin_until(
        [&] {
          return second.returned.load() ||
                 detail::ControllerTestAccess::queued_requests(*controller) > 0U;
        },
        "the second get_image");
  }
  spin((run % 50) * 40);

  std::optional<LimitedThread> stopper;
  if (explicit_shutdown) {
    stopper.emplace([controller] { controller->shutdown(); });
    // kShutDown shows that shutdown() has pinned the control block, so destruction may overlap.
    spin_until([controller] { return controller->status().state == StreamState::kShutDown; },
               "the kShutDown status");
  }
  std::atomic<bool> tearing_down{false};
  LimitedThread destroyer{[&rig, &tearing_down] {
    tearing_down.store(true);
    rig.controller.reset();
  }};
  if (pending) {
    spin_until([&tearing_down] { return tearing_down.load(); }, "the teardown start");
    spin((run % 50) * 40);
    start_gate->open();
  }
  destroyer.join_within(kWaitLimit, "the controller destructor");
  first_caller.join_within(kWaitLimit, "the first get_image");
  second_caller.join_within(kWaitLimit, "the second get_image");
  if (stopper) {
    stopper->join_within(kWaitLimit, "shutdown");
  }

  // No frame arrives, so shutdown is the only way for the first call to end in time.
  ASSERT_TRUE(first.result.has_value());
  EXPECT_TRUE(is_code(*first.result, AcquisitionCode::kFeedClosed)) << describe(*first.result);
  ASSERT_TRUE(second.result.has_value());
  // With kShutDown seen before the gate opened, the queued second request cannot meet a lease.
  if (pending && explicit_shutdown) {
    EXPECT_TRUE(is_code(*second.result, AcquisitionCode::kFeedClosed))
        << describe(*second.result);
  } else {
    EXPECT_TRUE(is_code(*second.result, AcquisitionCode::kFeedClosed) ||
                is_code(*second.result, AcquisitionCode::kRequestBusy))
        << describe(*second.result);
  }
}

TEST(ControllerStress, GetImageShutdownDestroyRace)
{
  for (int run = 0; run < kImageRaceRuns; ++run) {
    SCOPED_TRACE(std::format("run {}", run));
    ASSERT_NO_FATAL_FAILURE(run_get_image_shutdown_destroy(run));
  }
}

struct SilenceCase {
  double frame_rate_hz = 0.0;
  // Empty when the threshold clamps to the largest steady duration.
  std::optional<std::chrono::milliseconds> threshold;
};

// The tick runs every 100 ms. The rest of the margin allows a loaded host.
constexpr std::chrono::milliseconds kSilenceLateMargin{250};
constexpr std::chrono::milliseconds kClampedQuietTime{400};

void expect_silence_threshold(const SilenceCase& silence)
{
  Rig rig{options_at_rate(silence.frame_rate_hz)};
  rig.gateway.set_float("AcquisitionFrameRate", silence.frame_rate_hz);
  // The only frame arrives before the reply, so silence starts at the feed_open return.
  rig.gateway.on_stream_start([&rig] { rig.source.inject(kFrameWidth, kFrameHeight); });
  ASSERT_TRUE(rig.start());
  const auto feed = rig.open();
  const auto opened_at = SteadyClock::now();
  ASSERT_TRUE(feed.has_value()) << describe(feed);

  if (!silence.threshold) {
    // An overflowed threshold would fire at the first tick.
    EXPECT_FALSE(rig.gateway.wait_for_call("connection_status", kClampedQuietTime))
        << "a clamped threshold fired";
    return;
  }
  const std::chrono::milliseconds expected = *silence.threshold;
  ASSERT_TRUE(rig.gateway.wait_for_call("connection_status", expected + kSilenceLateMargin * 2))
      << "silence did not fire";
  const auto elapsed = SteadyClock::now() - opened_at;
  EXPECT_GE(elapsed, expected - kTolerance) << "silence fired early";
  EXPECT_LE(elapsed, expected + kSilenceLateMargin) << "silence fired late";
  // A corrective write needs a stop before silence. The matching fake rate makes none. The
  // stall cycle can add its own stop after the silence.
  const auto calls = rig.gateway_calls();
  const auto silence_at = find_entry(calls, "connection_status");
  const auto first_stop = find_entry(calls, "stream_stop");
  ASSERT_TRUE(silence_at.has_value());
  EXPECT_TRUE(!first_stop.has_value() || *first_stop > *silence_at)
      << "the readback corrected AcquisitionFrameRate";
}

TEST(ControllerStress, SilenceThresholdScaling)
{
  // max(250 ms, 5 frame periods): the floor at 60 Hz and 30 Hz, 5 periods at 10 Hz and 8 Hz.
  const std::vector<SilenceCase> cases{
      {.frame_rate_hz = 60.0, .threshold = 250ms},
      {.frame_rate_hz = 30.0, .threshold = 250ms},
      {.frame_rate_hz = 10.0, .threshold = 500ms},
      {.frame_rate_hz = 8.0, .threshold = 625ms},
      {.frame_rate_hz = 1e-12, .threshold = std::nullopt},
  };
  // Each rig is independent, so the cases run at once to save time.
  std::vector<std::unique_ptr<LimitedThread>> runs;
  runs.reserve(cases.size());
  for (const SilenceCase& silence : cases) {
    runs.push_back(std::make_unique<LimitedThread>([&silence] {
      SCOPED_TRACE(std::format("{} Hz", silence.frame_rate_hz));
      expect_silence_threshold(silence);
    }));
  }
  for (const auto& run : runs) {
    run->join_within(kWaitLimit * 2, "a silence threshold case");
  }
}

// Shorter than the silence threshold, so only the linger ends the idle stream.
constexpr std::chrono::milliseconds kRaceLinger{20};
constexpr int kLingerRaceRuns = 12;
constexpr std::chrono::milliseconds kRaceFramePeriod{2};
// Run n waits n steps after the last release: 0 to 33 ms, before, at, and after the deadline.
constexpr std::chrono::milliseconds kRaceStep{3};

[[nodiscard]] std::chrono::milliseconds race_offset(int run)
{
  return kRaceStep * run;
}

// After the deadline, the test waits for the linger stop, so the expired side always runs.
[[nodiscard]] bool after_linger(int run)
{
  return race_offset(run) > kRaceLinger;
}

// Half of the runs overlap a shutdown() on another thread with the destructor.
void tear_down(Rig& rig, bool explicit_shutdown)
{
  AcquisitionController* const controller = rig.controller.get();
  std::optional<LimitedThread> stopper;
  if (explicit_shutdown) {
    stopper.emplace([controller] { controller->shutdown(); });
    // kShutDown shows that shutdown() has pinned the control block, so destruction may overlap.
    spin_until([controller] { return controller->status().state == StreamState::kShutDown; },
               "the kShutDown status");
  }
  LimitedThread destroyer{[&rig] { rig.controller.reset(); }};
  destroyer.join_within(kWaitLimit, "the controller destructor");
  if (stopper) {
    stopper->join_within(kWaitLimit, "shutdown");
  }
  EXPECT_EQ(rig.gateway.stream_state(), FakeStreamState::kStopped);
}

// Scenario 1: the linger deadline races a new feed_open or get_image.
void run_linger_vs_request(int run)
{
  Rig rig{options_with_linger(kRaceLinger)};
  rig.gateway.on_stream_start([&rig] { rig.source.inject(kFrameWidth, kFrameHeight); });
  ASSERT_TRUE(rig.start());
  {
    const auto feed = rig.open();
    ASSERT_TRUE(feed.has_value()) << describe(feed);
  }
  // The release count is the point where the worker starts the linger.
  ASSERT_TRUE(wait_for([&rig] { return rig.status().leases == 0U; }));
  std::this_thread::sleep_for(race_offset(run));
  if (after_linger(run)) {
    ASSERT_TRUE(rig.gateway.wait_for_call("stream_stop", kWaitLimit)) << "the linger did not end";
  }
  if (run % 2 == 0) {
    const auto again = rig.open();
    ASSERT_TRUE(again.has_value()) << describe(again);
  } else {
    // A warm attach needs a frame after R. A cold start gets one from on_stream_start.
    std::atomic<bool> feeding{true};
    LimitedThread camera{[&rig, &feeding] {
      const auto give_up = SteadyClock::now() + kWaitLimit;
      while (feeding.load() && SteadyClock::now() < give_up) {
        rig.source.inject(kFrameWidth, kFrameHeight);
        std::this_thread::sleep_for(kRaceFramePeriod);
      }
    }};
    const auto image = rig.get_image(GetImageOptions{.deadline = 1000ms});
    feeding.store(false);
    camera.join_within(kWaitLimit, "the frame thread");
    ASSERT_TRUE(image.has_value()) << describe(image);
  }
  // Each lease is gone, so the linger ends in a confirmed stop.
  ASSERT_TRUE(wait_for([&rig] {
    const ControllerStatus status = rig.status();
    return status.leases == 0U && status.state == StreamState::kIdle;
  }));
  EXPECT_EQ(rig.gateway.stream_state(), FakeStreamState::kStopped);
  // A warm attach makes no second start. A cold start must follow the stop of the linger.
  const auto log = rig.gateway_calls();
  const std::size_t starts = count_entry(log, "stream_start");
  if (after_linger(run)) {
    EXPECT_EQ(starts, 2U) << "a request after the linger stop did not start the stream";
  }
  ASSERT_GE(starts, 1U);
  ASSERT_LE(starts, 2U);
  if (starts == 2U) {
    const auto restart = nth_entry(log, "stream_start", 2);
    const auto linger_stop = find_entry(log, "stream_stop");
    ASSERT_TRUE(restart.has_value());
    ASSERT_TRUE(linger_stop.has_value());
    EXPECT_LT(*linger_stop, *restart) << "a cold start came while the linger kept the stream";
  }
}

// Scenario 2: the linger deadline races shutdown() and the destructor.
void run_linger_vs_shutdown(int run)
{
  Rig rig{options_with_linger(kRaceLinger)};
  ASSERT_TRUE(rig.start());
  {
    const auto feed = rig.open();
    ASSERT_TRUE(feed.has_value()) << describe(feed);
  }
  ASSERT_TRUE(wait_for([&rig] { return rig.status().leases == 0U; }));
  std::this_thread::sleep_for(race_offset(run));
  if (after_linger(run)) {
    ASSERT_TRUE(rig.gateway.wait_for_call("stream_stop", kWaitLimit)) << "the linger did not end";
  }
  ASSERT_NO_FATAL_FAILURE(tear_down(rig, run % 2 == 0));
  // A confirmed linger stop leaves no stop for shutdown, and an earlier shutdown ends the linger.
  EXPECT_EQ(count_entry(rig.gateway_calls(), "stream_stop"), 1U);
}

// Scenario 3: teardown while the kOutage poll runs or waits.
void run_shutdown_in_outage(bool in_call)
{
  constexpr std::size_t kNotTrue = 40;
  Rig rig;
  rig.gateway.script(GatewayMethod::kConnectionStatus,
                     std::vector<ScriptedResult>(kNotTrue, ScriptedResult::returns(false)));
  ASSERT_TRUE(rig.start());
  const auto feed = rig.open();
  ASSERT_TRUE(feed.has_value()) << describe(feed);
  ASSERT_TRUE(wait_for_state(rig, StreamState::kOutage));
  if (in_call) {
    rig.gateway.delay(GatewayMethod::kConnectionStatus, kBlockedCall);
    ASSERT_EQ(count_entry(rig.gateway_calls(), "connection_status"), 1U);
    ASSERT_TRUE(rig.gateway.wait_for_call_count("connection_status", 2, kWaitLimit));
  }
  ASSERT_NO_FATAL_FAILURE(tear_down(rig, in_call));
  EXPECT_EQ(count_entry(rig.gateway_calls(), "stream_stop"), 1U);
}

// Scenario 4: teardown during the kWedged poll or its confirmation stop.
void run_shutdown_in_wedge(bool in_confirmation)
{
  Rig rig;
  // The applied timeout leaves the fake stream active, so only a later stop can stop it.
  rig.gateway.script(GatewayMethod::kStreamStart,
                     {ScriptedResult::fail_applied(fake_gateway_timeout())});
  rig.gateway.script(GatewayMethod::kStreamStop,
                     {ScriptedResult::fail(fake_driver_error(fakes::kVmbErrorInvalidCall))});
  if (!in_confirmation) {
    rig.gateway.delay(GatewayMethod::kConnectionStatus, kBlockedCall);
    rig.gateway.script(GatewayMethod::kConnectionStatus, {ScriptedResult::returns(false)});
  }
  ASSERT_TRUE(rig.start());
  const auto feed = rig.open();
  ASSERT_TRUE(is_code(feed, AcquisitionCode::kStreamWedged)) << describe(feed);
  ASSERT_EQ(rig.gateway.stream_state(), FakeStreamState::kActive);
  if (in_confirmation) {
    rig.gateway.delay(GatewayMethod::kStreamStop, kBlockedCall);
    rig.gateway.script(GatewayMethod::kConnectionStatus, {ScriptedResult::returns(false)});
    ASSERT_TRUE(rig.gateway.wait_for_call_count("stream_stop", 2, kWaitLimit))
        << "no confirmation stop";
  } else {
    // The teardown starts while the first wedge poll is in its call.
    ASSERT_TRUE(rig.gateway.wait_for_call("connection_status", kWaitLimit));
  }
  ASSERT_NO_FATAL_FAILURE(tear_down(rig, in_confirmation));
  // The reconciliation stop, then one confirmation stop or one shutdown stop. A confirmed
  // stop leaves no stop for shutdown.
  const auto log = rig.gateway_calls();
  EXPECT_EQ(count_entry(log, "stream_stop"), 2U);
  EXPECT_EQ(count_entry(log, "stream_start"), 1U) << "the teardown ran a recovery start";
}

// Scenario 5: teardown during the one stall cycle.
struct StallPoint {
  std::string_view name;
  std::function<void(Rig&)> arm;
  std::string entry;
  std::size_t count = 1;
  // The gateway calls after the blocked call. The next check point stops the cycle, so only
  // a shutdown stop of an unconfirmed stream can follow.
  std::vector<std::string> after;
};

void run_shutdown_in_stall(const StallPoint& point, bool explicit_shutdown)
{
  Rig rig;
  rig.gateway.on_stream_start([&rig, arm = point.arm] {
    rig.gateway.on_stream_start({});
    arm(rig);
  });
  ASSERT_TRUE(rig.start());
  const auto feed = rig.open();
  ASSERT_TRUE(feed.has_value()) << describe(feed);
  ASSERT_TRUE(rig.gateway.wait_for_call_count(point.entry, point.count, kWaitLimit))
      << "the stall cycle did not reach " << point.name;
  EXPECT_EQ(rig.status().state, StreamState::kStalled);
  ASSERT_NO_FATAL_FAILURE(tear_down(rig, explicit_shutdown));
  const auto log = rig.gateway_calls();
  const auto blocked = nth_entry(log, point.entry, point.count);
  ASSERT_TRUE(blocked.has_value());
  EXPECT_EQ(entries_between(log, *blocked, log.size()), point.after)
      << "the stall cycle continued through the shutdown";
}

TEST(ControllerStress, RecoveryLingerShutdownRace)
{
  for (int run = 0; run < kLingerRaceRuns; ++run) {
    SCOPED_TRACE(std::format("linger vs request, run {}", run));
    ASSERT_NO_FATAL_FAILURE(run_linger_vs_request(run));
  }
  for (int run = 0; run < kLingerRaceRuns; ++run) {
    SCOPED_TRACE(std::format("linger vs shutdown, run {}", run));
    ASSERT_NO_FATAL_FAILURE(run_linger_vs_shutdown(run));
  }
  for (const bool in_call : {true, false}) {
    SCOPED_TRACE(std::format("outage poll, in the call: {}", in_call));
    ASSERT_NO_FATAL_FAILURE(run_shutdown_in_outage(in_call));
  }
  for (const bool in_confirmation : {true, false}) {
    SCOPED_TRACE(std::format("wedge poll, in the confirmation stop: {}", in_confirmation));
    ASSERT_NO_FATAL_FAILURE(run_shutdown_in_wedge(in_confirmation));
  }
  // The silence that starts the cycle comes about 300 ms after the feed opens.
  const std::vector<StallPoint> points{
      {.name = "the stall stop",
       .arm = [](Rig& rig) { rig.gateway.delay(GatewayMethod::kStreamStop, kBlockedCall); },
       .entry = "stream_stop",
       .after = {}},
      {.name = "the stall readback",
       .arm =
           [](Rig& rig) {
             rig.gateway.delay(GatewayMethod::kFeatureIntGet, "Width", kBlockedCall);
           },
       .entry = "int_get Width",
       .count = 2,
       .after = {}},
      {.name = "the stall stream_start",
       .arm = [](Rig& rig) { rig.gateway.delay(GatewayMethod::kStreamStart, kBlockedCall); },
       .entry = "stream_start",
       .count = 2,
       .after = {"stream_stop"}},
  };
  for (std::size_t i = 0; i < points.size(); ++i) {
    SCOPED_TRACE(points[i].name);
    ASSERT_NO_FATAL_FAILURE(run_shutdown_in_stall(points[i], i % 2 == 0));
  }
}

}  // namespace
}  // namespace venimapping::camera::test_support
