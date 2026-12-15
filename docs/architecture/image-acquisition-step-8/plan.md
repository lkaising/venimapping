# Step 8 Harness Plan

## 1. Goal and Scope

Design step 8 validates the image acquisition pipeline on real Alvium G1-130 VSWIR camera hardware through `AcquisitionController`.

Agent stages may write only two product files:

- `src/venimapping_camera/probes/camera_feed_probe.cpp`
- `src/venimapping_camera/CMakeLists.txt` (only the temporary `camera_feed_probe` executable target and its install line)

Every other source file, test file, package manifest, bring-up configuration file, and driver file stays read-only.

## 2. Pipeline and Stage Dependencies

The runner executes 16 planned stages in order:

1. `baseline` records compiler warnings at `base_commit`.
2. `implement` (`codex`, `gpt-6.3-astra`, `high`, 5400 s timeout) writes `camera_feed_probe.cpp`, adds the narrow verbatim-preserving CMake target and install block, and writes `implement-notes.md`.
3. `build-1` checks the isolated test environment, builds `venimapping_bringup` and `venimapping_camera`, runs all unit and bring-up tests (normalizing ament XML prefixes), checks 5x repeats and all 6 controller runtimes, checks no-ROS compilation and installed consumer builds, enforces the literal CMake rule, checks suppressions and warning multiplicity, verifies both overlays, and checks `--help` and offline invalid-mode probe exit.
4. `review-codex` (`codex`, C++ correctness/ownership/concurrency/lifecycle emphasis), `review-claude` (`claude`, complete 7-mode design coverage/maintainability/Step 9 readiness emphasis), and `review-gemini` (`gemini`, experimental validity/timing/counters/false-pass emphasis) run three blind reviews against a frozen product snapshot exported from `review_snapshot` with cleaned git metadata (`FETCH_HEAD` and reflogs removed) and tool-level isolation. Note that Codex `--sandbox workspace-write` restricts writes rather than arbitrary Linux reads, so snapshot export strips worktree references from the snapshot repo and prompt.
5. `fix` (`claude`, `claude-opus-5-5`) consolidates initial review findings, fixes valid defects with non-comment product edits, and writes unique ID-linked dispositions in `fixes.md`. If all three blind reviews report zero findings, the runner skips `fix` and skips `build-2`.
6. `build-2` verifies the consolidated code when `fix` changes product files.
7. `verify-review` (`codex`) always runs after initial review and consolidation to audit the code and dispositions.
8. `verify-fix` (`claude`) resolves any finding from `verify-review` and writes `verify-fixes.md`. If `verify-review` reports zero findings, the runner skips `verify-fix` and `build-3`.
9. `build-3` verifies changes from `verify-fix`.
10. `sanitize-1` runs ThreadSanitizer and AddressSanitizer on both controller test targets under `setarch x86_64 -R`.
11. `tidy-1` runs `scripts/tidy.sh check`.
12. `includes-1` runs the full `scripts/audit-includes.sh` verification (`Result: VERIFIED`, all standalone header checks, source checks, and clean full build). It enforces zero removable includes on Step 8 writable and modified files and records any pre-existing unmodified out-of-scope base findings transparently in `output/include-findings.md` and `output/report.md`.
13. `rig-1` runs pre-driver VmbC read-only verification (recording `GevSCPSPacketSize` and live `ExposureTime` increment metadata so first-open `GVSPAdjustPacketSize` line-time quantization within one increment is distinguished and logged without weakening drift checks), verifies no baseline drift on retries, captures the camera baseline, verifies the five XML-controlled extra features against `camera_settings.xml`, executes Bring-Up Part A (requiring assured-missing `/nonexistent.xml`, ordered failed-load log, and the strict Step 8 Step 11 rule), runs all five automated probe modes (`bringup`, `feed`, `load`, `get_image`, `rtt`), verifies 30 Hz restoration by the probe, terminates tracked probe and driver groups, restores the original camera baseline, and verifies zero drift via VmbC read-only post-check.
14. `report` renders `output/report.md` from verified on-disk stage results, all five raw probe JSON files, and cleanup evidence.

## 3. Repair Cascades and Late-Change Revalidation

Repair stages rotate across `claude`, `codex`, and `gemini` with persistent per-category budgets:

- `build`: `["repair", "build", "late-review"]` (budget `max_build_repairs = 4`, skipping `late-review` only before `verify-review`)
- `sanitize`: `["repair", "build", "late-review", "sanitize"]` (budget `max_sanitize_repairs = 2`)
- `tidy`: `["repair", "build", "late-review", "sanitize", "tidy"]` (budget `max_static_repairs = 3`)
- `includes`: `["repair", "build", "late-review", "sanitize", "tidy", "includes"]` (budget `max_static_repairs = 3`)
- `rig`: `["hw-repair", "build", "late-review", "sanitize", "tidy", "includes", "rig"]` (budget `max_hardware_repairs = 2`)

Every code-modifying repair after `verify-review` triggers an independent `late-review` reviewing the full product diff since `last_verified_commit` and excluding every tool that authored an unreviewed repair. The runner skips `late-review` only before `verify-review`, when an inner `late-review` has already verified the exact product files at `HEAD` (empty unreviewed diff), or when an `includes` failure produced a strictly `#include`-only diff across the entire unverified diff with zero CMake edits. If `late-review` reports any `blocking` or `major` defect, the runner charges the triggering repair budget and inserts a bounded follow-up repair cascade, or stops cleanly when that budget is exhausted.

## 4. Timeouts, Output Retries, and Finite Retry Ceilings

- `implement` timeout: `5400 s`
- Other agent stages: `3600 s`
- Build and tidy stages: `1800 s`, include audit: `2400 s`
- Per-mode probe timeouts: `bringup 60 s`, `feed 90 s`, `load 120 s`, `get_image 90 s`, `rtt 120 s`, `offline 30 s`
- Output retries: `output_retries = 1` for malformed output only. Scope violations, CMake rule failures, suppressions, forbidden edits, guard failures, and unresolved material defects stop immediately without retry.
- Finite ceilings across resumes: `max_quota_retries_per_stage = 6`, `max_transient_retries_per_stage = 4`, `max_interrupted_attempts_per_stage = 3`, `max_stage_attempts = 12`, `max_total_quota_hits = 18`.

## 5. Hardware Rules and Statistics Conventions

- All numeric limits live in `checks.LIMITS` and populate both prompt templates and validators.
- Bring-Up Part A step 11 requires finite readbacks differing from the profile under `0.001`. `AcquisitionFrameRate` uses strict `0.001` tolerance only. `ExposureTime` allows `0.001` or within one exact positive finite increment queried live via `FeatureFloatInfoGet` using exact decimal arithmetic.
- `bringup` validates all nine ordered Design section 10 Part B steps (using `AsyncParametersClient` on the single spinning node), `< 2000 ms` first frame, `|receipt - header.stamp| <= 1 s`, `ros_time` basis, and zero corrective writes.
- `feed` validates `>= 30 s` at `29-31 Hz`, raw start/end `FrameSourceStats` (`discarded_layout`, `discarded_stamp_basis`, `discarded_admission`) and `FrameSubscriptionStats` windows reconciled against real `FrameFanout::push_frame` push-delivery semantics (`evictions` and `frames_cleared` are subsets of `frames_delivered`), zero individual discards, non-null `transport_lost == 0`, strict `< 1%` evictions, and `<= 5000 ms` match time.
- `load` validates `>= 30 s` at `69.71556 Hz` (`69-70.5 Hz`) followed by `>= 10 s` at `30 Hz` (`29-31 Hz`) with separate counter windows and probe-verified `30 Hz` restoration.
- `get_image` validates 10 cold calls spaced `2 s` apart (`< 2000 ms`, `request_end_ns` before async `stream_stop` wait to `kIdle`) and 10 warm calls (`< 67 ms`) with contiguous indices, non-overlapping windows, and monotonically advancing counters.
- `rtt` validates 50 stopped and 50 streaming `PixelFormat` enum calls timed in integer nanoseconds inside an active `>= 1.0 s` (target `1.5 s`) 69.7 Hz streaming window, computing exact integer nanosecond medians, nearest-rank p95s, and the Step 9a trigger (`2 * streaming_med_ns - 2 * stopped_med_ns > 10000000 ns`, informational only).

## 6. Step 7 Gate Comparison

| Step 7 Gate | Step 8 Disposition | Reason |
| --- | --- | --- |
| `test-env` (`ROS_DOMAIN_ID != 0`, `LOCALHOST`) | Retained | Isolates ROS 2 tests and probe traffic to localhost |
| `bringup-tests` (7 config tests) | Added | Verifies read-only bring-up configuration before hardware use |
| `controller-cases` (59 exact) | Retained | Confirms controller tests remain unchanged and passing |
| `stress-cases` (22 required) | Retained | Confirms concurrency and stress suite remains green |
| `earlier-cases` (28 cases) | Retained | Confirms steps 2 to 4 suites remain green |
| `repeat` (5x controller targets) | Retained | Guards against flaky timing regressions |
| `controller-runtime` (`< 30.0 s` plain) | Retained | Enforces design step 7 plain runtime ceiling on all 6 runs |
| `no-ros` (`venimapping_camera_acquisition`) | Retained | Confirms core controller library remains ROS-free |
| `consumer` (`installed_consumer`) | Retained | Confirms public installed package surface stays intact |
| `header-scope` (comment-only header rule) | Omitted (replaced by writable scope) | Step 8 forbids editing any header file |
| `cmake` (optional `stream_recovery.cpp`) | Adapted (`cmake-step8`) | Preserves base verbatim and adds only temporary `camera_feed_probe` |
| `suppression` | Retained | Forbids compiler, tidy, and gtest suppressions before import |
| `warnings` (zero new warnings) | Retained | Enforces clean compilation with multiplicity preserved |
| `overlay-and-probe` | Added | Verifies both package overlays, assets, `--help`, and offline exit |
| `tsan` and `asan` | Retained | Confirms sanitizer cleanliness on controller targets |
| `tidy` and `includes` | Retained (scope-aware includes) | Enforces zero clang-tidy findings repo-wide and full verified include audit with zero in-scope removable includes |
| `rig` (live camera Part A + 5 modes) | Added | Executes Step 8 live hardware validation through the controller |
