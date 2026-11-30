# ------------------------------------------------------------------------------
#  Filename: stage.py
#
#  Purpose:  Opens and closes each camera stage of the harness runner: the
#            camera lock, the check for a foreign driver, the baseline
#            snapshot, the driver groups in the run state, and the teardown
#            that stops each driver and restores the baseline values.
#
#  Usage:    from camera.stage import Camera; Camera(runner).run_stage(...)
#
#  Copyright (C) 2026 Logan Kaising.  All rights reserved.
# ------------------------------------------------------------------------------

from __future__ import annotations

import fcntl
import json
import shutil
from pathlib import Path

from camera import rig
from core.build import Shell
from core.common import (Stop, atomic_write, boot_id, excerpt, group_pids,
                         kill_group, pids_named)


def install_prefix(shell: Shell, worktree: Path, package: str) -> Path:
    expected = worktree / "install" / package
    code, output, _ = shell.run(["ros2", "pkg", "prefix", package], 60)
    found = output.strip().splitlines()[-1] if output.strip() else ""
    if code != 0 or Path(found) != expected:
        raise Stop(f"ros2 pkg prefix {package} gives {found!r}, "
                   f"not {expected}",
                   "Make sure that the build of this worktree exists and "
                   "that no other overlay comes first. Then resume.")
    return expected


class Camera:
    """The camera stages of one runner. The run state records each one."""

    def __init__(self, runner) -> None:
        self.runner = runner
        self.lock = None

    def run_stage(self, stage: dict, attempt: dict, attempt_dir: Path,
                  out_dir: Path) -> tuple[str, str]:
        runner = self.runner
        kind = runner.step.kinds[stage["kind"]]
        settings = runner.settings["camera"]
        log_dir = runner.log_dir(stage, attempt, out_dir)
        env = runner.env()
        shell = Shell(env, log_dir, log_dir / "commands.log")
        prefix = None
        if kind.get("overlay"):
            prefix = install_prefix(shell, runner.worktree,
                                    runner.step.package)
        self.begin(stage, attempt_dir, log_dir)
        cli = rig.Cli(shell, settings["namespace"],
                      settings["service_timeout_s"], self.mark_write,
                      runner.step.read_features)
        driver = rig.Driver(shell, settings, self.bare_params(),
                            self.launched, self.stopped)
        session = rig.Rig(cli, driver, log_dir,
                          lambda: self.ensure_baseline(cli), runner.worktree,
                          settings, prefix)
        result: dict = {"passed": False, "repairable": False}
        try:
            try:
                result.update(kind["run"](runner, session, attempt_dir,
                                          out_dir))
            except rig.CheckFailed as failed:
                result.update(passed=False, repairable=failed.repairable,
                              detail=str(failed), failed_check=failed.check)
            except rig.CameraError as error:
                session.record("camera", False, str(error))
                result.update(passed=False, repairable=False,
                              detail=f"camera error: {error}")
        finally:
            cleanup = self.teardown()
            if cleanup is not None and cleanup.exists():
                shutil.copytree(cleanup, log_dir / cleanup.name)
        result.update(session.result())
        result["log_dir"] = attempt["log_dir"]
        atomic_write(log_dir / "results.json", json.dumps(result, indent=2))
        attempt["result"] = result
        runner.event(f"{stage['id']} "
                     f"{'passed' if result['passed'] else 'failed'}"
                     f": {excerpt(result.get('detail', ''), 300)}")
        return "ok", ""

    # --- Run state ------------------------------------------------------------

    def bare_params(self) -> Path:
        path = self.runner.run_dir / "bare-params.yaml"
        rig.write_bare_params(path, self.runner.settings["camera"])
        return path

    def mark_write(self) -> None:
        camera = self.runner.state["camera"]
        if camera is not None and not camera.get("wrote"):
            camera["wrote"] = True
            self.runner.save()

    def launched(self, pgid: int) -> None:
        self.runner.state["camera"]["pgids"].append(pgid)
        self.runner.save()

    def stopped(self, pgid: int) -> None:
        if pgid in self.runner.state["camera"]["pgids"]:
            self.runner.state["camera"]["pgids"].remove(pgid)
        self.runner.save()

    def ensure_baseline(self, cli: rig.Cli) -> None:
        runner = self.runner
        if runner.state["baseline"] is not None:
            return
        values = rig.snapshot(cli)
        runner.state["baseline"] = values
        atomic_write(runner.run_dir / "camera-baseline.json",
                     json.dumps(values, indent=2))
        runner.event(f"saved the camera baseline: {values}")
        runner.save()

    # --- Begin and teardown ---------------------------------------------------

    def begin(self, stage: dict, attempt_dir: Path, log_dir: Path) -> None:
        runner = self.runner
        settings = runner.settings["camera"]
        self.lock = open(runner.run_dir / "camera.lock", "w")
        try:
            fcntl.flock(self.lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise Stop("another process holds the camera lock",
                       "Make sure that no other runner uses the camera.")
        foreign = pids_named(settings["driver_process"])
        if foreign:
            raise Stop(f"a camera driver is already running: {foreign}. The "
                       f"runner will not take the camera from it.",
                       "Stop that driver, then run the resume command.")
        runner.state["camera"] = {
            "stage": stage["id"], "attempt_dir": str(attempt_dir),
            "pgids": [], "boot_id": boot_id(), "wrote": False,
            "teardowns": 0}
        runner.save()

    def teardown(self) -> Path | None:
        """Stops each driver, restores the baseline, and verifies both."""
        runner = self.runner
        camera = runner.state["camera"]
        if camera is None:
            return None
        settings = runner.settings["camera"]
        camera["teardowns"] = camera.get("teardowns", 0) + 1
        folder = Path(camera["attempt_dir"]) / f"cleanup-{camera['teardowns']}"
        shell = Shell(runner.env(), folder, folder / "commands.log")
        report_data: dict = {"stream_stopped": None, "restore": None,
                             "driver_pids_left": None}
        failures = []
        same_boot = camera.get("boot_id") == boot_id()
        for pgid in list(camera["pgids"]):
            if same_boot and group_pids(pgid):
                kill_group(pgid, settings["stop_grace_s"])
            if not same_boot or not group_pids(pgid):
                camera["pgids"].remove(pgid)
        if camera["pgids"]:
            failures.append(f"processes from the runner's driver launches "
                            f"are still running: {camera['pgids']}")
        foreign = pids_named(settings["driver_process"])
        if foreign:
            failures.append(f"a camera driver that the runner did not start "
                            f"is running, and the runner left it alone: "
                            f"{foreign}")
        if not failures and camera.get("wrote") and runner.state["baseline"]:
            failures += self.restore(shell, report_data)
        elif not failures:
            report_data["restore"] = "the stage wrote no feature"
        left = pids_named(settings["driver_process"])
        report_data["driver_pids_left"] = left
        if left and not failures:
            failures.append(f"a driver process is still running: {left}")
        shell.run(["ros2", "daemon", "stop"], 30)
        atomic_write(folder / "camera-cleanup.json",
                     json.dumps({**report_data, "errors": failures}, indent=2))
        if failures:
            camera["dirty"] = True
            detail = " | ".join(failures)
            runner.record_error("camera-cleanup", camera["stage"], None,
                                detail)
            runner.save()
            raise Stop(f"the camera cleanup could not be verified: {detail}",
                       f"The camera may hold changed values. The baseline is "
                       f"in {runner.run_dir / 'camera-baseline.json'}. Fix "
                       f"the cause, then run the resume command. The runner "
                       f"tries the cleanup again first. Logs: {folder}")
        runner.state["camera"] = None
        if self.lock is not None:
            fcntl.flock(self.lock, fcntl.LOCK_UN)
            self.lock.close()
            self.lock = None
        runner.event("camera cleanup verified")
        runner.save()
        return folder

    def restore(self, shell: Shell, report_data: dict) -> list:
        runner = self.runner
        settings = runner.settings["camera"]
        cli = rig.Cli(shell, settings["namespace"],
                      settings["service_timeout_s"], lambda: None)
        pgids: list[int] = []
        driver = rig.Driver(shell, settings, self.bare_params(),
                            lambda pgid: (pgids.append(pgid),
                                          self.launched(pgid)),
                            self.stopped)
        failures = []
        try:
            driver.launch("driver_restore", bare=True)
            if driver.init_wait("driver_restore") != 0:
                raise rig.CameraError("the init wait on driver_restore.log "
                                      "failed")
            report_data["restore"] = rig.restore(cli, runner.state["baseline"])
            report_data["stream_stopped"] = True
        except rig.CameraError as error:
            failures.append(f"could not restore and verify the camera "
                            f"features: {error}")
        try:
            driver.stop_all()
        except rig.CameraError as error:
            failures.append(str(error))
        return failures
