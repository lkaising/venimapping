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
    # settings.json, codex names Codex, and gemini names Gemini.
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

    # --- Optional features of the step 4 quality pass -------------------------

    # The finding categories that an audit may use.
    categories: tuple[str, ...] = (
        "readability",
        "logic",
        "naming",
        "structure",
        "duplication",
        "dead-code",
        "best-practice",
        "comments",
        "tests",
        "types",
        "regression",
    )
    # A defect stage and its checks run before the fix stage of each round.
    # It applies the findings of the category defect.
    defect: bool = False
    # The focus of each round, for the audit prompt and the record rules:
    # full, or reduction. In a reduction round each finding other than a
    # defect or a regression that adds lines net needs a strong reason in
    # buys, and its category must be
    # one of reduction_categories.
    focus: dict[int, str] = field(default_factory=dict)
    reduction_categories: tuple[str, ...] = ()
    # Each finding and each applied fix states its change in lines, and an
    # audit may record deferred findings of these kinds.
    deltas: bool = False
    deferred_kinds: tuple[str, ...] = ("defect", "design", "split")
    # More placeholder values of the agent prompts of each round.
    prompt_values: dict[str, str] = field(default_factory=dict)
    # The checks that run before the build, as (id, check, repairable).
    pre_checks: list[tuple[str, Callable, bool]] = field(default_factory=list)
    # The check id of the driver check around colcon test. Empty for none.
    guard_id: str = ""
    # The check ids that judge a round as a whole. A defect check stage does
    # not run them.
    round_gates: set[str] = field(default_factory=set)
    # The check list of a stage is sorted by the number of its id.
    sort_checks: bool = False
    # A check stage writes the full result of each check to checks.md.
    checks_md: bool = False
    # Stages that run clang-tidy and the include audit at the run base. A
    # finding stops the run.
    baseline_statics: bool = False
    # The groups of files whose size and comments the stages measure, and
    # the groups whose cognitive complexity they measure.
    metric_groups: dict[str, list[str]] = field(default_factory=dict)
    complexity_groups: dict[str, list[str]] = field(default_factory=dict)
    # The comment reduction that the report compares with the run, from the
    # run base to the end, as a fraction. 0 for none.
    comment_target: float = 0.0
    # The check stages read the build model from a scratch configure, and
    # the baseline records it.
    build_model: bool = False
    # The source file whose compile flags the interface dump uses. Empty
    # when the interface headers need no flags from the build.
    interface_flags_from: str = ""
    # The test file of the test strength check, the namespace of its
    # constants, and the constants whose type and value are frozen.
    strength_file: str = ""
    strength_namespace: str = ""
    frozen_constants: list[str] | dict[str, list[str]] = field(default_factory=list)
    # The library that the CMake layout check knows the section 12 rules
    # of, the items that it may link, its test target, and the libraries of
    # the shared install call.
    layout_library: str = ""
    layout_links: dict[str, str] = field(default_factory=dict)
    layout_test: str = ""
    layout_shared_install: tuple[str, ...] = ()
    # The test target that runs several times in a row, and the targets
    # that may have no case beyond the required ones.
    repeat_target: str = ""
    exact_targets: tuple[str, ...] = ()
    # The dependency that the installed manifest must list, the library
    # that the installed export files must name, and its installed header.
    manifest_depend: str = ""
    export_library: str = ""
    installed_header: str = ""
    # The CMake file whose design citations the report tracks.
    cited_file: str = ""

    # --- Optional features of the step 5 quality pass -------------------------

    # The sanitizers that preflight checks (for example ("thread", "address")),
    # and the per-sanitizer environment options (TSAN_OPTIONS / ASAN_OPTIONS).
    sanitizers: tuple[str, ...] = ()
    sanitize_env: dict[str, dict[str, str]] = field(default_factory=dict)
    # The ROS-free library target, the separate installed consumer project,
    # and the public header with symbols that must not appear outside comments.
    no_ros_library: str = ""
    consumer_project: str = ""
    header_scope_file: str = ""
    forbidden_header_symbols: tuple[str, ...] = ()
    # Multiple test targets for check_repeat. When empty, repeat_target runs.
    repeat_targets: tuple[str, ...] = ()
    # Multiple test targets in the library block for Q10, and the test targets
    # whose PRIVATE include path must include src/.
    layout_tests: tuple[str, ...] = ()
    layout_test_private_src: tuple[str, ...] = ()
    # Multiple test files, shared support files, and helper-aware assertion
    # counting for Q8. When strength_files is empty, strength_file is used.
    strength_files: list[str] = field(default_factory=list)
    strength_support_files: list[str] = field(default_factory=list)
    strength_helper_aware: bool = False

    # --- Optional features of the step 6-7 quality pass -----------------------

    # Opt-in plain gtest runtime gate (Q16). When runtime_target is set and
    # runtime_limit_s > 0, check_runtime enforces strictly < runtime_limit_s on
    # the plain main run and every plain repeat run of runtime_target, and
    # sanitizer stages record informational gtest times for sanitize_targets.
    runtime_target: str = ""
    runtime_limit_s: float = 0.0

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
