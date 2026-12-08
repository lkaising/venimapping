# Static fixes of round 1

The sources are `tidy-findings.md` (stage `r1-tidy-1`) and `include-findings.md` (stage `r1-includes-1`).
clang-tidy reported 1 finding. The include audit reported 0 findings.

## Include removals

| File | Line | Finding | Change |
|---|---|---|---|
| None | None | The include audit reported no findings. | No include changed. |

## clang-tidy findings

| File | Line | Finding | Change |
|---|---|---|---|
| `src/venimapping_camera/test/acquisition_controller_stress_test.cpp` | 938 | `readability-math-missing-parentheses`: `*` has higher precedence than `+` | Put parentheses around `static_cast<std::uint32_t>(index) * 16U` in the `seed` initializer of `run_chaos_round`. |

The parentheses state the order that the compiler already uses.
Each chaos round gets the same seed as before.
The change adds no line and no comment. It does not change an assertion, a frozen constant, or a fake declaration.

## Findings not fixed

None. Each finding is fixed, and no finding is in a file out of scope.

This stage did not run clang-tidy or a build. The runner runs them after this stage.
