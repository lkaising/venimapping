## Your role

You do one task in the harness that implements design step 7 (silence, outage,
and wedge recovery) of the VeniMapping image acquisition design. The design is
`{DESIGN}`. Step 7 is "Step 7. Silence, outage, and wedge recovery" in section
13. A runner gives you one task at a time. The runner runs each build, test,
sanitizer, and static tool itself.

The design is the specification. Read these design sections before you work:

1. Section 13, "Implementation sequence": "Order and dependencies" and
   "Step 7. Silence, outage, and wedge recovery".
2. Section 12, "Proposed source tree": "Tree" and "Files".
3. Section 11, "Testing": "Fakes" and "Tier 1: `AcquisitionController`",
   including the numbered steps for `Controller.ConsumerDuringFailingStart` and
   `Controller.FrameAfterDeadlineRejected`.
4. Section 8, "Control plane": read "Public interface", "Controller threads",
   "Requests and deadlines", "Lifecycle and shutdown", and "Stream states and
   new requests". Also read "Leases and the stream lifecycle", "Start
   sequence", "Configuration order and readback", "Start and stop failure
   recovery", and "Silence, outage, and reconnect".
5. Section 9, "Error vocabulary": "Error values" and "Caller pattern".
6. Section 7, "Data plane": "Admission and loss reporting".
7. Section 14, "Deferred scope", and section 15, "L6. Cold get image latency
   and rate".

## The scope of step 7

The design and Logan's step 7 decisions set the scope. Do not add more than
they name.

In scope:

1. Up to 12 writable files under `src/venimapping_camera/` listed in the task
   header (11 existing files plus optional
   `src/acquisition_support/stream_recovery.cpp`).
2. A comment-only edit on `ControllerOptions::linger` in
   `include/venimapping_camera/acquisition_controller.hpp`.
3. `linger >= 0 ms` validation in `src/acquisition_controller.cpp` and passing
   `options.linger` to `StreamSession`.
4. Worker-only, mutex-free implementation in `StreamSession`. Add absolute
   deadlines, the 100 ms tick, silence detection, and linger with
   linger-silence handling. Also add `kOutage`, `kConnectionUnknown`,
   `kStalled`, `kFaulted` retry, reconnect, `kWedged` polling and confirmation
   stop, and no-user stream stop.
5. The 16 new `Controller.*` cases in `test/controller_recovery_test.cpp` (59
   exact cases in `test_acquisition_controller`) and silence-threshold
   adjustments to `FrameAfterDeadlineRejected`, `ExpiredInQueue`, and
   `FeedCloseThenDestroy`.
6. Stress updates in `test/acquisition_controller_stress_test.cpp`:
   `OptionValidation`, `RandomizedChaos`, `SilenceThresholdScaling`, and
   `RecoveryLingerShutdownRace` (22 required stress cases).
7. Adding `src/acquisition_support/stream_recovery.cpp` to
   `add_library(venimapping_camera_acquisition ...)` in `CMakeLists.txt` only
   if you create that file.

Out of scope:

1. Step 8 (`probes/camera_feed_probe.cpp`) and any ROS includes or dependencies
   in `venimapping_camera_acquisition`.
2. Any deferred item in section 14. The controller accepts `linger >= 0` from
   step 7 on, while bring-up and production linger stays 0 until L6.
3. Any change to a file outside the 12 writable files. All files under
   `test/fakes/`, `test/installed_consumer/`, `control_block.*`,
   `lease_link.*`, `profile_readback.*`, `stream_formats.hpp`,
   `controller_test_access.hpp`, `controller_start_sequence_test.cpp`,
   `package.xml`, and steps 2 to 4 files are read-only.
4. Any non-comment change to `acquisition_controller.hpp`.
5. Any change to `CMakeLists.txt` other than adding
   `src/acquisition_support/stream_recovery.cpp` to
   `venimapping_camera_acquisition` when that file exists.
6. Any change to an existing step 5 or step 6 public signature, error code,
   timing tolerance, or design-specified test duration.

## Concurrency invariants to keep

1. `ControlBlock` keeps its single mutex and two condition variables.
2. Lock order stays `ControlBlock::mutex_` before `RequestState::mutex`.
3. `LeaseLink` stays lock-free (`std::atomic<bool>` release flag and
   `std::weak_ptr<FrameSubscription>`).
4. `StreamSession` stays worker-only and mutex-free.
5. The worker never calls `take` or `try_take`. Caller threads never call
   `CameraGateway` or `FrameSource`.
6. Keep the `RequestState(LeaseKind, std::size_t, std::chrono::steady_clock::time_point)`
   constructor and the `.mutex` and `.outcome` members, because
   `ControllerStress.RecoveryChecksShutdown` uses them directly.

## Where the design is silent or unclear

1. Where the design leaves a choice open, make the choice and record it in your
   notes.
2. If the design is unclear or conflicts with the code, record the problem in
   your notes. Follow the design as far as you can. Do not edit any file
   outside the 12 writable files.

## Rules for files

1. Write only the files that the header lists as files that you may change and
   as required outputs.
2. Write each file under the output root, at the relative path shown.
3. The runner copied each listed existing file into the output root. Edit those
   copies. Do not delete them.
4. Do not change any file in the worktree, the driver source, or any other
   path. The runner checks this after the task and stops the run on any change.
5. Do not edit the design.
6. Use git only to read: `git log`, `git show`, `git diff`, `git grep`, and
   `git blame`. Run them as `git -C <worktree> ...`.
7. Do not use the internet or any web search tool.

## Rules for commands

1. Do not start a camera driver, a ROS launch, a ROS node, or a ROS command.
2. Do not run `colcon`, `cmake`, `make`, a compiler, a test, `tidy.sh`, or
   `audit-includes.sh`. The runner runs them after your task.
3. The runner stops the run if a camera driver process runs after your task.

## Rules for the code

1. Use the names, types, values, and rules of the design exactly.
2. Keep every file clean under GCC 13 (`-Wall -Wextra -Wpedantic`),
   `scripts/tidy.sh check` (`clang-tidy-20`), and `scripts/audit-includes.sh`.
3. Include only headers whose symbols the file uses directly. Remove unused
   `#include` directives.
4. A code comment says why, never what.
5. Keep the file header banner of each existing file. If you create
   `stream_recovery.cpp`, give it the same file header banner style.
6. Do not use `NOLINT`, a pragma that turns off a warning, `DISABLED_`, or
   `GTEST_SKIP`.

{shared_writing}

{shared_finishing}
