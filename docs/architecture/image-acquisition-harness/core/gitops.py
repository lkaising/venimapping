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
import shutil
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

    def remote_head_checked(self) -> tuple[bool, str]:
        """Returns (reachable_ok, 40-char sha or error text)."""
        env = dict(os.environ, GIT_TERMINAL_PROMPT="0")
        env.setdefault("GIT_SSH_COMMAND", "ssh -o BatchMode=yes")
        res = subprocess.run(
            ["git", "ls-remote", self.remote, f"refs/heads/{self.branch}"],
            cwd=self.worktree,
            env=env,
            capture_output=True,
            text=True,
            stdin=subprocess.DEVNULL,
            timeout=60,
            check=False,
        )
        if res.returncode != 0:
            return False, (res.stderr or res.stdout).strip()
        return True, res.stdout.split("\t")[0].strip()

    def commit_exists(self, rev: str) -> bool:
        return subprocess.run(
            ["git", "cat-file", "-e", f"{rev}^{{commit}}"],
            cwd=self.worktree, capture_output=True).returncode == 0

    def is_ancestor(self, ancestor: str, descendant: str = "HEAD") -> bool:
        return subprocess.run(
            ["git", "merge-base", "--is-ancestor", ancestor, descendant],
            cwd=self.worktree, capture_output=True).returncode == 0

    def export_snapshot(self, commit: str, dest: Path,
                        base_commit: str | None = None) -> Path:
        """Creates an isolated read-only checkout of commit at dest.

        The snapshot repository holds only history up to commit so later
        review or fix commits in the worktree are absent from both the tree
        and git history.
        """
        if dest.exists():
            shutil.rmtree(dest)
        dest.mkdir(parents=True)
        git(dest, "init", "--quiet")
        depth_args: list[str] = []
        if base_commit and self.commit_exists(base_commit) and \
                self.is_ancestor(base_commit, commit):
            count_text = self.git("rev-list", "--count",
                                  f"{base_commit}..{commit}").strip()
            if count_text.isdigit():
                depth_args = [f"--depth={int(count_text) + 5}"]
        git(dest, "fetch", "--quiet", "--no-tags", *depth_args,
            "--upload-pack=git -c uploadpack.allowAnySHA1InWant=true upload-pack",
            self.worktree.resolve().as_uri(), commit)
        git(dest, "checkout", "--quiet", "FETCH_HEAD")
        # Remove fetch metadata and reflogs so the isolated snapshot repo holds
        # zero reference to the real worktree path.
        for meta in ("FETCH_HEAD", "ORIG_HEAD"):
            (dest / ".git" / meta).unlink(missing_ok=True)
        shutil.rmtree(dest / ".git" / "logs", ignore_errors=True)
        if git(dest, "rev-parse", "HEAD").strip() != commit:
            raise Stop(f"snapshot checkout at {dest} does not match {commit}")
        return dest
