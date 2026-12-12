# Round 1 static fixes

## Include removals

The include audit of stage `r1-includes-1` reported no findings. This stage removes no include.

| File | Line | Finding | Change |
|---|---|---|---|
| None | None | None | None |

## clang-tidy findings

| File | Line | Finding | Change |
|---|---|---|---|
| `src/venimapping_camera/test/controller_lifecycle_test.cpp` | 22 | `misc-redundant-expression`: both sides of `\|\|` are equivalent | Removed the `#elif defined(__has_feature)` branch of `kSanitizedBuild` (3 lines). The `__SANITIZE_THREAD__` and `__SANITIZE_ADDRESS__` test and the `#else false` branch stay. |
| `src/venimapping_camera/test/acquisition_controller_stress_test.cpp` | 830 | `readability-math-missing-parentheses`: `%` has higher precedence than `+` | Changed `1 + roll % 4` to `1 + (roll % 4)` in `chaos_capacity`. The value is the same for each `roll`. |

### Reason for the `kSanitizedBuild` change

1. The finding comes from the round 1 fix. That fix changed a nested `#if __has_feature(...)` into one `constexpr` expression.
2. clang-tidy parses with clang and no sanitizer. Both `__has_feature` calls then expand to `0`, so the check sees `0 || 0`.
3. GCC 13 does not define `__has_feature`. GCC 14 is the first GCC with it. In the GCC 13 build, the removed branch was never compiled.
4. GCC 13 defines `__SANITIZE_THREAD__` under `-fsanitize=thread` and `__SANITIZE_ADDRESS__` under `-fsanitize=address`. The first branch thus still selects `true` in the sanitized build.
5. Both branches of `kLifecycleRuns = kSanitizedBuild ? 20 : 3` are unchanged. The plain build evaluates `3`, and the TSan + ASan build evaluates `20`, as before.
6. A return to the nested `#if` form also clears the finding, but it adds 3 lines for a branch that the GCC-only build never compiles.

### Effect on the round gates

1. The change adds no comment, no `NOLINT`, no pragma, and no include.
2. All 41 frozen constants keep their names, types, values, and file scope.
3. No test case, assertion, timing bound, or synchronization gate changes.
4. The `kSanitizedBuild` change removes 3 code lines.

## Findings not fixed

None.
