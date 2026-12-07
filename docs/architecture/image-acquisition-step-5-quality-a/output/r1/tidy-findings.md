# clang-tidy findings of stage r1-tidy-1

The runner writes this file from the tool report. The tool report is in `docs/architecture/image-acquisition-step-5-quality-a/output/tidy/r1-tidy-1-a1/report.txt`.

- Result: clang-tidy reported 4 findings: src/venimapping_camera/src/acquisition_support/control_block.cpp:66 bugprone-unchecked-optional-access; src/venimapping_camera/src/acquisition_support/control_block.cpp:67 bugprone-unchecked-optional-access; src/venimapping_camera/src/acquisition_support/stream_session.cpp:143 bugprone-unused-return-value; src/venimapping_camera/src/acquisition_support/stream_session.cpp:153 bugprone-unused-return-value

| File | Line | Column | Check | Text |
|---|---|---|---|---|
| src/venimapping_camera/src/acquisition_support/control_block.cpp | 66 | 8 | bugprone-unchecked-optional-access | unchecked access to optional value [bugprone-unchecked-optional-access] |
| src/venimapping_camera/src/acquisition_support/control_block.cpp | 67 | 19 | bugprone-unchecked-optional-access | unchecked access to optional value [bugprone-unchecked-optional-access] |
| src/venimapping_camera/src/acquisition_support/stream_session.cpp | 143 | 23 | bugprone-unused-return-value | the value returned by this function should not be disregarded; neglecting it may lead to errors [bugprone-unused-return-value] |
| src/venimapping_camera/src/acquisition_support/stream_session.cpp | 153 | 23 | bugprone-unused-return-value | the value returned by this function should not be disregarded; neglecting it may lead to errors [bugprone-unused-return-value] |
