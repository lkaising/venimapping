## Task: review the step 2-3 changes

Claude wrote the files of design steps 2 and 3, and the runner built them
and ran the tests. You are the second tool. Find the defects before the
runner does the ThreadSanitizer run.

Run `git -C {worktree} diff {base}..HEAD -- src/venimapping_camera` to see
the changes. Read the design sections in "Your role". Also read
`{worktree}/{O}/implement-notes.md` and the build logs in
`{worktree}/{O}/colcon/`.

Check these items:

1. Each file has the names, types, values, and rules of the design.
2. `AcquisitionCode` has the values 1 to 11, and `kAcquisition` is 2.
3. `CMakeLists.txt` follows the CMake layout rules of design section 12.
   Each step has one labeled block. The `venimapping_camera_frame_api`
   block has its own `install(TARGETS ... EXPORT export_${PROJECT_NAME}
   ...)` call. `find_package(ament_cmake_gtest REQUIRED)` occurs one time.
   The shared `install(TARGETS ...)` call and the `ament_export_targets`
   line did not change.
4. The tests hold the 19 required cases with these exact names, and each
   case checks what design section 11 says:
   `AcquisitionError.FixedNumbers`, `AcquisitionError.Factory`,
   `ImageFrame.RejectsBadLayout`, `ImageFrame.CopySharesOwner`,
   `ImageFrame.OutlivesOwnerHandle`, `Fanout.SequenceFromOne`,
   `Fanout.ClosedAdmissionDiscards`, `Fanout.BoundaryDiscards`,
   `Fanout.StampBasisDiscards`, `Fanout.EpochAndBits`, `Fanout.DropOldest`,
   `Fanout.CapacityRange`, `Fanout.CloseWakesTake`,
   `Fanout.CloseAdmissionClears`, `Fanout.WrongThread`,
   `Fanout.SubscribeAfterPush`, `Fanout.InFlightPushAfterLink`,
   `Fanout.CallbackDuration`, `Fanout.SourceGone`.
5. No test can pass when the code breaks the rule that the test guards.
6. The frame API files name neither `rclcpp` nor `sensor_msgs`.
   `package.xml` and `src/camera_gateway_probe.cpp` did not change.
7. `FrameFanout` guards each shared value, so that a ThreadSanitizer run
   finds no data race. The tests wait with limits and do not hang.
8. Each new file has the package header with the file name, the purpose,
   and the copyright line.

Do not change a file. Do not run colcon, cmake, or a compiler. Do not
report the style of comments or prose. Check each citation that a finding
uses.

Write `{O}/review.md` with a table. Use the columns Id, Severity, File,
Finding, Evidence, and Suggested fix. Use the ids r1, r2, and so on. Use
these severity values:

1. Blocking means that an exit check of step 2 or step 3 fails or the
   design is not met.
2. Major means a real gap or a wrong value.
3. Minor means a small error that changes the meaning.

Also write `{O}/review.json` with the same findings in this form:

```json
{"findings": [{"id": "r1", "severity": "major",
  "file": "src/venimapping_camera/src/frame_support/frame_fanout.cpp",
  "summary": "one sentence"}]}
```

If you find no defect, write `{"findings": []}` and say so in `review.md`.
