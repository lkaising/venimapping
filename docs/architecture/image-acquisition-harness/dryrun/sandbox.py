# ------------------------------------------------------------------------------
#  Filename: sandbox.py
#
#  Purpose:  Holds the parts of a harness dry run that do not depend on the
#            step: the throwaway repository, remote, and driver checkout, the
#            git wrapper that injects push failures and a crash, the fake
#            ros2 on PATH, the runs and interrupts of the real runner, the
#            check list and its report, and the classifier and parser checks.
#
#  Usage:    import sandbox  (from the dry run script of a step)
#
#  Copyright (C) 2026 Logan Kaising.  All rights reserved.
# ------------------------------------------------------------------------------

from __future__ import annotations

import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

# --- Configuration ------------------------------------------------------------

FAKES_DIR = Path(__file__).resolve().parent
HARNESS_DIR = FAKES_DIR.parent
SOURCE_ROOT = HARNESS_DIR.parent.parent.parent
HARNESS = "docs/architecture/image-acquisition-harness"
REAL_GIT = shutil.which("git")
DRIVER_PROCESS = "vimbax_camera_node"
FAULTS = ("HARNESS_CRASH_STAGE", "HARNESS_PUSH_FAIL_STAGE",
          "HARNESS_FINAL_PUSH_FAIL")

sys.dont_write_bytecode = True
sys.path.insert(0, str(HARNESS_DIR))
from camera import rig  # noqa: E402
from core import agents  # noqa: E402
from core.common import pids_named  # noqa: E402

GIT_WRAPPER = """#!/bin/bash
real={real}
state="$HARNESS_FAKE_STATE"
if [ "$1" = push ] && [ -n "$HARNESS_PUSH_FAIL_STAGE" ] && \\
   [ ! -f "$state/push-failed" ] && "$real" log -1 --format=%B | \\
     grep -qx "{trailer}-Stage: $HARNESS_PUSH_FAIL_STAGE"; then
  touch "$state/push-failed"
  exec "$real" push "$state/no-such-remote.git" HEAD:refs/heads/x
fi
if [ "$1" = push ] && [ -n "$HARNESS_FINAL_PUSH_FAIL" ] && \\
   [ ! -f "$state/final-push-failed" ] && \\
   "$real" log -1 --format=%B | grep -qx "{trailer}-Event: run-complete"; then
  touch "$state/final-push-failed"
  exec "$real" push "$state/no-such-remote.git" HEAD:refs/heads/x
fi
"$real" "$@"
rc=$?
if [ "$1" = commit ] && [ $rc -eq 0 ] && [ -n "$HARNESS_CRASH_STAGE" ] && \\
   [ ! -f "$state/crashed" ] && "$real" log -1 --format=%B | \\
     grep -qx "{trailer}-Stage: $HARNESS_CRASH_STAGE"; then
  touch "$state/crashed"
  kill -9 $PPID
fi
exit $rc
"""

TOOL_WRAPPER = '#!/bin/sh\nexec python3 "{script}" "$@"\n'


# --- Setup --------------------------------------------------------------------


def git(*args: str, cwd: Path) -> str:
    return subprocess.run([REAL_GIT, *args], cwd=cwd, check=True,
                          capture_output=True, text=True).stdout


def copy_source(rel: str, leave_out: tuple[str, ...], target: Path,
                commit: str | None = None) -> None:
    """Copies the source folder rel into target, without the names in
    leave_out. With a commit, the folder comes from that commit through git
    archive, so the copy does not depend on the working tree."""
    ignore = shutil.ignore_patterns(*leave_out)
    if commit is None:
        shutil.copytree(SOURCE_ROOT / rel, target / rel, ignore=ignore)
        return
    archive = subprocess.run([REAL_GIT, "archive", commit, rel],
                             cwd=SOURCE_ROOT, capture_output=True, check=True)
    with tempfile.TemporaryDirectory() as folder:
        subprocess.run(["tar", "-x", "-C", folder], input=archive.stdout,
                       check=True)
        shutil.copytree(Path(folder) / rel, target / rel, ignore=ignore)


def setup(root: Path, scenario: dict, *, step: str, branch: str, trailer: str,
          sources: list[tuple],
          stand_ins: dict[str, str], agent: list[str], colcon: list[str],
          settings: dict, accounts: bool = True,
          faults: dict | None = None) -> dict:
    """Makes the throwaway repository, remote, driver, and settings file.

    step is the step folder, relative to the repository root. sources are
    the source folders to copy, each with the names that the copy leaves
    out, and optionally a commit to copy it from. stand_ins are files to
    write with the given text. settings holds the step settings, which go
    over the generic dry run settings.
    """
    # Each scenario uses the exposure grid of the real camera by default.
    scenario.setdefault("camera", {}).setdefault("exposure_grid", True)
    remote, work, driver = root / "remote.git", root / "work", root / "driver"
    state, run_dir, bin_dir = root / "fake-state", root / "run", root / "bin"
    for path in (work, driver, state, bin_dir):
        path.mkdir(parents=True)

    git("init", "--quiet", "--bare", str(remote), cwd=root)
    git("init", "--quiet", "-b", branch, cwd=work)
    git("config", "user.name", "Dry Run", cwd=work)
    git("config", "user.email", "dryrun@localhost", cwd=work)
    shutil.copytree(HARNESS_DIR, work / HARNESS,
                    ignore=shutil.ignore_patterns("__pycache__"))
    # The output and evidence of the real run would change what the runner
    # finds in the worktree.
    shutil.copytree(SOURCE_ROOT / step, work / step,
                    ignore=shutil.ignore_patterns("__pycache__", "output",
                                                  "evidence"))
    for rel, leave_out, *commit in sources:
        copy_source(rel, leave_out, work, *commit)
    for rel, text in stand_ins.items():
        (work / rel).parent.mkdir(parents=True, exist_ok=True)
        (work / rel).write_text(text)
    (work / ".gitignore").write_text("build/\ninstall/\nlog/\n")
    git("add", ".", cwd=work)
    git("commit", "--quiet", "-m", "dry run base", cwd=work)
    git("remote", "add", "origin", str(remote), cwd=work)
    git("push", "--quiet", "-u", "origin", branch, cwd=work)

    git("init", "--quiet", cwd=driver)
    (driver / "driver.cpp").write_text("// stand-in\n")
    git("add", ".", cwd=driver)
    git("-c", "user.name=d", "-c", "user.email=d@d", "commit", "--quiet",
        "-m", "driver", cwd=driver)

    (bin_dir / "git").write_text(GIT_WRAPPER.format(real=REAL_GIT,
                                                    trailer=trailer))
    (bin_dir / "ros2").write_text(
        TOOL_WRAPPER.format(script=FAKES_DIR / "fake_ros2.py"))
    for tool in ("git", "ros2"):
        (bin_dir / tool).chmod(0o755)
    env_script = root / "camera-env.sh"
    env_script.write_text("true\n")
    scenario_file = root / "scenario.json"
    scenario_file.write_text(json.dumps(scenario, indent=2))

    values = {
        "run_dir": str(run_dir), "remote": "origin", "branch": branch,
        "env_script": str(env_script),
        "read_roots": [str(driver)], "driver_source": str(driver),
        "claude": {"command": [*agent, "claude"], "model": None,
                   "timeout_s": 60},
        "codex": {"command": [*agent, "codex"], "timeout_s": 60},
        "build": {"colcon": colcon, "timeout_s": 60},
        "transient_backoff_s": [0.2, 0.4, 0.8],
        "quota_backoff_s": [1, 2, 4],
        "quota_margin_s": 0,
        "max_sleep_chunk_s": 0.5,
    }
    values.update(settings)
    if accounts:
        work_dir = root / "claude-work"
        work_dir.mkdir()
        values["claude"]["accounts"] = [
            {"name": "personal", "config_dir": None},
            {"name": "work", "config_dir": str(work_dir)}]
    settings_file = root / "settings.json"
    settings_file.write_text(json.dumps(values, indent=2))
    env = dict(os.environ)
    for key in FAULTS:
        env.pop(key, None)
    env.update(PATH=f"{bin_dir}:{env['PATH']}",
               HARNESS_FAKE_SCENARIO=str(scenario_file),
               HARNESS_FAKE_STATE=str(state),
               HARNESS_FAKE_INSTALL=str(work / "install"),
               CLAUDE_CONFIG_DIR=str(root / "stray-config"))
    env.update(faults or {})
    return {"work": work, "remote": remote, "run_dir": run_dir,
            "state": state, "settings": settings_file, "env": env,
            "root": root, "scenario": scenario_file, "step": step,
            "branch": branch, "trailer": trailer}


def set_camera(ctx: dict, **values) -> None:
    data = json.loads(ctx["scenario"].read_text())
    data.setdefault("camera", {}).update(values)
    ctx["scenario"].write_text(json.dumps(data, indent=2))


# --- Helpers ------------------------------------------------------------------


class Checks:
    def __init__(self) -> None:
        self.results: list[tuple[bool, str, str]] = []

    def check(self, ok, name: str, detail: str = "") -> None:
        self.results.append((bool(ok), name, detail))
        print(f"{'PASS' if ok else 'FAIL'}  {name}"
              + (f"  [{detail}]" if detail else ""), flush=True)


def runner_command(ctx: dict) -> list[str]:
    return ["python3", str(ctx["work"] / HARNESS / "core" / "run.py"),
            str(ctx["work"] / ctx["step"]), "--settings", str(ctx["settings"])]


def run_once(ctx: dict, label: str) -> int:
    print(f"\n=== {ctx['root'].name}: {label} ===", flush=True)
    result = subprocess.run(runner_command(ctx), cwd=ctx["work"],
                            env=ctx["env"], capture_output=True, text=True)
    log = ctx["root"] / f"{label.split()[0]}.log"
    log.write_text(result.stdout + result.stderr)
    tail = (result.stdout + result.stderr).strip().splitlines()[-1:]
    print(f"exit {result.returncode}; last line: {tail}", flush=True)
    return result.returncode


def interrupt(ctx: dict, label: str, marker: str, sig: int) -> tuple[int, str]:
    """Starts the runner, waits for a marker file, and sends a signal."""
    print(f"\n=== {ctx['root'].name}: {label} ===", flush=True)
    log = open(ctx["root"] / f"{label.split()[0]}.log", "w")
    process = subprocess.Popen(runner_command(ctx), cwd=ctx["work"],
                               env=ctx["env"], stdout=log,
                               stderr=subprocess.STDOUT)
    path = ctx["state"] / marker
    deadline = time.time() + 60
    while not path.exists() and time.time() < deadline:
        time.sleep(0.1)
    content = path.read_text() if path.exists() else ""
    process.send_signal(sig)
    code = process.wait(timeout=60)
    print(f"exit {code} after {signal.Signals(sig).name}", flush=True)
    return code, content


def state_of(ctx: dict) -> dict:
    return json.loads((ctx["run_dir"] / "state.json").read_text())


def outcomes(state: dict, stage: str) -> list:
    return [a["outcome"] for a in state["stages"][stage]["attempts"]]


def remote_head(ctx: dict) -> str:
    return git("rev-parse", ctx["branch"], cwd=ctx["remote"]).strip()


def local_head(ctx: dict) -> str:
    return git("rev-parse", "HEAD", cwd=ctx["work"]).strip()


def committed(ctx: dict, rel: str, ref: str = "HEAD") -> str:
    result = subprocess.run([REAL_GIT, "show", f"{ref}:{rel}"], cwd=ctx["work"],
                            capture_output=True, text=True)
    return result.stdout if result.returncode == 0 else ""


def touched_paths(ctx: dict) -> set[str]:
    base = git("rev-list", "--max-parents=0", "HEAD", cwd=ctx["work"]).strip()
    return set(git("log", "--format=", "--name-only", f"{base}..HEAD",
                   cwd=ctx["work"]).split())


def one_commit_per_attempt(ctx: dict) -> bool:
    trailer = ctx["trailer"]
    lines = git("log", f"--format=%(trailers:key={trailer}-Stage,valueonly)"
                f"%(trailers:key={trailer}-Attempt,valueonly)",
                cwd=ctx["work"])
    pairs = [" ".join(chunk.split()) for chunk in lines.split("\n\n")
             if chunk.strip()]
    return len(pairs) == len(set(pairs))


def camera_features(ctx: dict) -> dict:
    return json.loads((ctx["state"] / "camera.json").read_text())["features"]


def camera_view(ctx: dict) -> dict:
    """Returns the values that the fake camera reports for each feature."""
    raw = camera_features(ctx)
    # ExposureMode and ExposureAuto are only read, so the baseline omits them.
    view = {k: v for k, v in raw.items()
            if "@" not in k and k not in ("ExposureMode", "ExposureAuto")}
    view["TriggerMode"] = raw["TriggerMode@FrameStart"]
    if not raw["AcquisitionFrameRateEnable"]:
        view["AcquisitionFrameRate"] = min(69.71556091308594,
                                           1e6 / raw["ExposureTime"])
    return view


def lines_of(ctx: dict, name: str) -> list[str]:
    path = ctx["state"] / name
    return path.read_text().splitlines() if path.exists() else []


def drivers_left() -> list[int]:
    return pids_named(DRIVER_PROCESS)


def start_decoy(ctx: dict) -> subprocess.Popen:
    """Starts a fake driver that the runner did not start."""
    return subprocess.Popen(
        ["python3", str(FAKES_DIR / "vimbax_camera_node")],
        env={**ctx["env"], "HARNESS_DECOY": "1"}, start_new_session=True)


# --- Classifier and parser checks ---------------------------------------------


def classifier_checks(c: Checks) -> None:
    base = time.time()
    samples = {
        "claude epoch": (f"Claude AI usage limit reached|{int(base) + 3600}",
                         "quota", float(int(base) + 3600)),
        "claude reset clock": (
            "You've hit your session limit · resets 3am (America/Chicago)",
            "quota", "future"),
        "codex try again": (
            "You've hit your usage limit. ... or try again at "
            "Nov 23rd, 2026 3:45 AM.", "quota", "future-or-now"),
        "codex usage_limit_reached": ("error: usage_limit_reached", "quota",
                                      None),
        "claude overload": ("API Error: 529 overloaded_error", "transient",
                            None),
        "codex disconnect": ("stream disconnected before completion",
                             "transient", None),
        "unknown": ("API Error: 400 invalid_request_error", "error", None),
    }
    for name, (text, expected, reset) in samples.items():
        stdout = json.dumps({"type": "result", "subtype": "success",
                             "is_error": True, "result": text})
        kind, _ = agents.classify("claude", 1, stdout, "", False, 60)
        parsed = agents.parse_reset(text, base)
        ok = kind == expected
        if reset == "future":
            ok = ok and parsed is not None and parsed > base
        elif reset == "future-or-now":
            ok = ok and parsed is not None and parsed >= base
        elif isinstance(reset, float):
            ok = ok and parsed == reset
        c.check(ok, f"classifier: {name} -> {expected}", f"got {kind}")


def parser_checks(c: Checks) -> None:
    reply = ("vimbax_camera_msgs.srv.FeatureBoolGet_Response(value=True, "
             "error=vimbax_camera_msgs.msg.Error(code=0, text=''))")
    c.check(rig.parse_value("bool", rig.ERROR_RE.sub("error=_", reply)) is True,
            "parser: a bool reply with the value first")
    reply = ("vimbax_camera_msgs.srv.FeatureEnumGet_Response(error=vimbax_"
             "camera_msgs.msg.Error(code=0, text='a, value=x'), "
             "value='Mono8')")
    c.check(rig.parse_value("enum", rig.ERROR_RE.sub("error=_", reply))
            == "Mono8", "parser: an error text with a comma and 'value='")
    c.check(rig.ERROR_RE.search(
        "error=vimbax_camera_msgs.msg.Error(code=-6, text='x')").group(1)
        == "-6", "parser: a negative error code")


# --- Entry point --------------------------------------------------------------


def main(scenarios: dict, argv: list[str]) -> int:
    """Runs the checks and the chosen scenarios, and writes the report."""
    root = Path(argv[1]).resolve()
    if root.exists() and any(root.iterdir()):
        sys.exit(f"{root} must be empty")
    root.mkdir(parents=True, exist_ok=True)
    chosen = argv[2:] or list(scenarios)
    c = Checks()
    classifier_checks(c)
    parser_checks(c)
    for name in chosen:
        if drivers_left():
            sys.exit("a vimbax_camera_node process runs; the dry run will not "
                     "start")
        scenarios[name](root / name, c)

    failed = [r for r in c.results if not r[0]]
    summary = root / "dryrun-report.md"
    summary.write_text("\n".join(
        f"- {'PASS' if ok else 'FAIL'} {name}" + (f" ({d})" if d else "")
        for ok, name, d in c.results) + "\n")
    print(f"\n{len(c.results) - len(failed)}/{len(c.results)} checks passed. "
          f"Report: {summary}")
    return 1 if failed else 0
