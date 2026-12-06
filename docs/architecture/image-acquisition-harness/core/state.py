# ------------------------------------------------------------------------------
#  Filename: state.py
#
#  Purpose:  Keeps the run state of the harness in state.json in the run
#            folder: the stages and their attempts, the tool and account
#            pauses, the repairs, the push, the events, and the errors.
#
#  Usage:    from core import state
#
#  Copyright (C) 2026 Logan Kaising.  All rights reserved.
# ------------------------------------------------------------------------------

from __future__ import annotations

import json
from pathlib import Path

from core.common import atomic_write, excerpt, now, stamp
from core.stepconfig import uses_tool


def new(base_commit: str, kinds: dict[str, dict], pipeline: list[str],
        repairs: dict[str, list[str]]) -> dict:
    # A run folder that an earlier runner wrote must still load, so the keys
    # and their order stay as they are.
    state = {
        "status": "running", "stages": {}, "order": [], "errors": [],
        "events": [], "camera": None, "baseline": None,
        "base_commit": base_commit, "last_checkpoint": None,
        "repairs": {kind: 0 for kind in repairs},
        "push": {"pending": False, "failures": 0, "last_error": ""},
        "tools": {t: {"paused_until": 0, "quota_hits": 0, "reason": ""}
                  for t in ("claude", "codex", "harness")},
        "accounts": {}, "account_next": 0,
    }
    add_tools(state, kinds)
    for kind in pipeline:
        add_stage(state, kinds, kind, {}, len(state["order"]))
    return state


def add_tools(state: dict, kinds: dict[str, dict]) -> None:
    """Adds the record of a tool that only some steps use."""
    if uses_tool(kinds, "gemini"):
        state["tools"].setdefault(
            "gemini", {"paused_until": 0, "quota_hits": 0, "reason": ""})


def add_accounts(state: dict, accounts: list[dict]) -> None:
    for account in accounts:
        state["accounts"].setdefault(
            account["name"], {"paused_until": 0, "quota_hits": 0, "reason": ""})


def add_stage(state: dict, kinds: dict[str, dict], kind: str, params: dict,
              position: int) -> str:
    count = sum(1 for s in state["stages"].values() if s["kind"] == kind)
    stage_id = f"{kind}-{count + 1}" if kinds[kind].get("numbered") else kind
    # A kind with a tool cycle takes the next tool of the cycle for each
    # stage that it adds in the run, so the count is run-wide.
    cycle = kinds[kind].get("tool_cycle")
    tool = cycle[count % len(cycle)] if cycle else kinds[kind]["tool"]
    state["stages"][stage_id] = {
        "id": stage_id, "kind": kind, "tool": tool,
        "params": params, "status": "pending", "attempts": [],
        "commit": None, "not_before": 0, "transient_failures": 0,
        "result": None,
    }
    state["order"].insert(position, stage_id)
    return stage_id


def load(path: Path) -> dict:
    return json.loads(path.read_text())


def save(path: Path, state: dict) -> None:
    atomic_write(path, json.dumps(state, indent=2))


def event(state: dict, run_dir: Path, text: str) -> None:
    state["events"].append(f"{stamp(now())} {text}")
    state["events"] = state["events"][-200:]
    with open(run_dir / "events.log", "a", encoding="utf-8") as log:
        log.write(f"{stamp(now())} {text}\n")
    print(f"[runner] {text}", flush=True)


def record_error(state: dict, run_dir: Path, kind: str, stage: str | None,
                 attempt: int | None, detail: str) -> None:
    state["errors"].append({
        "time": stamp(now()), "kind": kind, "stage": stage,
        "attempt": attempt, "detail": excerpt(detail)})
    event(state, run_dir,
          f"error ({kind}) {stage or ''}: {excerpt(detail, 200)}")
