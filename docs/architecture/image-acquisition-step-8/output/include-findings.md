# include audit findings of stage includes-1

The runner writes this file from the tool report. The tool report is in `docs/architecture/image-acquisition-step-8/output/includes/includes-1-a1/report.txt`.

- Result: include audit reported 0 in-scope findings (1 pre-existing unmodified out-of-scope base finding: src/venimapping_camera/test/fakes/fake_camera_gateway.hpp:12 #include <chrono>)

No in-scope findings.

## Pre-existing unmodified out-of-scope base findings

| File | Public header | Line | Directive |
|---|---|---|---|
| src/venimapping_camera/test/fakes/fake_camera_gateway.hpp | no | 12 | `#include <chrono>` |
