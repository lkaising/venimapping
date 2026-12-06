# ------------------------------------------------------------------------------
#  Filename: records.py
#
#  Purpose:  Checks the records that the agents of the quality pass write:
#            findings.json of an audit stage and fixes.json of a fix stage.
#            A finding must name its file, line, function, and category, and
#            say what is wrong, the change, and why behavior stays the same.
#            A fix record must answer each finding. With line deltas, each
#            finding and each applied fix states its change in lines, and an
#            audit may list deferred findings.
#
#  Usage:    from quality import records
#            A kind with "check_outputs": partial(records.check_findings, cfg).
#
#  Copyright (C) 2026 Logan Kaising.  All rights reserved.
# ------------------------------------------------------------------------------

from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path

from quality.config import QualityStep

# --- Configuration ------------------------------------------------------------

CATEGORIES = (
    "readability",
    "logic",
    "naming",
    "structure",
    "duplication",
    "dead-code",
    "best-practice",
    "comments",
    "tests",
    "types",
    "regression",
)
# The shortest text that each field of a finding may have. A field that is
# shorter cannot say enough to apply the change without a guess.
MIN_TEXT = {"function": 2, "problem": 20, "change": 30, "why_safe": 30}
VERDICTS = ("kept", "changed")
STATUSES = ("applied", "rejected")
MIN_REASON = 15
# The shortest text of the fields that a delta or a category requires.
MIN_REQUIRED = {"buys": 15, "constraint": 15, "scenario": 30, "check": 15}
# A reduction round finding that adds lines net needs a strong reason.
MIN_REDUCTION_BUYS = 40
# The categories that may add lines in a reduction round.
GROWTH_ALLOWED = ("defect", "regression")


def record_path(run, stage: dict, out_dir: Path, name: str) -> Path:
    rel = next(r for r in run.outputs(stage) if r.endswith(name))
    return out_dir / rel


def load(path: Path) -> tuple[dict | None, str]:
    try:
        data = json.loads(path.read_text())
    except (OSError, json.JSONDecodeError) as error:
        return None, f"{path.name} is not valid JSON: {error}"
    if not isinstance(data, dict):
        return None, f"{path.name} is not a JSON object"
    return data, ""


def round_number(stage: dict) -> int:
    return int(stage["kind"].split("-")[0][1:])


def applied_before(run, number: int) -> list[str]:
    """Returns the ids of the findings that earlier rounds applied, in the
    defect stage or in the fix stage."""
    ids = []
    for earlier in range(1, number):
        for part in ("defect", "fix"):
            fix = run.state["stages"].get(f"r{earlier}-{part}") or {}
            for entry in (fix.get("result") or {}).get("fixes", []):
                if entry.get("status") == "applied":
                    ids.append(entry["id"])
    return ids


def is_whole(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def text_of(record: dict, key: str) -> str:
    value = record.get(key)
    return value.strip() if isinstance(value, str) else ""


def answers(cfg: QualityStep, kind: str, findings: list[dict]) -> list[dict]:
    """Returns the findings that a stage of the kind answers. With a defect
    stage, it answers the defect findings and the fix stage the others."""
    if not cfg.defect:
        return findings
    defect = kind.endswith("-defect")
    return [f for f in findings if (f.get("category") == "defect") == defect]


# --- Audit findings -----------------------------------------------------------


def finding_problems(cfg: QualityStep, finding, number: int) -> list[str]:
    if not isinstance(finding, dict):
        return [f"finding {finding!r} is not an object"]
    name = finding.get("id", "?")
    problems = []
    if not re.fullmatch(rf"r{number}-\d+", str(finding.get("id", ""))):
        problems.append(f"finding id {name!r} is not r{number}-<number>")
    if finding.get("file") not in cfg.files:
        problems.append(f"{name}: file {finding.get('file')!r} is not a file in scope")
    if not isinstance(finding.get("line"), int) or finding["line"] < 1:
        problems.append(f"{name}: line must be a positive number")
    if finding.get("category") not in cfg.categories:
        problems.append(
            f"{name}: category {finding.get('category')!r} is not one of "
            f"{', '.join(cfg.categories)}"
        )
    for key, least in MIN_TEXT.items():
        text = finding.get(key)
        if not isinstance(text, str) or len(text.strip()) < least:
            problems.append(
                f"{name}: {key} is missing or shorter than {least} characters"
            )
    if cfg.deltas:
        problems += delta_problems(cfg, finding, number)
    return problems


def delta_problems(cfg: QualityStep, finding: dict, number: int) -> list[str]:
    """Checks the line deltas of a finding and the fields that they need."""
    name = finding.get("id", "?")
    code, comment = finding.get("code_delta"), finding.get("comment_delta")
    if not is_whole(code) or not is_whole(comment):
        return [f"{name}: code_delta and comment_delta must be whole numbers"]
    problems = []
    needed = []
    if code > 0 or comment > 0:
        needed.append("buys")
    if comment > 0:
        needed.append("constraint")
    if finding.get("category") == "defect":
        needed.append("scenario")
    for key in needed:
        if len(text_of(finding, key)) < MIN_REQUIRED[key]:
            problems.append(
                f"{name}: {key} is missing or shorter than {MIN_REQUIRED[key]} characters"
            )
    if cfg.focus.get(number) == "reduction" and finding.get("category") not in (
        GROWTH_ALLOWED
    ):
        if finding.get("category") not in cfg.reduction_categories:
            problems.append(
                f"{name}: category {finding.get('category')!r} is not a reduction "
                f"category: {', '.join(cfg.reduction_categories)}"
            )
        if code + comment > 0 and len(text_of(finding, "buys")) < MIN_REDUCTION_BUYS:
            problems.append(
                f"{name}: a reduction round finding that adds {code + comment} lines "
                f"needs a strong reason in buys, at least {MIN_REDUCTION_BUYS} "
                f"characters"
            )
    return problems


def deferred_problems(cfg: QualityStep, deferred, number: int) -> list[str]:
    """Checks the deferred findings: a defect with its scenario, a design
    conflict with its section, or a split with its points and names."""
    if not isinstance(deferred, list):
        return ["findings.json deferred is not a list"]
    problems = []
    for entry in deferred:
        if not isinstance(entry, dict):
            problems.append(f"deferred {entry!r} is not an object")
            continue
        name = entry.get("id", "?")
        if not re.fullmatch(rf"r{number}-d\d+", str(entry.get("id", ""))):
            problems.append(f"deferred id {name!r} is not r{number}-d<number>")
        if entry.get("kind") not in cfg.deferred_kinds:
            problems.append(
                f"{name}: kind must be one of {', '.join(cfg.deferred_kinds)}"
            )
        if entry.get("file") not in cfg.files:
            problems.append(
                f"{name}: file {entry.get('file')!r} is not a file in scope"
            )
        for key, least in (("text", 20), ("detail", 10)):
            if len(text_of(entry, key)) < least:
                problems.append(
                    f"{name}: {key} is missing or shorter than {least} characters"
                )
    return problems


def check_findings(
    cfg: QualityStep, run, stage: dict, attempt: dict, out_dir: Path
) -> list[str]:
    """Checks findings.json of an audit stage and keeps its findings."""
    number = round_number(stage)
    data, error = load(record_path(run, stage, out_dir, "findings.json"))
    if data is None:
        return [error]
    findings = data.get("findings")
    if data.get("round") != number:
        return [f"findings.json round is {data.get('round')!r}, not {number}"]
    if not isinstance(findings, list):
        return ["findings.json findings is not a list"]
    problems = []
    # The per-file sections show that the auditor read each file.
    notes = record_path(run, stage, out_dir, "findings.md").read_text(errors="replace")
    problems += [
        f"findings.md has no section for {rel}"
        for rel in cfg.files
        if rel not in notes and rel.removeprefix(f"{cfg.pkg}/") not in notes
    ]
    for finding in findings:
        problems += finding_problems(cfg, finding, number)
    ids = Counter(f.get("id") for f in findings if isinstance(f, dict))
    problems += [f"duplicate finding id {i}" for i, n in ids.items() if n > 1]

    earlier = data.get("earlier_fixes", [])
    owed = applied_before(run, number)
    if not isinstance(earlier, list):
        return problems + ["findings.json earlier_fixes is not a list"]
    seen = {e.get("id"): e for e in earlier if isinstance(e, dict)}
    problems += [f"earlier_fixes has no verdict on {i}" for i in owed if i not in seen]
    regressions = {
        f.get("regression_of")
        for f in findings
        if isinstance(f, dict) and f.get("category") == "regression"
    }
    for name, entry in seen.items():
        if entry.get("verdict") not in VERDICTS:
            problems.append(f"earlier_fixes {name}: verdict must be kept or changed")
        if len(str(entry.get("evidence", "")).strip()) < 20:
            problems.append(f"earlier_fixes {name}: evidence is missing or too short")
        if entry.get("verdict") == "changed" and name not in regressions:
            problems.append(
                f"earlier_fixes {name} changed behavior, but no regression "
                f"finding has regression_of {name}"
            )
    deferred = data.get("deferred", []) if cfg.deltas else []
    if cfg.deltas:
        problems += deferred_problems(cfg, deferred, number)
    if not problems:
        attempt["result"] = {
            "passed": True,
            "findings": findings,
            "earlier_fixes": earlier,
            "by_category": dict(Counter(f["category"] for f in findings)),
        }
        if cfg.deltas:
            attempt["result"]["deferred"] = deferred
            attempt["result"]["expected"] = {
                "code": sum(f["code_delta"] for f in findings),
                "comment": sum(f["comment_delta"] for f in findings),
            }
    return problems


# --- Fix records --------------------------------------------------------------


def check_fixes(
    cfg: QualityStep, run, stage: dict, attempt: dict, out_dir: Path
) -> list[str]:
    """Checks that fixes.json answers each finding of the stage once."""
    number = round_number(stage)
    audit = run.state["stages"][f"r{number}-audit"]
    findings = (audit.get("result") or {}).get("findings", [])
    wanted = [f["id"] for f in answers(cfg, stage["kind"], findings)]
    path = record_path(run, stage, out_dir, "fixes.json")
    record = path.name
    data, error = load(path)
    if data is None:
        return [error]
    fixes = data.get("fixes")
    if not isinstance(fixes, list):
        return [f"{record} fixes is not a list"]
    problems = []
    answered = Counter(f.get("id") for f in fixes if isinstance(f, dict))
    problems += [f"{record} has no answer for {i}" for i in wanted if i not in answered]
    problems += [
        f"{record} answers {i} {n} times" for i, n in answered.items() if n > 1
    ]
    other = (
        "the audit does not have" if not cfg.defect else "this stage does not answer"
    )
    problems += [
        f"{record} answers {i}, which {other}" for i in answered if i not in wanted
    ]
    for entry in fixes:
        if not isinstance(entry, dict):
            problems.append(f"fix {entry!r} is not an object")
            continue
        if entry.get("status") not in STATUSES:
            problems.append(f"{entry.get('id')}: status must be applied or rejected")
        if len(str(entry.get("reason", "")).strip()) < MIN_REASON:
            problems.append(f"{entry.get('id')}: reason is missing or too short")
        if cfg.deltas and entry.get("status") == "applied":
            if len(text_of(entry, "check")) < MIN_REQUIRED["check"]:
                problems.append(f"{entry.get('id')}: check is missing or too short")
            if not is_whole(entry.get("code_delta")) or not is_whole(
                entry.get("comment_delta")
            ):
                problems.append(
                    f"{entry.get('id')}: code_delta and comment_delta must be whole "
                    f"numbers"
                )
    applied = [f for f in fixes if isinstance(f, dict) and f.get("status") == "applied"]
    if applied and not attempt.get("changed"):
        problems.append(
            f"{record} marks {len(applied)} findings applied, but no file changed"
        )
    if not problems:
        attempt["result"] = {
            "passed": True,
            "fixes": fixes,
            "applied": len(applied),
            "rejected": len(fixes) - len(applied),
        }
        if cfg.deltas:
            attempt["result"]["actual"] = {
                "code": sum(f["code_delta"] for f in applied),
                "comment": sum(f["comment_delta"] for f in applied),
            }
    return problems
