# ------------------------------------------------------------------------------
#  Filename: checks.py
#
#  Purpose:  Runs the checks of step 1 that the harness core does not hold:
#            the camera settings file procedure and the scan of the saved file
#            for the profile values and for features that must not change,
#            and the rig check with exit checks 4 to 10, P11, and the host
#            check on the driver that bring-up part A leaves running.
#
#  Usage:    import checks
#
#  Copyright (C) 2026 Logan Kaising.  All rights reserved.
# ------------------------------------------------------------------------------

from __future__ import annotations

import ast
import re
import shutil
import time
import xml.etree.ElementTree as ElementTree
from pathlib import Path

from camera.rig import (LOAD_LINE, NO_FILE, CameraError, CheckFailed, Rig,
                        part_a, same, took)

# --- Configuration ------------------------------------------------------------

PACKAGE = "venimapping_bringup"
PKG = f"src/{PACKAGE}"
XML = f"{PKG}/config/camera_settings.xml"
PROFILE_FILE = f"{PKG}/config/acquisition_profile.yaml"
PROBE = "install/venimapping_camera/lib/venimapping_camera/camera_gateway_probe"

PARAM_RE = re.compile(r"(?:value is|values are):[ \t]*(.*)")

# Features that the settings file may keep besides the profile. The rig check
# reads them back after the reopen. The runner never writes them.
READ_FEATURES = {
    "AcquisitionFrameRateMode": "enum",
    "ExposureMode": "enum",
    "ExposureAuto": "enum",
    "OffsetX": "int",
    "OffsetY": "int",
}

# The phase 1 profile from design section 10, "Acquisition profile file".
# Each row is the camera feature, the profile key, and the value.
PROFILE = [
    ("PixelFormat", "pixel_format", "Mono8"),
    ("Width", "width", 1296),
    ("Height", "height", 1032),
    ("TriggerMode", "trigger_mode", "Off"),
    ("AcquisitionFrameRateEnable", "acquisition_frame_rate_enable", True),
    ("AcquisitionFrameRate", "acquisition_frame_rate", 30.0),
    ("ExposureTime", "exposure_time", 4999.455),
]

# The values that bring-up part A writes before the controlled reopen.
PART_A = [("ExposureTime", 10000.0), ("AcquisitionFrameRate", 20.0)]



# --- Settings file ------------------------------------------------------------


def xml_features(path: Path) -> dict[str, list[str]]:
    """Returns each feature name in the file with its values."""
    root = ElementTree.parse(path).getroot()
    found: dict[str, list[str]] = {}
    for element in root.iter():
        name = element.get("Name") or element.get("name")
        if not name:
            continue
        value = (element.text or "").strip()
        if not value:
            value = element.get("Value") or element.get("value") or ""
        found.setdefault(name, []).append(value)
    return found


def xml_value_matches(name: str, raw: str, expected) -> bool:
    if isinstance(expected, bool):
        return raw.strip().lower() in (("true", "1") if expected
                                       else ("false", "0"))
    try:
        if isinstance(expected, float):
            return same(name, float(raw), expected)
        if isinstance(expected, int):
            return int(raw) == expected
    except ValueError:
        return False
    return raw.strip() == expected


def strip_denied(source: Path, target: Path, denied: list[str]) -> list[str]:
    """Writes source to target without each element whose name is denied.

    A removed SelectorGroup takes its features with it. The SDK load writes
    only the features in the file, so a removed feature is not written.
    Returns the removed names.
    """
    patterns = [re.compile(p) for p in denied]
    tree = ElementTree.parse(source)
    removed = []
    for parent in list(tree.getroot().iter()):
        for child in list(parent):
            name = child.get("Name") or child.get("name") or ""
            if name and any(p.search(name) for p in patterns):
                parent.remove(child)
                removed.append(name)
    target.parent.mkdir(parents=True, exist_ok=True)
    tree.write(target, encoding="UTF-8", xml_declaration=True)
    return sorted(set(removed))


def keep_only(source: Path, target: Path, features: list[str],
              selectors: dict[str, dict]) -> tuple[list[str], list[str]]:
    """Writes source to target with only the kept features.

    A Feature element stays when its name is in features. A SelectorGroup
    stays when its selector is in selectors and its value is in the listed
    values; inside it, only the listed features stay. Each other named
    element goes, IgnoredFeature entries too. Elements with no name, such as
    the module containers, stay, so the file keeps the layout of the save.
    The SDK load writes only the features in the file. Returns the kept and
    the removed names.
    """
    tree = ElementTree.parse(source)
    kept: set[str] = set()
    removed: set[str] = set()

    def walk(parent, allowed: set[str]) -> None:
        for child in list(parent):
            name = child.get("Name") or child.get("name") or ""
            if child.tag == "SelectorGroup":
                rule = selectors.get(name)
                if rule and child.get("Value") in rule["values"]:
                    kept.add(name)
                    walk(child, set(rule["features"]))
                else:
                    parent.remove(child)
                    removed.add(name)
            elif name:
                if child.tag == "Feature" and name in allowed:
                    kept.add(name)
                else:
                    parent.remove(child)
                    removed.add(name)
            else:
                walk(child, allowed)

    walk(tree.getroot(), set(features))
    target.parent.mkdir(parents=True, exist_ok=True)
    tree.write(target, encoding="UTF-8", xml_declaration=True)
    return sorted(kept), sorted(removed - kept)


def scan_settings(path: Path, denied: list[str]) -> dict:
    """Checks the profile values in the file and finds denied features."""
    try:
        features = xml_features(path)
    except (OSError, ElementTree.ParseError) as error:
        return {"passed": False, "detail": f"cannot parse {path.name}: {error}",
                "features": 0, "denied": [], "profile": {}}
    profile = {}
    for name, _, value in PROFILE:
        values = features.get(name, [])
        profile[name] = {"expected": value, "found": values,
                         "match": any(xml_value_matches(name, v, value)
                                      for v in values)}
    patterns = [re.compile(p) for p in denied]
    hits = sorted(name for name in features
                  if any(p.search(name) for p in patterns))
    missing = [n for n, info in profile.items() if not info["match"]]
    detail = (f"{len(features)} features; profile values missing or wrong: "
              f"{missing or 'none'}; denied features: {hits or 'none'}")
    profile_names = {name for name, _, _ in PROFILE} | {"TriggerSelector"}
    others = {name: values for name, values in sorted(features.items())
              if name not in profile_names}
    return {"passed": not missing and not hits, "detail": detail,
            "features": len(features), "denied": hits, "profile": profile,
            "missing": missing, "others": others}


# --- Settings file procedure --------------------------------------------------


def make_settings(rig: Rig, save_path: Path, allowed_roots: list[Path],
                  keep: Path) -> None:
    """Makes camera_settings.xml with steps 1 to 7 in design section 10.

    The runner does step 8, the copy into the package, after its scan of the
    file. A copy for the logs goes to keep.
    """
    cli = rig.cli
    pgid = rig.driver.launch("driver_settings", bare=True)
    rig.wait_for_init("S0", "driver_settings")
    if LOAD_LINE in rig.log_text("driver_settings"):
        rig.fail("S0", "the driver without settings_file tried a load", False)
    rig.ensure_baseline()
    if cli.streaming():
        cli.stream_stop()
        if cli.streaming():
            rig.fail("S0", "the driver still reports streaming", False)
    rig.record("S0", True, "the driver without settings_file is up and "
                           "the stream is stopped")

    cli.set("PixelFormat", "Mono8")
    cli.set("Width", 1296)
    cli.set("Height", 1032)
    rig.record("S1", True, "wrote PixelFormat Mono8, Width 1296, Height 1032")
    cli.status_forbidden = ("design section 10 forbids status between steps 2 "
                            "and 6")
    cli.set("TriggerSelector", "FrameStart")
    cli.set("TriggerMode", "Off")
    rig.record("S2", True, "wrote TriggerSelector FrameStart, then "
                           "TriggerMode Off")
    cli.set("AcquisitionFrameRateEnable", True)
    rig.record("S3", True, "wrote AcquisitionFrameRateEnable true")
    cli.set("AcquisitionFrameRate", 30.0)
    rig.record("S4", True, "wrote AcquisitionFrameRate 30.0")
    cli.set("ExposureTime", 4999.455)
    rig.record("S5", True, "wrote ExposureTime 4999.455")

    readback = {}
    for name, _, value in PROFILE:
        readback[name] = cli.get(name)
    rig.facts["readback_before_save"] = readback
    wrong = {n: readback[n] for n, _, v in PROFILE if not same(n, readback[n], v)}
    if wrong:
        rig.fail("S6", f"the camera did not take the profile values: {wrong}",
                 False)
    rig.record("S6", True, f"no status call between steps 2 and 7; the "
                           f"readback matches the profile: {readback}")

    cli.save(save_path, allowed_roots)
    cli.status_forbidden = ""
    if not save_path.is_file() or save_path.stat().st_size == 0:
        rig.fail("S7", f"settings/save left no file at {save_path}", False)
    rig.record("S7", True, f"settings/save wrote {save_path} "
                           f"({save_path.stat().st_size} bytes)")
    rig.driver.stop(pgid)
    keep.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(save_path, keep)


# --- Rig check ----------------------------------------------------------------


def rig_check(rig: Rig, exit_checks: list) -> None:
    """Runs part A steps 1 to 16, then exit checks 4 to 10 on driver_b."""
    pgid = part_a(rig, PART_A, {name: value for name, _, value in PROFILE})
    failures = rig.run_checks(exit_checks)
    rig.driver.stop(pgid)
    if failures:
        first = failures[0]
        raise CheckFailed(first["id"], first["detail"],
                          all(f["repairable"] for f in failures))
    p11_check(rig)
    host_check(rig)


def graph(rig: Rig, argv: list[str], rule) -> str:
    deadline = time.monotonic() + rig.settings["graph_retry_s"]
    while True:
        code, output, _ = rig.cli.shell.run(argv, 60)
        if (code == 0 and rule(output)) or time.monotonic() > deadline:
            return output if code == 0 else f"exit {code}: {output}"
        time.sleep(1.0)


def param(rig: Rig, name: str) -> str:
    # ros2 param get prints "<Type> value is: <v>" for a scalar and
    # "<Type> values are: [<v>, ...]" for an array.
    node = f"{rig.settings['namespace']}/vimbax_camera"
    output = graph(rig, ["ros2", "param", "get", node, name],
                   lambda out: PARAM_RE.search(out) is not None)
    match = PARAM_RE.search(output)
    return match.group(1).strip() if match else output.strip()


def check_use_ros_time(rig: Rig) -> tuple:
    value = param(rig, "use_ros_time")
    return value == "True", f"use_ros_time is {value}"


def check_settings_file(rig: Rig) -> tuple:
    value = param(rig, "settings_file")
    expected = rig.install_prefix / "share/venimapping_bringup/config/" \
                                    "camera_settings.xml"
    exists = Path(value).is_file()
    if value == str(expected) and exists:
        detail = f"settings_file is {value}, the installed path; the file exists"
    else:
        detail = (f"settings_file is {value}; expected {expected}; file "
                  f"exists: {exists}")
    return value == str(expected) and exists, detail


def check_plugins(rig: Rig) -> tuple:
    value = param(rig, "image_raw.enable_pub_plugins")
    try:
        plugins = ast.literal_eval(value)
    except (ValueError, SyntaxError):
        plugins = value
    return (plugins == ["image_transport/raw"],
            f"image_raw.enable_pub_plugins is {value}")


def check_publisher(rig: Rig) -> tuple:
    topic = f"{rig.settings['namespace']}/image_raw"
    output = graph(rig, ["ros2", "topic", "info", topic],
                   lambda out: "Publisher count: 1" in out)
    count = re.search(r"Publisher count: (\d+)", output)
    return (bool(count) and count.group(1) == "1",
            f"Publisher count: {count.group(1) if count else '?'}")


def check_plugin_topics(rig: Rig) -> tuple:
    topic = f"{rig.settings['namespace']}/image_raw"
    extra = []
    for _ in range(2):
        code, output, _ = rig.cli.shell.run(["ros2", "topic", "list"], 60)
        extra += [t for t in output.split() if t.startswith(topic + "/")]
        time.sleep(1.0)
    return (code == 0 and not extra,
            f"topics under {topic}/: {sorted(set(extra)) or 'none'}")


def check_profile(rig: Rig) -> tuple:
    """Exit check 9: CLI reads of the seven profile values."""
    import yaml

    profile_file = rig.worktree / PROFILE_FILE
    try:
        loaded = yaml.safe_load(profile_file.read_text())
        profile = loaded["/**"]["ros__parameters"]["profile"]
        file_values = {name: profile[key] for name, key, _ in PROFILE}
    except (OSError, KeyError, TypeError, yaml.YAMLError) as error:
        return False, f"cannot read {profile_file.name}: {error}", True
    wrong_file = {n: file_values[n] for n, _, v in PROFILE
                  if not same(n, file_values[n], v)}
    if wrong_file:
        return (False, f"{profile_file.name} differs from the design: "
                       f"{wrong_file}", True)
    try:
        rig.cli.set("TriggerSelector", "FrameStart")
        camera = {name: rig.cli.get(name) for name, _, _ in PROFILE}
    except CameraError as error:
        return False, str(error)
    rig.facts["profile_readback"] = camera
    wrong = {n: camera[n] for n, _, _ in PROFILE
             if not same(n, camera[n], file_values[n])}
    return not wrong, f"camera {camera}; differs: {wrong or 'none'}"


def check_kept(rig: Rig) -> tuple:
    """Check E9b: reads back each kept feature of the file outside the profile.

    The SDK load returns success when it skips a feature, so only a readback
    shows that the camera holds the value of the file.
    """
    xml_path = Path(param(rig, "settings_file"))
    try:
        root = ElementTree.parse(xml_path).getroot()
    except (OSError, ElementTree.ParseError) as error:
        return False, f"cannot read {xml_path}: {error}"
    expected = {}
    for element in root.iter("Feature"):
        name = element.get("Name") or ""
        if name in READ_FEATURES:
            expected[name] = (element.get("Value")
                              or (element.text or "").strip())
    camera, wrong = {}, {}
    try:
        for name, raw in expected.items():
            camera[name] = rig.cli.get(name)
            want = int(raw) if READ_FEATURES[name] == "int" else raw
            if camera[name] != want:
                wrong[name] = {"file": raw, "camera": camera[name]}
    except (CameraError, ValueError) as error:
        return False, f"{error}; read so far {camera}"
    rig.facts["kept_readback"] = camera
    return (not wrong,
            f"kept features outside the profile: {camera or 'none'}; "
            f"differs: {wrong or 'none'}")


def check_probe(rig: Rig) -> tuple:
    argv = ["timeout", str(rig.settings["probe_timeout_s"]), "ros2", "run",
            "venimapping_camera", "camera_gateway_probe", "--ros-args",
            "-p", "enable_writes:=false", "-p", "exercise_stream:=false"]
    code, output, _ = rig.cli.shell.run(argv,
                                        rig.settings["probe_timeout_s"] + 15)
    (rig.log_dir / "gateway_probe.log").write_text(output)
    summary = [line for line in output.splitlines() if "probe complete" in line]
    return (code == 0 and any("all checks passed" in s for s in summary),
            f"exit {code}; {summary[-1].strip() if summary else 'no summary'}")


def p11_check(rig: Rig) -> None:
    """Tests P11: do written values survive a driver restart without a file."""
    cli = rig.cli
    result = {"holds": None, "detail": ""}
    rig.facts["p11"] = result
    try:
        pgid = rig.driver.launch("p11_write", [f"settings_file:={NO_FILE}"])
        if rig.driver.init_wait("p11_write") != 0:
            raise CameraError("the init wait on p11_write.log failed")
        if not cli.get("AcquisitionFrameRateEnable"):
            cli.set("AcquisitionFrameRateEnable", True)
        for name, value in PART_A:
            cli.set(name, value)
        written = {name: cli.get(name) for name, _ in PART_A}
        taken = [took(cli, n, v, written[n])[0] for n, v in PART_A]
        rig.driver.stop(pgid)
        if not all(taken):
            raise CameraError(f"the camera did not take {written}")
        pgid = rig.driver.launch("p11_read", [f"settings_file:={NO_FILE}"])
        if rig.driver.init_wait("p11_read") != 0:
            raise CameraError("the init wait on p11_read.log failed")
        after = {name: cli.get(name) for name, _ in PART_A}
        after["AcquisitionFrameRateEnable"] = cli.get(
            "AcquisitionFrameRateEnable")
        rig.driver.stop(pgid)
        # Compare with the values that the camera held, after its rounding.
        holds = (all(same(n, after[n], written[n]) for n, _ in PART_A)
                 and after["AcquisitionFrameRateEnable"] is True)
        result.update(holds=holds, written=written, after_restart=after,
                      detail="the values survived the restart" if holds else
                      "the camera did not keep the values across the restart")
    except CameraError as error:
        result["detail"] = f"inconclusive: {error}"
        rig.driver.stop_all()
    rig.record("P11", result["holds"], result["detail"])


def host_check(rig: Rig) -> None:
    code, output, _ = rig.cli.shell.run(
        ["sysctl", "net.core.rmem_max", "net.core.rmem_default"], 30)
    values = dict(re.findall(r"(net\.core\.\S+)\s*=\s*(\d+)", output))
    low = {k: v for k, v in values.items() if int(v) < 8388608}
    rig.facts["host"] = {"values": values, "below_8388608": low}
    rig.record("H1", True if code == 0 else None,
               f"{values}; below 8388608: {low or 'none'}")


# Exit checks 4 to 10 as (id, check, repairable). A failure of checks 4 to 8
# points at a step 1 file. Check 9 is repairable only when the profile file
# differs from the design, so its own failure says so.
EXIT_CHECKS = [
    ("E4", check_use_ros_time, True),
    ("E5", check_settings_file, True),
    ("E6", check_plugins, True),
    ("E7", check_publisher, True),
    ("E8", check_plugin_topics, True),
    ("E9", check_profile, False),
    ("E9b", check_kept, False),
    ("E10", check_probe, False),
]
