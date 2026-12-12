# Round 2 reduction audit of the controller tests

This round audits the 6 Pass B files for reduction (checklist items 1, 3, and 6). It also verifies all 110 applied round 1 fixes. All 110 earlier fixes kept test strength, frozen constants, and synchronization intact.

At checkpoint `d052591e96685c168379c0c0c17d2784087158cd`, the 6 files have 3,162 code lines, 78 comment lines, 980 comment words, and cognitive complexity 174. The 8 reference files have 19 comment lines in 958 code lines (density 0.020). This audit proposes 27 findings with an expected net change of -68 code lines, -2 comment lines, and -2 cognitive complexity. No finding adds net lines, alters any of the 41 frozen constants, weakens an assertion, or changes case names or timing bounds.

## src/venimapping_camera/test/controller_test_support.hpp

### Coverage

| Line | Helper or case | Findings |
|---:|---|---|
| 36 | `PendingResult` | r2-1 |
| 47 | `phase1_options` | no finding |
| 49 | `options_with_linger` | no finding |
| 51 | `bound_init` | no finding |
| 53 | `start_recording_thread` | r2-2 |
| 58 | `describe` | no finding |
| 71 | `is_code (Expected)` | no finding |
| 77 | `is_code (PendingResult)` | no finding |
| 83 | `is_driver` | no finding |
| 89 | `is_error` | no finding |
| 93 | `find_entry` | no finding |
| 97 | `nth_entry` | no finding |
| 101 | `count_entry` | no finding |
| 103 | `entries_between` | r2-3 |
| 108 | `readback_calls` | no finding |
| 110 | `joined` | no finding |
| 112 | `expect_about` | no finding |
| 115 | `wait_for` | no finding |
| 129 | `Gate::open` | no finding |
| 130 | `Gate::wait_for` | no finding |
| 131 | `Gate::pass` | no finding |
| 144 | `hold_stream_stop` | no finding |
| 149 | `LimitedThread::LimitedThread` | no finding |
| 151 | `LimitedThread (deleted copy and move operations)` | no finding |
| 156 | `LimitedThread::~LimitedThread` | no finding |
| 158 | `LimitedThread::join_within` | no finding |
| 168 | `WorkerExitMark` | r2-4 |
| 175 | `Rig::Rig` | no finding |
| 178 | `Rig::start` | no finding |
| 179 | `Rig::open` | r2-5 |
| 182 | `Rig::get_image` | r2-5 |
| 186 | `Rig::status` | no finding |
| 187 | `Rig::gateway_calls` | no finding |
| 198 | `ImageCaller::ImageCaller` | no finding |
| 200 | `ImageCaller::join_within` | no finding |
| 204 | `ImageCaller::result` | no finding |
| 205 | `ImageCaller::elapsed` | no finding |
| 215 | `feed_frames` | no finding |
| 217 | `shutdown_within_limit` | no finding |
| 219 | `expect_start_refused` | no finding |
| 221 | `wait_for_state` | no finding |
| 225 | `wait_for_leases` | no finding |
| 227 | `Controller (fixture)` | no finding |

### Findings

#### r2-1 · `PendingResult`

Line 36 · naming · Code lines 0 · Comment lines 0

`PendingResult` names its template parameter `T`. The other templates in this header (`describe`, `is_code`, and `is_driver`) use `Value`.

1. Rename template parameter `T` to `Value` in `PendingResult`.
2. Keep the alias across two lines as `template <typename Value>` and `using PendingResult = std::optional<Expected<Value>>;`.

Template parameter names do not change the alias type, overload deduction, assertions, or runtime behavior.

#### r2-2 · `start_recording_thread`

Line 53 · reduction · Code lines -4 · Comment lines 0

`start_recording_thread` takes controller and gateway references separately. Both callers pass members of one `Rig`, and the three-parameter signatures wrap onto three lines in both support files.

1. Move the declaration of `start_recording_thread` below `struct Rig` in `controller_test_support.hpp`.
2. Change the declaration to `[[nodiscard]] Expected<void> start_recording_thread(Rig& rig, std::thread::id& worker);` (87 columns).
3. Change the definition in `controller_test_support.cpp` to `Expected<void> start_recording_thread(Rig& rig, std::thread::id& worker)` (72 columns).
4. Call `rig.gateway.bind_to_current_thread()` before setting `worker` inside `rig.controller->start(...)`.
5. Pass `(rig_, worker_thread)` in `FeedOpenDeadline` and `Shutdown`.

Both callers still bind the fake gateway on the worker thread before storing `worker_thread`. `bound_init`, all assertions, and Q16 timing stay unchanged.

#### r2-3 · `entries_between`

Line 103 · reduction · Code lines -4 · Comment lines 0

After round 1 added `CallLog`, the declaration and definition of `entries_between` still wrap across three lines each. Both signatures fit on one line within 100 columns.

1. Place the declaration in `controller_test_support.hpp` on one line at 95 columns: `[[nodiscard]] CallLog entries_between(const CallLog& log, std::size_t first, std::size_t last);`.
2. Place the definition header in `controller_test_support.cpp` on one line at 80 columns: `CallLog entries_between(const CallLog& log, std::size_t first, std::size_t last)`.

Only line breaks change in the signatures. The slice bounds, return value, assertions, and runtime behavior stay identical.

#### r2-4 · `WorkerExitMark`

Line 168 · reduction · Code lines -6 · Comment lines 0

`WorkerExitMark` wraps one static function in a stateless class and has callers only in `controller_lifecycle_test.cpp`. It also forces an anonymous namespace in `controller_test_support.cpp` solely for `ExitGuard`.

1. Remove `class WorkerExitMark final` and its comment from `controller_test_support.hpp`.
2. Remove `ExitGuard`, its anonymous namespace, and `WorkerExitMark::arm` from `controller_test_support.cpp`.
3. Move `ExitGuard` and a free function `void arm_worker_exit_mark(std::atomic<bool>* exited, std::chrono::milliseconds delay)` into the anonymous namespace of `controller_lifecycle_test.cpp` above `run_start_shutdown_overlap`.
4. Keep the moved comment `// Arm inside WorkerInit. The delayed thread_local store finishes before a worker join returns.` above `arm_worker_exit_mark`.
5. Replace the four `WorkerExitMark::arm(&exited, ...)` calls in `controller_lifecycle_test.cpp` with `arm_worker_exit_mark(&exited, ...)`.
6. Keep `std::atomic<bool> exited{false};` declared before `Rig rig;` in all four helpers.

The thread-local `ExitGuard` still sleeps for `delay` and stores `true` to `exited` on worker thread exit. Every `exited` flag still outlives `Rig`, all lifecycle runs and assertions stay intact, and no other test file references `WorkerExitMark`.

Model: `gateway_error` in `src/venimapping_camera/src/gateway_support/gateway_errors.hpp`.

#### r2-5 · `Rig::open`

Line 179 · reduction · Code lines -1 · Comment lines 0

`Rig::open` and `Rig::get_image` repeat their option struct types in their default arguments. That forces the `Rig::get_image` signature onto two lines.

1. Change `const FeedOptions& options = FeedOptions{}` to `const FeedOptions& options = {}` in `Rig::open`.
2. Change `const GetImageOptions& options = GetImageOptions{}` to `const GetImageOptions& options = {}` in `Rig::get_image`.
3. Put the `Rig::get_image` signature on one line (91 columns).

Both `FeedOptions` and `GetImageOptions` are aggregates with default member initializers. Value initialization `{}` constructs the exact same defaults (`5000 ms` and `2000 ms`), and all callers including `controller_start_sequence_test.cpp` compile unchanged.

## src/venimapping_camera/test/controller_test_support.cpp

### Coverage

| Line | Helper or case | Findings |
|---:|---|---|
| 17 | `ExitGuard` | r2-4 |
| 39 | `phase1_options` | no finding |
| 55 | `options_with_linger` | no finding |
| 62 | `bound_init` | no finding |
| 70 | `start_recording_thread` | r2-2 |
| 81 | `is_error` | no finding |
| 86 | `find_entry` | r2-6 |
| 98 | `nth_entry` | no finding |
| 112 | `count_entry` | no finding |
| 117 | `entries_between` | r2-3 |
| 128 | `readback_calls` | no finding |
| 142 | `joined` | no finding |
| 151 | `expect_about` | r2-7 |
| 159 | `Gate::open` | no finding |
| 168 | `Gate::wait_for` | no finding |
| 174 | `hold_stream_stop` | no finding |
| 182 | `LimitedThread::LimitedThread` | no finding |
| 190 | `LimitedThread::~LimitedThread` | no finding |
| 199 | `LimitedThread::join_within` | no finding |
| 208 | `WorkerExitMark::arm` | r2-4 |
| 215 | `Rig::Rig (options)` | no finding |
| 227 | `Rig::Rig (frame_rate_hz)` | no finding |
| 232 | `Rig::start` | no finding |
| 242 | `Rig::gateway_calls` | no finding |
| 249 | `ImageCaller::ImageCaller` | no finding |
| 259 | `feed_frames` | no finding |
| 268 | `shutdown_within_limit` | no finding |
| 274 | `expect_start_refused` | no finding |
| 285 | `wait_for_state` | no finding |
| 290 | `wait_for_leases` | no finding |

### Findings

#### r2-6 · `find_entry`

Line 86 · reduction · Code lines -2 · Comment lines 0

`find_entry` writes a manual indexed loop with a nested `if` instead of using `std::ranges::find` from `<algorithm>`. Its signature also wraps across three lines even though it fits in 99 columns.

1. Place the `find_entry` signature in `controller_test_support.cpp` on one line (99 columns): `std::optional<std::size_t> find_entry(const CallLog& log, std::string_view entry, std::size_t from)`.
2. Compute `const auto start = log.begin() + static_cast<std::ptrdiff_t>(std::min(from, log.size()));`.
3. Search with `const auto found = std::ranges::find(start, log.end(), entry);`.
4. Return `std::nullopt` if `found == log.end()`.
5. Return `static_cast<std::size_t>(found - log.begin())`.

`std::min(from, log.size())` clamps out-of-range offsets to `log.end()`, returning `std::nullopt`. Matching indices return the exact same `std::size_t` offset, `<algorithm>` is already included, and cognitive complexity drops from 3 to 1.

#### r2-7 · `expect_about`

Line 153 · reduction · Code lines -2 · Comment lines 0

After round 1 removed `duration_cast` in `expect_about`, both `EXPECT_GE` and `EXPECT_LE` still wrap their failure messages onto a second line. Each assertion fits on one line at 94 columns.

1. Join `EXPECT_GE(elapsed, expected - kTolerance)` with `<< "expected about " << expected.count() << " ms";` on one line (94 columns).
2. Join `EXPECT_LE(elapsed, expected + kTolerance)` with `<< "expected about " << expected.count() << " ms";` on one line (94 columns).

Both inclusive duration comparisons, `kTolerance`, and both failure diagnostics stay identical. No timing or assertion count changes.

## src/venimapping_camera/test/controller_leases_deadlines_test.cpp

### Coverage

| Line | Helper or case | Findings |
|---:|---|---|
| 21 | `expect_deadline` | r2-8 |
| 30 | `Controller.Busy` | no finding |
| 64 | `Controller.FeedOpenDeadline` | r2-2, r2-9 |
| 112 | `Controller.ExpiredDuringReadback` | r2-9 |
| 136 | `Controller.ExpiredBeforeStart` | r2-9, r2-10, r2-11 |
| 168 | `expect_stop_after_start` | no finding |
| 178 | `Controller.LeaseCount` | no finding |
| 208 | `Controller.WarmFreshness` | no finding |
| 237 | `Controller.InFlightFrameSkipped` | no finding |
| 269 | `Controller.FrameAfterDeadlineRejected` | r2-12 |
| 297 | `Controller.DeadlinePassed` | r2-13 |
| 318 | `Controller.ExpiredInQueue` | r2-9 |
| 347 | `Controller.ExpiredDuringMatch` | r2-9, r2-14 |
| 392 | `Controller.StopOutsideDeadline` | no finding |

### Findings

#### r2-8 · `expect_deadline`

Line 21 · naming · Code lines 0 · Comment lines 0

`expect_deadline` names its template parameter `T`. The shared support templates use `Value`.

1. Rename template parameter `T` to `Value` in `expect_deadline` (`template <typename Value>` and `const Expected<Value>& result`).

Renaming a template parameter changes no deduced type, assertion, or runtime behavior.

#### r2-9 · `Controller.FeedOpenDeadline`

Line 81 · reduction · Code lines -5 · Comment lines 0

Five deadline cases (`FeedOpenDeadline`, `ExpiredDuringReadback`, `ExpiredBeforeStart`, `ExpiredInQueue`, and `ExpiredDuringMatch`) bind `SteadyClock::now() - began` to a single-use `elapsed` variable passed only to `expect_deadline` on the next line.

1. Remove `const auto elapsed = SteadyClock::now() - began;` in `FeedOpenDeadline`, `ExpiredDuringReadback`, `ExpiredBeforeStart`, `ExpiredInQueue`, and `ExpiredDuringMatch`.
2. Pass `SteadyClock::now() - began` directly as the second argument to `expect_deadline` in all five cases.
3. Keep `began`, the result local (`feed` or `image`), and all other checks unchanged.

The timed call finishes before `expect_deadline` is called, and `SteadyClock::now() - began` evaluates before entering `expect_deadline`. The measured instant, result lifetime, assertions, and Q16 runtime stay identical.

#### r2-10 · `Controller.ExpiredBeforeStart`

Line 153 · comments · Code lines 0 · Comment lines -1

The comment `// The next feed orders its log after the expired request.` duplicates `ExpiredDuringReadback`, and `next_subscribe` with `entries_between` already shows the log boundary here.

1. Delete the comment line `// The next feed orders its log after the expired request.` above `rig_.source.on_open_admission({});` in `Controller.ExpiredBeforeStart`.
2. Keep the comment in `Controller.ExpiredDuringReadback`.

Comments have no runtime effect. The `next` feed open, `next_subscribe` lookup, and `entries_between` assertion stay intact.

#### r2-11 · `Controller.ExpiredBeforeStart`

Line 162 · reduction · Code lines -1 · Comment lines 0

The `entries_between` expectation wraps a single-element `CallLog` initializer in redundant outer parentheses and breaks onto two lines even though it fits in 98 columns.

1. Remove the outer parentheses around `CallLog{"source close_admission"}`.
2. Place the assertion on one line as `EXPECT_EQ(entries_between(log, *admission, *next_subscribe), CallLog{"source close_admission"});` (98 columns).

The single-element braced initializer contains no comma, so the `EXPECT_EQ` macro parses two arguments cleanly. The expected log and assertion count stay identical.

#### r2-12 · `Controller.FrameAfterDeadlineRejected`

Line 271 · reduction · Code lines -1 · Comment lines 0

Local constant `kDeadline{300}` has only one use in `GetImageOptions{.deadline = kDeadline}`, where the designated member name already identifies the deadline.

1. Remove `constexpr std::chrono::milliseconds kDeadline{300};` in `Controller.FrameAfterDeadlineRejected`.
2. Pass `GetImageOptions{.deadline = 300ms}` to `ImageCaller`.
3. Keep the file-scope frozen constant `kFrameAfterDeadlineInject` untouched.

The caller still receives a 300 ms deadline, `held_at + kFrameAfterDeadlineInject` stays 350 ms, and all assertions and synchronization holds stay identical.

#### r2-13 · `Controller.DeadlinePassed`

Line 308 · reduction · Code lines -2 · Comment lines 0

`Controller.DeadlinePassed` duplicates the `kDeadlinePassed` check and `expect_about` call that `expect_deadline` already performs for the other five deadline cases in this file.

1. After `ASSERT_TRUE(image.result().has_value());`, replace the three lines of `EXPECT_TRUE(is_code(*image.result(), ...))` and `expect_about(image.elapsed(), ...)` with `expect_deadline(*image.result(), image.elapsed(), GetImageOptions{}.deadline);`.
2. Keep `static_assert(GetImageOptions{}.deadline == std::chrono::milliseconds{2000});` and all cleanup checks unchanged.

`expect_deadline` runs the exact same `EXPECT_TRUE(is_code(..., kDeadlinePassed)) << describe(...)` and `expect_about(elapsed, deadline)` checks. Effective Q8 assertions, `static_assert`, and timing bounds stay unchanged.

#### r2-14 · `Controller.ExpiredDuringMatch`

Line 350 · reduction · Code lines -1 · Comment lines 0

Local constant `kPoll` appears once in the event sink and forces an extra lambda capture. The same test writes other log entries inline below.

1. Remove `constexpr std::string_view kPoll = "source matched_publishers";` in `Controller.ExpiredDuringMatch`.
2. Drop `kPoll` from the event sink capture list so it reads `[this, polls]`.
3. Compare `if (event == "source matched_publishers")` directly.
4. Keep `kExpiredMatchLastPoll` and `kExpiredMatchQuietTime` untouched.

The callback still counts and timestamps every `source matched_publishers` event on the worker thread and forwards every event to `rig_.gateway.note`. Assertions and timing stay identical.

## src/venimapping_camera/test/controller_recovery_test.cpp

### Coverage

| Line | Helper or case | Findings |
|---:|---|---|
| 24 | `expect_start_fail_reconciled` | no finding |
| 61 | `Controller.StartFailReconciled` | no finding |
| 66 | `Controller.FirstErrorMinus15` | no finding |
| 71 | `script_start_wedge` | no finding |
| 78 | `Controller.WedgeOnStartTimeout` | no finding |
| 109 | `Controller.WedgeOnStopFailure` | no finding |
| 130 | `kOpenAdmission` | no finding |
| 132 | `last_entry_before` | no finding |
| 145 | `CloseAtExit` | no finding |
| 158 | `enter_wedge` | no finding |
| 167 | `Controller.StartFailClearsQueue` | no finding |
| 193 | `Controller.ConsumerDuringFailingStart` | no finding |
| 268 | `inject_unclaimed_frames` | no finding |
| 275 | `Controller.NoUserStopFails` | no finding |
| 295 | `Controller.WedgeCleared` | no finding |
| 316 | `Controller.WedgePollErrorKeepsWedge` | r2-15 |
| 359 | `Controller.WedgeConfirmMinus3` | r2-16 |
| 387 | `expect_silence_to` | no finding |
| 407 | `Controller.SilenceToOutage` | no finding |
| 412 | `Controller.ConnectionUnknown` | no finding |
| 418 | `Controller.RequestDuringOutage` | no finding |
| 473 | `Controller.ReconnectNewEpoch` | no finding |
| 511 | `Controller.ReconnectProfileChanged` | no finding |
| 535 | `expect_reconnect_fallback` | no finding |
| 578 | `Controller.ReconnectNoRestart` | r2-17 |
| 587 | `Controller.Stall` | no finding |
| 616 | `Controller.FaultedRetry` | no finding |
| 644 | `Controller.NoUserStreamStopped` | no finding |
| 657 | `Controller.Linger` | r2-18 |

### Findings

#### r2-15 · `Controller.WedgePollErrorKeepsWedge`

Line 326 · reduction · Code lines -1 · Comment lines 0

`stopped_at` converts `SteadyClock::time_point` to and from raw `SteadyClock::rep` ticks. `std::atomic<SteadyClock::time_point>` stores the time point directly and lets the callback fit on one line.

1. Replace `const auto stopped_at = std::make_shared<std::atomic<SteadyClock::rep>>(0);` with `const auto stopped_at = std::make_shared<std::atomic<SteadyClock::time_point>>();`.
2. Write `rig_.gateway.on_stream_stop([stopped_at] { stopped_at->store(SteadyClock::now()); });` on one line (87 columns).
3. Read `const auto stop_time = stopped_at->load();`.

`SteadyClock::time_point` is trivially copyable and value-initialized by `std::atomic` in C++23. The atomic store and load transfer the exact same timestamp with identical synchronization and timing assertions.

#### r2-16 · `Controller.WedgeConfirmMinus3`

Line 379 · reduction · Code lines -1 · Comment lines 0

`status` stays non-const solely for a second assignment whose only read is `status.last_reconciliation.has_value()`, unlike `WedgeCleared` and `ConsumerDuringFailingStart`.

1. Make the first snapshot `const ControllerStatus status = rig_.status();`.
2. Remove the reassignment `status = rig_.status();`.
3. Write `EXPECT_FALSE(rig_.status().last_reconciliation.has_value());` directly.

The final assertion still reads a fresh `ControllerStatus` snapshot after `wait_for_state(rig_, StreamState::kIdle)` and checks that `last_reconciliation` is empty. Assertion count and timing stay unchanged.

#### r2-17 · `Controller.ReconnectNoRestart`

Line 582 · reduction · Code lines -1 · Comment lines 0

Local constant `kTenHz = 10.0` has only one use in `Rig slow{kTenHz}` and restates its numeric literal without adding meaning.

1. Delete `constexpr double kTenHz = 10.0;` in `Controller.ReconnectNoRestart`.
2. Construct `Rig slow{10.0};` directly.

`Rig{10.0}` constructs the exact same 10 Hz profile and fake `AcquisitionFrameRate`. Both the 250 ms and 500 ms fallback checks stay identical.

#### r2-18 · `Controller.Linger`

Line 659 · reduction · Code lines -2 · Comment lines 0

Local constant `kFramePeriod{10}` is used only once in `feed_frames` and forces an extra lambda capture that wraps `LimitedThread camera` onto two lines.

1. Remove `constexpr std::chrono::milliseconds kFramePeriod{10};` in `Controller.Linger`.
2. Pass `10ms` directly on one line as `LimitedThread camera{[&rig, &feeding] { feed_frames(rig, feeding, 10ms); }};` (78 columns).
3. Keep frozen constants `kLingerDuration` and `kLingerImageDelay` untouched.

`feed_frames` still injects frames every 10 ms on the same `LimitedThread` with the same `feeding` stop flag and `kWaitLimit` join bound. All linger checks and timing stay identical.

## src/venimapping_camera/test/controller_lifecycle_test.cpp

### Coverage

| Line | Helper or case | Findings |
|---:|---|---|
| 18 | `kSanitizedBuild` | no finding |
| 29 | `wait_for_queued_requests` | no finding |
| 36 | `wait_for_shut_down` | no finding |
| 43 | `Controller.QueuedBeforeStart` | no finding |
| 65 | `Controller.InitFailure` | no finding |
| 85 | `Controller.ShutdownFromInit` | no finding |
| 105 | `Controller.ShutdownBeforeStart` | no finding |
| 142 | `run_start_shutdown_overlap` | r2-4 |
| 187 | `Controller.StartShutdownOverlap` | no finding |
| 195 | `run_init_failure_with_shutdown` | r2-4 |
| 247 | `Controller.InitFailureWithShutdown` | no finding |
| 255 | `run_shutdown_from_init_with_waiter` | r2-4 |
| 292 | `Controller.ShutdownFromInitWithWaiter` | no finding |
| 300 | `run_shutdown_joined_before_start_reads` | r2-4, r2-19 |
| 348 | `Controller.ShutdownJoinedBeforeStartReads` | no finding |
| 356 | `Controller.Shutdown` | r2-2 |
| 386 | `Controller.ShutdownWakesGetImage` | no finding |
| 406 | `Controller.DestroyWithPendingRequest` | no finding |
| 438 | `Controller.FeedOutlivesController` | no finding |
| 452 | `run_feed_destroy_during_shutdown` | no finding |
| 476 | `Controller.FeedDestroyDuringShutdown` | no finding |
| 484 | `Controller.FeedMoveAssignIntoLive` | no finding |
| 509 | `Controller.FeedCloseThenDestroy` | no finding |

### Findings

#### r2-19 · `run_shutdown_joined_before_start_reads`

Line 344 · reduction · Code lines 0 · Comment lines 0

The post-shutdown check writes `controller.feed_open(FeedOptions{})` even though `rig.open()` already provides that exact call and the preceding line uses `rig`.

1. Replace `controller.feed_open(FeedOptions{})` with `rig.open()` in `EXPECT_TRUE(is_code(rig.open(), AcquisitionCode::kFeedClosed));` inside `run_shutdown_joined_before_start_reads`.

`rig.open()` forwards directly to `rig.controller->feed_open(FeedOptions{})`, and `rig.controller` is live until function exit. Every assertion, gate, and run count stays identical.

## src/venimapping_camera/test/acquisition_controller_stress_test.cpp

### Coverage

| Line | Helper or case | Findings |
|---:|---|---|
| 26 | `spin` | no finding |
| 34 | `move_assign` | no finding |
| 40 | `spin_until` | no finding |
| 54 | `run_take_close_concurrent` | no finding |
| 114 | `ControllerStress.TakeCloseConcurrent` | no finding |
| 122 | `SweepPoint` | no finding |
| 128 | `expect_stopped_after_shutdown` | no finding |
| 137 | `run_shutdown_at` | no finding |
| 155 | `run_shutdown_at_last_release` | no finding |
| 172 | `ControllerStress.ShutdownSweep` | no finding |
| 203 | `BadOptions` | no finding |
| 209 | `ControllerStress.OptionValidation` | r2-20 |
| 266 | `ControllerStress.DuplicateAndEmptyStart` | no finding |
| 280 | `ControllerStress.EmptyFeedAndBadOptions` | no finding |
| 333 | `expect_not_found` | no finding |
| 339 | `run_minus3_at_stream_start` | no finding |
| 365 | `run_minus3_at_last_release` | no finding |
| 388 | `run_minus3_at_shutdown` | no finding |
| 405 | `ControllerStress.DriverNotFound` | no finding |
| 423 | `ControllerStress.CreatedConcurrentShutdown` | no finding |
| 439 | `ControllerStress.DestroyDuringPost` | no finding |
| 458 | `ControllerStress.CloseVsOpenRace` | no finding |
| 503 | `ControllerStress.RecoveryChecksShutdown` | no finding |
| 522 | `ControllerStress.TriggerSelectorDriverRefusalSkipsMode` | no finding |
| 541 | `ControllerStress.TriggerSelectorTimeoutContinues` | no finding |
| 564 | `ControllerStress.GetImageBusyMessage` | no finding |
| 583 | `ControllerStress.WedgeMessageNamesBothErrors` | no finding |
| 609 | `ControllerStress.ShutdownFalseWedgeStopsStream` | no finding |
| 630 | `ControllerStress.ShutdownDuringReconciliation` | no finding |
| 654 | `ControllerStress.ShutdownTrueWedgeKeepsLastError` | no finding |
| 677 | `ColdFailure` | no finding |
| 685 | `run_cold_start_failure` | no finding |
| 727 | `ControllerStress.ColdStartFailureMatrix` | no finding |
| 786 | `ChaosRound` | no finding |
| 804 | `FeedSlot` | no finding |
| 809 | `pick` | no finding |
| 815 | `leave_live_count` | no finding |
| 822 | `chaos_capacity` | no finding |
| 833 | `open_chaos_feed` | r2-21 |
| 856 | `chaos_get_image` | r2-21 |
| 874 | `take_chaos_feed` | no finding |
| 891 | `churn_feeds` | no finding |
| 938 | `inject_frames` | no finding |
| 946 | `inject_faults` | r2-22 |
| 1026 | `watch_status` | no finding |
| 1042 | `run_quiet_phase` | r2-23 |
| 1074 | `expect_chaos_results` | no finding |
| 1089 | `run_chaos_round` | r2-21 |
| 1136 | `ControllerStress.RandomizedChaos` | no finding |
| 1152 | `ImageRaceCall` | no finding |
| 1157 | `begin_shutdown` | no finding |
| 1165 | `expect_image_race_results` | r2-24 |
| 1183 | `run_get_image_shutdown_destroy` | no finding |
| 1254 | `ControllerStress.GetImageShutdownDestroyRace` | no finding |
| 1262 | `SilenceCase` | r2-25 |
| 1272 | `expect_silence_threshold` | no finding |
| 1301 | `ControllerStress.SilenceThresholdScaling` | no finding |
| 1331 | `release_for_linger` | no finding |
| 1346 | `tear_down` | no finding |
| 1360 | `run_linger_vs_request` | no finding |
| 1399 | `run_linger_vs_shutdown` | r2-26 |
| 1408 | `run_shutdown_in_outage` | r2-27 |
| 1427 | `run_shutdown_in_wedge` | no finding |
| 1457 | `StallPoint` | no finding |
| 1466 | `run_shutdown_in_stall` | no finding |
| 1487 | `ControllerStress.RecoveryLingerShutdownRace` | no finding |

### Findings

#### r2-20 · `ControllerStress.OptionValidation`

Line 233 · reduction · Code lines -3 · Comment lines 0

The `kNan` and `kInfinity` change lambdas capture `constexpr double` locals needlessly. That extra capture forces the `kInfinity` lambda to wrap across four lines.

1. Change `[kNan]` to `[]` and `[kInfinity]` to `[]` in `ControllerStress.OptionValidation`.
2. Put the `kInfinity` `.change` field on one line (99 columns): `.change = [](ControllerOptions& options) { options.profile.exposure_time_us = kInfinity; }},`.

Reading a local `constexpr double` by value does not ODR-use it in C++23, so captureless lambdas assign the exact same NaN and infinity values. All eleven validation cases and assertions stay unchanged.

#### r2-21 · `open_chaos_feed`

Line 838 · reduction · Code lines -2 · Comment lines 0

`open_chaos_feed` creates a single-use `FeedOptions options` local and calls `round.rig.controller->feed_open(options)` instead of `round.rig.open`. `chaos_get_image` and `run_chaos_round` also bypass `Rig::get_image`.

1. In `open_chaos_feed`, remove `const FeedOptions options{...};`.
2. Call `auto opened = round.rig.open({.capacity = chaos_capacity(pick(random, 0, 15)),` and `.deadline = std::chrono::milliseconds{pick(random, -1, 200)}});` across two lines (80 and 95 columns).
3. In `chaos_get_image`, call `round.rig.get_image(options)`.
4. In `run_chaos_round`, replace `round.rig.controller->get_image(GetImageOptions{})` with `round.rig.get_image()`.

Braced initialization evaluates `.capacity` strictly before `.deadline`, keeping the exact fixed-seed RNG draw order. `round.rig` stays alive across all chaos threads, and all assertions and churn counts remain unchanged.

#### r2-22 · `inject_faults`

Line 948 · reduction · Code lines -26 · Comment lines 0

Each of the 13 `ScriptedFault` rows wraps onto three lines because designated initializers with 11 repeated `.feature = {}` fields exceed 100 columns.

1. Reorder `ScriptedFault` fields to `GatewayMethod method;`, `ScriptedResult result;`, and `std::string feature;` with no initializer on `feature`.
2. Write each `faults` row as one aggregate line `{method, result, {}}` within 94 columns.
3. Use `"PixelFormat"` for rows 7 and 8 and keep all 13 rows in order.
4. Keep `entry.method`, `entry.feature`, and `entry.result` unchanged in the switch.

Every row initializes all three fields explicitly, avoiding both `-Wmissing-field-initializers` and `readability-redundant-member-init`. The fault array order, weights, RNG draws, and delays stay identical.

#### r2-23 · `run_quiet_phase`

Line 1050 · reduction · Code lines 0 · Comment lines 0

`run_quiet_phase` spells out the default `.capacity = 1` in `FeedOptions{.capacity = 1, .deadline = kWaitLimit}`, unlike the other `FeedOptions` deadline callers.

1. Simplify `rig.open(FeedOptions{.capacity = 1, .deadline = kWaitLimit})` to `rig.open(FeedOptions{.deadline = kWaitLimit})` in `run_quiet_phase`.

`FeedOptions::capacity` defaults to `1` in `acquisition_controller.hpp`. The opened feed options, retry count, and quiet phase assertions stay identical.

#### r2-24 · `expect_image_race_results`

Line 1174 · reduction · Code lines -2 · Comment lines 0

Both `EXPECT_TRUE` assertions on `*second.result` wrap `<< describe(*second.result);` onto an extra line even though each fits within 100 columns when joined.

1. Join `<< describe(*second.result);` onto the `EXPECT_TRUE` line in the `if (require_closed)` branch (99 columns).
2. Join `<< describe(*second.result);` onto the `is_code(*second.result, AcquisitionCode::kRequestBusy))` line in the `else` branch (100 columns).

Only line breaks change. Both presence assertions, both `EXPECT_TRUE` branches, and all diagnostics stay identical.

#### r2-25 · `SilenceCase`

Line 1264 · comments · Code lines 0 · Comment lines -1

The comment on `SilenceCase::threshold` narrates what an empty optional means even though `expect_silence_threshold` directly below already shows `if (!silence.threshold)` with `"a clamped threshold fired"`.

1. Delete the comment line `// Empty when the threshold clamps to the largest steady duration.` inside `struct SilenceCase`.

Comments have no runtime effect. All five `SilenceThresholdScaling` cases, assertions, and bounds stay unchanged.

#### r2-26 · `run_linger_vs_shutdown`

Line 1402 · reduction · Code lines -1 · Comment lines 0

Local variable `offset` in `run_linger_vs_shutdown` has only one use on the very next line in `release_for_linger(rig, offset)`.

1. Remove `const auto offset = kRaceStep * run;` in `run_linger_vs_shutdown`.
2. Call `ASSERT_NO_FATAL_FAILURE(release_for_linger(rig, kRaceStep * run));` directly.

The same offset duration passes to `release_for_linger` for all twelve runs. All frozen constants, waits, teardowns, and assertions stay identical.

#### r2-27 · `run_shutdown_in_outage`

Line 1410 · naming · Code lines 0 · Comment lines 0

Local constant `kNotTrue` hides that the script queues 40 false `connection_status` replies, unlike `RequestDuringOutage` which round 1 renamed to `kFalseReplies`.

1. Rename local constant `kNotTrue` to `kFalseReplies` at its declaration and in the `std::vector<ScriptedResult>` argument of `run_shutdown_in_outage`.

The script still queues 40 `false` replies. All state waits, delay preconditions, teardowns, and assertions stay identical.

## Expected line changes

| Main file | Findings | Code lines | Comment lines |
|---|---:|---:|---:|
| `controller_test_support.hpp` | 5 | -15 | 0 |
| `controller_test_support.cpp` | 2 | -4 | 0 |
| `controller_leases_deadlines_test.cpp` | 7 | -10 | -1 |
| `controller_recovery_test.cpp` | 4 | -5 | 0 |
| `controller_lifecycle_test.cpp` | 1 | 0 | 0 |
| `acquisition_controller_stress_test.cpp` | 8 | -34 | -1 |
| **Total** | **27** | **-68** | **-2** |

These changes reduce the suite from 3,162 to about 3,094 code lines. Comment lines drop from 78 to 76 (62.7% below the 204 baseline, density 0.025). Cognitive complexity drops from 174 to 172 through `r2-6`.

## Checklist and reference conflicts

No conflict appeared between the checklist and the reference files. Following `gateway_errors.hpp` and `vimbax_service_calls.hpp`, non-template free functions stay declared in `controller_test_support.hpp` and defined in `controller_test_support.cpp`. `WorkerExitMark` converts to a free function in `controller_lifecycle_test.cpp`.

## Verdicts on earlier fixes

Commits `e0b26c3` (7 defect fixes), `65ce11c` (103 quality fixes), and `1cb53fe` (2 static fixes) applied 110 round 1 findings and rejected 2 (`r1-35` and `r1-86`). Every applied fix kept all 81 case names, all 41 frozen constants (including both branches of `kLifecycleRuns = kSanitizedBuild ? 20 : 3`), all assertions, and all synchronization rules intact.

| Finding | Verdict | Evidence |
|---|---|---|
| r1-1 | kept | Commit 65ce11c replaced options_at_rate with Rig(double), setting the same fake frame rate before start at all four callers. |
| r1-2 | kept | Commit 65ce11c marked is_code, is_driver, and is_error noexcept without changing any condition or short-circuit order. |
| r1-3 | kept | Commit 65ce11c added transparent alias PendingResult and preserved every optional Expected type and FrameResult check. |
| r1-4 | kept | Commit 65ce11c added transparent alias CallLog and preserved every log type, comparison, and start-sequence caller. |
| r1-5 | kept | Commit 65ce11c renamed parameter n to one_based_occurrence and deleted its one-line comment with no logic change. |
| r1-6 | kept | Commit 65ce11c removed redundant deleted special members on Rig and ImageCaller while non-copyable members keep deletion and member order unchanged. |
| r1-7 | kept | Commit 65ce11c shortened the ImageCaller comment to one lifetime line without modifying code. |
| r1-8 | kept | Commit 65ce11c inlined ImageCaller::result and elapsed as const noexcept returning the exact same expressions. |
| r1-9 | kept | Commit 65ce11c removed unused ImageCaller::began while keeping began_ initialized before thread_ for elapsed(). |
| r1-10 | kept | Commit 65ce11c removed image_seq and read (*image.result())->receive_seq() right after both fatal presence assertions at all three callers. |
| r1-11 | kept | Commit e0b26c3 added FakeCameraGateway& to start_recording_thread and bound the worker thread before storing worker ID, changing nothing else. |
| r1-12 | kept | Commit 65ce11c simplified nth_entry while returning identical indices or nullopt for zero, missing, and valid occurrences. |
| r1-13 | kept | Commit e0b26c3 removed millisecond truncation in expect_about so both duration bounds compare full steady durations directly. |
| r1-14 | kept | Commit 65ce11c inlined Rig::open, get_image, and status with the exact same defaults, qualifiers, and forwarding calls. |
| r1-15 | kept | Commit 65ce11c made ImageCaller explicit with defaulted options={} and omitted empty options at five callers while keeping both static_assert checks. |
| r1-16 | kept | Commit 65ce11c inlined ImageCaller::join_within forwarding directly to thread_.join_within with thread_ still declared last. |
| r1-17 | kept | Commit 65ce11c deleted only the step 6 comment line in Controller.Busy while keeping all assertions and take barriers. |
| r1-18 | kept | Commit 65ce11c extracted expect_deadline and called it directly in five cases with the exact same kDeadlinePassed and expect_about checks. |
| r1-19 | kept | Commit 65ce11c deleted only the one-line comment above expect_stop_after_start. |
| r1-20 | kept | Commit 65ce11c added wait_for_leases using kWaitLimit and replaced twelve standalone lease waits while keeping every ASSERT and EXPECT macro. |
| r1-21 | kept | Commit 65ce11c condensed two WarmFreshness comments to one line without changing calls, joins, or sequence checks. |
| r1-22 | kept | Commit 65ce11c replaced six step comments in InFlightFrameSkipped with one hold comment while keeping every hold and assertion intact. |
| r1-23 | kept | Commit 65ce11c renamed local LimitedThread helper to injector in InFlightFrameSkipped with no behavior change. |
| r1-24 | kept | Commit 65ce11c condensed seven comments in FrameAfterDeadlineRejected to one timing comment while keeping held_at and kFrameAfterDeadlineInject unchanged. |
| r1-25 | kept | Commit 65ce11c deleted two narration comments in DeadlinePassed while keeping static_assert, kStartBlock, and join bounds. |
| r1-26 | kept | Commit 65ce11c removed two single-use locals in ExpiredDuringMatch and kept both assertions under polls->mutex after shutdown. |
| r1-27 | kept | Commit 65ce11c deleted two comments in ExpiredDuringMatch while keeping the shutdown barrier comment and all checks. |
| r1-28 | kept | Commit 65ce11c condensed StopOutsideDeadline comments to one gate rule while keeping log_at_return before stop_gate->open(). |
| r1-29 | kept | Commit 65ce11c deleted two comments in expect_start_fail_reconciled without changing gates, waits, or log slices. |
| r1-30 | kept | Commit 65ce11c extracted script_start_wedge for WedgeOnStartTimeout and enter_wedge, preserving exact scripts and connection_status allowance. |
| r1-31 | kept | Commit 65ce11c stored rig_.gateway_calls().size() in calls_before for WedgeOnStartTimeout while keeping the exact appended connection_status loop. |
| r1-32 | kept | Commit 65ce11c replaced the inline kWedged wait lambda in WedgeOnStopFailure with wait_for_state(rig_, StreamState::kWedged). |
| r1-33 | kept | Commit 65ce11c deleted only the step 7 heading comment above kOpenAdmission. |
| r1-34 | kept | Commit 65ce11c removed repeated() and passed identical std::vector<ScriptedResult> counts in expect_silence_to and RequestDuringOutage. |
| r1-36 | kept | Commit 65ce11c deleted two comments in StartFailClearsQueue without changing callbacks, counts, or admission checks. |
| r1-37 | kept | Commit 65ce11c removed seven step comments in ConsumerDuringFailingStart while keeping the second-take ordering comment and all checks. |
| r1-38 | kept | Commit 65ce11c renamed StartView::took_f to second_take_started with the same atomic wait and expectation message. |
| r1-39 | kept | Commit 65ce11c extracted inject_unclaimed_frames injecting three frames identically for NoUserStopFails and NoUserStreamStopped. |
| r1-40 | kept | Commit 65ce11c reduced comments in WedgePollErrorKeepsWedge while keeping timeout script ordering, poll checks, and both timing bounds. |
| r1-41 | kept | Commit 65ce11c deleted two comments in WedgeConfirmMinus3 without changing poll waits, error checks, or stop counts. |
| r1-42 | kept | Commit 65ce11c deleted one narration comment in expect_silence_to without changing frame injection or timing checks. |
| r1-43 | kept | Commit 65ce11c condensed seven comments in RequestDuringOutage to one timing line without changing waits, offsets, or log checks. |
| r1-44 | kept | Commit 65ce11c renamed local constant kNotTrue to kFalseReplies across all five uses in RequestDuringOutage. |
| r1-45 | kept | Commit 65ce11c condensed three midpoint comments in ReconnectNewEpoch to one line without changing kEpochOneSpan or old_stamp. |
| r1-46 | kept | Commit 65ce11c deleted one comment above set_float in ReconnectProfileChanged without changing exposure setup or log assertions. |
| r1-47 | kept | Commit 65ce11c deleted the two-line comment above expect_reconnect_fallback while keeping the OpenTimes lifetime comment and exact slice check. |
| r1-48 | kept | Commit 65ce11c condensed two rate comments in ReconnectNoRestart to one line while keeping both 250 ms and 500 ms calls. |
| r1-49 | kept | Commit 65ce11c deleted two comments in Controller.Stall without changing the full log check, kStallQuietTime, or epoch 2 frame check. |
| r1-50 | kept | Commit 65ce11c deleted one comment in FaultedRetry without changing scripted ignore, retry callback, or exposure assertions. |
| r1-51 | kept | Commit 65ce11c condensed three comments in Controller.Linger to one line without changing frame timing, kLingerDuration, or kLingerImageDelay. |
| r1-52 | kept | Commit 65ce11c extracted feed_frames preserving the exact kWaitLimit bound and frame periods in Linger and run_linger_vs_request. |
| r1-53 | kept | Commits 65ce11c and 1cb53fe simplified kSanitizedBuild for GCC-only sanitizer macros while keeping both branches of kLifecycleRuns = kSanitizedBuild ? 20 : 3 intact. |
| r1-54 | kept | Commit 65ce11c renamed local lambda wait_in to open_before_start in ShutdownBeforeStart with identical behavior. |
| r1-55 | kept | Commit 65ce11c extracted expect_start_refused keeping both EXPECT checks and fresh init flag at all three call sites. |
| r1-56 | kept | Commit 65ce11c deleted three duplicate exited comments while keeping the comment in run_start_shutdown_overlap and exited declared before Rig in all four helpers. |
| r1-57 | kept | Commit 65ce11c renamed local Gate gate to init_release in run_init_failure_with_shutdown with identical gate ordering. |
| r1-58 | kept | Commit 65ce11c merged two comments in DestroyWithPendingRequest while keeping kWaitLimit * 2, failure join, and both gate comments. |
| r1-59 | kept | Commit 65ce11c tightened comments in FeedCloseThenDestroy while keeping wait_for_leases(rig, 1U) before feed.reset() and kNoStopWindow. |
| r1-60 | kept | Commit 65ce11c deleted only the one-line comment above spin. |
| r1-61 | kept | Commit 65ce11c deleted only the one-line comment above move_assign while keeping the reference helper. |
| r1-62 | kept | Commit 65ce11c replaced the conditional with static_cast<std::size_t>(taken->has_value()) in run_take_close_concurrent, adding identical counts. |
| r1-63 | kept | Commit 65ce11c named constexpr std::size_t kFrames = 4 for the producer loop and EXPECT_LE bound in run_take_close_concurrent. |
| r1-64 | kept | Commit 65ce11c extracted shutdown_within_limit using kWaitLimit and replaced four adjacent stopper launches and joins. |
| r1-65 | kept | Commit 65ce11c renamed lambda parameter o to options across all eleven BadOptions cases with identical mutations and codes. |
| r1-66 | kept | Commit 65ce11c condensed four comment lines in EmptyFeedAndBadOptions to one line without changing capacity barriers or expired checks. |
| r1-67 | kept | Commit 65ce11c initialized expected_log directly from rig.gateway.calls() in EmptyFeedAndBadOptions at the exact same snapshot point. |
| r1-68 | kept | Commit 65ce11c extracted expect_not_found preserving both nonfatal status checks at the same points across all three DriverNotFound paths. |
| r1-69 | kept | Commit 65ce11c marked feed const in run_minus3_at_shutdown without changing scope or assertions. |
| r1-70 | kept | Commit 65ce11c replaced the two-line comment above kDestroyDuringPostRuns with one accurate line while keeping 10000 runs. |
| r1-71 | kept | Commit 65ce11c used static_cast<int> for two_leases and attached counters in CloseVsOpenRace with identical predicates and busy handling. |
| r1-72 | kept | Commit 65ce11c used SteadyClock::now() and 1h in RecoveryChecksShutdown with identical clock and duration types. |
| r1-73 | kept | Commit 65ce11c deleted two comments above the TriggerSelector stress cases without changing scripts or checks. |
| r1-74 | kept | Commit 65ce11c deleted two comments above the wedge shutdown stress cases without changing setups or stop counts. |
| r1-75 | kept | Commit 65ce11c deleted only the one-line comment above run_cold_start_failure. |
| r1-76 | kept | Commit 65ce11c used static_cast<int> for the three watcher counts in run_cold_start_failure with identical predicates. |
| r1-77 | kept | Commit 65ce11c passed Error by value and move-captured it in slow_failing_read with identical scripted failures. |
| r1-78 | kept | Commit 65ce11c shared the not_found lambda across both driver -3 rows in ColdStartFailureMatrix with identical predicates. |
| r1-79 | kept | Commit 65ce11c reduced chaos constant comments while keeping kChaosChurn at 150 ms and kChaosRoundLimit at 20000 ms. |
| r1-80 | kept | Commit 65ce11c removed four field comments and tightened the image_mutex comment in ChaosRound without changing any member. |
| r1-81 | kept | Commits 65ce11c and 1cb53fe extracted chaos_capacity with identical roll mapping and left-to-right braced evaluation order. |
| r1-82 | kept | Commit 65ce11c added an early return on !opened in open_chaos_feed and used equivalent fetch_add(1) > 0 before leave_live_count. |
| r1-83 | kept | Commit 65ce11c added an early return on !image and used std::ranges::contains under round.image_mutex in chaos_get_image. |
| r1-84 | kept | Commit 65ce11c extracted take_chaos_feed preserving empty-slot checks, conditional RNG draw, and post-shutdown accounting. |
| r1-85 | kept | Commit 65ce11c deleted two comments in churn_feeds while keeping the pull-binding comment and leave_live_count order. |
| r1-87 | kept | Commit 65ce11c deleted two comments in inject_faults without altering any fault row, weight, or delay. |
| r1-88 | kept | Commit 65ce11c simplified the switch declaration in inject_faults with the exact same draw and default indexing. |
| r1-89 | kept | Commit 65ce11c reduced comments in run_quiet_phase while keeping the log-before-state rule and two-reply comment. |
| r1-90 | kept | Commit 65ce11c default-initialized StreamState state{} before wait_for, which always evaluates the predicate and assigns state. |
| r1-91 | kept | Commit e0b26c3 replaced static_cast<void> with EXPECT_TRUE around the state wait in run_quiet_phase and changed nothing else. |
| r1-92 | kept | Commit 65ce11c reduced comments in run_chaos_round while keeping the users.clear() ordering rule and late image check. |
| r1-93 | kept | Commit 65ce11c extracted expect_chaos_results called directly after thread joins with all ten counter and status assertions intact. |
| r1-94 | kept | Commit 65ce11c deleted only the one-line comment above round_thread in RandomizedChaos. |
| r1-95 | kept | Commit 65ce11c condensed comments in run_get_image_shutdown_destroy without changing barriers, gates, or 120 runs. |
| r1-96 | kept | Commit 65ce11c extracted begin_shutdown preserving stopper emplacement, kShutDown spin, and each caller's join order. |
| r1-97 | kept | Commit 65ce11c extracted expect_image_race_results called directly after joins with all presence, strict, and relaxed assertions intact. |
| r1-98 | kept | Commit 65ce11c condensed comments in expect_silence_threshold without changing the start callback or stop order assertion. |
| r1-99 | kept | Commit e0b26c3 removed millisecond truncation in expect_silence_threshold so elapsed compares directly against kTolerance and kSilenceLateMargin. |
| r1-100 | kept | Commit 65ce11c tightened comments in SilenceThresholdScaling without changing any of the five rates or parallel joins. |
| r1-101 | kept | Commit 65ce11c corrected the kRaceStep comment to state offsets of 18 and 21 ms without changing the frozen constant. |
| r1-102 | kept | Commit 65ce11c extracted release_for_linger preserving start, scoped feed, zero-lease wait, offset sleep, and late stop wait in both linger races. |
| r1-103 | kept | Commit 65ce11c deleted only the one-line comment above tear_down. |
| r1-104 | kept | Commit 65ce11c deleted three comments in run_linger_vs_request while keeping the warm frame comment and start order checks. |
| r1-105 | kept | Commit 65ce11c deleted two comments in run_linger_vs_shutdown without changing the one-stop assertion. |
| r1-106 | kept | Commit 65ce11c deleted only the scenario heading above run_shutdown_in_outage. |
| r1-107 | kept | Commit e0b26c3 added ASSERT_EQ(count_entry(rig.gateway_calls(), "connection_status"), 1U) right after arming the outage poll delay and changed nothing else. |
| r1-108 | kept | Commit 65ce11c condensed comments in run_shutdown_in_wedge without changing applied timeout setup or stop and start counts. |
| r1-109 | kept | Commit e0b26c3 armed the poll delay before start and the confirmation stop delay before scripting false, fixing stale-entry races without altering checks. |
| r1-110 | kept | Commit 65ce11c removed the heading and tightened the StallPoint::after comment without changing any stall row suffix. |
| r1-111 | kept | Commit e0b26c3 armed stall delays via a one-shot on_stream_start callback before rig.start(), fixing the test-thread race without altering waits or suffix checks. |
| r1-112 | kept | Commit 65ce11c deleted only the one-line comment above the stall matrix in RecoveryLingerShutdownRace. |

## Deferred findings

No new deferred findings appeared in round 2. Round 1 deferred findings `r1-d1`, `r1-d2`, and `r1-d3` remain open in test bodies outside private helper scope.
