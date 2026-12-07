# Size, comments, and complexity

The runner writes this file after each stage that measures the code. A comment line is a line that holds a comment. The file banner, the CMake block labels, and the namespace closer comments do not count. Complexity is the total cognitive complexity that clang-tidy 20 gives.

The reference code has 19 comment lines in 958 code lines, 0.020 comment lines per code line.

### production

| Stage | Code lines | Comment lines | Comment words | Code tokens | Complexity |
|---|---|---|---|---|---|
| baseline | 1710 | 322 | 3351 | 10852 | 186 |
| r1-check-1 | 1616 | 75 | 742 | 10298 | 174 |
| r1-check-2 | 1616 | 75 | 742 | 10298 | 174 |
| r1-recheck-1 | 1618 | 75 | 742 | 10284 | 174 |
| r2-defect-verify-1 | 1627 | 75 | 743 | 10333 | 176 |
| r2-check-1 | 1523 | 59 | 622 | 9697 | 167 |

### cmake

| Stage | Code lines | Comment lines | Comment words | Code tokens |
|---|---|---|---|---|
| baseline | 130 | 8 | 81 | 298 |
| r1-check-1 | 130 | 3 | 28 | 298 |
| r1-check-2 | 130 | 3 | 28 | 298 |
| r1-recheck-1 | 130 | 3 | 28 | 298 |
| r2-defect-verify-1 | 130 | 3 | 28 | 298 |
| r2-check-1 | 130 | 2 | 19 | 298 |

### Lines of each file

| Stage | `CMakeLists.txt` | `acquisition_controller.hpp` | `acquisition_controller.cpp` | `control_block.cpp` | `control_block.hpp` | `controller_test_access.hpp` | `lease_link.cpp` | `lease_link.hpp` | `profile_readback.cpp` | `profile_readback.hpp` | `stream_formats.hpp` | `stream_session.cpp` | `stream_session.hpp` |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| baseline | 187 | 190 | 285 | 308 | 128 | 31 | 175 | 123 | 338 | 103 | 43 | 592 | 117 |
| r1-check-1 | 182 | 144 | 250 | 275 | 95 | 26 | 150 | 104 | 281 | 79 | 40 | 518 | 101 |
| r1-check-2 | 182 | 144 | 250 | 275 | 95 | 26 | 150 | 104 | 281 | 79 | 40 | 518 | 101 |
| r1-recheck-1 | 182 | 144 | 250 | 276 | 96 | 26 | 150 | 104 | 281 | 79 | 40 | 518 | 101 |
| r2-defect-verify-1 | 182 | 144 | 250 | 288 | 96 | 26 | 150 | 104 | 281 | 79 | 40 | 518 | 101 |
| r2-check-1 | 181 | 140 | 247 | 283 | 89 | 25 | 137 | 86 | 257 | 75 | 30 | 476 | 98 |
