## Task: implement design steps 2 and 3

Read the design sections in "Your role". Read the current files in
`src/venimapping_camera/` in the worktree, for example
`include/venimapping_camera/types/error.hpp`, `CMakeLists.txt`, and
`src/gateway_support/`. Then write these 13 files in the output root. Paths
are relative to `src/venimapping_camera/`.

Step 2:

1. `include/venimapping_camera/types/error.hpp`: add
   `ErrorDomain::kAcquisition = 2` and `Error::from_acquisition`.
2. `include/venimapping_camera/types/acquisition_error.hpp`, new:
   `AcquisitionCode` 1 to 11, `acquisition_error`, `is_acquisition`, and
   `to_string`.
3. `test/acquisition_error_test.cpp`, new.
4. `CMakeLists.txt`: see the CMake rules below.

Step 3:

1. `include/venimapping_camera/image_frame.hpp`, new.
2. `include/venimapping_camera/frame_source.hpp`, new.
3. `src/image_frame.cpp`, new.
4. `src/frame_support/frame_fanout.hpp`, new.
5. `src/frame_support/frame_fanout.cpp`, new.
6. `test/fakes/test_clock.hpp`, new.
7. `test/fakes/test_clock.cpp`, new.
8. `test/image_frame_test.cpp`, new.
9. `test/frame_fanout_test.cpp`, new.

Rules for `CMakeLists.txt`, from design section 12, "CMake layout":

1. Each step adds one labeled block, like
   `# --- venimapping_camera_vimbax_gateway ---`.
2. A library block has its own
   `install(TARGETS <target> EXPORT export_${PROJECT_NAME} ARCHIVE DESTINATION lib LIBRARY DESTINATION lib RUNTIME DESTINATION bin)`
   call. CMake accepts several calls with one export set.
3. A block adds its test targets inside its own `if(BUILD_TESTING)` lines.
   Step 2 adds `find_package(ament_cmake_gtest REQUIRED)` one time.
4. The shared `install(TARGETS ...)` call and the `ament_export_targets`
   line do not change.
5. Step 3 adds the `venimapping_camera_frame_api` library over
   `venimapping_camera_gateway_api`, with its own install and export call.
6. `src/frame_support/` stays private. Test targets reach it through the
   package include path `src/`.
7. Use `ament_add_gtest` for the targets `test_acquisition_error`,
   `test_image_frame`, and `test_frame_fanout`. The runner reads the gtest
   result file of each target by this name.

The runner checks these 19 gtest cases by name. Each one must exist with
this exact suite and case name, must run, and must pass. A missing,
skipped, or disabled case fails the run. Design section 11 says what each
case checks.

1. `test_acquisition_error`: `AcquisitionError.FixedNumbers`,
   `AcquisitionError.Factory`.
2. `test_image_frame`: `ImageFrame.RejectsBadLayout`,
   `ImageFrame.CopySharesOwner`, `ImageFrame.OutlivesOwnerHandle`.
3. `test_frame_fanout`: `Fanout.SequenceFromOne`,
   `Fanout.ClosedAdmissionDiscards`, `Fanout.BoundaryDiscards`,
   `Fanout.StampBasisDiscards`, `Fanout.EpochAndBits`, `Fanout.DropOldest`,
   `Fanout.CapacityRange`, `Fanout.CloseWakesTake`,
   `Fanout.CloseAdmissionClears`, `Fanout.WrongThread`,
   `Fanout.SubscribeAfterPush`, `Fanout.InFlightPushAfterLink`,
   `Fanout.CallbackDuration`, `Fanout.SourceGone`.

The runner also checks these rules:

1. `colcon build --packages-select venimapping_camera` succeeds.
2. The full build has no compiler warning under `-Wall -Wextra -Wpedantic`
   that the run base does not have. This includes the test files.
3. `camera_gateway_probe` builds with no source change.
4. `package.xml` does not change and does not name `sensor_msgs`.
5. This command prints nothing:
   `git grep -n -E 'rclcpp|sensor_msgs' -- src/venimapping_camera/include/venimapping_camera/image_frame.hpp src/venimapping_camera/include/venimapping_camera/frame_source.hpp src/venimapping_camera/src/image_frame.cpp src/venimapping_camera/src/frame_support`.
   Do not name either word in these files, also not in a comment.
6. `test_frame_fanout` passes under ThreadSanitizer. A data race report in
   a case fails that case.

You cannot compile, and you cannot run the tests. So:

1. Write C++23 that builds cleanly with GCC 13 under `-Wall -Wextra
   -Wpedantic`. For example, mark unused parameters, compare signed and
   unsigned values with care, and give each switch over an enum a case for
   each value.
2. Do not use a library feature or a syntax that you are not sure GCC 13
   and its libstdc++ support.
3. Include each header that you use.
4. Make each test deterministic. Use the hold and wait limits of
   `TestClock`, so that a test fails at its limit and does not hang.
5. Guard each shared value with a mutex or an atomic, so that the
   ThreadSanitizer run finds no race.

Write `{O}/implement-notes.md` with these parts:

1. Each file, and what it holds.
2. Each design item that you could not follow, and the reason.
3. Each part of the code that you are not sure compiles, and why.
4. The open questions for the reviewer.
