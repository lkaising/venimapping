// -----------------------------------------------------------------------------
//  Filename: acquisition_error_test.cpp
//
//  Purpose:  Tests the fixed numbers and the factory of the acquisition error domain.
//
//  Copyright (C) 2026 Logan Kaising.  All rights reserved.
// -----------------------------------------------------------------------------

#include <gtest/gtest.h>

#include <cstdint>
#include <string_view>

#include "venimapping_camera/types/acquisition_error.hpp"
#include "venimapping_camera/types/error.hpp"

namespace venimapping::camera {
namespace {

constexpr std::int32_t number(AcquisitionCode code) noexcept
{
  return static_cast<std::int32_t>(code);
}

TEST(AcquisitionError, FixedNumbers)
{
  // Compile-time checks, so a renumbered code fails the build and not only the run.
  static_assert(static_cast<std::uint8_t>(ErrorDomain::kAcquisition) == 2);
  static_assert(number(AcquisitionCode::kFeedClosed) == 1);
  static_assert(number(AcquisitionCode::kDeadlinePassed) == 2);
  static_assert(number(AcquisitionCode::kStreamWedged) == 3);
  static_assert(number(AcquisitionCode::kFormatNotStreamable) == 4);
  static_assert(number(AcquisitionCode::kProfileMismatch) == 5);
  static_assert(number(AcquisitionCode::kSubscriptionNotMatched) == 6);
  static_assert(number(AcquisitionCode::kWrongThread) == 7);
  static_assert(number(AcquisitionCode::kTriggerNoFrame) == 8);
  static_assert(number(AcquisitionCode::kRequestBusy) == 9);
  static_assert(number(AcquisitionCode::kInvalidArgument) == 10);
  static_assert(number(AcquisitionCode::kSourceCreateFailed) == 11);

  static_assert(static_cast<std::uint8_t>(ErrorDomain::kDriver) == 0);
  static_assert(static_cast<std::uint8_t>(ErrorDomain::kGateway) == 1);

  EXPECT_EQ(to_string(AcquisitionCode::kFeedClosed), std::string_view{"kFeedClosed"});
  EXPECT_EQ(to_string(AcquisitionCode::kSourceCreateFailed),
            std::string_view{"kSourceCreateFailed"});
}

TEST(AcquisitionError, Factory)
{
  const Error error = Error::from_acquisition(5, "x");
  EXPECT_EQ(static_cast<int>(error.domain()), 2);
  EXPECT_EQ(error.code(), 5);
  EXPECT_EQ(error.text(), "x");

  EXPECT_TRUE(is_acquisition(error, AcquisitionCode::kProfileMismatch));
  EXPECT_FALSE(is_acquisition(error, AcquisitionCode::kFormatNotStreamable));
  EXPECT_FALSE(is_acquisition(error, AcquisitionCode::kSubscriptionNotMatched));

  // The same number in another domain must not match.
  const Error driver = Error::from_driver(5, "x");
  const Error gateway = Error::from_gateway(5, "x");
  EXPECT_FALSE(is_acquisition(driver, AcquisitionCode::kProfileMismatch));
  EXPECT_FALSE(is_acquisition(gateway, AcquisitionCode::kProfileMismatch));

  const Error closed = acquisition_error(AcquisitionCode::kFeedClosed, "feed closed");
  EXPECT_EQ(static_cast<int>(closed.domain()), 2);
  EXPECT_EQ(closed.code(), 1);
  EXPECT_EQ(closed.text(), "feed closed");
  EXPECT_TRUE(is_acquisition(closed, AcquisitionCode::kFeedClosed));
}

}  // namespace
}  // namespace venimapping::camera
