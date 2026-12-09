// -----------------------------------------------------------------------------
//  Filename: acquisition_controller.cpp
//
//  Purpose:  Implements the option checks, the controller facade, the feed, and the
//            private test seam. The control block and the stream session hold the rest.
//
//  Copyright (C) 2026 Logan Kaising.  All rights reserved.
// -----------------------------------------------------------------------------

#include "venimapping_camera/acquisition_controller.hpp"

#include <algorithm>
#include <cmath>

#include "venimapping_camera/types/acquisition_error.hpp"

#include "acquisition_support/control_block.hpp"
#include "acquisition_support/controller_test_access.hpp"
#include "acquisition_support/stream_formats.hpp"
#include "acquisition_support/stream_session.hpp"

namespace venimapping::camera {

namespace {

using detail::LeaseKind;
using detail::RequestState;
using SteadyClock = std::chrono::steady_clock;

[[nodiscard]] SteadyClock::time_point deadline_after(std::chrono::milliseconds timeout) noexcept
{
  const auto now = SteadyClock::now();
  // Clamp non-positive or huge timeouts to prevent steady_clock overflow.
  if (timeout <= std::chrono::milliseconds::zero()) {
    return now;
  }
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
  if (!std::ranges::contains(profile.allowed_formats, profile.pixel_format)) {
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
  if (options.linger != std::chrono::milliseconds::zero()) {
    return invalid_option(std::format(
        "linger {} ms is not supported; the stream stops at the last release",
        options.linger.count()));
  }
  return std::nullopt;
}

[[nodiscard]] Error deadline_passed_error()
{
  return acquisition_error(AcquisitionCode::kDeadlinePassed,
                           "the get image deadline passed before a fresh frame was accepted");
}

// Runs on the caller thread with only the Feed, so a controller destroyed meanwhile is safe.
// The steady clock at acceptance decides, because a frame carries no queue entry time.
[[nodiscard]] Expected<ImageFrame> take_fresh(Feed& feed,
                                              std::uint64_t cutoff,
                                              SteadyClock::time_point deadline)
{
  while (true) {
    const auto now = SteadyClock::now();
    if (now >= deadline) {
      return std::unexpected(deadline_passed_error());
    }
    // ceil keeps the wait at 1 ms or more, so take never acts as try_take here.
    auto taken = feed.take(std::chrono::ceil<std::chrono::milliseconds>(deadline - now));
    if (!taken) {
      return std::unexpected(std::move(taken.error()));
    }
    std::optional<ImageFrame>& frame = *taken;
    if (!frame.has_value()) {
      continue;
    }
    const auto accepted_at = SteadyClock::now();
    if (accepted_at >= deadline) {
      return std::unexpected(deadline_passed_error());
    }
    // A frame at or below R took its sequence before the request and pushed after the link.
    if (frame->receive_seq() <= cutoff) {
      continue;
    }
    return std::move(*frame);
  }
}

}  // namespace

struct AcquisitionController::Impl {
  Impl(CameraGateway& gateway, FrameSource& frames, ControllerOptions options)
      : control{std::make_shared<detail::ControlBlock>()},
        session{gateway, frames, std::move(options.profile), control}
  {
  }

  // Touches no Impl member after post_request(), so a caller may wait across destruction.
  [[nodiscard]] Expected<Feed> post_and_wait(const std::shared_ptr<RequestState>& request) const
  {
    bool posted = false;
    {
      // Pin ControlBlock across post_request() only; drop before wait().
      const std::shared_ptr<detail::ControlBlock> pinned = control;
      posted = pinned->post_request(request);
    }
    if (!posted) {
      return std::unexpected(detail::feed_closed_error());
    }
    return request->wait();
  }

  const std::shared_ptr<detail::ControlBlock> control;
  detail::StreamSession session;
};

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
  if (auto refused = impl_->control->launch_worker(
          std::move(init),
          [this](const WorkerInit& worker_init) { impl_->session.run(worker_init); })) {
    return std::unexpected(std::move(*refused));
  }
  // Run test hook with no lock held.
  if (before_init_wait_) {
    before_init_wait_();
  }
  return impl_->control->await_init();
}

void AcquisitionController::shutdown() noexcept
{
  // Pin ControlBlock across shutdown() against a concurrent destructor.
  const std::shared_ptr<detail::ControlBlock> control = impl_->control;
  control->shutdown();
}

Expected<Feed> AcquisitionController::feed_open(const FeedOptions& options)
{
  return impl_->post_and_wait(std::make_shared<RequestState>(
      LeaseKind::kFeed, options.capacity, deadline_after(options.deadline)));
}

Expected<ImageFrame> AcquisitionController::get_image(const GetImageOptions& options)
{
  // One deadline for the worker request and the take loop (design section 8).
  const auto deadline = deadline_after(options.deadline);
  const auto request = std::make_shared<RequestState>(LeaseKind::kGetImage, 1, deadline);
  auto delivered = impl_->post_and_wait(request);
  if (!delivered) {
    return std::unexpected(std::move(delivered.error()));
  }
  // The local Feed closes its subscription and posts the release before each return.
  Feed feed{std::move(*delivered)};
  return take_fresh(feed, request->cutoff(), deadline);
}

ControllerStatus AcquisitionController::status() const
{
  return impl_->control->status();
}

Feed::Feed(std::shared_ptr<FrameSubscription> subscription,
           std::shared_ptr<detail::LeaseLink> link) noexcept
    : subscription_{std::move(subscription)}, link_{std::move(link)}
{
}

Feed::Feed(Feed&& other) noexcept = default;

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
  return subscription_ ? subscription_->stats() : FrameSubscriptionStats{};
}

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
