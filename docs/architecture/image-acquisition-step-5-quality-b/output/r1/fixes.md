# Round 1 fixes

This stage answers the 51 round 1 findings that are not in category `defect`. All 51 are applied. Paths are relative to `src/venimapping_camera/`. Line numbers in the findings refer to checkpoint `d482d319dbf6`. Where the defect stage shifted a file, each line was mapped to its current text before the edit.

The total change is -39 code lines and -182 comment lines. The fakes change by -15 code and -67 comment lines. The tests change by -24 code and -115 comment lines. `test/fakes/fake_camera_gateway.cpp` has 515 lines.

| Finding | Status | Check | Code lines | Comment lines | What changed or why it was rejected |
|---|---|---|---:|---:|---|
| r1-1 | applied | Mapped each listed header line to its text. No listed line is a declaration. | 0 | -42 | Deleted 31 lines and replaced 5 blocks in `fake_camera_gateway.hpp` with the given comments. Kept old 188 and old 223 (`note`), which the list does not name. |
| r1-2 | applied | `ScriptedResult` is an aggregate, and each list names its 3 fields in declaration order. | -9 | 0 | `fail`, `fail_applied`, `ok` and `returns` return designated aggregates. |
| r1-3 | applied | No header line is over 100 columns. Qualifiers, parameter order and log arguments did not change. | +15 | 0 | Declarations break after `(` with one parameter per line, as in `VimbaXCameraGateway::feature_info_list_get`. Calls break before or between arguments. `script` has 3 parameters, so the total is +15, not +14. |
| r1-4 | applied | Each refusal rule and the delay-outside-the-lock rule are still in code. | 0 | -15 | Deleted 6 dividers and 9 narrating lines. Replaced the `set_feature` pair with one line. |
| r1-5 | applied | The file includes `<algorithm>`. The move keeps the order. | -2 | 0 | `script` appends with `std::ranges::move`. |
| r1-6 | applied | The constructor inserts `AcquisitionFrameRateEnable`, and no member erases from `bools_`. | -3 | 0 | `write_refusal` dereferences `find` directly. |
| r1-7 | applied | Traced all 4 paths of `stream_call`. | -3 | 0 | One state assignment before the returns. |
| r1-8 | applied | A wrong type still calls `ADD_FAILURE` and then falls back to `true`. | -3 | 0 | `connection_status` uses `value_or(true)`. |
| r1-9 | applied | The constructor inserts `TriggerSelector`, and no member erases from `enums_`. | -4 | 0 | The enum getter and setter dereference `find` directly. |
| r1-10 | applied | `{}` binds to `const std::string&` as an empty key. | +1 | 0 | `begin_unmodeled` breaks after `(`. `connection_status` passes `{}`. |
| r1-11 | applied | The defect stage did not change this header. Only comments changed. | 0 | -7 | Shorter hook, stamp and pull comments. Deleted the delegation and event-log comments. |
| r1-15 | applied | Mapped the lines across the defect edits. The `noexcept` catch did not change. | 0 | -3 | Deleted 2 comments and shortened the `close_admission` comment. |
| r1-16 | applied | Const methods reach the hooks through a `shared_ptr` to a non-const object. | 0 | 0 | `mutex` and `changed` are not `mutable`. |
| r1-17 | applied | Traced the error, empty and frame results. | -4 | 0 | `record_pull(FrameResult)` records and returns each result. |
| r1-18 | applied | Mapped the lines across the `<future>` and promise edits. | 0 | -17 | Deleted 10 labels or restatements and shortened 5 lifetime comments. |
| r1-19 | applied | Same types and names as the definition. | +2 | 0 | One parameter per line. The 2-and-1 split that the finding asks for breaks `BinPackParameters: false`. |
| r1-20 | applied | The `LimitedThread` limits, failure report and abort did not change. | 0 | -7 | Deleted 6 labels and shortened the join-limit comment. |
| r1-21 | applied | `Rig::gateway_calls` was the only caller. | -13 | 0 | Deleted `is_source_event` and `gateway_only`. `gateway_calls` filters with `std::erase_if`. |
| r1-22 | applied | Only `<algorithm>` declares `ranges::count` in libstdc++ 13, and no included header brings it in. | -5 | 0 | `count_entry` uses `std::ranges::count`. Added `#include <algorithm>`, which the build needs. |
| r1-23 | applied | The move keeps part order and entry order. | -2 | 0 | `joined` uses `std::ranges::move`. |
| r1-24 | applied | The field order matches `AcquisitionProfile`, and `linger` has a default. | +2 | 0 | `phase1_options` returns a designated `ControllerOptions`. |
| r1-26 | applied | Each deleted comment restates the next lines. | 0 | -4 | Deleted 4 comments. |
| r1-27 | applied | The fake starts in `kStopped` and each fixture builds a fresh `Rig`. | -1 | 0 | Deleted the redundant `set_stream_state`. |
| r1-28 | applied | `contains` is the same substring test. | 0 | 0 | `corrective` uses `contains`. |
| r1-29 | applied | The same number of checks, each with the same haystack and needle. | 0 | 0 | 6 `EXPECT_TRUE(...contains...)` and 1 `EXPECT_FALSE`. |
| r1-30 | applied | The `static_assert`, durations and thread checks did not change. | 0 | -7 | Shortened 4 comments and deleted 3. |
| r1-31 | applied | Same captures and the same note entry. | +2 | 0 | The callback body is on its own line. |
| r1-32 | applied | Both `WorkerInit` lambdas were the same, and neither bound the fake. | +3 | 0 | New `start_recording_thread` in test support. `FeedOpenDeadline` and `Shutdown` call it. |
| r1-33 | applied | The gate and log checks did not change. | 0 | -4 | Deleted the helper introduction and shortened 2 comments. |
| r1-34 | applied | Each caller runs the helper once, so each case keeps its `ADD_FAILURE`. | +1 | 0 | New `hold_stream_stop` in test support. With its header line the change is +1, not -2. |
| r1-35 | applied | Both `kLifecycleRuns` branches, `kDestroyRuns`, `exited` before `Rig` and `kWaitLimit * 2` did not change. | 0 | -14 | Shortened 7 comments and deleted 7 lines. |
| r1-36 | applied | `queued_requests` takes a const reference, and each `ASSERT_TRUE` stays. | +6 | 0 | New `wait_for_queued_requests`. The 100-column limit needs 4 lines for its signature and call. |
| r1-37 | applied | Each snapshot has one writer, and each read follows that thread's join. | 0 | 0 | 8 snapshots are plain `bool`. |
| r1-39 | applied | Each case keeps its `ADD_FAILURE` count, limit and message. | -4 | 0 | New `pass_gate` replaces 5 gate waits. |
| r1-40 | applied | Same predicates, captures and limits. | +8 | 0 | Wrapped 4 lambdas. |
| r1-41 | applied | 73 comment lines removed and 11 added. No executable line changed. | 0 | -62 | Deleted dividers and restatements and shortened 11 blocks. Kept the rules for the mutex, fault weights and post-shutdown churn. |
| r1-42 | applied | Each row expects the same code. | -10 | 0 | `BadOptions::code` defaults to `kInvalidArgument`. |
| r1-43 | applied | Each sweep run still makes the 4 checks once. | 0 | 0 | New `expect_stopped_after_shutdown`. |
| r1-45 | applied | Only the watcher writes the value, and the checks read it after the join. | -3 | 0 | `most_leases` is a plain `std::uint32_t` with `std::max`. The `stop_token` loop stays. |
| r1-46 | applied | `check_name` mapped each enumerator to exactly one string. | -12 | 0 | `EXPECT_EQ` compares `CheckPoint` values directly. |
| r1-47 | applied | Each copy has the same error and `apply=false`. | -3 | 0 | The repeated scripts use the count constructor of `std::vector`. |
| r1-48 | applied | Only the watcher writes the counters, and the checks read them after the join. | 0 | 0 | The 3 counters are plain `int`. |
| r1-49 | applied | `heal` still runs every time, and each row keeps its count. | -5 | 0 | `heal` and `starts_after_retry` have defaults. One row needed a wrap to stay at 100 columns, so the change is -5, not -7. |
| r1-50 | applied | The random draw order and value ranges did not change. | +6 | 0 | New `open_chaos_feed`. Its 23 lines make the change +6, not +4. |
| r1-51 | applied | Only case 2 with an engaged slot draws a timeout. | -4 | 0 | Cases 2 and 3 share one body with a conditional expression. |
| r1-52 | applied | Each draw maps to the same error code. | -2 | 0 | `kStartErrors` replaces 3 cases. |
| r1-54 | applied | The seeds and all operands did not change. | +10 | 0 | Wrapped 8 lines and simplified the seed. |
| r1-56 | applied | Same map type, and no public declaration uses the alias. | 0 | 0 | `FeatureMap` moved to the header and declares the 5 maps. |
| r1-57 | applied | 3 uses, all in the fake. The text did not change. | 0 | 0 | Renamed to `report_script_type_mismatch`. |
| r1-58 | applied | The optional is a local that ends at the return. | 0 | 0 | `return *std::move(value);` in `not_modeled` and `get_feature`. |
| r1-59 | applied | A missing record still gives zero stats outside the lock. | -3 | 0 | One conditional expression. |

## Conflicts with the findings and the reference

1. r1-3: The finding allows a break before the argument list or between arguments for calls. Declarations follow `VimbaXCameraGateway::feature_info_list_get` in `vimbax_camera_gateway.hpp`, with one parameter per line after `(`.
2. r1-19: The finding asks for a break after the second comma only. `.clang-format` sets `BinPackParameters: false`, so the declaration has one parameter per line, like `find_entry` in the same header.

## Notes for the next audit

1. `pass_gate` in `controller_lifecycle_test.cpp`, `Gate::pass`, and the callback in `hold_stream_stop` each wait on a gate with a limit and report a timeout. A `Gate` member that takes a limit and a message can replace all three.
2. `fake_camera_gateway.hpp` now mixes 2 declaration layouts. Overrides that fit 100 columns keep parameters aligned after `(`. Wrapped overrides break after `(`, as in the reference. One layout for all 30 overrides would read more evenly.
3. After r1-6 and r1-9, `write_refusal`, `feature_enum_get` and `feature_enum_set` depend on the constructor keys `AcquisitionFrameRateEnable` and `TriggerSelector`. No member erases them today, but no check enforces this.
4. `controller_test_support.cpp` now includes `<algorithm>` for `std::ranges::count`. The stress test calls `std::ranges::find` and `std::max` with no direct `<algorithm>` include. The include audit decides both.
5. `Rig::start` still tests `if (!controller)`. After the defect fix r1-25, `Rig::Rig` never leaves `controller` null. The defect stage also recorded this.
6. Q7 compares the public members of `ScriptedResult`. r1-2 changes only the bodies of the 4 factories. If the Q7 dump includes inline bodies, r1-2 shows a difference that is not a contract change.
