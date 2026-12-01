# ------------------------------------------------------------------------------
#  Filename: fake_agent.py
#
#  Purpose:  Stands in for the claude and codex CLIs in the step 2-3 quality
#            dry run. An audit writes valid findings. A fix answers each
#            finding and adds a comment to image_frame.cpp, then adds the
#            bugs that the scenario names. A static stage removes the tool
#            markers. A repair restores each file with a dry run marker
#            from the run base. Each call plays the next behavior that the
#            scenario lists for its stage.
#
#  Usage:    python3 fake_agent.py <claude|codex> [CLI arguments ignored]
#
#  Copyright (C) 2026 Logan Kaising.  All rights reserved.
# ------------------------------------------------------------------------------

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

sys.dont_write_bytecode = True

PKG = "src/venimapping_camera"
INC = f"{PKG}/include/venimapping_camera"
OUT = "docs/architecture/image-acquisition-step-2-3-quality/output"
FRAME_CPP = f"{PKG}/src/image_frame.cpp"
FANOUT_CPP = f"{PKG}/src/frame_support/frame_fanout.cpp"
FANOUT_TEST = f"{PKG}/test/frame_fanout_test.cpp"
IMAGE_FRAME_HPP = f"{INC}/image_frame.hpp"
ERROR_HPP = f"{INC}/types/error.hpp"
GATEWAY_CPP = f"{PKG}/src/vimbax_camera_gateway.cpp"
BUG = "// DRYRUN-BUG\n"


# --- Prompt parsing -----------------------------------------------------------


def section(prompt: str, heading: str) -> list[str]:
    lines = prompt.splitlines()
    start = lines.index(heading) + 2
    items = []
    for line in lines[start:]:
        if not line.startswith("- "):
            break
        items.append(line[2:])
    return [] if items == ["none"] else items


def field(prompt: str, name: str) -> str:
    match = re.search(rf"^- {re.escape(name)}: (.+)$", prompt, re.MULTILINE)
    return match.group(1).strip()


def write(root: Path, rel: str, text: str) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def edit(root: Path, rel: str, old: str, new: str) -> None:
    path = root / rel
    text = path.read_text()
    if old not in text:
        raise SystemExit(f"fake agent: {old!r} is not in {rel}")
    path.write_text(text.replace(old, new, 1))


# --- Behaviors of each kind ---------------------------------------------------


def audit(
    root: Path, worktree: Path, number: int, files: list[str], plan: dict, behavior: str
) -> None:
    count = plan.get("findings", 2)
    findings = [
        {
            "id": f"r{number}-{i}",
            "file": FRAME_CPP,
            "line": 20 + i,
            "function": "ImageFrame::create",
            "category": "comments",
            "problem": "The comment above the check restates what the code does.",
            "change": "Delete the comment line and keep the code below it as it is.",
            "why_safe": "A comment has no effect on the code, so no behavior or endpoint changes.",
        }
        for i in range(1, count + 1)
    ]
    if behavior == "shallow":
        findings[0]["change"] = "Improve it."
    earlier = []
    for n in range(1, number):
        path = worktree / OUT / f"r{n}" / "fixes.json"
        if path.is_file():
            for entry in json.loads(path.read_text())["fixes"]:
                if entry["status"] == "applied":
                    earlier.append(
                        {
                            "id": entry["id"],
                            "verdict": "kept",
                            "evidence": "The dry run fix added one comment line.",
                        }
                    )
    folder = f"{OUT}/r{number}"
    write(
        root,
        f"{folder}/findings.json",
        json.dumps(
            {"round": number, "findings": findings, "earlier_fixes": earlier}, indent=1
        ),
    )
    sections = "".join(f"## `{rel}`\n\n- no finding\n\n" for rel in files)
    write(root, f"{folder}/findings.md", f"# Round {number} findings\n\n{sections}")


def add_bugs(root: Path, bugs: list[str], tag: str = "") -> None:
    for bug in bugs:
        if bug == "frozen":
            edit(
                root,
                ERROR_HPP,
                "returned by the camera layers.",
                "returned by the camera layers. DRYRUN-BUG",
            )
        elif bug == "interface":
            edit(
                root,
                IMAGE_FRAME_HPP,
                "std::uint32_t width() const",
                "std::uint64_t width() const",
            )
            edit(root, IMAGE_FRAME_HPP, "#pragma once\n", "#pragma once\n" + BUG)
        elif bug in ("rename", "disable"):
            name = "DropsOldest" if bug == "rename" else "DISABLED_DropOldest"
            edit(root, FANOUT_TEST, "TEST(Fanout, DropOldest)", f"TEST(Fanout, {name})")
            edit(root, FANOUT_TEST, "#include <thread>\n", "#include <thread>\n" + BUG)
        elif bug == "build_error":
            (root / FANOUT_CPP).write_text(
                (root / FANOUT_CPP).read_text() + f"BUILD_ERROR {tag}\n"
            )
        elif bug == "tidy":
            (root / FANOUT_CPP).write_text(
                (root / FANOUT_CPP).read_text()
                + "// DRYRUN-TIDY: readability-identifier-naming\n"
            )
        elif bug == "include":
            edit(
                root,
                FRAME_CPP,
                "#include <format>\n",
                "#include <format>\n#include <vector>  // DRYRUN-INCLUDE\n",
            )
        elif bug == "race":
            (root / FANOUT_TEST).write_text(
                (root / FANOUT_TEST).read_text()
                + "// DRYRUN-RACE: Fanout.CloseWakesTake\n"
            )


def fix(root: Path, worktree: Path, number: int, plan: dict, behavior: str) -> None:
    folder = f"{OUT}/r{number}"
    findings = json.loads((worktree / folder / "findings.json").read_text())["findings"]
    path = root / FRAME_CPP
    path.write_text(
        path.read_text()
        + "".join(f"// Dry run: {f['id']} applied.\n" for f in findings)
    )
    write(
        root,
        f"{folder}/fixes.json",
        json.dumps(
            {
                "round": number,
                "fixes": [
                    {
                        "id": f["id"],
                        "status": "applied",
                        "reason": "Added the dry run comment line.",
                    }
                    for f in findings
                ],
            },
            indent=1,
        ),
    )
    write(
        root,
        f"{folder}/fixes.md",
        "# Fixes\n\n" + "".join(f"- {f['id']}: applied\n" for f in findings),
    )
    add_bugs(root, plan.get("bugs", []))
    if behavior == "gateway":
        write(root, GATEWAY_CPP, "// out of scope\n")


def drop_lines(root: Path, files: list[str], markers: tuple[str, ...]) -> None:
    for rel in files:
        path = root / rel
        if path.is_file():
            kept = [
                line
                for line in path.read_text().splitlines(keepends=True)
                if not any(m in line for m in markers)
            ]
            path.write_text("".join(kept))


def static(root: Path, files: list[str], behavior: str) -> None:
    markers = (
        ("DRYRUN-INCLUDE",)
        if behavior == "leave-tidy"
        else ("DRYRUN-TIDY", "DRYRUN-INCLUDE")
    )
    drop_lines(root, files, markers)


def repair(root: Path, worktree: Path, base: str, files: list[str]) -> None:
    """Restores each file with a dry run marker or a build error."""
    for rel in files:
        path = root / rel
        if path.is_file() and (
            "DRYRUN" in path.read_text() or "BUILD_ERROR" in path.read_text()
        ):
            text = subprocess.run(
                ["git", "-C", str(worktree), "show", f"{base}:{rel}"],
                capture_output=True,
                text=True,
                check=True,
            ).stdout
            path.write_text(text)


def write_outputs(prompt: str, stage: str, plan: dict, behavior: str) -> None:
    root = Path(field(prompt, "Output root"))
    kind = field(prompt, "Kind")
    worktree = Path(field(prompt, "Worktree (read only)"))
    base = field(prompt, "Run base commit")
    files = section(prompt, "Files that you may change, relative to the output root:")
    required = section(prompt, "Required outputs, relative to the output root:")
    number = int(kind.split("-")[0][1:])
    if kind.endswith("-audit"):
        scope = section(
            prompt, "Files that you may change, relative to the output root:"
        )
        audit(root, worktree, number, scope or step_files(prompt), plan, behavior)
    elif kind.endswith("-fix"):
        fix(root, worktree, number, plan, behavior)
    elif kind.endswith("-static"):
        static(root, files, behavior)
    elif kind.endswith("-repair") and behavior != "nochange":
        repair(root, worktree, base, files)
        # A repair that the scenario gives bugs fails to fix the check.
        add_bugs(root, plan.get("bugs", []), stage)
    for rel in required:
        if not (root / rel).exists():
            write(root, rel, f"# Notes of {stage}\n\nBehavior: {behavior}\n")


def step_files(prompt: str) -> list[str]:
    """Returns the files in scope that the common prompt lists."""
    names = re.findall(
        r"^\s+\d+\. `((?:include|src|test)/[^`]+)`$", prompt, re.MULTILINE
    )
    return [f"{PKG}/{n}" for n in names] + [ERROR_HPP, f"{PKG}/CMakeLists.txt"]


# --- Entry point --------------------------------------------------------------


def next_behavior(state_dir: Path, plan: dict, stage: str) -> str:
    counter = state_dir / f"{stage}.count"
    count = int(counter.read_text()) if counter.exists() else 0
    counter.write_text(str(count + 1))
    attempts = plan.get("attempts", ["ok"])
    return attempts[count] if count < len(attempts) else "ok"


def failure_text(behavior: str) -> str:
    kind, _, arg = behavior.partition(":")
    if kind == "quota-epoch":
        return f"Claude AI usage limit reached|{int(time.time()) + int(arg)}"
    return "API Error: 400 invalid_request_error: dry run unrecognized failure"


def report(tool: str, ok: bool, text: str) -> int:
    if tool == "claude":
        print(
            json.dumps(
                {
                    "type": "result",
                    "subtype": "success",
                    "is_error": not ok,
                    "result": "done" if ok else text,
                }
            )
        )
        return 0 if ok else 1
    print(json.dumps({"type": "thread.started", "thread_id": "dryrun"}))
    print(json.dumps({"type": "turn.started"}))
    if ok:
        print(json.dumps({"type": "turn.completed", "usage": {}}))
        return 0
    print(json.dumps({"type": "error", "message": text}))
    print(json.dumps({"type": "turn.failed", "error": {"message": text}}))
    return 1


def main() -> int:
    tool = sys.argv[1]
    prompt = sys.stdin.read()
    stage = re.search(r"^# Task (\S+)$", prompt, re.MULTILINE).group(1)
    scenario = json.loads(Path(os.environ["HARNESS_FAKE_SCENARIO"]).read_text())
    state_dir = Path(os.environ["HARNESS_FAKE_STATE"])
    plan = scenario.get("stages", {}).get(stage, {})
    behavior = next_behavior(state_dir, plan, stage)
    with open(state_dir / "agents.log", "a") as log:
        log.write(
            f"{time.time():.3f} {tool} {stage} {behavior} "
            f"{os.environ.get('CLAUDE_CONFIG_DIR', '-')} "
            f"{os.environ.get('STEP2_3_QUALITY_STAGE', '-')}\n"
        )
    (state_dir / f"{stage}.prompt.md").write_text(prompt)
    if behavior.startswith("sleep:"):
        (state_dir / f"{stage}.sleeping").write_text(str(os.getpid()))
        time.sleep(float(behavior.split(":")[1]))
        behavior = "ok"
    if behavior in ("ok", "gateway", "shallow", "leave-tidy", "nochange"):
        write_outputs(prompt, stage, plan, behavior)
        return report(tool, True, "")
    return report(tool, False, failure_text(behavior))


if __name__ == "__main__":
    sys.exit(main())
