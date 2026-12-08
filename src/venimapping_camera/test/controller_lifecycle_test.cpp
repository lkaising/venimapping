// -----------------------------------------------------------------------------
//  Filename: controller_lifecycle_test.cpp
//
//  Purpose:  Tests the controller lifecycle, shutdown, and feed ownership.
//
//  Copyright (C) 2026 Logan Kaising.  All rights reserved.
// -----------------------------------------------------------------------------

#include "acquisition_support/controller_test_access.hpp"
#include "controller_test_support.hpp"

namespace venimapping::camera::test_support {
namespace {

using detail::ControllerTestAccess;
using namespace std::chrono_literals;

#if defined(__SANITIZE_THREAD__) || defined(__SANITIZE_ADDRESS__)
constexpr bool kSanitizedBuild = true;
#elif defined(__has_feature)
#if __has_feature(thread_sanitizer) || __has_feature(address_sanitizer)
constexpr bool kSanitizedBuild = true;
#else
constexpr bool kSanitizedBuild = false;
#endif
#else
constexpr bool kSanitizedBuild = false;
#endif

// Section 11 repeats each lifecycle overlap case 20 times under the sanitizers, so a rare
// order shows. A plain build runs fewer, to keep the suite fast.
constexpr int kLifecycleRuns = kSanitizedBuild ? 20 : 3;
constexpr int kDestroyRuns = 1000;

TEST_F(Controller, QueuedBeforeStart)
{
  std::optional<Expected<Feed>> result;
  std::atomic<bool> returned{false};
  LimitedThread caller{[&] {
    result.emplace(rig_.open());
    returned.store(true);
  }};

  ASSERT_TRUE(wait_for([this] { return ControllerTestAccess::queued_requests(*rig_.controller) == 1U; }));
  EXPECT_FALSE(returned.load()) << "the request did not wait for start";
  ASSERT_TRUE(rig_.start());
  caller.join_within(kWaitLimit, "the queued feed_open");

  ASSERT_TRUE(result.has_value());
  ASSERT_TRUE(result->has_value()) << describe(*result);
  rig_.source.inject(kFrameWidth, kFrameHeight);
  const auto taken = (*result)->take(1000ms);
  ASSERT_TRUE(taken.has_value()) << describe(taken);
  EXPECT_TRUE(taken->has_value());
}

TEST_F(Controller, InitFailure)
{
  std::optional<Expected<Feed>> queued;
  LimitedThread caller{[&] { queued.emplace(rig_.open()); }};
  // The request waits in the queue before start, so the init failure must complete it.
  ASSERT_TRUE(wait_for([this] { return ControllerTestAccess::queued_requests(*rig_.controller) == 1U; }));

  const auto started =
      rig_.controller->start([]() -> Expected<void> { return std::unexpected(fake_gateway_timeout()); });

  ASSERT_FALSE(started.has_value());
  EXPECT_EQ(started.error().domain(), ErrorDomain::kGateway);
  EXPECT_EQ(started.error().code(), fakes::kGatewayResponseTimeout);
  caller.join_within(kWaitLimit, "the queued feed_open");
  EXPECT_TRUE(is_code(queued, AcquisitionCode::kFeedClosed));
  EXPECT_TRUE(rig_.gateway.calls().empty());
  EXPECT_TRUE(is_code(rig_.open(), AcquisitionCode::kFeedClosed));
  EXPECT_EQ(rig_.status().state, StreamState::kShutDown);
}

TEST_F(Controller, ShutdownFromInit)
{
  AcquisitionController& controller = *rig_.controller;
  std::optional<Expected<void>> started;

  const auto began = SteadyClock::now();
  LimitedThread caller{[&] {
    started.emplace(controller.start([&controller] {
      controller.shutdown();
      return Expected<void>{};
    }));
  }};
  caller.join_within(kWaitLimit, "start with a shutdown inside WorkerInit");
  const auto elapsed = SteadyClock::now() - began;

  EXPECT_TRUE(is_code(started, AcquisitionCode::kFeedClosed));
  EXPECT_LT(elapsed, 100ms);
  EXPECT_EQ(controller.status().state, StreamState::kShutDown);
}

TEST_F(Controller, ShutdownBeforeStart)
{
  struct Waiter {
    std::atomic<bool> returned{false};
    std::optional<Expected<Feed>> result;
    SteadyClock::time_point returned_at;
  };
  Waiter first;
  Waiter second;
  const auto wait_in = [this](Waiter& waiter) {
    auto result = rig_.open(FeedOptions{.deadline = 2000ms});
    waiter.returned_at = SteadyClock::now();
    waiter.result.emplace(std::move(result));
    waiter.returned.store(true);
  };
  LimitedThread first_caller{[&] { wait_in(first); }};
  LimitedThread second_caller{[&] { wait_in(second); }};
  ASSERT_TRUE(wait_for([this] { return ControllerTestAccess::queued_requests(*rig_.controller) == 2U; }));
  EXPECT_FALSE(first.returned.load()) << "the first caller returned before shutdown";
  EXPECT_FALSE(second.returned.load()) << "the second caller returned before shutdown";

  const auto shutdown_at = SteadyClock::now();
  rig_.controller->shutdown();
  first_caller.join_within(kWaitLimit, "the first queued feed_open");
  second_caller.join_within(kWaitLimit, "the second queued feed_open");

  for (const Waiter* waiter : {&first, &second}) {
    EXPECT_TRUE(is_code(waiter->result, AcquisitionCode::kFeedClosed));
    EXPECT_TRUE(waiter->returned_at >= shutdown_at) << "a caller returned before shutdown";
    EXPECT_LT(waiter->returned_at - shutdown_at, kTolerance);
  }
  EXPECT_TRUE(rig_.gateway.calls().empty());
  EXPECT_EQ(rig_.source.subscriptions_opened(), 0U);

  std::atomic<bool> init_ran{false};
  const auto started = rig_.controller->start([&init_ran] {
    init_ran.store(true);
    return Expected<void>{};
  });
  EXPECT_TRUE(is_code(started, AcquisitionCode::kFeedClosed)) << describe(started);
  EXPECT_FALSE(init_ran.load());
}

void run_start_shutdown_overlap()
{
  // Declared before the rig, so it outlives a worker that exits in the rig destructor.
  std::atomic<bool> exited{false};
  Rig rig;
  ASSERT_NE(rig.controller, nullptr);
  AcquisitionController& controller = *rig.controller;
  std::atomic<bool> exited_at_start{false};
  std::atomic<bool> exited_at_b{false};
  std::atomic<bool> exited_at_c{false};
  Gate init_entered;
  Gate init_release;
  std::optional<Expected<void>> started;

  LimitedThread thread_a{[&] {
    started.emplace(controller.start([&] {
      WorkerExitMark::arm(&exited, 20ms);
      init_entered.open();
      if (!init_release.wait_for(kWaitLimit)) {
        ADD_FAILURE() << "the init gate did not open";
      }
      return Expected<void>{};
    }));
    exited_at_start.store(exited.load());
  }};
  // B and C must find kStarting or later, so they wait until the worker runs init. init
  // then waits until a shutdown() has set kStopping, so both calls overlap with init.
  EXPECT_TRUE(init_entered.wait_for(kWaitLimit));
  LimitedThread thread_b{[&] {
    controller.shutdown();
    exited_at_b.store(exited.load());
  }};
  LimitedThread thread_c{[&] {
    controller.shutdown();
    exited_at_c.store(exited.load());
  }};
  EXPECT_TRUE(wait_for([&controller] { return controller.status().state == StreamState::kShutDown; }));
  init_release.open();

  thread_a.join_within(kWaitLimit, "start");
  thread_b.join_within(kWaitLimit, "shutdown on B");
  thread_c.join_within(kWaitLimit, "shutdown on C");
  EXPECT_TRUE(is_code(started, AcquisitionCode::kFeedClosed));
  EXPECT_TRUE(exited_at_start.load());
  EXPECT_TRUE(exited_at_b.load());
  EXPECT_TRUE(exited_at_c.load());
}

TEST_F(Controller, StartShutdownOverlap)
{
  for (int run = 0; run < kLifecycleRuns; ++run) {
    SCOPED_TRACE(std::format("run {}", run));
    ASSERT_NO_FATAL_FAILURE(run_start_shutdown_overlap());
  }
}

void run_init_failure_with_shutdown()
{
  // Declared before the rig, so it outlives a worker that exits in the rig destructor.
  std::atomic<bool> exited{false};
  Rig rig;
  ASSERT_NE(rig.controller, nullptr);
  AcquisitionController& controller = *rig.controller;
  std::atomic<bool> exited_at_a{false};
  std::atomic<bool> exited_at_b{false};
  std::atomic<bool> exited_at_c{false};
  Gate init_entered;
  Gate gate;
  std::optional<Expected<void>> started;
  const Error init_error = fake_gateway_timeout();

  const auto began = SteadyClock::now();
  LimitedThread thread_a{[&] {
    started.emplace(controller.start([&]() -> Expected<void> {
      WorkerExitMark::arm(&exited, 100ms);
      init_entered.open();
      if (!gate.wait_for(1000ms)) {
        ADD_FAILURE() << "the init gate did not open";
      }
      return std::unexpected(init_error);
    }));
    exited_at_a.store(exited.load());
  }};
  // B must find kStarting, so it waits until the worker runs init.
  EXPECT_TRUE(init_entered.wait_for(1000ms));
  LimitedThread thread_b{[&] {
    controller.shutdown();
    exited_at_b.store(exited.load());
  }};
  // B sets kStopping and moves the thread object out in one locked section, so kShutDown
  // shows that B owns the join.
  EXPECT_TRUE(wait_for([&controller] { return controller.status().state == StreamState::kShutDown; },
                       1000ms));
  gate.open();

  thread_a.join_within(kWaitLimit, "start");
  ASSERT_TRUE(started.has_value());
  ASSERT_FALSE(started->has_value());
  EXPECT_EQ(started->error().domain(), init_error.domain());
  EXPECT_EQ(started->error().code(), init_error.code());
  EXPECT_EQ(started->error().text(), init_error.text());
  EXPECT_TRUE(exited_at_a.load());

  LimitedThread thread_c{[&] {
    controller.shutdown();
    exited_at_c.store(exited.load());
  }};
  thread_c.join_within(kWaitLimit, "shutdown on C");
  EXPECT_TRUE(exited_at_c.load());
  thread_b.join_within(kWaitLimit, "shutdown on B");
  EXPECT_TRUE(exited_at_b.load());
  EXPECT_LT(SteadyClock::now() - began, 2000ms);
}

TEST_F(Controller, InitFailureWithShutdown)
{
  for (int run = 0; run < kLifecycleRuns; ++run) {
    SCOPED_TRACE(std::format("run {}", run));
    ASSERT_NO_FATAL_FAILURE(run_init_failure_with_shutdown());
  }
}

void run_shutdown_from_init_with_waiter()
{
  // Declared before the rig, so it outlives a worker that exits in the rig destructor.
  std::atomic<bool> exited{false};
  Rig rig;
  ASSERT_NE(rig.controller, nullptr);
  AcquisitionController& controller = *rig.controller;
  std::atomic<bool> exited_at_a{false};
  std::atomic<bool> exited_at_b{false};
  std::optional<Expected<void>> started;
  rig.gateway.delay(GatewayMethod::kStreamStop, 100ms);

  LimitedThread thread_a{[&] {
    started.emplace(controller.start([&] {
      WorkerExitMark::arm(&exited, 20ms);
      controller.shutdown();
      return Expected<void>{};
    }));
    exited_at_a.store(exited.load());
  }};
  // A new controller has no confirmed stop, so the shutdown steps call stream_stop.
  EXPECT_TRUE(rig.gateway.wait_for_call("stream_stop", 1000ms));

  const auto b_began = SteadyClock::now();
  SteadyClock::time_point b_returned;
  LimitedThread thread_b{[&] {
    controller.shutdown();
    exited_at_b.store(exited.load());
    b_returned = SteadyClock::now();
  }};

  thread_a.join_within(kWaitLimit, "start");
  EXPECT_TRUE(is_code(started, AcquisitionCode::kFeedClosed));
  EXPECT_TRUE(exited_at_a.load());
  thread_b.join_within(1000ms, "shutdown on B");
  EXPECT_LT(b_returned - b_began, 1000ms);
  EXPECT_TRUE(exited_at_b.load());
}

TEST_F(Controller, ShutdownFromInitWithWaiter)
{
  for (int run = 0; run < kLifecycleRuns; ++run) {
    SCOPED_TRACE(std::format("run {}", run));
    ASSERT_NO_FATAL_FAILURE(run_shutdown_from_init_with_waiter());
  }
}

void run_shutdown_joined_before_start_reads()
{
  // Declared before the rig, so it outlives a worker that exits in the rig destructor.
  std::atomic<bool> exited{false};
  Rig rig;
  ASSERT_NE(rig.controller, nullptr);
  AcquisitionController& controller = *rig.controller;
  std::atomic<bool> hook_ran{false};
  std::atomic<bool> start_returned{false};
  Gate gate;
  std::optional<Expected<void>> started;
  SteadyClock::time_point start_returned_at;

  ControllerTestAccess::set_before_init_wait(controller, [&] {
    hook_ran.store(true);
    if (!gate.wait_for(2000ms)) {
      ADD_FAILURE() << "the start hook gate did not open";
    }
  });
  LimitedThread thread_a{[&] {
    started.emplace(controller.start([&] {
      WorkerExitMark::arm(&exited, 20ms);
      return Expected<void>{};
    }));
    start_returned_at = SteadyClock::now();
    start_returned.store(true);
  }};
  // A is at start step 2 and holds no controller lock. The value is kStarting.
  EXPECT_TRUE(wait_for([&hook_ran] { return hook_ran.load(); }, 1000ms));

  const auto b_began = SteadyClock::now();
  LimitedThread thread_b{[&controller] { controller.shutdown(); }};
  thread_b.join_within(1000ms, "shutdown on B");
  EXPECT_LT(SteadyClock::now() - b_began, 1000ms);
  EXPECT_TRUE(exited.load());
  EXPECT_EQ(controller.status().state, StreamState::kShutDown);
  EXPECT_FALSE(start_returned.load());

  // Section 11 aborts at the 100 ms limit of step 9, with its 50 ms timing tolerance.
  constexpr std::chrono::milliseconds kStartAfterGate{100};
  const auto gate_opened_at = SteadyClock::now();
  gate.open();
  thread_a.join_within(kStartAfterGate + kTolerance, "start after the gate opened");
  EXPECT_LT(start_returned_at - gate_opened_at, kStartAfterGate);
  EXPECT_TRUE(is_code(started, AcquisitionCode::kFeedClosed));

  EXPECT_EQ(rig.gateway_calls(), std::vector<std::string>{"stream_stop"});
  EXPECT_TRUE(is_code(controller.feed_open(FeedOptions{}), AcquisitionCode::kFeedClosed));
  std::atomic<bool> second_init_ran{false};
  const auto second = controller.start([&second_init_ran] {
    second_init_ran.store(true);
    return Expected<void>{};
  });
  EXPECT_TRUE(is_code(second, AcquisitionCode::kFeedClosed)) << describe(second);
  EXPECT_FALSE(second_init_ran.load());
}

TEST_F(Controller, ShutdownJoinedBeforeStartReads)
{
  for (int run = 0; run < kLifecycleRuns; ++run) {
    SCOPED_TRACE(std::format("run {}", run));
    ASSERT_NO_FATAL_FAILURE(run_shutdown_joined_before_start_reads());
  }
}

TEST_F(Controller, Shutdown)
{
  std::thread::id worker_thread;
  const auto started = rig_.controller->start([&worker_thread] {
    worker_thread = std::this_thread::get_id();
    return Expected<void>{};
  });
  ASSERT_TRUE(started.has_value()) << describe(started);
  auto feed = rig_.open();
  ASSERT_TRUE(feed.has_value()) << describe(feed);

  std::optional<FrameResult> taken;
  LimitedThread consumer{[&] { taken.emplace(feed->take(10s)); }};
  ASSERT_TRUE(rig_.source.wait_for_take_calls(0, 1, 1000ms));

  // The stop of shutdown step 4 waits for this gate, which opens only after the consumer
  // returned. A consumer that stays blocked until the stop ends makes the join fail.
  const auto stop_gate = std::make_shared<Gate>();
  rig_.gateway.on_stream_stop([stop_gate] {
    if (!stop_gate->wait_for(kWaitLimit)) {
      ADD_FAILURE() << "the stream_stop gate did not open";
    }
  });
  LimitedThread stopper{[this] { rig_.controller->shutdown(); }};
  consumer.join_within(kWaitLimit, "Feed::take");
  stop_gate->open();
  stopper.join_within(kWaitLimit, "shutdown");

  EXPECT_TRUE(is_code(taken, AcquisitionCode::kFeedClosed));
  const auto log = rig_.gateway.calls();
  ASSERT_GE(log.size(), 2U);
  EXPECT_EQ(log[log.size() - 2], "source close_admission");
  EXPECT_EQ(log.back(), "stream_stop");
  const auto threads = rig_.gateway.call_threads();
  for (std::size_t i = 0; i < threads.size(); ++i) {
    EXPECT_EQ(threads[i], worker_thread) << "not on the worker thread: " << log[i];
  }
  EXPECT_TRUE(is_code(rig_.open(), AcquisitionCode::kFeedClosed));
}

TEST_F(Controller, DestroyWithPendingRequest)
{
  // stream_start waits for this gate, so the request stays pending while the controller
  // goes away.
  const auto start_gate = std::make_shared<Gate>();
  rig_.gateway.on_stream_start([start_gate] {
    // Longer than wait_for(kWaitLimit) below so this fallback cannot expire while the
    // main thread is still polling controller->status().
    if (!start_gate->wait_for(kWaitLimit * 2)) {
      ADD_FAILURE() << "the stream_start gate did not open";
      std::abort();
    }
  });
  ASSERT_TRUE(rig_.start());
  // The caller keeps its own pointer, because the test resets the owner.
  AcquisitionController* const controller = rig_.controller.get();

  std::optional<Expected<Feed>> result;
  LimitedThread caller{[&] { result.emplace(controller->feed_open(FeedOptions{})); }};
  // Only the worker calls stream_start, and only for this request, so the entry shows that
  // the caller waits inside feed_open.
  if (!rig_.gateway.wait_for_call("stream_start", kWaitLimit)) {
    // The caller holds a raw pointer, so the controller must outlive it.
    start_gate->open();
    caller.join_within(FeedOptions{}.deadline + kWaitLimit, "feed_open");
    FAIL() << "the request did not reach stream_start";
  }

  LimitedThread destroyer{[this] { rig_.controller.reset(); }};
  // The destructor runs shutdown() and then joins the worker, which waits for the gate. So
  // the controller still exists while this thread reads its status.
  EXPECT_TRUE(wait_for([controller] { return controller->status().state == StreamState::kShutDown; }));
  start_gate->open();
  destroyer.join_within(kWaitLimit, "the controller destructor");
  caller.join_within(kWaitLimit, "feed_open");

  EXPECT_TRUE(is_code(result, AcquisitionCode::kFeedClosed));
}

TEST_F(Controller, FeedOutlivesController)
{
  ASSERT_TRUE(rig_.start());
  auto feed = rig_.open();
  ASSERT_TRUE(feed.has_value()) << describe(feed);

  rig_.controller.reset();

  EXPECT_TRUE(is_code(feed->try_take(), AcquisitionCode::kFeedClosed));
  feed->close();
  feed->close();
  EXPECT_EQ(feed->stats().frames_delivered, 0U);
}

void run_feed_destroy_during_shutdown()
{
  Rig rig;
  ASSERT_TRUE(rig.start());
  auto opened = rig.open();
  ASSERT_TRUE(opened.has_value()) << describe(opened);
  std::optional<Feed> feed{std::move(*opened)};

  // Both threads wait for one gate, so the destruction and the shutdown overlap.
  Gate go;
  LimitedThread destroyer{[&] {
    if (!go.wait_for(kWaitLimit)) {
      ADD_FAILURE() << "the destroy gate did not open";
    }
    feed.reset();
  }};
  LimitedThread stopper{[&] {
    if (!go.wait_for(kWaitLimit)) {
      ADD_FAILURE() << "the shutdown gate did not open";
    }
    rig.controller->shutdown();
  }};
  go.open();
  destroyer.join_within(kWaitLimit, "Feed destruction");
  stopper.join_within(kWaitLimit, "shutdown");

  EXPECT_EQ(rig.status().state, StreamState::kShutDown);
}

TEST_F(Controller, FeedDestroyDuringShutdown)
{
  for (int run = 0; run < kDestroyRuns; ++run) {
    SCOPED_TRACE(std::format("run {}", run));
    ASSERT_NO_FATAL_FAILURE(run_feed_destroy_during_shutdown());
  }
}

TEST_F(Controller, FeedMoveAssignIntoLive)
{
  ASSERT_TRUE(rig_.start());
  auto feed_a = rig_.open();
  ASSERT_TRUE(feed_a.has_value()) << describe(feed_a);
  feed_a->close();
  // The worker publishes the lease count before the release stop.
  ASSERT_TRUE(rig_.gateway.wait_for_call_count("stream_stop", 1, kWaitLimit));
  EXPECT_EQ(rig_.status().leases, 0U);

  auto feed_b = rig_.open();
  ASSERT_TRUE(feed_b.has_value()) << describe(feed_b);
  EXPECT_EQ(rig_.status().leases, 1U);

  *feed_b = std::move(*feed_a);

  EXPECT_TRUE(rig_.gateway.wait_for_call_count("stream_stop", 2, kWaitLimit))
      << "the move assignment did not release the live lease";
  EXPECT_EQ(rig_.status().leases, 0U);
  EXPECT_EQ(count_entry(rig_.gateway_calls(), "stream_stop"), 2U);
  LimitedThread stopper{[this] { rig_.controller->shutdown(); }};
  stopper.join_within(kWaitLimit, "shutdown");
  EXPECT_TRUE(is_code(feed_b->try_take(), AcquisitionCode::kFeedClosed));
  EXPECT_TRUE(is_code(feed_a->try_take(), AcquisitionCode::kFeedClosed));
}

}  // namespace
}  // namespace venimapping::camera::test_support
