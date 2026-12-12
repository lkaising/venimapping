// -----------------------------------------------------------------------------
//  Filename: controller_test_support.cpp
//
//  Purpose:  Implements the controller test rig and the shared test helpers.
//
//  Copyright (C) 2026 Logan Kaising.  All rights reserved.
// -----------------------------------------------------------------------------

#include "controller_test_support.hpp"

#include <algorithm>

namespace venimapping::camera::test_support {

namespace {

struct ExitGuard {
  ExitGuard() = default;
  ExitGuard(const ExitGuard&) = delete;
  ExitGuard(ExitGuard&&) = delete;
  ExitGuard& operator=(const ExitGuard&) = delete;
  ExitGuard& operator=(ExitGuard&&) = delete;

  ~ExitGuard()
  {
    if (exited == nullptr) {
      return;
    }
    std::this_thread::sleep_for(delay);
    exited->store(true);
  }

  std::atomic<bool>* exited = nullptr;
  std::chrono::milliseconds delay{0};
};

}  // namespace

ControllerOptions phase1_options(double frame_rate_hz)
{
  return ControllerOptions{
      .profile = {
          .pixel_format = "Mono8",
          .width = 1296,
          .height = 1032,
          .trigger_mode = "Off",
          .frame_rate_enable = true,
          .frame_rate_hz = frame_rate_hz,
          .exposure_time_us = 4999.455,
          .allowed_formats = {"Mono8"},
      },
  };
}

ControllerOptions options_with_linger(std::chrono::milliseconds linger)
{
  ControllerOptions options = phase1_options();
  options.linger = linger;
  return options;
}

AcquisitionController::WorkerInit bound_init(FakeCameraGateway& gateway)
{
  return [&gateway] {
    gateway.bind_to_current_thread();
    return Expected<void>{};
  };
}

Expected<void> start_recording_thread(AcquisitionController& controller,
                                      FakeCameraGateway& gateway,
                                      std::thread::id& worker)
{
  return controller.start([&gateway, &worker] {
    gateway.bind_to_current_thread();
    worker = std::this_thread::get_id();
    return Expected<void>{};
  });
}

bool is_error(const std::optional<Error>& error, ErrorDomain domain, std::int32_t code) noexcept
{
  return error.has_value() && error->domain() == domain && error->code() == code;
}

std::optional<std::size_t> find_entry(const CallLog& log,
                                      std::string_view entry,
                                      std::size_t from)
{
  for (std::size_t i = from; i < log.size(); ++i) {
    if (log[i] == entry) {
      return i;
    }
  }
  return std::nullopt;
}

std::optional<std::size_t> nth_entry(const CallLog& log,
                                     std::string_view entry,
                                     std::size_t one_based_occurrence)
{
  if (one_based_occurrence == 0) {
    return std::nullopt;
  }
  auto found = find_entry(log, entry);
  for (std::size_t i = 1; found && i < one_based_occurrence; ++i) {
    found = find_entry(log, entry, *found + 1);
  }
  return found;
}

std::size_t count_entry(const CallLog& log, std::string_view entry)
{
  return static_cast<std::size_t>(std::ranges::count(log, entry));
}

CallLog entries_between(const CallLog& log,
                        std::size_t first,
                        std::size_t last)
{
  if (first >= last || last > log.size()) {
    return {};
  }
  return {log.begin() + static_cast<std::ptrdiff_t>(first) + 1,
          log.begin() + static_cast<std::ptrdiff_t>(last)};
}

CallLog readback_calls()
{
  return {
      "enum_get PixelFormat",
      "int_get Width",
      "int_get Height",
      "enum_set TriggerSelector FrameStart",
      "enum_get TriggerMode",
      "bool_get AcquisitionFrameRateEnable",
      "float_get AcquisitionFrameRate",
      "float_get ExposureTime",
  };
}

CallLog joined(std::vector<CallLog> parts)
{
  CallLog all;
  for (auto& part : parts) {
    std::ranges::move(part, std::back_inserter(all));
  }
  return all;
}

void expect_about(SteadyClock::duration elapsed, std::chrono::milliseconds expected)
{
  EXPECT_GE(elapsed, expected - kTolerance)
      << "expected about " << expected.count() << " ms";
  EXPECT_LE(elapsed, expected + kTolerance)
      << "expected about " << expected.count() << " ms";
}

void Gate::open()
{
  {
    const std::lock_guard lock{mutex_};
    open_ = true;
  }
  changed_.notify_all();
}

bool Gate::wait_for(std::chrono::milliseconds limit)
{
  std::unique_lock lock{mutex_};
  return changed_.wait_for(lock, limit, [this] { return open_; });
}

std::shared_ptr<Gate> hold_stream_stop(FakeCameraGateway& gateway)
{
  auto stop_gate = std::make_shared<Gate>();
  gateway.on_stream_stop(
      [stop_gate] { stop_gate->pass(kWaitLimit, "the stream_stop gate did not open"); });
  return stop_gate;
}

LimitedThread::LimitedThread(std::function<void()> body)
    : thread_{[this, work = std::move(body)] {
        work();
        done_.set_value_at_thread_exit();
      }}
{
}

LimitedThread::~LimitedThread()
{
  // Allow the 5 s feed deadline and the 2 s gate wait during unwinding.
  constexpr std::chrono::milliseconds kAbandonedJoinLimit{10000};
  if (thread_.joinable()) {
    join_within(kAbandonedJoinLimit, "a thread that the test did not join");
  }
}

void LimitedThread::join_within(std::chrono::milliseconds limit, std::string_view what)
{
  if (finished_.wait_for(limit) != std::future_status::ready) {
    ADD_FAILURE() << what << " did not return within " << limit.count() << " ms";
    std::abort();
  }
  thread_.join();
}

void WorkerExitMark::arm(std::atomic<bool>* exited, std::chrono::milliseconds delay)
{
  static thread_local ExitGuard guard;
  guard.exited = exited;
  guard.delay = delay;
}

Rig::Rig(ControllerOptions options)
{
  source.set_event_sink([this](std::string event) { gateway.note(std::move(event)); });
  source.set_matched_publishers(1);
  auto created = AcquisitionController::create(gateway, source, std::move(options));
  if (!created) {
    ADD_FAILURE() << "create failed: " << created.error().text();
    throw std::runtime_error(created.error().text());
  }
  controller = std::move(*created);
}

Rig::Rig(double frame_rate_hz) : Rig{phase1_options(frame_rate_hz)}
{
  gateway.set_float("AcquisitionFrameRate", frame_rate_hz);
}

bool Rig::start()
{
  const Expected<void> started = controller->start(bound_init(gateway));
  if (!started) {
    ADD_FAILURE() << "start failed: " << describe(started);
    return false;
  }
  return true;
}

CallLog Rig::gateway_calls() const
{
  auto calls = gateway.calls();
  std::erase_if(calls, [](const auto& entry) { return entry.starts_with("source "); });
  return calls;
}

ImageCaller::ImageCaller(const Rig& rig, GetImageOptions options)
    : began_{SteadyClock::now()},
      thread_{[this, controller = rig.controller.get(), options] {
        auto result = controller->get_image(options);
        returned_ = SteadyClock::now();
        result_.emplace(std::move(result));
      }}
{
}

void feed_frames(Rig& rig, const std::atomic<bool>& feeding, std::chrono::milliseconds period)
{
  const auto give_up = SteadyClock::now() + kWaitLimit;
  while (feeding.load() && SteadyClock::now() < give_up) {
    rig.source.inject(kFrameWidth, kFrameHeight);
    std::this_thread::sleep_for(period);
  }
}

void shutdown_within_limit(AcquisitionController& controller)
{
  LimitedThread stopper{[&controller] { controller.shutdown(); }};
  stopper.join_within(kWaitLimit, "shutdown");
}

void expect_start_refused(AcquisitionController& controller, AcquisitionCode code)
{
  std::atomic<bool> init_ran{false};
  const auto started = controller.start([&init_ran] {
    init_ran.store(true);
    return Expected<void>{};
  });
  EXPECT_TRUE(is_code(started, code)) << describe(started);
  EXPECT_FALSE(init_ran.load());
}

bool wait_for_state(const Rig& rig, StreamState state, std::chrono::milliseconds limit)
{
  return wait_for([&rig, state] { return rig.status().state == state; }, limit);
}

bool wait_for_leases(const Rig& rig, std::uint32_t count)
{
  return wait_for([&rig, count] { return rig.status().leases == count; });
}

}  // namespace venimapping::camera::test_support
