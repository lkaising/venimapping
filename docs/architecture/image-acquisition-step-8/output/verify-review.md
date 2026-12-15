# Step 8 verification review

One blocking finding prevents rig validation. Two major findings can give false passes. Five minor findings affect timing, argument handling and JSON output.

I checked `camera_feed_probe.cpp` and `CMakeLists.txt` at `831c16a7589d441bfe2273d8f7159964e256ffcc` against base `d5539bbcdc085b99370922ca565ac4ab372a8c89`.
I used the Step 8 validator, the local driver and ROS sources, and the build-2 records.
I ran only invalid CLI cases with the checkpoint binary. I did not start the driver or access the camera.

## Findings

All line numbers in the finding headings refer to `src/venimapping_camera/probes/camera_feed_probe.cpp`.

### v1. Blocking. The rig rejects valid feed and load windows at line 1169

`Window::begin()` samples both counters after `feed_open`.
`Window::rate()` subtracts startup pushes. The JSON field `sub_stats_end` still includes them.
The validator subtracts only the source baseline. It ignores `sub_stats_start` and recomputes the rate from `sub_stats_end`.
See `checks.py` lines 2090 to 2152.

I ran `_validate_counter_window` in memory with three startup pushes, zero losses and the following synthetic measurements.
The validator rejected all three windows at line 2126. It accepted each window when I supplied the timed push count.

| Window | Seconds | Received during window | Reported deliveries | Timed pushes | Timed rate |
| --- | ---: | ---: | ---: | ---: | ---: |
| `feed` | 30 | 900 | 903 | 900 | 30.0 Hz |
| `load.high_rate` | 30 | 2091 | 2094 | 2091 | 69.7 Hz |
| `load.recovery_30hz` | 10 | 300 | 303 | 300 | 30.0 Hz |

The same mismatch affects line 1217. Three timed evictions in 300 pushes reach exactly 1%.
The probe accepts them against 303 pushes. `FrameFanout::push_frame` counts each push, including each frame that the queue later evicts.

1. Keep the raw subscription snapshots and startup counts in separate fields.
2. Supply the timed subscription deltas in `sub_stats_end` for the existing validator.
3. Use the same deltas for the rate and the strict eviction check.

### v2. Major. Bring-up can skip the first raw image at line 1062

The raw reader and the adapter each use a best-effort queue of depth two.
The raw reader can receive a bad first image that the adapter misses.
The adapter then gives the second image sequence 1. Design section 9 explains why this sequence cannot detect loss before the callback.
`ArrivalRecorder::find()` can select the second image from eight records.
If no stamp matches, lines 1069 and 1070 use the consumer clocks.

1. Keep the first raw image layout, stamp and receipt clocks at callback entry.
2. Check that image against the first adapter frame before passing Part B steps 7 and 8.
3. If the records disagree or the raw record is missing, fail the check.

### v3. Major. A restart can pass a steady window at line 1213

`FrameFanout::clear_queue` increments `frames_cleared` only when the queue holds a frame.
A stall after the consumer drains the queue can leave this counter at zero.
`StreamSession::run_stall_cycle` can restart the stream in a new epoch before the final status check.
With zero discards and zero transport loss, 885 pushes in 30 seconds still pass at 29.5 Hz.
The probe saves the epoch and state changes but ignores them in `verify_steady()`.

1. Compare `current_epoch` at both ends of each steady window.
2. Reject any observed departure from `kStreaming` during that window.
3. Keep the separate epoch 2 rule for the unplug check.

### v4. Minor. RTT polling can miss a 110 ms gap at line 1427

A frame at 0 ms and the next at 110 ms leave three unchanged polls at 30, 60 and 90 ms.
The 120 ms poll resets `changed_ns` before the maximum calculation. The probe reports 90 ms and passes its 100 ms check.
A long service call can also prevent polling.

1. Track frame admission times across service calls and pacing waits.
2. If polling limits the measurement, report its resolution and any gaps in observation.

### v5. Minor. Startup can set the steady callback peak at line 1183

The callback mean uses `before` at line 1141. The maximum uses `opened` at line 1305, before startup.
A 200 microsecond startup callback can set the reported peak even when every timed callback takes 30 microseconds or less.

1. Compare the end maximum with `before.callback_ns_max`.
2. If the maximum did not rise, report null for the timed peak.
3. Keep `source_callback_max_us` for the cumulative maximum.

### v6. Minor. The snapshot can omit callback time at line 495

`stable_stats()` checks that each receipt has an admission or discard.
In `frame_fanout.cpp`, `try_admit()` increments `frames_admitted` at line 404 and releases the queue lock.
Only then does `on_message()` call `record_callback_duration()` at line 365.
Both source reads can finish in that gap. The mean can count a frame without its duration.

1. Sample the source and subscription together between image callbacks on the existing executor.
2. Bound the wait for that snapshot on the probe thread.

### v7. Minor. Invalid modes can lose report flags or escape validation at line 326

An offline run with `--mode "" --attempt-id check` returned exit code 1 and an empty `attempt_id`.
The same early exception skips a later `--output`.
The command `--mode bad --mode feed --help` returned exit code 0.
The second value overwrites the first before line 352 checks it.

1. Collect the report flags before reporting a mode error.
2. Validate each explicit mode before ROS startup.
3. Use the ROS fallback only when the caller omits `--mode`.

### v8. Minor. Invalid UTF-8 breaks JSON at line 86

The writer escapes quotes, backslashes and control characters. It copies other bytes without checking UTF-8.
I ran `--mode bad` with attempt ID bytes `0x61 0xff`. The JSON decoder rejected byte 16.
Paths and driver errors use the same encoder.

1. Check UTF-8 before copying multibyte sequences.
2. Replace malformed sequences with a valid JSON escape in failure reports.
3. Reject malformed identifiers and preserve valid UTF-8.

## Disposition checks

`fixes.md` lists 28 fixes and no duplicates or rejections.
The table covers every ID from the three initial reviews.

| Initial IDs | Result | Checkpoint evidence |
| --- | --- | --- |
| x1, g7 | Incomplete, v1 | Lines 1153 to 1169 separate startup only in the local rate. Lines 1582 to 1592 drain startup before the wedge timer. |
| x2 | Incomplete, v2 | Lines 1036 and 1089 detect adapter discards and evictions. The raw record can still refer to a later image. |
| x3, c4 | Verified | Lines 686 to 689 and 744 to 757 allow the FrameStart selection and count and refuse corrections. Lines 2168 and 2169 report them. |
| x4 | Incomplete, v4 | Lines 1444 to 1476 pace calls and check the epoch and span. The gap check can undercount silence. |
| x5 | Verified | Lines 254 to 261 and 1915 to 1938 signal early executor exit and propagate the spin error after the join. |
| x6, c1 | Verified | Lines 1279 to 1297 and 2157 to 2158 select the unplug check above 30 s. It requires outage within 400 ms, epoch 2, an open feed and final streaming. |
| x7 | Verified | Lines 1556 to 1573 bound retries to 300 s and accept only `kStreamWedged` at the original epoch. |
| x8 | Verified | Lines 1711 to 1716 and 1800 to 1805 require one ordered start and stop per run. The driver logs both at lines 1642 and 1661 of `vimbax_camera_node.cpp`. |
| x9, c5 | Verified | Lines 515 to 550 time worker polls. Lines 1301 to 1308 separate initial discovery, the probe poll and the worker wait. |
| x10 | Incomplete, v5 | Lines 1181 to 1185 suppress an unchanged prior peak but still count a new startup peak. |
| c2, g2 | Verified | Lines 361 to 418 load eight profile values. The 30 Hz file selects 69.71556 Hz for load and 69.7 Hz for RTT. RTT also accepts 69.71556 Hz. |
| c3 | Verified | Lines 2182 to 2201 record the RMW name, both receive buffer values and comparisons with 8388608. |
| c6, g9 | Incomplete, v7 | A single nonempty invalid mode preserves later flags. The empty and repeated cases still fail the contract. |
| c7, g8 | Verified | Line 2090 saves recovery data before shutdown. Lines 1950, 2019, 2073, 2092 and 2171 allow restoration after a confirmed stop despite reconciliation errors. |
| c8, c9 | Verified | Probe lines 4 to 7 mark the temporary file and give the copyright. CMake line 168 has 80 characters. |
| g1 | Verified | Lines 773 to 790 and 1946 to 1952 save and restore `TriggerSelector` around status calls. The driver changes it in `vimbax_camera.cpp` lines 1452 to 1473. |
| g3 | Admission counts verified, v6 | Lines 488 to 501 retry inconsistent admission counts. Callback timing can still lag. |
| g4 | Incomplete, v3 | Lines 1212 to 1216 require zero clears, final streaming and a present zero transport loss count. |
| g5, g6 | Verified | Lines 2126 to 2128 allow the graph checks before a match failure. Line 930 requires a successful open and stop for step 9. |

## Architecture and limits

| Check | Result |
| --- | --- |
| Construction | Lines 2205 to 2216 create one node, a probe gateway and an `AsyncParametersClient`. Lines 2108 to 2140 create the controller gateways, source and primary controller before the single executor spins. |
| Binding | Line 2211 binds the probe gateway once. Each worker binds its own gateway at line 2032. Load creates both gateways before spin and starts the second controller after the first stops. |
| Shutdown | Feed owners close or release feeds before controller shutdown. Lines 2036 to 2045 check status while replies can arrive. Lines 1931 to 1938 cancel and join before controller, source, gateway and node destruction. Line 2234 shuts down ROS last. |
| Parameters | Lines 420 to 437 prefer CLI mode and duration. Dynamic typing accepts both `-p duration:=120` and `-p duration:=120.0`. The probe rejects negative and nonfinite durations. |
| Bring-up | Lines 1074 and 1084 require less than 2000.0 ms and at most 1 s of stamp skew. Finding v2 affects image identity. |
| Feed and load | Line 1307 sets capacity 4 for all three windows. Feed runs at least 30.0 s at 29 to 31 Hz. Load runs 30.0 s at 69.71556 Hz and accepts 69 to 70.5 Hz. Recovery runs 10 s at 29 to 31 Hz. |
| Counters | Lines 1100 to 1117 use the real `discarded_layout`, `discarded_stamp_basis`, `discarded_admission` and subscription fields. Discovery allows at most 5000 ms. Finding v1 affects the strict eviction ratio below 0.01. |
| Get image | Lines 1363 to 1413 check ten cold calls below 2000.0 ms and ten warm calls below 67.0 ms. Timing ends before the idle wait. Cold calls have at least 2 s between them. |
| RTT | Lines 1435 to 1513 time 50 stopped and 50 streaming reads. Streaming spans at least 1.0 s inside a window of at least 1.5 s. Rank 48 gives p95. The doubled median difference must exceed 10000000 ns to trigger Step 9a. |
| Operator modes | Lines 1984 to 2025 run `stamps` with a reliable depth-10 reader and no controller. Lines 1521 to 1610 keep one controller through wedge recovery and check 10 s at 29 to 31 Hz. |
| Build scope | The CMake diff adds only 12 lines for the temporary target and installation. The product diff contains no suppressions. Build-2 records 115 passing tests and zero new warnings. |
| JSON | Lines 51 to 115 preserve integer nanoseconds and map nonfinite doubles to null. An offline identifier with a quote, backslash, newline and tab survived JSON decoding. Finding v8 covers malformed input. |
