# ------------------------------------------------------------------------------
#  Filename: report.py
#
#  Purpose:  Generates output/report.md for design step 8 directly from the
#            machine-readable stage results, raw probe JSON artifacts, and
#            verified camera cleanup evidence on disk. Fails closed: never
#            awards real hardware PASS without verified artifacts and cleanup.
#
#  Usage:    report.render(state, settings, out)
#
#  Copyright (C) 2026 Logan Kaising.  All rights reserved.
# ------------------------------------------------------------------------------

from __future__ import annotations

import json
from pathlib import Path

REQUIRED_MODES = ("bringup", "feed", "load", "get_image", "rtt")


def _latest_of_kind(state: dict, kind: str) -> dict | None:
    found = None
    for sid in state.get("order", []):
        stage = state["stages"].get(sid)
        if stage and stage.get("kind") == kind and stage.get("status") in ("done", "failed"):
            found = stage
    return found


def _fmt_float(value: object, digits: int = 3) -> str:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return f"{float(value):.{digits}f}"
    return str(value)


def _load_rig_evidence(state: dict, rig_stage: dict | None) -> tuple[dict, list[str]]:
    """Loads results.json, all 5 probe JSON files, and cleanup evidence from disk.
    Returns (data, missing_or_invalid_evidence_reasons)."""
    if not rig_stage:
        return {}, ["no hardware rig stage ran"]
    result = dict(rig_stage.get("result") or {})
    missing: list[str] = []
    log_dir = result.get("log_dir")
    worktree = state.get("worktree")
    if not worktree or not log_dir:
        missing.append("missing worktree or rig log_dir provenance")
        return result, missing

    log_root = Path(worktree) / log_dir
    res_path = log_root / "results.json"
    if not res_path.is_file():
        missing.append(f"missing {log_dir}/results.json")
    else:
        try:
            loaded = json.loads(res_path.read_text())
            if isinstance(loaded, dict):
                result.update(loaded)
            else:
                missing.append(f"corrupt {log_dir}/results.json")
        except json.JSONDecodeError:
            missing.append(f"invalid JSON in {log_dir}/results.json")

    for mode in REQUIRED_MODES:
        pfile = log_root / f"probe-{mode}.json"
        if not pfile.is_file():
            missing.append(f"missing {log_dir}/probe-{mode}.json")
        else:
            try:
                pdata = json.loads(pfile.read_text())
                if not isinstance(pdata, dict) or pdata.get("passed") is not True:
                    missing.append(f"{log_dir}/probe-{mode}.json did not pass")
            except json.JSONDecodeError:
                missing.append(f"invalid JSON in {log_dir}/probe-{mode}.json")

    cleanups = sorted(log_root.glob("cleanup-*/camera-cleanup.json"))
    if not cleanups:
        missing.append(f"missing camera cleanup evidence under {log_dir}/cleanup-*/")
    else:
        try:
            cdata = json.loads(cleanups[-1].read_text())
            result["cleanup"] = cdata
            if cdata.get("errors"):
                missing.append(f"camera cleanup recorded errors: {cdata['errors']}")
            if cdata.get("driver_pids_left"):
                missing.append(f"camera cleanup left drivers: {cdata['driver_pids_left']}")
        except json.JSONDecodeError:
            missing.append(f"invalid JSON in {cleanups[-1].name}")

    return result, missing


def render(state: dict, settings: dict, out: str) -> str:
    """Renders the Step 8 markdown report from machine-readable state and disk artifacts."""
    lines: list[str] = []
    rig_stage = _latest_of_kind(state, "rig")
    rig_data, evidence_gaps = _load_rig_evidence(state, rig_stage)
    provenance = rig_data.get("provenance") or (rig_data.get("facts") or {}).get("provenance") or {}
    simulated = bool(
        provenance.get("simulated")
        or settings.get("env_path_prepend")
        or settings.get("dryrun")
    )
    rig_passed = bool(
        rig_stage
        and rig_stage.get("status") == "done"
        and rig_data.get("passed") is True
        and not evidence_gaps
    )

    lines.append("# Step 8 Report: Hardware Validation Through the Controller")
    lines.append("")
    if simulated:
        lines.append(
            "> **SIMULATED DRY RUN**: This report was produced with fake tools/camera "
            "and does NOT constitute real hardware validation."
        )
        lines.append("")
    elif not rig_passed:
        lines.append(
            "> **HARDWARE VALIDATION NOT PASSED**: The hardware rig stage or its "
            "on-disk artifact/cleanup verification did not pass. Do not treat Step 8 as complete."
        )
        lines.append("")

    # --- 1. Run Overview ---
    lines.append("## 1. Run Overview")
    lines.append("")
    lines.append(f"- Branch: `{settings.get('branch', '')}`")
    lines.append(f"- Base commit: `{state.get('base_commit', '')}`")
    lines.append(f"- Frozen blind-review snapshot: `{state.get('review_snapshot', 'none')}`")
    if provenance:
        lines.append(f"- Verified product commit: `{provenance.get('product_commit', 'unknown')}`")
        lines.append(f"- Verified `camera_feed_probe` SHA-256: `{provenance.get('probe_sha256', 'unknown')}`")
    last_cp = state.get("last_checkpoint") or {}
    lines.append(
        f"- Last checkpoint: `{last_cp.get('stage', 'none')}` (`{last_cp.get('commit', 'none')}`)"
    )
    outcome_label = (
        "SIMULATED PASS"
        if (simulated and rig_passed)
        else ("PASS" if rig_passed else "FAIL / INCOMPLETE")
    )
    lines.append(f"- Hardware rig outcome: `{outcome_label}`")
    if evidence_gaps:
        lines.append(f"- Unverified or missing hardware evidence: `{'; '.join(evidence_gaps)}`")
    repairs = state.get("repairs") or {}
    lines.append(
        f"- Repair rounds used: build={repairs.get('build', 0)}, "
        f"sanitize={repairs.get('sanitize', 0)}, "
        f"static={repairs.get('static', 0)}, "
        f"hardware={repairs.get('hardware', 0)}"
    )
    lines.append("")

    # --- 2. Stage Timeline ---
    lines.append("## 2. Stage Execution Summary")
    lines.append("")
    lines.append("| Stage | Tool | Status | Attempts | Commit |")
    lines.append("| --- | --- | --- | ---: | --- |")
    for sid in state.get("order", []):
        stage = state["stages"][sid]
        attempts = stage.get("attempts") or []
        acct = ""
        if attempts and attempts[-1].get("account"):
            acct = f" ({attempts[-1]['account']})"
        commit = (stage.get("commit") or "-")[:11]
        lines.append(
            f"| `{sid}` | `{stage['tool']}{acct}` | `{stage['status']}` | {len(attempts)} | `{commit}` |"
        )
    lines.append("")

    # --- 3. Reviews and Remediation ---
    lines.append("## 3. Review Findings and Remediation")
    lines.append("")
    lines.append("| Review Stage | Tool | Snapshot | Findings | Blocking | Major | Minor |")
    lines.append("| --- | --- | --- | ---: | ---: | ---: | ---: |")
    for sid in state.get("order", []):
        stage = state["stages"][sid]
        if stage["kind"] not in (
            "review-codex",
            "review-claude",
            "review-gemini",
            "verify-review",
            "late-review",
        ):
            continue
        attempts = stage.get("attempts") or []
        last = attempts[-1] if attempts else {}
        findings = (
            (stage.get("result") or {}).get("findings")
            or (last.get("result") or {}).get("findings")
            or []
        )
        b = sum(1 for f in findings if str(f.get("severity")).lower() == "blocking")
        m = sum(1 for f in findings if str(f.get("severity")).lower() == "major")
        n = sum(1 for f in findings if str(f.get("severity")).lower() == "minor")
        snap = (last.get("snapshot_commit") or last.get("start_commit") or "-")[:11]
        lines.append(
            f"| `{sid}` | `{stage['tool']}` | `{snap}` | {len(findings)} | {b} | {m} | {n} |"
        )
    lines.append("")
    for fix_id, fname in (("fix", f"{out}/fixes.md"), ("verify-fix", f"{out}/verify-fixes.md")):
        fstage = state["stages"].get(fix_id)
        if fstage:
            lines.append(f"- `{fix_id}`: status `{fstage['status']}`, log `{fname}`")
    lines.append("")

    # --- 4. Build, Test, Sanitizer, and Static Gates ---
    lines.append("## 4. Build, Test, Sanitizer, and Static Gates")
    lines.append("")
    build_stage = _latest_of_kind(state, "build")
    if build_stage and build_stage.get("result"):
        bres = build_stage["result"]
        lines.append(f"- Latest build stage: `{build_stage['id']}` (`{'PASS' if bres.get('passed') else 'FAIL'}`)")
        rt = bres.get("controller_runtime") or {}
        if rt:
            lines.append(
                f"- `test_acquisition_controller` max plain runtime: "
                f"`{_fmt_float(rt.get('max_s'))} s` (limit `< {_fmt_float(rt.get('limit_s'), 1)} s`)"
            )
        lines.append("")
        lines.append("| Check | Status | Detail |")
        lines.append("| --- | --- | --- |")
        for chk in bres.get("checks") or []:
            lines.append(
                f"| `{chk['id']}` | `{'PASS' if chk['passed'] else 'FAIL'}` | {chk['detail']} |"
            )
        lines.append("")
    san_stage = _latest_of_kind(state, "sanitize")
    if san_stage and san_stage.get("result"):
        sres = san_stage["result"]
        lines.append(f"- Latest sanitize stage: `{san_stage['id']}` (`{'PASS' if sres.get('passed') else 'FAIL'}`)")
        for sname in ("tsan", "asan"):
            sdata = sres.get(sname) or {}
            if sdata:
                lines.append(f"  - `{sname}` times (informational): `{sdata.get('times')}`")
    for gate_kind in ("tidy", "includes"):
        gstage = _latest_of_kind(state, gate_kind)
        if gstage and gstage.get("result"):
            gres = gstage["result"]
            lines.append(
                f"- Latest `{gate_kind}` stage: `{gstage['id']}` (`{'PASS' if gres.get('passed') else 'FAIL'}`): {gres.get('detail', '')}"
            )
            oos = gres.get("out_of_scope_findings") or []
            if oos:
                lines.append(
                    f"  - Pre-existing unmodified out-of-scope base findings ({len(oos)}): "
                    + ", ".join(
                        f"`{item.get('file')}:{item.get('line')}` (`{item.get('directive')}`)"
                        for item in oos
                    )
                )
    lines.append("")

    # --- 5. Hardware Rig Validation ---
    lines.append("## 5. Hardware Rig Validation")
    lines.append("")
    if not rig_stage:
        lines.append("No hardware rig stage ran.")
        lines.append("")
    else:
        log_dir = rig_data.get("log_dir") or ""
        facts = rig_data.get("facts") or {}
        lines.append(f"- Rig stage: `{rig_stage['id']}` (`{outcome_label}`)")
        lines.append(f"- Attempt ID: `{facts.get('attempt_id', 'unknown')}`")
        lines.append(f"- Artifact directory: `{log_dir}`")
        lines.append("")

        lines.append("### 5.1 Bring-Up Part A and Step 11")
        lines.append("")
        init_waits = rig_data.get("init_waits") or {}
        if init_waits:
            lines.append("| Driver Launch | Status | Init Seconds | Limit (s) |")
            lines.append("| --- | ---: | ---: | ---: |")
            for name, wait in init_waits.items():
                lines.append(
                    f"| `{name}` | {wait.get('status')} | {wait.get('seconds')} | {wait.get('limit_s')} |"
                )
            lines.append("")
        step11 = facts.get("part_a_step11") or {}
        if step11:
            lines.append("| Feature | Requested | Readback | Abs Diff | Live Inc | Rounding Used | Result |")
            lines.append("| --- | ---: | ---: | ---: | ---: | --- | --- |")
            for fname, entry in step11.items():
                inc_str = (
                    str(entry.get("inc_value"))
                    if entry.get("inc_available")
                    else ("n/a" if "inc_available" in entry else "strict 0.001")
                )
                lines.append(
                    f"| `{fname}` | {entry.get('requested')} | {entry.get('readback')} | "
                    f"{_fmt_float(entry.get('abs_diff'), 6)} | {inc_str} | "
                    f"{entry.get('rounding_used')} | `{'PASS' if entry.get('ok') else 'FAIL'}` |"
                )
            lines.append("")

        lines.append("### 5.2 Automated Hardware Modes")
        lines.append("")
        modes = rig_data.get("modes") or facts.get("modes") or {}
        if modes:
            lines.append("| Mode | Raw Artifact | Key Metrics |")
            lines.append("| --- | --- | --- |")
            if "bringup" in modes:
                m = modes["bringup"]
                lines.append(
                    f"| `bringup` | `{log_dir}/{m.get('json_file', 'probe-bringup.json')}` | "
                    f"9/9 Part B steps, corrective_writes={m.get('corrective_writes')}, "
                    f"first_frame={_fmt_float(m.get('first_frame_wait_ms'), 2)} ms, "
                    f"match={_fmt_float(m.get('match_time_ms'), 2)} ms, "
                    f"callback_max={_fmt_float(m.get('callback_max_us'), 1)} us |"
                )
            if "feed" in modes:
                m = modes["feed"]
                lines.append(
                    f"| `feed` | `{log_dir}/{m.get('json_file', 'probe-feed.json')}` | "
                    f"{m.get('frames_delivered')} frames / {_fmt_float(m.get('duration_s'), 2)} s = "
                    f"{_fmt_float(m.get('measured_rate_hz'), 2)} Hz, discards={m.get('discards')}, "
                    f"transport_lost={m.get('transport_lost')}, evictions={m.get('queue_evictions')}, "
                    f"match={_fmt_float(m.get('match_time_ms'), 2)} ms "
                    f"(in_start={_fmt_float(m.get('in_start_match_wait_ms'), 2)} ms), "
                    f"cb_mean={_fmt_float(m.get('callback_mean_us'), 1)} us, "
                    f"cb_max={_fmt_float(m.get('callback_max_us'), 1)} us |"
                )
            if "load" in modes:
                m = modes["load"]
                hr = m.get("high_rate") or m
                rc = m.get("recovery_30hz") or {}
                lines.append(
                    f"| `load` | `{log_dir}/{m.get('json_file', 'probe-load.json')}` | "
                    f"high: {hr.get('frames_delivered')} / {_fmt_float(hr.get('duration_s'), 2)} s = "
                    f"{_fmt_float(hr.get('measured_rate_hz'), 2)} Hz "
                    f"(discards={hr.get('discards')}, lost={hr.get('transport_lost')}, "
                    f"evictions={hr.get('queue_evictions')}, "
                    f"cb_mean={_fmt_float(hr.get('callback_mean_us'), 1)} us, "
                    f"cb_max={_fmt_float(hr.get('callback_max_us'), 1)} us, "
                    f"match={_fmt_float(hr.get('match_time_ms'), 2)} ms); "
                    f"30 Hz recovery: {rc.get('frames_delivered', '-')} / {_fmt_float(rc.get('duration_s'), 2)} s = "
                    f"{_fmt_float(rc.get('measured_rate_hz'), 2)} Hz "
                    f"(discards={rc.get('discards', '-')}, evictions={rc.get('queue_evictions', '-')}) |"
                )
            if "get_image" in modes:
                m = modes["get_image"]
                cold = m.get("cold") or {}
                warm = m.get("warm") or {}
                lines.append(
                    f"| `get_image` | `{log_dir}/{m.get('json_file', 'probe-get_image.json')}` | "
                    f"cold med={_fmt_float(cold.get('median_ms'), 2)} / p95={_fmt_float(cold.get('p95_ms'), 2)} / max={_fmt_float(cold.get('max_ms'), 2)} ms; "
                    f"warm med={_fmt_float(warm.get('median_ms'), 2)} / p95={_fmt_float(warm.get('p95_ms'), 2)} / max={_fmt_float(warm.get('max_ms'), 2)} ms |"
                )
            if "rtt" in modes:
                m = modes["rtt"]
                st = m.get("stopped") or {}
                sm = m.get("streaming") or {}
                lines.append(
                    f"| `rtt` | `{log_dir}/{m.get('json_file', 'probe-rtt.json')}` | "
                    f"stopped med={_fmt_float(st.get('median_ms'), 3)} / p95={_fmt_float(st.get('p95_ms'), 3)} ms; "
                    f"streaming med={_fmt_float(sm.get('median_ms'), 3)} / p95={_fmt_float(sm.get('p95_ms'), 3)} ms; "
                    f"delta={_fmt_float(m.get('median_delta_ms'), 3)} ms |"
                )
            lines.append("")
            if "rtt" in modes:
                m = modes["rtt"]
                triggered = bool(m.get("step_9a_triggered"))
                lines.append(
                    f"- **Step 9a Trigger** (`streaming_median - stopped_median > 5.0 ms`, informational only): "
                    f"`{'TRIGGERED' if triggered else 'NOT TRIGGERED'}` "
                    f"(delta `{_fmt_float(m.get('median_delta_ms'), 3)} ms`)"
                )
                lines.append("")
        else:
            lines.append(f"Rig detail: {rig_data.get('detail', 'no mode summaries recorded')}")
            lines.append("")

        host = rig_data.get("host_network") or facts.get("host_network") or {}
        if host:
            lines.append("### 5.3 Host RMW and Socket Buffers")
            lines.append("")
            lines.append(f"- `RMW_IMPLEMENTATION`: `{host.get('rmw_implementation')}`")
            lines.append(f"- `ROS_DOMAIN_ID`: `{host.get('ros_domain_id')}`")
            lines.append(f"- `ROS_AUTOMATIC_DISCOVERY_RANGE`: `{host.get('ros_automatic_discovery_range')}`")
            lines.append(f"- `net.core.rmem_max`: `{host.get('net.core.rmem_max')}`")
            lines.append(f"- `net.core.rmem_default`: `{host.get('net.core.rmem_default')}`")
            lines.append("")

        lines.append("### 5.4 Camera Baseline and Restoration")
        lines.append("")
        baseline = state.get("baseline") or {}
        if baseline:
            lines.append(f"- Captured baseline: `{json.dumps(baseline, sort_keys=True)}`")
            if baseline.get("AcquisitionFrameRateEnable") is False:
                lines.append(
                    "- Note: `AcquisitionFrameRateEnable` started `false`; `AcquisitionFrameRate` "
                    "was read-only derived and was not written during restoration."
                )
        cleanup = rig_data.get("cleanup") or {}
        if cleanup:
            lines.append(f"- Cleanup mutation reasons: `{cleanup.get('mutation_reasons')}`")
            vmbc_notes = cleanup.get("vmbc_post_notes") or []
            if vmbc_notes:
                for note in vmbc_notes:
                    lines.append(f"- VmbC note: {note}")
            lines.append(f"- Restore report: `{json.dumps(cleanup.get('restore'), sort_keys=True)}`")
            lines.append(f"- Drivers left after cleanup: `{cleanup.get('driver_pids_left')}`")
            if cleanup.get("vmbc_post_check"):
                vpost = cleanup["vmbc_post_check"]
                lines.append(f"- Post-cleanup VmbC read-only verification: `ok={vpost.get('ok')}`")
        lines.append("")

    # --- 6. Remaining Step 9 Operator-Assisted Work ---
    lines.append("## 6. Remaining Step 9 Operator-Assisted Work")
    lines.append("")
    lines.append("The following exercises are outside automated Step 8 and remain for Step 9 with Logan at the hardware:")
    lines.append("")
    lines.append("- Unplug check (`camera_feed_probe --mode feed --duration 120` or `camera_feed_probe --ros-args -p mode:=feed -p duration:=120`, pull PoE cable 10 s after 20 s, verify `kOutage` within 400 ms and epoch 2 reconnect).")
    lines.append("- Settings load recovery check (`settings_file:=/nonexistent.xml` + profile correction via `camera_feed_probe --mode feed` or `camera_feed_probe --ros-args -p mode:=feed`).")
    lines.append("- Timestamp basis check (`camera_feed_probe --mode stamps` or `camera_feed_probe --ros-args -p mode:=stamps` with `use_ros_time:=false` and outside RELIABLE reader at 30 Hz and 69.7 Hz).")
    lines.append("- Host stamps restoration check (`use_ros_time:=true`).")
    lines.append("- Controlled wedge recovery verification (`camera_feed_probe --mode wedge` or `camera_feed_probe --ros-args -p mode:=wedge`, Mono10 refusal wedge, driver restart, recovered epoch > pre-wedge epoch).")
    lines.append("- Step 9a mitigation follow-up if the RTT trigger fired above.")
    lines.append("- Removal of temporary `camera_feed_probe` after Step 8 and Step 9 close.")
    lines.append("")
    return "\n".join(lines)
