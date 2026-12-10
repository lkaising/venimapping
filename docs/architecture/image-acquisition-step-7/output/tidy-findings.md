# clang-tidy findings of stage tidy-1

The runner writes this file from the tool report. The tool report is in `docs/architecture/image-acquisition-step-7/output/tidy/tidy-1-a1/report.txt`.

- Result: clang-tidy reported 3 findings: src/venimapping_camera/src/acquisition_support/stream_session.cpp:368 bugprone-unchecked-optional-access; src/venimapping_camera/src/acquisition_support/stream_session.cpp:423 bugprone-unchecked-optional-access; src/venimapping_camera/test/acquisition_controller_stress_test.cpp:1102 misc-const-correctness

| File | Line | Column | Check | Text |
|---|---|---|---|---|
| src/venimapping_camera/src/acquisition_support/stream_session.cpp | 368 | 28 | bugprone-unchecked-optional-access | unchecked access to optional value [bugprone-unchecked-optional-access] |
| src/venimapping_camera/src/acquisition_support/stream_session.cpp | 423 | 25 | bugprone-unchecked-optional-access | unchecked access to optional value [bugprone-unchecked-optional-access] |
| src/venimapping_camera/test/acquisition_controller_stress_test.cpp | 1102 | 5 | misc-const-correctness | variable 'watcher' of type 'std::jthread' can be declared 'const' [misc-const-correctness] |
