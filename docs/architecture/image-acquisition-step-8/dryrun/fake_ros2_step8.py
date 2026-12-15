#!/usr/bin/env python3
# ------------------------------------------------------------------------------
#  Filename: fake_ros2_step8.py
#
#  Purpose:  Step 8 dry-run ros2 wrapper. Extends shared fakelib camera state
#            with identity fields in status, both bringup and camera overlay
#            prefixes, extra XML-controlled baseline features, selector-drift
#            simulation, and post-XML-before-CLI-write fault injection.
#
#  Copyright (C) 2026 Logan Kaising.  All rights reserved.
# ------------------------------------------------------------------------------

from __future__ import annotations

import json
import os
import sys
import tempfile
import time
from pathlib import Path

sys.dont_write_bytecode = True

import yaml

HARNESS_DRYRUN = Path(__file__).resolve().parents[2] / "image-acquisition-harness/dryrun"
sys.path.insert(0, str(HARNESS_DRYRUN))
import fakelib  # noqa: E402

NODE = HARNESS_DRYRUN / "vimbax_camera_node"
INSTALL = Path(os.environ["HARNESS_FAKE_INSTALL"])
SHARE = INSTALL / "venimapping_bringup/share/venimapping_bringup"
TYPES = {"float": float, "int": int, "enum": str, "bool": bool}


def hang() -> int:
    print("waiting for service to become available...", flush=True)
    time.sleep(3600)
    return 1


def show(value) -> str:
    if isinstance(value, str):
        return repr(value)
    return repr(value) if isinstance(value, float) else str(value)


def driver_params(yaml_file: Path) -> dict:
    loaded = yaml.safe_load(yaml_file.read_text()) or {}
    params = {
        "use_ros_time": True,
        "settings_file": "",
        "image_raw.enable_pub_plugins": ["image_transport/raw"],
    }
    for _key, block in loaded.items():
        values = (block or {}).get("ros__parameters", {})
        for name, value in values.items():
            if name == "image_raw" and isinstance(value, dict):
                for sub, item in value.items():
                    params[f"image_raw.{sub}"] = item
            else:
                params[name] = value
    return params


def start_node(params: dict, prefix: str) -> None:
    handle, path = tempfile.mkstemp(suffix=".json", dir=str(fakelib.STATE))
    os.write(handle, json.dumps(params).encode())
    os.close(handle)
    os.execv(
        sys.executable,
        [sys.executable, str(NODE), "--params", path, "--prefix", prefix],
    )


def launch(args: list[str]) -> int:
    params = driver_params(SHARE / "config/camera.yaml")
    overrides = dict(arg.split(":=", 1) for arg in args[2:] if ":=" in arg)
    params["use_ros_time"] = yaml.safe_load(overrides.get("use_ros_time", "true"))
    params["settings_file"] = overrides.get(
        "settings_file", str(SHARE / "config/camera_settings.xml")
    )
    start_node(params, "[vimbax_camera_node-1] ")
    return 0


def run(args: list[str]) -> int:
    if args[:2] == ["vimbax_camera", "vimbax_camera_node"]:
        params_file = Path(args[args.index("--params-file") + 1])
        params = driver_params(params_file)
        start_node(params, "")
    print(f"fake ros2 run: unknown {args}", file=sys.stderr)
    return 1


def reply(srv_type: str, code: int = 0, text: str = "", **fields) -> int:
    error = f"error=vimbax_camera_msgs.msg.Error(code={code}, text={text!r})"
    parts = [f"{k}={show(v)}" for k, v in fields.items()]
    body = (
        ", ".join(parts[:1] + [error] + parts[1:])
        if srv_type == "FeatureBoolGet"
        else ", ".join([error] + parts)
    )
    print(
        f"requester: making request: vimbax_camera_msgs.srv.{srv_type}"
        f"_Request()\n\nresponse:\nvimbax_camera_msgs.srv.{srv_type}"
        f"_Response({body})\n"
    )
    return 0


def _consume_camera_flag(flag: str) -> bool:
    data = json.loads(fakelib.SCENARIO.read_text())
    cam_cfg = data.get("camera") or {}
    if cam_cfg.get(flag):
        cam_cfg[flag] = False
        fakelib.SCENARIO.write_text(json.dumps(data, indent=2))
        return True
    return False


def service(args: list[str]) -> int:
    name, srv_type = args[1], args[2].rsplit("/", 1)[1]
    request = json.loads(args[3]) if len(args) > 3 else {}
    if fakelib.driver() is None:
        return hang()
    leaf = name.split("/vimbax_camera/", 1)[1]
    scenario = fakelib.scenario()
    with fakelib.camera() as cam:
        features = cam["features"]
        fakelib.log("calls.log", f"{leaf} {json.dumps(request)}")
        if leaf == "status":
            if scenario.get("fail_status_after_xml"):
                drv = fakelib.driver() or {}
                sfile = (drv.get("params") or {}).get("settings_file", "")
                if sfile and sfile != "/nonexistent.xml":
                    if _consume_camera_flag("fail_status_after_xml"):
                        return reply(srv_type, code=-9, text="injected status error after xml load")
            # Real driver status iterates TriggerSelector and leaves ExposureActive.
            features["TriggerSelector"] = "ExposureActive"
            return reply(
                srv_type,
                streaming=cam["streaming"],
                width=1296,
                height=1032,
                pixel_format=features["PixelFormat"],
                device_serial_number=scenario.get("serial", "0GPF3"),
                device_id=scenario.get("device_id", "DEV_000A471E3D7C"),
                model_name=scenario.get("model", "Alvium G1-130 VSWIR"),
            )
        if leaf == "stream_stop":
            cam["streaming"] = False
            return reply(srv_type)
        feature = request["feature_name"]
        if leaf == "features/float_info_get":
            grid = feature == "ExposureTime" and scenario.get("exposure_grid")
            return reply(
                srv_type,
                min=1.0,
                max=1e7,
                inc=fakelib.EXPOSURE_INC if grid else 0.0,
                inc_available=bool(grid),
            )
        kind, verb = leaf.split("/", 1)[1].split("_")
        key = (
            f"TriggerMode@{features['TriggerSelector']}"
            if feature == "TriggerMode"
            else feature
        )
        if verb == "get":
            if feature == "ExposureTime" and _consume_camera_flag("fail_exposure_read_once"):
                return reply(srv_type, code=-11, text="injected read failure")
            if feature == "AcquisitionFrameRate" and not features["AcquisitionFrameRateEnable"]:
                return reply(srv_type, value=fakelib.rate_max(features))
            return reply(srv_type, value=features[key])
        value = TYPES[kind](request["value"])
        failing = scenario.get("fail_set_once", [])
        if [feature, value] in failing:
            failing.remove([feature, value])
            data = json.loads(fakelib.SCENARIO.read_text())
            data["camera"]["fail_set_once"] = failing
            fakelib.SCENARIO.write_text(json.dumps(data, indent=2))
            return reply(srv_type, code=-6, text="invalid access")
        if feature == "AcquisitionFrameRate" and not features["AcquisitionFrameRateEnable"]:
            return reply(srv_type, code=-6, text="invalid access")
        if feature == "ExposureTime" and scenario.get("exposure_grid"):
            value = fakelib.snap_exposure(value)
        features[key] = value
        part_a = feature == "AcquisitionFrameRate" and value == 20.0
    if part_a and not (fakelib.STATE / "part-a-written").exists():
        (fakelib.STATE / "part-a-written").touch()
        time.sleep(scenario.get("pause_after_part_a", 0))
    return reply(srv_type)


def main() -> int:
    args = sys.argv[1:]
    command = args[0]
    if command == "launch":
        return launch(args)
    if command == "run":
        return run(args[1:])
    if command == "service" and args[1] == "call":
        return service(args[1:])
    if command == "daemon":
        print("The daemon has been stopped")
        return 0
    if command == "pkg" and args[1] == "prefix":
        pkg = args[2]
        if pkg in ("venimapping_bringup", "venimapping_camera"):
            print(INSTALL / pkg)
            return 0
        print(f"/opt/fake/{pkg}")
        return 0
    if command == "node" and args[1] == "list":
        print("")
        return 0
    print(f"fake ros2 step8: unknown command {args}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
