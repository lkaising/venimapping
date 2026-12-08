# Q8 repair for TakeCloseConcurrent

## Cause

`checks.md:33` and `commands.log:1667` report the same failure.

> ControllerStress.TakeCloseConcurrent has 14 EXPECT_ and ASSERT_ calls, not 19

`strength/strength.json:51` records `"ControllerStress.TakeCloseConcurrent": 14`. The run base records 19.

Commit `f3821d1` gave `Gate::pass` two default arguments in its declaration. Q8 reads helper definitions to match calls by argument count.
The separate definition took two arguments. Q8 therefore missed the timeout assertion in each of the five zero-argument `go.pass()` calls.

## Changed files

- `src/venimapping_camera/test/controller_test_support.hpp` now defines `Gate::pass` beside its default arguments. Each call waits for the specified limit and reports `ADD_FAILURE()` on timeout.
- `src/venimapping_camera/test/controller_test_support.cpp` drops the separate definition.

## Quality changes

The repair keeps the shared gate wait from finding `r2-6`. All five stress threads still use `kWaitLimit` in each of the 200 runs.

## Verification

The Q8 source counter now finds 19 assertions in `ControllerStress.TakeCloseConcurrent`. All 52 cases meet or exceed their run-base counts. The runner handles the build and test rerun.
