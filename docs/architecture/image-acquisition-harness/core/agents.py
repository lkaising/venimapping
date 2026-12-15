# ------------------------------------------------------------------------------
#  Filename: agents.py
#
#  Purpose:  Starts the Claude, Codex, and Gemini tasks of the harness and
#            classifies how each one ended: ok, a quota error with its reset
#            time, a transient error, or an error. Also picks the Claude
#            account for each launch.
#
#  Usage:    from core import agents
#
#  Copyright (C) 2026 Logan Kaising.  All rights reserved.
# ------------------------------------------------------------------------------

from __future__ import annotations

import datetime
import json
import os
import re
import subprocess
from pathlib import Path
from typing import Callable
from zoneinfo import ZoneInfo

from core.common import boot_id, kill_group, now

# --- Configuration ------------------------------------------------------------

# The agent tools. Each one is also the settings key of its command.
TOOLS = ("claude", "codex", "gemini")

QUOTA_PATTERNS = [
    re.compile(p, re.IGNORECASE)
    for p in (
        r"usage limit",
        r"hit your (?:\w+ ){0,3}limit",
        r"spend limit",
        r"usage_limit_reached",
        r"UsageLimitReached",
        r"limit reached\|\d{10}",
        r"out of (?:extra )?usage",
    )
]

# No run has hit the Gemini limit yet, so these are the Google API terms.
# spent_quota reads the real limit from the CLI and does not need them.
GEMINI_QUOTA_PATTERNS = [
    re.compile(p, re.IGNORECASE)
    for p in (r"RESOURCE_EXHAUSTED", r"\bquota\b", r"\b429\b")
]

# The text of a Gemini run that ended at an action it may not do. Another
# attempt often takes another path, so the class is transient.
GEMINI_DENIED = "the run ended early at a denied action"

TRANSIENT_PATTERNS = [
    re.compile(p, re.IGNORECASE)
    for p in (
        r"overloaded",
        r"\b(?:500|502|503|504|529)\b",
        r"rate_limit_error",
        r"ECONNRESET|ECONNREFUSED|ETIMEDOUT|EAI_AGAIN|ENOTFOUND|EPIPE",
        r"connection (?:reset|refused|closed|error|timed out)",
        r"network (?:error|is unreachable)",
        r"temporar(?:y|ily) (?:failure|unavailable)",
        r"stream disconnected",
        r"socket hang up",
        r"fetch failed",
        r"service unavailable",
        r"request timed out",
        re.escape(GEMINI_DENIED),
    )
]

MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()


# --- Error classification -----------------------------------------------------


def parse_reset(text: str, reference: float) -> float | None:
    """Returns the reset time a quota message reports, or None."""
    found = _parse_reset(text, reference)
    if found is None or found > reference + 8 * 86400:
        return None
    return max(found, reference)


def _parse_reset(text: str, reference: float) -> float | None:
    match = re.search(r"\|(\d{10})\b", text)
    if match:
        return float(match.group(1))

    match = re.search(r"resets?_?at\"?\s*[:=]\s*\"?(\d{10})", text)
    if match:
        return float(match.group(1))

    match = re.search(
        r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(?::\d{2})?(?:\.\d+)?"
        r"(?:Z|[+-]\d{2}:?\d{2})?", text)
    if match:
        try:
            moment = datetime.datetime.fromisoformat(
                match.group(0).replace("Z", "+00:00"))
        except ValueError:
            moment = None
        if moment is not None:
            if moment.tzinfo is None:
                moment = moment.astimezone()
            return moment.timestamp()

    match = re.search(
        r"resets?\s+(?:at\s+)?(\d{1,2})(?::(\d{2}))?\s*([ap]m)"
        r"(?:\s*\(([^)]+)\))?", text, re.IGNORECASE)
    if match:
        hour = int(match.group(1)) % 12
        if match.group(3).lower() == "pm":
            hour += 12
        minute = int(match.group(2) or 0)
        return _next_clock(reference, hour, minute, match.group(4))

    match = re.search(r"try again at\s+([^\n]+)", text, re.IGNORECASE)
    if match:
        return _parse_try_again(match.group(1), reference)
    return None


def _zone(name: str | None) -> datetime.tzinfo | None:
    if not name:
        return datetime.datetime.now().astimezone().tzinfo
    try:
        return ZoneInfo(name.strip())
    except Exception:
        return None


def _next_clock(reference: float, hour: int, minute: int,
                zone_name: str | None) -> float | None:
    zone = _zone(zone_name)
    if zone is None:
        return None
    base = datetime.datetime.fromtimestamp(reference, zone)
    target = base.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if target.timestamp() <= reference:
        target += datetime.timedelta(days=1)
    return target.timestamp()


def _parse_try_again(raw: str, reference: float) -> float | None:
    raw = raw.strip().rstrip(".").strip()
    raw = re.sub(r"(\d{1,2})(st|nd|rd|th)\b", r"\1", raw)

    match = re.match(
        r"([A-Za-z]{3})[a-z]*\.?\s+(\d{1,2}),?\s+(\d{4}),?\s+(?:at\s+)?"
        r"(\d{1,2}):(\d{2})\s*([AaPp][Mm])?", raw)
    if match and match.group(1).lower() in MONTHS:
        hour = int(match.group(4))
        if match.group(6):
            hour = hour % 12 + (12 if match.group(6).lower() == "pm" else 0)
        moment = datetime.datetime(
            int(match.group(3)), MONTHS.index(match.group(1).lower()) + 1,
            int(match.group(2)), hour, int(match.group(5))).astimezone()
        return moment.timestamp()

    match = re.match(r"(\d{1,2}):(\d{2})\s*([AaPp][Mm])?", raw)
    if match:
        hour = int(match.group(1))
        if match.group(3):
            hour = hour % 12 + (12 if match.group(3).lower() == "pm" else 0)
        return _next_clock(reference, hour, int(match.group(2)), None)
    return None


def classify(tool: str, returncode: int | None, stdout: str, stderr: str,
             timed_out: bool, timeout_s: int) -> tuple[str, str]:
    """Returns (class, detail). Class is ok, quota, transient, or error."""
    if timed_out:
        return "error", f"no result after {timeout_s} s; the runner killed it"

    if tool == "claude":
        failed, detail = _claude_failure(returncode, stdout)
    elif tool == "gemini":
        failed, detail = _gemini_failure(returncode, stdout)
    else:
        failed, detail = _codex_failure(returncode, stdout)
    if not failed:
        return "ok", ""

    text = "\n".join(part for part in (detail, stderr) if part.strip())
    if not text.strip():
        text = f"exit code {returncode} with no error text"
    patterns = QUOTA_PATTERNS
    if tool == "gemini":
        patterns = patterns + GEMINI_QUOTA_PATTERNS
    if any(p.search(text) for p in patterns):
        return "quota", text
    if any(p.search(text) for p in TRANSIENT_PATTERNS):
        return "transient", text
    return "error", text


def _claude_failure(returncode: int | None, stdout: str) -> tuple[bool, str]:
    result = None
    for line in reversed(stdout.strip().splitlines()):
        try:
            candidate = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(candidate, dict) and candidate.get("type") == "result":
            result = candidate
            break
    if result is None:
        return True, stdout
    text = str(result.get("result", ""))
    if result.get("is_error") or result.get("subtype") != "success":
        return True, f"{result.get('subtype', '')}: {text}"
    return returncode != 0, text


def _codex_failure(returncode: int | None, stdout: str) -> tuple[bool, str]:
    messages = []
    completed = False
    for line in stdout.splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        kind = event.get("type")
        if kind == "error":
            messages.append(str(event.get("message", "")))
        elif kind == "turn.failed":
            messages.append(str((event.get("error") or {}).get("message", "")))
        elif kind == "turn.completed":
            completed = True
    if messages or returncode != 0 or not completed:
        return True, "\n".join(messages)
    return False, ""


def _gemini_failure(returncode: int | None, stdout: str) -> tuple[bool, str]:
    """Reads the one JSON result of the CLI.

    A run with no person cannot ask for a permission. The CLI then ends the
    run with the status SUCCESS, exit 0, and an empty response, so the
    status alone does not show that the task is complete.
    """
    try:
        result = json.loads(stdout)
    except json.JSONDecodeError:
        return True, stdout
    if not isinstance(result, dict):
        return True, stdout
    if result.get("status") != "SUCCESS":
        return True, f"{result.get('status')}: {result.get('error', '')}"
    if not str(result.get("response", "")).strip():
        denied = [str(d.get("action")) for d in
                  result.get("denied_actions") or [] if isinstance(d, dict)]
        if denied:
            return True, f"{GEMINI_DENIED}: {', '.join(denied)}"
        return True, "the run ended with an empty response"
    return returncode != 0, str(result.get("error") or "")


def spent_quota(usage: str) -> str | None:
    """Returns the reset time of a used-up Gemini limit, or None.

    usage is the output of the usage command of the CLI. Each line has the
    model group, the limit, the percent that remains, and the reset time,
    with a tab between them. When two limits are used up, the later reset
    counts.
    """
    resets = []
    for line in usage.splitlines():
        cells = [cell.strip() for cell in line.split("\t")]
        if len(cells) >= 4 and cells[0].startswith("Gemini") \
                and cells[2] == "0%":
            resets.append(cells[3])
    return max(resets) if resets else None


# --- Invocation ---------------------------------------------------------------


def claude_tools(out_dir: Path, worktree: Path, read_roots: list[str],
                 driver_source: str) -> list[str]:
    tools = ["Glob", "Grep", "TodoWrite",
             f"Edit(/{out_dir}/**)", f"Write(/{out_dir}/**)"]
    tools += [f"Read(/{root}/**)" for root in
              [str(worktree), *read_roots, str(out_dir)]]
    for verb in ("log", "show", "diff", "grep", "ls-files", "blame"):
        tools.append(f"Bash(git -C {worktree} {verb}:*)")
        tools.append(f"Bash(git -C {driver_source} {verb}:*)")
    return tools


def codex_model(config: dict) -> list[str]:
    """Returns the codex options that pin the model and its reasoning
    effort, from model and reasoning_effort in the codex settings.

    Without them, codex takes the defaults of ~/.codex/config.toml, which
    the Codex app can change. A step that sets neither gets no option.
    """
    argv = []
    if config.get("model"):
        argv += ["--model", config["model"]]
    if config.get("reasoning_effort"):
        argv += ["--config",
                 f'model_reasoning_effort="{config["reasoning_effort"]}"']
    return argv


def gemini_settings(
    out_dir: Path, read_only: list[str], extra_deny: list[str] | None = None
) -> str:
    """Returns the session settings that confine a Gemini task, as JSON.

    They replace the personal settings of the CLI for this run only.

    1. The file tools and the shell write only in out_dir. The shell runs in
       the terminal sandbox of the CLI, which has no network.
    2. The task can read the disk, as a Codex task can. It cannot read the
       hidden files of the home folder, because they hold the credentials.
       The CLI keeps long command outputs in .gemini and protects its own
       files there, so .gemini is not in the list.
    3. A denied action gives the model an error, and the run continues. An
       action with no rule ends the run, so the rules deny what they can.

    Without the sandbox, each shell command has no rule and ends the run.
    No rule of the CLI stops its web search tool. A prompt can forbid it.
    """
    hidden = sorted(str(path) for path in Path.home().glob(".*")
                    if path.name != ".gemini")
    return json.dumps({
        "agentMode": "accept-edits",
        "toolPermission": "proceed-in-sandbox",
        "enableTerminalSandbox": True,
        "allowNonWorkspaceAccess": False,
        "permissions": {
            "allow": [f"write_file({out_dir})", "read_file(*)"],
            "deny": [*[f"write_file({root})" for root in read_only],
                     *[f"read_file({path})" for path in hidden],
                     *(extra_deny or []),
                     "read_url(*)", "execute_url(*)", "mcp(*)"],
        },
    })


def gemini_command(config: dict, settings: str) -> list[str]:
    """Returns the command of a Gemini task. The prompt comes on stdin.

    The model is required, because the default is the last choice in the
    interactive CLI. The model name includes the reasoning effort.
    """
    return [*config["command"], "--model", config["model"],
            "--mode", "accept-edits", "--sandbox",
            "--settings", settings, "--output-format", "json"]


def command(tool: str, config: dict, out_dir: Path, attempt_dir: Path,
            tools: list[str], read_only: list[str] | None = None,
            extra_deny: list[str] | None = None) -> list[str]:
    if tool == "gemini":
        return gemini_command(config,
                              gemini_settings(out_dir, read_only or [],
                                              extra_deny))
    if tool == "claude":
        argv = [*config["command"], "-p", "--output-format", "json",
                "--permission-mode", "acceptEdits",
                "--permission-prompts", "none",
                "--no-session-persistence",
                "--disallowedTools", "WebFetch", "WebSearch",
                "--allowedTools", *tools]
        if config.get("model"):
            argv += ["--model", config["model"]]
        return argv
    return [*config["command"], "exec", "--json", *codex_model(config),
            "--sandbox", "workspace-write",
            "--skip-git-repo-check", "--ephemeral",
            "--color", "never", "-C", str(out_dir),
            "-o", str(attempt_dir / "last-message.md"), "-"]


def environment(stage_env: str, stage_id: str,
                account: dict | None) -> dict[str, str]:
    env = dict(os.environ)
    env[stage_env] = stage_id
    if account is not None:
        env.pop("CLAUDE_CONFIG_DIR", None)
        if account["config_dir"]:
            env["CLAUDE_CONFIG_DIR"] = os.path.expanduser(
                account["config_dir"])
    return env


def invoke(tool: str, config: dict, argv: list[str], env: dict[str, str],
           prompt: str, attempt: dict, attempt_dir: Path, out_dir: Path,
           started: Callable[[], None]) -> tuple[str, str]:
    """Runs one agent task and returns its class and detail."""
    with open(attempt_dir / "stdout.log", "w") as stdout, \
            open(attempt_dir / "stderr.log", "w") as stderr:
        process = subprocess.Popen(
            argv, cwd=out_dir, env=env, stdin=subprocess.PIPE,
            stdout=stdout, stderr=stderr, text=True,
            start_new_session=True)
        attempt["pid"] = process.pid
        attempt["boot_id"] = boot_id()
        started()
        try:
            process.stdin.write(prompt)
            process.stdin.close()
        except BrokenPipeError:
            pass
        timed_out = False
        try:
            process.wait(timeout=config["timeout_s"])
        except subprocess.TimeoutExpired:
            kill_group(process.pid, 5)
            process.wait()
            timed_out = True
    kind, detail = classify(tool, process.returncode,
                            (attempt_dir / "stdout.log").read_text(),
                            (attempt_dir / "stderr.log").read_text(),
                            timed_out, config["timeout_s"])
    if tool == "gemini" and kind != "ok" and not timed_out:
        reset = spent_quota(gemini_usage(config, env))
        if reset:
            return "quota", f"the Gemini usage limit resets at {reset}\n{detail}"
    return kind, detail


def gemini_usage(config: dict, env: dict[str, str]) -> str:
    """Returns the limits that the CLI reports, or an empty text."""
    try:
        result = subprocess.run(
            [*config["command"], "usage"], env=env, capture_output=True,
            text=True, stdin=subprocess.DEVNULL, timeout=60, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return result.stdout


# --- Accounts -----------------------------------------------------------------


def pick_account(state: dict, accounts: list[dict]) -> str:
    start = state["account_next"] % len(accounts)
    order = accounts[start:] + accounts[:start]
    at = now()
    chosen = next((a for a in order if state["accounts"][a["name"]]
                   ["paused_until"] <= at), order[0])
    state["account_next"] = (accounts.index(chosen) + 1) % len(accounts)
    return chosen["name"]


def sync_claude_pause(state: dict, accounts: list[dict]) -> None:
    if accounts:
        state["tools"]["claude"].update(
            paused_until=min(state["accounts"][a["name"]]["paused_until"]
                             for a in accounts),
            reason="every Claude account is paused")
