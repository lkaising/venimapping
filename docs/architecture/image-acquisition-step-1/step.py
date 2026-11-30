# ------------------------------------------------------------------------------
#  Filename: step.py
#
#  Purpose:  Declares step 1 of the image acquisition design for the
#            harness core: the files, the stage kinds and the pipeline, the
#            repair rules, the commit names, the checks, and the handlers of
#            the settings, rig, build, and report stages.
#
#  Usage:    python3 docs/architecture/image-acquisition-harness/core/run.py
#            docs/architecture/image-acquisition-step-1
#
#  Copyright (C) 2026 Logan Kaising.  All rights reserved.
# ------------------------------------------------------------------------------

from __future__ import annotations

import shutil
from pathlib import Path

import checks
import report
from camera.rig import Rig
from checks import PACKAGE, PKG, PROBE, XML
from core import build
from core.common import Stop
from core.runner import report_stage
from core.stepconfig import StepConfig

# --- Configuration ------------------------------------------------------------

HOME = Path(__file__).resolve().parent
HARNESS = "docs/architecture/image-acquisition-step-1"
OUT = f"{HARNESS}/output"
DESIGN = "docs/architecture/image-acquisition-design.md"
STEP1_TEXT = [
    f"{PKG}/config/camera.yaml",
    f"{PKG}/config/acquisition_profile.yaml",
    f"{PKG}/launch/camera.launch.py",
    f"{PKG}/CMakeLists.txt",
    f"{PKG}/package.xml",
    f"{PKG}/test/test_camera_config.py",
]
NEW_FILES = [f"{PKG}/config/acquisition_profile.yaml",
             f"{PKG}/test/test_camera_config.py"]
CHANGED_FILES = [f"{PKG}/config/camera.yaml", f"{PKG}/launch/camera.launch.py",
                 f"{PKG}/CMakeLists.txt", f"{PKG}/package.xml"]


# --- Settings stage -----------------------------------------------------------


def settings_stage(run, session: Rig, attempt_dir: Path,
                   out_dir: Path) -> dict:
    save_path = attempt_dir / "camera_settings.xml"
    checks.make_settings(
        session, save_path, [run.run_dir, run.worktree / PKG / "config"],
        session.log_dir / "camera_settings.saved.xml")
    return scan_settings(run.settings["camera"], save_path, out_dir, session)


def scan_settings(settings: dict, save_path: Path, out_dir: Path,
                  session: Rig) -> dict:
    """Scans the saved file and puts the package copy in the output root."""
    scan = checks.scan_settings(save_path, settings["xml_denied_patterns"])
    result = {"scan": scan, "detail": scan["detail"]}
    missing = scan.get("missing")
    if missing is None or missing:
        result.update(passed=False, repairable=False,
                      detail=f"the saved file does not hold the profile "
                             f"values: {scan['detail']}")
    elif settings["xml_denied_policy"] == "keep":
        result.update(keep_settings(settings, save_path, out_dir, session))
    elif scan["denied"] and settings["xml_denied_policy"] == "stop":
        result.update(passed=False, repairable=False,
                      detail=f"the saved file holds denied features that "
                             f"the driver would write on each open: "
                             f"{scan['denied']}")
    elif scan["denied"] and settings["xml_denied_policy"] == "strip":
        target = out_dir / XML
        removed = checks.strip_denied(
            save_path, target, settings["xml_denied_patterns"])
        again = checks.scan_settings(target,
                                     settings["xml_denied_patterns"])
        result.update(stripped=removed, scan_after_strip=again)
        if again.get("missing") or again["denied"]:
            result.update(passed=False, repairable=False,
                          detail=f"the stripped file fails the scan: "
                                 f"{again['detail']}")
        else:
            result["passed"] = True
        session.record("S7b", result["passed"],
                       f"removed {len(removed)} denied names from the "
                       f"package copy: {removed}; scan of the copy: "
                       f"{again['detail']}")
    elif scan["denied"] and settings["xml_denied_policy"] != "load":
        raise Stop(f"xml_denied_policy is "
                   f"{settings['xml_denied_policy']!r}",
                   "Set camera.xml_denied_policy in settings.json to "
                   "keep, stop, strip, or load. Then resume.")
    else:
        result["passed"] = True
        target = out_dir / XML
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(save_path, target)
    session.record("S8", result["passed"],
                   f"copied the file to {XML}" if result["passed"] else
                   f"did not copy the file to {XML}: {result['detail']}")
    return result

def keep_settings(settings: dict, save_path: Path, out_dir: Path,
                  session: Rig) -> dict:
    """Policy keep: the package copy holds only the listed features."""
    features = settings["xml_keep_features"]
    selectors = settings["xml_keep_selectors"]
    target = out_dir / XML
    kept, removed = checks.keep_only(save_path, target, features,
                                     selectors)
    again = checks.scan_settings(target, settings["xml_denied_patterns"])
    allowed = set(features) | set(selectors)
    for rule in selectors.values():
        allowed |= set(rule["features"])
    extra = sorted(n for n in checks.xml_features(target)
                   if n not in allowed)
    absent = sorted(set(features) - set(kept))
    passed = not again.get("missing") and not again["denied"] and not extra
    detail = (f"kept {len(kept)} names in the package copy: {kept}; "
              f"removed {len(removed)} names; listed but not in the saved "
              f"file: {absent or 'none'}; names outside the keep list: "
              f"{extra or 'none'}; scan of the copy: {again['detail']}")
    session.record("S7b", passed, detail)
    result = {"kept": kept, "removed": removed, "keep_absent": absent,
              "scan_after_keep": again, "passed": passed,
              "detail": detail}
    if not passed:
        result.update(repairable=False,
                      detail=f"the package copy fails the keep check: "
                             f"{detail}")
    return result


# --- Rig stage ----------------------------------------------------------------


def rig_stage(run, session: Rig, attempt_dir: Path, out_dir: Path) -> dict:
    checks.rig_check(session, run.step.exit_checks)
    return {"passed": True, "detail": "each check passed"}


# --- Step config --------------------------------------------------------------

# Each stage kind. Agent kinds write only their listed paths. Log folders are
# under the output folder. The project .gitignore ignores each folder named
# build, install, or log, so no log folder uses those names.
KINDS = {
    "implement": {
        "tool": "claude", "prompt": "implement.md", "writes": STEP1_TEXT,
        "outputs": [f"{OUT}/implement-notes.md"],
        "new_files": NEW_FILES, "changed_files": CHANGED_FILES,
        "commit": "feat(bringup): add the step 1 bring-up parameters and files"},
    "repair": {
        "tool": "claude", "prompt": "repair.md", "writes": STEP1_TEXT,
        "outputs": [f"{OUT}/repairs/{{id}}.md"], "numbered": True,
        "commit": "fix(bringup): repair the failed {failed} check ({id})"},
    "review": {
        "tool": "codex", "prompt": "review.md", "writes": [],
        "outputs": [f"{OUT}/review.md", f"{OUT}/review.json"],
        "commit": "docs(step1): record the Codex review of step 1"},
    "fix": {
        "tool": "claude", "prompt": "fix.md", "writes": STEP1_TEXT,
        "outputs": [f"{OUT}/fixes.md"],
        "commit": "fix(bringup): apply the step 1 review fixes"},
    "build": {"tool": "harness", "numbered": True, "logs": "colcon",
              "run": build.run_stage,
              "commit": "test(step1): record the bring-up build and test "
                        "({id})"},
    "settings": {"tool": "harness", "camera": True, "logs": "settings",
                 "run": settings_stage,
                 "commit": "feat(bringup): add the camera settings file made "
                           "on the rig"},
    "rig": {"tool": "harness", "camera": True, "overlay": True,
            "numbered": True, "logs": "rig", "run": rig_stage,
            "commit": "test(step1): record the step 1 rig check ({id})"},
    "report": {"tool": "harness", "run": report_stage,
               "commit": "docs(step1): record the step 1 report"},
}
PIPELINE = ["implement", "build", "settings", "review", "fix", "build", "rig",
            "report"]

FAILURE_HINTS = [
    ("init wait", "Make sure that the camera is powered and on the "
                  "network, and that no other program holds it. If "
                  "the driver starts slower than the 60 s limit, "
                  "decide on a new limit."),
    ("did not take", "The camera did not keep a written value. Check "
                     "the feature access modes with the Vimba X "
                     "Viewer."),
    ("denied features", "Review the saved file. Decide if the driver "
                        "may write these features on each open. Then "
                        "set camera.xml_denied_policy in settings.json "
                        "to keep (only the listed features stay in "
                        "the package copy), strip (remove them) "
                        "or load (keep them), or change the pattern "
                        "list."),
]

STEP = StepConfig(
    name="Step 1",
    scope="step1",
    trailer="Step1",
    stage_env="STEP1_STAGE",
    home=HOME,
    folder=HARNESS,
    out=OUT,
    design=DESIGN,
    package=PACKAGE,
    package_label="bring-up",
    references=[("Design", DESIGN), ("Harness plan", f"{HARNESS}/plan.md")],
    settings_file=HOME / "settings.json",
    kinds=KINDS,
    pipeline=PIPELINE,
    runner_writes=[f"{OUT}/", XML],
    repairs={"build": ["repair", "build"],
             "rig": ["repair", "build", "rig"]},
    build_checks=("E1", "E2"),
    test_names=["test_camera_config"],
    prebuilds=[("E0", "venimapping_camera", PROBE, "exit check 10")],
    exit_checks=checks.EXIT_CHECKS,
    failure_hints=FAILURE_HINTS,
    read_features=checks.READ_FEATURES,
    report=lambda state, settings: report.render(state, settings, OUT, XML),
)
