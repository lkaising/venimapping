// -----------------------------------------------------------------------------
//  Filename: controller_test_access.hpp
//
//  Purpose:  Declares the private test seam that holds start() at a known point.
//
//  Copyright (C) 2026 Logan Kaising.  All rights reserved.
// -----------------------------------------------------------------------------

#pragma once

#include <functional>

#include "venimapping_camera/acquisition_controller.hpp"

namespace venimapping::camera::detail {

// Without the hook, start() wakes when the worker records the init result, so a test
// cannot make a shutdown() set kStopped before start() reads that result.
class ControllerTestAccess final {
 public:
  // Runs on the start thread at start step 2, with no controller lock held. Call it
  // before the thread that calls start is made: the thread start orders this write
  // before the read, so the hook needs no lock.
  static void set_before_init_wait(AcquisitionController& controller,
                                   std::function<void()> hook);
};

}  // namespace venimapping::camera::detail
