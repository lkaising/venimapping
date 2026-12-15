# Step 8 late review 1

I found no defects in the late product diff from `89aa0872c1e625e49931a1ba07775df47e5260cd` to `65af5d09115a69e1cb5547b8febe859d7dbe2747`.
Only `repair-1` changed product code.
I checked both complete files against the design, the Step 8 plan, `tidy-findings.md`, and `repairs/repair-1.md`.

## Repair checks

Four changes in `camera_feed_probe.cpp` address all 18 diagnostics from `tidy-1`.

1. At line 696, `written()` omits the repeated return type.
   The iterators cannot convert to `Json`, so the vector still uses its range constructor.
   The mutex protects the copy of each feature name in order.
   With zero writes, `corrective_write_features` remains an empty JSON array.
2. At lines 958 to 959 and 1014, `std::cmp_equal` checks all four width and height pairs without narrowing.
   The original comparisons also preserved the values because `int64_t` can represent every `uint32_t` value.
   Both layout checks keep their stride, encoding, and byte count rules.
3. At lines 1216 to 1218, `check_start()` tests the local copy that `ArrivalRecorder::get()` returns under its mutex.
   An empty copy throws the same `Failure` with the same message and `camera` category before all 13 accesses.
   The success path keeps the same raw image fields, timestamps, and sequence checks.

## Shutdown and camera checks

On failure, the `Feed` destructor closes the feed and releases its lease.
`Report::attempt()` records the failure before `shutdown_phase()` stops the controller and checks camera status.
The executor continues to process replies until these checks finish.
The repair preserves the bring-up block on corrective writes and the 30 Hz restoration checks for `load` and `rtt`.

## Step 8 limits

The repair keeps each limit in the probe.

| Check | Limit | Probe lines |
|---|---|---|
| `bringup` | First frame under 2000.0 ms, stamp difference at most 1.0 s, zero corrective writes | 1194, 1239, 1249 to 1261 |
| `feed` | At least 30.0 s at 29.0 to 31.0 Hz | 34 to 38, 1406, 1447, 2415 to 2416 |
| `load` | At least 30.0 s at a target of 69.71556 Hz, with 69.0 to 70.5 Hz acceptable | 35 to 38, 475, 1406, 2325 to 2326 |
| `load` recovery | At least 10.0 s at a target of 30 Hz, with 29.0 to 31.0 Hz acceptable | 1406, 2338 to 2352 |
| Steady feed windows | Evictions divided by delivered frames below 0.01, zero discards and zero transport loss | 1409 to 1431 |
| `get_image` | 10 cold calls each under 2000.0 ms and 10 warm calls each under 67.0 ms | 1635, 1655, 1677 to 1680 |
| `rtt` | 50 stopped calls and 50 streaming calls, with a streaming call span of at least 1.0 s | 44 to 47, 1689, 1697, 1729, 1748 to 1758 |

## Scope and evidence

The late diff leaves `CMakeLists.txt` unchanged.
I excluded lines 168 to 179 in memory and compared the remaining bytes with run base `d5539bbcdc085b99370922ca565ac4ab372a8c89`.
They match exactly.
Those lines add only the temporary probe target, its private dependencies, and its install rule.
I found zero suppressions in either file.

The C++23 compiler accepted the probe array return and the integer boundary checks in a syntax check.
The harness recorded 115 passing tests and zero new warnings in `colcon/build-4-a1/checks.md`.
I did not rerun clang-tidy or access the camera.
