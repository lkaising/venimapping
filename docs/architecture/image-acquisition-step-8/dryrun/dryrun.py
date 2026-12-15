#!/usr/bin/env python3
# ------------------------------------------------------------------------------
#  Filename: dryrun.py
#
#  Purpose:  Runs isolated end-to-end Step 8 harness scenarios against a temp
#            git repository, bare remote, fake agents, fake colcon/cmake/probe,
#            and fake ros2/camera state. Pins SOURCE_COMMIT = d634f83 for
#            src/venimapping_bringup, src/venimapping_camera/CMakeLists.txt,
#            and src/venimapping_camera/test/installed_consumer. Verifies every
#            planned, recovery, blind-isolation, budget, ceiling, and
#            hardware-safety scenario.
#
#  Usage:    python3 docs/architecture/image-acquisition-step-8/dryrun/dryrun.py
#            <scratch-dir> [scenario ...]
#
#  Copyright (C) 2026 Logan Kaising.  All rights reserved.
# ------------------------------------------------------------------------------

from __future__ import annotations

import io
import json
import os
import shutil
import signal
import stat
import subprocess
import sys
import tarfile
import time
from pathlib import Path

sys.dont_write_bytecode = True

STEP_DIR = Path(__file__).resolve().parents[1]
HARNESS_DIR = STEP_DIR.parent / "image-acquisition-harness"
REPO_ROOT = STEP_DIR.parents[2]
sys.path.insert(0, str(HARNESS_DIR))
sys.path.insert(0, str(HARNESS_DIR / "dryrun"))
sys.path.insert(0, str(STEP_DIR))

import sandbox  # noqa: E402
from sandbox import Checks, git  # noqa: E402

DRY_DIR = Path(__file__).resolve().parent
RUNNER = HARNESS_DIR / "core/run.py"
PREFLIGHT = HARNESS_DIR / "core/preflight.py"
OUT = "docs/architecture/image-acquisition-step-8/output"
SOURCE_COMMIT = "d634f83"
PINNED_SOURCE_PATHS = (
    "src/venimapping_bringup",
    "src/venimapping_camera/CMakeLists.txt",
    "src/venimapping_camera/test/installed_consumer",
)


def extract_pinned_sources(dest: Path) -> None:
    """Extracts immutable Step 8 source inputs from SOURCE_COMMIT via git archive."""
    res = subprocess.run(
        ["git", "archive", "--format=tar", SOURCE_COMMIT, "--", *PINNED_SOURCE_PATHS],
        cwd=REPO_ROOT,
        capture_output=True,
        check=True,
    )
    with tarfile.open(fileobj=io.BytesIO(res.stdout), mode="r:") as archive:
        archive.extractall(dest, filter="data")


def write_exec(path: Path, body: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


def setup_step8(
    root: Path,
    scenario: dict,
    *,
    camera_baseline: dict | None = None,
    faults: dict[str, str] | None = None,
    settings_overrides: dict | None = None,
) -> dict:
    """Creates isolated temp worktree, bare origin, driver repo, and fake tools."""
    shutil.rmtree(root, ignore_errors=True)
    work = root / "work"
    remote = root / "origin.git"
    driver = root / "driver"
    fake_state = root / "fake"
    fake_bin = root / "bin"
    run_dir = root / "run"
    for p in (work, remote, driver, fake_state, fake_bin):
        p.mkdir(parents=True, exist_ok=True)

    # Create bare remote and seed worktree with current Step 8 harness + bringup/camera assets.
    git("init", "--bare", str(remote), cwd=root)
    write_exec(
        remote / "hooks/pre-receive",
        """#!/usr/bin/env bash
set -euo pipefail
while read -r _old new _ref; do
  msg="$(git log -1 --format=%B "$new" 2>/dev/null || true)"
  if [[ -n "${HARNESS_FINAL_PUSH_FAIL:-}" && "$msg" == *"run-complete"* ]]; then
    echo "injected final push failure" >&2
    exit 1
  fi
done
""",
    )
    git("init", "-b", "feat/dryrun-step8", cwd=work)
    git("config", "user.name", "Dryrun", cwd=work)
    git("config", "user.email", "dryrun@local", cwd=work)

    # Copy current harness definitions under test into temp worktree.
    copy_dirs = [
        "docs/architecture/image-acquisition-harness",
        "docs/architecture/image-acquisition-step-8",
    ]
    for rel in copy_dirs:
        src = REPO_ROOT / rel
        dst = work / rel
        shutil.copytree(
            src,
            dst,
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "output"),
        )
    # Extract bringup configs, CMakeLists.txt, and installed_consumer from immutable SOURCE_COMMIT.
    extract_pinned_sources(work)
    (work / "src/venimapping_camera/probes").mkdir(parents=True, exist_ok=True)
    (work / ".gitignore").write_text("/build/\n/install/\n/log/\n__pycache__/\n*.pyc\n", encoding="utf-8")
    (work / "docs/architecture/image-acquisition-design.md").write_text(
        "# Design reference\n", encoding="utf-8"
    )
    # Minimal env.sh and static scripts.
    write_exec(
        work / "scripts/env.sh",
        "#!/usr/bin/env bash\nexport RMW_IMPLEMENTATION=rmw_cyclonedds_cpp\n",
    )
    write_exec(
        work / "scripts/tidy.sh",
        f"""#!/usr/bin/env python3
import json, sys
from pathlib import Path
state = Path({str(fake_state)!r}) / "scenario.json"
data = json.loads(state.read_text()) if state.is_file() else {{}}
fails = (data.get("static") or {{}}).get("tidy_fail") or []
report = Path("build/venimapping_camera/tidy/report.txt")
report.parent.mkdir(parents=True, exist_ok=True)
if fails:
    msg = fails.pop(0)
    state.write_text(json.dumps(data, indent=2))
    report.write_text(f"src/venimapping_camera/probes/camera_feed_probe.cpp:3:1: warning: {{msg}} [misc-test]\\n")
    print("[venimapping] total findings: 1")
    sys.exit(1)
report.write_text("")
print("[venimapping] no findings")
sys.exit(0)
""",
    )
    write_exec(
        work / "scripts/audit-includes.sh",
        f"""#!/usr/bin/env python3
import json, sys
from pathlib import Path
state = Path({str(fake_state)!r}) / "scenario.json"
data = json.loads(state.read_text()) if state.is_file() else {{}}
fails = (data.get("static") or {{}}).get("includes_fail") or []
oos = (data.get("static") or {{}}).get("includes_oos") or []
report = Path("build/include-audit/report.txt")
report.parent.mkdir(parents=True, exist_ok=True)
blocks = []
count = 0
if fails:
    msg = fails.pop(0)
    state.write_text(json.dumps(data, indent=2))
    blocks.append("src/venimapping_camera/probes/camera_feed_probe.cpp\\n  3  #include <string>\\n")
    count += 1
for entry in oos:
    blocks.append(f"{{entry['file']}}\\n  {{entry['line']}}  {{entry['directive']}}\\n")
    count += 1
if blocks:
    report.write_text(
        "Result    VERIFIED\\n"
        f"Verified removable together    {{count}}\\n\\n"
        "Removable together (verified)\\n"
        "-----------------------------\\n"
        + "".join(blocks)
    )
    print(f"{{count}} removable include(s)")
    sys.exit(0)
report.write_text(
    "Result    VERIFIED\\n"
    "Verified removable together    0\\n"
)
print("0 removable includes")
sys.exit(0)
""",
    )
    git("add", "-A", cwd=work)
    git("commit", "-m", "chore: dryrun base", cwd=work)
    git("remote", "add", "origin", str(remote), cwd=work)
    git("push", "-u", "origin", "feat/dryrun-step8", cwd=work)

    # Driver source repo with exact tag.
    git("init", "-b", "venimapping", cwd=driver)
    git("config", "user.name", "Dryrun", cwd=driver)
    git("config", "user.email", "dryrun@local", cwd=driver)
    (driver / "README.md").write_text("driver\n")
    git("add", "-A", cwd=driver)
    git("commit", "-m", "driver base", cwd=driver)
    git("tag", "v1.0.1-beta1-venimapping.1", cwd=driver)

    # Fake binaries on PATH prepend.
    write_exec(
        fake_bin / "ros2",
        f'#!/usr/bin/env bash\nexec "{sys.executable}" "{DRY_DIR / "fake_ros2_step8.py"}" "$@"\n',
    )
    write_exec(
        fake_bin / "colcon",
        f'#!/usr/bin/env bash\nexec "{sys.executable}" "{DRY_DIR / "fake_colcon.py"}" "$@"\n',
    )
    write_exec(
        fake_bin / "cmake",
        f'#!/usr/bin/env bash\nexec "{sys.executable}" "{DRY_DIR / "fake_cmake.py"}" "$@"\n',
    )
    write_exec(fake_bin / "ctest", "#!/usr/bin/env bash\nexit 0\n")
    write_exec(fake_bin / "setarch", '#!/usr/bin/env bash\nshift 2\nexec "$@"\n')
    write_exec(
        fake_bin / "sysctl",
        '#!/usr/bin/env bash\nif [ "$2" = "net.core.rmem_max" ]; then echo 4194304; else echo 212992; fi\n',
    )
    for tool in ("codex", "claude", "agy"):
        cli_name = "gemini" if tool == "agy" else tool
        write_exec(
            fake_bin / tool,
            f'#!/usr/bin/env bash\nexec "{sys.executable}" "{DRY_DIR / "fake_agent.py"}" {cli_name} "$@"\n',
        )

    # Seed fake camera baseline (defaults match real XML extra features).
    base_features = {
        "PixelFormat": "Mono8",
        "Width": 1296,
        "Height": 1032,
        "TriggerSelector": "FrameStart",
        "TriggerMode@FrameStart": "Off",
        "TriggerMode@ExposureActive": "Off",
        "ExposureTime": 5012.627,
        "AcquisitionFrameRateEnable": False,
        "AcquisitionFrameRate": 69.7,
        "AcquisitionFrameRateMode": "Basic",
        "ExposureMode": "Timed",
        "ExposureAuto": "Off",
        "OffsetX": 0,
        "OffsetY": 0,
    }
    if camera_baseline:
        base_features.update(camera_baseline)
    (fake_state / "camera.json").write_text(
        json.dumps(
            {
                "streaming": False,
                "mode_written": False,
                "features": base_features,
                "baseline_recorded": dict(base_features),
            },
            indent=2,
        )
    )
    (fake_state / "scenario.json").write_text(json.dumps(scenario, indent=2))

    # Build step settings JSON for this scenario.
    settings = json.loads((STEP_DIR / "settings.json").read_text())
    settings.update(
        {
            "run_dir": str(run_dir),
            "branch": "feat/dryrun-step8",
            "driver_source": str(driver),
            "read_roots": [str(driver)],
            "env_path_prepend": [str(fake_bin)],
            "dryrun": True,
            "claude": {
                **settings["claude"],
                "command": [str(fake_bin / "claude")],
                "timeout_s": 60,
                "accounts": [
                    {"name": "personal", "config_dir": None},
                    {"name": "work", "config_dir": str(root / "claude-work")},
                ],
            },
            "codex": {
                **settings["codex"],
                "command": [str(fake_bin / "codex")],
                "timeout_s": 60,
            },
            "gemini": {
                **settings["gemini"],
                "command": [str(fake_bin / "agy")],
                "timeout_s": 60,
            },
            "build": {"colcon": [str(fake_bin / "colcon")], "timeout_s": 60},
            "sanitize": {"prefix": [str(fake_bin / "setarch"), "x86_64", "-R"]},
            "transient_backoff_s": [0.1, 0.1, 0.1],
            "quota_backoff_s": [0.1, 0.1, 0.1],
            "quota_margin_s": 0.1,
            "max_sleep_chunk_s": 0.2,
            "camera": {
                **settings["camera"],
                "vmbc_lib": "",
                "init_wait_s": 10,
                "service_timeout_s": 10,
                "stop_grace_s": 2,
                "probe_timeouts_s": {
                    "bringup": 15,
                    "feed": 15,
                    "load": 15,
                    "get_image": 15,
                    "rtt": 15,
                    "offline": 10,
                },
            },
        }
    )
    if settings_overrides:
        settings.update(settings_overrides)
    settings_path = root / "settings.json"
    settings_path.write_text(json.dumps(settings, indent=2))

    env = dict(os.environ)
    env["PATH"] = f"{fake_bin}:{env.get('PATH', '')}"
    env["HARNESS_FAKE_STATE"] = str(fake_state)
    env["HARNESS_FAKE_SCENARIO"] = str(fake_state / "scenario.json")
    env["HARNESS_FAKE_INSTALL"] = str(work / "install")
    env["HARNESS_REAL_WORKTREE"] = str(work)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    for k, v in (faults or {}).items():
        env[k] = v

    return {
        "root": root,
        "work": work,
        "remote": remote,
        "driver": driver,
        "fake": fake_state,
        "bin": fake_bin,
        "run": run_dir,
        "settings": settings_path,
        "env": env,
    }


def run_runner(ctx: dict, extra_args: list[str] | None = None) -> tuple[int, str]:
    runner_py = ctx["work"] / "docs/architecture/image-acquisition-harness/core/run.py"
    argv = [
        sys.executable,
        str(runner_py),
        str(ctx["work"] / "docs/architecture/image-acquisition-step-8"),
        "--settings",
        str(ctx["settings"]),
        *(extra_args or []),
    ]
    res = subprocess.run(
        argv,
        cwd=ctx["work"],
        env=ctx["env"],
        capture_output=True,
        text=True,
        stdin=subprocess.DEVNULL,
        timeout=180,
        check=False,
    )
    return res.returncode, res.stdout + res.stderr


def state_of(ctx: dict) -> dict:
    return json.loads((ctx["run"] / "state.json").read_text())


def camera_of(ctx: dict) -> dict:
    return json.loads((ctx["fake"] / "camera.json").read_text())


def read_jsonl(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


# --- Scenarios ----------------------------------------------------------------


def scenario_full_success(root: Path, c: Checks) -> None:
    """Full 16-stage success: blind reviews with canary isolation, consolidation,
    post-fix review, verify-fix, sanitizers, tidy, includes, rig, report."""
    ctx = setup_step8(
        root,
        {
            "stages": {
                "review-codex": {"attempts": ["findings"]},
                "review-claude": {"attempts": ["findings"]},
                "review-gemini": {"attempts": ["empty"]},
                "verify-review": {"attempts": ["findings"]},
            },
            "camera": {"exposure_grid": True},
            "probe": {"rtt_delta_ms": 6.2},
            "static": {
                "includes_oos": [
                    {
                        "file": "src/venimapping_camera/test/fakes/fake_camera_gateway.hpp",
                        "line": 12,
                        "directive": "#include <chrono>",
                    }
                ]
            },
        },
        camera_baseline={"AcquisitionFrameRateEnable": False, "TriggerSelector": "FrameStart"},
    )
    code, out = run_runner(ctx)
    state = state_of(ctx)
    c.check(code == 0 and state["status"] == "complete", "full: run completed cleanly", f"exit={code}")
    want_order = [
        "baseline", "implement", "build-1",
        "review-codex", "review-claude", "review-gemini",
        "fix", "build-2", "verify-review", "verify-fix", "build-3",
        "sanitize-1", "tidy-1", "includes-1", "rig-1", "report",
    ]
    c.check(state["order"] == want_order, "full: exact 16-stage order ran", str(state["order"]))
    c.check(state["stages"]["implement"]["tool"] == "codex", "full: implement ran on codex")
    c.check(state["stages"]["fix"]["tool"] == "claude", "full: fix ran on claude")
    c.check(state["stages"]["verify-review"]["tool"] == "codex", "full: verify-review ran on codex")
    c.check(state["stages"]["verify-fix"]["tool"] == "claude", "full: verify-fix ran on claude")

    # Verify blind isolation checks recorded zero leaks and shared frozen snapshot.
    bchecks = read_jsonl(ctx["fake"] / "blind_checks.jsonl")
    c.check(len(bchecks) == 3 and all(not b["leaks"] for b in bchecks),
            "full: blind review isolation had zero leaks across all 3 reviewers", str(bchecks))
    snaps = {b["snapshot"] for b in bchecks}
    c.check(len(snaps) == 1 and next(iter(snaps)) == state["review_snapshot"],
            "full: all 3 blind reviewers used the exact frozen snapshot", str(snaps))

    # Verify camera restored to baseline (AcquisitionFrameRateEnable=False + TriggerSelector=FrameStart).
    cam = camera_of(ctx)["features"]
    c.check(
        cam["AcquisitionFrameRateEnable"] is False
        and cam["TriggerSelector"] == "FrameStart"
        and abs(cam["ExposureTime"] - 5012.627) <= 0.001,
        "full: camera restored to original disabled-rate baseline and TriggerSelector",
        str(cam),
    )
    report_text = (ctx["work"] / OUT / "report.md").read_text()
    c.check("SIMULATED DRY RUN" in report_text, "full: report marks simulated dry run honestly")
    c.check("`TRIGGERED`" in report_text and "`NOT TRIGGERED`" not in report_text,
            "full: report records exact Step 9a RTT TRIGGERED without failing run")
    c.check(
        "fake_camera_gateway.hpp:12" in report_text,
        "full: report transparently records pre-existing unmodified out-of-scope include finding",
    )


def scenario_empty_reviews(root: Path, c: Checks) -> None:
    """Empty initial reviews skip fix and build-2, but verify-review STILL runs!"""
    ctx = setup_step8(
        root,
        {
            "stages": {
                "review-codex": {"attempts": ["empty"]},
                "review-claude": {"attempts": ["empty"]},
                "review-gemini": {"attempts": ["empty"]},
                "verify-review": {"attempts": ["empty"]},
            },
        },
        camera_baseline={"AcquisitionFrameRateEnable": True, "AcquisitionFrameRate": 25.0},
    )
    code, _ = run_runner(ctx)
    state = state_of(ctx)
    c.check(code == 0 and state["status"] == "complete", "empty_reviews: completed", f"exit={code}")
    c.check(state["stages"]["fix"]["status"] == "skipped", "empty_reviews: fix skipped")
    c.check(state["stages"]["build-2"]["status"] == "skipped", "empty_reviews: redundant build-2 skipped")
    c.check(state["stages"]["verify-review"]["status"] == "done", "empty_reviews: verify-review STILL ran")
    c.check(state["stages"]["verify-fix"]["status"] == "skipped", "empty_reviews: verify-fix skipped")
    c.check(state["stages"]["build-3"]["status"] == "skipped", "empty_reviews: redundant build-3 skipped")
    cam = camera_of(ctx)["features"]
    c.check(
        cam["AcquisitionFrameRateEnable"] is True and abs(cam["AcquisitionFrameRate"] - 25.0) <= 0.001,
        "empty_reviews: enabled-rate baseline (25.0 Hz) restored exactly",
        str(cam),
    )
    rep_empty = (ctx["work"] / OUT / "report.md").read_text()
    c.check("`NOT TRIGGERED`" in rep_empty and "`TRIGGERED`" not in rep_empty,
            "empty_reviews: report records exact Step 9a NOT TRIGGERED")


def scenario_output_retry_and_guards(root: Path, c: Checks) -> None:
    """Tests output retry (malformed -> feedback retry -> pass), repeated invalid stop,
    forbidden edit immediate stop, bad CMake scope immediate stop, and unresolved major stop."""
    # 1. Malformed output on attempt 1 -> 1 retry with feedback -> pass
    ctx1 = setup_step8(
        root / "retry_pass",
        {
            "stages": {
                "implement": {"attempts": ["malformed_output", "ok"]},
                "review-codex": {"attempts": ["malformed_output", "empty"]},
            }
        },
    )
    code, _ = run_runner(ctx1, ["--stop-before", "rig"])
    st1 = state_of(ctx1)
    c.check(
        len(st1["stages"]["implement"]["attempts"]) == 2
        and st1["stages"]["implement"]["attempts"][0]["outcome"] == "error"
        and st1["stages"]["implement"]["attempts"][1]["outcome"] == "ok",
        "output_retry: implement retried once on malformed notes and passed",
    )
    c.check(
        len(st1["stages"]["review-codex"]["attempts"]) == 2
        and st1["stages"]["review-codex"]["status"] == "done",
        "output_retry: review-codex retried once on malformed JSON and passed",
    )

    # 2. Forbidden edit stops immediately with NO output retry (1 attempt only!)
    ctx2 = setup_step8(
        root / "forbidden",
        {"stages": {"implement": {"attempts": ["forbidden_edit", "ok"]}}},
    )
    code2, _ = run_runner(ctx2)
    st2 = state_of(ctx2)
    c.check(
        code2 == 2 and len(st2["stages"]["implement"]["attempts"]) == 1,
        "guards: forbidden edit stopped immediately without output retry",
        f"exit={code2}, attempts={len(st2['stages']['implement']['attempts'])}",
    )

    # 3. Bad CMake scope stops immediately with NO output retry
    ctx3 = setup_step8(
        root / "bad_cmake",
        {"stages": {"implement": {"attempts": ["bad_cmake", "ok"]}}},
    )
    code3, _ = run_runner(ctx3)
    st3 = state_of(ctx3)
    c.check(
        code3 == 2 and len(st3["stages"]["implement"]["attempts"]) == 1,
        "guards: bad CMake scope stopped immediately without output retry",
        f"exit={code3}, reason={st3.get('stop_reason', '')[:120]}",
    )

    # 4. Unresolved major finding in fix stops immediately without output retry
    ctx4 = setup_step8(
        root / "unresolved",
        {
            "stages": {
                "review-codex": {"attempts": ["findings"]},
                "fix": {"attempts": ["unresolved_major", "ok"]},
            }
        },
    )
    code4, _ = run_runner(ctx4)
    st4 = state_of(ctx4)
    c.check(
        code4 == 2
        and len(st4["stages"]["fix"]["attempts"]) == 1
        and "unresolved material defect" in st4.get("stop_reason", ""),
        "guards: unresolved major finding stopped run immediately",
        f"exit={code4}, reason={st4.get('stop_reason', '')[:120]}",
    )


def scenario_repairs_and_late_review(root: Path, c: Checks) -> None:
    """Tests build repair, include-only non-semantic skip, semantic tidy repair
    with independent late-review, late-review finding charging budget, and hw-repair."""
    # 1. Include-only cleanup skips late-review; semantic tidy repair runs independent late-review;
    #    rig schema bug triggers hw-repair -> build -> late-review -> sanitize -> tidy -> includes -> rig!
    ctx = setup_step8(
        root / "cascade",
        {
            "build": {"compile_fail": ["syntax error"]},
            "static": {
                "tidy_fail": ["readability-magic-numbers"],
                "includes_fail": ["unused <string>"],
            },
            "probe": {"faults": {"bringup": ["probe_schema_bug"]}},
            "stages": {
                "repair-2": {"attempts": ["semantic_edit"]},
                "repair-3": {"attempts": ["include_only_edit"]},
                "hw-repair-1": {"attempts": ["semantic_edit"]},
            },
        },
    )
    code, _ = run_runner(ctx)
    st = state_of(ctx)
    c.check(code == 0 and st["status"] == "complete", "cascade: full multi-repair run completed", f"exit={code}")
    # Verify late-review-1 (early build repair before verify-review) was SKIPPED,
    # late-review-2 (semantic tidy repair-2) RAN with independent tool != repair-2 tool,
    # late-review-3 (include-only repair-3) was SKIPPED,
    # and late-review-4 (hw-repair-1) RAN with independent tool != hw-repair-1 tool!
    lr1 = st["stages"].get("late-review-1")
    lr2 = st["stages"].get("late-review-2")
    r2 = st["stages"].get("repair-2")
    lr3 = st["stages"].get("late-review-3")
    hwr = st["stages"].get("hw-repair-1")
    lr4 = st["stages"].get("late-review-4")
    c.check(
        lr1 is not None and lr1["status"] == "skipped",
        "cascade: early pre-verify build repair skipped redundant late-review",
        str(lr1),
    )
    c.check(
        lr2 is not None and lr2["status"] == "done" and lr2["tool"] != r2["tool"],
        "cascade: semantic tidy repair ran independent late-review",
        f"repair={r2['tool'] if r2 else None}, late={lr2['tool'] if lr2 else None}",
    )
    c.check(
        lr3 is not None and lr3["status"] == "skipped",
        "cascade: non-semantic include-only repair skipped late-review",
        str(lr3),
    )
    c.check(
        hwr is not None and lr4 is not None and lr4["status"] == "done" and lr4["tool"] != hwr["tool"],
        "cascade: hw-repair ran independent late-review and full re-verification",
    )

    # 2. Late-review material finding charges triggering budget and stops when exhausted!
    ctx2 = setup_step8(
        root / "late_exhaust",
        {
            "sanitize": {"tsan_fail": ["race"]},
            "stages": {
                "late-review-1": {"attempts": ["findings"]},
                "late-review-2": {"attempts": ["findings"]},
            },
        },
    )
    code2, _ = run_runner(ctx2)
    st2 = state_of(ctx2)
    c.check(
        code2 == 2
        and st2["repairs"]["sanitize"] == 2
        and "exhausted" in st2.get("stop_reason", ""),
        "late_review: material finding charged sanitize budget and stopped at exhaustion",
        f"exit={code2}, repairs={st2['repairs']}, reason={st2.get('stop_reason', '')[:120]}",
    )

    # 3. Non-repairable hardware loss stops immediately without burning hw-repair.
    ctx3 = setup_step8(
        root / "hw_nonrep",
        {"probe": {"faults": {"feed": ["hardware_loss"]}}},
    )
    code3, _ = run_runner(ctx3)
    st3 = state_of(ctx3)
    c.check(
        code3 == 2 and st3["repairs"].get("hardware", 0) == 0,
        "hw_nonrep: hardware loss stopped non-repairably with 0 repairs used",
        f"exit={code3}, repairs={st3['repairs']}",
    )


def scenario_ceilings_and_push_recovery(root: Path, c: Checks) -> None:
    """Tests finite retry ceilings (quota), push reconciliation, diverged remote stop,
    and final push exit 3."""
    # 1. Quota ceiling stops cleanly
    ctx1 = setup_step8(
        root / "quota_ceil",
        {"stages": {"implement": {"attempts": ["quota", "quota", "quota"]}}},
        settings_overrides={"max_quota_retries_per_stage": 2},
    )
    code1, _ = run_runner(ctx1)
    st1 = state_of(ctx1)
    c.check(
        code1 == 2 and "finite ceiling" in st1.get("stop_reason", ""),
        "ceilings: quota ceiling stopped run cleanly",
        f"exit={code1}, reason={st1.get('stop_reason', '')[:120]}",
    )

    # 2. Final push failure -> exit 3 -> retry succeeds
    ctx2 = setup_step8(
        root / "final_push",
        {},
        faults={"HARNESS_FINAL_PUSH_FAIL": "1"},
    )
    code2, _ = run_runner(ctx2)
    c.check(code2 == 3, "push: final push failure returned exit 3", f"exit={code2}")
    ctx2["env"].pop("HARNESS_FINAL_PUSH_FAIL", None)
    code2b, _ = run_runner(ctx2)
    c.check(code2b == 0, "push: rerun reconciled and completed push", f"exit={code2b}")

    # 3. Remote divergence blocks resume cleanly
    git("commit", "--allow-empty", "-m", "remote diverge", cwd=ctx2["work"])
    div_sha = git("rev-parse", "HEAD", cwd=ctx2["work"])
    git("push", "origin", "feat/dryrun-step8", cwd=ctx2["work"])
    git("reset", "--hard", "HEAD~1", cwd=ctx2["work"])
    code3, _ = run_runner(ctx2)
    st3 = state_of(ctx2)
    c.check(
        code3 == 2 and "diverged" in st3.get("stop_reason", ""),
        "resume: diverged remote blocked resume cleanly",
        f"exit={code3}, reason={st3.get('stop_reason', '')[:120]}",
    )
    _ = div_sha


def scenario_camera_safety(root: Path, c: Checks) -> None:
    """Tests XML extra feature mismatch refusal, post-XML-before-CLI-write
    failure triggering verified restoration, and TriggerSelector protection in preflight."""
    # 1. Unexpected XML extra feature stops BEFORE XML launch (camera untouched!)
    ctx1 = setup_step8(
        root / "extra_mismatch",
        {},
        camera_baseline={"ExposureAuto": "Continuous"},
    )
    code1, _ = run_runner(ctx1)
    st1 = state_of(ctx1)
    cam1 = camera_of(ctx1)["features"]
    c.check(
        code1 == 2
        and "xml-extra-features" in st1.get("stop_reason", "")
        and cam1["ExposureAuto"] == "Continuous"
        and cam1["TriggerSelector"] == "FrameStart",
        "camera_safety: XML extra feature mismatch stopped before XML load and kept baseline intact",
        f"exit={code1}, ExposureAuto={cam1['ExposureAuto']}, TriggerSelector={cam1['TriggerSelector']}",
    )

    # 2. Failure immediately after XML launch (driver_a status fails BEFORE any cli.set!)
    #    must mark wrote=True and restore original baseline (5012.627 us, False, FrameStart)!
    ctx2 = setup_step8(
        root / "post_xml_fail",
        {"camera": {"fail_status_after_xml": True}},
        camera_baseline={"ExposureTime": 5012.627, "AcquisitionFrameRateEnable": False, "TriggerSelector": "FrameStart"},
    )
    code2, _ = run_runner(ctx2)
    st2 = state_of(ctx2)
    cam2 = camera_of(ctx2)["features"]
    c.check(
        code2 == 2
        and abs(cam2["ExposureTime"] - 5012.627) <= 0.001
        and cam2["AcquisitionFrameRateEnable"] is False
        and cam2["TriggerSelector"] == "FrameStart",
        "camera_safety: failure right after XML launch (before any cli.set) restored baseline",
        f"exit={code2}, cam={cam2}",
    )

    # 3. Preflight camera_item preserves non-ExposureActive TriggerSelector even on error!
    ctx3 = setup_step8(
        root / "preflight_sel",
        {"camera": {"fail_exposure_read_once": True}},
        camera_baseline={"TriggerSelector": "FrameStart"},
    )
    preflight_py = ctx3["work"] / "docs/architecture/image-acquisition-harness/core/preflight.py"
    res_fail = subprocess.run(
        [
            sys.executable,
            str(preflight_py),
            str(ctx3["work"] / "docs/architecture/image-acquisition-step-8"),
            "--settings",
            str(ctx3["settings"]),
            "--skip-agents",
        ],
        cwd=ctx3["work"],
        env=ctx3["env"],
        capture_output=True,
        text=True,
        stdin=subprocess.DEVNULL,
        timeout=60,
        check=False,
    )
    cam3_after_fail = camera_of(ctx3)["features"]
    c.check(
        "FAIL  camera answers (read only)" in res_fail.stdout
        and cam3_after_fail["TriggerSelector"] == "FrameStart",
        "camera_safety: preflight restored TriggerSelector even after injected read failure",
        f"rc={res_fail.returncode}, sel={cam3_after_fail['TriggerSelector']}",
    )

    # Run preflight cleanly and confirm TriggerSelector remains FrameStart!
    res_ok = subprocess.run(
        [
            sys.executable,
            str(preflight_py),
            str(ctx3["work"] / "docs/architecture/image-acquisition-step-8"),
            "--settings",
            str(ctx3["settings"]),
            "--skip-agents",
        ],
        cwd=ctx3["work"],
        env=ctx3["env"],
        capture_output=True,
        text=True,
        stdin=subprocess.DEVNULL,
        timeout=60,
        check=False,
    )
    cam3_after_ok = camera_of(ctx3)["features"]
    c.check(
        "PASS  camera answers (read only)" in res_ok.stdout
        and cam3_after_ok["TriggerSelector"] == "FrameStart",
        "camera_safety: passing preflight restored TriggerSelector to FrameStart",
        f"rc={res_ok.returncode}, sel={cam3_after_ok['TriggerSelector']}",
    )


def scenario_rig_interrupt_resume(root: Path, c: Checks) -> None:
    """Interrupts active rig stage mid-Part-A, then verifies safe cleanup and resume."""
    ctx = setup_step8(
        root,
        {"camera": {"pause_after_part_a": 15}},
        camera_baseline={"ExposureTime": 5012.627, "AcquisitionFrameRateEnable": False, "TriggerSelector": "FrameStart"},
    )
    # Run up to rig first cleanly.
    code0, _ = run_runner(ctx, ["--stop-before", "rig"])
    c.check(code0 == 2, "rig_interrupt: stopped cleanly before rig", f"exit={code0}")

    # Launch rig in background, wait until part-a-written marker appears, send SIGTERM.
    runner_py = ctx["work"] / "docs/architecture/image-acquisition-harness/core/run.py"
    argv = [
        sys.executable,
        str(runner_py),
        str(ctx["work"] / "docs/architecture/image-acquisition-step-8"),
        "--settings",
        str(ctx["settings"]),
    ]
    proc = subprocess.Popen(
        argv,
        cwd=ctx["work"],
        env=ctx["env"],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        start_new_session=True,
    )
    marker = ctx["fake"] / "part-a-written"
    deadline = time.monotonic() + 45
    while not marker.exists() and time.monotonic() < deadline and proc.poll() is None:
        time.sleep(0.2)
    c.check(marker.exists(), "rig_interrupt: reached mid-Part-A camera mutation")
    os.kill(proc.pid, signal.SIGKILL)
    proc.wait(timeout=10)

    # Clear pause and resume: recover() must clean up driver, restore baseline, then rerun rig cleanly!
    sc_path = ctx["fake"] / "scenario.json"
    sc = json.loads(sc_path.read_text())
    sc["camera"]["pause_after_part_a"] = 0
    sc_path.write_text(json.dumps(sc, indent=2))

    code1, _ = run_runner(ctx)
    st1 = state_of(ctx)
    cam = camera_of(ctx)["features"]
    c.check(
        code1 == 0
        and st1["status"] == "complete"
        and abs(cam["ExposureTime"] - 5012.627) <= 0.001
        and cam["AcquisitionFrameRateEnable"] is False
        and cam["TriggerSelector"] == "FrameStart",
        "rig_interrupt: resume cleaned up interrupted driver, restored baseline, and completed",
        f"exit={code1}, cam={cam}",
    )


def scenario_launch_kit(root: Path, c: Checks) -> None:
    """Tests the sibling launch kit (launch.sh, status.sh) under cron-like env -i
    against disposable temp worktree/run state: fresh start, duplicate guard,
    status output, controlled SIGTERM interruption, and safe resume."""
    kit = REPO_ROOT.parent / "venimapping-image-acq-step-8-launch"
    if not (kit / "launch.sh").is_file():
        c.check(False, "launch_kit: sibling launch kit exists", str(kit))
        return
    ctx = setup_step8(
        root,
        {"stages": {"implement": {"attempts": ["sleep:20", "ok"]}}},
    )
    kit_env = {
        "HOME": os.environ["HOME"],
        "USER": os.environ.get("USER", "labuser"),
        "LOGNAME": os.environ.get("LOGNAME", "labuser"),
        "SHELL": "/bin/bash",
        "PATH": "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin",
        "STEP8_WORKTREE": str(ctx["work"]),
        "STEP8_RUN_DIR": str(ctx["run"]),
        "STEP8_BRANCH": "feat/dryrun-step8",
        "STEP8_SETTINGS": str(ctx["settings"]),
        "STEP8_LOG_FILE": str(root / "kit-runner.log"),
        "STEP8_PID_FILE": str(root / "kit-runner.pid"),
        "STEP8_EXTRA_ENV_KEYS": "HARNESS_FAKE_STATE HARNESS_FAKE_SCENARIO HARNESS_FAKE_INSTALL HARNESS_REAL_WORKTREE",
        "HARNESS_FAKE_STATE": str(ctx["fake"]),
        "HARNESS_FAKE_SCENARIO": str(ctx["fake"] / "scenario.json"),
        "HARNESS_FAKE_INSTALL": str(ctx["work"] / "install"),
        "HARNESS_REAL_WORKTREE": str(ctx["work"]),
    }

    # 1. Start in background via launch.sh under minimal cron-like env
    r_start = subprocess.run(
        [str(kit / "launch.sh"), "--stop-before", "rig"],
        env=kit_env,
        capture_output=True,
        text=True,
        stdin=subprocess.DEVNULL,
        timeout=30,
        check=False,
    )
    c.check(r_start.returncode == 0, "launch_kit: background launch succeeded in cron-like env", r_start.stdout + r_start.stderr)

    marker = ctx["fake"] / "implement.sleeping"
    deadline = time.monotonic() + 30
    while not marker.exists() and time.monotonic() < deadline:
        time.sleep(0.2)
    c.check(marker.exists(), "launch_kit: runner reached implement stage")

    # 2. Duplicate launch must be refused!
    r_dup = subprocess.run(
        [str(kit / "launch.sh")],
        env=kit_env,
        capture_output=True,
        text=True,
        stdin=subprocess.DEVNULL,
        timeout=30,
        check=False,
    )
    c.check(r_dup.returncode != 0 and "already" in (r_dup.stdout + r_dup.stderr).lower(),
            "launch_kit: duplicate launch refused", r_dup.stdout + r_dup.stderr)

    # 3. status.sh reports running + camera driver status + stage table
    r_stat = subprocess.run(
        [str(kit / "status.sh")],
        env=kit_env,
        capture_output=True,
        text=True,
        stdin=subprocess.DEVNULL,
        timeout=30,
        check=False,
    )
    c.check(
        r_stat.returncode == 0
        and "running (pid" in r_stat.stdout
        and "=== Camera driver ===" in r_stat.stdout,
        "launch_kit: status.sh reported active runner and camera driver section",
        r_stat.stdout[:300],
    )

    # 4. Controlled interruption via SIGTERM on runner.pid
    pid = int((root / "kit-runner.pid").read_text().strip())
    os.kill(pid, signal.SIGTERM)
    for _ in range(40):
        try:
            os.kill(pid, 0)
            time.sleep(0.2)
        except ProcessLookupError:
            break

    # 5. Safe resume in foreground to completion
    r_res = subprocess.run(
        [str(kit / "launch.sh"), "--foreground"],
        env=kit_env,
        capture_output=True,
        text=True,
        stdin=subprocess.DEVNULL,
        timeout=180,
        check=False,
    )
    st = state_of(ctx)
    c.check(r_res.returncode == 0 and st["status"] == "complete",
            "launch_kit: resumed safely and completed full run", f"exit={r_res.returncode}")
    # Real overnight run dir must remain absent!
    real_run_dir = REPO_ROOT.parent / "venimapping-image-acq-step-8-run"
    c.check(not real_run_dir.exists(), "launch_kit: real overnight run dir remains absent")


SCENARIOS = {
    "full": scenario_full_success,
    "empty_reviews": scenario_empty_reviews,
    "output_retry_and_guards": scenario_output_retry_and_guards,
    "repairs_and_late_review": scenario_repairs_and_late_review,
    "ceilings_and_push_recovery": scenario_ceilings_and_push_recovery,
    "camera_safety": scenario_camera_safety,
    "rig_interrupt_resume": scenario_rig_interrupt_resume,
    "launch_kit": scenario_launch_kit,
}


def main() -> int:
    return sandbox.main(SCENARIOS, sys.argv)


if __name__ == "__main__":
    sys.exit(main())
