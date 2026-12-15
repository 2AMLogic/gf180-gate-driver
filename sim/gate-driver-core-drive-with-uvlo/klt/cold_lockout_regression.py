#!/usr/bin/env python3
"""Focused three-point T1 item 5 cold-lockout regression (issue #807).

Reuses the requests emitted by the two existing item-5 generators:

    python3 sim/gate-driver-core-drive-with-uvlo/klt/gen_requests.py
    python3 sim/uvlo-trip-verification/klt/gen_requests.py
    python3 sim/gate-driver-core-drive-with-uvlo/klt/cold_lockout_regression.py \\
        generate sim/.work/cold-lockout

Subcommands:

- ``generate <outdir>`` slices ``request-nominal-main.json``,
  ``request-nominal-ss-cold-low.json`` and ``request-trip.json`` into three
  focused requests covering ``sf`` at 2.97/4.50 V (locked), ``ss`` at
  2.97/4.50 V (locked, DR-0020 on ``ipeak_source_a`` only) and ``sf`` at
  3.30/5.00 V (passing control), paired with standalone UVLO trip sweeps at
  ``sf`` and ``ss`` at -40 C. Each request points directly at the committed
  ``body.spice`` or ``body-trip.spice`` netlist.
- ``report`` pairs the three drive cases with the standalone UVLO thresholds,
  rehashes every repo-scoped ``environment.netlist_closure`` entry against the
  live tree, requires each input slot to record the expected drive or UVLO
  bench closure and the baseline to share the replay's netlist identity,
  checks tool/model provenance, verifies missing timing crossings
  remain explicit failures, and classifies each point as ``physical_lockout``,
  ``released_switching``, or ``input_or_measurement_discrepancy``.

The repo-scoped closure selection and live-file hashing behind the rehash
come from ``sim/harness/netlist_closure.py`` (issue #887), which
``verification/signoff/check_tier_report.py`` anchors the cited item-5
envelopes with too. This script imports it on the ``report`` path only, so
``generate`` still runs from a copy of this file beside its request inputs
with no harness package present.
"""

from __future__ import annotations

import argparse
import copy
import json
import os
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
SIM = HERE.parents[1]
REPO_ROOT = HERE.parents[2]
UVLO_KLT = SIM / "uvlo-trip-verification" / "klt"

TARGET_TEMP_C = -40.0
OPERATING_POINTS = (
    ("sf", 2.97, 4.5),
    ("ss", 2.97, 4.5),
    ("sf", 3.3, 5.0),
)
TIMING_ROWS = ("trise_s", "tfall_s", "tpdlh_s", "tpdhl_s")
REQUIRED_DRIVE_PROBES = ("uvlo_lockout_at_in_high", "uvlo_vout_at_in_high_v")
# Repo-scoped netlist closure each input slot must record. Hash closure alone
# only proves an envelope's files are intact, not that it is the expected bench.
EXPECTED_DRIVE_CLOSURE = frozenset(
    {
        "sim/gate-driver-core-drive-with-uvlo/klt/body.spice",
        "sim/gate-driver-core-drive-with-uvlo/klt/design.ngspice",
        "design/netlist/gate_driver_core.spice",
    }
)
EXPECTED_UVLO_CLOSURE = frozenset(
    {
        "sim/uvlo-trip-verification/klt/body-trip.spice",
        "sim/uvlo-trip-verification/klt/design.ngspice",
        "design/netlist/uvlo.spice",
    }
)
EXPECTED_CLOSURE = {
    "drive_sf": EXPECTED_DRIVE_CLOSURE,
    "drive_ss": EXPECTED_DRIVE_CLOSURE,
    "uvlo_trip": EXPECTED_UVLO_CLOSURE,
}


def _uvlo_levels() -> tuple[float, float]:
    if str(SIM) not in sys.path:
        sys.path.insert(0, str(SIM))
    from harness.uvlo_levels import LOCKOUT_LEVEL_V, OUT_LOW_V

    return LOCKOUT_LEVEL_V, OUT_LOW_V


def _netlist_closure():
    """The shared closure selection and hashing, imported by ``report`` only.

    ``generate`` runs from an isolated copy of this script beside its request
    inputs, with no harness package next to it, so the import cannot happen at
    module load.
    """
    if str(SIM) not in sys.path:
        sys.path.insert(0, str(SIM))
    from harness import netlist_closure

    return netlist_closure


def _drive_points_for(process: str) -> tuple[tuple[float, float], ...]:
    points = tuple(
        dict.fromkeys(
            (vlogic, vdrv) for proc, vlogic, vdrv in OPERATING_POINTS if proc == process
        )
    )
    if not points:
        raise ValueError(f"no operating points configured for process {process!r}")
    return points


def _uvlo_processes() -> tuple[str, ...]:
    return tuple(dict.fromkeys(proc for proc, _, _ in OPERATING_POINTS))


def _select_process(
    entries: list[dict[str, Any]], names: tuple[str, ...], source_label: str
) -> list[dict[str, Any]]:
    by_name = {entry["name"]: copy.deepcopy(entry) for entry in entries}
    missing = [name for name in names if name not in by_name]
    if missing:
        raise ValueError(f"{source_label}: missing process corner(s) {missing}")
    return [by_name[name] for name in names]


def _select_temperature(
    temps: list[float], target: float, source_label: str
) -> list[float]:
    matches = [t for t in temps if abs(float(t) - target) <= 1e-9]
    if not matches:
        raise ValueError(f"{source_label}: missing temperature {target} C")
    return [matches[0]]


def _select_tied_rails(
    supply_v: dict[str, list[float]],
    points: tuple[tuple[float, float], ...],
    source_label: str,
) -> dict[str, list[float]]:
    vlogic_all = supply_v.get("vsup_logic", [])
    vdrv_all = supply_v.get("vsup_drv", [])
    if len(vlogic_all) != len(vdrv_all):
        raise ValueError(f"{source_label}: mismatched supply_v rail lengths")
    available = list(zip(vlogic_all, vdrv_all))
    picked_logic: list[float] = []
    picked_drv: list[float] = []
    for target_logic, target_drv in points:
        match = next(
            (
                (vl, vd)
                for vl, vd in available
                if abs(float(vl) - target_logic) <= 1e-9
                and abs(float(vd) - target_drv) <= 1e-9
            ),
            None,
        )
        if match is None:
            raise ValueError(
                f"{source_label}: missing tied supply point ({target_logic}, {target_drv})"
            )
        picked_logic.append(match[0])
        picked_drv.append(match[1])
    return {"vsup_logic": picked_logic, "vsup_drv": picked_drv}


def _validate_drive_measurements(
    nominal_main: dict[str, Any], ss_cold_low: dict[str, Any]
) -> None:
    main_by_name = {m["name"]: m for m in nominal_main.get("measurements", [])}
    ss_by_name = {m["name"]: m for m in ss_cold_low.get("measurements", [])}

    for label, by_name in (
        ("request-nominal-main.json", main_by_name),
        ("request-nominal-ss-cold-low.json", ss_by_name),
    ):
        for timing in TIMING_ROWS:
            row = by_name.get(timing)
            if row is None or "limits" not in row:
                raise ValueError(
                    f"{label}: timing row {timing!r} must exist and carry explicit limits"
                )
            spice = row.get("spice", "")
            if "v(vout_n)" not in spice:
                raise ValueError(
                    f"{label}: timing row {timing!r} must use rail-normalised v(vout_n)"
                )
        for probe in REQUIRED_DRIVE_PROBES:
            if probe not in by_name:
                raise ValueError(f"{label}: missing UVLO diagnostic probe {probe!r}")

    if set(main_by_name) != set(ss_by_name):
        raise ValueError(
            "request-nominal-ss-cold-low.json measurement set differs from request-nominal-main.json"
        )
    for name, main_row in main_by_name.items():
        ss_row = ss_by_name[name]
        if name == "ipeak_source_a":
            if "limits" not in ss_row or "min" not in ss_row["limits"]:
                raise ValueError(
                    "request-nominal-ss-cold-low.json: ipeak_source_a must keep a min limit"
                )
            main_wo = {k: v for k, v in main_row.items() if k != "limits"}
            ss_wo = {k: v for k, v in ss_row.items() if k != "limits"}
            if main_wo != ss_wo:
                raise ValueError(
                    "request-nominal-ss-cold-low.json: ipeak_source_a differs outside limits"
                )
        elif ss_row != main_row:
            raise ValueError(
                f"request-nominal-ss-cold-low.json: {name!r} differs from request-nominal-main.json "
                "(DR-0020 applies only to ipeak_source_a)"
            )


def _validate_uvlo_trip_measurements(uvlo_trip: dict[str, Any]) -> None:
    by_name = {m["name"]: m for m in uvlo_trip.get("measurements", [])}
    for name in ("falling_trip_v", "rising_trip_v"):
        row = by_name.get(name)
        if row is None or "limits" not in row:
            raise ValueError(f"request-trip.json: {name!r} must exist with limits")
    if "hysteresis_v" not in by_name:
        raise ValueError("request-trip.json: missing hysteresis_v")


def generate(
    outdir: Path,
    *,
    core_klt: Path = HERE,
    uvlo_klt: Path = UVLO_KLT,
) -> dict[str, Path]:
    nominal_main = json.loads((core_klt / "request-nominal-main.json").read_text())
    ss_cold_low = json.loads((core_klt / "request-nominal-ss-cold-low.json").read_text())
    uvlo_trip = json.loads((uvlo_klt / "request-trip.json").read_text())

    _validate_drive_measurements(nominal_main, ss_cold_low)
    _validate_uvlo_trip_measurements(uvlo_trip)

    drive_sources = (
        ("sf", nominal_main, "request-nominal-main.json", "request-drive-sf-cold.json"),
        (
            "ss",
            ss_cold_low,
            "request-nominal-ss-cold-low.json",
            "request-drive-ss-cold-low.json",
        ),
    )
    uvlo_processes = _uvlo_processes()
    supported_processes = {proc for proc, _, _, _ in drive_sources}
    unsupported = [proc for proc in uvlo_processes if proc not in supported_processes]
    if unsupported:
        raise ValueError(f"unsupported drive process(es) {unsupported}")

    payloads: list[tuple[str, dict[str, Any]]] = []
    for proc, source_req, source_label, filename in drive_sources:
        req = copy.deepcopy(source_req)
        req["netlist"] = os.path.relpath(core_klt / source_req["netlist"], outdir)
        req["corners"] = {
            "process": _select_process(
                source_req["corners"]["process"], (proc,), source_label
            ),
            "temperature_c": _select_temperature(
                source_req["corners"]["temperature_c"],
                TARGET_TEMP_C,
                source_label,
            ),
            "supply_v": _select_tied_rails(
                source_req["corners"]["supply_v"],
                _drive_points_for(proc),
                source_label,
            ),
        }
        payloads.append((filename, req))

    trip_req = copy.deepcopy(uvlo_trip)
    trip_req["netlist"] = os.path.relpath(uvlo_klt / uvlo_trip["netlist"], outdir)
    trip_req["corners"] = {
        "process": _select_process(
            uvlo_trip["corners"]["process"], uvlo_processes, "request-trip.json"
        ),
        "temperature_c": _select_temperature(
            uvlo_trip["corners"]["temperature_c"], TARGET_TEMP_C, "request-trip.json"
        ),
    }
    payloads.append(("request-uvlo-trip-cold.json", trip_req))

    outdir.mkdir(parents=True, exist_ok=True)
    written: dict[str, Path] = {}
    for filename, payload in payloads:
        dest = outdir / filename
        dest.write_text(json.dumps(payload, indent=2) + "\n")
        written[filename] = dest
    return written


def _extract_provenance(envelope: dict[str, Any], path: Path) -> dict[str, Any]:
    prov = envelope.get("provenance") or {}
    env = envelope.get("environment") or {}
    remote = env.get("remote")
    fleet_entries: list[dict[str, Any]] = []
    if isinstance(remote, dict):
        if isinstance(remote.get("fleet"), list):
            fleet_entries = [e for e in remote["fleet"] if isinstance(e, dict)]
        else:
            fleet_entries = [remote]

    job_ids = [e.get("job_id") for e in fleet_entries if e.get("job_id")]
    runner_versions = sorted(
        {e.get("runner_klt_version") for e in fleet_entries if e.get("runner_klt_version")}
    )
    worker_pdks = sorted(
        {
            (e.get("worker_environment") or {}).get("pdk", {}).get("stamp_text")
            for e in fleet_entries
            if (e.get("worker_environment") or {}).get("pdk", {}).get("stamp_text")
        }
    )
    worker_sims = sorted(
        {
            ((e.get("worker_environment") or {}).get("simulator", {}).get("version_banner") or "")
            .splitlines()[1]
            .strip("* ")
            for e in fleet_entries
            if len(
                ((e.get("worker_environment") or {}).get("simulator", {}).get("version_banner") or "")
                .splitlines()
            )
            > 1
        }
    )
    return {
        "file": str(path),
        "klt_version": prov.get("klt_version"),
        "klt_git_commit": prov.get("klt_git_commit"),
        "backend": (env.get("backend") or {}).get("resolved"),
        "engine_host": env.get("engine_host"),
        "engine_version": env.get("engine_version"),
        "client_pdk_version": (prov.get("pdk") or {}).get("version"),
        "worker_pdk_versions": worker_pdks,
        "worker_simulators": worker_sims,
        "models_lib_sha256": env.get("models_lib_sha256"),
        "runner_klt_versions": runner_versions,
        "job_ids": job_ids,
        "netlist_identity": env.get("netlist_identity"),
        "netlist_closure": env.get("netlist_closure") or [],
    }


def _check_closure(
    envelope: dict[str, Any], label: str, repo_root: Path
) -> list[str]:
    netlist_closure = _netlist_closure()
    entries = netlist_closure.repo_scoped_entries(envelope)
    if entries is None:
        return [f"{label}: envelope records no environment.netlist_closure"]
    well_formed: list[dict[str, Any]] = []
    malformed: list[str] = []
    for entry in entries:
        if isinstance(entry.get("path"), str) and isinstance(entry.get("sha256"), str):
            well_formed.append(entry)
        else:
            malformed.append(f"{label}: malformed closure entry {entry!r}")
    mismatches: list[str] = []
    expected_paths = EXPECTED_CLOSURE.get(label)
    if expected_paths is not None:
        recorded = {entry["path"] for entry in well_formed}
        if recorded != expected_paths:
            wrong = sorted(recorded - expected_paths)
            missing = sorted(expected_paths - recorded)
            mismatches.append(
                f"{label}: wrong bench, closure is not the expected netlist"
                f" (unexpected: {wrong or 'none'}; missing: {missing or 'none'})"
            )
    mismatches.extend(malformed)
    for entry in well_formed:
        target = netlist_closure.live_file(repo_root, entry)
        if target is None:
            mismatches.append(f"{label}: missing closure file {entry['path']}")
            continue
        actual = netlist_closure.sha256_file(target)
        if actual != entry["sha256"]:
            mismatches.append(
                f"{label}: closure drift for {entry['path']} "
                f"(envelope={entry['sha256']}, live={actual})"
            )
    return mismatches


def _find_corner(
    envelope: dict[str, Any],
    *,
    process: str,
    temp_c: float,
    vlogic: float | None = None,
    vdrv: float | None = None,
) -> dict[str, Any]:
    for corner in envelope.get("corners", []):
        if corner.get("process") != process:
            continue
        if abs(float(corner.get("temperature_c", 0.0)) - temp_c) > 1e-9:
            continue
        if vlogic is not None or vdrv is not None:
            sup = corner.get("supply_v") or {}
            if (
                abs(float(sup.get("vsup_logic", -999.0)) - float(vlogic)) > 1e-9
                or abs(float(sup.get("vsup_drv", -999.0)) - float(vdrv)) > 1e-9
            ):
                continue
        return corner
    raise ValueError(
        f"corner not found: process={process}, temp={temp_c}, vlogic={vlogic}, vdrv={vdrv}"
    )


def _meas_map(corner: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {m["name"]: m for m in corner.get("measurements", [])}


def _unfailed_absent_timing(timing: dict[str, dict[str, Any]]) -> list[str]:
    return [
        name
        for name, row in timing.items()
        if row["value"] is None and row["status"] not in ("error", "fail")
    ]


def _classify_case(
    *,
    vdrv: float,
    falling_trip_v: float,
    rising_trip_v: float,
    lockout_v: float,
    vout_v: float,
    timing: dict[str, dict[str, Any]],
) -> tuple[str, str, str, bool]:
    lockout_level_v, out_low_v = _uvlo_levels()
    lockout_asserted = lockout_v >= lockout_level_v
    lockout_released = lockout_v < lockout_level_v
    out_clamped_low = vout_v <= out_low_v
    out_driven_high = vout_v >= 0.9 * vdrv

    lockout_state = "asserted" if lockout_asserted else "released"
    absent_not_failed = bool(_unfailed_absent_timing(timing))
    all_four_absent_error = all(
        row.get("value") is None and row.get("status") == "error"
        for row in timing.values()
    )
    all_four_pass = all(
        row.get("value") is not None and row.get("status") == "pass"
        for row in timing.values()
    )

    if all_four_absent_error:
        timing_disposition = "all_four_error_absent"
    elif all_four_pass:
        timing_disposition = "all_four_pass"
    else:
        timing_disposition = "mixed_or_failed"

    if absent_not_failed:
        return (
            "input_or_measurement_discrepancy",
            lockout_state,
            timing_disposition,
            True,
        )

    if (
        vdrv < falling_trip_v
        and lockout_asserted
        and out_clamped_low
        and all_four_absent_error
    ):
        return (
            "physical_lockout",
            lockout_state,
            timing_disposition,
            False,
        )

    if (
        vdrv > rising_trip_v
        and lockout_released
        and out_driven_high
        and all_four_pass
    ):
        return (
            "released_switching",
            lockout_state,
            timing_disposition,
            False,
        )

    return (
        "input_or_measurement_discrepancy",
        lockout_state,
        timing_disposition,
        False,
    )


def analyze_run(
    *,
    drive_sf_path: Path,
    drive_ss_path: Path,
    uvlo_trip_path: Path,
    repo_root: Path = REPO_ROOT,
) -> dict[str, Any]:
    drive_sf = json.loads(drive_sf_path.read_text())
    drive_ss = json.loads(drive_ss_path.read_text())
    uvlo_trip = json.loads(uvlo_trip_path.read_text())

    closure_mismatches = [
        *_check_closure(drive_sf, "drive_sf", repo_root),
        *_check_closure(drive_ss, "drive_ss", repo_root),
        *_check_closure(uvlo_trip, "uvlo_trip", repo_root),
    ]
    return {
        "closure_mismatches": closure_mismatches,
        "provenance": {
            "drive_sf": _extract_provenance(drive_sf, drive_sf_path),
            "drive_ss": _extract_provenance(drive_ss, drive_ss_path),
            "uvlo_trip": _extract_provenance(uvlo_trip, uvlo_trip_path),
        },
        "cases": [] if closure_mismatches else _analyze_cases(drive_sf, drive_ss, uvlo_trip),
    }


def _analyze_cases(
    drive_sf: dict[str, Any], drive_ss: dict[str, Any], uvlo_trip: dict[str, Any]
) -> list[dict[str, Any]]:
    drive_envelopes = {
        "sf": drive_sf,
        "ss": drive_ss,
    }
    uvlo_processes = _uvlo_processes()
    unsupported = [proc for proc in uvlo_processes if proc not in drive_envelopes]
    if unsupported:
        raise ValueError(f"unsupported drive process(es) {unsupported}")

    trip_by_proc: dict[str, dict[str, float]] = {}
    for proc in uvlo_processes:
        corner = _find_corner(uvlo_trip, process=proc, temp_c=TARGET_TEMP_C)
        mm = _meas_map(corner)
        trip_by_proc[proc] = {
            "falling_trip_v": float(mm["falling_trip_v"]["value"]),
            "rising_trip_v": float(mm["rising_trip_v"]["value"]),
            "hysteresis_v": float(mm["hysteresis_v"]["value"]),
            "falling_status": mm["falling_trip_v"]["status"],
            "rising_status": mm["rising_trip_v"]["status"],
        }

    cases: list[dict[str, Any]] = []
    for proc, vlogic, vdrv in OPERATING_POINTS:
        corner = _find_corner(
            drive_envelopes[proc],
            process=proc,
            temp_c=TARGET_TEMP_C,
            vlogic=vlogic,
            vdrv=vdrv,
        )
        mm = _meas_map(corner)
        timing = {
            name: {
                "value": mm[name]["value"],
                "status": mm[name]["status"],
            }
            for name in TIMING_ROWS
        }
        lockout_v = float(mm["uvlo_lockout_at_in_high"]["value"])
        vout_v = float(mm["uvlo_vout_at_in_high_v"]["value"])
        trip = trip_by_proc[proc]
        diagnosis, lockout_state, timing_disposition, absent_not_failed = (
            _classify_case(
                vdrv=vdrv,
                falling_trip_v=trip["falling_trip_v"],
                rising_trip_v=trip["rising_trip_v"],
                lockout_v=lockout_v,
                vout_v=vout_v,
                timing=timing,
            )
        )
        cases.append(
            {
                "process": proc,
                "temperature_c": TARGET_TEMP_C,
                "vsup_logic": vlogic,
                "vsup_drv": vdrv,
                "corner_id": corner["corner_id"],
                "corner_status": corner["status"],
                "falling_trip_v": trip["falling_trip_v"],
                "rising_trip_v": trip["rising_trip_v"],
                "hysteresis_v": trip["hysteresis_v"],
                "margin_to_falling_v": vdrv - trip["falling_trip_v"],
                "margin_to_rising_v": vdrv - trip["rising_trip_v"],
                "uvlo_lockout_at_in_high_v": lockout_v,
                "uvlo_vout_at_in_high_v": vout_v,
                "lockout_state": lockout_state,
                "ipeak_source_a": mm["ipeak_source_a"]["value"],
                "ipeak_source_status": mm["ipeak_source_a"]["status"],
                "ipeak_sink_a": mm["ipeak_sink_a"]["value"],
                "ipeak_sink_status": mm["ipeak_sink_a"]["status"],
                "timing": timing,
                "timing_disposition": timing_disposition,
                "absent_timing_not_failed": absent_not_failed,
                "diagnosis": diagnosis,
            }
        )

    return cases


def _fmt_timing_cell(timing: dict[str, dict[str, Any]]) -> str:
    parts = []
    for name, label in (
        ("trise_s", "trise"),
        ("tfall_s", "tfall"),
        ("tpdlh_s", "tpdlh"),
        ("tpdhl_s", "tpdhl"),
    ):
        row = timing[name]
        if row["value"] is None:
            parts.append(f"{label}=absent ({row['status']})")
        else:
            parts.append(f"{label}={row['value'] * 1e9:.3f} ns ({row['status']})")
    return "; ".join(parts)


def _evidence_errors(
    summary: dict[str, Any], baseline: dict[str, Any] | None
) -> list[str]:
    errors = []
    if baseline is not None:
        for key in ("drive_sf", "drive_ss", "uvlo_trip"):
            ids = (
                summary["provenance"][key]["netlist_identity"],
                baseline["provenance"][key]["netlist_identity"],
            )
            if ids[0] != ids[1]:
                errors.append(
                    f"Replay and baseline {key} identify different netlists"
                    f" (replay={ids[0]}, baseline={ids[1]})."
                )
    for label, run in (("Replay", summary), ("Baseline", baseline)):
        if run is None:
            continue
        errors.extend(f"{label} {mismatch}" for mismatch in run["closure_mismatches"])
        for case in run["cases"]:
            timing = case["timing"]
            for name in _unfailed_absent_timing(timing):
                errors.append(
                    f"{label} {case['process']} {case['vsup_logic']:.2f} / "
                    f"{case['vsup_drv']:.2f} V has {name}=absent ({timing[name]['status']}). "
                    "An absent crossing must be recorded as a failure."
                )
    return errors


def _render_invalid_evidence(errors: list[str]) -> str:
    return "**Invalid evidence**\n\n" + "".join(f"- {error}\n" for error in errors)


def _render_table(
    summary: dict[str, Any], baseline: dict[str, Any] | None
) -> str:
    lines = [
        "| Process | Logic / drive (V) | Falling / rising trip (V) | Lockout / OUT at 200 ns (V) | Source / sink peak (A) | Timing checks (10/50/90% rail-normalised) | Diagnosis |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for case in summary["cases"]:
        rails = f"{case['vsup_logic']:.2f} / {case['vsup_drv']:.2f}"
        trips = f"{case['falling_trip_v']:.3f} / {case['rising_trip_v']:.3f}"
        lock = (
            f"{case['uvlo_lockout_at_in_high_v']:.3f} / "
            f"{case['uvlo_vout_at_in_high_v']:.3f} ({case['lockout_state']})"
        )
        cur = (
            f"{case['ipeak_source_a']:.4f} ({case['ipeak_source_status']}) / "
            f"{case['ipeak_sink_a']:.4f} ({case['ipeak_sink_status']})"
        )
        timing_txt = _fmt_timing_cell(case["timing"])
        lines.append(
            f"| `{case['process']}` | {rails} | {trips} | {lock} | {cur} | {timing_txt} | `{case['diagnosis']}` |"
        )

    if baseline is not None:
        base_cases = {
            (c["process"], c["vsup_logic"], c["vsup_drv"]): c for c in baseline["cases"]
        }
        lines.append("")
        lines.append("Baseline deltas (replay minus 2026-10-28 committed envelopes):")
        for case in summary["cases"]:
            ref = base_cases[(case["process"], case["vsup_logic"], case["vsup_drv"])]
            d_fall = (case["falling_trip_v"] - ref["falling_trip_v"]) * 1e3
            d_rise = (case["rising_trip_v"] - ref["rising_trip_v"]) * 1e3
            d_vout = (
                case["uvlo_vout_at_in_high_v"] - ref["uvlo_vout_at_in_high_v"]
            ) * 1e3
            d_src = (case["ipeak_source_a"] - ref["ipeak_source_a"]) * 1e3
            d_snk = (case["ipeak_sink_a"] - ref["ipeak_sink_a"]) * 1e3
            lines.append(
                f"- `{case['process']}` {case['vsup_logic']:.2f}/{case['vsup_drv']:.2f} V: "
                f"d_fall={d_fall:+.4f} mV, d_rise={d_rise:+.4f} mV, "
                f"d_vout@200ns={d_vout:+.4f} mV, "
                f"d_isrc={d_src:+.4f} mA, d_isnk={d_snk:+.4f} mA"
            )
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    p_gen = sub.add_parser(
        "generate",
        help="Write the three focused cold-lockout klt sim request files to outdir.",
    )
    p_gen.add_argument("outdir", type=Path)

    p_rep = sub.add_parser(
        "report",
        help="Summarize and diagnose a three-point replay against standalone UVLO trips.",
    )
    p_rep.add_argument("--drive-sf", type=Path, required=True)
    p_rep.add_argument("--drive-ss", type=Path, required=True)
    p_rep.add_argument("--uvlo-trip", type=Path, required=True)
    baseline_group = p_rep.add_argument_group(
        "Baseline comparison (supply all three inputs or omit all three)"
    )
    baseline_group.add_argument("--baseline-drive-main", type=Path)
    baseline_group.add_argument("--baseline-drive-ss", type=Path)
    baseline_group.add_argument("--baseline-uvlo-trip", type=Path)
    p_rep.add_argument(
        "--format", choices=("markdown", "json"), default="markdown"
    )

    args = parser.parse_args(argv)
    if args.command == "generate":
        try:
            generate(args.outdir.resolve())
        except ValueError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
        return 0

    baseline_inputs = {
        "--baseline-drive-main": args.baseline_drive_main,
        "--baseline-drive-ss": args.baseline_drive_ss,
        "--baseline-uvlo-trip": args.baseline_uvlo_trip,
    }
    missing = [flag for flag, path in baseline_inputs.items() if path is None]
    if 0 < len(missing) < len(baseline_inputs):
        p_rep.error("incomplete baseline comparison, missing " + ", ".join(missing))

    summary = analyze_run(
        drive_sf_path=args.drive_sf,
        drive_ss_path=args.drive_ss,
        uvlo_trip_path=args.uvlo_trip,
    )
    baseline = None
    if not missing:
        baseline = analyze_run(
            drive_sf_path=args.baseline_drive_main,
            drive_ss_path=args.baseline_drive_ss,
            uvlo_trip_path=args.baseline_uvlo_trip,
        )
    errors = _evidence_errors(summary, baseline)
    if args.format == "json":
        payload = {"replay": summary}
        if baseline is not None:
            payload["baseline"] = baseline
        print(json.dumps({"errors": errors} if errors else payload, indent=2))
    else:
        report = (
            _render_invalid_evidence(errors)
            if errors
            else _render_table(summary, baseline)
        )
        print(report, end="")
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
