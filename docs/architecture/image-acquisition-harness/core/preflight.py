# ------------------------------------------------------------------------------
#  Filename: preflight.py
#
#  Purpose:  Checks in a few minutes that the run of one step can start: the
#            git state, the remote, both CLIs and both Claude accounts, the
#            ROS environment, the build and test, each sanitizer of the step,
#            and a read-only camera answer. Prints one PASS, FAIL, or SKIP
#            line for each item. A step with no camera stage skips the
#            driver and camera items.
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
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from camera import rig

from core import stepconfig
from core.agents import classify
from core.build import Shell
from core.common import (
    Stop,
    driver_process,
    excerpt,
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
        shell = Shell(self.env, scratch, scratch / "camera.log")
        cli = rig.Cli(
            shell,
            settings["namespace"],
            settings["service_timeout_s"],
            lambda: (_ for _ in ()).throw(rig.CameraError("preflight writes nothing")),
        )
        params = scratch / "bare-params.yaml"
        rig.write_bare_params(params, settings)
        driver = rig.Driver(
            shell, settings, params, lambda pgid: None, lambda pgid: None
        )
        detail = ""
        ok = False
        try:
            driver.launch("driver_preflight", bare=True)
            if driver.init_wait("driver_preflight") != 0:
                raise rig.CameraError(
                    f"no init line within {settings['init_wait_s']} s"
                )
            seconds = driver.init_waits["driver_preflight"]["seconds"]
            exposure = cli.get("ExposureTime")
            streaming = cli.streaming()
            ok = not streaming
            detail = (
                f"init after {seconds} s, ExposureTime {exposure}, "
                f"streaming {streaming}"
            )
        except rig.CameraError as error:
            detail = str(error)
        finally:
            try:
                driver.stop_all()
            except rig.CameraError as error:
                detail += f"; {error}"
                ok = False
        left = pids_named(driver_process(self.settings))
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
                AGENT_PROMPT,
            ]
            self.agent_item(
                f"claude account {account['name']}", "claude", command, env, scratch
            )
        codex = self.settings["codex"]
        command = [
            *codex["command"],
            "exec",
            "--json",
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
        self.agent_item("codex", "codex", command, dict(os.environ), scratch)

    def agent_item(
        self, name: str, tool: str, command: list[str], env: dict, scratch: Path
    ) -> None:
        try:
            result = subprocess.run(
                command,
                env=env,
                cwd=scratch,
                capture_output=True,
                text=True,
                stdin=subprocess.DEVNULL,
                timeout=300,
                check=False,
            )
            kind, detail = classify(
                tool, result.returncode, result.stdout, result.stderr, False, 300
            )
        except subprocess.TimeoutExpired:
            kind, detail = "error", "no answer in 300 s"
        except OSError as error:
            kind, detail = "error", str(error)
        self.item(
            kind == "ok",
            f"{name} works",
            "answered" if kind == "ok" else f"{kind}: {excerpt(detail, 300)}",
        )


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
    check = Preflight(step, json.loads(settings.read_text()))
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
        print("SKIP  claude and codex", flush=True)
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
