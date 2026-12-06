// -----------------------------------------------------------------------------
//  Filename: acquisition_controller.cpp
//
//  Purpose:  Implements the controller lifecycle, the worker and its request queue,
//            leases, the start sequence, and the start and stop failure recovery.
//
//  Copyright (C) 2026 Logan Kaising.  All rights reserved.
// -----------------------------------------------------------------------------

#include "venimapping_camera/acquisition_controller.hpp"

#include <algorithm>
#include <cassert>
#include <chrono>
#include <cmath>
#include <condition_variable>
#include <cstddef>
#include <cstdint>
#include <expected>
#include <format>
#include <functional>
#include <memory>
#include <mutex>
#include <optional>
#include <string>
#include <string_view>
#include <thread>
#include <utility>
#include <vector>

#include "venimapping_camera/types/acquisition_error.hpp"

#include "acquisition_support/controller_test_access.hpp"
#include "acquisition_support/lease_link.hpp"
#include "acquisition_support/profile_readback.hpp"
#include "acquisition_support/stream_formats.hpp"

namespace venimapping::camera {

namespace {

using acquisition_support::CallCheck;
using acquisition_support::ProfileReading;
using acquisition_support::ProfileValue;
using acquisition_support::ReadbackStop;
using detail::complete_request;
using detail::LeaseKind;
using detail::LeaseLink;
using detail::RequestOutcome;
using detail::RequestQueue;
using detail::RequestState;
using SteadyClock = std::chrono::steady_clock;

// The worker wakes at least this often, so the silence and wedge polls have a tick.
constexpr std::chrono::milliseconds kTickPeriod{100};
constexpr std::chrono::milliseconds kMatchPollPeriod{10};
// The publisher is VOLATILE and stream_start does not wait for a matched reader, so a
// start before the match loses the first frames.
constexpr std::chrono::milliseconds kMatchLimit{1000};
// VmbErrorNotFound. The camera is not reachable, so a reconciliation stop cannot reach it.
constexpr std::int32_t kDriverCameraNotFound = -3;

[[nodiscard]] Error feed_closed_error()
{
  return acquisition_error(AcquisitionCode::kFeedClosed,
                           "the acquisition controller has shut down or its WorkerInit failed");
}

[[nodiscard]] Error deadline_error()
{
  return acquisition_error(AcquisitionCode::kDeadlinePassed,
                           "the request deadline passed before the request had its result");
}

[[nodiscard]] SteadyClock::time_point deadline_after(std::chrono::milliseconds timeout)
{
  const auto now = SteadyClock::now();
  // The request has already expired. A very negative value would also overflow in the
  // conversion to clock ticks.
  if (timeout <= std::chrono::milliseconds::zero()) {
    return now;
  }
  // A very long deadline would overflow the time point.
  const auto room =
      std::chrono::duration_cast<std::chrono::milliseconds>(SteadyClock::time_point::max() - now);
  if (timeout >= room) {
    return SteadyClock::time_point::max();
  }
  return now + timeout;
}

[[nodiscard]] bool is_driver_code(const Error& error, std::int32_t code) noexcept
{
  return error.domain() == ErrorDomain::kDriver && error.code() == code;
}

[[nodiscard]] std::string format_list(const std::vector<std::string>& values)
{
  std::string text = "[";
  for (std::size_t i = 0; i < values.size(); ++i) {
    if (i > 0) {
      text += ", ";
    }
    text += values[i];
  }
  text += "]";
  return text;
}

[[nodiscard]] bool is_allowed(const AcquisitionProfile& profile, const std::string& pixel_format)
{
  return std::ranges::find(profile.allowed_formats, pixel_format) != profile.allowed_formats.end();
}

[[nodiscard]] Error invalid_option(std::string text)
{
  return acquisition_error(AcquisitionCode::kInvalidArgument, std::move(text));
}

[[nodiscard]] std::optional<Error> validate(const ControllerOptions& options)
{
  const AcquisitionProfile& profile = options.profile;
  if (profile.allowed_formats.empty()) {
    return invalid_option("profile.allowed_formats is empty");
  }
  for (const std::string& format : profile.allowed_formats) {
    if (!acquisition_support::significant_bits(format)) {
      return acquisition_error(
          AcquisitionCode::kFormatNotStreamable,
          std::format("allowed format {} is not on the driver start gate", format));
    }
  }
  // Each start would end in kFormatNotStreamable, so the profile contradicts itself.
  if (!is_allowed(profile, profile.pixel_format)) {
    return invalid_option(std::format("profile.pixel_format {} is not in the allowed formats {}",
                                      profile.pixel_format,
                                      format_list(profile.allowed_formats)));
  }
  if (profile.width <= 0 || profile.height <= 0) {
    return invalid_option(
        std::format("profile size {} x {} is not positive", profile.width, profile.height));
  }
  if (profile.trigger_mode.empty()) {
    return invalid_option("profile.trigger_mode is empty");
  }
  if (!std::isfinite(profile.frame_rate_hz) || profile.frame_rate_hz <= 0.0) {
    return invalid_option(
        std::format("profile.frame_rate_hz {} is not a positive number", profile.frame_rate_hz));
  }
  if (!std::isfinite(profile.exposure_time_us) || profile.exposure_time_us <= 0.0) {
    return invalid_option(std::format("profile.exposure_time_us {} is not a positive number",
                                      profile.exposure_time_us));
  }
  // The controller stops the stream at the last release. A linger that it does not run
  // would only look like one.
  if (options.linger != std::chrono::milliseconds::zero()) {
    return invalid_option(std::format(
        "linger {} ms is not supported; the stream stops at the last release",
        options.linger.count()));
  }
  return std::nullopt;
}

[[nodiscard]] std::string write_note(const acquisition_support::WriteReport& writes)
{
  if (!writes.first_error) {
    return {};
  }
  const std::string_view feature =
      writes.first_error_feature.empty() ? std::string_view{"a"} : writes.first_error_feature;
  return std::format("; the {} write failed with {}",
                     feature,
                     acquisition_support::describe_error(*writes.first_error));
}

}  // namespace

// -----------------------------------------------------------------------------
// Impl
// -----------------------------------------------------------------------------

struct AcquisitionController::Impl {
  enum class Lifecycle : std::uint8_t {
    kCreated,
    kStarting,
    kRunning,
    kStopping,
    kStopped,
  };

  enum class CheckPoint : std::uint8_t {
    kContinue,
    kExpired,
    kShutdown,
  };

  // A check point stop has no error: the request already has kDeadlinePassed, or it
  // gets kFeedClosed.
  struct StartFailure {
    CheckPoint stopped_by = CheckPoint::kContinue;
    std::optional<Error> error;
  };

  using StartResult = std::expected<void, StartFailure>;

  Impl(CameraGateway& camera_gateway, FrameSource& frame_source, ControllerOptions options)
      : gateway{camera_gateway},
        frames{frame_source},
        profile{std::move(options.profile)},
        queue{std::make_shared<RequestQueue>()}
  {
  }

  Impl(const Impl&) = delete;
  Impl(Impl&&) = delete;
  Impl& operator=(const Impl&) = delete;
  Impl& operator=(Impl&&) = delete;
  ~Impl() = default;

  [[nodiscard]] static StartResult stopped(CheckPoint by)
  {
    return std::unexpected(StartFailure{.stopped_by = by, .error = std::nullopt});
  }

  [[nodiscard]] static StartResult failed(Error error)
  {
    return std::unexpected(StartFailure{.stopped_by = CheckPoint::kContinue, .error = std::move(error)});
  }

  // Lifecycle, on any thread.
  [[nodiscard]] std::optional<Error> launch_worker(WorkerInit init);
  [[nodiscard]] Expected<void> await_init();
  void shutdown() noexcept;
  [[nodiscard]] bool on_worker_thread() const;
  void stop_wait(std::unique_lock<std::mutex>& lock);

  // Callers.
  [[nodiscard]] Expected<Feed> open(LeaseKind kind,
                                    std::size_t capacity,
                                    std::chrono::milliseconds timeout);
  [[nodiscard]] ControllerStatus status() const;

  // Worker.
  void run_worker(const WorkerInit& init);
  void serve();
  void run_shutdown_steps();
  void stop_for_shutdown();
  void handle_request(const std::shared_ptr<RequestState>& request);
  void answer(RequestState& request, Error error);
  [[nodiscard]] std::optional<Error> refuse(const RequestState& request) const;
  [[nodiscard]] StartResult prepare_stream(RequestState* request, const LeaseLink* own);
  [[nodiscard]] StartResult run_start_sequence(RequestState* request, const LeaseLink* own);
  [[nodiscard]] Error recover_from_stream_failure(Error first, const LeaseLink* own);
  [[nodiscard]] CheckPoint check_point(RequestState* request) const;
  void deliver(RequestState& request, Feed feed) const;
  void fail_request(RequestState& request, StartFailure failure);
  void process_releases();
  void run_last_release();
  [[nodiscard]] bool has_other_lease(const LeaseLink* own) const;
  [[nodiscard]] bool has_live_lease() const;
  [[nodiscard]] Error wedged_error() const;

  // The worker writes the status. Any thread reads it.
  void set_state(StreamState next);
  void publish_leases();
  void record_last_error(const Error& error);
  void record_reconciliation(std::optional<Error> error);
  void record_epoch(std::uint32_t epoch);

  CameraGateway& gateway;
  FrameSource& frames;
  const AcquisitionProfile profile;
  const std::shared_ptr<RequestQueue> queue;

  // Guards lifecycle, worker, worker_id, and init_result. Taken before the queue mutex.
  mutable std::mutex lifecycle_mutex;
  std::condition_variable lifecycle_changed;
  Lifecycle lifecycle = Lifecycle::kCreated;
  std::thread worker;
  std::thread::id worker_id;
  std::optional<Expected<void>> init_result;

  mutable std::mutex status_mutex;
  ControllerStatus reported;

  // Worker only.
  StreamState state = StreamState::kIdle;
  // A new controller cannot know the driver stream state, so its stop is not confirmed.
  bool stop_confirmed = false;
  std::vector<std::shared_ptr<LeaseLink>> leases;
  // The silence rule starts at the later of this time and the last admitted frame.
  std::optional<SteadyClock::time_point> admission_opened_at;
  // A failed reconciliation stop that ran after the stop request. Shutdown step 4 counts it
  // as its own stop, so shutdown waits for at most three gateway calls.
  std::optional<Error> shutdown_stop_error;
};

// --- Lifecycle ----------------------------------------------------------------

std::optional<Error> AcquisitionController::Impl::launch_worker(WorkerInit init)
{
  const std::lock_guard lock{lifecycle_mutex};
  switch (lifecycle) {
    case Lifecycle::kCreated:
      break;
    case Lifecycle::kStarting:
    case Lifecycle::kRunning:
      return invalid_option("start was already called");
    case Lifecycle::kStopping:
    case Lifecycle::kStopped:
      return feed_closed_error();
  }
  if (!init) {
    return invalid_option("start needs a WorkerInit");
  }
  // The worker waits for this lock before it records its init result, so worker_id is
  // set before a shutdown() inside init compares it.
  worker = std::thread{[this, worker_init = std::move(init)] { run_worker(worker_init); }};
  worker_id = worker.get_id();
  lifecycle = Lifecycle::kStarting;
  lifecycle_changed.notify_all();
  return std::nullopt;
}

Expected<void> AcquisitionController::Impl::await_init()
{
  std::unique_lock lock{lifecycle_mutex};
  // The loop condition covers a result recorded before the wait.
  while (!init_result.has_value()) {
    lifecycle_changed.wait(lock);
  }
  // Only start moves kStarting to kRunning, and no transition goes back.
  assert(lifecycle == Lifecycle::kStarting || lifecycle == Lifecycle::kStopping ||
         lifecycle == Lifecycle::kStopped);

  if (!init_result->has_value()) {
    Error error = init_result->error();
    if (lifecycle == Lifecycle::kStarting) {
      lifecycle = Lifecycle::kStopping;
      lifecycle_changed.notify_all();
    }
    stop_wait(lock);
    return std::unexpected(std::move(error));
  }
  if (lifecycle == Lifecycle::kStarting) {
    lifecycle = Lifecycle::kRunning;
    lifecycle_changed.notify_all();
    return {};
  }
  // A shutdown() came first. The controller accepts no request after a shutdown starts.
  stop_wait(lock);
  return std::unexpected(feed_closed_error());
}

void AcquisitionController::Impl::shutdown() noexcept
{
  std::unique_lock lock{lifecycle_mutex};
  // The worker cannot join its own thread, so inside WorkerInit it only requests the stop.
  if (std::this_thread::get_id() == worker_id) {
    if (lifecycle == Lifecycle::kStarting) {
      lifecycle = Lifecycle::kStopping;
      queue->request_stop();
      lifecycle_changed.notify_all();
    }
    return;
  }

  switch (lifecycle) {
    case Lifecycle::kCreated:
      // No worker exists, and only the worker calls subscribe, so no queued request holds
      // a Feed or a lease.
      lifecycle = Lifecycle::kStopped;
      lifecycle_changed.notify_all();
      lock.unlock();
      queue->close_and_fail(feed_closed_error());
      return;
    case Lifecycle::kStarting:
    case Lifecycle::kRunning:
      lifecycle = Lifecycle::kStopping;
      queue->request_stop();
      lifecycle_changed.notify_all();
      stop_wait(lock);
      return;
    case Lifecycle::kStopping:
      stop_wait(lock);
      return;
    case Lifecycle::kStopped:
      return;
  }
}

bool AcquisitionController::Impl::on_worker_thread() const
{
  const std::lock_guard lock{lifecycle_mutex};
  return std::this_thread::get_id() == worker_id;
}

// The step that start and shutdown share. Only the thread that moves the std::thread
// object out joins and sets kStopped, so kStopped always means that the worker exited.
void AcquisitionController::Impl::stop_wait(std::unique_lock<std::mutex>& lock)
{
  if (worker.joinable()) {
    std::thread owned = std::move(worker);
    lock.unlock();
    owned.join();
    lock.lock();
    lifecycle = Lifecycle::kStopped;
    // No thread is the worker after the join, so a new thread with a reused id is not
    // taken for it.
    worker_id = std::thread::id{};
    lifecycle_changed.notify_all();
    return;
  }
  lifecycle_changed.wait(lock, [this] { return lifecycle == Lifecycle::kStopped; });
}

// --- Callers ------------------------------------------------------------------

Expected<Feed> AcquisitionController::Impl::open(LeaseKind kind,
                                                 std::size_t capacity,
                                                 std::chrono::milliseconds timeout)
{
  auto request = std::make_shared<RequestState>(kind, capacity, deadline_after(timeout));
  {
    const std::lock_guard lock{lifecycle_mutex};
    const bool shut_down =
        lifecycle == Lifecycle::kStopping || lifecycle == Lifecycle::kStopped;
    if (shut_down || !queue->post(request)) {
      return std::unexpected(feed_closed_error());
    }
  }

  std::unique_lock lock{request->mutex};
  const bool finished = request->changed.wait_until(lock, request->deadline, [&request] {
    return request->outcome != RequestOutcome::kPending;
  });
  if (!finished) {
    // The worker sees kAbandoned at its next check point and destroys any Feed it built.
    request->outcome = RequestOutcome::kAbandoned;
    return std::unexpected(deadline_error());
  }
  if (request->outcome == RequestOutcome::kAbandoned || !request->result.has_value()) {
    return std::unexpected(deadline_error());
  }
  return std::move(*request->result);
}

ControllerStatus AcquisitionController::Impl::status() const
{
  // The copy runs in the lifecycle lock. The shutdown steps change the status only after
  // kStopping, so a snapshot never shows a live state with the leases that shutdown cleared.
  const std::lock_guard lifecycle_lock{lifecycle_mutex};
  ControllerStatus result;
  {
    const std::lock_guard lock{status_mutex};
    result = reported;
  }
  if (lifecycle == Lifecycle::kStopping || lifecycle == Lifecycle::kStopped) {
    result.state = StreamState::kShutDown;
  }
  return result;
}

// --- Worker -------------------------------------------------------------------

void AcquisitionController::Impl::run_worker(const WorkerInit& init)
{
  const Expected<void> result = init();
  {
    const std::lock_guard lock{lifecycle_mutex};
    init_result.emplace(result);
    if (!result) {
      // In the same lifecycle section as the result, and feed_open posts in that lock too.
      // So a request either waits in the queue and gets kFeedClosed here, or finds the
      // queue closed and returns kFeedClosed at once. The gateway is not bound, so the
      // worker makes no gateway call.
      queue->close_and_fail(feed_closed_error());
    }
  }
  lifecycle_changed.notify_all();

  if (!result) {
    return;
  }
  serve();
}

void AcquisitionController::Impl::serve()
{
  while (true) {
    const RequestQueue::Wake wake = queue->wait_until(SteadyClock::now() + kTickPeriod);
    if (wake.stop) {
      run_shutdown_steps();
      return;
    }
    if (wake.releases) {
      process_releases();
    }
    if (wake.request) {
      handle_request(wake.request);
    }
  }
}

void AcquisitionController::Impl::run_shutdown_steps()
{
  // Step 1. A request that ran got kFeedClosed at its check point or at its answer. The
  // queue stays open until step 5, and the lifecycle value kStopping refuses new requests.
  queue->fail_pending(feed_closed_error());

  // Step 2. A waiting take returns kFeedClosed at once.
  for (const auto& link : leases) {
    link->close_subscription();
  }
  leases.clear();
  publish_leases();

  // Step 3.
  frames.close_admission();

  // Step 4.
  stop_for_shutdown();

  // Step 5.
  queue->close_and_fail(feed_closed_error());
}

// No kWedged here, because no later request can need the wedge rule.
void AcquisitionController::Impl::stop_for_shutdown()
{
  if (stop_confirmed) {
    return;
  }
  std::optional<Error> failed_stop = std::exchange(shutdown_stop_error, std::nullopt);
  if (!failed_stop) {
    auto stopped_stream = gateway.stream_stop();
    if (stopped_stream) {
      stop_confirmed = true;
      return;
    }
    record_last_error(stopped_stream.error());
    failed_stop = std::move(stopped_stream.error());
  }
  if (is_driver_code(*failed_stop, kDriverCameraNotFound)) {
    return;
  }
  auto reconciled = gateway.stream_stop();
  if (reconciled) {
    stop_confirmed = true;
    record_reconciliation(std::nullopt);
    return;
  }
  record_reconciliation(reconciled.error());
}

void AcquisitionController::Impl::handle_request(const std::shared_ptr<RequestState>& request)
{
  // A release posted after the worker took this request runs its last-release rules first,
  // so a new request never attaches to a stream whose last lease is gone. After a stop
  // request, shutdown step 2 closes each lease instead.
  if (!queue->stop_requested()) {
    process_releases();
  }
  // An expired request gets no subscribe and no gateway call.
  switch (check_point(request.get())) {
    case CheckPoint::kContinue:
      break;
    case CheckPoint::kExpired:
      return;
    case CheckPoint::kShutdown:
      complete_request(*request, feed_closed_error());
      return;
  }
  if (auto refusal = refuse(*request)) {
    answer(*request, std::move(*refusal));
    return;
  }

  auto subscription = frames.subscribe(SubscribeOptions{.capacity = request->capacity});
  if (!subscription) {
    answer(*request, std::move(subscription.error()));
    return;
  }
  FrameSubscription* const raw = subscription->get();
  auto link = std::make_shared<LeaseLink>(request->kind, queue, raw);
  std::optional<Feed> feed{AcquisitionController::make_feed(std::move(*subscription), link)};
  leases.push_back(link);
  publish_leases();

  StartResult ready = prepare_stream(request.get(), link.get());
  if (!ready) {
    // Closes the subscription and posts the release, which the next loop handles.
    feed.reset();
    fail_request(*request, std::move(ready.error()));
    return;
  }
  deliver(*request, std::move(*feed));
}

// A request that ran when the stop came gets kFeedClosed, also when its last gateway call
// failed. The start sequence and the recovery keep that gateway error in last_error.
void AcquisitionController::Impl::answer(RequestState& request, Error error)
{
  if (queue->stop_requested()) {
    complete_request(request, feed_closed_error());
    return;
  }
  complete_request(request, std::move(error));
}

std::optional<Error> AcquisitionController::Impl::refuse(const RequestState& request) const
{
  switch (state) {
    case StreamState::kWedged:
      return wedged_error();
    case StreamState::kShutDown:
      return feed_closed_error();
    case StreamState::kIdle:
    case StreamState::kStreaming:
    case StreamState::kOutage:
    case StreamState::kConnectionUnknown:
    case StreamState::kStalled:
    case StreamState::kFaulted:
      break;
  }
  // A released link waits only for the next loop, so it does not block a new request.
  const bool busy = std::ranges::any_of(leases, [&request](const std::shared_ptr<LeaseLink>& link) {
    return link->kind() == request.kind && !link->released();
  });
  if (busy) {
    return acquisition_error(AcquisitionCode::kRequestBusy,
                             "a feed is already open; phase 1 allows one feed");
  }
  return std::nullopt;
}

auto AcquisitionController::Impl::prepare_stream(RequestState* request, const LeaseLink* own)
    -> StartResult
{
  switch (state) {
    case StreamState::kIdle:
    case StreamState::kFaulted:
      return run_start_sequence(request, own);
    case StreamState::kStreaming:
    case StreamState::kOutage:
    case StreamState::kConnectionUnknown:
    case StreamState::kStalled:
      // Attach. The lease joins the running stream with no gateway call.
      return {};
    case StreamState::kWedged:
      return failed(wedged_error());
    case StreamState::kShutDown:
      return failed(feed_closed_error());
  }
  return failed(feed_closed_error());
}

auto AcquisitionController::Impl::run_start_sequence(RequestState* request, const LeaseLink* own)
    -> StartResult
{
  CheckPoint stopped_by = CheckPoint::kContinue;
  const CallCheck check = [this, request, &stopped_by] {
    stopped_by = check_point(request);
    return stopped_by == CheckPoint::kContinue;
  };
  // last_error keeps the first error of this operation, so a final mismatch does not hide
  // the write error that caused it.
  bool recorded = false;
  const auto fail = [this, &recorded](Error error) {
    if (!recorded) {
      record_last_error(error);
    }
    return failed(std::move(error));
  };
  const auto read_failed = [&stopped_by, &fail](ReadbackStop stop) {
    if (!stop.error) {
      return stopped(stopped_by);
    }
    return fail(std::move(*stop.error));
  };

  // Step 1.
  auto first = acquisition_support::read_profile(gateway, check);
  if (!first) {
    return read_failed(std::move(first.error()));
  }
  ProfileReading final_reading = std::move(*first);
  std::vector<ProfileValue> differences =
      acquisition_support::profile_differences(profile, final_reading);

  // Step 2. Each corrective write runs on a confirmed stopped stream, because PixelFormat,
  // Width, and TriggerMode are read only while streaming.
  acquisition_support::WriteReport writes;
  if (!differences.empty()) {
    if (!stop_confirmed) {
      if (!check()) {
        return stopped(stopped_by);
      }
      auto stopped_stream = gateway.stream_stop();
      if (!stopped_stream) {
        return failed(recover_from_stream_failure(std::move(stopped_stream.error()), own));
      }
      stop_confirmed = true;
    }
    writes = acquisition_support::write_corrections(gateway, profile, differences, check);
    if (writes.first_error) {
      record_last_error(*writes.first_error);
      recorded = true;
    }
    if (writes.stopped) {
      return stopped(stopped_by);
    }
    auto second = acquisition_support::read_profile(gateway, check);
    if (!second) {
      return read_failed(std::move(second.error()));
    }
    // Step 3. The second readback is the final readback.
    final_reading = std::move(*second);
    differences = acquisition_support::profile_differences(profile, final_reading);
  }

  // Step 4. Before the mismatch check, because a start at a refused format wedges the driver.
  const auto bits = acquisition_support::significant_bits(final_reading.pixel_format);
  if (!is_allowed(profile, final_reading.pixel_format) || !bits) {
    return fail(acquisition_error(AcquisitionCode::kFormatNotStreamable,
                                  std::format("PixelFormat {} is not in the allowed formats {}{}",
                                              final_reading.pixel_format,
                                              format_list(profile.allowed_formats),
                                              write_note(writes))));
  }

  // Step 5.
  if (!differences.empty()) {
    return fail(acquisition_error(
        AcquisitionCode::kProfileMismatch,
        std::format("the final readback differs from the profile: {}{}",
                    acquisition_support::describe_differences(differences, profile, final_reading),
                    write_note(writes))));
  }

  // Step 6.
  const auto give_up = SteadyClock::now() + kMatchLimit;
  const auto not_matched = [&fail] {
    return fail(acquisition_error(
        AcquisitionCode::kSubscriptionNotMatched,
        std::format("no matched image publisher after {} ms; check that the driver runs "
                    "under the same namespace",
                    kMatchLimit.count())));
  };
  while (true) {
    if (!check()) {
      return stopped(stopped_by);
    }
    const auto polled_at = SteadyClock::now();
    // A late wake must not poll, because it could see a publisher that came after the limit.
    if (polled_at > give_up) {
      return not_matched();
    }
    if (frames.matched_publishers() > 0) {
      break;
    }
    if (polled_at >= give_up) {
      return not_matched();
    }
    std::this_thread::sleep_until(std::min(polled_at + kMatchPollPeriod, give_up));
  }

  // Step 7. Admission opens before stream_start, because the first frames arrive before
  // its reply. The bit depth comes from the final readback. The silence rule starts at the
  // call time, because an admitted frame can arrive before the call returns.
  if (!check()) {
    return stopped(stopped_by);
  }
  const auto admission_called_at = SteadyClock::now();
  const EpochStart epoch = frames.open_admission(*bits);
  admission_opened_at = admission_called_at;
  record_epoch(epoch.epoch);

  // Step 8. A stop here clears each queue, so no frame of the unstarted epoch stays.
  if (!check()) {
    frames.close_admission();
    return stopped(stopped_by);
  }
  // A call that times out can still start the stream.
  stop_confirmed = false;
  auto started = gateway.stream_start();

  // Step 9.
  if (!started) {
    return failed(recover_from_stream_failure(std::move(started.error()), own));
  }
  set_state(StreamState::kStreaming);
  return {};
}

// One reconciliation stop separates a wedged driver from a transient failure. The driver
// leaves kStarting or kStopping after each failed call, and no service resets that state.
Error AcquisitionController::Impl::recover_from_stream_failure(Error first, const LeaseLink* own)
{
  frames.close_admission();
  record_last_error(first);

  if (is_driver_code(first, kDriverCameraNotFound)) {
    // A stop cannot reach an unreachable camera, so the outage rules apply. The last
    // release in kOutage enters kIdle with no stream call, and the stop stays unconfirmed.
    // With no lease left, that last release has already happened.
    set_state(has_live_lease() ? StreamState::kOutage : StreamState::kIdle);
    return first;
  }

  // After the stop request, this stop is also the stop of shutdown step 4.
  const bool for_shutdown = queue->stop_requested();
  auto reconciled = gateway.stream_stop();
  if (reconciled) {
    stop_confirmed = true;
    record_reconciliation(std::nullopt);
    set_state(has_other_lease(own) ? StreamState::kFaulted : StreamState::kIdle);
    return first;
  }

  record_reconciliation(reconciled.error());
  if (for_shutdown) {
    shutdown_stop_error = reconciled.error();
  }
  set_state(StreamState::kWedged);
  return acquisition_error(
      AcquisitionCode::kStreamWedged,
      std::format("the driver stream is wedged: the stream call failed with {}, and the "
                  "reconciliation stop failed with {}; restart the driver process",
                  acquisition_support::describe_error(first),
                  acquisition_support::describe_error(reconciled.error())));
}

auto AcquisitionController::Impl::check_point(RequestState* request) const -> CheckPoint
{
  // A recovery with no request has no deadline and no check point.
  if (request == nullptr) {
    return CheckPoint::kContinue;
  }
  if (queue->stop_requested()) {
    return CheckPoint::kShutdown;
  }
  bool abandoned_now = false;
  {
    const std::lock_guard lock{request->mutex};
    if (request->outcome == RequestOutcome::kAbandoned) {
      return CheckPoint::kExpired;
    }
    if (SteadyClock::now() < request->deadline) {
      return CheckPoint::kContinue;
    }
    if (request->outcome == RequestOutcome::kPending) {
      request->outcome = RequestOutcome::kAbandoned;
      abandoned_now = true;
    }
  }
  if (abandoned_now) {
    request->changed.notify_all();
  }
  return CheckPoint::kExpired;
}

void AcquisitionController::Impl::deliver(RequestState& request, Feed feed) const
{
  if (check_point(&request) == CheckPoint::kShutdown) {
    complete_request(request, feed_closed_error());
    return;
  }
  {
    // The deadline check and the kDelivered transition share one locked section.
    const std::lock_guard lock{request.mutex};
    if (request.outcome != RequestOutcome::kPending) {
      return;
    }
    if (SteadyClock::now() >= request.deadline) {
      request.outcome = RequestOutcome::kAbandoned;
    } else {
      request.outcome = RequestOutcome::kDelivered;
      request.result.emplace(std::move(feed));
    }
  }
  request.changed.notify_all();
  // An undelivered feed goes away here, outside the request lock, and posts its release.
}

void AcquisitionController::Impl::fail_request(RequestState& request, StartFailure failure)
{
  switch (failure.stopped_by) {
    case CheckPoint::kContinue:
      if (failure.error) {
        answer(request, std::move(*failure.error));
      }
      return;
    case CheckPoint::kExpired:
      return;
    case CheckPoint::kShutdown:
      complete_request(request, feed_closed_error());
      return;
  }
}

void AcquisitionController::Impl::process_releases()
{
  const std::size_t before = leases.size();
  std::erase_if(leases, [](const std::shared_ptr<LeaseLink>& link) { return link->released(); });
  if (leases.size() == before) {
    return;
  }
  publish_leases();
  if (leases.empty()) {
    run_last_release();
  }
}

// A feed and another lease share one stream, so only the last release stops it.
void AcquisitionController::Impl::run_last_release()
{
  switch (state) {
    case StreamState::kIdle:
    case StreamState::kStreaming:
    case StreamState::kStalled:
    case StreamState::kFaulted:
      break;
    case StreamState::kOutage:
    case StreamState::kConnectionUnknown:
      // The camera may be unreachable, so no stream call runs. The stop stays unconfirmed.
      frames.close_admission();
      set_state(StreamState::kIdle);
      return;
    case StreamState::kWedged:
    case StreamState::kShutDown:
      return;
  }

  frames.close_admission();
  if (!stop_confirmed) {
    auto stopped_stream = gateway.stream_stop();
    if (!stopped_stream) {
      // No request waits for this result. The recovery records both errors and sets the state.
      static_cast<void>(recover_from_stream_failure(std::move(stopped_stream.error()), nullptr));
      return;
    }
    stop_confirmed = true;
  }
  set_state(StreamState::kIdle);
}

bool AcquisitionController::Impl::has_other_lease(const LeaseLink* own) const
{
  return std::ranges::any_of(leases, [own](const std::shared_ptr<LeaseLink>& link) {
    return link.get() != own && !link->released();
  });
}

bool AcquisitionController::Impl::has_live_lease() const
{
  return std::ranges::any_of(leases,
                             [](const std::shared_ptr<LeaseLink>& link) { return !link->released(); });
}

Error AcquisitionController::Impl::wedged_error() const
{
  std::string first = "an unknown error";
  std::string reconciliation = "an unknown error";
  {
    const std::lock_guard lock{status_mutex};
    if (reported.last_error) {
      first = acquisition_support::describe_error(*reported.last_error);
    }
    if (reported.last_reconciliation) {
      reconciliation = acquisition_support::describe_error(*reported.last_reconciliation);
    }
  }
  return acquisition_error(
      AcquisitionCode::kStreamWedged,
      std::format("the driver stream is wedged after {} and a failed stop with {}; restart "
                  "the driver process",
                  first,
                  reconciliation));
}

// --- Status -------------------------------------------------------------------

void AcquisitionController::Impl::set_state(StreamState next)
{
  state = next;
  const std::lock_guard lock{status_mutex};
  reported.state = next;
}

void AcquisitionController::Impl::publish_leases()
{
  const std::lock_guard lock{status_mutex};
  reported.leases = static_cast<std::uint32_t>(leases.size());
}

void AcquisitionController::Impl::record_last_error(const Error& error)
{
  const std::lock_guard lock{status_mutex};
  reported.last_error = error;
}

void AcquisitionController::Impl::record_reconciliation(std::optional<Error> error)
{
  const std::lock_guard lock{status_mutex};
  reported.last_reconciliation = std::move(error);
}

void AcquisitionController::Impl::record_epoch(std::uint32_t epoch)
{
  const std::lock_guard lock{status_mutex};
  reported.epoch = epoch;
}

// -----------------------------------------------------------------------------
// AcquisitionController
// -----------------------------------------------------------------------------

Expected<std::unique_ptr<AcquisitionController>> AcquisitionController::create(
    CameraGateway& gateway,
    FrameSource& frames,
    ControllerOptions options)
{
  if (auto invalid = validate(options)) {
    return std::unexpected(std::move(*invalid));
  }
  auto impl = std::make_unique<Impl>(gateway, frames, std::move(options));
  return std::unique_ptr<AcquisitionController>{new AcquisitionController{std::move(impl)}};
}

AcquisitionController::AcquisitionController(std::unique_ptr<Impl> impl) noexcept
    : impl_{std::move(impl)}
{
}

AcquisitionController::~AcquisitionController()
{
  assert(!impl_->on_worker_thread() && "the controller must not be destroyed on its worker");
  shutdown();
}

Expected<void> AcquisitionController::start(WorkerInit init)
{
  if (auto refused = impl_->launch_worker(std::move(init))) {
    return std::unexpected(std::move(*refused));
  }
  // Start step 2. No controller lock is held, so a blocking hook blocks only start.
  if (before_init_wait_) {
    before_init_wait_();
  }
  return impl_->await_init();
}

void AcquisitionController::shutdown() noexcept
{
  impl_->shutdown();
}

Expected<Feed> AcquisitionController::feed_open(const FeedOptions& options)
{
  return impl_->open(LeaseKind::kFeed, options.capacity, options.deadline);
}

ControllerStatus AcquisitionController::status() const
{
  return impl_->status();
}

Feed AcquisitionController::make_feed(std::unique_ptr<FrameSubscription> subscription,
                                      std::shared_ptr<detail::LeaseLink> link) noexcept
{
  return Feed{std::move(subscription), std::move(link)};
}

// -----------------------------------------------------------------------------
// Feed
// -----------------------------------------------------------------------------

Feed::Feed(std::unique_ptr<FrameSubscription> subscription,
           std::shared_ptr<detail::LeaseLink> link) noexcept
    : subscription_{std::move(subscription)}, link_{std::move(link)}
{
}

Feed::Feed(Feed&& other) noexcept
    : subscription_{std::move(other.subscription_)}, link_{std::move(other.link_)}
{
}

Feed& Feed::operator=(Feed&& other) noexcept
{
  if (this == &other) {
    return *this;
  }
  // The old link holds a null pointer before its subscription goes away.
  close();
  subscription_.reset();
  subscription_ = std::move(other.subscription_);
  link_ = std::move(other.link_);
  return *this;
}

Feed::~Feed()
{
  close();
}

Expected<std::optional<ImageFrame>> Feed::take(std::chrono::milliseconds timeout)
{
  if (!subscription_) {
    return std::unexpected(
        acquisition_error(AcquisitionCode::kFeedClosed, "the feed is empty after a move"));
  }
  return subscription_->take(timeout);
}

Expected<std::optional<ImageFrame>> Feed::try_take()
{
  if (!subscription_) {
    return std::unexpected(
        acquisition_error(AcquisitionCode::kFeedClosed, "the feed is empty after a move"));
  }
  return subscription_->try_take();
}

void Feed::close() noexcept
{
  if (link_) {
    link_->release();
  }
}

FrameSubscriptionStats Feed::stats() const
{
  if (!subscription_) {
    return FrameSubscriptionStats{};
  }
  return subscription_->stats();
}

// -----------------------------------------------------------------------------
// ControllerTestAccess
// -----------------------------------------------------------------------------

namespace detail {

void ControllerTestAccess::set_before_init_wait(AcquisitionController& controller,
                                                std::function<void()> hook)
{
  controller.before_init_wait_ = std::move(hook);
}

}  // namespace detail

}  // namespace venimapping::camera
