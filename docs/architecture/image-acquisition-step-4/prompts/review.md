## Task: review the step 4 changes

Claude wrote the files of design step 4, and the runner built them and ran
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

1. Each file has the names, types, values, and rules of the design.
2. The factory is
   `VimbaXFrameSource::create(rclcpp::Node&, const std::string& camera_namespace)`
   and returns `Expected<std::unique_ptr<VimbaXFrameSource>>`. The adapter
   forbids copy and move. An empty namespace returns
   `kSourceCreateFailed` before the factory makes the subscription.
3. The reader QoS is BEST_EFFORT, KEEP_LAST 2, VOLATILE, and the callback
   makes no pixel copy.
4. The two rclcpp facts hold in the code. Check each one in
   `/home/labuser/workspace/upstream/ros2-jazzy/src`:
   1. `rclcpp/rclcpp/src/rclcpp/subscription_base.cpp:162-166`: a user
      `message_lost_callback` is registered outside the `try` block that
      catches `UnsupportedEventTypeException`. So the adapter must catch
      the exception and create the subscription again without the
      callback.
   2. `rclcpp/rclcpp/src/rclcpp/subscription_base.cpp:277-288`:
      `get_publisher_count()` throws on an rcl error. So
      `matched_publishers()` must catch the exception and return 0.
5. `CMakeLists.txt` follows the CMake layout rules of design section 12:
   1. One labeled block for `venimapping_camera_vimbax_frame_source`. The
      library links only `venimapping_camera_frame_api`, `rclcpp`, and
      `sensor_msgs`.
   2. The block has its own
      `install(TARGETS venimapping_camera_vimbax_frame_source EXPORT export_${PROJECT_NAME} ...)`
      call.
   3. The block adds `test_vimbax_frame_source` inside its own
      `if(BUILD_TESTING)` lines.
   4. `find_package(sensor_msgs REQUIRED)` is the only new `find_package`.
   5. `ament_export_dependencies` adds `sensor_msgs`. No other step edits
      this line.
   6. The shared `install(TARGETS venimapping_camera_gateway_api venimapping_camera_vimbax_gateway ...)`
      call and the `ament_export_targets` line did not change.
   7. `src/frame_support/` stays private. The new library reaches it
      through a private include path `src/`.
6. `package.xml` adds only `<depend>sensor_msgs</depend>`.
7. The test holds the 9 required cases with these exact names, and no other
   case. Each case checks what the tier 2 table of design section 11 says:
   `Adapter.TopicName`, `Adapter.EmptyNamespace`, `Adapter.QosMatches`,
   `Adapter.QosIsBestEffort`, `Adapter.Conversion`,
   `Adapter.SequenceAcrossDiscards`, `Adapter.StampBasis`,
   `Adapter.NoPixelCopy`, `Adapter.TransportLostPresent`.
8. No test can pass when the code breaks the rule that the test guards.
9. Each wait in a test has a limit and waits for its condition, so that the
   repeated runs of the test pass. The tests do not set `ROS_DOMAIN_ID` or
   the discovery range. Each test cleans up its nodes and executor threads.
10. The exit checks of step 4 hold: `colcon test` passes with no camera and
    no driver, and `ros2 pkg xml venimapping_camera` lists `sensor_msgs`.
11. Each new file has the package header with the file name, the purpose,
    and the copyright line. No new file has `NOLINT`, a pragma that turns
    off a warning, or a disabled or skipped test.

Do not change a file. Do not run colcon, cmake, a compiler, or a ROS
command. Do not report the style of comments or prose. Check each citation
that a finding uses.

A finding that asks for something the design does not name is out of
scope. "The scope of step 4" above gives the scope. List each such finding
under an "Out of scope" heading in `{review_md}`, and leave it out of
`{review_json}`. Logan reads these lists after the run.

Write `{review_md}` with a table. Use the columns Id, Severity, File,
Finding, Evidence, and Suggested fix. Use the ids {prefix}1, {prefix}2, and
so on. Each id must be `{prefix}` and a number. Use these severity values:

1. Blocking means that an exit check of step 4 fails or the design is not
   met.
2. Major means a real gap or a wrong value.
3. Minor means a small error that changes the meaning.

Also write `{review_json}` with the same findings in this form:

```json
{"findings": [{"id": "{prefix}1", "severity": "major",
  "file": "src/venimapping_camera/src/vimbax_frame_source.cpp",
  "summary": "one sentence"}]}
```

If you find no defect, write `{"findings": []}` and say so in
`{review_md}`.
