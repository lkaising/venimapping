# ------------------------------------------------------------------------------
#  Filename: fake_agent.py
#
#  Purpose:  Stands in for the claude and codex CLIs in the step 4 dry run.
#            Each call plays the next behavior that the scenario lists for
#            its stage. A code task writes the 5 step 4 files from the run
#            base, with the markers of the bugs that the scenario names. A
#            review writes its own findings files, and the fix answers each
#            finding of both reviews. The fake colcon reads the markers.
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
OUT = "docs/architecture/image-acquisition-step-4/output"
HPP = f"{INC}/vimbax_frame_source.hpp"
CPP = f"{PKG}/src/vimbax_frame_source.cpp"
TEST = f"{PKG}/test/vimbax_frame_source_test.cpp"
XML = f"{PKG}/package.xml"
CMAKE = f"{PKG}/CMakeLists.txt"
CASES = ["TopicName", "EmptyNamespace", "QosMatches", "QosIsBestEffort",
         "Conversion", "SequenceAcrossDiscards", "StampBasis", "NoPixelCopy",
         "TransportLostPresent"]
LIBRARY = "venimapping_camera_vimbax_frame_source"
SHARED = ("install(TARGETS venimapping_camera_gateway_api "
          "venimapping_camera_vimbax_gateway")
OWN_INSTALL = f"""install(TARGETS {LIBRARY}
  EXPORT export_${{PROJECT_NAME}}
  ARCHIVE DESTINATION lib
  LIBRARY DESTINATION lib
  RUNTIME DESTINATION bin)

"""
BLOCK = f"""# --- {LIBRARY} -----------------------------------
# Dry run stand-in of the step 4 block.

add_library({LIBRARY} src/vimbax_frame_source.cpp)
target_compile_features({LIBRARY} PUBLIC cxx_std_23)
target_include_directories({LIBRARY} PRIVATE
  "${{CMAKE_CURRENT_SOURCE_DIR}}/src")
target_link_libraries({LIBRARY} PUBLIC
  venimapping_camera_frame_api
  rclcpp::rclcpp
  ${{sensor_msgs_TARGETS}})

{{install}}if(BUILD_TESTING)
  ament_add_gtest(test_vimbax_frame_source test/vimbax_frame_source_test.cpp)
  target_link_libraries(test_vimbax_frame_source {LIBRARY})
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


# --- Step 4 files -------------------------------------------------------------


def header(rel: str) -> str:
    return (f"// {'-' * 76}\n//  Filename: {Path(rel).name}\n//\n"
            f"//  Purpose:  Dry run stand-in.\n//\n"
            f"//  Copyright (C) 2026 Logan Kaising.  All rights reserved.\n"
            f"// {'-' * 76}\n")


def at_base(worktree: Path, base: str, rel: str) -> str:
    return subprocess.run(["git", "-C", str(worktree), "show", f"{base}:{rel}"],
                          capture_output=True, text=True, check=True).stdout


def test_file(bugs: list[str]) -> str:
    lines = [header(TEST), "#include <gtest/gtest.h>", ""]
    for case in CASES:
        name = f"Adapter.{case}"
        if f"missing:{name}" in bugs:
            continue
        for kind in ("fail", "skip"):
            if f"{kind}:{name}" in bugs:
                lines.append(f"// DRYRUN-{kind.upper()}: {name}")
        for bug in bugs:
            if bug.startswith(f"flaky:{name}@"):
                lines.append(f"// DRYRUN-FLAKY: {bug.split(':', 1)[1]}")
        lines.append(f"TEST(Adapter, {case}) {{}}")
    for bug in bugs:
        if bug.startswith("extra:"):
            suite, case = bug.split(":", 1)[1].split(".")
            lines.append(f"TEST({suite}, {case}) {{}}")
    return "\n".join(lines) + "\n"


def manifest(text: str, bugs: list[str]) -> str:
    anchor = "  <depend>vimbax_camera_msgs</depend>\n"
    added = "  <depend>sensor_msgs</depend>\n"
    if "build_depend" in bugs:
        added = "  <build_depend>sensor_msgs</build_depend>\n"
    if "cv_bridge" in bugs:
        added += "  <depend>cv_bridge</depend>\n"
    return text.replace(anchor, anchor + added)


def cmake(text: str, bugs: list[str]) -> str:
    text = text.replace("find_package(vimbax_camera_msgs REQUIRED)\n",
                        "find_package(vimbax_camera_msgs REQUIRED)\n"
                        "find_package(sensor_msgs REQUIRED)\n")
    own = "" if {"no_install", "shared_install"} & set(bugs) else OWN_INSTALL
    text = text.replace("# --- Install ", BLOCK.replace("{install}", own)
                        + "# --- Install ")
    if "shared_install" in bugs:
        text = text.replace(SHARED, f"{SHARED} {LIBRARY}")
    return text.replace(
        "ament_export_dependencies(rclcpp vimbax_camera_msgs)",
        "ament_export_dependencies(rclcpp vimbax_camera_msgs sensor_msgs)")


def step_files(worktree: Path, base: str, bugs: list[str],
               stage: str) -> dict[str, str]:
    source = header(CPP) + f"// revision {stage}\n"
    if "build_error" in bugs:
        source += "BUILD_ERROR\n"
    if "warn" in bugs:
        source += "// DRYRUN-WARN: unused variable 'spare'\n"
    if "nolint" in bugs:
        source += "constexpr int kLimit = 2;  // NOLINT(readability-magic-numbers)\n"
    return {
        HPP: header(HPP),
        CPP: source,
        TEST: test_file(bugs),
        XML: manifest(at_base(worktree, base, XML), bugs),
        CMAKE: cmake(at_base(worktree, base, CMAKE), bugs),
    }


def write(root: Path, rel: str, text: str) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def review_md(findings: list[dict], out_of_scope: list[str]) -> str:
    text = "# Review\n\n| Id | Severity |\n|---|---|\n" + "".join(
        f"| {f['id']} | {f['severity']} |\n" for f in findings)
    if out_of_scope:
        text += "\n## Out of scope\n\n" + "".join(
            f"- {item}\n" for item in out_of_scope)
    return text


def write_outputs(prompt: str, stage: str, plan: dict, behavior: str) -> None:
    root = Path(field(prompt, "Output root"))
    kind = field(prompt, "Kind")
    worktree = Path(field(prompt, "Worktree (read only)"))
    base = field(prompt, "Run base commit")
    required = section(prompt, "Required outputs, relative to the output root:")
    if kind in ("implement", "repair") and behavior != "nochange":
        for rel, text in step_files(worktree, base, plan.get("bugs", []),
                                    stage).items():
            write(root, rel, text)
    if kind.startswith("review-"):
        prefix = "x" if kind == "review-codex" else "c"
        findings = plan.get("findings", [
            {"id": f"{prefix}1", "severity": "minor", "file": CPP,
             "summary": "dry run finding"}])
        write(root, f"{OUT}/{kind}.json", json.dumps({"findings": findings}))
        write(root, f"{OUT}/{kind}.md",
              review_md(findings, plan.get("out_of_scope", [])))
    if kind == "fix":
        answers = []
        notes = plan.get("notes", {})
        for name in ("review-codex", "review-claude"):
            review = json.loads((worktree / f"{OUT}/{name}.json").read_text())
            for finding in review["findings"]:
                if finding["id"] in plan.get("omit", []) and \
                        behavior != "ok-all":
                    continue
                answers.append(f"- {finding['id']}: "
                               f"{notes.get(finding['id'], 'Fixed.')}\n")
        write(root, f"{OUT}/fixes.md", "# Fixes\n\n" + "".join(answers))
        source = root / CPP
        text = source.read_text() + "// Reviewed in the dry run.\n"
        if "build_error" in plan.get("bugs", []):
            text += "BUILD_ERROR\n"
        source.write_text(text)
    for rel in required:
        if not (root / rel).exists():
            write(root, rel, f"# Notes of {stage}\n\nBehavior: {behavior}\n")
    if behavior == "forbidden":
        write(root, f"{PKG}/src/frame_support/frame_fanout.cpp", "// forbidden\n")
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
    if kind == "codex-quota":
        return (f"error: usage_limit_reached resets_at="
                f"{int(time.time()) + int(arg)}")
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
                  f"{os.environ.get('STEP4_STAGE', '-')} "
                  f"{os.environ.get('ROS_DOMAIN_ID', '-')}\n")
    (state_dir / f"{stage}.prompt.md").write_text(prompt)
    if behavior.startswith("sleep:"):
        (state_dir / f"{stage}.sleeping").write_text(str(os.getpid()))
        time.sleep(float(behavior.split(":")[1]))
        behavior = "ok"
    if behavior in ("ok", "ok-all", "forbidden", "nochange"):
        write_outputs(prompt, stage, plan, behavior)
        return report(tool, True, "")
    return report(tool, False, failure_text(behavior))


if __name__ == "__main__":
    sys.exit(main())
