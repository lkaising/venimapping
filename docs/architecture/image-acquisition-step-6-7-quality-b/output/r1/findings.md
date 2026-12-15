# Round 1 audit of the controller tests

The full audit covers 47 controller cases, 22 stress cases and their helpers. The other 12 controller cases stay in the read-only start sequence file.

The audit found 7 helper defects and 105 other changes. Three issues need separate review because they involve test bodies.

## Helper defects

Apply these findings in the defect stage before the other changes.

| Finding | Helper | Failure |
|---|---|---|
| r1-11 | `start_recording_thread` | The recording initializer bypasses fake thread binding. `FakeCameraGateway::begin_call` skips the thread check when the bound ID is empty. |
| r1-13 | `expect_about` | Truncating the measured duration before the upper comparison admits almost one extra millisecond beyond the section 11 tolerance. |
| r1-91 | `run_quiet_phase` | The helper discards a bounded wait failure. A stale streaming state then bypasses the conditional poll assertion. |
| r1-99 | `expect_silence_threshold` | The helper rounds elapsed time down before applying the late margin. It can accept a silence event beyond its stated upper limit. |
| r1-107 | `run_shutdown_in_outage` | The second connection call can finish before the helper registers the delay. The fake then delays call three instead. |
| r1-109 | `run_shutdown_in_wedge` | The poll delay follows wedge entry. The confirmation delay follows the change script. Both waits can match an entry that preceded setup. |
| r1-111 | `run_shutdown_in_stall` | The helper arms its delay on the test thread after opening the feed. A completed stall can satisfy the entry, state and suffix checks. |

The delay findings address stale log entries. An entry alone cannot prove that teardown finished within a 200 ms delay. The outage precondition can fail if the observer misses the setup window.

## Review basis

At checkpoint `189b3aa1f2c9447b94053362f89f769ae1cb2dae`, the six files have 3,184 code lines, 204 comment lines and 2,529 comment words. The baseline cognitive complexity is 220.

The eight reference files have 19 comment lines in 958 code lines. They use short operations, early error returns and aliases for repeated types. They pass small values directly, borrow inputs and move owned values. Their comments explain timing, ownership and caller obligations.

The recommendations preserve all 41 file-scope constants, including `kSanitizedBuild ? 20 : 3`. Both public default checks stay at 5000 ms and 2000 ms. The plain controller target must remain below 30.0 s in the main run and all five repeats.

The review used design sections 8, 9, 11, 12 and 13 and the review fixes for steps 5 through 7. Round 1 has no earlier fixes to assess. The runner owns builds, tests, timing and sanitizer checks.

The line numbers refer to the checkpoint. Each finding counts its changes across all sites under its main file. A coverage row lists direct edits. The enclosing row includes unnamed callbacks.

## src/venimapping_camera/test/controller_test_support.hpp

### Coverage

| Line | Helper or case | Findings |
|---:|---|---|
| 43 | `phase1_options` | r1-1 |
| 47 | `options_at_rate` | r1-1 |
| 49 | `options_with_linger` | no finding |
| 51 | `bound_init` | no finding |
| 53 | `start_recording_thread` | r1-11 |
| 57 | `describe` | no finding |
| 70 | `is_code (Expected)` | r1-2 |
| 76 | `is_code (optional)` | r1-2, r1-3 |
| 82 | `is_driver` | r1-2 |
| 88 | `is_error` | r1-2 |
| 92 | `find_entry` | r1-4 |
| 97 | `nth_entry` | r1-4, r1-5, r1-12 |
| 101 | `count_entry` | r1-4 |
| 103 | `entries_between` | r1-4 |
| 108 | `readback_calls` | r1-4 |
| 110 | `joined` | r1-4 |
| 112 | `expect_about` | r1-13 |
| 115 | `wait_for` | no finding |
| 129 | `Gate::open` | no finding |
| 130 | `Gate::wait_for` | no finding |
| 131 | `Gate::pass` | no finding |
| 144 | `hold_stream_stop` | no finding |
| 149 | `LimitedThread::LimitedThread` | no finding |
| 151 | `LimitedThread (deleted copy and move operations)` | no finding |
| 156 | `LimitedThread::~LimitedThread` | no finding |
| 158 | `LimitedThread::join_within` | no finding |
| 170 | `WorkerExitMark::arm` | no finding |
| 175 | `Rig::Rig` | r1-1, r1-6 |
| 177 | `Rig (deleted copy and move operations)` | r1-6 |
| 181 | `Rig::~Rig` | r1-6 |
| 183 | `Rig::start` | no finding |
| 184 | `Rig::open` | r1-14 |
| 185 | `Rig::get_image` | r1-14 |
| 187 | `Rig::status` | r1-14 |
| 188 | `Rig::gateway_calls` | r1-4 |
| 200 | `ImageCaller::ImageCaller` | r1-3, r1-6, r1-7, r1-15 |
| 202 | `ImageCaller (deleted copy and move operations)` | r1-6 |
| 206 | `ImageCaller::~ImageCaller` | r1-6 |
| 208 | `ImageCaller::join_within` | r1-16 |
| 210 | `ImageCaller::result` | r1-3, r1-8 |
| 211 | `ImageCaller::began` | r1-9 |
| 212 | `ImageCaller::elapsed` | r1-8 |
| 223 | `image_seq` | r1-10 |
| 225 | `wait_for_state` | no finding |
| 229 | `Controller (fixture)` | no finding |

### Findings

#### r1-1 · `options_at_rate`

Line 45 · duplication · Code lines -4 · Comment lines -2

All four rate overrides require a separate fake write. The header needs two lines to warn about the pairing.

1. Remove `options_at_rate`.
2. Add `explicit Rig(double frame_rate_hz)` to `Rig`.
3. Give `phase1_options` a `double frame_rate_hz = 30.0` parameter in the declaration.
4. Initialize the profile rate from that parameter.
5. Delegate the new constructor to `Rig{phase1_options(frame_rate_hz)}`.
6. Set `gateway.set_float("AcquisitionFrameRate", frame_rate_hz)` in its body.
7. In `FrameAfterDeadlineRejected`, `FeedCloseThenDestroy`, `ReconnectNoRestart` and `expect_silence_threshold`, construct the rig directly with the existing rate.
8. Remove the paired fake writes and the header warning.

Each fake still gets the same rate after creation and before start. Keep all correction checks, thresholds and waits. No extra work affects Q16.

#### r1-2 · `is_code`

Line 70 · best-practice · Code lines +2 · Comment lines 0

The error predicates only inspect engaged values and nonthrowing accessors. Their signatures omit that guarantee.

1. Mark both `is_code` overloads, `is_driver` and both signatures of `is_error` as `noexcept`.
2. Keep the short circuits before each error access.
3. Wrap parameters at 100 columns.

Each check still requires the same presence, domain and code. `is_acquisition` and the error accessors cannot throw. No wait or timing changes.

**Benefit**

The wrapped signatures make the nonthrowing error classification contract visible without exceeding 100 columns.

The model is `to_feature_data_type` in `src/venimapping_camera/src/gateway_support/vimbax_response_conversion.cpp`.

#### r1-3 · `is_code`

Line 76 · types · Code lines +2 · Comment lines 0

The tests repeat `std::optional<Expected<T>>` for results that a caller thread has yet to publish. `FrameResult` represents a different nesting order.

1. Add `template <typename T> using PendingResult = std::optional<Expected<T>>` beside `FrameResult`.
2. Use it for that exact nesting in declarations, definitions, locals and fields.
3. Include the optional `is_code` parameter.
4. Keep `FrameResult` and `std::optional<FrameResult>` as written.

The alias preserves absence, failure and success. All emplacements, joins, ownership transfers and assertions keep their types and runtime costs.

**Benefit**

The shared name distinguishes an unfinished call from a successful take with no frame.

The model is `wait_for_response` in `src/venimapping_camera/src/gateway_support/vimbax_service_calls.hpp`.

#### r1-4 · `find_entry`

Line 92 · types · Code lines +1 · Comment lines 0

The support API repeats `std::vector<std::string>` for both full and filtered call logs. The nested type in `joined` hides the part boundaries.

1. Declare `using CallLog = std::vector<std::string>` beside `FrameResult`.
2. Use `CallLog` for each log type in both support files.
3. Use `std::vector<CallLog>` for the parts in `joined`.
4. Use `const CallLog&` in `expect_stop_after_start` and `last_entry_before`.
5. Use `CallLog` for expected log literals and `StallPoint::after` in scope.

The alias keeps the element type, ownership, order and equality checks. No callback, wait or runtime cost changes.

**Benefit**

One name identifies log parameters and distinguishes one log from a list of logs.

The model is `wait_for_response` in `src/venimapping_camera/src/gateway_support/vimbax_service_calls.hpp`.

#### r1-5 · `nth_entry`

Line 96 · naming · Code lines 0 · Comment lines -1

The name `n` needs a comment to distinguish a log index from a one-based occurrence.

1. Rename `n` to `one_based_occurrence` in the declaration, definition and loop bound.
2. Delete the comment about counting from one.
3. Use this name in r1-12.

The same occurrence still determines each log index. No search, gate, check or timing changes.

#### r1-6 · `Rig::Rig`

Line 177 · reduction · Code lines -10 · Comment lines 0

`Rig` and `ImageCaller` repeat four deleted operations and a default destructor each. Their members already prevent copying and moving.

1. Remove the four deleted special members and the default destructor from each of `Rig` and `ImageCaller`.
2. Keep their ordinary constructors and all member declarations in order.
3. Retain the explicit deletions on `LimitedThread`.

`FakeCameraGateway` and `LimitedThread` explicitly forbid copies and moves. Generated destructors still destroy the controller and join the caller first. Assertions, gates and timing stay intact.

#### r1-7 · `ImageCaller::ImageCaller`

Line 196 · comments · Code lines 0 · Comment lines -1

The class name and thread member explain the asynchronous call. The lifetime restriction remains useful.

1. Replace the two lines above `ImageCaller` with `// Destroy ImageCaller before its controller.`

Only comments change in `ImageCaller::ImageCaller`. The same assertions, gates, loop counts and timing bounds remain. Q16 gains no delay.

**Constraint**

The caller thread captures a raw controller pointer.

#### r1-8 · `ImageCaller::result`

Line 210 · reduction · Code lines -6 · Comment lines 0

Two accessors require separate definitions for a field read and a time difference.

1. Define `result()` and `elapsed()` inline in `ImageCaller`.
2. Keep `[[nodiscard]]`, the const reference result and both const qualifiers.
3. Add `noexcept` to both methods.
4. Return `result_` and `returned_ - began_` respectively.
5. Remove both out-of-line definitions.

Callers still inspect results after joining. The same timestamps bound each elapsed check. No gate, clock read or delay moves.

#### r1-9 · `ImageCaller::began`

Line 211 · dead-code · Code lines -5 · Comment lines 0

No controller case or helper calls `began()`. Only `elapsed()` needs the start time.

1. Remove the `began()` declaration and definition.
2. Keep `began_` and its initialization before thread launch.

The elapsed checks still include thread startup. No call site, assertion, wait or execution time changes.

#### r1-10 · `image_seq`

Line 222 · reduction · Code lines -5 · Comment lines -1

All three callers first assert both levels of success. The zero fallback can never supply a comparison value.

1. In `WarmFreshness`, `InFlightFrameSkipped` and `FeedCloseThenDestroy`, replace `image_seq(image.result())` with `(*image.result())->receive_seq()`.
2. Keep both fatal assertions immediately before each use.
3. Delete the helper declaration, definition and fallback comment.

Each caller joins first. Both fatal checks still protect the dereference. Keep `> frame_a`, `== frame_n + 1U` and `== injected`. No wait changes.

## src/venimapping_camera/test/controller_test_support.cpp

### Coverage

| Line | Helper or case | Findings |
|---:|---|---|
| 18 | `ExitGuard::ExitGuard` | no finding |
| 19 | `ExitGuard (deleted copy and move operations)` | no finding |
| 24 | `ExitGuard::~ExitGuard` | no finding |
| 39 | `phase1_options` | r1-1 |
| 55 | `options_at_rate` | r1-1 |
| 62 | `options_with_linger` | no finding |
| 69 | `bound_init` | no finding |
| 77 | `start_recording_thread` | r1-11 |
| 85 | `is_error` | r1-2 |
| 90 | `find_entry` | r1-4 |
| 102 | `nth_entry` | r1-4, r1-5, r1-12 |
| 118 | `count_entry` | r1-4 |
| 123 | `entries_between` | r1-4 |
| 134 | `readback_calls` | r1-4 |
| 148 | `joined` | r1-4 |
| 157 | `expect_about` | r1-13 |
| 166 | `Gate::open` | no finding |
| 175 | `Gate::wait_for` | no finding |
| 181 | `hold_stream_stop` | no finding |
| 189 | `LimitedThread::LimitedThread` | no finding |
| 197 | `LimitedThread::~LimitedThread` | no finding |
| 206 | `LimitedThread::join_within` | no finding |
| 215 | `WorkerExitMark::arm` | no finding |
| 222 | `Rig::Rig` | r1-1 |
| 234 | `Rig::start` | no finding |
| 244 | `Rig::open` | r1-14 |
| 249 | `Rig::get_image` | r1-14 |
| 254 | `Rig::status` | r1-14 |
| 259 | `Rig::gateway_calls` | r1-4 |
| 266 | `ImageCaller::ImageCaller` | r1-3, r1-15 |
| 276 | `ImageCaller::join_within` | r1-16 |
| 281 | `ImageCaller::result` | r1-3, r1-8 |
| 286 | `ImageCaller::began` | r1-9 |
| 291 | `ImageCaller::elapsed` | r1-8 |
| 296 | `image_seq` | r1-10 |
| 301 | `wait_for_state` | no finding |

### Findings

#### r1-11 · `start_recording_thread`

Line 77 · defect · Code lines +4 · Comment lines 0

The recording initializer bypasses fake thread binding. `FakeCameraGateway::begin_call` skips the thread check when the bound ID is empty.

**Failure scenario**

A controller regression moves a profile read to the caller in `FeedOpenDeadline`. Worker cleanup passes both ID comparisons, and the unbound fake accepts the wrong read.

1. Add `FakeCameraGateway& gateway` before the worker ID in both signatures.
2. Pass `rig_.gateway` from `FeedOpenDeadline` and `Shutdown`.
3. Capture `gateway` by reference in the initializer.
4. Call `gateway.bind_to_current_thread()` before recording the worker ID.
5. Keep `bound_init` intact.

Binding only enables the existing fake check. Keep the log, worker IDs, start result and all explicit comparisons. No wait enters either case.

**Benefit**

The recording path enforces the worker rule on every gateway call, including the readback.

The model is `VimbaXCameraGateway::bind_to_current_thread` in `src/venimapping_camera/src/vimbax_camera_gateway.cpp`.

#### r1-12 · `nth_entry`

Line 106 · reduction · Code lines -2 · Comment lines 0

The loop stores the offset after each match and also retains the optional that determines that offset.

1. Return `std::nullopt` for occurrence zero.
2. Initialize `auto found = find_entry(log, entry)`.
3. Use `for (std::size_t i = 1; found && i < one_based_occurrence; ++i)`.
4. Assign `found = find_entry(log, entry, *found + 1)` in the loop.
5. Return `found`.
6. Use the parameter name from r1-5.

Each next search starts one past the last match. Zero and missing occurrences still return null. Log checks, gates and timing stay intact.

#### r1-13 · `expect_about`

Line 159 · defect · Code lines -1 · Comment lines 0

Truncating the measured duration before the upper comparison admits almost one extra millisecond beyond the section 11 tolerance.

**Failure scenario**

For a 300 ms deadline, an elapsed time of 350.8 ms becomes 350 ms. The helper accepts a return 50.8 ms late.

1. Remove the conversion of `elapsed` to whole milliseconds.
2. Use `EXPECT_GE(elapsed, expected - kTolerance)` and `EXPECT_LE(elapsed, expected + kTolerance)`.
3. Keep both diagnostic streams with `expected.count()`.
4. Keep these comparisons in the helper that r1-18 calls.

Both inclusive checks remain. Direct duration comparison retains the fractional part. No deadline, tolerance, gate, timer or wait changes. Q16 gains no delay.

#### r1-14 · `Rig::open`

Line 244 · reduction · Code lines -8 · Comment lines 0

Three rig methods repeat their signatures in the source for a single forwarding expression. Start sequence cases also need the short rig API.

1. Define `open`, `get_image` and `status` inline in `Rig`.
2. Retain their bodies, default arguments, const qualifiers and `[[nodiscard]]`.
3. Remove the corresponding source definitions.
4. Keep `gateway_calls` out of line because it filters events.

Every call reaches the same controller with the same options. No snapshot, assertion, gate or delay moves. The read-only start cases keep their API.

#### r1-15 · `ImageCaller::ImageCaller`

Line 266 · reduction · Code lines 0 · Comment lines 0

Five callers spell out an empty options object solely to request the public image defaults.

1. Default the constructor parameter to `GetImageOptions options = {}` in the header only.
2. Omit it for `earlier` and `image` in `WarmFreshness`.
3. Omit it for `image` in `InFlightFrameSkipped` and `DeadlinePassed`.
4. Omit it for `reconnected` in `RequestDuringOutage`.
5. Keep all explicit deadline overrides and both static assertions.

Value initialization still uses the 2000 ms default. The same options reach the same thread. No take gate, join limit or clock changes.

#### r1-16 · `ImageCaller::join_within`

Line 276 · reduction · Code lines -2 · Comment lines 0

The single forwarding statement for `ImageCaller` has its own out-of-line definition. `LimitedThread` already implements the bounded join.

1. Place `thread_.join_within(limit, what)` in the inline `ImageCaller::join_within` body.
2. Remove only the source definition of this forwarding method.
3. Keep `thread_` private and last.

The same limit, failure message and abort path reach `LimitedThread`. The destructor still bounds abandoned joins. No assertion, caller or delay changes.

## src/venimapping_camera/test/controller_leases_deadlines_test.cpp

### Coverage

| Line | Helper or case | Findings |
|---:|---|---|
| 21 | `Controller.Busy` | r1-17 |
| 56 | `Controller.FeedOpenDeadline` | r1-11, r1-18 |
| 105 | `Controller.ExpiredDuringReadback` | r1-18, r1-d2 |
| 130 | `Controller.ExpiredBeforeStart` | r1-4, r1-18 |
| 164 | `expect_stop_after_start` | r1-4, r1-19 |
| 174 | `Controller.LeaseCount` | r1-20 |
| 204 | `Controller.WarmFreshness` | r1-10, r1-15, r1-21 |
| 234 | `Controller.InFlightFrameSkipped` | r1-10, r1-15, r1-22, r1-23 |
| 271 | `Controller.FrameAfterDeadlineRejected` | r1-1, r1-20, r1-24 |
| 307 | `Controller.DeadlinePassed` | r1-15, r1-20, r1-25 |
| 330 | `Controller.ExpiredInQueue` | r1-3, r1-18 |
| 360 | `Controller.ExpiredDuringMatch` | r1-18, r1-26, r1-27, r1-d1 |
| 411 | `Controller.StopOutsideDeadline` | r1-20, r1-28 |

### Findings

#### r1-17 · `Controller.Busy`

Line 36 · comments · Code lines 0 · Comment lines -1

The step label repeats the second busy request and its lease checks.

1. Delete the step 6 label above `ImageCaller holder`.

Both busy checks still compare leases, gateway calls and subscription counts. The image path retains the first take barrier. Only comments change, so Q16 gains no delay.

#### r1-18 · `Controller.FeedOpenDeadline`

Line 75 · duplication · Code lines +1 · Comment lines 0

Three feed and two image cases repeat the same deadline error, diagnostic and timing checks.

1. Add `template <typename T> void expect_deadline(const Expected<T>& result, SteadyClock::duration elapsed, std::chrono::milliseconds deadline)` here.
2. Move the nonfatal `is_code` check with `describe` and the `expect_about` call into it.
3. Pass the existing result, elapsed duration and exact deadline in `FeedOpenDeadline`, `ExpiredDuringReadback`, `ExpiredBeforeStart`, `ExpiredInQueue` and `ExpiredDuringMatch`.
4. Leave the calls, timer reads and both static assertions in place.
5. Use the `expect_about` signature from r1-13 without any duration conversion.

Each case keeps the result alive and still checks `kDeadlinePassed` before both timing bounds. The helper adds no wait. Q8 counts each direct call.

**Benefit**

The shared check keeps timeout diagnostics and both timing bounds together without shortening the lifetime of a returned feed.

#### r1-19 · `expect_stop_after_start`

Line 163 · comments · Code lines 0 · Comment lines -1

The three log searches and diagnostics already give the required order.

1. Delete the order summary above `expect_stop_after_start`.

The fatal start and close checks still protect the final stop search. Only comments change, so Q16 gains no delay.

#### r1-20 · `Controller.LeaseCount`

Line 184 · duplication · Code lines +5 · Comment lines 0

Twelve waits repeat the same lease comparison with different lambda captures. Only the rig and expected count vary.

1. Declare `[[nodiscard]] bool wait_for_leases(const Rig& rig, std::uint32_t count)` beside `wait_for_state`.
2. In support source, return `wait_for([&rig, count] { return rig.status().leases == count; })`.
3. Replace only standalone lease equality waits with the default limit in scope.
4. Pass the same rig and count.
5. Keep compound predicates, immediate checks and all assertion macros in place.
6. Apply before r1-102 moves the two linger waits.

The helper polls the same status field at the same interval with `kWaitLimit`. Every caller keeps its assertion severity, gate order and runtime budget.

**Benefit**

One predicate removes repeated captures and distinguishes a bounded wait from an immediate lease assertion.

#### r1-21 · `Controller.WarmFreshness`

Line 209 · comments · Code lines 0 · Comment lines -1

The comments explain the same queue reuse failure twice. The missing subscription and stale sequence have separate checks.

1. Replace both queue comments with `// A reused queue could retain frame A between calls.` above the first call.

Both joins remain. The second request still needs subscription 2 and a sequence above A. Only comments change, so Q16 gains no delay.

**Constraint**

The first image queue must expire before frame A arrives.

#### r1-22 · `Controller.InFlightFrameSkipped`

Line 236 · comments · Code lines 0 · Comment lines -5

Six step labels repeat section 11. Only the hold position inside the callback explains the race.

1. Remove the six step comments in `InFlightFrameSkipped`.
2. Keep `// Hold N after sequence assignment and before the fan-out lock.` above the injector thread.

The held injection, second take, exact sequence list and N+1 result stay in order. Only comments change, so Q16 gains no delay.

**Constraint**

The worker must read the cutoff while N is in flight.

#### r1-23 · `Controller.InFlightFrameSkipped`

Line 242 · naming · Code lines 0 · Comment lines 0

`helper` hides which of the two callers owns the clock hold.

1. Rename the `LimitedThread` variable `helper` to `injector` at construction and join.

The same thread arms the hold and injects N. The join, expiry check, two takes and 1000 ms limits stay intact.

#### r1-24 · `Controller.FrameAfterDeadlineRejected`

Line 274 · comments · Code lines 0 · Comment lines -6

The step numbers repeat section 11. The header explains 5 Hz. Only the time origin needs a local explanation.

1. Remove the 5 Hz explanation, step labels and two-line deadline note.
2. Keep `// Measure from the held take so thread startup cannot shift the deadline past injection.` above `held_at`.

The held take still starts the 350 ms clock. Frame M, expiry and the remaining lease still have separate checks. Only comments change, so Q16 gains no delay.

**Constraint**

The caller sets its deadline before it enters take.

#### r1-25 · `Controller.DeadlinePassed`

Line 314 · comments · Code lines 0 · Comment lines -2

The join limit already bounds the caller. The block and stop checks show that cleanup follows the deadline.

1. Delete the join explanation above `ImageCaller image`.
2. Delete the release explanation above the stop wait.

The default stays 2000 ms. The 3000 ms block, bounded join and cleanup checks remain. Only comments change, so Q16 gains no delay.

#### r1-26 · `Controller.ExpiredDuringMatch`

Line 365 · reduction · Code lines -4 · Comment lines 0

After the worker joins, the test copies two fields into separate locals under a second scope. It only reads each local once.

1. Keep the shared record, callback mutex, clock read, quiet time and `shutdown()` barrier.
2. Remove the two snapshot locals and assignments.
3. In a short scope after shutdown, lock `polls->mutex`.
4. Run `ASSERT_GT(polls->count, 0U)` and the original elapsed check there.
5. Use `polls->last - began` in the same duration cast.
6. Keep both messages.
7. End the scope before reading the gateway log.

Shutdown joins the only writer before the assertions. The same lock guards both reads. Keep the 200 ms quiet time and 350 ms ceiling. No new wait affects Q16.

#### r1-27 · `Controller.ExpiredDuringMatch`

Line 369 · comments · Code lines 0 · Comment lines -2

The callback shows where it records time. The quiet interval and shutdown barrier already explain the observation window.

1. Delete the comments above the poll record allocation and quiet sleep.
2. Retain the shutdown join rule.

The callback still timestamps polls on the worker. The 200 ms quiet interval still precedes the shutdown barrier. Only comments change, so Q16 gains no delay.

#### r1-28 · `Controller.StopOutsideDeadline`

Line 415 · comments · Code lines 0 · Comment lines -2

The gate comment repeats the failure path. The callback already shows the first frame.

1. Replace the two lines above `stop_gate` with `// Hold stop completion until the caller captures the return log.`
2. Delete the first-frame narration above `on_stream_start`.

The caller still snapshots the log before opening the gate. The 500 ms block and elapsed check remain. Only comments change, so Q16 gains no delay.

**Constraint**

The log snapshot must precede release of the stop gate.

## src/venimapping_camera/test/controller_recovery_test.cpp

### Coverage

| Line | Helper or case | Findings |
|---:|---|---|
| 24 | `expect_start_fail_reconciled` | r1-3, r1-4, r1-29 |
| 63 | `Controller.StartFailReconciled` | no finding |
| 68 | `Controller.FirstErrorMinus15` | no finding |
| 73 | `Controller.WedgeOnStartTimeout` | r1-20, r1-30, r1-31 |
| 106 | `Controller.WedgeOnStopFailure` | r1-32 |
| 129 | `kOpenAdmission` | r1-33 |
| 131 | `last_entry_before` | r1-4 |
| 143 | `repeated` | r1-34 |
| 151 | `CloseAtExit::CloseAtExit` | r1-35 |
| 152 | `CloseAtExit (deleted copy and move operations)` | no finding |
| 156 | `CloseAtExit::~CloseAtExit` | r1-35 |
| 163 | `enter_wedge` | r1-30 |
| 174 | `Controller.StartFailClearsQueue` | r1-36 |
| 202 | `Controller.ConsumerDuringFailingStart` | r1-37, r1-38 |
| 283 | `Controller.NoUserStopFails` | r1-39 |
| 305 | `Controller.WedgeCleared` | no finding |
| 326 | `Controller.WedgePollErrorKeepsWedge` | r1-40, r1-d3 |
| 373 | `Controller.WedgeConfirmMinus3` | r1-41 |
| 403 | `expect_silence_to` | r1-34, r1-42 |
| 423 | `Controller.SilenceToOutage` | no finding |
| 428 | `Controller.ConnectionUnknown` | no finding |
| 434 | `Controller.RequestDuringOutage` | r1-15, r1-34, r1-43, r1-44 |
| 495 | `Controller.ReconnectNewEpoch` | r1-45 |
| 535 | `Controller.ReconnectProfileChanged` | r1-46 |
| 562 | `expect_reconnect_fallback` | r1-47 |
| 605 | `Controller.ReconnectNoRestart` | r1-1, r1-48 |
| 616 | `Controller.Stall` | r1-49 |
| 647 | `Controller.FaultedRetry` | r1-50 |
| 676 | `Controller.NoUserStreamStopped` | r1-39 |
| 691 | `Controller.Linger` | r1-20, r1-51, r1-52 |

### Findings

#### r1-29 · `expect_start_fail_reconciled`

Line 26 · comments · Code lines 0 · Comment lines -2

The bounded return check and the exact slice ending at `next_subscribe` already show both boundaries.

1. Delete the comments above `hold_stream_stop` and the next open in `expect_start_fail_reconciled`.

The caller still waits behind the stop gate. The next subscription still bounds the exact cleanup sequence. Only comments change, so Q16 gains no delay.

#### r1-30 · `Controller.WedgeOnStartTimeout`

Line 75 · duplication · Code lines +2 · Comment lines -1

Two paths script exactly the same start timeout and failed stop. The comment on `enter_wedge` incorrectly claims that this sets the fake to `kStarting`.

1. Add `void script_start_wedge(FakeCameraGateway& gateway)` here.
2. Move only the start timeout and stop refusal scripts into it.
3. Call it before `start` in `WedgeOnStartTimeout` and `enter_wedge`.
4. Remove the comment about leaving the driver in `kStarting`.

The fake returns the same timeout and driver -15 in order. Both paths keep their distinct assertions. The 250 ms poll allowance and gates remain intact.

**Benefit**

One setup keeps both timeout and refusal scripts identical without merging fatal and nonfatal assertions.

#### r1-31 · `Controller.WedgeOnStartTimeout`

Line 93 · reduction · Code lines 0 · Comment lines 0

Two full vectors survive across the retry even though the case only reads the earlier size.

1. Replace `const auto calls_before = rig_.gateway_calls()` with `const auto calls_before = rig_.gateway_calls().size()`.
2. Use `calls_before` directly in `ASSERT_GE` and the loop initializer.
3. Keep `calls_after` as a vector.

The snapshot still precedes the retry. Each appended call must still equal `connection_status`. All stream and feature calls fail. No timing change follows.

#### r1-32 · `Controller.WedgeOnStopFailure`

Line 117 · duplication · Code lines 0 · Comment lines 0

This wedge wait spells out the predicate that `wait_for_state` already supplies.

1. Use `ASSERT_TRUE(wait_for_state(rig_, StreamState::kWedged))` in place of the status lambda.

Both paths use `wait_for` with `kWaitLimit`. The fatal state check still precedes error and stop assertions. Q16 has the same wait.

#### r1-33 · `kOpenAdmission`

Line 127 · comments · Code lines 0 · Comment lines -1

The step heading records implementation history between cases and helpers.

1. Delete the step 7 heading above `kOpenAdmission`.

The admission marker and all occurrence checks stay in place. Only comments change, so Q16 gains no delay.

#### r1-34 · `repeated`

Line 143 · reduction · Code lines -4 · Comment lines 0

The wrapper reverses the standard vector fill arguments without adding validation or a test rule.

1. Remove `repeated`.
2. Pass `std::vector<ScriptedResult>(kHeldResults, result)` in `expect_silence_to`.
3. Pass `std::vector<ScriptedResult>(kNotTrue, ScriptedResult::returns(false))` in `RequestDuringOutage`.

The fake consumes eight or four identical results in the same order. Neither poll timing nor any assertion changes.

#### r1-35 · `CloseAtExit::CloseAtExit`

Line 151 · types · Code lines 0 · Comment lines 0

The guard always requires a live feed, but its constructor accepts a null pointer.

1. Accept `Feed& feed` in the `noexcept` constructor.
2. Store `Feed& feed_`.
3. Call `feed_.close()` in the destructor.
4. Construct `const CloseAtExit close_at_exit{feed}` after the consumer thread.
5. Keep the deleted special members.

The opened feed still outlives the guard. Fatal exits still close the feed before the bounded consumer join. No timing or assertion changes.

#### r1-36 · `Controller.StartFailClearsQueue`

Line 179 · comments · Code lines 0 · Comment lines -2

The scripted start and the two stop counts already describe the failed stall cycle.

1. Delete the comments above the start callback and the two-stop assertion.

The test still checks both stops, the cleared count, empty take, failure state and closed admission. Only comments change, so Q16 gains no delay.

#### r1-37 · `Controller.ConsumerDuringFailingStart`

Line 204 · comments · Code lines 0 · Comment lines -7

Step numbers repeat section 11. The second take is the critical ordering evidence.

1. Remove the step comments in `ConsumerDuringFailingStart`.
2. Keep `// The second take proves that the consumer took F before the start failed.` above the first completion wait.

The callback still records the stalled epoch and waits for take two. The 300 ms exclusion and higher retry epoch remain. Only comments change, so Q16 gains no delay.

**Constraint**

The consumer must take F while the failing start is pending.

#### r1-38 · `Controller.ConsumerDuringFailingStart`

Line 226 · naming · Code lines +1 · Comment lines 0

`took_f` reports entry to the second take, while separate assertions establish which frame the first take returned.

1. Rename `StartView::took_f` to `second_take_started` in the declaration, callback store and expectation.
2. Wrap the diagnostic on the next line.

The same atomic stores the result of `wait_for_take_calls(0, 2, 1000ms)`. The frame, epoch, admission and timing checks remain separate.

**Benefit**

The extra line keeps the precise event name and the original failure message within 100 columns.

#### r1-39 · `Controller.NoUserStopFails`

Line 290 · duplication · Code lines +2 · Comment lines 0

The two no-user cases repeat the three-frame stimulus. Neither case uses the loop index.

1. Define `void inject_unclaimed_frames(FakeFrameSource& source)` in this file.
2. Move the existing three-iteration loop into it.
3. Use `source.inject(kFrameWidth, kFrameHeight)` in the loop.
4. Call it on `rig_.source` in `NoUserStopFails` and `NoUserStreamStopped` after start.

Both cases inject three individual frames with the original dimensions before waiting. The 200 ms stop bound and all failure checks remain. No new wait affects Q16.

**Benefit**

One shared stimulus fixes the frame count across the success and failure paths and removes a duplicate loop.

#### r1-40 · `Controller.WedgePollErrorKeepsWedge`

Line 328 · comments · Code lines 0 · Comment lines -4

The two indexed comparisons and timing diagnostic repeat most of the poll explanation. The script order matters.

1. Replace the two lines above the script with `// Arm the timeout before wedge entry so the first poll consumes it.`
2. Delete the two lines above the poll index checks.
3. Remove the first-poll explanation above the lower bound.
4. Keep the confirmation timestamp rule.

The timeout still precedes wedge entry. The two indexed polls, 450 ms minimum, 300 ms maximum and one-second observation remain. Only comments change, so Q16 gains no delay.

**Constraint**

The script must precede the first 250 ms poll.

#### r1-41 · `Controller.WedgeConfirmMinus3`

Line 382 · comments · Code lines 0 · Comment lines -2

The extra poll wait, second false script and final idle check already show both transitions.

1. Delete the next-poll explanation and the later change signal narration in `WedgeConfirmMinus3`.

Another poll still precedes the wedge checks. The later change signal still requires a third stop and idle state. Only comments change, so Q16 gains no delay.

#### r1-42 · `expect_silence_to`

Line 406 · comments · Code lines 0 · Comment lines -1

The stream callback already shows the only frame injection.

1. Delete the camera narration above the frame callback in `expect_silence_to`.

The start callback still injects before reply. Clearing, empty take, one lease and the 400 ms limit remain. Only comments change, so Q16 gains no delay.

#### r1-43 · `Controller.RequestDuringOutage`

Line 436 · comments · Code lines 0 · Comment lines -6

The run labels repeat the subscription and ordering checks. Only the offset from the fourth reply needs an explanation.

1. Replace the opening comment with `// Four false replies cover 500 ms. The next request leads poll five by about 200 ms.`
2. Remove both run labels, including the poll offset continuation.
3. Delete the subscription 2 and final attachment explanations.

The 500 ms request, fourth-call wait, 50 ms offset, subscription 2 take and fifth-call ordering assertion stay in place. Only comments change, so Q16 gains no delay.

**Constraint**

The second request starts about 50 ms after the fourth call.

#### r1-44 · `Controller.RequestDuringOutage`

Line 438 · naming · Code lines 0 · Comment lines 0

`kNotTrue` hides the fact that the script supplies four false replies before the reconnect poll.

1. Rename the local `kNotTrue` to `kFalseReplies` in the declaration, script, count limit, fourth call wait and fifth poll lookup.

All four false results, the fifth poll index and both request timings stay intact. No wait or assertion changes.

#### r1-45 · `Controller.ReconnectNewEpoch`

Line 502 · comments · Code lines 0 · Comment lines -2

Three lines explain one midpoint. The two boundaries determine which epoch can admit that stamp.

1. Remove the two lines about the first boundary.
2. Above `old_stamp`, keep `// A stamp halfway through the 10 ms advance passes only the first boundary.`

The old stamp still lies 5 ms above boundary one and 5 ms below boundary two. Both frame checks remain. Only comments change, so Q16 gains no delay.

**Constraint**

The old stamp must lie strictly between epoch boundaries.

#### r1-46 · `Controller.ReconnectProfileChanged`

Line 542 · comments · Code lines 0 · Comment lines -1

The exposure assignment shows exactly which profile value changes.

1. Delete the comment about another exposure above `set_float`.

The 5000.0 exposure still triggers the ordered stop, correction, readback, match and restart checks. Only comments change, so Q16 gains no delay.

#### r1-47 · `expect_reconnect_fallback`

Line 560 · comments · Code lines 0 · Comment lines -2

The exact log comparison already excludes polls. The 10 Hz caller explains why an extra poll would appear.

1. Remove the two-line poll summary above `expect_reconnect_fallback`.
2. Retain the record lifetime rule inside it.

The exact admission-to-restart slice still excludes every connection poll. The record still outlives the callback. Only comments change, so Q16 gains no delay.

#### r1-48 · `Controller.ReconnectNoRestart`

Line 607 · comments · Code lines 0 · Comment lines -1

The two comments describe the same timing distinction separately.

1. Replace both rate notes with `// The 250 ms fallback ties the next poll. The 500 ms fallback exposes an extra poll.`
2. Put it above the first call.

The 30 Hz and 10 Hz paths still test both 250 ms and 500 ms with identical log checks. Only comments change, so Q16 gains no delay.

**Constraint**

The 10 Hz run exposes polling during fallback.

#### r1-49 · `Controller.Stall`

Line 625 · comments · Code lines 0 · Comment lines -2

The complete expected log and the late frame checks already describe admission and recovery.

1. Delete the log narration above `at_cycle` and the late-frame narration before injection.

The exact cycle log, one-second quiet window, epoch 2 frame and streaming transition remain. Only comments change, so Q16 gains no delay.

#### r1-50 · `Controller.FaultedRetry`

Line 666 · comments · Code lines 0 · Comment lines -1

The single ignored write and the final exposure check show the retry behavior.

1. Delete the script exhaustion note above the retry callback.

One ignored write still precedes the successful retry. The image, exposure and start count checks remain. Only comments change, so Q16 gains no delay.

#### r1-51 · `Controller.Linger`

Line 698 · comments · Code lines 0 · Comment lines -2

The comments repeat the release sequence. Only the injection window needs an explanation.

1. Above `feeding`, keep `// Start frames after open to avoid a no-user stop and prevent silence during linger.`
2. Delete the release narration above the stop wait.

The producer still starts after open and joins after the stop. The 100 ms offset and 500 ms linger stay intact. Only comments change, so Q16 gains no delay.

**Constraint**

Frame injection must start after the first lease and continue during linger.

#### r1-52 · `Controller.Linger`

Line 702 · duplication · Code lines +2 · Comment lines 0

The linger test and request race duplicate the same bounded frame producer. Their periods differ by design.

1. Add `void feed_frames(Rig& rig, const std::atomic<bool>& feeding, std::chrono::milliseconds period)` to test support.
2. Declare it in the header.
3. Define it in `controller_test_support.cpp`.
4. Move the original `give_up` calculation, loop, injection and period sleep there.
5. Use `period` for the sleep.
6. Call it inside each existing `LimitedThread` body.
7. Pass `kFramePeriod` in `Linger` and `kRaceFramePeriod` in `run_linger_vs_request`.
8. Keep the original captures, flags and joins.

Each producer still starts its bound inside the thread. Both stop on the flag or `kWaitLimit` and retain their 10 ms and 2 ms periods. Q16 adds no wait.

**Benefit**

One bounded loop removes duplicate stop conditions while keeping the two distinct frame rates visible.

## src/venimapping_camera/test/controller_lifecycle_test.cpp

### Coverage

| Line | Helper or case | Findings |
|---:|---|---|
| 19 | `kSanitizedBuild` | r1-53 |
| 35 | `wait_for_queued_requests` | no finding |
| 42 | `wait_for_shut_down` | no finding |
| 49 | `Controller.QueuedBeforeStart` | r1-3 |
| 71 | `Controller.InitFailure` | r1-3 |
| 91 | `Controller.ShutdownFromInit` | r1-3 |
| 111 | `Controller.ShutdownBeforeStart` | r1-3, r1-54, r1-55 |
| 120 | `ShutdownBeforeStart / wait_in` | r1-54 |
| 154 | `run_start_shutdown_overlap` | r1-3, r1-56 |
| 199 | `Controller.StartShutdownOverlap` | no finding |
| 207 | `run_init_failure_with_shutdown` | r1-3, r1-56, r1-57 |
| 260 | `Controller.InitFailureWithShutdown` | no finding |
| 268 | `run_shutdown_from_init_with_waiter` | r1-3, r1-56 |
| 306 | `Controller.ShutdownFromInitWithWaiter` | no finding |
| 314 | `run_shutdown_joined_before_start_reads` | r1-3, r1-55, r1-56 |
| 369 | `Controller.ShutdownJoinedBeforeStartReads` | no finding |
| 377 | `Controller.Shutdown` | r1-11 |
| 407 | `Controller.ShutdownWakesGetImage` | no finding |
| 427 | `Controller.DestroyWithPendingRequest` | r1-3, r1-58 |
| 460 | `Controller.FeedOutlivesController` | no finding |
| 474 | `run_feed_destroy_during_shutdown` | no finding |
| 498 | `Controller.FeedDestroyDuringShutdown` | no finding |
| 506 | `Controller.FeedMoveAssignIntoLive` | r1-64 |
| 532 | `Controller.FeedCloseThenDestroy` | r1-1, r1-10, r1-20, r1-59 |

### Findings

#### r1-53 · `kSanitizedBuild`

Line 21 · reduction · Code lines -4 · Comment lines 0

The Clang feature branch duplicates both boolean definitions inside another conditional.

1. Keep the GCC sanitizer branch and the final false branch.
2. Under `#elif defined(__has_feature)`, initialize `kSanitizedBuild` directly from `__has_feature(thread_sanitizer) || __has_feature(address_sanitizer)`.
3. Remove only the nested preprocessor test.
4. Keep `kLifecycleRuns = kSanitizedBuild ? 20 : 3` verbatim.

GCC still skips unsupported feature expressions. Either sanitizer still selects 20 runs. Plain builds still run three. No assertion, gate or runtime bound changes.

#### r1-54 · `Controller.ShutdownBeforeStart`

Line 120 · naming · Code lines 0 · Comment lines 0

The name `wait_in` gives no indication that a caller posts a timed feed request.

1. Rename the local lambda `wait_in` to `open_before_start` in both thread bodies and its definition.

Both callers still post 2000 ms requests before the queue reaches two. The return timestamps, shutdown checks and 50 ms bound stay intact.

#### r1-55 · `Controller.ShutdownBeforeStart`

Line 145 · duplication · Code lines -7 · Comment lines 0

Three refused starts duplicate the same atomic flag, callback and result checks. Only the expected refusal differs.

1. Define `void expect_start_refused(AcquisitionController& controller, AcquisitionCode code)` in test support.
2. Declare it in the header.
3. Move the local false atomic, start callback and both `EXPECT` checks into it.
4. Keep `describe` on the code check.
5. Call it with `kFeedClosed` in `ShutdownBeforeStart` and `run_shutdown_joined_before_start_reads`.
6. Use `kInvalidArgument` in `DuplicateAndEmptyStart` for the second start only.

Each invocation owns a fresh flag and makes one start at the original point. Both nonfatal checks remain per case. No thread, gate or delay changes.

#### r1-56 · `run_start_shutdown_overlap`

Line 156 · comments · Code lines 0 · Comment lines -3

Four identical comments explain the same worker lifetime rule in consecutive overlap helpers.

1. Keep the warning above `exited` in `run_start_shutdown_overlap`.
2. Delete its copies in `run_init_failure_with_shutdown`, `run_shutdown_from_init_with_waiter` and `run_shutdown_joined_before_start_reads`.
3. Keep `std::atomic<bool> exited` before `Rig` in every helper.

Only duplicate comments go. The worker still stores before flag destruction on every exit. The four loops, assertions, gates and timing stay intact.

**Constraint**

The thread-local guard can store through the flag during rig teardown.

#### r1-57 · `run_init_failure_with_shutdown`

Line 218 · naming · Code lines 0 · Comment lines 0

The name `gate` hides which thread the second gate releases. The adjacent overlap helper uses `init_release` for the same role.

1. Rename `gate` to `init_release` at declaration, the 1000 ms `pass` and the `open` after shutdown becomes visible.

The worker still waits until B owns the join. The exit mark, error comparisons and 2000 ms total bound stay intact.

#### r1-58 · `Controller.DestroyWithPendingRequest`

Line 442 · comments · Code lines 0 · Comment lines -1

Two nearby comments explain the same raw pointer lifetime boundary.

1. Replace the entry and pointer comments with `// Before reset, prove entry to feed_open or join the raw-pointer caller.`
2. Put it above the precondition.
3. Keep both gate lifetime comments.

The double gate limit, abort, failure join, status poll and closed result all stay in place. Only comments change, so Q16 gains no delay.

**Constraint**

The controller must survive until entry or the bounded failure join.

#### r1-59 · `Controller.FeedCloseThenDestroy`

Line 534 · comments · Code lines 0 · Comment lines -2

The header gives the 5 Hz timing rule. The local two-line warning concerns a distinct release wake.

1. Remove the 5 Hz note.
2. Replace the release note with `// Wait for the first release so a destructor release needs a separate wake.`

The lease wait still separates close and reset. The 300 ms window, frame comparison and final stop remain. Only comments change, so Q16 gains no delay.

**Constraint**

The lease count must reach one before feed destruction.

## src/venimapping_camera/test/acquisition_controller_stress_test.cpp

### Coverage

| Line | Helper or case | Findings |
|---:|---|---|
| 26 | `spin` | r1-60 |
| 35 | `move_assign` | r1-61 |
| 41 | `spin_until` | no finding |
| 55 | `run_take_close_concurrent` | r1-62, r1-63 |
| 114 | `ControllerStress.TakeCloseConcurrent` | no finding |
| 122 | `SweepPoint` | no finding |
| 128 | `expect_stopped_after_shutdown` | no finding |
| 137 | `run_shutdown_at` | r1-3, r1-64 |
| 156 | `run_shutdown_at_last_release` | r1-64 |
| 174 | `ControllerStress.ShutdownSweep` | no finding |
| 205 | `BadOptions` | no finding |
| 211 | `ControllerStress.OptionValidation` | r1-65 |
| 262 | `ControllerStress.DuplicateAndEmptyStart` | r1-55 |
| 282 | `ControllerStress.EmptyFeedAndBadOptions` | r1-20, r1-66, r1-67 |
| 339 | `run_minus3_at_stream_start` | r1-68 |
| 367 | `run_minus3_at_last_release` | r1-68 |
| 392 | `run_minus3_at_shutdown` | r1-68, r1-69 |
| 410 | `ControllerStress.DriverNotFound` | no finding |
| 428 | `ControllerStress.CreatedConcurrentShutdown` | no finding |
| 445 | `ControllerStress.DestroyDuringPost` | r1-70 |
| 464 | `ControllerStress.CloseVsOpenRace` | r1-71 |
| 509 | `ControllerStress.RecoveryChecksShutdown` | r1-72 |
| 529 | `ControllerStress.TriggerSelectorDriverRefusalSkipsMode` | r1-73 |
| 549 | `ControllerStress.TriggerSelectorTimeoutContinues` | r1-73 |
| 572 | `ControllerStress.GetImageBusyMessage` | no finding |
| 591 | `ControllerStress.WedgeMessageNamesBothErrors` | no finding |
| 618 | `ControllerStress.ShutdownFalseWedgeStopsStream` | r1-74 |
| 639 | `ControllerStress.ShutdownDuringReconciliation` | r1-3, r1-64 |
| 665 | `ControllerStress.ShutdownTrueWedgeKeepsLastError` | r1-74 |
| 688 | `ColdFailure` | no finding |
| 697 | `run_cold_start_failure` | r1-75, r1-76 |
| 739 | `ControllerStress.ColdStartFailureMatrix` | r1-77, r1-78 |
| 741 | `ColdStartFailureMatrix / slow_failing_read` | r1-77 |
| 793 | `kChaosRoundLimit` | r1-79 |
| 802 | `ChaosRound::ChaosRound` | r1-80 |
| 824 | `FeedSlot` | no finding |
| 829 | `pick` | no finding |
| 835 | `leave_live_count` | no finding |
| 842 | `open_chaos_feed` | r1-81, r1-82 |
| 871 | `chaos_get_image` | r1-83 |
| 889 | `churn_feeds` | r1-84, r1-85 |
| 945 | `inject_frames` | no finding |
| 953 | `inject_faults` | r1-86, r1-87, r1-88 |
| 960 | `inject_faults / driver_fail` | no finding |
| 1035 | `watch_status` | no finding |
| 1053 | `run_quiet_phase` | r1-89, r1-90, r1-91 |
| 1087 | `run_chaos_round` | r1-92, r1-93 |
| 1105 | `run_chaos_round / stop_after` | no finding |
| 1149 | `ControllerStress.RandomizedChaos` | r1-94 |
| 1166 | `ImageRaceCall` | r1-3 |
| 1171 | `run_get_image_shutdown_destroy` | r1-95, r1-96, r1-97 |
| 1194 | `run_get_image_shutdown_destroy / call` | no finding |
| 1262 | `ControllerStress.GetImageShutdownDestroyRace` | no finding |
| 1270 | `SilenceCase` | no finding |
| 1280 | `expect_silence_threshold` | r1-1, r1-98, r1-99 |
| 1314 | `ControllerStress.SilenceThresholdScaling` | r1-100 |
| 1343 | `kRaceStep` | r1-101 |
| 1345 | `race_offset` | r1-102 |
| 1351 | `after_linger` | r1-102 |
| 1357 | `tear_down` | r1-96, r1-103 |
| 1376 | `run_linger_vs_request` | r1-20, r1-52, r1-102, r1-104 |
| 1433 | `run_linger_vs_shutdown` | r1-20, r1-102, r1-105 |
| 1452 | `run_shutdown_in_outage` | r1-106, r1-107 |
| 1471 | `run_shutdown_in_wedge` | r1-108, r1-109 |
| 1502 | `StallPoint` | r1-4, r1-110 |
| 1512 | `run_shutdown_in_stall` | r1-111 |
| 1530 | `ControllerStress.RecoveryLingerShutdownRace` | r1-112 |

### Findings

#### r1-60 · `spin`

Line 25 · comments · Code lines 0 · Comment lines -1

The callers already vary the spin count with the run number.

1. Delete the delay description above `spin`.

Each caller keeps the same spin count and atomic fence. Only comments change, so stress timing and Q16 stay unchanged.

#### r1-61 · `move_assign`

Line 34 · comments · Code lines 0 · Comment lines -1

The comment describes compiler diagnostics. The test makes the self-move visible through the two identical arguments.

1. Remove the compiler comment above `move_assign`.
2. Keep the reference helper and the self-move call.

The self-move still goes through two references. The frame and busy assertions still follow it. Only comments change, so stress timing and Q16 stay unchanged.

#### r1-62 · `run_take_close_concurrent`

Line 74 · reduction · Code lines 0 · Comment lines 0

The frame counter converts a presence test into one or zero with a conditional.

1. Use `frames += static_cast<std::size_t>(taken->has_value())` after the error return.

Only a delivered frame adds one. Empty takes still add zero. Keep the four-frame bound, concurrent gates and all runs. Q16 excludes stress.

#### r1-63 · `run_take_close_concurrent`

Line 79 · naming · Code lines +1 · Comment lines 0

The four injected frames and the four-frame limit refer to the same input. Separate literals hide that link.

1. Declare `constexpr std::size_t kFrames = 4` before the threads.
2. Use `std::size_t` for the producer index.
3. Use `kFrames` as the producer bound and in `EXPECT_LE(frames, kFrames)`.

Every run still injects four frames and accepts at most four. No gate, delay, race count or plain case changes.

**Benefit**

The input count now names the upper bound on frames that the consumer can receive.

#### r1-64 · `run_shutdown_at`

Line 147 · duplication · Code lines +2 · Comment lines 0

Three stress paths and one lifecycle case create a bounded shutdown caller and immediately join it.

1. Define `void shutdown_within_limit(AcquisitionController& controller)` in test support.
2. Declare it in the header.
3. Start `LimitedThread stopper{[&controller] { controller.shutdown(); }}` inside it.
4. Call `stopper.join_within(kWaitLimit, "shutdown")`.
5. Replace only adjacent launches and joins in `run_shutdown_at`, `run_shutdown_at_last_release`, `ShutdownDuringReconciliation` and `FeedMoveAssignIntoLive`.

The helper keeps a separate caller, the same join and the same timeout. The opener still joins later. No overlapping join changes. Q16 gains no wait.

**Benefit**

One bounded shutdown helper keeps four callers on the same timeout and preserves each distinct overlap order.

#### r1-65 · `ControllerStress.OptionValidation`

Line 217 · readability · Code lines +3 · Comment lines 0

All eleven change functions use `o` for controller options. The capture list and profile edits are harder to scan.

1. Rename `o` to `options` in the eleven `change` lambdas.
2. Wrap the allowed format assignment and other long lambdas at 100 columns.

The same eleven mutations feed the same expected codes. No gateway call, assertion, wait or plain test changes.

**Benefit**

The longer parameter identifies the edited options and keeps the longest format assignment within 100 columns.

#### r1-66 · `ControllerStress.EmptyFeedAndBadOptions`

Line 307 · comments · Code lines 0 · Comment lines -3

Four lines explain two refusals that bound one log comparison.

1. Replace both refusal explanations with `// The two capacity refusals bracket expired requests on the serial worker.`
2. Put it before the first refusal.

Both capacity refusals still bound all four expired requests and the full log comparison. Only comments change, so stress timing and Q16 stay unchanged.

**Constraint**

The worker must complete the previous stop and process every expired request before comparison.

#### r1-67 · `ControllerStress.EmptyFeedAndBadOptions`

Line 310 · reduction · Code lines -1 · Comment lines 0

The test copies the complete pre-request log into another vector solely to append the refused subscription.

1. Capture `auto expected_log = rig.gateway.calls()` in place of `log_before`.
2. Remove `auto expected_log = log_before`.
3. Keep the append after the capacity-five refusal.

The snapshot remains between the two capacity barriers. The same full log plus exactly one subscribe entry catches all extra calls. No waits or plain tests change.

#### r1-68 · `run_minus3_at_stream_start`

Line 354 · duplication · Code lines 0 · Comment lines 0

All three driver-not-found paths repeat the same first-error and empty-reconciliation checks.

1. Add `void expect_not_found(const ControllerStatus& status)` here.
2. Move the driver -3 check and empty reconciliation check into it.
3. Keep `EXPECT_TRUE(is_error(status.last_error, ErrorDomain::kDriver, fakes::kVmbErrorNotFound))` and `EXPECT_FALSE(status.last_reconciliation.has_value())`.
4. Call it at the same point in each `run_minus3_at_*` helper.
5. Pass `rig.status()` directly for the first two paths.
6. Declare a fresh `const ControllerStatus status` for the successful retry in `run_minus3_at_stream_start`.
7. Reuse the shutdown snapshot in the last path.

The two checks remain nonfatal per path. Preserve their positions before the start retry, after the release retry and after shutdown. No delay or gate changes.

#### r1-69 · `run_minus3_at_shutdown`

Line 395 · best-practice · Code lines 0 · Comment lines 0

The shutdown path keeps the opened feed alive but never mutates it.

1. Declare `const auto feed = rig.open()` in the shutdown path.
2. Keep the result in scope through the last check.

The feed still holds its lease throughout shutdown. The state, stop count and error checks stay unchanged. No wait or plain runtime changes.

#### r1-70 · `ControllerStress.DestroyDuringPost`

Line 441 · comments · Code lines 0 · Comment lines -1

The lifetime warning names `Impl::open`, which no longer posts requests. `Impl::post_and_wait` now pins the control block.

1. Replace the two lines above `kDestroyDuringPostRuns` with `// Pin ControlBlock through post_request and notify under its lock before destruction.`

Only the warning changes. The queue signal, reset, join, closed result and 10000 runs stay intact. Q16 excludes stress.

**Constraint**

The last owner must keep the block alive through notification.

#### r1-71 · `ControllerStress.CloseVsOpenRace`

Line 494 · reduction · Code lines 0 · Comment lines 0

Two conditional expressions spell out a one or zero conversion when summing violating runs.

1. Use `two_leases += static_cast<int>(most_leases > 1U)` and `attached += static_cast<int>(count_entry(rig.gateway_calls(), "stream_start") == 1U)`.
2. Preserve the busy branch and its `continue`.

The same predicates add one for true and zero for false. The per-run and total assertions, spin order and 4000 iterations stay intact. Q16 excludes stress.

#### r1-72 · `ControllerStress.RecoveryChecksShutdown`

Line 514 · reduction · Code lines 0 · Comment lines 0

The request fixtures repeat the steady clock type and hours type despite existing aliases and literals.

1. Use `SteadyClock::now()` and `now + 1h` in the pending request setup.
2. Keep `now` for the expired request.

Both deadlines still use one steady sample. Shutdown, continuation, expiration and abandonment checks keep their lock and values. No wait changes.

#### r1-73 · `ControllerStress.TriggerSelectorDriverRefusalSkipsMode`

Line 528 · comments · Code lines 0 · Comment lines -2

Both selector tests state their expected outcome in their names and check it in the log and mode assertions.

1. Delete the comments above `TriggerSelectorDriverRefusalSkipsMode` and `TriggerSelectorTimeoutContinues`.

Both scripts, mode reads, write counts, ordering and error checks remain. Only comments change, so stress timing and Q16 stay unchanged.

#### r1-74 · `ControllerStress.ShutdownFalseWedgeStopsStream`

Line 617 · comments · Code lines 0 · Comment lines -2

The applied timeout and the forced starting state already distinguish the two wedge cases.

1. Remove the comments above `ShutdownFalseWedgeStopsStream` and `ShutdownTrueWedgeKeepsLastError`.

Both fake states and both shutdown paths still require two stops and the original error records. Only comments change, so stress timing and Q16 stay unchanged.

#### r1-75 · `run_cold_start_failure`

Line 696 · comments · Code lines 0 · Comment lines -1

The script and zero-stop expectation already explain the failure condition.

1. Delete the spurious stop explanation above `run_cold_start_failure`.

The two scripted timeouts, watcher join and zero-stop check remain. Only comments change, so stress timing and Q16 stay unchanged.

#### r1-76 · `run_cold_start_failure`

Line 711 · reduction · Code lines 0 · Comment lines 0

Three conditional expressions turn boolean observations into counter increments inside the watcher loop.

1. Use `lease_seen += static_cast<int>(status.leases > 0U)`.
2. Apply the same conversion to the existing outage and wedge comparisons.
3. Keep all three separate counts.

Each true sample still adds one. All zero checks retain their messages. The watcher still reads once per iteration and joins before inspection. Q16 excludes stress.

#### r1-77 · `ControllerStress.ColdStartFailureMatrix`

Line 741 · best-practice · Code lines 0 · Comment lines 0

The slow read factory copies a temporary error from a const reference into its returned closure.

1. Accept `Error error` by value in `slow_failing_read`.
2. Return a lambda with the capture `error = std::move(error)`.
3. Keep the script call inside the closure.

Both callers supply temporaries. Each closure still owns the full error and scripts the same delayed read. The matrix checks and 20 ms pause stay intact.

The model is `driver_error` in `src/venimapping_camera/src/gateway_support/gateway_errors.cpp`.

#### r1-78 · `ControllerStress.ColdStartFailureMatrix`

Line 758 · duplication · Code lines -1 · Comment lines 0

The readback and start rows use identical driver -3 predicates.

1. Define `const auto not_found = [](const Expected<Feed>& result) { return is_driver(result, fakes::kVmbErrorNotFound); }` before the table.
2. Use `not_found` for both `failed_as_expected` fields.
3. Format the lambda across lines.

Both rows still require a driver error with code -3. They retain distinct scripts, traces, retry counts and waits. Q16 excludes stress.

#### r1-79 · `kChaosRoundLimit`

Line 789 · comments · Code lines 0 · Comment lines -2

The churn comment restates the duration. Only the reason for the 20 s round limit matters.

1. Delete the wall time note above `kChaosChurn`.
2. Replace the round estimates with `// Allow sanitizer overhead and the extra quiet phase within each round.`

The 150 ms churn, quiet phase and 20000 ms bound stay intact. Only comments change, so stress timing and Q16 stay unchanged.

**Constraint**

The limit must cover the sanitizer run and the quiet phase.

#### r1-80 · `ChaosRound::ChaosRound`

Line 805 · comments · Code lines 0 · Comment lines -5

The counters repeat the field names. The live count order already appears above `leave_live_count`. Only the sequence rule needs a local explanation.

1. Remove the notes on `shut_down`, `leases_over_two` and `live_feeds`.
2. Above `image_mutex`, keep `// Release precedes the next cutoff, so two image leases must never return one sequence.`

Release accounting still precedes close. The mutex still protects duplicate detection and insertion. Only comments change, so stress timing and Q16 stay unchanged.

**Constraint**

The release precedes the next cutoff read. Equal sequences expose overlapping leases.

#### r1-81 · `open_chaos_feed`

Line 848 · structure · Code lines +3 · Comment lines 0

The capacity distribution interrupts the open path with nested branches for two deliberately invalid values.

1. Add `[[nodiscard]] std::size_t chaos_capacity(int roll) noexcept` here.
2. For zero, return `0U`.
3. For 15, return `5U`.
4. Otherwise return `static_cast<std::size_t>(1 + roll % 4)`.
5. Use `.capacity = chaos_capacity(pick(random, 0, 15))` before the deadline draw.
6. Remove the local roll and capacity block.

The same draw maps 0 and 15 to invalid capacities and 1 through 14 to the original sequence. No draw, gate, assertion or churn duration changes.

**Benefit**

The helper isolates the two invalid inputs and leaves the distribution beside the option it controls.

#### r1-82 · `open_chaos_feed`

Line 861 · logic · Code lines +1 · Comment lines 0

A success branch nests the duplicate-feed check and the replacement of the old slot.

1. After the post-shutdown check, return on `!opened`.
2. Unindent the successful path.
3. Use `round.live_feeds.fetch_add(1) > 0` for the duplicate test.
4. Keep the increment before `leave_live_count`, assignment and `slot.live = true`.

The previous count exceeds zero exactly when the incremented count exceeds one. Failed opens leave the slot unchanged. Atomic order and stress duration stay intact.

**Benefit**

The early return puts the duplicate-feed check at top level and shows that a failed open preserves the old slot.

The model is `VimbaXCameraGateway::call_checking_driver_error` in `src/venimapping_camera/src/vimbax_camera_gateway.cpp`.

#### r1-83 · `chaos_get_image`

Line 878 · logic · Code lines +1 · Comment lines 0

The image success branch adds nesting around the lock and duplicate sequence check.

1. After checking `closed_before`, return on `!image`.
2. Unindent the sequence lookup and append.
3. Use `std::ranges::contains(round.image_seqs, seq)` for membership.
4. Keep the lock through `push_back`.

Failures still count after shutdown. Every success still compares against all earlier sequences under one mutex and records duplicates before appending. The churn limit stays fixed.

**Benefit**

The early return keeps the sequence lock and duplicate check on a single success path.

#### r1-84 · `churn_feeds`

Line 902 · structure · Code lines +6 · Comment lines 0

Cases two and three nest slot presence, pull selection and shutdown classification inside the loop and switch.

1. Extract `void take_chaos_feed(ChaosRound& round, FeedSlot& slot, std::mt19937& random, bool closed_before, bool wait)` here.
2. Return immediately for an empty `slot.feed`.
3. If `wait`, use the original timed take with one 0 to 10 ms draw.
4. Otherwise call `try_take`.
5. Keep the post-shutdown error check and counter.
6. Call the helper once for cases 2 and 3 with `operation == 2` last.

The same consumer pulls the same slot. Only timed pulls on present feeds advance the generator. The closure sample, counter, operation weights and churn time stay intact.

**Benefit**

Removing two nesting levels from the pull path reduces cognitive complexity in the main chaos switch.

#### r1-85 · `churn_feeds`

Line 925 · comments · Code lines 0 · Comment lines -2

The move and cleanup comments repeat the leave-before-close rule at `leave_live_count`.

1. Remove the comments on slot assignment and the final slot loop.
2. Keep the consumer binding rule.

All slot decrements still precede replacement, close or destruction on the consumer thread. Only comments change, so stress timing and Q16 stay unchanged.

#### r1-86 · `inject_faults`

Line 957 · reduction · Code lines -11 · Comment lines 0

Eleven fault rows spell out the same empty feature. Only two rows name a feature.

1. Set `std::string feature{}` in `ScriptedFault`.
2. Remove the eleven `.feature = {}` designators.
3. Keep both `PixelFormat` designators, all thirteen rows and their order.

Omitted fields use the empty string as before. The same indices select the same method, feature and result. No random draws or delays change.

#### r1-87 · `inject_faults`

Line 992 · comments · Code lines 0 · Comment lines -2

The connection rows identify the method. The claim that two stop faults wedge the rest of a round ignores later confirmation stops.

1. Delete the connection row label and the stop fault warning before the switch.

All fault weights, connection results, delays and random draws remain. Only comments change, so stress timing and Q16 stay unchanged.

#### r1-88 · `inject_faults`

Line 1010 · reduction · Code lines 0 · Comment lines 0

The switch introduces `fault` in an initializer and immediately repeats it as the condition.

1. Use `switch (const int fault = pick(random, 0, 19))`.
2. Keep the indexed default path and all delay branches.

The condition declares the same local integer and consumes one draw. All twenty outcomes keep their weights and timing. Q16 excludes stress.

#### r1-89 · `run_quiet_phase`

Line 1051 · comments · Code lines 0 · Comment lines -4

The helper repeats the poll paths in prose. The log precedes the worker state update, which explains the wait.

1. Delete the helper introduction and the comments on the wedge exit and extra poll.
2. Above the state wait, keep `// The fake logs the call before the worker publishes its new state.`
3. Retain the reason for two replies.

The same script, state predicate and two bounded call counts remain. Only comments change, so stress timing and Q16 stay unchanged.

**Constraint**

The log notification can precede the state update.

#### r1-90 · `run_quiet_phase`

Line 1073 · reduction · Code lines 0 · Comment lines 0

The initial `rig.status()` snapshot takes a lock and copies diagnostic strings. The first predicate call unconditionally overwrites it.

1. Initialize `StreamState state{}` before the state wait.
2. Keep the assignment from `rig.status().state` inside the predicate.
3. Keep the timeout check from r1-91.

`wait_for` always evaluates its predicate before the clock limit. Both the follow-up poll and its diagnostic use the last sample. No wait or plain test changes.

#### r1-91 · `run_quiet_phase`

Line 1074 · defect · Code lines 0 · Comment lines 0

The helper discards a bounded wait failure. A stale streaming state then bypasses the conditional poll assertion.

**Failure scenario**

The worker logs a silence check but stays in `kStreaming` for the full two seconds. The helper times out silently and accepts a missing transition.

1. Replace `static_cast<void>(wait_for(...))` with `EXPECT_TRUE(wait_for(...))` around the unchanged predicate.
2. Keep the last sampled state and both `wait_for_call_count` checks.
3. Keep the first predicate read when applying r1-90.

The same wait still runs with `kWaitLimit`. A timeout now fails the round without skipping later checks. All churn, quiet phases and joins remain. Q16 excludes stress.

#### r1-92 · `run_chaos_round`

Line 1091 · comments · Code lines 0 · Comment lines -5

The comments repeat the quiet branch and thread scopes. Only rounds without a quiet phase retain users after shutdown.

1. Delete the alternate round introduction and quiet branch note.
2. Delete the comments on the last sleep and final checks.
3. Above `users.clear()`, keep `// Join users before silence so no new frame or fault can interrupt the quiet phase.`
4. Keep the late image rationale.

The same user joins precede silence. Late calls and the 20 ms interval remain inside the thread scope. Only comments change, so stress timing and Q16 stay unchanged.

**Constraint**

Joining the users stops frame and fault injection before the quiet phase.

#### r1-93 · `run_chaos_round`

Line 1136 · structure · Code lines +4 · Comment lines 0

The round mixes thread ownership with ten final checks that require every user and watcher to finish.

1. Add `void expect_chaos_results(const ChaosRound& round)` here.
2. Move all eight counter checks and the final status snapshot and comparisons into it.
3. Call it after the thread scope closes.
4. Keep the late image check and 20 ms delay inside the scope.

Each round still reads the same atomic counters after all joins. Q8 follows the direct call. The same round thread retains the trace and limit. Q16 excludes stress.

**Benefit**

The helper separates post-join checks from checks that must run during concurrent calls.

#### r1-94 · `ControllerStress.RandomizedChaos`

Line 1152 · comments · Code lines 0 · Comment lines -1

`LimitedThread` already states the timeout action. The round constant explains the bound.

1. Remove the timeout narration above `round_thread`.

Each round still runs under its own trace with the same bounded join and fatal check. Only comments change, so stress timing and Q16 stay unchanged.

#### r1-95 · `run_get_image_shutdown_destroy`

Line 1173 · comments · Code lines 0 · Comment lines -6

The parity expressions, queue wait and deadline already describe each race. The gate must keep both requests pending until teardown.

1. Delete both parity notes.
2. Remove the warm subscription, pending queue and first result comments.
3. Replace the gate explanation with `// Hold the first start until teardown begins with the second request queued.`
4. Retain the pointer lifetime and strict outcome rules.

All 120 runs retain their queue and take barriers, teardown signal and strict result branch. Only comments change, so stress timing and Q16 stay unchanged.

**Constraint**

Pending runs must keep the first request active and the second queued through teardown entry.

#### r1-96 · `run_get_image_shutdown_destroy`

Line 1223 · duplication · Code lines 0 · Comment lines -1

Both destruction paths launch an optional shutdown and spin on the same status before reset. The subsequent gates and joins differ.

1. Add `void begin_shutdown(AcquisitionController& controller, std::optional<LimitedThread>& stopper)` here.
2. Emplace the thread with `[&controller] { controller.shutdown(); }`.
3. Wait with the original `spin_until` for `controller.status().state == StreamState::kShutDown`.
4. Preserve its diagnostic.
5. Call `begin_shutdown(*controller, stopper)` in the explicit branch here.
6. Keep the caller-owned optional and each existing join order.
7. Keep one copy of the pinning comment in the helper.
8. In `tear_down`, call `begin_shutdown(*rig.controller, stopper)` in the explicit branch.
9. Remove the unused pointer local there.

The shutdown thread pins the block before reset. Both callers keep their lifetime barriers, gate timing and bounded joins. Q16 excludes stress.

**Constraint**

The shutdown caller must pin the control block before reset.

#### r1-97 · `run_get_image_shutdown_destroy`

Line 1252 · structure · Code lines +4 · Comment lines 0

The final classification of two results adds another branch to a helper that already coordinates four race combinations.

1. Extract `void expect_image_race_results(const ImageRaceCall& first, const ImageRaceCall& second, bool require_closed)` here.
2. Move both presence assertions and all result expectations into it.
3. Use `if (require_closed)` for the strict second result.
4. Move its ordering comment with it.
5. Call this helper last with `first`, `second` and `pending && explicit_shutdown`.

All joins precede the call. Fatal exits still end the run. Only the pending explicit path requires the second closure. The other paths still allow busy. Q16 excludes stress.

**Benefit**

The new boundary keeps every result access after joins and isolates the strict outcome from teardown.

#### r1-98 · `expect_silence_threshold`

Line 1284 · comments · Code lines 0 · Comment lines -3

The worker measures silence from admission or the last frame. The return time only starts the test measurement. The stop comparison explains the remaining setup.

1. Above the callback, keep `// The frame precedes the reply, so the return time only estimates the silence start.`
2. Delete the overflow and corrective stop explanations.

The callback still injects before reply. The clamped interval and ordered stop check remain. Only comments change, so stress timing and Q16 stay unchanged.

**Constraint**

The caller samples the clock after the worker injects the last frame.

#### r1-99 · `expect_silence_threshold`

Line 1300 · defect · Code lines -1 · Comment lines 0

The helper rounds elapsed time down before applying the late margin. It can accept a silence event beyond its stated upper limit.

**Failure scenario**

At 30 Hz the threshold is 250 ms. A 500.7 ms observation becomes 500 ms and passes despite exceeding the 250 ms late margin.

1. Use `const auto elapsed = SteadyClock::now() - opened_at`.
2. Compare durations with `EXPECT_GE(elapsed, expected - kTolerance)` and `EXPECT_LE(elapsed, expected + kSilenceLateMargin)`.
3. Keep both messages and the original call wait.

Both bounds stay inclusive at their exact values. No margin, quiet time, clock sample, poll or loop changes. Q16 excludes stress.

#### r1-100 · `ControllerStress.SilenceThresholdScaling`

Line 1316 · comments · Code lines 0 · Comment lines -1

The table repeats the floor and the two scaled values. The launch loop already shows concurrent rigs.

1. Above the table, keep `// Section 8 uses the greater of 250 ms and five frame periods.`
2. Remove the parallel launch narration.

All five rates keep independent rigs, concurrent launches and doubled join limits. Only comments change, so stress timing and Q16 stay unchanged.

**Constraint**

The 250 ms floor applies at the two higher rates.

#### r1-101 · `kRaceStep`

Line 1342 · comments · Code lines 0 · Comment lines 0

The comment claims that one run waits exactly 20 ms. Multiples of three from 0 through 33 skip 20.

1. Replace the line above `kRaceStep` with `// Offsets of 18 and 21 ms bracket the 20 ms linger.`

The twelve offsets and both deadline paths keep their waits, stop checks and race counts. The plain target does not use them.

**Constraint**

The two nearest scheduled offsets straddle the 20 ms deadline.

#### r1-102 · `race_offset`

Line 1345 · duplication · Code lines -13 · Comment lines -1

Both linger paths duplicate opening, release, offset and the mandatory stop wait. Two small functions then recompute the same offset.

1. Add `void release_for_linger(Rig& rig, std::chrono::milliseconds offset)` here.
2. Move the shared start, scoped feed and fatal open check into it.
3. Follow them with the zero-lease wait from r1-20 and the offset sleep.
4. For `offset > kRaceLinger`, keep the fatal stop wait and message.
5. Keep the release timing comment above the zero-lease wait.
6. In each caller compute `const auto offset = kRaceStep * run`.
7. Call `ASSERT_NO_FATAL_FAILURE(release_for_linger(rig, offset))` after any callback setup.
8. Use `offset > kRaceLinger` for the two-start requirement.
9. Remove `race_offset`, `after_linger` and the comment above `after_linger`.

Both paths keep twelve offsets, the destruction scope and the zero-lease barrier. Fatal failures stop the calling path. Late runs still wait for the stop before competing. Q16 excludes stress.

#### r1-103 · `tear_down`

Line 1356 · comments · Code lines 0 · Comment lines -1

The callers choose explicit shutdown separately. The helper receives a flag and has no run count.

1. Delete the half-run description above `tear_down`.

The explicit branch still waits for shutdown status before destruction. Both joins and the stopped check remain. Only comments change, so stress timing and Q16 stay unchanged.

#### r1-104 · `run_linger_vs_request`

Line 1375 · comments · Code lines 0 · Comment lines -3

The scenario label and final comments repeat the helper name and the ordered start checks.

1. Remove the scenario 1 heading and the comments on final idle and warm attachment.
2. Keep the warm frame producer rationale.

Both request kinds still run at twelve offsets. Late runs require two starts with the stop before the second. Only comments change, so stress timing and Q16 stay unchanged.

#### r1-105 · `run_linger_vs_shutdown`

Line 1432 · comments · Code lines 0 · Comment lines -2

The helper name and exact one-stop assertion already describe the competing shutdown.

1. Remove the scenario 2 heading and the final stop description.

All twelve offsets, the expiry barrier and the exact one-stop expectation remain. Only comments change, so stress timing and Q16 stay unchanged.

#### r1-106 · `run_shutdown_in_outage`

Line 1451 · comments · Code lines 0 · Comment lines -1

The scenario label repeats the helper name and `in_call` branch.

1. Remove the scenario 3 heading above `run_shutdown_in_outage`.

Both outage paths keep their state wait, shutdown selection and single-stop check. Only comments change, so stress timing and Q16 stay unchanged.

#### r1-107 · `run_shutdown_in_outage`

Line 1463 · defect · Code lines +1 · Comment lines 0

The second connection call can finish before the helper registers the delay. The fake then delays call three instead.

**Failure scenario**

The test pauses for 260 ms after observing outage. The first poll completes. The second log entry immediately satisfies the wait and teardown runs between polls.

1. In the in-call branch, arm the existing delay.
2. Immediately require `ASSERT_EQ(count_entry(rig.gateway_calls(), "connection_status"), 1U)`.
3. Keep the existing second-call wait and teardown.

The precondition rejects ambiguous setup if the second entry already exists. A late observer can fail this check. Both paths retain their waits and assertions. Q16 excludes stress.

**Benefit**

The precondition catches a stale log before it can stand in for the delayed poll.

#### r1-108 · `run_shutdown_in_wedge`

Line 1470 · comments · Code lines 0 · Comment lines -4

The active state assertion, branch waits and log counts already describe the wedge scenarios.

1. Remove the scenario 4 heading, applied timeout description and first poll narration.
2. Above the log, keep `// After reconciliation, confirmation and shutdown share one remaining stop.`

The applied timeout still leaves the fake active. Both branches retain their waits, two stops and one start. Only comments change, so stress timing and Q16 stay unchanged.

**Constraint**

Shutdown must skip its stop when confirmation already succeeded.

#### r1-109 · `run_shutdown_in_wedge`

Line 1483 · defect · Code lines +4 · Comment lines 0

The poll delay follows wedge entry. The confirmation delay follows the change script. Both waits can match an entry that preceded setup.

**Failure scenario**

The test pauses for 550 ms after scripting false. Both polls and confirmation finish before delay registration. Teardown can pass without touching the delayed call.

1. In the poll path, arm the `kBlockedCall` connection delay and queue false before `rig.start()`.
2. In the confirmation path, arm the stop delay after the active stream assertion.
3. Then queue false in that branch.
4. Preserve the first poll wait and second stop wait in their respective branches.
5. Remove the old common false script and late delay calls.

No cold read uses connection status. The first stop still reconciles without delay. The next false then true triggers confirmation. Both 200 ms windows and log checks stay. Q16 excludes stress.

**Benefit**

Installing each delay before its trigger prevents an earlier call from satisfying its entry wait.

#### r1-110 · `StallPoint`

Line 1501 · comments · Code lines 0 · Comment lines -2

The scenario number and prose repeat the expected suffix of each stall row.

1. Remove the scenario 5 heading.
2. Above `after`, keep `// Only an unconfirmed stream needs a shutdown stop after the blocked call.`

The stop and readback rows still require empty suffixes. The restart row still permits only the shutdown stop. Only comments change, so stress timing and Q16 stay unchanged.

**Constraint**

The shutdown check point prevents another recovery call.

#### r1-111 · `run_shutdown_in_stall`

Line 1518 · defect · Code lines +3 · Comment lines 0

The helper arms its delay on the test thread after opening the feed. A completed stall can satisfy the entry, state and suffix checks.

**Failure scenario**

The test pauses for 400 ms after cold open in the restart row. The stall restart finishes first. Shutdown still supplies the expected stop and the test passes.

1. Before `rig.start()`, install a one-shot `on_stream_start` callback with capture `[&rig, arm = point.arm]`.
2. Call `rig.gateway.on_stream_start({})` and then `arm(rig)` inside it.
3. Remove the later `point.arm(rig)`.
4. Keep the original waits, teardown and exact suffix check.

The fake already consumed the cold start delay before calling the callback outside its lock. All three target calls still use 200 ms. Q16 excludes stress.

**Benefit**

A one-shot worker callback arms the next stall call before silence processing can begin.

#### r1-112 · `ControllerStress.RecoveryLingerShutdownRace`

Line 1548 · comments · Code lines 0 · Comment lines -1

The approximate stall time does not control the matrix. Each row waits for its own log entry.

1. Delete the approximate silence time above the stall matrix.

All three stall entries retain their occurrence numbers, delays, teardown choices and exact suffixes. Only comments change, so stress timing and Q16 stay unchanged.

## Expected line changes

| Main file | Findings | Code lines | Comment lines |
|---|---:|---:|---:|
| `controller_test_support.hpp` | 10 | -25 | -5 |
| `controller_test_support.cpp` | 6 | -9 | 0 |
| `controller_leases_deadlines_test.cpp` | 12 | +2 | -20 |
| `controller_recovery_test.cpp` | 24 | +3 | -37 |
| `controller_lifecycle_test.cpp` | 7 | -11 | -6 |
| `acquisition_controller_stress_test.cpp` | 53 | +6 | -58 |
| **Total** | **112** | **-34** | **-126** |

The estimates give 3,150 code lines and 78 comment lines. This removes 61.8% of comment lines against the 35% target. Estimated density falls from 0.064 to 0.025 comment lines per code line. The reference density is 0.020.

## Checklist and reference conflicts

No conflict required a different recommendation. The reference uses one-line conversions where a function names a domain operation. The same reasoning keeps the gate, binding and bounded join helpers.

## Deferred findings

### r1-d1 · defect

`src/venimapping_camera/test/controller_leases_deadlines_test.cpp`, line 403

`Controller.ExpiredDuringMatch` accepts a last poll after the 350 ms limit in section 11.

A poll at 350.8 ms becomes 350 ms after `duration_cast`. The inclusive comparison passes. The test body owns this comparison. Only private helper defects qualify for this pass.

### r1-d2 · design

`src/venimapping_camera/test/controller_leases_deadlines_test.cpp`, line 125

Section 11 requires no further feature call for the expired request in `Controller.ExpiredDuringReadback`.

An extra `enum_get PixelFormat` immediately after `Width` passes the next-entry check. The filtered log hides the next subscription boundary. Both stream counts can still match. Checking the full interval would change the test body.

### r1-d3 · defect

`src/venimapping_camera/test/controller_recovery_test.cpp`, line 333

`Controller.WedgePollErrorKeepsWedge` can reject two correctly spaced polls when the observer runs late.

Section 11 requires a timeout followed by true. If the caller resumes 60 ms after wedge entry, a confirmation at 500 ms measures only 440 ms. That fails the 450 ms minimum. The case samples `wedged_at` after `enter_wedge` returns. Changing the time origin would change the test body.
