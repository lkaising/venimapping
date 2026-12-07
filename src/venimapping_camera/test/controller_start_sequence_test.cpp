// -----------------------------------------------------------------------------
//  Filename: controller_start_sequence_test.cpp
//
//  Purpose:  Tests the controller start sequence: the readback, the corrective writes, the
//            format gate, the match wait, and the admission order.
//
//  Copyright (C) 2026 Logan Kaising.  All rights reserved.
// -----------------------------------------------------------------------------

#include <algorithm>

#include "controller_test_support.hpp"

namespace venimapping::camera::test_support {
namespace {

using namespace std::chrono_literals;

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

}  // namespace
}  // namespace venimapping::camera::test_support
