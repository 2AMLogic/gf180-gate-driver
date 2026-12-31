"""gf180mcu PDK discovery.

No PDK path is ever hardcoded into a netlist or a testbench. Everything
resolves through this module so that the harness runs unchanged on a
developer box, a CI runner, or a fresh agent container.

Resolution order (first hit wins):

1. ``GF180_PDK_PATH``   -- absolute path to the *variant* directory
                           (the one containing ``libs.tech/``), e.g.
                           ``~/.volare/gf180mcuD``.
2. ``PDK_ROOT`` (+ ``PDK``, default ``gf180mcuD``) -- the conventional
                           open_pdks / volare / OpenLane environment.
3. ``sim/pdk.local.json`` -- machine-local override, git-ignored.
4. ``sim/pdk.json``      -- committed defaults: variant + search roots.
5. Built-in search roots -- volare store, open_pdks install prefixes.

Ported from `2AMLogic/gf180-bandgap` (sim/harness/pdk.py), unchanged: PDK
resolution is single-supply-agnostic, so this repo's two-rail adaptation
(sim/harness/corners.py) does not need to touch it.
"""

from __future__ import annotations

import json
import os
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SIM_DIR = REPO_ROOT / "sim"

DEFAULT_VARIANT = "gf180mcuD"

# Search roots used when nothing else pins the PDK down. Each is a directory
# that is expected to *contain* variant directories (gf180mcuA..D).
BUILTIN_SEARCH_ROOTS = (
    "~/.volare",
    "~/.ciel",
    "/usr/share/pdk",
    "/usr/local/share/pdk",
    "~/share/pdk",
    "/opt/pdk",
)

INSTALL_HINT = """\
gf180mcu PDK not found.

Install it with volare (recommended, ~5 GB):

    pip install volare
    volare enable --pdk gf180mcu <version-hash>     # see: volare ls-remote --pdk gf180mcu

volare installs into ~/.volare/<variant> and this harness finds it there
automatically. If your PDK lives somewhere else, point the harness at it:

    export GF180_PDK_PATH=/path/to/gf180mcuD        # variant dir, contains libs.tech/
    # or the conventional pair:
    export PDK_ROOT=/path/to/pdk-root
    export PDK=gf180mcuD

...or commit-free machine-local config in sim/pdk.local.json:

    {"variant": "gf180mcuD", "search_roots": ["/my/pdks"]}
"""


class PdkNotFound(RuntimeError):
    """Raised when no usable gf180mcu install can be located."""


@dataclass(frozen=True)
class Pdk:
    """A located gf180mcu install."""

    path: Path          # .../gf180mcuD
    variant: str        # gf180mcuD
    source: str         # how we found it (for provenance in results)

    @property
    def ngspice_dir(self) -> Path:
        return self.path / "libs.tech" / "ngspice"

    @property
    def xschem_dir(self) -> Path:
        return self.path / "libs.tech" / "xschem"

    @property
    def design_include(self) -> Path:
        """Global switches / corner params. Must be included before models."""
        return self.ngspice_dir / "design.ngspice"

    @property
    def model_lib(self) -> Path:
        """Main device model library (``.lib <section>`` sections)."""
        return self.ngspice_dir / "sm141064.ngspice"

    @property
    def version(self) -> str:
        """open_pdks commit recorded by volare, or 'unknown'."""
        sources = self.path / "SOURCES"
        if sources.is_file():
            text = sources.read_text()
            for line in text.splitlines():
                parts = line.split()
                if len(parts) >= 2 and parts[0] == "open_pdks":
                    return parts[1]
            text = text.strip()
            if text:
                return text.splitlines()[0].strip()
        return "unknown"

    def provenance(self) -> dict:
        return {
            "path": str(self.path),
            "variant": self.variant,
            "open_pdks_version": self.version,
            "discovered_via": self.source,
        }


def _load_config() -> dict:
    """Merge sim/pdk.json with sim/pdk.local.json (local wins)."""
    config: dict = {}
    for name in ("pdk.json", "pdk.local.json"):
        candidate = SIM_DIR / name
        if candidate.is_file():
            try:
                config.update(json.loads(candidate.read_text()))
            except json.JSONDecodeError as exc:  # pragma: no cover - config typo
                raise RuntimeError(f"{candidate} is not valid JSON: {exc}") from exc
    return config


def _expand(path: str) -> Path:
    return Path(os.path.expandvars(os.path.expanduser(path)))


def _parent_roots(config: dict) -> Iterator[tuple[str, str]]:
    """Yield ``(root, source)`` pairs for variant parents, in priority order.

    Lazy: the configured roots are not read unless ``PDK_ROOT`` misses.
    """
    pdk_root = os.environ.get("PDK_ROOT")
    if pdk_root:
        yield pdk_root, "PDK_ROOT"
    for root in list(config.get("search_roots") or ()) + list(BUILTIN_SEARCH_ROOTS):
        yield root, f"search_root:{root}"


def find_pdk() -> Pdk:
    """Locate a gf180mcu install, or raise :class:`PdkNotFound`."""
    config = _load_config()
    variant = os.environ.get("PDK") or config.get("variant") or DEFAULT_VARIANT

    direct = os.environ.get("GF180_PDK_PATH")
    if direct:
        path = _expand(direct)
        candidate = Pdk(path=path, variant=path.name, source="GF180_PDK_PATH")
        if not candidate.model_lib.is_file():
            # Joined as text so the path renders as supplied (e.g. "./libs.tech").
            expected = f"{path}/{candidate.model_lib.relative_to(path)}"
            raise PdkNotFound(
                f"GF180_PDK_PATH={direct} does not look like a gf180mcu variant "
                f"directory (expected {expected}).\n\n"
                + INSTALL_HINT
            )
        return candidate

    tried: list[str] = []
    for root, source in _parent_roots(config):
        path = _expand(root) / variant
        tried.append(str(path))
        candidate = Pdk(path=path, variant=variant, source=source)
        if candidate.model_lib.is_file():
            return candidate

    raise PdkNotFound(
        "Looked for gf180mcu variant %r in:\n  %s\n\n%s"
        % (variant, "\n  ".join(tried), INSTALL_HINT)
    )
