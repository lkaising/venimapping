# ------------------------------------------------------------------------------
#  Filename: stepconfig.py
#
#  Purpose:  Describes one step for the harness core: its paths, stage kinds,
#            pipeline, repair rules, commit names, checks, and handlers. Each
#            step folder holds a step.py that defines STEP, one StepConfig.
#
#  Usage:    from core.stepconfig import StepConfig, load
#
#  Copyright (C) 2026 Logan Kaising.  All rights reserved.
# ------------------------------------------------------------------------------

from __future__ import annotations

import importlib
import sys
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class StepConfig:
    """One step, as the step.py of its folder declares it.

    Each entry of kinds is a dict with these keys:

    - tool: claude, codex, gemini, or harness. A step that uses gemini needs
      the settings key gemini with its command, model, and timeout_s.
    - prompt: the prompt file of an agent kind, in the step prompts folder.
    - writes: the files that an agent kind may change.
    - outputs: the files that an agent kind must write.
    - new_files, changed_files: the files that an agent kind must make or
      change.
    - commit: the commit subject. The runner fills {id} and the stage
      parameters in outputs and commit.
    - numbered: the stage ids carry a number, for example build-1.
    - logs: the log folder of a harness kind, under the output folder.
    - camera: the stage uses the camera.
    - overlay: the stage launches the package from this worktree, so the
      runner checks the install prefix before it opens the camera.
    - run: the handler of a harness kind. A camera handler gets the runner,
      the camera session, the attempt folder, and the output root, and
      returns the result values. Another handler gets the runner, the
      stage, the attempt, and the output root, and sets attempt["result"].

    These keys are optional. A step that leaves them out runs as before.

    - account: the Claude account of a claude kind, by its name in the
      settings. Each stage of the kind runs on that account. On a quota
      error the stage waits for that account and does not move to another.
    - repair: the kind is a repair kind, as the kind named repair is. It
      gets the failure parameters and must change a file.
    - repair_limit: the settings key of the repair limit of a harness kind.
      The default is max_<kind>_repairs.
    - repair_counter: the name of the repair count of a harness kind. Kinds
      with one name share one count. The default is the kind.
    - values: more placeholder values for the prompt, outputs, and commit.
    - skip: a function that gets the runner and the stage before the stage
      starts. It returns a reason to skip the stage, or None. The runner
      records the skip and its reason.
    - check_outputs: a function that gets the runner, the stage, the
      attempt, and the output root after an agent task. It returns a list
      of problems. It can set attempt["result"].
    - review: the kind is a review kind, as the kind named review is.
    - review_file: the findings file of a review kind. The default is
      review.json in the output folder.
    - id_prefix: each finding id of a review kind must be this prefix and a
      number, so that the ids of two reviews differ.
    - tool_cycle: the agent tools of the stages of a kind, for example claude
      and codex for a repair kind. Each stage that the run adds takes the next
      entry, counted over the whole run. A claude entry takes its account
      as an unpinned claude stage does. tool stays the tool of the first
      entry.
    - timeout_s: the agent time limit of each stage of an agent kind, in
      seconds. Without it, the stage takes timeout_s of its tool in the
      settings.

    The core gives three kinds their meaning. A repair stage must change a
    file. A review stage writes its findings file. A fix stage answers each
    finding of each review, and the runner skips it when no review has a
    finding. It decides that after the last review stage.

    The optional settings key test_env is a map of environment variables
    that the harness stages and the preflight set after they source
    env.sh. With it, the preflight also checks DDS delivery in that
    environment.
    """

    # Names the step in RUN.md and in the status and commit texts.
    name: str
    # The commit subject scope, as in docs(step1).
    scope: str
    # The trailer prefix, as in Step1-Stage. find_commit resumes a run by
    # these trailers, so a step keeps its prefix for its whole life.
    trailer: str
    # The environment variable that gives an agent its stage id.
    stage_env: str
    # The step folder on disk. Its prompts folder holds the step prompts.
    home: Path
    # Paths relative to the worktree root.
    folder: str
    out: str
    design: str
    # The colcon package that the build stage builds and tests.
    package: str
    # The prose name of the package in the preflight items.
    package_label: str
    # Read-only files that the prompt header lists, as (label, path).
    references: list[tuple[str, str]]
    settings_file: Path
    kinds: dict[str, dict]
    pipeline: list[str]
    # The paths that harness stages may write. A path that ends in / is a
    # folder.
    runner_writes: list[str]
    # For each harness kind that a file change can repair, the stage kinds
    # that a failure adds. The settings key max_<kind>_repairs is the limit.
    repairs: dict[str, list[str]]
    # The check ids of the colcon build and the colcon test.
    build_checks: tuple[str, str]
    # The test names that must appear in the test results.
    test_names: list[str]
    # Packages that a later check needs, as (check id, package, file that
    # the build makes, the check that needs it). The build stage builds each
    # one first if its file is missing.
    prebuilds: list[tuple[str, str, str, str]]
    # Exit checks as (id, function, repairable). The flag is a default. A
    # failure can return its own flag.
    exit_checks: list[tuple[str, Callable, bool]]
    # The hint that a stop gives for a failure whose detail holds the key.
    failure_hints: list[tuple[str, str]]
    # Camera features that the step reads but never writes, with their type.
    read_features: dict[str, str]
    # Renders report.md from the state and the settings.
    report: Callable[[dict, dict], str]
    # The test tools that the preflight looks for: the Python modules that it
    # imports, the modules among them whose version it prints, and the ROS
    # packages that it finds with ros2 pkg prefix. The defaults are the test
    # tools of step 1, which the preflight checked before these fields.
    test_modules: list[str] = field(
        default_factory=lambda: ["yaml", "pytest", "launch", "launch_ros"]
    )
    test_versions: list[str] = field(default_factory=lambda: ["yaml", "pytest"])
    test_packages: list[str] = field(default_factory=lambda: ["ament_cmake_pytest"])
    # The sanitizers that a stage of the step builds with, for example
    # thread. The preflight checks that each one can start a program.
    sanitizers: list[str] = field(default_factory=list)
    # More preflight items of the step. Each function gets the preflight
    # and its scratch folder, and reports with preflight.item. They run
    # after the build item, in order.
    preflight_items: list[Callable] = field(default_factory=list)


def uses_camera(step: StepConfig) -> bool:
    """Tells if a stage of the pipeline opens the camera."""
    return any(step.kinds[kind].get("camera") for kind in step.pipeline)


def uses_tool(kinds: dict[str, dict], tool: str) -> bool:
    """Tells if a stage kind runs on the tool, also through its tool cycle."""
    return any(
        tool == kind.get("tool") or tool in (kind.get("tool_cycle") or [])
        for kind in kinds.values()
    )


def load(folder: Path) -> StepConfig:
    """Imports step.py from the step folder and returns its STEP."""
    sys.path.insert(0, str(folder.resolve()))
    return importlib.import_module("step").STEP
