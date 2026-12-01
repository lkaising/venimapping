# Scope of the quality pass

The runner writes this file at the run base. A change outside this scope fails the Q1 check.

Each line of these files is in scope:

- `src/venimapping_camera/include/venimapping_camera/types/acquisition_error.hpp`
- `src/venimapping_camera/test/acquisition_error_test.cpp`
- `src/venimapping_camera/include/venimapping_camera/image_frame.hpp`
- `src/venimapping_camera/include/venimapping_camera/frame_source.hpp`
- `src/venimapping_camera/src/image_frame.cpp`
- `src/venimapping_camera/src/frame_support/frame_fanout.hpp`
- `src/venimapping_camera/src/frame_support/frame_fanout.cpp`
- `src/venimapping_camera/test/fakes/test_clock.hpp`
- `src/venimapping_camera/test/fakes/test_clock.cpp`
- `src/venimapping_camera/test/image_frame_test.cpp`
- `src/venimapping_camera/test/frame_fanout_test.cpp`

In these two older files, only the lines that step 2-3 added are in scope. The numbers are line numbers at the run base `bcd8d2f2b95`. The step 2-3 run base is `9a17af636b7`. Each other line is frozen.

## `src/venimapping_camera/include/venimapping_camera/types/error.hpp`

Lines 20 to 20:

```text
  20   kAcquisition = 2,
```

Lines 37 to 42:

```text
  37   [[nodiscard]] static constexpr Error from_acquisition(std::int32_t code, std::string text) noexcept
  38   {
  39     assert(code != 0 && "an acquisition error code must be nonzero");
  40     return Error{ErrorDomain::kAcquisition, code, std::move(text)};
  41   }
  42 
```


## `src/venimapping_camera/CMakeLists.txt`

Lines 58 to 101:

```text
  58 # --- test_acquisition_error ---------------------------------------------------
  59 # The acquisition error headers belong to venimapping_camera_gateway_api, which
  60 # the shared install call already exports. ament_add_gtest links with the plain
  61 # target_link_libraries signature, so the test targets use it too.
  62 
  63 if(BUILD_TESTING)
  64   find_package(ament_cmake_gtest REQUIRED)
  65 
  66   ament_add_gtest(test_acquisition_error test/acquisition_error_test.cpp)
  67   target_link_libraries(test_acquisition_error venimapping_camera_gateway_api)
  68 endif()
  69 
  70 # --- venimapping_camera_frame_api ---------------------------------------------
  71 # ROS-free frame port and its private fan-out core. src/frame_support/ stays
  72 # private, so the tests reach it through the package include path src/.
  73 
  74 add_library(venimapping_camera_frame_api
  75   src/image_frame.cpp
  76   src/frame_support/frame_fanout.cpp)
  77 target_compile_features(venimapping_camera_frame_api PUBLIC cxx_std_23)
  78 target_include_directories(venimapping_camera_frame_api PRIVATE
  79   "${CMAKE_CURRENT_SOURCE_DIR}/src")
  80 target_link_libraries(venimapping_camera_frame_api PUBLIC
  81   venimapping_camera_gateway_api)
  82 
  83 install(TARGETS venimapping_camera_frame_api
  84   EXPORT export_${PROJECT_NAME}
  85   ARCHIVE DESTINATION lib
  86   LIBRARY DESTINATION lib
  87   RUNTIME DESTINATION bin)
  88 
  89 if(BUILD_TESTING)
  90   ament_add_gtest(test_image_frame test/image_frame_test.cpp)
  91   target_link_libraries(test_image_frame venimapping_camera_frame_api)
  92 
  93   ament_add_gtest(test_frame_fanout
  94     test/frame_fanout_test.cpp
  95     test/fakes/test_clock.cpp)
  96   target_include_directories(test_frame_fanout PRIVATE
  97     "${CMAKE_CURRENT_SOURCE_DIR}/src"
  98     "${CMAKE_CURRENT_SOURCE_DIR}/test")
  99   target_link_libraries(test_frame_fanout venimapping_camera_frame_api)
 100 endif()
 101 
```
