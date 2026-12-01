// -----------------------------------------------------------------------------
//  Filename: acquisition_error.hpp
//
//  Purpose:  Defines the contractual error codes of the acquisition domain.
//
//  Copyright (C) 2026 Logan Kaising.  All rights reserved.
// -----------------------------------------------------------------------------

#pragma once

#include <cstdint>
#include <string>
#include <string_view>
#include <utility>

#include "venimapping_camera/types/error.hpp"

namespace venimapping::camera {

// Callers act on these numbers, so a code is never reused or renumbered.
// A new code takes the next free number.
enum class AcquisitionCode : std::int32_t {  // NOLINT(performance-enum-size): int32_t base matches the Error::code() contract
  kFeedClosed = 1,
  kDeadlinePassed = 2,
  kStreamWedged = 3,
  kFormatNotStreamable = 4,
  kProfileMismatch = 5,
  kSubscriptionNotMatched = 6,
  kWrongThread = 7,
  kTriggerNoFrame = 8,  // reserved for phase 2
  kRequestBusy = 9,
  kInvalidArgument = 10,
  kSourceCreateFailed = 11,
};

[[nodiscard]] inline Error acquisition_error(AcquisitionCode code, std::string text)
{
  return Error::from_acquisition(static_cast<std::int32_t>(code), std::move(text));
}

// The domain check comes first, because a driver code can have the same number.
[[nodiscard]] constexpr bool is_acquisition(const Error& error, AcquisitionCode code) noexcept
{
  return error.domain() == ErrorDomain::kAcquisition &&
         error.code() == static_cast<std::int32_t>(code);
}

[[nodiscard]] constexpr std::string_view to_string(AcquisitionCode code) noexcept
{
  switch (code) {
    case AcquisitionCode::kFeedClosed:
      return "kFeedClosed";
    case AcquisitionCode::kDeadlinePassed:
      return "kDeadlinePassed";
    case AcquisitionCode::kStreamWedged:
      return "kStreamWedged";
    case AcquisitionCode::kFormatNotStreamable:
      return "kFormatNotStreamable";
    case AcquisitionCode::kProfileMismatch:
      return "kProfileMismatch";
    case AcquisitionCode::kSubscriptionNotMatched:
      return "kSubscriptionNotMatched";
    case AcquisitionCode::kWrongThread:
      return "kWrongThread";
    case AcquisitionCode::kTriggerNoFrame:
      return "kTriggerNoFrame";
    case AcquisitionCode::kRequestBusy:
      return "kRequestBusy";
    case AcquisitionCode::kInvalidArgument:
      return "kInvalidArgument";
    case AcquisitionCode::kSourceCreateFailed:
      return "kSourceCreateFailed";
  }
  // A value cast from a raw Error::code() can lie outside the enumerators.
  return "unknown";
}

}  // namespace venimapping::camera
