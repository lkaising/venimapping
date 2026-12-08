## Task: implement design step 5

Read the design sections in "Your role" before you write a file. Read
section 8 for the rules of the controller. Read section 11 for the
"Checks" and "Guards against" columns of each step 5 case, and for the
numbered steps below the tables. This task does not repeat those rules.
Read the current files in `src/venimapping_camera/` in the worktree, the
reference code, and the code that step 5 builds on:

1. `include/venimapping_camera/camera_gateway.hpp`: `CameraGateway`, which
   `FakeCameraGateway` implements.
2. `include/venimapping_camera/frame_source.hpp`: `FrameSource`,
   `FrameSubscription`, and their stats types.
3. `src/frame_support/frame_fanout.hpp`: the private `FrameFanout`, which
   `FakeFrameSource` wraps.
4. `test/fakes/test_clock.hpp` and `test/fakes/test_clock.cpp`:
   `TestClock`, which step 5 uses again.
5. `include/venimapping_camera/types/acquisition_error.hpp`: the codes of
   the `kAcquisition` domain.

## The files

Section 13, step 5, gives the files. Paths are relative to
`src/venimapping_camera/`. Write these 15 files in the output root. No
other file changes.

1. `include/venimapping_camera/acquisition_controller.hpp`, new
2. `src/acquisition_controller.cpp`, new
3. `src/acquisition_support/lease_link.hpp`, new
4. `src/acquisition_support/controller_test_access.hpp`, new
5. `src/acquisition_support/profile_readback.hpp`, new
6. `src/acquisition_support/profile_readback.cpp`, new
7. `src/acquisition_support/stream_formats.hpp`, new
8. `test/fakes/fake_frame_source.hpp`, new
9. `test/fakes/fake_frame_source.cpp`, new
10. `test/fakes/fake_camera_gateway.hpp`, new
11. `test/fakes/fake_camera_gateway.cpp`, new
12. `test/acquisition_controller_test.cpp`, new
13. `test/installed_consumer/CMakeLists.txt`, new
14. `test/installed_consumer/main.cpp`, new
15. `CMakeLists.txt`, changed

Section 13, step 5, also says:

1. "In this step, the header has no `get_image` and no `GetImageOptions`.
   Step 6 adds them. The worker tick does nothing until step 7. Later steps
   add declarations and change no existing signature."
2. "`test/installed_consumer/` is a separate CMake project. It is not part
   of the package build. Its `CMakeLists.txt` calls
   `find_package(venimapping_camera REQUIRED)` and links
   `venimapping_camera::venimapping_camera_acquisition`. Its `main.cpp`
   calls `AcquisitionController::create` with a stub gateway and a stub
   source, so the link needs the library symbols."
3. "`test_acquisition_controller` adds `src/` to its private include path,
   so it can include `acquisition_support/controller_test_access.hpp`. The
   installed consumer does not include that header."

The runner checks that the header names no `get_image` and no
`GetImageOptions` outside a comment.

## Rules for `CMakeLists.txt`

Section 12, "CMake layout", "Rules for steps 2 to 8":

1. "Each step adds one labeled block."
2. "A library block has its own `install(TARGETS <target> EXPORT export_${PROJECT_NAME} ARCHIVE DESTINATION lib LIBRARY DESTINATION lib RUNTIME DESTINATION bin)` call. CMake accepts several calls with one export set."
3. "A block adds its test targets inside its own `if(BUILD_TESTING)` lines. Step 2 adds `find_package(ament_cmake_gtest REQUIRED)` one time."
4. "The shared `install(TARGETS ...)` call and the `ament_export_targets` line do not change."
5. "Only step 4 edits `ament_export_dependencies`, to add `sensor_msgs`."
6. "Steps 4 and 5 can merge in either order. The step that merges second rebases on the first. With rules 1 to 5, the only conflict is the insertion point of the two blocks."
7. "`src/frame_support/` and `src/acquisition_support/` stay private. Test targets reach them through the package include path `src/`."

The step 5 rows of the table in section 12:

1. "`if(BUILD_TESTING)` lines, `find_package(ament_cmake_gtest)` once,
   test targets. `src/` on the private include path of
   `test_acquisition_controller`."
2. "`venimapping_camera_acquisition` library, links only the two ROS-free
   API targets, with its own install and export call."

Step 4 already merged, so its block is in the file. The runner checks these
rules against the run base `CMakeLists.txt`:

1. The only new labeled block has the label line
   `# --- venimapping_camera_acquisition ---`, in the form of the other
   labels.
2. The block holds `add_library(venimapping_camera_acquisition src/acquisition_controller.cpp ...)`
   and its own
   `install(TARGETS venimapping_camera_acquisition EXPORT export_${PROJECT_NAME} ...)`
   call. No other new `install` call.
3. `venimapping_camera_acquisition` links only
   `venimapping_camera_gateway_api` and `venimapping_camera_frame_api`. If
   it has `src/` on its include path, the path is `PRIVATE`.
4. The block adds `test_acquisition_controller` with `ament_add_gtest`
   inside its own `if(BUILD_TESTING)` lines, with `src/` on its `PRIVATE`
   include path. The runner reads the gtest result file of the target by
   this name.
5. The shared `install(TARGETS ...)` call, the `ament_export_targets` line,
   and the `ament_export_dependencies` line do not change. No new
   `find_package`.
6. The diff from the run base only adds lines. Do not change the file
   header or an existing block.

## The configure-time check

Section 13, step 5, exit check 2, says: "The acquisition target builds
with no ROS include path. A configure-time check reads the `LINK_LIBRARIES`
property of `venimapping_camera_acquisition` and fails on `rclcpp`."

The design does not say where the check lives. Logan decided that it goes
in the step 5 block of `CMakeLists.txt`, so that each later build keeps
the rule. It stops the configure step with `FATAL_ERROR` when it finds
`rclcpp`. Its exact form is your choice.

The runner configures the package in a scratch folder with a CMake trace.
It checks that the configure step runs a command in the step 5 block that
reads the `LINK_LIBRARIES` property of `venimapping_camera_acquisition`.
It also checks that the target links no `rclcpp`, and that the compile
commands of the target have no ROS include path.

## The installed consumer

The runner checks exit check 4 after the colcon build. It sources
`install/setup.bash`. Then it runs
`cmake -S src/venimapping_camera/test/installed_consumer -B <scratch folder>`
and `cmake --build <scratch folder>`. Each must exit 0, and the output must
have no undefined symbol. Section 13 says: "Check 4 fails if no
`install(TARGETS ...)` call names the acquisition target, because
`find_package` then gives no imported target and the configure step
fails."

## The test cases

Section 11 names the cases with the prefix `Controller.`. The runner checks
these 33 gtest cases by name, in `test_acquisition_controller`. Each one
must exist with this exact suite and case name, must run, and must pass. A
missing, skipped, or disabled case fails the run. The target holds no
other case. Section 13 lists them in the step 5 exit check:

"`test_acquisition_controller` passes these cases, each with `feed_open`
only:"

1. Start sequence: `Controller.ColdFeedOrder`,
   `Controller.SelectorBeforeMode`, `Controller.RemoteDeviceModule`,
   `Controller.KeepsFramesBeforeReply`, `Controller.MatchTimeout`,
   `Controller.FormatRefusal`, `Controller.FormatCorrectionBits`,
   `Controller.WriteNeedsConfirmedStop`, `Controller.CorrectiveWriteOrder`,
   `Controller.WriteErrorReadbackDecides`, `Controller.ProfileMismatch`,
   and `Controller.FloatTolerance`.
2. Leases and deadlines: `Controller.Busy` for feeds,
   `Controller.FeedOpenDeadline`, `Controller.ExpiredDuringReadback`, and
   `Controller.ExpiredBeforeStart`.
3. Failure recovery: `Controller.StartFailReconciled`,
   `Controller.FirstErrorMinus15`, `Controller.WedgeOnStartTimeout`, and
   `Controller.WedgeOnStopFailure`.
4. Lifecycle and ownership: `Controller.QueuedBeforeStart`,
   `Controller.InitFailure`, `Controller.ShutdownFromInit`,
   `Controller.ShutdownBeforeStart`, `Controller.StartShutdownOverlap`,
   `Controller.InitFailureWithShutdown`,
   `Controller.ShutdownFromInitWithWaiter`,
   `Controller.ShutdownJoinedBeforeStartReads`, `Controller.Shutdown`,
   `Controller.DestroyWithPendingRequest`,
   `Controller.FeedOutlivesController`,
   `Controller.FeedDestroyDuringShutdown`, and
   `Controller.FeedMoveAssignIntoLive`.

`Controller.Busy` is "5, 6" in section 11. Write only its feed part. Step 6
adds the same check for a second `get_image`.

Rules for the tests:

1. Section 11 says: "The controller tests run in real time." It also says:
   "Times have a tolerance of 50 ms." Keep each limit of the design.
2. Section 11 says of the fakes: "Each wait has a limit. A test fails at
   the limit and does not hang." Give each wait in a test a limit too.
3. The runner runs `test_acquisition_controller` once in `colcon test` and
   then more times in a row. `test_repeat_runs` in `{H}/settings.json`
   gives the count. Each run must pass.
4. The runner also runs the suite under ThreadSanitizer and under
   AddressSanitizer, with `-fsanitize=thread` or `-fsanitize=address`,
   `-g -O1 -fno-omit-frame-pointer`. Each of the 33 cases must pass with no
   sanitizer report. A test must not detect a sanitizer to change its
   limits or to skip.
5. Section 11 gives repeat counts in these words. The design does not say
   how a test repeats, so the choice is yours. Each repeat stays inside its
   one named case.
   1. `Controller.StartShutdownOverlap`: "Run it 20 times under
      ThreadSanitizer."
   2. `Controller.InitFailureWithShutdown`, step 10: "Run the test 20 times
      under ThreadSanitizer. No sanitizer report, and no
      `std::system_error`."
   3. `Controller.ShutdownFromInitWithWaiter`, step 8: "Run the test 20
      times under ThreadSanitizer. No sanitizer report."
   4. `Controller.ShutdownJoinedBeforeStartReads`, step 11: "Run the test
      20 times under ThreadSanitizer. No sanitizer report, and no
      `std::system_error`."
   5. `Controller.FeedDestroyDuringShutdown`: "One thread destroys a `Feed`
      while another runs `shutdown()`, 1000 times. No error under
      ThreadSanitizer and AddressSanitizer."
   6. Section 11 also says: "The four lifecycle tests with repeats take
      about 8 s together: 20 runs each of about 80 ms, 120 ms, 130 ms, and
      30 ms. The step 7 exit check keeps the whole suite under 30 s. If the
      suite is too slow, lower the repeat counts first." You cannot run the
      suite, so keep the counts of the design.
6. `ament_add_gtest` gives each test target a ctest timeout of 60 s by
   default. The design gives no timeout for `test_acquisition_controller`,
   so the choice is yours. Record it in your notes, with the time that
   you expect for the suite under ThreadSanitizer. A rough estimate is
   enough.
7. Do not set `ROS_DOMAIN_ID` or `ROS_AUTOMATIC_DISCOVERY_RANGE` in a test.

## Compile rules

You cannot compile, and you cannot run the tests. So:

1. Write C++23 that builds cleanly with GCC 13 under `-Wall -Wextra
   -Wpedantic`. For example, mark unused parameters, compare signed and
   unsigned values with care, and give each switch over an enum a case for
   each value.
2. Do not use a library feature or a syntax that you are not sure GCC 13
   and its libstdc++ support.
3. Include each header that you use.

Write `{O}/implement-notes.md` with these parts:

1. Each file, and what it holds.
2. Each choice that the design leaves open, and what you chose.
3. Each place where the design is unclear or conflicts with the code, and
   what you did.
4. Each part of the code that you are not sure compiles, and why.
5. The open questions for the reviewers.
