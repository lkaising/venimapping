# clang-tidy findings of stage r1-tidy-1

The runner writes this file from the tool report. The tool report is in `docs/architecture/image-acquisition-step-6-7-quality-b/output/tidy/r1-tidy-1-a1/report.txt`.

- Result: clang-tidy reported 2 findings: src/venimapping_camera/test/controller_lifecycle_test.cpp:22 misc-redundant-expression; src/venimapping_camera/test/acquisition_controller_stress_test.cpp:830 readability-math-missing-parentheses

| File | Line | Column | Check | Text |
|---|---|---|---|---|
| src/venimapping_camera/test/controller_lifecycle_test.cpp | 22 | 37 | misc-redundant-expression | both sides of operator are equivalent [misc-redundant-expression] |
| src/venimapping_camera/test/acquisition_controller_stress_test.cpp | 830 | 39 | readability-math-missing-parentheses | '%' has higher precedence than '+'; add parentheses to explicitly specify the order of operations [readability-math-missing-parentheses] |
