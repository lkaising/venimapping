// -----------------------------------------------------------------------------
//  Filename: frame_fanout_test.cpp
//
//  Purpose:  Tests the sequence, admission, epoch, queue, close, hold, and thread rules
//            of the frame fan-out.
//
//  Copyright (C) 2026 Logan Kaising.  All rights reserved.
// -----------------------------------------------------------------------------

#include <gtest/gtest.h>

#include <algorithm>
#include <atomic>
#include <chrono>
#include <cstddef>
#include <cstdint>
#include <memory>
#include <optional>
#include <span>
#include <string>
#include <thread>
#include <utility>
#include <vector>

#include "fakes/test_clock.hpp"
#include "frame_support/frame_fanout.hpp"
#include "venimapping_camera/frame_source.hpp"
#include "venimapping_camera/image_frame.hpp"
#include "venimapping_camera/types/acquisition_error.hpp"

namespace venimapping::camera {
namespace {

using fakes::TestClock;
using frame_support::FrameFanout;
using namespace std::chrono_literals;

using FrameResult = Expected<std::optional<ImageFrame>>;

constexpr std::uint32_t kWidth = 4;
constexpr std::uint32_t kHeight = 2;
constexpr std::uint32_t kStep = 4;
// The camera clock read about 12673 s since its power-up when use_ros_time was false.
constexpr std::int64_t kCameraClockStampNs = 12'673'000'000'000;
constexpr std::int64_t kStampBasisLimitNs = 1'000'000'000;

ImageFrameFields make_fields(std::uint32_t width, std::int64_t stamp)
{
  ImageFrameFields fields;
  fields.width = width;
  fields.height = kHeight;
  fields.step = kStep;
  fields.encoding = "mono8";
  fields.tf_frame = "camera_optical_frame";
  fields.host_stamp_ns = stamp;
  return fields;
}

void inject_at(FrameFanout& fanout, std::int64_t stamp, std::uint32_t width = kWidth)
{
  auto payload = std::make_shared<std::vector<std::byte>>(std::size_t{kStep} * kHeight);
  const std::span<const std::byte> pixels{payload->data(), payload->size()};
  fanout.on_message(std::move(payload), make_fields(width, stamp), pixels);
}

// Advances first, so the stamp is above each boundary that was read before the call.
void inject(FrameFanout& fanout, TestClock& clock, std::uint32_t width = kWidth)
{
  clock.advance(1ms);
  inject_at(fanout, clock.realtime_ns(), width);
}

std::unique_ptr<FrameSubscription> subscribe(FrameFanout& fanout, std::size_t capacity)
{
  SubscribeOptions options;
  options.capacity = capacity;
  auto result = fanout.subscribe(options);
  if (!result.has_value()) {
    ADD_FAILURE() << "subscribe failed: " << result.error().text();
    return nullptr;
  }
  return std::move(*result);
}

std::optional<ImageFrame> try_take_frame(FrameSubscription& subscription)
{
  auto result = subscription.try_take();
  if (!result.has_value()) {
    ADD_FAILURE() << "try_take failed: " << result.error().text();
    return std::nullopt;
  }
  return std::move(*result);
}

bool is_error(const std::optional<FrameResult>& result, AcquisitionCode code)
{
  return result.has_value() && !result->has_value() && is_acquisition(result->error(), code);
}

// Each poll has the TestClock limit, so a broken case fails and does not hang.
template <typename Ready>
bool wait_for(Ready ready)
{
  const auto give_up = std::chrono::steady_clock::now() + TestClock::kWaitLimit;
  while (!ready()) {
    if (std::chrono::steady_clock::now() >= give_up) {
      return false;
    }
    std::this_thread::sleep_for(1ms);
  }
  return true;
}

TEST(Fanout, SequenceFromOne)
{
  TestClock clock;
  FrameFanout fanout{clock};
  const auto subscription = subscribe(fanout, 4);
  ASSERT_NE(subscription, nullptr);
  static_cast<void>(fanout.open_admission(8));

  inject(fanout, clock);
  inject(fanout, clock);
  const auto first = try_take_frame(*subscription);
  const auto second = try_take_frame(*subscription);
  ASSERT_TRUE(first.has_value());
  ASSERT_TRUE(second.has_value());
  EXPECT_EQ(first->receive_seq(), 1U);
  EXPECT_EQ(second->receive_seq(), 2U);

  // A queue linked after earlier pushes shows a per-subscription number, which would start at 1.
  const auto later = subscribe(fanout, 4);
  ASSERT_NE(later, nullptr);

  inject(fanout, clock, 0);  // layout discard, takes number 3
  inject(fanout, clock);
  const auto fourth = try_take_frame(*subscription);
  const auto later_fourth = try_take_frame(*later);
  ASSERT_TRUE(fourth.has_value());
  ASSERT_TRUE(later_fourth.has_value());
  EXPECT_EQ(fourth->receive_seq(), 4U);
  EXPECT_EQ(later_fourth->receive_seq(), 4U);

  fanout.close_admission();
  inject(fanout, clock);  // admission discard, takes number 5
  static_cast<void>(fanout.open_admission(8));
  inject(fanout, clock);
  const auto sixth = try_take_frame(*subscription);
  const auto later_sixth = try_take_frame(*later);
  ASSERT_TRUE(sixth.has_value());
  ASSERT_TRUE(later_sixth.has_value());
  EXPECT_EQ(sixth->receive_seq(), 6U);
  EXPECT_EQ(later_sixth->receive_seq(), 6U);

  const FrameSourceStats stats = fanout.stats();
  EXPECT_EQ(stats.frames_received, 6U);
  EXPECT_EQ(stats.frames_admitted, 4U);
  EXPECT_EQ(stats.discarded_layout, 1U);
  EXPECT_EQ(stats.discarded_admission, 1U);
  EXPECT_EQ(subscription->stats().frames_delivered, 4U);
  EXPECT_EQ(later->stats().frames_delivered, 2U);
}

TEST(Fanout, ClosedAdmissionDiscards)
{
  TestClock clock;
  FrameFanout fanout{clock};
  const auto subscription = subscribe(fanout, 1);
  ASSERT_NE(subscription, nullptr);

  inject(fanout, clock);

  const FrameSourceStats stats = fanout.stats();
  EXPECT_EQ(stats.frames_received, 1U);
  EXPECT_EQ(stats.discarded_admission, 1U);
  EXPECT_EQ(stats.frames_admitted, 0U);
  EXPECT_EQ(stats.current_epoch, 0U);
  EXPECT_FALSE(stats.admission_open);
  EXPECT_FALSE(stats.last_admitted.has_value());

  const auto taken = subscription->take(0ms);
  ASSERT_TRUE(taken.has_value());
  EXPECT_FALSE(taken->has_value());
  EXPECT_FALSE(try_take_frame(*subscription).has_value());
  EXPECT_EQ(subscription->stats().frames_delivered, 0U);
}

TEST(Fanout, BoundaryDiscards)
{
  TestClock clock;
  FrameFanout fanout{clock};
  const auto subscription = subscribe(fanout, 1);
  ASSERT_NE(subscription, nullptr);
  const std::int64_t realtime_at_open = clock.realtime_ns();
  const EpochStart epoch = fanout.open_admission(8);
  EXPECT_EQ(epoch.boundary_ns, realtime_at_open);

  inject_at(fanout, epoch.boundary_ns - 1);
  EXPECT_EQ(fanout.stats().discarded_admission, 1U);
  EXPECT_FALSE(try_take_frame(*subscription).has_value());

  inject_at(fanout, epoch.boundary_ns);
  EXPECT_EQ(fanout.stats().discarded_admission, 2U);
  EXPECT_FALSE(try_take_frame(*subscription).has_value());

  inject_at(fanout, epoch.boundary_ns + 1);
  const auto frame = try_take_frame(*subscription);
  ASSERT_TRUE(frame.has_value());
  EXPECT_EQ(frame->host_stamp_ns(), epoch.boundary_ns + 1);
  EXPECT_EQ(fanout.stats().discarded_admission, 2U);
  EXPECT_EQ(fanout.stats().frames_admitted, 1U);
}

TEST(Fanout, StampBasisDiscards)
{
  TestClock clock;
  FrameFanout fanout{clock};
  const auto subscription = subscribe(fanout, 1);
  ASSERT_NE(subscription, nullptr);
  // No advance in this case, so the boundary and each realtime read are the same value.
  const EpochStart epoch = fanout.open_admission(8);
  const std::int64_t now = epoch.boundary_ns;

  inject_at(fanout, kCameraClockStampNs);              // number 1, stamp basis
  inject_at(fanout, now + kStampBasisLimitNs + 1);     // number 2, stamp basis
  inject_at(fanout, now - kStampBasisLimitNs - 1);     // number 3, stamp basis
  inject_at(fanout, now - kStampBasisLimitNs);         // number 4, passes, then admission
  inject_at(fanout, now + kStampBasisLimitNs);         // number 5, admitted

  const FrameSourceStats stats = fanout.stats();
  EXPECT_EQ(stats.frames_received, 5U);
  EXPECT_EQ(stats.discarded_stamp_basis, 3U);
  EXPECT_EQ(stats.discarded_admission, 1U);
  EXPECT_EQ(stats.frames_admitted, 1U);

  // The admitted number shows that each stamp-basis discard took its own number.
  const auto frame = try_take_frame(*subscription);
  ASSERT_TRUE(frame.has_value());
  EXPECT_EQ(frame->receive_seq(), 5U);
  EXPECT_EQ(frame->host_stamp_ns(), now + kStampBasisLimitNs);
  EXPECT_FALSE(try_take_frame(*subscription).has_value());
}

TEST(Fanout, EpochAndBits)
{
  TestClock clock;
  FrameFanout fanout{clock};
  const auto subscription = subscribe(fanout, 4);
  ASSERT_NE(subscription, nullptr);

  const EpochStart first = fanout.open_admission(8);
  EXPECT_EQ(first.epoch, 1U);
  inject(fanout, clock);
  const auto first_frame = try_take_frame(*subscription);
  ASSERT_TRUE(first_frame.has_value());
  EXPECT_EQ(first_frame->stream_epoch(), 1U);
  EXPECT_EQ(first_frame->significant_bits(), std::uint8_t{8});

  clock.advance(1ms);
  const EpochStart second = fanout.open_admission(12);
  EXPECT_EQ(second.epoch, 2U);
  EXPECT_GT(second.boundary_ns, first.boundary_ns);
  inject(fanout, clock);
  const auto second_frame = try_take_frame(*subscription);
  ASSERT_TRUE(second_frame.has_value());
  EXPECT_EQ(second_frame->stream_epoch(), 2U);
  EXPECT_EQ(second_frame->significant_bits(), std::uint8_t{12});

  const FrameSourceStats stats = fanout.stats();
  EXPECT_EQ(stats.current_epoch, 2U);
  EXPECT_TRUE(stats.admission_open);
}

TEST(Fanout, DropOldest)
{
  TestClock clock;
  FrameFanout fanout{clock};
  const auto subscription = subscribe(fanout, 2);
  ASSERT_NE(subscription, nullptr);
  static_cast<void>(fanout.open_admission(8));

  inject(fanout, clock);
  inject(fanout, clock);

  // A push that waits for space would block the pulling thread for ever, so the
  // push into the full queue runs on a producer thread with a deadline.
  std::atomic<bool> pushed{false};
  std::jthread producer{[&] {
    inject(fanout, clock);
    pushed.store(true);
  }};
  const bool returned = wait_for([&] { return pushed.load(); });
  if (!returned) {
    // The close clears the queue, so a producer that waits for space can return.
    subscription->close();
  }
  producer.join();
  ASSERT_TRUE(returned) << "the push into the full queue did not return";

  const auto oldest_kept = try_take_frame(*subscription);
  const auto newest = try_take_frame(*subscription);
  ASSERT_TRUE(oldest_kept.has_value());
  ASSERT_TRUE(newest.has_value());
  EXPECT_EQ(oldest_kept->receive_seq(), 2U);
  EXPECT_EQ(newest->receive_seq(), 3U);
  EXPECT_FALSE(try_take_frame(*subscription).has_value());

  const FrameSubscriptionStats stats = subscription->stats();
  EXPECT_EQ(stats.queue_evictions, 1U);
  EXPECT_EQ(stats.frames_delivered, 3U);
}

TEST(Fanout, CapacityRange)
{
  TestClock clock;
  FrameFanout fanout{clock};

  for (const std::size_t capacity : {std::size_t{0}, std::size_t{5}}) {
    SubscribeOptions options;
    options.capacity = capacity;
    const auto result = fanout.subscribe(options);
    ASSERT_FALSE(result.has_value()) << "capacity " << capacity;
    EXPECT_TRUE(is_acquisition(result.error(), AcquisitionCode::kInvalidArgument))
        << "capacity " << capacity;
    const std::string supplied = "capacity " + std::to_string(capacity);
    EXPECT_NE(result.error().text().find(supplied), std::string::npos) << result.error().text();
  }
  for (std::size_t capacity = 1; capacity <= 4; ++capacity) {
    SubscribeOptions options;
    options.capacity = capacity;
    const auto result = fanout.subscribe(options);
    EXPECT_TRUE(result.has_value()) << "capacity " << capacity;
  }
}

TEST(Fanout, CloseWakesTake)
{
  TestClock clock;
  FrameFanout fanout{clock};
  const auto subscription = subscribe(fanout, 1);
  ASSERT_NE(subscription, nullptr);

  std::optional<FrameResult> result;
  std::chrono::steady_clock::time_point returned_at;
  std::jthread consumer{[&] {
    auto taken = subscription->take(10s);
    returned_at = std::chrono::steady_clock::now();
    result.emplace(std::move(taken));
  }};

  // A close before the wait starts gives kFeedClosed without a wake, so the close
  // comes only after the pull waits on the queue.
  const bool waiting = wait_for([&] { return fanout.waiting_pulls() == 1; });

  const auto close_at = std::chrono::steady_clock::now();
  subscription->close();
  consumer.join();

  ASSERT_TRUE(waiting) << "the take did not start to wait";
  EXPECT_TRUE(is_error(result, AcquisitionCode::kFeedClosed));
  const auto wake = std::chrono::duration_cast<std::chrono::milliseconds>(returned_at - close_at);
  EXPECT_LT(wake.count(), 50);
}

TEST(Fanout, CloseAdmissionClears)
{
  TestClock clock;
  FrameFanout fanout{clock};
  const auto subscription = subscribe(fanout, 2);
  ASSERT_NE(subscription, nullptr);
  static_cast<void>(fanout.open_admission(8));

  inject(fanout, clock);
  inject(fanout, clock);
  fanout.close_admission();

  EXPECT_FALSE(try_take_frame(*subscription).has_value());
  EXPECT_EQ(subscription->stats().frames_cleared, 2U);
  EXPECT_FALSE(fanout.stats().admission_open);

  // The subscription stays open and gets frames of the next epoch.
  static_cast<void>(fanout.open_admission(8));
  inject(fanout, clock);
  const auto frame = try_take_frame(*subscription);
  ASSERT_TRUE(frame.has_value());
  EXPECT_EQ(frame->stream_epoch(), 2U);
}

TEST(Fanout, WrongThread)
{
  TestClock clock;
  FrameFanout fanout{clock};
  const auto subscription = subscribe(fanout, 1);
  ASSERT_NE(subscription, nullptr);
  static_cast<void>(fanout.open_admission(8));
  inject(fanout, clock);

  const auto own = subscription->try_take();
  ASSERT_TRUE(own.has_value());
  ASSERT_TRUE(own->has_value());

  inject(fanout, clock);
  std::optional<FrameResult> other_take;
  std::optional<FrameResult> other_try_take;
  {
    const std::jthread other{[&] {
      other_take.emplace(subscription->take(100ms));
      other_try_take.emplace(subscription->try_take());
    }};
  }
  EXPECT_TRUE(is_error(other_take, AcquisitionCode::kWrongThread));
  EXPECT_TRUE(is_error(other_try_take, AcquisitionCode::kWrongThread));

  // The bound thread still gets the frame that the other thread could not take.
  const auto frame = try_take_frame(*subscription);
  ASSERT_TRUE(frame.has_value());
  EXPECT_EQ(frame->receive_seq(), 2U);

  // A new thread can get the ID of a finished thread, so the binding must hold
  // after its thread exits. An empty first pull also binds.
  const auto empty_queue = subscribe(fanout, 1);
  ASSERT_NE(empty_queue, nullptr);
  std::optional<FrameResult> first_pull;
  {
    const std::jthread first{[&] { first_pull.emplace(empty_queue->try_take()); }};
  }
  ASSERT_TRUE(first_pull.has_value());
  ASSERT_TRUE(first_pull->has_value());
  EXPECT_FALSE((*first_pull)->has_value());
  std::optional<FrameResult> later_pull;
  {
    const std::jthread later{[&] { later_pull.emplace(empty_queue->try_take()); }};
  }
  EXPECT_TRUE(is_error(later_pull, AcquisitionCode::kWrongThread));
}

TEST(Fanout, SubscribeAfterPush)
{
  TestClock clock;
  FrameFanout fanout{clock};
  static_cast<void>(fanout.open_admission(8));

  inject(fanout, clock);
  const auto subscription = subscribe(fanout, 1);
  ASSERT_NE(subscription, nullptr);
  EXPECT_FALSE(try_take_frame(*subscription).has_value());

  inject(fanout, clock);
  const auto frame = try_take_frame(*subscription);
  ASSERT_TRUE(frame.has_value());
  EXPECT_EQ(frame->receive_seq(), 2U);
  EXPECT_EQ(fanout.stats().frames_admitted, 2U);
  EXPECT_EQ(subscription->stats().frames_delivered, 1U);
}

TEST(Fanout, InFlightPushAfterLink)
{
  TestClock clock;
  FrameFanout fanout{clock};
  static_cast<void>(fanout.open_admission(8));

  // The helper arms its own thread, so the hold cannot miss its first steady_now() call.
  std::jthread helper{[&] {
    clock.arm_hold(std::this_thread::get_id());
    inject(fanout, clock);
  }};
  clock.wait_until_held();

  const std::uint64_t received_at_subscribe = fanout.stats().frames_received;
  const auto subscription = subscribe(fanout, 1);
  clock.release_hold();
  helper.join();
  // An expired hold also lets the push go on, so only this proves that the release ended it.
  EXPECT_FALSE(clock.hold_expired());
  ASSERT_NE(subscription, nullptr);

  const auto frame = try_take_frame(*subscription);
  ASSERT_TRUE(frame.has_value());
  EXPECT_EQ(frame->receive_seq(), 1U);
  EXPECT_LE(frame->receive_seq(), received_at_subscribe);
}

TEST(Fanout, CallbackDuration)
{
  TestClock clock;
  FrameFanout fanout{clock};
  const auto subscription = subscribe(fanout, 1);
  ASSERT_NE(subscription, nullptr);
  static_cast<void>(fanout.open_admission(8));

  for (int i = 0; i < 10; ++i) {
    inject(fanout, clock);
  }

  const FrameSourceStats stats = fanout.stats();
  EXPECT_EQ(stats.frames_received, 10U);
  EXPECT_GT(stats.callback_ns_total, 0U);
  EXPECT_GT(stats.callback_ns_max, 0U);
  EXPECT_GE(stats.callback_ns_total, stats.callback_ns_max);

  // Only on_message reads steady_now() here, twice per callback, so the reads give
  // each measured interval. A total that holds the maximum fails the sum check.
  const auto reads = clock.steady_reads();
  ASSERT_EQ(reads.size(), 20U);
  std::uint64_t sum = 0;
  std::uint64_t longest = 0;
  for (std::size_t i = 0; i < reads.size(); i += 2) {
    const auto interval =
        std::chrono::duration_cast<std::chrono::nanoseconds>(reads[i + 1] - reads[i]).count();
    ASSERT_GE(interval, 0);
    sum += static_cast<std::uint64_t>(interval);
    longest = std::max(longest, static_cast<std::uint64_t>(interval));
  }
  EXPECT_EQ(stats.callback_ns_total, sum);
  EXPECT_EQ(stats.callback_ns_max, longest);
}

TEST(Fanout, SourceGone)
{
  TestClock clock;
  auto fanout = std::make_unique<FrameFanout>(clock);
  const auto subscription = subscribe(*fanout, 2);
  ASSERT_NE(subscription, nullptr);
  static_cast<void>(fanout->open_admission(8));
  inject(*fanout, clock);

  // Linked after the push, so its queue is empty and its pull waits at teardown.
  const auto waiting_subscription = subscribe(*fanout, 1);
  ASSERT_NE(waiting_subscription, nullptr);
  std::optional<FrameResult> waited;
  std::chrono::steady_clock::time_point returned_at;
  std::jthread consumer{[&] {
    auto taken = waiting_subscription->take(10s);
    returned_at = std::chrono::steady_clock::now();
    waited.emplace(std::move(taken));
  }};
  // A teardown before the wait starts gives kFeedClosed without a wake.
  const bool waiting = wait_for([&] { return fanout->waiting_pulls() == 1; });

  const auto teardown_at = std::chrono::steady_clock::now();
  fanout.reset();
  consumer.join();

  ASSERT_TRUE(waiting) << "the take did not start to wait";
  EXPECT_TRUE(is_error(waited, AcquisitionCode::kFeedClosed));
  const auto wake =
      std::chrono::duration_cast<std::chrono::milliseconds>(returned_at - teardown_at);
  EXPECT_LT(wake.count(), 50);

  std::optional<FrameResult> taken;
  taken.emplace(subscription->take(100ms));
  EXPECT_TRUE(is_error(taken, AcquisitionCode::kFeedClosed));
  std::optional<FrameResult> try_taken;
  try_taken.emplace(subscription->try_take());
  EXPECT_TRUE(is_error(try_taken, AcquisitionCode::kFeedClosed));

  subscription->close();

  const FrameSubscriptionStats stats = subscription->stats();
  EXPECT_EQ(stats.frames_delivered, 1U);
  EXPECT_EQ(stats.frames_cleared, 1U);
}

}  // namespace
}  // namespace venimapping::camera
