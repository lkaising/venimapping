# Size, comments, and complexity

The runner writes this file after each stage that measures the code. A comment line is a line that holds a comment. The file banner, the CMake block labels, and the namespace closer comments do not count. Complexity is the total cognitive complexity that clang-tidy 20 gives.

The reference code has 19 comment lines in 958 code lines, 0.020 comment lines per code line.

### tests

| Stage | Code lines | Comment lines | Comment words | Code tokens | Complexity |
|---|---|---|---|---|---|
| baseline | 3184 | 204 | 2529 | 29067 | 220 |
| r1-defect-verify-1 | 3193 | 204 | 2529 | 29086 | 221 |
| r1-check-1 | 3165 | 78 | 980 | 28137 | 174 |
| r1-recheck-1 | 3162 | 78 | 980 | 28119 | 174 |
| r2-check-1 | 3100 | 76 | 960 | 27885 | 172 |
| r2-recheck-1 | 3095 | 76 | 960 | 27880 | 172 |

### Lines of each file

| Stage | `acquisition_controller_stress_test.cpp` | `controller_leases_deadlines_test.cpp` | `controller_lifecycle_test.cpp` | `controller_recovery_test.cpp` | `controller_test_support.cpp` | `controller_test_support.hpp` |
|---|---|---|---|---|---|---|
| baseline | 1575 | 444 | 565 | 730 | 306 | 234 |
| r1-defect-verify-1 | 1581 | 444 | 565 | 730 | 308 | 235 |
| r1-check-1 | 1531 | 423 | 542 | 689 | 295 | 232 |
| r1-recheck-1 | 1531 | 423 | 539 | 689 | 295 | 232 |
| r2-check-1 | 1496 | 412 | 539 | 684 | 287 | 227 |
| r2-recheck-1 | 1491 | 412 | 539 | 684 | 287 | 227 |
