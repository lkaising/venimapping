## Task: review the step 5 changes

Claude wrote the files of design step 5, and the runner built them and ran
the tests. You are {reviewer}. Find the defects before Claude answers the
review.

This review is blind. Another tool reviews the same changes on its own.
Read only the files that this task names, the source files, the design, and
the read-only references. Do not open another review file in `{O}/`, and do
not open `{O}/fixes.md`.

Run `git -C {worktree} diff {base}..HEAD -- src/venimapping_camera` to see
the changes. Read the design sections in "Your role". Also read
`{worktree}/{O}/implement-notes.md` and the build logs in
`{worktree}/{O}/colcon/`.

Check these items:

1. The code against design section 8, in the subsections that "Your role"
   names. Each file has the names, types, values, and rules of the design.
2. The fakes against section 11, "Fakes". `FakeCameraGateway` implements
   each of the 30 `CameraGateway` methods.
3. The tests against section 11, "Tier 1: `AcquisitionController`", and
   the steps below its tables. The test file holds the 33 step 5 cases with
   the names of the section 13 exit check and the prefix `Controller.`,
   and no other case.
4. For each of the 33 cases, ask one question: would this test fail if the
   code had the fault in its "Guards against" column? A test that would
   still pass is a finding.
5. `CMakeLists.txt` against section 12, "CMake layout", rules 1 to 7 and
   the step 5 rows of its table:
   1. One labeled block for `venimapping_camera_acquisition`, which links
      only `venimapping_camera_gateway_api` and
      `venimapping_camera_frame_api`.
   2. The block has its own
      `install(TARGETS venimapping_camera_acquisition EXPORT export_${PROJECT_NAME} ...)`
      call.
   3. The block adds `test_acquisition_controller` inside its own
      `if(BUILD_TESTING)` lines, with `src/` on its private include path.
   4. The shared `install(TARGETS ...)` call, the `ament_export_targets`
      line, and `ament_export_dependencies` do not change.
   5. `src/acquisition_support/` stays private.
6. The configure-time check of exit check 2 is in the step 5 block. It
   reads the `LINK_LIBRARIES` property of `venimapping_camera_acquisition`
   and stops the configure step on `rclcpp`.
7. Section 13, step 5: the header has no `get_image` and no
   `GetImageOptions`. The worker tick does nothing. The installed consumer
   calls `AcquisitionController::create` with a stub gateway and a stub
   source, and does not include `controller_test_access.hpp`.
8. Each wait in a test has a limit. No test detects a sanitizer to change
   its limits or to skip.
9. Each new file has the package header with the file name, the purpose,
   and the copyright line. No new file has `NOLINT`, a pragma that turns
   off a warning, or a disabled or skipped test.

Do not change a file. Do not run colcon, cmake, a compiler, or a ROS
command. Do not report the style of comments or prose. Check each citation
that a finding uses.

A finding that asks for something the design does not name is out of
scope. "The scope of step 5" above gives the scope. List each such finding
under an "Out of scope" heading in `{review_md}`, and leave it out of
`{review_json}`. Logan reads these lists after the run.

If the design is unclear or conflicts with the code, list the problem under
a "Design questions" heading in `{review_md}`.

Write `{review_md}` with a table. Use the columns Id, Severity, File,
Finding, Evidence, and Suggested fix. Use the ids {prefix}1, {prefix}2, and
so on. Each id must be `{prefix}` and a number. Use these severity values:

1. Blocking means that an exit check of step 5 fails or the design is not
   met.
2. Major means a real gap or a wrong value.
3. Minor means a small error that changes the meaning.

Also write `{review_json}` with the same findings in this form:

```json
{"findings": [{"id": "{prefix}1", "severity": "major",
  "file": "src/venimapping_camera/src/acquisition_controller.cpp",
  "summary": "one sentence"}]}
```

If you find no defect, write `{"findings": []}` and say so in
`{review_md}`.
