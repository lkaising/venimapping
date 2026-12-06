# ------------------------------------------------------------------------------
#  Filename: fake_agent.py
#
#  Purpose:  Stands in for the claude and codex CLIs in the step 5 dry run.
#            Each call plays the next behavior that the scenario lists for
#            its stage. A code task writes the 15 step 5 files from the run
#            base, with the markers of the bugs that the scenario names. A
#            review writes its own findings files, and the fix answers each
#            finding of both reviews. The fake colcon and the fake cmake
#            read the markers.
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
OUT = "docs/architecture/image-acquisition-step-5/output"
HPP = f"{INC}/acquisition_controller.hpp"
CPP = f"{PKG}/src/acquisition_controller.cpp"
TEST = f"{PKG}/test/acquisition_controller_test.cpp"
CMAKE = f"{PKG}/CMakeLists.txt"
CONSUMER_CMAKE = f"{PKG}/test/installed_consumer/CMakeLists.txt"
CONSUMER_MAIN = f"{PKG}/test/installed_consumer/main.cpp"
SUPPORT = [f"{PKG}/src/acquisition_support/{name}" for name in (
    "lease_link.hpp", "controller_test_access.hpp", "profile_readback.hpp",
    "profile_readback.cpp", "stream_formats.hpp")]
FAKES = [f"{PKG}/test/fakes/{name}" for name in (
    "fake_frame_source.hpp", "fake_frame_source.cpp",
    "fake_camera_gateway.hpp", "fake_camera_gateway.cpp")]
CASES = ["ColdFeedOrder", "SelectorBeforeMode", "RemoteDeviceModule",
         "KeepsFramesBeforeReply", "MatchTimeout", "FormatRefusal",
         "FormatCorrectionBits", "WriteNeedsConfirmedStop",
         "CorrectiveWriteOrder", "WriteErrorReadbackDecides",
         "ProfileMismatch", "FloatTolerance", "Busy", "FeedOpenDeadline",
         "ExpiredDuringReadback", "ExpiredBeforeStart", "StartFailReconciled",
         "FirstErrorMinus15", "WedgeOnStartTimeout", "WedgeOnStopFailure",
         "QueuedBeforeStart", "InitFailure", "ShutdownFromInit",
         "ShutdownBeforeStart", "StartShutdownOverlap",
         "InitFailureWithShutdown", "ShutdownFromInitWithWaiter",
         "ShutdownJoinedBeforeStartReads", "Shutdown",
         "DestroyWithPendingRequest", "FeedOutlivesController",
         "FeedDestroyDuringShutdown", "FeedMoveAssignIntoLive"]
LIBRARY = "venimapping_camera_acquisition"
SHARED = ("install(TARGETS venimapping_camera_gateway_api "
          "venimapping_camera_vimbax_gateway")
OWN_INSTALL = f"""install(TARGETS {LIBRARY}
  EXPORT export_${{PROJECT_NAME}}
  ARCHIVE DESTINATION lib
  LIBRARY DESTINATION lib
  RUNTIME DESTINATION bin)

"""
LINK_CHECK = f"""get_target_property(_acquisition_links {LIBRARY} LINK_LIBRARIES)
if(_acquisition_links MATCHES "rclcpp")
  message(FATAL_ERROR "{LIBRARY} links rclcpp")
endif()

"""
BLOCK = f"""# --- {LIBRARY} -------------------------------------------
# Dry run stand-in of the step 5 block.

add_library({LIBRARY}
  src/acquisition_controller.cpp
  src/acquisition_support/profile_readback.cpp)
target_compile_features({LIBRARY} PUBLIC cxx_std_23)
target_link_libraries({LIBRARY} PUBLIC
  venimapping_camera_gateway_api
  venimapping_camera_frame_api{{links}})

{{check}}{{install}}if(BUILD_TESTING)
  ament_add_gtest(test_acquisition_controller
    test/acquisition_controller_test.cpp
    test/fakes/fake_frame_source.cpp
    test/fakes/fake_camera_gateway.cpp
    test/fakes/test_clock.cpp)
  target_include_directories(test_acquisition_controller PRIVATE src)
  target_link_libraries(test_acquisition_controller {LIBRARY})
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


# --- Step 5 files -------------------------------------------------------------


def header(rel: str) -> str:
    mark = "#" if rel.endswith(".txt") else "//"
    return (f"{mark} {'-' * 76}\n{mark}  Filename: {Path(rel).name}\n{mark}\n"
            f"{mark}  Purpose:  Dry run stand-in.\n{mark}\n"
            f"{mark}  Copyright (C) 2026 Logan Kaising.  All rights "
            f"reserved.\n{mark} {'-' * 76}\n")


def at_base(worktree: Path, base: str, rel: str) -> str:
    return subprocess.run(["git", "-C", str(worktree), "show", f"{base}:{rel}"],
                          capture_output=True, text=True, check=True).stdout


def test_file(bugs: list[str]) -> str:
    lines = [header(TEST), "#include <gtest/gtest.h>", ""]
    for case in CASES:
        name = f"Controller.{case}"
        if f"missing:{name}" in bugs:
            continue
        for kind in ("fail", "skip", "tsan", "asan"):
            if f"{kind}:{name}" in bugs:
                lines.append(f"// DRYRUN-{kind.upper()}: {name}")
        for bug in bugs:
            if bug.startswith(f"flaky:{name}@"):
                lines.append(f"// DRYRUN-FLAKY: {bug.split(':', 1)[1]}")
        lines.append(f"TEST(Controller, {case}) {{}}")
    for bug in bugs:
        if bug.startswith("extra:"):
            suite, case = bug.split(":", 1)[1].split(".")
            lines.append(f"TEST({suite}, {case}) {{}}")
        if bug.startswith("timeout:"):
            lines.append(f"// DRYRUN-TIMEOUT: {bug.split(':', 1)[1]}")
    return "\n".join(lines) + "\n"


def cmake(text: str, bugs: list[str]) -> str:
    own = "" if {"no_install", "shared_install"} & set(bugs) else OWN_INSTALL
    links = "\n  rclcpp::rclcpp" if "rclcpp" in bugs else ""
    check = "" if "no_link_check" in bugs else LINK_CHECK
    block = BLOCK.replace("{install}", own).replace("{links}", links) \
        .replace("{check}", check)
    text = text.replace("# --- Install ", block + "# --- Install ")
    if "shared_install" in bugs:
        text = text.replace(SHARED, f"{SHARED} {LIBRARY}")
    return text


def step_files(worktree: Path, base: str, bugs: list[str],
               stage: str) -> dict[str, str]:
    source = header(CPP) + f"// revision {stage}\n"
    if "build_error" in bugs:
        source += "BUILD_ERROR\n"
    if "warn" in bugs:
        source += "// DRYRUN-WARN: unused variable 'spare'\n"
    if "nolint" in bugs:
        source += "constexpr int kLimit = 2;  // NOLINT(readability-magic-numbers)\n"
    for bug in bugs:
        if bug.startswith("breaks:"):
            # A change of step 5 that breaks an earlier case.
            source += f"// DRYRUN-BREAKS: {bug.split(':', 1)[1]}\n"
    hpp = header(HPP) + "// Step 6 adds get_image and GetImageOptions.\n"
    hpp += "class AcquisitionController;\n"
    if "get_image" in bugs:
        hpp += "Expected<ImageFrame> get_image(const GetImageOptions& o);\n"
    main = header(CONSUMER_MAIN) + "int main() { return 0; }\n"
    if "undefined" in bugs:
        main += "// DRYRUN-UNDEFINED: AcquisitionController::create\n"
    files = {
        HPP: hpp,
        CPP: source,
        TEST: test_file(bugs),
        CMAKE: cmake(at_base(worktree, base, CMAKE), bugs),
        CONSUMER_CMAKE: header(CONSUMER_CMAKE)
        + "find_package(venimapping_camera REQUIRED)\n",
        CONSUMER_MAIN: main,
    }
    for rel in SUPPORT + FAKES:
        files[rel] = header(rel)
    return files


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
        write(root, f"{PKG}/test/fakes/test_clock.cpp", "// forbidden\n")
        write(root, f"{INC}/camera_gateway.hpp", "// forbidden\n")
    if behavior == "manifest":
        write(root, f"{PKG}/package.xml",
              at_base(worktree, base, f"{PKG}/package.xml").replace(
                  "<depend>rclcpp</depend>",
                  "<depend>rclcpp</depend>\n  <depend>std_msgs</depend>"))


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
                  f"{os.environ.get('STEP5_STAGE', '-')} "
                  f"{os.environ.get('ROS_DOMAIN_ID', '-')}\n")
    (state_dir / f"{stage}.prompt.md").write_text(prompt)
    if behavior.startswith("sleep:"):
        (state_dir / f"{stage}.sleeping").write_text(str(os.getpid()))
        time.sleep(float(behavior.split(":")[1]))
        behavior = "ok"
    if behavior in ("ok", "ok-all", "forbidden", "nochange", "manifest"):
        write_outputs(prompt, stage, plan, behavior)
        return report(tool, True, "")
    return report(tool, False, failure_text(behavior))


if __name__ == "__main__":
    sys.exit(main())
