# Scope of the quality pass

The runner writes this file at the run base. A change outside this scope fails the Q1 check.

Each line of these files is in scope:

- `src/venimapping_camera/include/venimapping_camera/acquisition_controller.hpp`
- `src/venimapping_camera/src/acquisition_controller.cpp`
- `src/venimapping_camera/src/acquisition_support/control_block.hpp`
- `src/venimapping_camera/src/acquisition_support/control_block.cpp`
- `src/venimapping_camera/src/acquisition_support/stream_session.hpp`
- `src/venimapping_camera/src/acquisition_support/stream_session.cpp`
- `src/venimapping_camera/src/acquisition_support/lease_link.hpp`
- `src/venimapping_camera/src/acquisition_support/lease_link.cpp`
- `src/venimapping_camera/src/acquisition_support/profile_readback.hpp`
- `src/venimapping_camera/src/acquisition_support/profile_readback.cpp`
- `src/venimapping_camera/src/acquisition_support/controller_test_access.hpp`
- `src/venimapping_camera/src/acquisition_support/stream_formats.hpp`

In this older file, only the lines that step 5 added (the `venimapping_camera_acquisition` block) are in scope. The numbers are line numbers at the run base `b3fa85f2e83`. The step 5 base commit is `d2c0c64`. Each other line is frozen.

## `src/venimapping_camera/CMakeLists.txt`

Lines 109 to 171:

```text
 109 # --- venimapping_camera_acquisition -------------------------------------------
 110 # The controller stays ROS-free, so a consumer can link it without rclcpp.
 111 
 112 add_library(venimapping_camera_acquisition
 113   src/acquisition_controller.cpp
 114   src/acquisition_support/control_block.cpp
 115   src/acquisition_support/lease_link.cpp
 116   src/acquisition_support/profile_readback.cpp
 117   src/acquisition_support/stream_session.cpp)
 118 target_compile_features(venimapping_camera_acquisition PUBLIC cxx_std_23)
 119 target_include_directories(venimapping_camera_acquisition PRIVATE src)
 120 target_link_libraries(venimapping_camera_acquisition PUBLIC
 121   venimapping_camera_gateway_api
 122   venimapping_camera_frame_api)
 123 
 124 function(venimapping_camera_require_ros_free_acquisition)
 125   get_target_property(_acquisition_links venimapping_camera_acquisition LINK_LIBRARIES)
 126   foreach(_link IN LISTS _acquisition_links)
 127     if(_link MATCHES "rclcpp")
 128       message(FATAL_ERROR
 129         "venimapping_camera_acquisition must stay ROS-free, but it links ${_link}")
 130     endif()
 131   endforeach()
 132 endfunction()
 133 # Deferred to the end of the configure step, so a link that a later block adds fails too.
 134 cmake_language(DEFER CALL venimapping_camera_require_ros_free_acquisition)
 135 
 136 install(TARGETS venimapping_camera_acquisition
 137   EXPORT export_${PROJECT_NAME}
 138   ARCHIVE DESTINATION lib
 139   LIBRARY DESTINATION lib
 140   RUNTIME DESTINATION bin)
 141 
 142 if(BUILD_TESTING)
 143   # The lifecycle cases repeat, and the sanitizer builds run them several times slower
 144   # than the 60 s default allows.
 145   ament_add_gtest(test_acquisition_controller
 146     test/controller_start_sequence_test.cpp
 147     test/controller_leases_deadlines_test.cpp
 148     test/controller_recovery_test.cpp
 149     test/controller_lifecycle_test.cpp
 150     test/controller_test_support.cpp
 151     test/fakes/fake_camera_gateway.cpp
 152     test/fakes/fake_frame_source.cpp
 153     test/fakes/test_clock.cpp
 154     TIMEOUT 300)
 155   target_include_directories(test_acquisition_controller PRIVATE src)
 156   target_link_libraries(test_acquisition_controller venimapping_camera_acquisition)
 157 
 158   # Concurrency, regression, and fixed-seed chaos cases. A separate target keeps the list
 159   # of design cases in test_acquisition_controller exact. The race loops run long under
 160   # the sanitizers.
 161   ament_add_gtest(test_acquisition_controller_stress
 162     test/acquisition_controller_stress_test.cpp
 163     test/controller_test_support.cpp
 164     test/fakes/fake_camera_gateway.cpp
 165     test/fakes/fake_frame_source.cpp
 166     test/fakes/test_clock.cpp
 167     TIMEOUT 900)
 168   target_include_directories(test_acquisition_controller_stress PRIVATE src)
 169   target_link_libraries(test_acquisition_controller_stress venimapping_camera_acquisition)
 170 endif()
 171 
```
