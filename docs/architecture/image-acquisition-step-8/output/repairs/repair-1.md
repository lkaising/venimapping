# Repair 1 for tidy-1

## Root cause

The `tidy-1` gate failed with 18 clang-tidy findings. All 18 findings are in `src/venimapping_camera/probes/camera_feed_probe.cpp`. No other file has a finding. There are three causes.

1. `modernize-return-braced-init-list` at line 696. `GuardedGateway::written()` repeats the return type `Array` in its return statement.
2. `modernize-use-integer-sign-comparison` at lines 958 and 1014, with two findings on each line. `mono8()` and `raw_mono8()` compare `std::uint32_t` widths and heights with the `std::int64_t` fields `AcquisitionProfile::width` and `AcquisitionProfile::height`.
3. `bugprone-unchecked-optional-access` at lines 1216 to 1249, with 13 findings. `check_start()` checks `arrival` with `require(arrival.has_value(), ...)`. `require()` is a plain function that throws when its condition is false. The dataflow analysis of the check does not follow the throw through the call. Thus it does not know that `arrival` holds a value after the call, and it flags each later `arrival->` and `*arrival`.

## Edits

All edits are in `camera_feed_probe.cpp`. `CMakeLists.txt` has no change.

1. In `GuardedGateway::written()`, `return Array(features_.begin(), features_.end());` is now `return {features_.begin(), features_.end()};`. A `std::string` iterator does not convert to `Json`, so the brace form still selects the range constructor of `std::vector<Json>`.
2. In `mono8()`, the width and height comparisons now use `std::cmp_equal(frame.width(), profile.width)` and `std::cmp_equal(frame.height(), profile.height)`.
3. In `raw_mono8()`, the width and height comparisons now use `std::cmp_equal(raw.width, profile.width)` and `std::cmp_equal(raw.height, profile.height)`.
4. In `check_start()`, `require(arrival.has_value(), "The raw reader got no first image", "camera");` is now `if (!arrival) { throw Failure("The raw reader got no first image", "camera"); }`.

The `step` comparisons stay as before because both sides are `std::uint32_t`.

## Why the fix resolves tidy-1

1. The brace form is the exact fix that `modernize-return-braced-init-list` asks for.
2. `std::cmp_equal` is the fix that `modernize-use-integer-sign-comparison` proposes in the report. It also gives the correct result for a negative profile value. A plain `==` converts the value to a large unsigned number.
3. An inline `if` and `throw` lets the analysis see that `arrival` holds a value on all later paths. The same file uses this pattern for `frame` at line 1202, and clang-tidy reports no finding for `frame`.

The probe behavior does not change. A missing first raw image still throws `Failure` with the same message and the `camera` category.

## Scope and includes

The repair adds no `NOLINT`, pragma, or check change. It adds no `#include`. `std::cmp_equal` comes from `<utility>`, which the file already gets through its existing includes. It already uses `std::move` from the same header. A new direct `<utility>` include can be removable, and the `includes-1` gate allows zero removable includes on Step 8 files.

## Verification

This session could not run clang-tidy or a build because the sandbox denied each command that needs approval. The next `tidy-1` run must confirm zero findings.
