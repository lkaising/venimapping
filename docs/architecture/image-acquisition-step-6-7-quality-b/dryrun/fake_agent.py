# ------------------------------------------------------------------------------
#  Filename: fake_agent.py
#
#  Purpose:  Stands in for the claude, codex, and gemini CLIs in the step 6-7
#            quality Pass B dry run. Handles gemini JSON output and the
#            "gemini usage" subcommand for quota tests. Audits write valid
#            findings with line deltas; defect and fix stages answer their
#            findings, delete comment lines, and inject scenario bugs; static
#            stages remove tool markers; repairs undo recorded bugs.
#
#  Usage:    python3 fake_agent.py <claude|codex|gemini> [CLI arguments]
#
#  Copyright (C) 2026 Logan Kaising.  All rights reserved.
# ------------------------------------------------------------------------------

from __future__ import annotations

import datetime
import json
import os
import re
import sys
import time
from pathlib import Path

sys.dont_write_bytecode = True

PKG = "src/venimapping_camera"
TEST_DIR = f"{PKG}/test"
FAKES_DIR = f"{TEST_DIR}/fakes"
SUPPORT_HPP = f"{TEST_DIR}/controller_test_support.hpp"
SUPPORT_CPP = f"{TEST_DIR}/controller_test_support.cpp"
START_TEST = f"{TEST_DIR}/controller_start_sequence_test.cpp"
LEASES_TEST = f"{TEST_DIR}/controller_leases_deadlines_test.cpp"
RECOVERY_TEST = f"{TEST_DIR}/controller_recovery_test.cpp"
LIFECYCLE_TEST = f"{TEST_DIR}/controller_lifecycle_test.cpp"
STRESS_TEST = f"{TEST_DIR}/acquisition_controller_stress_test.cpp"
OUT = "docs/architecture/image-acquisition-step-6-7-quality-b/output"

FILES = [
    SUPPORT_HPP,
    SUPPORT_CPP,
    LEASES_TEST,
    RECOVERY_TEST,
    LIFECYCLE_TEST,
    STRESS_TEST,
]

# Each bug as (file, old text, new text). A repair undoes it.
BUGS = {
    "hoisted_const": (
        LEASES_TEST,
        "constexpr std::chrono::milliseconds kExpiredMatchLastPoll{350};",
        "constexpr std::chrono::milliseconds kExpiredMatchLastPoll{310};",
    ),
    "assertion": (
        LEASES_TEST,
        "  EXPECT_EQ(rig_.status().leases, 1U);\n",
        "  static_cast<void>(rig_.status().leases);\n",
    ),
    "rename": (
        LEASES_TEST,
        "TEST_F(Controller, Busy)",
        "TEST_F(Controller, Busys)",
    ),
    "disable": (
        LEASES_TEST,
        "TEST_F(Controller, Busy)",
        "TEST_F(Controller, DISABLED_Busy)",
    ),
    "comments": (
        RECOVERY_TEST,
        "namespace {\n",
        "namespace {\n\n"
        "// Dry run: a new comment line.\n"
        "// Dry run: a second new comment line.\n"
        "// Dry run: a third new comment line.\n"
        "// Dry run: a fourth new comment line.\n",
    ),
    "complex": (
        RECOVERY_TEST,
        "using namespace std::chrono_literals;",
        "constexpr int kDryrunComplexity = 5;\nusing namespace std::chrono_literals;",
    ),
    "build_error": (
        SUPPORT_CPP,
        "}  // namespace venimapping::camera::test_support\n",
        "}  // namespace venimapping::camera::test_support\nBUILD_ERROR\n",
    ),
    "flaky": (
        STRESS_TEST,
        "constexpr int kTakeCloseRuns = 200;",
        "// DRYRUN-FLAKY: ControllerStress.TakeCloseConcurrent@8\nconstexpr int kTakeCloseRuns = 200;",
    ),
    "slow_main": (
        LEASES_TEST,
        "using namespace std::chrono_literals;",
        "// DRYRUN-SLOW: test=31.5\nusing namespace std::chrono_literals;",
    ),
    "slow_repeat": (
        LEASES_TEST,
        "using namespace std::chrono_literals;",
        "// DRYRUN-SLOW: repeat@18=30.0\nusing namespace std::chrono_literals;",
    ),
    "tsan": (
        STRESS_TEST,
        "constexpr int kTakeCloseRuns = 200;",
        "// DRYRUN-TSAN: ControllerStress.TakeCloseConcurrent\nconstexpr int kTakeCloseRuns = 200;",
    ),
    "asan": (
        STRESS_TEST,
        "constexpr int kTakeCloseRuns = 200;",
        "// DRYRUN-ASAN: ControllerStress.RecoveryLingerShutdownRace\nconstexpr int kTakeCloseRuns = 200;",
    ),
    "tidy": (
        RECOVERY_TEST,
        "  // Hold reconciliation until the caller has had time to return incorrectly.",
        "  // DRYRUN-TIDY: readability-identifier-naming",
    ),
    "include": (
        SUPPORT_CPP,
        "#include <algorithm>",
        "#include <algorithm>\n#include <vector>  // DRYRUN-INCLUDE",
    ),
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
    path = root / rel
    lines = path.read_text().splitlines(keepends=True)
    banner = 0
    while banner < len(lines) and lines[banner].lstrip().startswith("//"):
        banner += 1
    candidates = [
        n
        for n in range(banner, len(lines))
        if lines[n].lstrip().startswith("//")
        and "DRYRUN" not in lines[n]
        and not lines[n].lstrip().startswith("// ---")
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
    found = recorded()
    for name in names:
        rel, old, new = BUGS[name]
        if name == "build_error" and tag:
            new = new.replace("BUILD_ERROR", f"BUILD_ERROR {tag}")
        edit(root, rel, old, new)
        found.append({"name": name, "rel": rel, "old": old, "new": new})
    (state_dir() / "bugs.json").write_text(json.dumps(found, indent=1))


def undo_bugs(root: Path, files: list[str]) -> list[str]:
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
        "line": 22,
        "function": "(namespace scope)",
        "category": category,
        "problem": "The comment above the line restates what the code shows.",
        "change": "Delete the comment line and keep the code below it as it is.",
        "why_safe": "A comment has no effect on the code, so test strength stays the same.",
        "code_delta": 0,
        "comment_delta": -1,
    }
    if category == "defect":
        entry["scenario"] = (
            "A dry run scenario: the test helper leaks a stale marker across two calls."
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
    root: Path,
    worktree: Path,
    number: int,
    plan: dict,
    behavior: str,
    prompt: str = "",
) -> None:
    folder = f"{OUT}/r{number}"
    if behavior == "fix-retry":
        json_path = root / folder / "findings.json"
        md_path = root / folder / "findings.md"
        if not json_path.is_file() or not md_path.is_file():
            raise SystemExit("fake agent: retry output root was not seeded")
        if "## Output check retry" not in prompt or "shorter than 30 characters" not in prompt:
            raise SystemExit("fake agent: retry prompt missing output check feedback")
        data = json.loads(json_path.read_text())
        data["findings"][0]["change"] = (
            "Delete the redundant comment line above the test case and keep assertions intact."
        )
        json_path.write_text(json.dumps(data, indent=1))
        return
    findings = [
        finding(number, i, "comments", STRESS_TEST)
        for i in range(1, plan.get("findings", 2) + 1)
    ]
    for _ in range(plan.get("defects", 0)):
        findings.append(finding(number, len(findings) + 1, "defect", RECOVERY_TEST))
    if behavior == "shallow":
        findings[0]["change"] = "Improve it."
    deferred = []
    if plan.get("deferred"):
        deferred.append(
            {
                "id": f"r{number}-d1",
                "kind": "design",
                "file": RECOVERY_TEST,
                "line": 60,
                "text": "The recovery note repeats a section 11 line.",
                "detail": "Section 11, Tier 1: AcquisitionController",
            }
        )
    data = {
        "round": number,
        "focus": "full" if number == 1 else "reduction",
        "findings": findings,
        "earlier_fixes": earlier_verdicts(worktree, number),
        "deferred": deferred,
    }
    write(root, f"{folder}/findings.json", json.dumps(data, indent=1))
    sections = "".join(f"## `{rel}`\n\n- no finding\n\n" for rel in FILES)
    write(root, f"{folder}/findings.md", f"# Round {number} findings\n\n{sections}")


def apply(root: Path, worktree: Path, number: int, plan: dict, defect: bool) -> None:
    folder = f"{OUT}/r{number}"
    findings = json.loads((worktree / folder / "findings.json").read_text())["findings"]
    mine = [f for f in findings if (f["category"] == "defect") == defect]
    for _ in mine:
        delete_comment(root, RECOVERY_TEST if defect else STRESS_TEST, from_end=defect)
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
        audit(root, worktree, number, plan, behavior, prompt)
    elif kind.endswith("-defect"):
        apply(root, worktree, number, plan, defect=True)
    elif kind.endswith("-fix"):
        apply(root, worktree, number, plan, defect=False)
        if behavior == "fake-gateway":
            write(root, f"{FAKES_DIR}/fake_camera_gateway.cpp", "// out of scope\n")
        elif behavior == "start-test":
            write(root, START_TEST, "// out of scope\n")
        elif behavior == "prod-file":
            write(root, f"{PKG}/src/acquisition_controller.cpp", "// out of scope\n")
    elif kind.endswith("-static"):
        static(root, files, behavior)
    elif kind.endswith("-repair") and behavior != "nochange":
        undo_bugs(root, files)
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
    if kind == "quota-usage":
        reset = datetime.datetime.fromtimestamp(
            int(time.time()) + int(arg), datetime.timezone.utc
        ).strftime("%Y-%m-%dT%H:%M:%SZ")
        (state_dir() / "gemini-usage.txt").write_text(
            f"Gemini Models\tFive Hour Limit Remaining\t0%\t{reset}\n"
        )
        return "rate limit exceeded"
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
    if tool == "gemini":
        if ok:
            print(json.dumps({"status": "SUCCESS", "response": "Done."}))
            return 0
        print(json.dumps({"status": "ERROR", "error": text}))
        return 1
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
    if tool == "gemini" and sys.argv[2:3] == ["usage"]:
        usage_file = state_dir() / "gemini-usage.txt"
        if usage_file.is_file():
            text = usage_file.read_text()
            usage_file.unlink()
            print(text, end="")
        else:
            print(
                "Gemini Models\tFive Hour Limit Remaining\t99%\t2026-12-13T18:51:55Z\n",
                end="",
            )
        return 0
    prompt = sys.stdin.read()
    stage = re.search(r"^# Task (\S+)$", prompt, re.MULTILINE).group(1)
    scenario = json.loads(Path(os.environ["HARNESS_FAKE_SCENARIO"]).read_text())
    plan = scenario.get("stages", {}).get(stage, {})
    behavior = next_behavior(plan, stage)
    with open(state_dir() / "agents.log", "a") as log:
        log.write(
            f"{time.time():.3f} {tool} {stage} {behavior} "
            f"{os.environ.get('CLAUDE_CONFIG_DIR', '-')} "
            f"{os.environ.get('STEP6_7_QUALITY_B_STAGE', '-')}\n"
        )
    (state_dir() / f"{stage}.prompt.md").write_text(prompt)
    if behavior.startswith("sleep:"):
        (state_dir() / f"{stage}.sleeping").write_text(str(os.getpid()))
        time.sleep(float(behavior.split(":")[1]))
        behavior = "ok"
    if behavior in (
        "ok",
        "shallow",
        "fix-retry",
        "leave-tidy",
        "nochange",
        "fake-gateway",
        "start-test",
        "prod-file",
    ):
        write_outputs(prompt, stage, plan, behavior)
        return report(tool, True, "")
    return report(tool, False, failure_text(behavior))


if __name__ == "__main__":
    sys.exit(main())
