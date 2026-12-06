// -----------------------------------------------------------------------------
//  Filename: fake_frame_source.hpp
//
//  Purpose:  Declares the fake frame source over the real fan-out, with take hooks on
//            each subscription.
//
//  Copyright (C) 2026 Logan Kaising.  All rights reserved.
// -----------------------------------------------------------------------------

#pragma once

#include <atomic>
#include <chrono>
#include <cstddef>
#include <cstdint>
#include <functional>
#include <memory>
#include <optional>
#include <string>
#include <vector>

#include "frame_support/frame_fanout.hpp"
#include "test_clock.hpp"
#include "venimapping_camera/frame_source.hpp"

namespace venimapping::camera::fakes {

// The hook state that each subscription decorator shares with the fake, so the
// decorator and its stats stay valid after the fake is gone.
struct SubscriptionHooks;

// Holds a real FrameFanout, so the fake and the adapter share one admission code path.
class FakeFrameSource final : public FrameSource {
 public:
  // The clock must outlive the fake.
  explicit FakeFrameSource(TestClock& clock);
  ~FakeFrameSource() override;

  FakeFrameSource(const FakeFrameSource&) = delete;
  FakeFrameSource(FakeFrameSource&&) = delete;
  FakeFrameSource& operator=(const FakeFrameSource&) = delete;
  FakeFrameSource& operator=(FakeFrameSource&&) = delete;

  // Without a stamp: clock.advance(1 ms), then stamp with clock.realtime_ns(). The stamp
  // is then above each boundary read before the call, so the frame is not discarded.
  void inject(std::uint32_t width,
              std::uint32_t height,
              std::optional<std::int64_t> host_stamp_ns = std::nullopt);
  void set_matched_publishers(std::size_t n);
  [[nodiscard]] std::size_t subscriptions_opened() const;
  // Stats of subscription i, also after it closed. Zeros for a subscription not opened.
  [[nodiscard]] FrameSubscriptionStats subscription_stats(std::size_t i) const;

  // Take hooks on subscription i, in the order of subscribe calls. Each call counts when
  // it starts, before a hold.
  [[nodiscard]] bool wait_for_take_calls(std::size_t i,
                                         std::size_t n,
                                         std::chrono::milliseconds limit) const;
  [[nodiscard]] std::vector<std::uint64_t> taken_seqs(std::size_t i) const;
  // Applies also to a subscription that opens later.
  void arm_take_hold(std::size_t i);
  [[nodiscard]] bool wait_until_take_held(std::size_t i, std::chrono::milliseconds limit) const;
  void release_take_hold(std::size_t i);

  // Runs after the forward of open_admission, on the calling thread.
  void on_open_admission(std::function<void(EpochStart)> callback);

  // Each FrameSource call sends one event, for example "source open_admission 8". A test
  // sends the events to the gateway log, so one log orders source and gateway calls.
  void set_event_sink(std::function<void(std::string)> sink);

  // Forward to FrameFanout. matched_publishers returns the set value.
  [[nodiscard]] Expected<std::unique_ptr<FrameSubscription>> subscribe(
      const SubscribeOptions& options) override;
  [[nodiscard]] std::size_t matched_publishers() const override;
  [[nodiscard]] EpochStart open_admission(std::uint8_t significant_bits) override;
  void close_admission() noexcept override;
  [[nodiscard]] FrameSourceStats stats() const override;

 private:
  void emit(std::string event) const;

  TestClock& clock_;
  std::shared_ptr<SubscriptionHooks> hooks_;
  std::atomic<std::size_t> matched_publishers_{0};
  frame_support::FrameFanout fanout_;
};

}  // namespace venimapping::camera::fakes
