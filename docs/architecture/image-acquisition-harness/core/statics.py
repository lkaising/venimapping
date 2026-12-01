# ------------------------------------------------------------------------------
#  Filename: statics.py
#
#  Purpose:  Runs the static tools of the project for a harness stage:
#            clang-tidy through scripts/tidy.sh and the include audit through
#            scripts/audit-includes.sh. Reads both reports, and gives the
#            include audit an environment with no variable that points into
#            the checkout.
#
#  Usage:    from core import statics
#            A kind with "run": statics.tidy_stage or statics.includes_stage.
#
#  Copyright (C) 2026 Logan Kaising.  All rights reserved.
# ------------------------------------------------------------------------------

from __future__ import annotations

import os
import re
import shutil
from pathlib import Path

from core.build import Shell
from core.common import atomic_write, excerpt
from core.runner import fill

# --- Configuration ------------------------------------------------------------

# The diagnostic pattern of scripts/tidy.sh, in Python form. The location is
# optional, as in the script.
TIDY_LINE_RE = re.compile(
    r"^(?:(?P<file>[^\s|:](?:[^|:]|:[^ |])*):(?P<line>\d+):(?P<col>\d+): )?"
    r"(?P<level>warning|error): (?P<text>.*)$"
)
TIDY_CHECK_RE = re.compile(r"\[(?P<check>[A-Za-z0-9_,.-]+)\]$")
TIDY_TOTAL_RE = re.compile(r"\[venimapping\] total findings: (\d+)")
TIDY_NONE = "[venimapping] no findings"

INCLUDE_RESULT_RE = re.compile(r"^\s*Result\s+(\S+)", re.MULTILINE)
INCLUDE_COUNT_RE = re.compile(r"^\s*Verified removable together\s+(\S+)", re.MULTILINE)
INCLUDE_SECTION = "Removable together (verified)"
INCLUDE_FILE_RE = re.compile(r"^(?P<file>\S+?)(?P<public>\s+\(public header\))?$")
INCLUDE_DIRECTIVE_RE = re.compile(
    r"^  (?P<line>\d+)\s+(?P<directive>#\s*include.*?)\s*$"
)


# --- clang-tidy ---------------------------------------------------------------


def parse_tidy_report(text: str, root: Path) -> list[dict]:
    """Returns each clang-tidy diagnostic of a report once, in report order.

    A file under root gets a path relative to it. Lines that are not
    diagnostics, for example "N warnings generated.", do not count.
    """
    seen, found = set(), []
    for raw in text.splitlines():
        line = raw.rstrip()
        match = TIDY_LINE_RE.match(line)
        if not match or line in seen:
            continue
        seen.add(line)
        check = TIDY_CHECK_RE.search(line)
        path = match["file"] or ""
        try:
            rel = str(Path(path).resolve().relative_to(root.resolve())) if path else ""
        except ValueError:
            rel = path
        found.append(
            {
                "file": rel,
                "line": int(match["line"] or 0),
                "col": int(match["col"] or 0),
                "level": match["level"],
                "check": check["check"] if check else "",
                "text": match["text"],
            }
        )
    return found


def tidy_summary(output: str) -> int | None:
    """Returns the finding count that tidy.sh printed, or None if it printed
    no summary. Zero means that it printed "no findings"."""
    total = TIDY_TOTAL_RE.search(output)
    if total:
        return int(total.group(1))
    return 0 if TIDY_NONE in output else None


def run_tidy(shell: Shell, settings: dict, worktree: Path) -> dict:
    """Runs scripts/tidy.sh check and returns the findings.

    tidy.sh exits 1 on a finding and also on an error, so the summary line
    tells them apart. A run without a summary did not finish.
    """
    code, output, _ = shell.run(
        settings["command"], settings["timeout_s"], cwd=worktree
    )
    report = worktree / settings["report"]
    text = report.read_text(errors="replace") if report.is_file() else ""
    if report.is_file():
        shutil.copyfile(report, shell.cwd / "report.txt")
    findings = parse_tidy_report(text, worktree)
    count = tidy_summary(output)
    ran = code in (0, 1) and count is not None and (code == 0) == (count == 0)
    return {
        "tool_ran": ran,
        "exit": code,
        "count": count,
        "findings": findings,
        "error": "" if ran else excerpt(output, 600),
    }


# --- Include audit ------------------------------------------------------------


def report_sections(text: str) -> dict[str, list[str]]:
    """Splits an include audit report at its headings.

    A heading is a line that a line of dashes of the same length follows.
    """
    lines = text.splitlines()
    sections: dict[str, list[str]] = {}
    current: list[str] | None = None
    index = 0
    while index < len(lines):
        line = lines[index]
        below = lines[index + 1] if index + 1 < len(lines) else ""
        if line.strip() and below == "-" * len(line):
            current = sections.setdefault(line, [])
            index += 2
            continue
        if current is not None:
            current.append(line)
        index += 1
    return sections


def parse_include_report(text: str) -> dict:
    """Returns the result and the verified removable includes of a report.

    A file line names a .cpp file alone, or a header with "(public header)"
    after it. Each directive line under it gives the original line number.
    """
    result = INCLUDE_RESULT_RE.search(text)
    count = INCLUDE_COUNT_RE.search(text)
    removable = []
    current = None
    for line in report_sections(text).get(INCLUDE_SECTION, []):
        directive = INCLUDE_DIRECTIVE_RE.match(line)
        if directive and current is not None:
            removable.append(
                {
                    **current,
                    "line": int(directive["line"]),
                    "directive": directive["directive"],
                }
            )
            continue
        listed = INCLUDE_FILE_RE.match(line)
        if listed and line.strip() != "None." and "/" in listed["file"]:
            current = {"file": listed["file"], "public": bool(listed["public"])}
    number = count.group(1) if count else ""
    return {
        "result": result.group(1) if result else "",
        "count": int(number) if number.isdigit() else None,
        "removable": removable,
    }


def points_into(value: str, roots: set[str]) -> bool:
    """Tells if an absolute path in a variable value lies under a root."""
    for piece in value.split(os.pathsep):
        if not piece.startswith(os.sep):
            continue
        for path in {os.path.normpath(piece), os.path.realpath(piece)}:
            if any(path == root or path.startswith(root + os.sep) for root in roots):
                return True
    return False


def audit_environment(env: dict[str, str], worktree: Path) -> tuple[dict, list[str]]:
    """Returns env without the variables that point into the worktree.

    The include audit refuses to start when a variable points into the
    checkout. After a build, env.sh adds this worktree's install overlay,
    and the runner itself runs in the worktree. PATH keeps its other parts.
    """
    roots = {os.path.normpath(str(worktree)), os.path.realpath(worktree)}
    clean = {
        key: value
        for key, value in env.items()
        if key == "PATH" or not points_into(value, roots)
    }
    clean["PATH"] = os.pathsep.join(
        part
        for part in env.get("PATH", "").split(os.pathsep)
        if not points_into(part, roots)
    )
    return clean, sorted(set(env) - set(clean))


def run_include_audit(shell: Shell, settings: dict, worktree: Path) -> dict:
    """Runs scripts/audit-includes.sh and returns the verified removals.

    The audit exits 0 when it finished. Only a VERIFIED report whose count
    matches its list counts as a run.
    """
    code, output, _ = shell.run(
        settings["command"], settings["timeout_s"], cwd=worktree
    )
    report = worktree / settings["report"]
    text = report.read_text(errors="replace") if report.is_file() else ""
    if report.is_file():
        shutil.copyfile(report, shell.cwd / "report.txt")
    parsed = parse_include_report(text)
    ran = (
        code == 0
        and parsed["result"] == "VERIFIED"
        and parsed["count"] == len(parsed["removable"])
    )
    error = ""
    if not ran:
        error = (
            f"exit {code}, result {parsed['result'] or 'missing'}, count "
            f"{parsed['count']}, {len(parsed['removable'])} listed: "
            f"{excerpt(output, 500)}"
        )
    return {
        "tool_ran": ran,
        "exit": code,
        "count": parsed["count"],
        "findings": parsed["removable"],
        "result": parsed["result"],
        "error": error,
    }


# --- Stage handlers -----------------------------------------------------------


def tidy_lines(findings: list[dict]) -> list[str]:
    lines = ["| File | Line | Column | Check | Text |", "|---|---|---|---|---|"]
    for f in findings:
        text = f["text"].replace("|", "\\|")
        lines.append(
            f"| {f['file'] or '-'} | {f['line']} | {f['col']} | {f['check']} | {text} |"
        )
    return lines


def include_lines(findings: list[dict]) -> list[str]:
    lines = ["| File | Public header | Line | Directive |", "|---|---|---|---|"]
    for f in findings:
        public = "yes" if f["public"] else "no"
        lines.append(f"| {f['file']} | {public} | {f['line']} | `{f['directive']}` |")
    return lines


def finish(
    run, stage: dict, attempt: dict, out_dir: Path, tool: str, found: dict
) -> None:
    """Sets the stage result and writes the summary file of the kind.

    A finding fails a gate kind, and a repair can fix it. In another kind
    a finding is the input of the next stage. A run that did not finish
    fails, and no file change can fix it.
    """
    kind = run.step.kinds[stage["kind"]]
    findings = found["findings"]
    count = len(findings) or found["count"] or 0
    gate = bool(kind.get("gate"))
    if not found["tool_ran"]:
        passed, repairable = False, False
        detail = f"the {tool} run did not finish: {found['error']}"
    elif count:
        passed, repairable = not gate, True
        detail = f"{tool} reported {count} findings: " + "; ".join(
            f"{f['file']}:{f['line']} {f.get('check') or f.get('directive')}"
            for f in findings[:8]
        )
    else:
        passed, repairable = True, True
        detail = f"{tool} reported no findings"
    attempt["result"] = {
        "passed": passed,
        "repairable": repairable,
        "gate": gate,
        "tool": tool,
        "count": count,
        "findings": findings,
        "detail": detail,
        "log_dir": attempt["log_dir"],
        "checks": [
            {"id": tool, "passed": passed, "detail": detail, "repairable": repairable}
        ],
    }
    if kind.get("summary"):
        rel = fill(kind["summary"], run.stage_values(stage))
        table = (
            tidy_lines(findings) if tool == "clang-tidy" else include_lines(findings)
        )
        text = [
            f"# {tool} findings of stage {stage['id']}",
            "",
            (
                "The runner writes this file from the tool report. The tool report is "
                f"in `{attempt['log_dir']}/report.txt`."
            ),
            "",
            f"- Result: {detail}",
            "",
        ]
        text += table if count else ["No findings."]
        atomic_write(out_dir / rel, "\n".join(text) + "\n")
    run.event(
        f"{stage['id']} {'passed' if passed else 'failed'}: {excerpt(detail, 300)}"
    )


def tidy_stage(run, stage: dict, attempt: dict, out_dir: Path) -> None:
    """The handler of a clang-tidy stage. The settings key is tidy."""
    log_dir = run.log_dir(stage, attempt, out_dir)
    shell = Shell(run.env(), log_dir, log_dir / "commands.log")
    found = run_tidy(shell, run.settings["tidy"], run.worktree)
    finish(run, stage, attempt, out_dir, "clang-tidy", found)


def includes_stage(run, stage: dict, attempt: dict, out_dir: Path) -> None:
    """The handler of an include audit stage. The settings key is includes."""
    log_dir = run.log_dir(stage, attempt, out_dir)
    env, dropped = audit_environment(run.env(), run.worktree)
    shell = Shell(env, log_dir, log_dir / "commands.log")
    shell.note(
        "# The include audit refuses a variable that points into the checkout. "
        f"Left out: {', '.join(dropped) or 'none'}"
    )
    found = run_include_audit(shell, run.settings["includes"], run.worktree)
    found["dropped"] = dropped
    finish(run, stage, attempt, out_dir, "include audit", found)
    attempt["result"]["dropped"] = dropped
