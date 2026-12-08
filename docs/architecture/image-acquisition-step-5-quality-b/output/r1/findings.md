# Round 1 audit

## Findings by stage

The audit covers 11 files at `d482d319dbf6`. Of 60 findings, nine belong in the defect stage.

| Defect | Failure |
|---|---|
| [r1-12](#r1-12) | Re-arming a take hold can hide the previous release. |
| [r1-13](#r1-13) | A failed allocation can consume a subscription index or retain an open queue. |
| [r1-14](#r1-14) | A zero-count waiter can see an unopened subscription or miss its creation. |
| [r1-25](#r1-25) | A failed Rig constructor can leave a null controller for the case to dereference. |
| [r1-38](#r1-38) | The stream-start timeout can let destruction overtake a raw-pointer status read. |
| [r1-44](#r1-44) | Two stress cases can spin forever waiting for a publication. |
| [r1-53](#r1-53) | Partial chaos thread startup can hang during unwinding. |
| [r1-55](#r1-55) | Two status watchers ignore the stop request from their jthread destructors. |
| [r1-60](#r1-60) | A LimitedThread join can exceed its limit during thread-local teardown. |

The baseline contains 33 `Controller` cases and 19 `ControllerStress` cases. The inventories follow source order. Line numbers refer to the checkpoint.

## src/venimapping_camera/test/fakes/fake_camera_gateway.hpp

| Line | Function, case or declaration | Findings |
|---:|---|---|
| 30 | `fake_driver_error` | no finding |
| 31 | `fake_gateway_timeout` | no finding |
| 34 | `GatewayMethod` | [r1-1](#r1-1) |
| 69 | `FakeStreamState` | [r1-1](#r1-1) |
| 77 | `ScriptedValue` | [r1-1](#r1-1) |
| 90 | `ScriptedResult::fail` | [r1-1](#r1-1), [r1-2](#r1-2) |
| 97 | `ScriptedResult::fail_applied` | [r1-1](#r1-1), [r1-2](#r1-2) |
| 106 | `ScriptedResult::ok` | [r1-1](#r1-1), [r1-2](#r1-2) |
| 114 | `ScriptedResult::ignore` | [r1-1](#r1-1) |
| 117 | `ScriptedResult::returns` | [r1-1](#r1-1), [r1-2](#r1-2) |
| 126 | `kScriptable` | no finding |
| 131 | `report_scripted_type` | [r1-1](#r1-1), [r1-57](#r1-57) |
| 135 | `scripted_value` | [r1-1](#r1-1), [r1-57](#r1-57) |
| 152 | `not_modeled` | [r1-1](#r1-1), [r1-58](#r1-58) |
| 177 | `FakeCameraGateway::FakeCameraGateway` | [r1-1](#r1-1), [r1-56](#r1-56) |
| 178 | `FakeCameraGateway::~FakeCameraGateway` | no finding |
| 180 | `FakeCameraGateway::FakeCameraGateway (copy, deleted)` | no finding |
| 181 | `FakeCameraGateway::FakeCameraGateway (move, deleted)` | no finding |
| 182 | `FakeCameraGateway::operator= (copy, deleted)` | no finding |
| 183 | `FakeCameraGateway::operator= (move, deleted)` | no finding |
| 187 | `FakeCameraGateway::script (method)` | [r1-1](#r1-1) |
| 189 | `FakeCameraGateway::script (method and feature)` | [r1-1](#r1-1), [r1-3](#r1-3) |
| 191 | `FakeCameraGateway::delay (method)` | [r1-1](#r1-1) |
| 192 | `FakeCameraGateway::delay (method and feature)` | no finding |
| 195 | `FakeCameraGateway::on_stream_start` | [r1-1](#r1-1) |
| 198 | `FakeCameraGateway::on_stream_stop` | [r1-1](#r1-1) |
| 203 | `FakeCameraGateway::bind_to_current_thread` | [r1-1](#r1-1) |
| 206 | `FakeCameraGateway::set_stream_state` | [r1-1](#r1-1) |
| 207 | `FakeCameraGateway::stream_state` | no finding |
| 208 | `FakeCameraGateway::set_enum` | no finding |
| 209 | `FakeCameraGateway::set_trigger_mode` | no finding |
| 210 | `FakeCameraGateway::set_float` | no finding |
| 211 | `FakeCameraGateway::set_bool` | no finding |
| 212 | `FakeCameraGateway::float_value` | no finding |
| 214 | `FakeCameraGateway::trigger_mode` | [r1-1](#r1-1) |
| 218 | `FakeCameraGateway::calls` | [r1-1](#r1-1) |
| 220 | `FakeCameraGateway::call_threads` | [r1-1](#r1-1) |
| 222 | `FakeCameraGateway::feature_modules` | [r1-1](#r1-1) |
| 224 | `FakeCameraGateway::note` | no finding |
| 226 | `FakeCameraGateway::wait_for_call` | [r1-1](#r1-1) |
| 228 | `FakeCameraGateway::wait_for_call_count` | [r1-1](#r1-1) |
| 233 | `FakeCameraGateway::connection_status` | [r1-1](#r1-1) |
| 234 | `FakeCameraGateway::camera_status` | no finding |
| 235 | `FakeCameraGateway::stream_start` | no finding |
| 236 | `FakeCameraGateway::stream_stop` | no finding |
| 237 | `FakeCameraGateway::feature_int_get` | no finding |
| 239 | `FakeCameraGateway::feature_int_set` | no finding |
| 242 | `FakeCameraGateway::feature_float_get` | no finding |
| 244 | `FakeCameraGateway::feature_float_set` | no finding |
| 247 | `FakeCameraGateway::feature_bool_get` | no finding |
| 249 | `FakeCameraGateway::feature_bool_set` | no finding |
| 252 | `FakeCameraGateway::feature_enum_get` | no finding |
| 254 | `FakeCameraGateway::feature_enum_set` | no finding |
| 259 | `FakeCameraGateway::settings_save` | [r1-1](#r1-1), [r1-3](#r1-3) |
| 263 | `FakeCameraGateway::settings_load` | [r1-3](#r1-3) |
| 267 | `FakeCameraGateway::feature_list_get` | [r1-3](#r1-3) |
| 271 | `FakeCameraGateway::feature_info_list_get` | [r1-3](#r1-3) |
| 277 | `FakeCameraGateway::feature_access_mode_get` | [r1-3](#r1-3) |
| 283 | `FakeCameraGateway::feature_int_info_get` | [r1-3](#r1-3) |
| 289 | `FakeCameraGateway::feature_float_info_get` | [r1-3](#r1-3) |
| 295 | `FakeCameraGateway::feature_string_get` | no finding |
| 301 | `FakeCameraGateway::feature_string_set` | [r1-3](#r1-3) |
| 308 | `FakeCameraGateway::feature_string_info_get` | [r1-3](#r1-3) |
| 314 | `FakeCameraGateway::feature_enum_info_get` | [r1-3](#r1-3) |
| 320 | `FakeCameraGateway::feature_enum_as_int_get` | [r1-3](#r1-3) |
| 327 | `FakeCameraGateway::feature_enum_as_string_get` | [r1-3](#r1-3) |
| 334 | `FakeCameraGateway::feature_command_run` | no finding |
| 340 | `FakeCameraGateway::feature_command_is_done` | no finding |
| 346 | `FakeCameraGateway::feature_raw_get` | no finding |
| 352 | `FakeCameraGateway::feature_raw_set` | no finding |
| 359 | `FakeCameraGateway::feature_raw_info_get` | no finding |
| 370 | `FakeCameraGateway::begin_call` | no finding |
| 375 | `FakeCameraGateway::pop_script` | no finding |
| 377 | `FakeCameraGateway::pop_delay` | no finding |
| 380 | `FakeCameraGateway::write_refusal` | no finding |
| 381 | `FakeCameraGateway::locked_while_streaming` | no finding |
| 382 | `FakeCameraGateway::stream_call` | no finding |
| 387 | `FakeCameraGateway::get_feature` | no finding |
| 393 | `FakeCameraGateway::set_feature` | no finding |
| 400 | `FakeCameraGateway::begin_unmodeled` | [r1-1](#r1-1) |
| 406 | `FakeCameraGateway::unmodeled` | no finding |
| 428 | `Feature maps` | [r1-56](#r1-56) |

### r1-1

Line 33, `GatewayMethod and FakeCameraGateway declarations` (comments). The header labels method groups and repeats results already visible in the factories and declarations.

1. Delete lines 33, 76, 86, 89, 96, 104-105, 112-113, 115-116, 130 and 133.
2. Delete 149-150, 185-186, 190, 200, 205, 213, 216-217, 219, 221, 225, 227, 232, 258, 399 and 424.
3. Keep feature-specific script priority at 188.
4. Replace 67-68 with `// Transitional states refuse start and stop with -15 unless a scripted error hides the refusal.`
5. Replace 79-82 with `// A timeout can apply a change. Camera write locks still take precedence over scripted success.`
6. Replace 171-174 with `// AcquisitionStart exposes a missing FrameStart write. Log calls before their delay.`
7. Replace 193-194 and 196-197 with one line above the two setters.
8. Use `// Both callbacks run after the delay and before the stream reply.`
9. Replace 201-202 with `// After binding, gateway calls must come from the worker.`

These edits retain the selector trap, timeout semantics, log timing, worker rule and lock requirements. All frozen declarations and assertion paths stay intact.

**Comment constraint.** Script priority, camera refusal, log timing and worker binding.

Estimated delta (0 code lines, -42 comment lines).

### r1-2

Line 92, `ScriptedResult::fail, fail_applied, ok and returns` (reduction). Four factories construct a default result, assign fields, then return the local.

1. Replace the bodies at 92-94, 99-102, 108-110 and 119-121 with designated aggregate returns.
2. For fail, use `return {.error = std::move(failure), .apply = false, .value = {}};`.
3. For fail_applied, use the same return with `.apply = true`.
4. For ok, use `return {.error = {}, .apply = true, .value = {}};`.
5. For returns, use `return {.error = {}, .apply = false, .value = std::move(returned)};`.

Each factory sets the same three fields. Explicit empty optionals also avoid missing-field warnings. The public helpers keep their types and names.

**Model.** src/venimapping_camera/src/gateway_support/vimbax_response_conversion.cpp, to_feature_access_mode.

Estimated delta (-9 code lines, 0 comment lines).

### r1-3

Line 189, `FakeCameraGateway::script and inline override declarations` (readability). Fourteen header lines exceed 100 columns. Several continuation lines align under a long function name.

1. Wrap 189, 261, 265, 269, 272, 274, 278, 286, 290, 305, 309, 315, 322 and 329.
2. Break declarations after the opening parenthesis.
3. Break calls before their argument list or between arguments.
4. Use continuation indentation from the reference header.

Only whitespace changes. Each override keeps its qualifiers, parameter order and log arguments.

**Benefit.** The wraps keep each public signature and log argument within 100 columns.

**Model.** src/venimapping_camera/include/venimapping_camera/vimbax_camera_gateway.hpp, VimbaXCameraGateway::feature_info_list_get.

Estimated delta (+14 code lines, 0 comment lines).

### r1-56

Line 428, `FakeCameraGateway feature-map declarations and lookup` (types). Five member declarations repeat the same key and comparator. The implementation already gives this exact map type a name.

1. Move the FeatureMap alias from implementation lines 41-42 to the fakes namespace before FakeCameraGateway.
2. Use `FeatureMap<T>` at lines 428 and 430-433 with the original mapped types.
3. Reuse it in lookup, find_value and store_value.

All five maps retain std::string keys and transparent std::less<>. Lookup, insertion, allocation and lock ownership stay the same. Public fake declarations do not use the alias.

**Model.** src/venimapping_camera/include/venimapping_camera/vimbax_camera_gateway.hpp, VimbaXCameraGateway::call (Client and RequestPtr aliases).

Estimated delta (0 code lines, 0 comment lines).

### r1-57

Line 131, `report_scripted_type` (naming). The helper name suggests that it prints a type. It records a test failure for a mismatched result instead.

1. Rename report_scripted_type to `report_script_type_mismatch` in the declaration, scripted_value call and implementation at fake_camera_gateway.cpp line 78.

Every wrong-type script still emits the same ADD_FAILURE with the same method name. Methods retain their existing fallback and public type checks.

Estimated delta (0 code lines, 0 comment lines).

### r1-58

Line 164, `not_modeled and FakeCameraGateway::get_feature` (reduction). Both helpers copy a scripted string out of a temporary optional just before destroying that optional.

1. At 164 and implementation line 382 use `return *std::move(value);` as in find_value at implementation line 57.
2. Keep the separate copy from the script inside scripted_value.

Only the private returned optional becomes moved-from. Script values, mismatch reports, typed errors and map fallback stay identical.

**Model.** src/venimapping_camera/src/gateway_support/vimbax_response_conversion.cpp, to_optional_address.

Estimated delta (0 code lines, 0 comment lines).

## src/venimapping_camera/test/fakes/fake_camera_gateway.cpp

| Line | Function, case or declaration | Findings |
|---:|---|---|
| 28 | `unknown_feature` | no finding |
| 35 | `access_error` | no finding |
| 46 | `lookup` | [r1-4](#r1-4), [r1-56](#r1-56) |
| 54 | `find_value` | [r1-4](#r1-4), [r1-56](#r1-56) |
| 64 | `store_value` | [r1-4](#r1-4), [r1-56](#r1-56) |
| 78 | `report_scripted_type` | [r1-57](#r1-57) |
| 83 | `fake_driver_error` | no finding |
| 88 | `fake_gateway_timeout` | no finding |
| 94 | `FakeCameraGateway::FakeCameraGateway` | no finding |
| 106 | `FakeCameraGateway::script` | [r1-4](#r1-4) |
| 111 | `FakeCameraGateway::script` | [r1-5](#r1-5) |
| 122 | `FakeCameraGateway::delay` | no finding |
| 127 | `FakeCameraGateway::delay` | no finding |
| 135 | `FakeCameraGateway::on_stream_start` | no finding |
| 141 | `FakeCameraGateway::on_stream_stop` | no finding |
| 149 | `FakeCameraGateway::bind_to_current_thread` | [r1-4](#r1-4) |
| 157 | `FakeCameraGateway::set_stream_state` | [r1-4](#r1-4) |
| 163 | `FakeCameraGateway::stream_state` | no finding |
| 169 | `FakeCameraGateway::set_enum` | no finding |
| 175 | `FakeCameraGateway::set_trigger_mode` | no finding |
| 181 | `FakeCameraGateway::set_float` | no finding |
| 187 | `FakeCameraGateway::set_bool` | no finding |
| 193 | `FakeCameraGateway::float_value` | no finding |
| 199 | `FakeCameraGateway::trigger_mode` | no finding |
| 207 | `FakeCameraGateway::calls` | [r1-4](#r1-4) |
| 213 | `FakeCameraGateway::call_threads` | no finding |
| 219 | `FakeCameraGateway::feature_modules` | no finding |
| 225 | `FakeCameraGateway::note` | no finding |
| 235 | `FakeCameraGateway::wait_for_call` | no finding |
| 241 | `FakeCameraGateway::wait_for_call_count` | no finding |
| 253 | `FakeCameraGateway::begin_call` | [r1-4](#r1-4) |
| 286 | `FakeCameraGateway::pop_script` | no finding |
| 299 | `FakeCameraGateway::pop_delay` | no finding |
| 312 | `FakeCameraGateway::write_refusal` | [r1-4](#r1-4), [r1-6](#r1-6) |
| 327 | `FakeCameraGateway::locked_while_streaming` | no finding |
| 333 | `FakeCameraGateway::stream_call` | [r1-4](#r1-4), [r1-7](#r1-7) |
| 370 | `FakeCameraGateway::get_feature` | [r1-58](#r1-58) |
| 389 | `FakeCameraGateway::set_feature` | [r1-4](#r1-4) |
| 416 | `FakeCameraGateway::begin_unmodeled` | [r1-10](#r1-10) |
| 433 | `FakeCameraGateway::connection_status` | [r1-4](#r1-4), [r1-8](#r1-8), [r1-10](#r1-10) |
| 446 | `FakeCameraGateway::camera_status` | no finding |
| 454 | `FakeCameraGateway::stream_start` | no finding |
| 459 | `FakeCameraGateway::stream_stop` | no finding |
| 464 | `FakeCameraGateway::feature_int_get` | no finding |
| 473 | `FakeCameraGateway::feature_int_set` | no finding |
| 483 | `FakeCameraGateway::feature_float_get` | no finding |
| 492 | `FakeCameraGateway::feature_float_set` | no finding |
| 502 | `FakeCameraGateway::feature_bool_get` | no finding |
| 511 | `FakeCameraGateway::feature_bool_set` | no finding |
| 521 | `FakeCameraGateway::feature_enum_get` | [r1-4](#r1-4), [r1-9](#r1-9) |
| 539 | `FakeCameraGateway::feature_enum_set` | [r1-9](#r1-9) |

### r1-4

Line 44, `lookup, find_value and FakeCameraGateway implementation` (comments). Section dividers and descriptions of map access obscure the few comments that explain camera behavior.

1. Delete lines 44, 52, 62, 104, 147, 155, 205, 251, 317, 356, 361-362, 431 and 530.
2. At 400-401 use `// A timeout hides the camera refusal, which still prevents the write.`
3. Keep 279 on lock scope.

The code still enforces both refusal rules. The header explains the selector trap and transitional states. Log publication still precedes any delay.

**Comment constraint.** A scripted timeout can hide a refused write. Delay runs outside the gateway mutex.

Estimated delta (0 code lines, -15 comment lines).

### r1-5

Line 117, `FakeCameraGateway::script` (reduction). The loop implements an ordered move of the full results range to the queue.

1. Replace lines 117-119 with `std::ranges::move(results, std::back_inserter(queued));`.
2. Keep the existing key, mutex and append semantics.

Each call appends every result under the same lock. Older scripts still run first. Feature-specific priority stays in pop_script.

Estimated delta (-2 code lines, 0 comment lines).

### r1-6

Line 318, `FakeCameraGateway::write_refusal` (reduction). The inner lookup treats the rate-enable key as optional. The constructor inserts it and no method erases it.

1. The constructor installs kFrameRateEnable at line 100.
2. Replace 318-323 with `if (name == kFrameRate && !bools_.find(kFrameRateEnable)->second)` and the existing refusal return.
3. Keep the string_view key for heterogeneous lookup.

Width, Height, PixelFormat and TriggerMode still use the active-stream lock. Disabled rate writes still fail before storage under mutex_.

Estimated delta (-3 code lines, 0 comment lines).

### r1-7

Line 350, `FakeCameraGateway::stream_call` (logic). Two branches assign the same stream target. The error branch repeats the apply rule.

1. Move the assignment before line 350.
2. Use `if (!transitional && (!scripted || scripted->apply))` under the existing final lock.
3. Delete 351-353 and 363-365.
4. Keep the scripted error return before the transitional -15 return.

Callbacks still run after delay, outside the lock. Transitional states never change. An applied timeout updates an eligible state and still returns its error.

Estimated delta (-3 code lines, 0 comment lines).

### r1-8

Line 440, `FakeCameraGateway::connection_status` (reduction). A branch unwraps an optional boolean solely to supply a true fallback.

1. Replace lines 440-443 with `return scripted_value<bool>(scripted, "connection_status").value_or(true);`.
2. Leave the scripted error branch first.

Scripted false stays false. A type mismatch still records ADD_FAILURE before using the fallback. This preserves Step 7 disconnect and reconnect inputs.

Estimated delta (-3 code lines, 0 comment lines).

### r1-9

Line 531, `FakeCameraGateway::feature_enum_get and feature_enum_set` (reduction). The getter checks whether the selector key exists. The setter uses an inserting lookup for the same permanent key.

1. Replace 531-535 with `return find_value(trigger_modes_, enums_.find(kTriggerSelector)->second);`.
2. Use `enums_.find(kTriggerSelector)->second` as the key at 548.
3. Keep the outer inserting subscript for writes.

The constructor installs the selector and no operation erases it. Reads still diagnose an unknown mode. Writes still create a mode for a newly selected value.

Estimated delta (-4 code lines, 0 comment lines).

### r1-10

Line 419, `FakeCameraGateway::begin_unmodeled and connection_status` (readability). Two lines exceed the manual column limit in the gateway implementation.

1. At 416-420 break the signature after `begin_unmodeled(`.
2. Indent all five parameters one continuation level.
3. At 435-436 pass `{}` for the empty feature string.

The parameter types, empty key, log entry and module argument stay identical. The layout fits the existing 553-line file budget.

**Benefit.** The long private signature fits 100 columns with less alignment whitespace.

Estimated delta (+1 code lines, 0 comment lines).

## src/venimapping_camera/test/fakes/fake_frame_source.hpp

| Line | Function, case or declaration | Findings |
|---:|---|---|
| 20 | `SubscriptionHooks` | [r1-11](#r1-11) |
| 26 | `FakeFrameSource::FakeFrameSource` | [r1-11](#r1-11) |
| 27 | `FakeFrameSource::~FakeFrameSource` | no finding |
| 29 | `FakeFrameSource::FakeFrameSource (copy, deleted)` | no finding |
| 30 | `FakeFrameSource::FakeFrameSource (move, deleted)` | no finding |
| 31 | `FakeFrameSource::operator= (copy, deleted)` | no finding |
| 32 | `FakeFrameSource::operator= (move, deleted)` | no finding |
| 36 | `FakeFrameSource::inject` | [r1-11](#r1-11) |
| 39 | `FakeFrameSource::set_matched_publishers` | no finding |
| 40 | `FakeFrameSource::subscriptions_opened` | no finding |
| 42 | `FakeFrameSource::subscription_stats` | no finding |
| 46 | `FakeFrameSource::wait_for_take_calls` | [r1-11](#r1-11) |
| 49 | `FakeFrameSource::taken_seqs` | no finding |
| 51 | `FakeFrameSource::arm_take_hold` | no finding |
| 52 | `FakeFrameSource::wait_until_take_held` | no finding |
| 53 | `FakeFrameSource::release_take_hold` | no finding |
| 56 | `FakeFrameSource::on_open_admission` | no finding |
| 60 | `FakeFrameSource::set_event_sink` | [r1-11](#r1-11) |
| 63 | `FakeFrameSource::subscribe` | [r1-11](#r1-11) |
| 65 | `FakeFrameSource::matched_publishers` | no finding |
| 66 | `FakeFrameSource::open_admission` | no finding |
| 67 | `FakeFrameSource::close_admission` | no finding |
| 68 | `FakeFrameSource::stats` | no finding |
| 71 | `FakeFrameSource::emit` | no finding |

### r1-11

Line 18, `SubscriptionHooks and FakeFrameSource declarations` (comments). The header repeats delegation and describes the event log twice across the fake and the rig.

1. Replace 18-19 with `// Decorators share the hook records and can outlive the source.`
2. Delete 22, 58-59 and 62.
3. Replace 34-35 with `// Advance the default stamp by 1 ms to clear the last admission boundary.`
4. Replace 44-45 with `// Pulls count on entry, before a hold.`

The clock lifetime, pre-armed subscription and callback timing stay documented. All public methods and their synchronization stay intact.

**Comment constraint.** Clock and record lifetimes, default-stamp boundary and callback timing.

Estimated delta (0 code lines, -7 comment lines).

## src/venimapping_camera/test/fakes/fake_frame_source.cpp

| Line | Function, case or declaration | Findings |
|---:|---|---|
| 16 | `SubscriptionHooks::Record` | [r1-12](#r1-12) |
| 26 | `SubscriptionHooks synchronization` | [r1-16](#r1-16) |
| 42 | `HookedSubscription::HookedSubscription` | [r1-15](#r1-15) |
| 50 | `HookedSubscription::~HookedSubscription` | no finding |
| 52 | `HookedSubscription::HookedSubscription (copy, deleted)` | no finding |
| 53 | `HookedSubscription::HookedSubscription (move, deleted)` | no finding |
| 54 | `HookedSubscription::operator= (copy, deleted)` | no finding |
| 55 | `HookedSubscription::operator= (move, deleted)` | no finding |
| 57 | `HookedSubscription::take` | [r1-17](#r1-17) |
| 65 | `HookedSubscription::try_take` | [r1-17](#r1-17) |
| 73 | `HookedSubscription::close` | no finding |
| 75 | `HookedSubscription::stats` | no finding |
| 78 | `HookedSubscription::before_pull` | [r1-12](#r1-12), [r1-15](#r1-15) |
| 98 | `HookedSubscription::after_pull` | [r1-17](#r1-17) |
| 115 | `FakeFrameSource::FakeFrameSource` | no finding |
| 120 | `FakeFrameSource::~FakeFrameSource` | no finding |
| 122 | `FakeFrameSource::inject` | no finding |
| 143 | `FakeFrameSource::set_matched_publishers` | no finding |
| 148 | `FakeFrameSource::subscriptions_opened` | [r1-16](#r1-16) |
| 154 | `FakeFrameSource::subscription_stats` | [r1-16](#r1-16), [r1-59](#r1-59) |
| 170 | `FakeFrameSource::wait_for_take_calls` | [r1-14](#r1-14), [r1-16](#r1-16) |
| 181 | `FakeFrameSource::taken_seqs` | [r1-16](#r1-16) |
| 191 | `FakeFrameSource::arm_take_hold` | [r1-12](#r1-12) |
| 200 | `FakeFrameSource::wait_until_take_held` | [r1-16](#r1-16) |
| 209 | `FakeFrameSource::release_take_hold` | [r1-12](#r1-12) |
| 218 | `FakeFrameSource::on_open_admission` | no finding |
| 224 | `FakeFrameSource::set_event_sink` | no finding |
| 230 | `FakeFrameSource::subscribe` | [r1-13](#r1-13), [r1-14](#r1-14) |
| 250 | `FakeFrameSource::matched_publishers` | no finding |
| 256 | `FakeFrameSource::open_admission` | no finding |
| 271 | `FakeFrameSource::close_admission` | [r1-15](#r1-15) |
| 283 | `FakeFrameSource::stats` | no finding |
| 288 | `FakeFrameSource::emit` | no finding |

### r1-12

Line 87, `HookedSubscription::before_pull and FakeFrameSource take holds` (defect). One released flag represents successive holds. Re-arming clears the release observed by the previous caller.

**Failing scenario.** A pull waits. The test releases it and immediately arms the next pull before the waiter reacquires the mutex. The first pull times out.

1. Replace Record::released with zero-initialized unsigned 64-bit counters `generation` and `released_through`.
2. Increment generation on arm.
3. On release, publish the current generation under the lock.
4. Capture the held generation by value before waiting.
5. Test `record.released_through >= generation` under the same lock.
6. Retain the held indication, entry count, notification, wait limit and ADD_FAILURE.

A release still satisfies an already armed hold before or during take. Each later arm has a distinct number. The public hooks and real fan-out paths stay intact.

**Benefit.** A release remains visible to its original waiter across an immediate re-arm.

Estimated delta (+3 code lines, 0 comment lines).

### r1-13

Line 242, `FakeFrameSource::subscribe` (defect). The fake increments opened before map insertion and retains an open inner subscription before decorator allocation succeeds.

**Failing scenario.** A record allocation failure advances opened. A later decorator allocation failure leaves an open queue in the record without any caller to close it.

1. Under hooks_->mutex, read `index = hooks_->opened`.
2. First construct the decorator with a copy of inner.
3. Then assign `hooks_->records[index].inner = std::move(inner)` and increment opened.
4. Return the decorator as the base unique pointer.
5. Keep pre-armed record fields.
6. Preserve RAII cleanup on allocation failure.
7. Publish the record before the notification in r1-14.

Only successful subscriptions consume indices. An exception destroys the local subscription or decorator and closes its fan-out queue. Existing successful calls keep their order and stats.

Estimated delta (-2 code lines, 0 comment lines).

### r1-14

Line 175, `FakeFrameSource::wait_for_take_calls` (defect). A zero-call waiter can succeed for a pre-armed, unopened record. A successful subscribe also leaves an existing waiter asleep.

**Failing scenario.** Arm index 1 before opening it. A zero-count wait reports success immediately. Without pre-arming, a waiting observer can sleep until its deadline after subscribe succeeds.

1. Require an opened subscription in the predicate with `found != hooks_->records.end() && found->second.inner && found->second.calls >= n`.
2. Notify hooks_->changed after committing a successful subscription in subscribe.
3. Place the notification after the commit from r1-13.

Positive counts still come from before_pull. Zero becomes observable when the subscription opens. The same mutex protects the count and the subscription record.

**Benefit.** A waiter observes subscription creation without waiting for a pull or its timeout.

Estimated delta (+2 code lines, 0 comment lines).

### r1-15

Line 39, `HookedSubscription and FakeFrameSource::close_admission` (comments). The class heading repeats the pull operations. The hold and exception comments narrate visible branches.

1. Delete lines 39 and 90.
2. Replace 274-275 with `// Logging must not throw through the noexcept source port.`
3. Keep lines 17, 28 and 49 on record lifetime.

The explicit close, stable record address, bounded failure path and catch-all handler stay in place.

**Comment constraint.** Record stability, explicit subscription close and the noexcept source port.

Estimated delta (0 code lines, -3 comment lines).

### r1-16

Line 26, `SubscriptionHooks::mutex and changed` (best-practice). Const frame-source methods already access a mutable pointee through shared_ptr. The two mutable qualifiers have no effect.

1. Remove `mutable` from mutex and changed at lines 26-27.
2. Leave both members in SubscriptionHooks.

Constness applies to the shared_ptr member. The pointee stays writable. Every wait and critical section uses the same mutex.

Estimated delta (0 code lines, 0 comment lines).

### r1-17

Line 59, `HookedSubscription::take and try_take` (duplication). Both pull methods repeat the result recording and return around their distinct inner operation.

1. Change `after_pull(const FrameResult&)` to `FrameResult record_pull(FrameResult result)`.
2. If result holds a frame, append its sequence under the current lock.
3. Return result for every path.
4. Keep before_pull() first.
5. Return `record_pull(inner_->take(timeout))` or `record_pull(inner_->try_take())` respectively.

Both calls still count and wait before forwarding. A successful frame alone contributes its sequence. Empty optionals and errors return to the caller unchanged.

Estimated delta (-5 code lines, 0 comment lines).

### r1-59

Line 164, `FakeFrameSource::subscription_stats` (reduction). Three lines dispatch the empty subscription snapshot to a default stats value.

1. Replace 164-167 with `return inner ? inner->stats() : FrameSubscriptionStats{};`.
2. Keep the inner shared_ptr copy and the existing lock scope.

A missing or pre-armed record still yields zero stats. An opened record remains alive while stats runs outside the hook mutex.

Estimated delta (-3 code lines, 0 comment lines).

## src/venimapping_camera/test/controller_test_support.hpp

| Line | Function, case or declaration | Findings |
|---:|---|---|
| 35 | `Timing and frame constants` | [r1-18](#r1-18) |
| 43 | `phase1_options` | no finding |
| 47 | `bound_init` | [r1-18](#r1-18) |
| 50 | `describe` | no finding |
| 63 | `is_code (Expected)` | no finding |
| 69 | `is_code (optional)` | no finding |
| 75 | `is_driver` | no finding |
| 81 | `is_error` | [r1-19](#r1-19) |
| 86 | `gateway_only` | [r1-18](#r1-18), [r1-21](#r1-21) |
| 88 | `find_entry` | no finding |
| 92 | `count_entry` | no finding |
| 95 | `entries_between` | no finding |
| 100 | `readback_calls` | no finding |
| 102 | `joined` | no finding |
| 106 | `expect_about` | no finding |
| 110 | `wait_for` | [r1-18](#r1-18) |
| 126 | `Gate::open` | no finding |
| 127 | `Gate::wait_for` | no finding |
| 129 | `Gate::pass` | [r1-18](#r1-18) |
| 141 | `LimitedThread::LimitedThread` | [r1-18](#r1-18), [r1-60](#r1-60) |
| 143 | `LimitedThread::LimitedThread (copy, deleted)` | no finding |
| 144 | `LimitedThread::LimitedThread (move, deleted)` | no finding |
| 145 | `LimitedThread::operator= (copy, deleted)` | no finding |
| 146 | `LimitedThread::operator= (move, deleted)` | no finding |
| 149 | `LimitedThread::~LimitedThread` | [r1-18](#r1-18), [r1-60](#r1-60) |
| 151 | `LimitedThread::join_within` | [r1-60](#r1-60) |
| 166 | `WorkerExitMark::arm` | [r1-18](#r1-18) |
| 174 | `Rig::Rig` | [r1-18](#r1-18) |
| 176 | `Rig::Rig (copy, deleted)` | no finding |
| 177 | `Rig::Rig (move, deleted)` | no finding |
| 178 | `Rig::operator= (copy, deleted)` | no finding |
| 179 | `Rig::operator= (move, deleted)` | no finding |
| 180 | `Rig::~Rig` | no finding |
| 183 | `Rig::start` | [r1-18](#r1-18) |
| 184 | `Rig::open` | no finding |
| 185 | `Rig::status` | no finding |
| 186 | `Rig::gateway_calls` | no finding |

### r1-18

Line 36, `Test support declarations and lifetime comments` (comments). Section labels and helper descriptions repeat their declarations. The worker exit rule spans four lines.

1. Delete 36, 41, 83, 85, 104, 108, 122, 128, 169 and 182.
2. Replace 45-46 with `// WorkerInit binds the fake to the controller worker.`
3. Replace 137-138 with `// join_within aborts if the controller call misses its limit.`
4. Replace 147-148 with `// Bound the join even when a fatal assertion returns early.`
5. Replace 159-162 with `// The delayed thread_local store finishes before a worker join returns.`
6. Replace 171-172 with `// Destroy the controller before its source, gateway and clock.`
7. Keep 154 on member initialization order.

The declarations still name every helper. The surviving notes explain what must outlive the worker and why every destructor join has a limit.

**Comment constraint.** Worker binding, bounded destructor joins and member destruction order.

Estimated delta (0 code lines, -17 comment lines).

### r1-19

Line 81, `is_error` (readability). The optional-error declaration extends two columns past the limit.

1. Wrap the declaration after the second comma.
2. Put `std::int32_t code` on its own continuation line.

The optional reference, error domain and signed code stay identical to the definition.

**Benefit.** The declaration fits the manual column limit without changing its parameter names.

Estimated delta (+1 code lines, 0 comment lines).

## src/venimapping_camera/test/controller_test_support.cpp

| Line | Function, case or declaration | Findings |
|---:|---|---|
| 15 | `is_source_event` | [r1-21](#r1-21) |
| 22 | `ExitGuard::ExitGuard` | [r1-20](#r1-20) |
| 23 | `ExitGuard::ExitGuard (copy, deleted)` | no finding |
| 24 | `ExitGuard::ExitGuard (move, deleted)` | no finding |
| 25 | `ExitGuard::operator= (copy, deleted)` | no finding |
| 26 | `ExitGuard::operator= (move, deleted)` | no finding |
| 28 | `ExitGuard::~ExitGuard` | no finding |
| 45 | `phase1_options` | [r1-20](#r1-20), [r1-24](#r1-24) |
| 59 | `bound_init` | no finding |
| 67 | `is_error` | no finding |
| 74 | `gateway_only` | [r1-20](#r1-20), [r1-21](#r1-21) |
| 85 | `find_entry` | no finding |
| 97 | `count_entry` | [r1-22](#r1-22) |
| 108 | `entries_between` | no finding |
| 119 | `readback_calls` | no finding |
| 133 | `joined` | [r1-23](#r1-23) |
| 146 | `expect_about` | [r1-20](#r1-20) |
| 157 | `Gate::open` | [r1-20](#r1-20) |
| 166 | `Gate::wait_for` | no finding |
| 172 | `Gate::pass` | no finding |
| 179 | `LimitedThread::LimitedThread` | [r1-60](#r1-60) |
| 187 | `LimitedThread::~LimitedThread` | [r1-20](#r1-20), [r1-60](#r1-60) |
| 197 | `LimitedThread::join_within` | [r1-60](#r1-60) |
| 208 | `WorkerExitMark::arm` | no finding |
| 217 | `Rig::Rig` | [r1-20](#r1-20), [r1-25](#r1-25) |
| 229 | `Rig::start` | no finding |
| 242 | `Rig::open` | no finding |
| 247 | `Rig::status` | no finding |
| 252 | `Rig::gateway_calls` | [r1-21](#r1-21) |

### r1-20

Line 20, `ExitGuard and shared helper definitions` (comments). Five dividers and the ExitGuard label add no information about the worker or its exit delay.

1. Remove 20, 43, 72, 144, 155 and 215.
2. Replace 189-190 with `// Allow the 5 s feed deadline and the 2 s gate wait during unwinding.`

The ten-second fallback, joinable check, failure report and abort stay in LimitedThread.

**Comment constraint.** The fallback join exceeds the feed deadline and normal gate limit.

Estimated delta (0 code lines, -7 comment lines).

### r1-21

Line 74, `gateway_only and Rig::gateway_calls` (reduction). The filter copies the gateway snapshot a second time. Only Rig::gateway_calls uses gateway_only and its source predicate.

1. Delete 15-18 and 74-83.
2. Remove the gateway_only declaration at support header line 86.
3. In Rig::gateway_calls, take `auto calls = gateway.calls()`.
4. Use `std::erase_if(calls, [](const auto& entry) { return entry.starts_with("source "); });`.
5. Return calls.

The gateway still copies its log under lock. Filtering that private snapshot preserves order, duplicates and every non-source entry, including test markers.

**Model.** src/venimapping_camera/src/gateway_support/gateway_errors.cpp, driver_error.

**Checklist conflict.** Checklist 3.2 would also remove the forwarding Rig::gateway_calls. The reference retains named domain operations such as driver_error. Keep gateway_calls as the test operation that filters a snapshot.

Estimated delta (-12 code lines, 0 comment lines).

### r1-22

Line 99, `count_entry` (reduction). Counting matching log entries needs a counter, a loop and a conditional.

1. Replace lines 99-105 with `return static_cast<std::size_t>(std::ranges::count(log, entry));`.
2. Keep the size_t return type.

Each exact string match contributes one. A count fits in size_t because it cannot exceed log.size(). All call-count comparisons keep their operands.

**Model.** src/venimapping_camera/test/fakes/fake_camera_gateway.cpp, FakeCameraGateway::wait_for_call_count.

Estimated delta (-6 code lines, 0 comment lines).

### r1-23

Line 137, `joined` (reduction). The inner loop moves all entries of each expected log segment into one vector.

1. Replace 137-139 with `std::ranges::move(part, std::back_inserter(all));`.
2. Keep the outer iteration over all parts.

Expected logs retain the order and multiplicity of every read, write, stop and start. The second readback still contains all eight entries.

Estimated delta (-2 code lines, 0 comment lines).

### r1-24

Line 47, `phase1_options` (readability). Eight assignments repeat options.profile and separate construction of the profile from its values.

1. Replace 47-56 with a direct `ControllerOptions{.profile = {...}}` return.
2. Designate all eight AcquisitionProfile fields in their current order.
3. Copy each literal from lines 48-55.

The independent test profile retains every original value, including its one allowed format and default linger. The fake still has separate initial values.

**Model.** src/venimapping_camera/src/gateway_support/vimbax_response_conversion.cpp, to_camera_status.

Estimated delta (0 code lines, 0 comment lines).

### r1-25

Line 225, `Rig::Rig` (defect). A failed create records a nonfatal failure and finishes construction with a null controller. Several callers dereference it immediately.

**Failing scenario.** If create rejects the phase 1 options, DuplicateAndEmptyStart immediately calls rig.controller->start through a null pointer.

1. Keep the ADD_FAILURE diagnostic on the create error.
2. Throw `std::runtime_error(created.error().text())` immediately after that report.
3. Ensure only the success branch finishes construction.

GoogleTest records the setup failure. Constructor unwinding destroys the fakes in member order. Successful rigs keep their controller, callbacks and worker binding.

**Benefit.** A failed setup cannot turn a controller diagnostic into a null-pointer crash.

Estimated delta (+1 code lines, 0 comment lines).

### r1-60

Line 182, `LimitedThread::LimitedThread and LimitedThread::join_within` (defect). done_.open() signals that the body returned. The following join can still block indefinitely while a thread-local destructor runs.

**Failing scenario.** A LimitedThread body returns before its thread-local destructor finishes. done_ opens and join_within(100 ms) blocks past the limit inside the ordinary join.

1. Replace Gate done_ with `std::promise<void> done_` and `std::future<void> finished_{done_.get_future()}` before thread_.
2. Use `done_.set_value_at_thread_exit()` at 182.
3. In join_within, wait for finished_.wait_for(limit) to return std::future_status::ready.
4. Keep ADD_FAILURE, flush, abort, thread_.join() and the destructor's ten-second fallback.

The readiness signal now follows thread-local destruction. The same timeouts, messages and joins still apply to successful calls and abandoned callers. WorkerExitMark keeps its independent worker-exit check.

**Benefit.** The timeout covers teardown after the body returns, including thread-local destruction.

Estimated delta (+1 code lines, 0 comment lines).

## src/venimapping_camera/test/controller_start_sequence_test.cpp

| Line | Function, case or declaration | Findings |
|---:|---|---|
| 19 | `Controller.ColdFeedOrder` | no finding |
| 46 | `Controller.SelectorBeforeMode` | [r1-26](#r1-26) |
| 66 | `Controller.RemoteDeviceModule` | no finding |
| 81 | `Controller.KeepsFramesBeforeReply` | no finding |
| 105 | `Controller.MatchTimeout` | no finding |
| 122 | `Controller.FormatRefusal` | [r1-29](#r1-29) |
| 139 | `Controller.FormatCorrectionBits` | [r1-27](#r1-27) |
| 164 | `Controller.WriteNeedsConfirmedStop` | [r1-26](#r1-26), [r1-28](#r1-28) |
| 186 | `Controller.CorrectiveWriteOrder` | no finding |
| 203 | `Controller.WriteErrorReadbackDecides` | [r1-26](#r1-26) |
| 230 | `Controller.ProfileMismatch` | [r1-29](#r1-29) |
| 243 | `Controller.FloatTolerance` | no finding |

### r1-26

Line 48, `Controller.SelectorBeforeMode and start-sequence cases` (comments). Several comments describe the log or predicate immediately below them.

1. Delete 48, 166, 178 and 214.
2. Keep 73 for the count of 17 modules, 83 for pre-reply delivery and 245 for the measured rate.

The two selector reads, exception for the selector write, full second readback and timeout diagnostic keep all their assertions.

**Comment constraint.** The measured rate, pre-reply frames and expected number of feature calls.

Estimated delta (0 code lines, -4 comment lines).

### r1-27

Line 142, `Controller.FormatCorrectionBits` (reduction). The fresh fake already starts in kStopped. Setting it again creates no log entry.

1. Delete line 142.
2. Keep the Mono12 setup and every subsequent assertion.

Each fixture owns a fresh Rig. FakeCameraGateway initializes stream_state_ to kStopped. The second readback, admission width and first-frame bit depth still decide the result.

Estimated delta (-1 code lines, 0 comment lines).

### r1-28

Line 181, `Controller.WriteNeedsConfirmedStop` (readability). The overlong substring expression hides the single allowed selector write.

1. Use `calls[i].contains("_set ") && calls[i] != "enum_set TriggerSelector FrameStart"` for corrective at 180-181.
2. Keep EXPECT_FALSE inside the loop.

Every entry before the same stop index still fails the check if it contains `_set ` and differs from the allowed selector write.

Estimated delta (0 code lines, 0 comment lines).

### r1-29

Line 133, `Controller.FormatRefusal and substring checks` (readability). Six positive substring checks compare find() with npos. A seventh uses npos to exclude the word feed.

1. Use `EXPECT_TRUE(text.contains(part))` for positive matches at 133 and 239.
2. Apply it at stress lines 607-608, 631 and 634.
3. Use `EXPECT_FALSE(get_image.text().contains("feed"))` at stress line 609.
4. Keep each exact haystack, needle, loop and streamed diagnostic.

String containment has the same case-sensitive substring semantics. Both error descriptions, restart instruction, unknown-error fallback and forbidden feed text keep distinct checks.

Estimated delta (0 code lines, 0 comment lines).

## src/venimapping_camera/test/controller_leases_deadlines_test.cpp

| Line | Function, case or declaration | Findings |
|---:|---|---|
| 16 | `Controller.Busy` | no finding |
| 32 | `Controller.FeedOpenDeadline` | [r1-30](#r1-30), [r1-31](#r1-31), [r1-32](#r1-32) |
| 86 | `Controller.ExpiredDuringReadback` | [r1-30](#r1-30) |
| 113 | `Controller.ExpiredBeforeStart` | [r1-30](#r1-30) |

### r1-30

Line 34, `Controller.FeedOpenDeadline and expiry cases` (comments). The expiry comments repeat durations, outcomes and exact log entries that the cases already assert.

1. Replace 34-35 with `// Section 8 sets the public default. The shorter runtime deadline keeps this case fast.`
2. Replace 39-40 with `// The callback marks completion of the fake delay.`
3. Delete 58, 107 and 125.
4. Shorten 99-100 and 132-133 to `// The next feed orders its log after the expired request.` at each site.

The 5000 ms static_assert, 300 ms deadline, 500 ms delay, worker-thread comparisons and ordered cleanup checks all stay in their cases.

**Comment constraint.** The default deadline, the callback order and the serial worker.

Estimated delta (0 code lines, -7 comment lines).

### r1-31

Line 43, `Controller.FeedOpenDeadline` (readability). The delay marker callback and its capture list extend past column 100.

1. Break line 43 after the lambda opening brace.
2. Put the note call and closing delimiters on separate lines.

The callback still records the exact marker after the delay and before the gateway returns.

**Benefit.** The complete marker text and both captures remain readable within the column limit.

Estimated delta (+2 code lines, 0 comment lines).

### r1-32

Line 44, `Controller.FeedOpenDeadline and Controller.Shutdown` (duplication). Two cases use identical WorkerInit bodies to capture the worker ID before checking the cleanup threads.

1. Add `Expected<void> start_recording_thread(AcquisitionController& controller, std::thread::id& worker)` in controller_test_support.
2. Return controller.start with the existing ID assignment and success return.
3. Replace 45-48 and lifecycle lines 377-380 with calls.
4. Keep both caller-side ASSERT_TRUE checks and describe messages.

Each ID still comes from the worker during its init. Each case still checks its own start result before opening a feed. bound_init continues to bind the fake.

**Benefit.** Both cleanup cases obtain their comparison thread from the same initialization code.

Estimated delta (+2 code lines, 0 comment lines).

## src/venimapping_camera/test/controller_recovery_test.cpp

| Line | Function, case or declaration | Findings |
|---:|---|---|
| 18 | `expect_start_fail_reconciled` | [r1-33](#r1-33), [r1-34](#r1-34) |
| 64 | `Controller.StartFailReconciled` | [r1-33](#r1-33), [r1-34](#r1-34) |
| 69 | `Controller.FirstErrorMinus15` | [r1-33](#r1-33), [r1-34](#r1-34) |
| 74 | `Controller.WedgeOnStartTimeout` | no finding |
| 102 | `Controller.WedgeOnStopFailure` | no finding |

### r1-33

Line 16, `expect_start_fail_reconciled` (comments). The helper introduction repeats the name and the driver-error assertions. Two later comments explain the same ordering as the gates.

1. Delete 16-17.
2. Replace 20-21 with `// Hold reconciliation until the caller has had time to return incorrectly.`
3. Replace 51-52 with `// The next subscribe bounds the failed request's cleanup log.`

Both driver-error cases still test the closed gate, caller result, one stop at return and exact close-then-stop interval.

**Comment constraint.** The gate proves reconciliation completes before the failed request returns.

Estimated delta (0 code lines, -4 comment lines).

### r1-34

Line 22, `expect_start_fail_reconciled and Controller.Shutdown` (duplication). Both cases install the same owned stream-stop gate and duplicate its bounded failure check.

1. Add `std::shared_ptr<Gate> hold_stream_stop(FakeCameraGateway& gateway)` in controller_test_support.
2. Move lines 22-27 into it and return stop_gate.
3. Replace that block and lifecycle lines 391-396 with calls.
4. Keep the ADD_FAILURE inside the callback.
5. Keep each gate opening at its original call site.

Each call creates a fresh gate. The callback owns it past early returns. Both cases still require the original open order, kWaitLimit and bounded joins.

**Benefit.** One callback implements the shared gate lifetime and timeout failure in both cases.

Estimated delta (-2 code lines, 0 comment lines).

## src/venimapping_camera/test/controller_lifecycle_test.cpp

| Line | Function, case or declaration | Findings |
|---:|---|---|
| 32 | `kLifecycleRuns and kDestroyRuns` | [r1-35](#r1-35) |
| 35 | `Controller.QueuedBeforeStart` | [r1-36](#r1-36) |
| 57 | `Controller.InitFailure` | [r1-35](#r1-35), [r1-36](#r1-36), [r1-40](#r1-40) |
| 77 | `Controller.ShutdownFromInit` | no finding |
| 97 | `Controller.ShutdownBeforeStart` | [r1-36](#r1-36) |
| 106 | `ShutdownBeforeStart / wait_in` | no finding |
| 140 | `run_start_shutdown_overlap` | [r1-35](#r1-35), [r1-37](#r1-37), [r1-39](#r1-39), [r1-40](#r1-40) |
| 188 | `Controller.StartShutdownOverlap` | no finding |
| 196 | `run_init_failure_with_shutdown` | [r1-35](#r1-35), [r1-37](#r1-37), [r1-39](#r1-39), [r1-40](#r1-40) |
| 254 | `Controller.InitFailureWithShutdown` | no finding |
| 262 | `run_shutdown_from_init_with_waiter` | [r1-35](#r1-35), [r1-37](#r1-37) |
| 301 | `Controller.ShutdownFromInitWithWaiter` | no finding |
| 309 | `run_shutdown_joined_before_start_reads` | [r1-35](#r1-35), [r1-39](#r1-39) |
| 366 | `Controller.ShutdownJoinedBeforeStartReads` | no finding |
| 374 | `Controller.Shutdown` | [r1-32](#r1-32), [r1-34](#r1-34), [r1-35](#r1-35) |
| 414 | `Controller.DestroyWithPendingRequest` | [r1-35](#r1-35), [r1-38](#r1-38), [r1-40](#r1-40) |
| 419 | `DestroyWithPendingRequest / start gate callback` | [r1-35](#r1-35), [r1-38](#r1-38) |
| 452 | `Controller.FeedOutlivesController` | no finding |
| 466 | `run_feed_destroy_during_shutdown` | [r1-35](#r1-35), [r1-39](#r1-39) |
| 495 | `Controller.FeedDestroyDuringShutdown` | [r1-39](#r1-39) |
| 503 | `Controller.FeedMoveAssignIntoLive` | no finding |

### r1-35

Line 30, `Lifecycle overlap helpers and ownership cases` (comments). Several paragraphs repeat operations while the important constraints concern join ownership, exit flags and the destructor gate.

1. At 30-31 use `// Section 11 uses 20 sanitizer runs for rare join orders and three plain runs for speed.`
2. Delete 61, 223, 282, 416-417, 427 and 474.
3. Replace 165-166 with `// Hold init until shutdown publishes kStopping.`
4. Replace 229-230 with `// Observing kShutDown here means B owns the join.`
5. Replace 389-390 with `// Keep the stop blocked until the consumer returns.`
6. Replace 420-421 with `// The gate must outlast the status poll.`
7. Replace 432-433 with `// The stream_start entry places this caller inside feed_open.`
8. Replace 442-443 with `// The worker gate keeps the destructor in its join during the status poll.`
9. Keep the exited-before-Rig notes at 142, 198, 264 and 311.

The four lifetime declarations, both lifecycle repeat counts, the stream-start precondition and the doubled wait limit remain explicit.

**Comment constraint.** Exit flags outlive Rig. The stream-start hold outlasts the status poll.

Estimated delta (0 code lines, -14 comment lines).

### r1-36

Line 44, `Controller.QueuedBeforeStart, InitFailure and ShutdownBeforeStart` (duplication). Three overlong assertions repeat the same bounded poll for a queue size of one or two.

1. Add `bool wait_for_queued_requests(const AcquisitionController& controller, std::size_t count)` in the anonymous namespace.
2. Return wait_for with `ControllerTestAccess::queued_requests(controller) == count`.
3. Replace 44, 62 and 114 with ASSERT_TRUE calls using 1U, 1U and 2U.

Each check still requires exact queue membership before the next action. All caller flags, feed results, timestamps and limits stay at their original sites.

**Benefit.** One named predicate makes the three queue-entry preconditions explicit within 100 columns.

Estimated delta (+1 code lines, 0 comment lines).

### r1-37

Line 147, `run_start_shutdown_overlap and exit snapshots` (reduction). Eight return-time snapshots use atomic loads and stores although each snapshot has one writer and a joined reader.

1. Use `bool` for exited_at_start, exited_at_b and exited_at_c at 147-149.
2. Do the same for the three snapshots at 203-205 and two at 269-270.
3. Assign `snapshot = exited.load()` immediately after each controller call.
4. Read the plain snapshot only after its writer's join.

Thread completion synchronizes each snapshot with its own reader. The live exited flag remains atomic before Rig in all four helpers. Every assertion still reads the return-time observation.

Estimated delta (0 code lines, 0 comment lines).

### r1-38

Line 422, `Controller.DestroyWithPendingRequest start callback` (defect). A finite gate timeout reports failure and releases the worker while the observer can still hold its raw controller pointer.

**Failing scenario.** Suspend the observer after starting the destroyer for longer than both waits. The callback times out. The destructor frees the controller before the observer resumes its status read.

1. Keep ADD_FAILURE and `kWaitLimit * 2` at 422-424.
2. Abort immediately after the timeout report inside the callback.
3. Keep the successful open, status poll, stream-start precondition and both bounded joins.

Only a failed lifetime precondition stops the process. On success, the destructor still overlaps the pending feed and waits until the observer opens the gate.

**Benefit.** The gate timeout cannot free the controller beneath a suspended status observer.

Estimated delta (+1 code lines, 0 comment lines).

### r1-39

Line 158, `Lifecycle helpers that wait at a gate` (duplication). Five callbacks repeat the same bounded gate wait and ADD_FAILURE. Only their limit and diagnostic differ.

1. Add same-file `void pass_gate(Gate& gate, std::chrono::milliseconds limit, std::string_view failure)`.
2. Have it wait_for(limit) and emit `ADD_FAILURE() << failure` on timeout.
3. Replace 158-160, 216-218, 324-326, 477-479 and 483-485 with direct calls.
4. Pass each original gate, limit and exact message.
5. Leave the doubled destructor gate on its separate failure path.

Each callback still reports its own timeout and continues. The two destruction-race participants still share one gate, run 1000 times and join separately.

Estimated delta (-4 code lines, 0 comment lines).

### r1-40

Line 65, `Controller.InitFailure and lifecycle wait predicates` (readability). Four lifecycle lines outside the queue checks exceed the column limit.

1. Wrap the init error lambda body at 65.
2. Wrap the status lambdas at 176, 231 and 444 after their opening braces.
3. Keep their existing wait arguments and captures.

Only whitespace changes around the init error, shutdown-state reads and the raw-pointer poll. Each predicate and timeout keeps its original value.

**Benefit.** The four lifecycle lines fit the limit while exposing their return expressions.

Estimated delta (+8 code lines, 0 comment lines).

## src/venimapping_camera/test/acquisition_controller_stress_test.cpp

| Line | Function, case or declaration | Findings |
|---:|---|---|
| 29 | `spin` | [r1-41](#r1-41) |
| 38 | `move_assign` | no finding |
| 47 | `run_take_close_concurrent` | [r1-41](#r1-41) |
| 107 | `ControllerStress.TakeCloseConcurrent` | no finding |
| 117 | `SweepPoint` | [r1-41](#r1-41) |
| 125 | `run_shutdown_at` | [r1-41](#r1-41), [r1-43](#r1-43) |
| 148 | `run_shutdown_at_last_release` | [r1-41](#r1-41), [r1-43](#r1-43) |
| 171 | `ControllerStress.ShutdownSweep` | [r1-41](#r1-41), [r1-43](#r1-43), [r1-54](#r1-54) |
| 201 | `BadOptions` | [r1-42](#r1-42) |
| 207 | `ControllerStress.OptionValidation` | [r1-41](#r1-41), [r1-42](#r1-42) |
| 263 | `ControllerStress.DuplicateAndEmptyStart` | [r1-41](#r1-41) |
| 284 | `ControllerStress.EmptyFeedAndBadOptions` | [r1-41](#r1-41) |
| 327 | `run_minus3_at_stream_start` | [r1-41](#r1-41) |
| 356 | `run_minus3_at_last_release` | [r1-41](#r1-41) |
| 382 | `run_minus3_at_shutdown` | no finding |
| 400 | `ControllerStress.DriverNotFound` | no finding |
| 423 | `ControllerStress.CreatedConcurrentShutdown` | [r1-41](#r1-41), [r1-44](#r1-44) |
| 429 | `CreatedConcurrentShutdown / shutdown caller` | [r1-44](#r1-44) |
| 442 | `ControllerStress.DestroyDuringPost` | [r1-41](#r1-41), [r1-44](#r1-44) |
| 449 | `DestroyDuringPost / feed opener` | [r1-44](#r1-44) |
| 464 | `ControllerStress.CloseVsOpenRace` | [r1-41](#r1-41), [r1-45](#r1-45), [r1-55](#r1-55) |
| 478 | `CloseVsOpenRace / watcher` | [r1-45](#r1-45), [r1-55](#r1-55) |
| 486 | `CloseVsOpenRace / closer` | no finding |
| 518 | `check_name` | [r1-46](#r1-46) |
| 531 | `ControllerStress.RecoveryChecksShutdown` | [r1-41](#r1-41), [r1-46](#r1-46) |
| 556 | `ControllerStress.TriggerSelectorDriverRefusalSkipsMode` | [r1-41](#r1-41) |
| 578 | `ControllerStress.TriggerSelectorTimeoutContinues` | [r1-41](#r1-41) |
| 601 | `ControllerStress.GetImageBusyMessage` | [r1-29](#r1-29), [r1-41](#r1-41) |
| 622 | `ControllerStress.WedgeMessageNamesBothErrors` | [r1-29](#r1-29), [r1-41](#r1-41) |
| 652 | `ControllerStress.ShutdownFalseWedgeStopsStream` | [r1-41](#r1-41), [r1-54](#r1-54) |
| 675 | `ControllerStress.ShutdownDuringReconciliation` | [r1-41](#r1-41), [r1-47](#r1-47), [r1-54](#r1-54) |
| 703 | `ControllerStress.ShutdownTrueWedgeKeepsLastError` | [r1-41](#r1-41), [r1-54](#r1-54) |
| 728 | `ColdFailure` | [r1-41](#r1-41), [r1-49](#r1-49) |
| 741 | `run_cold_start_failure` | [r1-41](#r1-41), [r1-47](#r1-47), [r1-48](#r1-48), [r1-49](#r1-49), [r1-55](#r1-55) |
| 754 | `run_cold_start_failure / watcher` | [r1-48](#r1-48), [r1-55](#r1-55) |
| 786 | `ControllerStress.ColdStartFailureMatrix` | [r1-41](#r1-41), [r1-48](#r1-48), [r1-49](#r1-49), [r1-54](#r1-54), [r1-55](#r1-55) |
| 788 | `ColdStartFailureMatrix / slow_failing_read` | no finding |
| 794 | `ColdStartFailureMatrix / nothing` | [r1-49](#r1-49) |
| 839 | `Chaos constants` | no finding |
| 845 | `ChaosRound` | no finding |
| 856 | `pick` | no finding |
| 864 | `churn_feeds` | [r1-41](#r1-41), [r1-50](#r1-50), [r1-51](#r1-51) |
| 932 | `inject_frames` | no finding |
| 941 | `inject_faults` | [r1-41](#r1-41), [r1-52](#r1-52), [r1-54](#r1-54) |
| 1001 | `watch_status` | [r1-41](#r1-41) |
| 1017 | `run_chaos_round` | [r1-41](#r1-41), [r1-53](#r1-53), [r1-54](#r1-54) |
| 1034 | `run_chaos_round / stop_after` | no finding |
| 1073 | `ControllerStress.RandomizedChaos` | [r1-50](#r1-50), [r1-51](#r1-51), [r1-52](#r1-52), [r1-53](#r1-53) |

### r1-41

Line 25, `Stress helpers and case comments` (comments). Ten section dividers interrupt the stress cases. Several comments repeat assertions or describe a random choice as a fixed share of rounds.

1. Delete 25, 43, 58, 115, 119, 121, 161, 199, 258 and 270.
2. Delete 291-292, 301, 314, 320, 325, 337, 414, 506 and 516.
3. Also delete 533-534, 543, 567, 611, 621, 648, 666, 715, 723, 730, 733 and 774.
4. Delete 837, 844, 874, 890, 922, 940, 984, 999-1000, 1043 and 1049.
5. Shorten 27-28 to `// Vary the delay before the competing calls in each run.`
6. Replace 419-422 with `// After publishing kShutDown, callers can race destruction and must stop using the controller.`
7. Keep the mutex and ownership rules at 438-439.
8. Delete 437.
9. Replace 461-463 with `// A close racing an open must leave at most one lease.`
10. Replace 553-555 with `// A refused selector write leaves TriggerMode targeting AcquisitionStart.`
11. Replace 576-577 with `// A timed-out selector write can still reach the camera.`
12. Replace 650-651 with `// An applied timeout can leave a live stream behind kWedged.`
13. Replace 673-674 with `// Request shutdown while the reconciliation stop is in flight.`
14. Replace 701-702 with `// A driver stuck in kStarting refuses each stop with -15.`
15. Replace 738-740 with `// A spurious stop consumes the scripted timeout and can wedge the retry.`
16. Replace 861-863 with `// Each Feed stays on its consumer thread to preserve its pull binding.`
17. Replace 1031-1032 with `// Randomly race two shutdown callers against start.`

All fault scripts, race windows, return checks, trace labels and frozen counts stay in executable code. Keep the measured delays and the post-shutdown churn.

**Comment constraint.** The tight race windows, fixed fault weights, post-shutdown interval and thread ownership.

Estimated delta (0 code lines, -62 comment lines).

### r1-42

Line 204, `BadOptions and ControllerStress.OptionValidation` (reduction). Ten of eleven table rows repeat the same invalid-argument code.

1. Default BadOptions::code to `AcquisitionCode::kInvalidArgument` at 204.
2. Remove that designator from rows ending at 214, 220, 223, 226, 229, 232, 235, 238, 241 and 244.
3. Close each row after its change lambda.
4. Keep the explicit format error at 217.

The loop still creates a fresh options value for every row. Each original mutation, trace name, expected domain and code remain. The valid case still runs last.

Estimated delta (-10 code lines, 0 comment lines).

### r1-43

Line 141, `run_shutdown_at and run_shutdown_at_last_release` (duplication). The same four shutdown assertions follow both the pending-request sweep and its last-release variant.

1. Add `void expect_stopped_after_shutdown(const Rig& rig)` in this file.
2. Move 141-145 into it verbatim.
3. Replace that block and 163-167 with direct calls.
4. Leave the one-stop and closed-feed assertions in the last-release helper.

Each sweep point still takes one status snapshot. It checks shutdown state, zero leases, stopped fake and rejection of a later open. All four EXPECT checks run per invocation.

**Benefit.** The same four shutdown invariants remain visible in one assertion helper.

Estimated delta (0 code lines, 0 comment lines).

### r1-44

Line 430, `ControllerStress.CreatedConcurrentShutdown and DestroyDuringPost` (defect). Two tight polls have no failure exit. A missing transition or queue entry hangs the stress target while its observer spins.

**Failing scenario.** If a regression drops a pre-start request before linking it, queued_requests never reaches one. The caller returns at its deadline but DestroyDuringPost spins forever.

1. Introduce a same-file `template<class Ready> void spin_until(Ready ready, std::string_view what)`.
2. Compute a steady deadline using kWaitLimit before the loop.
3. Test ready first on every pass.
4. Keep the signal fence on each miss.
5. Check the deadline every 1024 misses.
6. At expiry, report ADD_FAILURE with what and abort.
7. Replace 430-432 and 450-452 with calls using the original predicates for kShutDown and queue size one.
8. Reset the controller immediately on success.

Successful polls retain the tight observation-to-destruction window without a sleep or yield. All 5000 and 10000 runs remain. Failure terminates before an unsafe reset or unbounded join.

**Benefit.** A missing publication yields a specific test failure while the successful race remains tight.

Estimated delta (+9 code lines, 0 comment lines).

### r1-45

Line 477, `ControllerStress.CloseVsOpenRace` (reduction). Only the watcher accesses most_leases before watcher.join(). An atomic load, branch and store implement a running maximum.

1. Use `std::uint32_t most_leases = 0` at 477.
2. Replace 480-483 with `most_leases = std::max(most_leases, rig.status().leases);`.
3. Read most_leases directly in both checks at 499-500.
4. Keep go and done atomic.

Each iteration still samples leases once. Joining publishes the same maximum for both the per-run bound and aggregate count. The closer still executes its original spin.

Estimated delta (-3 code lines, 0 comment lines).

### r1-46

Line 518, `check_name and ControllerStress.RecoveryChecksShutdown` (reduction). Six comparisons route enum results through a test-only switch and compare them with string literals.

1. Delete check_name at 518-529.
2. Compare each check_point result directly with its matching `detail::CheckPoint` enumerator at 535, 536, 540, 541, 545 and 550.
3. Keep the locked kAbandoned assertion at 548.

Each former label names exactly one enum value. An unexpected value still fails. Both null-request paths, both pending paths and both expired calls remain distinct.

Estimated delta (-12 code lines, 0 comment lines).

### r1-47

Line 680, `ControllerStress.ShutdownDuringReconciliation and run_cold_start_failure` (duplication). Two stop scripts expand identical timeout results by hand, including an intentional third failure in the reconciliation case.

1. Replace each repeated initializer with `std::vector<ScriptedResult>(count, ScriptedResult::fail(fake_gateway_timeout()))`.
2. Use count 3 at 680-683 and 2 at 745-747.
3. Keep method, delay and script location.

Every queued timeout has the original domain, code, text and apply=false. The extra scripted stop still exposes an illegal third call.

Estimated delta (-3 code lines, 0 comment lines).

### r1-48

Line 751, `run_cold_start_failure` (reduction). Three watcher counters use atomic arithmetic. The test reads them only after joining that watcher.

1. Use plain int counters at 751-753.
2. Preserve all three additions at 757-759.
3. Remove only `.load()` at 767-769.
4. Keep the stop flag atomic and the explicit watcher join.

Each status sample still contributes to all three totals. Each EXPECT compares the same final count with zero. The watcher alone writes the counts.

Estimated delta (0 code lines, 0 comment lines).

### r1-49

Line 794, `ColdFailure and ControllerStress.ColdStartFailureMatrix` (reduction). Three rows specify the same no-op repair. Three rows also specify one start after retry.

1. Default ColdFailure::heal to `[](Rig&) {}` and starts_after_retry to 1.
2. Delete 794 and the redundant initializers at 803-804, 809-810, 818 and 828.
3. Keep the match repair at 817 and the two-start override at 829.
4. Retain the unconditional heal call.

All four rows keep their original scripts, expected errors and retry counts. Only the match timeout changes its publisher count before retry.

Estimated delta (-7 code lines, 0 comment lines).

### r1-50

Line 873, `churn_feeds` (structure). The open branch nests capacity selection, a deadline draw, a gateway call and slot replacement inside the chaos switch. The baseline complexity is 36.

1. Extract `void open_chaos_feed(ChaosRound& round, std::optional<Feed>& slot, std::mt19937& random, bool closed_before)`.
2. Move 875-892 into it.
3. At cases 0 and 1 call the helper once and break.
4. Keep the shutdown snapshot at 869 and the slot draw at 870.

The generator remains a reference. The slot, operation, capacity and deadline draws retain order. Capacity 0, capacity 5 and deadlines from -1 to 200 still reach feed_open.

**Benefit.** The open operation leaves the nested dispatch. Its random draws and post-shutdown check can be reviewed together.

Estimated delta (+4 code lines, 0 comment lines).

### r1-51

Line 895, `churn_feeds` (duplication). The take and try_take arms check the same slot, closed-before flag, error code and violation counter.

1. Save the operation draw at 871 as `const int operation = pick(random, 0, 7)`.
2. Switch on operation.
3. Share one body for cases 2 and 3.
4. For an engaged slot, use a conditional expression to choose the existing timed take or try_take.
5. Keep one copy of 898-900.

Only case 2 on an engaged slot draws a timeout. Both calls still run after shutdown and count each wrong result. Slot selection and the next random draw remain identical.

Estimated delta (-5 code lines, 0 comment lines).

### r1-52

Line 948, `inject_faults` (duplication). Three adjacent stream-start cases differ only in their driver error code.

1. Define a local constexpr array `kStartErrors` containing internal fault, not found and invalid call in that order.
2. Store the existing 0-to-15 draw as `fault`.
3. Group cases 0, 1 and 2.
4. Use `kStartErrors.at(static_cast<std::size_t>(fault))` for the scripted start error.
5. Keep cases 3-15 and the final delay draw.

Every draw still selects the same method, code and apply flag. No fault frequency, random draw, sleep duration or chaos round changes.

Estimated delta (-3 code lines, 0 comment lines).

### r1-53

Line 1025, `run_chaos_round` (defect). Partial thread startup can strand the users during unwinding. The callbacks check round.stop, while jthread destruction only requests its own stop token.

**Failing scenario.** If the second user thread cannot start, emplace_back throws. The first user ignores the destructor's stop request and joins can block forever.

1. Define a local `struct StopUsers` with a `std::atomic<bool>& stop` member and a destructor that calls stop.store(true).
2. Construct `StopUsers stop_users{round.stop}` after declaring users and before its first emplace_back.
3. Keep every stopper join and the 20 ms of post-shutdown calls.
4. Remove 1058-1061.
5. Let the guard set stop before the users vector joins at scope exit.

On normal exit all users keep churning for the same interval and join before the assertions. On partial startup the guard releases every user already running.

**Benefit.** Unwinding publishes the same stop flag that every running chaos user reads.

Estimated delta (+1 code lines, 0 comment lines).

### r1-54

Line 175, `ControllerStress.ShutdownSweep and long stress expressions` (readability). Nine stress lines exceed 100 columns, including three error scripts and two assertions.

1. Wrap the lambda at 175 and the calls at 655, 698, 720, 791, 824, 961 and 992 between arguments.
2. At 1019 use `const std::uint32_t seed = kChaosSeed + static_cast<std::uint32_t>(index) * 16U;`.

All scripts, assertion operands and RNG inputs stay identical. The seed remains uint32_t with the same stride of 16 for all eight rounds.

**Benefit.** The script inputs and error checks fit 100 columns. The seed declaration gives its exact type once.

Estimated delta (+8 code lines, 0 comment lines).

### r1-55

Line 476, `ControllerStress.CloseVsOpenRace and run_cold_start_failure watchers` (defect). The two watcher threads poll local done flags. Their jthread destructors cannot stop them if setup or the call under observation throws.

**Failing scenario.** If closer construction throws at 486, the watcher destructor joins while done remains false. A throwing open at 762 strands its watcher the same way.

1. Remove the done flags at 476 and 750.
2. Give each watcher lambda a `std::stop_token stop` parameter.
3. Loop on `!stop.stop_requested()`.
4. Replace 496 and 763 with `watcher.request_stop();`.
5. Keep both explicit joins before inspecting results.

Each watcher still samples until its owner finishes the same operation. Exceptional unwinding now signals the condition the watcher reads. The start flag, observations and race counts stay intact.

Estimated delta (-2 code lines, 0 comment lines).

## Expected changes and baseline measurements

| Group | Baseline code lines | Baseline comment lines | Baseline comment words | Baseline complexity | Code line change | Comment line change |
|---|---:|---:|---:|---:|---:|---:|
| Fakes | 1,095 | 94 | 999 | 87 | -14 | -67 |
| Tests | 2,060 | 175 | 1,954 | 206 | -33 | -115 |
| Total | 3,155 | 269 | 2,953 | 293 | -47 | -182 |

The proposed edits remove 182 of 269 comment lines, about 68%. The reference has 19 comment lines per 958 code lines. Deltas are estimates for the fix stages.

## Checklist and reference code

Finding [r1-21](#r1-21) resolves the forwarding-helper question. The reference keeps `driver_error` as a named operation even though its body forwards to `Error::from_driver`. Filtering the snapshot inside `Rig::gateway_calls` removes the extra helper and preserves the name used by the cases.

## Review boundaries

1. Keep `kLifecycleRuns = kSanitizedBuild ? 20 : 3` and `kDestroyRuns = 1000`. Keep all seven stress constants and all four shared constants.
2. Keep the `FeedOpenDeadline` static assertion and its two cleanup-thread comparisons. Keep all eight reads on both sides of the corrective write.
3. Keep every `WorkerExitMark` exit flag before its `Rig`. Keep the doubled destructor gate, bounded joins, worker binding and `close_admission() noexcept` catch.
4. Keep all frozen fake declarations, 52 case names, per-case assertion properties and race operations. Keep `fake_camera_gateway.cpp` below 560 lines.

Round 1 has no earlier fix verdicts. The runner owns builds, tests, sanitizer runs and static checks.

## Deferred findings

None. The proposed in-file changes address the nested chaos dispatch and gateway state logic. Moving the three baseline size exceptions into separate files would leave those branches intact.
