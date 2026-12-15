# ------------------------------------------------------------------------------
#  Filename: vmbc_readonly.py
#
#  Purpose:  Reads camera discovery identity, exclusive availability, and the
#            untouched pre-driver feature state via libVmbC.so using strictly
#            read-only access (VmbAccessModeRead). Runs in a short subprocess
#            so GenTL resources are always released before vimbax_camera_node
#            opens the camera. Never calls any VmbC write or settings load.
#
#  Usage:    from camera import vmbc_readonly
#            python3 vmbc_readonly.py --lib <libVmbC.so> --serial 0GPF3 ...
#
#  Copyright (C) 2026 Logan Kaising.  All rights reserved.
# ------------------------------------------------------------------------------

from __future__ import annotations

import argparse
import ctypes
import json
import math
import shutil
import subprocess
import sys
from pathlib import Path

VMB_ERROR_SUCCESS = 0
VMB_ACCESS_MODE_READ = 2
VMB_ACCESS_MODE_EXCLUSIVE = 8

# All 13 features captured in strictly read-only mode (no selector mutation).
READONLY_FEATURES = (
    ("TriggerSelector", "enum"),
    ("PixelFormat", "enum"),
    ("Width", "int"),
    ("Height", "int"),
    ("TriggerMode", "enum"),
    ("ExposureTime", "float"),
    ("AcquisitionFrameRateEnable", "bool"),
    ("AcquisitionFrameRate", "float"),
    ("AcquisitionFrameRateMode", "enum"),
    ("ExposureAuto", "enum"),
    ("ExposureMode", "enum"),
    ("OffsetX", "int"),
    ("OffsetY", "int"),
)


class VmbCameraInfo(ctypes.Structure):
    _fields_ = [
        ("cameraIdString", ctypes.c_char_p),
        ("cameraIdExtended", ctypes.c_char_p),
        ("cameraName", ctypes.c_char_p),
        ("modelName", ctypes.c_char_p),
        ("serialString", ctypes.c_char_p),
        ("transportLayerHandle", ctypes.c_void_p),
        ("interfaceHandle", ctypes.c_void_p),
        ("localDeviceHandle", ctypes.c_void_p),
        ("streamHandles", ctypes.c_void_p),
        ("streamCount", ctypes.c_uint32),
        ("permittedAccess", ctypes.c_uint32),
    ]


def _decode(raw: bytes | None) -> str:
    return raw.decode("utf-8", errors="replace") if raw else ""


def _inspect_in_process(
    lib_path: str,
    expected_serial: str,
    expected_device_id: str,
    expected_model: str,
) -> dict:
    lib = ctypes.CDLL(lib_path)

    lib.VmbStartup.argtypes = [ctypes.c_char_p]
    lib.VmbStartup.restype = ctypes.c_int32
    lib.VmbShutdown.argtypes = []
    lib.VmbShutdown.restype = None
    lib.VmbCamerasList.argtypes = [
        ctypes.POINTER(VmbCameraInfo),
        ctypes.c_uint32,
        ctypes.POINTER(ctypes.c_uint32),
        ctypes.c_uint32,
    ]
    lib.VmbCamerasList.restype = ctypes.c_int32
    lib.VmbCameraOpen.argtypes = [
        ctypes.c_char_p,
        ctypes.c_uint32,
        ctypes.POINTER(ctypes.c_void_p),
    ]
    lib.VmbCameraOpen.restype = ctypes.c_int32
    lib.VmbCameraClose.argtypes = [ctypes.c_void_p]
    lib.VmbCameraClose.restype = ctypes.c_int32
    lib.VmbFeatureEnumGet.argtypes = [
        ctypes.c_void_p,
        ctypes.c_char_p,
        ctypes.POINTER(ctypes.c_char_p),
    ]
    lib.VmbFeatureEnumGet.restype = ctypes.c_int32
    lib.VmbFeatureIntGet.argtypes = [
        ctypes.c_void_p,
        ctypes.c_char_p,
        ctypes.POINTER(ctypes.c_int64),
    ]
    lib.VmbFeatureIntGet.restype = ctypes.c_int32
    lib.VmbFeatureFloatGet.argtypes = [
        ctypes.c_void_p,
        ctypes.c_char_p,
        ctypes.POINTER(ctypes.c_double),
    ]
    lib.VmbFeatureFloatGet.restype = ctypes.c_int32
    lib.VmbFeatureFloatIncrementQuery.argtypes = [
        ctypes.c_void_p,
        ctypes.c_char_p,
        ctypes.POINTER(ctypes.c_uint8),
        ctypes.POINTER(ctypes.c_double),
    ]
    lib.VmbFeatureFloatIncrementQuery.restype = ctypes.c_int32
    lib.VmbFeatureBoolGet.argtypes = [
        ctypes.c_void_p,
        ctypes.c_char_p,
        ctypes.POINTER(ctypes.c_uint8),
    ]
    lib.VmbFeatureBoolGet.restype = ctypes.c_int32

    err = lib.VmbStartup(None)
    if err != VMB_ERROR_SUCCESS:
        return {"ok": False, "error": f"VmbStartup failed with code {err}"}
    handle = ctypes.c_void_p()
    try:
        count = ctypes.c_uint32(0)
        err = lib.VmbCamerasList(None, 0, ctypes.byref(count), 0)
        if err != VMB_ERROR_SUCCESS:
            return {"ok": False, "error": f"VmbCamerasList count failed ({err})"}
        if count.value == 0:
            return {"ok": False, "error": "no camera discovered by Vimba X SDK"}
        entries = (VmbCameraInfo * count.value)()
        found = ctypes.c_uint32(0)
        err = lib.VmbCamerasList(
            entries, count.value, ctypes.byref(found), ctypes.sizeof(VmbCameraInfo)
        )
        if err != VMB_ERROR_SUCCESS:
            return {"ok": False, "error": f"VmbCamerasList fetch failed ({err})"}

        discovered = []
        matches = []
        for idx in range(found.value):
            item = entries[idx]
            rec = {
                "device_id": _decode(item.cameraIdString),
                "extended_id": _decode(item.cameraIdExtended),
                "display_name": _decode(item.cameraName),
                "model_name": _decode(item.modelName),
                "serial": _decode(item.serialString),
                "permitted_access": int(item.permittedAccess),
                "exclusive_available": bool(
                    item.permittedAccess & VMB_ACCESS_MODE_EXCLUSIVE
                ),
                "read_available": bool(item.permittedAccess & VMB_ACCESS_MODE_READ),
            }
            discovered.append(rec)
            serial_ok = not expected_serial or rec["serial"] == expected_serial
            id_ok = not expected_device_id or rec["device_id"] == expected_device_id
            model_ok = not expected_model or rec["model_name"] == expected_model
            if serial_ok and id_ok and model_ok:
                matches.append(rec)

        if not matches:
            return {
                "ok": False,
                "error": (
                    f"expected camera (serial={expected_serial!r}, "
                    f"device_id={expected_device_id!r}, model={expected_model!r}) "
                    f"not found among {len(discovered)} discovery entries"
                ),
                "discovered": discovered,
            }
        # Multiple transport interfaces can expose the same physical camera,
        # so select the matching entry that permits read/exclusive access.
        chosen = next(
            (m for m in matches if m["exclusive_available"] and m["read_available"]),
            matches[0],
        )
        if not chosen["exclusive_available"]:
            return {
                "ok": False,
                "error": (
                    f"camera {chosen['device_id']} (serial {chosen['serial']}) "
                    f"does not permit exclusive access (permitted_access="
                    f"{chosen['permitted_access']}); another consumer may hold it"
                ),
                "camera": chosen,
                "discovered": discovered,
            }
        if not chosen["read_available"]:
            return {
                "ok": False,
                "error": (
                    f"camera {chosen['device_id']} does not permit read-only access"
                ),
                "camera": chosen,
                "discovered": discovered,
            }

        open_id = chosen["extended_id"] or chosen["device_id"]
        err = lib.VmbCameraOpen(
            open_id.encode("utf-8"), VMB_ACCESS_MODE_READ, ctypes.byref(handle)
        )
        if err != VMB_ERROR_SUCCESS:
            return {
                "ok": False,
                "error": f"VmbCameraOpen(Read) failed for {open_id} with code {err}",
                "camera": chosen,
                "discovered": discovered,
            }

        features: dict[str, object] = {}
        for name, kind in READONLY_FEATURES:
            cname = name.encode("utf-8")
            if kind == "enum":
                val = ctypes.c_char_p()
                err = lib.VmbFeatureEnumGet(handle, cname, ctypes.byref(val))
                if err != VMB_ERROR_SUCCESS:
                    return {
                        "ok": False,
                        "error": f"VmbFeatureEnumGet({name}) failed ({err})",
                        "camera": chosen,
                    }
                features[name] = _decode(val.value)
            elif kind == "int":
                val = ctypes.c_int64()
                err = lib.VmbFeatureIntGet(handle, cname, ctypes.byref(val))
                if err != VMB_ERROR_SUCCESS:
                    return {
                        "ok": False,
                        "error": f"VmbFeatureIntGet({name}) failed ({err})",
                        "camera": chosen,
                    }
                features[name] = int(val.value)
            elif kind == "float":
                val = ctypes.c_double()
                err = lib.VmbFeatureFloatGet(handle, cname, ctypes.byref(val))
                if err != VMB_ERROR_SUCCESS:
                    return {
                        "ok": False,
                        "error": f"VmbFeatureFloatGet({name}) failed ({err})",
                        "camera": chosen,
                    }
                fval = float(val.value)
                if not math.isfinite(fval):
                    return {
                        "ok": False,
                        "error": f"VmbFeatureFloatGet({name}) returned non-finite {fval}",
                        "camera": chosen,
                    }
                features[name] = fval
            elif kind == "bool":
                val = ctypes.c_uint8()
                err = lib.VmbFeatureBoolGet(handle, cname, ctypes.byref(val))
                if err != VMB_ERROR_SUCCESS:
                    return {
                        "ok": False,
                        "error": f"VmbFeatureBoolGet({name}) failed ({err})",
                        "camera": chosen,
                    }
                features[name] = bool(val.value)
        metadata: dict[str, object] = {}
        pkt = ctypes.c_int64()
        if lib.VmbFeatureIntGet(handle, b"GevSCPSPacketSize", ctypes.byref(pkt)) == VMB_ERROR_SUCCESS:
            metadata["GevSCPSPacketSize"] = int(pkt.value)
        inc_avail = ctypes.c_uint8()
        inc_val = ctypes.c_double()
        if (
            lib.VmbFeatureFloatIncrementQuery(
                handle, b"ExposureTime", ctypes.byref(inc_avail), ctypes.byref(inc_val)
            )
            == VMB_ERROR_SUCCESS
            and bool(inc_avail.value)
            and math.isfinite(float(inc_val.value))
            and float(inc_val.value) > 0.0
        ):
            metadata["ExposureTime_inc"] = float(inc_val.value)
        return {
            "ok": True,
            "camera": chosen,
            "discovered_count": len(discovered),
            "features": features,
            "metadata": metadata,
        }
    finally:
        if handle.value:
            lib.VmbCameraClose(handle)
        lib.VmbShutdown()


def is_fake_ros2(env: dict[str, str]) -> bool:
    """Returns True when PATH resolves ros2 to a dry-run fake wrapper."""
    if env.get("HARNESS_FAKE_STATE"):
        return True
    ros2 = shutil.which("ros2", path=env.get("PATH"))
    if not ros2:
        return False
    try:
        head = Path(ros2).read_text(errors="replace")[:300]
    except OSError:
        return False
    return "fake_ros2" in head


def probe(camera_settings: dict, env: dict[str, str], timeout_s: float = 30.0) -> dict | None:
    """Runs the strictly read-only VmbC probe in a subprocess, or returns None
    when vmbc_lib is not configured or a dry-run fake ros2 is active."""
    lib_path = camera_settings.get("vmbc_lib")
    if not lib_path or is_fake_ros2(env):
        return None
    if not Path(lib_path).is_file():
        return {"ok": False, "error": f"VmbC library not found: {lib_path}"}
    argv = [
        sys.executable,
        str(Path(__file__).resolve()),
        "--lib",
        str(lib_path),
        "--serial",
        str(camera_settings.get("expected_serial") or camera_settings.get("camera_id") or ""),
        "--device-id",
        str(camera_settings.get("expected_device_id") or ""),
        "--model",
        str(camera_settings.get("expected_model") or ""),
    ]
    try:
        result = subprocess.run(
            argv,
            env=env,
            capture_output=True,
            text=True,
            stdin=subprocess.DEVNULL,
            timeout=timeout_s,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        return {"ok": False, "error": f"VmbC read-only probe failed: {error}"}
    try:
        return json.loads(result.stdout)
    except json.JSONDecodeError:
        detail = (result.stderr or result.stdout).strip()[:400]
        return {
            "ok": False,
            "error": f"VmbC read-only probe exit {result.returncode}: {detail}",
        }


def compare_features(before: dict, after: dict, tolerance: float = 0.001) -> list[dict]:
    """Compares two read-only feature maps and returns any differences."""
    diffs = []
    for name, kind in READONLY_FEATURES:
        if name not in before or name not in after:
            continue
        if name == "AcquisitionFrameRate" and not before.get(
            "AcquisitionFrameRateEnable", True
        ):
            # Read-only derived rate when frame rate control is disabled.
            continue
        bval, aval = before[name], after[name]
        if kind == "float":
            if abs(float(bval) - float(aval)) > tolerance:
                diffs.append({"name": name, "before": bval, "after": aval})
        elif bval != aval:
            diffs.append({"name": name, "before": bval, "after": aval})
    return diffs


def compare_probes(
    before_probe: dict | None, after_probe: dict | None, tolerance: float = 0.001
) -> tuple[list[dict], list[str]]:
    """Compares two read-only VmbC probe records and returns (diffs, notes).

    Every writable feature is compared strictly. Only when GevSCPSPacketSize
    actually changed between probes (for example when vimbax_camera_node runs
    GVSPAdjustPacketSize on first open after power-on), an ExposureTime shift
    within one finite positive ExposureTime increment is recorded in notes
    rather than failing as unexpected drift.
    """
    before_feats = (before_probe or {}).get("features") or {}
    after_feats = (after_probe or {}).get("features") or {}
    before_meta = (before_probe or {}).get("metadata") or {}
    after_meta = (after_probe or {}).get("metadata") or {}
    raw_diffs = compare_features(before_feats, after_feats, tolerance=tolerance)
    b_pkt = before_meta.get("GevSCPSPacketSize")
    a_pkt = after_meta.get("GevSCPSPacketSize")
    pkt_changed = (
        isinstance(b_pkt, int)
        and isinstance(a_pkt, int)
        and not isinstance(b_pkt, bool)
        and not isinstance(a_pkt, bool)
        and b_pkt != a_pkt
    )
    exp_inc = after_meta.get("ExposureTime_inc")
    valid_inc = (
        isinstance(exp_inc, (int, float))
        and not isinstance(exp_inc, bool)
        and math.isfinite(float(exp_inc))
        and float(exp_inc) > 0.0
    )
    diffs: list[dict] = []
    notes: list[str] = []
    for item in raw_diffs:
        if item["name"] == "ExposureTime" and pkt_changed and valid_inc:
            delta = abs(float(item["after"]) - float(item["before"]))
            if delta <= float(exp_inc):
                notes.append(
                    f"GVSPAdjustPacketSize changed GevSCPSPacketSize "
                    f"{b_pkt} -> {a_pkt}; ExposureTime quantized "
                    f"{item['before']} -> {item['after']} us "
                    f"(delta {delta:.3f} <= inc {float(exp_inc):.3f} us)"
                )
                continue
        diffs.append(item)
    return diffs, notes


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Read-only VmbC camera identity and feature probe."
    )
    parser.add_argument("--lib", required=True)
    parser.add_argument("--serial", default="")
    parser.add_argument("--device-id", default="")
    parser.add_argument("--model", default="")
    args = parser.parse_args()
    data = _inspect_in_process(args.lib, args.serial, args.device_id, args.model)
    print(json.dumps(data))
    return 0 if data.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
