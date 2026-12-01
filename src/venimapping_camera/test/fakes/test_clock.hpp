// -----------------------------------------------------------------------------
//  Filename: test_clock.hpp
//
//  Purpose:  Declares the test clock with manual realtime and a steady-clock hold point.
//
//  Copyright (C) 2026 Logan Kaising.  All rights reserved.
// -----------------------------------------------------------------------------

#pragma once

#include <chrono>
#include <condition_variable>
#include <cstdint>
#include <mutex>
#include <optional>
#include <thread>
#include <vector>

#include "frame_support/frame_fanout.hpp"

namespace venimapping::camera::fakes {

class TestClock final : public frame_support::FrameFanoutClock {
 public:
  // Each wait has this limit, so a broken test fails and does not hang.
  static constexpr std::chrono::seconds kWaitLimit{5};

  TestClock();

  // Starts at the real CLOCK_REALTIME value. Changes only through advance().
  [[nodiscard]] std::int64_t realtime_ns() const override;
  // Real std::chrono::steady_clock. Blocks once on the hold thread when armed.
  [[nodiscard]] std::chrono::steady_clock::time_point steady_now() const override;
  void advance(std::chrono::nanoseconds step);
  // The next steady_now() call on thread t blocks until release_hold().
  void arm_hold(std::thread::id t);
  // Throws std::runtime_error if no call reaches the hold within kWaitLimit.
  void wait_until_held();
  void release_hold();
  // A hold that ends at kWaitLimit lets the callback go on as if released, so a
  // test checks this to prove that release_hold() ended the hold.
  [[nodiscard]] bool hold_expired() const;
  // Each steady_now() result in call order, so a test can compute the durations
  // that the fan-out measures.
  [[nodiscard]] std::vector<std::chrono::steady_clock::time_point> steady_reads() const;

 private:
  // steady_now() is const in the clock port, but the hold changes state in it.
  mutable std::mutex mutex_;
  mutable std::condition_variable changed_;
  std::int64_t realtime_ns_;
  mutable std::optional<std::thread::id> hold_thread_;
  mutable bool held_ = false;
  bool released_ = false;
  mutable bool hold_expired_ = false;
  mutable std::vector<std::chrono::steady_clock::time_point> steady_reads_;
};

}  // namespace venimapping::camera::fakes
