# Step 8 blind review (Claude)

## Scope

This review covers snapshot commit `f2628f971de52eaea8c1630d3d3c649fe934db12`. It reads `src/venimapping_camera/probes/camera_feed_probe.cpp` and `src/venimapping_camera/CMakeLists.txt`. It compares them with design sections 4, 6, 8, 10, 11, and 13 and with the Step 8 plan. The review also reads the controller, frame source, gateway, and readback headers, `acquisition_profile.yaml`, and the driver gap log source.

The review ran no build, no test, and no probe. The session denied shell commands, so the review used only file reads and searches. It did not compare the snapshot with the run base commit.

## Result

The review found 3 major and 6 minor defects. It found no blocking defect.

| ID | Severity | Location | Summary |
| --- | --- | --- | --- |
| c1 | major | `camera_feed_probe.cpp:1440` | The 120 s unplug run always fails the 30 s feed rules, and its outage evidence is not in the JSON |
| c2 | major | `camera_feed_probe.cpp:375` | `load` and `rtt` fail at startup with `acquisition_profile.yaml` unless an undocumented rate override is given |
| c3 | major | `camera_feed_probe.cpp:389` | The RMW name and the `rmem` values go only to stdout, not to the JSON report |
| c4 | minor | `camera_feed_probe.cpp:563` | `corrective_writes` is a constant 0, not a measured count |
| c5 | minor | `camera_feed_probe.cpp:590` | `in_start_match_wait_ms` is a probe poll, not the controller match wait |
| c6 | minor | `camera_feed_probe.cpp:302` | An invalid `--mode` before `--output` writes no output file |
| c7 | minor | `camera_feed_probe.cpp:1387` | `load` drops `recovery_30hz` when the recovery shutdown fails |
| c8 | minor | `camera_feed_probe.cpp:4` | The file header has no copyright line and no temporary marker |
| c9 | minor | `CMakeLists.txt:168` | The new block label is 81 characters long, and the other labels are 80 |

## Findings

### c1. The unplug run cannot pass, and its evidence is not in the JSON

Design section 11 Tier 4 check 1 runs `mode:=feed` for 120 s with a 10 s cable pull. Its pass condition is `kOutage` within 400 ms of the last frame, epoch 2 after the reconnect, and an open feed.

1. `controlled` sends any `--duration` or `duration` value to `measure_feed`.
2. `Window::record` requires 29 to 31 Hz over the full window and unchanged `discarded_*` counters.
3. A 10 s outage in 120 s gives about 27 Hz. Frames that arrive before admission opens after the reconnect also change `discarded_admission`.
4. `consume` prints the outage latency and the epoch changes only to stdout.

The JSON verdict is therefore always `passed: false` for the unplug check, and the JSON has no Tier 4 evidence. For a duration above 30 s, record the outage latency, the epochs, and the feed state in the JSON. Then evaluate the Tier 4 conditions instead of the 30 s rate rule.

### c2. The rate default for `load` and `rtt` has no effect with the profile file

`read_options` sets the default of `profile.acquisition_frame_rate` from the mode. A ROS default applies only when no parameter file sets the key. `acquisition_profile.yaml` sets 30.0, so the check at line 379 fails for `rtt` in every run. It also fails for `load` without `-p profile.acquisition_frame_rate:=69.71556`. The `--help` text names no override.

The literal checks for 1296, 1032, 4999.455, and Mono8 copy the file. So the probe runs on built-in values when `--params-file` is missing, and it rejects any valid edit to the file. Set the `load` and `rtt` rate from the mode after the file loads. Compare the other values with the loaded file.

### c3. Host data is missing from the JSON report

Design section 10 "Host check" and section 11 Tier 3 item 1 require the probe report to show the RMW and any `rmem` value below 8388608. `host_check` writes one stdout line and adds no field to `Report::data`. The plan report stage reads the raw probe JSON files, so it cannot show this data. Add `rmw_implementation`, `rmem_max`, `rmem_default`, and a below-limit flag to the JSON.

### c4. `corrective_writes` is not evidence

`Bringup::check_profile` sets `corrective_writes` to 0 before any readback. The controller start sequence in step 7 runs its own readback and can write corrections, and no code counts those writes. A counting `CameraGateway` decorator around the controller gateway can supply a real count.

### c5. The match wait field has a misleading name

`check_start`, `measure_feed`, `with_drain`, and `wedge` poll `matched_publishers()` on the probe thread before `feed_open`. They store the result as `in_start_match_wait_ms`. The controller match wait that Tier 3 note 3 names is not measured. Rename the field or record a measured controller value.

### c6. The offline failure report can miss the output file

`parse_cli` validates `--mode` inside the flag loop. With `--mode bad --output out.json`, the throw comes before the loop reads `--output`. `Report::finish` then prints the JSON to stdout and writes no file. Parse all flags first, then validate the mode.

### c7. The 30 Hz recovery data can drop out of the report

In `load`, the return at line 1387 comes before line 1390 stores `recovery_data`. A failed recovery shutdown therefore removes `recovery_30hz` from the JSON, also after a passing 10 s window. Store the object before the shutdown result decides the return.

### c8. The file header does not follow the package convention

The other package files that this review read have the project copyright line in the header block. `camera_gateway_probe.cpp:4` also marks that probe as temporary. Design section 12 lists `camera_feed_probe.cpp` as temporary. The new header block has neither item.

### c9. The CMake block label is one character too long

Each labeled block uses an 80-character `# --- name ---` rule, for example lines 21, 29, 42, and 180. Line 168 has one extra dash.

## Items that the review checked and accepted

1. All seven modes exist and dispatch from `run_node` and `controlled`. `stamps` uses no controller, as section 11 requires.
2. `parse_cli` handles each of the eight flags. It fails before `rclcpp::init` on an invalid `--mode` and when neither `--mode` nor `--ros-args` is given.
3. `duration` uses `dynamic_typing`, so `-p duration:=120` and `-p duration:=120.0` both load without `InvalidParameterTypeException`. The probe does not declare `use_sim_time` again.
4. The start order and the stop order follow design section 6. Each `shutdown_phase` call runs while the executor spins.
5. `bringup` runs the nine Part B steps in order. It uses `support::read_profile` and `support::profile_differences` with no corrective write before step 7, and a 2000 ms first-frame limit.
6. `get_image` makes 10 cold calls under 2000 ms and 10 warm calls under 67 ms. It takes `request_end_ns` before the wait for `kIdle`.
7. `rtt` times 50 stopped calls and 50 streaming calls in integer nanoseconds. It uses index 47 for the nearest-rank p95 and `2 * streaming - 2 * stopped > 10000000` for the Step 9a trigger.
8. `stamps` follows the section 11 gap rules. It handles shared end points, lines outside the interval I, and the inconclusive cases for both conditions.
9. `wedge` keeps one controller, calls `feed_open` every 2 s, logs `status()` every 1 s, and checks the epoch and rate after recovery.
10. `load` and `rtt` restore 30 Hz and read the rate back. The CMake block adds only the `camera_feed_probe` target and its install line. Neither file has a suppression.
