// -----------------------------------------------------------------------------
//  Filename: controller_recovery_test.cpp
//
//  Purpose:  Tests the controller start and stop failure recovery, the wedge, silence,
//            outage, reconnect, stall, the no-user stop, and the linger.
//
//  Copyright (C) 2026 Logan Kaising.  All rights reserved.
// -----------------------------------------------------------------------------

#include "controller_test_support.hpp"

namespace venimapping::camera::test_support {
namespace {

using namespace std::chrono_literals;

constexpr std::chrono::milliseconds kWedgeNextPoll{300};
constexpr std::chrono::milliseconds kTwoPollPeriods{500};
constexpr std::chrono::milliseconds kLiveWedgeTime{1000};
constexpr std::chrono::milliseconds kStallQuietTime{1000};
constexpr std::chrono::milliseconds kLingerDuration{500};
constexpr std::chrono::milliseconds kLingerImageDelay{100};

void expect_start_fail_reconciled(Rig& rig, std::int32_t code)
{
  const auto stop_gate = hold_stream_stop(rig.gateway);
  rig.gateway.script(GatewayMethod::kStreamStart, {ScriptedResult::fail(fake_driver_error(code))});
  ASSERT_TRUE(rig.start());

  PendingResult<Feed> feed;
  Gate returned;
  LimitedThread caller{[&] {
    feed.emplace(rig.open());
    returned.open();
  }};
  EXPECT_TRUE(rig.gateway.wait_for_call("stream_stop", kWaitLimit));
  EXPECT_FALSE(returned.wait_for(kTolerance))
      << "feed_open returned before the reconciliation stop ended";
  stop_gate->open();
  caller.join_within(kWaitLimit, "feed_open");

  ASSERT_TRUE(feed.has_value());
  EXPECT_TRUE(is_driver(*feed, code)) << describe(*feed);
  EXPECT_EQ(count_entry(rig.gateway_calls(), "stream_stop"), 1U);
  const ControllerStatus status = rig.status();
  EXPECT_FALSE(status.last_reconciliation.has_value());
  EXPECT_EQ(status.state, StreamState::kIdle);
  EXPECT_EQ(status.leases, 0U);

  const auto next = rig.open();
  ASSERT_TRUE(next.has_value()) << describe(next);
  const auto log = rig.gateway.calls();
  const auto start = find_entry(log, "stream_start");
  ASSERT_TRUE(start.has_value());
  const auto next_subscribe = find_entry(log, "source subscribe 1", *start);
  ASSERT_TRUE(next_subscribe.has_value());
  EXPECT_EQ(entries_between(log, *start, *next_subscribe),
            (CallLog{"source close_admission", "stream_stop"}));
}

TEST_F(Controller, StartFailReconciled)
{
  expect_start_fail_reconciled(rig_, fakes::kVmbErrorInternalFault);
}

TEST_F(Controller, FirstErrorMinus15)
{
  expect_start_fail_reconciled(rig_, fakes::kVmbErrorInvalidCall);
}

void script_start_wedge(FakeCameraGateway& gateway)
{
  gateway.script(GatewayMethod::kStreamStart, {ScriptedResult::fail(fake_gateway_timeout())});
  gateway.script(GatewayMethod::kStreamStop,
                 {ScriptedResult::fail(fake_driver_error(fakes::kVmbErrorInvalidCall))});
}

TEST_F(Controller, WedgeOnStartTimeout)
{
  script_start_wedge(rig_.gateway);
  ASSERT_TRUE(rig_.start());

  const auto feed = rig_.open();

  EXPECT_TRUE(is_code(feed, AcquisitionCode::kStreamWedged)) << describe(feed);
  ASSERT_TRUE(wait_for_leases(rig_, 0U));
  const ControllerStatus status = rig_.status();
  EXPECT_EQ(status.state, StreamState::kWedged);
  ASSERT_TRUE(status.last_error.has_value());
  EXPECT_EQ(status.last_error->domain(), ErrorDomain::kGateway);
  EXPECT_EQ(status.last_error->code(), fakes::kGatewayResponseTimeout);
  ASSERT_TRUE(status.last_reconciliation.has_value());
  EXPECT_EQ(status.last_reconciliation->domain(), ErrorDomain::kDriver);
  EXPECT_EQ(status.last_reconciliation->code(), fakes::kVmbErrorInvalidCall);

  const auto calls_before = rig_.gateway_calls().size();
  const std::size_t opened_before = rig_.source.subscriptions_opened();
  const auto again = rig_.open();
  const auto calls_after = rig_.gateway_calls();
  EXPECT_TRUE(is_code(again, AcquisitionCode::kStreamWedged)) << describe(again);
  ASSERT_GE(calls_after.size(), calls_before);
  for (std::size_t i = calls_before; i < calls_after.size(); ++i) {
    EXPECT_EQ(calls_after[i], "connection_status")
        << "feed_open in kWedged triggered a gateway call";
  }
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

  ASSERT_TRUE(wait_for_state(rig_, StreamState::kWedged));
  const ControllerStatus status = rig_.status();
  EXPECT_EQ(status.leases, 0U);
  ASSERT_TRUE(status.last_error.has_value());
  EXPECT_EQ(status.last_error->code(), fakes::kVmbErrorInternalFault);
  ASSERT_TRUE(status.last_reconciliation.has_value());
  EXPECT_EQ(status.last_reconciliation->code(), fakes::kVmbErrorInvalidCall);
  EXPECT_EQ(count_entry(rig_.gateway_calls(), "stream_stop"), 2U);
}

constexpr std::string_view kOpenAdmission = "source open_admission 8";

[[nodiscard]] std::optional<std::size_t> last_entry_before(const CallLog& log,
                                                           std::string_view entry,
                                                           std::size_t before)
{
  for (std::size_t i = std::min(before, log.size()); i > 0; --i) {
    if (log[i - 1] == entry) {
      return i - 1;
    }
  }
  return std::nullopt;
}

// Closes the feed when a fatal assertion leaves the test, so a consumer in take returns.
class CloseAtExit final {
 public:
  explicit CloseAtExit(Feed* feed) noexcept : feed_{feed} {}
  CloseAtExit(const CloseAtExit&) = delete;
  CloseAtExit(CloseAtExit&&) = delete;
  CloseAtExit& operator=(const CloseAtExit&) = delete;
  CloseAtExit& operator=(CloseAtExit&&) = delete;
  ~CloseAtExit() { feed_->close(); }

 private:
  Feed* feed_;
};

void enter_wedge(Rig& rig)
{
  script_start_wedge(rig.gateway);
  ASSERT_TRUE(rig.start());
  const auto feed = rig.open();
  ASSERT_TRUE(is_code(feed, AcquisitionCode::kStreamWedged)) << describe(feed);
  ASSERT_EQ(rig.status().state, StreamState::kWedged);
}

TEST_F(Controller, StartFailClearsQueue)
{
  ASSERT_TRUE(rig_.start());
  auto feed = rig_.open(FeedOptions{.capacity = 2});
  ASSERT_TRUE(feed.has_value()) << describe(feed);
  rig_.gateway.on_stream_start([this] { rig_.source.inject(kFrameWidth, kFrameHeight); });
  rig_.gateway.script(GatewayMethod::kStreamStart,
                      {ScriptedResult::fail(fake_driver_error(fakes::kVmbErrorInternalFault))});
  const std::uint64_t cleared_before = feed->stats().frames_cleared;

  ASSERT_TRUE(wait_for_state(rig_, StreamState::kFaulted));

  EXPECT_GT(feed->stats().frames_cleared, cleared_before);
  const auto taken = feed->try_take();
  ASSERT_TRUE(taken.has_value()) << describe(taken);
  EXPECT_FALSE(taken->has_value()) << "a frame of the failed epoch stayed in the queue";
  const ControllerStatus status = rig_.status();
  EXPECT_EQ(status.leases, 1U);
  EXPECT_TRUE(is_error(status.last_error, ErrorDomain::kDriver, fakes::kVmbErrorInternalFault));
  EXPECT_FALSE(status.last_reconciliation.has_value());
  const auto calls = rig_.gateway_calls();
  EXPECT_EQ(count_entry(calls, "stream_start"), 2U);
  EXPECT_EQ(count_entry(calls, "stream_stop"), 2U);
  EXPECT_FALSE(rig_.source.stats().admission_open);
}

TEST_F(Controller, ConsumerDuringFailingStart)
{
  ASSERT_TRUE(rig_.start());
  auto opened = rig_.open();
  ASSERT_TRUE(opened.has_value()) << describe(opened);
  Feed& feed = *opened;
  const std::uint32_t cold_epoch = rig_.status().epoch;
  std::optional<FrameResult> first;
  std::optional<FrameResult> second;
  std::atomic<bool> first_done{false};
  std::atomic<bool> second_done{false};
  LimitedThread consumer{[&] {
    first.emplace(feed.take(10s));
    first_done.store(true);
    second.emplace(feed.take(10s));
    second_done.store(true);
  }};
  const CloseAtExit close_at_exit{&feed};
  ASSERT_TRUE(rig_.source.wait_for_take_calls(0, 1, 1000ms)) << "the consumer did not take";

  struct StartView {
    std::atomic<bool> second_take_started{false};
    std::atomic<StreamState> state{StreamState::kIdle};
    std::atomic<std::uint32_t> epoch{0};
  };
  const auto seen = std::make_shared<StartView>();
  rig_.gateway.on_stream_start([this, seen] {
    rig_.gateway.on_stream_start({});
    const ControllerStatus status = rig_.status();
    seen->state.store(status.state);
    seen->epoch.store(status.epoch);
    rig_.source.inject(kFrameWidth, kFrameHeight);
    seen->second_take_started.store(rig_.source.wait_for_take_calls(0, 2, 1000ms));
  });
  rig_.gateway.script(GatewayMethod::kStreamStart,
                      {ScriptedResult::fail(fake_driver_error(fakes::kVmbErrorInternalFault))});

  ASSERT_TRUE(wait_for_state(rig_, StreamState::kFaulted));
  EXPECT_FALSE(rig_.status().last_reconciliation.has_value());
  EXPECT_EQ(count_entry(rig_.gateway_calls(), "stream_stop"), 2U);
  EXPECT_EQ(seen->state.load(), StreamState::kStalled)
      << "the failing start was not the stall cycle";
  const std::uint32_t epoch_e = seen->epoch.load();
  EXPECT_GT(epoch_e, cold_epoch) << "the stall cycle opened no new epoch";
  EXPECT_EQ(rig_.status().epoch, epoch_e);

  // The second take proves that the consumer took F before the start failed.
  ASSERT_TRUE(wait_for([&first_done] { return first_done.load(); }));
  EXPECT_TRUE(seen->second_take_started.load())
      << "the consumer made no second take before the start failed";
  ASSERT_TRUE(first.has_value());
  ASSERT_TRUE(first->has_value()) << describe(*first);
  ASSERT_TRUE((*first)->has_value()) << "the consumer got no frame F";
  EXPECT_EQ((**first)->stream_epoch(), epoch_e);
  EXPECT_EQ((**first)->significant_bits(), 8U);

  EXPECT_EQ(rig_.status().state, StreamState::kFaulted);
  EXPECT_FALSE(rig_.source.stats().admission_open);

  const std::uint64_t discarded = rig_.source.stats().discarded_admission;
  rig_.source.inject(kFrameWidth, kFrameHeight);
  EXPECT_EQ(rig_.source.stats().discarded_admission, discarded + 1U);
  std::this_thread::sleep_for(300ms);
  EXPECT_FALSE(second_done.load()) << "the consumer got a frame while admission was closed";

  rig_.gateway.on_stream_start([this] { rig_.source.inject(kFrameWidth, kFrameHeight); });
  const auto image = rig_.get_image();
  ASSERT_TRUE(image.has_value()) << describe(image);
  consumer.join_within(kWaitLimit, "the consumer");
  ASSERT_TRUE(second.has_value());
  ASSERT_TRUE(second->has_value()) << describe(*second);
  ASSERT_TRUE((*second)->has_value()) << "the consumer got no frame after the retry";
  EXPECT_GT((**second)->stream_epoch(), epoch_e);
}

void inject_unclaimed_frames(FakeFrameSource& source)
{
  for (int i = 0; i < 3; ++i) {
    source.inject(kFrameWidth, kFrameHeight);
  }
}

TEST_F(Controller, NoUserStopFails)
{
  rig_.gateway.script(GatewayMethod::kStreamStop,
                      {ScriptedResult::fail(fake_driver_error(fakes::kVmbErrorInternalFault)),
                       ScriptedResult::fail(fake_driver_error(fakes::kVmbErrorInvalidCall))});
  ASSERT_TRUE(rig_.start());

  inject_unclaimed_frames(rig_.source);

  ASSERT_TRUE(wait_for_state(rig_, StreamState::kWedged));
  const ControllerStatus status = rig_.status();
  EXPECT_EQ(status.leases, 0U);
  EXPECT_TRUE(is_error(status.last_error, ErrorDomain::kDriver, fakes::kVmbErrorInternalFault));
  EXPECT_TRUE(
      is_error(status.last_reconciliation, ErrorDomain::kDriver, fakes::kVmbErrorInvalidCall));
  const auto calls = rig_.gateway_calls();
  EXPECT_EQ(count_entry(calls, "stream_stop"), 2U);
  EXPECT_EQ(count_entry(calls, "stream_start"), 0U);
}

TEST_F(Controller, WedgeCleared)
{
  ASSERT_NO_FATAL_FAILURE(enter_wedge(rig_));
  rig_.gateway.script(GatewayMethod::kConnectionStatus, {ScriptedResult::returns(false)});

  ASSERT_TRUE(wait_for_state(rig_, StreamState::kIdle));

  const auto log = rig_.gateway_calls();
  EXPECT_EQ(count_entry(log, "stream_stop"), 2U) << "not exactly one confirmation stop";
  const auto confirmation = nth_entry(log, "stream_stop", 2);
  ASSERT_TRUE(confirmation.has_value());
  ASSERT_GE(*confirmation, 2U);
  EXPECT_EQ(log[*confirmation - 2], "connection_status");
  EXPECT_EQ(log[*confirmation - 1], "connection_status");
  EXPECT_FALSE(rig_.status().last_reconciliation.has_value());

  const auto feed = rig_.open();
  ASSERT_TRUE(feed.has_value()) << describe(feed);
  EXPECT_EQ(rig_.status().state, StreamState::kStreaming);
}

TEST_F(Controller, WedgePollErrorKeepsWedge)
{
  // Arm the timeout before wedge entry so the first poll consumes it.
  rig_.gateway.script(GatewayMethod::kConnectionStatus,
                      {ScriptedResult::fail(fake_gateway_timeout())});
  ASSERT_NO_FATAL_FAILURE(enter_wedge(rig_));
  const auto wedged_at = SteadyClock::now();
  rig_.gateway.script(GatewayMethod::kStreamStop,
                      {ScriptedResult::fail(fake_driver_error(fakes::kVmbErrorInvalidCall))});
  // The next poll limit counts from the confirmation stop, not from the test thread wake.
  const auto stopped_at = std::make_shared<std::atomic<SteadyClock::rep>>(0);
  rig_.gateway.on_stream_stop(
      [stopped_at] { stopped_at->store(SteadyClock::now().time_since_epoch().count()); });

  ASSERT_TRUE(rig_.gateway.wait_for_call_count("stream_stop", 2, kWaitLimit))
      << "no confirmation stop after the change signal";
  const auto at_stop = rig_.gateway_calls();
  const auto confirmation = nth_entry(at_stop, "stream_stop", 2);
  ASSERT_TRUE(confirmation.has_value());
  ASSERT_GE(*confirmation, 2U);
  EXPECT_EQ(nth_entry(at_stop, "connection_status", 1),
            std::optional<std::size_t>{*confirmation - 2})
      << "the confirmation stop did not follow a timeout and then true";
  EXPECT_EQ(nth_entry(at_stop, "connection_status", 2),
            std::optional<std::size_t>{*confirmation - 1});
  ASSERT_TRUE(rig_.gateway.wait_for_call_count("connection_status", 3, kWaitLimit));
  const SteadyClock::time_point stop_time{SteadyClock::duration{stopped_at->load()}};
  EXPECT_LE(SteadyClock::now() - stop_time, kWedgeNextPoll)
      << "no poll within 300 ms after the failed confirmation stop";
  EXPECT_GE(stop_time - wedged_at, kTwoPollPeriods - kTolerance)
      << "a wedge poll came before its 250 ms period";
  std::this_thread::sleep_for(kLiveWedgeTime);

  const auto log = rig_.gateway_calls();
  EXPECT_EQ(count_entry(log, "stream_stop"), 2U) << "a second stop followed the change signal";
  EXPECT_EQ(count_entry(log, "stream_start"), 1U);
  const ControllerStatus status = rig_.status();
  EXPECT_EQ(status.state, StreamState::kWedged);
  EXPECT_TRUE(
      is_error(status.last_reconciliation, ErrorDomain::kDriver, fakes::kVmbErrorInvalidCall));
  EXPECT_TRUE(is_error(status.last_error, ErrorDomain::kGateway, fakes::kGatewayResponseTimeout));
}

TEST_F(Controller, WedgeConfirmMinus3)
{
  ASSERT_NO_FATAL_FAILURE(enter_wedge(rig_));
  rig_.gateway.script(GatewayMethod::kStreamStop,
                      {ScriptedResult::fail(fake_driver_error(fakes::kVmbErrorNotFound))});
  rig_.gateway.script(GatewayMethod::kConnectionStatus, {ScriptedResult::returns(false)});

  ASSERT_TRUE(rig_.gateway.wait_for_call_count("stream_stop", 2, kWaitLimit))
      << "no confirmation stop after the change signal";
  const std::size_t polls = count_entry(rig_.gateway.calls(), "connection_status");
  ASSERT_TRUE(rig_.gateway.wait_for_call_count("connection_status", polls + 1, kWaitLimit));
  ControllerStatus status = rig_.status();
  EXPECT_EQ(status.state, StreamState::kWedged) << "the -3 went to the outage rules";
  EXPECT_EQ(count_entry(rig_.gateway_calls(), "stream_stop"), 2U);
  EXPECT_TRUE(is_error(status.last_reconciliation, ErrorDomain::kDriver, fakes::kVmbErrorNotFound));
  EXPECT_TRUE(is_error(status.last_error, ErrorDomain::kGateway, fakes::kGatewayResponseTimeout));

  rig_.gateway.script(GatewayMethod::kConnectionStatus, {ScriptedResult::returns(false)});
  ASSERT_TRUE(wait_for_state(rig_, StreamState::kIdle));
  EXPECT_EQ(count_entry(rig_.gateway_calls(), "stream_stop"), 3U);
  status = rig_.status();
  EXPECT_FALSE(status.last_reconciliation.has_value());
}

// Enough results that the state holds while the checks run.
constexpr std::size_t kHeldResults = 8;
constexpr std::chrono::milliseconds kOutageReport{400};

void expect_silence_to(Rig& rig, const ScriptedResult& result, StreamState expected)
{
  rig.gateway.script(GatewayMethod::kConnectionStatus,
                     std::vector<ScriptedResult>(kHeldResults, result));
  rig.gateway.on_stream_start([&rig] { rig.source.inject(kFrameWidth, kFrameHeight); });
  ASSERT_TRUE(rig.start());
  auto feed = rig.open(FeedOptions{.capacity = 2});
  const auto opened_at = SteadyClock::now();
  ASSERT_TRUE(feed.has_value()) << describe(feed);
  const std::uint64_t cleared_before = feed->stats().frames_cleared;

  ASSERT_TRUE(wait_for_state(rig, expected, kOutageReport * 2));
  EXPECT_LT(SteadyClock::now() - opened_at, kOutageReport);
  EXPECT_GT(feed->stats().frames_cleared, cleared_before);
  const auto taken = feed->try_take();
  ASSERT_TRUE(taken.has_value()) << describe(taken);
  EXPECT_FALSE(taken->has_value());
  EXPECT_EQ(rig.status().leases, 1U);
}

TEST_F(Controller, SilenceToOutage)
{
  expect_silence_to(rig_, ScriptedResult::returns(false), StreamState::kOutage);
}

TEST_F(Controller, ConnectionUnknown)
{
  expect_silence_to(
      rig_, ScriptedResult::fail(fake_gateway_timeout()), StreamState::kConnectionUnknown);
}

TEST_F(Controller, RequestDuringOutage)
{
  // Four false replies cover 500 ms. The next request leads poll five by about 200 ms.
  constexpr std::size_t kFalseReplies = 4;
  constexpr std::chrono::milliseconds kAfterPoll{50};
  constexpr std::chrono::milliseconds kOutageDeadline{500};
  rig_.gateway.script(GatewayMethod::kConnectionStatus,
                      std::vector<ScriptedResult>(kFalseReplies, ScriptedResult::returns(false)));
  ASSERT_TRUE(rig_.start());
  const auto feed = rig_.open();
  ASSERT_TRUE(feed.has_value()) << describe(feed);
  ASSERT_TRUE(wait_for_state(rig_, StreamState::kOutage));

  const auto before = rig_.gateway_calls();
  const auto asked_at = SteadyClock::now();
  const auto image = rig_.get_image(GetImageOptions{.deadline = kOutageDeadline});
  expect_about(SteadyClock::now() - asked_at, kOutageDeadline);
  const auto after = rig_.gateway_calls();
  EXPECT_TRUE(is_code(image, AcquisitionCode::kDeadlinePassed)) << describe(image);
  EXPECT_TRUE(rig_.source.wait_for_take_calls(1, 1, kTolerance))
      << "the first get_image did not attach in kOutage";
  ASSERT_GE(after.size(), before.size());
  for (std::size_t i = 0; i < before.size(); ++i) {
    EXPECT_EQ(after[i], before[i]);
  }
  for (std::size_t i = before.size(); i < after.size(); ++i) {
    EXPECT_EQ(after[i], "connection_status") << "the request caused a gateway call";
  }
  ASSERT_LE(count_entry(after, "connection_status"), kFalseReplies) << "the script drained early";

  ASSERT_TRUE(rig_.gateway.wait_for_call_count("connection_status", kFalseReplies, kWaitLimit));
  std::this_thread::sleep_for(kAfterPoll);
  ImageCaller reconnected{rig_};
  ASSERT_TRUE(rig_.source.wait_for_take_calls(2, 1, kWaitLimit))
      << "the second get_image did not wait for a frame";
  ASSERT_TRUE(rig_.gateway.wait_for_call_count(std::string{kOpenAdmission}, 2, kWaitLimit))
      << "the reconnect did not open admission";
  rig_.source.inject(kFrameWidth, kFrameHeight);
  reconnected.join_within(kWaitLimit, "the get_image during the reconnect");

  ASSERT_TRUE(reconnected.result().has_value());
  ASSERT_TRUE(reconnected.result()->has_value()) << describe(*reconnected.result());
  EXPECT_EQ((*reconnected.result())->stream_epoch(), 2U);
  const auto log = rig_.gateway_calls();
  EXPECT_EQ(count_entry(log, "stream_start"), 1U);
  EXPECT_EQ(count_entry(log, "stream_stop"), 0U);
  const auto full = rig_.gateway.calls();
  const auto reconnect_poll = nth_entry(full, "connection_status", kFalseReplies + 1);
  ASSERT_TRUE(reconnect_poll.has_value());
  const auto second_subscribe = last_entry_before(full, "source subscribe 1", full.size());
  ASSERT_TRUE(second_subscribe.has_value());
  EXPECT_LT(*second_subscribe, *reconnect_poll)
      << "the second get_image attached after the reconnect";
}

TEST_F(Controller, ReconnectNewEpoch)
{
  constexpr std::chrono::milliseconds kEpochOneSpan{10};
  rig_.gateway.script(GatewayMethod::kConnectionStatus, {ScriptedResult::returns(false)});
  ASSERT_TRUE(rig_.start());
  auto feed = rig_.open();
  ASSERT_TRUE(feed.has_value()) << describe(feed);
  const std::int64_t epoch_one_boundary = rig_.clock.realtime_ns();
  rig_.clock.advance(kEpochOneSpan);
  ASSERT_TRUE(wait_for_state(rig_, StreamState::kOutage));
  // A stamp halfway through the 10 ms advance passes only the first boundary.
  const std::int64_t old_stamp =
      epoch_one_boundary + std::chrono::nanoseconds{kEpochOneSpan / 2}.count();

  ASSERT_TRUE(rig_.gateway.wait_for_call_count(std::string{kOpenAdmission}, 2, kWaitLimit))
      << "the reconnect did not open admission";
  const std::uint64_t discarded = rig_.source.stats().discarded_admission;
  rig_.source.inject(kFrameWidth, kFrameHeight, old_stamp);
  EXPECT_EQ(rig_.source.stats().discarded_admission, discarded + 1U)
      << "a frame of the old epoch passed the boundary";
  rig_.source.inject(kFrameWidth, kFrameHeight);
  const auto taken = feed->take(1000ms);
  ASSERT_TRUE(taken.has_value()) << describe(taken);
  ASSERT_TRUE(taken->has_value()) << "no frame after the reconnect";
  EXPECT_EQ((*taken)->stream_epoch(), 2U);
  EXPECT_TRUE(wait_for_state(rig_, StreamState::kStreaming));

  const auto log = rig_.gateway.calls();
  const auto reopened = nth_entry(log, kOpenAdmission, 2);
  ASSERT_TRUE(reopened.has_value());
  const auto poll = last_entry_before(log, "connection_status", *reopened);
  ASSERT_TRUE(poll.has_value());
  EXPECT_EQ(entries_between(log, *poll, *reopened),
            joined({readback_calls(), {"source matched_publishers"}}));
  EXPECT_EQ(count_entry(log, "stream_start"), 1U);
  EXPECT_EQ(count_entry(log, "stream_stop"), 0U);
}

TEST_F(Controller, ReconnectProfileChanged)
{
  rig_.gateway.script(GatewayMethod::kConnectionStatus, {ScriptedResult::returns(false)});
  ASSERT_TRUE(rig_.start());
  const auto feed = rig_.open();
  ASSERT_TRUE(feed.has_value()) << describe(feed);
  ASSERT_TRUE(wait_for_state(rig_, StreamState::kOutage));
  rig_.gateway.set_float("ExposureTime", 5000.0);

  ASSERT_TRUE(rig_.gateway.wait_for_call_count("stream_start", 2, kWaitLimit))
      << "the reconnect did not restart the stream";

  const auto log = rig_.gateway.calls();
  const auto restart = nth_entry(log, "stream_start", 2);
  ASSERT_TRUE(restart.has_value());
  const auto poll = last_entry_before(log, "connection_status", *restart);
  ASSERT_TRUE(poll.has_value());
  EXPECT_EQ(entries_between(log, *poll, *restart),
            joined({readback_calls(),
                    {"stream_stop", "float_set ExposureTime 4999.455"},
                    readback_calls(),
                    {"source matched_publishers", std::string{kOpenAdmission}}}));
}

void expect_reconnect_fallback(Rig& rig, std::chrono::milliseconds threshold)
{
  struct OpenTimes {
    std::mutex mutex;
    std::vector<SteadyClock::time_point> times;
  };
  // The worker can call this after the test body, so it owns its record.
  const auto opens = std::make_shared<OpenTimes>();
  rig.source.on_open_admission([opens](EpochStart) {
    const std::lock_guard lock{opens->mutex};
    opens->times.push_back(SteadyClock::now());
  });
  rig.gateway.script(GatewayMethod::kConnectionStatus, {ScriptedResult::returns(false)});
  ASSERT_TRUE(rig.start());
  auto feed = rig.open();
  ASSERT_TRUE(feed.has_value()) << describe(feed);

  ASSERT_TRUE(rig.gateway.wait_for_call_count("stream_start", 2, kWaitLimit + threshold * 3))
      << "no fallback start after the reconnect";

  const auto log = rig.gateway.calls();
  const auto reopened = nth_entry(log, kOpenAdmission, 2);
  const auto restart = nth_entry(log, "stream_start", 2);
  ASSERT_TRUE(reopened.has_value());
  ASSERT_TRUE(restart.has_value());
  EXPECT_EQ(entries_between(log, *reopened, *restart),
            joined({{"source close_admission"},
                    readback_calls(),
                    {"source matched_publishers", std::string{kOpenAdmission}}}));
  {
    const std::lock_guard lock{opens->mutex};
    ASSERT_GE(opens->times.size(), 3U);
    expect_about(opens->times[2] - opens->times[1], threshold);
  }

  rig.source.inject(kFrameWidth, kFrameHeight);
  const auto taken = feed->take(1000ms);
  ASSERT_TRUE(taken.has_value()) << describe(taken);
  ASSERT_TRUE(taken->has_value()) << "no frame after the fallback start";
  EXPECT_EQ((*taken)->stream_epoch(), 3U);
  EXPECT_EQ(count_entry(rig.gateway_calls(), "stream_stop"), 0U);
}

TEST_F(Controller, ReconnectNoRestart)
{
  // The 250 ms fallback ties the next poll. The 500 ms fallback exposes an extra poll.
  ASSERT_NO_FATAL_FAILURE(expect_reconnect_fallback(rig_, 250ms));
  constexpr double kTenHz = 10.0;
  Rig slow{kTenHz};
  ASSERT_NO_FATAL_FAILURE(expect_reconnect_fallback(slow, 500ms));
}

TEST_F(Controller, Stall)
{
  ASSERT_TRUE(rig_.start());
  auto feed = rig_.open();
  ASSERT_TRUE(feed.has_value()) << describe(feed);

  ASSERT_TRUE(rig_.gateway.wait_for_call_count("stream_start", 2, kWaitLimit))
      << "no stall cycle after silence";
  ASSERT_TRUE(wait_for_state(rig_, StreamState::kStalled));
  const auto at_cycle = rig_.gateway.calls();
  const auto first_start = find_entry(at_cycle, "stream_start");
  ASSERT_TRUE(first_start.has_value());
  EXPECT_EQ(entries_between(at_cycle, *first_start, at_cycle.size()),
            joined({{"source close_admission", "connection_status", "stream_stop"},
                    readback_calls(),
                    {"source matched_publishers", std::string{kOpenAdmission}, "stream_start"}}));

  std::this_thread::sleep_for(kStallQuietTime);
  EXPECT_EQ(rig_.gateway.calls(), at_cycle) << "continued silence caused more calls";
  EXPECT_EQ(rig_.status().state, StreamState::kStalled);

  rig_.source.inject(kFrameWidth, kFrameHeight);
  const auto taken = feed->take(1000ms);
  ASSERT_TRUE(taken.has_value()) << describe(taken);
  ASSERT_TRUE(taken->has_value()) << "the late frame did not reach the feed";
  EXPECT_EQ((*taken)->stream_epoch(), 2U);
  EXPECT_TRUE(wait_for_state(rig_, StreamState::kStreaming));
}

TEST_F(Controller, FaultedRetry)
{
  rig_.gateway.script(GatewayMethod::kConnectionStatus, {ScriptedResult::returns(false)});
  ASSERT_TRUE(rig_.start());
  auto feed = rig_.open();
  ASSERT_TRUE(feed.has_value()) << describe(feed);
  ASSERT_TRUE(wait_for_state(rig_, StreamState::kOutage));
  rig_.gateway.set_float("ExposureTime", 5000.0);
  rig_.gateway.script(GatewayMethod::kFeatureFloatSet, "ExposureTime", {ScriptedResult::ignore()});

  ASSERT_TRUE(wait_for_state(rig_, StreamState::kFaulted));
  const ControllerStatus status = rig_.status();
  ASSERT_TRUE(status.last_error.has_value());
  EXPECT_TRUE(is_acquisition(*status.last_error, AcquisitionCode::kProfileMismatch))
      << status.last_error->text();
  EXPECT_EQ(status.leases, 1U);
  const auto taken = feed->try_take();
  EXPECT_TRUE(taken.has_value()) << "the feed closed at the fault: " << describe(taken);

  rig_.gateway.on_stream_start([this] { rig_.source.inject(kFrameWidth, kFrameHeight); });
  const auto image = rig_.get_image();

  ASSERT_TRUE(image.has_value()) << describe(image);
  EXPECT_EQ(rig_.status().state, StreamState::kStreaming);
  EXPECT_EQ(rig_.gateway.float_value("ExposureTime"), std::optional<double>{4999.455});
  EXPECT_EQ(count_entry(rig_.gateway_calls(), "stream_start"), 2U);
}

TEST_F(Controller, NoUserStreamStopped)
{
  constexpr std::chrono::milliseconds kStopLimit{200};
  ASSERT_TRUE(rig_.start());

  inject_unclaimed_frames(rig_.source);

  EXPECT_TRUE(rig_.gateway.wait_for_call("stream_stop", kStopLimit))
      << "no stream_stop for a stream with no user";
  EXPECT_TRUE(wait_for_state(rig_, StreamState::kIdle));
  EXPECT_EQ(count_entry(rig_.gateway_calls(), "stream_start"), 0U);
}

TEST_F(Controller, Linger)
{
  constexpr std::chrono::milliseconds kFramePeriod{10};
  Rig rig{options_with_linger(kLingerDuration)};
  ASSERT_TRUE(rig.start());
  auto feed = rig.open();
  ASSERT_TRUE(feed.has_value()) << describe(feed);
  // Start frames after open to avoid a no-user stop and prevent silence during linger.
  std::atomic<bool> feeding{true};
  LimitedThread camera{
      [&rig, &feeding, kFramePeriod] { feed_frames(rig, feeding, kFramePeriod); }};

  feed->close();
  ASSERT_TRUE(wait_for_leases(rig, 0U));
  std::this_thread::sleep_for(kLingerImageDelay);

  const auto image = rig.get_image();
  const auto returned_at = SteadyClock::now();

  ASSERT_TRUE(image.has_value()) << describe(image);
  const auto at_return = rig.gateway_calls();
  EXPECT_EQ(count_entry(at_return, "stream_start"), 1U);
  EXPECT_EQ(count_entry(at_return, "stream_stop"), 0U) << "the linger stopped the stream";

  EXPECT_TRUE(rig.gateway.wait_for_call("stream_stop", kWaitLimit));
  expect_about(SteadyClock::now() - returned_at, kLingerDuration);
  feeding.store(false);
  camera.join_within(kWaitLimit, "the frame thread");
  EXPECT_EQ(count_entry(rig.gateway_calls(), "stream_start"), 1U);
}

}  // namespace
}  // namespace venimapping::camera::test_support
