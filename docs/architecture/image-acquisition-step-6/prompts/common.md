## Your role

You do one task in the harness that implements design step 6 (`get_image`) of
the VeniMapping image acquisition design. The design is `{DESIGN}`. Step 6 is
"Step 6. Get image" in section 13. A runner gives you one task at a time. The
runner runs each build, test, sanitizer, and static tool itself.

The design is the specification. Read these design sections before you work:

1. Section 13, "Implementation sequence": "Order and dependencies" and
   "Step 6. Get image".
2. Section 12, "Proposed source tree": "Tree" and "Files".
3. Section 11, "Testing": "Fakes" and "Tier 1: `AcquisitionController`", with
   the numbered steps for `Controller.InFlightFrameSkipped` and
   `Controller.FrameAfterDeadlineRejected`.
4. Section 8, "Control plane": "Public interface", "Controller threads",
   "Requests and deadlines", "Lifecycle and shutdown", "Subscription ownership",
   "Stream states and new requests", "Leases and the stream lifecycle", and
   "Get image".
5. Section 9, "Error vocabulary": "Error values", "Deadline stages", and
   "Caller pattern".
6. Section 7, "Data plane": "Source, subscription, and backpressure" and
   "Admission and loss reporting".
7. Section 14, "Deferred scope", for what step 6 must not add.

"Silence, outage, and reconnect" in section 8 belongs to step 7. Do not write
step 7 behavior.

## The scope of step 6

The design and Logan's step 6 decisions set the scope. Do not add more than
they name.

In scope:

1. The 12 writable files listed in the task header.
2. `GetImageOptions` and `AcquisitionController::get_image` in the public
   header and source, plus the `R` cutoff on `RequestState` and worker
   `kGetImage` attach in `acquisition_support/`.
3. The 10 new `Controller.*` cases and the `get_image` part of `Controller.Busy`
   (43 total exact cases in `test_acquisition_controller`).
4. Adding `0ms` and `-5ms` `get_image` checks to
   `ControllerStress.EmptyFeedAndBadOptions`, adding `get_image` to
   `ControllerStress.RandomizedChaos`, and adding
   `ControllerStress.GetImageShutdownDestroyRace` in
   `test/acquisition_controller_stress_test.cpp` (20 required stress cases).
5. Removing `"33 "` from the `"33 design cases"` comment in `CMakeLists.txt`
   only.

Out of scope:

1. Any step 7 feature: worker tick behavior, silence threshold, `kOutage`,
   `kConnectionUnknown`, `kStalled`, `kFaulted` retry, reconnect, wedge polling
   or confirmation stops, no-user stream stops, or nonzero `linger`.
2. Any item in section 14, "Deferred scope".
3. Any change to a file outside the 12 writable files. All files under
   `test/fakes/`, `test/installed_consumer/`, `control_block.*`,
   `profile_readback.*`, `stream_formats.hpp`, `controller_test_access.hpp`,
   `controller_start_sequence_test.cpp`, `controller_recovery_test.cpp`, and
   `package.xml` are read-only.
4. Any change to `CMakeLists.txt` other than removing `"33 "` from the
   `"33 design cases"` comment.
5. Any change to an existing step 5 public signature, error code, or design
   value.

## Step 5 concurrency invariants to keep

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
3. The runner copied each listed file into the output root. Edit those copies.
   Do not delete them.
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
5. Keep the file header banner of each existing file.
6. Do not use `NOLINT`, a pragma that turns off a warning, `DISABLED_`, or
   `GTEST_SKIP`.

{shared_writing}

{shared_finishing}
