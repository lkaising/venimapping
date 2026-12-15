# ------------------------------------------------------------------------------
#  Filename: CMakeLists.txt
#
#  Purpose:  Builds the camera APIs, Vimba X adapters, probe, and tests.
#
#  Copyright (C) 2026 Logan Kaising.  All rights reserved.
# ------------------------------------------------------------------------------

cmake_minimum_required(VERSION 3.20)
project(venimapping_camera LANGUAGES CXX)

set(CMAKE_CXX_EXTENSIONS OFF)

add_compile_options(-Wall -Wextra -Wpedantic)

find_package(ament_cmake REQUIRED)
find_package(rclcpp REQUIRED)
find_package(vimbax_camera_msgs REQUIRED)
find_package(sensor_msgs REQUIRED)

# --- venimapping_camera_gateway_api -------------------------------------------

add_library(venimapping_camera_gateway_api INTERFACE)
target_compile_features(venimapping_camera_gateway_api INTERFACE cxx_std_23)
target_include_directories(venimapping_camera_gateway_api INTERFACE
  "$<BUILD_INTERFACE:${CMAKE_CURRENT_SOURCE_DIR}/include>"
  "$<INSTALL_INTERFACE:include/${PROJECT_NAME}>")

# --- venimapping_camera_vimbax_gateway ----------------------------------------

add_library(venimapping_camera_vimbax_gateway
  src/vimbax_camera_gateway.cpp
  src/gateway_support/gateway_errors.cpp
  src/gateway_support/vimbax_response_conversion.cpp
  src/gateway_support/vimbax_service_calls.cpp)
target_compile_features(venimapping_camera_vimbax_gateway PUBLIC cxx_std_23)
target_link_libraries(venimapping_camera_vimbax_gateway PUBLIC
  venimapping_camera_gateway_api
  rclcpp::rclcpp
  ${vimbax_camera_msgs_TARGETS})

# --- camera_gateway_probe -----------------------------------------------------

add_executable(camera_gateway_probe probes/camera_gateway_probe.cpp)
target_link_libraries(camera_gateway_probe PRIVATE venimapping_camera_vimbax_gateway)

# --- test_acquisition_error ---------------------------------------------------
# ament_add_gtest uses the plain target_link_libraries signature.

if(BUILD_TESTING)
  find_package(ament_cmake_gtest REQUIRED)

  ament_add_gtest(test_acquisition_error test/acquisition_error_test.cpp)
  target_link_libraries(test_acquisition_error venimapping_camera_gateway_api)
endif()

# --- venimapping_camera_frame_api ---------------------------------------------

add_library(venimapping_camera_frame_api
  src/image_frame.cpp
  src/frame_support/frame_fanout.cpp)
target_compile_features(venimapping_camera_frame_api PUBLIC cxx_std_23)
target_include_directories(venimapping_camera_frame_api PRIVATE src)
target_link_libraries(venimapping_camera_frame_api PUBLIC venimapping_camera_gateway_api)

install(TARGETS venimapping_camera_frame_api
  EXPORT export_${PROJECT_NAME}
  ARCHIVE DESTINATION lib
  LIBRARY DESTINATION lib
  RUNTIME DESTINATION bin)

if(BUILD_TESTING)
  ament_add_gtest(test_image_frame test/image_frame_test.cpp)
  target_link_libraries(test_image_frame venimapping_camera_frame_api)

  ament_add_gtest(test_frame_fanout
    test/frame_fanout_test.cpp
    test/fakes/test_clock.cpp)
  target_include_directories(test_frame_fanout PRIVATE src)
  target_link_libraries(test_frame_fanout venimapping_camera_frame_api)
endif()

# --- venimapping_camera_vimbax_frame_source -----------------------------------

add_library(venimapping_camera_vimbax_frame_source src/vimbax_frame_source.cpp)
target_compile_features(venimapping_camera_vimbax_frame_source PUBLIC cxx_std_23)
target_include_directories(venimapping_camera_vimbax_frame_source PRIVATE
  "${CMAKE_CURRENT_SOURCE_DIR}/src")
target_link_libraries(venimapping_camera_vimbax_frame_source
  PUBLIC
    venimapping_camera_frame_api
    rclcpp::rclcpp
  PRIVATE
    ${sensor_msgs_TARGETS})

install(TARGETS venimapping_camera_vimbax_frame_source
  EXPORT export_${PROJECT_NAME}
  ARCHIVE DESTINATION lib
  LIBRARY DESTINATION lib
  RUNTIME DESTINATION bin)

if(BUILD_TESTING)
  ament_add_gtest(test_vimbax_frame_source test/vimbax_frame_source_test.cpp)
  target_link_libraries(test_vimbax_frame_source
    venimapping_camera_vimbax_frame_source
    ${sensor_msgs_TARGETS})
endif()

# --- venimapping_camera_acquisition -------------------------------------------

add_library(venimapping_camera_acquisition
  src/acquisition_controller.cpp
  src/acquisition_support/control_block.cpp
  src/acquisition_support/lease_link.cpp
  src/acquisition_support/profile_readback.cpp
  src/acquisition_support/stream_recovery.cpp
  src/acquisition_support/stream_session.cpp
  src/acquisition_support/stream_start.cpp)
target_compile_features(venimapping_camera_acquisition PUBLIC cxx_std_23)
target_include_directories(venimapping_camera_acquisition PRIVATE src)
target_link_libraries(venimapping_camera_acquisition PUBLIC
  venimapping_camera_gateway_api
  venimapping_camera_frame_api)

function(venimapping_camera_require_ros_free_acquisition)
  get_target_property(_acquisition_links venimapping_camera_acquisition LINK_LIBRARIES)
  foreach(_link IN LISTS _acquisition_links)
    if(_link MATCHES "rclcpp")
      message(FATAL_ERROR
        "venimapping_camera_acquisition must stay ROS-free, but it links ${_link}")
    endif()
  endforeach()
endfunction()
cmake_language(DEFER CALL venimapping_camera_require_ros_free_acquisition)

install(TARGETS venimapping_camera_acquisition
  EXPORT export_${PROJECT_NAME}
  ARCHIVE DESTINATION lib
  LIBRARY DESTINATION lib
  RUNTIME DESTINATION bin)

if(BUILD_TESTING)
  # Sanitizers slow both suites. Keep stress cases separate from the design cases.
  ament_add_gtest(test_acquisition_controller
    test/controller_start_sequence_test.cpp
    test/controller_leases_deadlines_test.cpp
    test/controller_recovery_test.cpp
    test/controller_lifecycle_test.cpp
    test/controller_test_support.cpp
    test/fakes/fake_camera_gateway.cpp
    test/fakes/fake_frame_source.cpp
    test/fakes/test_clock.cpp
    TIMEOUT 300)
  target_include_directories(test_acquisition_controller PRIVATE src)
  target_link_libraries(test_acquisition_controller venimapping_camera_acquisition)

  ament_add_gtest(test_acquisition_controller_stress
    test/acquisition_controller_stress_test.cpp
    test/controller_test_support.cpp
    test/fakes/fake_camera_gateway.cpp
    test/fakes/fake_frame_source.cpp
    test/fakes/test_clock.cpp
    TIMEOUT 900)
  target_include_directories(test_acquisition_controller_stress PRIVATE src)
  target_link_libraries(test_acquisition_controller_stress venimapping_camera_acquisition)
endif()

# --- camera_feed_probe (temporary) ---------------------------------------------

add_executable(camera_feed_probe probes/camera_feed_probe.cpp)
target_include_directories(camera_feed_probe PRIVATE src)
target_link_libraries(camera_feed_probe PRIVATE
  venimapping_camera_acquisition
  venimapping_camera_vimbax_gateway
  venimapping_camera_vimbax_frame_source
  rclcpp::rclcpp
  ${sensor_msgs_TARGETS})
install(TARGETS camera_feed_probe DESTINATION lib/${PROJECT_NAME})

# --- Install ------------------------------------------------------------------

install(DIRECTORY include/ DESTINATION include/${PROJECT_NAME} FILES_MATCHING PATTERN "*.hpp")

install(TARGETS venimapping_camera_gateway_api venimapping_camera_vimbax_gateway
  EXPORT export_${PROJECT_NAME}
  ARCHIVE DESTINATION lib
  LIBRARY DESTINATION lib
  RUNTIME DESTINATION bin)

install(TARGETS camera_gateway_probe DESTINATION lib/${PROJECT_NAME})

ament_export_targets(export_${PROJECT_NAME} HAS_LIBRARY_TARGET)
ament_export_dependencies(rclcpp vimbax_camera_msgs sensor_msgs)

ament_package()
