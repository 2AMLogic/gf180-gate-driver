"""Testbench manifests.

Ported from `2AMLogic/gf180-bandgap` (sim/harness/testbench.py) and adapted
for this repo's two-rail (``vlogic`` / ``vdrv``) supply axis -- see
``sim/harness/corners.py``.

Testbenches follow the directory convention ratified in ``sim/README.md``:
each experiment gets ``sim/<experiment-slug>/`` and its testbench lives in
that experiment's ``testbench/`` subdirectory:

    sim/<experiment-slug>/testbench/tb.json            the manifest (this module)
    sim/<experiment-slug>/testbench/<something>.spice  a *netlist fragment*

The fragment must NOT contain ``.include`` of models, ``.lib``, ``.temp``,
``.control`` or ``.end``: the harness owns all of those so that one netlist
can be swept across the whole PVT grid without editing. The harness hands the
fragment, per rail declared in the manifest's ``rails`` map (default: this
repo's two rails, ``vlogic`` and ``vdrv`` -- see ``corners.DEFAULT_RAILS``):

    <rail>_val   the supply for this PVT point (nominal, +tol or -tol)
    <rail>_nom   the rail's nominal supply, for ratio-style measurements

plus ``temp_c`` (also applied via ``.temp``) and anything in the manifest's
``params`` map.

A manifest may also name a **device under test**::

    sim/<experiment-slug>/testbench/tb.json   {"dut": "sim/dut/gate_driver_top.spice"}

The DUT is a second fragment holding nothing but ``.subckt`` definitions;
the harness ``.include``s it ahead of the testbench so several testbenches
share one netlist, and so the *same* testbench can be re-run against a
different netlist (a frozen copy, or a post-layout extracted netlist) with
``--dut <path>`` and no edit to the testbench at all. Which netlist a record
was taken against is carried in its **Netlist provenance** field.
"""

from __future__ import annotations

import hashlib
import json
import operator
from dataclasses import dataclass, field
from pathlib import Path

from .corners import (
    DEFAULT_CORNER_SET,
    DEFAULT_TEMPERATURES_C,
    DEFAULT_RAILS,
    DEFAULT_SUPPLY_TOLERANCE,
    Rail,
)

MANIFEST_NAME = "tb.json"

#: Name of the per-experiment subdirectory that holds the testbench, per
#: the directory convention in ``sim/README.md``.
TESTBENCH_DIRNAME = "testbench"

#: A DUT fragment is allowed to pull in sub-netlists of its own (an extracted
#: netlist routinely does), but it must not own the deck: a stray ``.end``
#: would truncate every generated deck at the DUT, and ``.lib`` / ``.temp``
#: would pin the corner the harness is sweeping.
FORBIDDEN_DUT_DIRECTIVES = (".control", ".endc", ".end", ".lib", ".temp")

#: A testbench netlist fragment is held to the DUT restrictions and must not
#: ``.include`` anything either.
FORBIDDEN_DIRECTIVES = FORBIDDEN_DUT_DIRECTIVES + (".include",)

#: Repository root -- ``sim/harness/testbench.py`` -> ``<repo>``. DUT paths in
#: a manifest are written repo-relative so they read the same from anywhere.
REPO_ROOT = Path(__file__).resolve().parents[2]


def _parse_rails(manifest: dict) -> tuple[Rail, ...]:
    """``{"vlogic": {"nominal_v": 3.3, "tolerance": 0.1}, ...}`` -> ``Rail`` tuple.

    Preserves the manifest's own key order (Python dicts and ``json.loads``
    both do) since that order becomes the ``<rail><volts>v-...`` token order
    in every corner-id this testbench produces.

    A manifest with **no** ``rails`` key at all falls back to this repo's two
    default rails (``corners.DEFAULT_RAILS``). A manifest that declares
    ``"rails": {}`` **explicitly** opts into zero rails -- a device-level
    testbench with no circuit supply to sweep, per ``sim/README.md``'s
    ``nosupply`` convention (``corners.tied_supply_grid(())`` /
    ``corners.NO_SUPPLY``) -- so the two cases must be told apart by key
    *presence*, not by truthiness of the value.
    """
    if "rails" not in manifest:
        return DEFAULT_RAILS
    manifest_rails = manifest["rails"]
    if not manifest_rails:
        return ()
    rails = []
    for name, spec in manifest_rails.items():
        rails.append(
            Rail(
                name=name,
                nominal_v=float(spec["nominal_v"]),
                tolerance=float(spec.get("tolerance", DEFAULT_SUPPLY_TOLERANCE)),
                extra_v=tuple(float(v) for v in spec.get("extra_v", ())),
            )
        )
    return tuple(rails)


@dataclass
class Testbench:
    directory: Path
    name: str
    netlist: Path
    dut: Path | None = None
    description: str = ""
    claim: str = ""
    subset_reason: str = ""
    rails: tuple[Rail, ...] = DEFAULT_RAILS
    temperatures_c: tuple[float, ...] = DEFAULT_TEMPERATURES_C
    corners: tuple[str, ...] = (DEFAULT_CORNER_SET,)
    stretch: bool = False
    analyses: tuple[str, ...] = ("op",)
    measure: dict[str, str] = field(default_factory=dict)
    params: dict[str, str | float] = field(default_factory=dict)
    checks: dict[str, dict] = field(default_factory=dict)
    options: tuple[str, ...] = ()

    @property
    def experiment(self) -> str:
        """The ``<experiment-slug>`` this testbench belongs to.

        ``sim/<experiment-slug>/testbench/tb.json`` -> ``<experiment-slug>``.
        """
        return self.directory.parent.name

    @property
    def experiment_dir(self) -> Path:
        """``sim/<experiment-slug>/`` -- where records/corners/snapshots live."""
        return self.directory.parent

    @property
    def netlist_sha256(self) -> str:
        return hashlib.sha256(self.netlist.read_bytes()).hexdigest()

    @property
    def manifest_sha256(self) -> str:
        return hashlib.sha256((self.directory / MANIFEST_NAME).read_bytes()).hexdigest()

    @property
    def dut_sha256(self) -> str:
        return "" if self.dut is None else hashlib.sha256(self.dut.read_bytes()).hexdigest()

    @property
    def dut_path(self) -> str:
        """The DUT netlist as a repo-relative path (absolute if outside the repo)."""
        if self.dut is None:
            return ""
        return _repo_relative(self.dut)

    @property
    def dut_provenance_class(self) -> str:
        """``schematic`` / ``extracted`` / ``frozen schematic`` -- read off the DUT path.

        ``sim/README.md`` requires every record to say whether it was taken
        against the schematic netlist or a post-layout extracted one. The
        classification follows the directory the DUT lives in so that a
        post-layout re-run reports itself correctly with no flag to forget:
        anything under ``layout/`` is extracted.
        """
        return _classify_dut_path(self.dut_path)

    def provenance(self) -> dict:
        dut_path = self.dut_path
        return {
            "netlist": self.netlist.name,
            "netlist_sha256": self.netlist_sha256,
            "manifest_sha256": self.manifest_sha256,
            "dut": dut_path,
            "dut_sha256": self.dut_sha256,
            "dut_provenance_class": _classify_dut_path(dut_path),
        }


#: The bounds a ``checks`` entry may state, each paired with the comparison
#: that *fails* it. These two mappings are the one definition of a bound
#: (issue #2374): :func:`validate_checks` accepts exactly the keys derived
#: from them, :func:`report.evaluate_checks` grades by iterating them, and
#: the record's limits column lists them. A bound therefore cannot be
#: accepted and displayed while nothing compares against it. Mapping order is
#: the order failures are reported in, and every comparison is strict -- an
#: observation equal to its limit passes.
#:
#: Per-point: a reading under ``min`` or over ``max`` fails at that corner.
POINT_BOUNDS = {"min": operator.lt, "max": operator.gt}

#: Grid-level: a measurement's spread across the whole sweep fails when it is
#: over ``max_spread_pct`` or under ``min_spread_pct``.
GRID_BOUNDS = {"max_spread_pct": operator.gt, "min_spread_pct": operator.lt}

#: Keys a check's ``stretch`` override may carry -- the per-point bounds
#: only. A spread check is a property of the whole grid, not of one corner,
#: so scoping one to the stretch points would be meaningless.
STRETCH_KEYS = tuple(POINT_BOUNDS)

#: Every bound, in the order the record's limits column lists them.
LIMIT_KEYS = STRETCH_KEYS + tuple(GRID_BOUNDS)

#: Keys a ``checks`` entry may carry: the bounds, then ``stretch`` -- the
#: corner-scoped override validated by :func:`validate_checks` -- and
#: ``description``, free text copied onto the record.
CHECK_KEYS = LIMIT_KEYS + ("stretch", "description")


def effective_limits(check: dict, stretch: bool) -> dict:
    """A check's per-point ``min``/``max`` as they apply at one tier.

    The one reading of a ``checks`` entry's two tiers, shared by the harness
    evaluator (:func:`report.evaluate_checks`, the local evidence) and the
    KLT drive generators (the fleet requests), so both grade the same
    numbers (issue #733). Each caller keeps its own job: the evaluator
    decides which points are stretch points, the generators which request
    is which tier.

    ``stretch=False`` reads the nominal bounds. ``stretch=True`` applies the
    check's ``stretch`` override when it has one: a side the override names
    replaces the nominal side, a side it omits inherits the nominal value,
    and a side it names as ``null`` is unset at that tier. Only ``min`` and
    ``max`` are returned, and only when non-``null`` -- an empty dict means
    the check holds no per-point bound at this tier. The ``*_spread_pct``
    keys are grid-level and never resolve here. The result is a fresh dict,
    so a caller may apply its own overrides onto it.
    """
    if stretch:
        check = {**check, **(check.get("stretch") or {})}
    return {k: v for k, v in check.items() if k in STRETCH_KEYS and v is not None}


def validate_checks(tb: "Testbench", manifest_path: Path) -> None:
    """Reject a ``checks`` block the harness would silently mis-evaluate.

    Two failure modes matter here, both of which otherwise look exactly like
    a passing run (issue #125):

    * a **misspelled key** (``"maximum"``, ``"streach"``) is not a bound the
      evaluator knows, so the measurement ends up unchecked while the record
      still says PASS;
    * a ``stretch`` override on a testbench that never *visits* a stretch
      point -- ``"stretch": false``, or no rail carrying an ``extra_v`` --
      can never fire, so the stricter bound reads as enforced but every
      point is judged against the looser nominal one.

    Both are refused at load time instead of at read-the-record time.
    """
    for name, spec in tb.checks.items():
        if not isinstance(spec, dict):
            raise ValueError(
                f"{manifest_path}: check {name!r} must be an object, got {type(spec).__name__}"
            )
        unknown = [key for key in spec if key not in CHECK_KEYS]
        if unknown:
            raise ValueError(
                f"{manifest_path}: check {name!r} has unknown key(s) "
                f"{', '.join(repr(k) for k in unknown)}; known keys: "
                + ", ".join(CHECK_KEYS)
            )
        stretch = spec.get("stretch")
        if stretch is None:
            continue
        if not isinstance(stretch, dict) or not stretch:
            raise ValueError(
                f"{manifest_path}: check {name!r}'s 'stretch' must be a non-empty object "
                f"of {'/'.join(STRETCH_KEYS)} bounds, e.g. "
                '{"min": 0.5, "stretch": {"min": 1.0}}'
            )
        unknown = [key for key in stretch if key not in STRETCH_KEYS]
        if unknown:
            raise ValueError(
                f"{manifest_path}: check {name!r}'s 'stretch' has unknown key(s) "
                f"{', '.join(repr(k) for k in unknown)}; a stretch override may only "
                f"scope the per-point bounds: {', '.join(STRETCH_KEYS)}"
            )
        stretch_rails = [rail.name for rail in tb.rails if rail.extra_v]
        if not tb.stretch or not stretch_rails:
            raise ValueError(
                f"{manifest_path}: check {name!r} declares a 'stretch' bound, but this "
                "testbench never runs a stretch point"
                + (
                    " (no rail declares 'extra_v')"
                    if not stretch_rails
                    else " ('stretch' is not true in this manifest)"
                )
                + " -- the stricter bound would never be evaluated and every point "
                "would silently be judged against the looser nominal one. Set "
                '"stretch": true and give a rail an "extra_v" value, or drop the '
                "override."
            )


def _require(manifest: dict, key: str, path: Path):
    if key not in manifest:
        raise ValueError(f"{path}: missing required key {key!r}")
    return manifest[key]


def _repo_relative(path: Path) -> str:
    resolved = path.resolve()
    try:
        return str(resolved.relative_to(REPO_ROOT))
    except ValueError:
        return str(resolved)


def _classify_dut_path(path: str) -> str:
    if path.startswith("layout/"):
        return "extracted"
    if "/frozen/" in path:
        return "frozen schematic"
    return "schematic"


def resolve_dut(value: str | Path, manifest_dir: Path) -> Path:
    """Locate a DUT netlist named by a manifest or by ``--dut``.

    Repo-relative first (how manifests are written, so they read the same
    from any working directory), then relative to the manifest, then as
    given -- which covers an absolute path to a netlist outside the repo.
    """
    candidate = Path(value)
    tried: list[Path] = []
    for option in (REPO_ROOT / candidate, manifest_dir / candidate, candidate):
        if option.is_file():
            return option.resolve()
        tried.append(option)
    raise FileNotFoundError(
        f"DUT netlist {str(value)!r} does not exist; tried: "
        + ", ".join(str(t) for t in tried)
    )


def load(directory: str | Path, dut: str | Path | None = None) -> Testbench:
    """Load a testbench manifest into a :class:`Testbench`.

    Accepts the experiment directory (``sim/<slug>/``), its ``testbench/``
    subdirectory, or the ``tb.json`` path itself. ``dut`` overrides the
    manifest's own ``dut`` key -- the swap point that lets one testbench run
    unedited against a frozen or post-layout extracted netlist.
    """
    # Direct callers may supply a symlink with any name pointing at tb.json.
    directory = Path(directory).resolve()
    tb = try_load(directory, dut)
    if tb is None:
        raise FileNotFoundError(f"no {MANIFEST_NAME} in {directory}")
    return tb


def try_load(candidate: Path, dut: str | Path | None = None) -> Testbench | None:
    """Load the first matching manifest, returning None only when none matches."""
    if candidate.name == MANIFEST_NAME and candidate.is_file():
        target = candidate.resolve()
        if target.name != MANIFEST_NAME:
            raise FileNotFoundError(f"no {MANIFEST_NAME} in {target}")
        candidate = target.parent

    for relative in (Path(TESTBENCH_DIRNAME) / MANIFEST_NAME, Path(MANIFEST_NAME)):
        if (candidate / relative).is_file():
            # Resolve the input directory, keeping a discovered manifest symlink
            # relative to the directory where we found it.
            return _load_manifest(candidate.resolve() / relative, dut)
    return None


def _load_manifest(manifest_path: Path, dut: str | Path | None) -> Testbench:
    directory = manifest_path.parent
    manifest = json.loads(manifest_path.read_text())

    netlist = directory / _require(manifest, "netlist", manifest_path)
    if not netlist.is_file():
        raise FileNotFoundError(f"{manifest_path}: netlist {netlist} does not exist")

    measure = dict(_require(manifest, "measure", manifest_path))
    if not measure:
        raise ValueError(f"{manifest_path}: 'measure' must define at least one measurement")
    for key in measure:
        if not key.replace("_", "").isalnum():
            raise ValueError(
                f"{manifest_path}: measurement name {key!r} must be alphanumeric/underscore "
                "(it becomes an ngspice vector name)"
            )

    dut_value = dut if dut is not None else manifest.get("dut")
    dut_path = resolve_dut(dut_value, directory) if dut_value else None

    rails = _parse_rails(manifest)
    for rail in rails:
        if not rail.name.replace("_", "").isalnum() or not rail.name.islower():
            raise ValueError(
                f"{manifest_path}: rail name {rail.name!r} must be lowercase "
                "alphanumeric/underscore (it becomes an ngspice .param prefix "
                "and a corner-id token)"
            )

    tb = Testbench(
        directory=directory,
        name=manifest.get("name", directory.parent.name),
        netlist=netlist,
        dut=dut_path,
        description=manifest.get("description", ""),
        claim=manifest.get("claim", ""),
        # A manifest may pre-declare why its grid is a deliberate subset of
        # the mandated PVT matrix (e.g. an axis the testbench sweeps
        # internally). --subset-reason still overrides, and either way the
        # text is copied verbatim into the record: sim/README.md wants the
        # justification *on the record*, not merely in a shell history.
        subset_reason=manifest.get("subset_reason", ""),
        rails=rails,
        temperatures_c=tuple(
            float(t) for t in manifest.get("temperatures_c", DEFAULT_TEMPERATURES_C)
        ),
        corners=tuple(manifest.get("corners", (DEFAULT_CORNER_SET,))),
        stretch=bool(manifest.get("stretch", False)),
        analyses=tuple(manifest.get("analyses", ("op",))),
        measure=measure,
        params={k: v for k, v in manifest.get("params", {}).items()},
        checks=dict(manifest.get("checks", {})),
        options=tuple(manifest.get("options", ())),
    )
    validate_netlist(tb)
    validate_dut(tb)
    validate_checks(tb, manifest_path)
    return tb


def _offending_directives(path: Path, forbidden: tuple[str, ...]) -> list[str]:
    problems: list[str] = []
    for lineno, raw in enumerate(path.read_text().splitlines(), start=1):
        line = raw.strip().lower()
        if not line.startswith("."):
            continue
        if line.split()[0] in forbidden:
            problems.append(f"  line {lineno}: {raw.strip()}")
    return problems


def validate_dut(tb: Testbench) -> None:
    """Reject a DUT netlist that would take the deck over.

    An xschem export ends in ``.end``; ``.include``-ing that verbatim would
    truncate every generated deck right after the DUT, and the missing
    measurements would look like a convergence failure rather than the
    packaging mistake it is. ``.include`` *is* allowed here -- an extracted
    netlist legitimately pulls in sub-netlists.
    """
    if tb.dut is None:
        return
    problems = _offending_directives(tb.dut, FORBIDDEN_DUT_DIRECTIVES)
    if problems:
        raise ValueError(
            f"{tb.dut}: a DUT netlist must hold subcircuit definitions only, no "
            f"{', '.join(FORBIDDEN_DUT_DIRECTIVES)} -- the harness supplies the "
            "models, corner libs, temperature and control block:\n" + "\n".join(problems)
        )


def validate_netlist(tb: Testbench) -> None:
    """Reject fragments that try to own what the harness owns.

    Catching this here is much friendlier than debugging a duplicated
    ``.end`` or a hardcoded ``.temp 27`` that silently pins every corner to
    room temperature.
    """
    problems = _offending_directives(tb.netlist, FORBIDDEN_DIRECTIVES)
    if problems:
        raise ValueError(
            f"{tb.netlist}: netlist fragments must not contain "
            f"{', '.join(FORBIDDEN_DIRECTIVES)} -- the harness supplies the models, "
            "corner libs, temperature and control block:\n" + "\n".join(problems)
        )


def discover(root: str | Path) -> list[Path]:
    """Every experiment directory under ``root`` that owns a testbench.

    Looks for ``<root>/<experiment-slug>/testbench/tb.json`` and returns the
    ``<experiment-slug>`` directories, sorted.
    """
    root = Path(root)
    return sorted(
        p.parent.parent for p in root.glob(f"*/{TESTBENCH_DIRNAME}/{MANIFEST_NAME}")
    )
