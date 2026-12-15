# ------------------------------------------------------------------------------
#  Filename: runner.py
#
#  Purpose:  Implements and verifies one step of the image acquisition
#            design with no person present. It runs the Claude and Codex
#            tasks and the deterministic build, test, and camera stages one
#            at a time, checkpoints each result on the step branch, and
#            pauses or stops on failures. The step config gives the stages,
#            the files, the checks, and the names.
#
#  Usage:    from core.runner import Runner
#            Runner(step, settings_path).run(); see core/run.py.
#
#  Copyright (C) 2026 Logan Kaising.  All rights reserved.
# ------------------------------------------------------------------------------

from __future__ import annotations

import datetime
import fcntl
import hashlib
import json
import re
import shutil
import sys
import time
from pathlib import Path

from camera.stage import Camera

from core import agents, review
from core import state as run_state
from core.common import (
    Stop,
    apply_test_env,
    atomic_write,
    boot_id,
    driver_process,
    excerpt,
    group_pids,
    kill_group,
    now,
    pids_named,
    ros_env,
    stamp,
)
from core.gitops import Repo, git
from core.stepconfig import StepConfig, uses_camera, uses_tool

# --- Configuration ------------------------------------------------------------

CORE_DIR = Path(__file__).resolve().parent
SHARED_PROMPTS = CORE_DIR.parent / "prompts"

EXIT_COMPLETE = 0
EXIT_STOPPED = 2
EXIT_COMPLETE_LOCAL = 3

# Validation problems that indicate a boundary or safety violation and must
# stop the run immediately instead of triggering an output-check retry.
NON_RETRYABLE_OUTPUT_MARKERS = (
    "symlink output ",
    "unexpected output ",
    " changed during the stage",
    "a camera driver is running after the agent task",
    "scope violation",
    "forbidden edit",
    "unresolved material defect",
)

HEX40_RE = re.compile(r"^[0-9a-f]{40}$")


def is_guard_problem(problem: str) -> bool:
    return any(marker in problem for marker in NON_RETRYABLE_OUTPUT_MARKERS)


def fill(pattern: str, values: dict[str, str]) -> str:
    return re.sub(r"\{(\w+)\}", lambda m: values.get(m.group(1), m.group(0)), pattern)


def report_stage(run: Runner, stage: dict, attempt: dict, out_dir: Path) -> None:
    """The handler of a report stage."""
    text = run.step.report(run.state, run.settings)
    atomic_write(out_dir / run.step.out / "report.md", text)
    attempt["result"] = {"passed": True}


# --- Runner -------------------------------------------------------------------


class Runner:
    def __init__(
        self, step: StepConfig, settings_path: Path, stop_before: str = ""
    ) -> None:
        self.step = step
        self.settings = json.loads(settings_path.read_text())
        self.stop_before = stop_before
        self.worktree = Path(git(step.home, "rev-parse", "--show-toplevel").strip())
        self.repo = Repo(
            self.worktree,
            self.settings["remote"],
            self.settings["branch"],
            step.trailer,
        )
        branch = self.repo.git("rev-parse", "--abbrev-ref", "HEAD").strip()
        if branch != self.settings["branch"]:
            sys.exit(
                f"the worktree is on {branch}, not on "
                f"{self.settings['branch']}; the runner will not commit"
            )
        self.command = (
            f"python3 {CORE_DIR.relative_to(self.worktree)}/run.py {step.folder}"
        )
        self.run_dir = Path(self.settings["run_dir"])
        self.run_dir.mkdir(parents=True, exist_ok=True)
        self.state_path = self.run_dir / "state.json"
        self.env_cache: dict[str, str] | None = None
        self._skip_stop_checkpoint = False
        self.camera = Camera(self)
        # The lock stays open for the life of the runner, so no context manager.
        self.lock = open(self.run_dir / "runner.lock", "w")  # noqa: SIM115
        try:
            fcntl.flock(self.lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            sys.exit("another runner holds " + str(self.run_dir))
        self.state = self.load_state()
        agents.sync_claude_pause(self.state, self.accounts())

    # --- State ----------------------------------------------------------------

    def load_state(self) -> dict:
        if self.state_path.exists():
            state = run_state.load(self.state_path)
        else:
            state = run_state.new(
                self.repo.head(), self.step.kinds, self.step.pipeline, self.step.repairs
            )
        run_state.add_accounts(state, self.accounts())
        run_state.add_tools(state, self.step.kinds)
        state.setdefault("worktree", str(self.worktree))
        return state

    def accounts(self) -> list[dict]:
        return self.settings["claude"].get("accounts") or []

    def save(self) -> None:
        run_state.save(self.state_path, self.state)

    def event(self, text: str) -> None:
        run_state.event(self.state, self.run_dir, text)

    def record_error(
        self, kind: str, stage: str | None, attempt: int | None, detail: str
    ) -> None:
        run_state.record_error(self.state, self.run_dir, kind, stage, attempt, detail)

    # --- Git ------------------------------------------------------------------

    def push(self) -> None:
        push = self.state["push"]
        if not push["pending"]:
            return
        local = self.repo.head()
        remote = self.repo.remote_head()
        if HEX40_RE.match(remote):
            if remote == local:
                if push["failures"]:
                    self.event(f"push reconciled at {local[:10]}")
                else:
                    self.event(
                        f"reconciled pending push: remote already at {local[:10]}"
                    )
                push.update(pending=False, failures=0, last_error="")
                self.save()
                return
            if hasattr(self.repo, "commit_exists") and not (
                self.repo.commit_exists(remote)
                and self.repo.is_ancestor(remote, local)
            ):
                push["failures"] += 1
                push["last_error"] = (
                    f"remote {self.settings['remote']}/{self.settings['branch']} "
                    f"diverged at {remote[:10]} (local HEAD {local[:10]})"
                )
                self.record_error("push", None, None, push["last_error"])
                self.save()
                raise Stop(
                    push["last_error"],
                    "Inspect local and remote commits. Never force push. "
                    "Resolve the divergence before resuming.",
                )
        output = self.repo.push()
        local = self.repo.head()
        if self.repo.remote_head() == local:
            if push["failures"]:
                self.event(f"push recovered at {local[:10]}")
            push.update(pending=False, failures=0, last_error="")
        else:
            push["failures"] += 1
            push["last_error"] = excerpt(output, 600)
            self.record_error(
                "push",
                None,
                None,
                f"push of {local[:10]} failed; the commit is "
                f"kept locally and the push is retried at the "
                f"next checkpoint: {push['last_error']}",
            )
        self.save()

    def checkpoint_run_md(self, subject: str, event: str = "run-record") -> None:
        run_md = f"{self.step.out}/RUN.md"
        atomic_write(self.worktree / run_md, self.render_run_md())
        self.repo.git("add", "--", run_md)
        if self.repo.staged_unchanged(run_md):
            return
        self.repo.commit([run_md], subject, {"Event": event})
        self.state["last_commit"] = self.repo.head()
        self.state["push"]["pending"] = True
        self.save()
        self.push()

    def subject(self, text: str, prefix: str = "docs") -> str:
        return f"{prefix}({self.step.scope}): {text}"

    def step_words(self) -> str:
        """Returns the step name for the middle of a sentence."""
        name = self.step.name
        return name[:1].lower() + name[1:]

    # --- Scheduling -----------------------------------------------------------

    def stages(self) -> list[dict]:
        return [self.state["stages"][i] for i in self.state["order"]]

    def current(self) -> dict | None:
        """Returns the first stage that is not done. The pipeline is linear."""
        return next(
            (s for s in self.stages() if s["status"] not in ("done", "skipped")), None
        )

    def wake_time(self, stage: dict) -> float:
        pinned = self.pinned(stage)
        if pinned:
            # A pinned stage waits for its own account, not for the first
            # free one.
            return max(
                stage["not_before"], self.state["accounts"][pinned]["paused_until"]
            )
        return max(
            stage["not_before"], self.state["tools"][stage["tool"]]["paused_until"]
        )

    def pinned(self, stage: dict) -> str | None:
        """Returns the account that the stage kind names, or None."""
        return self.step.kinds[stage["kind"]].get("account")

    def check_pins(self) -> None:
        """Stops before the first stage if a kind names an unknown account
        or has a bad tool cycle, or if a step that uses Gemini pins no model."""
        gemini = self.settings.get("gemini") or {}
        if uses_tool(self.step.kinds, "gemini") and not (
            gemini.get("command") and gemini.get("model")
        ):
            raise Stop(
                "a stage kind uses gemini, but settings.gemini has no command or "
                "no model",
                "Add the gemini key to settings.json. Then run the resume command.",
            )
        names = [a["name"] for a in self.accounts()]
        for kind, config in self.step.kinds.items():
            cycle = config.get("tool_cycle")
            if cycle is not None and (
                not cycle
                or any(tool not in agents.TOOLS for tool in cycle)
                or "account" in config
            ):
                raise Stop(
                    f"stage kind {kind} has the tool cycle {cycle}; each "
                    f"entry must be one of {', '.join(agents.TOOLS)}, and the "
                    f"kind cannot pin an account",
                    "Fix the tool_cycle key in the step config. Then run "
                    "the resume command.",
                )
            account = config.get("account")
            if account is None:
                continue
            if config["tool"] != "claude" or account not in names:
                raise Stop(
                    f"stage kind {kind} names the account {account}, "
                    f"but it is not a claude kind or settings.claude."
                    f"accounts does not list it (accounts: {names})",
                    "Fix the account names in settings.json or in the "
                    "step config. Then run the resume command.",
                )

    def skip(self, stage: dict) -> bool:
        """Skips the stage and records the reason if its kind asks."""
        check = self.step.kinds[stage["kind"]].get("skip")
        reason = check(self, stage) if check else None
        if not reason:
            return False
        stage["status"] = "skipped"
        stage["result"] = {"skipped": True, "detail": reason}
        self.event(f"skipping {stage['id']}: {reason}")
        self.save()
        self.checkpoint_run_md(self.subject(f"record the skipped {stage['id']} stage"))
        return True

    def wait_until(self, moment: float) -> None:
        self.state["status"] = "waiting"
        self.save()
        self.write_run_md()
        chunk = self.settings["max_sleep_chunk_s"]
        self.event(f"waiting until {stamp(moment)}")
        while now() < moment:
            time.sleep(max(0.0, min(chunk, moment - now())))
        self.state["status"] = "running"
        self.save()

    # --- Main loop ------------------------------------------------------------

    def run(self) -> int:
        try:
            self.recover()
            self.check_pins()
            self.state["status"] = "running"
            self.save()
            self.push()
            while True:
                stage = self.current()
                if stage is None:
                    return self.finalize()
                if stage["kind"] == self.stop_before:
                    raise Stop(
                        f"the runner stopped before {stage['id']}, as "
                        f"--stop-before asked",
                        "Run the command without --stop-before to continue.",
                    )
                if stage["status"] != "pending":
                    raise Stop(
                        f"stage {stage['id']} has status "
                        f"{stage['status']}; check state.json"
                    )
                if self.skip(stage):
                    continue
                wake = self.wake_time(stage)
                if wake > now():
                    self.wait_until(wake)
                    continue
                self.execute(stage)
        except Stop as stop:
            return self.stop(str(stop), stop.action)

    def finalize(self) -> int:
        left = pids_named(driver_process(self.settings))
        if left:
            return self.stop(
                f"a camera driver is running at the end of the run: {left}",
                "Find out who started it and stop it. Then run the resume command.",
            )
        if not self.state.get("final_commit"):
            self.state["status"] = "complete"
            self.event("all stages done")
            self.save()
            self.checkpoint_run_md(
                self.subject(f"record the completed {self.step_words()} run"),
                event="run-complete",
            )
            self.state["final_commit"] = self.repo.head()
            self.save()
        else:
            self.state["push"]["pending"] = True
            self.push()
        final = self.state["final_commit"]
        branch = self.settings["branch"]
        remote = self.settings["remote"]
        out = self.step.out
        if self.repo.remote_head() == final:
            self.state["final_push"] = "verified"
            message = (
                f"{self.step.name} is complete. {remote}/{branch} has "
                f"the final commit {final[:11]}. Read {out}/report.md."
            )
            code = EXIT_COMPLETE
        else:
            self.state["final_push"] = "failed"
            message = (
                f"{self.step.name} is complete locally, but {remote}/{branch} "
                f"does not have the final commit {final[:11]}. Retry the "
                f"push with this command:\n\n"
                f"    git -C {self.worktree} push {remote} "
                f"{final}:refs/heads/{branch}\n\n"
                f"Running the runner again also retries only the push."
            )
            code = EXIT_COMPLETE_LOCAL
        self.save()
        atomic_write(self.run_dir / "final-status.txt", message + "\n")
        print(f"[runner] {message}", flush=True)
        return code

    def stop(self, reason: str, action: str = "") -> int:
        self.state["status"] = "stopped"
        self.state["stop_reason"] = excerpt(reason)
        self.state["stop_action"] = action
        self.event(f"stopped: {excerpt(reason, 300)}")
        self.save()
        if self._skip_stop_checkpoint:
            self.write_run_md()
        else:
            try:
                self.checkpoint_run_md(self.subject("record the run stop"))
            except Stop as again:
                self.write_run_md()
                print(
                    f"[runner] could not commit the stop record: {again}",
                    file=sys.stderr,
                )
        atomic_write(
            self.run_dir / "final-status.txt",
            f"The run stopped: {reason}\n\n{action}\n",
        )
        return EXIT_STOPPED

    # --- Recovery -------------------------------------------------------------

    def _reject_resume(self, reason: str, action: str) -> None:
        self._skip_stop_checkpoint = True
        raise Stop(reason, action)

    def verify_local_resume_state(self) -> None:
        """Verifies local git history and worktree cleanliness before resuming."""
        if not hasattr(self, "repo") or not hasattr(self.repo, "commit_exists"):
            return
        head = self.repo.head()
        base = self.state.get("base_commit") or ""
        if not base or not self.repo.commit_exists(base) or not self.repo.is_ancestor(
            base, head
        ):
            self._reject_resume(
                f"state base_commit {base[:11] or 'missing'} is not an ancestor "
                f"of HEAD {head[:11]}",
                "Check git history and state.json. Never move a running base commit.",
            )
        last = self.state.get("last_checkpoint")
        if last and last.get("commit"):
            cp = last["commit"]
            if not self.repo.commit_exists(cp) or not self.repo.is_ancestor(cp, head):
                self._reject_resume(
                    f"state last_checkpoint {last.get('stage')} ({cp[:11]}) is "
                    f"not an ancestor of HEAD {head[:11]}",
                    "Check git history and state.json before resuming.",
                )
        importing_stages = [s for s in self.stages() if s["status"] == "importing"]
        if not importing_stages:
            dirty = self.repo.git("status", "--porcelain=v1", "-uall").strip()
            if dirty:
                self._reject_resume(
                    f"worktree has uncommitted changes before resume: {excerpt(dirty, 200)}",
                    "Clean or commit intended changes before resuming.",
                )
        # On crash/interruption resume (status != 'stopped'), HEAD must match
        # the expected checkpoint/base or a recognized interrupted importing commit.
        if self.state.get("status") not in ("stopped", "new"):
            expected = (last.get("commit") if last else None) or base
            allowed_heads = {expected}
            if self.state.get("last_commit"):
                allowed_heads.add(self.state["last_commit"])
            for st in importing_stages:
                if st.get("attempts"):
                    found = self.repo.find_commit(st["id"], st["attempts"][-1]["n"])
                    if found:
                        allowed_heads.add(found)
            if self.state.get("final_commit"):
                allowed_heads.add(self.state["final_commit"])
            if head not in allowed_heads:
                self._reject_resume(
                    f"unexpected HEAD {head[:11]} on crash resume (expected "
                    f"{expected[:11]})",
                    "Inspect git history and state.json before resuming.",
                )

    def verify_remote_resume_state(self) -> None:
        """Verifies remote reachability and ancestry on resume (after camera cleanup)."""
        if not hasattr(self, "repo") or not hasattr(self.repo, "commit_exists"):
            return
        head = self.repo.head()
        if hasattr(self.repo, "remote_head_checked"):
            ok, remote = self.repo.remote_head_checked()
            if not ok:
                self._reject_resume(
                    f"remote {self.settings['remote']}/{self.settings['branch']} "
                    f"could not be queried on resume: {excerpt(remote, 200)}",
                    "Restore remote connectivity before resuming.",
                )
        else:
            remote = self.repo.remote_head()
        if HEX40_RE.match(remote) and not (
            self.repo.commit_exists(remote) and self.repo.is_ancestor(remote, head)
        ):
            self._reject_resume(
                f"remote {self.settings['remote']}/{self.settings['branch']} "
                f"diverged at {remote[:11]} from local HEAD {head[:11]}",
                "Inspect local and remote commits. Never force push or silently "
                "rewrite state.",
            )

    def verify_resume_state(self) -> None:
        """Checks local git history and remote ancestry on resume."""
        self.verify_local_resume_state()
        self.verify_remote_resume_state()

    def recover(self) -> None:
        # 1. Always stop interrupted processes and complete pending camera
        #    cleanup FIRST before any git or network check can reject resume.
        if self.state["status"] == "stopped":
            self.event("restarting after a stop")
        self.state.pop("stop_action", None)
        for stage in self.stages():
            if stage["status"] == "running":
                self.recover_running(stage)
            elif stage["status"] == "failed":
                stage["status"] = "pending"
                stage["transient_failures"] = 0
                if "output_failures" in stage:
                    stage["output_failures"] = 0
        if self.state["camera"] is not None:
            self.event("verifying the camera cleanup left by an earlier attempt")
            self.camera.teardown()
        self.save()
        # 2. Verify local git history and remote ancestry before advancing.
        self.verify_local_resume_state()
        self.verify_remote_resume_state()
        for stage in self.stages():
            if stage["status"] == "importing":
                self.recover_importing(stage)
            elif stage["status"] == "post_import":
                self.event(
                    f"{stage['id']} was interrupted after commit; replaying "
                    f"post-import push and continuation"
                )
                self.push()
                self.continue_after(stage)
                if stage["status"] == "post_import":
                    stage["status"] = "done"
                    self.save()

    def recover_running(self, stage: dict) -> None:
        attempt = stage["attempts"][-1]
        pid = attempt.get("pid")
        if pid and attempt.get("boot_id") == boot_id() and group_pids(pid):
            kill_group(pid, 5)
        shutil.rmtree(Path(attempt["dir"]) / "out", ignore_errors=True)
        attempt["outcome"] = "interrupted"
        attempt["ended"] = now()
        stage["status"] = "pending"
        self.event(
            f"{stage['id']} attempt {attempt['n']} was interrupted; "
            f"its output was discarded"
        )

    def recover_importing(self, stage: dict) -> None:
        attempt = stage["attempts"][-1]
        found = self.repo.find_commit(stage["id"], attempt["n"])
        if found:
            self.event(
                f"{stage['id']} was committed as {found[:10]} before "
                f"the state update; marking it done"
            )
            self.finish_import(stage, found)
            return
        self.event(
            f"{stage['id']} import was cut short; restoring its paths "
            f"and importing again"
        )
        manifest = attempt.get("import_manifest")
        if isinstance(manifest, dict):
            out_dir = Path(attempt["dir"]) / "out"
            for rel, expected_sha in manifest.items():
                src = out_dir / rel
                if not src.is_file() or src.is_symlink():
                    raise Stop(
                        f"{stage['id']} import recovery failed: staged file "
                        f"{rel} is missing or a symlink",
                        f"Inspect {attempt['dir']} before resuming.",
                    )
                actual_sha = hashlib.sha256(src.read_bytes()).hexdigest()
                if actual_sha != expected_sha:
                    raise Stop(
                        f"{stage['id']} import recovery failed: staged file "
                        f"{rel} checksum changed since validation",
                        f"Inspect {attempt['dir']} before resuming.",
                    )
        for rel in attempt["imported"]:
            if self.repo.tracked(rel):
                self.repo.git("checkout", "HEAD", "--", rel)
            else:
                (self.worktree / rel).unlink(missing_ok=True)
        self.import_stage(stage)

    # --- Stage execution ------------------------------------------------------

    def check_retry_ceilings(self, stage: dict, detail: str = "") -> None:
        """Stops if optional finite retry ceilings are reached across resumes."""
        attempts = stage.get("attempts") or []
        counts = {
            "quota": sum(1 for a in attempts if a.get("outcome") == "quota"),
            "transient": sum(1 for a in attempts if a.get("outcome") == "transient"),
            "interrupted": sum(
                1 for a in attempts if a.get("outcome") == "interrupted"
            ),
            "total": len(attempts),
            "total_quota": sum(
                1
                for s in self.state["stages"].values()
                for a in (s.get("attempts") or [])
                if a.get("outcome") == "quota"
            ),
        }
        rules = (
            ("max_quota_retries_per_stage", "quota", "quota-exhausted",
             "quota retries on stage"),
            ("max_total_quota_hits", "total_quota", "quota-exhausted",
             "run-wide quota retries"),
            ("max_transient_retries_per_stage", "transient", "transient-exhausted",
             "transient retries across resumes on stage"),
            ("max_interrupted_attempts_per_stage", "interrupted",
             "interrupted-exhausted", "interrupted attempts on stage"),
            ("max_stage_attempts", "total", "attempts-exhausted",
             "total attempts on stage"),
        )
        for key, metric, err_kind, label in rules:
            limit = self.settings.get(key)
            if limit is None:
                continue
            limit_val = int(limit)
            if counts[metric] >= limit_val:
                stage["status"] = "failed"
                reason = (
                    f"{stage['id']} reached the finite ceiling for {label} "
                    f"({counts[metric]}/{limit_val})"
                    + (f": {excerpt(detail, 300)}" if detail else "")
                )
                self.record_error(
                    err_kind, stage["id"], attempts[-1]["n"] if attempts else None, reason
                )
                self.save()
                raise Stop(
                    reason,
                    f"Inspect {self.run_dir / 'attempts' / stage['id']} and "
                    f"state.json. Resolve the underlying issue before resuming.",
                )

    def execute(self, stage: dict) -> None:
        self.check_retry_ceilings(stage)
        number = len(stage["attempts"]) + 1
        attempt_dir = self.run_dir / "attempts" / stage["id"] / str(number)
        out_dir = attempt_dir / "out"
        if attempt_dir.exists():
            shutil.rmtree(attempt_dir)
        out_dir.mkdir(parents=True)
        attempt = {
            "n": number,
            "dir": str(attempt_dir),
            "started": now(),
            "ended": None,
            "pid": None,
            "outcome": None,
            "detail": "",
            "start_commit": self.repo.head(),
        }
        stage["attempts"].append(attempt)
        if stage["tool"] == "claude" and self.accounts():
            attempt["account"] = self.pinned(stage) or agents.pick_account(
                self.state, self.accounts()
            )
        stage["status"] = "running"
        self.save()
        on = f" on {attempt['account']}" if attempt.get("account") else ""
        self.event(f"start {stage['id']} ({stage['tool']}) attempt {number}{on}")

        before = self.guard_snapshot()
        kind = self.step.kinds[stage["kind"]]
        try:
            if stage["tool"] != "harness":
                outcome, detail = self.run_agent(stage, attempt, attempt_dir, out_dir)
            elif kind.get("camera"):
                outcome, detail = self.camera.run_stage(
                    stage, attempt, attempt_dir, out_dir
                )
            else:
                kind["run"](self, stage, attempt, out_dir)
                outcome, detail = "ok", ""
        except Stop:
            stage["status"] = "failed"
            attempt["outcome"] = "error"
            attempt["ended"] = now()
            self.save()
            raise

        attempt["ended"] = now()
        attempt["pid"] = None
        output_problems: list[str] = []
        # Always check worktree, driver repo, and camera driver guards even when
        # an agent ended with transient or quota outcome.
        if outcome != "ok" and stage["tool"] != "harness":
            guard_problems = self.check_guards(before)
            if guard_problems:
                outcome = "error"
                detail = (
                    "guard check failed after non-ok attempt: "
                    + "; ".join(guard_problems)
                    + (f" ({excerpt(detail, 200)})" if detail else "")
                )
        if outcome == "ok":
            problems = self.validate(stage, attempt, out_dir, before)
            if problems:
                outcome, detail = "error", "output check failed: " + "; ".join(problems)
                if stage["tool"] != "harness" and not any(
                    is_guard_problem(p) for p in problems
                ):
                    output_problems = list(problems)
                    attempt["output_problems"] = output_problems
        attempt["outcome"] = outcome
        attempt["detail"] = excerpt(detail)

        if outcome == "ok":
            self.succeed(stage, attempt)
        elif outcome == "transient":
            self.retry_transient(stage, attempt, detail)
        elif outcome == "quota":
            self.pause_on_quota(stage, attempt, detail)
        elif output_problems and self.can_retry_output(stage):
            self.retry_output(stage, attempt, detail)
        else:
            stage["status"] = "failed"
            self.record_error("stage", stage["id"], number, detail)
            self.save()
            raise Stop(
                f"{stage['id']} attempt {number} failed: {excerpt(detail, 600)}",
                f"Read the logs in {attempt_dir}. Fix the cause, then "
                f"run the resume command. The stage runs again.",
            )

    def guard_snapshot(self) -> dict:
        return self.repo.guard_snapshot(Path(self.settings["driver_source"]))

    def check_guards(self, before: dict) -> list[str]:
        problems = []
        after = self.guard_snapshot()
        for key, label in (
            ("worktree_head", "worktree HEAD"),
            ("worktree_status", "worktree files"),
            ("driver_head", "driver HEAD"),
            ("driver_status", "driver files"),
        ):
            if before[key] != after[key]:
                problems.append(f"{label} changed during the stage")
        drivers = pids_named(driver_process(self.settings))
        if drivers:
            problems.append(
                f"a camera driver is running after the agent "
                f"task, and the runner left it alone: {drivers}"
            )
        return problems

    # --- Agent stages ---------------------------------------------------------

    def stage_values(self, stage: dict) -> dict[str, str]:
        values = {
            "O": self.step.out,
            "H": self.step.folder,
            "DESIGN": self.step.design,
            "id": stage["id"],
            "base": self.state["base_commit"],
            "worktree": str(self.worktree),
        }
        values.update(self.step.kinds[stage["kind"]].get("values", {}))
        values.update(stage["params"])
        return values

    def outputs(self, stage: dict) -> list[str]:
        return [
            fill(p, self.stage_values(stage))
            for p in self.step.kinds[stage["kind"]].get("outputs", [])
        ]

    def output_retries(self) -> int:
        return max(0, int(self.settings.get("output_retries", 0)))

    def can_retry_output(self, stage: dict) -> bool:
        return stage.get("output_failures", 0) < self.output_retries()

    def attempt_output_problems(self, attempt: dict) -> list[str]:
        stored = attempt.get("output_problems")
        if isinstance(stored, list) and stored:
            problems = [str(p) for p in stored if str(p).strip()]
            if problems and not any(is_guard_problem(p) for p in problems):
                return problems
            return []
        detail = str(attempt.get("detail") or "")
        prefix = "output check failed: "
        if attempt.get("outcome") == "error" and detail.startswith(prefix):
            body = detail.removeprefix(prefix).strip()
            if body and not is_guard_problem(body):
                return [part.strip() for part in body.split("; ") if part.strip()]
        return []

    def previous_output_failure(
        self, stage: dict
    ) -> tuple[dict, list[str]] | None:
        if self.output_retries() <= 0:
            return None
        writes = self.step.kinds[stage["kind"]]["writes"]
        for prior in reversed(stage["attempts"][:-1]):
            if prior.get("outcome") in ("transient", "quota", "interrupted"):
                continue
            problems = self.attempt_output_problems(prior)
            if not problems:
                return None
            prior_out = Path(prior["dir"]) / "out"
            if not prior_out.is_dir():
                return None
            start_commit = prior.get("start_commit")
            if writes and start_commit and hasattr(self, "repo"):
                if start_commit != self.repo.head():
                    diff = self.repo.git(
                        "diff", "--name-only", start_commit, "HEAD", "--", *writes
                    ).strip()
                    if diff:
                        return None
            return prior, problems
        return None

    def seed_agent_out_dir(
        self, stage: dict, out_dir: Path, prior: dict | None
    ) -> None:
        writes = self.step.kinds[stage["kind"]]["writes"]
        for rel in writes:
            source = self.worktree / rel
            if source.is_file():
                (out_dir / rel).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source, out_dir / rel)
        if prior is None:
            return
        prior_out = Path(prior["dir"]) / "out"
        prior_root = prior_out.resolve()
        for rel in [*writes, *self.outputs(stage)]:
            src = prior_out / rel
            if src.is_file() and not src.is_symlink():
                if not src.resolve().is_relative_to(prior_root):
                    continue
                dst = out_dir / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(src, dst)

    def blind_snapshot_commit(self, stage: dict) -> str:
        """Returns the frozen product snapshot commit shared by blind reviews."""
        snap = self.state.get("review_snapshot")
        if snap:
            return snap
        snap = self.repo.head()
        self.state["review_snapshot"] = snap
        self.event(f"froze blind review product snapshot at {snap[:10]}")
        self.save()
        return snap

    def blind_extra_deny(self, stage: dict, attempt_dir: Path) -> list[str]:
        """Builds Gemini read_file deny rules excluding worktree and other attempts."""
        deny = [f"read_file({self.worktree})"]
        for name in ("state.json", "events.log", "final-status.txt"):
            deny.append(f"read_file({self.run_dir / name})")
        attempts_root = self.run_dir / "attempts"
        if attempts_root.is_dir():
            for child in sorted(attempts_root.iterdir()):
                if child.name != stage["id"]:
                    deny.append(f"read_file({child})")
                else:
                    for prior in sorted(child.iterdir()):
                        if prior.resolve() != attempt_dir.resolve():
                            deny.append(f"read_file({prior})")
        return deny

    def run_agent(
        self, stage: dict, attempt: dict, attempt_dir: Path, out_dir: Path
    ) -> tuple[str, str]:
        retry = self.previous_output_failure(stage)
        self.seed_agent_out_dir(stage, out_dir, retry[0] if retry else None)
        kind = self.step.kinds[stage["kind"]]
        worktree_view: Path | None = None
        snapshot_commit: str | None = None
        extra_deny: list[str] | None = None
        try:
            if kind.get("blind_review"):
                snapshot_commit = self.blind_snapshot_commit(stage)
                attempt["snapshot_commit"] = snapshot_commit
                worktree_view = self.repo.export_snapshot(
                    snapshot_commit,
                    attempt_dir / "review-repo",
                    self.state.get("base_commit"),
                )
                extra_deny = self.blind_extra_deny(stage, attempt_dir)
                self.save()
            prompt = self.render_prompt(
                stage,
                out_dir,
                retry=retry,
                worktree_view=worktree_view,
                snapshot_commit=snapshot_commit,
            )
            atomic_write(attempt_dir / "prompt.md", prompt)
            if worktree_view is not None or extra_deny is not None:
                result = self.invoke(
                    stage,
                    attempt,
                    prompt,
                    attempt_dir,
                    out_dir,
                    worktree_view=worktree_view,
                    extra_deny=extra_deny,
                )
            else:
                result = self.invoke(stage, attempt, prompt, attempt_dir, out_dir)
            attempt["agent_pids_left"] = group_pids(attempt["pid"])
            if attempt["agent_pids_left"]:
                kill_group(attempt["pid"], 5)
            return result
        finally:
            if worktree_view is not None:
                shutil.rmtree(worktree_view, ignore_errors=True)

    def invoke(
        self,
        stage: dict,
        attempt: dict,
        prompt: str,
        attempt_dir: Path,
        out_dir: Path,
        worktree_view: Path | None = None,
        extra_deny: list[str] | None = None,
    ) -> tuple[str, str]:
        tool = stage["tool"]
        config = self.settings[tool]
        # A kind can give its stages their own agent time limit.
        timeout = self.step.kinds[stage["kind"]].get("timeout_s")
        if timeout is not None:
            config = {**config, "timeout_s": timeout}
        account = None
        if attempt.get("account"):
            account = next(
                a for a in self.accounts() if a["name"] == attempt["account"]
            )
        env = agents.environment(self.step.stage_env, stage["id"], account)
        visible_root = worktree_view or self.worktree
        tools = agents.claude_tools(
            out_dir,
            visible_root,
            self.settings["read_roots"],
            self.settings["driver_source"],
        )
        read_only = [
            str(visible_root),
            self.settings["driver_source"],
            *self.settings["read_roots"],
        ]
        if worktree_view is not None:
            read_only.append(str(self.worktree))
        argv = agents.command(
            tool, config, out_dir, attempt_dir, tools, read_only, extra_deny
        )
        return agents.invoke(
            tool, config, argv, env, prompt, attempt, attempt_dir, out_dir, self.save
        )

    # --- Harness stages -------------------------------------------------------

    def env(self) -> dict[str, str]:
        if self.env_cache is None:
            self.env_cache = ros_env(self.worktree / self.settings["env_script"])
            apply_test_env(self.env_cache, self.settings)
            # A rehearsal without the camera puts the fake ros2 first.
            prepend = self.settings.get("env_path_prepend") or []
            if prepend:
                self.env_cache["PATH"] = ":".join(
                    [*prepend, self.env_cache.get("PATH", "")]
                )
            defaults = self.worktree / ".devcontainer/colcon-defaults.yaml"
            if defaults.is_file():
                self.env_cache.setdefault("COLCON_DEFAULTS_FILE", str(defaults))
        return self.env_cache

    def log_dir(self, stage: dict, attempt: dict, out_dir: Path) -> Path:
        folder = self.step.kinds[stage["kind"]]["logs"]
        rel = f"{self.step.out}/{folder}/{stage['id']}-a{attempt['n']}"
        attempt["log_dir"] = rel
        return out_dir / rel

    # --- Validation -----------------------------------------------------------

    def runner_may_write(self, rel: str) -> bool:
        return any(
            rel.startswith(path) if path.endswith("/") else rel == path
            for path in self.step.runner_writes
        )

    def validate(
        self, stage: dict, attempt: dict, out_dir: Path, before: dict
    ) -> list[str]:
        problems = []
        kind = self.step.kinds[stage["kind"]]
        out = self.step.out
        written = sorted(
            str(p.relative_to(out_dir))
            for p in out_dir.rglob("*")
            if p.is_file() or p.is_symlink()
        )
        if stage["tool"] == "harness":
            allowed = None
        else:
            allowed = set(kind["writes"]) | set(self.outputs(stage))
        for rel in written:
            if (out_dir / rel).is_symlink():
                problems.append(f"symlink output {rel}")
            elif allowed is not None and rel not in allowed:
                problems.append(f"unexpected output {rel}")
            elif allowed is None and not self.runner_may_write(rel):
                problems.append(f"unexpected harness output {rel}")
        after = self.guard_snapshot()
        for key, label in (
            ("worktree_head", "worktree HEAD"),
            ("worktree_status", "worktree files"),
            ("driver_head", "driver HEAD"),
            ("driver_status", "driver files"),
        ):
            if before[key] != after[key]:
                problems.append(f"{label} changed during the stage")
        if stage["tool"] == "harness":
            return problems
        drivers = pids_named(driver_process(self.settings))
        if drivers:
            problems.append(
                f"a camera driver is running after the agent "
                f"task, and the runner left it alone: {drivers}"
            )
        for rel in self.outputs(stage):
            path = out_dir / rel
            if not path.is_file() or path.stat().st_size == 0:
                problems.append(f"missing or empty required output {rel}")
        for rel in kind["writes"]:
            if (self.worktree / rel).is_file() and not (out_dir / rel).is_file():
                problems.append(f"deleted {rel}")
        changed = self.changed_files(stage, out_dir)
        attempt["changed"] = changed
        problems += [
            f"missing new file {rel}"
            for rel in kind.get("new_files", [])
            if not (out_dir / rel).is_file()
        ]
        problems += [
            f"{rel} was not changed"
            for rel in kind.get("changed_files", [])
            if rel not in changed
        ]
        if self.is_review(stage["kind"]) and not problems:
            problems += review.check_review(
                out_dir / self.review_file(stage), attempt, kind.get("id_prefix")
            )
        fix_group = kind.get("fix_for_group")
        if (stage["kind"] == "fix" or fix_group is not None) and not problems:
            fix_file = fill(
                kind.get("fix_file", f"{out}/fixes.md"), self.stage_values(stage)
            )
            problems += review.check_fixes(
                out_dir / fix_file, self.state, self.step.kinds, group=fix_group
            )
        if kind.get("check_scope"):
            problems += kind["check_scope"](self, stage, attempt, out_dir)
        if kind.get("check_outputs") and not problems:
            problems += kind["check_outputs"](self, stage, attempt, out_dir)
        return problems

    def review_file(self, stage: dict) -> str:
        """Returns the findings file of a review stage.

        A review kind can name its own file with review_file. The default is
        review.json in the output folder.
        """
        kind = self.step.kinds[stage["kind"]]
        default = f"{self.step.out}/review.json"
        return fill(kind.get("review_file", default), self.stage_values(stage))

    def changed_files(self, stage: dict, out_dir: Path) -> list[str]:
        changed = []
        for rel in self.step.kinds[stage["kind"]]["writes"]:
            new = out_dir / rel
            old = self.worktree / rel
            if new.is_file() and (
                not old.is_file() or new.read_bytes() != old.read_bytes()
            ):
                changed.append(rel)
        return changed

    # --- Success, retry, and pause --------------------------------------------

    def pause_record(self, stage: dict, attempt: dict) -> dict:
        if attempt.get("account"):
            return self.state["accounts"][attempt["account"]]
        return self.state["tools"][stage["tool"]]

    def succeed(self, stage: dict, attempt: dict) -> None:
        if stage["tool"] != "harness":
            record = self.pause_record(stage, attempt)
            record.update(quota_hits=0, paused_until=0, reason="")
            agents.sync_claude_pause(self.state, self.accounts())
        stage["transient_failures"] = 0
        if "output_failures" in stage:
            stage["output_failures"] = 0
        self.import_stage(stage)

    def retry_output(self, stage: dict, attempt: dict, detail: str) -> None:
        if stage["tool"] != "harness":
            record = self.pause_record(stage, attempt)
            record.update(quota_hits=0, paused_until=0, reason="")
            agents.sync_claude_pause(self.state, self.accounts())
        stage["transient_failures"] = 0
        stage["output_failures"] = stage.get("output_failures", 0) + 1
        stage["status"] = "pending"
        self.event(
            f"{stage['id']} output check failed "
            f"({stage['output_failures']}/{self.output_retries()}); "
            f"retrying with feedback: {excerpt(detail, 240)}"
        )
        self.save()

    def retry_transient(self, stage: dict, attempt: dict, detail: str) -> None:
        shutil.rmtree(Path(attempt["dir"]) / "out", ignore_errors=True)
        self.check_retry_ceilings(stage, detail)
        stage["transient_failures"] += 1
        backoff = self.settings["transient_backoff_s"]
        if stage["transient_failures"] > len(backoff):
            stage["status"] = "failed"
            self.record_error("transient-exhausted", stage["id"], attempt["n"], detail)
            self.save()
            raise Stop(
                f"{stage['id']} kept failing with transient errors "
                f"after {len(backoff)} retries: {excerpt(detail, 300)}",
                "Check the network and the tool status. Then run the resume command.",
            )
        delay = backoff[stage["transient_failures"] - 1]
        stage["status"] = "pending"
        stage["not_before"] = now() + delay
        self.event(
            f"{stage['id']} transient failure "
            f"{stage['transient_failures']}/{len(backoff)}; retry in "
            f"{delay} s"
        )
        self.save()

    def pause_on_quota(self, stage: dict, attempt: dict, detail: str) -> None:
        shutil.rmtree(Path(attempt["dir"]) / "out", ignore_errors=True)
        self.check_retry_ceilings(stage, detail)
        tool = stage["tool"]
        record = self.pause_record(stage, attempt)
        record["quota_hits"] += 1
        reset = agents.parse_reset(detail, now())
        if reset is not None:
            until = reset + self.settings["quota_margin_s"]
            how = f"reported reset {stamp(reset)}"
        else:
            steps = self.settings["quota_backoff_s"]
            until = now() + steps[min(record["quota_hits"], len(steps)) - 1]
            how = "no reset time reported; backing off"
        record["paused_until"] = until
        record["reason"] = f"quota on {stage['id']}: {how}"
        agents.sync_claude_pause(self.state, self.accounts())
        label = tool
        resumes = f"resumes with {tool}"
        if attempt.get("account"):
            label = f"{tool} ({attempt['account']})"
            if self.pinned(stage):
                resumes = f"waits for {attempt['account']}"
            else:
                until = self.state["tools"][tool]["paused_until"]
        stage["status"] = "pending"
        stage["not_before"] = until
        attempt["resume_at"] = record["paused_until"]
        self.event(
            f"{label} paused on quota until "
            f"{stamp(record['paused_until'])} ({how}); "
            f"{stage['id']} {resumes}"
        )
        self.save()
        self.checkpoint_run_md(self.subject(f"record the {label} quota pause"))

    # --- Import and checkpoint ------------------------------------------------

    def import_stage(self, stage: dict) -> None:
        attempt = stage["attempts"][-1]
        out_dir = Path(attempt["dir"]) / "out"
        manifest = attempt.get("import_manifest")
        if isinstance(manifest, dict):
            files = sorted(manifest.keys())
        else:
            files = sorted(
                str(p.relative_to(out_dir)) for p in out_dir.rglob("*") if p.is_file()
            )
            if stage["tool"] != "harness":
                writes = set(self.step.kinds[stage["kind"]]["writes"])
                files = [
                    rel
                    for rel in files
                    if rel not in writes or rel in attempt.get("changed", [])
                ]
            attempt["import_manifest"] = {
                rel: hashlib.sha256((out_dir / rel).read_bytes()).hexdigest()
                for rel in files
            }
        run_md = f"{self.step.out}/RUN.md"
        imported = files + [run_md]
        attempt["imported"] = imported
        stage["status"] = "importing"
        self.save()

        for rel in files:
            target = self.worktree / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(out_dir / rel, target)

        projected = json.loads(json.dumps(self.state))
        projected["stages"][stage["id"]]["status"] = "done"
        projected["stages"][stage["id"]]["result"] = attempt.get("result")
        projected["last_checkpoint"] = {"stage": stage["id"], "commit": "this commit"}
        atomic_write(self.worktree / run_md, self.render_run_md(projected))

        result = attempt.get("result") or {}
        subject = fill(
            self.step.kinds[stage["kind"]]["commit"], self.stage_values(stage)
        )
        if result.get("passed") is False:
            subject = self.subject(
                f"record the failed {stage['id']} stage, attempt {attempt['n']}", "test"
            )
        trailers = {
            "Stage": stage["id"],
            "Attempt": str(attempt["n"]),
            "Tool": stage["tool"],
        }
        if attempt.get("account"):
            trailers["Account"] = attempt["account"]
        self.repo.git("add", "--", *imported)
        self.repo.commit(imported, subject, trailers)
        self.finish_import(stage, self.repo.head())

    def finish_import(self, stage: dict, commit: str) -> None:
        attempt = stage["attempts"][-1]
        stage["status"] = "post_import"
        stage["commit"] = commit
        stage["result"] = attempt.get("result")
        self.state["last_checkpoint"] = {"stage": stage["id"], "commit": commit}
        self.state["last_commit"] = commit
        self.state["push"]["pending"] = True
        self.event(f"checkpoint {commit[:10]} for {stage['id']}")
        self.save()
        self.push()
        self.continue_after(stage)
        if stage["status"] == "post_import":
            stage["status"] = "done"
            self.save()

    def continue_after(self, stage: dict) -> None:
        """Adds repair stages after a failed check, or stops the run."""
        kind = stage["kind"]
        result = stage["result"] or {}
        position = self.state["order"].index(stage["id"]) + 1
        attempt = stage["attempts"][-1]
        folder = self.step.kinds[kind].get("logs", kind)
        logs = f"{self.step.out}/{folder}/{stage['id']}-a{attempt['n']}"
        failed = stage["tool"] == "harness" and not result.get("passed")
        if failed and kind in self.step.repairs:
            # Make post-import replay idempotent: skip re-inserting if already added.
            already_added = any(
                self.is_repair(s["kind"]) and (s.get("params") or {}).get("failed") == stage["id"]
                for s in self.state["stages"].values()
            )
            if already_added:
                return
            config = self.step.kinds[kind]
            limit = self.settings[config.get("repair_limit", f"max_{kind}_repairs")]
            counter = config.get("repair_counter", kind)
            used = self.state["repairs"].get(counter, 0)
            if not result.get("repairable") or used >= limit:
                stage["status"] = "failed"
                why = (
                    "a file change cannot fix it"
                    if not result.get("repairable")
                    else f"the {limit} repair rounds are used"
                )
                self.save()
                raise Stop(
                    f"{stage['id']} failed and {why}: "
                    f"{excerpt(result.get('detail', ''), 500)}",
                    self.failure_action(result, logs),
                )
            self.state["repairs"][counter] = used + 1
            params = {
                "failed": stage["id"],
                "logs": logs,
                "detail": excerpt(result.get("detail", ""), 500),
                "repair_counter": counter,
                "repair_limit_key": config.get("repair_limit", f"max_{kind}_repairs"),
            }
            last_repair_tool = ""
            last_repair_id = ""
            for offset, new_kind in enumerate(self.step.repairs[kind]):
                new_cfg = self.step.kinds[new_kind]
                if self.is_repair(new_kind):
                    stage_params = dict(params)
                elif new_cfg.get("gets_repair_context"):
                    stage_params = {
                        "failed": stage["id"],
                        "repair_id": last_repair_id,
                        "repair_tool": last_repair_tool,
                        "repair_counter": counter,
                        "repair_limit_key": params["repair_limit_key"],
                        "repair_kind": self.step.repairs[kind][0],
                    }
                else:
                    stage_params = {}
                added = run_state.add_stage(
                    self.state,
                    self.step.kinds,
                    new_kind,
                    stage_params,
                    position + offset,
                )
                if self.is_repair(new_kind):
                    last_repair_id = added
                    last_repair_tool = self.state["stages"][added]["tool"]
                elif new_cfg.get("tool_selector"):
                    self.state["stages"][added]["tool"] = new_cfg["tool_selector"](
                        self, stage_params, last_repair_tool
                    )
                self.event(f"{stage['id']} failed; added {added}")
            self.save()
        elif failed:
            stage["status"] = "failed"
            self.save()
            raise Stop(
                f"{stage['id']} failed: {excerpt(result.get('detail', ''), 500)}",
                self.failure_action(result, logs),
            )
        elif self.is_review(kind) and self.last_review(stage):
            group = review.review_group(kind, self.step.kinds)
            fix_id = self.step.kinds[kind].get("fix_stage", "fix")
            if fix_id and not review.findings(
                self.state, self.step.kinds, group=group
            ):
                fix = self.state["stages"].get(fix_id)
                if fix and fix["status"] == "pending":
                    fix["status"] = "skipped"
                    reviews = [
                        s
                        for s in self.stages()
                        if self.is_review(s["kind"])
                        and review.review_group(s["kind"], self.step.kinds) == group
                    ]
                    if len(reviews) == 1:
                        self.event(f"the review has no findings; skipping {fix_id}")
                    else:
                        self.event(f"no review has a finding; skipping {fix_id}")
                    self.save()
        elif self.is_repair(kind) and not attempt.get("changed"):
            stage["status"] = "done"
            self.save()
            notes = fill(self.step.kinds[kind]["outputs"][0], self.stage_values(stage))
            raise Stop(
                f"{stage['id']} changed no file for the failed "
                f"{stage['params']['failed']} check",
                f"Read {notes}. Fix the cause, then run the resume "
                f"command. The checks run again.",
            )
        after = self.step.kinds[kind].get("after_done")
        if after and not failed:
            after(self, stage)

    def is_review(self, kind: str) -> bool:
        return review.is_review(kind, self.step.kinds)

    def last_review(self, stage: dict) -> bool:
        """Tells if no review stage in the same group after this one is still to run."""
        group = review.review_group(stage["kind"], self.step.kinds)
        order = self.state["order"]
        later = order[order.index(stage["id"]) + 1 :]
        return not any(
            self.is_review(self.state["stages"][i]["kind"])
            and review.review_group(self.state["stages"][i]["kind"], self.step.kinds)
            == group
            and self.state["stages"][i]["status"] not in ("done", "skipped")
            for i in later
        )

    def is_repair(self, kind: str) -> bool:
        return kind == "repair" or bool(self.step.kinds[kind].get("repair"))

    def failure_action(self, result: dict, logs: str) -> str:
        detail = result.get("detail", "")
        hint = next(
            (text for key, text in self.step.failure_hints if key in detail),
            "Read the results and the logs. Fix the cause.",
        )
        return (
            f"{hint} The logs are in {logs}/ in the worktree. Then run "
            f"the resume command. The stage runs again."
        )

    # --- Prompts and RUN.md ---------------------------------------------------

    def render_prompt(
        self,
        stage: dict,
        out_dir: Path,
        retry: tuple[dict, list[str]] | None = None,
        worktree_view: Path | None = None,
        snapshot_commit: str | None = None,
    ) -> str:
        kind = self.step.kinds[stage["kind"]]
        visible_root = worktree_view or self.worktree
        checkpoint = snapshot_commit or self.repo.head()
        lines = [
            f"# Task {stage['id']}",
            "",
            f"- Tool: {stage['tool']}",
            f"- Kind: {stage['kind']}",
            f"- Date: {datetime.date.today().isoformat()}",
            f"- Worktree (read only): {visible_root}",
            f"- Worktree checkpoint: {checkpoint}",
            f"- Run base commit: {self.state['base_commit']}",
            *(
                [f"- Product snapshot commit: {snapshot_commit}"]
                if snapshot_commit
                else []
            ),
            *[
                f"- {label}: {visible_root / rel}"
                for label, rel in self.step.references
            ],
            f"- Driver source (read only): {self.settings['driver_source']}",
            f"- Other read-only references: {', '.join(self.settings['read_roots'])}",
            f"- Output root: {out_dir}",
            "",
            "Files that you may change, relative to the output root:",
            "",
            *([f"- {rel}" for rel in kind["writes"]] or ["- none"]),
            "",
            "Required outputs, relative to the output root:",
            "",
            *[f"- {rel}" for rel in self.outputs(stage)],
            "",
            "Parameters:",
            "",
            *([f"- {k}: {v}" for k, v in stage["params"].items()] or ["- none"]),
            "",
        ]
        if retry is not None:
            prior, problems = retry
            lines += [
                "## Output check retry (read this first)",
                "",
                (
                    f"Attempt {prior['n']} finished this task, but the output "
                    f"check rejected its files. The runner copied the allowed "
                    f"files from attempt {prior['n']} into the output root "
                    f"({out_dir})."
                ),
                "",
                "Output check problems to fix:",
                "",
                *[f"- {p}" for p in problems],
                "",
                (
                    "Do not redo the whole task from scratch. Open the existing "
                    "files in the output root. Fix only the listed problems and "
                    "keep companion markdown and JSON files consistent. Check "
                    "that every field meets the rules below, and keep all other "
                    "completed work intact."
                ),
                "",
            ]
        values = self.stage_values(stage)
        values["worktree"] = str(visible_root)
        if snapshot_commit:
            values["snapshot_commit"] = snapshot_commit
        # A step prompt places each shared fragment with a {shared_<name>}
        # placeholder, so the step keeps the order of its own sections.
        values.update(
            {
                f"shared_{path.stem}": fill(path.read_text(), values).rstrip("\n")
                for path in sorted(SHARED_PROMPTS.glob("*.md"))
            }
        )
        texts = [
            fill((self.step.home / "prompts" / name).read_text(), values)
            for name in ("common.md", kind["prompt"])
        ]
        return "\n".join(lines) + "\n" + "\n".join(texts)

    def write_run_md(self) -> None:
        atomic_write(self.worktree / f"{self.step.out}/RUN.md", self.render_run_md())

    def render_run_md(self, state: dict | None = None) -> str:
        state = state or self.state
        stages = [state["stages"][i] for i in state["order"]]
        last = state.get("last_checkpoint")
        lines = [
            f"# {self.step.name} run",
            "",
            "The runner writes this file. Do not edit it by hand.",
            "",
            f"- Status: {state['status']}",
            f"- Updated: {stamp(now())}",
            f"- Run base commit: {state['base_commit'][:11]}",
            "- Last completed checkpoint: "
            + (f"{last['stage']} ({last['commit'][:11]})" if last else "none"),
            f"- Push pending: {state['push']['pending']}",
        ]
        if state["status"] == "stopped":
            lines.append(f"- Stop reason: {state.get('stop_reason', '')}")
        lines += ["", "## Next step", ""]
        lines += self.next_step_lines(state, stages)
        lines += ["", "## Tools", ""]
        pauses = [("claude", state["tools"]["claude"])]
        pauses += [
            (f"claude ({name})", info)
            for name, info in state.get("accounts", {}).items()
        ]
        pauses.append(("codex", state["tools"]["codex"]))
        if "gemini" in state["tools"]:
            pauses.append(("gemini", state["tools"]["gemini"]))
        for tool, info in pauses:
            if info["paused_until"] > now():
                lines.append(
                    f"- {tool}: paused until "
                    f"{stamp(info['paused_until'])}. {info['reason']}"
                )
            else:
                lines.append(f"- {tool}: available")
        lines += [
            "",
            "## Stages",
            "",
            "| Stage | Tool | Status | Attempts | Result | Commit |",
            "|---|---|---|---|---|---|",
        ]
        for s in stages:
            result = s.get("result") or {}
            verdict = {True: "pass", False: "fail"}.get(result.get("passed"), "")
            lines.append(
                f"| {s['id']} | {self.tool_label(s)} | {s['status']} | "
                f"{len(s['attempts'])} | {verdict} | "
                f"{(s['commit'] or '')[:10]} |"
            )
        if uses_camera(self.step):
            lines += self.camera_lines(state)
        if state["errors"]:
            lines += ["", "## Errors", ""]
            for error in state["errors"][-10:]:
                detail = error["detail"].replace("\n", " ")[:400]
                lines.append(
                    f"- {error['time']} {error['kind']} "
                    f"{error['stage'] or ''}: {detail}"
                )
        return "\n".join(lines) + "\n"

    def tool_label(self, stage: dict) -> str:
        pinned = self.pinned(stage)
        return f"{stage['tool']} ({pinned})" if pinned else stage["tool"]

    def camera_lines(self, state: dict) -> list[str]:
        camera = state.get("camera")
        lines = ["", "## Camera", ""]
        if camera is None:
            lines.append("- No camera stage is open. The last cleanup was verified.")
        else:
            lines.append(
                f"- Stage {camera['stage']} is open. Driver groups: "
                f"{camera['pgids']}. Cleanup verified: no."
            )
        if state.get("baseline"):
            lines.append(f"- Baseline values: {json.dumps(state['baseline'])}")
        return lines

    def next_step_lines(self, state: dict, stages: list[dict]) -> list[str]:
        if state["status"] == "complete":
            return [
                f"The run is complete. Read {self.step.out}/report.md.",
                "",
                (
                    "After this commit, the runner pushes and checks that "
                    "the remote branch has it. If the push fails, the runner "
                    "prints the retry command and writes it to "
                    "final-status.txt in the run folder."
                ),
            ]
        lines = []
        for s in stages:
            if s["status"] in ("done", "skipped"):
                continue
            if s["status"] != "pending" or s["attempts"]:
                last = s["attempts"][-1] if s["attempts"] else {}
                lines.append(
                    f"- Unfinished: {s['id']} ({s['tool']}), status "
                    f"{s['status']}, last outcome "
                    f"{last.get('outcome') or 'running'}."
                )
        if state["status"] == "stopped":
            lines += [
                "",
                "The run stopped. What to do:",
                "",
                state.get("stop_action")
                or "Read the stop reason and the errors below, and fix the cause.",
                "",
                (
                    "Then run this command from the worktree root to "
                    "resume from the last checkpoint:"
                ),
                "",
                f"    {self.command}",
            ]
        else:
            lines += [
                "",
                (
                    "If the workstation restarted, run this command "
                    "from the worktree root. The runner resumes from the "
                    "last checkpoint:"
                ),
                "",
                f"    {self.command}",
            ]
        return lines
