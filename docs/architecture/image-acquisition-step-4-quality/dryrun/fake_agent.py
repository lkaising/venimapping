# ------------------------------------------------------------------------------
#  Filename: fake_agent.py
#
#  Purpose:  Stands in for the claude and codex CLIs in the step 4 quality dry
#            run. An audit writes valid findings with line deltas. A defect
#            stage and a fix stage each answer their findings and delete one
#            real comment line for each, then add the bugs and the changes
#            that the scenario names. A static stage removes the tool
#            markers. A repair undoes each recorded bug. Each call plays the
#            next behavior that the scenario lists for its stage.
#
#  Usage:    python3 fake_agent.py <claude|codex> [CLI arguments ignored]
#
#  Copyright (C) 2026 Logan Kaising.  All rights reserved.
# ------------------------------------------------------------------------------

from __future__ import annotations

import json
import os
import re
import sys
import time
from pathlib import Path

sys.dont_write_bytecode = True

PKG = "src/venimapping_camera"
HEADER = f"{PKG}/include/venimapping_camera/vimbax_frame_source.hpp"
SOURCE = f"{PKG}/src/vimbax_frame_source.cpp"
TEST = f"{PKG}/test/vimbax_frame_source_test.cpp"
CMAKE = f"{PKG}/CMakeLists.txt"
OUT = "docs/architecture/image-acquisition-step-4-quality/output"
# The unused PRIVATE include directory that the dry run adds to the run base.
UNUSED_INCLUDE = '  target_include_directories(test_acquisition_error PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}/src")\n'

# Each bug as (file, old text, new text). A repair undoes it.
BUGS = {
    "signature": (
        HEADER,
        "      const std::string& camera_namespace);",
        "      std::string_view camera_namespace);",
    ),
    "match_limit": (
        TEST,
        "constexpr std::chrono::milliseconds kMatchLimit{2000};",
        "constexpr std::chrono::milliseconds kMatchLimit{3000};",
    ),
    "assertion": (
        TEST,
        "  EXPECT_TRUE(frame->is_bigendian());\n",
        "  static_cast<void>(frame->is_bigendian());\n",
    ),
    "rename": (TEST, "TEST_F(Adapter, TopicName)", "TEST_F(Adapter, TopicNames)"),
    "disable": (
        TEST,
        "TEST_F(Adapter, TopicName)",
        "TEST_F(Adapter, DISABLED_TopicName)",
    ),
    "public_link": (
        CMAKE,
        "  PRIVATE\n    ${sensor_msgs_TARGETS})",
        "  PUBLIC\n    ${sensor_msgs_TARGETS})",
    ),
    "drop_warning": (
        CMAKE,
        "add_compile_options(-Wall -Wextra -Wpedantic)",
        "add_compile_options(-Wall -Wextra)",
    ),
    "comments": (
        SOURCE,
        "namespace {\n",
        "namespace {\n\n// Dry run: a new comment line.\n// Dry run: a second new comment line.\n",
    ),
    "complex": (
        SOURCE,
        "constexpr std::string_view kImageLeaf",
        "constexpr int kDryrunComplexity = 5;\nconstexpr std::string_view kImageLeaf",
    ),
    "build_error": (
        SOURCE,
        "}  // namespace venimapping::camera\n",
        "}  // namespace venimapping::camera\nBUILD_ERROR\n",
    ),
    "flaky": (
        TEST,
        "    // Distinct bytes, so a reordered or shifted payload fails the comparison.",
        # The baseline makes runs 1 to 5 of the target, so run 8 is run 3 of
        # the first round check.
        "    // DRYRUN-FLAKY: Adapter.QosMatches@8",
    ),
    "tidy": (
        SOURCE,
        "// The gateway uses the same name rule for its services.",
        "// DRYRUN-TIDY: readability-identifier-naming",
    ),
    "include": (
        TEST,
        "// Admission needs a stamp above the epoch boundary.",
        "#include <vector>  // DRYRUN-INCLUDE",
    ),
}
# Changes that keep each check, as (file, old text, new text). A repair
# keeps them.
CHANGES = {
    "reorder": [
        (
            CMAKE,
            "find_package(vimbax_camera_msgs REQUIRED)\nfind_package(sensor_msgs REQUIRED)\n",
            "find_package(sensor_msgs REQUIRED)\nfind_package(vimbax_camera_msgs REQUIRED)\n",
        ),
        (CMAKE, "# Temporary integration probe; nothing depends on it.\n", ""),
    ],
    "drop_include": [(CMAKE, UNUSED_INCLUDE, "")],
}


# --- Prompt parsing -----------------------------------------------------------


def state_dir() -> Path:
    return Path(os.environ["HARNESS_FAKE_STATE"])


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


def delete_comment(root: Path, rel: str, from_end: bool) -> None:
    """Deletes one comment-only line below the file banner, from the top or
    from the end. A line with a dry run marker stays."""
    path = root / rel
    lines = path.read_text().splitlines(keepends=True)
    banner = 0
    while banner < len(lines) and lines[banner].lstrip().startswith("//"):
        banner += 1
    candidates = [
        n
        for n in range(banner, len(lines))
        if lines[n].lstrip().startswith("//") and "DRYRUN" not in lines[n]
    ]
    if not candidates:
        raise SystemExit(f"fake agent: no comment line left in {rel}")
    del lines[candidates[-1] if from_end else candidates[0]]
    path.write_text("".join(lines))


# --- Bugs ---------------------------------------------------------------------


def recorded() -> list[dict]:
    path = state_dir() / "bugs.json"
    return json.loads(path.read_text()) if path.exists() else []


def add_bugs(root: Path, names: list[str], tag: str = "") -> None:
    """Adds each bug and records it. A tag makes a build error differ from
    the one that a repair just undid, so the repair changes the file."""
    found = recorded()
    for name in names:
        rel, old, new = BUGS[name]
        if name == "build_error" and tag:
            new = new.replace("BUILD_ERROR", f"BUILD_ERROR {tag}")
        edit(root, rel, old, new)
        found.append({"name": name, "rel": rel, "old": old, "new": new})
    (state_dir() / "bugs.json").write_text(json.dumps(found, indent=1))


def make_changes(root: Path, names: list[str]) -> None:
    for name in names:
        for rel, old, new in CHANGES[name]:
            edit(root, rel, old, new)


def undo_bugs(root: Path, files: list[str]) -> list[str]:
    """Undoes each recorded bug in the files that the repair may change, the
    newest first. Returns the names of the undone bugs."""
    left, undone = [], []
    for bug in reversed(recorded()):
        path = root / bug["rel"]
        if bug["rel"] in files and path.is_file():
            path.write_text(path.read_text().replace(bug["new"], bug["old"], 1))
            undone.append(bug["name"])
        else:
            left.append(bug)
    (state_dir() / "bugs.json").write_text(json.dumps(list(reversed(left)), indent=1))
    return undone


# --- Behaviors of each kind ---------------------------------------------------


def finding(number: int, index: int, category: str, rel: str) -> dict:
    entry = {
        "id": f"r{number}-{index}",
        "file": rel,
        "line": 23,
        "function": "(namespace scope)",
        "category": category,
        "problem": "The comment above the line restates what the code shows.",
        "change": "Delete the comment line and keep the code below it as it is.",
        "why_safe": "A comment has no effect on the code, so no behavior or interface changes.",
        "code_delta": 0,
        "comment_delta": -1,
    }
    if category == "defect":
        entry["scenario"] = (
            "A dry run scenario: the defect fails when the test helper runs twice."
        )
    return entry


def earlier_verdicts(worktree: Path, number: int) -> list[dict]:
    verdicts = []
    for n in range(1, number):
        for name in ("defect-fixes.json", "fixes.json"):
            path = worktree / OUT / f"r{n}" / name
            if path.is_file():
                for entry in json.loads(path.read_text())["fixes"]:
                    if entry["status"] == "applied":
                        verdicts.append(
                            {
                                "id": entry["id"],
                                "verdict": "kept",
                                "evidence": "The dry run fix deleted one comment line.",
                            }
                        )
    return verdicts


def audit(
    root: Path, worktree: Path, number: int, files: list[str], plan: dict, behavior: str
) -> None:
    findings = [
        finding(number, i, "comments", TEST)
        for i in range(1, plan.get("findings", 2) + 1)
    ]
    for j in range(plan.get("defects", 0)):
        findings.append(finding(number, len(findings) + 1, "defect", SOURCE))
    if behavior == "shallow":
        findings[0]["change"] = "Improve it."
    deferred = []
    if plan.get("deferred"):
        deferred.append(
            {
                "id": f"r{number}-d1",
                "kind": "design",
                "file": CMAKE,
                "line": 140,
                "text": "The design cites CMakeLists.txt:65-74 for the shared install call.",
                "detail": "Section 12, CMake layout",
            }
        )
    folder = f"{OUT}/r{number}"
    data = {
        "round": number,
        "focus": "full" if number == 1 else "reduction",
        "findings": findings,
        "earlier_fixes": earlier_verdicts(worktree, number),
        "deferred": deferred,
    }
    write(root, f"{folder}/findings.json", json.dumps(data, indent=1))
    sections = "".join(f"## `{rel}`\n\n- no finding\n\n" for rel in files)
    write(root, f"{folder}/findings.md", f"# Round {number} findings\n\n{sections}")


def apply(root: Path, worktree: Path, number: int, plan: dict, defect: bool) -> None:
    folder = f"{OUT}/r{number}"
    findings = json.loads((worktree / folder / "findings.json").read_text())["findings"]
    mine = [f for f in findings if (f["category"] == "defect") == defect]
    for _ in mine:
        delete_comment(root, SOURCE if defect else TEST, from_end=defect)
    name = "defect-fixes" if defect else "fixes"
    write(
        root,
        f"{folder}/{name}.json",
        json.dumps(
            {
                "round": number,
                "fixes": [
                    {
                        "id": f["id"],
                        "status": "applied",
                        "reason": "Deleted the comment line that the finding names.",
                        "check": "Read the line below the comment and each caller.",
                        "code_delta": 0,
                        "comment_delta": -1,
                    }
                    for f in mine
                ],
            },
            indent=1,
        ),
    )
    write(
        root,
        f"{folder}/{name}.md",
        "# Fixes\n\n" + "".join(f"- {f['id']}: applied\n" for f in mine),
    )
    make_changes(root, plan.get("changes", []))
    add_bugs(root, plan.get("bugs", []))


def static(root: Path, files: list[str], behavior: str) -> None:
    markers = (
        ("DRYRUN-INCLUDE",)
        if behavior == "leave-tidy"
        else ("DRYRUN-TIDY", "DRYRUN-INCLUDE")
    )
    for rel in files:
        path = root / rel
        if path.is_file():
            kept = [
                line
                for line in path.read_text().splitlines(keepends=True)
                if not any(m in line for m in markers)
            ]
            path.write_text("".join(kept))
    # The static stage removed the marker lines, so their bugs are gone.
    left = [b for b in recorded() if not any(m in b["new"] for m in markers)]
    (state_dir() / "bugs.json").write_text(json.dumps(left, indent=1))


def write_outputs(prompt: str, stage: str, plan: dict, behavior: str) -> None:
    root = Path(field(prompt, "Output root"))
    kind = field(prompt, "Kind")
    worktree = Path(field(prompt, "Worktree (read only)"))
    files = section(prompt, "Files that you may change, relative to the output root:")
    required = section(prompt, "Required outputs, relative to the output root:")
    number = int(kind.split("-")[0][1:])
    if kind.endswith("-audit"):
        audit(root, worktree, number, [HEADER, SOURCE, TEST, CMAKE], plan, behavior)
    elif kind.endswith("-defect"):
        apply(root, worktree, number, plan, defect=True)
    elif kind.endswith("-fix"):
        apply(root, worktree, number, plan, defect=False)
        if behavior == "package-xml":
            write(root, f"{PKG}/package.xml", "<!-- out of scope -->\n")
    elif kind.endswith("-static"):
        static(root, files, behavior)
    elif kind.endswith("-repair") and behavior != "nochange":
        undo_bugs(root, files)
        # A repair that the scenario gives bugs fails to fix the check.
        add_bugs(root, plan.get("bugs", []), stage)
    for rel in required:
        if not (root / rel).exists():
            write(root, rel, f"# Notes of {stage}\n\nBehavior: {behavior}\n")


# --- Entry point --------------------------------------------------------------


def next_behavior(plan: dict, stage: str) -> str:
    counter = state_dir() / f"{stage}.count"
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
    plan = scenario.get("stages", {}).get(stage, {})
    behavior = next_behavior(plan, stage)
    with open(state_dir() / "agents.log", "a") as log:
        log.write(
            f"{time.time():.3f} {tool} {stage} {behavior} "
            f"{os.environ.get('CLAUDE_CONFIG_DIR', '-')} "
            f"{os.environ.get('STEP4_QUALITY_STAGE', '-')}\n"
        )
    (state_dir() / f"{stage}.prompt.md").write_text(prompt)
    if behavior.startswith("sleep:"):
        (state_dir() / f"{stage}.sleeping").write_text(str(os.getpid()))
        time.sleep(float(behavior.split(":")[1]))
        behavior = "ok"
    if behavior in ("ok", "shallow", "leave-tidy", "nochange", "package-xml"):
        write_outputs(prompt, stage, plan, behavior)
        return report(tool, True, "")
    return report(tool, False, failure_text(behavior))


if __name__ == "__main__":
    sys.exit(main())
