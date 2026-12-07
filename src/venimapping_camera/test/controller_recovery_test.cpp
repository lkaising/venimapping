// -----------------------------------------------------------------------------
//  Filename: controller_recovery_test.cpp
//
//  Purpose:  Tests the controller start and stop failure recovery and the wedge.
//
//  Copyright (C) 2026 Logan Kaising.  All rights reserved.
// -----------------------------------------------------------------------------

#include "controller_test_support.hpp"

namespace venimapping::camera::test_support {
namespace {

using namespace std::chrono_literals;

// A start that fails with a driver code, then a reconciliation stop that succeeds. The
// stop runs before feed_open returns.
void expect_start_fail_reconciled(Rig& rig, std::int32_t code)
{
  // The reconciliation stop waits for this gate. A controller that answers before the stop
  // ends returns while the gate is still closed.
  const auto stop_gate = std::make_shared<Gate>();
  rig.gateway.on_stream_stop([stop_gate] {
    if (!stop_gate->wait_for(kWaitLimit)) {
      ADD_FAILURE() << "the stream_stop gate did not open";
    }
  });
  rig.gateway.script(GatewayMethod::kStreamStart, {ScriptedResult::fail(fake_driver_error(code))});
  ASSERT_TRUE(rig.start());

  std::optional<Expected<Feed>> feed;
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

}  // namespace
}  // namespace venimapping::camera::test_support
