# ------------------------------------------------------------------------------
#  Filename: fake_agent.py
#
#  Purpose:  Stands in for the claude and codex CLIs in the step 2-3 dry run.
#            Each call plays the next behavior that the scenario lists for
#            its stage, and writes the 13 step 2-3 files with the markers of
#            the bugs that the scenario names. The fake colcon reads the
#            markers.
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

PKG = "src/venimapping_camera"
INC = f"{PKG}/include/venimapping_camera"
OUT = "docs/architecture/image-acquisition-step-2-3/output"
HARNESS_DRYRUN = (Path(__file__).resolve().parents[2]
                  / "image-acquisition-harness" / "dryrun")
TESTS = {
    f"{PKG}/test/acquisition_error_test.cpp": (
        "test_acquisition_error",
        ["AcquisitionError.FixedNumbers", "AcquisitionError.Factory"]),
    f"{PKG}/test/image_frame_test.cpp": (
        "test_image_frame",
        ["ImageFrame.RejectsBadLayout", "ImageFrame.CopySharesOwner",
         "ImageFrame.OutlivesOwnerHandle"]),
    f"{PKG}/test/frame_fanout_test.cpp": (
        "test_frame_fanout",
        [f"Fanout.{c}" for c in (
            "SequenceFromOne", "ClosedAdmissionDiscards", "BoundaryDiscards",
            "StampBasisDiscards", "EpochAndBits", "DropOldest",
            "CapacityRange", "CloseWakesTake", "CloseAdmissionClears",
            "WrongThread", "SubscribeAfterPush", "InFlightPushAfterLink",
            "CallbackDuration", "SourceGone")]),
}
CMAKE_BLOCK = """
# --- venimapping_camera_frame_api (dry run) ---
add_library(venimapping_camera_frame_api src/image_frame.cpp
  src/frame_support/frame_fanout.cpp)

if(BUILD_TESTING)
  find_package(ament_cmake_gtest REQUIRED)
  ament_add_gtest(test_acquisition_error test/acquisition_error_test.cpp)
  ament_add_gtest(test_image_frame test/image_frame_test.cpp)
  ament_add_gtest(test_frame_fanout test/frame_fanout_test.cpp
    test/fakes/test_clock.cpp)
endif()
"""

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


# --- Step 2-3 files -----------------------------------------------------------


def header(rel: str) -> str:
    return (f"// {'-' * 76}\n//  Filename: {Path(rel).name}\n//\n"
            f"//  Purpose:  Dry run stand-in.\n//\n"
            f"//  Copyright (C) 2026 Logan Kaising.  All rights reserved.\n"
            f"// {'-' * 76}\n")


def test_file(rel: str, cases: list[str], bugs: list[str]) -> str:
    lines = [header(rel), "#include <gtest/gtest.h>", ""]
    for name in cases:
        if f"missing:{name}" in bugs:
            continue
        for kind in ("fail", "skip", "race"):
            if f"{kind}:{name}" in bugs:
                lines.append(f"// DRYRUN-{kind.upper()}: {name}")
        suite, case = name.split(".")
        lines.append(f"TEST({suite}, {case}) {{}}")
    return "\n".join(lines) + "\n"


def step_files(root: Path, bugs: list[str], stage: str) -> dict[str, str]:
    error = (root / INC / "types/error.hpp").read_text()
    if "kAcquisition" not in error:
        # New lines above the old ones move the warning of the run base.
        error = ("// kAcquisition = 2 and from_acquisition (dry run)\n" * 3
                 + error)
    cmake = (root / PKG / "CMakeLists.txt").read_text()
    if "venimapping_camera_frame_api" not in cmake:
        cmake += CMAKE_BLOCK
    fanout = header("frame_fanout.cpp") + f"// revision {stage}\n"
    if "build_error" in bugs:
        fanout += "BUILD_ERROR\n"
    if "warn" in bugs:
        fanout += "// DRYRUN-WARN: unused variable 'spare'\n"
    frame = header("image_frame.hpp")
    if "rclcpp" in bugs:
        frame += "#include <rclcpp/time.hpp>\n"
    files = {
        f"{INC}/types/error.hpp": error,
        f"{PKG}/CMakeLists.txt": cmake,
        f"{INC}/types/acquisition_error.hpp": header("acquisition_error.hpp"),
        f"{INC}/image_frame.hpp": frame,
        f"{INC}/frame_source.hpp": header("frame_source.hpp"),
        f"{PKG}/src/image_frame.cpp": header("image_frame.cpp"),
        f"{PKG}/src/frame_support/frame_fanout.hpp": header("frame_fanout.hpp"),
        f"{PKG}/src/frame_support/frame_fanout.cpp": fanout,
        f"{PKG}/test/fakes/test_clock.hpp": header("test_clock.hpp"),
        f"{PKG}/test/fakes/test_clock.cpp": header("test_clock.cpp"),
    }
    for rel, (_, cases) in TESTS.items():
        files[rel] = test_file(rel, cases, bugs)
    return files


def write(root: Path, rel: str, text: str) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def write_outputs(prompt: str, stage: str, plan: dict, behavior: str) -> None:
    root = Path(field(prompt, "Output root"))
    kind = field(prompt, "Kind")
    worktree = Path(field(prompt, "Worktree (read only)"))
    required = section(prompt, "Required outputs, relative to the output root:")
    if kind in ("implement", "repair") and behavior != "nochange":
        for rel, text in step_files(root, plan.get("bugs", []),
                                    stage).items():
            write(root, rel, text)
    if kind == "review":
        findings = plan.get("findings", [
            {"id": "r1", "severity": "minor",
             "file": f"{PKG}/src/frame_support/frame_fanout.cpp",
             "summary": "dry run finding"}])
        write(root, f"{OUT}/review.json", json.dumps({"findings": findings}))
        write(root, f"{OUT}/review.md", "# Review\n\n| Id |\n|---|\n" + "".join(
            f"| {f['id']} |\n" for f in findings))
    if kind == "fix":
        review = json.loads((worktree / f"{OUT}/review.json").read_text())
        write(root, f"{OUT}/fixes.md", "# Fixes\n\n" + "".join(
            f"- {f['id']}: Fixed\n" for f in review["findings"]))
        fanout = root / f"{PKG}/src/frame_support/frame_fanout.cpp"
        fanout.write_text(fanout.read_text() + "// Reviewed in the dry run.\n")
    for rel in required:
        if not (root / rel).exists():
            write(root, rel, f"# Notes of {stage}\n\nBehavior: {behavior}\n")
    if behavior == "forbidden":
        write(root, f"{PKG}/package.xml", "<forbidden/>\n")
        write(root, f"{PKG}/src/camera_gateway_probe.cpp", "// forbidden\n")


# --- Behaviors ----------------------------------------------------------------


def next_behavior(state_dir: Path, plan: dict, stage: str) -> str:
    counter = state_dir / f"{stage}.count"
    count = int(counter.read_text()) if counter.exists() else 0
    counter.write_text(str(count + 1))
    attempts = plan.get("attempts", ["ok"])
    return attempts[count] if count < len(attempts) else "ok"


def failure_text(behavior: str) -> str:
    kind, _, arg = behavior.partition(":")
    if kind == "transient":
        return ("API Error: 529 {\"type\":\"error\",\"error\":{\"type\":"
                "\"overloaded_error\",\"message\":\"Overloaded\"}}")
    if kind == "quota-epoch":
        return f"Claude AI usage limit reached|{int(time.time()) + int(arg)}"
    if kind == "quota-noreset":
        return "You've hit your usage limit."
    return "API Error: 400 invalid_request_error: dry run unrecognized failure"


def report(tool: str, ok: bool, text: str) -> int:
    if tool == "claude":
        print(json.dumps({"type": "result", "subtype": "success",
                          "is_error": not ok,
                          "result": "done" if ok else text}))
        return 0 if ok else 1
    print(json.dumps({"type": "thread.started", "thread_id": "dryrun"}))
    print(json.dumps({"type": "turn.started"}))
    if ok:
        print(json.dumps({"type": "turn.completed", "usage": {}}))
        return 0
    print(json.dumps({"type": "error", "message": text}))
    print(json.dumps({"type": "turn.failed", "error": {"message": text}}))
    return 1


# --- Entry point --------------------------------------------------------------


def main() -> int:
    tool = sys.argv[1]
    prompt = sys.stdin.read()
    stage = re.search(r"^# Task (\S+)$", prompt, re.MULTILINE).group(1)
    scenario = json.loads(Path(os.environ["HARNESS_FAKE_SCENARIO"]).read_text())
    state_dir = Path(os.environ["HARNESS_FAKE_STATE"])
    plan = scenario.get("stages", {}).get(stage, {})
    behavior = next_behavior(state_dir, plan, stage)
    with open(state_dir / "agents.log", "a") as log:
        log.write(f"{time.time():.3f} {tool} {stage} {behavior} "
                  f"{os.environ.get('CLAUDE_CONFIG_DIR', '-')} "
                  f"{os.environ.get('STEP2_3_STAGE', '-')}\n")
    (state_dir / f"{stage}.prompt.md").write_text(prompt)
    if behavior.startswith("sleep:"):
        (state_dir / f"{stage}.sleeping").write_text(str(os.getpid()))
        time.sleep(float(behavior.split(":")[1]))
        behavior = "ok"
    if behavior == "decoy":
        node = HARNESS_DRYRUN / "vimbax_camera_node"
        process = subprocess.Popen(
            [sys.executable, str(node)],
            env={**os.environ, "HARNESS_DECOY": "1"},
            start_new_session=True, stdin=subprocess.DEVNULL)
        (state_dir / "decoy.pid").write_text(str(process.pid))
        time.sleep(0.5)
    if behavior in ("ok", "forbidden", "decoy", "nochange"):
        write_outputs(prompt, stage, plan, behavior)
        return report(tool, True, "")
    return report(tool, False, failure_text(behavior))


if __name__ == "__main__":
    sys.exit(main())
