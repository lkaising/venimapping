# Round 2 static fixes

The inputs are `r2/tidy-findings.md` (stage `r2-tidy-1`) and `r2/include-findings.md` (stage `r2-includes-1`).

## Include removals

The include audit of stage `r2-includes-1` reported no findings. This stage removes no include.

| File | Line | Finding | Change |
|---|---|---|---|
| None | None | None | None |

## Clang-tidy findings

| File | Line | Finding | Change |
|---|---|---|---|
| `src/venimapping_camera/src/acquisition_support/stream_session.hpp` | 129 | `readability-redundant-member-init`: the initializer for member `admission_opened_at_` is redundant | Removed the `{}` initializer. The declaration is now `TimePoint admission_opened_at_;`. |

The default constructor of `std::chrono::steady_clock::time_point` sets the value to the clock epoch. `{}` gives the same value, so behavior does not change. The new form matches `next_tick_` in the same class and the class-type members in `vimbax_camera_gateway.hpp` (`VimbaXCameraGateway`), which have no initializer.

The change adds no line, no comment, no include, and no `NOLINT`. `stream_session.hpp` keeps 141 lines, which is below the 500-line ceiling (Q17). The file is a private support header, so the frozen interface (Q7) does not change. `StreamSession` stays worker-only with 0 mutexes.

## Findings not fixed

None. This stage fixed all findings.
