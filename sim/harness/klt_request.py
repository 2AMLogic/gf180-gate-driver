"""The scaffolding every `klt sim` request generator under `sim/*/klt/` shares.

A `klt sim` request is a JSON document; the generators in `sim/*/klt/` are the
deterministic scripts that write the committed `request-*.json` files cited as
sign-off evidence. Three parts of that document are *not* specific to any one
testbench:

* the **process axis** -- `corners.process`, the corner bundles of the
  harness's default corner set (``corners.DEFAULT_CORNER_SET``), each the same
  `.lib`-section bundle ``corners.CORNERS`` already defines for the ngspice
  harness. Both are derived here (``process_entries``) rather than re-typed,
  so the harness and the `klt sim` requests cannot disagree about what ``ss``
  means or which corner set is the default (issue #757).
* the **request envelope** -- `engine` / `models` / `batch` / `options`, the
  simulator, PDK model library, batch-submit policy and ngspice init every
  request in this repo carries identically (``envelope``).
* the **measurement rows** -- one ``.meas tran`` card as a ``measurements``
  entry whose JSON ``name`` is its own SPICE label, typed once
  (``measurement``, issue #1007), and its counterpart for a row klt reads
  from a vector expression (``expr_measurement``).

Before issue #441 the first two lived as hand-typed copies in each generator:
the process table in three places (here, plus one dict per generator) and the
envelope in two. They agreed only because nobody had yet edited one of them.
The row helper lived in the UVLO reference-study generator alone until issue
#1016, while the UVLO trip and sign-off response rows typed each name twice.

Stdlib-only and import-cheap on purpose -- the generators run on the PDK-free
CI runner (`sim/test_gen_requests.py`), so this module must not pull in ngspice,
``klt``, or a located PDK. It deliberately imports only ``.corners``.

``envelope()`` returns freshly-built containers on every call: a generator may
mutate the request it is handed (``pex/gen_pex_requests.py`` re-points
``netlist`` and filters ``measurements``) without that leaking into the next one.
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any

from .corners import CORNERS, CORNER_SETS, DEFAULT_CORNER_SET

#: Simulator the `klt sim` requests name. One engine in this repo.
ENGINE = "ngspice"

#: `models` -- the gf180mcu variant and the model library inside it, as
#: `klt sim` resolves them (the same pair `harness/pdk.py` locates on disk:
#: ``Pdk.model_lib`` is ``<variant>/libs.tech/ngspice/sm141064.ngspice``).
PDK_VARIANT = "gf180mcuD"
MODEL_LIB = "libs.tech/ngspice/sm141064.ngspice"

#: `batch` -- a runner-version mismatch warns rather than failing the submit,
#: and a submit that hits the vCPU-budgeted fleet with no capacity waits with
#: backoff instead of erroring out (`batch_no_capacity`).
RUNNER_VERSION_CHECK = "warn"
CAPACITY_WAIT_S = 1800

#: `options` -- per-unit wall-clock ceiling, no artefact retention (the report
#: is the evidence), and the two ngspice `set` lines that make `.meas` output
#: carry enough digits to be compared between runs.
TIMEOUT_S = 3000
KEEP_ARTIFACTS = False
NGSPICE_INIT: tuple[str, ...] = ("set measureprec=10", "set numdgt=10")


def write_request(path: Path, request: dict[str, Any]) -> None:
    """Preserve key order, two-space indentation and the final newline in request files."""
    path.write_text(json.dumps(request, indent=2) + "\n")


def measurement(
    name: str,
    command: str,
    unit: str,
    limits: Mapping[str, Any] | None = None,
    spec_row: str | None = None,
    on_unreached: str | None = None,
) -> dict[str, Any]:
    """One measurement row: ``name`` is the row's JSON name and its own
    ``.meas tran`` label alike (issue #1007), so the two cannot be edited
    apart; ``command`` is the rest of that line.

    A row a later one's expression reads by name -- the UVLO trip request's
    hysteresis, ``PARAM='<rising>-<falling>'`` -- takes those operands from
    the same names their own rows were built with (issue #1016). ``limits``
    grades the row and ``spec_row`` names the spec table row it is reported
    against; ``on_unreached`` is klt's handling of a reading the corner never
    produces. Each is left out when ``None``, and the keys land in the order
    the committed requests carry.
    """
    row: dict[str, Any] = {"name": name, "unit": unit}
    if spec_row is not None:
        row["spec_row"] = spec_row
    row["spice"] = f".meas tran {name} {command}"
    if limits is not None:
        row["limits"] = limits
    if on_unreached is not None:
        row["on_unreached"] = on_unreached
    return row


def expr_measurement(
    name: str,
    unit: str,
    expr: str,
    limits: Mapping[str, Any] | None = None,
    *,
    spec_row: str | None = None,
) -> dict[str, Any]:
    """One expression measurement row: klt evaluates ``expr`` and reports it
    as ``name``. ``limits`` grades the row and is left out when ``None`` or
    empty. ``spec_row`` names the spec table row it is reported against; it is
    left out when ``None`` and otherwise goes between ``unit`` and ``expr``.
    """
    row: dict[str, Any] = {"name": name, "unit": unit}
    if spec_row is not None:
        row["spec_row"] = spec_row
    row["expr"] = expr
    if limits:
        row["limits"] = limits
    return row


def process_entries(names: Iterable[str] | None = None) -> list[dict[str, Any]]:
    """The `corners.process` array: one ``{name, sections}`` entry per corner.

    ``names`` defaults to the harness's own default corner set,
    ``corners.CORNER_SETS[corners.DEFAULT_CORNER_SET]`` -- the five classic MOS
    corners (tt/ff/ss/fs/sf, in that order) while that default is ``mos``.
    Which set is the default is ``corners``'s to define, not this module's
    (issue #757): ``corners.resolve_corners`` and ``klt_drive.PROCESSES`` read
    the same name, so the harness and the `klt sim` requests cannot select
    different default sets. ``sections`` is ``corners.CORNERS[name].sections``
    converted to a list -- the harness holds it as a tuple for hashability,
    and the committed requests render it as a JSON array.
    """
    if names is None:
        names = CORNER_SETS[DEFAULT_CORNER_SET]
    return [{"name": name, "sections": list(CORNERS[name].sections)} for name in names]


def envelope(
    netlist: str,
    corners: Mapping[str, Any],
    analysis: Mapping[str, Any],
    measurements: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """A complete `klt sim` request: the shared envelope around four fields.

    ``write_request`` preserves this key order in the committed ``request-*.json`` files.
    """
    return _request(
        netlist,
        corners,
        {"analysis": dict(analysis)},
        measurements,
    )


def steps_envelope(
    netlist: str,
    corners: Mapping[str, Any],
    analysis_steps: Sequence[Mapping[str, Any]],
    measurements: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """The `analysis_steps[]` form of :func:`envelope` (issue #559).

    A request declares exactly one of ``analysis`` / ``analysis_steps``; the
    step-sequence form is what lets a top-level measurement be *derived* from
    step-scoped results (``wave.hi / wave.drv``) -- the only batch-portable way
    to express a figure the harness computes as one ``.meas`` result divided by
    another. The oxide-safety postlayout generator (issue #559) is its first
    consumer. ``analysis_steps`` lands in the key position ``analysis`` occupies
    in :func:`envelope`'s output, so the committed bytes keep one field order
    across both forms.
    """
    return _request(
        netlist,
        corners,
        {"analysis_steps": list(analysis_steps)},
        measurements,
    )


def _request(
    netlist: str,
    corners: Mapping[str, Any],
    analysis_field: Mapping[str, Any],
    measurements: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """The shared envelope around the analysis field(s) the caller picked."""
    return {
        "netlist": netlist,
        "engine": ENGINE,
        "models": {"pdk": PDK_VARIANT, "lib": MODEL_LIB},
        "corners": dict(corners),
        "batch": {
            "runner_version_check": RUNNER_VERSION_CHECK,
            "capacity_wait_s": CAPACITY_WAIT_S,
        },
        **dict(analysis_field),
        "measurements": list(measurements),
        "options": {
            "timeout_s": TIMEOUT_S,
            "keep_artifacts": KEEP_ARTIFACTS,
            "ngspice_init": list(NGSPICE_INIT),
        },
    }
