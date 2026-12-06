// -----------------------------------------------------------------------------
//  Filename: vimbax_frame_source_test.cpp
//
//  Purpose:  Tests the Vimba X frame source adapter over a RELIABLE test publisher,
//            with no driver and no camera.
//
//  Copyright (C) 2026 Logan Kaising.  All rights reserved.
// -----------------------------------------------------------------------------

#include <gtest/gtest.h>

#include "rclcpp/executors/single_threaded_executor.hpp"
#include "sensor_msgs/msg/image.hpp"

#include "venimapping_camera/types/acquisition_error.hpp"
#include "venimapping_camera/vimbax_frame_source.hpp"

namespace venimapping::camera {
namespace {

using Image = sensor_msgs::msg::Image;

// Design section 11 gives Adapter.QosMatches its 2 s limit.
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
// Step 6 differs from width, height, and every whole multiple of width.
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

std::unique_ptr<VimbaXFrameSource> make_source(
    rclcpp::Node& node,
    const std::string& camera_namespace = test_namespace())
{
  auto result = VimbaXFrameSource::create(node, camera_namespace);
  if (!result) {
    ADD_FAILURE() << "VimbaXFrameSource::create failed: " << result.error().text();
    return nullptr;
  }
  return std::move(*result);
}

rclcpp::Publisher<Image>::SharedPtr make_driver_publisher(rclcpp::Node& node)
{
  rclcpp::QoS qos{rclcpp::KeepLast{kDriverDepth}};
  qos.reliable().durability_volatile();
  return node.create_publisher<Image>(test_topic(), qos);
}

std::unique_ptr<FrameSubscription> subscribe(FrameSource& source)
{
  auto result = source.subscribe(SubscribeOptions{.capacity = kQueueCapacity});
  if (!result) {
    ADD_FAILURE() << "subscribe failed: " << result.error().text();
    return nullptr;
  }
  return std::move(*result);
}

// A successful poll must finish by the deadline. See design section 11.
template <typename Ready>
bool wait_until(std::chrono::milliseconds limit, Ready ready)
{
  const auto deadline = std::chrono::steady_clock::now() + limit;
  while (true) {
    const bool done = ready();
    const auto checked_at = std::chrono::steady_clock::now();
    if (checked_at > deadline) {
      return false;
    }
    if (done) {
      return true;
    }
    std::this_thread::sleep_until(std::min(checked_at + kPollPeriod, deadline));
  }
}

// Wait for both ends before publishing to the BEST_EFFORT reader.
bool wait_for_match(const FrameSource& source,
                    const rclcpp::Publisher<Image>& publisher,
                    std::size_t readers = 1)
{
  return wait_until(kMatchLimit, [&source, &publisher, readers] {
    return source.matched_publishers() == 1 && publisher.get_subscription_count() == readers;
  });
}

std::optional<rclcpp::TopicEndpointInfo> find_graph_reader(const rclcpp::Node& node,
                                                           const std::string& topic)
{
  const auto readers = node.get_subscriptions_info_by_topic(topic);
  const auto reader = std::ranges::find_if(readers, [&node](const auto& info) {
    return info.node_name() == node.get_name() && info.node_namespace() == node.get_namespace();
  });
  return reader == readers.end() ? std::nullopt : std::optional{*reader};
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
  image->header.frame_id = kTfFrame;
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
  if (!result) {
    ADD_FAILURE() << "take failed: " << result.error().text();
    return std::nullopt;
  }
  if (!result->has_value()) {
    ADD_FAILURE() << "no frame within " << kMessageLimit.count() << " ms";
  }
  return std::move(*result);
}

// Destroy the spinner before the source. See design section 7.
class Spinner final {
 public:
  explicit Spinner(const std::shared_ptr<rclcpp::Node>& node)
  {
    executor_.add_node(node);
    thread_ = std::thread{[this] {
      while (!stop_.load()) {
        executor_.spin_once(kSpinSlice);
      }
    }};
  }

  ~Spinner()
  {
    stop_.store(true);
    thread_.join();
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

  const std::string topic{"/acq_test/image_raw"};
  EXPECT_TRUE(wait_until(kGraphLimit, [&node, &topic] {
    return find_graph_reader(*node, topic).has_value();
  })) << "the graph shows no reader of this node on " << topic;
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
  const auto source = make_source(*node);
  ASSERT_NE(source, nullptr);
  ASSERT_EQ(source->matched_publishers(), std::size_t{0});
  const auto publisher = make_driver_publisher(*node);

  EXPECT_TRUE(wait_for_match(*source, *publisher))
      << "after " << kMatchLimit.count()
      << " ms, matched publishers: " << source->matched_publishers()
      << ", matched readers: " << publisher->get_subscription_count();
}

TEST_F(Adapter, QosIsBestEffort)
{
  const auto node = make_node();
  const auto source = make_source(*node);
  ASSERT_NE(source, nullptr);

  const auto topic = test_topic();
  std::optional<rclcpp::TopicEndpointInfo> reader;
  ASSERT_TRUE(wait_until(kGraphLimit, [&node, &topic, &reader] {
    reader = find_graph_reader(*node, topic);
    return reader.has_value();
  })) << "the graph shows no reader of this node on " << topic;

  const rclcpp::QoS& qos = reader->qos_profile();
  EXPECT_EQ(qos.reliability(), rclcpp::ReliabilityPolicy::BestEffort);
  EXPECT_EQ(qos.history(), rclcpp::HistoryPolicy::KeepLast);
  EXPECT_EQ(qos.depth(), std::size_t{2});
  EXPECT_EQ(qos.durability(), rclcpp::DurabilityPolicy::Volatile);
}

TEST_F(Adapter, Conversion)
{
  const auto node = make_node();
  const auto source = make_source(*node);
  ASSERT_NE(source, nullptr);
  const auto publisher = make_driver_publisher(*node);
  const auto subscription = subscribe(*source);
  ASSERT_NE(subscription, nullptr);
  const Spinner spinner{node};
  ASSERT_TRUE(wait_for_match(*source, *publisher));

  const std::int64_t stamp = admitted_stamp(source->open_admission(kSignificantBits));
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
  const auto source = make_source(*node);
  ASSERT_NE(source, nullptr);
  const auto publisher = make_driver_publisher(*node);
  const auto subscription = subscribe(*source);
  ASSERT_NE(subscription, nullptr);
  const Spinner spinner{node};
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
  const auto source = make_source(*node);
  ASSERT_NE(source, nullptr);
  const auto publisher = make_driver_publisher(*node);
  const Spinner spinner{node};
  ASSERT_TRUE(wait_for_match(*source, *publisher));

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
  std::optional<ImageFrame> frame;
  // Both intra-process readers share one message. The weak pointer checks frame ownership.
  std::weak_ptr<const Image> delivered;
  {
    const auto node = make_node(rclcpp::NodeOptions{}.use_intra_process_comms(true));
    const auto source = make_source(*node);
    ASSERT_NE(source, nullptr);
    const auto publisher = make_driver_publisher(*node);
    std::atomic<bool> observer_received{false};
    const auto observer = node->create_subscription<Image>(
        test_topic(),
        rclcpp::QoS{rclcpp::KeepLast{kDriverDepth}},
        [&delivered, &observer_received](const std::shared_ptr<const Image>& message) {
          delivered = message;
          observer_received.store(true);
        });
    const auto subscription = subscribe(*source);
    ASSERT_NE(subscription, nullptr);
    const Spinner spinner{node};
    ASSERT_TRUE(wait_for_match(*source, *publisher, std::size_t{2}));

    auto image = make_image(admitted_stamp(source->open_admission(kSignificantBits)));
    const auto published_pixels = std::as_bytes(std::span{image->data});
    publisher->publish(std::move(image));

    frame = take_frame(*subscription);
    ASSERT_TRUE(frame.has_value());
    EXPECT_EQ(frame->pixels().data(), published_pixels.data());
    EXPECT_EQ(frame->pixels().size(), published_pixels.size());
    ASSERT_TRUE(wait_until(kMessageLimit, [&observer_received] {
      return observer_received.load();
    })) << "the observer reader got no message";
  }

  // Read delivered after the spinner joins.
  EXPECT_FALSE(delivered.expired())
      << "the retained frame does not keep the received message alive";
}

TEST_F(Adapter, TransportLostPresent)
{
  const auto node = make_node();
  const auto source = make_source(*node);
  ASSERT_NE(source, nullptr);

  const std::optional<std::uint64_t> transport_lost = source->stats().transport_lost;
  ASSERT_TRUE(transport_lost.has_value())
      << "the RMW rejected the message_lost event, so transport_lost is empty";
  EXPECT_EQ(*transport_lost, std::uint64_t{0});

  // A zero count does not prove message_lost registration. See design section 11.
  const std::string topic = test_topic();
  const auto group = node->get_node_base_interface()->get_default_callback_group();
  const auto reader = group->find_subscription_ptrs_if([&topic](const auto& candidate) {
    return topic == candidate->get_topic_name();
  });
  ASSERT_NE(reader, nullptr) << "the default callback group has no reader on " << topic;
  EXPECT_TRUE(reader->get_event_handlers().contains(RCL_SUBSCRIPTION_MESSAGE_LOST))
      << "the reader has no message_lost event handler";
}

}  // namespace
}  // namespace venimapping::camera
