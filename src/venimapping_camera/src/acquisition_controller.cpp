// -----------------------------------------------------------------------------
//  Filename: acquisition_controller.cpp
//
//  Purpose:  Implements the option checks, the controller facade, the feed, and the
//            private test seam. The control block and the stream session hold the rest.
//
//  Copyright (C) 2026 Logan Kaising.  All rights reserved.
// -----------------------------------------------------------------------------

#include "venimapping_camera/acquisition_controller.hpp"

#include <cmath>

#include "venimapping_camera/types/acquisition_error.hpp"

#include "acquisition_support/control_block.hpp"
#include "acquisition_support/controller_test_access.hpp"
#include "acquisition_support/lease_link.hpp"
#include "acquisition_support/profile_readback.hpp"
#include "acquisition_support/stream_formats.hpp"
#include "acquisition_support/stream_session.hpp"

namespace venimapping::camera {

namespace {

using detail::LeaseKind;
using detail::RequestState;
using SteadyClock = std::chrono::steady_clock;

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
  if (!acquisition_support::is_allowed(profile, profile.pixel_format)) {
    return invalid_option(std::format("profile.pixel_format {} is not in the allowed formats {}",
                                      profile.pixel_format,
                                      acquisition_support::format_list(profile.allowed_formats)));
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

}  // namespace

// -----------------------------------------------------------------------------
// Impl
// -----------------------------------------------------------------------------

struct AcquisitionController::Impl {
  Impl(CameraGateway& gateway, FrameSource& frames, ControllerOptions options)
      : control{std::make_shared<detail::ControlBlock>()},
        session{gateway, frames, std::move(options.profile), control}
  {
  }

  Impl(const Impl&) = delete;
  Impl(Impl&&) = delete;
  Impl& operator=(const Impl&) = delete;
  Impl& operator=(Impl&&) = delete;
  ~Impl() = default;

  // Any thread. Waits until the worker completes the request or the deadline passes.
  [[nodiscard]] Expected<Feed> open(LeaseKind kind,
                                    std::size_t capacity,
                                    std::chrono::milliseconds timeout) const
  {
    auto request = std::make_shared<RequestState>(kind, capacity, deadline_after(timeout));
    bool posted = false;
    {
      // Pin ControlBlock across post_request so a concurrent controller destructor cannot
      // free it before post_request returns, then drop the reference before wait().
      const std::shared_ptr<detail::ControlBlock> pinned = control;
      posted = pinned->post_request(request);
    }
    if (!posted) {
      return std::unexpected(detail::feed_closed_error());
    }
    return request->wait();
  }

  // Each lease link holds it too, so it can outlive the controller.
  const std::shared_ptr<detail::ControlBlock> control;
  // Only the worker thread uses it.
  detail::StreamSession session;
};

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
  assert(!impl_->control->on_worker_thread() &&
         "the controller must not be destroyed on its worker");
  shutdown();
}

Expected<void> AcquisitionController::start(WorkerInit init)
{
  detail::StreamSession& session = impl_->session;
  auto refused = impl_->control->launch_worker(
      std::move(init), [&session](const WorkerInit& worker_init) { session.run(worker_init); });
  if (refused) {
    return std::unexpected(std::move(*refused));
  }
  // Start step 2. No controller lock is held, so a blocking hook blocks only start.
  if (before_init_wait_) {
    before_init_wait_();
  }
  return impl_->control->await_init();
}

void AcquisitionController::shutdown() noexcept
{
  // Pin ControlBlock across shutdown() so a concurrent destructor that observes kShutDown
  // cannot free it while this call unlocks and returns.
  const std::shared_ptr<detail::ControlBlock> control = impl_->control;
  control->shutdown();
}

Expected<Feed> AcquisitionController::feed_open(const FeedOptions& options)
{
  return impl_->open(LeaseKind::kFeed, options.capacity, options.deadline);
}

ControllerStatus AcquisitionController::status() const
{
  return impl_->control->status();
}

// -----------------------------------------------------------------------------
// Feed
// -----------------------------------------------------------------------------

Feed::Feed(std::shared_ptr<FrameSubscription> subscription,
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
  // close() runs first, so the old subscription is closed before its last owner goes away.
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

std::size_t ControllerTestAccess::queued_requests(const AcquisitionController& controller)
{
  return controller.impl_->control->queued_requests();
}

}  // namespace detail

}  // namespace venimapping::camera
