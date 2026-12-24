#!/usr/bin/env python3
"""A sample set reads the same compressed as plain, in both scripts that open one.

    python3 sim/test_harness_klt_report.py

Standard-library ``unittest`` only, PDK-free and ngspice-free: both readers
are arithmetic over committed JSON, so this runs on the bare ``test`` runner
in ``.github/workflows/ci.yml``.

Why this file exists (issue #1371)
-----------------------------------

A seeded Monte Carlo campaign's sample set -- the ``klt sim`` report with one
entry per sample -- is about 25 MB as indented JSON. ``klt sim --report-out
<name>.json.gz`` writes the same envelope gzip-compressed, about 1.4 MB, and
new sample sets are committed in that form (the convention is stated beside
the file table of ``sim/uvlo-reference-study/README.md``). Two scripts open a
sample set, ``mirror_budget.py`` (``--compare``) and ``trip_budget.py`` (its
reference campaign), and both opened it as plain text.

No compressed fixture is committed: a committed sample set is compressed into
a temporary directory, with the gzip header the tool writes (klt's
``write_json_file``: no embedded file name, zero timestamp), and each reader
must return from it exactly what it returns from the plain file. The
tabulator is handed the compressed bytes under the ``.json`` name it pins and
the comparison under ``.json.gz``, so the two tests together hold the reader
to the tool's own rule: the gzip magic bytes, not the file name.
"""

from __future__ import annotations

import gzip
import pathlib
import tempfile
import unittest
from unittest import mock

from test_mirror_budget import _load as _load_comparison
from test_trip_budget import ENVELOPES, PROBE, _load_tabulator

#: The #555 reference campaign: the one sample set ``trip_budget.py`` pins by
#: name, and a campaign envelope like any other to ``mirror_budget.py``.
SAMPLE_SET = ENVELOPES / "20261120-e1cfcba-klt-sim-uvlo-bandgap-pdk-r-mc.json"


def _write_compressed(source: pathlib.Path, target: pathlib.Path) -> None:
    """``source`` gzip-compressed, headed as ``klt sim --report-out`` heads one."""
    with open(target, "wb") as raw, gzip.GzipFile(
        filename="", mode="wb", fileobj=raw, mtime=0
    ) as stream:
        stream.write(source.read_bytes())


class BothReadersTakeACompressedSampleSet(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        scratch = tempfile.TemporaryDirectory()
        cls.addClassCleanup(scratch.cleanup)
        cls.compressed = pathlib.Path(scratch.name) / (SAMPLE_SET.name + ".gz")
        _write_compressed(SAMPLE_SET, cls.compressed)

    def test_the_fixture_is_the_committed_sample_set_compressed(self) -> None:
        """What the readers are fed is gzip, and holds the committed bytes."""
        self.assertEqual(self.compressed.read_bytes()[:2], b"\x1f\x8b")
        with gzip.open(self.compressed) as stream:
            self.assertEqual(stream.read(), SAMPLE_SET.read_bytes())

    def test_the_comparison_reads_the_same_per_corner_statistics(self) -> None:
        """``mirror_budget.measured()``, the reader behind ``--compare``."""
        budget = _load_comparison()
        plain = budget.measured(SAMPLE_SET)
        self.assertEqual(len(plain), 15)
        self.assertEqual(budget.measured(self.compressed), plain)

    def test_the_tabulator_prints_the_same_tables_over_a_compressed_campaign(
        self,
    ) -> None:
        """``trip_budget.budget()`` with its reference campaign compressed.

        The tabulator opens the campaign by its pinned name under
        ``ENVELOPES``, so the sandbox holds the compressed bytes under that
        ``.json`` name, beside a link to the committed nominal trip report.
        """
        module = _load_tabulator()
        trip, campaign = (f"{module.REFERENCE}{stem}.json" for stem in ("trip", "mc"))
        self.assertEqual(campaign, SAMPLE_SET.name)
        committed = module.budget(PROBE)
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(
            module, "ENVELOPES", pathlib.Path(tmp)
        ):
            (pathlib.Path(tmp) / trip).symlink_to(ENVELOPES / trip)
            (pathlib.Path(tmp) / campaign).symlink_to(self.compressed)
            compressed = module.budget(PROBE)
        self.assertEqual(compressed, committed)


if __name__ == "__main__":
    unittest.main()
