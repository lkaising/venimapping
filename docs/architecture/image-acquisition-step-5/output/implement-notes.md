# Step 5 implement notes

These notes cover design step 5, "Controller core and fakes". Paths are relative to `src/venimapping_camera/` unless a line says otherwise.

## Files

1. `include/venimapping_camera/acquisition_controller.hpp` holds `AcquisitionProfile`, `ControllerOptions`, `FeedOptions` with `deadline`, `StreamState` with all 8 values, `ControllerStatus`, `Feed`, and `AcquisitionController`. The header has no `get_image` and no `GetImageOptions`. It forward-declares `detail::LeaseLink` and `detail::ControllerTestAccess`.
2. `src/acquisition_controller.cpp` holds the private `AcquisitionController::Impl`. Impl has the lifecycle value, the join owner, the stop wait, and the `start` table. It also has the worker loop, the check points, the lease set, the start sequence, and the failure recovery. The file also defines `Feed` and `ControllerTestAccess::set_before_init_wait`.
3. `src/acquisition_support/lease_link.hpp` holds `LeaseKind`, `RequestOutcome`, `RequestState`, `RequestQueue`, and `LeaseLink`. All methods are inline.
4. `src/acquisition_support/controller_test_access.hpp` declares `detail::ControllerTestAccess::set_before_init_wait`.
5. `src/acquisition_support/profile_readback.hpp` and `.cpp` hold the 8 readback calls, the comparison with the 0.001 float tolerance, and the corrective writes in the 5 groups of section 8. A check callback runs before each gateway call. The files also hold the error and difference texts.
6. `src/acquisition_support/stream_formats.hpp` holds `Mono8` with 8 bits and `Mono12` with 12 bits.
7. `test/fakes/fake_camera_gateway.hpp` and `.cpp` hold `FakeCameraGateway` with all 30 methods. It has a feature map, one `TriggerMode` per `TriggerSelector`, 4 stream states, the module check, and locks during a stream. It also has `script`, `delay`, `on_stream_start`, and a call log with the thread of each entry.
8. `test/fakes/fake_frame_source.hpp` and `.cpp` hold `FakeFrameSource` over a real `FrameFanout`. A subscription decorator counts, holds, and records each `take` and `try_take`. `on_open_admission` and an event sink are also in the fake.
9. `test/acquisition_controller_test.cpp` holds the 33 step 5 cases, `WorkerExitMark`, and test helpers. One case uses the start test hook.
10. `test/installed_consumer/CMakeLists.txt` and `main.cpp` make a separate CMake project. It finds the installed package and links `venimapping_camera::venimapping_camera_acquisition`. `main.cpp` calls `AcquisitionController::create` with a stub gateway and a stub source.
11. `CMakeLists.txt` gets one new labeled block, `# --- venimapping_camera_acquisition ---`. The block adds the library, the configure-time check, its own install and export call, and `test_acquisition_controller`. The diff only adds lines.

## Choices where the design is open

1. A release posts no link name. `Feed::close()` sets `released` in the link, and the queue gets one "release pending" flag. The worker then removes each link whose flag is set. Reason: `Feed::close()` is `noexcept`, and this path needs no allocation. One lease still cannot remove another lease.
2. The worker handles the release of a `Feed` that it destroys in its next loop, as section 8 says. So a caller can get its error before `status().leases` reaches 0. Each test that checks the lease count after a failure waits for it, with a limit.
3. An error result also gets the delivery check. If the deadline passed, the request becomes `kAbandoned`, and the caller returns `kDeadlinePassed`.
4. The worker decides `kRequestBusy` after the first check point and before `subscribe`. A link that is released but not yet removed does not count as busy.
5. Shutdown step 1 closes the queue at once. No request can arrive after the stop request, because `feed_open` reads the lifecycle value first. Step 5 then has no work. After step 2 the worker clears the lease set, so `status().leases` is 0 after a shutdown.
6. After a failed `WorkerInit`, the worker closes the queue in one locked section. It then completes the returned requests outside the queue lock. No post can succeed after the close, so the result is the same.
7. The lifecycle value `kStopping` carries the shutdown flag of section 8. The stop request flag is in the request queue.
8. The join owner clears the recorded worker id when it sets `kStopped`. Reason: after the join no thread is the worker, and a new thread can get the old id.
9. `create` returns `kInvalidArgument` for each of these options. An allowed format off the driver gate gives `kFormatNotStreamable` instead.
   1. An empty `allowed_formats`.
   2. A `pixel_format` that is not in `allowed_formats`. Each start would then fail with `kFormatNotStreamable`.
   3. A `width` or `height` of 0 or less.
   4. An empty `trigger_mode`.
   5. A `frame_rate_hz` or `exposure_time_us` that is not a positive finite number.
10. `create` returns `kInvalidArgument` for a `linger` other than 0. Reason: the linger timer is step 7 work. A controller that accepts 500 ms and stops at once would mislead the caller.
11. `start` returns `kInvalidArgument` for an empty `WorkerInit` and makes no thread.
12. `status().last_error` also gets the error of a request that fails in the readback or at start sequence steps 4 to 6. A write error recorded earlier in the same sequence stays, because it is the first error of that operation.
13. A stream call that fails with driver -3 skips the reconciliation stop, as section 8 says. Step 5 has no outage rules, so the state becomes `kIdle`, or `kFaulted` with another lease. The stop stays unconfirmed.
14. "`kFaulted` with a lease" counts only leases other than the one of the request that ran the sequence. That lease goes away right after the failure.
15. In the `TriggerMode` write group, the worker skips the mode write if the selector write fails. Reason: the mode write would then target an unknown selector. The second readback reports the difference.
16. The last release in `kWedged` makes no `close_admission` call. Admission is already closed in that state.
17. The fake gateway log holds source events too. `FakeFrameSource::set_event_sink` sends strings such as `source open_admission 8` to `FakeCameraGateway::note`. Reason: several cases check the order of `close_admission`, `open_admission`, and gateway calls in one log.
18. `ScriptedResult` has an `apply` flag. `fail` changes nothing, `fail_applied` returns an error but applies the value, and `ignore` returns success and changes nothing. A script or a delay can name one feature, for example `ExposureTime`.
19. A scripted error on `stream_start` or `stream_stop` does not move the fake to `kStarting` or `kStopping`. A test scripts each reconciliation result itself. Reason: `StartFailReconciled` needs a stop that succeeds after a failed start.
20. The fake starts with the selector on `AcquisitionStart`, with `TriggerMode` `On` there and `Off` under `FrameStart`. A read without the selector write therefore reads the wrong entry.
21. The fake also refuses an `AcquisitionFrameRate` write while the enable is false, as on the camera. A locked write returns driver -6. A method that the controller never calls returns driver -1.
22. `FakeFrameSource` starts with 0 matched publishers. The test rig sets 1.
23. Each repeated case runs its loop in every build, not only under ThreadSanitizer. The design does not say how a case repeats. Each run uses a new fake pair and a new controller.
24. `StartShutdownOverlap` and `InitFailureWithShutdown` wait until `WorkerInit` starts before threads B and C call `shutdown()`. `StartShutdownOverlap` then sleeps 10 ms. Reason: a `shutdown()` before `start` reaches `kStarting` gives `kStopped` with no worker, which the case does not test.
25. A controller call that does not return by its limit makes the case report a failure and call `std::abort()`. Reason: section 11 says that the stuck thread cannot be joined.
26. Injected frames are 8 x 4 pixels. The controller does not read the layout, and small frames keep the 1000-run case fast.
27. The configure-time check is a CMake function in the step 5 block. `cmake_language(DEFER CALL ...)` runs it at the end of the configure step, so a later block that links `rclcpp` also fails. It reads `LINK_LIBRARIES` and stops with `FATAL_ERROR` on a match of `rclcpp`.
28. `test_acquisition_controller` has a ctest `TIMEOUT` of 300 s. The time estimates are rough.
   1. A normal run takes about 17 s. `FeedOpenDeadline` takes 6 s, and the 4 repeated lifecycle cases take about 7 s.
   2. `MatchTimeout` and `DestroyWithPendingRequest` take about 1 s each.
   3. Under ThreadSanitizer, a run takes about 25 to 60 s. Most of the time is sleeps. The 1000-run case is the main CPU cost.
29. Each test wait has a limit. The default is 2000 ms. A take hold and a clock hold use `TestClock::kWaitLimit`, 5 s.

## Places where the design is unclear or conflicts with the code

1. Section 11, "Fakes", item 2 locks `PixelFormat`, `Width`, `Height`, and `TriggerMode` during a stream. Sections 4 and 8 name only `PixelFormat`, `Width`, and `TriggerMode`. The fake follows section 11.
2. Several cases check `close_admission` in "the log". The design gives `calls()` only on the gateway fake, and `close_admission` is a `FrameSource` call. I added the event sink of choice 17.
3. The design sketch of `Feed` has no constructor that the controller can call. I added a private `Feed` constructor, `friend class AcquisitionController`, and a private static `AcquisitionController::make_feed`. The public signatures are those of the design.
4. Section 14 defers "Linger above 0" until Logan answers L6. Step 7 adds linger and the `Linger` case with 500 ms. Step 5 rejects a linger other than 0 (choice 10). Step 7 must remove that check.
5. Section 8 sends a first error of -3 to the outage rules, which step 7 adds. Step 5 uses the temporary rule of choice 13.
6. Section 8 says that the worker handles a release "in its next loop". Section 11 checks "lease count 0" after several failures. The tests wait for the count with a limit (choice 2).
7. Section 11 asks for 20 runs "under ThreadSanitizer". The runner builds the suite once per sanitizer and 6 times in the normal build. The loops run in each build (choice 23).
8. Section 8 lists two program errors for destruction. The destructor asserts only the first, destruction on the worker thread, as the design says. No check catches destruction while another thread runs `start`.
9. `ShutdownFromInit` expects `start` to return within 100 ms. A new controller has no confirmed stop, so its shutdown steps call `stream_stop`. The fake answers at once, so the limit holds.
10. Step 5 reaches only `kIdle`, `kStreaming`, `kWedged`, and `kShutDown`. `kFaulted` needs a second lease, which comes with step 6. The header declares all 8 values now, because later steps add no existing signature.
11. The existing `types/acquisition_error.hpp` uses `NOLINT`. The step 5 files use none.

## Code that may not compile

I could not compile or run anything. These parts carry the most risk.

1. The deferred CMake check. I expect the trace to report each command of the function body with its own line in the step 5 block. If the runner does not see the read, an extra direct call of the function in the block fixes it.
2. `profile_readback.cpp`, `checked_call`. It uses `if constexpr` on `std::invoke_result_t<Call&>::value_type`, which is `void` for the selector write. The discarded branch must not instantiate.
3. `acquisition_controller.cpp`, the nested `Impl` calls the private static `make_feed`. A nested class has the access of its enclosing class, so this is standard C++.
4. `stream_formats.hpp` uses designated initializers inside the braces of a `std::array`.
5. `test/acquisition_controller_test.cpp` uses `std::atomic<bool>::wait` and `notify_all`. GCC 13 supports them, but I did not check them under ThreadSanitizer.
6. `test/installed_consumer/CMakeLists.txt` enables only `CXX`. The package itself configures `rclcpp` and `sensor_msgs` with only `CXX`, so the exported dependencies should resolve.
7. The acquisition target links no `Threads::Threads`, because the CMake rule allows only the two API targets. glibc 2.34 and later puts the thread functions in libc, so the consumer link should have no undefined symbol.

## Open questions for the reviewers

1. Is it correct to reject `linger` other than 0 in step 5, or should `create` accept it and ignore it until step 7?
2. Should `status().last_error` hold the error of a request failure, or only the errors of recoveries and stream calls?
3. Is the temporary -3 rule of choice 13 acceptable until step 7?
4. Is the release flag of choice 1 an acceptable form of "posts one release that names the link"?
5. The repeat loops add about 7 s to each normal run. Should a later step make them run only under a sanitizer?
6. Should `feed_open` reject a deadline of 0 or less with `kInvalidArgument`? Now such a request returns `kDeadlinePassed`.
7. The fake locks `Height` during a stream (unclear item 1). Should the design text agree in sections 4, 8, and 11?
