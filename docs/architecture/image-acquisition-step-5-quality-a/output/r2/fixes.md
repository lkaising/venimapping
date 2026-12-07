# Round 2 fixes

This task answers the 47 non-defect findings of round 2 (r2-1 to r2-9 and r2-11 to r2-48). Finding r2-10 has the category `defect`, so another stage answers it. All 47 findings are applied, and none is rejected.

"Design" means `docs/architecture/image-acquisition-design.md`. The checks are reads of the code, the reference files, the design, the tests, and the libstdc++ 13 headers. This task ran no build and no test.

| Finding | Status | Check | Code lines | Comment lines | What changed or why it was rejected |
|---|---|---|---|---|---|
| r2-1 | applied | Checked `AcquisitionProfile` declarations against the frozen header and design section 8 | 0 | -2 | Replaced the struct comment with a section 8 citation and deleted two field comments |
| r2-2 | applied | Checked `validate` in `acquisition_controller.cpp` for the zero linger rule | 0 | 0 | Replaced the `linger` comment with the step 5 zero-linger citation |
| r2-3 | applied | Checked `FeedOptions` fields and defaults against the frozen header | 0 | -1 | Merged both field comments into one line above `capacity` |
| r2-4 | applied | Checked `ControllerStatus` fields and `ControlBlock::status` against design sections 8 and 9 | 0 | 0 | Shortened the struct comment to cite design sections 8 and 9 |
| r2-5 | applied | Checked `ControlBlock::launch_worker` for immediate `kInvalidArgument` on duplicate start | 0 | 0 | Replaced the inaccurate `start` comment with a section 8 citation |
| r2-6 | applied | Checked `AcquisitionController::feed_open` and `Impl::open` against design sections 8 and 9 | 0 | 0 | Shortened the `feed_open` comment to cite thread safety and sections 8 and 9 |
| r2-7 | applied | Checked `StreamSession` in `stream_session.hpp`, which already states the worker-only rule | 0 | -1 | Deleted the duplicate worker-only comment above `Impl::session` |
| r2-8 | applied | Checked `Feed::stats` and verified both branches return `FrameSubscriptionStats` without mutation | -3 | 0 | Replaced the `if` statement with a single conditional return |
| r2-9 | applied | Checked all callers of `ControlBlock` and confirmed `std::mutex` deletes copy and move | -6 | 0 | Deleted the six special-member declarations from `ControlBlock` |
| r2-11 | applied | Followed all five `Lifecycle` cases in `ControlBlock::shutdown` under `mutex_` | -1 | 0 | Replaced the duplicate `stop_wait_locked` and `return` with `[[fallthrough]]` |
| r2-12 | applied | Followed every `StartAttempt`, `SyncedProfile`, `sync_profile`, `check_final_reading`, and `fail_start` path | -2 | -1 | Moved `WriteReport writes` into `StartAttempt` and removed `error_recorded` |
| r2-13 | applied | Searched `stream_session.cpp` for all callers of `is_driver_code` and confirmed both pass `-3` | 0 | 0 | Renamed `is_driver_code` to `camera_not_found` and dropped the code parameter |
| r2-14 | applied | Checked every `note()` call in `write_corrections` and confirmed every feature name is nonempty | -2 | 0 | Deleted the empty-feature fallback in `write_note` and passed `writes.first_error_feature` directly |
| r2-15 | applied | Checked `StartFailure` default initializers and confirmed GCC 13 accepts omitted initialized fields | -1 | 0 | Omitted the default `.stopped_by` field in `StreamSession::failed` |
| r2-16 | applied | Checked `ControlBlock::record_init_result` parameter binding and lock scope | -2 | 0 | Inlined `init()` into the `if (control_->record_init_result(init()))` guard |
| r2-17 | applied | Read `StreamSession::run_shutdown_steps` to verify close-before-stop order stays visible | 0 | -1 | Deleted the narrating section 8 comment above `fail_pending` |
| r2-18 | applied | Checked `StreamSession::serve` ownership of `wake.request` across the `handle_request` call | 0 | 0 | Changed `StreamSession::handle_request` to take `RequestState&` |
| r2-19 | applied | Checked `handle_request` and `recover_from_stream_failure` for the non-speculative lease rule | 0 | -1 | Deleted the duplicate ordering comment above `prepare_stream` |
| r2-20 | applied | Checked `std::ranges::contains` in libstdc++ 13 `<algorithm>` and verified `std::invoke` on `shared_ptr` | -2 | 0 | Replaced `std::ranges::any_of` and its lambda with `std::ranges::contains` and `&LeaseLink::kind` |
| r2-21 | applied | Checked `handle_request`, the sole caller, and confirmed `refuse` rejects `kWedged` and `kShutDown` first | -11 | 0 | Replaced the `switch` in `prepare_stream` with one `if` checking `kIdle` or `kFaulted` |
| r2-22 | applied | Checked `polled_at < give_up`, `polled_at == give_up`, and `polled_at > give_up` against review fix x8 | -3 | -1 | Guarded `matched_publishers()` with `polled_at <= give_up` and deleted the first timeout branch |
| r2-23 | applied | Checked every construction of `StartFailure` (`stopped` and `failed`) and all three `fail_request` paths | -7 | 0 | Replaced the `switch` in `fail_request` with an `if`/`else if` on `failure.error` and `kShutdown` |
| r2-24 | applied | Checked `acquisition_controller_stress_test.cpp` uses of `RequestState` and confirmed `mutex` forbids copy and move | -5 | 0 | Deleted the five special-member declarations from `RequestState` |
| r2-25 | applied | Searched all callers of `deliver`, `complete`, and `finish` and verified undelivered `Feed` destruction stays unlocked | -6 | 0 | Merged `RequestState::finish` into `RequestState::deliver(Expected<Feed>)` and removed the `Feed` overload |
| r2-26 | applied | Checked all four call sites of `answer` and `deliver` and verified stop priority and unlocked `Feed` destruction | -9 | 0 | Merged `StreamSession::deliver` into `const` `StreamSession::answer(RequestState&, Expected<Feed>)` |
| r2-27 | applied | Checked `Feed::link_`, `StreamSession::leases_`, `LeaseLink::subscription_`, and `VimbaXCameraGateway::create` | 0 | 0 | Corrected the `LeaseLink` class comment to state shared link ownership and weak subscription reference |
| r2-28 | applied | Confirmed `std::atomic<bool> released_` implicitly deletes copy and move and keeps destruction order | -5 | 0 | Deleted the five special-member declarations from `LeaseLink` |
| r2-29 | applied | Read `LeaseLink::release` and `LeaseLink::close_subscription` to verify close-before-exchange stays documented | 0 | -1 | Deleted the redundant comment above `LeaseLink::close_subscription` |
| r2-30 | applied | Searched `lease_link.cpp` for `deadline_error` and found one call site in `RequestState::wait` | -5 | 0 | Deleted the anonymous `deadline_error` helper and inlined the `acquisition_error` return |
| r2-31 | applied | Checked `std::weak_ptr<FrameSubscription>::lock` return type and temporary ownership across `close()` | 0 | 0 | Replaced the explicit `std::shared_ptr<FrameSubscription>` type with `const auto` |
| r2-32 | applied | Checked `profile_differences` and `write_corrections` to confirm vector insertion order drives write order | 0 | 0 | Moved the frame-rate-enable hardware comment from `ProfileValue` to `profile_differences` |
| r2-33 | applied | Checked `write_corrections` in `profile_readback.cpp`, which documents the `TriggerSelector` domain rule at the branch | 0 | -1 | Deleted the duplicate comment above `write_corrections` in `profile_readback.hpp` |
| r2-34 | applied | Checked all uses of `kModule` in `profile_readback.cpp` | 0 | -1 | Deleted the restating comment above `kModule` |
| r2-35 | applied | Followed all three outcomes of `run_readback_call` and checked `VimbaXCameraGateway::call_checking_driver_error` | -1 | 0 | Replaced `std::optional<ReadbackStop>` with `ReadbackStop` in `run_readback_call` and `read_profile` |
| r2-36 | applied | Verified all seven comparisons, float tolerances, and insertion order in `profile_differences` | -8 | 0 | Replaced the seven `if` blocks with an `add_if` lambda and seven calls |
| r2-37 | applied | Searched the package for `is_allowed` and verified `std::ranges::contains` in libstdc++ 13 `<algorithm>` | -4 | 0 | Deleted `is_allowed`, added `<algorithm>` to `acquisition_controller.cpp`, and called `std::ranges::contains` at both sites |
| r2-38 | applied | Checked `format_list` on empty spans, empty first strings, and multi-element spans | 0 | 0 | Replaced the indexed loop and `i > 0` guard with a range loop and `std::string_view separator` |
| r2-39 | applied | Checked `ControllerTestAccess::queued_requests` against the frozen test seam and `ControlBlock::queued_requests` | 0 | -1 | Deleted the redundant comment above `queued_requests` |
| r2-40 | applied | Searched the package for `StreamFormat` and `kStreamFormats` and found no other users | -8 | 0 | Deleted `<array>`, `StreamFormat`, and `kStreamFormats`, and used two `if` statements in `significant_bits` |
| r2-41 | applied | Checked `scope.md` to confirm both comments lie inside the step 5 `BUILD_TESTING` hunk | 0 | -1 | Merged the two sanitizer timeout comments into one line above `test_acquisition_controller` |
| r2-42 | applied | Checked all five `Lifecycle` states and compared with `VimbaXCameraGateway::check_callable_from_this_thread` | -4 | 0 | Replaced the `switch` in `ControlBlock::launch_worker` with two braced guards |
| r2-43 | applied | Checked `RequestState::deliver` in `lease_link.cpp` to confirm the unlocked destruction comment stays in place | 0 | -1 | Deleted the duplicate comment above `RequestState::deliver` in `lease_link.hpp` |
| r2-44 | applied | Checked all seven `CameraGateway` getter signatures and `make_feature_request` in `vimbax_service_calls.hpp` | -9 | 0 | Added a local `read` lambda in `read_profile` and replaced all seven getter lambdas |
| r2-45 | applied | Checked `LeaseLink::close_subscription` temporary weak-pointer lock during shutdown | 0 | 0 | Updated the `Feed` comment to state persistent ownership without repeating deleted copy operations |
| r2-46 | applied | Checked `AcquisitionController::create` and destructor join rules against design section 8 | 0 | -1 | Merged the two class comments on `AcquisitionController` into one line |
| r2-47 | applied | Read `StreamSession::answer`, whose first branch checks `stop_requested()` and completes with `kFeedClosed` | 0 | -1 | Deleted the restating shutdown comment above `StreamSession::answer` |
| r2-48 | applied | Checked `WriteReport::first_error_feature` in `profile_readback.hpp`, which keeps the static-storage comment | 0 | -1 | Deleted the duplicate static-storage comment above the feature name constants |

## Totals

| Group | Code lines | Comment lines |
|---|---|---|
| `production` | 1627 to 1523 (-104) | 75 to 59 (-16) |
| `cmake` | 130 to 130 (0) | 3 to 2 (-1) |

Three findings have an actual code line delta that differs by 1 from the estimate in the finding: r2-30 (-5 vs -6), r2-36 (-8 vs -7), and r2-44 (-9 vs -10). Each difference comes from keeping every line at 100 columns or fewer and following `.clang-format`.

## Notes for the next audit

1. `stream_session.hpp` and `stream_session.cpp`, `StreamSession::fail_request`: after r2-26 makes `answer` `const`, `fail_request` calls only `answer` and `request.complete`, so `fail_request` can become `const`.
2. `stream_session.cpp`, `StreamSession::run_reconciliation_stop`: the local variable `stopped` shares a name with the static member function `stopped`. Other functions in the file name the local `stopped_stream`.
3. `acquisition_controller.cpp`, `Feed::take` and `Feed::try_take`: both build the same `kFeedClosed` error for an empty `Feed`.
