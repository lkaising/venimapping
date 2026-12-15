# Repair 1: build-1

## Root cause

The `build` check failed because `stream_session.cpp` calls `std::exchange` without the header that declares it.
GCC 13 stopped the `venimapping_camera_acquisition` target with this error in `colcon/build-1-a1/commands.log`, lines 21 to 29:

```text
stream_session.cpp: In member function 'void venimapping::camera::detail::StreamSession::poll_wedge(venimapping::camera::Expected<bool>&)':
stream_session.cpp:365:13: error: 'exchange' is not a member of 'std'
  365 |   if (!std::exchange(wedge_saw_not_true_, false)) {
stream_session.cpp:19:1: note: 'std::exchange' is defined in header '<utility>'; did you forget to '#include <utility>'?
gmake[2]: *** [CMakeFiles/venimapping_camera_acquisition.dir/build.make:132: CMakeFiles/venimapping_camera_acquisition.dir/src/acquisition_support/stream_session.cpp.o] Error 1
```

The step 7 `poll_wedge` function added the `std::exchange` call.
At the run base, `stream_session.cpp` did not use `std::exchange`, so it did not need `<utility>`.
No other compiler error appears in the log.

## Changed files

1. `src/venimapping_camera/src/acquisition_support/stream_session.cpp`: add `#include <utility>` after `#include <algorithm>`.

This matches the run base files `control_block.cpp` and `frame_fanout.cpp`, which include `<utility>` for the same call.
The include audit keeps `<utility>` because the file uses `std::exchange` directly.
The change has no effect on behavior, tests, timing, or the concurrency invariants.

## Action for Logan

No action is necessary. The fix is in an allowed file.

The failed build stopped before it compiled the test targets.
Thus, `build-1` did not check the step 7 test files for compiler errors.
The only `std::exchange` calls in the test files are in `acquisition_controller_stress_test.cpp`, lines 832 and 923.
The run base has the same calls with the same includes, and that version compiled.

## Design questions and conflicts

None found. The design does not specify include lists, and the fix does not touch a design-specified name, value, or duration.
