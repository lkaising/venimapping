// -----------------------------------------------------------------------------
//  Filename: vimbax_frame_source.cpp
//
//  Purpose:  Implements the frame source adapter: the image_raw reader, the message
//            conversion, the publisher match count, and the RMW loss events.
//
//  Copyright (C) 2026 Logan Kaising.  All rights reserved.
// -----------------------------------------------------------------------------

#include "venimapping_camera/vimbax_frame_source.hpp"

#include "sensor_msgs/msg/image.hpp"

#include "venimapping_camera/types/acquisition_error.hpp"

#include "frame_support/frame_fanout.hpp"

namespace venimapping::camera {

namespace {

using Image = sensor_msgs::msg::Image;

// Depth 2 gives the executor one extra unread DDS sample. See design section 7.
constexpr std::size_t kReaderDepth = 2;

constexpr std::int64_t kNanosecondsPerSecond = 1'000'000'000;

[[nodiscard]] std::string image_topic(std::string_view camera_namespace)
{
  while (camera_namespace.ends_with('/')) {
    camera_namespace.remove_suffix(1);
  }

  return std::format("{}/image_raw", camera_namespace);
}

}  // namespace

struct VimbaXFrameSource::Impl {
  class Clock final : public frame_support::FrameFanoutClock {
   public:
    [[nodiscard]] std::int64_t realtime_ns() const override
    {
      // See design section 7 for the host CLOCK_REALTIME stamp basis.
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
  void on_image(Image::ConstSharedPtr message);

  // The clock outlives the fan-out. Destroy the reader before the fan-out.
  Clock production_clock;
  frame_support::FrameFanout fanout{production_clock};
  rclcpp::Subscription<Image>::SharedPtr subscription;
};

void VimbaXFrameSource::Impl::create_reader(rclcpp::Node& node, const std::string& topic)
{
  // BEST_EFFORT, because a RELIABLE reader can block the driver in publish (T9).
  rclcpp::QoS qos{rclcpp::KeepLast{kReaderDepth}};
  qos.best_effort().durability_volatile();

  auto on_message = [this](Image::ConstSharedPtr message) {
    on_image(std::move(message));
  };

  rclcpp::SubscriptionOptions options;
  options.event_callbacks.message_lost_callback = [this](rclcpp::QOSMessageLostInfo& info) {
    fanout.set_transport_lost(static_cast<std::uint64_t>(info.total_count));
  };

  // Set before the reader exists, so this zero cannot overwrite a total from the event.
  fanout.set_transport_lost(0);
  try {
    subscription = node.create_subscription<Image>(topic, qos, on_message, options);
  } catch (const rclcpp::UnsupportedEventTypeException&) {
    // Jazzy propagates unsupported message_lost registration. See subscription_base.cpp:162-166.
    fanout.set_transport_lost(std::nullopt);
    subscription = node.create_subscription<Image>(topic, qos, on_message);
  }
}

void VimbaXFrameSource::Impl::on_image(Image::ConstSharedPtr message)
{
  const auto& stamp = message->header.stamp;
  const auto whole_seconds_ns = static_cast<std::int64_t>(stamp.sec) * kNanosecondsPerSecond;
  ImageFrameFields fields{
      .width = message->width,
      .height = message->height,
      .step = message->step,
      .encoding = message->encoding,
      .is_bigendian = message->is_bigendian != 0,
      .tf_frame = message->header.frame_id,
      .host_stamp_ns = whole_seconds_ns + stamp.nanosec,
  };

  // The received message keeps the frame's pixel span alive. See design section 7.
  const auto pixels = std::as_bytes(std::span{message->data});
  fanout.on_message(std::move(message), std::move(fields), pixels);
}

Expected<std::unique_ptr<VimbaXFrameSource>> VimbaXFrameSource::create(
    rclcpp::Node& node,
    const std::string& camera_namespace)
{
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
    // Zero keeps the worker in its match wait. See design section 7.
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
