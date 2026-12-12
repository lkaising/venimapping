# clang-tidy findings of stage r2-tidy-1

The runner writes this file from the tool report. The tool report is in `docs/architecture/image-acquisition-step-6-7-quality-a/output/tidy/r2-tidy-1-a1/report.txt`.

- Result: clang-tidy reported 1 findings: src/venimapping_camera/src/acquisition_support/stream_session.hpp:129 readability-redundant-member-init

| File | Line | Column | Check | Text |
|---|---|---|---|---|
| src/venimapping_camera/src/acquisition_support/stream_session.hpp | 129 | 33 | readability-redundant-member-init | initializer for member 'admission_opened_at_' is redundant [readability-redundant-member-init] |
