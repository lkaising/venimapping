# Repair r2-fix-repair-1

## Cause

Commit `d3926f7` applied `r2-21` and shortened the frame source include path to
`PRIVATE src`. Q10 checks the path text for the suffix `/src`, so it rejects bare
`src`. CMake resolves both forms to the same directory. Q2 and Q9 passed.

Q10 evidence from [checks.md](../../checks/r2-check-1-a1/checks.md#q10-fail) and
[`commands.log`, line 787](../../checks/r2-check-1-a1/commands.log#L787).

```text
venimapping_camera_vimbax_frame_source must reach src/ only through a PRIVATE include path; its include calls are [['PRIVATE', 'src']]
```

## File changed

`src/venimapping_camera/CMakeLists.txt` now uses
`PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}/src"` for the frame source target. This
keeps `src/frame_support/` private as design section 12 requires.

## Restored code

The repair restores the frame source include call from `34e22441c15`, the last
passing check. The extra line keeps the explicit `/src` suffix within 100
columns. The other two `r2-21` include calls still use `PRIVATE src`.

The runner will repeat the checks for this repair.
