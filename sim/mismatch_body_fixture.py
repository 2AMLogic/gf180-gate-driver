"""Synthetic fixtures for pinning the mismatch runners' record bodies.

Used by ``sim/test_harness_campaign.py`` (issue #344). PDK- and ngspice-free:
the runners' ``build_record_body`` only reads ``PointOutcome`` accessors and a
handful of ``Testbench`` attributes.

Four runners are covered. The three transient ones (``indrv``, ``inb``,
``taper``) share a node-voltage shape and a ``Testbench``; the device-level
``ronw`` runner has neither a testbench nor a supply rail and measures
``Ron.W`` / forward-drop families instead, so it gets its own public outcome
builder and ``render_ronw`` (issue #442, which replaced that runner's private
copy of ``campaign.control_table_rows`` with the shared helper -- a change
whose whole point is that it must not move a single byte of generated
markdown). The scenario behind the outcomes and the patched render are the
same for both families, so each is written once below, over the per-family
differences.
"""

from __future__ import annotations

import contextlib
import datetime as _dt
import importlib.util
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from harness import campaign, script_helpers
from harness import runner as harness_runner
from harness.montecarlo import CONTROL_SAMPLE, MismatchSample
from harness.runner import PointResult

SIM_DIR = Path(__file__).resolve().parent
STAMP = _dt.datetime(2026, 1, 2, 3, 4, 5, tzinfo=_dt.timezone.utc)

RUNNERS = {
    "indrv": ("gate-driver-indrv-mismatch", "run_indrv_mismatch.py"),
    "inb": ("level-shifter-inb-mismatch", "run_inb_mismatch.py"),
    "taper": ("output-stage-taper-mismatch", "run_output_stage_mismatch.py"),
}

RONW_RUNNER = ("low-side-power-switch-ronw-mismatch", "run_ronw_mismatch.py")

_MEASUREMENTS = ("indrv_max_v", "vinb_max_v", "n1_max_v", "n2_max_v", "n3_max_v", "n4_max_v", "n5_max_v")

TB = SimpleNamespace(
    dut_provenance_class="design",
    dut_path="design/fake.spice",
    dut_sha256="d" * 64,
    netlist=Path("/nonexistent/fake_tb.spice"),
    netlist_sha256="n" * 64,
)
PDK = SimpleNamespace(variant="gf180mcuD", path="/nonexistent/gf180mcuD")
NGSPICE = "ngspice-47 : fake"

SCENARIOS = ("mixed", "clean", "error")

_RECORD = "20260102-030405-abcdef0"
_N_SAMPLES = 5
_WALL = 123.0
_RELTOL = ("1e-4", "harness default")


def load_runner(key: str):
    directory, script = RUNNERS[key]
    path = SIM_DIR / directory / script
    spec = importlib.util.spec_from_file_location(f"_golden_{key}", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _point_result(point, base, status, *, names, spread, failed_message, output):
    """One synthetic `PointResult`: `base + spread * i` for the `i`-th of
    `names`, or no measurements and `failed_message` for a failed sample."""
    measurements = (
        {name: base + spread * i for i, name in enumerate(names)} if status == "ok" else {}
    )
    return PointResult(
        point=point, status=status, measurements=measurements, seconds=0.0,
        message="" if status == "ok" else failed_message, output=output,
    )


def _result(point, base, status="ok"):
    return _point_result(
        point, base, status, names=_MEASUREMENTS, spread=0.001,
        failed_message="Timestep too small;\n  aborted", output="",
    )


def _ronw_result(module, point, base, status="ok"):
    return _point_result(
        point, base, status, names=module.FLATTEN_NAMES, spread=0.01,
        failed_message="aborted", output="raw\n",
    )


def points_by_corner_id(module, corner_ids):
    """The runner's own PVT points with these corner ids, in the order given.

    The default four-point subset below is the head of the grid, which does
    not contain every corner a record's prose names -- a test that needs one
    of those (the `indrv` binding corner, issue #447) selects points by id
    rather than hardcoding a `PvtPoint`.
    """
    by_id = {point.corner_id: point for point in module.build_points()}
    return [by_id[corner_id] for corner_id in corner_ids]


def _synthetic_outcomes(module, points, scenario, base_start, base_step, sample_step, make_result):
    """The scenario `build_outcomes` and `build_ronw_outcomes` share.

    Per point `index`: two `CONTROL_SAMPLE` controls at seeds 1/2, a baseline
    shifted `1e-6` off them at `index == 1` under `"mixed"`, and five draws at
    seeds `100 * index + s` -- every one failed under `"error"`, and under
    `"mixed"` those at `index == 2` plus `(index == 0, s == 3)`.
    """
    outcomes = []
    for index, point in enumerate(points):
        base = base_start + base_step * index
        ctrl = [
            (MismatchSample(sample=CONTROL_SAMPLE, seed=1), make_result(point, base)),
            (MismatchSample(sample=CONTROL_SAMPLE, seed=2), make_result(point, base)),
        ]
        baseline = make_result(point, base if (index != 1 or scenario != "mixed") else base + 1e-6)
        samples = []
        for s in range(5):
            status = "ok"
            if scenario == "error" or (scenario == "mixed" and (index == 2 or (index == 0 and s == 3))):
                status = "failed"
            samples.append(
                (MismatchSample(sample=s + 1, seed=100 * index + s),
                 make_result(point, base + sample_step * (s - 1) * (index + 1), status))
            )
        # Only a runner with claim-specific reductions defines its own subclass.
        outcome_cls = getattr(module, "PointOutcome", campaign.PointOutcome)
        outcomes.append(outcome_cls(point, baseline, ctrl, samples))
    return outcomes


def build_outcomes(module, scenario: str, points=None):
    """Deterministic outcomes over the first four of the runner's PVT points.

    `points` overrides that selection with an explicit point list (see
    `points_by_corner_id`); the per-point values stay a function of position,
    so a given list always renders the same numbers.
    """
    if points is None:
        points = module.build_points()[:4]
    return _synthetic_outcomes(
        module, points, scenario, base_start=3.0, base_step=0.5, sample_step=0.01,
        make_result=_result,
    )


# --------------------------------------------------------------------------
# Patched renders. Every runner resolves the committed reference record's log
# for a point through `script_helpers.reference_log_path`, directly or via
# `reference_measurements`, and reads `None` there as "no reference for this
# point". The scoped patch below answers at that one seam, so each runner's
# own reference reader and the shared subtraction -- the real code -- run on
# the absent (issue #442), the partly-compared (#447) and the zero-residual
# (#670) inputs, without deleting or editing committed evidence to do it.
# --------------------------------------------------------------------------


def _render_patched(build_body, *, compared=None, logs=None, pin_reltol=False):
    """`build_body()` under scoped patches, undone on exit.

    `compared` and `logs` stand in for the shared reference-log lookup: it
    returns `None` -- no reference log for this point -- outside the
    `compared` corner ids, the stand-in log `logs[corner_id]` where one is
    given, and otherwise delegates to the real lookup and its committed
    record. `pin_reltol` pins `harness_runner.effective_reltol`, which the
    transient runners' record body reads through the option-less `TB`
    stand-in.
    """
    lookup = script_helpers.reference_log_path

    def reference_log_path(source_experiment, reference_record, corner_id):
        if compared is not None and corner_id not in compared:
            return None
        if logs is not None and corner_id in logs:
            return logs[corner_id]
        return lookup(source_experiment, reference_record, corner_id)

    with contextlib.ExitStack() as patches:
        patches.enter_context(
            mock.patch.object(script_helpers, "reference_log_path", reference_log_path)
        )
        if pin_reltol:
            patches.enter_context(
                mock.patch.object(harness_runner, "effective_reltol", lambda tb: _RELTOL)
            )
        return build_body()


def _transient_body(module, outcomes, smoke):
    body, verdict = module.build_record_body(
        _RECORD, STAMP, PDK, NGSPICE, TB, outcomes, _N_SAMPLES, _WALL,
        SimpleNamespace(smoke=smoke),
    )
    return f"verdict={verdict}\n{body}"


def render(key: str, scenario: str, smoke: bool) -> str:
    module = load_runner(key)
    return _render_patched(
        lambda: _transient_body(module, build_outcomes(module, scenario), smoke),
        pin_reltol=True,
    )


def render_without_reference(key: str, smoke: bool = False) -> str:
    """`render(key, "clean", smoke)` with no reference available at any point."""
    module = load_runner(key)
    return _render_patched(
        lambda: _transient_body(module, build_outcomes(module, "clean"), smoke),
        compared=frozenset(), pin_reltol=True,
    )


def render_with_partial_reference(
    key: str, compared, *, smoke: bool = False, corners=None
) -> str:
    """`render(key, "clean", smoke)` with a reference at only some points.

    `compared` is the set of corner ids that have one; `corners` overrides the
    default four-point subset (see `points_by_corner_id`). Every other point
    renders an `n/a` row, so the record must disclose that its residual covers
    part of the grid only.
    """
    module = load_runner(key)
    points = None if corners is None else points_by_corner_id(module, corners)
    return _render_patched(
        lambda: _transient_body(module, build_outcomes(module, "clean", points), smoke),
        compared=compared, pin_reltol=True,
    )


def render_with_zero_residual(key: str) -> str:
    """`render(key, "clean", False)` with a reference equal to every control.

    A stand-in record holds one ngspice-style log per point, carrying that
    point's synthetic control measurements, so the runner's own subtraction
    yields a residual of exactly zero at every point (issue #670).
    """
    module = load_runner(key)
    outcomes = build_outcomes(module, "clean")
    with tempfile.TemporaryDirectory() as tmp:
        logs = {}
        for outcome in outcomes:
            log = Path(tmp) / f"{outcome.corner_id}.log"
            log.write_text(
                "".join(
                    f"m_{name} = {value:.10e}\n"
                    for name, value in outcome.controls[0][1].measurements.items()
                )
            )
            logs[outcome.corner_id] = log
        return _render_patched(
            lambda: _transient_body(module, outcomes, False), logs=logs, pin_reltol=True,
        )


def render_outcomes(key: str, outcomes, smoke: bool = False) -> str:
    """Render over `outcomes` the caller built with `build_outcomes` and edited."""
    module = load_runner(key)
    return _render_patched(
        lambda: _transient_body(module, outcomes, smoke), pin_reltol=True,
    )


# --------------------------------------------------------------------------
# The device-level `ronw` runner: no testbench, no supply rail, and a family
# of `Ron.W` / forward-drop measurements rather than one node voltage.
# --------------------------------------------------------------------------


def load_ronw():
    directory, script = RONW_RUNNER
    path = SIM_DIR / directory / script
    spec = importlib.util.spec_from_file_location("_golden_ronw", path)
    module = importlib.util.module_from_spec(spec)
    # Registered before exec: this runner defines a `@dataclass`, and
    # `dataclasses` resolves annotations through `sys.modules[cls.__module__]`.
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def build_ronw_outcomes(module, scenario: str):
    """Deterministic outcomes over the first four of the runner's grid points.

    Values sit inside `RATIFIED_WINDOW_OHMMM`'s `n06`/3.6 V window so the
    record exercises its normal (non-excursion) prose.
    """
    points = [module.DevicePoint(corner=corner, temp_c=temp) for corner, temp in module.GRID[:4]]
    return _synthetic_outcomes(
        module, points, scenario, base_start=2.0, base_step=0.1, sample_step=0.001,
        make_result=lambda point, base, status="ok": _ronw_result(module, point, base, status),
    )


def _ronw_body(module, outcomes, smoke):
    body, verdict, anomalies = module.build_record_body(
        _RECORD, STAMP, PDK, NGSPICE, outcomes, _N_SAMPLES, _WALL,
        SimpleNamespace(smoke=smoke),
    )
    return f"verdict={verdict}\nanomalies={anomalies}\n{body}"


def render_ronw(scenario: str, smoke: bool) -> str:
    module = load_ronw()
    return _ronw_body(module, build_ronw_outcomes(module, scenario), smoke)


def render_ronw_without_reference(smoke: bool = False) -> str:
    """`render_ronw("clean", smoke)` with no reference available at any point."""
    module = load_ronw()
    return _render_patched(
        lambda: _ronw_body(module, build_ronw_outcomes(module, "clean"), smoke),
        compared=frozenset(),
    )
