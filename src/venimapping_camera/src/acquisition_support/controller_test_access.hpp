// -----------------------------------------------------------------------------
//  Filename: controller_test_access.hpp
//
//  Purpose:  Declares the private test seam that holds start() at a known point and
//            counts the queued requests.
//
//  Copyright (C) 2026 Logan Kaising.  All rights reserved.
// -----------------------------------------------------------------------------

#pragma once

#include "venimapping_camera/acquisition_controller.hpp"

namespace venimapping::camera::detail {

class ControllerTestAccess final {
 public:
  // Runs in start() with no lock held; call before starting the start() thread (section 8).
  static void set_before_init_wait(AcquisitionController& controller,
                                   std::function<void()> hook);

  // Returns pending request count under ControlBlock::mutex_ (design section 8).
  [[nodiscard]] static std::size_t queued_requests(const AcquisitionController& controller);
};

}  // namespace venimapping::camera::detail
