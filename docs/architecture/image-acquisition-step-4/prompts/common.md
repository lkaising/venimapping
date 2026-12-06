## Your role

You do one task in the harness that implements design step 4, the VimbaX
frame source, of the VeniMapping image acquisition design. The design is
`{DESIGN}`. Step 4 is "Step 4. VimbaX frame source" in section 13. A
runner gives you one task at a time. The runner does each build and each
test itself.

Read these design sections for the task:

1. Section 7, "Data plane": "Source, subscription, and backpressure",
   "Admission and loss reporting", and "VimbaX adapter and threads".
2. Section 9, "Error vocabulary": "Error values", for
   `kSourceCreateFailed`.
3. Section 11, "Testing": "Tier 2: adapter with ROS, no driver".
4. Section 12, "Proposed source tree": "Tree", "Files", and "CMake layout".
5. Section 13: "Step 4. VimbaX frame source".
6. Section 14, "Deferred scope", for what step 4 must not add.

## The scope of step 4

The design sets the scope of step 4. Do not add more than the design names.

The step 4 code holds only these parts:

1. `VimbaXFrameSource` with `create`, the `FrameSource` overrides, a
   destructor, and deleted copy and move. Section 7 names no other public
   member. A test reads the topic name, the QoS, and the publisher match
   from the ROS graph, not from a new public member.
2. The 9 `Adapter.*` cases of the tier 2 table in section 11, with their
   checks and limits. No other test case.
3. One new dependency, `sensor_msgs`.

These items are out of scope:

1. Each item of section 14, "Deferred scope". For step 4, these are most
   likely: `CameraInfo` pairing, `device_stamp_ns`, `stamp_gap_frames`, a
   RELIABLE reader, a second node or callback group, and a project Cyclone
   DDS file.
2. The message-info form of the image callback. It belongs to option 2 of
   decision L1, which is open.
3. ROS parameters, launch files, or a QoS value that a caller can change.
   Section 7 fixes the QoS.
4. A change to a file outside the 5 step 4 files, for example
   `FrameFanout` or the gateway.
5. A change to a design value, for example the 2 s match limit of
   `Adapter.QosMatches` or the 1 s stamp limit.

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

Logan edited these files by hand. They are the other ROS adapter of the
package. Model the step 4 code on their form: the file headers, the
namespaces, the `Expected` results, the name rule for the namespace, and the
comments. They are read only.

1. `src/venimapping_camera/include/venimapping_camera/vimbax_camera_gateway.hpp`
2. `src/venimapping_camera/src/vimbax_camera_gateway.cpp`
3. `src/venimapping_camera/src/gateway_support/`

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
6. The public header `vimbax_frame_source.hpp` adds no namespace-level name
   other than the adapter class.
7. Keep each change small. Change only what step 4 needs.

{shared_writing}

{shared_finishing}
