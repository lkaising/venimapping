# ------------------------------------------------------------------------------
#  Filename: review.py
#
#  Purpose:  Checks the outputs of the review and fix stages: the schema of
#            review.json, and that fixes.md answers each review finding. A
#            step can have more than one review kind. Each one writes its own
#            file, and its finding ids carry its own prefix.
#
#  Usage:    from core import review
#
#  Copyright (C) 2026 Logan Kaising.  All rights reserved.
# ------------------------------------------------------------------------------

from __future__ import annotations

import json
import re
from pathlib import Path

SEVERITIES = ("blocking", "major", "minor")


def is_review(kind: str, kinds: dict | None) -> bool:
    """Tells if a stage kind is a review kind.

    The kind named review is one, as before. Another kind is one when it
    sets the review key.
    """
    return kind == "review" or bool(((kinds or {}).get(kind) or {}).get("review"))


def check_review(path: Path, attempt: dict, prefix: str | None = None) -> list[str]:
    """Checks the review file and keeps its findings as the attempt result.

    With a prefix, each finding id must be the prefix and a number, so that
    the ids of two reviews cannot meet.
    """
    try:
        data = json.loads(path.read_text())
        findings = data["findings"]
    except (json.JSONDecodeError, KeyError, TypeError) as error:
        return [f"{path.name} is not valid: {error}"]
    problems = []
    if not isinstance(findings, list):
        return [f"{path.name} findings is not a list"]
    ids = set()
    for finding in findings:
        if not isinstance(finding, dict) or not finding.get("id") or \
                str(finding.get("severity", "")).lower() not in SEVERITIES:
            problems.append(f"bad finding {finding}")
        elif finding["id"] in ids:
            problems.append(f"duplicate finding id {finding['id']}")
        elif prefix is not None and not re.fullmatch(
                rf"{re.escape(prefix)}\d+", str(finding["id"])):
            problems.append(f"finding id {finding['id']} is not {prefix} "
                            f"and a number")
        else:
            ids.add(finding["id"])
    attempt["result"] = {"passed": True, "findings": findings}
    return problems


def review_group(kind: str, kinds: dict | None) -> str | None:
    """Returns the review group of a review kind, or None when ungrouped."""
    return ((kinds or {}).get(kind) or {}).get("review_group")


def findings(
    state: dict, kinds: dict | None = None, group: str | None = None
) -> list[dict]:
    """Returns the findings of each done review stage, in stage order.

    Without kinds, only the stage named review counts, as before. With group,
    only review stages in that review_group count.
    """
    if kinds is None:
        review = state["stages"].get("review") or {}
        return ((review.get("result") or {}).get("findings")) or []
    found = []
    for stage_id in state["order"]:
        stage = state["stages"][stage_id]
        if not is_review(stage["kind"], kinds):
            continue
        if group is not None and review_group(stage["kind"], kinds) != group:
            continue
        found += ((stage.get("result") or {}).get("findings")) or []
    return found


def check_fixes(
    path: Path, state: dict, kinds: dict | None = None, group: str | None = None
) -> list[str]:
    """Needs an entry in fixes.md for each finding.

    Without kinds, the id may stand anywhere, as before. With kinds, the
    answers of several reviews name each other's ids, so the id must start
    a line of its own entry, after list, heading, or table marks.
    """
    text = path.read_text()
    ids = [f["id"] for f in findings(state, kinds, group=group)]
    if kinds is None:
        return [f"fixes.md has no entry for {i}" for i in ids
                if not re.search(rf"\b{re.escape(i)}\b", text)]
    return [f"fixes.md has no entry for {i}" for i in ids
            if not re.search(rf"^[\s\-*#|>`_\d.]*{re.escape(i)}\b", text,
                             re.MULTILINE)]
