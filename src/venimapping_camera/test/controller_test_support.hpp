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
inline constexpr std::chrono::milliseconds kWaitLimit{2000};
inline constexpr std::uint32_t kFrameWidth = 8;
inline constexpr std::uint32_t kFrameHeight = 4;
// Five periods at 5 Hz give a 1000 ms silence threshold, above the 250 ms floor.
inline constexpr double kSlowRateHz = 5.0;

[[nodiscard]] ControllerOptions phase1_options();

// The phase 1 profile at another frame rate. Set the same fake AcquisitionFrameRate before
// start, so the readback makes no corrective write.
[[nodiscard]] ControllerOptions options_at_rate(double frame_rate_hz);

[[nodiscard]] ControllerOptions options_with_linger(std::chrono::milliseconds linger);

[[nodiscard]] AcquisitionController::WorkerInit bound_init(FakeCameraGateway& gateway);

[[nodiscard]] Expected<void> start_recording_thread(AcquisitionController& controller,
                                                    FakeCameraGateway& gateway,
                                                    std::thread::id& worker);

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

[[nodiscard]] bool is_error(const std::optional<Error>& error,
                            ErrorDomain domain,
                            std::int32_t code);

[[nodiscard]] std::optional<std::size_t> find_entry(const std::vector<std::string>& log,
                                                    std::string_view entry,
                                                    std::size_t from = 0);

// The index of entry number n, counted from 1.
[[nodiscard]] std::optional<std::size_t> nth_entry(const std::vector<std::string>& log,
                                                   std::string_view entry,
                                                   std::size_t n);

[[nodiscard]] std::size_t count_entry(const std::vector<std::string>& log, std::string_view entry);

[[nodiscard]] std::vector<std::string> entries_between(const std::vector<std::string>& log,
                                                       std::size_t first,
                                                       std::size_t last);

// The eight calls of design section 8, "Configuration order and readback".
[[nodiscard]] std::vector<std::string> readback_calls();

[[nodiscard]] std::vector<std::string> joined(std::vector<std::vector<std::string>> parts);

void expect_about(SteadyClock::duration elapsed, std::chrono::milliseconds expected);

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

class Gate final {
 public:
  void open();
  [[nodiscard]] bool wait_for(std::chrono::milliseconds limit);
  void pass(std::chrono::milliseconds limit = kWaitLimit,
            std::string_view failure = "the start gate did not open") {
    if (!wait_for(limit)) {
      ADD_FAILURE() << failure;
    }
  }

 private:
  std::mutex mutex_;
  std::condition_variable changed_;
  bool open_ = false;
};

[[nodiscard]] std::shared_ptr<Gate> hold_stream_stop(FakeCameraGateway& gateway);

// join_within aborts if the controller call misses its limit.
class LimitedThread final {
 public:
  explicit LimitedThread(std::function<void()> body);

  LimitedThread(const LimitedThread&) = delete;
  LimitedThread(LimitedThread&&) = delete;
  LimitedThread& operator=(const LimitedThread&) = delete;
  LimitedThread& operator=(LimitedThread&&) = delete;
  // Bound the join even when a fatal assertion returns early.
  ~LimitedThread();

  void join_within(std::chrono::milliseconds limit, std::string_view what);

 private:
  // Declared before the thread, so it exists when the body ends.
  std::promise<void> done_;
  std::future<void> finished_{done_.get_future()};
  std::jthread thread_;
};

// Arm inside WorkerInit. The delayed thread_local store finishes before a worker join returns.
class WorkerExitMark final {
 public:
  static void arm(std::atomic<bool>* exited, std::chrono::milliseconds delay);
};

// Destroy the controller before its source, gateway and clock.
struct Rig {
  explicit Rig(ControllerOptions options = phase1_options());

  Rig(const Rig&) = delete;
  Rig(Rig&&) = delete;
  Rig& operator=(const Rig&) = delete;
  Rig& operator=(Rig&&) = delete;
  ~Rig() = default;

  [[nodiscard]] bool start();
  [[nodiscard]] Expected<Feed> open(const FeedOptions& options = FeedOptions{}) const;
  [[nodiscard]] Expected<ImageFrame> get_image(
      const GetImageOptions& options = GetImageOptions{}) const;
  [[nodiscard]] ControllerStatus status() const;
  [[nodiscard]] std::vector<std::string> gateway_calls() const;

  TestClock clock;
  FakeCameraGateway gateway;
  FakeFrameSource source{clock};
  std::unique_ptr<AcquisitionController> controller;
};

// Runs one get_image on its own thread, so the test can drive frames and shutdown meanwhile.
// Destroy it before the controller.
class ImageCaller final {
 public:
  ImageCaller(const Rig& rig, GetImageOptions options);

  ImageCaller(const ImageCaller&) = delete;
  ImageCaller(ImageCaller&&) = delete;
  ImageCaller& operator=(const ImageCaller&) = delete;
  ImageCaller& operator=(ImageCaller&&) = delete;
  ~ImageCaller() = default;

  void join_within(std::chrono::milliseconds limit, std::string_view what);
  // Valid after join_within.
  [[nodiscard]] const std::optional<Expected<ImageFrame>>& result() const;
  [[nodiscard]] SteadyClock::time_point began() const;
  [[nodiscard]] SteadyClock::duration elapsed() const;

 private:
  SteadyClock::time_point began_;
  SteadyClock::time_point returned_;
  std::optional<Expected<ImageFrame>> result_;
  // Declared last, so the fields exist when the body runs.
  LimitedThread thread_;
};

// The receive_seq of a get_image result, or 0 for an error.
[[nodiscard]] std::uint64_t image_seq(const std::optional<Expected<ImageFrame>>& result);

[[nodiscard]] bool wait_for_state(const Rig& rig,
                                  StreamState state,
                                  std::chrono::milliseconds limit = kWaitLimit);

class Controller : public ::testing::Test {
 protected:
  Rig rig_;
};

}  // namespace venimapping::camera::test_support
