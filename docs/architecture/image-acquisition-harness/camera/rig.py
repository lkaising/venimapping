# ------------------------------------------------------------------------------
#  Filename: rig.py
#
#  Purpose:  Does the camera work that the harness steps share: driver
#            launches with log capture, the init waits, feature reads and
#            writes through the ros2 CLI with the write allow-list, the
#            settings file save, bring-up part A, the exit check loop, and
#            the snapshot and restore of the camera.
#
#  Usage:    from camera import rig
#
#  Copyright (C) 2026 Logan Kaising.  All rights reserved.
# ------------------------------------------------------------------------------

from __future__ import annotations

import ast
import json
import math
import re
import shlex
import subprocess
from pathlib import Path
from typing import Callable

from core.build import Shell
from core.common import excerpt, group_pids, kill_group, pids_named

# --- Configuration ------------------------------------------------------------

INIT_LINE = "Initialization done!"
LOAD_LINE = "Loading settings from file"
NO_FILE = "/nonexistent.xml"
TOLERANCE = 0.001

SERVICE_TYPES = {
    "float": ("FeatureFloatGet", "FeatureFloatSet"),
    "int": ("FeatureIntGet", "FeatureIntSet"),
    "enum": ("FeatureEnumGet", "FeatureEnumSet"),
    "bool": ("FeatureBoolGet", "FeatureBoolSet"),
}

# Each feature that a camera stage or its checks write. The runner refuses a
# write to any other feature, so it cannot change IP settings, firmware, or
# user sets.
FEATURES = {
    "PixelFormat": "enum",
    "Width": "int",
    "Height": "int",
    "TriggerSelector": "enum",
    "TriggerMode": "enum",
    "ExposureTime": "float",
    "AcquisitionFrameRateEnable": "bool",
    "AcquisitionFrameRate": "float",
}

ERROR_RE = re.compile(
    r"error=vimbax_camera_msgs\.msg\.Error\(code=(-?\d+), "
    r"text=('(?:[^'\\]|\\.)*'|\"(?:[^\"\\]|\\.)*\")\)")
VALUE_RE = re.compile(
    r"[(,]\s*value=('(?:[^'\\]|\\.)*'|\"(?:[^\"\\]|\\.)*\"|[^,()]+)")
STATUS_STR_RE = {
    field: re.compile(
        rf"\b{field}=('(?:[^'\\]|\\.)*'|\"(?:[^\"\\]|\\.)*\")"
    )
    for field in ("device_serial_number", "device_id", "model_name", "display_name")
}


class CameraError(Exception):
    """A camera or driver step failed in a way that a file change cannot fix."""


class CheckFailed(Exception):
    """A check with a fixed pass rule failed."""

    def __init__(self, check: str, detail: str, repairable: bool) -> None:
        super().__init__(f"{check}: {detail}")
        self.check = check
        self.detail = detail
        self.repairable = repairable


# --- Commands -----------------------------------------------------------------


class Cli:
    """Calls the driver services through `ros2 service call`."""

    def __init__(self, shell: Shell, namespace: str, timeout_s: float,
                 on_write: Callable[[], None],
                 read_features: dict[str, str] | None = None,
                 on_selector_restore: Callable[[str], None] | None = None) -> None:
        self.shell = shell
        self.namespace = namespace.rstrip("/")
        self.timeout_s = timeout_s
        self.on_write = on_write
        self.read_features = read_features or {}
        self.on_selector_restore = on_selector_restore
        self.status_forbidden = ""

    def call(self, service: str, srv_type: str, request: dict | None) -> str:
        argv = ["timeout", str(int(self.timeout_s)), "ros2", "service", "call",
                f"{self.namespace}/{service}",
                f"vimbax_camera_msgs/srv/{srv_type}"]
        if request is not None:
            argv.append(json.dumps(request))
        code, output, _ = self.shell.run(argv, self.timeout_s + 15)
        if code != 0 or "response:" not in output:
            raise CameraError(f"{service} call ended with exit {code}: "
                              f"{excerpt(output, 300)}")
        response = output.split("response:", 1)[1].strip()
        match = ERROR_RE.search(response)
        if match is None:
            raise CameraError(f"{service} reply has no error field: "
                              f"{excerpt(response, 300)}")
        if int(match.group(1)) != 0:
            raise CameraError(f"{service} returned error {match.group(1)} "
                              f"{match.group(2)}")
        return ERROR_RE.sub("error=_", response)

    def get(self, name: str):
        kind = FEATURES.get(name) or self.read_features[name]
        reply = self.call(f"features/{kind}_get", SERVICE_TYPES[kind][0],
                          {"feature_name": name})
        return parse_value(kind, reply)

    def float_increment_info(self, name: str) -> tuple[bool, float]:
        """Returns (inc_available, inc) for a float feature."""
        reply = self.call("features/float_info_get", "FeatureFloatInfoGet",
                          {"feature_name": name})
        available = re.search(r"\binc_available=(True|False)", reply)
        inc = re.search(r"\binc=([-+0-9.eE]+|nan|inf|-inf)", reply, re.IGNORECASE)
        if available is None or inc is None:
            raise CameraError(f"float info reply has no increment: "
                              f"{excerpt(reply, 300)}")
        return available.group(1) == "True", float(inc.group(1))

    def float_increment(self, name: str) -> float | None:
        """Returns the write increment of a float feature, or None."""
        available, value = self.float_increment_info(name)
        return value if available and math.isfinite(value) and value > 0 else None

    def set(self, name: str, value) -> None:
        if name not in FEATURES:
            raise CameraError(f"the runner refuses a write to {name}")
        kind = FEATURES[name]
        self.on_write()
        self.call(f"features/{kind}_set", SERVICE_TYPES[kind][1],
                  {"feature_name": name, "value": value})

    def set_trigger_selector_internal(self, value: str) -> None:
        """Writes TriggerSelector for snapshot/status preservation only."""
        if self.on_selector_restore is not None:
            self.on_selector_restore(value)
        self.call("features/enum_set", SERVICE_TYPES["enum"][1],
                  {"feature_name": "TriggerSelector", "value": value})

    def restore_selector(self, original: str) -> str:
        """Restores TriggerSelector to original if it moved, and verifies readback."""
        current = self.get("TriggerSelector")
        if current != original:
            self.set_trigger_selector_internal(original)
            current = self.get("TriggerSelector")
        if current != original:
            raise CameraError(
                f"TriggerSelector restore failed: expected {original!r}, "
                f"read {current!r}"
            )
        return current

    def status(self) -> dict:
        """Calls the driver status service and parses streaming and identity."""
        if self.status_forbidden:
            raise CameraError(f"a status call is not allowed now: "
                              f"{self.status_forbidden}")
        reply = self.call("status", "Status", None)
        match = re.search(r"streaming=(True|False)", reply)
        if match is None:
            raise CameraError(f"status reply has no streaming field: "
                              f"{excerpt(reply, 300)}")
        info: dict = {"streaming": match.group(1) == "True"}
        for field, pattern in STATUS_STR_RE.items():
            found = pattern.search(reply)
            if found is not None:
                try:
                    info[field] = str(ast.literal_eval(found.group(1)))
                except (ValueError, SyntaxError):
                    info[field] = found.group(1)
        return info

    def streaming(self) -> bool:
        return bool(self.status()["streaming"])

    def stream_stop(self) -> None:
        self.call("stream_stop", "StreamStartStop", None)

    def save(self, path: Path, allowed_roots: list[Path]) -> None:
        path = path.resolve()
        if path.suffix != ".xml":
            raise CameraError(f"the runner refuses a settings save to {path}: "
                              f"the name must end in .xml")
        if not any(path.is_relative_to(root.resolve())
                   for root in allowed_roots):
            raise CameraError(f"the runner refuses a settings save to {path}: "
                              f"it is outside {allowed_roots}")
        self.on_write()
        self.call("settings/save", "SettingsLoadSave", {"filename": str(path)})


def check_identity(info: dict, settings: dict) -> None:
    """Verifies camera identity fields against configured expectations."""
    checks = (
        ("expected_serial", "device_serial_number", "serial"),
        ("expected_device_id", "device_id", "device_id"),
        ("expected_model", "model_name", "model"),
    )
    mismatches = []
    for cfg_key, field, label in checks:
        want = settings.get(cfg_key)
        if not want:
            continue
        got = info.get(field)
        if got != want:
            mismatches.append(f"{label} expected {want!r}, got {got!r}")
    if mismatches:
        raise CameraError("unexpected camera identity: " + "; ".join(mismatches))


def parse_value(kind: str, reply: str):
    match = VALUE_RE.search(reply)
    if match is None:
        raise CameraError(f"reply has no value field: {excerpt(reply, 300)}")
    raw = match.group(1).strip()
    try:
        if kind == "float":
            return float(raw)
        if kind == "int":
            return int(raw)
        if kind == "bool":
            return {"True": True, "False": False}[raw]
        return str(ast.literal_eval(raw))
    except (ValueError, KeyError, SyntaxError) as error:
        raise CameraError(f"cannot read a {kind} from {raw!r}: {error}")


def same(name: str, left, right) -> bool:
    if FEATURES.get(name) == "float":
        return abs(float(left) - float(right)) <= TOLERANCE
    return left == right


def took(cli: Cli, name: str, written, read) -> tuple[bool, str]:
    """Decides if the camera took a written value.

    The design asks for a readback within 0.001. The camera rounds a float
    write to its own increment, for example ExposureTime 10000.0 to
    10004.707. So a float readback also passes when it is within one
    increment of the written value. The report lists each such rounding.
    """
    if same(name, read, written):
        return True, "exact"
    if FEATURES.get(name) != "float":
        return False, f"wrote {written}, read {read}"
    inc = cli.float_increment(name)
    if inc is not None and abs(float(read) - float(written)) <= inc * 1.0001:
        return True, (f"rounded: wrote {written}, the camera holds {read}, "
                      f"increment {inc}")
    return False, f"wrote {written}, read {read}, increment {inc}"


# --- Driver launches ----------------------------------------------------------


class Driver:
    """Starts each driver in its own process group and stops it again."""

    def __init__(self, shell: Shell, settings: dict, bare_params: Path,
                 on_launch: Callable[[int], None],
                 on_stop: Callable[[int], None],
                 on_before_xml_launch: Callable[[str], None] | None = None) -> None:
        self.shell = shell
        self.settings = settings
        self.bare_params = bare_params
        self.on_launch = on_launch
        self.on_stop = on_stop
        self.on_before_xml_launch = on_before_xml_launch
        self.processes: dict[int, subprocess.Popen] = {}
        self.init_waits: dict[str, dict] = {}

    def launch(self, name: str, args: list[str] | None = None,
               bare: bool = False) -> int:
        """Starts a driver whose console output goes through tee to name.log."""
        existing = pids_named(self.settings["driver_process"])
        if existing:
            raise CameraError(
                f"refusing to launch {name}: another camera driver is already "
                f"running ({existing})"
            )
        loads_xml = (not bare) and not any(
            arg == f"settings_file:={NO_FILE}" for arg in (args or [])
        )
        if loads_xml and self.on_before_xml_launch is not None:
            self.on_before_xml_launch(name)
        if bare:
            command = ["ros2", "run", "vimbax_camera", "vimbax_camera_node",
                       "--ros-args", "-r",
                       f"__ns:={self.settings['namespace']}",
                       "-r", "__node:=vimbax_camera",
                       "--params-file", str(self.bare_params)]
        else:
            command = ["ros2", "launch", "venimapping_bringup",
                       "camera.launch.py", *(args or [])]
        line = f"{shlex.join(command)} 2>&1 | tee {shlex.quote(name + '.log')}"
        self.shell.note(f"$ {line}  (started in the background)")
        process = subprocess.Popen(
            ["bash", "-c", line], cwd=self.shell.cwd, env=self.shell.env,
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL, start_new_session=True)
        self.processes[process.pid] = process
        self.on_launch(process.pid)
        return process.pid

    def init_wait(self, name: str) -> int:
        """Runs the init wait of design section 10 on name.log.

        Returns the status of the wait.
        """
        limit = self.settings["init_wait_s"]
        argv = ["timeout", str(limit), "sh", "-c",
                'until grep -qF "Initialization done!" "$1"; '
                'do sleep 0.5; done', "sh", f"{name}.log"]
        code, _, elapsed = self.shell.run(argv, limit + 15)
        self.init_waits[name] = {"status": code, "seconds": round(elapsed, 2),
                                 "limit_s": limit}
        return code

    def stop(self, pgid: int) -> None:
        kill_group(pgid, self.settings["stop_grace_s"])
        process = self.processes.pop(pgid, None)
        if process is not None:
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                pass
        left = group_pids(pgid)
        self.shell.note(f"# stopped driver group {pgid}; processes left: {left}")
        if left:
            raise CameraError(f"driver group {pgid} did not stop: {left}")
        self.on_stop(pgid)
        self.shell.run(["ros2", "daemon", "stop"], 30)

    def stop_all(self) -> None:
        for pgid in list(self.processes):
            self.stop(pgid)


def write_bare_params(path: Path, settings: dict) -> None:
    """Writes the parameter file for a driver that loads no settings file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "# Written by the step 1 runner for a driver without settings_file.\n"
        "/**/vimbax_camera:\n"
        "  ros__parameters:\n"
        f"    camera_id: \"{settings['camera_id']}\"\n"
        "    autostream: 0\n"
        "    buffer_count: 7\n")


# --- Snapshot and restore -----------------------------------------------------


def snapshot(
    cli: Cli,
    extra_features: dict[str, str] | None = None,
    original_selector: str | None = None,
    expected_identity: dict | None = None,
) -> dict:
    """Reads each feature in FEATURES (and optional extra read-only features).

    Calls status before FrameStart selection and always restores TriggerSelector
    to original_selector (or the pre-status selector) in a finally block.
    """
    orig_selector = (
        original_selector if original_selector is not None else cli.get("TriggerSelector")
    )
    restore_error: Exception | None = None
    values: dict = {}
    identity_ok = False
    was_streaming = False
    try:
        info = cli.status()
        if expected_identity:
            check_identity(info, expected_identity)
        identity_ok = True
        if info["streaming"]:
            was_streaming = True
            raise CameraError("the camera was streaming at the snapshot")
        values["TriggerSelector"] = orig_selector
        for name in ("PixelFormat", "Width", "Height"):
            values[name] = cli.get(name)
        cli.set_trigger_selector_internal("FrameStart")
        values["TriggerMode"] = cli.get("TriggerMode")
        for name in ("ExposureTime", "AcquisitionFrameRateEnable",
                     "AcquisitionFrameRate"):
            values[name] = cli.get(name)
        if extra_features:
            values["extra_features"] = {
                name: cli.get(name) for name in extra_features
            }
    finally:
        if identity_ok and not was_streaming:
            try:
                cli.restore_selector(orig_selector)
            except Exception as err:  # noqa: BLE001
                restore_error = err
    if restore_error is not None:
        raise CameraError(
            f"could not restore TriggerSelector after snapshot: {restore_error}"
        ) from restore_error
    return values


def restore(
    cli: Cli,
    baseline: dict,
    extra_features: dict[str, str] | None = None,
    expected_identity: dict | None = None,
) -> dict:
    """Writes back each baseline value that differs, in a safe order.

    Never writes read-only features or AcquisitionFrameRate when rate control
    started disabled. Verifies camera identity before any write when configured.
    """
    changed = []

    def put(name: str, value) -> None:
        if not same(name, cli.get(name), value):
            cli.set(name, value)
            changed.append(name)

    info = cli.status()
    if expected_identity:
        check_identity(info, expected_identity)
    if info["streaming"]:
        cli.stream_stop()
        if cli.streaming():
            raise CameraError("the driver still reports streaming after stop")
    for name in ("PixelFormat", "Width", "Height"):
        put(name, baseline[name])
    cli.set("TriggerSelector", "FrameStart")
    put("TriggerMode", baseline["TriggerMode"])
    put("ExposureTime", baseline["ExposureTime"])
    rate_enabled = bool(baseline["AcquisitionFrameRateEnable"])
    if rate_enabled:
        put("AcquisitionFrameRateEnable", True)
        put("AcquisitionFrameRate", baseline["AcquisitionFrameRate"])
    else:
        # The rate is read only and derived while the enable is false.
        put("AcquisitionFrameRateEnable", False)

    mismatched = []
    verified = []
    derived_rate = None
    cli.set("TriggerSelector", "FrameStart")
    for name in FEATURES:
        if name == "TriggerSelector":
            continue
        if name == "AcquisitionFrameRate" and not rate_enabled:
            derived_rate = cli.get("AcquisitionFrameRate")
            continue
        current = cli.get(name)
        if not same(name, current, baseline[name]):
            mismatched.append({"name": name, "expected": baseline[name],
                               "actual": current})
        else:
            verified.append(name)

    extra_baseline = baseline.get("extra_features") or {}
    extra_checked: dict = {}
    if extra_baseline:
        for name, expected in extra_baseline.items():
            current = cli.get(name)
            extra_checked[name] = current
            if current != expected:
                mismatched.append({"name": name, "expected": expected,
                                   "actual": current})

    cli.set("TriggerSelector", baseline["TriggerSelector"])
    current = cli.get("TriggerSelector")
    if current != baseline["TriggerSelector"]:
        mismatched.append({"name": "TriggerSelector",
                           "expected": baseline["TriggerSelector"],
                           "actual": current})
    else:
        verified.append("TriggerSelector")
    if mismatched:
        raise CameraError(f"features differ after the restore: {mismatched}")
    report: dict = {"restored": changed, "verified": verified}
    if not rate_enabled:
        report["rate_control_disabled"] = True
        report["derived_frame_rate_hz"] = derived_rate
        report["baseline_derived_frame_rate_hz"] = baseline.get("AcquisitionFrameRate")
    if extra_checked:
        report["extra_features_verified"] = extra_checked
    return report


# --- Rig sessions -------------------------------------------------------------


class Rig:
    """One camera stage. It collects check results and the init waits."""

    def __init__(self, cli: Cli, driver: Driver, log_dir: Path,
                 ensure_baseline: Callable[[], None], worktree: Path,
                 settings: dict, install_prefix: Path | None,
                 mark_mutated: Callable[[str], None] | None = None) -> None:
        self.cli = cli
        self.driver = driver
        self.log_dir = log_dir
        self.ensure_baseline = ensure_baseline
        self.mark_mutated = mark_mutated or (lambda reason: None)
        self.worktree = worktree
        self.settings = settings
        self.install_prefix = install_prefix
        self.checks: list[dict] = []
        self.facts: dict = {}

    def record(self, check: str, passed: bool | None, detail: str) -> None:
        self.checks.append({"id": check, "passed": passed, "detail": detail})
        self.cli.shell.note(f"# check {check}: "
                            f"{'PASS' if passed else 'FAIL'} {detail}")

    def fail(self, check: str, detail: str, repairable: bool) -> None:
        self.record(check, False, detail)
        raise CheckFailed(check, detail, repairable)

    def log_text(self, name: str) -> str:
        path = self.log_dir / f"{name}.log"
        return path.read_text(errors="replace") if path.exists() else ""

    def wait_for_init(self, check: str, name: str) -> None:
        code = self.driver.init_wait(name)
        wait = self.driver.init_waits[name]
        if code != 0:
            self.fail(check, f"the init wait on {name}.log ended with status "
                             f"{code} after {wait['seconds']} s", False)
        self.record(check, True, f"init wait on {name}.log ended with status "
                                 f"0 after {wait['seconds']} s")

    def grep_load(self, *names: str) -> tuple[int, str]:
        argv = ["grep", "-F", LOAD_LINE, *[f"{n}.log" for n in names]]
        code, output, _ = self.cli.shell.run(argv, 30)
        return code, output.strip()

    def result(self) -> dict:
        return {"checks": self.checks, "init_waits": self.driver.init_waits,
                "facts": self.facts}

    def run_checks(self, checks: list[tuple[str, Callable, bool]]) -> list:
        """Runs each check in order and returns the failures.

        A check returns (passed, detail) or (passed, detail, repairable). The
        third value replaces the default flag of the check for this failure.
        """
        failures = []
        for check_id, function, repairable in checks:
            passed, detail, *override = function(self)
            self.record(check_id, passed, detail)
            if not passed:
                failures.append({"id": check_id, "detail": detail,
                                 "repairable": (override[0] if override
                                                else repairable)})
        return failures


# --- Bring-up part A ----------------------------------------------------------


def part_a(
    rig: Rig,
    writes: list[tuple[str, float]],
    profile: dict,
    step11_validator: Callable[[Rig, list[tuple[str, float]], dict, dict, bool], None] | None = None,
    before_default_launch: Callable[[Rig], None] | None = None,
    bringup_repairable: bool = True,
) -> int:
    """Runs bring-up part A steps 1 to 16 of design section 10.

    writes holds the two values that steps 8 and 9 write, and profile holds
    the profile value of each feature. Step 11 fails a readback that equals
    the profile value, because then the reopen cannot show a load. The
    driver of steps 13 to 16 stays up for the exit checks of the step.
    Returns its process group.
    """
    cli = rig.cli
    driver = rig.driver

    if Path(NO_FILE).exists() or Path(NO_FILE).is_symlink():
        rig.fail(
            "A1",
            f"negative control path {NO_FILE} unexpectedly exists on disk; "
            f"refusing launch before baseline capture",
            False,
        )
    pgid = driver.launch("driver_control", [f"settings_file:={NO_FILE}"])
    rig.record("A1", True, f"launched with settings_file:={NO_FILE}")
    rig.wait_for_init("A2", "driver_control")
    rig.ensure_baseline()
    code, output = rig.grep_load("driver_control")
    if code > 1:
        rig.record("A3", False, f"grep error exit {code}: {output}")
        rig.fail("A4", f"grep failed on driver_control.log with exit {code}: {output}", False)
    rig.record("A3", code == 0 and bool(output), output or f"grep exit {code} (no match)")
    if code != 0 or not output:
        rig.fail("A4", "the capture does not show the failed-load line",
                 bringup_repairable)
    lines = rig.log_text("driver_control").splitlines()
    load_at = next(i for i, line in enumerate(lines) if LOAD_LINE in line)
    init_at = next(i for i, line in enumerate(lines) if INIT_LINE in line)
    in_order = load_at < init_at
    rig.facts["control_order"] = {"load_line": load_at + 1,
                                  "init_line": init_at + 1,
                                  "in_order": in_order}
    if not in_order:
        rig.fail(
            "A4",
            f"failed-load line ({load_at + 1}) did not precede init line ({init_at + 1})",
            bringup_repairable,
        )
    rig.record("A4", True, "the control log has the failed-load line before init")
    driver.stop(pgid)
    rig.record("A5", True, "stopped the control driver")

    if before_default_launch is not None:
        before_default_launch(rig)

    pgid = driver.launch("driver_a")
    rig.record("A6", True, "launched with the default arguments")
    rig.wait_for_init("A7", "driver_a")
    # A failed load in driver_a means that the launch file is at fault.
    loaded = LOAD_LINE not in rig.log_text("driver_a")
    try:
        if cli.streaming():
            rig.fail("A8", "the stream runs before the part A writes", False)
        for index, (name, value) in enumerate(writes):
            cli.set(name, value)
            rig.record(f"A{8 + index}", True, f"wrote {name} {value}")
        values = {name: cli.get(name) for name, _ in writes}
    except CameraError as error:
        rig.fail("A8", f"{error}; driver_a loaded the settings file: {loaded}",
                 bringup_repairable and (not loaded))
    rig.facts["part_a_readback"] = values
    rig.record("A10", True, f"read back {values}")
    if step11_validator is not None:
        step11_validator(rig, writes, values, profile, loaded)
    else:
        wrong, notes = {}, {}
        for name, value in writes:
            try:
                ok, note = took(cli, name, value, values[name])
            except CameraError as error:
                ok, note = False, str(error)
            if ok and same(name, values[name], profile[name]):
                ok, note = False, f"{note}; equal to the profile value"
            notes[name] = note
            if not ok:
                wrong[name] = values[name]
        rig.facts["part_a_rounding"] = {n: t for n, t in notes.items()
                                        if t != "exact"}
        if wrong:
            rig.fail("A11", f"the camera did not take the part A values: "
                            f"{wrong}; {notes}",
                     bringup_repairable and (not loaded))
        rig.record("A11", True,
                   "the readback is within 0.001 of each value" if not
                   rig.facts["part_a_rounding"] else
                   f"each value taken; design step 11 asks for 0.001, and the "
                   f"camera rounded: {rig.facts['part_a_rounding']}")
    driver.stop(pgid)
    rig.record("A12", True, "stopped driver_a")

    pgid = driver.launch("driver_b")
    rig.record("A13", True, "launched again with the default arguments")
    rig.wait_for_init("A14", "driver_b")
    code, output = rig.grep_load("driver_a", "driver_b")
    if code > 1:
        rig.record("A15", False, f"grep error exit {code}: {output}")
        rig.fail("A16", f"grep failed on driver_a.log/driver_b.log with exit {code}: {output}", False)
    rig.record("A15", code == 1 and not output,
               output or f"grep exit {code}, no match")
    if code != 1 or output:
        rig.fail("A16", f"driver_a.log or driver_b.log has a failed-load line: "
                        f"exit {code}: {output}",
                 bringup_repairable and (code == 0))
    rig.record("A16", True, "neither driver_a.log nor driver_b.log has the "
                            "failed-load line")
    return pgid
