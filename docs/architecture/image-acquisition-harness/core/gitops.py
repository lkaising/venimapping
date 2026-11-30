# ------------------------------------------------------------------------------
#  Filename: gitops.py
#
#  Purpose:  Runs the git commands of the harness on the step worktree:
#            checkpoint commits with the step trailers, the search for a
#            commit by its trailers, the push, the remote head, and the guard
#            snapshot of the worktree and the driver checkout.
#
#  Usage:    from core.gitops import Repo, git
#
#  Copyright (C) 2026 Logan Kaising.  All rights reserved.
# ------------------------------------------------------------------------------

from __future__ import annotations

import os
import subprocess
from pathlib import Path

from core.common import Stop, excerpt


def git(cwd: Path, *args: str, check: bool = True) -> str:
    env = dict(os.environ)
    env.setdefault("GIT_SSH_COMMAND", "ssh -o BatchMode=yes")
    env["GIT_TERMINAL_PROMPT"] = "0"
    result = subprocess.run(
        ["git", *args], cwd=cwd, env=env,
        capture_output=True, text=True, stdin=subprocess.DEVNULL)
    if check and result.returncode != 0:
        raise Stop(f"git {' '.join(args)} failed: "
                   f"{excerpt(result.stderr + result.stdout)}")
    return result.stdout if check else result.stdout + result.stderr


class Repo:
    """The step worktree, its remote branch, and its trailer prefix."""

    def __init__(self, worktree: Path, remote: str, branch: str,
                 trailer: str) -> None:
        self.worktree = worktree
        self.remote = remote
        self.branch = branch
        self.trailer = trailer

    def git(self, *args: str, cwd: Path | None = None,
            check: bool = True) -> str:
        return git(cwd or self.worktree, *args, check=check)

    def head(self, cwd: Path | None = None) -> str:
        return self.git("rev-parse", "HEAD", cwd=cwd).strip()

    def guard_snapshot(self, driver: Path) -> dict:
        return {
            "worktree_head": self.head(),
            "worktree_status": self.git("status", "--porcelain=v1", "-uall"),
            "driver_head": self.head(driver),
            "driver_status": self.git("status", "--porcelain=v1", cwd=driver),
        }

    def staged_unchanged(self, rel: str) -> bool:
        return subprocess.run(
            ["git", "diff", "--cached", "--quiet", "--", rel],
            cwd=self.worktree).returncode == 0

    def tracked(self, rel: str) -> bool:
        return subprocess.run(
            ["git", "cat-file", "-e", f"HEAD:{rel}"],
            cwd=self.worktree, capture_output=True).returncode == 0

    def commit(self, paths: list[str], subject: str,
               trailers: dict[str, str]) -> None:
        """Commits only these staged paths, with the step trailers."""
        message = subject + "\n\n" + "\n".join(
            f"{self.trailer}-{k}: {v}" for k, v in trailers.items())
        self.git("commit", "--quiet", "-m", message, "--", *paths)

    def find_commit(self, stage_id: str, attempt: int) -> str | None:
        found = self.git(
            "log", "-n", "1", "--format=%H", "--all-match",
            f"--grep=^{self.trailer}-Stage: {stage_id}$",
            f"--grep=^{self.trailer}-Attempt: {attempt}$").strip()
        return found or None

    def push(self) -> str:
        return self.git("push", "--quiet", self.remote,
                        f"HEAD:refs/heads/{self.branch}", check=False)

    def remote_head(self) -> str:
        listing = self.git("ls-remote", self.remote,
                           f"refs/heads/{self.branch}", check=False)
        return listing.split("\t")[0].strip()
