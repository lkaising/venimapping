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

from camera import rig, vmbc_readonly
from core.build import Shell
from core.common import (Stop, atomic_write, boot_id, excerpt, group_pids,
                         kill_group, pids_named)


def pid_start_time(pid: int) -> int | None:
    """Reads Linux /proc/<pid>/stat starttime (field 22) to guard against PID reuse."""
    try:
        stat_text = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8")
        rest = stat_text.rsplit(")", 1)[1].split()
        return int(rest[19])
    except (OSError, IndexError, ValueError):
        return None


def _entry_pgid(entry) -> int:
    return int(entry["pgid"]) if isinstance(entry, dict) else int(entry)


def _entry_owned(entry) -> bool:
    pgid = _entry_pgid(entry)
    if not group_pids(pgid):
        return False
    if isinstance(entry, dict) and entry.get("start_time") is not None:
        cur = pid_start_time(pgid)
        if cur is not None and cur != entry["start_time"]:
            # Leader PID was recycled by an unrelated process; do not kill it.
            return False
    return True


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
        shell = Shell(
            env,
            log_dir,
            log_dir / "commands.log",
            on_spawn=self.child_spawned,
            on_exit=self.child_exited,
        )
        prefix = None
        if kind.get("overlay"):
            packages = kind.get("overlay_packages") or [runner.step.package]
            for pkg in packages:
                found_prefix = install_prefix(shell, runner.worktree, pkg)
                if pkg == runner.step.package:
                    prefix = found_prefix
        self.begin(stage, attempt_dir, log_dir, env)
        capture_extra = bool(kind.get("capture_extra_baseline"))
        cli = rig.Cli(shell, settings["namespace"],
                      settings["service_timeout_s"],
                      lambda: self.mark_write("cli-write"),
                      runner.step.read_features)
        driver = rig.Driver(
            shell, settings, self.bare_params(),
            self.launched, self.stopped,
            on_before_xml_launch=lambda name: self.mark_write(f"xml-launch:{name}"),
        )
        session = rig.Rig(
            cli, driver, log_dir,
            lambda: self.ensure_baseline(cli, capture_extra=capture_extra),
            runner.worktree, settings, prefix,
            mark_mutated=self.mark_write,
        )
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

    def mark_write(self, reason: str = "cli-write") -> None:
        camera = self.runner.state["camera"]
        if camera is None:
            return
        if self.runner.state.get("baseline") is None:
            raise rig.CameraError(
                f"refusing potentially mutating camera operation ({reason}) "
                f"before baseline is saved"
            )
        reasons = camera.setdefault("mutation_reasons", [])
        if reason not in reasons:
            reasons.append(reason)
        if not camera.get("wrote") or len(reasons) == 1:
            camera["wrote"] = True
            self.runner.save()
        else:
            self.runner.save()

    def launched(self, pgid: int) -> None:
        camera = self.runner.state.get("camera")
        if camera is None:
            return
        camera["pgids"].append({"pgid": pgid, "start_time": pid_start_time(pgid)})
        camera["driver_launched"] = True
        self.runner.save()

    def stopped(self, pgid: int) -> None:
        camera = self.runner.state.get("camera")
        if camera is None:
            return
        camera["pgids"] = [e for e in camera["pgids"] if _entry_pgid(e) != pgid]
        self.runner.save()

    def child_spawned(self, pgid: int) -> None:
        camera = self.runner.state.get("camera")
        if camera is None:
            return
        children = camera.setdefault("child_pgids", [])
        children.append({"pgid": pgid, "start_time": pid_start_time(pgid)})
        self.runner.save()

    def child_exited(self, pgid: int) -> None:
        camera = self.runner.state.get("camera")
        if camera is None:
            return
        children = camera.get("child_pgids") or []
        camera["child_pgids"] = [e for e in children if _entry_pgid(e) != pgid]
        self.runner.save()

    def ensure_baseline(self, cli: rig.Cli, capture_extra: bool = False) -> None:
        runner = self.runner
        settings = runner.settings["camera"]
        pre_selector = (runner.state.get("camera") or {}).get("pre_driver_selector")
        extra = runner.step.read_features if (capture_extra and runner.step.read_features) else None
        values = rig.snapshot(
            cli,
            extra_features=extra,
            original_selector=pre_selector,
            expected_identity=settings,
        )
        if runner.state["baseline"] is None:
            runner.state["baseline"] = values
            atomic_write(runner.run_dir / "camera-baseline.json",
                         json.dumps(values, indent=2))
            runner.event(f"saved the camera baseline: {values}")
        else:
            # Verify fresh snapshot matches the immutable original baseline
            # before allowing any retry attempt to overwrite camera state.
            orig = runner.state["baseline"]
            diffs = []
            for key in rig.FEATURES:
                if key == "AcquisitionFrameRate" and not orig.get("AcquisitionFrameRateEnable", True):
                    continue
                if key in orig and key in values and not rig.same(key, orig[key], values[key]):
                    diffs.append({"name": key, "original": orig[key], "fresh": values[key]})
            orig_extra = orig.get("extra_features") or {}
            fresh_extra = values.get("extra_features") or {}
            for key, exp in orig_extra.items():
                if fresh_extra.get(key) != exp:
                    diffs.append({"name": key, "original": exp, "fresh": fresh_extra.get(key)})
            if diffs:
                raise rig.CameraError(
                    f"camera state drifted from saved baseline before retry: {diffs}"
                )
        if runner.state.get("camera") is not None:
            runner.state["camera"]["fresh_baseline"] = values
        runner.save()

    # --- Begin and teardown ---------------------------------------------------

    def begin(self, stage: dict, attempt_dir: Path, log_dir: Path,
              env: dict[str, str] | None = None) -> None:
        runner = self.runner
        settings = runner.settings["camera"]
        self.lock = open(runner.run_dir / "camera.lock", "w")
        try:
            fcntl.flock(self.lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            self.lock.close()
            self.lock = None
            raise Stop("another process holds the camera lock",
                       "Make sure that no other runner uses the camera.")
        foreign = pids_named(settings["driver_process"])
        if foreign:
            fcntl.flock(self.lock, fcntl.LOCK_UN)
            self.lock.close()
            self.lock = None
            raise Stop(f"a camera driver is already running: {foreign}. The "
                       f"runner will not take the camera from it.",
                       "Stop that driver, then run the resume command.")
        pre_probe = vmbc_readonly.probe(settings, env or runner.env())
        if pre_probe is not None and not pre_probe.get("ok"):
            fcntl.flock(self.lock, fcntl.LOCK_UN)
            self.lock.close()
            self.lock = None
            raise Stop(
                f"pre-driver VmbC check failed: {pre_probe.get('error')}",
                "Verify camera identity, power, network, and that no other "
                "consumer holds exclusive access. Then resume.",
            )
        pre_selector = None
        if pre_probe is not None:
            pre_selector = (pre_probe.get("features") or {}).get("TriggerSelector")
            if runner.state.get("pre_driver_baseline") is None:
                runner.state["pre_driver_baseline"] = pre_probe
                atomic_write(
                    runner.run_dir / "camera-vmbc-baseline.json",
                    json.dumps(pre_probe, indent=2),
                )
            else:
                drift, drift_notes = vmbc_readonly.compare_probes(
                    runner.state["pre_driver_baseline"], pre_probe
                )
                if drift_notes:
                    runner.event(
                        "pre-driver VmbC note: " + "; ".join(drift_notes)
                    )
                if drift:
                    fcntl.flock(self.lock, fcntl.LOCK_UN)
                    self.lock.close()
                    self.lock = None
                    raise Stop(
                        f"pre-driver VmbC state drifted from immutable original "
                        f"baseline before takeover: {drift}",
                        "Inspect and restore camera state manually before resuming.",
                    )
        runner.state["camera"] = {
            "stage": stage["id"], "attempt_dir": str(attempt_dir),
            "pgids": [], "child_pgids": [], "boot_id": boot_id(), "wrote": False,
            "driver_launched": False,
            "mutation_reasons": [], "teardowns": 0,
            **({"pre_driver_selector": pre_selector} if pre_selector else {}),
        }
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
                             "driver_pids_left": None,
                             "mutation_reasons": list(camera.get("mutation_reasons") or [])}
        failures = []
        same_boot = camera.get("boot_id") == boot_id()
        # Terminate tracked probe and CLI child groups first so no interrupted
        # probe can interact with the subsequently launched restoration driver.
        remaining_children = []
        for entry in list(camera.get("child_pgids") or []):
            pgid = _entry_pgid(entry)
            if same_boot and _entry_owned(entry):
                kill_group(pgid, settings["stop_grace_s"])
            if same_boot and _entry_owned(entry):
                remaining_children.append(entry)
        camera["child_pgids"] = remaining_children
        if remaining_children:
            failures.append(
                f"probe or CLI processes from the stage are still running: "
                f"{[_entry_pgid(e) for e in remaining_children]}"
            )
        remaining_drivers = []
        for entry in list(camera["pgids"]):
            pgid = _entry_pgid(entry)
            if same_boot and _entry_owned(entry):
                kill_group(pgid, settings["stop_grace_s"])
            if same_boot and _entry_owned(entry):
                remaining_drivers.append(entry)
        camera["pgids"] = remaining_drivers
        if camera["pgids"]:
            failures.append(f"processes from the runner's driver launches "
                            f"are still running: {[_entry_pgid(e) for e in camera['pgids']]}")
        foreign = pids_named(settings["driver_process"])
        if foreign:
            failures.append(f"a camera driver that the runner did not start "
                            f"is running, and the runner left it alone: "
                            f"{foreign}")
        if not failures and camera.get("wrote"):
            if runner.state.get("baseline"):
                failures += self.restore(shell, report_data)
            else:
                failures.append(
                    "camera may have been mutated without a saved baseline"
                )
        elif not failures:
            pre_selector = camera.get("pre_driver_selector")
            if camera.get("driver_launched") and pre_selector:
                probe_now = vmbc_readonly.probe(settings, shell.env)
                cur_selector = (
                    (probe_now.get("features") or {}).get("TriggerSelector")
                    if probe_now and probe_now.get("ok")
                    else None
                )
                if cur_selector is not None and cur_selector != pre_selector:
                    failures += self.restore_selector_only(
                        shell, pre_selector, report_data
                    )
                else:
                    report_data["restore"] = "the stage wrote no feature"
            else:
                report_data["restore"] = "the stage wrote no feature"
        left = pids_named(settings["driver_process"])
        report_data["driver_pids_left"] = left
        if left and not failures:
            failures.append(f"a driver process is still running: {left}")
        if not failures and runner.state.get("pre_driver_baseline"):
            post = vmbc_readonly.probe(settings, shell.env)
            if post is not None:
                report_data["vmbc_post_check"] = post
                if not post.get("ok"):
                    failures.append(
                        f"post-cleanup VmbC read-only verification failed: "
                        f"{post.get('error')}"
                    )
                else:
                    diffs, notes = vmbc_readonly.compare_probes(
                        runner.state["pre_driver_baseline"], post
                    )
                    if notes:
                        report_data["vmbc_post_notes"] = notes
                        runner.event(
                            "post-cleanup VmbC note: " + "; ".join(notes)
                        )
                    if diffs:
                        failures.append(
                            f"post-cleanup VmbC read-only features differ from "
                            f"pre-driver baseline: {diffs}"
                        )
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
                      settings["service_timeout_s"], lambda: None,
                      runner.step.read_features)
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
            report_data["restore"] = rig.restore(
                cli, runner.state["baseline"], expected_identity=settings
            )
            report_data["stream_stopped"] = True
        except rig.CameraError as error:
            failures.append(f"could not restore and verify the camera "
                            f"features: {error}")
        try:
            driver.stop_all()
        except rig.CameraError as error:
            failures.append(str(error))
        return failures

    def restore_selector_only(
        self, shell: Shell, original_selector: str, report_data: dict
    ) -> list:
        """Restores only TriggerSelector after a driver-only launch."""
        runner = self.runner
        settings = runner.settings["camera"]

        def guard(value: str) -> None:
            if value != original_selector:
                raise rig.CameraError(
                    f"refused TriggerSelector restore to {value!r}; "
                    f"expected {original_selector!r}"
                )

        cli = rig.Cli(
            shell,
            settings["namespace"],
            settings["service_timeout_s"],
            lambda: (_ for _ in ()).throw(
                rig.CameraError("selector-only restore refuses other writes")
            ),
            runner.step.read_features,
            on_selector_restore=guard,
        )
        driver = rig.Driver(
            shell, settings, self.bare_params(), self.launched, self.stopped
        )
        failures = []
        try:
            driver.launch("driver_restore_selector", bare=True)
            if driver.init_wait("driver_restore_selector") != 0:
                raise rig.CameraError(
                    "the init wait on driver_restore_selector.log failed"
                )
            info = cli.status()
            rig.check_identity(info, settings)
            if info["streaming"]:
                raise rig.CameraError("camera is streaming during selector-only restore")
            restored = cli.restore_selector(original_selector)
            report_data["restore"] = {
                "selector_only": True,
                "TriggerSelector": restored,
            }
        except rig.CameraError as error:
            failures.append(
                f"could not restore TriggerSelector to {original_selector!r}: {error}"
            )
        try:
            driver.stop_all()
        except rig.CameraError as error:
            failures.append(str(error))
        return failures
