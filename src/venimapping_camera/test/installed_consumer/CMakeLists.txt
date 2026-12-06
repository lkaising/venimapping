# ------------------------------------------------------------------------------
#  Filename: CMakeLists.txt
#
#  Purpose:  Builds a consumer outside the package against the installed
#            acquisition target. Not part of the package build.
#
#  Copyright (C) 2026 Logan Kaising.  All rights reserved.
# ------------------------------------------------------------------------------

cmake_minimum_required(VERSION 3.20)
project(venimapping_camera_installed_consumer LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 23)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

# Fails at configure when no install(TARGETS ... EXPORT ...) call names the
# acquisition target, because the package then exports no imported target for it.
find_package(venimapping_camera REQUIRED)

add_executable(installed_consumer main.cpp)
target_link_libraries(installed_consumer PRIVATE
  venimapping_camera::venimapping_camera_acquisition)
