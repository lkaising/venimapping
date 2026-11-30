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
from dataclasses import dataclass
from pathlib import Path
from typing import Callable


@dataclass
class StepConfig:
    """One step, as the step.py of its folder declares it.

    Each entry of kinds is a dict with these keys:

    - tool: claude, codex, or harness.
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

    The core gives three kinds their meaning. A repair stage must change a
    file. A review stage writes review.json. A fix stage answers each review
    finding, and the runner skips it when the review has no findings.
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


def load(folder: Path) -> StepConfig:
    """Imports step.py from the step folder and returns its STEP."""
    sys.path.insert(0, str(folder.resolve()))
    return importlib.import_module("step").STEP
