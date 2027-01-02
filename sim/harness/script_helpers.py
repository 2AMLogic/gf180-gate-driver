"""Helpers shared by the standalone ``sim/*/run_*.py`` experiment scripts.

These scripts drive ngspice directly rather than through ``runner``, and each
used to carry its own byte-identical copy of these functions. ``fixed``
renders a value with a fixed number of decimal places (``campaign.sigfig``
renders ``digits`` significant figures and passes non-floats through) so
recorded evidence formatting does not change.
"""

from __future__ import annotations

import math
import re
import subprocess
import tempfile
from collections.abc import Iterable
from pathlib import Path
from typing import NamedTuple

from . import campaign
from . import corners as harness_corners
from . import report as harness_report
from . import runner as harness_runner

SIM_DIR = Path(__file__).resolve().parent.parent

# --- ratified spec values ---------------------------------------------------
#
# These are not script-local tuning knobs: they are ratified
# `spec/gate-driver.md` values, reported against and never adjusted here -- a
# change to any of them would need its own decision record (CLAUDE.md).
#
# They have one home because two campaigns measure the same nodes against the
# same bound. Declared independently in each runner (as they were until issue
# #465), a decision record that moved one could be applied to one runner and
# missed in the other, and the two campaigns' append-only records would then
# disagree about the same ratified number with nothing in the tree flagging it.
# Since issue #477 the criterion is met by a consumer that is not a runner
# either: `sim/mc_to_yield.py` converts the campaigns' Monte Carlo CSVs into
# `klt yield` sample sets against the same bounds, feeding the append-only,
# manifest-hashed evidence under `verification/signoff/yield/`.

#: The ratified §2.3 thick-oxide DC gate ceiling that the gate-node excursions
#: in this family are measured against.
GATE_CEILING_V = 6.0

#: The `vlogic3p63v` supply corner Exception 1 is scoped to -- the rail the
#: level shifter's pre-driver inverter output `inb` is measured above, not the
#: ceiling.
VDD_LOGIC_V = 3.63

#: `spec/gate-driver.md` §5 Exception 1's ratified bound: <= 40 mV above
#: VDD_LOGIC (decision record 0015). Reported against, never adjusted here.
EXCEPTION1_BOUND_V = 0.040

#: `spec/gate-driver.md` §5 Exception 2's ratified bound: <= 175 mV above the
#: ceiling (decision record 0013).
EXCEPTION2_BOUND_V = 0.175

#: `spec/gate-driver.md` §5 Exception 3's ratified bound: <= 10 mV above the
#: ceiling. Reported against, never adjusted here -- a bound change would
#: need its own decision record (CLAUDE.md).
EXCEPTION3_BOUND_V = 0.010

#: The five output-stage taper nodes Exception 2 is scoped to (decision
#: records 0005 / 0013), as the schematic DUT names them.
TAPER_NODES = ("n1", "n2", "n3", "n4", "n5")

#: Their peak measurements, in `TAPER_NODES` order -- the claim measurements of
#: `output-stage-taper-mismatch`, and secondary context that
#: `gate-driver-indrv-mismatch`'s reused testbench already carries.
TAPER_MEASUREMENTS = tuple(f"{node}_max_v" for node in TAPER_NODES)


def fixed(value, digits: int = 4) -> str:
    if value is None:
        return "n/a"
    return f"{value:.{digits}f}"


def parse_dc_tables(log: str) -> list[tuple[list[str], list[list[float]]]]:
    """Every ``Index <cols...>`` table in a control-block's printed output,
    in the order the ``print`` commands that produced them were issued."""
    lines = log.splitlines()
    tables: list[tuple[list[str], list[list[float]]]] = []
    i = 0
    while i < len(lines):
        if lines[i].strip().startswith("Index"):
            header = lines[i].split()[1:]
            rows: list[list[float]] = []
            j = i + 2  # skip the header and the '---' rule line
            while j < len(lines):
                parts = lines[j].split()
                if not parts or not parts[0].isdigit():
                    break
                try:
                    values = [float(p) for p in parts[1:]]
                except ValueError:
                    break
                if len(values) == len(header):
                    rows.append(values)
                j += 1
            tables.append((header, rows))
            i = j
        else:
            i += 1
    return tables


def column(
    header: list[str], rows: list[list[float]], name: str, *, scale: float = 1.0
) -> list[float]:
    idx = header.index(name)
    # Reuse the parsed floats when no scaling is needed.
    if scale == 1.0:
        return [row[idx] for row in rows]
    return [row[idx] * scale for row in rows]


def chord_resistances(
    header: list[str],
    rows: list[list[float]],
    span: float,
    columns: Iterable[tuple[float, str]],
) -> dict[float, float | None]:
    """Near-origin resistance in ohms for each gate bias at the second Vds sweep row."""
    row = rows[1]
    vds = row[header.index("v(vfracds)")] * span
    resistances = {}
    for bias, name in columns:
        current = row[header.index(name)]
        resistances[bias] = abs(vds / current) if current else None
    return resistances


def first_crossing(
    xs: list[float],
    ys: list[float],
    thresh: float,
    *,
    rising: bool = True,
    log: bool = False,
) -> float | None:
    """First x where `ys` crosses `thresh`, linearly interpolated between the
    bracketing samples; `None` when it never does. `rising` selects an upward
    (``y0 < thresh <= y1``) or downward (``y0 > thresh >= y1``) crossing.
    `log` interpolates in log(y) (rising only) so an exponential knee is not
    read with a straight-line secant across a decade; a non-positive or flat
    bracket falls back to the segment's left x."""
    for i in range(1, len(ys)):
        y0, y1 = ys[i - 1], ys[i]
        if not (y0 < thresh <= y1 if rising else y0 > thresh >= y1):
            continue
        x0, x1 = xs[i - 1], xs[i]
        if log:
            if y0 <= 0 or y1 <= y0:
                return x0
            frac = (math.log(thresh) - math.log(y0)) / (math.log(y1) - math.log(y0))
            return x0 + (x1 - x0) * frac
        return x0 + (x1 - x0) * (thresh - y0) / (y1 - y0)
    return None


def range_verdict(value: float | None, lo: float | None, hi: float | None) -> str:
    """``PASS``/``FAIL`` for `value` inside the inclusive [lo, hi] (either
    bound may be `None`); ``ERROR (no crossing found)`` when `value` is `None`."""
    if value is None:
        return "ERROR (no crossing found)"
    if (lo is not None and value < lo) or (hi is not None and value > hi):
        return "FAIL"
    return "PASS"


def corner_shim(
    pdk,
    sections: Iterable[str],
    temp_c: float,
    *,
    script: str,
    extra_lines: Iterable[str] = (),
) -> str:
    """The per-corner-point ``corner.spice`` deck: PDK include, one ``.lib``
    per model section, ``.temp``, then any caller-supplied ``extra_lines``
    (e.g. ``.options`` or Monte Carlo ``deck_lines()``). ``script`` names the
    caller in the header comment."""
    lines = [
        f"* Generated per corner point by {script} from",
        "* $PDK_ROOT/$PDK (via sim/harness/pdk.py) -- do not edit by hand, "
        "and do not commit.",
        f'.include "{pdk.design_include}"',
    ]
    lines += [f'.lib "{pdk.model_lib}" {section}' for section in sections]
    lines.append(f".temp {temp_c:g}")
    lines.extend(extra_lines)
    return "\n".join(lines) + "\n"


def control_preamble() -> str:
    """The four ``set`` lines every ``.control`` block this module stages or
    a run script composes opens with, each newline-terminated.

    ``set num_threads=1`` is issue #146's pin (sim/harness/README.md): a
    locally built, OpenMP-enabled ngspice reads its own ``spinit`` for a
    default thread count, which is pure oversubscription underneath any
    parallel sweep -- measured at ~2000x slower for byte-identical results.
    The command itself is ``runner.NGSPICE_SINGLE_THREAD_CMD``, the one
    spelling ``runner.compose_deck`` also emits on every generated deck
    (issue #2539); this preamble adds only the newline that makes it the
    first line here. The ``width``/``height``/``numdgt`` trio sizes the
    batch-mode ASCII tables the run scripts parse (one header, wide rows,
    10 digits).

    ``run_corner_deck`` inserts this preamble into every staged
    ``control.spice`` -- the convention has one home, so a script cannot
    forget it (issue #515: device-mv-fet's hand-typed copy had already
    drifted into omitting the pin)."""
    return (
        f"{harness_runner.NGSPICE_SINGLE_THREAD_CMD}\n"
        "set width = 512\n"
        "set height = 100000\n"
        "set numdgt = 10\n"
    )


def _with_control_preamble(control: str) -> str:
    """`control` with `control_preamble()` inserted right after its leading
    ``.control`` line; `ValueError` when it does not start with one."""
    head, _, rest = control.partition("\n")
    if head.strip() != ".control":
        raise ValueError(f"control must start with a '.control' line, got {head!r}")
    return f"{head}\n{control_preamble()}{rest}"


_NGSPICE_ERROR_RE = re.compile(r"^\s*(Error|ERROR|fatal)", re.MULTILINE)


def run_ngspice(work: Path, deck_name: str, label: str) -> str:
    """Run ``ngspice -b deck_name`` in `work` and return stdout+stderr.

    Raises `RuntimeError` on a non-zero exit or an ``Error``/``ERROR``/``fatal``
    line in the log; `label` (e.g. ``"typical @ 27 C"``) names the corner point
    in the message."""
    proc = subprocess.run(
        ["ngspice", "-b", deck_name],
        cwd=work,
        capture_output=True,
        text=True,
        check=False,
    )
    log = proc.stdout + proc.stderr
    if proc.returncode != 0:
        raise RuntimeError(
            f"ngspice exited {proc.returncode} for {deck_name} [{label}]\n{log}"
        )
    if _NGSPICE_ERROR_RE.search(log):
        raise RuntimeError(
            f"ngspice reported an error for {deck_name} [{label}]:\n{log}"
        )
    return log


def run_corner_deck(
    deck: Path,
    pdk,
    sections: Iterable[str],
    temp_c: float,
    *,
    script: str,
    control: str,
    label: str,
    prefix: str,
    extra_lines: Iterable[str] = (),
) -> str:
    """Stage and run `deck` at one corner point; return the ngspice log.

    In a fresh temp dir (named with `prefix`) writes ``corner.spice``
    (`corner_shim`), ``control.spice`` (`control`, the caller's ``.control``
    block with `control_preamble()` inserted after its ``.control`` line --
    issue #146's `num_threads=1` pin and the batch-table sizing come from
    the harness, not the caller) and a wrapper deck that ``.include``s both
    around `deck`'s text, then calls `run_ngspice` (raises `RuntimeError`
    as it does; `label` names the point)."""
    with tempfile.TemporaryDirectory(prefix=prefix) as tmp:
        work = Path(tmp)
        (work / "corner.spice").write_text(
            corner_shim(pdk, sections, temp_c, script=script, extra_lines=extra_lines),
            encoding="utf-8",
        )
        (work / "control.spice").write_text(
            _with_control_preamble(control), encoding="utf-8"
        )
        (work / deck.name).write_text(
            '.include "corner.spice"\n'
            + deck.read_text(encoding="utf-8")
            + '\n.include "control.spice"\n.end\n',
            encoding="utf-8",
        )
        return run_ngspice(work, deck.name, label)


def build_points(
    process_corners, temperatures_c, supplies: dict
) -> list[harness_corners.PvtPoint]:
    """A mismatch campaign's PVT points, in the order `sample_seed` indexes."""
    corner_list = [harness_corners.CORNERS[name] for name in process_corners]
    return harness_corners.build_grid(corner_list, temperatures_c, [supplies])


class NodeWorstCase(NamedTuple):
    """One node's worst case across a whole campaign, unformatted.

    `delta` is the mismatch spread's reach beyond the control (MC worst minus
    control worst); `margin` is the headroom left under the ceiling, negative
    when the node went above it.
    """

    name: str
    ctrl_worst: float | None
    mc_worst: float
    delta: float | None
    margin: float


def worst_across_points(outcomes, names, ceiling: float) -> list[NodeWorstCase]:
    """Each name's worst (highest) control and Monte Carlo value over every
    draw at every PVT point, with the two derived numbers a record row needs.

    A name with no converged draw anywhere is omitted -- there is no worst
    case to report for it. `ctrl_worst`, and so `delta`, is `None` for a name
    that has Monte Carlo values but no control value at any point.

    Formats nothing: each campaign emits its own row from these numbers, since
    the columns and the node naming differ between them.
    """
    worst: list[NodeWorstCase] = []
    for name in names:
        mc_worst = None
        ctrl_worst = None
        for outcome in outcomes:
            draw = outcome.worst(name)
            if draw is not None:
                value = draw[1].measurements[name]
                mc_worst = value if mc_worst is None else max(mc_worst, value)
            control = outcome.control_value(name)
            if control is not None:
                ctrl_worst = control if ctrl_worst is None else max(ctrl_worst, control)
        if mc_worst is None:
            continue
        worst.append(
            NodeWorstCase(
                name=name,
                ctrl_worst=ctrl_worst,
                mc_worst=mc_worst,
                delta=mc_worst - ctrl_worst if ctrl_worst is not None else None,
                margin=ceiling - mc_worst,
            )
        )
    return worst


def reference_log_path(
    source_experiment: str, reference_record: str, corner_id: str
) -> Path | None:
    """The reference record's raw log for `corner_id`, or `None` when it has
    none (e.g. a `--smoke` run at a corner the reference never visited)."""
    log = (
        SIM_DIR
        / source_experiment
        / harness_report.CORNERS_DIR
        / reference_record
        / f"{corner_id}.log"
    )
    return log if log.is_file() else None


def reference_measurements(
    source_experiment: str, reference_record: str, corner_id: str
) -> dict[str, float]:
    """The corner-matrix record's own numbers at `corner_id`, from its raw log.

    Returns `{}` when the reference record has no log for this point (e.g. a
    `--smoke` run at a corner the reference never visited).
    """
    log = reference_log_path(source_experiment, reference_record, corner_id)
    return harness_runner.parse_measurements(log.read_text()) if log else {}


def claim_progress_detail(result, measurement: str) -> str:
    """Progress-line detail for one point: the claim measurement to 10 digits,
    or the point's message when it produced none."""
    value = result.measurements.get(measurement)
    return campaign.sigfig(value, 10) if value is not None else result.message
