# clang-tidy findings of stage r1-tidy-1

The runner writes this file from the tool report. The tool report is in `docs/architecture/image-acquisition-step-5-quality-b/output/tidy/r1-tidy-1-a1/report.txt`.

- Result: clang-tidy reported 1 findings: src/venimapping_camera/test/acquisition_controller_stress_test.cpp:938 readability-math-missing-parentheses

| File | Line | Column | Check | Text |
|---|---|---|---|---|
| src/venimapping_camera/test/acquisition_controller_stress_test.cpp | 938 | 43 | readability-math-missing-parentheses | '*' has higher precedence than '+'; add parentheses to explicitly specify the order of operations [readability-math-missing-parentheses] |
