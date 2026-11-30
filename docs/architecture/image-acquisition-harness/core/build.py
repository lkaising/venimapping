# ------------------------------------------------------------------------------
#  Filename: build.py
#
#  Purpose:  Runs commands for the harness stages with a transcript, and runs
#            the build stage: the colcon build and colcon test of the step
#            package, the test-result summary, and the check that each
#            required test reported a result.
#
#  Usage:    from core.build import Shell, build_and_test
#
#  Copyright (C) 2026 Logan Kaising.  All rights reserved.
# ------------------------------------------------------------------------------

from __future__ import annotations

import re
import shlex
import subprocess
import time
from pathlib import Path

from core.common import kill_group

# --- Configuration ------------------------------------------------------------

SUMMARY_RE = re.compile(
    r"Summary: (\d+) tests?, (\d+) errors?, (\d+) failures?, (\d+) skipped")


# --- Commands -----------------------------------------------------------------


class Shell:
    """Runs commands in the ROS environment and writes a transcript."""

    def __init__(self, env: dict[str, str], cwd: Path, transcript: Path) -> None:
        self.env = env
        self.cwd = cwd
        self.transcript = transcript
        cwd.mkdir(parents=True, exist_ok=True)

    def note(self, text: str) -> None:
        with open(self.transcript, "a", encoding="utf-8") as log:
            log.write(text.rstrip("\n") + "\n\n")

    def run(self, argv: list[str], timeout: float,
            cwd: Path | None = None) -> tuple[int, str, float]:
        start = time.monotonic()
        process = subprocess.Popen(
            argv, cwd=cwd or self.cwd, env=self.env, stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
            start_new_session=True)
        try:
            output, _ = process.communicate(timeout=timeout)
            code = process.returncode
        except subprocess.TimeoutExpired:
            kill_group(process.pid, 2)
            output, _ = process.communicate()
            output += "\n[the runner killed the command at its time limit]"
            code = 124
        elapsed = time.monotonic() - start
        self.note(f"$ {shlex.join(argv)}\n{output.rstrip()}\n"
                  f"[exit {code}, {elapsed:.2f} s]")
        return code, output, elapsed


# --- Build and test -----------------------------------------------------------


def build_and_test(shell: Shell, colcon: list[str], worktree: Path,
                   timeout_s: float, package: str, test_names: list[str],
                   ids: tuple[str, str],
                   prebuilds: list[tuple[str, str, str, str]]) -> dict:
    """Builds the prebuilds that are missing, then builds and tests package."""
    checks = []

    def record(check: str, passed: bool, detail: str) -> bool:
        checks.append({"id": check, "passed": passed, "detail": detail})
        shell.note(f"# check {check}: {'PASS' if passed else 'FAIL'} {detail}")
        return passed

    def colcon_run(*args: str) -> tuple[int, str]:
        code, output, _ = shell.run([*colcon, *args], timeout_s, cwd=worktree)
        return code, output

    for check_id, prebuild, needed, purpose in prebuilds:
        if not (worktree / needed).exists():
            code, _ = colcon_run("build", "--symlink-install",
                                 "--packages-select", prebuild)
            if not record(check_id, code == 0,
                          f"build of {prebuild} for {purpose} ended with "
                          f"exit {code}"):
                return {"passed": False, "checks": checks, "repairable": False}

    build_id, test_id = ids
    code, _ = colcon_run("build", "--symlink-install", "--packages-select",
                         package, "--event-handlers", "console_cohesion+")
    if not record(build_id, code == 0,
                  f"colcon build --packages-select {package} ended with "
                  f"exit {code}"):
        return {"passed": False, "checks": checks, "repairable": True}

    code, _ = colcon_run("test", "--packages-select", package,
                         "--return-code-on-test-failure",
                         "--event-handlers", "console_cohesion+")
    result_code, output = colcon_run(
        "test-result", "--test-result-base", f"build/{package}", "--verbose")
    match = SUMMARY_RE.search(output)
    counts = tuple(int(x) for x in match.groups()) if match else None
    results = worktree / "build" / package / "test_results"
    texts = ([p.read_text(errors="replace") for p in results.rglob("*.xml")]
             if results.exists() else [])
    named = all(any(name in text for text in texts) for name in test_names)
    passed = (code == 0 and result_code == 0 and counts is not None
              and counts[0] > 0 and counts[1] == 0 and counts[2] == 0
              and named)
    record(test_id, passed,
           f"colcon test exit {code}, test-result exit {result_code}, "
           f"{match.group(0) if match else 'no summary line'}, "
           f"{', '.join(test_names)} results found: {named}")
    return {"passed": passed, "checks": checks, "repairable": True}


def run_stage(run, stage: dict, attempt: dict, out_dir: Path) -> None:
    """The handler of a build stage."""
    step = run.step
    log_dir = run.log_dir(stage, attempt, out_dir)
    shell = Shell(run.env(), log_dir, log_dir / "commands.log")
    result = build_and_test(
        shell, run.settings["build"]["colcon"], run.worktree,
        run.settings["build"]["timeout_s"], step.package, step.test_names,
        step.build_checks, step.prebuilds)
    # The build adds this worktree's overlay, so the next stage sources the
    # environment again.
    run.env_cache = None
    result["log_dir"] = attempt["log_dir"]
    attempt["result"] = result
    run.event(f"{stage['id']} {'passed' if result['passed'] else 'failed'}"
              f": {result['checks'][-1]['detail']}")
