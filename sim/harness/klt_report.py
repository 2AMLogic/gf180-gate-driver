"""Read a committed `klt sim` report in either container the tool writes.

`klt sim --report-out <path>` writes the report envelope as indented JSON, or
gzip-compressed when ``<path>`` ends ``.gz``. The compressed form is how a
Monte Carlo sample set is committed from issue #1371 on: one entry per sample
makes a 15,000-sample report about 25 MB plain and about 1.4 MB compressed,
and it is the same envelope either way. The sample sets committed before that
stay plain -- they are append-only evidence -- so a script that tabulates one
reads it through :func:`read_report` and takes both.

Detection is by the gzip magic bytes, never the file name: the rule klt's own
readers apply (``klayout_tools/_jsongz.py``), so a report reads the same here
as it does under `klt yield` and `klt signoff`, whatever it is called.

The two scripts that read a campaign's per-corner statistics out of one,
``mirror_budget.py`` and ``trip_budget.py`` under ``uvlo-reference-study/klt``,
take them through :func:`monte_carlo_summaries`. It is one lookup, so a report
that gives a trip two summaries at one corner is refused by both scripts
instead of read differently by each (issue #2422).

Stdlib-only and import-cheap on the same terms as ``klt_request.py``: the
scripts that call this run on the PDK-free CI runner.
"""

from __future__ import annotations

import gzip
import json
import os
from collections.abc import Iterable
from typing import Any

GZIP_MAGIC = b"\x1f\x8b"


def read_report(path: str | os.PathLike[str]) -> Any:
    """The report at ``path`` as parsed JSON, decompressed first if it is gzip.

    Nothing is caught: a truncated gzip stream raises ``EOFError``, a damaged
    one ``gzip.BadGzipFile`` (its CRC check) and malformed JSON
    ``json.JSONDecodeError``, so a caller stops on a report it cannot read
    whole.
    """
    with open(path, "rb") as handle:
        data = handle.read()
    if data.startswith(GZIP_MAGIC):
        data = gzip.decompress(data)
    return json.loads(data)


def monte_carlo_summaries(
    report: Any, names: Iterable[str], corner_ids: Iterable[str]
) -> dict[str, dict[str, Any]]:
    """The Monte Carlo summary rows of ``names`` at ``corner_ids``.

    ``{corner_id: {name: row}}`` over ``measurements[].monte_carlo.by_corner[]``
    of a parsed report. A row is selected by its measurement's name and its
    whole ``corner_id``, and returned as the report holds it. A measurement
    under any other name and a row at any other point are not read, and a
    selected summary the report lacks is simply absent, so the caller's own
    lookup stops on it.

    A selected summary is stated once. A second measurement block under one
    of ``names``, or a second row at one of ``corner_ids`` within a block,
    raises ``ValueError`` naming the measurement and, for a row, the corner.
    Nothing chooses between the two, even where their values agree.
    """
    names, corner_ids = frozenset(names), frozenset(corner_ids)
    seen = set()
    selected: dict[str, dict[str, Any]] = {}
    for measurement in report["measurements"]:
        name = measurement["name"]
        if name not in names:
            continue
        if name in seen:
            raise ValueError(f"{name}: repeated Monte Carlo measurement")
        seen.add(name)
        for row in measurement["monte_carlo"]["by_corner"]:
            corner_id = row["corner_id"]
            if corner_id not in corner_ids:
                continue
            rows = selected.setdefault(corner_id, {})
            if name in rows:
                raise ValueError(
                    f"{name}: duplicate Monte Carlo summary at {corner_id}"
                )
            rows[name] = row
    return selected
