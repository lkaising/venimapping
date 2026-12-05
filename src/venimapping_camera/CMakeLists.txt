# ------------------------------------------------------------------------------
#  Filename: CMakeLists.txt
#
#  Purpose:  Builds the ROS-free gateway API, the Vimba X gateway, and the temporary probe.
#
#  Copyright (C) 2026 Logan Kaising.  All rights reserved.
# ------------------------------------------------------------------------------

cmake_minimum_required(VERSION 3.20)
project(venimapping_camera LANGUAGES CXX)

set(CMAKE_CXX_EXTENSIONS OFF)

if(CMAKE_COMPILER_IS_GNUCXX OR CMAKE_CXX_COMPILER_ID MATCHES "Clang")
  add_compile_options(-Wall -Wextra -Wpedantic)
endif()

find_package(ament_cmake REQUIRED)
find_package(rclcpp REQUIRED)
find_package(vimbax_camera_msgs REQUIRED)
find_package(sensor_msgs REQUIRED)

# --- venimapping_camera_gateway_api -------------------------------------------
# Header-only target for the ROS-free contract (camera_gateway.hpp and
# everything under types/); vimbax_camera_gateway.hpp needs the gateway library.

add_library(venimapping_camera_gateway_api INTERFACE)
target_compile_features(venimapping_camera_gateway_api INTERFACE cxx_std_23)
target_include_directories(venimapping_camera_gateway_api INTERFACE
  "$<BUILD_INTERFACE:${CMAKE_CURRENT_SOURCE_DIR}/include>"
  "$<INSTALL_INTERFACE:include/${PROJECT_NAME}>")

# --- venimapping_camera_vimbax_gateway ----------------------------------------
# Concrete gateway over the vimbax_ros2_driver services. rclcpp and
# vimbax_camera_msgs are PUBLIC because both appear in the installed header
# vimbax_camera_gateway.hpp.

add_library(venimapping_camera_vimbax_gateway
  src/vimbax_camera_gateway.cpp
  src/gateway_support/gateway_errors.cpp
  src/gateway_support/vimbax_response_conversion.cpp
  src/gateway_support/vimbax_service_calls.cpp)
target_compile_features(venimapping_camera_vimbax_gateway PUBLIC cxx_std_23)
target_include_directories(venimapping_camera_vimbax_gateway PRIVATE
  "${CMAKE_CURRENT_SOURCE_DIR}/src")
target_link_libraries(venimapping_camera_vimbax_gateway PUBLIC
  venimapping_camera_gateway_api
  rclcpp::rclcpp
  ${vimbax_camera_msgs_TARGETS})

# --- camera_gateway_probe -----------------------------------------------------
# Temporary integration probe; nothing depends on it.

add_executable(camera_gateway_probe probes/camera_gateway_probe.cpp)
target_link_libraries(camera_gateway_probe PRIVATE
  venimapping_camera_vimbax_gateway
  rclcpp::rclcpp)

# --- test_acquisition_error ---------------------------------------------------
# The acquisition error headers belong to venimapping_camera_gateway_api, which
# the shared install call already exports. ament_add_gtest links with the plain
# target_link_libraries signature, so the test targets use it too.

if(BUILD_TESTING)
  find_package(ament_cmake_gtest REQUIRED)

  ament_add_gtest(test_acquisition_error test/acquisition_error_test.cpp)
  target_link_libraries(test_acquisition_error venimapping_camera_gateway_api)
endif()

# --- venimapping_camera_frame_api ---------------------------------------------
# ROS-free frame port and its private fan-out core. src/frame_support/ stays
# private, so the tests reach it through the package include path src/.

add_library(venimapping_camera_frame_api
  src/image_frame.cpp
  src/frame_support/frame_fanout.cpp)
target_compile_features(venimapping_camera_frame_api PUBLIC cxx_std_23)
target_include_directories(venimapping_camera_frame_api PRIVATE
  "${CMAKE_CURRENT_SOURCE_DIR}/src")
target_link_libraries(venimapping_camera_frame_api PUBLIC
  venimapping_camera_gateway_api)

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
  target_include_directories(test_frame_fanout PRIVATE
    "${CMAKE_CURRENT_SOURCE_DIR}/src")
  target_link_libraries(test_frame_fanout venimapping_camera_frame_api)
endif()

# --- venimapping_camera_vimbax_frame_source -----------------------------------
# ROS adapter of the frame port over the driver image_raw topic. rclcpp is PUBLIC
# because the installed header vimbax_frame_source.hpp names rclcpp::Node.
# sensor_msgs is PRIVATE because only the source file reads the message type.
# src/frame_support/ stays private, so the library reaches it through src/.

add_library(venimapping_camera_vimbax_frame_source
  src/vimbax_frame_source.cpp)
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

# --- Install ------------------------------------------------------------------
# Only the public headers under include/ are installed.
# The headers under src/gateway_support/ are private to the gateway target.

install(DIRECTORY include/ DESTINATION include/${PROJECT_NAME}
  FILES_MATCHING PATTERN "*.hpp")

install(TARGETS venimapping_camera_gateway_api venimapping_camera_vimbax_gateway
  EXPORT export_${PROJECT_NAME}
  ARCHIVE DESTINATION lib
  LIBRARY DESTINATION lib
  RUNTIME DESTINATION bin)

install(TARGETS camera_gateway_probe
  DESTINATION lib/${PROJECT_NAME})

ament_export_targets(export_${PROJECT_NAME} HAS_LIBRARY_TARGET)
ament_export_dependencies(rclcpp vimbax_camera_msgs sensor_msgs)

ament_package()
