# ------------------------------------------------------------------------------
#  Filename: fake_agent.py
#
#  Purpose:  Stands in for claude, codex, and gemini (agy) in the step 6 dry
#            run. Handles gemini JSON output and "gemini usage" for quota tests,
#            logs CLI args so tests verify pinned models, implements the step 6
#            file changes with optional scenario bugs, writes blind review
#            outputs for Codex (x), Claude (c), and Gemini (g), answers all
#            three reviews in fix, and undoes recorded bugs in repair.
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
STREAM_CPP = f"{SUPPORT}/stream_session.cpp"
LEASE_HPP = f"{SUPPORT}/lease_link.hpp"
LEASES_TEST = f"{PKG}/test/controller_leases_deadlines_test.cpp"
LIFECYCLE_TEST = f"{PKG}/test/controller_lifecycle_test.cpp"
STRESS_TEST = f"{PKG}/test/acquisition_controller_stress_test.cpp"
CMAKE = f"{PKG}/CMakeLists.txt"
OUT = "docs/architecture/image-acquisition-step-6/output"

STEP6_LEASES_CASES = [
    "LeaseCount",
    "WarmFreshness",
    "InFlightFrameSkipped",
    "FrameAfterDeadlineRejected",
    "DeadlinePassed",
    "ExpiredInQueue",
    "ExpiredDuringMatch",
    "StopOutsideDeadline",
]
STEP6_LIFECYCLE_CASES = [
    "ShutdownWakesGetImage",
    "FeedCloseThenDestroy",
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


# --- Step 6 fake implementation -----------------------------------------------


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
                LEASES_TEST,
                "TEST_F(Controller, WarmFreshness)",
                "// DRYRUN-FAIL: Controller.WarmFreshness\nTEST_F(Controller, WarmFreshness)",
            )
        elif bug == "stress_fail":
            add_bug(
                root,
                bug,
                STRESS_TEST,
                "TEST(ControllerStress, GetImageShutdownDestroyRace)",
                "// DRYRUN-FAIL: ControllerStress.GetImageShutdownDestroyRace\n"
                "TEST(ControllerStress, GetImageShutdownDestroyRace)",
            )
        elif bug == "earlier_fail":
            add_bug(
                root,
                bug,
                SOURCE,
                "// step 6 get_image implementation",
                "// DRYRUN-BREAKS: Fanout.DropOldest\n// step 6 get_image implementation",
            )
        elif bug == "flaky_stress":
            add_bug(
                root,
                bug,
                SOURCE,
                "// step 6 get_image implementation",
                "// DRYRUN-FLAKY: ControllerStress.GetImageShutdownDestroyRace@3\n"
                "// step 6 get_image implementation",
            )
        elif bug == "tsan":
            add_bug(
                root,
                bug,
                SOURCE,
                "// step 6 get_image implementation",
                "// DRYRUN-TSAN: Controller.InFlightFrameSkipped\n"
                "// step 6 get_image implementation",
            )
        elif bug == "asan":
            add_bug(
                root,
                bug,
                SOURCE,
                "// step 6 get_image implementation",
                "// DRYRUN-ASAN: ControllerStress.GetImageShutdownDestroyRace\n"
                "// step 6 get_image implementation",
            )
        elif bug == "timeout":
            add_bug(
                root,
                bug,
                SOURCE,
                "// step 6 get_image implementation",
                "// DRYRUN-TIMEOUT: test\n// step 6 get_image implementation",
            )
        elif bug == "tidy":
            add_bug(
                root,
                bug,
                SOURCE,
                "// step 6 get_image implementation",
                "// DRYRUN-TIDY: readability-identifier-naming\n"
                "// step 6 get_image implementation",
            )
        elif bug == "include":
            add_bug(
                root,
                bug,
                STREAM_CPP,
                "// step 6 kGetImage R cutoff",
                "#include <vector>  // DRYRUN-INCLUDE\n// step 6 kGetImage R cutoff",
            )
        elif bug == "warning":
            add_bug(
                root,
                bug,
                SOURCE,
                "// step 6 get_image implementation",
                "// DRYRUN-WARN: unused variable 'x'\n// step 6 get_image implementation",
            )
        elif bug == "nolint":
            add_bug(
                root,
                bug,
                SOURCE,
                "// step 6 get_image implementation",
                "// step 6 get_image implementation  // NOLINT",
            )
        elif bug == "cmake_bad":
            add_bug(
                root,
                bug,
                CMAKE,
                "    TIMEOUT 300)",
                "    TIMEOUT 600)",
            )
        elif bug == "no_header":
            add_bug(
                root,
                bug,
                HEADER,
                "  [[nodiscard]] Expected<ImageFrame> get_image(const GetImageOptions& options);\n",
                "",
            )
        elif bug == "missing":
            add_bug(
                root,
                bug,
                LEASES_TEST,
                "TEST_F(Controller, WarmFreshness)\n{\n}\n",
                "",
            )
        elif bug == "missing_stress":
            add_bug(
                root,
                bug,
                STRESS_TEST,
                "TEST(ControllerStress, GetImageShutdownDestroyRace)\n{\n"
                "  Rig rig;\n"
                "  static_cast<void>(rig.controller->get_image(GetImageOptions{}));\n"
                "}\n",
                "",
            )
        elif bug == "extra":
            add_bug(
                root,
                bug,
                LEASES_TEST,
                "TEST_F(Controller, StopOutsideDeadline)",
                "TEST_F(Controller, SilenceToOutage)\n{\n}\n\n"
                "TEST_F(Controller, StopOutsideDeadline)",
            )
        elif bug == "no_chaos_get_image":
            add_bug(
                root,
                bug,
                STRESS_TEST,
                "        static_cast<void>(round.rig.controller->get_image(GetImageOptions{}));\n",
                "        // dryrun removed get_image from chaos\n",
            )
        elif bug == "forbidden":
            write(root, f"{PKG}/test/fakes/fake_frame_source.cpp", "// forbidden\n")


def implement(root: Path, plan: dict) -> None:
    replace_once(
        root,
        HEADER,
        "struct FeedOptions {\n",
        "struct GetImageOptions {\n"
        "  std::chrono::milliseconds deadline{2000};\n"
        "};\n\n"
        "struct FeedOptions {\n",
    )
    replace_once(
        root,
        HEADER,
        "  [[nodiscard]] Expected<Feed> feed_open(const FeedOptions& options);\n",
        "  [[nodiscard]] Expected<Feed> feed_open(const FeedOptions& options);\n"
        "  [[nodiscard]] Expected<ImageFrame> get_image(const GetImageOptions& options);\n",
    )
    replace_once(
        root,
        SOURCE,
        "}  // namespace venimapping::camera\n",
        "// step 6 get_image implementation\n"
        "}  // namespace venimapping::camera\n",
    )
    replace_once(
        root,
        LEASE_HPP,
        "  std::optional<Expected<Feed>> result;\n",
        "  std::optional<Expected<Feed>> result;\n"
        "  std::uint64_t cutoff_seq = 0;\n",
    )
    replace_once(
        root,
        STREAM_CPP,
        "}  // namespace venimapping::camera::detail\n",
        "// step 6 kGetImage R cutoff\n"
        "}  // namespace venimapping::camera::detail\n",
    )
    leases_cases = "".join(
        f"\nTEST_F(Controller, {name})\n{{\n}}\n" for name in STEP6_LEASES_CASES
    )
    replace_once(
        root,
        LEASES_TEST,
        "}  // namespace\n",
        f"{leases_cases}\n}}  // namespace\n",
    )
    lifecycle_cases = "".join(
        f"\nTEST_F(Controller, {name})\n{{\n}}\n" for name in STEP6_LIFECYCLE_CASES
    )
    replace_once(
        root,
        LIFECYCLE_TEST,
        "}  // namespace\n",
        f"{lifecycle_cases}\n}}  // namespace\n",
    )
    replace_once(
        root,
        STRESS_TEST,
        "        open_chaos_feed(round, slot, random, closed_before);\n",
        "        open_chaos_feed(round, slot, random, closed_before);\n"
        "        static_cast<void>(round.rig.controller->get_image(GetImageOptions{}));\n",
    )
    replace_once(
        root,
        STRESS_TEST,
        "}  // namespace\n",
        "\nTEST(ControllerStress, GetImageShutdownDestroyRace)\n{\n"
        "  Rig rig;\n"
        "  static_cast<void>(rig.controller->get_image(GetImageOptions{}));\n"
        "}\n\n}  // namespace\n",
    )
    replace_once(
        root,
        CMAKE,
        "  # Sanitizers slow both suites. Keep stress cases separate from the 33 design cases.",
        "  # Sanitizers slow both suites. Keep stress cases separate from the design cases.",
    )
    apply_bugs(root, plan.get("bugs", []))
    write(root, f"{OUT}/implement-notes.md", "# Implement notes\n\nDry run step 6.\n")


def write_review(root: Path, stage: str, plan: dict) -> None:
    prefix = {"review-codex": "x", "review-claude": "c", "review-gemini": "g"}[stage]
    count = plan.get("findings", 1)
    bad_prefix = plan.get("bad_prefix")
    use_prefix = bad_prefix or prefix
    findings = [
        {
            "id": f"{use_prefix}{i}",
            "severity": "major",
            "file": SOURCE,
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
        "// step 6 get_image implementation",
        "// step 6 get_image implementation\n// fixed findings",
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
                    "stage_env": os.environ.get("STEP6_STAGE", "-"),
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
