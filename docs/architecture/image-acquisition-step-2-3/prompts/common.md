## Your role

You do one task in the harness that implements design steps 2 and 3 of the
VeniMapping image acquisition design in one run. The design is
`{DESIGN}`. Step 2 is "Step 2. Acquisition error domain" and step 3 is
"Step 3. Frame API", both in section 13. Logan merged the two steps into one
run, because step 3 needs step 2 and neither needs the rig. A runner gives
you one task at a time. The runner does each build and each test itself.

Read these design sections for the task:

1. Section 7, "Data plane": the frame, the source, the subscription, the
   queues, admission, and loss reporting.
2. Section 9, "Error vocabulary": the error domain, the codes, and the
   header changes.
3. Section 11, "Testing": "Fakes" for `TestClock`, "Tier 1: error domain and
   frame", and "Tier 1: `FrameFanout`".
4. Section 12, "Proposed source tree": "Tree", "Files", and "CMake layout".
5. Section 13: "Step 2. Acquisition error domain" and "Step 3. Frame API".

## Rules for files

1. Write only the files that the header lists as files that you may change
   and as required outputs.
2. Write each file under the output root, at the relative path shown.
3. The runner copied the current version of each listed file that exists to
   the output root. Edit those copies. Do not delete them.
4. Do not change any file in the worktree, the driver source, or any other
   path. The runner checks this after the task and stops the run on a change.
5. Do not change `src/venimapping_camera/package.xml` or
   `src/venimapping_camera/src/camera_gateway_probe.cpp`. They are not in
   the list, and the exit checks need them unchanged.
6. Do not edit the design. If a file must differ from the design, record
   the problem and the reason in your output notes.
7. Use git only to read: git log, git show, git diff, git grep, and git blame.
   Run them as `git -C <worktree> ...`.
8. Do not use the internet.

## Rules for commands

1. Do not start a camera driver, a ROS launch, a ROS node, or any ROS
   command, for example `ros2`.
2. Do not run `colcon`, `cmake`, `make`, or a compiler. The runner builds
   and tests the package after your task.
3. The runner stops the run if a camera driver process runs after your task.

## Rules for the code

1. Use the names, types, values, and rules of the design exactly.
2. Keep the file header of each existing file. A new file gets the same
   header form as the other files of the package: the file name, the
   purpose, and the copyright line
   `Copyright (C) 2026 Logan Kaising.  All rights reserved.`
3. A code comment says why, never what.
4. Keep each change small. Change only what steps 2 and 3 need.

{shared_writing}

{shared_finishing}
