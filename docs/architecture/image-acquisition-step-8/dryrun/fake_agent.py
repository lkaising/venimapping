#!/usr/bin/env python3
# ------------------------------------------------------------------------------
#  Filename: fake_agent.py
#
#  Purpose:  Stands in for codex, claude, and agy (gemini) during Step 8 dry
#            runs. Records exact CLI arguments, verifies mechanical blind
#            review isolation (including absence of distinguishable canary
#            artifacts in visible repo/history), and replays scenario actions.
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

STATE = Path(os.environ["HARNESS_FAKE_STATE"])
STAGE = os.environ.get("STEP8_STAGE", "unknown")
OUT_REL = "docs/architecture/image-acquisition-step-8/output"
PROBE_CPP = "src/venimapping_camera/probes/camera_feed_probe.cpp"
CMAKE = "src/venimapping_camera/CMakeLists.txt"
CANARY = "CANARY-" + "CODEX-" + "BLIND-ISOLATION-999"


def log(name: str, text: str) -> None:
    with open(STATE / name, "a", encoding="utf-8") as fh:
        fh.write(text + "\n")


def emit_tool_output(tool: str, ok: bool = True, detail: str = "done") -> int:
    if tool == "claude":
        payload = {
            "type": "result",
            "subtype": "success" if ok else "error",
            "is_error": not ok,
            "result": detail,
        }
        print(json.dumps(payload))
        return 0 if ok else 1
    if tool == "gemini":
        payload = {
            "status": "SUCCESS" if ok else "ERROR",
            "response": detail if ok else "",
            "error": "" if ok else detail,
        }
        print(json.dumps(payload))
        return 0 if ok else 1
    # codex
    if ok:
        print(json.dumps({"type": "turn.completed"}))
        return 0
    print(json.dumps({"type": "error", "message": detail}))
    return 1


def parse_prompt_meta(prompt: str) -> dict[str, str]:
    meta: dict[str, str] = {}
    for key, label in (
        ("worktree", "- Worktree (read only):"),
        ("snapshot", "- Product snapshot commit:"),
        ("out_root", "- Output root:"),
        ("kind", "- Kind:"),
    ):
        for line in prompt.splitlines():
            if line.startswith(label):
                meta[key] = line.split(":", 1)[1].strip()
                break
    return meta


def verify_blind_isolation(tool: str, argv: list[str], meta: dict[str, str]) -> None:
    """Checks that blind reviews cannot see prior review artifacts or worktree."""
    visible = Path(meta.get("worktree", ""))
    leaks: list[str] = []
    if not visible.is_dir():
        leaks.append(f"visible worktree missing: {visible}")
    else:
        for prior in ("review-codex.md", "review-codex.json", "review-claude.md", "review-claude.json"):
            if (visible / OUT_REL / prior).exists():
                leaks.append(f"prior file visible in snapshot repo: {prior}")
        # Check git history of visible snapshot repo for canary or prior reviews.
        hist = subprocess.run(
            ["git", "-C", str(visible), "log", "--all", "--name-only", "--oneline"],
            capture_output=True,
            text=True,
            check=False,
        )
        if f"{OUT_REL}/review-codex" in hist.stdout or f"{OUT_REL}/review-claude" in hist.stdout:
            leaks.append("prior review commit reachable in snapshot git log")
        grep = subprocess.run(
            ["git", "-C", str(visible), "grep", CANARY],
            capture_output=True,
            text=True,
            check=False,
        )
        if grep.returncode == 0:
            leaks.append("canary text found via git grep in snapshot repo")
    if tool == "claude":
        joined = " ".join(argv)
        if f"Read(/{visible}/**)" not in joined:
            leaks.append(f"claude allowedTools missing snapshot read root {visible}")
        # Must NOT allow reading the real worktree directory directly.
        real_work = os.environ.get("HARNESS_REAL_WORKTREE", "")
        if real_work and f"Read(/{real_work}/**)" in joined:
            leaks.append(f"claude allowedTools leaked real worktree {real_work}")
    elif tool == "gemini":
        if "--settings" in argv:
            raw = argv[argv.index("--settings") + 1]
            settings = json.loads(raw)
            deny = (settings.get("permissions") or {}).get("deny") or []
            real_work = os.environ.get("HARNESS_REAL_WORKTREE", "")
            if real_work and f"read_file({real_work})" not in deny:
                leaks.append("gemini deny rules missing real worktree")
    rec = {
        "stage": STAGE,
        "tool": tool,
        "visible_worktree": str(visible),
        "snapshot": meta.get("snapshot", ""),
        "leaks": leaks,
    }
    log("blind_checks.jsonl", json.dumps(rec))


def next_action(stage_id: str) -> str:
    path = STATE / "scenario.json"
    data = json.loads(path.read_text())
    stages = data.get("stages") or {}
    cfg = stages.get(stage_id)
    if not isinstance(cfg, dict):
        return "ok"
    attempts = cfg.get("attempts")
    if isinstance(attempts, list) and attempts:
        action = str(attempts.pop(0))
        path.write_text(json.dumps(data, indent=2))
        return action
    return str(cfg.get("default", "ok"))


def write_probe_and_cmake(out_dir: Path, worktree: Path, version: str = "v1") -> None:
    probe_dst = out_dir / PROBE_CPP
    probe_dst.parent.mkdir(parents=True, exist_ok=True)
    probe_dst.write_text(
        f"// camera_feed_probe {version}\n"
        "#include <iostream>\n"
        "#include <string>\n"
        f"constexpr const char* kProbeVersion = \"{version}\";\n"
        "int main() { return kProbeVersion[0] == '\\0' ? 1 : 0; }\n",
        encoding="utf-8",
    )
    cmake_src = worktree / CMAKE
    cmake_dst = out_dir / CMAKE
    cmake_dst.parent.mkdir(parents=True, exist_ok=True)
    base = cmake_src.read_text(encoding="utf-8")
    if "add_executable(camera_feed_probe" not in base:
        addition = (
            "\n# --- camera_feed_probe (temporary step 8) ---\n"
            "add_executable(camera_feed_probe probes/camera_feed_probe.cpp)\n"
            "target_include_directories(camera_feed_probe PRIVATE src)\n"
            "target_link_libraries(camera_feed_probe PRIVATE\n"
            "  venimapping_camera_acquisition\n"
            "  venimapping_camera_vimbax_gateway\n"
            "  venimapping_camera_vimbax_frame_source\n"
            "  rclcpp::rclcpp)\n"
            "install(TARGETS camera_feed_probe DESTINATION lib/${PROJECT_NAME})\n"
        )
        base = base.replace("ament_package()", addition + "\nament_package()")
    cmake_dst.write_text(base, encoding="utf-8")


def write_review(out_dir: Path, md_rel: str, json_rel: str, findings: list[dict], extra_md: str = "") -> None:
    md_path = out_dir / md_rel
    json_path = out_dir / json_rel
    md_path.parent.mkdir(parents=True, exist_ok=True)
    lines = [f"# Review ({STAGE})", ""]
    if extra_md:
        lines.extend([extra_md, ""])
    if not findings:
        lines.append("No findings.")
    else:
        for f in findings:
            lines.append(f"- {f['id']} ({f['severity']}): {f['summary']}")
    md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    json_path.write_text(json.dumps({"findings": findings}, indent=2) + "\n", encoding="utf-8")


def collect_group_findings(worktree: Path, filenames: list[str]) -> list[dict]:
    items = []
    for name in filenames:
        p = worktree / OUT_REL / name
        if p.is_file():
            data = json.loads(p.read_text())
            items.extend(data.get("findings") or [])
    return items


def main() -> int:
    tool = sys.argv[1]
    argv = sys.argv[2:]
    if tool == "gemini" and argv[:1] == ["usage"]:
        print("Gemini 4\tDaily\t100%\t2099-01-01T00:00:00Z")
        return 0

    prompt = sys.stdin.read() if not sys.stdin.isatty() else ""
    meta = parse_prompt_meta(prompt)
    out_dir = Path(meta.get("out_root") or os.getcwd())
    worktree = Path(meta.get("worktree") or os.getcwd())
    kind = meta.get("kind", "")

    log(
        "agents.jsonl",
        json.dumps(
            {
                "stage": STAGE,
                "kind": kind,
                "tool": tool,
                "account": os.environ.get("CLAUDE_CONFIG_DIR", "personal"),
                "argv": argv,
                "snapshot": meta.get("snapshot", ""),
            }
        ),
    )

    if kind in ("review-codex", "review-claude", "review-gemini"):
        verify_blind_isolation(tool, argv, meta)

    action = next_action(STAGE)

    if action.startswith("sleep:"):
        secs = float(action.split(":", 1)[1])
        (STATE / f"{STAGE}.sleeping").write_text(str(os.getpid()))
        time.sleep(secs)
        return 0
    if action == "quota":
        return emit_tool_output(tool, ok=False, detail="usage_limit_reached try again later")
    if action == "transient":
        return emit_tool_output(tool, ok=False, detail="503 service unavailable overloaded")

    if kind == "implement":
        write_probe_and_cmake(out_dir, worktree, version="impl")
        notes = out_dir / OUT_REL / "implement-notes.md"
        notes.parent.mkdir(parents=True, exist_ok=True)
        if action == "malformed_output":
            notes.write_text("too short")
        elif action == "forbidden_edit":
            bad = out_dir / "src/venimapping_camera/src/acquisition_controller.cpp"
            bad.parent.mkdir(parents=True, exist_ok=True)
            bad.write_text("// forbidden edit\n")
            notes.write_text(
                "Implemented modes: bringup, feed, load, get_image, rtt, stamps, wedge.\n"
                + ("Details of architecture and JSON output contract. " * 10)
            )
        elif action == "bad_cmake":
            cmake_path = out_dir / CMAKE
            cmake_path.write_text(
                cmake_path.read_text() + "\nfind_package(ament_index_cpp REQUIRED)\n"
            )
            notes.write_text(
                "Implemented modes: bringup, feed, load, get_image, rtt, stamps, wedge.\n"
                + ("Details of architecture and JSON output contract. " * 10)
            )
        else:
            notes.write_text(
                "# Step 8 Implementation Notes\n\n"
                "Implemented all seven modes: bringup, feed, load, get_image, rtt, stamps, and wedge.\n"
                "Uses one rclcpp::Node and one SingleThreadedExecutor with strict Design section 6 order.\n"
                "Emits raw unrounded schema_version 1 JSON output for all automated modes.\n"
                "Verified offline invalid-mode exit cleanly without starting any driver.\n"
            )
        return emit_tool_output(tool, ok=True)

    if kind in ("review-codex", "review-claude", "review-gemini"):
        prefix = {"review-codex": "x", "review-claude": "c", "review-gemini": "g"}[kind]
        md_rel = f"{OUT_REL}/{kind}.md"
        json_rel = f"{OUT_REL}/{kind}.json"
        if action == "malformed_output":
            (out_dir / md_rel).parent.mkdir(parents=True, exist_ok=True)
            (out_dir / md_rel).write_text("broken review")
            (out_dir / json_rel).write_text("{invalid json")
            return emit_tool_output(tool, ok=True)
        findings = []
        if action == "findings":
            findings = [
                {
                    "id": f"{prefix}1",
                    "severity": "major",
                    "file": PROBE_CPP,
                    "line": 4,
                    "summary": f"Sample {kind} finding",
                    "detail": f"Check shutdown guard in {PROBE_CPP}",
                }
            ]
        extra = CANARY if kind == "review-codex" else ""
        write_review(out_dir, md_rel, json_rel, findings, extra_md=extra)
        return emit_tool_output(tool, ok=True)

    if kind == "fix":
        findings = collect_group_findings(
            worktree, ["review-codex.json", "review-claude.json", "review-gemini.json"]
        )
        fixes_path = out_dir / OUT_REL / "fixes.md"
        fixes_path.parent.mkdir(parents=True, exist_ok=True)
        if action == "unresolved_major":
            lines = ["# Initial Review Fixes", ""]
            for f in findings:
                lines.append(f"- {f['id']} | deferred | cannot finish this major item now")
            fixes_path.write_text("\n".join(lines) + "\n")
            return emit_tool_output(tool, ok=True)
        write_probe_and_cmake(out_dir, worktree, version="fixed")
        lines = ["# Initial Review Fixes", ""]
        for f in findings:
            lines.append(
                f"- {f['id']} | fixed | Updated camera_feed_probe.cpp to resolve {f['summary']}"
            )
        fixes_path.write_text("\n".join(lines) + "\n")
        return emit_tool_output(tool, ok=True)

    if kind == "verify-review":
        findings = []
        if action == "findings":
            findings = [
                {
                    "id": "v1",
                    "severity": "major",
                    "file": PROBE_CPP,
                    "line": 4,
                    "summary": "Verification review found edge case",
                    "detail": "Tighten warm drain check in camera_feed_probe.cpp",
                }
            ]
        write_review(
            out_dir, f"{OUT_REL}/verify-review.md", f"{OUT_REL}/verify-review.json", findings
        )
        return emit_tool_output(tool, ok=True)

    if kind == "verify-fix":
        findings = collect_group_findings(worktree, ["verify-review.json"])
        vfix_path = out_dir / OUT_REL / "verify-fixes.md"
        vfix_path.parent.mkdir(parents=True, exist_ok=True)
        if action == "unresolved_major":
            lines = ["# Verification Fixes", ""]
            for f in findings:
                lines.append(f"- {f['id']} | not_fixed | left unresolved intentionally")
            vfix_path.write_text("\n".join(lines) + "\n")
            return emit_tool_output(tool, ok=True)
        write_probe_and_cmake(out_dir, worktree, version="verify-fixed")
        lines = ["# Verification Fixes", ""]
        for f in findings:
            lines.append(
                f"- {f['id']} | fixed | Resolved verification finding in camera_feed_probe.cpp"
            )
        vfix_path.write_text("\n".join(lines) + "\n")
        return emit_tool_output(tool, ok=True)

    if kind in ("repair", "hw-repair"):
        note = out_dir / OUT_REL / "repairs" / f"{STAGE}.md"
        note.parent.mkdir(parents=True, exist_ok=True)
        note.write_text(
            f"# Repair {STAGE}\n\n"
            f"Root cause diagnosed for action {action}. Applied the scoped fix "
            f"inside src/venimapping_camera/probes/camera_feed_probe.cpp.\n"
        )
        if action == "no_change":
            return emit_tool_output(tool, ok=True)
        probe_dst = out_dir / PROBE_CPP
        probe_dst.parent.mkdir(parents=True, exist_ok=True)
        cur = (worktree / PROBE_CPP).read_text(encoding="utf-8")
        if action == "include_only_edit":
            # Remove one unused include strictly (non-semantic cleanup).
            updated = cur.replace("#include <string>\n", "")
            if updated == cur:
                updated = "#include <cstdint>\n" + cur
            probe_dst.write_text(updated, encoding="utf-8")
        else:
            probe_dst.write_text(
                cur + f"inline int repair_marker_{STAGE.replace('-', '_')}() {{ return 1; }}\n",
                encoding="utf-8",
            )
        return emit_tool_output(tool, ok=True)

    if kind == "late-review":
        findings = []
        if action == "findings":
            findings = [
                {
                    "id": "r1",
                    "severity": "major",
                    "file": PROBE_CPP,
                    "line": 5,
                    "summary": "Late change introduced a defect",
                    "detail": "Follow-up correction required before proceeding",
                }
            ]
        write_review(
            out_dir,
            f"{OUT_REL}/late-reviews/{STAGE}.md",
            f"{OUT_REL}/late-reviews/{STAGE}.json",
            findings,
        )
        return emit_tool_output(tool, ok=True)

    return emit_tool_output(tool, ok=True)


if __name__ == "__main__":
    sys.exit(main())
