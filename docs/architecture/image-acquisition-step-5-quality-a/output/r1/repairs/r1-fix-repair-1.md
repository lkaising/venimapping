# Repair r1-fix-repair-1

## Cause

Q2 and Q13 failed for one reason. In `profile_readback.cpp`, two calls to the
private helper `mismatch` selected `std::mismatch`.

Commit `3fc0ccb` removed `feature_name()` and passed the feature name constants to
`mismatch` directly. This changed the type of the first argument:

1. Before the commit, the first argument was a `std::string_view`. The other two
   arguments of the `PixelFormat` and `TriggerMode` calls were `const std::string`.
   `std::mismatch(It1, It1, It2)` needs the same type for its first two arguments, so it
   did not match.
2. After the commit, all three arguments are `const std::string`. Argument-dependent
   lookup finds `std::mismatch`, and it matches with no conversion. The private helper
   needs a conversion to `std::string_view`, so the compiler selects `std::mismatch`.

The calls for the other five values have a number or a `bool` as the second argument.
They do not match `std::mismatch`, and they compiled.

Evidence from `commands.log`, shortened with `...`:

```text
39: .../profile_readback.cpp:72:22: error: could not convert 'std::mismatch(_InputIterator1, _InputIterator1, _InputIterator2) ...' from 'std::pair<...>' to 'std::string'
44: .../profile_readback.cpp:78:22: error: could not convert 'std::mismatch(_InputIterator1, _InputIterator1, _InputIterator2) ...' from 'std::pair<...>' to 'std::string'
60: /usr/include/c++/13/bits/stl_algobase.h:1889:11: error: no match for 'operator++' (operand type is 'std::__cxx11::basic_string<char>')
132: [exit 2, 2.11 s]
```

`metrics/complexity.txt` shows the same two calls at lines 353 and 377. The other three
clang-tidy errors, at lines 667, 679, and 688, are in the libstdc++ headers that
`std::mismatch` uses. Q13 gave no complexity total because of these five errors.

The log shows no compiler error in the other four sources of
`venimapping_camera_acquisition`. The build stopped before it compiled the two controller
test targets. `checks.md` has no result for Q3, Q4, Q5, Q6, or Q14.

## Changed files

`src/venimapping_camera/src/acquisition_support/profile_readback.cpp`:

1. The private helper `mismatch` is now `diff_text`. The declaration and its seven calls
   changed.
2. The two continuation lines of the declaration moved one column to the right.

The body of the helper did not change, so the text of each difference is the same. The
change adds no line, no comment, and no branch. Each line of the file stays at 100
columns or less.

This task did not compile the change. The runner must run the check again.

## Restored quality changes

None. The rename removes the collision and keeps the removal of `feature_name()`.

## Action for Logan

None for this failure.
