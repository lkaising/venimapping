// -----------------------------------------------------------------------------
//  Filename: controller_leases_deadlines_test.cpp
//
//  Purpose:  Tests the controller leases and request deadlines.
//
//  Copyright (C) 2026 Logan Kaising.  All rights reserved.
// -----------------------------------------------------------------------------

#include "controller_test_support.hpp"

namespace venimapping::camera::test_support {
namespace {

using namespace std::chrono_literals;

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
  // The default deadline of design section 8. The runtime check uses a shorter deadline and
  // a shorter blocked stream_start, so the suite stays fast.
  static_assert(FeedOptions{}.deadline == std::chrono::milliseconds{5000});
  constexpr std::chrono::milliseconds kDeadline{300};
  constexpr std::chrono::milliseconds kStartBlock{500};
  // The fake logs stream_start when the call starts. This entry marks the end of the call,
  // because on_stream_start runs after the delay.
  constexpr std::string_view kStartEnded = "test stream_start delay ended";
  rig_.gateway.delay(GatewayMethod::kStreamStart, kStartBlock);
  rig_.gateway.on_stream_start([this, kStartEnded] { rig_.gateway.note(std::string{kStartEnded}); });
  std::thread::id worker_thread;
  const auto started = rig_.controller->start([&worker_thread] {
    worker_thread = std::this_thread::get_id();
    return Expected<void>{};
  });
  ASSERT_TRUE(started.has_value()) << describe(started);

  const auto began = SteadyClock::now();
  const auto feed = rig_.open(FeedOptions{.deadline = kDeadline});
  const auto elapsed = SteadyClock::now() - began;

  EXPECT_TRUE(is_code(feed, AcquisitionCode::kDeadlinePassed)) << describe(feed);
  expect_about(elapsed, kDeadline);

  // stream_start ends about 200 ms later. Then the release rules close admission and stop.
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

}  // namespace
}  // namespace venimapping::camera::test_support
