# ------------------------------------------------------------------------------
#  Filename: fake_agent.py
#
#  Purpose:  Stands in for claude, codex, and gemini (agy) in the step 7 dry
#            run. Handles gemini JSON output and "gemini usage" for quota tests,
#            logs CLI args so tests verify pinned models, implements the step 7
#            file changes (with optional stream_recovery.cpp split and optional
#            scenario bugs), writes blind review outputs for Codex (x), Claude
#            (c), and Gemini (g), answers all three reviews in fix, and undoes
#            recorded bugs in repair.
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
INCLUDE = f"{PKG}/include/venimapping_camera"
SUPPORT = f"{PKG}/src/acquisition_support"
HEADER = f"{INCLUDE}/acquisition_controller.hpp"
SOURCE = f"{PKG}/src/acquisition_controller.cpp"
STREAM_HPP = f"{SUPPORT}/stream_session.hpp"
STREAM_CPP = f"{SUPPORT}/stream_session.cpp"
RECOVERY_CPP = f"{SUPPORT}/stream_recovery.cpp"
RECOVERY_TEST = f"{PKG}/test/controller_recovery_test.cpp"
LEASES_TEST = f"{PKG}/test/controller_leases_deadlines_test.cpp"
LIFECYCLE_TEST = f"{PKG}/test/controller_lifecycle_test.cpp"
STRESS_TEST = f"{PKG}/test/acquisition_controller_stress_test.cpp"
CMAKE = f"{PKG}/CMakeLists.txt"
OUT = "docs/architecture/image-acquisition-step-7/output"

STEP7_RECOVERY_CASES = [
    "StartFailClearsQueue",
    "ConsumerDuringFailingStart",
    "NoUserStopFails",
    "WedgeCleared",
    "WedgePollErrorKeepsWedge",
    "WedgeConfirmMinus3",
    "SilenceToOutage",
    "ConnectionUnknown",
    "RequestDuringOutage",
    "ReconnectNewEpoch",
    "ReconnectProfileChanged",
    "ReconnectNoRestart",
    "Stall",
    "FaultedRetry",
    "NoUserStreamStopped",
    "Linger",
]
STEP7_STRESS_CASES = [
    "SilenceThresholdScaling",
    "RecoveryLingerShutdownRace",
]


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


def replace_once(root: Path, rel: str, old: str, new: str) -> None:
    path = root / rel
    text = path.read_text()
    if old not in text:
        raise SystemExit(f"fake agent: {old!r} not in {rel}")
    path.write_text(text.replace(old, new, 1))


def recorded() -> list[dict]:
    path = state_dir() / "bugs.json"
    return json.loads(path.read_text()) if path.exists() else []


def save_bugs(items: list[dict]) -> None:
    (state_dir() / "bugs.json").write_text(json.dumps(items, indent=1))


def add_bug(root: Path, name: str, rel: str, old: str, new: str) -> None:
    replace_once(root, rel, old, new)
    items = recorded()
    items.append({"name": name, "rel": rel, "old": old, "new": new})
    save_bugs(items)


def undo_bugs(root: Path, files: list[str]) -> list[str]:
    left, undone = [], []
    for bug in reversed(recorded()):
        path = root / bug["rel"]
        if bug["rel"] in files and path.is_file():
            path.write_text(path.read_text().replace(bug["new"], bug["old"], 1))
            undone.append(bug["name"])
        else:
            left.append(bug)
    save_bugs(list(reversed(left)))
    return undone


# --- Step 7 fake implementation -----------------------------------------------


def apply_bugs(root: Path, bugs: list[str], tag: str = "") -> None:
    for bug in bugs:
        if bug == "build_error":
            marker = f"// dryrun {tag}\nBUILD_ERROR\n" if tag else "BUILD_ERROR\n"
            add_bug(
                root,
                bug,
                SOURCE,
                "}  // namespace venimapping::camera\n",
                f"{marker}}}  // namespace venimapping::camera\n",
            )
        elif bug == "controller_fail":
            add_bug(
                root,
                bug,
                RECOVERY_TEST,
                "TEST_F(Controller, SilenceToOutage)",
                "// DRYRUN-FAIL: Controller.SilenceToOutage\n"
                "TEST_F(Controller, SilenceToOutage)",
            )
        elif bug == "stress_fail":
            add_bug(
                root,
                bug,
                STRESS_TEST,
                "TEST(ControllerStress, RecoveryLingerShutdownRace)",
                "// DRYRUN-FAIL: ControllerStress.RecoveryLingerShutdownRace\n"
                "TEST(ControllerStress, RecoveryLingerShutdownRace)",
            )
        elif bug == "earlier_fail":
            add_bug(
                root,
                bug,
                SOURCE,
                "// step 7 linger validation",
                "// DRYRUN-BREAKS: Fanout.DropOldest\n// step 7 linger validation",
            )
        elif bug == "flaky_stress":
            add_bug(
                root,
                bug,
                SOURCE,
                "// step 7 linger validation",
                "// DRYRUN-FLAKY: ControllerStress.RecoveryLingerShutdownRace@3\n"
                "// step 7 linger validation",
            )
        elif bug == "slow_main":
            add_bug(
                root,
                bug,
                SOURCE,
                "// step 7 linger validation",
                "// DRYRUN-SLOW: test=31.5\n// step 7 linger validation",
            )
        elif bug == "slow_repeat":
            add_bug(
                root,
                bug,
                SOURCE,
                "// step 7 linger validation",
                "// DRYRUN-SLOW: repeat@3=30.0\n// step 7 linger validation",
            )
        elif bug == "tsan":
            add_bug(
                root,
                bug,
                SOURCE,
                "// step 7 linger validation",
                "// DRYRUN-TSAN: Controller.ReconnectNewEpoch\n"
                "// step 7 linger validation",
            )
        elif bug == "asan":
            add_bug(
                root,
                bug,
                SOURCE,
                "// step 7 linger validation",
                "// DRYRUN-ASAN: ControllerStress.RecoveryLingerShutdownRace\n"
                "// step 7 linger validation",
            )
        elif bug == "timeout":
            add_bug(
                root,
                bug,
                SOURCE,
                "// step 7 linger validation",
                "// DRYRUN-TIMEOUT: test\n// step 7 linger validation",
            )
        elif bug == "tidy":
            add_bug(
                root,
                bug,
                SOURCE,
                "// step 7 linger validation",
                "// DRYRUN-TIDY: readability-identifier-naming\n"
                "// step 7 linger validation",
            )
        elif bug == "include":
            add_bug(
                root,
                bug,
                STREAM_CPP,
                "// step 7 recovery tick",
                "#include <vector>  // DRYRUN-INCLUDE\n// step 7 recovery tick",
            )
        elif bug == "warning":
            add_bug(
                root,
                bug,
                SOURCE,
                "// step 7 linger validation",
                "// DRYRUN-WARN: unused variable 'x'\n// step 7 linger validation",
            )
        elif bug == "nolint":
            add_bug(
                root,
                bug,
                SOURCE,
                "// step 7 linger validation",
                "// step 7 linger validation  // NOLINT",
            )
        elif bug == "cmake_bad":
            add_bug(
                root,
                bug,
                CMAKE,
                "    TIMEOUT 300)",
                "    TIMEOUT 600)",
            )
        elif bug == "header_code_diff":
            add_bug(
                root,
                bug,
                HEADER,
                "  std::chrono::milliseconds linger{0};\n",
                "  std::chrono::milliseconds linger{10};\n",
            )
        elif bug == "missing":
            add_bug(
                root,
                bug,
                RECOVERY_TEST,
                "TEST_F(Controller, Linger)\n{\n}\n",
                "",
            )
        elif bug == "missing_stress":
            add_bug(
                root,
                bug,
                STRESS_TEST,
                "TEST(ControllerStress, SilenceThresholdScaling)\n{\n}\n",
                "",
            )
        elif bug == "extra":
            add_bug(
                root,
                bug,
                RECOVERY_TEST,
                "TEST_F(Controller, Linger)",
                "TEST_F(Controller, UnexpectedExtraCase)\n{\n}\n\n"
                "TEST_F(Controller, Linger)",
            )
        elif bug == "forbidden":
            write(root, f"{PKG}/test/fakes/fake_frame_source.cpp", "// forbidden\n")


def implement(root: Path, plan: dict) -> None:
    # Comment-only edit on acquisition_controller.hpp.
    replace_once(
        root,
        HEADER,
        "  // Step 5 accepts only zero linger (design sections 8 and 13).\n",
        "  // Idle stream time after the last release; must be >= 0 ms (design sections 8 and 13).\n",
    )
    replace_once(
        root,
        SOURCE,
        "}  // namespace venimapping::camera\n",
        "// step 7 linger validation\n"
        "}  // namespace venimapping::camera\n",
    )
    replace_once(
        root,
        STREAM_HPP,
        "}  // namespace venimapping::camera::detail\n",
        "// step 7 tick and recovery declarations\n"
        "}  // namespace venimapping::camera::detail\n",
    )
    replace_once(
        root,
        STREAM_CPP,
        "}  // namespace venimapping::camera::detail\n",
        "// step 7 recovery tick\n"
        "}  // namespace venimapping::camera::detail\n",
    )
    if plan.get("split_recovery"):
        write(
            root,
            RECOVERY_CPP,
            "// step 7 optional stream_recovery.cpp\n"
            '#include "acquisition_support/stream_session.hpp"\n',
        )
        replace_once(
            root,
            CMAKE,
            "  src/acquisition_support/stream_session.cpp)\n",
            "  src/acquisition_support/stream_recovery.cpp\n"
            "  src/acquisition_support/stream_session.cpp)\n",
        )
    recovery_cases = "".join(
        f"\nTEST_F(Controller, {name})\n{{\n}}\n" for name in STEP7_RECOVERY_CASES
    )
    replace_once(
        root,
        RECOVERY_TEST,
        "}  // namespace\n",
        f"{recovery_cases}\n}}  // namespace\n",
    )
    replace_once(
        root,
        LEASES_TEST,
        "TEST_F(Controller, FrameAfterDeadlineRejected)\n{\n",
        "TEST_F(Controller, FrameAfterDeadlineRejected)\n{\n"
        "  // 5 Hz keeps the 1000 ms silence threshold above the 350 ms wait.\n",
    )
    replace_once(
        root,
        LIFECYCLE_TEST,
        "TEST_F(Controller, FeedCloseThenDestroy)\n{\n",
        "TEST_F(Controller, FeedCloseThenDestroy)\n{\n"
        "  // 5 Hz keeps the 1000 ms silence threshold above the 300 ms wait.\n",
    )
    stress_cases = "".join(
        f"\nTEST(ControllerStress, {name})\n{{\n}}\n" for name in STEP7_STRESS_CASES
    )
    replace_once(
        root,
        STRESS_TEST,
        "}  // namespace\n",
        f"{stress_cases}\n}}  // namespace\n",
    )
    apply_bugs(root, plan.get("bugs", []))
    write(root, f"{OUT}/implement-notes.md", "# Implement notes\n\nDry run step 7.\n")


def write_review(root: Path, stage: str, plan: dict) -> None:
    prefix = {"review-codex": "x", "review-claude": "c", "review-gemini": "g"}[stage]
    count = plan.get("findings", 1)
    bad_prefix = plan.get("bad_prefix")
    use_prefix = bad_prefix or prefix
    findings = [
        {
            "id": f"{use_prefix}{i}",
            "severity": "major",
            "file": STREAM_CPP,
            "summary": f"Dry run finding {use_prefix}{i} from {stage}.",
        }
        for i in range(1, count + 1)
    ]
    write(root, f"{OUT}/{stage}.json", json.dumps({"findings": findings}, indent=1))
    rows = "".join(
        f"| {f['id']} | {f['severity']} | `{f['file']}` | {f['summary']} | e | s |\n"
        for f in findings
    )
    body = (
        f"# Review {stage}\n\n"
        + (
            "| Id | Severity | File | Finding | Evidence | Suggested fix |\n"
            "|---|---|---|---|---|---|\n"
            + rows
            if findings
            else "No findings.\n"
        )
    )
    write(root, f"{OUT}/{stage}.md", body)


def write_fix(root: Path, worktree: Path, plan: dict) -> None:
    ids = []
    for name in ("review-codex", "review-claude", "review-gemini"):
        path = worktree / OUT / f"{name}.json"
        if path.is_file():
            ids += [f["id"] for f in json.loads(path.read_text()).get("findings", [])]
    replace_once(
        root,
        SOURCE,
        "// step 7 linger validation",
        "// step 7 linger validation\n// fixed findings",
    )
    apply_bugs(root, plan.get("bugs", []))
    lines = ["# Fixes", ""] + [
        f"- {fid}: Fixed. Dry run applied fix." for fid in ids
    ]
    write(root, f"{OUT}/fixes.md", "\n".join(lines) + "\n")


def write_outputs(prompt: str, stage: str, plan: dict, behavior: str) -> None:
    root = Path(field(prompt, "Output root"))
    kind = field(prompt, "Kind")
    worktree = Path(field(prompt, "Worktree (read only)"))
    files = section(prompt, "Files that you may change, relative to the output root:")
    required = section(prompt, "Required outputs, relative to the output root:")
    if kind == "implement":
        implement(root, plan)
    elif kind.startswith("review-"):
        write_review(root, kind, plan)
    elif kind == "fix":
        write_fix(root, worktree, plan)
    elif kind == "repair" and behavior != "nochange":
        undo_bugs(root, files)
        apply_bugs(root, plan.get("bugs", []), stage)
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
    if kind == "quota-codex":
        return f"You've hit your usage limit. Try again in {arg} seconds"
    if kind == "quota-usage":
        reset = datetime.datetime.fromtimestamp(
            int(time.time()) + int(arg), datetime.timezone.utc
        ).strftime("%Y-%m-%dT%H:%M:%SZ")
        (state_dir() / "gemini-usage.txt").write_text(
            f"Gemini Models\tFive Hour Limit Remaining\t0%\t{reset}\n"
        )
        return "rate limit exceeded"
    return "API Error: 400 invalid_request_error: dry run failure"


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
    with open(state_dir() / "agents.log", "a", encoding="utf-8") as log:
        log.write(
            json.dumps(
                {
                    "t": round(time.time(), 3),
                    "tool": tool,
                    "stage": stage,
                    "behavior": behavior,
                    "config_dir": os.environ.get("CLAUDE_CONFIG_DIR", "-"),
                    "stage_env": os.environ.get("STEP7_STAGE", "-"),
                    "argv": sys.argv[2:],
                }
            )
            + "\n"
        )
    (state_dir() / f"{stage}.prompt.md").write_text(prompt)
    if behavior.startswith("sleep:"):
        (state_dir() / f"{stage}.sleeping").write_text(str(os.getpid()))
        time.sleep(float(behavior.split(":")[1]))
        behavior = "ok"
    if behavior in ("ok", "nochange"):
        write_outputs(prompt, stage, plan, behavior)
        return report(tool, True, "")
    return report(tool, False, failure_text(behavior))


if __name__ == "__main__":
    sys.exit(main())
