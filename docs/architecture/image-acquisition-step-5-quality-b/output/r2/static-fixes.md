# Static fixes of round 2

## Include audit removals

The include audit of stage `r2-includes-1` reported no findings. This stage removed no include.

| File | Line | Finding | Change |
|---|---|---|---|
| None | None | None | None |

## clang-tidy findings

The report of stage `r2-tidy-1` has 9 rows in its table. The summary line names only 8 lines (869 to 876). Line 877 is in the table, so this stage fixed all 9.

| File | Line | Finding | Change |
|---|---|---|---|
| `src/venimapping_camera/test/acquisition_controller_stress_test.cpp` | 869 | `modernize-use-designated-initializers` on `ScriptedFault` | Named `.method`, `.feature`, and `.result` in the `kStreamStart` entry with `kVmbErrorInternalFault`. |
| `src/venimapping_camera/test/acquisition_controller_stress_test.cpp` | 870 | `modernize-use-designated-initializers` on `ScriptedFault` | Named all three fields in the `kStreamStart` entry with `kVmbErrorNotFound`. |
| `src/venimapping_camera/test/acquisition_controller_stress_test.cpp` | 871 | `modernize-use-designated-initializers` on `ScriptedFault` | Named all three fields in the `kStreamStart` entry with `kVmbErrorInvalidCall`. |
| `src/venimapping_camera/test/acquisition_controller_stress_test.cpp` | 872 | `modernize-use-designated-initializers` on `ScriptedFault` | Named all three fields in the `kStreamStart` entry with `fail_applied(fake_gateway_timeout())`. |
| `src/venimapping_camera/test/acquisition_controller_stress_test.cpp` | 873 | `modernize-use-designated-initializers` on `ScriptedFault` | Named all three fields in the `kStreamStop` entry with `timeout_fail`. |
| `src/venimapping_camera/test/acquisition_controller_stress_test.cpp` | 874 | `modernize-use-designated-initializers` on `ScriptedFault` | Named all three fields in the `kStreamStop` entry with `kVmbErrorNotFound`. |
| `src/venimapping_camera/test/acquisition_controller_stress_test.cpp` | 875 | `modernize-use-designated-initializers` on `ScriptedFault` | Named all three fields in the `kStreamStop` entry with `kVmbErrorInternalFault`. |
| `src/venimapping_camera/test/acquisition_controller_stress_test.cpp` | 876 | `modernize-use-designated-initializers` on `ScriptedFault` | Named all three fields in the `kFeatureEnumGet` `"PixelFormat"` entry with `timeout_fail`. |
| `src/venimapping_camera/test/acquisition_controller_stress_test.cpp` | 877 | `modernize-use-designated-initializers` on `ScriptedFault` | Named all three fields in the `kFeatureEnumGet` `"PixelFormat"` entry with `kVmbErrorNotFound`. |

The 9 entries keep their order, methods, features, and results. The `inject_faults` index `fault` 0 to 8 still selects the same entry. The chaos fault mix of `ControllerStress` does not change.

## Decisions

1. Each entry sets `.feature = {}` explicitly and does not omit it. `ScriptedFault::feature` has no default member initializer. If an entry omits it, GCC 13 can warn with `-Wmissing-field-initializers` under `-Wextra`. `ScriptedResult::fail` in `fake_camera_gateway.hpp` uses the same full-designator form.
2. Each field is on its own line. A full entry on one line is 100 to 125 columns. With `BinPackArguments: false`, clang-format puts each field on its own line after a break. `SweepPoint` and `BadOptions` in the same file use this layout.
3. The table grows from 9 to 27 lines. This stage adds no comment and no branch, so Q12 and Q13 stay the same.

## Findings not fixed

None.
