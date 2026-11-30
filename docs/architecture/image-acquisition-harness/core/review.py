# ------------------------------------------------------------------------------
#  Filename: review.py
#
#  Purpose:  Checks the outputs of the review and fix stages: the schema of
#            review.json, and that fixes.md answers each review finding.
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


def check_review(path: Path, attempt: dict) -> list[str]:
    """Checks review.json and keeps its findings as the attempt result."""
    try:
        data = json.loads(path.read_text())
        findings = data["findings"]
    except (json.JSONDecodeError, KeyError, TypeError) as error:
        return [f"review.json is not valid: {error}"]
    problems = []
    if not isinstance(findings, list):
        return ["review.json findings is not a list"]
    ids = set()
    for finding in findings:
        if not isinstance(finding, dict) or not finding.get("id") or \
                str(finding.get("severity", "")).lower() not in SEVERITIES:
            problems.append(f"bad finding {finding}")
        elif finding["id"] in ids:
            problems.append(f"duplicate finding id {finding['id']}")
        else:
            ids.add(finding["id"])
    attempt["result"] = {"passed": True, "findings": findings}
    return problems


def findings(state: dict) -> list[dict]:
    review = state["stages"].get("review") or {}
    return ((review.get("result") or {}).get("findings")) or []


def check_fixes(path: Path, state: dict) -> list[str]:
    text = path.read_text()
    ids = [f["id"] for f in findings(state)]
    return [f"fixes.md has no entry for {i}" for i in ids
            if not re.search(rf"\b{re.escape(i)}\b", text)]
