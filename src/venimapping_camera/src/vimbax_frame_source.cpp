// -----------------------------------------------------------------------------
//  Filename: vimbax_frame_source.cpp
//
//  Purpose:  Implements the frame source adapter: the image_raw reader, the message
//            conversion, the publisher match count, and the RMW loss events.
//
//  Copyright (C) 2026 Logan Kaising.  All rights reserved.
// -----------------------------------------------------------------------------

#include "venimapping_camera/vimbax_frame_source.hpp"

#include <chrono>
#include <cstddef>
#include <cstdint>
#include <exception>
#include <expected>
#include <format>
#include <memory>
#include <optional>
#include <span>
#include <string>
#include <string_view>
#include <utility>

#include "rclcpp/event_handler.hpp"
#include "rclcpp/node.hpp"
#include "rclcpp/qos.hpp"
#include "rclcpp/subscription.hpp"
#include "rclcpp/subscription_options.hpp"
#include "sensor_msgs/msg/image.hpp"

#include "venimapping_camera/types/acquisition_error.hpp"

#include "frame_support/frame_fanout.hpp"

namespace venimapping::camera {

namespace {

constexpr std::string_view kImageLeaf = "image_raw";

// Depth 2 gives the executor one extra unread sample before DDS overwrites one.
// An overwrite inside DDS raises no event, but an eviction in a project queue is counted.
constexpr std::size_t kReaderDepth = 2;

constexpr std::int64_t kNanosecondsPerSecond = 1'000'000'000;

// The gateway uses the same name rule for its services.
[[nodiscard]] std::string image_topic(std::string_view camera_namespace)
{
  while (camera_namespace.ends_with('/')) {
    camera_namespace.remove_suffix(1);
  }

  return std::format("{}/{}", camera_namespace, kImageLeaf);
}

}  // namespace

struct VimbaXFrameSource::Impl {
  // A nested type and not one in an anonymous namespace, because Impl has external linkage.
  class Clock final : public frame_support::FrameFanoutClock {
   public:
    [[nodiscard]] std::int64_t realtime_ns() const override
    {
      // The driver stamps with host CLOCK_REALTIME when use_ros_time is true, and
      // system_clock reads the same clock.
      return std::chrono::duration_cast<std::chrono::nanoseconds>(
                 std::chrono::system_clock::now().time_since_epoch())
          .count();
    }

    [[nodiscard]] std::chrono::steady_clock::time_point steady_now() const override
    {
      return std::chrono::steady_clock::now();
    }
  };

  void create_reader(rclcpp::Node& node, const std::string& topic);
  void on_image(std::shared_ptr<const sensor_msgs::msg::Image> message);

  // FrameFanout borrows the clock, so the clock comes first and is destroyed last.
  Clock production_clock;
  frame_support::FrameFanout fanout{production_clock};
  // Last, so the reader and its callbacks go away before the fan-out that they use.
  rclcpp::Subscription<sensor_msgs::msg::Image>::SharedPtr subscription;
};

void VimbaXFrameSource::Impl::create_reader(rclcpp::Node& node, const std::string& topic)
{
  // BEST_EFFORT, because a RELIABLE reader can block the driver in publish (T9).
  rclcpp::QoS qos{rclcpp::KeepLast{kReaderDepth}};
  qos.best_effort().durability_volatile();

  auto on_message = [this](std::shared_ptr<const sensor_msgs::msg::Image> message) {
    on_image(std::move(message));
  };

  rclcpp::SubscriptionOptions options;
  options.event_callbacks.message_lost_callback = [this](rclcpp::QOSMessageLostInfo& info) {
    fanout.set_transport_lost(static_cast<std::uint64_t>(info.total_count));
  };

  // Set before the reader exists, so this zero cannot overwrite a total from the event.
  fanout.set_transport_lost(std::uint64_t{0});
  try {
    subscription =
        node.create_subscription<sensor_msgs::msg::Image>(topic, qos, on_message, options);
  } catch (const rclcpp::UnsupportedEventTypeException&) {
    // rclcpp registers a user message_lost callback outside the catch that it uses for
    // other unsupported events, so the first reader throws on an RMW without the event.
    // An empty transport_lost then tells the caller that the RMW gives no loss total.
    fanout.set_transport_lost(std::nullopt);
    subscription = node.create_subscription<sensor_msgs::msg::Image>(topic, qos, on_message);
  }
}

void VimbaXFrameSource::Impl::on_image(std::shared_ptr<const sensor_msgs::msg::Image> message)
{
  const auto& stamp = message->header.stamp;
  ImageFrameFields fields{
      .width = message->width,
      .height = message->height,
      .step = message->step,
      .encoding = message->encoding,
      .is_bigendian = message->is_bigendian != 0,
      .tf_frame = message->header.frame_id,
      .significant_bits = 0,
      .host_stamp_ns = static_cast<std::int64_t>(stamp.sec) * kNanosecondsPerSecond +
                       static_cast<std::int64_t>(stamp.nanosec),
      .receive_seq = 0,
      .stream_epoch = 0,
  };

  // The message is the owner of the span, so the frame shares the received payload
  // and no pixel copy occurs.
  const std::span<const std::byte> pixels = std::as_bytes(std::span{message->data});
  fanout.on_message(std::move(message), std::move(fields), pixels);
}

Expected<std::unique_ptr<VimbaXFrameSource>> VimbaXFrameSource::create(
    rclcpp::Node& node,
    const std::string& camera_namespace)
{
  // An empty namespace would give a bare image_raw topic under the node namespace,
  // which is not the driver topic.
  if (camera_namespace.empty()) {
    return std::unexpected(acquisition_error(
        AcquisitionCode::kSourceCreateFailed,
        "frame source creation failed: camera_namespace is empty"));
  }

  try {
    auto impl = std::make_unique<Impl>();
    impl->create_reader(node, image_topic(camera_namespace));
    return std::unique_ptr<VimbaXFrameSource>{new VimbaXFrameSource{std::move(impl)}};
  } catch (const std::exception& e) {
    return std::unexpected(acquisition_error(
        AcquisitionCode::kSourceCreateFailed,
        std::format("frame source creation failed for camera_namespace {}: {}",
                    camera_namespace,
                    e.what())));
  } catch (...) {
    return std::unexpected(acquisition_error(
        AcquisitionCode::kSourceCreateFailed,
        std::format("frame source creation failed for camera_namespace {}: unknown exception",
                    camera_namespace)));
  }
}

VimbaXFrameSource::VimbaXFrameSource(std::unique_ptr<Impl> impl) noexcept
    : impl_{std::move(impl)}
{
}

VimbaXFrameSource::~VimbaXFrameSource() = default;

Expected<std::unique_ptr<FrameSubscription>> VimbaXFrameSource::subscribe(
    const SubscribeOptions& options)
{
  return impl_->fanout.subscribe(options);
}

std::size_t VimbaXFrameSource::matched_publishers() const
{
  try {
    return impl_->subscription->get_publisher_count();
  } catch (...) {
    // The port has no error result here. Zero keeps the worker in its match wait,
    // which ends at its own limit.
    return 0;
  }
}

EpochStart VimbaXFrameSource::open_admission(std::uint8_t significant_bits)
{
  return impl_->fanout.open_admission(significant_bits);
}

void VimbaXFrameSource::close_admission() noexcept
{
  impl_->fanout.close_admission();
}

FrameSourceStats VimbaXFrameSource::stats() const
{
  return impl_->fanout.stats();
}

}  // namespace venimapping::camera
