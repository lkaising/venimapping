# Round 2 static fixes

The sources are `output/r2/tidy-findings.md`, `output/r2/include-findings.md`, and the full
report `output/tidy/r2-tidy-1-a1/report.txt`. All paths are relative to
`src/venimapping_camera/`.

## Include removals

The include audit reported no findings. This stage removes no include.

| File | Line | Finding | Change |
|---|---|---|---|
| None | None | None | None |

## clang-tidy findings

The round 2 fix changed the 13 rows of the `faults` table in `inject_faults()` from designated
initializers to positional initializers of the local aggregate `ScriptedFault`.
`modernize-use-designated-initializers` flags each positional row of an aggregate.

| File | Line | Finding | Change |
|---|---|---|---|
| `test/acquisition_controller_stress_test.cpp` | 953 to 965 (13 findings) | `modernize-use-designated-initializers` on each `ScriptedFault` row of `faults` | Removed the 5-line local `struct ScriptedFault`. The element type of `faults` is now `std::tuple<GatewayMethod, ScriptedResult, std::string>`, and the 13 rows stay positional. A tuple is not an aggregate, so the check does not apply. The `default:` case now reads the entry with `const auto& [method, result, feature]` and calls `gateway.script(method, feature, {result})`. |

### Why a tuple and not designated initializers

1. Designated rows need `.feature = {}` on 11 rows. The run base wrote it out to prevent
   GCC 13 `-Wmissing-field-initializers` under `-Wextra`. That form costs about 26 more lines.
2. The tuple form is 5 lines shorter than the flagged code and keeps one row per fault.
3. The structured binding keeps the field names `method`, `result`, and `feature` at the one
   use site.
4. The tuple type follows the field order of the removed struct. All 13 rows keep the same
   values in the same order. Each `fault` index from 0 to 12 still selects the same method,
   result, and feature.

### Conflict with the reference code

`gateway_support/vimbax_response_conversion.cpp` uses designated initializers for aggregates,
for example in `to_camera_status()`. This stage does not use designated initializers for
`faults`, because the reduction goal of round 2 favors the shorter tuple form. The fix adds no
aggregate, so the reference rule for aggregates still holds. Logan can choose the designated
form in place of the tuple.

### Build notes

1. The fix adds no include. `<tuple>` comes through `<future>` and `<gtest/gtest.h>` in
   `controller_test_support.hpp`. `misc-include-cleaner` is off in `.clang-tidy`.
2. The rows with `{}` use the non-template `tuple(const Types&...)` constructor of libstdc++.
   That constructor is implicit because all 3 element types are copy-constructible.
3. All lines stay at 100 columns or less.

### Test strength

1. The change touches only the fault table and its one read in `inject_faults()`.
2. No case name, assertion, frozen constant, iteration count, or synchronization gate changes.
3. The change adds no comment and no `NOLINT`.

## Findings not fixed

None. The fix covers all 13 clang-tidy findings. The include audit reported no findings.
