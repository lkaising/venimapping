# Size, comments, and complexity

The runner writes this file after each stage that measures the code. A comment line is a line that holds a comment. The file banner, the CMake block labels, and the namespace closer comments do not count. Complexity is the total cognitive complexity that clang-tidy 20 gives.

The reference code has 19 comment lines in 958 code lines, 0.020 comment lines per code line.

### fakes

| Stage | Code lines | Comment lines | Comment words | Code tokens | Complexity |
|---|---|---|---|---|---|
| baseline | 1095 | 94 | 999 | 8071 | 87 |
| r1-defect-verify-1 | 1099 | 94 | 999 | 8120 | 87 |
| r1-check-1 | 1083 | 27 | 316 | 8003 | 78 |
| r1-recheck-1 | 1083 | 27 | 316 | 8003 | 78 |
| r2-check-1 | 1074 | 24 | 253 | 7964 | 78 |
| r2-check-2 | 1074 | 24 | 253 | 7964 | 78 |
| r2-recheck-1 | 1074 | 24 | 253 | 7964 | 78 |

### tests

| Stage | Code lines | Comment lines | Comment words | Code tokens | Complexity |
|---|---|---|---|---|---|
| baseline | 2060 | 175 | 1954 | 18012 | 206 |
| r1-defect-verify-1 | 2070 | 175 | 1954 | 18179 | 204 |
| r1-check-1 | 2046 | 60 | 670 | 17665 | 156 |
| r1-recheck-1 | 2046 | 60 | 670 | 17667 | 156 |
| r2-check-1 | 2018 | 51 | 600 | 17555 | 146 |
| r2-check-2 | 2016 | 51 | 600 | 17537 | 146 |
| r2-recheck-1 | 2034 | 51 | 600 | 17618 | 146 |

### Lines of each file

| Stage | `acquisition_controller_stress_test.cpp` | `controller_leases_deadlines_test.cpp` | `controller_lifecycle_test.cpp` | `controller_recovery_test.cpp` | `controller_start_sequence_test.cpp` | `controller_test_support.cpp` | `controller_test_support.hpp` | `fake_camera_gateway.cpp` | `fake_camera_gateway.hpp` | `fake_frame_source.cpp` | `fake_frame_source.hpp` |
|---|---|---|---|---|---|---|---|---|---|---|---|
| baseline | 1082 | 149 | 530 | 124 | 255 | 257 | 199 | 553 | 436 | 300 | 79 |
| r1-defect-verify-1 | 1090 | 149 | 531 | 124 | 255 | 257 | 201 | 553 | 436 | 304 | 79 |
| r1-check-1 | 996 | 141 | 521 | 115 | 250 | 246 | 184 | 515 | 402 | 294 | 72 |
| r1-recheck-1 | 996 | 141 | 521 | 115 | 250 | 246 | 184 | 515 | 402 | 294 | 72 |
| r2-check-1 | 979 | 140 | 512 | 115 | 250 | 238 | 182 | 510 | 398 | 290 | 72 |
| r2-check-2 | 979 | 140 | 512 | 115 | 250 | 231 | 186 | 510 | 398 | 290 | 72 |
| r2-recheck-1 | 997 | 140 | 512 | 115 | 250 | 231 | 186 | 510 | 398 | 290 | 72 |
