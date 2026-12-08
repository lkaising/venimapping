// -----------------------------------------------------------------------------
//  Filename: controller_test_support.hpp
//
//  Purpose:  Declares the controller test rig, the thread and gate helpers, and the
//            result, call log, and timing helpers that the controller tests share.
//
//  Copyright (C) 2026 Logan Kaising.  All rights reserved.
// -----------------------------------------------------------------------------

#pragma once

#include <gtest/gtest.h>

#include <future>
#include <thread>

#include "fakes/fake_camera_gateway.hpp"
#include "fakes/fake_frame_source.hpp"
#include "venimapping_camera/acquisition_controller.hpp"
#include "venimapping_camera/types/acquisition_error.hpp"

namespace venimapping::camera::test_support {

using fakes::fake_driver_error;
using fakes::fake_gateway_timeout;
using fakes::FakeCameraGateway;
using fakes::FakeFrameSource;
using fakes::FakeStreamState;
using fakes::GatewayMethod;
using fakes::ScriptedResult;
using fakes::TestClock;
using SteadyClock = std::chrono::steady_clock;
using FrameResult = Expected<std::optional<ImageFrame>>;

// Section 11 gives the controller timing checks a tolerance of 50 ms.
inline constexpr std::chrono::milliseconds kTolerance{50};
// The default limit of each wait, so a broken case fails and does not hang.
inline constexpr std::chrono::milliseconds kWaitLimit{2000};
inline constexpr std::uint32_t kFrameWidth = 8;
inline constexpr std::uint32_t kFrameHeight = 4;

// --- Options and results ---------------------------------------------------------

[[nodiscard]] ControllerOptions phase1_options();

// The production root binds the gateway thread here. The fake gateway then fails each
// gateway call that does not come from the worker thread.
[[nodiscard]] AcquisitionController::WorkerInit bound_init(FakeCameraGateway& gateway);

template <typename Value>
[[nodiscard]] std::string describe(const Expected<Value>& result)
{
  if (result.has_value()) {
    return "success";
  }
  const Error& error = result.error();
  return std::format("domain {} code {}: {}",
                     static_cast<int>(error.domain()),
                     error.code(),
                     error.text());
}

template <typename Value>
[[nodiscard]] bool is_code(const Expected<Value>& result, AcquisitionCode code)
{
  return !result.has_value() && is_acquisition(result.error(), code);
}

template <typename Value>
[[nodiscard]] bool is_code(const std::optional<Expected<Value>>& result, AcquisitionCode code)
{
  return result.has_value() && is_code(*result, code);
}

template <typename Value>
[[nodiscard]] bool is_driver(const Expected<Value>& result, std::int32_t code)
{
  return !result.has_value() && result.error().domain() == ErrorDomain::kDriver &&
         result.error().code() == code;
}

[[nodiscard]] bool is_error(const std::optional<Error>& error, ErrorDomain domain, std::int32_t code);

// --- Call log --------------------------------------------------------------------

// The log without the "source ..." entries of the frame source.
[[nodiscard]] std::vector<std::string> gateway_only(const std::vector<std::string>& log);

[[nodiscard]] std::optional<std::size_t> find_entry(const std::vector<std::string>& log,
                                                    std::string_view entry,
                                                    std::size_t from = 0);

[[nodiscard]] std::size_t count_entry(const std::vector<std::string>& log, std::string_view entry);

// The entries strictly between first and last.
[[nodiscard]] std::vector<std::string> entries_between(const std::vector<std::string>& log,
                                                       std::size_t first,
                                                       std::size_t last);

// The eight calls of design section 8, "Configuration order and readback".
[[nodiscard]] std::vector<std::string> readback_calls();

[[nodiscard]] std::vector<std::string> joined(std::vector<std::vector<std::string>> parts);

// --- Timing ----------------------------------------------------------------------

void expect_about(SteadyClock::duration elapsed, std::chrono::milliseconds expected);

// Sleeps 1 ms between unsuccessful checks.
template <typename Ready>
[[nodiscard]] bool wait_for(Ready ready, std::chrono::milliseconds limit = kWaitLimit)
{
  const auto give_up = SteadyClock::now() + limit;
  while (!ready()) {
    if (SteadyClock::now() >= give_up) {
      return false;
    }
    std::this_thread::sleep_for(std::chrono::milliseconds{1});
  }
  return true;
}

// --- Threads ---------------------------------------------------------------------

class Gate final {
 public:
  void open();
  [[nodiscard]] bool wait_for(std::chrono::milliseconds limit);
  // For a thread that must not start its work before the others. Waits up to kWaitLimit.
  void pass();

 private:
  std::mutex mutex_;
  std::condition_variable changed_;
  bool open_ = false;
};

// Runs one controller call on its own thread. A stuck call cannot be joined, so
// join_within reports it and stops the process instead of hanging the suite.
class LimitedThread final {
 public:
  explicit LimitedThread(std::function<void()> body);

  LimitedThread(const LimitedThread&) = delete;
  LimitedThread(LimitedThread&&) = delete;
  LimitedThread& operator=(const LimitedThread&) = delete;
  LimitedThread& operator=(LimitedThread&&) = delete;
  // A test that returns early, for example at a failed ASSERT, can leave the body running.
  // The join then has a limit too, so the suite fails and does not hang.
  ~LimitedThread();

  void join_within(std::chrono::milliseconds limit, std::string_view what);

 private:
  // Declared before the thread, so it exists when the body ends.
  std::promise<void> done_;
  std::future<void> finished_{done_.get_future()};
  std::jthread thread_;
};

// Shows when the worker thread has exited. C++ destroys the thread_local guard when its
// thread exits, and the thread completion synchronizes with the return of join(), so
// exited is true before any join of the worker returns. The delay widens the gap between
// the end of the worker function and the thread exit.
class WorkerExitMark final {
 public:
  // Call inside WorkerInit.
  static void arm(std::atomic<bool>* exited, std::chrono::milliseconds delay);
};

// --- Rig -------------------------------------------------------------------------

// The fakes, wired so that one log orders source and gateway calls, and one controller
// over them. The controller is declared last, so it shuts down before the fakes go away.
struct Rig {
  explicit Rig(ControllerOptions options = phase1_options());

  Rig(const Rig&) = delete;
  Rig(Rig&&) = delete;
  Rig& operator=(const Rig&) = delete;
  Rig& operator=(Rig&&) = delete;
  ~Rig() = default;

  // Starts the controller with bound_init.
  [[nodiscard]] bool start();
  [[nodiscard]] Expected<Feed> open(const FeedOptions& options = FeedOptions{}) const;
  [[nodiscard]] ControllerStatus status() const;
  [[nodiscard]] std::vector<std::string> gateway_calls() const;

  TestClock clock;
  FakeCameraGateway gateway;
  FakeFrameSource source{clock};
  std::unique_ptr<AcquisitionController> controller;
};

class Controller : public ::testing::Test {
 protected:
  Rig rig_;
};

}  // namespace venimapping::camera::test_support
