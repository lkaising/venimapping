// -----------------------------------------------------------------------------
//  Filename: fake_frame_source.cpp
//
//  Purpose:  Implements the fake frame source and its subscription decorator.
//
//  Copyright (C) 2026 Logan Kaising.  All rights reserved.
// -----------------------------------------------------------------------------

#include "fake_frame_source.hpp"

#include <gtest/gtest.h>

namespace venimapping::camera::fakes {

struct SubscriptionHooks {
  struct Record {
    // Kept after the decorator goes away, because a closed subscription keeps its stats.
    std::shared_ptr<FrameSubscription> inner;
    std::size_t calls = 0;
    std::vector<std::uint64_t> taken;
    bool hold_armed = false;
    bool held = false;
    std::uint64_t generation = 0;
    std::uint64_t released_through = 0;
  };

  mutable std::mutex mutex;
  mutable std::condition_variable changed;
  // A std::map keeps each Record at one address, so a held call can wait on its reference.
  std::map<std::size_t, Record> records;
  std::size_t opened = 0;
  std::function<void(EpochStart)> on_open_admission;
  std::function<void(std::string)> event_sink;
};

namespace {

using FrameResult = Expected<std::optional<ImageFrame>>;

// Counts, holds, and records each pull, then forwards it to the fan-out subscription.
class HookedSubscription final : public FrameSubscription {
 public:
  HookedSubscription(std::shared_ptr<SubscriptionHooks> hooks,
                     std::size_t index,
                     std::shared_ptr<FrameSubscription> inner) noexcept
      : hooks_{std::move(hooks)}, index_{index}, inner_{std::move(inner)}
  {
  }

  // The hooks keep the inner subscription for its stats, so the close must be explicit.
  ~HookedSubscription() override { close(); }

  HookedSubscription(const HookedSubscription&) = delete;
  HookedSubscription(HookedSubscription&&) = delete;
  HookedSubscription& operator=(const HookedSubscription&) = delete;
  HookedSubscription& operator=(HookedSubscription&&) = delete;

  [[nodiscard]] FrameResult take(std::chrono::milliseconds timeout) override
  {
    before_pull();
    FrameResult result = inner_->take(timeout);
    after_pull(result);
    return result;
  }

  [[nodiscard]] FrameResult try_take() override
  {
    before_pull();
    FrameResult result = inner_->try_take();
    after_pull(result);
    return result;
  }

  void close() noexcept override { inner_->close(); }

  [[nodiscard]] FrameSubscriptionStats stats() const override { return inner_->stats(); }

 private:
  void before_pull()
  {
    std::unique_lock lock{hooks_->mutex};
    SubscriptionHooks::Record& record = hooks_->records[index_];
    ++record.calls;
    hooks_->changed.notify_all();
    if (!record.hold_armed) {
      return;
    }
    record.hold_armed = false;
    record.held = true;
    hooks_->changed.notify_all();
    const std::uint64_t generation = record.generation;
    // The limit lets the caller go on if a test never releases it.
    if (!hooks_->changed.wait_for(lock, TestClock::kWaitLimit, [&record, generation] {
          return record.released_through >= generation;
        })) {
      ADD_FAILURE() << "the take hold on subscription " << index_ << " was not released";
    }
  }

  void after_pull(const FrameResult& result)
  {
    if (!result.has_value() || !result->has_value()) {
      return;
    }
    const std::uint64_t seq = (*result)->receive_seq();
    const std::lock_guard lock{hooks_->mutex};
    hooks_->records[index_].taken.push_back(seq);
  }

  std::shared_ptr<SubscriptionHooks> hooks_;
  std::size_t index_;
  std::shared_ptr<FrameSubscription> inner_;
};

}  // namespace

FakeFrameSource::FakeFrameSource(TestClock& clock)
    : clock_{clock}, hooks_{std::make_shared<SubscriptionHooks>()}, fanout_{clock}
{
}

FakeFrameSource::~FakeFrameSource() = default;

void FakeFrameSource::inject(std::uint32_t width,
                             std::uint32_t height,
                             std::optional<std::int64_t> host_stamp_ns)
{
  if (!host_stamp_ns) {
    clock_.advance(std::chrono::milliseconds{1});
    host_stamp_ns = clock_.realtime_ns();
  }
  auto payload = std::make_shared<std::vector<std::byte>>(std::size_t{width} * height);
  const std::span<const std::byte> pixels{*payload};
  ImageFrameFields fields{
      .width = width,
      .height = height,
      .step = width,
      .encoding = "mono8",
      .tf_frame = "camera_optical_frame",
      .host_stamp_ns = *host_stamp_ns,
  };
  fanout_.on_message(std::move(payload), std::move(fields), pixels);
}

void FakeFrameSource::set_matched_publishers(std::size_t n)
{
  matched_publishers_.store(n);
}

std::size_t FakeFrameSource::subscriptions_opened() const
{
  const std::lock_guard lock{hooks_->mutex};
  return hooks_->opened;
}

FrameSubscriptionStats FakeFrameSource::subscription_stats(std::size_t i) const
{
  std::shared_ptr<FrameSubscription> inner;
  {
    const std::lock_guard lock{hooks_->mutex};
    const auto found = hooks_->records.find(i);
    if (found != hooks_->records.end()) {
      inner = found->second.inner;
    }
  }
  if (!inner) {
    return FrameSubscriptionStats{};
  }
  return inner->stats();
}

bool FakeFrameSource::wait_for_take_calls(std::size_t i,
                                          std::size_t n,
                                          std::chrono::milliseconds limit) const
{
  std::unique_lock lock{hooks_->mutex};
  return hooks_->changed.wait_for(lock, limit, [this, i, n] {
    const auto found = hooks_->records.find(i);
    return found != hooks_->records.end() && found->second.inner && found->second.calls >= n;
  });
}

std::vector<std::uint64_t> FakeFrameSource::taken_seqs(std::size_t i) const
{
  const std::lock_guard lock{hooks_->mutex};
  const auto found = hooks_->records.find(i);
  if (found == hooks_->records.end()) {
    return {};
  }
  return found->second.taken;
}

void FakeFrameSource::arm_take_hold(std::size_t i)
{
  const std::lock_guard lock{hooks_->mutex};
  SubscriptionHooks::Record& record = hooks_->records[i];
  ++record.generation;
  record.hold_armed = true;
  record.held = false;
}

bool FakeFrameSource::wait_until_take_held(std::size_t i, std::chrono::milliseconds limit) const
{
  std::unique_lock lock{hooks_->mutex};
  return hooks_->changed.wait_for(lock, limit, [this, i] {
    const auto found = hooks_->records.find(i);
    return found != hooks_->records.end() && found->second.held;
  });
}

void FakeFrameSource::release_take_hold(std::size_t i)
{
  {
    const std::lock_guard lock{hooks_->mutex};
    SubscriptionHooks::Record& record = hooks_->records[i];
    record.released_through = record.generation;
  }
  hooks_->changed.notify_all();
}

void FakeFrameSource::on_open_admission(std::function<void(EpochStart)> callback)
{
  const std::lock_guard lock{hooks_->mutex};
  hooks_->on_open_admission = std::move(callback);
}

void FakeFrameSource::set_event_sink(std::function<void(std::string)> sink)
{
  const std::lock_guard lock{hooks_->mutex};
  hooks_->event_sink = std::move(sink);
}

Expected<std::unique_ptr<FrameSubscription>> FakeFrameSource::subscribe(
    const SubscribeOptions& options)
{
  emit(std::format("source subscribe {}", options.capacity));
  auto subscribed = fanout_.subscribe(options);
  if (!subscribed) {
    return std::unexpected(std::move(subscribed.error()));
  }
  std::shared_ptr<FrameSubscription> inner{std::move(*subscribed)};
  std::unique_ptr<FrameSubscription> hooked;
  {
    const std::lock_guard lock{hooks_->mutex};
    const std::size_t index = hooks_->opened;
    hooked = std::make_unique<HookedSubscription>(hooks_, index, inner);
    hooks_->records[index].inner = std::move(inner);
    ++hooks_->opened;
  }
  hooks_->changed.notify_all();
  return hooked;
}

std::size_t FakeFrameSource::matched_publishers() const
{
  emit("source matched_publishers");
  return matched_publishers_.load();
}

EpochStart FakeFrameSource::open_admission(std::uint8_t significant_bits)
{
  const EpochStart epoch = fanout_.open_admission(significant_bits);
  emit(std::format("source open_admission {}", static_cast<unsigned>(significant_bits)));
  std::function<void(EpochStart)> callback;
  {
    const std::lock_guard lock{hooks_->mutex};
    callback = hooks_->on_open_admission;
  }
  if (callback) {
    callback(epoch);
  }
  return epoch;
}

void FakeFrameSource::close_admission() noexcept
{
  fanout_.close_admission();
  // emit() can throw, for example std::bad_alloc in the event log. The port declares
  // close_admission() noexcept, so a throw here would end the process.
  try {
    emit("source close_admission");
  } catch (...) {
    static_cast<void>(std::fputs("FakeFrameSource lost the close_admission event\n", stderr));
  }
}

FrameSourceStats FakeFrameSource::stats() const
{
  return fanout_.stats();
}

void FakeFrameSource::emit(std::string event) const
{
  std::function<void(std::string)> sink;
  {
    const std::lock_guard lock{hooks_->mutex};
    sink = hooks_->event_sink;
  }
  if (sink) {
    sink(std::move(event));
  }
}

}  // namespace venimapping::camera::fakes
