# ------------------------------------------------------------------------------
#  Filename: preflight.py
#
#  Purpose:  Checks in a few minutes that the run of one step can start: the
#            git state, the remote, both CLIs and both Claude accounts, the
#            ROS environment, the build and test, each sanitizer of the step,
#            DDS delivery in the test environment, and a read-only camera
#            answer. Prints one PASS, FAIL, or SKIP line for each item. A
#            step with no camera stage skips the driver and camera items. A
#            step without test_env in its settings skips the DDS item.
#
#  Usage:    python3 docs/architecture/image-acquisition-harness/core/preflight.py
#            <step folder> [--settings <file>] [--skip-camera] [--skip-agents]
#
#  Copyright (C) 2026 Logan Kaising.  All rights reserved.
# ------------------------------------------------------------------------------

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from camera import rig, vmbc_readonly

from core import stepconfig
from core.agents import classify, codex_model, gemini_command, gemini_settings
from core.build import Shell
from core.common import (
    Stop,
    apply_test_env,
    driver_process,
    excerpt,
    group_pids,
    kill_group,
    pids_named,
    ros_env,
)

# --- Configuration ------------------------------------------------------------

AGENT_PROMPT = "Reply with the single word OK. Do not use any tool."

# A small threaded program for the sanitizer item. It has no data race, so
# it exits 0 when the sanitizer runtime can start.
SANITIZER_PROGRAM = """#include <atomic>
#include <thread>
int main() {
  std::atomic<int> count{0};
  std::thread a([&] { ++count; });
  std::thread b([&] { ++count; });
  a.join();
  b.join();
  return count == 2 ? 0 : 1;
}
"""

# The two processes of the DDS item. The publisher uses the QoS of the
# driver publisher. The subscriber writes a file when the message arrives,
# and the publisher stops when it sees the file.
DDS_PROGRAM = """import sys
import time
from pathlib import Path

import rclpy
from rclpy.qos import DurabilityPolicy, HistoryPolicy, QoSProfile
from rclpy.qos import ReliabilityPolicy
from std_msgs.msg import String

mode, topic, token, limit, done = sys.argv[1:6]
deadline = time.monotonic() + float(limit)
rclpy.init()
node = rclpy.create_node(f"preflight_dds_{mode}")
qos = QoSProfile(depth=10, history=HistoryPolicy.KEEP_LAST,
                 reliability=ReliabilityPolicy.RELIABLE,
                 durability=DurabilityPolicy.VOLATILE)
code = 1
try:
    if mode == "sub":
        got = []
        node.create_subscription(String, topic, lambda m: got.append(m.data),
                                 qos)
        while not got and time.monotonic() < deadline:
            rclpy.spin_once(node, timeout_sec=0.05)
        if got and got[0] == token:
            Path(done).write_text(token)
            code = 0
        print(f"received {got[:1]}", flush=True)
    else:
        publisher = node.create_publisher(String, topic, qos)
        while (publisher.get_subscription_count() < 1
               and time.monotonic() < deadline):
            time.sleep(0.05)
        print(f"matched {publisher.get_subscription_count()}", flush=True)
        while not Path(done).exists() and time.monotonic() < deadline:
            publisher.publish(String(data=token))
            time.sleep(0.1)
        code = 0 if Path(done).exists() else 1
finally:
    node.destroy_node()
    rclpy.shutdown()
sys.exit(code)
"""
DDS_LIMIT_S = 10.0


def ros2_daemons() -> list[int]:
    """Returns the ros2 CLI daemon processes. The daemon runs as python3 -c
    with the ros2cli.daemon module in its command line."""
    found = []
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit():
            continue
        try:
            argv = (entry / "cmdline").read_bytes()
        except OSError:
            continue
        if b"ros2cli.daemon" in argv:
            found.append(int(entry.name))
    return found


class Preflight:
    def __init__(self, step: stepconfig.StepConfig, settings: dict) -> None:
        self.step = step
        self.settings = settings
        self.worktree = Path(
            self.git("rev-parse", "--show-toplevel", cwd=step.home)[1].strip()
        )
        self.failures = 0
        self.env: dict[str, str] | None = None

    def item(self, ok: bool, name: str, detail: str = "") -> bool:
        if not ok:
            self.failures += 1
        print(
            f"{'PASS' if ok else 'FAIL'}  {name}" + (f"  [{detail}]" if detail else ""),
            flush=True,
        )
        return ok

    def git(self, *args: str, cwd: Path | None = None) -> tuple[int, str]:
        env = dict(os.environ, GIT_TERMINAL_PROMPT="0")
        env.setdefault("GIT_SSH_COMMAND", "ssh -o BatchMode=yes")
        result = subprocess.run(
            ["git", *args],
            cwd=cwd or self.worktree,
            env=env,
            capture_output=True,
            text=True,
            stdin=subprocess.DEVNULL,
            timeout=60,
            check=False,
        )
        return result.returncode, result.stdout + result.stderr

    # --- Items ----------------------------------------------------------------

    def git_items(self) -> None:
        branch = self.git("rev-parse", "--abbrev-ref", "HEAD")[1].strip()
        want = self.settings["branch"]
        self.item(branch == want, "branch", f"on {branch}, want {want}")
        code, status = self.git("status", "--porcelain=v1", "-uall")
        self.item(
            code == 0 and not status.strip(),
            "worktree is clean",
            excerpt(status, 200) or "no changes",
        )
        remote = self.settings["remote"]
        code, listing = self.git("ls-remote", remote, f"refs/heads/{want}")
        remote_head = listing.split("\t")[0].strip() if code == 0 else ""
        local = self.git("rev-parse", "HEAD")[1].strip()
        self.item(
            code == 0 and bool(remote_head),
            "remote is reachable",
            f"{remote}/{want} at {remote_head[:11] or excerpt(listing)}",
        )
        self.item(
            remote_head == local,
            "remote branch has the local HEAD",
            f"local {local[:11]}, remote {remote_head[:11]}",
        )

    def run_items(self) -> None:
        run_dir = Path(self.settings["run_dir"])
        state = run_dir / "state.json"
        if state.exists():
            data = json.loads(state.read_text())
            self.item(
                True,
                "run folder",
                f"{run_dir} holds a run with status "
                f"{data.get('status')}; the run command resumes it",
            )
        else:
            self.item(
                not run_dir.exists() or not any(run_dir.iterdir()),
                "run folder",
                f"{run_dir} is new; the run starts fresh",
            )

    def driver_item(self) -> bool:
        found = pids_named(driver_process(self.settings))
        return self.item(
            not found,
            "no camera driver is running",
            f"running: {found}" if found else "none",
        )

    def env_item(self) -> bool:
        try:
            self.env = ros_env(self.worktree / self.settings["env_script"])
        except Stop as error:
            return self.item(False, "environment loads", str(error))
        apply_test_env(self.env, self.settings)
        defaults = self.worktree / ".devcontainer/colcon-defaults.yaml"
        if defaults.is_file():
            self.env.setdefault("COLCON_DEFAULTS_FILE", str(defaults))
        tools = [
            name
            for name in ("ros2", "colcon")
            if not any(
                Path(p, name).exists() for p in self.env.get("PATH", "").split(":")
            )
        ]
        rmw = self.env.get("RMW_IMPLEMENTATION", "default")
        return self.item(
            not tools,
            "environment loads",
            f"missing {tools}" if tools else f"rmw={rmw}",
        )

    def python_item(self) -> None:
        step = self.step
        ok, parts, errors = True, [], ""
        if step.test_modules:
            code = (
                f"import {', '.join(step.test_modules)}; print("
                + ", ".join(f"{m}.__version__" for m in step.test_versions)
                + ")"
            )
            result = subprocess.run(
                ["python3", "-c", code],
                env=self.env,
                capture_output=True,
                text=True,
                timeout=60,
                check=False,
            )
            ok = result.returncode == 0
            errors += result.stderr
            if step.test_versions:
                parts.append(
                    f"{' and '.join(step.test_versions)} {result.stdout.strip()}"
                )
        for package in step.test_packages:
            prefix = subprocess.run(
                ["ros2", "pkg", "prefix", package],
                env=self.env,
                capture_output=True,
                text=True,
                timeout=60,
                check=False,
            )
            ok = ok and prefix.returncode == 0
            errors += prefix.stderr
            parts.append(f"{package} at {prefix.stdout.strip()}")
        self.item(
            ok, "test packages exist", ", ".join(parts) if ok else excerpt(errors, 300)
        )

    def build_item(self, scratch: Path) -> None:
        shell = Shell(self.env, scratch, scratch / "build.log")
        colcon = self.settings["build"]["colcon"]
        code, _, _ = shell.run(
            [*colcon, "build", "--symlink-install"],
            self.settings["build"]["timeout_s"],
            cwd=self.worktree,
        )
        self.item(
            code == 0,
            "workspace build",
            f"colcon build --symlink-install exit {code}; log {scratch / 'build.log'}",
        )
        package = self.step.package
        code, _output, _ = shell.run(
            [
                *colcon,
                "test",
                "--packages-select",
                package,
                "--return-code-on-test-failure",
            ],
            self.settings["build"]["timeout_s"],
            cwd=self.worktree,
        )
        self.item(
            code == 0,
            f"{self.step.package_label} test runs",
            f"colcon test --packages-select {package} exit {code}",
        )
        defaults = self.env.get("COLCON_DEFAULTS_FILE")
        self.env = ros_env(self.worktree / self.settings["env_script"])
        apply_test_env(self.env, self.settings)
        if defaults:
            self.env["COLCON_DEFAULTS_FILE"] = defaults
        result = subprocess.run(
            ["ros2", "pkg", "prefix", package],
            env=self.env,
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
        expected = self.worktree / "install" / package
        found = result.stdout.strip()
        self.item(
            Path(found) == expected,
            "this worktree's overlay comes first",
            f"ros2 pkg prefix gives {found or excerpt(result.stderr)}",
        )

    def camera_item(self, scratch: Path) -> None:
        settings = self.settings["camera"]
        foreign = pids_named(driver_process(self.settings))
        if foreign:
            self.item(
                False,
                "camera answers (read only)",
                f"foreign camera driver started before probe: {foreign}",
            )
            return
        shell = Shell(self.env, scratch, scratch / "camera.log")
        pre_probe = vmbc_readonly.probe(settings, self.env)
        pre_features = (pre_probe.get("features") or {}) if (pre_probe and pre_probe.get("ok")) else None
        orig_selector: dict[str, str | None] = {
            "value": pre_features.get("TriggerSelector") if pre_features else None
        }
        record: dict = {
            "vmbc_pre": pre_probe,
            "original_selector": orig_selector["value"],
        }
        # Persist the original selector durably BEFORE launching any driver.
        (scratch / "preflight-camera.json").write_text(json.dumps(record, indent=2))
        if pre_probe is not None and not pre_probe.get("ok"):
            self.item(
                False,
                "camera answers (read only)",
                f"pre-driver VmbC check failed: {pre_probe.get('error')}; "
                f"log {scratch / 'preflight-camera.json'}",
            )
            return

        def refuse_write() -> None:
            raise rig.CameraError("preflight writes nothing")

        def guard_selector_restore(value: str) -> None:
            expected = orig_selector["value"]
            if expected is None or value != expected:
                raise rig.CameraError(
                    f"preflight only allows restoring TriggerSelector to "
                    f"{expected!r}, refused {value!r}"
                )

        cli = rig.Cli(
            shell,
            settings["namespace"],
            settings["service_timeout_s"],
            refuse_write,
            on_selector_restore=guard_selector_restore,
        )
        params = scratch / "bare-params.yaml"
        rig.write_bare_params(params, settings)
        driver = rig.Driver(
            shell, settings, params, lambda pgid: None, lambda pgid: None
        )
        detail = ""
        ok = False
        driver_ready = False
        identity_ok = False
        was_streaming = False
        try:
            driver.launch("driver_preflight", bare=True)
            if driver.init_wait("driver_preflight") != 0:
                raise rig.CameraError(
                    f"no init line within {settings['init_wait_s']} s"
                )
            driver_ready = True
            seconds = driver.init_waits["driver_preflight"]["seconds"]
            if orig_selector["value"] is None:
                orig_selector["value"] = cli.get("TriggerSelector")
                record["original_selector"] = orig_selector["value"]
                (scratch / "preflight-camera.json").write_text(
                    json.dumps(record, indent=2)
                )
            info = cli.status()
            record["status"] = info
            rig.check_identity(info, settings)
            identity_ok = True
            was_streaming = bool(info["streaming"])
            exposure = cli.get("ExposureTime")
            record["exposure_time"] = exposure
            ok = not was_streaming
            detail = (
                f"init after {seconds} s, ExposureTime {exposure}, "
                f"streaming {was_streaming}, "
                f"TriggerSelector {orig_selector['value']}"
            )
        except rig.CameraError as error:
            detail = str(error)
        finally:
            # Restrict selector restoration strictly to the confirmed camera.
            if driver_ready and identity_ok and not was_streaming and orig_selector["value"] is not None:
                try:
                    restored = cli.restore_selector(orig_selector["value"])
                    record["selector_after_restore"] = restored
                except rig.CameraError as error:
                    detail += f"; selector restore failed: {error}"
                    ok = False
            try:
                driver.stop_all()
            except rig.CameraError as error:
                detail += f"; {error}"
                ok = False
        left = pids_named(driver_process(self.settings))
        if pre_probe is not None and not left:
            post_probe = vmbc_readonly.probe(settings, self.env)
            record["vmbc_post"] = post_probe
            if post_probe is None or not post_probe.get("ok"):
                err = post_probe.get("error") if post_probe else "probe skipped"
                detail += f"; post-preflight VmbC check failed: {err}"
                ok = False
            else:
                diffs, notes = vmbc_readonly.compare_probes(pre_probe, post_probe)
                # If init timed out or streaming prevented in-driver restore and
                # ONLY TriggerSelector drifted on the VmbC-verified camera,
                # recover TriggerSelector via bare driver (with identity check).
                if (
                    len(diffs) == 1
                    and diffs[0]["name"] == "TriggerSelector"
                    and orig_selector["value"] is not None
                    and not was_streaming
                ):
                    rec_driver = rig.Driver(
                        shell, settings, params, lambda pgid: None, lambda pgid: None
                    )
                    try:
                        rec_driver.launch("driver_preflight_recover", bare=True)
                        if rec_driver.init_wait("driver_preflight_recover") == 0:
                            rinfo = cli.status()
                            rig.check_identity(rinfo, settings)
                            if not rinfo["streaming"]:
                                record["selector_recovered"] = cli.restore_selector(
                                    orig_selector["value"]
                                )
                    except rig.CameraError as rec_err:
                        detail += f"; selector recovery failed: {rec_err}"
                    finally:
                        try:
                            rec_driver.stop_all()
                        except rig.CameraError as rec_err:
                            detail += f"; {rec_err}"
                    left = pids_named(driver_process(self.settings))
                    if not left:
                        post_probe = vmbc_readonly.probe(settings, self.env)
                        record["vmbc_post"] = post_probe
                        if post_probe and post_probe.get("ok"):
                            diffs, notes = vmbc_readonly.compare_probes(
                                pre_probe, post_probe
                            )
                record["vmbc_diffs"] = diffs
                if notes:
                    record["vmbc_notes"] = notes
                    detail += f"; {'; '.join(notes)}"
                if diffs:
                    detail += f"; post-preflight camera features changed: {diffs}"
                    ok = False
        (scratch / "preflight-camera.json").write_text(json.dumps(record, indent=2))
        self.item(
            ok and not left,
            "camera answers (read only)",
            f"{detail}; drivers left: {left or 'none'}; log {scratch / 'camera.log'}",
        )

    def sanitizer_item(self, scratch: Path, sanitizer: str) -> None:
        """Builds a small threaded program and runs it under the prefix."""
        prefix = self.settings["sanitize"]["prefix"]
        folder = scratch / f"sanitize-{sanitizer}"
        folder.mkdir(parents=True, exist_ok=True)
        source = folder / "program.cpp"
        source.write_text(SANITIZER_PROGRAM)
        shell = Shell(self.env, folder, folder / "commands.log")
        name = f"{sanitizer} sanitizer starts"
        try:
            code, output, _ = shell.run(
                [
                    "g++",
                    f"-fsanitize={sanitizer}",
                    "-g",
                    "-O1",
                    "-pthread",
                    str(source),
                    "-o",
                    str(folder / "program"),
                ],
                120,
            )
            if code != 0:
                self.item(False, name, f"g++ exit {code}: {excerpt(output, 300)}")
                return
            plain, plain_out, _ = shell.run([str(folder / "program")], 60)
            code, output, _ = shell.run([*prefix, str(folder / "program")], 60)
        except OSError as error:
            self.item(False, name, str(error))
            return
        first = (plain_out.strip().splitlines() or ["no output"])[0]
        self.item(
            code == 0,
            name,
            f"under {' '.join(prefix)}: exit {code}"
            + (f" ({excerpt(output, 200)})" if code else "")
            + f"; without the prefix: exit {plain}"
            + (f" ({excerpt(first, 200)})" if plain else "")
            + f"; log {folder / 'commands.log'}",
        )

    def dds_item(self, scratch: Path) -> None:
        """Shows that two processes in the test environment match and deliver
        one message, and that no other node runs in the test domain."""
        env = self.env
        folder = scratch / "dds"
        folder.mkdir(parents=True, exist_ok=True)
        program = folder / "dds_probe.py"
        program.write_text(DDS_PROGRAM)
        shell = Shell(env, folder, folder / "commands.log")
        where = (
            f"domain {env.get('ROS_DOMAIN_ID', 'unset')}, range "
            f"{env.get('ROS_AUTOMATIC_DISCOVERY_RANGE', 'unset')}, rmw "
            f"{env.get('RMW_IMPLEMENTATION', 'default')}"
        )
        daemons = ros2_daemons()
        code, output, _ = shell.run(
            ["ros2", "node", "list", "--no-daemon", "--all", "--spin-time", "2"], 60
        )
        # The CLI adds its own hidden node to the graph while it lists.
        others = [
            line.strip()
            for line in output.splitlines()
            if line.strip().startswith("/") and not line.strip().startswith("/_ros2cli")
        ]
        token = f"preflight-{os.getpid()}"
        topic = f"/preflight_dds_{os.getpid()}"
        done = folder / "received"
        done.unlink(missing_ok=True)
        groups = []
        start = time.monotonic()
        try:
            for mode in ("sub", "pub"):
                log = open(folder / f"{mode}.log", "w")  # noqa: SIM115
                groups.append(
                    subprocess.Popen(
                        [
                            "python3",
                            str(program),
                            mode,
                            topic,
                            token,
                            str(DDS_LIMIT_S),
                            str(done),
                        ],
                        cwd=folder,
                        env=env,
                        stdin=subprocess.DEVNULL,
                        stdout=log,
                        stderr=subprocess.STDOUT,
                        start_new_session=True,
                    )
                )
                log.close()
            codes = [p.wait(timeout=DDS_LIMIT_S + 20) for p in groups]
        except (OSError, subprocess.TimeoutExpired) as error:
            codes = [str(error)]
        finally:
            for process in groups:
                kill_group(process.pid, 2)
        seconds = time.monotonic() - start
        left = [pid for p in groups for pid in group_pids(p.pid)]
        new_daemons = [pid for pid in ros2_daemons() if pid not in daemons]
        delivered = codes == [0, 0] and done.is_file()
        ok = code == 0 and not others and delivered and not left and not new_daemons
        self.item(
            ok,
            "DDS delivers in the test environment",
            f"{where}; node list exit {code}, other nodes: {others or 'none'}; "
            f"publisher and subscriber exit {codes}, message "
            f"{'delivered' if delivered else 'not delivered'} in {seconds:.1f} s; "
            f"processes left: {left or 'none'}; new ros2 daemons: "
            f"{new_daemons or 'none'}; logs in {folder}",
        )

    def agent_items(self, scratch: Path) -> None:
        claude = self.settings["claude"]
        for account in claude.get("accounts") or [
            {"name": "default", "config_dir": None}
        ]:
            env = dict(os.environ)
            env.pop("CLAUDE_CONFIG_DIR", None)
            if account["config_dir"]:
                env["CLAUDE_CONFIG_DIR"] = os.path.expanduser(account["config_dir"])
            command = [
                *claude["command"],
                "-p",
                "--output-format",
                "json",
                "--no-session-persistence",
                "--permission-prompts",
                "none",
                *(["--model", claude["model"]] if claude.get("model") else []),
                AGENT_PROMPT,
            ]
            label = (
                f"claude account {account['name']} ({claude['model']})"
                if claude.get("model")
                else f"claude account {account['name']}"
            )
            self.agent_item(label, "claude", command, env, scratch)
        codex = self.settings["codex"]
        command = [
            *codex["command"],
            "exec",
            "--json",
            *codex_model(codex),
            "--sandbox",
            "read-only",
            "--skip-git-repo-check",
            "--ephemeral",
            "--color",
            "never",
            "-C",
            str(scratch),
            AGENT_PROMPT,
        ]
        # A pinned model is in the item name, so the output shows which
        # model answered.
        name = f"codex {codex['model']}" if codex.get("model") else "codex"
        self.agent_item(name, "codex", command, dict(os.environ), scratch)
        if stepconfig.uses_tool(self.step.kinds, "gemini"):
            self.gemini_item(scratch)

    def gemini_item(self, scratch: Path) -> None:
        """Gemini answers, and its terminal sandbox works.

        The session settings let a shell command run only in the sandbox.
        So the file that the command makes shows that the sandbox works.
        """
        gemini = self.settings.get("gemini") or {}
        if not gemini.get("command") or not gemini.get("model"):
            self.item(False, "gemini works", "settings.gemini has no command or model")
            return
        folder = scratch / "gemini"
        folder.mkdir()
        proof = folder / "sandbox.txt"
        command = gemini_command(
            gemini, gemini_settings(folder, [str(self.worktree)])
        )
        prompt = (
            f"Run this shell command one time: echo sandbox-works > {proof}\n"
            f"Then reply with the word READY.\n"
        )

        def wrote_proof() -> str:
            text = proof.read_text().strip() if proof.is_file() else ""
            return "" if text == "sandbox-works" else "the shell command did not run"

        self.agent_item(
            f"gemini {gemini['model']}",
            "gemini",
            command,
            dict(os.environ),
            folder,
            prompt=prompt,
            verify=wrote_proof,
        )

    def agent_item(
        self,
        name: str,
        tool: str,
        command: list[str],
        env: dict,
        scratch: Path,
        prompt: str = "",
        verify: Callable[[], str] | None = None,
    ) -> None:
        try:
            result = subprocess.run(
                command,
                env=env,
                cwd=scratch,
                capture_output=True,
                text=True,
                **({"input": prompt} if prompt else {"stdin": subprocess.DEVNULL}),
                timeout=300,
                check=False,
            )
            kind, detail = classify(
                tool, result.returncode, result.stdout, result.stderr, False, 300
            )
            problem = verify() if verify and kind == "ok" else ""
            if problem:
                kind, detail = "error", problem
        except subprocess.TimeoutExpired:
            kind, detail = "error", "no answer in 300 s"
        except OSError as error:
            kind, detail = "error", str(error)
        summary = "answered"
        if kind != "ok":
            # Prefer the leading structured error message (for example a quota
            # message with its reset time) over trailing CLI warning banners.
            trimmed = detail.strip()
            snippet = trimmed[:300] if len(trimmed) > 300 else trimmed
            summary = f"{kind}: {snippet}"
        self.item(kind == "ok", f"{name} works", summary)


# --- Entry point --------------------------------------------------------------


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Checks that the run of a step can start."
    )
    parser.add_argument(
        "step",
        type=Path,
        help="the step folder, for example docs/architecture/image-acquisition-step-1",
    )
    parser.add_argument(
        "--settings",
        type=Path,
        help="the settings file; the default is the one that the step config names",
    )
    parser.add_argument("--skip-camera", action="store_true")
    parser.add_argument("--skip-agents", action="store_true")
    args = parser.parse_args()
    step = stepconfig.load(args.step)
    settings = args.settings or step.settings_file
    values = json.loads(settings.read_text())
    check = Preflight(step, values)
    scratch = Path(tempfile.mkdtemp(prefix=f"{step.scope}-preflight-"))
    print(f"preflight logs: {scratch}", flush=True)

    camera = stepconfig.uses_camera(step)
    check.git_items()
    check.run_items()
    if camera:
        driver_free = check.driver_item()
    else:
        print(
            "SKIP  no camera driver is running  [no stage of "
            f"{step.name} uses the camera]",
            flush=True,
        )
    if check.env_item():
        check.python_item()
        check.build_item(scratch)
        for sanitizer in step.sanitizers:
            check.sanitizer_item(scratch, sanitizer)
        if values.get("test_env"):
            check.dds_item(scratch)
        for step_item in step.preflight_items:
            step_item(check, scratch)
        if not camera:
            print(
                "SKIP  camera answers (read only)  [no stage of "
                f"{step.name} uses the camera]",
                flush=True,
            )
        elif args.skip_camera:
            print("SKIP  camera answers (read only)", flush=True)
        elif driver_free:
            check.camera_item(scratch)
        else:
            check.item(
                False,
                "camera answers (read only)",
                "not tried while another driver runs",
            )
    if args.skip_agents:
        gemini = stepconfig.uses_tool(step.kinds, "gemini")
        print(f"SKIP  claude{', codex, and gemini' if gemini else ' and codex'}", flush=True)
    else:
        check.agent_items(scratch)
    print(
        f"\npreflight: {'PASS' if check.failures == 0 else 'FAIL'} "
        f"({check.failures} failed)",
        flush=True,
    )
    return 0 if check.failures == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
