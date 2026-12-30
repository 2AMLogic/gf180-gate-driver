"""Command-line declarations shared by the ``layout/`` report runners."""

from __future__ import annotations

import argparse
from pathlib import Path


def add_klt(parser: argparse.ArgumentParser) -> None:
    """Register the optional ``--klt`` binary override."""
    parser.add_argument("--klt", help="path to the klt binary (default: 'klt' on PATH)")


def build_check_parser(description: str | None) -> argparse.ArgumentParser:
    """Start a DRC/ERC parser with the GDS path and report fixture."""
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("gds", type=Path, help="path to the GDS/OASIS file to check")
    parser.add_argument(
        "--fixture",
        help="report subdirectory name (default: the GDS file's stem)",
    )
    return parser
