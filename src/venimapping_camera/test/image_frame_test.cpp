// -----------------------------------------------------------------------------
//  Filename: image_frame_test.cpp
//
//  Purpose:  Tests the frame layout check, shared ownership, and frame lifetime.
//
//  Copyright (C) 2026 Logan Kaising.  All rights reserved.
// -----------------------------------------------------------------------------

#include <gtest/gtest.h>

#include <array>
#include <cstddef>
#include <cstdint>
#include <memory>
#include <span>
#include <vector>

#include "venimapping_camera/image_frame.hpp"
#include "venimapping_camera/types/acquisition_error.hpp"

namespace venimapping::camera {
namespace {

ImageFrameFields make_fields(std::uint32_t width, std::uint32_t height, std::uint32_t step)
{
  ImageFrameFields fields;
  fields.width = width;
  fields.height = height;
  fields.step = step;
  fields.encoding = "mono8";
  fields.tf_frame = "camera_optical_frame";
  fields.host_stamp_ns = 1'000'000'000;
  return fields;
}

std::shared_ptr<std::vector<std::byte>> make_payload(std::size_t size)
{
  auto payload = std::make_shared<std::vector<std::byte>>(size);
  for (std::size_t i = 0; i < size; ++i) {
    (*payload)[i] = static_cast<std::byte>(i & 0xFFU);
  }
  return payload;
}

std::span<const std::byte> view(const std::vector<std::byte>& payload)
{
  return std::span<const std::byte>{payload.data(), payload.size()};
}

TEST(ImageFrame, RejectsBadLayout)
{
  const auto payload = make_payload(16);

  struct Case {
    const char* name;
    std::uint32_t width;
    std::uint32_t height;
    std::uint32_t step;
  };
  const std::array<Case, 3> cases{
      Case{.name = "zero width", .width = 0, .height = 4, .step = 4},
      Case{.name = "zero height", .width = 4, .height = 0, .step = 4},
      Case{.name = "step times height above the payload", .width = 4, .height = 5, .step = 4},
  };
  for (const Case& c : cases) {
    const auto result = ImageFrame::create(make_fields(c.width, c.height, c.step), payload,
                                           view(*payload));
    ASSERT_FALSE(result.has_value()) << c.name;
    EXPECT_TRUE(is_acquisition(result.error(), AcquisitionCode::kInvalidArgument)) << c.name;
  }

  // 65536 * 65537 wraps to 65536 in 32 bits, which this payload would satisfy.
  const auto wide = make_payload(65536);
  const auto overflow = ImageFrame::create(make_fields(1, 65537, 65536), wide, view(*wide));
  ASSERT_FALSE(overflow.has_value());
  EXPECT_TRUE(is_acquisition(overflow.error(), AcquisitionCode::kInvalidArgument));

  const auto exact = ImageFrame::create(make_fields(4, 4, 4), payload, view(*payload));
  EXPECT_TRUE(exact.has_value());
}

TEST(ImageFrame, CopySharesOwner)
{
  const auto payload = make_payload(16);
  const auto created = ImageFrame::create(make_fields(4, 4, 4), payload, view(*payload));
  ASSERT_TRUE(created.has_value());
  const ImageFrame& frame = *created;

  const auto owners_before = payload.use_count();
  // This test checks the copy, so the copy must stay.
  // NOLINTNEXTLINE(performance-unnecessary-copy-initialization)
  const ImageFrame copy = frame;
  EXPECT_EQ(payload.use_count(), owners_before);

  EXPECT_EQ(copy.pixels().data(), frame.pixels().data());
  EXPECT_EQ(copy.pixels().size(), frame.pixels().size());
  EXPECT_EQ(frame.pixels().data(), payload->data());
  EXPECT_EQ(copy.width(), 4U);
  EXPECT_EQ(copy.encoding(), "mono8");
  EXPECT_EQ(&copy.encoding(), &frame.encoding());
}

TEST(ImageFrame, OutlivesOwnerHandle)
{
  auto payload = make_payload(16);
  const std::weak_ptr<std::vector<std::byte>> watch = payload;
  const auto created = ImageFrame::create(make_fields(4, 4, 4), payload, view(*payload));
  ASSERT_TRUE(created.has_value());

  payload.reset();
  // Fatal, because the reads below would touch freed bytes if the owner were gone.
  ASSERT_FALSE(watch.expired());

  const std::span<const std::byte> pixels = created->pixels();
  ASSERT_EQ(pixels.size(), 16U);
  for (std::size_t i = 0; i < pixels.size(); ++i) {
    EXPECT_EQ(std::to_integer<std::size_t>(pixels[i]), i);
  }
}

}  // namespace
}  // namespace venimapping::camera
