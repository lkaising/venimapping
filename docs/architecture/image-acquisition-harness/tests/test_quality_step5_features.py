# ------------------------------------------------------------------------------
#  Filename: test_quality_step5_features.py
#
#  Purpose:  Unit tests of the step 5 upgrades to the shared quality module
#            (items 8.1 to 8.4): combined TSan + ASan sanitize stage, env
#            injection, preflight, and report rendering; check_no_ros,
#            check_consumer, check_header_scope, multi-target check_repeat,
#            and Q7 dict rules for enums and top-level symbols; Q10 bare src
#            and multi-test library blocks; and Q8 multi-file strength_files,
#            dict frozen_constants, and helper-aware call-multiplicity
#            assertion counting. No test runs clang, cmake, or colcon.
#
#  Usage:    PYTHONDONTWRITEBYTECODE=1 python3 -m pytest -p no:cacheprovider
#            docs/architecture/image-acquisition-harness/tests
#
#  Copyright (C) 2026 Logan Kaising.  All rights reserved.
# ------------------------------------------------------------------------------

from __future__ import annotations

import dataclasses
import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from test_quality import CFG, ROOT, STEP23, STEP4

from core import build
from core.build import Shell
from quality import checks, report, stages


def make_ctx(tmp_path: Path, cfg=CFG, **values) -> checks.Context:
    ctx = checks.Context(
        worktree=tmp_path,
        base="HEAD",
        shell=Shell(
            {"PATH": "/usr/bin:/bin"}, tmp_path / "logs", tmp_path / "logs" / "commands.log"
        ),
        log_dir=tmp_path / "logs",
        colcon=["colcon"],
        timeout_s=60,
        run_dir=tmp_path / "run",
        baseline=[],
        prefix=["setarch", "x86_64", "-R"],
        clang=["clang++-20"],
        cfg=cfg,
        settings={},
    )
    ctx.run_dir.mkdir(parents=True, exist_ok=True)
    for key, value in values.items():
        setattr(ctx, key, value)
    return ctx


def make_sanitize_cfg(**overrides):
    return dataclasses.replace(
        CFG,
        round_parts=[*CFG.round_parts, "sanitize"],
        sanitizers=("thread", "address"),
        sanitize_env={
            "thread": {
                "TSAN_OPTIONS": "detect_deadlocks=1:second_deadlock_stack=1:halt_on_error=1"
            },
            "address": {"ASAN_OPTIONS": "detect_leaks=1:strict_string_checks=1"},
        },
        sanitize_checks=[
            ("tsan", checks.check_tsan, True),
            ("asan", checks.check_asan, True),
        ],
        sanitize_targets=["test_a", "test_b"],
        sanitize_cases=["Suite.One", "Suite.Two"],
        **overrides,
    )


def make_fake_run(tmp_path: Path, env: dict[str, str], settings: dict, stages_list=None):
    all_stages = list(stages_list or [])
    events: list[str] = []

    class FakeRun:
        worktree = tmp_path
        run_dir = tmp_path / "run"
        state = {
            "base_commit": "a" * 40,
            "stages": {s["id"]: s for s in all_stages},
            "repairs": {},
        }
        step = SimpleNamespace(kinds={})
        env_cache = None

        def __init__(self) -> None:
            self.settings = settings
            self.events = events
            self.repo = SimpleNamespace(
                git=lambda *a: "",
                head=lambda: "b" * 40,
            )

        def env(self) -> dict[str, str]:
            return dict(env)

        def log_dir(self, stage: dict, attempt: dict, out_dir: Path) -> Path:
            folder = out_dir / "logs" / stage["id"]
            folder.mkdir(parents=True, exist_ok=True)
            return folder

        def stages(self) -> list[dict]:
            return all_stages

        def event(self, text: str) -> None:
            events.append(text)

    run = FakeRun()
    run.run_dir.mkdir(parents=True, exist_ok=True)
    return run


# --- 8.1: Combined TSan + ASan sanitize stage ---------------------------------


def test_check_tsan_and_asan_inject_env_without_mutating_shell_and_use_distinct_folders(
    tmp_path: Path, monkeypatch
) -> None:
    cfg = make_sanitize_cfg()
    ctx = make_ctx(
        tmp_path,
        cfg=cfg,
        settings={
            "sanitize": {
                "env": {
                    "address": {
                        "ASAN_OPTIONS": "detect_leaks=1:strict_string_checks=1:halt_on_error=1"
                    }
                }
            }
        },
    )
    original_env = dict(ctx.shell.env)
    seen_envs: dict[str, dict[str, str]] = {}

    monkeypatch.setattr(checks, "missing_tools", lambda env, names: [])

    def fake_sanitizer_test(
        shell, colcon, worktree, folder, package, sanitizer, targets, prefix, timeout_s
    ):
        seen_envs[sanitizer] = dict(shell.env)
        base = folder / "b" / package
        (base / "test_results" / package).mkdir(parents=True, exist_ok=True)
        (base / "ament_cmake_gtest").mkdir(parents=True, exist_ok=True)
        for target in targets:
            (base / "test_results" / package / f"{target}.gtest.xml").write_text(
                f"<{sanitizer}-{target}/>"
            )
            (base / "ament_cmake_gtest" / f"{target}.txt").write_text(
                f"log {sanitizer} {target}"
            )
        return {
            "build_exit": 0,
            "test_exit": 0,
            "cases": {"Suite.One": "passed", "Suite.Two": "passed"},
            "reports": {},
            "fatal": [],
        }

    monkeypatch.setattr(build, "sanitizer_test", fake_sanitizer_test)

    tsan_ok, tsan_detail = checks.check_tsan(ctx)
    asan_ok, asan_detail = checks.check_asan(ctx)

    assert tsan_ok and "ThreadSanitizer, with no report" in tsan_detail
    assert asan_ok and "AddressSanitizer, with no report" in asan_detail
    assert seen_envs["thread"]["TSAN_OPTIONS"] == (
        "detect_deadlocks=1:second_deadlock_stack=1:halt_on_error=1"
    )
    assert "ASAN_OPTIONS" not in seen_envs["thread"]
    assert seen_envs["address"]["ASAN_OPTIONS"] == (
        "detect_leaks=1:strict_string_checks=1:halt_on_error=1"
    )
    assert "TSAN_OPTIONS" not in seen_envs["address"]
    assert ctx.shell.env == original_env
    assert (ctx.log_dir / "gtest-thread" / "test_a.gtest.xml").read_text() == "<thread-test_a/>"
    assert (ctx.log_dir / "gtest-address" / "test_b.txt").read_text() == "log address test_b"
    assert not (ctx.log_dir / "gtest").exists()


def test_check_tsan_keeps_gtest_folder_for_step23_and_handles_empty_prefix(
    tmp_path: Path, monkeypatch
) -> None:
    ctx = make_ctx(tmp_path, cfg=STEP23.CONFIG, prefix=[])
    checked_tools: list[list[str]] = []

    def fake_missing(env, names):
        checked_tools.append(list(names))
        return []

    def fake_sanitizer_test(
        shell, colcon, worktree, folder, package, sanitizer, targets, prefix, timeout_s
    ):
        base = folder / "b" / package / "test_results" / package
        base.mkdir(parents=True, exist_ok=True)
        (base / f"{targets[0]}.gtest.xml").write_text("<xml/>")
        return {
            "build_exit": 0,
            "test_exit": 0,
            "cases": {case: "passed" for case in STEP23.CONFIG.sanitize_cases},
            "reports": {},
            "fatal": [],
        }

    monkeypatch.setattr(checks, "missing_tools", fake_missing)
    monkeypatch.setattr(build, "sanitizer_test", fake_sanitizer_test)

    passed, _ = checks.check_tsan(ctx)
    assert passed
    assert checked_tools == [["colcon"]]
    assert (ctx.log_dir / "gtest" / "test_frame_fanout.gtest.xml").is_file()


@pytest.mark.parametrize(
    ("result", "expected_repairable", "expected_words"),
    [
        (
            {
                "build_exit": 2,
                "test_exit": None,
                "cases": {},
                "reports": {},
                "fatal": [],
            },
            None,
            ["AddressSanitizer build ended with exit 2"],
        ),
        (
            {
                "build_exit": 0,
                "test_exit": 1,
                "cases": {},
                "reports": {},
                "fatal": ["FATAL: LeakSanitizer: ptrace failed"],
            },
            False,
            ["AddressSanitizer run cannot start", "FATAL: LeakSanitizer"],
        ),
        (
            {
                "build_exit": 0,
                "test_exit": 1,
                "cases": {
                    "Suite.One": "passed",
                    "Suite.Two": "passed",
                    "Stress.Extra": "failed",
                    "pkg.test_b.gtest.missing_result": "failed",
                },
                "reports": {},
                "fatal": [],
            },
            None,
            ["other cases did not pass: Stress.Extra failed", "missing_result"],
        ),
        (
            {
                "build_exit": 0,
                "test_exit": 1,
                "cases": {"Suite.One": "passed", "Suite.Two": "passed"},
                "reports": {
                    "Suite.One": ["ERROR: AddressSanitizer: heap-use-after-free"]
                },
                "fatal": [],
            },
            None,
            ["AddressSanitizer reports in Suite.One", "heap-use-after-free"],
        ),
        (
            {
                "build_exit": 0,
                "test_exit": 1,
                "cases": {"Suite.One": "passed"},
                "reports": {},
                "fatal": [],
                "timeouts": ["test_b"],
            },
            None,
            ["Suite.Two missing", "ctest stopped test_b at its timeout"],
        ),
        (
            {
                "build_exit": 0,
                "test_exit": 1,
                "cases": {"Suite.One": "passed", "Suite.Two": "passed"},
                "reports": {},
                "fatal": [],
            },
            None,
            ["colcon test ended with exit 1 with no AddressSanitizer report"],
        ),
    ],
)
def test_check_sanitizer_strict_failure_rules(
    tmp_path: Path, monkeypatch, result: dict, expected_repairable, expected_words: list[str]
) -> None:
    cfg = make_sanitize_cfg()
    ctx = make_ctx(tmp_path, cfg=cfg)
    monkeypatch.setattr(checks, "missing_tools", lambda env, names: [])
    monkeypatch.setattr(build, "sanitizer_test", lambda *a, **kw: result)

    outcome = checks.check_asan(ctx)
    assert outcome[0] is False
    for word in expected_words:
        assert word in outcome[1]
    if expected_repairable is False:
        assert len(outcome) == 3 and outcome[2] is False
    else:
        assert len(outcome) == 2


def test_sanitize_stage_runs_pre_checks_guard_and_writes_checks_md(
    tmp_path: Path, monkeypatch
) -> None:
    cfg = make_sanitize_cfg(checks_md=True, sort_checks=False, guard_id="no-driver")
    settings = {
        "build": {"colcon": ["colcon"], "timeout_s": 60},
        "interface": {"clang": ["clang++-20"]},
        "sanitize": {"prefix": ["setarch", "x86_64", "-R"]},
        "test_env": {
            "ROS_DOMAIN_ID": "42",
            "ROS_AUTOMATIC_DISCOVERY_RANGE": "LOCALHOST",
        },
        "camera": {"driver_process": "vimbax_camera_node"},
    }
    good_env = {
        "PATH": "/usr/bin:/bin",
        "ROS_DOMAIN_ID": "42",
        "ROS_AUTOMATIC_DISCOVERY_RANGE": "LOCALHOST",
    }

    def fake_tsan(ctx: checks.Context):
        ctx.facts["tsan"] = {"cases": {"Suite.One": "passed"}, "reports": {}, "fatal": []}
        return True, "tsan clean"

    def fake_asan(ctx: checks.Context):
        ctx.facts["asan"] = {
            "cases": {"Suite.One": "passed"},
            "reports": {"Suite.One": ["ERROR: AddressSanitizer: leak"]},
            "fatal": [],
        }
        return False, "AddressSanitizer reports in Suite.One"

    cfg = dataclasses.replace(
        cfg,
        sanitize_checks=[("tsan", fake_tsan, True), ("asan", fake_asan, True)],
    )
    earlier = [
        {
            "id": "r1-audit",
            "kind": "r1-audit",
            "status": "done",
            "commit": "1" * 40,
            "result": {},
            "attempts": [{"start_commit": "2" * 40}],
        },
        {
            "id": "r1-check-1",
            "kind": "r1-check",
            "status": "done",
            "commit": "3" * 40,
            "result": {"passed": True},
            "attempts": [],
        },
    ]
    run = make_fake_run(tmp_path, good_env, settings, earlier)
    guard_calls: list[str] = []
    monkeypatch.setattr(
        build, "driver_guard", lambda s: lambda: (guard_calls.append("checked"), "")[1]
    )

    stage = {"id": "r1-sanitize-1", "kind": "r1-sanitize"}
    attempt = {"log_dir": "logs/r1-sanitize-1"}
    stages.sanitize_stage(cfg, run, stage, attempt, tmp_path)

    res = attempt["result"]
    assert not res["passed"] and res["repairable"] is True
    assert [c["id"] for c in res["checks"]] == ["Q15", "tsan", "asan", "no-driver"]
    assert len(guard_calls) == 2
    assert res["tsan"] == {"cases": {"Suite.One": "passed"}, "reports": {}, "fatal": []}
    assert "Suite.One" in res["asan"]["reports"]
    assert res["last_passing_commit"] == "3" * 40
    assert res["round_start_commit"] == "2" * 40
    checks_md = (tmp_path / "logs" / "r1-sanitize-1" / "checks.md").read_text()
    assert "## tsan: PASS" in checks_md and "## asan: FAIL" in checks_md

    # Pre-check failure stops early before guard and sanitizers.
    bad_env_run = make_fake_run(tmp_path, {"ROS_DOMAIN_ID": "0"}, settings, earlier)
    guard_calls.clear()
    attempt_bad = {"log_dir": "logs/r1-sanitize-2"}
    stages.sanitize_stage(
        cfg, bad_env_run, {"id": "r1-sanitize-2", "kind": "r1-sanitize"}, attempt_bad, tmp_path
    )
    assert not attempt_bad["result"]["passed"]
    assert attempt_bad["result"]["repairable"] is False
    assert [c["id"] for c in attempt_bad["result"]["checks"]] == ["Q15"]
    assert guard_calls == []

    # Pre-guard driver failure stops non-repairably before sanitizers.
    monkeypatch.setattr(
        build, "driver_guard", lambda s: lambda: "a vimbax_camera_node process runs: [99]"
    )
    attempt_drv = {"log_dir": "logs/r1-sanitize-3"}
    stages.sanitize_stage(
        cfg, run, {"id": "r1-sanitize-3", "kind": "r1-sanitize"}, attempt_drv, tmp_path
    )
    assert not attempt_drv["result"]["passed"]
    assert attempt_drv["result"]["repairable"] is False
    assert [c["id"] for c in attempt_drv["result"]["checks"]] == ["Q15", "no-driver"]
    assert "before the sanitizer runs" in attempt_drv["result"]["detail"]


def test_sanitize_wiring_preflight_hints_and_build_model_false(
    tmp_path: Path, monkeypatch
) -> None:
    cfg = make_sanitize_cfg(
        build_model=False,
        strength_file="",
        strength_files=["src/venimapping_camera/test/a_test.cpp"],
        complexity_groups={"tests": ["src/venimapping_camera/test/a_test.cpp"]},
        no_ros_library="venimapping_camera_acquisition",
        consumer_project="src/venimapping_camera/test/installed_consumer",
    )
    step = stages.make_step(cfg)

    assert "r1-sanitize" in step.pipeline and "r2-sanitize" in step.pipeline
    assert step.sanitizers == ["thread", "address"]
    assert "-sanitize" in stages.PASSING_FAMILY
    san = step.kinds["r1-sanitize"]
    assert san["repair_limit"] == "max_sanitize_repairs"
    assert san["repair_counter"] == "r1-sanitize"
    assert san["commit"] == "test(step4-quality): record the round 1 sanitizer run ({id})"
    assert step.repairs["r1-sanitize"] == [
        "r1-fix-repair",
        "r1-check",
        "r1-tidy-gate",
        "r1-includes-gate",
        "r1-sanitize",
    ]
    # Preflight has standalone strength_item instead of model_item when build_model=False.
    item_funcs = [
        item.func if hasattr(item, "func") else item for item in step.preflight_items
    ]
    assert stages.strength_item in item_funcs
    assert stages.model_item not in item_funcs
    assert stages.complexity_item in item_funcs

    # preflight_context always creates Shell even with build_model=False.
    fake_check = SimpleNamespace(
        worktree=tmp_path,
        env={"PATH": "/usr/bin:/bin"},
        settings={
            "build": {"colcon": ["colcon"]},
            "interface": {"clang": ["clang++-20"]},
            "tidy": {"command": [str(tmp_path / "tidy.sh")]},
            "includes": {"command": [str(tmp_path / "inc.sh")]},
        },
        items=[],
    )
    fake_check.item = lambda ok, name, detail="": fake_check.items.append((ok, name, detail))
    ctx = stages.preflight_context(cfg, fake_check, tmp_path / "pf")
    assert isinstance(ctx.shell, Shell)

    # tools_item requires both setarch and cmake when sanitize + strength_files/no_ros are set.
    (tmp_path / "tidy.sh").write_text("")
    (tmp_path / "inc.sh").write_text("")
    probed: list[str] = []
    monkeypatch.setattr(
        stages.shutil,
        "which",
        lambda name, path=None: (probed.append(name), f"/usr/bin/{name}")[1],
    )
    stages.tools_item(cfg, fake_check, tmp_path / "pf")
    assert "setarch" in probed and "cmake" in probed
    assert fake_check.items[-1][0] is True

    # FAILURE_HINTS includes AddressSanitizer / LeakSanitizer startup guidance.
    hint_keys = [key for key, _ in stages.FAILURE_HINTS]
    assert any("AddressSanitizer" in key for key in hint_keys)
    assert any("LeakSanitizer" in key for key in hint_keys)


def test_report_renders_sanitizers_section_and_final_state(tmp_path: Path) -> None:
    cfg = make_sanitize_cfg(rounds=(1,), rotation={1: CFG.rotation[1]})
    step = stages.make_step(cfg)
    san_stage = {
        "id": "r1-sanitize-1",
        "kind": "r1-sanitize",
        "status": "done",
        "commit": "c" * 40,
        "attempts": [{"n": 1, "started": 100.0, "ended": 142.0}],
        "result": {
            "passed": True,
            "detail": "each check passed",
            "checks": [
                {"id": "Q15", "passed": True, "detail": "domain 42"},
                {"id": "tsan", "passed": True, "detail": "52 cases passed under ThreadSanitizer"},
                {"id": "asan", "passed": True, "detail": "52 cases passed under AddressSanitizer"},
            ],
        },
    }
    all_stages = [
        {"id": "baseline", "kind": "baseline", "status": "done", "result": {"passed": True}, "attempts": []},
        {"id": "r1-audit", "kind": "r1-audit", "status": "done", "tool": "codex", "result": {"findings": []}, "attempts": [{"account": "codex"}]},
        {"id": "r1-fix", "kind": "r1-fix", "status": "skipped", "tool": "claude", "result": {"detail": "no findings"}, "attempts": []},
        san_stage,
    ]
    run = make_fake_run(tmp_path, {}, {}, all_stages)
    run.step = step
    text = report.render(run, cfg)

    assert "### Sanitizers" in text
    assert "### ThreadSanitizer" not in text
    assert "- tsan: PASS. 52 cases passed under ThreadSanitizer" in text
    assert "- asan: PASS. 52 cases passed under AddressSanitizer" in text
    assert "- Time: r1-sanitize-1 attempt 1: 42 s." in text
    final = text.split("## Final state", 1)[1]
    assert "- Sanitizers: r1-sanitize-1 PASS." in final
    assert "  - tsan: PASS. 52 cases passed under ThreadSanitizer" in final
    assert "  - asan: PASS. 52 cases passed under AddressSanitizer" in final


# --- 8.2: no-ros, consumer, header-scope, multi-target repeat, Q7 enums -------


def _setup_no_ros_worktree(tmp_path: Path, lib: str = "venimapping_camera_acquisition") -> Path:
    cmake = tmp_path / "src" / "venimapping_camera" / "CMakeLists.txt"
    cmake.parent.mkdir(parents=True, exist_ok=True)
    cmake.write_text(
        f"# --- {lib} ---\n"
        f"add_library({lib} src/a.cpp)\n"
        f"get_target_property(_libs {lib} LINK_LIBRARIES)\n"
        f"# --- Install ---\n"
    )
    return cmake


def test_check_no_ros_passes_and_ignores_worktree_overlay(tmp_path: Path, monkeypatch) -> None:
    lib = "venimapping_camera_acquisition"
    cmake = _setup_no_ros_worktree(tmp_path, lib)
    cfg = dataclasses.replace(CFG, no_ros_library=lib)
    overlay = tmp_path / "install" / "venimapping_camera"
    overlay.mkdir(parents=True)
    env = {
        "PATH": "/usr/bin:/bin",
        "AMENT_PREFIX_PATH": f"{overlay}:/opt/fake-ros/rclcpp",
    }
    ctx = make_ctx(tmp_path, cfg=cfg)
    ctx.shell.env = env
    monkeypatch.setattr(checks, "missing_tools", lambda e, n: [])
    monkeypatch.setattr(build, "colcon_cmake_args", lambda e: [])

    def fake_run(argv, timeout, cwd=None):
        dump = Path(next(a.split("=", 1)[1] for a in argv if a.startswith("-DHARNESS_LINK_DUMP=")))
        trace = Path(next(a.split("=", 1)[1] for a in argv if a.startswith("--trace-redirect=")))
        build_dir = Path(argv[argv.index("-B") + 1])
        build_dir.mkdir(parents=True, exist_ok=True)
        dump.write_text("venimapping_camera_gateway_api;venimapping_camera_frame_api")
        trace.write_text(
            json.dumps(
                {
                    "file": str(cmake.resolve()),
                    "line": 3,
                    "cmd": "get_target_property",
                    "args": ["_libs", lib, "LINK_LIBRARIES"],
                }
            )
            + "\n"
        )
        # Include the worktree overlay path to verify it does NOT trigger a false ROS failure.
        (build_dir / "compile_commands.json").write_text(
            json.dumps(
                [
                    {
                        "directory": str(build_dir),
                        "output": f"CMakeFiles/{lib}.dir/src/a.cpp.o",
                        "command": f"c++ -I{overlay}/include -I{tmp_path}/src/venimapping_camera/include -c a.cpp",
                    }
                ]
            )
        )
        return 0, "", 0.1

    monkeypatch.setattr(ctx.shell, "run", fake_run)
    passed, detail = checks.check_no_ros(ctx)
    assert passed, detail
    assert "LINK_LIBRARIES" in detail and "no ROS include path" in detail
    assert checks.ros_prefixes(env, tmp_path) == ["/opt/fake-ros/rclcpp", "/opt/ros/"]


@pytest.mark.parametrize(
    ("mode", "expected_word"),
    [
        ("no_trace", "ran no command in the venimapping_camera_acquisition block"),
        ("rclcpp", "with rclcpp"),
        ("ros_include", "ROS include paths: /opt/fake-ros/rclcpp/include"),
        ("configure_fail", "scratch configure of src/venimapping_camera ended with exit 1"),
    ],
)
def test_check_no_ros_failures(tmp_path: Path, monkeypatch, mode: str, expected_word: str) -> None:
    lib = "venimapping_camera_acquisition"
    cmake = _setup_no_ros_worktree(tmp_path, lib)
    cfg = dataclasses.replace(CFG, no_ros_library=lib)
    ctx = make_ctx(tmp_path, cfg=cfg)
    ctx.shell.env = {"PATH": "/usr/bin:/bin", "AMENT_PREFIX_PATH": "/opt/fake-ros/rclcpp"}
    monkeypatch.setattr(checks, "missing_tools", lambda e, n: [])
    monkeypatch.setattr(build, "colcon_cmake_args", lambda e: [])

    def fake_run(argv, timeout, cwd=None):
        dump = Path(next(a.split("=", 1)[1] for a in argv if a.startswith("-DHARNESS_LINK_DUMP=")))
        trace = Path(next(a.split("=", 1)[1] for a in argv if a.startswith("--trace-redirect=")))
        build_dir = Path(argv[argv.index("-B") + 1])
        build_dir.mkdir(parents=True, exist_ok=True)
        if mode == "configure_fail":
            return 1, "CMake Error at CMakeLists.txt:3:\n  bad config\n", 0.1
        dump.write_text(
            "venimapping_camera_gateway_api;rclcpp::rclcpp"
            if mode == "rclcpp"
            else "venimapping_camera_gateway_api"
        )
        if mode != "no_trace":
            trace.write_text(
                json.dumps(
                    {
                        "file": str(cmake),
                        "line": 3,
                        "cmd": "get_target_property",
                        "args": ["_libs", lib, "LINK_LIBRARIES"],
                    }
                )
                + "\n"
            )
        inc = (
            "-isystem /opt/fake-ros/rclcpp/include"
            if mode == "ros_include"
            else f"-I{tmp_path}/src/venimapping_camera/include"
        )
        (build_dir / "compile_commands.json").write_text(
            json.dumps(
                [
                    {
                        "directory": str(build_dir),
                        "output": f"CMakeFiles/{lib}.dir/src/a.cpp.o",
                        "command": f"c++ {inc} -c a.cpp",
                    }
                ]
            )
        )
        return 0, "", 0.1

    monkeypatch.setattr(ctx.shell, "run", fake_run)
    passed, detail = checks.check_no_ros(ctx)
    assert not passed and expected_word in detail


def test_check_consumer_pass_configure_fail_undefined_and_missing_setup(
    tmp_path: Path, monkeypatch
) -> None:
    consumer = "src/venimapping_camera/test/installed_consumer"
    cfg = dataclasses.replace(CFG, consumer_project=consumer)
    ctx = make_ctx(tmp_path, cfg=cfg)
    monkeypatch.setattr(checks, "missing_tools", lambda e, n: [])

    # Missing install/setup.bash
    ok, detail = checks.check_consumer(ctx)
    assert not ok and "setup.bash is missing" in detail

    setup = tmp_path / "install" / "setup.bash"
    setup.parent.mkdir(parents=True)
    setup.write_text("true\n")

    # Pass
    monkeypatch.setattr(
        build,
        "installed_consumer",
        lambda *a: {"configure_exit": 0, "build_exit": 0, "errors": [], "undefined": []},
    )
    ok, detail = checks.check_consumer(ctx)
    assert ok and "no undefined symbol" in detail

    # Configure fail
    monkeypatch.setattr(
        build,
        "installed_consumer",
        lambda *a: {
            "configure_exit": 1,
            "build_exit": None,
            "errors": ["CMake Error: target not found"],
            "undefined": [],
        },
    )
    ok, detail = checks.check_consumer(ctx)
    assert not ok and "target not found" in detail

    # Undefined symbol fail
    monkeypatch.setattr(
        build,
        "installed_consumer",
        lambda *a: {
            "configure_exit": 0,
            "build_exit": 1,
            "errors": ["ld returned 1"],
            "undefined": ["undefined reference to `Foo::bar()'"],
        },
    )
    ok, detail = checks.check_consumer(ctx)
    assert not ok and "undefined reference to" in detail


def test_check_header_scope_ignores_comments_and_strings_and_catches_declaration(
    tmp_path: Path,
) -> None:
    rel = "src/venimapping_camera/include/venimapping_camera/acquisition_controller.hpp"
    cfg = dataclasses.replace(
        CFG,
        header_scope_file=rel,
        forbidden_header_symbols=("get_image", "GetImageOptions"),
    )
    ctx = make_ctx(tmp_path, cfg=cfg)
    path = tmp_path / rel
    path.parent.mkdir(parents=True)
    path.write_text(
        "// Step 6 adds get_image and GetImageOptions.\n"
        "/* Multi-line\n   GetImageOptions */\n"
        'const char* a = "get_image";\n'
        'const char* b = R"(GetImageOptions)";\n'
        "class AcquisitionController {};\n"
    )
    ok, detail = checks.check_header_scope(ctx)
    assert ok and "declares none of get_image, GetImageOptions" in detail

    path.write_text(
        "// comment get_image\n"
        "struct GetImageOptions {};\n"
        "void get_image(const GetImageOptions&);\n"
    )
    ok, detail = checks.check_header_scope(ctx)
    assert not ok
    assert f"{rel}:2 GetImageOptions" in detail
    assert f"{rel}:3 get_image" in detail


def test_multi_target_check_repeat_isolates_folders_and_stops_on_guard(
    tmp_path: Path, monkeypatch
) -> None:
    cfg = dataclasses.replace(
        CFG,
        cases={**CFG.cases, "test_a": ["A.One"], "test_b": ["B.One"]},
        repeat_targets=("test_a", "test_b"),
    )
    ctx = make_ctx(tmp_path, cfg=cfg, settings={"test_repeat_runs": 3})
    kept_dirs: dict[str, Path] = {}

    def fake_repeat(shell, colcon, worktree, package, target, runs, required, timeout, keep, guard):
        kept_dirs[target] = keep
        return {
            "target": target,
            "runs": [{"n": 1, "exit": 0}],
            "wanted": runs,
            "failed_run": None if target == "test_a" else 2,
            "failed_cases": {} if target == "test_a" else {"B.One": "failed"},
            "guard": "",
            "passed": target == "test_a",
        }

    monkeypatch.setattr(build, "repeat_test", fake_repeat)
    ok, detail = checks.check_repeat(ctx)
    assert not ok
    assert "test_b failed in run 2 of 3" in detail and "B.One failed" in detail
    assert kept_dirs["test_a"] == ctx.log_dir / "repeat" / "test_a"
    assert kept_dirs["test_b"] == ctx.log_dir / "repeat" / "test_b"

    # Guard failure aborts immediately and is non-repairable.
    ran_targets: list[str] = []

    def guard_fail(shell, colcon, worktree, package, target, runs, required, timeout, keep, guard):
        ran_targets.append(target)
        return {
            "target": target,
            "runs": [],
            "wanted": runs,
            "failed_run": None,
            "failed_cases": {},
            "guard": "before the first run: driver running",
            "passed": False,
        }

    monkeypatch.setattr(build, "repeat_test", guard_fail)
    ok, detail, repairable = checks.check_repeat(ctx)
    assert not ok and not repairable and ran_targets == ["test_a"]
    assert "driver running" in detail


def test_q7_dict_rules_match_enums_enumerators_top_level_and_error_on_unmatched(
    tmp_path: Path, monkeypatch
) -> None:
    rel = "src/venimapping_camera/test/fakes/fake.hpp"
    entries = [
        {"what": "enum", "qual": "ns::State", "name": "State", "record": "", "namespace": "ns", "hidden": False, "nodiscard": False, "virtual": False, "text": "enum scoped=class base=uint8_t"},
        {"what": "enumerator", "qual": "ns::State::kStopped", "name": "State", "record": "", "namespace": "ns", "hidden": False, "nodiscard": False, "virtual": False, "text": "= []"},
        {"what": "enumerator", "qual": "ns::State::kActive", "name": "State", "record": "", "namespace": "ns", "hidden": False, "nodiscard": False, "virtual": False, "text": "= []"},
        {"what": "function", "qual": "ns::make_err", "name": "make_err", "record": "", "namespace": "ns", "hidden": False, "nodiscard": False, "virtual": False, "kind": "FunctionDecl", "types": ["int"], "qualifiers": "", "flags": [], "attrs": [], "defaults": [], "access": "public"},
        {"what": "var", "qual": "ns::kCode", "name": "kCode", "record": "", "namespace": "ns", "hidden": False, "nodiscard": False, "virtual": False, "text": "VarDecl : int"},
        {"what": "alias", "qual": "ns::Val", "name": "Val", "record": "", "namespace": "ns", "hidden": False, "nodiscard": False, "virtual": False, "text": "= int"},
    ]
    cfg = dataclasses.replace(
        CFG,
        interface={
            rel: {
                "ns::State": {"kStopped"},
                "ns::make_err": "all",
                "ns::kCode": "all",
                "ns::Val": "all",
            }
        },
    )
    ctx = make_ctx(tmp_path, cfg=cfg)
    monkeypatch.setattr(checks, "header_declarations", lambda c, r: (entries, {}, ""))
    monkeypatch.setattr(
        checks, "resolve_types", lambda c, r, e, m: ({("ns", "", "int"): "int"}, "")
    )
    lines, error = checks.frozen_lines(ctx, rel)
    assert error == ""
    assert any("enum ns::State" in line for line in lines)
    assert any("enumerator ns::State::kStopped" in line for line in lines)
    assert not any("kActive" in line for line in lines)
    assert any("ns::make_err" in line for line in lines)
    assert any("ns::kCode" in line for line in lines)
    assert any("ns::Val" in line for line in lines)

    # Unmatched key returns a clear error naming the symbol.
    ctx.cfg = dataclasses.replace(CFG, interface={rel: {"ns::State": "all", "ns::Typo": "all"}})
    lines, error = checks.frozen_lines(ctx, rel)
    assert lines == [] and "ns::Typo" in error


# --- 8.3: Q10 bare src and multi-test library blocks --------------------------


def test_q10_layout_passes_real_step5_block_and_catches_violations() -> None:
    text = (ROOT / STEP4.CMAKE).read_text()
    cfg = dataclasses.replace(
        CFG,
        layout_library="venimapping_camera_acquisition",
        layout_links={
            "venimapping_camera_gateway_api": "gateway_api",
            "venimapping_camera_frame_api": "frame_api",
        },
        layout_test="",
        layout_tests=("test_acquisition_controller", "test_acquisition_controller_stress"),
        layout_test_private_src=(
            "test_acquisition_controller",
            "test_acquisition_controller_stress",
        ),
    )
    assert checks.layout_problems(cfg, text, text) == []

    # Multi-scope include_directories with PUBLIC include + PRIVATE src passes.
    multi_scope = text.replace(
        "target_include_directories(venimapping_camera_acquisition PRIVATE src)",
        "target_include_directories(venimapping_camera_acquisition PUBLIC include PRIVATE src)",
    )
    assert checks.layout_problems(cfg, text, multi_scope) == []

    # PUBLIC src fails.
    public_src = text.replace(
        "target_include_directories(venimapping_camera_acquisition PRIVATE src)",
        "target_include_directories(venimapping_camera_acquisition PUBLIC src)",
    )
    probs = checks.layout_problems(cfg, text, public_src)
    assert any("PRIVATE include path" in p for p in probs)

    # Moving a test target outside if(BUILD_TESTING) fails.
    block = checks.block_range(text, "venimapping_camera_acquisition")
    assert block is not None
    lines = text.splitlines(keepends=True)
    changed = False
    for index in range(block[0], min(block[1], len(lines))):
        if lines[index].strip() == "if(BUILD_TESTING)":
            lines[index] = lines[index].replace("if(BUILD_TESTING)", "if(TRUE)", 1)
            changed = True
            break
    assert changed
    outside_guard = "".join(lines)
    probs = checks.layout_problems(cfg, text, outside_guard)
    assert any("test_acquisition_controller" in p and "BUILD_TESTING" in p for p in probs)
    assert any("test_acquisition_controller_stress" in p and "BUILD_TESTING" in p for p in probs)

    # Dropping PRIVATE src from a stress test target fails.
    no_test_src = text.replace(
        "  target_include_directories(test_acquisition_controller_stress PRIVATE src)\n",
        "",
    )
    probs = checks.layout_problems(cfg, text, no_test_src)
    assert any(
        "test_acquisition_controller_stress has no src/ on its PRIVATE include path" in p
        for p in probs
    )


# --- 8.4: Q8 multi-file strength_files & helper-aware assertion counting ------


def test_multi_file_frozen_constants_header_flags_and_duplicate_rejection(
    tmp_path: Path, monkeypatch
) -> None:
    cfg = dataclasses.replace(
        CFG,
        strength_file="",
        strength_files=["src/p/test/a_test.cpp", "src/p/test/b_test.cpp"],
        strength_support_files=["src/p/test/support.hpp"],
        strength_namespace="ns",
        frozen_constants={
            "src/p/test/support.hpp": ["kHeaderConst"],
            "src/p/test/a_test.cpp": ["kRunsA"],
            "src/p/test/b_test.cpp": ["kRunsB"],
        },
    )
    assert checks.frozen_constant_names(cfg) == ["kHeaderConst", "kRunsA", "kRunsB"]

    ctx = make_ctx(tmp_path, cfg=cfg)
    flag_lookups: list[str] = []
    probes_run: list[tuple[str, str]] = []

    def fake_flags(c, rel):
        flag_lookups.append(rel)
        return ["-I/inc"], ""

    def fake_probe(c, folder, probe_name, log_name, rel, names, flags):
        probes_run.append((probe_name, rel))
        return {n: f"int = {n}" for n in names}, ""

    monkeypatch.setattr(checks, "compile_flags", fake_flags)
    monkeypatch.setattr(checks, "_run_constant_probe", fake_probe)

    values, error = checks.constant_values(ctx)
    assert error == ""
    assert values == {
        "kHeaderConst": "int = kHeaderConst",
        "kRunsA": "int = kRunsA",
        "kRunsB": "int = kRunsB",
    }
    # Header looked up compile flags from the first .cpp in strength_files.
    assert flag_lookups == [
        "src/p/test/a_test.cpp",
        "src/p/test/a_test.cpp",
        "src/p/test/b_test.cpp",
    ]
    # Distinct probe files per source file avoid anonymous-namespace collisions.
    assert probes_run == [
        ("probe_0.cpp", "src/p/test/support.hpp"),
        ("probe_1.cpp", "src/p/test/a_test.cpp"),
        ("probe_2.cpp", "src/p/test/b_test.cpp"),
    ]

    # Duplicate constant names across files fail cleanly.
    dup_cfg = dataclasses.replace(
        cfg,
        frozen_constants={"src/p/test/a_test.cpp": ["kDup"], "src/p/test/b_test.cpp": ["kDup"]},
    )
    ctx.cfg = dup_cfg
    values, error = checks.constant_values(ctx)
    assert values == {} and "duplicate frozen constant names: kDup" in error


def test_helper_aware_counts_multiplicity_special_macros_isolation_and_cycles() -> None:
    # 1. Extracting repeated assertions into a helper called twice preserves total count.
    inline_code = (
        "TEST(S, Repeat) {\n"
        "  EXPECT_EQ(a, 1); EXPECT_EQ(b, 2);\n"
        "  EXPECT_EQ(c, 1); EXPECT_EQ(d, 2);\n"
        "}\n"
    )
    extracted_code = (
        "void check_pair(int x, int y) { EXPECT_EQ(x, 1); EXPECT_EQ(y, 2); }\n"
        "TEST(S, Repeat) {\n"
        "  check_pair(a, b);\n"
        "  check_pair(c, d);\n"
        "}\n"
    )
    deleted_code = (
        "void check_pair(int x, int y) { EXPECT_EQ(x, 1); }\n"
        "TEST(S, Repeat) {\n"
        "  check_pair(a, b);\n"
        "  check_pair(c, d);\n"
        "}\n"
    )
    assert checks.helper_aware_assertion_counts({"t.cpp": inline_code}) == {"S.Repeat": 4}
    assert checks.helper_aware_assertion_counts({"t.cpp": extracted_code}) == {"S.Repeat": 4}
    assert checks.helper_aware_assertion_counts({"t.cpp": deleted_code}) == {"S.Repeat": 2}

    # 2. ADD_FAILURE, FAIL, static_assert, ASSERT_NO_FATAL_FAILURE(helper()), and support files.
    support = (
        "void shared_check() { ADD_FAILURE(); }\n"
        "struct Tool { void verify(); };\n"
        "void Tool::verify() { EXPECT_TRUE(true); }\n"
    )
    test_body = (
        "void run_helper() { FAIL(); shared_check(); }\n"
        "TEST_F(Fx, Special) {\n"
        "  static_assert(sizeof(int) >= 4);\n"
        "  ASSERT_NO_FATAL_FAILURE(run_helper());\n"
        "  tool.verify();\n"
        "}\n"
    )
    # 1 (static_assert) + 1 (ASSERT_NO_FATAL_FAILURE) + 1 (FAIL) + 1 (ADD_FAILURE) + 1 (EXPECT_TRUE) = 5
    assert checks.helper_aware_assertion_counts(
        {"test.cpp": test_body, "support.cpp": support}
    ) == {"Fx.Special": 5}

    # 3. Same-named helpers across different .cpp test files do not collide.
    file_a = (
        "void run() { EXPECT_TRUE(a); EXPECT_TRUE(b); EXPECT_TRUE(c); }\n"
        "TEST(A, Case) { run(); }\n"
    )
    file_b = (
        "void run() { EXPECT_TRUE(x); }\n"
        "TEST(B, Case) { run(); }\n"
    )
    assert checks.helper_aware_assertion_counts({"a.cpp": file_a, "b.cpp": file_b}) == {
        "A.Case": 3,
        "B.Case": 1,
    }

    # 4. Direct and mutual recursion terminate safely without infinite loops.
    cyclic = (
        "void self_rec(int n) { EXPECT_GE(n, 0); if (n > 0) self_rec(n - 1); }\n"
        "void ping() { EXPECT_TRUE(1); pong(); }\n"
        "void pong() { EXPECT_TRUE(2); ping(); }\n"
        "TEST(Cyc, Direct) { self_rec(3); self_rec(1); }\n"
        "TEST(Cyc, Mutual) { ping(); }\n"
    )
    assert checks.helper_aware_assertion_counts({"cyc.cpp": cyclic}) == {
        "Cyc.Direct": 2,
        "Cyc.Mutual": 2,
    }


def test_helper_aware_counts_on_all_52_real_step5_cases() -> None:
    test_files = [
        "src/venimapping_camera/test/controller_start_sequence_test.cpp",
        "src/venimapping_camera/test/controller_leases_deadlines_test.cpp",
        "src/venimapping_camera/test/controller_recovery_test.cpp",
        "src/venimapping_camera/test/controller_lifecycle_test.cpp",
        "src/venimapping_camera/test/acquisition_controller_stress_test.cpp",
    ]
    support_files = [
        "src/venimapping_camera/test/controller_test_support.hpp",
        "src/venimapping_camera/test/controller_test_support.cpp",
    ]
    # Pin to the Step 5 completion commit so later steps adding cases do not break this test.
    texts = {
        rel: subprocess.check_output(
            ["git", "show", f"156f9de:{rel}"], cwd=ROOT, text=True
        )
        for rel in [*test_files, *support_files]
    }
    counts = checks.helper_aware_assertion_counts(texts, support_files=support_files)

    controller_cases = [k for k in counts if k.startswith("Controller.")]
    stress_cases = [k for k in counts if k.startswith("ControllerStress.")]
    assert len(controller_cases) == 33
    assert len(stress_cases) == 19
    assert len(counts) == 52
    assert all(v > 0 for v in counts.values())
    # Helper-only tests must reflect assertions inside their helpers.
    assert counts["Controller.StartFailReconciled"] >= 14
    assert counts["Controller.FirstErrorMinus15"] >= 14
    assert counts["Controller.StartShutdownOverlap"] >= 9
    assert counts["Controller.FeedOpenDeadline"] >= 11
    assert counts["ControllerStress.TakeCloseConcurrent"] >= 15
    assert counts["ControllerStress.RandomizedChaos"] >= 8


def test_strength_item_and_check_strength_with_dict_constants_and_helper_aware(
    tmp_path: Path, monkeypatch
) -> None:
    (tmp_path / "src/p/test").mkdir(parents=True)
    (tmp_path / "src/p/test/a_test.cpp").write_text(
        "void helper() { EXPECT_TRUE(a); EXPECT_TRUE(b); }\n"
        "TEST(S, One) { helper(); }\n"
    )
    (tmp_path / "src/p/test/b_test.cpp").write_text(
        "TEST(S, Two) { EXPECT_EQ(1, 1); }\n"
    )
    cfg = dataclasses.replace(
        CFG,
        build_model=False,
        strength_file="",
        strength_files=["src/p/test/a_test.cpp", "src/p/test/b_test.cpp"],
        strength_support_files=[],
        strength_helper_aware=True,
        frozen_constants={
            "src/p/test/a_test.cpp": ["kA"],
            "src/p/test/b_test.cpp": ["kB"],
        },
    )
    ctx = make_ctx(tmp_path, cfg=cfg)
    monkeypatch.setattr(
        checks,
        "constant_values",
        lambda c: ({"kA": "int = 1", "kB": "int = 2"}, ""),
    )

    snap = checks.strength_snapshot(ctx)
    assert snap["counts"] == {"S.One": 2, "S.Two": 1}
    assert snap["constants"] == {"kA": "int = 1", "kB": "int = 2"}

    # check_strength passes when helper assertions and both dict constants match.
    ctx.frozen = {"strength": snap}
    ok, detail = checks.check_strength(ctx)
    assert ok and "the 2 frozen constants" in detail

    # Deleting an assertion inside helper() fails check_strength.
    (tmp_path / "src/p/test/a_test.cpp").write_text(
        "void helper() { EXPECT_TRUE(a); }\n"
        "TEST(S, One) { helper(); }\n"
    )
    ok, detail = checks.check_strength(ctx)
    assert not ok and "S.One has 1 EXPECT_ and ASSERT_ calls, not 2" in detail

    # strength_item verifies exact total constant count across dict entries.
    fake_check = SimpleNamespace(
        worktree=tmp_path,
        env={"PATH": "/usr/bin:/bin"},
        settings={"build": {"colcon": ["colcon"]}, "interface": {"clang": ["clang++-20"]}},
        items=[],
    )
    fake_check.item = lambda ok, name, detail="": fake_check.items.append((ok, name, detail))
    stages.strength_item(cfg, fake_check, tmp_path / "pf1")
    assert fake_check.items[-1][0] is True

    # Missing one constant fails strength_item even if clang returned no error.
    monkeypatch.setattr(checks, "constant_values", lambda c: ({"kA": "int = 1"}, ""))
    stages.strength_item(cfg, fake_check, tmp_path / "pf2")
    assert fake_check.items[-1][0] is False
    assert "got 1 frozen constants, not 2" in fake_check.items[-1][2]


def test_check_consumer_missing_tools_and_check_repeat_single_fallback(
    tmp_path: Path, monkeypatch
) -> None:
    cfg = dataclasses.replace(CFG, consumer_project="src/venimapping_camera/test/installed_consumer")
    ctx = make_ctx(tmp_path, cfg=cfg)
    monkeypatch.setattr(checks, "missing_tools", lambda e, n: ["cmake"])
    ok, detail, repairable = checks.check_consumer(ctx)
    assert not ok and not repairable and "cmake" in detail

    # Single-target repeat fallback keeps ctx.log_dir / "repeat" for Step 4.
    seen_keep: list[Path] = []

    def fake_repeat(shell, colcon, worktree, package, target, runs, required, timeout, keep, guard):
        seen_keep.append(keep)
        return {
            "target": target,
            "runs": [{"n": 1, "exit": 0}],
            "wanted": runs,
            "failed_run": None,
            "failed_cases": {},
            "guard": "",
            "passed": True,
        }

    ctx_single = make_ctx(tmp_path, cfg=CFG, settings={"test_repeat_runs": 2})
    monkeypatch.setattr(build, "repeat_test", fake_repeat)
    ok, detail = checks.check_repeat(ctx_single)
    assert ok and seen_keep == [ctx_single.log_dir / "repeat"]
    assert f"{CFG.repeat_target} passed 2 runs in a row" in detail


def test_traced_reads_resolves_symlinks(tmp_path: Path) -> None:
    real_dir = tmp_path / "real"
    real_dir.mkdir()
    cmake = real_dir / "CMakeLists.txt"
    cmake.write_text("# --- lib ---\nget_target_property(_l lib LINK_LIBRARIES)\n")
    link_dir = tmp_path / "link"
    link_dir.symlink_to(real_dir)
    trace = tmp_path / "trace.json"
    trace.write_text(
        json.dumps(
            {
                "file": str(link_dir / "CMakeLists.txt"),
                "line": 2,
                "cmd": "get_target_property",
                "args": ["_l", "lib", "LINK_LIBRARIES"],
            }
        )
        + "\n"
    )
    reads = checks.traced_reads(trace, cmake, (1, 10), "lib")
    assert reads == ["line 2: get_target_property(_l lib LINK_LIBRARIES)"]

