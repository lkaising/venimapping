# Round 2 reduction audit

## Round 1 verdicts

All 51 applied fixes kept their behavior and both frozen interfaces. Round 1 had no defect-fix record. The runner skipped that stage.

The source commits were `3fc0ccb` for the fixes, `956545e` for the formatter repair, and `2786f98` for static fixes. Locations below refer to the run base.

| Finding | Verdict | Base location | Evidence at the checkpoint |
|---|---|---|---|
| r1-1 | kept | `acquisition_controller.hpp:22` | The header diff removes three path comments. The same three detail classes remain forward declared in the same namespace. |
| r1-2 | kept | `acquisition_controller.hpp:30` | Pixel format, size, exposure, capacity, deadline and status retain their types, order and initializers. The edits affect option documentation only. |
| r1-3 | kept | `acquisition_controller.hpp:87` | Both move declarations, the private Feed constructor, its friendship and both shared pointers match the base. The first-pull note cites section 7. |
| r1-4 | kept | `acquisition_controller.hpp:126` | The lifecycle comments changed. All controller methods, attributes, friends and fields match the base. The shorter start comment overstates when callers wait. |
| r1-5 | kept | `acquisition_controller.cpp:29` | deadline_after still samples once, returns now for nonpositive input, saturates at room, and adds smaller positive timeouts. Its private noexcept covers clock and integer operations. |
| r1-6 | kept | `acquisition_controller.cpp:64` | validate still checks the gate before configured format membership and rejects nonzero linger last. It returns the same codes and formatted values. |
| r1-7 | kept | `acquisition_controller.cpp:97` | The four internal section dividers disappeared. The surrounding functions retain their order. The file banner remains. |
| r1-8 | kept | `acquisition_controller.cpp:108` | StreamSession explicitly deletes copying and moving. As an Impl member it disables the same operations implicitly. Member destruction still runs in reverse declaration order. |
| r1-9 | kept | `acquisition_controller.cpp:114` | The local control owner still spans post_request and leaves scope before the caller waits. The failed-post path still returns kFeedClosed. |
| r1-10 | kept | `acquisition_controller.cpp:169` | Both worker bodies call run on the same session. The controller cannot move, and destruction during start is forbidden. Shutdown joins before impl_ destruction. Launch refusal still bypasses the hook. |
| r1-11 | kept | `acquisition_controller.cpp:184` | The local shared pointer still owns the control block throughout shutdown, including a join or a wait for another join owner. |
| r1-12 | kept | `acquisition_controller.cpp:210` | The defaulted move constructs subscription_ then link_ from their matching source members. Both source pointers become empty. Neither move calls release. |
| r1-13 | kept | `control_block.hpp:21` | The header retains one control mutex and both condition variables. The lock order still places the request mutex last. The helper declarations retain their lock boundaries. |
| r1-14 | kept | `control_block.hpp:92` | Only wedged_error used the removed private declaration. Its replacement obtains both diagnostic fields through the existing locked status reader. |
| r1-15 | kept | `control_block.hpp:104` | Lock still denotes unique_lock<std::mutex>. The field remains a mutable std::mutex, and each call locks the same object. |
| r1-16 | kept | `control_block.cpp:40` | Only the line break changed. The thread captures the same moved callbacks under mutex_, before publication of worker_id_ and kStarting. |
| r1-17 | kept | `control_block.cpp:302` | Both readers copy reported_ under mutex_. The replacement masks only state during shutdown. The sole former caller reads last_error and last_reconciliation. |
| r1-18 | kept | `control_block.cpp:67` | The predicate tests recorded initialization under mutex_ before sleeping and after each wake. Commit 2786f98 records the flag and optional error together. Error wins after join. Success in kStarting enters kRunning. Success during shutdown returns kFeedClosed after the stop wait. |
| r1-19 | kept | `control_block.cpp:20` | The diff removes narration around the existing critical sections. Posting still enqueues and notifies while locked. The join owner still unlocks before joining. The queue closes with the init error or pre-start shutdown under mutex_. The ID reuse window in r2-10 also exists at the run base. |
| r1-20 | kept | `lease_link.hpp:31` | The executable declarations keep both pointer types and the atomic flag. release still closes before its exchange. The shortened class comment misidentifies the weak pointer target. |
| r1-21 | kept | `lease_link.hpp:50` | The private declaration now matches the noexcept definition. On the supported libstdc++, the mutex and condition variable constructors are noexcept. |
| r1-22 | kept | `lease_link.hpp:80` | finish adds a private method after the request fields. The stress seam still constructs RequestState and reads outcome under its leaf mutex. |
| r1-23 | kept | `lease_link.cpp:27` | kGetImage still selects its original busy text. kFeed and the previous switch fallback select the feed text. Both paths use kRequestBusy. |
| r1-24 | kept | `lease_link.cpp:48` | The definition still initializes kind, capacity and deadline. Default construction of the synchronization members and empty result cannot throw on the specified library. |
| r1-25 | kept | `lease_link.cpp:55` | A timed-out predicate sets kAbandoned under the lock. Caller or worker abandonment returns the same deadline error. A delivered result still moves to the caller. |
| r1-26 | kept | `lease_link.cpp:72` | finish ignores a terminal request, abandons a late pending request, or stores the feed or error and marks delivery. Only a pending transition notifies. The leaf lock ends before notification and destruction of any undelivered feed, including on early return. |
| r1-27 | kept | `lease_link.cpp:107` | An abandoned request returns kExpired. Before the deadline the other outcomes return kContinue. At expiry only pending changes and notifies after unlock. Delivered returns kExpired without notification. |
| r1-28 | kept | `lease_link.cpp:46` | check_point still checks shutdown first. A null recovery request continues otherwise. A live request still checks its deadline under its mutex. |
| r1-29 | kept | `stream_session.hpp:72` | The private declaration serves two shutdown sites and one failure-recovery site. Commit 2786f98 changed its result representation. Each call still makes exactly one stop. |
| r1-30 | kept | `stream_session.hpp:86` | The two removed declarations belonged to private wrappers. sync_profile retains its check callback. handle_request retains the one locked state-and-count publication. |
| r1-31 | kept | `stream_session.hpp:90` | The declaration wraps the same attempt reference and by-value ReadbackStop across three lines. Error propagation still calls the same definition. |
| r1-32 | kept | `stream_session.hpp:17` | StreamSession retains worker-only state, the corrective-error flag and the admission timestamp. The diff removed comments without changing field initializers or synchronization. |
| r1-33 | kept | `stream_session.cpp:80` | failed still constructs an unexpected StartFailure with kContinue and the moved Error. Only the expression layout changed. |
| r1-34 | kept | `stream_session.cpp:137` | A confirmed shutdown skips the stop. Wedged shutdown makes one confirmation and preserves last_error. Other shutdown failures reconcile once except driver -3. Recovery records the first error first. Driver -3 skips reconciliation. Success clears last_reconciliation and chooses faulted or idle by lease presence. Failure records the stop error and wedges. Commit 2786f98 preserves these branches with optional<Error>. |
| r1-35 | kept | `stream_session.cpp:250` | any_of still stops on the first equal lease kind. Empty and other-kind sets pass. Neither predicate reads the release flag. |
| r1-36 | kept | `stream_session.cpp:288` | The final-reading failure moves its diagnostic to the same unexpected return before match polling. Success passes the same bit depth to admission. |
| r1-37 | kept | `stream_session.cpp:301` | The synchronous callback still captures this and the same attempt by reference. After preparation, insertion still precedes one locked publication of state and lease count. |
| r1-38 | kept | `stream_session.cpp:524` | erase_if still loads each release flag. Zero erasures return immediately. Otherwise the worker publishes the new count and runs last-release handling only at zero leases. |
| r1-39 | kept | `stream_session.cpp:568` | wedged_error reads the same error pair from one locked snapshot. A concurrent shutdown can mask its state, a field the diagnostic never uses. |
| r1-40 | kept | `stream_session.cpp:28` | The comment edits leave the poll bounds, admission timestamp, stop flag and state publications intact. Recovery uses the worker lease set. The caller still receives the shutdown override. |
| r1-41 | kept | `profile_readback.hpp:81` | The deleted declaration served one local formatter. Commit 956545e restored unambiguous lookup for its replacement. The private header exposes the remaining helpers to the same callers. |
| r1-42 | kept | `profile_readback.hpp:83` | The private functions now borrow the caller's string and vector through views. Neither stores a view. Both lengths and element order survive conversion. |
| r1-43 | kept | `profile_readback.hpp:28` | The header diff leaves the tolerance, report fields, callback type and write sequence intact. Only comments changed for this finding. |
| r1-44 | kept | `profile_readback.cpp:34` | Each of eight calls still checks first. False stops without a gateway call. A gateway failure preserves its Error and prevents later calls. Selector success stores no value. Seven getters fill the same fields in order. |
| r1-45 | kept | `profile_readback.cpp:93` | Commit 956545e renamed the wrapped mismatch helper to diff_text. The same three parameter types and format string produce each diagnostic. |
| r1-46 | kept | `profile_readback.cpp:98` | All seven switch arms still pair the same feature name with its read and expected values. The unknown fallback still says `unknown differs`. Commit 956545e fixes lookup for the two string-valued pairs. |
| r1-47 | kept | `profile_readback.cpp:275` | Membership still compares full strings. Formatting visits each span element in order, preserves empty elements, and puts delimiters only between adjacent elements. |
| r1-48 | kept | `profile_readback.cpp:21` | The selector call still records its error before checking the domain. Driver refusal skips TriggerMode. Gateway failure reaches the next checkpoint and may write TriggerMode. |
| r1-49 | kept | `controller_test_access.hpp:16` | The seam diff contains comments only. The setter still precedes thread creation in its contract. queued_requests still reads the queue size under the control mutex. |
| r1-50 | kept | `stream_formats.hpp:23` | The two-entry gate still maps Mono8 to 8 and Mono12 to 12. Other inputs still return nullopt. The comment now limits its claim to this camera. |
| r1-51 | kept | `CMakeLists.txt:110` | Only comments changed in the acquisition block. The deferred link check, exports, private include paths and both test registrations retain their arguments, including 300 and 900 seconds. |

## Audit measurements

At checkpoint `6c23894`, the production group had 1,618 code lines, 75 comment lines, 742 comment words and cognitive complexity 174. The reference had 19 comment lines in 958 code lines.

The CMake group had 130 code lines, three comment lines and 28 comment words. The runner measures cognitive complexity only for production. Base CMake lines 109 through 171 correspond to checkpoint lines 109 through 166.

Line numbers below refer to the checkpoint. Each estimate includes companion edits in other files. The function tables also identify those edits. All proposals retain the declarations in both frozen headers.

## src/venimapping_camera/include/venimapping_camera/acquisition_controller.hpp

| Line | Function or declaration | Finding |
|---:|---|---|
| 19 | `AcquisitionController forward declaration` | no finding |
| 21 | `detail forward declarations` | no finding |
| 28 | `AcquisitionProfile` | r2-1 |
| 41 | `ControllerOptions` | r2-2 |
| 47 | `FeedOptions` | r2-3 |
| 54 | `StreamState` | no finding |
| 66 | `ControllerStatus` | r2-4 |
| 75 | `Feed` | r2-45 |
| 77 | `Feed::Feed(Feed&&)` | no finding |
| 78 | `Feed::operator=(Feed&&)` | no finding |
| 79 | `Feed::Feed(const Feed&)` | no finding |
| 80 | `Feed::operator=(const Feed&)` | no finding |
| 81 | `Feed::~Feed` | no finding |
| 84 | `Feed::take` | no finding |
| 85 | `Feed::try_take` | no finding |
| 87 | `Feed::close` | no finding |
| 88 | `Feed::stats` | no finding |
| 93 | `Feed::Feed(subscription, link)` | no finding |
| 102 | `AcquisitionController` | r2-46 |
| 105 | `AcquisitionController::WorkerInit` | no finding |
| 108 | `AcquisitionController::create` | no finding |
| 113 | `AcquisitionController::AcquisitionController(const AcquisitionController&)` | no finding |
| 114 | `AcquisitionController::AcquisitionController(AcquisitionController&&)` | no finding |
| 115 | `AcquisitionController::operator=(const AcquisitionController&)` | no finding |
| 116 | `AcquisitionController::operator=(AcquisitionController&&)` | no finding |
| 119 | `AcquisitionController::~AcquisitionController` | no finding |
| 122 | `AcquisitionController::start` | r2-5 |
| 125 | `AcquisitionController::shutdown` | no finding |
| 128 | `AcquisitionController::feed_open` | r2-6 |
| 131 | `AcquisitionController::status` | no finding |
| 138 | `AcquisitionController::AcquisitionController(impl)` | no finding |

### r2-1 · AcquisitionProfile

Line 27. Category `comments`. Expected change 0 code lines and -2 comment lines.

Three lines describe profile correction, the selector and the format gate. The first and third repeat section 8.

1. Replace line 27 with `// See design section 8 for the FrameStart selector and the driver format gate.`
2. Delete lines 32 and 37.

The citation retains both camera constraints. Validation and all profile declarations keep their current definitions.

### r2-2 · ControllerOptions::linger

Line 43. Category `comments`. Expected change 0 code lines and 0 comment lines.

The comment describes last-release timing and names a future implementation dependency. Callers need the accepted value.

1. Replace line 43 with `// Step 5 accepts only zero linger (design sections 8 and 13).`

validate already rejects every nonzero duration. The field type and its zero initializer stay in the frozen header.

### r2-3 · FeedOptions

Line 48. Category `comments`. Expected change 0 code lines and -1 comment lines.

Two field comments give limits that fit beside one reference to the request contract.

1. Replace line 48 with `// Capacity 1 to 4. The deadline starts at call entry (design section 8).`
2. Delete line 50.

The comment still gives the capacity range and the clock origin. Both fields retain their defaults and types.

### r2-4 · ControllerStatus

Line 65. Category `comments`. Expected change 0 code lines and 0 comment lines.

The status comment lists four facts the next five member names already show.

1. Replace line 65 with `// Status and error rules follow design sections 8 and 9.`

The citation points to error precedence and shutdown masking. The status layout and snapshot code stay intact.

### r2-45 · Feed

Line 74. Category `comments`. Expected change 0 code lines and 0 comment lines.

The class comment repeats the deleted copy operations. Its sole-owner wording also overlooks the temporary owner during shutdown.

1. Replace line 74 with `// Sole persistent subscription owner. A Feed may outlive its controller (design section 8).`

The wording identifies the persistent owner and allows the weak-pointer lock in shutdown. The constructor, move operations, shared pointers and friendship stay intact.

### r2-46 · AcquisitionController

Line 100. Category `comments`. Expected change 0 code lines and -1 comment lines.

Two adjacent comments can state both the worker-thread rule and the caller's port lifetime contract in one line.

1. Replace lines 100 and 101 with `// The worker calls both ports. Keep both alive until controller destruction (design section 8).`

The constructor still takes references and starts no worker. Both the gateway and FrameSource must outlive their use by the controller.

### r2-5 · AcquisitionController::start

Line 121. Category `comments`. Expected change 0 code lines and 0 comment lines.

The comment says an error waits for worker exit. A second call during kRunning returns kInvalidArgument immediately.

1. Replace line 121 with `// Worker initialization and overlapping shutdown follow design section 8.`

The section gives both launch refusal and the post-init join rules. This corrects the summary without touching the frozen declaration.

### r2-6 · AcquisitionController::feed_open

Line 127. Category `comments`. Expected change 0 code lines and 0 comment lines.

The header repeats the phase limit, wait rule and calling-thread rule in one line.

1. Replace line 127 with `// Any thread. See design sections 8 and 9 for deadlines and refusals.`

The citation covers both the busy and shutdown outcomes. The method still takes the same FeedOptions reference.

## src/venimapping_camera/src/acquisition_controller.cpp

| Line | Function or declaration | Finding |
|---:|---|---|
| 29 | `deadline_after` | no finding |
| 44 | `invalid_option` | no finding |
| 49 | `validate` | r2-37 |
| 93 | `AcquisitionController::Impl::Impl` | no finding |
| 99 | `AcquisitionController::Impl::open` | no finding |
| 118 | `AcquisitionController::Impl::session` | r2-7 |
| 121 | `AcquisitionController::create` | no finding |
| 133 | `AcquisitionController::AcquisitionController` | no finding |
| 138 | `AcquisitionController::~AcquisitionController` | no finding |
| 145 | `AcquisitionController::start` | no finding |
| 159 | `AcquisitionController::shutdown` | no finding |
| 166 | `AcquisitionController::feed_open` | no finding |
| 171 | `AcquisitionController::status` | no finding |
| 176 | `Feed::Feed(subscription, link)` | no finding |
| 182 | `Feed::Feed(Feed&&)` | no finding |
| 184 | `Feed::operator=(Feed&&)` | no finding |
| 197 | `Feed::~Feed` | no finding |
| 202 | `Feed::take` | no finding |
| 211 | `Feed::try_take` | no finding |
| 220 | `Feed::close` | no finding |
| 227 | `Feed::stats` | r2-8 |
| 237 | `ControllerTestAccess::set_before_init_wait` | no finding |
| 243 | `ControllerTestAccess::queued_requests` | no finding |

### r2-7 · AcquisitionController::Impl::session

Line 117. Category `comments`. Expected change 0 code lines and -1 comment lines.

The member repeats the worker-only rule stated on the StreamSession class itself.

1. Delete line 117 above the session member.

The class comment remains beside all worker-only state. The pin in open and the worker capture in start keep their scopes.

### r2-8 · Feed::stats

Line 229. Category `reduction`. Expected change -3 code lines and 0 comment lines.

The null branch and the final return choose between two values of the same stats type.

1. Replace lines 229 through 232 with `return subscription_ ? subscription_->stats() : FrameSubscriptionStats{};`

A live subscription receives exactly one virtual call. A moved-from feed still returns value-initialized stats. Neither branch mutates either pointer.

## src/venimapping_camera/src/acquisition_support/control_block.hpp

| Line | Function or declaration | Finding |
|---:|---|---|
| 28 | `ControlBlock::Wake` | no finding |
| 34 | `ControlBlock::ControlBlock()` | r2-9 |
| 35 | `ControlBlock::ControlBlock(const ControlBlock&)` | r2-9 |
| 36 | `ControlBlock::ControlBlock(ControlBlock&&)` | r2-9 |
| 37 | `ControlBlock::operator=(const ControlBlock&)` | r2-9 |
| 38 | `ControlBlock::operator=(ControlBlock&&)` | r2-9 |
| 39 | `ControlBlock::~ControlBlock` | r2-9 |
| 41 | `ControlBlock::launch_worker` | no finding |
| 42 | `ControlBlock::record_init_result` | no finding |
| 43 | `ControlBlock::await_init` | no finding |
| 44 | `ControlBlock::shutdown` | no finding |
| 45 | `ControlBlock::on_worker_thread` | no finding |
| 47 | `ControlBlock::post_request` | no finding |
| 48 | `ControlBlock::status` | no finding |
| 50 | `ControlBlock::post_release` | no finding |
| 51 | `ControlBlock::stop_requested` | no finding |
| 52 | `ControlBlock::queued_requests` | no finding |
| 53 | `ControlBlock::fail_pending` | no finding |
| 54 | `ControlBlock::close_and_fail` | no finding |
| 55 | `ControlBlock::wait_until` | no finding |
| 57 | `ControlBlock::set_state` | no finding |
| 58 | `ControlBlock::publish_leases` | no finding |
| 59 | `ControlBlock::publish_state_and_leases` | no finding |
| 60 | `ControlBlock::record_last_error` | no finding |
| 61 | `ControlBlock::record_reconciliation` | no finding |
| 62 | `ControlBlock::record_epoch` | no finding |
| 76 | `ControlBlock::is_stopping_or_stopped_locked` | no finding |
| 78 | `ControlBlock::stop_wait_locked` | no finding |
| 79 | `ControlBlock::close_and_fail_locked` | no finding |
| 80 | `ControlBlock::complete_all_locked` | no finding |
| 87 | `ControlBlock worker identity fields` | r2-10 |

### r2-9 · ControlBlock special members

Line 34. Category `reduction`. Expected change -6 code lines and 0 comment lines.

Six special-member declarations repeat the construction and destruction rules already imposed by the mutex and condition variables.

1. Delete lines 34 through 39 from ControlBlock.

The implicit default constructor initializes every member as before. The mutex forbids copying and moving. Destruction still follows reverse declaration order. No frozen type contains ControlBlock by value.

## src/venimapping_camera/src/acquisition_support/control_block.cpp

| Line | Function or declaration | Finding |
|---:|---|---|
| 20 | `ControlBlock::launch_worker` | r2-42, r2-10 |
| 45 | `ControlBlock::record_init_result` | no finding |
| 60 | `ControlBlock::await_init` | no finding |
| 85 | `ControlBlock::shutdown` | r2-10, r2-11 |
| 120 | `ControlBlock::on_worker_thread` | r2-10 |
| 126 | `ControlBlock::is_stopping_or_stopped_locked` | no finding |
| 131 | `ControlBlock::stop_wait_locked` | r2-10 |
| 147 | `ControlBlock::post_request` | no finding |
| 159 | `ControlBlock::status` | no finding |
| 169 | `ControlBlock::post_release` | no finding |
| 181 | `ControlBlock::stop_requested` | no finding |
| 187 | `ControlBlock::queued_requests` | no finding |
| 193 | `ControlBlock::fail_pending` | no finding |
| 199 | `ControlBlock::close_and_fail` | no finding |
| 205 | `ControlBlock::wait_until` | no finding |
| 224 | `ControlBlock::close_and_fail_locked` | no finding |
| 231 | `ControlBlock::complete_all_locked` | no finding |
| 239 | `ControlBlock::set_state` | no finding |
| 245 | `ControlBlock::publish_leases` | no finding |
| 251 | `ControlBlock::publish_state_and_leases` | no finding |
| 258 | `ControlBlock::record_last_error` | no finding |
| 264 | `ControlBlock::record_reconciliation` | no finding |
| 270 | `ControlBlock::record_epoch` | no finding |

### r2-42 · ControlBlock::launch_worker

Line 23. Category `reduction`. Expected change -4 code lines and 0 comment lines.

Three groups of lifecycle labels express two refusals. The class already has the locked predicate for the stop states.

1. Replace lines 23 through 32 with two braced guards.
2. If is_stopping_or_stopped_locked() succeeds, return feed_closed_error().
3. If lifecycle_ differs from Lifecycle::kCreated, return the existing duplicate-start error from line 28.

The first guard covers stopping and stopped. The second covers starting and running. Only created reaches the empty-init check. All decisions use the original mutex before thread creation.

Reference model `src/venimapping_camera/src/vimbax_camera_gateway.cpp, VimbaXCameraGateway::check_callable_from_this_thread`.

### r2-11 · ControlBlock::shutdown

Line 110. Category `duplication`. Expected change -1 code lines and 0 comment lines.

The kStarting and kRunning cases repeat the same locked stop wait and return as kStopping.

1. Replace lines 110 and 111 with `[[fallthrough]];` before the kStopping label.

Only the transitioning cases set kStopping and notify both condition variables. All three cases use one stop wait under the existing lock. The worker still returns before the switch.

### r2-10 · ControlBlock::stop_wait_locked, ControlBlock::on_worker_thread and ControlBlock::shutdown

Line 139. Category `defect`. Expected change 5 code lines and 0 comment lines.

join() ends the worker's ID lifetime before the join owner reacquires mutex_ and clears worker_id_. An unrelated thread can match that stale ID.

#### Failing sequence

After start returns, thread A calls shutdown and joins. Pause A after join returns and before lock.lock(). A newly created thread B reuses the worker ID and destroys the controller. In a debug build, on_worker_thread returns true and the destructor aborts. Calling shutdown on B also bypasses the kStopped wait.

1. Add `inline static thread_local const ControlBlock* active_worker_ = nullptr;` to the private ControlBlock fields.
2. Capture this in the launch_worker thread lambda.
3. Set active_worker_ to this on the new thread before invoking run(worker_init).
4. Keep that marker until thread exit, including thread-local destruction.
5. At lines 89 and 123 require both `active_worker_ == this` and the existing ID comparison.
6. Keep the ID publication, unlocked join, ID clear and kStopped notification in their current order.
7. Replace line 139 with `// A new thread can reuse this ID before the join owner regains mutex_.`

Each new thread starts with a null marker. A different controller worker carries its own control pointer. The real worker retains its self-join guard throughout exit. Both paths retain their original control lock. The marker adds no mutex, condition variable or public field.

The worker marker distinguishes a live worker from an unrelated thread that inherits its ID during the unlocked join interval.

## src/venimapping_camera/src/acquisition_support/stream_session.hpp

| Line | Function or declaration | Finding |
|---:|---|---|
| 20 | `StreamSession::StreamSession(gateway, frames, profile, control)` | no finding |
| 25 | `StreamSession::StreamSession(const StreamSession&)` | no finding |
| 26 | `StreamSession::StreamSession(StreamSession&&)` | no finding |
| 27 | `StreamSession::operator=(const StreamSession&)` | no finding |
| 28 | `StreamSession::operator=(StreamSession&&)` | no finding |
| 29 | `StreamSession::~StreamSession` | no finding |
| 31 | `StreamSession::run` | no finding |
| 34 | `StreamSession::StartFailure` | no finding |
| 43 | `StreamSession::StartAttempt` | r2-12 |
| 50 | `StreamSession::SyncedProfile` | r2-12 |
| 56 | `StreamSession::stopped` | no finding |
| 57 | `StreamSession::failed` | no finding |
| 59 | `StreamSession::serve` | no finding |
| 60 | `StreamSession::run_shutdown_steps` | no finding |
| 61 | `StreamSession::stop_for_shutdown` | no finding |
| 62 | `StreamSession::run_reconciliation_stop` | no finding |
| 63 | `StreamSession::handle_request` | r2-18 |
| 64 | `StreamSession::answer` | r2-26 |
| 65 | `StreamSession::refuse` | no finding |
| 66 | `StreamSession::prepare_stream` | no finding |
| 67 | `StreamSession::run_start_sequence` | no finding |
| 68 | `StreamSession::sync_profile` | no finding |
| 69 | `StreamSession::check_final_reading` | no finding |
| 71 | `StreamSession::wait_for_match` | no finding |
| 72 | `StreamSession::open_and_start` | no finding |
| 73 | `StreamSession::pass_check` | no finding |
| 74 | `StreamSession::fail_start` | no finding |
| 75 | `StreamSession::readback_failure` | no finding |
| 78 | `StreamSession::recover_from_stream_failure` | no finding |
| 79 | `StreamSession::check_point` | no finding |
| 80 | `StreamSession::deliver` | r2-26 |
| 81 | `StreamSession::fail_request` | no finding |
| 82 | `StreamSession::process_releases` | no finding |
| 83 | `StreamSession::run_last_release` | no finding |
| 84 | `StreamSession::wedged_error` | no finding |
| 86 | `StreamSession::set_state` | no finding |
| 87 | `StreamSession::publish_leases` | no finding |

### r2-12 · StreamSession::StartAttempt and SyncedProfile

Line 46. Category `reduction`. Expected change -2 code lines and -1 comment lines.

error_recorded duplicates the presence of the first corrective-write error. Both facts belong to one start attempt.

1. Replace StartAttempt lines 46 and 47 with `acquisition_support::WriteReport writes{};`.
2. Delete the old writes member from SyncedProfile line 53.
3. In stream_session.cpp, change each synced.writes access to attempt.writes.
4. Delete line 298 in that source.
5. Use `if (!attempt.writes.first_error)` at line 394.

The report starts empty. sync_profile records its first write error before checking stopped or reading again. Later failures preserve that diagnostic. Each new attempt gets a fresh report. Only the worker uses these private types. Both frozen headers retain their declarations.

## src/venimapping_camera/src/acquisition_support/stream_session.cpp

| Line | Function or declaration | Finding |
|---:|---|---|
| 35 | `is_driver_code` | r2-13 |
| 40 | `not_matched_error` | no finding |
| 49 | `write_note` | r2-14 |
| 63 | `StreamSession::StreamSession` | no finding |
| 71 | `StreamSession::stopped` | no finding |
| 76 | `StreamSession::failed` | r2-15 |
| 82 | `StreamSession::run` | r2-16 |
| 91 | `StreamSession::serve` | r2-18 |
| 108 | `StreamSession::run_shutdown_steps` | r2-17 |
| 124 | `StreamSession::run_reconciliation_stop` | no finding |
| 136 | `StreamSession::stop_for_shutdown` | r2-13 |
| 157 | `StreamSession::handle_request` | r2-18, r2-19, r2-26 |
| 199 | `StreamSession::answer` | r2-26, r2-47 |
| 208 | `StreamSession::refuse` | r2-20 |
| 232 | `StreamSession::prepare_stream` | r2-21 |
| 251 | `StreamSession::run_start_sequence` | no finding |
| 268 | `StreamSession::sync_profile` | r2-12 |
| 313 | `StreamSession::check_final_reading` | r2-12, r2-37 |
| 337 | `StreamSession::wait_for_match` | r2-22 |
| 359 | `StreamSession::open_and_start` | no finding |
| 386 | `StreamSession::pass_check` | no finding |
| 392 | `StreamSession::fail_start` | r2-12 |
| 400 | `StreamSession::readback_failure` | no finding |
| 410 | `StreamSession::recover_from_stream_failure` | r2-13 |
| 429 | `StreamSession::check_point` | no finding |
| 434 | `StreamSession::deliver` | r2-26 |
| 443 | `StreamSession::fail_request` | r2-23, r2-26 |
| 459 | `StreamSession::process_releases` | no finding |
| 470 | `StreamSession::run_last_release` | no finding |
| 501 | `StreamSession::wedged_error` | no finding |
| 507 | `StreamSession::set_state` | no finding |
| 513 | `StreamSession::publish_leases` | no finding |

### r2-13 · is_driver_code

Line 35. Category `reduction`. Expected change 0 code lines and 0 comment lines.

Both callers pass kDriverCameraNotFound. The code parameter suggests other driver errors share this policy.

1. Rename the helper to `camera_not_found(const Error& error) noexcept`.
2. Compare error.code() with kDriverCameraNotFound at line 37.
3. Use `camera_not_found(stopped_stream.error())` and `camera_not_found(first)` at lines 152 and 415.

The domain test still precedes the numeric test. Gateway code -3 still follows reconciliation. Only driver -3 skips it. The helper has internal linkage.

### r2-14 · write_note

Line 54. Category `reduction`. Expected change -2 code lines and 0 comment lines.

The fallback feature name would produce `the a write`. Every setter error already has a nonempty feature name.

1. Delete lines 54 and 55.
2. Pass writes.first_error_feature directly at line 57.

write_corrections assigns first_error and its static feature name in the same branch. write_note first checks first_error. Selector failures retain their actual feature name.

### r2-15 · StreamSession::failed

Line 78. Category `reduction`. Expected change -1 code lines and 0 comment lines.

The error factory spells out kContinue, the default initializer of StartFailure::stopped_by.

1. Replace lines 78 and 79 with `return std::unexpected(StartFailure{.error = std::move(error)});`

The aggregate uses its declared kContinue initializer. The optional still takes the moved Error. Checkpoint failures still use stopped().

### r2-16 · StreamSession::run

Line 84. Category `reduction`. Expected change -2 code lines and 0 comment lines.

The worker stores the init result only to pass it once, then returns early before its final serve call.

1. Replace lines 84 through 88 with a single `if (control_->record_init_result(init()))` block containing `serve();`.

init runs once outside the control lock. record_init_result consumes its result synchronously and records the error before returning. Only success enters the worker loop.

### r2-17 · StreamSession::run_shutdown_steps

Line 110. Category `comments`. Expected change 0 code lines and -1 comment lines.

The section citation narrates close-before-stop, which the short function already shows in call order.

1. Delete line 110 above fail_pending.

The worker still fails requests, closes each subscription, clears and publishes leases, closes admission, stops the stream and closes the queue.

### r2-18 · StreamSession::handle_request

Line 157. Category `reduction`. Expected change 0 code lines and 0 comment lines.

The handler borrows the shared pointer but only uses its pointee. This adds repeated pointer conversions through the dispatch path.

1. Change the definition and stream_session.hpp line 63 to take `RequestState& request`.
2. At line 103 pass `*wake.request`.
3. Replace request.get() with &request, *request arguments with request, and request->member with request.member inside the handler.
4. Keep these references in the answer calls from r2-26.

The const Wake owns the shared request until the handler returns. Dispatch checks the pointer before dereferencing it. The caller retains its separate wait ownership. No checkpoint, close or publication moves.

### r2-19 · StreamSession::handle_request

Line 186. Category `comments`. Expected change 0 code lines and -1 comment lines.

This comment gives the order of two visible calls. The recovery comment already explains why the pending lease is absent.

1. Delete line 186 above prepare_stream.

prepare_stream still precedes insertion. Failure still destroys the local feed before answering. Success still publishes state and count under one control lock.

### r2-47 · StreamSession::answer

Line 198. Category `comments`. Expected change 0 code lines and -1 comment lines.

The comment describes the same shutdown override as the first branch of answer. Section 8 already specifies that result.

1. Delete the shutdown comment on line 198 above StreamSession::answer.

The stop check and kFeedClosed completion keep their priority. The combined handoff in r2-26 retains both.

### r2-26 · StreamSession::answer and StreamSession::deliver

Line 199. Category `duplication`. Expected change -9 code lines and 0 comment lines.

Error and feed delivery repeat the shutdown test and the kFeedClosed completion. Both pass their other result into the same locked transition.

1. Apply r2-25 with this change.
2. Change answer to `void answer(RequestState& request, Expected<Feed> value) const` in the source and header.
3. Keep its shutdown branch and call request.deliver(std::move(value)) on the other path.
4. Delete stream_session.hpp line 80 and stream_session.cpp lines 434 through 441.
5. At line 195 call answer with the moved feed.
6. At lines 173, 179 and 448 wrap the existing moved errors in std::unexpected.
7. Use the adjusted request references from r2-18 and the actual-error branch from r2-23.

Each delivery tests stop once at the same handoff. Closed completion bypasses the candidate result. Any rejected Feed stays owned until the request lock has gone. Direct shutdown completions and the cold-start publication keep their order.

### r2-20 · StreamSession::refuse

Line 224. Category `reduction`. Expected change -2 code lines and 0 comment lines.

Three lines define a lambda for equality against a lease kind. A projected membership check expresses that search directly.

1. Replace lines 224 through 226 with `if (std::ranges::contains(leases_, request.kind, &LeaseLink::kind)) {`.

GCC 13 provides ranges::contains. Its projection invokes kind on each nonnull link and stops at the first match. It reads no release flag and preserves the state-error priority.

### r2-21 · StreamSession::prepare_stream

Line 234. Category `reduction`. Expected change -11 code lines and 0 comment lines.

refuse already rejects wedged and shut-down requests before subscription. prepare_stream repeats both refusals and lists four attach states separately.

1. Replace lines 234 through 248 with an if testing kIdle or kFaulted.
2. Return run_start_sequence(request) inside that branch.
3. Return an empty success result after it.

handle_request is the only caller. Only this worker changes state_. subscribe cannot change it. The exhaustive switch in refuse still rejects both terminal states before subscription. All four attach states still skip gateway calls.

### r2-22 · StreamSession::wait_for_match

Line 345. Category `reduction`. Expected change -3 code lines and -1 comment lines.

Two branches construct the same timeout. The first also needs a comment to explain the strict comparison.

1. Replace lines 345 through 351 with the following poll guard.
   ```cpp
   if (polled_at <= give_up && frames_.matched_publishers() > 0) {
     return {};
   }
   ```
2. Keep the subsequent >= test and capped sleep.

A late wake skips the poll and times out. At equality the worker polls once and accepts a match. Earlier misses still sleep. Each iteration checks the request before sampling the clock.

### r2-23 · StreamSession::fail_request

Line 445. Category `reduction`. Expected change -7 code lines and 0 comment lines.

The switch has two paths that only return. StartFailure already distinguishes an actual error from a checkpoint stop.

1. Replace lines 445 through 456 with a branch on failure.error.
2. For an error, pass the moved Error to answer.
3. Otherwise, for kShutdown, call request.complete(feed_closed_error()).
4. Use the unexpected argument from r2-26 when applying both findings.

failed always supplies an error with kContinue. stopped supplies no error and takes its value from a failed checkpoint. Expiry leaves the request abandoned. Shutdown completes it with kFeedClosed. Error delivery still checks for concurrent shutdown.

## src/venimapping_camera/src/acquisition_support/lease_link.hpp

| Line | Function or declaration | Finding |
|---:|---|---|
| 20 | `LeaseKind` | no finding |
| 25 | `RequestOutcome` | no finding |
| 31 | `CheckPoint` | no finding |
| 37 | `busy_error` | no finding |
| 39 | `feed_closed_error` | no finding |
| 43 | `RequestState::RequestState(kind, capacity, deadline)` | no finding |
| 47 | `RequestState::RequestState(const RequestState&)` | r2-24 |
| 48 | `RequestState::RequestState(RequestState&&)` | r2-24 |
| 49 | `RequestState::operator=(const RequestState&)` | r2-24 |
| 50 | `RequestState::operator=(RequestState&&)` | r2-24 |
| 51 | `RequestState::~RequestState` | r2-24 |
| 53 | `RequestState::wait` | no finding |
| 55 | `RequestState::deliver` | r2-25, r2-43 |
| 56 | `RequestState::complete` | no finding |
| 57 | `RequestState::check_deadline` | no finding |
| 70 | `RequestState::finish` | r2-25 |
| 76 | `LeaseLink` | r2-27 |
| 78 | `LeaseLink::LeaseLink(kind, control, subscription)` | no finding |
| 82 | `LeaseLink::LeaseLink(const LeaseLink&)` | r2-28 |
| 83 | `LeaseLink::LeaseLink(LeaseLink&&)` | r2-28 |
| 84 | `LeaseLink::operator=(const LeaseLink&)` | r2-28 |
| 85 | `LeaseLink::operator=(LeaseLink&&)` | r2-28 |
| 86 | `LeaseLink::~LeaseLink` | r2-28 |
| 89 | `LeaseLink::release` | no finding |
| 92 | `LeaseLink::close_subscription` | r2-29 |
| 94 | `LeaseLink::released` | no finding |
| 95 | `LeaseLink::kind` | no finding |

### r2-24 · RequestState special members

Line 47. Category `reduction`. Expected change -5 code lines and 0 comment lines.

The request explicitly deletes four operations that its mutex already deletes. Its destructor has the default implementation.

1. Delete lines 47 through 51.
2. Keep the three-argument noexcept constructor.

The mutex and condition variable prevent copying and moving. Default destruction still releases the optional result before the synchronization members. The stress test retains the same constructor and field access.

### r2-25 · RequestState::deliver and RequestState::finish

Line 54. Category `reduction`. Expected change -6 code lines and 0 comment lines.

The Feed overload only converts a Feed to Expected<Feed> and forwards to the private result writer.

1. Change line 55 to `void deliver(Expected<Feed> value);`
2. Delete lines 69 and 70.
3. In lease_link.cpp, delete lines 62 through 65 and rename finish at line 72 to deliver.
4. At line 69 call deliver with the existing unexpected Error.
5. Use this result writer for r2-26. Finding r2-43 removes the duplicate declaration comment.

The current wrapper already performs this conversion before taking the leaf lock. The result writer still moves once under the lock and destroys rejected feeds after unlocking. complete remains the adapter for error-only callers.

### r2-43 · RequestState::deliver

Line 54. Category `comments`. Expected change 0 code lines and -1 comment lines.

The header and the result writer both state when the worker destroys an undelivered feed. The implementation shows the actual lock scope.

1. Delete line 54 from the header.
2. Keep the destruction rule at lease_link.cpp line 87 when applying r2-25.

The remaining comment sits after the lock and notification. The deadline test, early return and parameter lifetime still protect both abandonment paths.

### r2-27 · LeaseLink

Line 75. Category `comments`. Expected change 0 code lines and 0 comment lines.

The class comment says the worker and Feed share the link via weak_ptr. They both own the link strongly.

1. Replace line 75 with `// Feed and worker own the link. The link holds a weak reference to the subscription.`

Only the comment changes. The weak subscription, strong control owner, atomic exchange and close order retain their current definitions.

Reference model `src/venimapping_camera/include/venimapping_camera/vimbax_camera_gateway.hpp, VimbaXCameraGateway::create`.

### r2-28 · LeaseLink special members

Line 82. Category `reduction`. Expected change -5 code lines and 0 comment lines.

LeaseLink repeats four deleted operations and a default destructor. Its atomic member already prevents copying and moving.

1. Delete lines 82 through 86.
2. Keep the constructor at lines 78 through 80.

Copying or moving would require copying or moving std::atomic<bool>, which disallows both. Member destruction keeps its order. Feed and worker still share this private object by pointer.

### r2-29 · LeaseLink::close_subscription

Line 91. Category `comments`. Expected change 0 code lines and -1 comment lines.

The release comment and shutdown loop already identify the close operation. Its distinction from release is visible in the two small bodies.

1. Delete line 91 above close_subscription.

The implementation still locks the weak pointer temporarily and calls close. The release comment still states close-before-exchange. Shutdown never sets released_.

## src/venimapping_camera/src/acquisition_support/lease_link.cpp

| Line | Function or declaration | Finding |
|---:|---|---|
| 19 | `deadline_error` | r2-30 |
| 27 | `busy_error` | no finding |
| 36 | `feed_closed_error` | no finding |
| 42 | `RequestState::RequestState` | no finding |
| 49 | `RequestState::wait` | r2-30 |
| 62 | `RequestState::deliver` | r2-25 |
| 67 | `RequestState::complete` | r2-25 |
| 72 | `RequestState::finish` | r2-25 |
| 90 | `RequestState::check_deadline` | no finding |
| 107 | `check_point` | no finding |
| 118 | `LeaseLink::LeaseLink` | no finding |
| 125 | `LeaseLink::release` | no finding |
| 133 | `LeaseLink::close_subscription` | r2-31 |
| 140 | `LeaseLink::released` | no finding |
| 145 | `LeaseLink::kind` | no finding |

### r2-30 · deadline_error and RequestState::wait

Line 19. Category `reduction`. Expected change -6 code lines and 0 comment lines.

After r1-25 one call remains. The helper and its anonymous namespace now wrap one deadline diagnostic.

1. Delete lines 17 through 25.
2. At line 57 return std::unexpected of the acquisition_error expression from lines 21 and 22.
3. Keep the code and diagnostic text verbatim.

The error still originates inside the same abandonment branch under the leaf lock. Both the wait predicate and the empty-result guard remain. No other file can name the anonymous helper.

### r2-31 · LeaseLink::close_subscription

Line 135. Category `reduction`. Expected change 0 code lines and 0 comment lines.

The declaration repeats the shared pointer type that weak_ptr::lock returns. The long type obscures the lifetime of the temporary owner.

1. Use `if (const auto subscription = subscription_.lock()) {` at line 135.

The local still owns the subscription throughout close(). An expired weak pointer still skips that call. release still closes before its acq_rel exchange.

## src/venimapping_camera/src/acquisition_support/profile_readback.hpp

| Line | Function or declaration | Finding |
|---:|---|---|
| 15 | `kFloatTolerance` | no finding |
| 18 | `ProfileReading` | no finding |
| 29 | `ProfileValue` | r2-32 |
| 40 | `CallCheck` | no finding |
| 43 | `ReadbackStop` | no finding |
| 47 | `WriteReport` | no finding |
| 54 | `read_profile` | no finding |
| 57 | `profile_differences` | no finding |
| 61 | `write_corrections` | r2-33 |
| 66 | `is_allowed` | r2-37 |
| 68 | `format_list` | no finding |
| 70 | `describe_differences` | no finding |
| 74 | `describe_error` | no finding |
| 76 | `stream_wedged_error` | no finding |

### r2-32 · ProfileValue and profile_differences

Line 28. Category `comments`. Expected change 0 code lines and 0 comment lines.

The comment attributes write order to enum order. The vector insertion order drives the write loop.

1. Delete line 28 here.
2. In profile_readback.cpp, place `// The camera permits a rate write only after frame rate is enabled.` before the enable comparison.
3. Use the same location after r2-36.

The comment now explains the hardware dependency where the order originates. Neither enum values nor the seven comparisons move. Use the same location after r2-36.

### r2-33 · write_corrections

Line 60. Category `comments`. Expected change 0 code lines and -1 comment lines.

The header repeats the domain rule documented at the selector-error branch. That branch also explains the timeout case.

1. Delete line 60 above write_corrections.

The driver quirk stays beside the decision. Both selector outcomes and the checkpoint before TriggerMode keep their order.

## src/venimapping_camera/src/acquisition_support/profile_readback.cpp

| Line | Function or declaration | Finding |
|---:|---|---|
| 19 | `kModule` | r2-34 |
| 22 | `Feature name constants` | r2-48 |
| 33 | `run_readback_call` | r2-35 |
| 53 | `floats_match` | no finding |
| 59 | `diff_text` | no finding |
| 66 | `describe_difference` | no finding |
| 91 | `read_profile` | r2-35, r2-44 |
| 128 | `profile_differences` | r2-32, r2-36 |
| 156 | `write_corrections` | no finding |
| 218 | `is_allowed` | r2-37 |
| 223 | `format_list` | r2-38 |
| 236 | `describe_differences` | no finding |
| 250 | `describe_error` | no finding |
| 267 | `stream_wedged_error` | no finding |

### r2-34 · kModule

Line 18. Category `comments`. Expected change 0 code lines and -1 comment lines.

The comment repeats the module named on the next line. Every feature call uses that constant.

1. Delete the comment on line 18 above the kModule definition.

The constant still equals FeatureModule::kRemoteDevice. The one module argument still reaches all eight readback calls and every corrective setter.

### r2-48 · Feature name constants

Line 21. Category `comments`. Expected change 0 code lines and -1 comment lines.

The static-storage rule appears on both the name constants and the string_view member that borrows them.

1. Delete line 21 above the feature name constants.
2. Retain the ownership comment on WriteReport::first_error_feature in profile_readback.hpp.

All feature names keep namespace-scope storage. The comment beside the borrowed view explains the lifetime to each caller.

### r2-35 · run_readback_call and read_profile

Line 33. Category `reduction`. Expected change -1 code lines and 0 comment lines.

An optional surrounds ReadbackStop, which already contains an optional Error. complete separately signals whether the read succeeded.

1. At line 33 take `ReadbackStop& stop`.
2. Delete line 39.
3. At line 44 use `stop.error = std::move(result.error());`
4. At line 95 declare `ReadbackStop stop;`
5. At line 125 use `return std::unexpected(std::move(stop));`.

Default construction leaves the error empty. A false checkpoint returns that empty stop. A gateway failure moves its error once. Short-circuit evaluation prevents reuse after either failure. Eight successes still return reading.

Reference model `src/venimapping_camera/src/vimbax_camera_gateway.cpp, VimbaXCameraGateway::call_checking_driver_error`.

### r2-44 · read_profile

Line 97. Category `reduction`. Expected change -10 code lines and 0 comment lines.

Seven getter lambdas repeat the same gateway, module, check and destination wiring. This makes the eight-call sequence harder to inspect.

1. Insert this lambda after the stop declaration.
   ```cpp
   const auto read = [&](auto& target, auto getter, const std::string& feature) {
     return run_readback_call(stop, check, &target,
                              [&] { return (gateway.*getter)(feature, kModule); });
   };
   ```
2. Replace each three-line getter with `read(reading.field, &CameraGateway::getter, feature)` using its existing field, getter and feature constant.
3. Keep the selector setter at position four in the short-circuit chain.

Each member pointer selects the same virtual getter. run_readback_call still checks before invoking it. The setter still has no destination. The first failed check or call suppresses every remaining operand.

Reference model `src/venimapping_camera/src/gateway_support/vimbax_service_calls.hpp, make_feature_request`.

### r2-36 · profile_differences

Line 132. Category `duplication`. Expected change -7 code lines and 0 comment lines.

Seven three-line branches append an enum when a comparison finds a difference. Their order matters to the camera.

1. After line 131 define `const auto add_if = [&differences](ProfileValue value, bool differs)` with one guarded push_back(value).
2. Replace lines 132 through 152 with seven add_if calls.
3. Use each original enumerator and its original comparison in the current order.
4. Keep the hardware note from r2-32 beside the enable call.

Each comparison runs once. String, integer and bool checks keep exact equality. Both floats still use the measured tolerance. The vector still places enable before rate and exposure last.

### r2-37 · is_allowed

Line 218. Category `reduction`. Expected change -4 code lines and 0 comment lines.

Two callers route a membership test through a private declaration and definition. C++23 provides the same operation directly.

1. Delete profile_readback.cpp lines 218 through 221 and profile_readback.hpp line 66.
2. In acquisition_controller.cpp at line 62, use `std::ranges::contains(profile.allowed_formats, profile.pixel_format)` inside the existing negation.
3. Add `<algorithm>` above `<cmath>` there for the GCC 13 declaration.
4. In stream_session.cpp line 319, use `std::ranges::contains(profile_.allowed_formats, reading.pixel_format)` in the existing condition.

GCC 13 implements contains through ranges::find. Both sites compare the same full strings. Creation still validates each allowed format first. Final readback still gives format refusal priority. The stream session already includes <algorithm>.

### r2-38 · format_list

Line 226. Category `reduction`. Expected change 0 code lines and 0 comment lines.

An index and an i > 0 branch serve only to place the delimiter between elements.

1. Declare `std::string_view separator;` after line 225.
2. Replace lines 226 through 231 with a range loop over `const auto& value : values`.
3. Append separator and then value to text.
4. Assign `separator = ", ";` at the end of the loop body.

The first separator is empty. Every later separator contains a comma and a space, including after an empty first value. An empty span still formats as two brackets.

## src/venimapping_camera/src/acquisition_support/controller_test_access.hpp

| Line | Function or declaration | Finding |
|---:|---|---|
| 19 | `ControllerTestAccess::set_before_init_wait` | no finding |
| 23 | `ControllerTestAccess::queued_requests` | r2-39 |

### r2-39 · ControllerTestAccess::queued_requests

Line 22. Category `comments`. Expected change 0 code lines and -1 comment lines.

The test hook name already identifies the count. The single-mutex rule lives on ControlBlock, where the reader takes the lock.

1. Delete line 22 above queued_requests.

The frozen test declaration and its definition stay intact. ControlBlock::queued_requests still takes mutex_ before reading requests_.size().

## src/venimapping_camera/src/acquisition_support/stream_formats.hpp

| Line | Function or declaration | Finding |
|---:|---|---|
| 18 | `StreamFormat` | r2-40 |
| 24 | `kStreamFormats` | r2-40 |
| 29 | `significant_bits` | r2-40 |

### r2-40 · StreamFormat, kStreamFormats and significant_bits

Line 18. Category `reduction`. Expected change -8 code lines and 0 comment lines.

A private record, a two-row array and a search loop implement a fixed mapping with one caller-facing function.

1. Delete line 11 and lines 18 through 21 and 24 through 27.
2. Retain the camera gate comment above significant_bits.
3. Replace lines 32 through 36 with two braced if statements.
4. For Mono8 return std::uint8_t{8}.
5. For Mono12 return std::uint8_t{12}.
6. Keep the nullopt fallback.

Only significant_bits reads the table. Both validation and final readback still use this constexpr noexcept function. The two exact strings, bit depths and unsupported-format path stay identical.

## src/venimapping_camera/CMakeLists.txt

| Line | Function or declaration | Finding |
|---:|---|---|
| 109 | `venimapping_camera_acquisition block` | no finding |
| 111 | `add_library and acquisition target properties` | no finding |
| 123 | `venimapping_camera_require_ros_free_acquisition` | no finding |
| 132 | `cmake_language(DEFER CALL)` | no finding |
| 134 | `install(TARGETS venimapping_camera_acquisition)` | no finding |
| 140 | `if(BUILD_TESTING)` | r2-41 |
| 142 | `test_acquisition_controller` | r2-41 |
| 156 | `test_acquisition_controller_stress` | r2-41 |

### r2-41 · venimapping_camera_acquisition BUILD_TESTING block

Line 141. Category `comments`. Expected change 0 code lines and -1 comment lines.

Both test registrations explain the longer sanitizer timeouts. The second comment also repeats the 900-second argument.

1. Replace line 141 with `# Sanitizers slow both suites. Keep stress cases separate from the 33 design cases.`
2. Delete line 155.

The two registrations retain 300 and 900 seconds. The label, deferred link check, private includes, installs, exports and target arguments remain in their original block.

## Expected line changes

| Group or stage | Findings | Code lines | Comment lines |
|---|---:|---:|---:|
| Private defect stage | 1 | +5 | 0 |
| Production reduction stage | 46 | -105 | -16 |
| CMake reduction stage | 1 | 0 | -1 |
| Total | 48 | -100 | -17 |

The estimates would leave 1,518 production code lines and 59 production comment lines. CMake would retain two comment lines across the file. The runner measures the applied edits.

## Reference and checklist conflicts

No proposed edit conflicts with the gateway references. `VimbaXCameraGateway::call` keeps a named deadline because two waits use it. The controller similarly needs named owners across posting and shutdown.

`Impl::open` drops its control owner before the wait. `Feed::operator=` explicitly resets the destination subscription as section 8 requires. `Feed::take` and `Feed::try_take` dispatch to distinct virtual methods.

## Deferred findings

### r2-d1 · design

`src/venimapping_camera/include/venimapping_camera/acquisition_controller.hpp`, line 107. Section 8 says the public header carries the full comments. The quality pass requires terse citations there.

Design section 8, Public interface, first paragraph. Keep the short header citations for this pass. Logan can reconcile the documentation instruction separately.

`stream_session.cpp` has 518 lines. Its start helpers use the same worker state and ordered checkpoints. Moving them to another file would retain the same decisions.
