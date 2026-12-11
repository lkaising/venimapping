// -----------------------------------------------------------------------------
//  Filename: stream_session_helpers.hpp
//
//  Purpose:  Defines internal steady-clock and error helpers shared across the
//            StreamSession translation units.
//
//  Copyright (C) 2026 Logan Kaising.  All rights reserved.
// -----------------------------------------------------------------------------

#pragma once

#include <chrono>

#include "venimapping_camera/types/error.hpp"

namespace venimapping::camera::detail {

using SteadyClock = std::chrono::steady_clock;

// VmbErrorNotFound: camera unreachable.
inline constexpr std::int32_t kDriverCameraNotFound = -3;

[[nodiscard]] inline bool camera_not_found(const Error& error) noexcept
{
  return error.domain() == ErrorDomain::kDriver && error.code() == kDriverCameraNotFound;
}

// Saturates at time_point::max(), so a huge linger or threshold cannot overflow.
template <typename Rep, typename Period>
[[nodiscard]] SteadyClock::time_point clamped_after(SteadyClock::time_point from,
                                                   std::chrono::duration<Rep, Period> step)
{
  using Step = std::chrono::duration<Rep, Period>;
  const auto room = std::chrono::duration_cast<Step>(SteadyClock::time_point::max() - from);
  return step > room ? SteadyClock::time_point::max() : from + step;
}

}  // namespace venimapping::camera::detail
