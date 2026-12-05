# ------------------------------------------------------------------------------
#  Filename: config.py
#
#  Purpose:  Describes one quality step for the shared quality module: its
#            names, its rounds and account rotation, the files in scope, the
#            test targets, the frozen interface, and its checks. The step.py
#            of a quality step folder fills one QualityStep with data.
#
#  Usage:    from quality.config import QualityStep
#
#  Copyright (C) 2026 Logan Kaising.  All rights reserved.
# ------------------------------------------------------------------------------

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class QualityStep:
    """The data of one quality step. Each field without a default is
    required. The optional fields keep the behavior of the first quality
    step when a step leaves them out."""

    # Names the step in RUN.md, the report, and the commit subjects.
    name: str
    # The commit subject scope of the harness records, as in docs(<scope>).
    scope: str
    # The trailer prefix, as in <trailer>-Stage.
    trailer: str
    # The environment variable that gives an agent its stage id.
    stage_env: str
    # The step folder on disk and relative to the worktree root.
    home: Path
    folder: str
    design: str
    # The rounds, and the account of the audit, the fix, and the static
    # fixes of each round. personal and work name the Claude accounts in
    # settings.json, and codex names Codex.
    rounds: tuple[int, ...]
    rotation: dict[int, tuple[str, str, str]]
    # The stage parts of one round, in order.
    round_parts: list[str]
    # Logan edited these files by hand. They show the standard of the project.
    reference_code: list[str]
    # The colcon package and its paths relative to the worktree root.
    package: str
    # The files that the agents may change.
    files: list[str]
    # The files that are in scope in full. The rest of files are partial.
    new_files: list[str]
    # The test targets and the cases that the design requires of each.
    cases: dict[str, list[str]]
    # The gtest suite names that the test results must hold.
    suites: list[str]
    # The check ids of the core colcon build and colcon test checks.
    build_checks: tuple[str, str]
    # The checks of a check stage after the core build and test checks, as
    # (id, check, repairable).
    checks: list[tuple[str, Callable, bool]]
    # The check ids that read only the sources, so that they also run after
    # a failed build.
    source_checks: set[str]
    # The check ids that the baseline stage runs from checks.
    baseline_checks: tuple[str, ...]
    # The id of the interface entry of the baseline stage.
    interface_id: str
    # The public headers and the rule of each: "all", or a dict that names
    # records and the members of each that count.
    interface: dict[str, object]
    # The private members that the design names, so that they stay frozen.
    design_private: set[str] = field(default_factory=set)
    # The include path of each interface file, relative to the package.
    include_dirs: list[str] = field(default_factory=lambda: ["include", "src", "test"])
    # A probe program that prints a text for each code. Empty for none.
    to_string_probe: str = ""
    # The frozen CMake commands are part of the interface snapshot.
    interface_cmake: bool = True
    # Files in which only the lines that the earlier step added are open,
    # and the settings key of the commit before that step.
    partial_files: list[str] = field(default_factory=list)
    partial_base_setting: str = ""
    partial_base_label: str = ""
    # The sentence of scope.md about the partial files, with {base} and
    # {partial_base}, and the problem text of a change to a frozen line.
    partial_text: str = ""
    partial_problem: str = ""
    # The detail of a passed scope check after the file count.
    scope_detail: str = ""
    # The probe source and the installed probe, relative to the worktree.
    probe_source: str = ""
    probe: str = ""
    # The paths that must not name rclcpp or sensor_msgs.
    grep_paths: list[str] = field(default_factory=list)
    # The checks of a ThreadSanitizer stage, the test targets that it runs,
    # and the cases that must pass in them.
    sanitize_checks: list[tuple[str, Callable, bool]] = field(default_factory=list)
    sanitize_targets: list[str] = field(default_factory=list)
    sanitize_cases: list[str] = field(default_factory=list)
    # The step failure hints, before the shared ones.
    failure_hints: list[tuple[str, str]] = field(default_factory=list)

    @property
    def pkg(self) -> str:
        return f"src/{self.package}"

    @property
    def include(self) -> str:
        return f"{self.pkg}/include/{self.package}"

    @property
    def out(self) -> str:
        return f"{self.folder}/output"

    @property
    def targets(self) -> list[str]:
        return list(self.cases)

    def words(self) -> str:
        """Returns the step name for the middle of a sentence."""
        return self.name[:1].lower() + self.name[1:]
