// -----------------------------------------------------------------------------
//  Filename: controller_test_support.cpp
//
//  Purpose:  Implements the controller test rig and the shared test helpers.
//
//  Copyright (C) 2026 Logan Kaising.  All rights reserved.
// -----------------------------------------------------------------------------

#include "controller_test_support.hpp"

namespace venimapping::camera::test_support {

namespace {

[[nodiscard]] bool is_source_event(std::string_view entry)
{
  return entry.starts_with("source ");
}

// The guard of WorkerExitMark.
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

// --- Options and results ---------------------------------------------------------

ControllerOptions phase1_options()
{
  ControllerOptions options;
  options.profile.pixel_format = "Mono8";
  options.profile.width = 1296;
  options.profile.height = 1032;
  options.profile.trigger_mode = "Off";
  options.profile.frame_rate_enable = true;
  options.profile.frame_rate_hz = 30.0;
  options.profile.exposure_time_us = 4999.455;
  options.profile.allowed_formats = {"Mono8"};
  return options;
}

AcquisitionController::WorkerInit bound_init(FakeCameraGateway& gateway)
{
  return [&gateway] {
    gateway.bind_to_current_thread();
    return Expected<void>{};
  };
}

bool is_error(const std::optional<Error>& error, ErrorDomain domain, std::int32_t code)
{
  return error.has_value() && error->domain() == domain && error->code() == code;
}

// --- Call log --------------------------------------------------------------------

std::vector<std::string> gateway_only(const std::vector<std::string>& log)
{
  std::vector<std::string> calls;
  for (const std::string& entry : log) {
    if (!is_source_event(entry)) {
      calls.push_back(entry);
    }
  }
  return calls;
}

std::optional<std::size_t> find_entry(const std::vector<std::string>& log,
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

std::size_t count_entry(const std::vector<std::string>& log, std::string_view entry)
{
  std::size_t count = 0;
  for (const std::string& item : log) {
    if (item == entry) {
      ++count;
    }
  }
  return count;
}

std::vector<std::string> entries_between(const std::vector<std::string>& log,
                                         std::size_t first,
                                         std::size_t last)
{
  if (first >= last || last > log.size()) {
    return {};
  }
  return {log.begin() + static_cast<std::ptrdiff_t>(first) + 1,
          log.begin() + static_cast<std::ptrdiff_t>(last)};
}

std::vector<std::string> readback_calls()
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

std::vector<std::string> joined(std::vector<std::vector<std::string>> parts)
{
  std::vector<std::string> all;
  for (auto& part : parts) {
    for (auto& entry : part) {
      all.push_back(std::move(entry));
    }
  }
  return all;
}

// --- Timing ----------------------------------------------------------------------

void expect_about(SteadyClock::duration elapsed, std::chrono::milliseconds expected)
{
  const auto measured = std::chrono::duration_cast<std::chrono::milliseconds>(elapsed);
  EXPECT_GE(measured.count(), (expected - kTolerance).count())
      << "expected about " << expected.count() << " ms";
  EXPECT_LE(measured.count(), (expected + kTolerance).count())
      << "expected about " << expected.count() << " ms";
}

// --- Threads ---------------------------------------------------------------------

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

void Gate::pass()
{
  if (!wait_for(kWaitLimit)) {
    ADD_FAILURE() << "the start gate did not open";
  }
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
  // Longer than any controller call in these tests: the 5 s default feed_open deadline and
  // the 2 s wait limit.
  constexpr std::chrono::milliseconds kAbandonedJoinLimit{10000};
  if (thread_.joinable()) {
    join_within(kAbandonedJoinLimit, "a thread that the test did not join");
  }
}

void LimitedThread::join_within(std::chrono::milliseconds limit, std::string_view what)
{
  if (finished_.wait_for(limit) != std::future_status::ready) {
    ADD_FAILURE() << what << " did not return within " << limit.count() << " ms";
    static_cast<void>(std::fflush(stdout));
    static_cast<void>(std::fflush(stderr));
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

// --- Rig -------------------------------------------------------------------------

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

bool Rig::start()
{
  if (!controller) {
    return false;
  }
  const Expected<void> started = controller->start(bound_init(gateway));
  if (!started) {
    ADD_FAILURE() << "start failed: " << describe(started);
    return false;
  }
  return true;
}

Expected<Feed> Rig::open(const FeedOptions& options) const
{
  return controller->feed_open(options);
}

ControllerStatus Rig::status() const
{
  return controller->status();
}

std::vector<std::string> Rig::gateway_calls() const
{
  return gateway_only(gateway.calls());
}

}  // namespace venimapping::camera::test_support
