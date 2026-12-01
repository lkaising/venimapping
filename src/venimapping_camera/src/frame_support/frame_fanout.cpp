// -----------------------------------------------------------------------------
//  Filename: frame_fanout.cpp
//
//  Purpose:  Implements the bounded queues, admission checks, and counters of the fan-out.
//
//  Copyright (C) 2026 Logan Kaising.  All rights reserved.
// -----------------------------------------------------------------------------

#include "frame_support/frame_fanout.hpp"

#include <utility>

#include "venimapping_camera/types/acquisition_error.hpp"

namespace venimapping::camera::frame_support {

namespace {

// A stamp further than this from host realtime has another time basis, for example
// the camera clock when use_ros_time is false.
constexpr std::uint64_t kStampBasisLimitNs = 1'000'000'000;

using FrameResult = Expected<std::optional<ImageFrame>>;

// Takes frame references out of the queues under the fan-out lock. It keeps one
// reference per distinct frame, so the last reference of a payload drops after
// the unlock. Each open queue holds a suffix of the admitted pushes, so one
// operation meets at most kMaxQueueCapacity distinct frames.
class FrameHolders final {
 public:
  void take(std::optional<ImageFrame> frame) noexcept
  {
    if (!frame) {
      return;
    }
    // Occupied holders come first, so no duplicate can follow an empty holder.
    for (auto& holder : holders_) {
      if (!holder) {
        holder = std::move(frame);
        return;
      }
      if (holder->receive_seq() == frame->receive_seq()) {
        return;
      }
    }
    // Only a broken suffix rule gets here. frame then releases under the lock, which is
    // slow but correct.
  }

 private:
  std::array<std::optional<ImageFrame>, kMaxQueueCapacity> holders_;
};

[[nodiscard]] std::size_t ring_slot(const QueueBlock& queue, std::size_t offset) noexcept
{
  return (queue.head + offset) % queue.ring.size();
}

[[nodiscard]] std::optional<ImageFrame>& ring_at(QueueBlock& queue, std::size_t offset) noexcept
{
  return queue.ring.at(ring_slot(queue, offset));
}

[[nodiscard]] std::optional<ImageFrame> pop_oldest(QueueBlock& queue) noexcept
{
  std::optional<ImageFrame> frame = std::exchange(ring_at(queue, 0), std::nullopt);
  queue.head = ring_slot(queue, 1);
  --queue.pending_frames;
  return frame;
}

void drop_oldest(QueueBlock& queue, FrameHolders& holders) noexcept
{
  holders.take(pop_oldest(queue));
}

void push_frame(QueueBlock& queue, const ImageFrame& frame, FrameHolders& holders) noexcept
{
  // The callback never waits for space, so a full queue gives up its oldest frame.
  if (queue.pending_frames == queue.capacity) {
    drop_oldest(queue, holders);
    ++queue.queue_evictions;
  }
  ring_at(queue, queue.pending_frames) = frame;
  ++queue.pending_frames;
  ++queue.frames_delivered;
  queue.pull_cv.notify_one();
}

void clear_queue(QueueBlock& queue, FrameHolders& holders) noexcept
{
  while (queue.pending_frames > 0) {
    drop_oldest(queue, holders);
    ++queue.frames_cleared;
  }
}

// The caller holds the fan-out lock and unlinks the queue node itself.
void close_queue(QueueBlock& queue, FrameHolders& holders) noexcept
{
  queue.closed = true;
  clear_queue(queue, holders);
  queue.pull_cv.notify_all();
}

[[nodiscard]] constexpr std::uint64_t stamp_distance(std::int64_t stamp,
                                                     std::int64_t realtime) noexcept
{
  // Unsigned arithmetic, so stamps far from realtime cannot overflow the difference.
  const auto stamp_bits = static_cast<std::uint64_t>(stamp);
  const auto realtime_bits = static_cast<std::uint64_t>(realtime);
  return stamp > realtime ? stamp_bits - realtime_bits : realtime_bits - stamp_bits;
}

[[nodiscard]] std::chrono::steady_clock::time_point deadline_after(
    std::chrono::milliseconds timeout)
{
  const auto now = std::chrono::steady_clock::now();
  // A very long timeout would overflow the time point.
  const auto room = std::chrono::duration_cast<std::chrono::milliseconds>(
      std::chrono::steady_clock::time_point::max() - now);
  if (timeout >= room) {
    return std::chrono::steady_clock::time_point::max();
  }
  return now + timeout;
}

[[nodiscard]] std::uint64_t consumer_token() noexcept
{
  static std::atomic<std::uint64_t> next_token{kUnboundConsumer + 1};
  thread_local const std::uint64_t token = next_token.fetch_add(1);
  return token;
}

enum class PullFailure : std::uint8_t {
  kClosed,
  kWrongThread,
};

using LockedPull = std::expected<std::optional<ImageFrame>, PullFailure>;

// Empty for a pull that does not wait.
using PullDeadline = std::optional<std::chrono::steady_clock::time_point>;

[[nodiscard]] Error to_pull_error(PullFailure failure)
{
  switch (failure) {
    case PullFailure::kClosed:
      return acquisition_error(AcquisitionCode::kFeedClosed, "the frame subscription is closed");
    case PullFailure::kWrongThread:
      return acquisition_error(
          AcquisitionCode::kWrongThread,
          "a frame subscription pull came from a thread other than its consumer thread");
  }
  std::unreachable();
}

// Holds the shared state and its own queue block and no reference to the source,
// so it stays usable after the source is gone.
class FanoutSubscription final : public FrameSubscription {
 public:
  FanoutSubscription(std::shared_ptr<SharedState> state, std::shared_ptr<QueueBlock> queue) noexcept
      : state_{std::move(state)}, queue_{std::move(queue)}
  {
  }

  ~FanoutSubscription() override { close(); }

  FanoutSubscription(const FanoutSubscription&) = delete;
  FanoutSubscription(FanoutSubscription&&) = delete;
  FanoutSubscription& operator=(const FanoutSubscription&) = delete;
  FanoutSubscription& operator=(FanoutSubscription&&) = delete;

  [[nodiscard]] FrameResult take(std::chrono::milliseconds timeout) override
  {
    if (timeout <= std::chrono::milliseconds::zero()) {
      return try_take();
    }
    return pull(deadline_after(timeout));
  }

  [[nodiscard]] FrameResult try_take() override { return pull(std::nullopt); }

  void close() noexcept override
  {
    FrameHolders holders;
    QueueList detached;
    {
      const std::lock_guard lock{state_->mutex};
      QueueBlock& queue = *queue_;
      if (queue.closed) {
        return;
      }
      if (queue.open_queue_position) {
        detached.splice(detached.end(), state_->queues, *queue.open_queue_position);
        queue.open_queue_position.reset();
      }
      close_queue(queue, holders);
    }
  }

  [[nodiscard]] FrameSubscriptionStats stats() const override
  {
    const std::lock_guard lock{state_->mutex};
    return FrameSubscriptionStats{
        .frames_delivered = queue_->frames_delivered,
        .queue_evictions = queue_->queue_evictions,
        .frames_cleared = queue_->frames_cleared,
    };
  }

 private:
  [[nodiscard]] FrameResult pull(PullDeadline deadline)
  {
    // Error results allocate their text, so they are built after the unlock.
    return pull_under_lock(deadline).transform_error(to_pull_error);
  }

  [[nodiscard]] LockedPull pull_under_lock(PullDeadline deadline)
  {
    const std::uint64_t caller_token = consumer_token();
    std::unique_lock lock{state_->mutex};
    QueueBlock& queue = *queue_;
    if (queue.closed) {
      return std::unexpected(PullFailure::kClosed);
    }
    if (queue.consumer != kUnboundConsumer && queue.consumer != caller_token) {
      return std::unexpected(PullFailure::kWrongThread);
    }

    queue.consumer = caller_token;
    if (deadline.has_value()) {
      ++queue.waiting_pulls;
      static_cast<void>(queue.pull_cv.wait_until(
          lock, *deadline, [&queue] { return queue.closed || queue.pending_frames > 0; }));
      --queue.waiting_pulls;
      if (queue.closed) {
        return std::unexpected(PullFailure::kClosed);
      }
    }

    if (queue.pending_frames == 0) {
      return std::optional<ImageFrame>{};
    }
    return pop_oldest(queue);
  }

  std::shared_ptr<SharedState> state_;
  std::shared_ptr<QueueBlock> queue_;
};

}  // namespace

FrameFanout::FrameFanout(FrameFanoutClock& clock)
    : clock_{clock}, state_{std::make_shared<SharedState>()}
{
}

FrameFanout::~FrameFanout()
{
  FrameHolders holders;
  QueueList detached;
  {
    const std::lock_guard lock{state_->mutex};
    for (const auto& queue : state_->queues) {
      queue->open_queue_position.reset();
      close_queue(*queue, holders);
    }
    detached.splice(detached.end(), state_->queues);
  }
}

Expected<std::unique_ptr<FrameSubscription>> FrameFanout::subscribe(const SubscribeOptions& options)
{
  if (options.capacity < kMinQueueCapacity || options.capacity > kMaxQueueCapacity) {
    return std::unexpected(acquisition_error(
        AcquisitionCode::kInvalidArgument,
        std::format("subscription capacity {} is outside the range {} to {}",
                    options.capacity,
                    kMinQueueCapacity,
                    kMaxQueueCapacity)));
  }

  // Allocate the queue, list node, and subscription before taking the fan-out lock.
  auto queue = std::make_shared<QueueBlock>(options.capacity);
  QueueList staging{queue};
  const auto node = staging.begin();
  std::unique_ptr<FrameSubscription> subscription =
      std::make_unique<FanoutSubscription>(state_, queue);

  {
    const std::lock_guard lock{state_->mutex};
    state_->queues.splice(state_->queues.end(), staging, node);
    queue->open_queue_position = node;
  }
  return subscription;
}

EpochStart FrameFanout::open_admission(std::uint8_t significant_bits)
{
  const std::lock_guard lock{state_->mutex};
  ++current_epoch_;
  boundary_ns_ = clock_.realtime_ns();
  significant_bits_ = significant_bits;
  admission_open_ = true;
  return EpochStart{.epoch = current_epoch_, .boundary_ns = boundary_ns_};
}

void FrameFanout::close_admission() noexcept
{
  FrameHolders holders;
  {
    const std::lock_guard lock{state_->mutex};
    admission_open_ = false;
    for (const auto& queue : state_->queues) {
      clear_queue(*queue, holders);
    }
  }
}

FrameSourceStats FrameFanout::stats() const
{
  FrameSourceStats result{};
  result.frames_received = frames_received_.load();
  result.frames_admitted = frames_admitted_.load();
  result.discarded_layout = discarded_layout_.load();
  result.discarded_stamp_basis = discarded_stamp_basis_.load();
  result.discarded_admission = discarded_admission_.load();
  result.callback_ns_max = callback_ns_max_.load();
  result.callback_ns_total = callback_ns_total_.load();
  {
    const std::lock_guard lock{state_->mutex};
    result.transport_lost = transport_lost_;
    result.last_admitted = last_admitted_;
    result.current_epoch = current_epoch_;
    result.admission_open = admission_open_;
  }
  return result;
}

void FrameFanout::set_transport_lost(std::optional<std::uint64_t> total)
{
  const std::lock_guard lock{state_->mutex};
  transport_lost_ = total;
}

std::size_t FrameFanout::waiting_pulls() const
{
  const std::lock_guard lock{state_->mutex};
  std::size_t waiting = 0;
  for (const auto& queue : state_->queues) {
    waiting += queue->waiting_pulls;
  }
  return waiting;
}

void FrameFanout::on_message(std::shared_ptr<const void> owner,
                             ImageFrameFields fields,
                             std::span<const std::byte> pixels)
{
  // Each message takes a number, also a discarded one, so a consumer gap shows the loss.
  fields.receive_seq = frames_received_.fetch_add(1) + 1;
  const auto started = clock_.steady_now();
  try_admit(std::move(owner), std::move(fields), pixels, started);
  record_callback_duration(started);
}

void FrameFanout::try_admit(std::shared_ptr<const void> owner,
                            ImageFrameFields fields,
                            std::span<const std::byte> pixels,
                            std::chrono::steady_clock::time_point received_at)
{
  const std::int64_t realtime = clock_.realtime_ns();
  const std::int64_t stamp = fields.host_stamp_ns;

  auto staged = ImageFrame::stage(std::move(fields), std::move(owner), pixels);
  if (!staged) {
    discarded_layout_.fetch_add(1);
    return;
  }

  if (stamp_distance(stamp, realtime) > kStampBasisLimitNs) {
    discarded_stamp_basis_.fetch_add(1);
    return;
  }

  // Declared before the lock, so each payload release happens after the unlock.
  std::optional<ImageFrame> incoming;
  FrameHolders holders;
  const std::lock_guard lock{state_->mutex};
  if (!admission_open_ || stamp <= boundary_ns_) {
    discarded_admission_.fetch_add(1);
    return;
  }

  auto& block = *staged;
  block->fields.stream_epoch = current_epoch_;
  block->fields.significant_bits = significant_bits_;
  incoming.emplace(ImageFrame{std::move(block)});
  for (const auto& queue : state_->queues) {
    push_frame(*queue, *incoming, holders);
  }
  last_admitted_ = received_at;
  frames_admitted_.fetch_add(1);
}

void FrameFanout::record_callback_duration(std::chrono::steady_clock::time_point started)
{
  const auto elapsed = std::max(
      std::chrono::duration_cast<std::chrono::nanoseconds>(clock_.steady_now() - started),
      std::chrono::nanoseconds::zero());
  const auto elapsed_ns = static_cast<std::uint64_t>(elapsed.count());
  callback_ns_total_.fetch_add(elapsed_ns);
  std::uint64_t observed_max = callback_ns_max_.load();
  while (elapsed_ns > observed_max &&
         !callback_ns_max_.compare_exchange_weak(observed_max, elapsed_ns)) {
    // A failed exchange refreshes observed_max before the next comparison.
  }
}

}  // namespace venimapping::camera::frame_support
