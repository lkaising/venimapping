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

constexpr std::chrono::milliseconds kFrameAfterDeadlineInject{350};
constexpr std::chrono::milliseconds kExpiredMatchLastPoll{350};
constexpr std::chrono::milliseconds kExpiredMatchQuietTime{200};
constexpr std::chrono::milliseconds kStopOutsideBlock{500};

template <typename T>
void expect_deadline(const Expected<T>& result,
                     SteadyClock::duration elapsed,
                     std::chrono::milliseconds deadline)
{
  EXPECT_TRUE(is_code(result, AcquisitionCode::kDeadlinePassed)) << describe(result);
  expect_about(elapsed, deadline);
}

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

  ImageCaller holder{rig_, GetImageOptions{.deadline = 5000ms}};
  ASSERT_TRUE(rig_.source.wait_for_take_calls(1, 1, 1000ms)) << "the first get_image did not take";
  EXPECT_EQ(rig_.status().leases, 2U);
  const std::size_t image_calls_before = rig_.gateway_calls().size();
  const std::size_t image_opened_before = rig_.source.subscriptions_opened();

  const auto second_image = rig_.get_image();

  EXPECT_TRUE(is_code(second_image, AcquisitionCode::kRequestBusy)) << describe(second_image);
  EXPECT_EQ(rig_.gateway_calls().size(), image_calls_before);
  EXPECT_EQ(rig_.source.subscriptions_opened(), image_opened_before);
  EXPECT_EQ(rig_.status().leases, 2U);

  rig_.source.inject(kFrameWidth, kFrameHeight);
  holder.join_within(kWaitLimit, "the first get_image");
  ASSERT_TRUE(holder.result().has_value());
  EXPECT_TRUE(holder.result()->has_value()) << describe(*holder.result());
}

TEST_F(Controller, FeedOpenDeadline)
{
  // Section 8 sets the public default. The shorter runtime deadline keeps this case fast.
  static_assert(FeedOptions{}.deadline == std::chrono::milliseconds{5000});
  constexpr std::chrono::milliseconds kDeadline{300};
  constexpr std::chrono::milliseconds kStartBlock{500};
  constexpr std::string_view kStartEnded = "test stream_start delay ended";
  rig_.gateway.delay(GatewayMethod::kStreamStart, kStartBlock);
  rig_.gateway.on_stream_start([this, kStartEnded] {
    rig_.gateway.note(std::string{kStartEnded});
  });
  std::thread::id worker_thread;
  const auto started = start_recording_thread(*rig_.controller, rig_.gateway, worker_thread);
  ASSERT_TRUE(started.has_value()) << describe(started);

  const auto began = SteadyClock::now();
  const auto feed = rig_.open(FeedOptions{.deadline = kDeadline});
  const auto elapsed = SteadyClock::now() - began;

  expect_deadline(feed, elapsed, kDeadline);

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

  expect_deadline(feed, elapsed, 300ms);
  EXPECT_EQ(rig_.status().leases, 0U);

  // The next feed orders its log after the expired request.
  const auto next = rig_.open();
  ASSERT_TRUE(next.has_value()) << describe(next);
  const auto calls = rig_.gateway_calls();
  const auto width = find_entry(calls, "int_get Width");
  ASSERT_TRUE(width.has_value());
  ASSERT_LT(*width + 1, calls.size());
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

  expect_deadline(feed, elapsed, 300ms);

  ASSERT_TRUE(rig_.gateway.wait_for_call("source close_admission", kWaitLimit));
  EXPECT_FALSE(rig_.source.stats().admission_open);
  const ControllerStatus status = rig_.status();
  EXPECT_EQ(status.state, StreamState::kIdle);
  EXPECT_EQ(status.leases, 0U);

  // The next feed orders its log after the expired request.
  rig_.source.on_open_admission({});
  const auto next = rig_.open();
  ASSERT_TRUE(next.has_value()) << describe(next);
  const auto log = rig_.gateway.calls();
  const auto admission = find_entry(log, "source open_admission 8");
  ASSERT_TRUE(admission.has_value());
  const auto next_subscribe = find_entry(log, "source subscribe 1", *admission);
  ASSERT_TRUE(next_subscribe.has_value());
  EXPECT_EQ(entries_between(log, *admission, *next_subscribe),
            (CallLog{"source close_admission"}));
  EXPECT_EQ(count_entry(log, "stream_stop"), 0U);
  EXPECT_EQ(count_entry(log, "stream_start"), 1U);
}

void expect_stop_after_start(const CallLog& log)
{
  const auto start = find_entry(log, "stream_start");
  ASSERT_TRUE(start.has_value());
  const auto close = find_entry(log, "source close_admission", *start);
  ASSERT_TRUE(close.has_value()) << "no close_admission after stream_start";
  EXPECT_TRUE(find_entry(log, "stream_stop", *close).has_value())
      << "no stream_stop after close_admission";
}

TEST_F(Controller, LeaseCount)
{
  ASSERT_TRUE(rig_.start());
  auto feed = rig_.open();
  ASSERT_TRUE(feed.has_value()) << describe(feed);
  ImageCaller image{rig_, GetImageOptions{.deadline = 5000ms}};
  ASSERT_TRUE(rig_.source.wait_for_take_calls(1, 1, 1000ms)) << "the get_image did not take";
  EXPECT_EQ(rig_.status().leases, 2U);

  feed->close();
  ASSERT_TRUE(wait_for_leases(rig_, 1U));
  // The serial worker answers this refusal after it finished the feed release.
  EXPECT_TRUE(is_code(rig_.get_image(), AcquisitionCode::kRequestBusy));
  const auto before_frame = rig_.gateway.calls();
  EXPECT_EQ(count_entry(before_frame, "stream_stop"), 0U) << "the feed close stopped the stream";
  EXPECT_EQ(count_entry(before_frame, "source close_admission"), 0U);

  rig_.source.inject(kFrameWidth, kFrameHeight);
  image.join_within(kWaitLimit, "the warm get_image");
  ASSERT_TRUE(image.result().has_value());
  EXPECT_TRUE(image.result()->has_value()) << describe(*image.result());

  ASSERT_TRUE(rig_.gateway.wait_for_call("stream_stop", kWaitLimit));
  EXPECT_TRUE(wait_for_leases(rig_, 0U));
  const auto log = rig_.gateway.calls();
  EXPECT_EQ(count_entry(log, "stream_start"), 1U);
  EXPECT_EQ(count_entry(log, "stream_stop"), 1U);
  expect_stop_after_start(log);
}

TEST_F(Controller, WarmFreshness)
{
  ASSERT_TRUE(rig_.start());
  const auto feed = rig_.open();
  ASSERT_TRUE(feed.has_value()) << describe(feed);
  // A reused queue could retain frame A between calls.
  {
    ImageCaller earlier{rig_};
    ASSERT_TRUE(rig_.source.wait_for_take_calls(1, 1, 1000ms))
        << "the first get_image did not take";
    rig_.source.inject(kFrameWidth, kFrameHeight);
    earlier.join_within(kWaitLimit, "the first get_image");
    ASSERT_TRUE(earlier.result().has_value());
    ASSERT_TRUE(earlier.result()->has_value()) << describe(*earlier.result());
  }
  rig_.source.inject(kFrameWidth, kFrameHeight);
  const std::uint64_t frame_a = rig_.source.stats().frames_received;
  ASSERT_GT(frame_a, 0U);

  ImageCaller image{rig_};
  EXPECT_TRUE(rig_.source.wait_for_take_calls(2, 1, 1000ms)) << "the get_image did not take";
  rig_.source.inject(kFrameWidth, kFrameHeight);
  image.join_within(kWaitLimit, "the warm get_image");

  ASSERT_TRUE(image.result().has_value());
  ASSERT_TRUE(image.result()->has_value()) << describe(*image.result());
  EXPECT_GT((*image.result())->receive_seq(), frame_a);
}

TEST_F(Controller, InFlightFrameSkipped)
{
  ASSERT_TRUE(rig_.start());
  const auto feed = rig_.open();
  ASSERT_TRUE(feed.has_value()) << describe(feed);

  // Hold N after sequence assignment and before the fan-out lock.
  LimitedThread injector{[this] {
    rig_.clock.arm_hold(std::this_thread::get_id());
    rig_.source.inject(kFrameWidth, kFrameHeight);
  }};
  rig_.clock.wait_until_held();
  const std::uint64_t frame_n = rig_.source.stats().frames_received;

  ImageCaller image{rig_};
  ASSERT_TRUE(wait_for([this] { return rig_.source.subscriptions_opened() == 2U; }, 1000ms))
      << "the get_image subscription did not open";

  rig_.clock.release_hold();
  injector.join_within(kWaitLimit, "the held inject");
  EXPECT_FALSE(rig_.clock.hold_expired());

  ASSERT_TRUE(rig_.source.wait_for_take_calls(1, 2, 1000ms)) << "no second take after frame N";
  EXPECT_EQ(rig_.source.taken_seqs(1), std::vector<std::uint64_t>{frame_n});

  rig_.source.inject(kFrameWidth, kFrameHeight);
  image.join_within(kWaitLimit, "the get_image");
  ASSERT_TRUE(image.result().has_value());
  ASSERT_TRUE(image.result()->has_value()) << describe(*image.result());
  EXPECT_EQ((*image.result())->receive_seq(), frame_n + 1U);
}

TEST_F(Controller, FrameAfterDeadlineRejected)
{
  constexpr std::chrono::milliseconds kDeadline{300};
  Rig rig{kSlowRateHz};
  ASSERT_TRUE(rig.start());
  const auto feed = rig.open();
  ASSERT_TRUE(feed.has_value()) << describe(feed);
  EXPECT_EQ(count_entry(rig.gateway_calls(), "stream_stop"), 0U) << "a corrective write ran";

  rig.source.arm_take_hold(1);
  ImageCaller image{rig, GetImageOptions{.deadline = kDeadline}};
  ASSERT_TRUE(rig.source.wait_until_take_held(1, 1000ms)) << "the first take did not start";
  // Measure from the held take so thread startup cannot shift the deadline past injection.
  const auto held_at = SteadyClock::now();

  std::this_thread::sleep_until(held_at + kFrameAfterDeadlineInject);
  rig.source.inject(kFrameWidth, kFrameHeight);
  const std::uint64_t frame_m = rig.source.stats().frames_received;
  rig.source.release_take_hold(1);
  image.join_within(kWaitLimit, "the get_image");

  ASSERT_TRUE(image.result().has_value());
  EXPECT_TRUE(is_code(*image.result(), AcquisitionCode::kDeadlinePassed))
      << describe(*image.result());
  EXPECT_EQ(rig.source.taken_seqs(1), std::vector<std::uint64_t>{frame_m});
  EXPECT_TRUE(wait_for_leases(rig, 1U)) << "the lease count is not 1, for the feed only";
}

TEST_F(Controller, DeadlinePassed)
{
  static_assert(GetImageOptions{}.deadline == std::chrono::milliseconds{2000});
  constexpr std::chrono::milliseconds kStartBlock{3000};
  rig_.gateway.delay(GatewayMethod::kStreamStart, kStartBlock);
  ASSERT_TRUE(rig_.start());

  ImageCaller image{rig_};
  image.join_within(GetImageOptions{}.deadline + kWaitLimit, "the get_image behind stream_start");

  ASSERT_TRUE(image.result().has_value());
  EXPECT_TRUE(is_code(*image.result(), AcquisitionCode::kDeadlinePassed))
      << describe(*image.result());
  expect_about(image.elapsed(), GetImageOptions{}.deadline);

  ASSERT_TRUE(rig_.gateway.wait_for_call("stream_stop", kStartBlock))
      << "no stream_stop after the blocked stream_start";
  EXPECT_TRUE(wait_for_leases(rig_, 0U));
  expect_stop_after_start(rig_.gateway.calls());
}

TEST_F(Controller, ExpiredInQueue)
{
  constexpr std::chrono::milliseconds kStartBlock{1000};
  constexpr std::chrono::milliseconds kDeadline{300};
  rig_.gateway.delay(GatewayMethod::kStreamStart, kStartBlock);
  // A frame before the reply keeps the 250 ms silence threshold from firing after the block.
  rig_.gateway.on_stream_start([this] { rig_.source.inject(kFrameWidth, kFrameHeight); });
  ASSERT_TRUE(rig_.start());
  PendingResult<Feed> feed;
  LimitedThread opener{[this, &feed] { feed.emplace(rig_.open()); }};
  ASSERT_TRUE(rig_.gateway.wait_for_call("stream_start", kWaitLimit));
  const auto log_at_start = rig_.gateway.calls();
  const std::size_t opened_at_start = rig_.source.subscriptions_opened();

  const auto began = SteadyClock::now();
  const auto image = rig_.get_image(GetImageOptions{.deadline = kDeadline});
  const auto elapsed = SteadyClock::now() - began;

  expect_deadline(image, elapsed, kDeadline);

  opener.join_within(kWaitLimit, "the feed_open behind stream_start");
  ASSERT_TRUE(feed.has_value());
  ASSERT_TRUE(feed->has_value()) << describe(*feed);
  // The serial worker answers this refusal only after it took the expired get_image.
  EXPECT_TRUE(is_code(rig_.open(), AcquisitionCode::kRequestBusy));
  EXPECT_EQ(rig_.source.subscriptions_opened(), opened_at_start);
  EXPECT_EQ(rig_.gateway.calls(), log_at_start) << "the expired get_image caused a call";
}

TEST_F(Controller, ExpiredDuringMatch)
{
  constexpr std::chrono::milliseconds kDeadline{300};
  constexpr std::string_view kPoll = "source matched_publishers";
  struct PollRecord {
    std::mutex mutex;
    std::size_t count = 0;
    SteadyClock::time_point last;
  };
  const auto polls = std::make_shared<PollRecord>();
  rig_.source.set_event_sink([this, polls, kPoll](std::string event) {
    if (event == kPoll) {
      const std::lock_guard lock{polls->mutex};
      ++polls->count;
      polls->last = SteadyClock::now();
    }
    rig_.gateway.note(std::move(event));
  });
  rig_.source.set_matched_publishers(0);
  ASSERT_TRUE(rig_.start());

  const auto began = SteadyClock::now();
  const auto image = rig_.get_image(GetImageOptions{.deadline = kDeadline});
  const auto elapsed = SteadyClock::now() - began;

  expect_deadline(image, elapsed, kDeadline);

  std::this_thread::sleep_for(kExpiredMatchQuietTime);
  EXPECT_EQ(rig_.status().leases, 0U);
  // The shutdown joins the worker, so each poll that it made is in the record.
  rig_.controller->shutdown();

  {
    const std::lock_guard lock{polls->mutex};
    ASSERT_GT(polls->count, 0U) << "the worker never reached the match wait";
    const auto last_poll =
        std::chrono::duration_cast<std::chrono::milliseconds>(polls->last - began);
    EXPECT_LE(last_poll.count(), kExpiredMatchLastPoll.count())
        << "the worker polled after the deadline";
  }
  const auto log = rig_.gateway.calls();
  EXPECT_EQ(count_entry(log, "source open_admission 8"), 0U);
  EXPECT_EQ(count_entry(log, "stream_start"), 0U);
}

TEST_F(Controller, StopOutsideDeadline)
{
  constexpr std::string_view kStopEnded = "test stream_stop delay ended";
  rig_.gateway.delay(GatewayMethod::kStreamStop, kStopOutsideBlock);
  // Hold stop completion until the caller captures the return log.
  const auto stop_gate = std::make_shared<Gate>();
  rig_.gateway.on_stream_stop([this, stop_gate, kStopEnded] {
    stop_gate->pass(kWaitLimit, "the stream_stop gate did not open");
    rig_.gateway.note(std::string{kStopEnded});
  });
  rig_.gateway.on_stream_start([this] { rig_.source.inject(kFrameWidth, kFrameHeight); });
  ASSERT_TRUE(rig_.start());

  const auto began = SteadyClock::now();
  const auto image = rig_.get_image();
  const auto elapsed = SteadyClock::now() - began;
  const auto log_at_return = rig_.gateway.calls();
  stop_gate->open();

  ASSERT_TRUE(image.has_value()) << describe(image);
  EXPECT_FALSE(find_entry(log_at_return, kStopEnded).has_value())
      << "the cold get_image waited for the stop";
  EXPECT_LT(elapsed, kStopOutsideBlock);

  ASSERT_TRUE(rig_.gateway.wait_for_call(std::string{kStopEnded}, kWaitLimit))
      << "the release did not stop the stream";
  EXPECT_TRUE(wait_for_leases(rig_, 0U));
  EXPECT_EQ(count_entry(rig_.gateway.calls(), "stream_stop"), 1U);
}

}  // namespace
}  // namespace venimapping::camera::test_support
