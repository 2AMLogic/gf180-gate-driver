"""Command-line arguments shared by the LVS and PEX extraction runners."""

from __future__ import annotations

import argparse
from pathlib import Path


def build_parser(
    description: str | None, *, reference: Path | None = None
) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("gds", type=Path, help="path to the GDS/OASIS file")
    parser.add_argument("--block", help="report subdirectory (default: the GDS stem)")
    parser.add_argument("--deck", default="gf180mcu", help="extraction deck")
    parser.add_argument("--top", default=None, help="top cell (default: the GDS stem)")
    if reference is not None:
        parser.add_argument(
            "--reference",
            type=Path,
            default=reference,
            help="reference netlist (regenerated before the run)",
        )
    parser.add_argument("--klt", help="path to the klt binary (default: 'klt' on PATH)")
    return parser
