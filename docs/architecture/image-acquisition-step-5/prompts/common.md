## Your role

You do one task in the harness that implements design step 5, the
controller core and fakes, of the VeniMapping image acquisition design.
The design is `{DESIGN}`. Step 5 is "Step 5. Controller core and fakes" in
section 13. A runner gives you one task at a time. The runner does each
build and each test itself.

The design is the specification. Read these design sections for the task:

1. Section 13, "Implementation sequence": "Order and dependencies" and
   "Step 5. Controller core and fakes".
2. Section 12, "Proposed source tree": "Tree", "Files", and "CMake layout".
3. Section 11, "Testing": the tier table, "Test files", "Fakes", and
   "Tier 1: `AcquisitionController`", with the numbered steps below each
   table.
4. Section 8, "Control plane", these subsections: "Inputs from the code",
   "Public interface", "Controller threads", "Requests and deadlines",
   "Lifecycle and shutdown", "Subscription ownership", "Stream states and
   new requests", "Leases and the stream lifecycle", "Start sequence",
   "Frames from an epoch whose start is pending", "Configuration order and
   readback", and "Start and stop failure recovery".
5. Section 9, "Error vocabulary": "Error values", "Deadline stages",
   "Errors that pass through the controller", "Results that are not
   errors", and "Caller pattern".
6. Section 6, "Architecture overview": "Components", "Threads", and "Build
   targets".
7. Section 7, "Data plane": "Source, subscription, and backpressure" and
   "Admission and loss reporting", for the `FrameSource` contract that the
   controller and `FakeFrameSource` use.
8. Section 4, "Measured camera behavior", for the camera facts that the
   fakes copy.
9. Section 14, "Deferred scope", for what step 5 must not add.

Two subsections of section 8 belong to later steps. "Get image" is step 6.
"Silence, outage, and reconnect" is step 7. Section 13 says: "Later steps
add declarations and change no existing signature." Read these two
subsections only for that rule. Do not write their behavior.

## The scope of step 5

The design sets the scope of step 5. Do not add more than the design names.

In scope: the 15 files of section 13, step 5, with the content that
sections 12 and 13 give them, and the 33 step 5 cases of
`test_acquisition_controller`.

These items are out of scope:

1. `get_image`, `GetImageOptions`, and each case of steps 6 and 7. Section
   13, step 5, says: "In this step, the header has no `get_image` and no
   `GetImageOptions`. Step 6 adds them." Section 13 also says: "A test that
   calls `get_image` is never in the step 5 list, because step 6 adds
   `get_image`." The step column of the section 11 tables gives the step of
   each case.
2. Worker tick behavior. Section 13, step 5, says: "The worker tick does
   nothing until step 7."
3. Each item of section 14, "Deferred scope".
4. A change to a file outside the 15 files, for example the gateway,
   `FrameFanout`, `TestClock`, `package.xml`, or a step 4 file. Section 13
   says: "No step changes the gateway." If step 5 needs such a change,
   record the problem in your notes and do not make the change.
5. A change to a design value, for example a deadline, a limit, a
   tolerance, a repeat count, or a profile value.

## Where the design is silent or unclear

1. Where the design leaves a choice open, make the choice and record it in
   your notes.
2. If the design is unclear or conflicts with the code, record the problem
   in your notes. Follow the design as far as you can. Do not change a file
   outside the 15 files.

## Rules for files

1. Write only the files that the header lists as files that you may change
   and as required outputs.
2. Write each file under the output root, at the relative path shown.
3. The runner copied the current version of each listed file that exists to
   the output root. Edit those copies. Do not delete them.
4. Do not change any file in the worktree, the driver source, or any other
   path. The runner checks this after the task and stops the run on a change.
   It also stops the run if a task writes a path that is not in its list.
5. Do not edit the design. If a file must differ from the design, record
   the problem and the reason in your output notes.
6. Use git only to read: git log, git show, git diff, git grep, and git blame.
   Run them as `git -C <worktree> ...`.
7. Do not use the internet.

## Rules for commands

1. Do not start a camera driver, a ROS launch, a ROS node, or a ROS command,
   for example `ros2`.
2. Do not run `colcon`, `cmake`, `make`, a compiler, or a test. The runner
   builds and tests the package after your task.
3. The runner stops the run if a camera driver process runs after your task.

## Reference code

Model the step 5 code on the existing package code. Logan edited it by
hand, or a quality run cleaned it up. These files are read only. Paths are
relative to `src/venimapping_camera/`.

1. The gateway: `include/venimapping_camera/vimbax_camera_gateway.hpp`,
   `src/vimbax_camera_gateway.cpp`, and `src/gateway_support/`.
2. The step 3 frame code: `src/frame_support/` and `src/image_frame.cpp`.
3. The step 4 adapter: `include/venimapping_camera/vimbax_frame_source.hpp`
   and `src/vimbax_frame_source.cpp`.
4. For the tests and the fakes: `test/fakes/test_clock.hpp`,
   `test/fakes/test_clock.cpp`, `test/frame_fanout_test.cpp`, and
   `test/vimbax_frame_source_test.cpp`.

## Rules for the code

1. Use the names, types, values, and rules of the design exactly.
2. Add an explicit `#include` for each standard facility that the code
   uses. Do not rely on an include that another header brings in.
3. A code comment says why, never what.
4. Keep the file header of each existing file. A new file gets the header
   form of the package: the file name, the purpose, and the copyright line
   `Copyright (C) 2026 Logan Kaising.  All rights reserved.`
5. Do not use `NOLINT`, a pragma that turns off a warning, or a disabled or
   skipped test.

{shared_writing}

{shared_finishing}
