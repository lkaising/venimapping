# Size, comments, and complexity

The runner writes this file after each stage that measures the code. A comment line is a line that holds a comment. The file banner, the CMake block labels, and the namespace closer comments do not count. Complexity is the total cognitive complexity that clang-tidy 20 gives.

The reference code has 19 comment lines in 958 code lines, 0.020 comment lines per code line.

### production

| Stage | Code lines | Comment lines | Comment words | Code tokens | Complexity |
|---|---|---|---|---|---|
| baseline | 159 | 31 | 345 | 1137 | 6 |
| r1-check-1 | 155 | 10 | 116 | 1068 | 6 |
| r2-check-1 | 149 | 9 | 103 | 1042 | 6 |
| r2-check-2 | 149 | 9 | 103 | 1042 | 6 |

### tests

| Stage | Code lines | Comment lines | Comment words | Code tokens | Complexity |
|---|---|---|---|---|---|
| baseline | 345 | 33 | 439 | 2903 | 20 |
| r1-check-1 | 339 | 17 | 191 | 2844 | 18 |
| r2-check-1 | 313 | 14 | 164 | 2736 | 14 |
| r2-check-2 | 313 | 14 | 164 | 2736 | 14 |

### cmake

| Stage | Code lines | Comment lines | Comment words | Code tokens |
|---|---|---|---|---|
| baseline | 93 | 17 | 153 | 213 |
| r1-check-1 | 87 | 1 | 6 | 208 |
| r2-check-1 | 80 | 1 | 6 | 201 |
| r2-check-2 | 81 | 1 | 6 | 201 |

### Lines of each file

| Stage | `CMakeLists.txt` | `vimbax_frame_source.hpp` | `vimbax_frame_source.cpp` | `vimbax_frame_source_test.cpp` |
|---|---|---|---|---|
| baseline | 152 | 57 | 192 | 439 |
| r1-check-1 | 130 | 47 | 177 | 417 |
| r2-check-1 | 123 | 47 | 169 | 384 |
| r2-check-2 | 124 | 47 | 169 | 384 |
