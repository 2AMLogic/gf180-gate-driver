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

Stdlib-only and import-cheap on the same terms as ``klt_request.py``: the
scripts that call this run on the PDK-free CI runner.
"""

from __future__ import annotations

import gzip
import json
import os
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
