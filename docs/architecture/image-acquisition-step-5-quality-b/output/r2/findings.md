# Round 2 audit

This audit covers the 11 files in Pass B at checkpoint `50713034e567d7f9c60d8365e49f02ebb83523e5`. The focus is reduction (checklist items 1, 3, and 6). All 60 applied findings from round 1 keep their behavior, assertions, synchronization safety, and frozen contracts. The audit records 16 reduction findings, zero defect or regression findings, and zero deferred findings.

## src/venimapping_camera/test/fakes/fake_camera_gateway.hpp

| Line | Function, case, or declaration | Findings |
|---:|---|---|
| 30 | `fake_driver_error` | no finding |
| 31 | `fake_gateway_timeout` | no finding |
| 33 | `GatewayMethod` | no finding |
| 67 | `FakeStreamState` | no finding |
| 74 | `ScriptedValue` | no finding |
| 82 | `ScriptedResult::fail` | no finding |
| 86 | `ScriptedResult::fail_applied` | no finding |
| 90 | `ScriptedResult::ok` | no finding |
| 94 | `ScriptedResult::ignore` | no finding |
| 95 | `ScriptedResult::returns` | no finding |
| 102 | `kScriptable` | no finding |
| 106 | `report_script_type_mismatch` | no finding |
| 109 | `scripted_value` | no finding |
| 124 | `not_modeled` | no finding |
| 144 | `FeatureMap` | no finding |
| 149 | `FakeCameraGateway::FakeCameraGateway` | no finding |
| 150 | `FakeCameraGateway::~FakeCameraGateway` | no finding |
| 152 | `FakeCameraGateway::FakeCameraGateway (copy, deleted)` | no finding |
| 153 | `FakeCameraGateway::FakeCameraGateway (move, deleted)` | no finding |
| 154 | `FakeCameraGateway::operator= (copy, deleted)` | no finding |
| 155 | `FakeCameraGateway::operator= (move, deleted)` | no finding |
| 157 | `FakeCameraGateway::script (method)` | no finding |
| 159 | `FakeCameraGateway::script (method and feature)` | [r2-1](#r2-1) |
| 163 | `FakeCameraGateway::delay (method)` | no finding |
| 164 | `FakeCameraGateway::delay (method and feature)` | no finding |
| 166 | `FakeCameraGateway::on_stream_start` | no finding |
| 167 | `FakeCameraGateway::on_stream_stop` | no finding |
| 170 | `FakeCameraGateway::bind_to_current_thread` | no finding |
| 172 | `FakeCameraGateway::set_stream_state` | no finding |
| 173 | `FakeCameraGateway::stream_state` | no finding |
| 174 | `FakeCameraGateway::set_enum` | no finding |
| 175 | `FakeCameraGateway::set_trigger_mode` | no finding |
| 176 | `FakeCameraGateway::set_float` | no finding |
| 177 | `FakeCameraGateway::set_bool` | no finding |
| 178 | `FakeCameraGateway::float_value` | no finding |
| 179 | `FakeCameraGateway::trigger_mode` | no finding |
| 181 | `FakeCameraGateway::calls` | no finding |
| 182 | `FakeCameraGateway::call_threads` | no finding |
| 183 | `FakeCameraGateway::feature_modules` | no finding |
| 185 | `FakeCameraGateway::note` | [r2-1](#r2-1) |
| 186 | `FakeCameraGateway::wait_for_call` | no finding |
| 187 | `FakeCameraGateway::wait_for_call_count` | no finding |
| 191 | `FakeCameraGateway::connection_status` | no finding |
| 192 | `FakeCameraGateway::camera_status` | no finding |
| 193 | `FakeCameraGateway::stream_start` | no finding |
| 194 | `FakeCameraGateway::stream_stop` | no finding |
| 195 | `FakeCameraGateway::feature_int_get` | no finding |
| 197 | `FakeCameraGateway::feature_int_set` | no finding |
| 200 | `FakeCameraGateway::feature_float_get` | no finding |
| 202 | `FakeCameraGateway::feature_float_set` | no finding |
| 205 | `FakeCameraGateway::feature_bool_get` | no finding |
| 207 | `FakeCameraGateway::feature_bool_set` | no finding |
| 210 | `FakeCameraGateway::feature_enum_get` | no finding |
| 212 | `FakeCameraGateway::feature_enum_set` | no finding |
| 216 | `FakeCameraGateway::settings_save` | no finding |
| 221 | `FakeCameraGateway::settings_load` | no finding |
| 226 | `FakeCameraGateway::feature_list_get` | no finding |
| 231 | `FakeCameraGateway::feature_info_list_get` | no finding |
| 239 | `FakeCameraGateway::feature_access_mode_get` | no finding |
| 246 | `FakeCameraGateway::feature_int_info_get` | no finding |
| 252 | `FakeCameraGateway::feature_float_info_get` | no finding |
| 259 | `FakeCameraGateway::feature_string_get` | no finding |
| 265 | `FakeCameraGateway::feature_string_set` | no finding |
| 272 | `FakeCameraGateway::feature_string_info_get` | no finding |
| 279 | `FakeCameraGateway::feature_enum_info_get` | no finding |
| 286 | `FakeCameraGateway::feature_enum_as_int_get` | no finding |
| 294 | `FakeCameraGateway::feature_enum_as_string_get` | no finding |
| 302 | `FakeCameraGateway::feature_command_run` | no finding |
| 308 | `FakeCameraGateway::feature_command_is_done` | no finding |
| 314 | `FakeCameraGateway::feature_raw_get` | no finding |
| 320 | `FakeCameraGateway::feature_raw_set` | no finding |
| 327 | `FakeCameraGateway::feature_raw_info_get` | no finding |
| 338 | `FakeCameraGateway::begin_call` | [r2-1](#r2-1) |
| 343 | `FakeCameraGateway::pop_script` | no finding |
| 345 | `FakeCameraGateway::pop_delay` | no finding |
| 348 | `FakeCameraGateway::write_refusal` | [r2-1](#r2-1), [r2-2](#r2-2) |
| 349 | `FakeCameraGateway::locked_while_streaming` | [r2-2](#r2-2) |
| 350 | `FakeCameraGateway::stream_call` | no finding |
| 355 | `FakeCameraGateway::get_feature` | [r2-1](#r2-1) |
| 361 | `FakeCameraGateway::set_feature` | no finding |
| 367 | `FakeCameraGateway::begin_unmodeled` | no finding |
| 373 | `FakeCameraGateway::unmodeled` | no finding |

### r2-1

Line 158, `FakeCameraGateway declarations` (comments). Three comments duplicate rules stated elsewhere or narrate a self-evident method, and two protected comments carry redundant words.

1. Replace line 158 with `// Feature scripts take priority over method-wide scripts.`
2. Delete line 184 above `note`.
3. Delete line 337 above `begin_call`, which repeats line 146 and `fake_camera_gateway.cpp` line 261.
4. Delete line 347 above `write_refusal`, which repeats line 342 `// Caller holds mutex_.` and restates the function name.
5. Replace line 353 with `// lookup and store run under mutex_.`

Only comments change. Every frozen Step 5 to 7 declaration stays intact, and the script priority, log timing, mutex, selector, timeout, and thread-binding rules remain documented.

Model: `src/venimapping_camera/include/venimapping_camera/vimbax_camera_gateway.hpp`, `VimbaXCameraGateway`.

Expected delta: 0 code lines, -3 comment lines.

## src/venimapping_camera/test/fakes/fake_camera_gateway.cpp

| Line | Function, case, or declaration | Findings |
|---:|---|---|
| 28 | `unknown_feature` | no finding |
| 35 | `access_error` | no finding |
| 42 | `lookup` | no finding |
| 49 | `find_value` | no finding |
| 58 | `store_value` | no finding |
| 72 | `report_script_type_mismatch` | no finding |
| 77 | `fake_driver_error` | no finding |
| 82 | `fake_gateway_timeout` | no finding |
| 88 | `FakeCameraGateway::FakeCameraGateway` | no finding |
| 98 | `FakeCameraGateway::script (method)` | no finding |
| 103 | `FakeCameraGateway::script (method and feature)` | no finding |
| 112 | `FakeCameraGateway::delay (method)` | no finding |
| 117 | `FakeCameraGateway::delay (method and feature)` | no finding |
| 125 | `FakeCameraGateway::on_stream_start` | no finding |
| 131 | `FakeCameraGateway::on_stream_stop` | no finding |
| 137 | `FakeCameraGateway::bind_to_current_thread` | no finding |
| 143 | `FakeCameraGateway::set_stream_state` | no finding |
| 149 | `FakeCameraGateway::stream_state` | no finding |
| 155 | `FakeCameraGateway::set_enum` | no finding |
| 161 | `FakeCameraGateway::set_trigger_mode` | no finding |
| 167 | `FakeCameraGateway::set_float` | no finding |
| 173 | `FakeCameraGateway::set_bool` | no finding |
| 179 | `FakeCameraGateway::float_value` | no finding |
| 185 | `FakeCameraGateway::trigger_mode` | no finding |
| 191 | `FakeCameraGateway::calls` | no finding |
| 197 | `FakeCameraGateway::call_threads` | no finding |
| 203 | `FakeCameraGateway::feature_modules` | no finding |
| 209 | `FakeCameraGateway::note` | no finding |
| 219 | `FakeCameraGateway::wait_for_call` | no finding |
| 225 | `FakeCameraGateway::wait_for_call_count` | no finding |
| 235 | `FakeCameraGateway::begin_call` | no finding |
| 268 | `FakeCameraGateway::pop_script` | no finding |
| 281 | `FakeCameraGateway::pop_delay` | no finding |
| 294 | `FakeCameraGateway::write_refusal` | [r2-2](#r2-2) |
| 305 | `FakeCameraGateway::locked_while_streaming` | [r2-2](#r2-2) |
| 311 | `FakeCameraGateway::stream_call` | no finding |
| 342 | `FakeCameraGateway::get_feature` | no finding |
| 361 | `FakeCameraGateway::set_feature` | no finding |
| 387 | `FakeCameraGateway::begin_unmodeled` | no finding |
| 403 | `FakeCameraGateway::connection_status` | no finding |
| 413 | `FakeCameraGateway::camera_status` | no finding |
| 421 | `FakeCameraGateway::stream_start` | no finding |
| 426 | `FakeCameraGateway::stream_stop` | no finding |
| 431 | `FakeCameraGateway::feature_int_get` | no finding |
| 440 | `FakeCameraGateway::feature_int_set` | no finding |
| 450 | `FakeCameraGateway::feature_float_get` | no finding |
| 459 | `FakeCameraGateway::feature_float_set` | no finding |
| 469 | `FakeCameraGateway::feature_bool_get` | no finding |
| 478 | `FakeCameraGateway::feature_bool_set` | no finding |
| 488 | `FakeCameraGateway::feature_enum_get` | no finding |
| 501 | `FakeCameraGateway::feature_enum_set` | no finding |

### r2-2

Line 296, `FakeCameraGateway::write_refusal and FakeCameraGateway::locked_while_streaming` (reduction). Private helper `locked_while_streaming` has one caller (`write_refusal`) and adds a separate declaration and definition without lowering complexity.

1. Delete `locked_while_streaming` at `fake_camera_gateway.hpp` line 349.
2. Delete lines 305 to 309 of `fake_camera_gateway.cpp`.
3. Replace line 296 with `if (stream_state_ == FakeStreamState::kActive &&` followed by `(name == kPixelFormat || name == kWidth || name == kHeight || name == kTriggerMode)) {` indented to stay within 100 columns.

Both write-refusal checks still test the same stream state and feature names under `mutex_` and return `access_error`. Because `locked_while_streaming` is private, frozen Q7 contracts stay intact and cognitive complexity stays at 5.

Expected delta: -5 code lines, 0 comment lines.

## src/venimapping_camera/test/fakes/fake_frame_source.hpp

| Line | Function, case, or declaration | Findings |
|---:|---|---|
| 19 | `SubscriptionHooks` | no finding |
| 24 | `FakeFrameSource::FakeFrameSource` | no finding |
| 25 | `FakeFrameSource::~FakeFrameSource` | no finding |
| 27 | `FakeFrameSource::FakeFrameSource (copy, deleted)` | no finding |
| 28 | `FakeFrameSource::FakeFrameSource (move, deleted)` | no finding |
| 29 | `FakeFrameSource::operator= (copy, deleted)` | no finding |
| 30 | `FakeFrameSource::operator= (move, deleted)` | no finding |
| 33 | `FakeFrameSource::inject` | no finding |
| 36 | `FakeFrameSource::set_matched_publishers` | no finding |
| 37 | `FakeFrameSource::subscriptions_opened` | no finding |
| 39 | `FakeFrameSource::subscription_stats` | no finding |
| 42 | `FakeFrameSource::wait_for_take_calls` | no finding |
| 45 | `FakeFrameSource::taken_seqs` | no finding |
| 47 | `FakeFrameSource::arm_take_hold` | no finding |
| 48 | `FakeFrameSource::wait_until_take_held` | no finding |
| 49 | `FakeFrameSource::release_take_hold` | no finding |
| 52 | `FakeFrameSource::on_open_admission` | no finding |
| 54 | `FakeFrameSource::set_event_sink` | no finding |
| 56 | `FakeFrameSource::subscribe` | no finding |
| 58 | `FakeFrameSource::matched_publishers` | no finding |
| 59 | `FakeFrameSource::open_admission` | no finding |
| 60 | `FakeFrameSource::close_admission` | no finding |
| 61 | `FakeFrameSource::stats` | no finding |
| 64 | `FakeFrameSource::emit` | no finding |

No finding in this file.

## src/venimapping_camera/test/fakes/fake_frame_source.cpp

| Line | Function, case, or declaration | Findings |
|---:|---|---|
| 15 | `SubscriptionHooks` | no finding |
| 42 | `HookedSubscription::HookedSubscription` | no finding |
| 50 | `HookedSubscription::~HookedSubscription` | no finding |
| 52 | `HookedSubscription::HookedSubscription (copy, deleted)` | no finding |
| 53 | `HookedSubscription::HookedSubscription (move, deleted)` | no finding |
| 54 | `HookedSubscription::operator= (copy, deleted)` | no finding |
| 55 | `HookedSubscription::operator= (move, deleted)` | no finding |
| 57 | `HookedSubscription::take` | no finding |
| 63 | `HookedSubscription::try_take` | no finding |
| 69 | `HookedSubscription::close` | no finding |
| 71 | `HookedSubscription::stats` | no finding |
| 74 | `HookedSubscription::before_pull` | no finding |
| 94 | `HookedSubscription::record_pull` | [r2-3](#r2-3) |
| 111 | `FakeFrameSource::FakeFrameSource` | no finding |
| 116 | `FakeFrameSource::~FakeFrameSource` | no finding |
| 118 | `FakeFrameSource::inject` | no finding |
| 139 | `FakeFrameSource::set_matched_publishers` | no finding |
| 144 | `FakeFrameSource::subscriptions_opened` | no finding |
| 150 | `FakeFrameSource::subscription_stats` | no finding |
| 163 | `FakeFrameSource::wait_for_take_calls` | no finding |
| 174 | `FakeFrameSource::taken_seqs` | [r2-4](#r2-4) |
| 184 | `FakeFrameSource::arm_take_hold` | no finding |
| 193 | `FakeFrameSource::wait_until_take_held` | no finding |
| 202 | `FakeFrameSource::release_take_hold` | no finding |
| 212 | `FakeFrameSource::on_open_admission` | no finding |
| 218 | `FakeFrameSource::set_event_sink` | no finding |
| 224 | `FakeFrameSource::subscribe` | no finding |
| 245 | `FakeFrameSource::matched_publishers` | no finding |
| 251 | `FakeFrameSource::open_admission` | no finding |
| 266 | `FakeFrameSource::close_admission` | no finding |
| 277 | `FakeFrameSource::stats` | no finding |
| 282 | `FakeFrameSource::emit` | no finding |

### r2-3

Line 97, `HookedSubscription::record_pull` (reduction). Local variable `seq` has one use on line 99 and repeats the meaning of `receive_seq()`.

1. Delete line 97 (`const std::uint64_t seq = (*result)->receive_seq();`).
2. Replace line 99 with `hooks_->records[index_].taken.push_back((*result)->receive_seq());`.

`receive_seq()` is a const accessor with no lock or side effect. The pull decorator still locks `hooks_->mutex`, records only present frames, and returns `result` unchanged.

Expected delta: -1 code line, 0 comment lines.

### r2-4

Line 178, `FakeFrameSource::taken_seqs` (reduction). Four lines branch on `found == hooks_->records.end()` to return an empty vector or a copy of `taken`, unlike the one-line conditional in `subscription_stats` at line 160.

1. Replace lines 178 to 181 with `return found == hooks_->records.end() ? std::vector<std::uint64_t>{} : found->second.taken;`.

The lookup and copy still run under `hooks_->mutex`. Missing indices return an empty vector, existing indices return the recorded sequences, and public `FakeFrameSource` signatures do not change.

Model: `src/venimapping_camera/test/fakes/fake_camera_gateway.cpp`, `lookup`.

Expected delta: -3 code lines, 0 comment lines.

## src/venimapping_camera/test/controller_test_support.hpp

| Line | Function, case, or declaration | Findings |
|---:|---|---|
| 36 | `Timing and frame constants` | no finding |
| 41 | `phase1_options` | no finding |
| 44 | `bound_init` | [r2-5](#r2-5) |
| 46 | `start_recording_thread` | no finding |
| 50 | `describe` | no finding |
| 63 | `is_code (Expected)` | no finding |
| 69 | `is_code (optional)` | no finding |
| 75 | `is_driver` | no finding |
| 81 | `is_error` | no finding |
| 85 | `find_entry` | no finding |
| 89 | `count_entry` | no finding |
| 92 | `entries_between` | [r2-5](#r2-5) |
| 97 | `readback_calls` | no finding |
| 99 | `joined` | no finding |
| 101 | `expect_about` | no finding |
| 104 | `wait_for` | no finding |
| 118 | `Gate::open` | no finding |
| 119 | `Gate::wait_for` | no finding |
| 120 | `Gate::pass` | [r2-6](#r2-6) |
| 128 | `hold_stream_stop` | no finding |
| 133 | `LimitedThread::LimitedThread` | no finding |
| 135 | `LimitedThread::LimitedThread (copy, deleted)` | no finding |
| 136 | `LimitedThread::LimitedThread (move, deleted)` | no finding |
| 137 | `LimitedThread::operator= (copy, deleted)` | no finding |
| 138 | `LimitedThread::operator= (move, deleted)` | no finding |
| 140 | `LimitedThread::~LimitedThread` | no finding |
| 142 | `LimitedThread::join_within` | no finding |
| 155 | `WorkerExitMark::arm` | [r2-5](#r2-5) |
| 160 | `Rig::Rig` | no finding |
| 162 | `Rig::Rig (copy, deleted)` | no finding |
| 163 | `Rig::Rig (move, deleted)` | no finding |
| 164 | `Rig::operator= (copy, deleted)` | no finding |
| 165 | `Rig::operator= (move, deleted)` | no finding |
| 166 | `Rig::~Rig` | no finding |
| 168 | `Rig::start` | no finding |
| 169 | `Rig::open` | no finding |
| 170 | `Rig::status` | no finding |
| 171 | `Rig::gateway_calls` | no finding |

### r2-5

Line 43, `Test support declarations` (comments). Two comments restate behavior already clear from declarations, and `WorkerExitMark` splits its usage rule across two separate comment lines.

1. Delete line 43 above `bound_init`.
2. Delete line 91 above `entries_between`.
3. Replace line 151 with `// Arm inside WorkerInit. The delayed thread_local store finishes before a worker join returns.`
4. Delete line 154 (`// Call inside WorkerInit.`).

Only comments change. All four frozen constants, every helper declaration, all lifetime ordering notes, and both design section citations remain intact.

Model: `src/venimapping_camera/include/venimapping_camera/vimbax_camera_gateway.hpp`, `VimbaXCameraGateway`.

Expected delta: 0 code lines, -3 comment lines.

## src/venimapping_camera/test/controller_test_support.cpp

| Line | Function, case, or declaration | Findings |
|---:|---|---|
| 18 | `ExitGuard::ExitGuard` | no finding |
| 19 | `ExitGuard::ExitGuard (copy, deleted)` | no finding |
| 20 | `ExitGuard::ExitGuard (move, deleted)` | no finding |
| 21 | `ExitGuard::operator= (copy, deleted)` | no finding |
| 22 | `ExitGuard::operator= (move, deleted)` | no finding |
| 24 | `ExitGuard::~ExitGuard` | no finding |
| 39 | `phase1_options` | no finding |
| 55 | `bound_init` | no finding |
| 63 | `start_recording_thread` | no finding |
| 71 | `is_error` | no finding |
| 76 | `find_entry` | no finding |
| 88 | `count_entry` | no finding |
| 93 | `entries_between` | no finding |
| 104 | `readback_calls` | no finding |
| 118 | `joined` | no finding |
| 127 | `expect_about` | no finding |
| 136 | `Gate::open` | no finding |
| 145 | `Gate::wait_for` | no finding |
| 151 | `Gate::pass` | [r2-6](#r2-6) |
| 158 | `hold_stream_stop` | [r2-6](#r2-6) |
| 169 | `LimitedThread::LimitedThread` | no finding |
| 177 | `LimitedThread::~LimitedThread` | no finding |
| 186 | `LimitedThread::join_within` | [r2-7](#r2-7) |
| 197 | `WorkerExitMark::arm` | no finding |
| 204 | `Rig::Rig` | no finding |
| 216 | `Rig::start` | [r2-8](#r2-8) |
| 229 | `Rig::open` | no finding |
| 234 | `Rig::status` | no finding |
| 239 | `Rig::gateway_calls` | no finding |

### r2-6

Line 151, `Gate::pass, hold_stream_stop, and pass_gate` (reduction). `Gate::pass`, `hold_stream_stop`, and `pass_gate` in `controller_lifecycle_test.cpp` duplicate the same bounded gate wait and `ADD_FAILURE` check.

1. In `controller_test_support.hpp` line 120, change `Gate::pass` to `void pass(std::chrono::milliseconds limit = kWaitLimit,` and `std::string_view failure = "the start gate did not open");`.
2. In `controller_test_support.cpp` lines 151 to 156, update `Gate::pass` to pass `limit` to `wait_for` and stream `failure` to `ADD_FAILURE()`.
3. In `controller_test_support.cpp` lines 161 to 165, replace the `hold_stream_stop` callback with `[stop_gate] { stop_gate->pass(kWaitLimit, "the stream_stop gate did not open"); }`.
4. In `controller_lifecycle_test.cpp`, delete `pass_gate` at lines 41 to 46.
5. Replace the five `pass_gate` calls at lines 171, 228, 334, 472, and 476 with `.pass(limit, failure)` using the same gate, limit, and message.

Every caller keeps its exact gate, wait limit, and failure text. `TakeCloseConcurrent` keeps `go.pass()` with the same defaults. Each case retains its exact transitive `ADD_FAILURE` count through `Gate::pass`, and cognitive complexity drops by 2.

Expected delta: -8 code lines, 0 comment lines.

### r2-7

Line 190, `LimitedThread::join_within` (reduction). `join_within` calls `std::fflush(stdout)` and `std::fflush(stderr)` before `std::abort()`, while `spin_until` and `DestroyWithPendingRequest` do not. GoogleTest already flushes stdout after `ADD_FAILURE()`, and stderr is unbuffered.

1. Delete lines 190 and 191 (`static_cast<void>(std::fflush(stdout));` and `static_cast<void>(std::fflush(stderr));`).

`ADD_FAILURE()` still prints and flushes the timeout report before `std::abort()`, and `thread_.join()` still runs on success. All three abort paths in the suite now match.

Expected delta: -2 code lines, 0 comment lines.

### r2-8

Line 218, `Rig::start` (dead-code). After `r1-25`, `Rig::Rig` throws on creation failure and never leaves `controller` null. No caller resets `controller` before `Rig::start()`, and `Rig::open` and `Rig::status` already dereference `controller` directly.

1. Delete lines 218 to 220 (`if (!controller) { return false; }`).

Every constructed `Rig` holds a non-null `controller`, and no test resets `controller` before `start()`. The `controller->start` call, `ADD_FAILURE`, and return value stay unchanged, and cognitive complexity drops by 1.

Expected delta: -3 code lines, 0 comment lines.

## src/venimapping_camera/test/controller_start_sequence_test.cpp

| Line | Function, case, or declaration | Findings |
|---:|---|---|
| 19 | `Controller.ColdFeedOrder` | no finding |
| 46 | `Controller.SelectorBeforeMode` | no finding |
| 65 | `Controller.RemoteDeviceModule` | no finding |
| 80 | `Controller.KeepsFramesBeforeReply` | no finding |
| 104 | `Controller.MatchTimeout` | no finding |
| 121 | `Controller.FormatRefusal` | no finding |
| 138 | `Controller.FormatCorrectionBits` | no finding |
| 162 | `Controller.WriteNeedsConfirmedStop` | no finding |
| 182 | `Controller.CorrectiveWriteOrder` | no finding |
| 199 | `Controller.WriteErrorReadbackDecides` | no finding |
| 225 | `Controller.ProfileMismatch` | no finding |
| 238 | `Controller.FloatTolerance` | no finding |

No finding in this file.

## src/venimapping_camera/test/controller_leases_deadlines_test.cpp

| Line | Function, case, or declaration | Findings |
|---:|---|---|
| 16 | `Controller.Busy` | no finding |
| 32 | `Controller.FeedOpenDeadline` | [r2-9](#r2-9) |
| 82 | `Controller.ExpiredDuringReadback` | no finding |
| 107 | `Controller.ExpiredBeforeStart` | no finding |

### r2-9

Line 38, `Controller.FeedOpenDeadline` (comments). Line 38 repeats the constant name `kStartEnded`, its literal text, and the callback timing rule already documented in `fake_camera_gateway.hpp` line 165.

1. Delete line 38 (`// The callback marks completion of the fake delay.`).

Only a redundant comment goes away. The `static_assert`, durations, callback note, worker-thread assertions, and ordering checks stay intact.

Expected delta: 0 code lines, -1 comment line.

## src/venimapping_camera/test/controller_recovery_test.cpp

| Line | Function, case, or declaration | Findings |
|---:|---|---|
| 16 | `expect_start_fail_reconciled` | no finding |
| 55 | `Controller.StartFailReconciled` | no finding |
| 60 | `Controller.FirstErrorMinus15` | no finding |
| 65 | `Controller.WedgeOnStartTimeout` | no finding |
| 93 | `Controller.WedgeOnStopFailure` | no finding |

No finding in this file.

## src/venimapping_camera/test/controller_lifecycle_test.cpp

| Line | Function, case, or declaration | Findings |
|---:|---|---|
| 31 | `kLifecycleRuns and kDestroyRuns` | no finding |
| 34 | `wait_for_queued_requests` | no finding |
| 41 | `pass_gate` | [r2-6](#r2-6) |
| 48 | `Controller.QueuedBeforeStart` | no finding |
| 70 | `Controller.InitFailure` | no finding |
| 90 | `Controller.ShutdownFromInit` | no finding |
| 110 | `Controller.ShutdownBeforeStart` | no finding |
| 153 | `run_start_shutdown_overlap` | [r2-6](#r2-6), [r2-10](#r2-10) |
| 200 | `Controller.StartShutdownOverlap` | no finding |
| 208 | `run_init_failure_with_shutdown` | [r2-6](#r2-6), [r2-10](#r2-10) |
| 265 | `Controller.InitFailureWithShutdown` | no finding |
| 273 | `run_shutdown_from_init_with_waiter` | no finding |
| 311 | `Controller.ShutdownFromInitWithWaiter` | no finding |
| 319 | `run_shutdown_joined_before_start_reads` | [r2-6](#r2-6) |
| 374 | `Controller.ShutdownJoinedBeforeStartReads` | no finding |
| 382 | `Controller.Shutdown` | [r2-11](#r2-11) |
| 413 | `Controller.DestroyWithPendingRequest` | [r2-10](#r2-10) |
| 448 | `Controller.FeedOutlivesController` | no finding |
| 462 | `run_feed_destroy_during_shutdown` | [r2-6](#r2-6) |
| 486 | `Controller.FeedDestroyDuringShutdown` | no finding |
| 494 | `Controller.FeedMoveAssignIntoLive` | no finding |

### r2-10

Line 186, `run_start_shutdown_overlap, run_init_failure_with_shutdown, and Controller.DestroyWithPendingRequest` (reduction). Three `EXPECT_TRUE(wait_for(...))` checks repeat the same multi-line lambda polling `status().state == StreamState::kShutDown`, alongside `wait_for_queued_requests` at line 34.

1. Add `[[nodiscard]] bool wait_for_shut_down(const AcquisitionController& controller, std::chrono::milliseconds limit = kWaitLimit)` after `wait_for_queued_requests` returning `wait_for([&controller] { return controller.status().state == StreamState::kShutDown; }, limit);`.
2. Replace lines 186 to 188 with `EXPECT_TRUE(wait_for_shut_down(controller));`.
3. Replace lines 239 to 243 with `EXPECT_TRUE(wait_for_shut_down(controller, 1000ms));`.
4. Replace lines 438 to 440 with `EXPECT_TRUE(wait_for_shut_down(*controller));`.

Each site polls the same `status().state == StreamState::kShutDown` predicate with the same limit (`kWaitLimit`, `1000ms`, and `kWaitLimit`). In `DestroyWithPendingRequest`, `controller` is non-null and kept alive by `start_gate`. Every `EXPECT_TRUE` remains at its call site.

Expected delta: -2 code lines, 0 comment lines.

### r2-11

Line 394, `Controller.Shutdown` (comments). Line 394 narrates `hold_stream_stop`, `consumer.join_within`, and `stop_gate->open()` immediately below it.

1. Delete line 394 (`// Keep the stop blocked until the consumer returns.`).

Only a narrating comment is removed. The stop gate, bounded joins, log checks, and worker-thread assertions stay unchanged.

Expected delta: 0 code lines, -1 comment line.

## src/venimapping_camera/test/acquisition_controller_stress_test.cpp

| Line | Function, case, or declaration | Findings |
|---:|---|---|
| 26 | `spin` | no finding |
| 35 | `move_assign` | no finding |
| 41 | `spin_until` | no finding |
| 55 | `run_take_close_concurrent` | no finding |
| 114 | `ControllerStress.TakeCloseConcurrent` | no finding |
| 122 | `SweepPoint` | no finding |
| 128 | `expect_stopped_after_shutdown` | no finding |
| 137 | `run_shutdown_at` | no finding |
| 156 | `run_shutdown_at_last_release` | no finding |
| 174 | `ControllerStress.ShutdownSweep` | no finding |
| 205 | `BadOptions` | no finding |
| 211 | `ControllerStress.OptionValidation` | no finding |
| 256 | `ControllerStress.DuplicateAndEmptyStart` | no finding |
| 276 | `ControllerStress.EmptyFeedAndBadOptions` | no finding |
| 312 | `run_minus3_at_stream_start` | no finding |
| 340 | `run_minus3_at_last_release` | [r2-12](#r2-12) |
| 366 | `run_minus3_at_shutdown` | no finding |
| 384 | `ControllerStress.DriverNotFound` | no finding |
| 402 | `ControllerStress.CreatedConcurrentShutdown` | no finding |
| 419 | `ControllerStress.DestroyDuringPost` | no finding |
| 439 | `ControllerStress.CloseVsOpenRace` | [r2-12](#r2-12), [r2-13](#r2-13) |
| 486 | `ControllerStress.RecoveryChecksShutdown` | no finding |
| 506 | `ControllerStress.TriggerSelectorDriverRefusalSkipsMode` | no finding |
| 526 | `ControllerStress.TriggerSelectorTimeoutContinues` | no finding |
| 549 | `ControllerStress.GetImageBusyMessage` | no finding |
| 568 | `ControllerStress.WedgeMessageNamesBothErrors` | no finding |
| 595 | `ControllerStress.ShutdownFalseWedgeStopsStream` | no finding |
| 617 | `ControllerStress.ShutdownDuringReconciliation` | [r2-12](#r2-12) |
| 643 | `ControllerStress.ShutdownTrueWedgeKeepsLastError` | no finding |
| 666 | `ColdFailure` | no finding |
| 675 | `run_cold_start_failure` | no finding |
| 717 | `ControllerStress.ColdStartFailureMatrix` | no finding |
| 765 | `Chaos constants` | no finding |
| 770 | `ChaosRound` | [r2-15](#r2-15) |
| 781 | `pick` | no finding |
| 786 | `open_chaos_feed` | no finding |
| 811 | `churn_feeds` | [r2-15](#r2-15) |
| 855 | `inject_frames` | [r2-15](#r2-15) |
| 863 | `inject_faults` | [r2-14](#r2-14), [r2-15](#r2-15) |
| 920 | `watch_status` | [r2-15](#r2-15) |
| 936 | `run_chaos_round` | [r2-12](#r2-12), [r2-15](#r2-15), [r2-16](#r2-16) |
| 987 | `ControllerStress.RandomizedChaos` | no finding |

### r2-12

Line 356, `Stress helper and case comments` (comments). One serial-worker comment spans two lines where one suffices, and three comments restate the test name or code immediately below them.

1. Replace lines 356 to 357 with `// The serial worker finishes recovery before the retry, exposing any extra stop.`
2. Delete line 438 above `CloseVsOpenRace`.
3. Delete line 616 above `ShutdownDuringReconciliation`.
4. Delete line 952 above `std::vector<std::jthread> stoppers;`.

Only comments change. Every fixed-value, lifetime, lock, fault-weight, and camera-simulation comment remains intact, and no test code or frozen constant changes.

Expected delta: 0 code lines, -4 comment lines.

### r2-13

Line 458, `ControllerStress.CloseVsOpenRace` (reduction). The `closer` lambda uses a three-line raw spin loop with `std::atomic_signal_fence` even though `spin_until` at line 41 already provides that bounded spin.

1. Replace lines 458 to 460 with `spin_until([&go] { return go.load(); }, "the close-vs-open start signal");`.

`spin_until` tests `go.load()` first, fences on each miss, and reads the clock only every 1024 misses. `go.store(true)` follows `closer` startup at once, so the race window stays tight, the spin gains a timeout bound, and cognitive complexity drops by 1.

Expected delta: -2 code lines, 0 comment lines.

### r2-14

Line 865, `inject_faults` (reduction). Nine switch arms (cases 0 to 8) repeat `gateway.script(...)` with a one-element result vector differing only in method, feature, and `ScriptedResult`.

1. Replace `kStartErrors` at lines 865 to 866 with a local `struct ScriptedFault { GatewayMethod method; std::string feature; ScriptedResult result; };`, a `driver_fail` lambda, `timeout_fail`, and `const std::array<ScriptedFault, 9> faults` holding the nine entries for draws 0 to 8 in order.
2. Switch on `const int fault = pick(random, 0, 15); fault` with cases 9 to 10 (`set_float`), 11 to 12 (`delay` on `kStreamStart`), 13 to 15 (`delay` on `kFeatureIntGet`), and `default:` calling `gateway.script(entry.method, entry.feature, {entry.result});` for `faults.at(static_cast<std::size_t>(fault))`.
3. Keep the delay calls, sleep draw, and fault weights unchanged, with every line at 100 columns or less.
4. Note that `r2-15` independently updates the signature and loop condition of `inject_faults`.

Each draw from 0 to 15 maps to the exact same gateway call, feature key (empty string for method-wide scripts), error code, `apply` flag, and RNG sequence. Keeping one `switch` keeps cognitive complexity at 3.

Expected delta: -6 code lines, 0 comment lines.

### r2-15

Line 944, `ChaosRound, chaos user threads, and run_chaos_round` (reduction). `ChaosRound::stop` and the custom-deleter `std::unique_ptr` guard `stop_users` duplicate the cooperative stop that `std::jthread` already provides via `std::stop_token`.

1. Delete `std::atomic<bool> stop{false};` from `ChaosRound` at line 772.
2. Add `const std::stop_token& stop` as the first parameter of `churn_feeds` (line 811), `inject_frames` (line 855), `inject_faults` (line 863), and `watch_status` (line 920).
3. Replace `!round.stop.load()` with `!stop.stop_requested()` in each of those four loops.
4. In `run_chaos_round`, delete `stop_users` at lines 944 to 945.
5. Replace lines 946 to 950 with direct `users.emplace_back` calls passing `std::ref(round)` (`churn_feeds` with `seed + 1U`, `churn_feeds` with `seed + 2U`, `inject_frames`, `inject_faults` with `seed + 3U`, and `watch_status`).
6. Note that `r2-14` independently updates the body of `inject_faults`.

`std::jthread` passes its stop token to callables taking `const std::stop_token&` first and calls `request_stop()` then `join()` on destruction during both normal exit and partial-startup unwinding. All seeds, threads, churn durations, and post-join assertions stay identical.

Expected delta: -3 code lines, 0 comment lines.

### r2-16

Line 971, `run_chaos_round` (reduction). Lines 971 to 973 loop over `stoppers` to call `join()`, which `stoppers.clear()` already performs through `std::jthread::~jthread()`.

1. Replace lines 971 to 973 (`for (std::jthread& stopper : stoppers) { stopper.join(); }`) with `stoppers.clear();`.

Clearing the `std::vector<std::jthread>` destroys and joins every stopper thread before the 20 ms post-shutdown churn sleep. All stopper threads still finish before the users keep calling into the shut-down controller, and cognitive complexity drops by 1.

Expected delta: -2 code lines, 0 comment lines.

## Total expected deltas

| Group | Current code lines | Current comment lines | Expected code delta | Expected comment delta |
|---|---:|---:|---:|---:|
| Fakes | 1,083 | 27 | -9 | -3 |
| Tests | 2,046 | 60 | -28 | -9 |
| Total | 3,129 | 87 | -37 | -12 |

After these reductions, fakes hold 24 comment lines in about 1,074 code lines (0.022), and tests hold 51 comment lines in about 2,018 code lines (0.025), matching the reference density of 0.020 while dropping total cognitive complexity by 5.

## Conflicts between the checklist and the reference code

No new conflict appeared in round 2. As recorded in round 1 (`r1-21`), `Rig::open`, `Rig::status`, and `Rig::gateway_calls` remain as named domain operations matching `driver_error` in `src/venimapping_camera/src/gateway_support/gateway_errors.cpp` rather than removing forwarding wrappers under checklist item 3.2.

## Verdicts on earlier fixes

All 60 applied findings from round 1 (commits `48185f1`, `17e4cc7`, and `0135ad8`) keep exact behavior, assertion strength, frozen constants (including both branches `20 : 3` of `kLifecycleRuns`), synchronization safety, and frozen Q7 contracts.

| Finding | Verdict | Evidence |
|---|---|---|
| r1-1 | kept | Only comments changed in `fake_camera_gateway.hpp`. All public declarations, defaults, inline bodies, and simulation rules stayed intact. |
| r1-2 | kept | Designated aggregate returns in `ScriptedResult::fail`, `fail_applied`, `ok`, and `returns` initialize `error`, `apply`, and `value` with the exact same values. |
| r1-3 | kept | Only whitespace changed across 14 wrapped lines in `fake_camera_gateway.hpp`. All signatures, qualifiers, and log arguments stayed identical. |
| r1-4 | kept | Only comments changed in `fake_camera_gateway.cpp`. The lock-scope and timeout-refusal comments and all code stayed intact. |
| r1-5 | kept | `std::ranges::move` appends results to `scripts_[key]` in FIFO order under the same `lock_guard` as the previous loop. |
| r1-6 | kept | The constructor inserts `AcquisitionFrameRateEnable` into `bools_` and no method erases from `bools_`, so direct `find` dereference returns the same refusal. |
| r1-7 | kept | Traced all four combinations of scripted error and transitional state in `stream_call`. State updates, -15 refusals, and callbacks match the base. |
| r1-8 | kept | `connection_status` still returns a scripted error first, emits `ADD_FAILURE` on a wrong type inside `scripted_value`, and falls back to `true` via `value_or(true)`. |
| r1-9 | kept | The constructor inserts `TriggerSelector` into `enums_` and no method erases it, so direct `find` dereference in `feature_enum_get` and `feature_enum_set` keeps identical lookup and write behavior. |
| r1-10 | kept | Wrapping `begin_unmodeled` changed only whitespace, and passing `{}` for `const std::string&` in `connection_status` builds the same empty key. |
| r1-11 | kept | Only comments changed in `fake_frame_source.hpp`. Every frozen public declaration stayed unchanged. |
| r1-12 | kept | Defect fix replaced `Record::released` with `generation` and `released_through` counters, keeping pre-take release, re-arm visibility, wait limit, and `ADD_FAILURE` intact. |
| r1-13 | kept | Defect fix constructs `HookedSubscription` before committing `records[index].inner` and incrementing `opened` under `hooks_->mutex`, preserving index order and RAII cleanup. |
| r1-14 | kept | Defect fix requires `found->second.inner` in `wait_for_take_calls` and notifies `hooks_->changed` after committing in `subscribe`, with no other behavior change. |
| r1-15 | kept | Only comments changed in `fake_frame_source.cpp`. The catch-all `noexcept` guard in `close_admission` stayed intact. |
| r1-16 | kept | Removing `mutable` from `SubscriptionHooks::mutex` and `changed` keeps identical locking because const `FakeFrameSource` methods access a non-const pointee via `shared_ptr`. |
| r1-17 | kept | `HookedSubscription::take` and `try_take` still call `before_pull()` first and `record_pull` appends `receive_seq()` under `hooks_->mutex` only when a frame is present. |
| r1-18 | kept | Only comments changed in `controller_test_support.hpp`. All four frozen constants and all helper declarations stayed intact. |
| r1-19 | kept | Wrapping `is_error` one parameter per line changed only whitespace and kept identical parameter types and order. |
| r1-20 | kept | Only comments changed in `controller_test_support.cpp`. `LimitedThread` limits, failure reporting, and abort stayed intact. |
| r1-21 | kept | `Rig::gateway_calls` filters its snapshot copy with `std::erase_if` on prefix `"source "`, keeping order, duplicates, and test notes identical to `gateway_only`. |
| r1-22 | kept | `count_entry` returns `static_cast<std::size_t>(std::ranges::count(log, entry))`, matching the previous exact-match loop. |
| r1-23 | kept | `joined` moves each part with `std::ranges::move` in outer loop order, preserving every expected log entry and its position. |
| r1-24 | kept | `phase1_options` designates all eight `AcquisitionProfile` fields with the same literals and leaves `linger` at its default. |
| r1-25 | kept | Defect fix keeps `ADD_FAILURE` on create error and throws `std::runtime_error` instead of leaving `Rig::controller` null, with no change on the success path. |
| r1-26 | kept | Only comments changed in `controller_start_sequence_test.cpp`. All 12 test cases and all assertions stayed intact. |
| r1-27 | kept | Removing `set_stream_state(kStopped)` on a fresh `Rig` leaves `FormatCorrectionBits` in the exact same initial `kStopped` state with all assertions intact. |
| r1-28 | kept | `calls[i].contains("_set ")` checks the exact same case-sensitive substring as `find != npos` in `WriteNeedsConfirmedStop`. |
| r1-29 | kept | All six positive `EXPECT_TRUE(...contains...)` checks and one `EXPECT_FALSE` check test the exact same haystacks, needles, and diagnostics. |
| r1-30 | kept | Only comments changed in `controller_leases_deadlines_test.cpp`. The 5000 ms `static_assert` and all deadline checks stayed intact. |
| r1-31 | kept | Wrapping the `on_stream_start` lambda in `FeedOpenDeadline` changed only whitespace and kept the exact same captures and note entry. |
| r1-32 | kept | `start_recording_thread` runs the exact same `WorkerInit` body for `FeedOpenDeadline` and `Shutdown`, and both callers kept their `ASSERT_TRUE` checks. |
| r1-33 | kept | Only comments changed in `controller_recovery_test.cpp`. Both reconciliation cases and both wedge cases kept all assertions. |
| r1-34 | kept | `hold_stream_stop` installs the exact same `shared_ptr<Gate>` callback with `kWaitLimit` and `ADD_FAILURE` for `expect_start_fail_reconciled` and `Controller.Shutdown`. |
| r1-35 | kept | Only comments changed in `controller_lifecycle_test.cpp`. Both branches of `kLifecycleRuns` (20 and 3), `kDestroyRuns` (1000), `exited` declarations, and `kWaitLimit * 2` stayed intact. |
| r1-36 | kept | `wait_for_queued_requests` polls the exact same `queued_requests` count predicate, and `QueuedBeforeStart`, `InitFailure`, and `ShutdownBeforeStart` each kept `ASSERT_TRUE`. |
| r1-37 | kept | The eight plain `bool` snapshots in the lifecycle helpers are each written once by their own thread and read only after `join_within` synchronizes completion. All four `exited` flags remain atomic before `Rig`. |
| r1-38 | kept | Defect fix adds `std::abort()` right after `ADD_FAILURE` on the `kWaitLimit * 2` gate timeout in `DestroyWithPendingRequest`, keeping all waits and assertions unchanged. |
| r1-39 | kept | `pass_gate` preserves each gate, limit, failure message, and `ADD_FAILURE` across all five lifecycle call sites without touching the doubled `DestroyWithPendingRequest` gate. |
| r1-40 | kept | Wrapping four lambdas in `controller_lifecycle_test.cpp` changed only whitespace and kept all predicates, captures, and limits identical. |
| r1-41 | kept | Only comments changed in `acquisition_controller_stress_test.cpp`. All seven frozen stress constants and all 19 stress cases stayed intact. |
| r1-42 | kept | `BadOptions::code` defaults to `kInvalidArgument` while the format row keeps `kFormatNotStreamable`, so `OptionValidation` runs the exact same 11 cases. |
| r1-43 | kept | `expect_stopped_after_shutdown` runs the exact same four `EXPECT` checks for `run_shutdown_at` and `run_shutdown_at_last_release`. |
| r1-44 | kept | Defect fix bounds the two spin loops in `CreatedConcurrentShutdown` and `DestroyDuringPost` with `spin_until` using `kWaitLimit` and keeps 5000 and 10000 runs intact. |
| r1-45 | kept | `most_leases` is written only by the watcher thread via `std::max` and read only after `watcher.join()`, keeping the exact same lease bound assertions. |
| r1-46 | kept | `RecoveryChecksShutdown` compares `detail::CheckPoint` enumerators directly with `EXPECT_EQ`, keeping all seven checks equivalent to the removed switch. |
| r1-47 | kept | `std::vector<ScriptedResult>(3, ...)` and `(2, ...)` construct the exact same timeout script vectors for `ShutdownDuringReconciliation` and `run_cold_start_failure`. |
| r1-48 | kept | `lease_seen`, `outage_seen`, and `wedge_seen` are written only by the watcher thread and read only after `watcher.join()`, keeping all three `EXPECT_EQ` checks intact. |
| r1-49 | kept | `ColdFailure` defaults `heal` to a no-op lambda and `starts_after_retry` to 1, keeping the exact same four matrix rows and assertions. |
| r1-50 | kept | `open_chaos_feed` preserves the exact RNG draw order, capacity distribution, deadline range, and post-shutdown counter check from `churn_feeds`. |
| r1-51 | kept | Sharing cases 2 and 3 in `churn_feeds` draws a timeout only when `operation == 2` and `slot` is engaged, keeping identical RNG draws and post-shutdown checks. |
| r1-52 | kept | `kStartErrors` maps faults 0, 1, and 2 to -1, -3, and -15 in the exact same order without changing any RNG draw or fault weight. |
| r1-53 | kept | Defect fix declares the `stop_users` scope guard after `users` and before `emplace_back` so `round.stop` becomes `true` before `users` join on normal exit and unwinding. |
| r1-54 | kept | Wrapping eight lines and simplifying the seed arithmetic (with parentheses added in the static fix) preserved every operand and all eight round seeds. |
| r1-55 | kept | Defect fix switches the two watcher threads in `CloseVsOpenRace` and `run_cold_start_failure` to `const std::stop_token&` and `request_stop()`, keeping explicit joins and all checks. |
| r1-56 | kept | Moving `FeatureMap<T>` to `fake_camera_gateway.hpp` uses the exact same `std::map<std::string, T, std::less<>>` type on private members only. |
| r1-57 | kept | Renaming private helper `report_scripted_type` to `report_script_type_mismatch` updated all three sites and kept the exact `ADD_FAILURE` text. |
| r1-58 | kept | Returning `*std::move(value)` in `not_modeled` and `get_feature` moves from a dying local optional with identical return values. |
| r1-59 | kept | `subscription_stats` returns `inner ? inner->stats() : FrameSubscriptionStats{}` outside the hook lock, matching the previous branch. |
| r1-60 | kept | Defect fix replaces `Gate done_` in `LimitedThread` with promise and future using `set_value_at_thread_exit()` declared before `thread_`, covering `thread_local` teardown with the same timeout and abort. |

## Deferred findings

None. No out-of-scope defect or design conflict appeared, and none of the three baseline size-exception files needs a new file split to lower complexity.
