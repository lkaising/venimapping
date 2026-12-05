// -----------------------------------------------------------------------------
//  Filename: vimbax_frame_source_test.cpp
//
//  Purpose:  Tests the Vimba X frame source adapter over a RELIABLE test publisher,
//            with no driver and no camera.
//
//  Copyright (C) 2026 Logan Kaising.  All rights reserved.
// -----------------------------------------------------------------------------

#include <gtest/gtest.h>
#include <unistd.h>

#include <algorithm>
#include <atomic>
#include <chrono>
#include <cstddef>
#include <cstdint>
#include <format>
#include <memory>
#include <optional>
#include <span>
#include <string>
#include <string_view>
#include <thread>
#include <utility>

#include "rcl/event.h"
#include "rclcpp/callback_group.hpp"
#include "rclcpp/executors/single_threaded_executor.hpp"
#include "rclcpp/node.hpp"
#include "rclcpp/node_interfaces/node_base_interface.hpp"
#include "rclcpp/node_interfaces/node_graph_interface.hpp"
#include "rclcpp/node_options.hpp"
#include "rclcpp/publisher.hpp"
#include "rclcpp/qos.hpp"
#include "rclcpp/subscription.hpp"
#include "rclcpp/subscription_base.hpp"
#include "rclcpp/utilities.hpp"
#include "sensor_msgs/msg/image.hpp"

#include "venimapping_camera/types/acquisition_error.hpp"
#include "venimapping_camera/vimbax_frame_source.hpp"

namespace venimapping::camera {
namespace {

using Image = sensor_msgs::msg::Image;

// The design limit of Adapter.QosMatches. The other cases use it for their match wait too.
constexpr std::chrono::milliseconds kMatchLimit{2000};
// Cyclone DDS adds a local reader to the graph from its discovery thread, not at creation.
constexpr std::chrono::milliseconds kGraphLimit{5000};
constexpr std::chrono::milliseconds kMessageLimit{2000};
constexpr std::chrono::milliseconds kPollPeriod{5};
// Bounds the time that the spin thread needs to see a stop request.
constexpr std::chrono::milliseconds kSpinSlice{10};

// The driver publisher depth.
constexpr std::size_t kDriverDepth = 10;
// The largest queue, so no frame of a case is evicted before the test takes it.
constexpr std::size_t kQueueCapacity = 4;

constexpr std::uint32_t kWidth = 4;
constexpr std::uint32_t kHeight = 2;
// A padded row. 6 differs from width, height, and each whole multiple of width, so a
// conversion that fills one field from another, or scales it, fails the check.
constexpr std::uint32_t kStep = 6;
constexpr std::uint8_t kSignificantBits = 8;
constexpr std::string_view kTfFrame = "camera_optical_frame";
constexpr std::int64_t kNanosecondsPerSecond = 1'000'000'000;
// The camera clock read about 12673 s since its power-up when use_ros_time was false.
constexpr std::int64_t kCameraClockStampNs = 12'673 * kNanosecondsPerSecond;

// Each init has its own shutdown, so each case starts with a new DDS participant.
class Adapter : public ::testing::Test {
 protected:
  void SetUp() override { rclcpp::init(0, nullptr); }
  void TearDown() override { static_cast<void>(rclcpp::shutdown()); }
};

// The process ID keeps the names apart from those of another test process in the domain.
std::string test_namespace()
{
  return std::format("/acq_test_{}", ::getpid());
}

std::string test_node_name()
{
  return std::format("adapter_test_{}", ::getpid());
}

std::string test_topic()
{
  return test_namespace() + "/image_raw";
}

std::shared_ptr<rclcpp::Node> make_node(const rclcpp::NodeOptions& options = rclcpp::NodeOptions{})
{
  return std::make_shared<rclcpp::Node>(test_node_name(), test_namespace(), options);
}

std::unique_ptr<VimbaXFrameSource> make_source(rclcpp::Node& node,
                                               const std::string& camera_namespace)
{
  auto result = VimbaXFrameSource::create(node, camera_namespace);
  if (!result.has_value()) {
    ADD_FAILURE() << "VimbaXFrameSource::create failed: " << result.error().text();
    return nullptr;
  }
  return std::move(*result);
}

// The driver publisher QoS: RELIABLE, KEEP_LAST 10, VOLATILE.
rclcpp::Publisher<Image>::SharedPtr make_driver_publisher(rclcpp::Node& node)
{
  rclcpp::QoS qos{rclcpp::KeepLast{kDriverDepth}};
  qos.reliable().durability_volatile();
  return node.create_publisher<Image>(test_topic(), qos);
}

std::unique_ptr<FrameSubscription> subscribe(FrameSource& source)
{
  auto result = source.subscribe(SubscribeOptions{.capacity = kQueueCapacity});
  if (!result.has_value()) {
    ADD_FAILURE() << "subscribe failed: " << result.error().text();
    return nullptr;
  }
  return std::move(*result);
}

// Polls, so a case waits only as long as discovery or delivery needs, up to limit.
// A check counts only if it ends by the limit, so a poll sleep cannot extend the limit.
template <typename Ready>
bool wait_until(std::chrono::milliseconds limit, Ready ready)
{
  const std::chrono::steady_clock::time_point give_up = std::chrono::steady_clock::now() + limit;
  while (true) {
    const bool done = ready();
    const std::chrono::steady_clock::time_point checked = std::chrono::steady_clock::now();
    if (checked > give_up) {
      return false;
    }
    if (done) {
      return true;
    }
    const std::chrono::steady_clock::time_point next_check = checked + kPollPeriod;
    std::this_thread::sleep_until(std::min(next_check, give_up));
  }
}

// Both ends must match, or a BEST_EFFORT reader can miss the first message.
// readers counts each reader of the publisher, also a reader that the test adds.
bool wait_for_match(const FrameSource& source,
                    const rclcpp::Publisher<Image>& publisher,
                    std::size_t readers = 1)
{
  return wait_until(kMatchLimit, [&source, &publisher, readers] {
    return source.matched_publishers() == 1 && publisher.get_subscription_count() == readers;
  });
}

// The reader of this test node on topic, as the graph shows it.
std::optional<rclcpp::TopicEndpointInfo> find_reader(const rclcpp::Node& node,
                                                     const std::string& topic)
{
  for (const auto& info : node.get_subscriptions_info_by_topic(topic)) {
    if (info.node_name() == node.get_name() && info.node_namespace() == node.get_namespace()) {
      return info;
    }
  }
  return std::nullopt;
}

std::int64_t host_now_ns()
{
  return std::chrono::duration_cast<std::chrono::nanoseconds>(
             std::chrono::system_clock::now().time_since_epoch())
      .count();
}

// Admission needs a stamp above the epoch boundary.
std::int64_t admitted_stamp(const EpochStart& epoch)
{
  return std::max(host_now_ns(), epoch.boundary_ns + 1);
}

std::unique_ptr<Image> make_image(std::int64_t stamp_ns)
{
  auto image = std::make_unique<Image>();
  image->header.stamp.sec = static_cast<std::int32_t>(stamp_ns / kNanosecondsPerSecond);
  image->header.stamp.nanosec = static_cast<std::uint32_t>(stamp_ns % kNanosecondsPerSecond);
  image->header.frame_id = std::string{kTfFrame};
  image->width = kWidth;
  image->height = kHeight;
  image->step = kStep;
  image->encoding = "mono8";
  image->data.resize(std::size_t{kStep} * kHeight);
  for (std::size_t i = 0; i < image->data.size(); ++i) {
    // Distinct bytes, so a reordered or shifted payload fails the comparison.
    image->data[i] = static_cast<std::uint8_t>(0x10U + i);
  }
  return image;
}

std::optional<ImageFrame> take_frame(FrameSubscription& subscription)
{
  auto result = subscription.take(kMessageLimit);
  if (!result.has_value()) {
    ADD_FAILURE() << "take failed: " << result.error().text();
    return std::nullopt;
  }
  if (!result->has_value()) {
    ADD_FAILURE() << "no frame within " << kMessageLimit.count() << " ms";
  }
  return std::move(*result);
}

// Spins the node on its own thread, as the composition root does. Destroy it before
// the source, so no callback runs while the source goes away.
class Spinner final {
 public:
  explicit Spinner(const std::shared_ptr<rclcpp::Node>& node)
  {
    executor_.add_node(node);
    // spin_once with a timeout, so a stop request ends the loop, also before work arrives.
    thread_ = std::thread{[this] {
      while (!stop_.load()) {
        executor_.spin_once(kSpinSlice);
      }
    }};
  }

  ~Spinner()
  {
    stop_.store(true);
    if (thread_.joinable()) {
      thread_.join();
    }
  }

  Spinner(const Spinner&) = delete;
  Spinner(Spinner&&) = delete;
  Spinner& operator=(const Spinner&) = delete;
  Spinner& operator=(Spinner&&) = delete;

 private:
  rclcpp::executors::SingleThreadedExecutor executor_;
  std::atomic<bool> stop_{false};
  std::thread thread_;
};

TEST_F(Adapter, TopicName)
{
  const auto node = make_node();
  const auto source = make_source(*node, "/acq_test/");
  ASSERT_NE(source, nullptr);

  const bool found = wait_until(kGraphLimit, [&node] {
    return find_reader(*node, "/acq_test/image_raw").has_value();
  });
  EXPECT_TRUE(found) << "the graph shows no reader of this node on /acq_test/image_raw";
}

TEST_F(Adapter, EmptyNamespace)
{
  const auto node = make_node();
  const auto result = VimbaXFrameSource::create(*node, "");
  ASSERT_FALSE(result.has_value());
  EXPECT_TRUE(is_acquisition(result.error(), AcquisitionCode::kSourceCreateFailed))
      << result.error().text();
}

TEST_F(Adapter, QosMatches)
{
  const auto node = make_node();
  const auto source = make_source(*node, test_namespace());
  ASSERT_NE(source, nullptr);
  // Zero before the publisher exists, so a count that does not come from DDS fails.
  ASSERT_EQ(source->matched_publishers(), std::size_t{0});
  const auto publisher = make_driver_publisher(*node);

  // The publisher side of the count shows that DDS matched the two QoS profiles.
  const bool matched = wait_for_match(*source, *publisher);
  EXPECT_TRUE(matched) << "after " << kMatchLimit.count()
                       << " ms, matched publishers: " << source->matched_publishers()
                       << ", matched readers: " << publisher->get_subscription_count();
}

TEST_F(Adapter, QosIsBestEffort)
{
  const auto node = make_node();
  const auto source = make_source(*node, test_namespace());
  ASSERT_NE(source, nullptr);

  std::optional<rclcpp::TopicEndpointInfo> reader;
  ASSERT_TRUE(wait_until(kGraphLimit, [&node, &reader] {
    reader = find_reader(*node, test_topic());
    return reader.has_value();
  })) << "the graph shows no reader of this node on " << test_topic();

  const rclcpp::QoS& qos = reader->qos_profile();
  EXPECT_EQ(qos.reliability(), rclcpp::ReliabilityPolicy::BestEffort);
  EXPECT_EQ(qos.history(), rclcpp::HistoryPolicy::KeepLast);
  EXPECT_EQ(qos.depth(), std::size_t{2});
  EXPECT_EQ(qos.durability(), rclcpp::DurabilityPolicy::Volatile);
}

TEST_F(Adapter, Conversion)
{
  const auto node = make_node();
  const auto source = make_source(*node, test_namespace());
  ASSERT_NE(source, nullptr);
  const auto publisher = make_driver_publisher(*node);
  const auto subscription = subscribe(*source);
  ASSERT_NE(subscription, nullptr);
  Spinner spinner{node};
  ASSERT_TRUE(wait_for_match(*source, *publisher));

  const EpochStart epoch = source->open_admission(kSignificantBits);
  const std::int64_t stamp = admitted_stamp(epoch);
  auto image = make_image(stamp);
  // Not the default value, so a dropped field fails the check.
  image->is_bigendian = 1;
  const Image sent = *image;
  publisher->publish(std::move(image));

  const auto frame = take_frame(*subscription);
  ASSERT_TRUE(frame.has_value());
  EXPECT_EQ(frame->width(), sent.width);
  EXPECT_EQ(frame->height(), sent.height);
  EXPECT_EQ(frame->step(), sent.step);
  EXPECT_EQ(frame->encoding(), sent.encoding);
  EXPECT_TRUE(frame->is_bigendian());
  EXPECT_EQ(frame->tf_frame(), sent.header.frame_id);
  EXPECT_EQ(frame->host_stamp_ns(), stamp);
  EXPECT_TRUE(std::ranges::equal(frame->pixels(), std::as_bytes(std::span{sent.data})));
}

TEST_F(Adapter, SequenceAcrossDiscards)
{
  const auto node = make_node();
  const auto source = make_source(*node, test_namespace());
  ASSERT_NE(source, nullptr);
  const auto publisher = make_driver_publisher(*node);
  const auto subscription = subscribe(*source);
  ASSERT_NE(subscription, nullptr);
  Spinner spinner{node};
  ASSERT_TRUE(wait_for_match(*source, *publisher));

  publisher->publish(make_image(host_now_ns()));
  ASSERT_TRUE(wait_until(kMessageLimit, [&source] {
    return source->stats().discarded_admission == 1;
  })) << "the message before open_admission was not discarded";

  const EpochStart epoch = source->open_admission(kSignificantBits);
  publisher->publish(make_image(admitted_stamp(epoch)));
  const auto second = take_frame(*subscription);
  publisher->publish(make_image(admitted_stamp(epoch)));
  const auto third = take_frame(*subscription);
  ASSERT_TRUE(second.has_value());
  ASSERT_TRUE(third.has_value());
  EXPECT_EQ(second->receive_seq(), std::uint64_t{2});
  EXPECT_EQ(third->receive_seq(), std::uint64_t{3});

  const FrameSourceStats stats = source->stats();
  EXPECT_EQ(stats.frames_received, std::uint64_t{3});
  EXPECT_EQ(stats.frames_admitted, std::uint64_t{2});
  EXPECT_EQ(stats.discarded_admission, std::uint64_t{1});
}

TEST_F(Adapter, StampBasis)
{
  const auto node = make_node();
  const auto source = make_source(*node, test_namespace());
  ASSERT_NE(source, nullptr);
  const auto publisher = make_driver_publisher(*node);
  Spinner spinner{node};
  ASSERT_TRUE(wait_for_match(*source, *publisher));

  // Open, so only the stamp basis can discard the message.
  static_cast<void>(source->open_admission(kSignificantBits));
  publisher->publish(make_image(kCameraClockStampNs));
  ASSERT_TRUE(wait_until(kMessageLimit, [&source] {
    return source->stats().discarded_stamp_basis == 1;
  })) << "the camera clock stamp was not discarded for its time basis";

  const FrameSourceStats stats = source->stats();
  EXPECT_EQ(stats.frames_received, std::uint64_t{1});
  EXPECT_EQ(stats.frames_admitted, std::uint64_t{0});
  EXPECT_EQ(stats.discarded_admission, std::uint64_t{0});
}

TEST_F(Adapter, NoPixelCopy)
{
  // Outside the scope below, so the owner check runs after the node and the source are gone.
  std::optional<ImageFrame> frame;
  std::weak_ptr<const Image> delivered;
  {
    // Intra-process delivery gives the published buffer itself to each const shared reader,
    // so the frame can show the address of the published bytes.
    const auto node = make_node(rclcpp::NodeOptions{}.use_intra_process_comms(true));
    const auto source = make_source(*node, test_namespace());
    ASSERT_NE(source, nullptr);
    const auto publisher = make_driver_publisher(*node);
    // This reader gets the same message pointer as the adapter. It keeps only a weak
    // reference, so the message stays alive later only if the frame owns it.
    std::atomic<bool> seen{false};
    const auto observer = node->create_subscription<Image>(
        test_topic(),
        rclcpp::QoS{rclcpp::KeepLast{kDriverDepth}},
        [&delivered, &seen](std::shared_ptr<const Image> message) {
          delivered = message;
          seen.store(true);
        });
    const auto subscription = subscribe(*source);
    ASSERT_NE(subscription, nullptr);
    Spinner spinner{node};
    ASSERT_TRUE(wait_for_match(*source, *publisher, std::size_t{2}));

    const EpochStart epoch = source->open_admission(kSignificantBits);
    auto image = make_image(admitted_stamp(epoch));
    const void* const published_address = image->data.data();
    const std::size_t published_size = image->data.size();
    publisher->publish(std::move(image));

    frame = take_frame(*subscription);
    ASSERT_TRUE(frame.has_value());
    EXPECT_EQ(static_cast<const void*>(frame->pixels().data()), published_address);
    EXPECT_EQ(frame->pixels().size(), published_size);
    ASSERT_TRUE(wait_until(kMessageLimit, [&seen] { return seen.load(); }))
        << "the observer reader got no message";
  }

  // The spinner thread joined at the end of the scope, so delivered is safe to read here.
  EXPECT_FALSE(delivered.expired())
      << "the retained frame does not keep the received message alive";
}

TEST_F(Adapter, TransportLostPresent)
{
  const auto node = make_node();
  const auto source = make_source(*node, test_namespace());
  ASSERT_NE(source, nullptr);

  const std::optional<std::uint64_t> transport_lost = source->stats().transport_lost;
  ASSERT_TRUE(transport_lost.has_value())
      << "the RMW rejected the message_lost event, so transport_lost is empty";
  EXPECT_EQ(*transport_lost, std::uint64_t{0});

  // The adapter writes the zero before it makes the reader, so only the event handler
  // of the reader shows that the message_lost registration happened.
  const std::string topic = test_topic();
  const rclcpp::SubscriptionBase::SharedPtr reader =
      node->get_node_base_interface()->get_default_callback_group()->find_subscription_ptrs_if(
          [&topic](const rclcpp::SubscriptionBase::SharedPtr& candidate) {
            return topic == candidate->get_topic_name();
          });
  ASSERT_NE(reader, nullptr) << "the default callback group has no reader on " << topic;
  EXPECT_TRUE(reader->get_event_handlers().contains(RCL_SUBSCRIPTION_MESSAGE_LOST))
      << "the reader has no message_lost event handler";
}

}  // namespace
}  // namespace venimapping::camera
