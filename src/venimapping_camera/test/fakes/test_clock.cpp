// -----------------------------------------------------------------------------
//  Filename: test_clock.cpp
//
//  Purpose:  Implements the test clock with manual realtime and a steady-clock hold point.
//
//  Copyright (C) 2026 Logan Kaising.  All rights reserved.
// -----------------------------------------------------------------------------

#include "test_clock.hpp"

#include <stdexcept>

namespace venimapping::camera::fakes {

TestClock::TestClock()
    : realtime_ns_{std::chrono::duration_cast<std::chrono::nanoseconds>(
                       std::chrono::system_clock::now().time_since_epoch())
                       .count()}
{
}

std::int64_t TestClock::realtime_ns() const
{
  const std::lock_guard lock{mutex_};
  return realtime_ns_;
}

std::chrono::steady_clock::time_point TestClock::steady_now() const
{
  // Read before the hold, so the hold time counts in a measured callback duration.
  const auto now = std::chrono::steady_clock::now();
  std::unique_lock lock{mutex_};
  steady_reads_.push_back(now);
  if (hold_thread_.has_value() && *hold_thread_ == std::this_thread::get_id()) {
    hold_thread_.reset();
    held_ = true;
    changed_.notify_all();
    // The limit lets the held thread go on if a test never releases it.
    if (!changed_.wait_for(lock, kWaitLimit, [this] { return released_; })) {
      hold_expired_ = true;
    }
  }
  return now;
}

void TestClock::advance(std::chrono::nanoseconds step)
{
  const std::lock_guard lock{mutex_};
  realtime_ns_ += step.count();
}

void TestClock::arm_hold(std::thread::id t)
{
  const std::lock_guard lock{mutex_};
  hold_thread_ = t;
  held_ = false;
  released_ = false;
}

void TestClock::wait_until_held()
{
  std::unique_lock lock{mutex_};
  if (!changed_.wait_for(lock, kWaitLimit, [this] { return held_; })) {
    throw std::runtime_error("TestClock: no steady_now() call reached the hold within the limit");
  }
}

void TestClock::release_hold()
{
  const std::lock_guard lock{mutex_};
  released_ = true;
  changed_.notify_all();
}

bool TestClock::hold_expired() const
{
  const std::lock_guard lock{mutex_};
  return hold_expired_;
}

std::vector<std::chrono::steady_clock::time_point> TestClock::steady_reads() const
{
  const std::lock_guard lock{mutex_};
  return steady_reads_;
}

}  // namespace venimapping::camera::fakes
