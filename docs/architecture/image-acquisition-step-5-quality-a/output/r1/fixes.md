# Round 1 fixes

This task answers findings r1-1 to r1-51. No finding has the category `defect`. All 51 are applied, and none is rejected.

"Design" means `docs/architecture/image-acquisition-design.md`. The checks are reads of the code, the design, the tests, and the libstdc++ 13 headers. This task ran no build and no test.

| Finding | Status | Check | Code lines | Comment lines | What changed or why it was rejected |
|---|---|---|---|---|---|
| r1-1 | applied | Compared the three forward declarations with the base header | 0 | -3 | Deleted the private file paths |
| r1-2 | applied | Read the public interface sketch in design section 8 | 0 | -10 | Replaced 17 comment lines on the structs with 7 |
| r1-3 | applied | Found the first-pull rule in design section 7 and the ownership rules in section 8 | 0 | -13 | Replaced 16 comment lines on `Feed` with 3. The `take` comment cites section 7 |
| r1-4 | applied | Read design section 8, "Public interface" and "Lifecycle and shutdown" | 0 | -20 | Replaced 29 comment lines on `AcquisitionController` with 9 |
| r1-5 | applied | Followed the three return paths of `deadline_after` | 0 | -2 | Added `noexcept` and merged the overflow comments |
| r1-6 | applied | Compared each comment with the error text below it | 0 | -3 | Deleted the restating comments in `validate` |
| r1-7 | applied | Read `vimbax_camera_gateway.cpp`, which has no banner | 0 | -12 | Deleted the four section banners |
| r1-8 | applied | Read `StreamSession`, which deletes copy and move | -5 | 0 | Deleted the special members of `Impl` |
| r1-9 | applied | Followed the pin scope in `Impl::open` | 0 | -3 | Deleted two comments and cut the pin comment to one line |
| r1-10 | applied | Followed the destructor, which waits for the worker before `impl_` goes away | -1 | 0 | Moved `launch_worker` into the `if` statement |
| r1-11 | applied | Read the pin in `shutdown()` after the change | 0 | -1 | Cut the pin comment to one line |
| r1-12 | applied | Read both members, which are `std::shared_ptr` | -3 | 0 | Defaulted the `Feed` move constructor in the `.cpp` file |
| r1-13 | applied | Compared the class comment with invariant 1 | 0 | -26 | Cut 28 comment lines in `control_block.hpp` to 2 |
| r1-14 | applied | Searched the package for `reported()` and found one caller | -1 | -1 | Deleted the declaration |
| r1-15 | applied | Searched for `Mutex` and found two uses | -1 | 0 | Deleted the alias |
| r1-16 | applied | Searched for lines over 100 columns | 1 | 0 | Wrapped the thread construction |
| r1-17 | applied | Compared `reported()` with `status()` | -5 | 0 | Deleted the definition |
| r1-18 | applied | Compared the loop with the predicate overload | -2 | -1 | Used the predicate overload in `await_init` |
| r1-19 | applied | Read each lock scope and the notify in `post_request` | 0 | -21 | Deleted dividers and narration, and cut six lock comments to one line each |
| r1-20 | applied | Compared the comments with `release` and `close_subscription` | 0 | -22 | Cut 27 comment lines in `lease_link.hpp` to 5 |
| r1-21 | applied | Read the `mutex` and `condition_variable` constructors in libstdc++ 13 | 0 | 0 | Added `noexcept` to the constructor declaration |
| r1-22 | applied | Read the stress test that uses `RequestState` directly | 2 | 0 | Declared the private helper `finish` for r1-26 |
| r1-23 | applied | Compared both texts with the base and read `GetImageBusyMessage` | -4 | 0 | Replaced the `switch` with a conditional expression |
| r1-24 | applied | Read the initializer list | 0 | 0 | Added `noexcept` to the constructor definition |
| r1-25 | applied | Followed the timeout, abandoned, and delivered paths | -3 | -1 | Merged the two deadline returns of `wait` |
| r1-26 | applied | Followed three paths and the destruction order of the lock and `value` | -8 | 0 | Moved the shared body of `deliver` and `complete` into `finish` |
| r1-27 | applied | Followed all four outcomes of `check_deadline` | -5 | 0 | Replaced the flag with an unlock before the notify |
| r1-28 | applied | Read `check_point` and `RecoveryChecksShutdown` | 0 | -3 | Deleted the dividers and one narration comment |
| r1-29 | applied | Read both callers, which run only on the worker | 1 | 0 | Declared `run_reconciliation_stop` for r1-34 |
| r1-30 | applied | Searched for both wrappers and found one call site each | -2 | -1 | Deleted the two declarations |
| r1-31 | applied | Compared the declaration with the definition | 1 | 0 | Wrapped the `readback_failure` declaration |
| r1-32 | applied | Found the uses of `error_recorded` and `admission_opened_at_` | 0 | -15 | Cut 18 comment lines in `stream_session.hpp` to 3 |
| r1-33 | applied | Searched for lines over 100 columns | 1 | 0 | Wrapped the return of `failed` |
| r1-34 | applied | Followed each branch against the shutdown and recovery rules of design section 8 | -6 | -4 | Moved three copies of the reconciliation stop into one helper |
| r1-35 | applied | Compared the predicates, which do not read `released()` | -1 | 0 | Moved `any_of` into the `if` statement |
| r1-36 | applied | Followed the error path, which returns at once | 0 | 0 | Moved the error in place of a copy |
| r1-37 | applied | Followed both call sites and the one locked publish | -8 | 0 | Inlined the two wrappers |
| r1-38 | applied | Read `std::erase_if` in libstdc++ 13 | -2 | 0 | Used the erased count |
| r1-39 | applied | Compared the two fields that `wedged_error` reads | 0 | 0 | Read `status()` in place of `reported()` |
| r1-40 | applied | Read the full diff of `stream_session.cpp` | 0 | -43 | Cut 58 comment lines to 15 and removed three blank lines between deleted step labels |
| r1-41 | applied | Searched the package and its tests for `feature_name` | -1 | 0 | Deleted the declaration |
| r1-42 | applied | Read the callers of both functions | 0 | 0 | Used `std::string_view` and `std::span` parameters |
| r1-43 | applied | Compared the write rules with design section 8 | 0 | -22 | Cut 26 comment lines in `profile_readback.hpp` to 4 |
| r1-44 | applied | Compared the eight calls with the readback table in design section 8 | -23 | -7 | Replaced three helpers with `run_readback_call` |
| r1-45 | applied | Searched for lines over 100 columns | 2 | 0 | Wrapped the `mismatch` signature |
| r1-46 | applied | Matched the seven names with the deleted `switch` | -21 | -1 | Passed each name directly and deleted `feature_name` |
| r1-47 | applied | Read both bodies with the new parameter types | 0 | 0 | Changed the definitions to match r1-42 |
| r1-48 | applied | Read the `TriggerMode` case of `write_corrections` | 0 | -4 | Cut three comments to one line each and deleted one |
| r1-49 | applied | Read design section 8, "Controller test hooks" | 0 | -5 | Cut 7 comment lines to 2 |
| r1-50 | applied | Read the gate formats in design section 3, "Image publishing", item 5 | 0 | -3 | Cut 4 comment lines to 1, with a corrected text |
| r1-51 | applied | Read the diff, which stays inside base lines 109 to 171 | 0 | -5 | Cut 7 comment lines to 2 |

## Totals

| Group | Code lines | Comment lines |
|---|---|---|
| `production` | 1710 to 1616 (-94) | 322 to 75 (-247) |
| `cmake` | 0 | -5 |

A search of the changed files gives the same `production` totals as the sum of the table. Six findings have a line count that differs from the estimate in the finding: r1-2, r1-3, r1-4, r1-25, r1-34, and r1-44. The table gives the actual counts.

## Differences from the text of a finding

1. r1-3 asks for "(design section 8)" in the `take` comment. The rule that the first pull binds the consumer thread is in design section 7, so the comment cites section 7.
2. r1-50 asks for "Only Mono8 and Mono12 pass the driver start gate". The gate also admits formats that this camera does not offer, for example Mono16. The comment says "Only these camera formats pass the driver start gate".

## Notes for the next audit

1. `lease_link.hpp`, `LeaseLink`: the comment from r1-20 says that the `Feed` and the worker share the link "via weak_ptr". They share it through `std::shared_ptr`. The `std::weak_ptr` is the reference from the link to the subscription.
2. `acquisition_controller.hpp`, `start`: the comment from r1-4 says that `start` awaits the worker exit on error. A second `start` call returns `kInvalidArgument` at once while the worker runs.
3. `acquisition_controller.hpp`, `linger`: the comment from r1-2 names step 5. Step 7 adds linger, so that step must change the comment.
4. `control_block.cpp`, `wait_until`: r1-19 deletes the reason why the release flag and the request leave the queue in one locked section. The code keeps the rule, but no comment states it.
5. `stream_session.hpp`, `stop_confirmed_`: r1-32 deletes the reason for the initial `false`. A new controller does not know the driver stream state.
6. `stream_session.cpp`, `run_reconciliation_stop`: the local variable `stopped` from r1-34 has the same name as the static member function `stopped`. Other functions in the file use `stopped_stream`.
7. `stream_session.cpp`, `wait_for_match`: two branches return the same `kSubscriptionNotMatched` error.
8. `acquisition_controller.cpp`, `Feed::take` and `Feed::try_take`: both build the same `kFeedClosed` error for an empty `Feed`.
