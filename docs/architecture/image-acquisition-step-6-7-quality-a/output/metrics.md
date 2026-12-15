# Size, comments, and complexity

The runner writes this file after each stage that measures the code. A comment line is a line that holds a comment. The file banner, the CMake block labels, and the namespace closer comments do not count. Complexity is the total cognitive complexity that clang-tidy 20 gives.

The reference code has 19 comment lines in 958 code lines, 0.020 comment lines per code line.

### production

| Stage | Code lines | Comment lines | Comment words | Code tokens | Complexity |
|---|---|---|---|---|---|
| baseline | 1461 | 116 | 1406 | 9068 | 208 |
| r1-check-1 | 1390 | 67 | 792 | 8595 | 191 |
| r1-check-2 | 1390 | 67 | 792 | 8602 | 191 |
| r2-check-1 | 1353 | 55 | 653 | 8479 | 185 |
| r2-recheck-1 | 1353 | 55 | 653 | 8477 | 185 |

### Lines of each file

| Stage | `acquisition_controller.hpp` | `acquisition_controller.cpp` | `lease_link.cpp` | `lease_link.hpp` | `stream_recovery.cpp` | `stream_session.cpp` | `stream_session.hpp` | `stream_session_helpers.hpp` | `stream_start.cpp` |
|---|---|---|---|---|---|---|---|---|---|
| baseline | 152 | 297 | 149 | 91 | 325 | 435 | 155 | 38 | 233 |
| r1-check-1 | 149 | 277 | 149 | 88 | 270 | 396 | 142 | 53 | 228 |
| r1-check-2 | 149 | 277 | 149 | 88 | 270 | 396 | 142 | 53 | 228 |
| r2-check-1 | 147 | 276 | 136 | 88 | 251 | 384 | 141 | 51 | 226 |
| r2-recheck-1 | 147 | 276 | 136 | 88 | 251 | 384 | 141 | 51 | 226 |
