# Step 8 camera feed probe review

I found eight major defects and two minor defects in `src/venimapping_camera/probes/camera_feed_probe.cpp`.
The review covers commit `f2628f971de52eaea8c1630d3d3c649fe934db12` against base `d5539bbcdc085b99370922ca565ac4ab372a8c89`.
I used the frozen source, the design, the Step 8 plan and the local driver and ROS 2 Jazzy sources.
I did not start the driver or access the camera.
The numeric examples show possible outcomes from the code.

## Findings

### x1 Startup frames inflate the feed and load rates

Major | Line 731

Design section 4 records frames before the `stream_start` reply. In `frame_fanout.cpp`, `push_frame` increments `frames_delivered` on every push, including pushes during `feed_open`. Line 731 starts the timer after `feed_open`, but line 658 divides all pushes by that shorter interval. With 869 pushes in 30 seconds and three earlier pushes, 28.97 Hz becomes 29.07 Hz. The same bias affects both load phases.

1. Sample source and subscription counters at the start and end of the same timed interval.
2. Use their differences for the rate and loss checks.
3. Report startup counters separately.

### x2 Bring-up can accept a later frame as the first raw image

Major | Line 601

Design section 10 requires the first raw image for steps 7 and 8. `FrameFanout` assigns each image a sequence before it checks the stamp and layout. If it rejects sequence 1 for a bad stamp, sequence 2 can pass line 619. The four-slot queue can also evict the first frame before `feed_open` returns. Lines 603 and 604 time the consumer after the reply, so the receipt time includes queue delay.

1. Record the first raw image metadata and both receipt clocks at callback entry.
2. Fail if a discard or eviction prevents verification of that image.

### x3 Bring-up reports zero corrective writes without observing controller writes

Major | Line 563

The probe sets `corrective_writes` to zero before its own readback. The controller repeats readback during `feed_open`. If a value changes between reads, `StreamSession::correct_profile` can write it and verify the correction. The probe then passes Part B with a false zero. The Step 8 plan requires zero corrective writes.

1. Guard the controller gateway in bring-up mode.
2. Allow the `FrameStart` selector write.
3. Count each attempted corrective write.
4. Fail before the gateway sends it.

### x4 The RTT check can pass without image callbacks during the timed calls

Major | Line 861

Line 861 runs all 50 calls together. Line 862 waits out the rest of the 1.5-second window. A 150 ms image gap can cover all calls without reaching the 250 ms silence threshold. Then 94 frames in the remaining 1.35 seconds give 62.67 Hz across the window. Line 870 accepts this result. Step 9a can therefore use a median that omits image processing load.

1. Space the 50 calls across the active window.
2. Check frame progress across the calls.
3. Verify that the stream stays in one epoch.
4. Keep pacing waits outside each call timer.

### x5 A failed executor can leave the wedge check running indefinitely

Major | Line 1238

The `spin` thread saves its exception and sets `finished`. After startup, the main thread reads the exception only when the operation returns. If `spin` fails in `kWedged`, the worker cannot receive `connection_status` replies. The loop at line 913 keeps retrying `feed_open`. No retry can clear the wedge without executor replies. The probe cannot reach shutdown or report the executor error on its own.

1. Expose executor completion to the mode loops and waits.
2. On unexpected completion, leave the loop through the cleanup path.
3. Report the `spin` exception after the join.

### x6 The 120-second unplug check rejects correct recovery

Major | Line 1440

Section 11 specifies a 10-second unplug during a 120-second feed. Even immediate recovery gives about 3300 frames at 30 Hz. Line 671 rejects the resulting 27.5 Hz. Reconnect can also cause admission discards. Lines 706 through 719 only print outage timing and epoch changes. The verdict ignores the 400 ms limit and the return of epoch 2 on the same feed.

1. Select a separate verdict for the operator unplug check.
2. Verify the outage delay, the open feed and epoch 2 after reconnect.
3. Keep the ordinary feed limits for continuous runs.

### x7 Wedge retries hide a failed first open after recovery

Major | Line 917

Section 11 requires the next `feed_open` to succeed after the confirmation stop clears `kWedged`. The loop retries every error. For example, the first open can return `kProfileMismatch` after recovery. A later successful open and 10 seconds of frames then pass the check. Persistent errors also keep the loop running.

1. Retry only while the original wedge persists.
2. Fail on a new start error or a new failed epoch.
3. Bound the wait for operator recovery.

### x8 An unrelated driver log can pass the 30 Hz stamp check

Major | Line 1058

Any timestamp in the file sets `timestamped`. A previous run can therefore supply a valid log with no lines in either current interval. Lines 1118 through 1121 compare source timestamps with local receipt times only. With regular device stamps, line 1162 can pass condition 1 without driver evidence for this run. Section 11 requires comparable log times.

1. Check each run against the driver timestamps for `Stream started` and `Stream stopped`.
2. If the log lacks coverage or uses another clock, report an inconclusive result.

### x9 The reported start match wait measures a separate poll

Minor | Line 727

The probe fills `in_start_match_wait_ms` before it calls `feed_open`. `StreamSession::wait_for_match` runs later, after profile readback and any corrections. A publisher can disappear during readback. The probe then reports near zero even if the worker waits hundreds of milliseconds. Lines 590, 745 and 897 use the same separate poll. Section 11 distinguishes this wait from initial discovery.

1. Time the worker calls to `matched_publishers` through a forwarding `FrameSource` in the probe.
2. Keep the initial five-second discovery measurement separate.

### x10 The recovery callback maximum can come from the high-rate phase

Minor | Line 667

Both load controllers use the same source. `FrameFanout` only raises `callback_ns_max`. If the first phase peaks at 200 microseconds and recovery peaks at 30, the recovery report still shows 200. Its mean covers only recovery. The Step 8 plan calls for separate counter windows.

1. Label the raw source maximum as cumulative.
2. If the maximum does not increase, mark the recovery peak as unknown.

## Checks that passed source review

- The probe creates one `camera_feed_probe` node and uses one `SingleThreadedExecutor`. The main thread waits for `AsyncParametersClient` replies.
- The probe creates both load gateways before spin. Each worker binds its own gateway once through `start(WorkerInit)` after spin starts.
- The drain thread owns all feed pulls during warm `get_image` calls and streaming RTT calls. Its join precedes feed destruction on normal and exception paths.
- The probe blocks SIGINT and SIGTERM before ROS startup. The polling loops check pending signals while ROS can still deliver stop replies.
- On normal shutdown, the controller joins its worker before executor cancellation. The probe joins the executor before it destroys the controllers, source, gateways and node.
- The probe times ten cold calls before their idle waits. It applies strict limits of 2000 ms for cold calls and 67 ms for ten warm calls.
- The RTT code uses sorted samples 25 and 26 for the median and sample 48 for p95. It compares twice the median difference with 10000000 ns.
- The CMake diff adds 12 lines for the temporary target and its installation. The product diff removes no CMake lines and adds no suppressions.
