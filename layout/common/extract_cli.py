"""Command lines shared by the LVS and PEX extraction runners.

Both the arguments the runners accept and the ``klt extract`` argv they send.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import cli_args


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
    cli_args.add_klt(parser)
    return parser


def build_extract_argv(
    klt: str,
    gds: Path,
    *,
    deck: str,
    top: str,
    spice_path: Path | None,
    parasitics: bool = False,
) -> list[str]:
    """The ``klt extract`` command for one run, always asking for the JSON report.

    ``spice_path`` names the netlist ``klt`` is to write; ``None`` passes
    ``--no-netlist`` instead (``klt`` refuses the two together).
    """
    argv = [klt, "extract", str(gds), "--deck", deck, "--top", top]
    if parasitics:
        argv.append("--parasitics")
    argv += ["--format", "json"]
    if spice_path is None:
        return [*argv, "--no-netlist"]
    return [*argv, "-o", str(spice_path)]
