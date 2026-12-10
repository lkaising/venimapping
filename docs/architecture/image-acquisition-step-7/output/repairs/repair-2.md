# Build-2 repair

## Root cause

The main run reported this assertion in `build-2-a1/gtest/test_acquisition_controller_stress.txt`, lines 46 to 50.

```text
Expected equality of these values:
  round.feeds_over_one.load()
    Which is: 1
  0
two feeds were open at once
```

Line 52 identifies round 1. In `build-2-a1/commands.log`, lines 1541 and 1550 identify rounds 5 and 7 in the first repeat.

Each of these rounds stopped the churn threads before controller shutdown. One thread could exit while the other still called `feed_open`.
On exit, the first thread destroyed its local slots. Each `Feed` destructor released its lease, but the test kept its entry in `live_feeds`.
When the other thread opened the next feed, the test counted both grants as simultaneous.

## Changed files

- `src/venimapping_camera/test/acquisition_controller_stress_test.cpp` now calls `leave_live_count` for each slot before its destructor runs at thread exit.
  The overlap assertion still checks every successful grant. A new assertion checks that `live_feeds` equals zero after both churn threads join.
- `docs/architecture/image-acquisition-step-7/output/repairs/repair-2.md` records the failed assertion and the change to the feed count.

## Runner verification

The runner will rerun the build, the controller and stress tests, and the runtime check.

## Design questions

Section 8 specifies that the `Feed` destructor releases the lease. The test now accounts for that release at thread exit. No design conflict arose.
