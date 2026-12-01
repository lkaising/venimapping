// -----------------------------------------------------------------------------
//  Filename: frame_fanout.hpp
//
//  Purpose:  Declares the private frame fan-out core: queues, admission, and counters.
//
//  Copyright (C) 2026 Logan Kaising.  All rights reserved.
// -----------------------------------------------------------------------------

#pragma once

#include <condition_variable>
#include <list>

#include "venimapping_camera/frame_source.hpp"

namespace venimapping::camera::frame_support {

inline constexpr std::size_t kMinQueueCapacity = 1;
// Each ring and FrameHolders have this many slots, so a push or a clear under the lock
// never allocates and can keep each distinct frame until the unlock.
inline constexpr std::size_t kMaxQueueCapacity = 4;

// Injectable, so a test can order the epoch boundary and each stamp.
class FrameFanoutClock {
 public:
  FrameFanoutClock(const FrameFanoutClock&) = delete;
  FrameFanoutClock(FrameFanoutClock&&) = delete;
  FrameFanoutClock& operator=(const FrameFanoutClock&) = delete;
  FrameFanoutClock& operator=(FrameFanoutClock&&) = delete;
  virtual ~FrameFanoutClock() = default;

  // Host CLOCK_REALTIME in nanoseconds since the Unix epoch.
  [[nodiscard]] virtual std::int64_t realtime_ns() const = 0;
  [[nodiscard]] virtual std::chrono::steady_clock::time_point steady_now() const = 0;

 protected:
  FrameFanoutClock() = default;
};

struct QueueBlock;
using QueueList = std::list<std::shared_ptr<QueueBlock>>;

// The consumer token of a queue that no pull has bound.
inline constexpr std::uint64_t kUnboundConsumer = 0;

// One block per subscription. Fields are guarded by the fan-out lock in SharedState.
struct QueueBlock {
  explicit QueueBlock(std::size_t queue_capacity) noexcept : capacity{queue_capacity} {}

  std::size_t capacity;
  // Fixed storage, so a push under the lock never allocates.
  std::array<std::optional<ImageFrame>, kMaxQueueCapacity> ring;
  std::size_t head = 0;
  std::size_t pending_frames = 0;
  std::condition_variable pull_cv;
  bool closed = false;
  // Points into SharedState::queues while the queue is linked.
  std::optional<QueueList::iterator> open_queue_position;
  // A per-thread token and not a std::thread::id, because a new thread can get the
  // ID of a finished one. kUnboundConsumer until the first pull binds the consumer thread.
  std::uint64_t consumer = kUnboundConsumer;
  // Timed pulls inside pull_cv.wait_until. A reader under the mutex sees a nonzero count
  // only while a pull waits, because a pull with a ready frame never unlocks.
  std::size_t waiting_pulls = 0;
  std::uint64_t frames_delivered = 0;
  std::uint64_t queue_evictions = 0;
  std::uint64_t frames_cleared = 0;
};

// Subscriptions share this block with the source, so they stay valid after the source is gone.
struct SharedState {
  std::mutex mutex;
  QueueList queues;
};

// The adapter and the test fake each hold one by value, so both share one admission path.
// The clock must outlive the FrameFanout.
class FrameFanout final {
 public:
  explicit FrameFanout(FrameFanoutClock& clock);
  // Closes each remaining queue, so a waiting or later pull returns kFeedClosed.
  ~FrameFanout();

  FrameFanout(const FrameFanout&) = delete;
  FrameFanout(FrameFanout&&) = delete;
  FrameFanout& operator=(const FrameFanout&) = delete;
  FrameFanout& operator=(FrameFanout&&) = delete;

  [[nodiscard]] Expected<std::unique_ptr<FrameSubscription>> subscribe(
      const SubscribeOptions& options);
  [[nodiscard]] EpochStart open_admission(std::uint8_t significant_bits);
  void close_admission() noexcept;
  [[nodiscard]] FrameSourceStats stats() const;

  // The adapter reports the RMW message_lost total. Empty means no event support.
  void set_transport_lost(std::optional<std::uint64_t> total);

  // A close before a pull waits returns kFeedClosed without a wake. A test reads this
  // count to close a queue or destroy the source only while a pull waits.
  [[nodiscard]] std::size_t waiting_pulls() const;

  // Overwrites receive_seq, stream_epoch, and significant_bits in fields.
  void on_message(std::shared_ptr<const void> owner,
                  ImageFrameFields fields,
                  std::span<const std::byte> pixels);

 private:
  // Releases local frame references outside the lock, before on_message reads the end time.
  void try_admit(std::shared_ptr<const void> owner,
                 ImageFrameFields fields,
                 std::span<const std::byte> pixels,
                 std::chrono::steady_clock::time_point received_at);

  void record_callback_duration(std::chrono::steady_clock::time_point started);

  FrameFanoutClock& clock_;
  std::shared_ptr<SharedState> state_;

  // Guarded by state_->mutex.
  bool admission_open_ = false;
  std::uint32_t current_epoch_ = 0;
  std::int64_t boundary_ns_ = 0;
  std::uint8_t significant_bits_ = 0;
  std::optional<std::chrono::steady_clock::time_point> last_admitted_;
  std::optional<std::uint64_t> transport_lost_;

  // Atomic, because the callback writes most of them outside the lock.
  std::atomic<std::uint64_t> frames_received_{0};
  std::atomic<std::uint64_t> frames_admitted_{0};
  std::atomic<std::uint64_t> discarded_layout_{0};
  std::atomic<std::uint64_t> discarded_stamp_basis_{0};
  std::atomic<std::uint64_t> discarded_admission_{0};
  std::atomic<std::uint64_t> callback_ns_max_{0};
  std::atomic<std::uint64_t> callback_ns_total_{0};
};

}  // namespace venimapping::camera::frame_support
