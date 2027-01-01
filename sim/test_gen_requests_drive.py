#!/usr/bin/env python3
"""The core drive's generators read their manifest and the harness alike.

    python3 sim/test_gen_requests_drive.py    # or: python3 -m unittest ...

The per-area sibling of ``sim/test_gen_requests.py`` (issue #1266), which
holds the byte comparison the drive generators are held to. The byte
comparison cannot see a value typed twice within one path move in one place
and not the other, so the classes here read those parities off the committed
requests and manifests instead: the schematic bench's item-5 shards, the PEX
generator's requests and circuit body, the attribution CLI's controls and
the source-include lookup it shares with the PEX generator, both post-layout
drive facets and their CLIs, the input transfer characteristic's graded
hysteresis request against its characterisation, and the default process
set every tracked request takes from the harness. An edit goes into a
sandbox manifest, harness module or generator and the requests are read
back; a check reads what a path writes or renders, never how its source
imports or spells a constant (the operator's ruling, #796). Each class's
docstring carries its own rationale.

Standard-library ``unittest`` only, PDK-free and klt-free, like the byte
comparison; the sandbox, loader and regression helpers are
``sim/gen_requests_testlib.py``'s, and nothing under ``sim/`` is written.
"""

from __future__ import annotations

import json
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock


SIM = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(SIM))

from gen_requests_testlib import (  # noqa: E402
    ATTRIBUTION_SCRIPT,
    CORE_KLT,
    MOVED_DUT,
    MOVED_DUT_MARKER,
    POSTLAYOUT_DRIVE_FACETS,
    SCHEMATIC_DUT,
    SCRIPTS,
    DriveTransientEdit,
    EditedManifestSandbox,
    _expect_moved_dut,
    _install_above_entry_point,
    _load_by_path,
    _load_harness,
    _mirror_attribution,
    _mirror_generators,
    _parse_request,
    _regenerate_under_edit,
    _run_attribution,
    _run_generator,
    _run_in_sandbox,
    _stage_generator,
    _stage_moved_dut,
    _tracked_requests,
    _written_files,
    _written_requests,
)
from harness.schematic_deck import IN_DELAY_NS, in_pulse, include_target  # noqa: E402


class TypicalHysteresisRequestIsTheCharacterisationAtOnePoint(unittest.TestCase):
    """The graded hysteresis request is the characterisation at the typical point.

    T1 item 5's ``input_hysteresis`` row is graded by
    ``input-transfer-characteristic/klt/request-hysteresis-typical.json``
    (issue #1260). Decision record 0001 Decision 2 states the band as a
    typical value only, and a ``klt sim`` limit holds at every corner of its
    request, so the row cannot cite the fifteen-point characterisation:
    bound as it is, the row would fail a receiver that meets the band at
    typical and not at some other corner. What the graded request may differ
    in is its corner set and its spec-row tag and nothing else -- its limit,
    its steps and its reported rows are the characterisation's own, or the
    row is graded against a method the committed evidence did not measure.

    Both are read off the committed documents, so the ratified figures stay
    held. The behavioural test edits the band in a sandbox and reads both
    requests back: the one check that can tell a limit read off the generator
    from a copy that agrees with it today.
    """

    DIRECTORY = "input-transfer-characteristic/klt"
    SCRIPT = f"{DIRECTORY}/gen_requests.py"
    CHARACTERISATION = "request-hysteresis.json"
    TYPICAL = "request-hysteresis-typical.json"
    # The two quasi-static widths, at IN_DRV and at OUT, are the graded rows.
    WIDTHS = ("ramp1ms_indrv_width_v", "ramp1ms_out_width_v")

    def _committed(self, name: str) -> dict:
        return json.loads((SIM / self.DIRECTORY / name).read_text())

    @staticmethod
    def _graded(document: dict) -> dict[str, dict]:
        """The limit-bearing derived rows of a hysteresis request, by name."""
        return {row["name"]: row for row in document["measurements"] if "limits" in row}

    @staticmethod
    def _ungraded(document: dict) -> list[dict]:
        return [row for row in document["measurements"] if "limits" not in row]

    def test_the_graded_request_is_the_characterisation_at_the_typical_point(
        self,
    ) -> None:
        characterisation = self._committed(self.CHARACTERISATION)
        typical = self._committed(self.TYPICAL)

        # The method: the same body and the same three ramp steps, verbatim.
        self.assertEqual(typical["netlist"], characterisation["netlist"])
        self.assertEqual(typical["analysis_steps"], characterisation["analysis_steps"])

        # The rows: the same names in the same order, the ungraded ones identical.
        self.assertEqual(
            [row["name"] for row in typical["measurements"]],
            [row["name"] for row in characterisation["measurements"]],
        )
        self.assertEqual(self._ungraded(typical), self._ungraded(characterisation))

        # The graded rows: the two quasi-static widths at the characterisation's
        # own limit, each tagged with the item-5 row it grades.
        graded, bound = self._graded(characterisation), self._graded(typical)
        self.assertEqual(tuple(graded), self.WIDTHS)
        for name in self.WIDTHS:
            self.assertEqual(
                {key: value for key, value in bound[name].items() if key != "spec_row"},
                graded[name],
                name,
            )
            self.assertEqual(
                list(bound[name]), ["name", "unit", "spec_row", "expr", "limits"], name
            )
        self.assertEqual(
            {bound[name]["spec_row"] for name in self.WIDTHS}, {"input_hysteresis"}
        )

        # The limit is decision record 0001 Decision 2's: 10 % of the logic
        # rail's nominal 3.3 V.
        self.assertEqual(
            [bound[name]["limits"] for name in self.WIDTHS],
            [{"min": 0.33}, {"min": 0.33}],
        )

        # The corners: `tt` / 27 C, both rails nominal -- one of the
        # characterisation's own points -- and nothing else.
        axes, full = typical["corners"], characterisation["corners"]
        self.assertEqual([entry["name"] for entry in axes["process"]], ["tt"])
        self.assertEqual(
            axes["process"][0]["sections"],
            next(entry["sections"] for entry in full["process"] if entry["name"] == "tt"),
        )
        self.assertEqual(axes["temperature_c"], [27.0])
        self.assertIn(27.0, full["temperature_c"])
        self.assertEqual(
            axes["supply_v"], {"vsup_logic": [3.3], "vsup_drv": [5.0]}
        )
        self.assertEqual(axes["supply_v"], full["supply_v"])

    def test_the_band_is_one_definition_in_both_requests(self) -> None:
        """Editing the band moves both requests' graded limits together.

        ``HYSTERESIS_TYP_V`` is the volts figure each request grades, so set
        above the entry point in the sandbox it reaches both: each regenerated
        request carries the edited minimum on the same two rows and nothing
        else of either moves, while ``request-levels.json`` keeps its
        committed bytes.
        """
        edit = _install_above_entry_point(self.SCRIPT, "HYSTERESIS_TYP_V = 0.66")
        documents = _regenerate_under_edit(
            self,
            self.SCRIPT,
            edit,
            (self.CHARACTERISATION, self.TYPICAL),
        )
        for name, (before, after) in documents.items():
            with self.subTest(request=name):
                self.assertEqual(
                    {row: r["limits"] for row, r in self._graded(after).items()},
                    {row: {"min": 0.66} for row in self._graded(before)},
                )
                self.assertEqual(self._ungraded(after), self._ungraded(before))


class LevelsBodyFollowsHysteresisCircuit(unittest.TestCase):
    """``body-levels.spice`` is the hysteresis circuit with one waveform swapped.

    The generator matches the stimulus block of ``body-hysteresis.spice``
    verbatim rather than reading SPICE spellings, so an edit outside the
    block reaches the levels body, and one inside it, or a second ``vpls``
    beside it, is refused before any of the four files is written.
    """

    SCRIPT = "input-transfer-characteristic/klt/gen_requests.py"
    # (head of the card the edit lands on, its text before, its text after)
    CIRCUIT_EDITS = (
        ("cload ", "1n", "1n ic=0.1"),
        ("vsup_drv ", "dc 5.0", "dc 5.5"),
        ("bin IN ", "v(VDD_LOGIC)*v(pls)", "v(pls)*v(VDD_LOGIC)"),
    )

    def setUp(self) -> None:
        self.sim = _stage_generator(self, self.SCRIPT)
        bench = (self.sim / self.SCRIPT).parent
        self.source = bench / "body-hysteresis.spice"
        self.levels = bench / "body-levels.spice"

    def assert_refused(self, staged: str) -> None:
        """Fail on ``staged`` naming the template and ``vpls``; write nothing."""
        self.source.write_text(staged)
        result = _run_generator(self.sim, self.SCRIPT)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(
            f"{self.source.name}: expected the vpls placeholder block", result.stderr
        )
        self.assertEqual(
            _written_files(self.source.parent), [self.source.name, "gen_requests.py"]
        )

    def test_unchanged_template_renders_one_active_plateau_source(self) -> None:
        (placeholder,) = (
            line for line in self.source.read_text().splitlines() if line.startswith("vpls ")
        )
        result = _run_generator(self.sim, self.SCRIPT)
        self.assertEqual(result.returncode, 0, result.stderr)
        # Every line naming vpls, so a commented-out source would show here too.
        (waveform,) = (
            line for line in self.levels.read_text().splitlines() if "vpls" in line.lower()
        )
        self.assertTrue(waveform.startswith("vpls pls 0 pwl("), waveform)
        self.assertNotEqual(waveform, placeholder)

    def test_circuit_edits_reach_levels_with_its_own_waveform(self) -> None:
        original = (SIM / self.SCRIPT).with_name(self.levels.name).read_text()
        source = self.source.read_text()
        for head, before, after in self.CIRCUIT_EDITS:
            with self.subTest(card=head):
                (card,) = (line for line in original.splitlines() if line.startswith(head))
                edited = card.replace(before, after)
                self.assertNotEqual(edited, card)
                self.source.write_text(source.replace(card, edited))

                result = _run_generator(self.sim, self.SCRIPT)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(self.levels.read_text(), original.replace(card, edited))

    def test_invalid_placeholder_writes_nothing(self) -> None:
        source = self.source.read_text()
        (waveform,) = (
            line for line in source.splitlines(keepends=True) if line.startswith("vpls ")
        )
        conditional = (
            ".param variant=1\n.if (variant)\n{active}\n.else\n"
            + waveform
            + ".endif\n"
        )
        # A delay on the levels source would shift the first 0.7 plateau
        # past the request's 9.95 us sample, even across a blank or comment.
        replacements = (
            "",
            waveform * 2,
            waveform + "+ td=10u\n",
            waveform + "\n* delay\n  + td=10u\n",
            waveform + "  // delay\n+ td=10u\n",
            # The active branch would keep the placeholder if the generator
            # counted only the plain spelling in the inactive branch.
            conditional.format(active=waveform.rstrip() + " $ nominal"),
            conditional.format(active="vpls, pls, 0 pwl(0 0 1 0)"),
            "  VPLS,pls,0 pwl(0 0 1 0)\n" + waveform,
            "vpls, pls, 0 pwl(0 0 1 0)\n",
            waveform.rstrip("\n") + " $ nominal\n",
            "  " + waveform.upper().rstrip("\n") + " ; x\n" + waveform,
        )
        cases = [(waveform, replacement) for replacement in replacements]
        cases += [
            # Matched mid-line, the comment's prefix would stay behind and
            # comment out the rendered source.
            ("\n* unit triangle", "\n* test * unit triangle"),
            ("(placeholder; each", "(placeholder: each"),
            ("pwl(0 0 1 0)", "pwl(0 0 1 1)"),
            (waveform, waveform + "\n"),
        ]
        for before, after in cases:
            with self.subTest(before=before, after=after):
                self.assertEqual(source.count(before), 1)
                self.assert_refused(source.replace(before, after))

    def test_second_vpls_beside_the_intact_placeholder_writes_nothing(self) -> None:
        source = self.source.read_text()
        self.assertTrue(source.endswith("\n"))
        self.assert_refused(source + "  VpLs,pls,0 pwl(0 0 1 0)\n")


class PostlayoutDriveRequestsMatchTheirManifests(unittest.TestCase):
    """The post-layout drive requests carry their tb.json checks.

    Every applicable min and max of each facet's ``testbench/tb.json`` must
    appear as a request limit at the tier-appropriate bound, the 45 nominal
    and 15 stretch PVT points must be covered exactly once with the 6 V
    stretch rows in their own request, and each request must name the body of
    the DUT variant it grades. The bound policy is un-sharded on purpose: the
    post-layout manifests carry no DR-0016 / DR-0020 exception, so the
    stretch sink bound is 1 A even at ss/sf 125 C -- pinned here the same way
    the PEX test above pins the schematic policy.

    The with-UVLO facet's three 200 ns probes are checked here too, off the
    committed requests alone: each of its four requests carries the plain
    drive request's rows, for the same tier and DUT variant, then the probes
    in request order, each graded by the with-UVLO manifest and carrying its
    limits.
    """

    def _request(self, facet, tier, suffix=""):
        return json.loads(
            (SIM / facet / "klt" / f"request-{tier}{suffix}.json").read_text()
        )

    def test_check_keys_and_effective_limits_match_tbjson(self) -> None:
        for facet, n_checks in POSTLAYOUT_DRIVE_FACETS:
            with self.subTest(facet=facet):
                tb = json.loads(
                    (SIM / facet / "testbench" / "tb.json").read_text()
                )
                self.assertEqual(
                    len(tb["checks"]),
                    n_checks,
                    f"{facet}: tb.json check count moved; re-derive the "
                    "request measurement set from the manifest",
                )
                for tier in ("nominal", "stretch"):
                    for suffix in ("", "-rc"):
                        req = self._request(facet, tier, suffix)
                        limits = {
                            m["name"]: m.get("limits")
                            for m in req["measurements"]
                        }
                        self.assertEqual(
                            set(limits),
                            set(tb["checks"]) | {"vin_max_v", "vin_min_v"},
                            f"{facet} request-{tier}{suffix}: measurement "
                            "set must be the manifest checks plus the two "
                            "ungraded vin columns",
                        )
                        for key, check in tb["checks"].items():
                            override = (
                                (check.get("stretch") or {})
                                if tier == "stretch"
                                else {}
                            )
                            expected = {
                                k: v
                                for k, v in {**check, **override}.items()
                                if k in ("min", "max") and v is not None
                            }
                            self.assertEqual(
                                limits[key],
                                expected or None,
                                f"{facet} request-{tier}{suffix} {key}: "
                                "effective bound must equal the tb.json "
                                f"{tier} tier",
                            )

    def test_corner_axes_partition_the_60_point_grid_exactly_once(self) -> None:
        for facet, _ in POSTLAYOUT_DRIVE_FACETS:
            with self.subTest(facet=facet):
                for suffix in ("", "-rc"):
                    nominal = self._request(facet, "nominal", suffix)
                    stretch = self._request(facet, "stretch", suffix)
                    for req, vlogic, vdrv in (
                        (nominal, [2.97, 3.3, 3.63], [4.5, 5.0, 5.5]),
                        (stretch, [3.3], [6.0]),
                    ):
                        self.assertEqual(
                            [p["name"] for p in req["corners"]["process"]],
                            ["tt", "ff", "ss", "fs", "sf"],
                        )
                        self.assertEqual(
                            req["corners"]["temperature_c"],
                            [-40.0, 27.0, 125.0],
                        )
                        # the harness's tied two-rail grid: same index count
                        # on both rails (swept together, never cross-producted)
                        self.assertEqual(
                            req["corners"]["supply_v"],
                            {"vsup_logic": vlogic, "vsup_drv": vdrv},
                        )
                        self.assertEqual(len(vlogic), len(vdrv))
                    n_points = (
                        len(nominal["corners"]["process"])
                        * len(nominal["corners"]["temperature_c"])
                        * len(nominal["corners"]["supply_v"]["vsup_logic"])
                    )
                    s_points = (
                        len(stretch["corners"]["process"])
                        * len(stretch["corners"]["temperature_c"])
                        * len(stretch["corners"]["supply_v"]["vsup_logic"])
                    )
                    self.assertEqual(n_points, 45)
                    self.assertEqual(s_points, 15)
                    # un-sharded policy: no DR-0016 exception -- 1 A sink
                    # minimum at every stretch corner, ss/sf 125 C included.
                    sink = {
                        m["name"]: m.get("limits")
                        for m in stretch["measurements"]
                    }["ipeak_sink_a"]
                    self.assertEqual(sink, {"min": 1.0})
                    source = {
                        m["name"]: m.get("limits")
                        for m in nominal["measurements"]
                    }["ipeak_source_a"]
                    self.assertEqual(source, {"min": 0.5})

    def test_each_request_names_its_duts_body(self) -> None:
        for facet, _ in POSTLAYOUT_DRIVE_FACETS:
            for tier in ("nominal", "stretch"):
                self.assertEqual(
                    self._request(facet, tier)["netlist"], "body.spice"
                )
                self.assertEqual(
                    self._request(facet, tier, "-rc")["netlist"],
                    "body-rc.spice",
                )

    def test_uvlo_facet_keeps_the_three_200ns_probes_flat_named(self) -> None:
        """Each with-UVLO request is the plain drive request's rows, in its
        order, then the three probes in request order.

        Each probe is the with-UVLO manifest's own 200 ns FIND command,
        graded by that manifest and carrying its limits; the plain drive's
        manifest carries no probe, so its four requests carry none."""
        facet = "gate-driver-core-drive-with-uvlo-postlayout"
        drive = "gate-driver-core-drive-postlayout"
        probes = (
            ("uvlo_lockout_at_in_high", "x3_lockout"),
            ("uvlo_vout_at_in_high_v", "OUT"),
            ("uvlo_vdrv_at_in_high_v", "VDD_DRV"),
        )
        checks = json.loads(
            (SIM / facet / "testbench" / "tb.json").read_text()
        )["checks"]
        for tier in ("nominal", "stretch"):
            for suffix in ("", "-rc"):
                req = self._request(facet, tier, suffix)
                where = f"{facet} request-{tier}{suffix}"
                rows = {m["name"]: m for m in req["measurements"]}
                forms = {
                    name: m.get("spice", "") + m.get("expr", "")
                    for name, m in rows.items()
                }
                for name, node in probes:
                    self.assertIn(
                        f"FIND v({node}) AT=200n",
                        forms[name],
                        f"{where}: {name} must stay a 200 ns FIND probe "
                        "(crossing-free, so it returns a value at a "
                        "UVLO-locked corner)",
                    )
                    self.assertIn(
                        name,
                        checks,
                        f"{where}: {name} must be graded by the "
                        "with-UVLO manifest",
                    )
                    self.assertIn(
                        "limits",
                        rows[name],
                        f"{where}: {name} must carry the manifest's bounds",
                    )
                # the flat extracted taper-node names, not the schematic's
                # dotted hierarchy
                self.assertIn("v(x2_n1)", forms["n1_max_v"])
                base = [
                    m["name"]
                    for m in self._request(drive, tier, suffix)["measurements"]
                ]
                self.assertFalse(
                    [name for name in base if name.startswith("uvlo_")],
                    f"{drive} request-{tier}{suffix}: the drive facet's "
                    "manifest carries no uvlo probes",
                )
                self.assertEqual(
                    [m["name"] for m in req["measurements"]],
                    base + [name for name, _ in probes],
                    f"{where}: the probes must follow the plain drive's rows "
                    "in request order (lockout, OUT, VDD_DRV)",
                )


class PostlayoutDriveGeneratorsReadTheirManifests(
    DriveTransientEdit, EditedManifestSandbox
):
    """A manifest edit alone moves the post-layout drive requests.

    ``PostlayoutDriveRequestsMatchTheirManifests`` compares the committed
    requests with the committed manifests -- an equality check on two
    finished artefacts. The generators read their bounds from each bench's
    own ``testbench/tb.json`` at generate time, so a bound re-typed in
    Python would let tightening it in ``tb.json`` and regenerating
    reproduce all eight files byte-for-byte with the old bound, and that
    comparison would be the only thing that could see the discrepancy.
    These tests edit a sandbox manifest, regenerate, and read the bound
    back off the regenerated request.

    The single-facet test also applies ``DriveTransientEdit``'s lengthening
    to the same sandbox manifest, and reads each with-uvlo request's
    ``analysis`` back beside its bounds, so one sandbox and two generator
    runs carry both edits' isolation checks: the all-three-manifests run
    edits them alike and cannot tell a facet's own command from a writer's.

    The class also reads the requests' voltage extrema back to the same
    manifests' ``measure`` map: a manifest that corrected a probe would
    otherwise leave the fleet tier measuring the old node under the same
    measurement name and bound. Three of one facet's operands are
    re-pointed in the sandbox, the three expressions read back off that
    facet's four requests with everything else held to the committed
    document and the sibling facet's four held to their committed bytes; a
    respelled expression is read back in the requests' spelling; and a
    missing, wrong-reduction or unsupported expression must stop either
    CLI before it writes.

    Each sandbox stages the generators its case launches, through
    ``_sandbox``'s ``scripts``: both facets' in the taper-bound and
    transient edit and in the two re-pointed-measure runs, which regenerate
    each facet once and hold the sibling's four requests to their committed
    bytes, and the edited facet's alone in the single-facet bound and
    expression cases, the 18 untranslatable-expression refusals included --
    so an unavailable sibling fails no case at setup.
    """

    DRIVE = "gate-driver-core-drive-postlayout"
    UVLO = "gate-driver-core-drive-with-uvlo-postlayout"
    GENERATORS = {
        DRIVE: f"{DRIVE}/klt/gen_requests.py",
        UVLO: f"{UVLO}/klt/gen_requests.py",
    }
    TIERS = ("nominal", "stretch")
    SUFFIXES = ("", "-rc")
    #: Issue #1020's edit, per row: the ``measure`` expression the sandbox
    #: manifest is re-pointed to, then the expression its request must carry
    #: -- the first taper node's maximum and minimum at the second taper
    #: node, and the report-only IN maximum at OUT, reductions kept. Typed
    #: out on purpose, so the expectation is read neither off the manifest
    #: under test nor off the generator.
    REPOINTED = {
        "n1_max_v": ("maximum(v(x2_n2))", "vecmax(v(x2_n2))"),
        "n1_min_v": ("minimum(v(x2_n2))", "vecmin(v(x2_n2))"),
        "vin_max_v": ("maximum(v(OUT))", "vecmax(v(OUT))"),
    }

    def _request(self, sim: pathlib.Path, slug: str, tier: str, suffix: str = ""):
        return json.loads(
            (sim / slug / "klt" / f"request-{tier}{suffix}.json").read_text()
        )

    def _rows(self, sim: pathlib.Path, slug: str, tier: str, suffix: str):
        req = self._request(sim, slug, tier, suffix)
        return {m["name"]: m for m in req["measurements"]}

    def _limits(self, sim: pathlib.Path, slug: str, tier: str, suffix: str = ""):
        rows = self._rows(sim, slug, tier, suffix)
        return {name: row.get("limits") for name, row in rows.items()}

    def _repoint(self, tb) -> None:
        """The ``measure`` edit: three operands moved, each behind the
        reduction its row's name requires."""
        for name, (expr, _) in self.REPOINTED.items():
            self.assertIn(name, tb["measure"], name)
            tb["measure"][name] = expr

    @classmethod
    def _repointed(cls, committed: dict) -> dict:
        """A committed request under the ``measure`` edit: the three rows
        carrying their re-pointed expressions, so a regenerated request that
        moved anything else -- a bound, the report-only IN maximum gaining a
        limit, a row order -- compares unequal."""
        return {
            **committed,
            "measurements": [
                {**m, "expr": cls.REPOINTED[m["name"]][1]}
                if m["name"] in cls.REPOINTED
                else m
                for m in committed["measurements"]
            ],
        }

    def test_a_tightened_taper_bound_and_a_longer_command_move_their_own_facets_four_requests(
        self,
    ) -> None:
        """One with-uvlo manifest, two edits, both benches.

        Tighten ``n3_max_v`` and lengthen the ``tran`` command in the
        with-uvlo manifest only -- a bound and a command, on disjoint parts
        of the one ``tb.json`` -- and regenerate both benches, each
        generator once. Both post-layout CLIs write through the harness's
        one builder, so each must take the bound and the command from the
        manifest of the facet being written, never from a writer's own: the
        four with-uvlo requests must carry the 800 ns stop time in
        ``analysis`` and 6.5 V on that one check, each read back on its own
        -- the adjacent taper nodes, the other side of the same check and the
        three UVLO probes keeping their own manifest bounds -- while the
        drive facet's four requests, whose manifest did not move, reproduce
        their committed bytes.
        """
        def tighten(tb):
            tb["checks"]["n3_max_v"]["max"] = 6.5

        _, sim = self._sandbox(
            (self.UVLO, tighten),
            (self.UVLO, self._lengthen),
            scripts=tuple(self.GENERATORS.values()),
        )
        self._generate_ok(sim, self.GENERATORS[self.DRIVE])
        self._generate_ok(sim, self.GENERATORS[self.UVLO])
        drive_klt = pathlib.Path(self.DRIVE) / "klt"
        for tier in self.TIERS:
            for suffix in self.SUFFIXES:
                with self.subTest(request=f"{tier}{suffix}"):
                    uvlo = self._request(sim, self.UVLO, tier, suffix)
                    self.assertEqual(uvlo["analysis"], self.MOVED)
                    limits = self._limits(sim, self.UVLO, tier, suffix)
                    self.assertEqual(limits["n3_max_v"], {"max": 6.5})
                    for adjacent in ("n2_max_v", "n4_max_v"):
                        self.assertEqual(limits[adjacent], {"max": 6.6})
                    self.assertEqual(limits["n3_min_v"], {"min": -0.05})
                    self.assertEqual(
                        limits["uvlo_lockout_at_in_high"], {"min": -0.5, "max": 6.6}
                    )
                    name = f"request-{tier}{suffix}.json"
                    self.assertEqual(
                        (sim / drive_klt / name).read_bytes(),
                        (SIM / drive_klt / name).read_bytes(),
                    )

    def test_one_regeneration_resolves_removed_overridden_and_stretch_only_bounds(
        self,
    ) -> None:
        """Three bound cases read back off one edited manifest and one run.

        The committed manifests grade every check and override only
        single-sided ones (the propagation-delay ceilings, the peak-current
        floors), so the byte comparison can tell neither a removed check
        from a graded one nor an override that replaces the whole check from
        one that merges side by side. Three edits on disjoint checks of the
        plain drive manifest -- ``trise_s``, ``tfall_s`` and ``tpdhl_s``
        removed with ``tpdlh_s`` kept as a graded control, ``ipeak_source_a``
        given a ceiling the committed manifest lacks under a stretch
        override that still names the floor only, and ``n3_max_v`` made
        stretch-only -- share one sandbox and one regeneration. Each RC
        variant's nominal and stretch rows are loaded once: a removed check
        leaves its measurement in the request without a ``limits`` field,
        ungraded at both tiers, and the stretch-only check the same at the
        nominal tier; the override's floor sits under the inherited ceiling
        at the stretch tier, the sibling floor and a check without an
        override unchanged; and the delay control keeps its committed bound
        at each tier.
        """
        removed = ("trise_s", "tfall_s", "tpdhl_s")

        def edit_checks(tb):
            checks = tb["checks"]
            checks["ipeak_source_a"]["max"] = 2.0
            for name in removed:
                del checks[name]
            checks["n3_max_v"] = {"stretch": {"max": 6.5}}

        _, sim = self._sandbox(
            (self.DRIVE, edit_checks), scripts=(self.GENERATORS[self.DRIVE],)
        )
        self._generate_ok(sim, self.GENERATORS[self.DRIVE])
        for suffix in self.SUFFIXES:
            with self.subTest(suffix=suffix):
                nominal = self._rows(sim, self.DRIVE, "nominal", suffix)
                stretch = self._rows(sim, self.DRIVE, "stretch", suffix)
                for rows in (nominal, stretch):
                    for name in removed:
                        self.assertNotIn("limits", rows[name])
                self.assertEqual(nominal["tpdlh_s"]["limits"], {"max": 50e-9})
                self.assertEqual(stretch["tpdlh_s"]["limits"], {"max": 25e-9})
                self.assertEqual(
                    nominal["ipeak_source_a"]["limits"], {"min": 0.5, "max": 2.0}
                )
                self.assertEqual(
                    stretch["ipeak_source_a"]["limits"], {"min": 1.0, "max": 2.0}
                )
                # the sibling floor is the manifest's own, untouched by the edit
                self.assertEqual(stretch["ipeak_sink_a"]["limits"], {"min": 1.0})
                # and a check without an override reads the same at both tiers
                self.assertEqual(
                    nominal["vout_max_v"]["limits"], stretch["vout_max_v"]["limits"]
                )
                self.assertNotIn("limits", nominal["n3_max_v"])
                self.assertEqual(stretch["n3_max_v"]["limits"], {"max": 6.5})

    def test_shared_rows_accept_either_side_as_the_nominal_bound(self) -> None:
        def change_sides(tb):
            checks = tb["checks"]
            checks["tpdlh_s"] = {"min": 1e-9, "stretch": {"max": 25e-9}}
            checks["ipeak_source_a"] = {"max": 2.0, "stretch": {"min": 1.0}}
            checks["ipeak_sink_a"] = {"max": 3.0}

        _, sim = self._sandbox(
            (self.UVLO, change_sides), scripts=(self.GENERATORS[self.UVLO],)
        )
        self._generate_ok(sim, self.GENERATORS[self.UVLO])
        for suffix in self.SUFFIXES:
            with self.subTest(suffix=suffix):
                nominal = self._limits(sim, self.UVLO, "nominal", suffix)
                stretch = self._limits(sim, self.UVLO, "stretch", suffix)
                self.assertEqual(nominal["tpdlh_s"], {"min": 1e-9})
                self.assertEqual(stretch["tpdlh_s"], {"min": 1e-9, "max": 25e-9})
                self.assertEqual(nominal["ipeak_source_a"], {"max": 2.0})
                self.assertEqual(stretch["ipeak_source_a"], {"max": 2.0, "min": 1.0})
                self.assertEqual(nominal["ipeak_sink_a"], {"max": 3.0})
                self.assertEqual(stretch["ipeak_sink_a"], {"max": 3.0})

    def test_generator_refuses_a_check_no_measurement_carries(self) -> None:
        """A check the request cannot grade fails generation.

        Reading bounds by measurement name only guarantees that every check
        is carried if a check *without* a row cannot slip through: a
        ``checks`` entry the generator has no measurement for must stop the
        run, not leave the request silently one bound short of its manifest.
        """
        def orphan_check(tb):
            tb["checks"]["n6_max_v"] = {"max": 6.6, "description": "no such row"}

        _, sim = self._sandbox(
            (self.DRIVE, orphan_check), scripts=(self.GENERATORS[self.DRIVE],)
        )
        proc = _run_generator(sim, self.GENERATORS[self.DRIVE])
        self.assertNotEqual(
            proc.returncode,
            0,
            "a tb.json check with no request measurement must fail generation, "
            f"but gen_requests.py exited 0:\n{proc.stdout}\n{proc.stderr}",
        )
        self.assertIn("n6_max_v", proc.stderr)

    def test_extra_measurements_carry_no_limits_of_their_own(self) -> None:
        """The shared builder refuses a caller-supplied bound.

        The with-uvlo facet's three probes are graded by its manifest through
        the shared builder. A probe handed in with ``limits`` already set puts
        that bound's second home back -- refused for a checked name (where
        the manifest would silently win and the literal go dead) and an
        unchecked one (where the literal would silently win) alike. Called on
        ``harness.klt_drive`` itself: the assembly is the harness module's,
        and the CLI does not bind it.
        """
        klt_drive = _load_harness("klt_drive")
        tb = klt_drive.manifest(SIM / self.DRIVE / "klt")
        for name in ("vout_max_v", "n6_max_v"):
            with self.subTest(name=name):
                probe = {
                    "name": name,
                    "unit": "V",
                    "expr": "vecmax(v(X))",
                    "limits": {"max": 6.6},
                }
                with self.assertRaises(SystemExit):
                    klt_drive.measurements(tb, False, [probe])

    def test_repointed_measure_operands_move_their_own_facets_four_requests(
        self,
    ) -> None:
        """The ``measure`` edit's reproduction, each facet's edit in turn.

        Re-point three of one facet's ``measure`` expressions -- the first
        taper node's maximum and minimum at the second taper node, the
        report-only IN maximum at OUT -- and regenerate both benches, each
        generator once. Each of the edited facet's four requests must carry
        the three re-pointed operands and nothing else: the request is held
        whole to its committed document under exactly those three
        expressions, so the 16 row names, units and order, every bound at
        its tier and the IN maximum's report-only status all stay put. The
        sibling facet's manifest did not move, so its four requests
        reproduce their committed bytes -- the builder reads the ``measure``
        map of the facet being written, never a writer's own.
        """
        for edited, sibling in ((self.UVLO, self.DRIVE), (self.DRIVE, self.UVLO)):
            _, sim = self._sandbox(
                (edited, self._repoint), scripts=tuple(self.GENERATORS.values())
            )
            self._generate_ok(sim, self.GENERATORS[edited])
            self._generate_ok(sim, self.GENERATORS[sibling])
            for tier in self.TIERS:
                for suffix in self.SUFFIXES:
                    name = f"request-{tier}{suffix}.json"
                    with self.subTest(request=f"{edited}/klt/{name}"):
                        rows = self._rows(sim, edited, tier, suffix)
                        for row, (_, expr) in self.REPOINTED.items():
                            self.assertEqual(
                                rows[row]["expr"],
                                expr,
                                f"{row} must follow the manifest's measure map",
                            )
                        regenerated = self._request(sim, edited, tier, suffix)
                        committed = json.loads(
                            (SIM / edited / "klt" / name).read_text()
                        )
                        self.assertEqual(regenerated, self._repointed(committed))
                        self.assertEqual(
                            (sim / sibling / "klt" / name).read_bytes(),
                            (SIM / sibling / "klt" / name).read_bytes(),
                            f"{sibling}/klt/{name}: its manifest carries no "
                            "part of the edit and must keep its committed bytes",
                        )

    def test_a_respelled_extremum_yields_the_requests_spelling(self) -> None:
        """Case and horizontal spacing leave the waveform unchanged, so each
        facet regenerates the committed bytes.
        """

        def respell(tb):
            tb["measure"]["vout_max_v"] = "\tMaximum\t( v( OUT ) ) "

        for slug, script in self.GENERATORS.items():
            with self.subTest(facet=slug):
                _, sim = self._sandbox((slug, respell), scripts=(script,))
                self._generate_ok(sim, script)
                for tier in self.TIERS:
                    for suffix in self.SUFFIXES:
                        name = f"request-{tier}{suffix}.json"
                        with self.subTest(request=name):
                            self.assertEqual(
                                (sim / slug / "klt" / name).read_bytes(),
                                (SIM / slug / "klt" / name).read_bytes(),
                            )

    def test_dotted_node_yields_one_voltage_operand(self) -> None:
        def use_dotted_node(tb):
            tb["measure"]["n1_max_v"] = "maximum(v(net.1))"
            tb["measure"]["n1_min_v"] = "minimum(v(net.1))"

        for slug, script in self.GENERATORS.items():
            with self.subTest(facet=slug):
                _, sim = self._sandbox((slug, use_dotted_node), scripts=(script,))
                self._generate_ok(sim, script)
                for tier in self.TIERS:
                    for suffix in self.SUFFIXES:
                        with self.subTest(tier=tier, suffix=suffix):
                            rows = self._rows(sim, slug, tier, suffix)
                            self.assertEqual(rows["n1_max_v"]["expr"], "vecmax(v(net.1))")
                            self.assertEqual(rows["n1_min_v"]["expr"], "vecmin(v(net.1))")

    def test_generation_refuses_an_untranslatable_extremum_expression(
        self,
    ) -> None:
        """No expression, the wrong reduction, or not one node's voltage
        under a reduction stops either CLI before it writes.

        Each of the 16 rows is found by its measurement name in the
        manifest's ``measure`` map, so the name alone no longer guarantees
        the request measures what the local sweep measures: an expression
        the builder cannot translate must fail the run, naming the row,
        rather than fall back to a typed-out operand or pass through
        unchanged -- either would leave the fleet tier checking a waveform
        the manifest no longer defines, under the same name and bound.
        """
        def missing(tb):
            del tb["measure"]["n1_max_v"]

        def maximum_as_minimum(tb):
            tb["measure"]["n1_max_v"] = "minimum(v(x2_n1))"

        def minimum_as_maximum(tb):
            tb["measure"]["vout_min_v"] = "maximum(v(OUT))"

        def two_nodes(tb):
            tb["measure"]["vout_max_v"] = "maximum(v(OUT) - v(IN_DRV))"

        def a_current(tb):
            tb["measure"]["vin_max_v"] = "maximum(i(vimeas))"

        def a_meas_label(tb):
            tb["measure"]["indrv_max_v"] = "vout_hi"

        def embedded_newline(tb):
            tb["measure"]["vout_max_v"] = "maximum(v(\nOUT))"

        def trailing_newline(tb):
            tb["measure"]["vout_max_v"] = "maximum(v(OUT))\n"

        def leading_dot(tb):
            tb["measure"]["vout_max_v"] = "maximum(v(.net))"

        for case, edit, row in (
            ("missing", missing, "n1_max_v"),
            ("maximum_as_minimum", maximum_as_minimum, "n1_max_v"),
            ("minimum_as_maximum", minimum_as_maximum, "vout_min_v"),
            ("two_nodes", two_nodes, "vout_max_v"),
            ("a_current", a_current, "vin_max_v"),
            ("a_meas_label", a_meas_label, "indrv_max_v"),
            ("embedded_newline", embedded_newline, "vout_max_v"),
            ("trailing_newline", trailing_newline, "vout_max_v"),
            ("leading_dot", leading_dot, "vout_max_v"),
        ):
            for slug in (self.DRIVE, self.UVLO):
                with self.subTest(case=case, facet=slug):
                    _, sim = self._sandbox(
                        (slug, edit), scripts=(self.GENERATORS[slug],)
                    )
                    proc = _run_generator(sim, self.GENERATORS[slug])
                    self.assertNotEqual(
                        proc.returncode,
                        0,
                        f"a {case} extremum expression must fail "
                        f"{self.GENERATORS[slug]}, but it exited 0:\n"
                        f"{proc.stdout}{proc.stderr}",
                    )
                    self.assertIn(row, proc.stderr)
                    written = _written_requests(sim, f"{slug}/klt")
                    self.assertEqual(
                        written, [], "a refused generator must write nothing"
                    )


class PostlayoutDriveGeneratorsShareTheHarnessBuilder(unittest.TestCase):
    """The two post-layout drive CLIs write through one harness builder.

    A with-UVLO CLI that reached the four-file writer by loading the plain
    drive generator ``gate-driver-core-drive-postlayout/klt/gen_requests.py``
    from its sibling testbench's ``klt/`` by file path would break with-UVLO
    regeneration whenever the plain script moved, or changed what it imports
    at import time. The measurement assembly, request builder and writer
    now live in ``harness/klt_drive.py``; each CLI imports the writer and
    passes its own directory, the with-UVLO CLI adding ``uvlo_probes``.

    The committed-byte comparison runs each CLI from a sandbox holding the
    harness, its manifest and its own script alone, which is what refuses a
    by-path load, and the manifest-edit classes read every bound, probe and
    transient command of a request back to a manifest. This class holds every
    committed request to the shared builder over its body -- the plain
    facet's four over the base rows alone, the with-UVLO facet's four with the
    three 200 ns probes appended after them, at the bounds of its own
    manifest -- by output: an identity check on the bound objects fails a
    CLI that imports the harness by name and delegates through a forwarding
    function while reproducing every request byte. The probe order and
    bounds are read off the committed requests alone in
    ``PostlayoutDriveRequestsMatchTheirManifests``'s 200 ns probe test.

    The builder comparison is the builder's output, through a JSON round
    trip, against the parsed committed request: every field, nested rows and
    list order, so a request edited after the builder returns still fails
    here. Serializing the builder's dictionary with a second two-space
    formatter would fail all eight builder subtests on a formatting edit of
    ``klt_request.write_request`` even once the isolated CLI regeneration
    reproduced the regenerated bytes; what it gives up, the file's
    indentation and key order, the isolated CLI regeneration keeps pinning in
    bytes.
    """

    DRIVE = "gate-driver-core-drive-postlayout"
    UVLO = "gate-driver-core-drive-with-uvlo-postlayout"
    TIERS = ("nominal", "stretch")
    SUFFIXES = ("", "-rc")

    @classmethod
    def setUpClass(cls) -> None:
        cls.klt_drive = _load_harness("klt_drive")

    def test_every_committed_request_is_the_shared_builder_over_its_body(
        self,
    ) -> None:
        """The eight ``request-*.json`` files are ``harness.klt_drive.request()``
        over each facet's DUT bodies at its own manifest's bounds, compared
        parsed: the plain facet's over the base rows, the with-UVLO facet's
        with the three probes over the flat extracted lockout node appended.

        A JSON round trip turns the builder's temperature tuple into an array.
        Both documents are parsed with the same number hook so JSON booleans
        stay distinct from numbers at every depth."""

        for slug in (self.DRIVE, self.UVLO):
            tb = self.klt_drive.manifest(SIM / slug / "klt")
            extras = self.klt_drive.uvlo_probes(tb) if slug == self.UVLO else ()
            for body, suffix in (("body.spice", ""), ("body-rc.spice", "-rc")):
                for tier in self.TIERS:
                    name = f"request-{tier}{suffix}.json"
                    with self.subTest(request=f"{slug}/klt/{name}"):
                        built = self.klt_drive.request(
                            body, tb, tier == "stretch", extras
                        )
                        committed = (SIM / slug / "klt" / name).read_text()
                        self.assertEqual(
                            _parse_request(json.dumps(built)), _parse_request(committed)
                        )


class PostlayoutDriveClisReadTheirManifestOnce(unittest.TestCase):
    """Each post-layout drive CLI reads its manifest once.

    ``PostlayoutDriveGeneratorsShareTheHarnessBuilder`` holds both CLIs'
    committed requests to the harness's one builder, and the manifest-edit
    classes read every bound, probe command and transient command of a
    request back to a manifest -- but none of them says how many times one
    run of a CLI reads that manifest.

    The writer takes the manifest its caller parsed; each CLI loads its own
    once and passes that one object on -- a CLI that read its
    ``testbench/tb.json`` once for its probe rows while the writer reopened
    it for the transient command and the bounds would, on a manifest saved
    between the two reads, produce four valid-looking requests that each
    mix two revisions of the testbench: the probes of the first read, the
    sweep duration of the second.

    How many requests a run builds and in what order it writes them are not
    read here: neither can reach a file, and the byte comparison in
    ``sim/test_gen_requests.py`` holds every file a CLI writes (the
    operator's ruling, #1380).

    Each CLI is loaded in a fresh sandbox with one instrument on the
    harness module, installed before the load: a manifest loader that
    returns a later revision of the manifest on a second call. One run per
    facet is read back for each check on its own: the manifest read exactly
    once, the CLI's own; and each of the four requests the committed
    bytes, the first revision throughout.
    """

    DRIVE = "gate-driver-core-drive-postlayout"
    UVLO = "gate-driver-core-drive-with-uvlo-postlayout"
    #: The four files one run writes, each held to its committed bytes.
    WRITTEN = (
        "request-nominal.json",
        "request-stretch.json",
        "request-nominal-rc.json",
        "request-stretch-rc.json",
    )
    #: The later revision moves one value from each field a request takes
    #: from its manifest: the sweep's stop time (#761), the probes' sample
    #: time (#784) and one taper bound (#686).
    COMMITTED_TRAN = "tran 0.1n 700n"
    LATER_TRAN = "tran 0.1n 800n"
    LATER_AT = "250n"
    LATER_N3_MAX_V = 6.5

    def _edit(self, tb) -> None:
        """Rewrite ``tb`` as the revision an edit saves between two reads."""
        self.assertEqual(tb["analyses"].count(self.COMMITTED_TRAN), 1)
        tb["analyses"] = [
            command.replace(self.COMMITTED_TRAN, self.LATER_TRAN).replace(
                " AT=200n", f" AT={self.LATER_AT}"
            )
            for command in tb["analyses"]
        ]
        tb["checks"]["n3_max_v"]["max"] = self.LATER_N3_MAX_V

    def _generate(self, slug: str) -> tuple[pathlib.Path, list]:
        """Run ``slug``'s CLI in-process with the manifest loader
        recording; return the ``klt/`` written to and the manifest reads.

        The sandbox holds the CLI's script and the committed
        ``testbench/tb.json`` at their real relative paths, so the CLI,
        loaded from there, writes into the sandbox's ``klt/``. One name of
        ``harness.klt_drive`` is replaced before that load, for it and for
        the run:

        * ``manifest`` -- the one loader every read of that file goes
          through -- reads the sandbox file as committed on its first call
          and returns it as the later revision (``_edit``) on every later
          one, noting the ``klt/`` each call asked for.
        """
        tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(tmpdir.cleanup)
        klt = pathlib.Path(tmpdir.name) / slug / "klt"
        tb_path = klt.parent / "testbench" / "tb.json"
        tb_path.parent.mkdir(parents=True)
        shutil.copy2(SIM / slug / "testbench" / "tb.json", tb_path)
        klt.mkdir()
        shutil.copy2(
            SIM / slug / "klt" / "gen_requests.py", klt / "gen_requests.py"
        )

        klt_drive = _load_harness("klt_drive")
        load = klt_drive.manifest
        reads = []

        def edited_between_reads(klt_dir):
            tb = load(klt_dir)
            reads.append(klt_dir)
            if len(reads) > 1:
                self._edit(tb)
            return tb

        with mock.patch.object(klt_drive, "manifest", edited_between_reads):
            cli = _load_by_path(
                klt / "gen_requests.py", "postlayout_drive_gen_for_test"
            )
            cli.main()
        return cli.HERE, reads

    def test_each_cli_reads_its_manifest_once(self) -> None:
        """One run per CLI: its manifest read once, from its own ``tb.json``
        beside the ``klt/`` it hands the writer; then its four requests,
        each byte for byte the committed one.

        The later revision lengthens the sweep, moves the probes and
        tightens a bound, as an edit saved between two reads would. A CLI
        that read its manifest a second time would hand the writer that
        revision, so its requests must be the first revision throughout:
        byte for byte the committed request, this being the committed
        manifest. Each contract is checked on its own, so a failure names
        the facet and the check that moved and leaves the other read.
        """
        for slug in (self.DRIVE, self.UVLO):
            with self.subTest(facet=slug):
                klt, reads = self._generate(slug)
                with self.subTest(facet=slug, check="manifest read once"):
                    self.assertEqual(
                        reads,
                        [klt],
                        f"{slug} must load its manifest once per run -- its "
                        "own, the tb.json beside the klt/ it hands the "
                        "writer; a second load can return a revision the "
                        "probes never saw",
                    )
                for name in self.WRITTEN:
                    with self.subTest(
                        facet=slug, check="committed bytes", request=name
                    ):
                        self.assertEqual(
                            (klt / name).read_bytes(),
                            (SIM / slug / "klt" / name).read_bytes(),
                            f"{slug}/klt/{name}: must be the first revision "
                            "throughout -- probes, sweep duration and bounds "
                            "alike -- byte for byte the committed request",
                        )


class PackageInductanceReadsEachManifestOnce(unittest.TestCase):
    """One run of the package-inductance generator reads each of its two
    source manifests once (issue #1520).

    The shared-ground bench is a point-for-point comparison with the nominal
    split-ground one. A run that reopened either manifest between its
    requests would, on an edit saved between two reads, write a pair that
    differs in more than the circuit: another sweep duration or other oxide
    bounds. The CLI runs in a sandbox with every read of a manifest after
    its first returning a later revision, so the requests read back must
    all carry the first.
    """

    SCRIPT = "gate-driver-package-inductance/klt/gen_requests.py"
    ITEM5 = "gate-driver-core-drive-with-uvlo/testbench/tb.json"
    OXIDE = "level-shifter-oxide-safety/testbench/tb.json"
    REQUESTS = (
        "request-nominal.json",
        "request-stretch.json",
        "request-shared-gnd.json",
    )

    def test_a_later_revision_reaches_no_request(self) -> None:
        tmp = _stage_generator(self, self.SCRIPT)
        item5 = json.loads((tmp / self.ITEM5).read_text())
        item5["analyses"] = [
            command.replace("700n", "999n") for command in item5["analyses"]
        ]
        oxide = json.loads((tmp / self.OXIDE).read_text())
        oxide["checks"]["vgate_thinox_max"]["max"] = 3.5
        oxide["checks"]["vccomp_dev_max"]["max"] = 5.5
        later = {
            (tmp / self.ITEM5).resolve(): json.dumps(item5),
            (tmp / self.OXIDE).resolve(): json.dumps(oxide),
        }
        read_text = pathlib.Path.read_text
        reads = []

        def edited_between_reads(path, *args, **kwargs):
            key = path.resolve()
            if key not in later:
                return read_text(path, *args, **kwargs)
            reads.append(key)
            if reads.count(key) > 1:
                return later[key]
            return read_text(path, *args, **kwargs)

        cli = _load_by_path(tmp / self.SCRIPT, "package_inductance_gen_for_test")
        with mock.patch.object(pathlib.Path, "read_text", edited_between_reads):
            cli.main()

        self.assertCountEqual(reads, later)
        written = {
            name: json.loads((cli.HERE / name).read_text()) for name in self.REQUESTS
        }
        for name, request in written.items():
            with self.subTest(request=name):
                # The committed manifests are the first revision, so the
                # committed request is what the first reads produce.
                committed = (SIM / self.SCRIPT).parent / name
                self.assertEqual(request, json.loads(committed.read_text()))
        nominal = dict(written["request-nominal.json"])
        shared = dict(written["request-shared-gnd.json"])
        self.assertNotEqual(nominal.pop("netlist"), shared.pop("netlist"))
        self.assertEqual(nominal, shared)


class SchematicDriveGeneratorsShareTheHarnessBuilder(unittest.TestCase):
    """Compare schematic drive requests and check attribution in isolation.

    At their specified corners, the item-5 shards, PEX requests and attribution
    controls must match the shared builder's parsed JSON. With or without the
    item-5 CLI in its tree, the attribution CLI must produce the same bytes
    for all nine files. These are the four controls (the committed stretch PEX
    request with each leg's DUT), their four bodies and the derived poly DUT.
    """

    #: The item-5 and attribution CLIs, relative to ``CORE_KLT``: the one
    #: copied into the attribution sandbox between its two runs, and the one
    #: run there.
    ITEM5 = "gen_requests.py"
    ATTRIBUTION = ATTRIBUTION_SCRIPT

    # The item-5 shards, typed out on purpose: the expected corners must not
    # be read off the CLI under test. Rail points are (logic V, drive V).
    LOW, NOMINAL, HIGH = (2.97, 4.5), (3.3, 5.0), (3.63, 5.5)
    STRETCH = (3.3, 6.0)
    TEMPS = [-40.0, 27.0, 125.0]
    RAILS = [LOW, NOMINAL, HIGH]
    SHARDS = {
        "request-nominal-main.json": dict(
            tier="nominal",
            processes=["tt", "ff", "fs", "sf"],
            temps=TEMPS,
            points=RAILS,
        ),
        "request-nominal-ss-warm-hot.json": dict(
            tier="nominal", processes=["ss"], temps=[27.0, 125.0], points=RAILS
        ),
        "request-nominal-ss-cold-mid-high.json": dict(
            tier="nominal", processes=["ss"], temps=[-40.0], points=[NOMINAL, HIGH]
        ),
        "request-nominal-ss-cold-low.json": dict(
            tier="nominal",
            processes=["ss"],
            temps=[-40.0],
            points=[LOW],
            overrides={"ipeak_source_a": {"min": 0.45}},  # DR-0020
        ),
        "request-stretch-main.json": dict(
            tier="stretch",
            processes=["tt", "ff", "fs"],
            temps=TEMPS,
            points=[STRETCH],
        ),
        "request-stretch-slow-cold-mid.json": dict(
            tier="stretch",
            processes=["ss", "sf"],
            temps=[-40.0, 27.0],
            points=[STRETCH],
        ),
        "request-stretch-hot-slow.json": dict(
            tier="stretch",
            processes=["ss", "sf"],
            temps=[125.0],
            points=[STRETCH],
            overrides={"ipeak_sink_a": {"min": 0.85}},  # DR-0016
        ),
    }
    #: The PEX pair's host counts: (tier, ``remote.hosts``).
    PEX_HOSTS = (("nominal", 15), ("stretch", 5))

    @classmethod
    def setUpClass(cls) -> None:
        cls.klt_drive = _load_harness("klt_drive")
        cls.tb = cls.klt_drive.manifest(CORE_KLT)

    def _schematic(self, processes, temps, points, tier, overrides=None):
        """The shared builder over rail points given as (logic V, drive V)."""
        return self.klt_drive.schematic_request(
            self.tb,
            processes,
            temps,
            self.klt_drive.paired_supply_v(points),
            tier,
            overrides=overrides,
        )

    def test_every_committed_shard_is_the_shared_builder_over_its_corners(
        self,
    ) -> None:
        """The seven ``request-*.json`` files are
        ``klt_drive.schematic_request()`` over the item-5 shard selections at
        the schematic manifest's bounds, with the DR-0020 and DR-0016
        overrides on their own shards."""
        for name, spec in self.SHARDS.items():
            with self.subTest(request=name):
                built = self._schematic(
                    spec["processes"],
                    spec["temps"],
                    spec["points"],
                    spec["tier"],
                    spec.get("overrides"),
                )
                self.assertEqual(
                    _parse_request(json.dumps(built)),
                    _parse_request((CORE_KLT / name).read_text()),
                )

    def test_both_pex_requests_are_the_shared_builder_over_the_unsharded_grid(
        self,
    ) -> None:
        """The two ``pex/request-*.json`` files are the same builder over the
        harness grid -- so the schematic manifest's transient command, bounds
        and probe rows -- with the three PEX variations: the PEX body, the
        hierarchical probe dropped by the shared filter, and ``remote.hosts``
        (``klt pex`` has no ``--hosts`` flag)."""
        for tier, hosts in self.PEX_HOSTS:
            with self.subTest(request=f"pex/request-{tier}.json"):
                if tier == "stretch":
                    supply = self.klt_drive.stretch_supply_v()
                else:
                    supply = self.klt_drive.nominal_supply_v()
                built = self.klt_drive.schematic_request(
                    self.tb,
                    self.klt_drive.PROCESSES,
                    self.klt_drive.TEMPS_C,
                    supply,
                    tier,
                )
                built["netlist"] = "body.spice"
                built["measurements"] = self.klt_drive.pex_measurements(
                    built["measurements"]
                )
                built.setdefault("remote", {})["hosts"] = hosts
                committed = (CORE_KLT / "pex" / f"request-{tier}.json").read_text()
                self.assertEqual(
                    _parse_request(json.dumps(built)), _parse_request(committed)
                )

    def test_the_attribution_entry_point_regenerates_without_the_item5_cli(
        self,
    ) -> None:
        """No ``gen_requests.py`` anywhere in the tree.

        The attribution CLI runs with its normal inputs -- the harness, the
        schematic bench's manifest, circuit body and switch deck (staged by
        ``_mirror_attribution`` itself, no mirrored generator bringing them),
        the layout modules, the schematic and the extracts -- in a sandbox
        where no generator in ``SCRIPTS`` was mirrored. The item-5 CLI is
        then copied in and the same command runs again from a fresh
        interpreter, so the two runs share one staged tree and differ in that
        one file alone. Neither run writes bytecode into the tree, which
        would leave the first run's imports beside the second run's inputs,
        and their output directories are siblings, so each body's relative
        includes resolve the same way from both. Both runs must write the
        same nine names -- four requests, four bodies and the derived poly
        schematic -- and the same bytes under each; enumerating only the
        bare run's names would let an extra output written only with the CLI
        present escape the byte comparison. The PEX entry point's own run
        from such a tree is the byte comparison's, from a sandbox holding the
        harness, the PEX script and the schematic bench's three files alone.

        The first run's nine outputs then feed every check on what the CLI
        wrote -- a third run of the CLI, from the ordinary checkout, would
        fail both tests on one generator failure. The four controls are the
        committed stretch PEX request at its one ss / 27 C / 3.3 V logic /
        6 V drive corner with only the DUT changed: a control's stimulus and
        limits are the PEX request's, its body resolves to the PDK switch
        include and the leg's own DUT -- both staged in that tree -- declares
        the logic ground and keeps the stimulus, and the derived DUT models
        the four UVLO resistors as poly arrays. A control is also compared as
        a full JSON document with the shared builder through the PEX probe
        filter at that point, covering the remaining fields.
        """
        klt = CORE_KLT.relative_to(SIM)
        tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(tmpdir.cleanup)
        root = pathlib.Path(tmpdir.name)
        _mirror_generators(root / "sim", ())
        _mirror_attribution(root)

        def staged() -> set[pathlib.Path]:
            """Return sandbox-relative paths matching registered generator names."""
            names = {pathlib.Path(script).name for script in SCRIPTS}
            return {
                path.relative_to(root)
                for path in root.rglob("*")
                if path.name in names and path.is_file()
            }

        def run_attribution(out: pathlib.Path, label: str) -> None:
            """Run the attribution CLI into ``out`` in a fresh interpreter."""
            proc = _run_attribution(root, out)
            self.assertEqual(
                proc.returncode,
                0,
                f"gen_attribution_requests.py failed {label}:\n"
                f"{proc.stdout}{proc.stderr}",
            )

        self.assertEqual(
            staged(), set(), "the staged tree must hold no generator script"
        )
        bare = root / "attribution-bare"
        with_cli = root / "attribution-with-cli"
        run_attribution(bare, "without the item-5 CLI")
        shutil.copy2(CORE_KLT / self.ITEM5, root / "sim" / klt / self.ITEM5)
        self.assertEqual(
            staged(),
            {pathlib.Path("sim") / klt / self.ITEM5},
            "the tree must now hold the item-5 CLI and no other generator",
        )
        run_attribution(with_cli, "with the item-5 CLI")

        names = sorted(path.name for path in bare.iterdir())
        self.assertEqual(
            sorted(path.name for path in with_cli.iterdir()),
            names,
            "the item-5 CLI must not change which files are written",
        )
        self.assertEqual(len(names), 9)
        for name in names:
            with self.subTest(output=name):
                self.assertEqual(
                    (bare / name).read_bytes(), (with_cli / name).read_bytes()
                )

        built = self._schematic(["ss"], [27.0], [self.STRETCH], "stretch")
        built["measurements"] = self.klt_drive.pex_measurements(
            built["measurements"]
        )
        switch = root / "sim" / klt / "design.ngspice"
        derived = bare / "gate_driver_core-poly.spice"
        duts = (
            root / "design/netlist/gate_driver_core.spice",
            root / "layout/lvs/gate_driver_core.extracted.spice",
            root / "layout/lvs/gate_driver_core.extracted-rc.spice",
            derived,
        )
        stretch = json.loads((CORE_KLT / "pex/request-stretch.json").read_text())
        ignore = ("*", ".include", ".global")
        original = (CORE_KLT / "body.spice").read_text().splitlines()
        stimulus = [line for line in original if not line.startswith(ignore)]
        for leg, dut in zip("abcd", duts):
            with self.subTest(leg=leg):
                document = (bare / f"request-{leg}.json").read_text()
                req = json.loads(document)
                self.assertEqual(
                    req["corners"],
                    {
                        "process": [
                            next(
                                p
                                for p in stretch["corners"]["process"]
                                if p["name"] == "ss"
                            )
                        ],
                        "temperature_c": [27.0],
                        "supply_v": stretch["corners"]["supply_v"],
                    },
                )
                for key in ("engine", "models", "analysis", "options", "measurements"):
                    self.assertEqual(req[key], stretch[key])
                built["netlist"] = f"body-{leg}.spice"
                self.assertEqual(
                    _parse_request(json.dumps(built)),
                    _parse_request(document),
                    f"request-{leg}.json is not the shared builder at the "
                    "stretch point",
                )
                body = (bare / req["netlist"]).read_text().splitlines()
                includes = [
                    (bare / line.split('"')[1]).resolve()
                    for line in body
                    if line.startswith(".include ")
                ]
                self.assertEqual(includes, [switch.resolve(), dut.resolve()])
                for target in includes:
                    # .resolve() accepts a path to nothing, and the CLI
                    # references the switch deck without reading it: only
                    # this says the sandbox staged it (#1105).
                    self.assertTrue(
                        target.is_file(),
                        f"body-{leg}.spice includes an unstaged file: {target}",
                    )
                self.assertIn(".global GND_LOGIC", body)
                self.assertEqual(
                    [line for line in body if not line.startswith(ignore)], stimulus
                )

        schematic = SIM.parent / "design/netlist/gate_driver_core.spice"
        original = schematic.read_text().splitlines()
        modeled = iter(derived.read_text().splitlines())
        arrays = {"Rref": (24, 80), "R1": (32, 66), "R2": (6, 80), "Rfb": (480, 80)}
        for line in original:
            fields = line.split()
            if not fields or fields[0] not in arrays:
                self.assertEqual(next(modeled), line)
                continue
            count, length = arrays[fields[0]]
            name, first, last = fields[:3]
            nodes = [first] + [f"{name}_n{i}" for i in range(1, count)] + [last]
            for index, (a, b) in enumerate(zip(nodes, nodes[1:])):
                self.assertEqual(
                    next(modeled).split(),
                    [
                        f"X{name}_{index}",
                        a,
                        b,
                        "GND_LOGIC",
                        "ppolyf_u",
                        f"r_length={length}u",
                        "r_width=0.84u",
                    ],
                )
        self.assertIsNone(next(modeled, None))


class PexBodyFollowsTheSchematicDeck(unittest.TestCase):
    """The `klt pex` circuit body is the schematic deck's, rendered.

    ``pex/gen_pex_requests.py`` renders ``pex/body.spice`` from
    ``../body.spice`` and the ``../design.ngspice`` it names -- both staged
    beside the PEX generator under its ``SCRIPT_INPUTS`` entry -- and the
    byte comparison holds the committed body to what it writes: a
    hand-kept second copy of the item-5 body's stimulus, with its two
    includes swapped, would let an edit to the schematic deck's pulse move
    item 5 and leave the item-7 comparison on the old stimulus. What stays
    here is what the committed bytes cannot show: that a scratch edit of
    either source reaches the body with the single DUT include intact and
    the two requests at their committed bytes, and that the generator
    refuses, before it writes, a source that would leave the PEX body with
    more than the one ``.include`` ``klt pex`` re-points. A source include
    lost, commented out or doubled is refused by the lookup both item-7
    generators share, and is ``Item7GeneratorsShareTheSourceIncludeLookup``'s
    to check, each deck once through this generator and once through the
    attribution CLI. Every case here stages the PEX generator alone: each
    refusal case takes a fresh ``_stage_generator`` tree, so a sibling script
    missing from the registry cannot fail it before the include validator
    runs.
    """

    #: The PEX generator and its directory, relative to ``sim/``.
    GENERATOR = "gate-driver-core-drive-with-uvlo/klt/pex/gen_pex_requests.py"
    PEX = "gate-driver-core-drive-with-uvlo/klt/pex"
    BODY = f"{PEX}/body.spice"
    #: The schematic deck's two files, relative to ``sim/``: the circuit body
    #: the PEX body is rendered from, and the PDK switch include it names.
    SOURCES = (
        "gate-driver-core-drive-with-uvlo/klt/body.spice",
        "gate-driver-core-drive-with-uvlo/klt/design.ngspice",
    )
    #: The schematic body's two includes, each of which the generator must
    #: find exactly once.
    SOURCE_INCLUDES = (
        '.include "design.ngspice"',
        '.include "../../../design/netlist/gate_driver_core.spice"',
    )
    #: The one include the PEX body carries in their place: the DUT wrapper.
    DUT_INCLUDE = '.include "dut.spice"'
    #: The issue's own scratch edits, (source relative to ``sim/``, committed
    #: card, edited card): the input pulse's period, 700 ns -> 710 ns, and
    #: one PDK switch.
    EDITS = (
        (
            SOURCES[0],
            "vpls pls 0 pulse(0 1 20n 1n 1n 300n 700n)",
            "vpls pls 0 pulse(0 1 20n 1n 1n 300n 710n)",
        ),
        (SOURCES[1], ".param fnoicor=0", ".param fnoicor=1"),
    )

    @staticmethod
    def _includes(text: str) -> list[str]:
        """Return active include cards in deck order."""
        return [
            line
            for line in text.splitlines()
            if re.match(r"^\s*\.inc(?:lude)?(?:\s|$)", line, re.IGNORECASE)
        ]

    def test_a_scratch_pulse_and_switch_edit_reach_the_pex_body(self) -> None:
        """Both source edits and the include placement through the one run.

        Each card is edited in its staged source and read back off the
        written body on its own, then the whole body is held to the committed
        one under exactly those two edits and one block more: a marker and
        the two includes commented out, set just above the deck's DUT include
        and, in the expectation, just above the body's DUT wrapper -- so the
        pulse, the switch and nothing else moves, the switch cards inlined at
        the switch include's own line stay ahead of the marker, both comments
        are passed over for the active DUT include, and the marker, both
        comments, the DUT wrapper ``klt pex`` swaps and the ``xdut`` instance
        keep that order. The body keeps its one ``.include``, and the two
        requests, which name the body and do not read it, keep their
        committed bytes.
        """
        switch, dut = self.SOURCE_INCLUDES
        marker = ".param between_includes=1"
        block = f"{marker}\n* {switch}\n* {dut}\n"

        def edit(sim: pathlib.Path) -> None:
            for rel, committed, edited in self.EDITS:
                staged = sim / rel
                text = staged.read_text()
                self.assertEqual(
                    text.count(committed), 1, f"{rel}: {committed!r} exactly once"
                )
                staged.write_text(text.replace(committed, edited))
            deck = sim / self.SOURCES[0]
            text = deck.read_text()
            self.assertEqual(text.count(dut), 1, f"{dut!r} exactly once")
            deck.write_text(text.replace(dut, f"{block}{dut}"))

        tmp = _run_in_sandbox(self, self.GENERATOR, edit)
        body = tmp / self.BODY
        lines = body.read_text().splitlines()
        for rel, committed, edited in self.EDITS:
            with self.subTest(edit=rel):
                self.assertIn(edited, lines)
                self.assertNotIn(committed, lines)
        expected = (SIM / self.BODY).read_text()
        for _, committed, edited in self.EDITS:
            self.assertEqual(expected.count(committed), 1, f"{committed!r}")
            expected = expected.replace(committed, edited)
        self.assertEqual(expected.count(self.DUT_INCLUDE), 1, f"{self.DUT_INCLUDE!r}")
        expected = expected.replace(self.DUT_INCLUDE, f"{block}{self.DUT_INCLUDE}")
        self.assertEqual(body.read_bytes(), expected.encode())
        self.assertEqual(self._includes(body.read_text()), [self.DUT_INCLUDE])
        for tier in ("nominal", "stretch"):
            rel = f"{self.PEX}/request-{tier}.json"
            with self.subTest(output=rel):
                self.assertEqual((tmp / rel).read_bytes(), (SIM / rel).read_bytes())

    def test_generation_refuses_more_than_the_one_dut_include(self) -> None:
        """A source that would leave the body a second ``.include`` stops
        generation before a write, naming the cards it would carry.

        Either source can bring one: a card added to the schematic body is
        carried through, and an ``.include`` among the switch deck's active
        cards is inlined -- both past their anchors, so only the rendered
        body shows it.
        """
        for rel in self.SOURCES:
            for directive in (".include", ".InC"):
                with self.subTest(source=rel, directive=directive):
                    scratch = f'{directive} "scratch.spice"'
                    sim = _stage_generator(self, self.GENERATOR)
                    source = sim / rel
                    source.write_text(source.read_text() + scratch + "\n")
                    self._refused(sim, scratch)

    def _refused(self, sim: pathlib.Path, named: str) -> None:
        """The PEX generator fails, its stderr naming ``named``, and writes
        neither a request nor the body."""
        proc = _run_generator(sim, self.GENERATOR)
        self.assertNotEqual(
            proc.returncode,
            0,
            f"{self.GENERATOR} accepted a body it must refuse:\n"
            f"{proc.stdout}{proc.stderr}",
        )
        self.assertIn(named, proc.stderr)
        self.assertEqual(
            _written_requests(sim, self.PEX),
            [],
            "a refused generator must write nothing",
        )
        self.assertFalse(
            (sim / self.BODY).exists(),
            "a refused generator must write no body",
        )


class Item7GeneratorsShareTheSourceIncludeLookup(EditedManifestSandbox):
    """The PEX and attribution generators find the deck's two includes alike.

    Both CLIs find the deck's two includes through the one lookup in
    ``harness/schematic_deck.py`` and put their own cards at the lines it
    returns, and the attribution generator reads the deck before it writes.
    Counting and replacing the two literal cards apart would let one edit to
    the deck split the two outcomes: a comment repeating the switch include
    would fail attribution, after it had written its derived poly DUT,
    while the PEX body rendered; the DUT include commented out would let
    attribution write four controls with no active DUT include while the PEX
    generator refused; and a switch directive spelled ``.inc`` would render
    the PEX body and fail attribution.

    The deck, its two includes and the PEX generator's paths are
    ``PexBodyFollowsTheSchematicDeck``'s, so the two classes cannot disagree
    about which cards are looked for; each edit is made to the one staged
    deck and read back off both generators' outputs. The lost,
    commented-out and doubled cards are this class's alone. What stays each
    generator's own is not here: the PEX body's final one-include check
    (``PexBodyFollowsTheSchematicDeck``), and the attribution generator's
    logic-ground declaration, per-leg DUT paths and derived DUT, which
    ``SchematicDriveGeneratorsShareTheHarnessBuilder`` reads off the outputs
    of the committed deck.

    Every sandbox stages the PEX generator alone from the registry: a
    sibling script missing from the registry cannot fail a case before the
    include lookup runs. Each refusal case runs the PEX generator before
    ``_mirror_attribution`` adds the attribution CLI and its inputs to the
    tree, and the attribution CLI then reads the same edited deck.
    """

    #: The PEX generator's paths, the deck and its two includes: the #1057
    #: class's.
    PEX_GENERATOR = PexBodyFollowsTheSchematicDeck.GENERATOR
    PEX = PexBodyFollowsTheSchematicDeck.PEX
    PEX_BODY = PexBodyFollowsTheSchematicDeck.BODY
    DECK = PexBodyFollowsTheSchematicDeck.SOURCES[0]
    SOURCE_INCLUDES = PexBodyFollowsTheSchematicDeck.SOURCE_INCLUDES
    #: The one registry script either test launches, staged alone (#1107).
    SCRIPTS = (PEX_GENERATOR,)
    #: The attribution CLI, relative to the staged ``klt/``.
    ATTRIBUTION = SchematicDriveGeneratorsShareTheHarnessBuilder.ATTRIBUTION
    #: The edits a card lookup does not see, (label, what stands in for the
    #: switch include's line, the comment the rendered bodies then carry
    #: that the committed deck's do not -- none for a respelling).
    ACCEPTED = (
        (
            "comment",
            f"{SOURCE_INCLUDES[0]}\n* {SOURCE_INCLUDES[0]}",
            f"* {SOURCE_INCLUDES[0]}\n",
        ),
        ("respelled", '.InC "design.ngspice"', None),
    )

    def test_a_comment_and_a_respelled_directive_move_only_the_comment(
        self,
    ) -> None:
        """Both edits through both generators, from the one staged tree.

        The attribution CLI runs once on the deck as committed and once per
        edit into a sibling directory at the same depth, so every body's
        relative includes resolve alike from all three; the PEX generator
        runs once per edit beside them. A comment is no card: the four
        control bodies and the PEX body each carry it once, and taking that
        line back out returns what the unedited deck rendered of each, byte
        for byte, while the four requests and the derived DUT, which never
        read the deck's text, keep the unedited run's bytes. A respelled
        directive is one card, replaced like the committed spelling: its
        runs leave all nine outputs at the unedited run's bytes, and the PEX
        body and both its requests at their committed ones.
        """
        root, sim = self._sandbox(attribution=True)
        deck = sim / self.DECK
        committed = deck.read_text()
        bare = root / "attribution-committed"
        proc = _run_attribution(root, bare)
        self.assertEqual(
            proc.returncode,
            0,
            "the attribution CLI failed on the committed deck:\n"
            f"{proc.stdout}{proc.stderr}",
        )
        names = _written_files(bare)
        self.assertEqual(len(names), 9, "four requests, four bodies, the derived DUT")
        switch = self.SOURCE_INCLUDES[0]
        self.assertEqual(committed.count(switch + "\n"), 1, switch)
        for label, replacement, carried in self.ACCEPTED:
            with self.subTest(edit=label):
                deck.write_text(committed.replace(switch + "\n", replacement + "\n"))
                out = root / f"attribution-{label}"
                proc = _run_attribution(root, out)
                self.assertEqual(
                    proc.returncode,
                    0,
                    f"the attribution CLI refused the {label} edit:\n"
                    f"{proc.stdout}{proc.stderr}",
                )
                self.assertEqual(
                    _written_files(out),
                    names,
                    "the edit must not change which files are written",
                )
                for name in names:
                    with self.subTest(output=name):
                        produced = (out / name).read_text()
                        if carried and name.startswith("body-"):
                            self.assertEqual(
                                produced.count(carried), 1, f"{name}: carried once"
                            )
                            produced = produced.replace(carried, "", 1)
                        self.assertEqual(
                            produced,
                            (bare / name).read_text(),
                            f"{name} under the {label} edit",
                        )

                proc = _run_generator(sim, self.PEX_GENERATOR)
                self.assertEqual(
                    proc.returncode,
                    0,
                    f"the PEX generator refused the {label} edit:\n"
                    f"{proc.stdout}{proc.stderr}",
                )
                body = (sim / self.PEX_BODY).read_text()
                if carried:
                    self.assertEqual(
                        body.count(carried), 1, "the PEX body: carried once"
                    )
                    body = body.replace(carried, "", 1)
                self.assertEqual(
                    body,
                    (SIM / self.PEX_BODY).read_text(),
                    f"the PEX body under the {label} edit",
                )
                for tier in ("nominal", "stretch"):
                    rel = f"{self.PEX}/request-{tier}.json"
                    self.assertEqual(
                        (sim / rel).read_bytes(), (SIM / rel).read_bytes(), rel
                    )

    def test_a_lost_or_doubled_card_stops_both_generators_before_they_write(
        self,
    ) -> None:
        """Each of the two includes removed, commented out or doubled: the
        one deck through the PEX generator, then through the attribution
        CLI.

        Both generators must refuse, each naming the card it could not find
        exactly once. The PEX generator runs first, from a tree that stages
        it alone from the registry and holds no attribution input, and
        writes neither a request nor its body. The attribution inputs are
        then added beside that same edited deck, and the attribution CLI,
        run against it, writes nothing at all: reading the deck after it had
        written its derived poly DUT would leave that behind on a refusal,
        and on a commented-out card it would write all nine files with the
        replacement made inside the comment, leaving the controls without
        that active card.
        """
        for include in self.SOURCE_INCLUDES:
            for replacement in ("", f"* {include}\n", f"{include}\n{include}\n"):
                with self.subTest(include=include, replacement=replacement):
                    root, sim = self._sandbox()
                    deck = sim / self.DECK
                    text = deck.read_text()
                    self.assertEqual(text.count(include + "\n"), 1, include)
                    deck.write_text(text.replace(include + "\n", replacement))
                    pex = _run_generator(sim, self.PEX_GENERATOR)
                    _mirror_attribution(root)
                    out = root / "attribution-out"
                    attribution = _run_attribution(root, out)
                    for generator, proc in (
                        (self.PEX_GENERATOR, pex),
                        (self.ATTRIBUTION, attribution),
                    ):
                        self.assertNotEqual(
                            proc.returncode,
                            0,
                            f"{generator} accepted a deck it must refuse:\n"
                            f"{proc.stdout}{proc.stderr}",
                        )
                        self.assertIn(include, proc.stderr)
                    self.assertEqual(
                        _written_requests(sim, self.PEX),
                        [],
                        "a refused PEX generator must write nothing",
                    )
                    self.assertFalse(
                        (sim / self.PEX_BODY).exists(),
                        "a refused PEX generator must write no body",
                    )
                    self.assertEqual(
                        _written_files(out),
                        [],
                        "a refused attribution generator must write nothing, "
                        "its derived DUT included",
                    )


class AttributionReadsTheSchematicItsDeckIncludes(EditedManifestSandbox):
    """The attribution CLI opens the schematic its deck's DUT include names.

    The CLI finds the deck's DUT include through the shared lookup, which
    holds that card to the path the harness expects, and then opens the
    schematic itself: control a includes it in place and control d's poly
    DUT is derived from its text. Until issue #2303 it opened a path of its
    own. The two agreed, so every output was right, and nothing tied them:
    the lookup could pass a deck naming one file while both controls were
    built from another.

    One case tells the two readings apart, and it needs both files on disk.
    The schematic is kept and a marked copy under another name becomes what
    the deck includes and the harness expects (``_stage_moved_dut``,
    ``_expect_moved_dut``); a generator with a path of its own then finds
    the original where it always was and writes the committed bytes without
    complaint. The harness's path is what the CLI must follow, so the
    sandbox edits that one string and reads the result off the nine
    outputs.

    The sandbox stages the attribution CLI alone, with no registry script.
    The UVLO override study's generator opens the schematic the same way;
    ``test_uvlo_override_requests.py`` stages the same case for it.
    """

    #: No registry script: ``_mirror_attribution`` stages what the CLI reads.
    SCRIPTS = ()

    def test_a_marked_copy_under_another_name_reaches_controls_a_and_d(
        self,
    ) -> None:
        """Three runs of the CLI from one tree, into sibling directories.

        On the committed tree it writes the nine outputs the other two runs
        are read against. With the copy staged and the deck alone edited it
        must refuse, naming the include it expected, and write nothing: the
        deck no longer names the file the harness holds it to. With the
        harness's path moved as well it must write the same nine names, and
        exactly two of them differ -- control a's body, whose DUT include
        now names the copy, and the derived poly DUT, which opens with the
        copy's marker above the text it had. Controls b and c include the
        extracts, and the four requests never read the schematic, so those
        seven keep their bytes.
        """
        root, _ = self._sandbox(attribution=True)
        committed = root / "attribution-committed"
        proc = _run_attribution(root, committed)
        self.assertEqual(
            proc.returncode,
            0,
            "the attribution CLI failed on the committed tree:\n"
            f"{proc.stdout}{proc.stderr}",
        )
        names = _written_files(committed)
        self.assertEqual(len(names), 9, "four requests, four bodies, the derived DUT")

        _stage_moved_dut(self, root)
        alone = root / "attribution-deck-alone"
        proc = _run_attribution(root, alone)
        self.assertNotEqual(
            proc.returncode,
            0,
            "the attribution CLI accepted a deck including a file the harness "
            f"does not expect:\n{proc.stdout}{proc.stderr}",
        )
        self.assertIn(
            f'one active .include "../../../{SCHEMATIC_DUT}", found 0', proc.stderr
        )
        self.assertEqual(
            _written_files(alone), [], "a refused attribution CLI must write nothing"
        )

        _expect_moved_dut(self, root)
        moved = root / "attribution-moved"
        proc = _run_attribution(root, moved)
        self.assertEqual(
            proc.returncode,
            0,
            "the attribution CLI failed once the deck and the harness named "
            f"the copy:\n{proc.stdout}{proc.stderr}",
        )
        self.assertEqual(
            _written_files(moved),
            names,
            "the move must not change which files are written",
        )
        expected = {name: (committed / name).read_text() for name in names}
        # Every output directory sits directly under the sandbox's root, so
        # a body there reaches the schematic one level up.
        include = f'.include "../{SCHEMATIC_DUT}"'
        self.assertEqual(expected["body-a.spice"].count(include), 1, include)
        expected["body-a.spice"] = expected["body-a.spice"].replace(
            include, f'.include "../{MOVED_DUT}"'
        )
        poly = "gate_driver_core-poly.spice"
        expected[poly] = MOVED_DUT_MARKER + expected[poly]
        for name in names:
            with self.subTest(output=name):
                self.assertEqual((moved / name).read_text(), expected[name])


class RailHistoryIncludeCards(unittest.TestCase):
    """Both CLI modes validate both source decks before writing any variants."""

    KLT = CORE_KLT.relative_to(SIM)
    DIRECTORY = KLT / "rail-history"
    SCRIPT = (DIRECTORY / "gen_rail_history_requests.py").as_posix()
    SOURCES = (
        (KLT / "body.spice", "design.ngspice"),
        (KLT / "body.spice", "../../../design/netlist/gate_driver_core.spice"),
        (KLT / "pex/body.spice", "dut.spice"),
    )
    MODES = ((), ("--extracted", f"{DIRECTORY}/custom dut.spice"))

    def _edit_include(self, sim, deck, target, replacement):
        path = sim / deck
        lines = path.read_text().split("\n")
        matches = [
            i for i, line in enumerate(lines) if include_target(line) == f'"{target}"'
        ]
        self.assertEqual(len(matches), 1, f"{deck} should include {target} once")
        lines[matches[0]] = replacement
        path.write_text("\n".join(lines))

    def test_respelled_includes_reproduce_all_outputs(self):
        for args in self.MODES:
            with self.subTest(args=args):
                original = _stage_generator(self, self.SCRIPT)
                edited = _stage_generator(self, self.SCRIPT)
                for deck, target in self.SOURCES:
                    self._edit_include(edited, deck, target, f'  .InC\t"{target}"')
                for sim in (original, edited):
                    proc = _run_generator(sim, self.SCRIPT, *args)
                    self.assertEqual(proc.returncode, 0, proc.stderr)

                out = edited / self.DIRECTORY
                reference = original / self.DIRECTORY
                files = _written_files(out)
                self.assertEqual(files, _written_files(reference))
                files.remove(pathlib.Path(self.SCRIPT).name)
                for name in files:
                    self.assertEqual(
                        (out / name).read_bytes(), (reference / name).read_bytes(), name
                    )
                bodies = [name for name in files if name.startswith("body-")]
                staged = [name for name in files if name.startswith("extracted/")]
                expected = [f"extracted/{name}" for name in bodies] if args else []
                self.assertEqual(staged, expected)
                for name in staged:
                    self.assertIn(
                        '.include "../custom dut.spice"', (out / name).read_text().splitlines()
                    )

    def test_missing_or_duplicate_includes_refuse_before_writing(self):
        for deck, target in self.SOURCES:
            card = f'.include "{target}"'
            for count, replacement in ((0, f"  * {card}"), (2, f'{card}\n  .INC "{target}"')):
                for args in self.MODES:
                    with self.subTest(deck=deck, target=target, active=count, args=args):
                        sim = _stage_generator(self, self.SCRIPT)
                        self._edit_include(sim, deck, target, replacement)
                        proc = _run_generator(sim, self.SCRIPT, *args)
                        self.assertNotEqual(proc.returncode, 0)
                        self.assertIn(f"one active {card}, found {count}", proc.stderr)
                        self.assertEqual(
                            list((sim / self.DIRECTORY).iterdir()), [sim / self.SCRIPT]
                        )


class RailHistoryLockoutProbes(unittest.TestCase):
    SCRIPT = "gate-driver-core-drive-with-uvlo/klt/rail-history/gen_rail_history_requests.py"

    def test_both_samples_use_the_lockout_node_for_the_leg(self):
        sim = _stage_generator(self, self.SCRIPT)
        out = (sim / self.SCRIPT).parent
        manifest = out.parents[1] / "testbench/tb.json"
        schematic_node = "V(X3.LOCKOUT)"
        tb = json.loads(manifest.read_text())
        tb["analyses"] = [
            command.replace("v(x3.lockout)", schematic_node) for command in tb["analyses"]
        ]
        # An unrelated FIND with the same operand must keep its manifest spelling.
        tb["measure"]["uvlo_vout_at_in_high_v"] = tb["measure"]["uvlo_lockout_at_in_high"]
        manifest.write_text(json.dumps(tb))
        proc = _run_generator(sim, self.SCRIPT)
        self.assertEqual(proc.returncode, 0, proc.stderr)

        for filename, node in (
            ("request-from-zero.json", schematic_node),
            ("request-extracted-from-zero-ss-27c-low.json", "v(xdut.x3_lockout)"),
        ):
            with self.subTest(request=filename):
                rows = json.loads((out / filename).read_text())["measurements"]
                cards = {row["name"]: row["spice"] for row in rows if "spice" in row}
                for name, expected in (
                    ("uvlo_lockout_at_in_high", node),
                    ("uvlo_lockout_before_in_v", node),
                    ("uvlo_vout_at_in_high_v", schematic_node),
                ):
                    self.assertIn(f" FIND {expected} ", cards[name])

    def _stage_delay(self, delay_ns):
        sim = _stage_generator(self, self.SCRIPT)
        timing = sim / "harness/schematic_deck.py"
        timing.write_text(
            timing.read_text().replace(f"IN_DELAY_NS = {IN_DELAY_NS}", f"IN_DELAY_NS = {delay_ns}")
        )
        klt = (sim / self.SCRIPT).parent.parent
        for deck in (klt / "body.spice", klt / "pex/body.spice"):
            deck.write_text(deck.read_text().replace(in_pulse(), in_pulse(delay_ns=delay_ns)))
        return sim

    def test_probe_precedes_shifted_pulse_by_ten_ns(self):
        # At 11 ns the probe is 1 ns inside the saved window.
        for delay_ns in (32, 11):
            with self.subTest(delay_ns=delay_ns):
                sim = self._stage_delay(delay_ns)
                proc = _run_generator(sim, self.SCRIPT, "--extracted", "dut.spice")
                self.assertEqual(proc.returncode, 0, proc.stderr)
                out = (sim / self.SCRIPT).parent
                for filename in (
                    "request-from-zero.json",
                    "request-extracted-slow-from-zero-ss-27c-low.json",
                ):
                    req = json.loads((out / filename).read_text())
                    tstart = req["analysis"]["args"].split()[-1]
                    pulse_start = int(tstart.removesuffix("n")) + delay_ns
                    body = (out / req["netlist"]).read_text()
                    self.assertIn(f"\nvpls pls 0 pulse(0 1 {pulse_start}n ", body, filename)
                    (probe,) = (
                        row["spice"] for row in req["measurements"]
                        if row["name"] == "uvlo_lockout_before_in_v"
                    )
                    self.assertEqual(probe.split()[-1], f"AT={pulse_start - 10}n", filename)

    def test_probe_not_inside_saved_window_refuses_before_writing(self):
        # 10.01 ns puts the probe inside the window but within one transient
        # step of its start, 10 ns on the start, 8 ns before it.
        for delay_ns in (10.01, 10, 8):
            sim = self._stage_delay(delay_ns)
            for args in ((), ("--extracted", "dut.spice")):
                with self.subTest(delay_ns=delay_ns, args=args):
                    proc = _run_generator(sim, self.SCRIPT, *args)
                    self.assertNotEqual(proc.returncode, 0)
                    self.assertIn("start of the saved transient window", proc.stderr)
                    script = sim / self.SCRIPT
                    self.assertEqual(list(script.parent.iterdir()), [script])


class UnshardedDriveRequestsFollowTheHarnessGrid(unittest.TestCase):
    """The fixed-grid callers do not compute the unsharded grid.

    ``test_pex_requests_carry_the_unsharded_matrix`` and
    ``test_corner_axes_partition_the_60_point_grid_exactly_once`` compare the
    committed requests with typed-out axes, and the byte comparison compares
    them with their generators -- neither can tell a generator that *reads*
    the harness grid from one that restates it. The PEX and post-layout
    generators read the grid through ``harness/klt_drive.py``, and
    ``DefaultProcessSetHasOneDefinition`` edits the sandbox harness grid on
    every axis, in the one sandbox that runs all seven generators, and reads
    the unsharded requests' three axes back off that run. What stays here is
    the other side of that import: the item-5 shards and the attribution
    controls take the schematic request builder from the same module, and
    must not compute a grid they do not use.
    """

    def test_the_fixed_grid_callers_do_not_compute_the_unsharded_grid(self) -> None:
        """The item-5 shards and attribution controls stand on their own grid.

        Importing ``harness.klt_drive`` for the schematic request builder must
        not evaluate the opt-in stretch points: with no ``extra_v`` the list is
        empty, and a grid computed at import would fail both fixed-grid
        generators before they wrote anything. Only the item-5 generator is
        staged from ``SCRIPTS``: the two CLIs need no sibling script.
        """
        tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(tmpdir.cleanup)
        root = pathlib.Path(tmpdir.name)
        item5 = (CORE_KLT / "gen_requests.py").relative_to(SIM).as_posix()
        # The attribution generator reaches the repo root (its layout module,
        # the schematic and the extracts) from its own location: mirror that.
        _mirror_generators(root / "sim", (item5,))
        tmp = _mirror_attribution(root)
        klt = tmp / CORE_KLT.relative_to(SIM)

        corners = tmp / "harness" / "corners.py"
        corners.write_text(
            corners.read_text()
            + "\nimport dataclasses\n"
            "\nDEFAULT_RAILS = tuple("
            "dataclasses.replace(rail, extra_v=()) for rail in DEFAULT_RAILS)\n"
        )

        out = root / "attribution-out"
        item5 = klt / "gen_requests.py"
        with self.subTest(generator=item5.name):
            proc = subprocess.run(
                [sys.executable, str(item5)], capture_output=True, text=True, cwd=root
            )
            self.assertEqual(
                proc.returncode,
                0,
                f"{item5} failed:\n{proc.stdout}\n{proc.stderr}",
            )
        with self.subTest(generator=ATTRIBUTION_SCRIPT):
            proc = _run_attribution(root, out)
            self.assertEqual(
                proc.returncode,
                0,
                f"{ATTRIBUTION_SCRIPT} failed:\n{proc.stdout}\n{proc.stderr}",
            )
        self.assertEqual(len(list(klt.glob("request-*.json"))), 7)
        self.assertEqual(len(list(out.glob("request-*.json"))), 4)


class DefaultProcessSetHasOneDefinition(unittest.TestCase):
    """The `klt sim` requests' default process set is the harness's own.

    Editing the sandbox *contents* of ``CORNER_SETS["mos"]`` cannot tell a
    generator that reads ``corners.DEFAULT_CORNER_SET`` from one indexing a
    ``"mos"`` literal of its own: both land on the same entry, and a
    ``klt_request.py`` carrying such a literal beside the harness's
    ``DEFAULT_CORNER_SET`` would stay on the five MOS corners after the
    harness default flipped to ``full``. This edits the *key* instead -- the
    one change that tells the two apart, with ``mos`` itself left exactly as
    committed -- and appends the temperature and rail edits, so that one
    regeneration classifies every tracked request: one that takes the
    default follows it, one that names its corners does not move, and the
    unsharded drive requests -- the PEX pair, both post-layout facets and the
    oxide-safety facet, which read the whole grid through
    ``harness/klt_drive.py`` -- carry the edited temperature and supply axes
    as well.
    """

    # ``corners.CORNER_SETS["full"]``, typed out on purpose: the expected axis
    # must not be read off the very sandbox under test.
    FULL = ["tt", "ff", "ss", "fs", "sf", "res_ff", "res_ss", "bjt_ff", "bjt_ss"]
    # One more temperature than the committed default, between two of its own.
    TEMPERATURES = [-40.0, 27.0, 85.0, 125.0]

    # The generator directories, relative to sim/, whose requests name their
    # corners and must not move: the item-5 schematic shards, whose builder
    # (``harness.klt_drive.schematic_request``) the attribution point builds
    # on with its own selection, and the guaranteed-off probe, which names
    # its one process and temperature (issue #1196). Their committed bytes
    # are the expectation. Everything else takes the default -- the PEX
    # generator nested under the same klt/ since #731, and the oxide-safety
    # generator since #755 moved it onto ``klt_drive``.
    NAMES_ITS_CORNERS = frozenset(
        {
            "gate-driver-core-drive-with-uvlo/klt",
            "gate-driver-core-uvlo-guaranteed-off/klt",
        }
    )
    # These controls and sweeps pin process and temperature independently
    # of the harness default used by the surrounding studies. A value is the
    # one temperature, or the few, the request names.
    FIXED_POINTS = {
        "uvlo-reference-study/klt/request-startup-deadinit-2v0-nokick.json": (
            ["tt"],
            27.0,
        ),
        # The 1k-flavour candidate's control (issue #1234): the committed
        # control with the deck swapped, its single point included.
        "uvlo-reference-study/klt/request-startup-pdk-r-1k-deadinit-2v0-nokick.json": (
            ["tt"],
            27.0,
        ),
        # The resized-mirror variant's control (issue #1219), the same.
        "uvlo-reference-study/klt/request-startup-pdk-r-bigmirror-deadinit-2v0-nokick.json": (
            ["tt"],
            27.0,
        ),
        "uvlo-reference-study/klt/request-bandgap-pdk-r-mirror.json": (
            ["ss"],
            -40.0,
        ),
        "gate-driver-core-drive-with-uvlo-postlayout/klt/challenge5/"
        "request-challenge5-rc-crossings.json": (["sf", "tt"], 27.0),
        "input-pulldown-study/klt/request-hi-disc-tradeoff.json": (["tt"], 27.0),
        "input-pulldown-study/klt/request-cin-sensitivity.json": (["tt"], 27.0),
        "input-transfer-characteristic/klt/request-hysteresis-typical.json": (
            ["tt"],
            27.0,
        ),
        # The guaranteed-off closure test's demonstration set (issue #1387)
        # names its one process and one temperature per request; its grid
        # requests follow the default.
        "gate-driver-core-uvlo-closure-test/klt/request-closure-demo-ff125c-dut.json": (
            ["ff"],
            125.0,
        ),
        "gate-driver-core-uvlo-closure-test/klt/request-closure-demo-ff125c-control.json": (
            ["ff"],
            125.0,
        ),
        "gate-driver-core-uvlo-closure-test/klt/request-closure-demo-tt27c-dut.json": (
            ["tt"],
            27.0,
        ),
        "gate-driver-core-uvlo-closure-test/klt/request-closure-demo-tt27c-control.json": (
            ["tt"],
            27.0,
        ),
        "gate-driver-logic-rail/klt/request-absent-fast.json": (["tt"], 27.0),
        "gate-driver-logic-rail/klt/request-absent-slow.json": (["tt"], 27.0),
        "gate-driver-logic-rail/klt/request-open.json": (["tt"], 27.0),
        # The collapse sequence's 1 s hold (issue #1213) re-runs the
        # processes and temperatures at which the undriven latch node drifted.
        "gate-driver-logic-rail/klt/request-collapse-low-hold.json": (
            ["ff", "sf", "ss"],
            [27.0, 125.0],
        ),
        # The rail-history rate controls and extracted leg (issue #1227) run
        # at slow/slow alone; their grid requests follow the default.
        "gate-driver-core-drive-with-uvlo/klt/rail-history/request-slow-from-zero.json": (
            ["ss"],
            [-40.0, 27.0],
        ),
        "gate-driver-core-drive-with-uvlo/klt/rail-history/request-slow-from-stretch.json": (
            ["ss"],
            [-40.0, 27.0],
        ),
        "gate-driver-core-drive-with-uvlo/klt/rail-history/"
        "request-extracted-from-zero-ss-27c-low.json": (["ss"], 27.0),
        "gate-driver-core-drive-with-uvlo/klt/rail-history/"
        "request-extracted-from-zero-ss-27c-mid.json": (["ss"], 27.0),
        "gate-driver-core-drive-with-uvlo/klt/rail-history/"
        "request-extracted-from-zero-ss-m40c-mid.json": (["ss"], -40.0),
        "gate-driver-core-drive-with-uvlo/klt/rail-history/"
        "request-extracted-from-zero-ss-m40c-high.json": (["ss"], -40.0),
        "gate-driver-core-drive-with-uvlo/klt/rail-history/"
        "request-extracted-from-stretch-ss-27c-low.json": (["ss"], 27.0),
        "gate-driver-core-drive-with-uvlo/klt/rail-history/"
        "request-extracted-from-stretch-ss-27c-mid.json": (["ss"], 27.0),
        "gate-driver-core-drive-with-uvlo/klt/rail-history/"
        "request-extracted-from-stretch-ss-m40c-mid.json": (["ss"], -40.0),
        "gate-driver-core-drive-with-uvlo/klt/rail-history/"
        "request-extracted-from-stretch-ss-m40c-high.json": (["ss"], -40.0),
        "gate-driver-core-drive-with-uvlo/klt/rail-history/"
        "request-extracted-slow-from-zero-ss-27c-low.json": (["ss"], 27.0),
        "gate-driver-core-drive-with-uvlo/klt/rail-history/"
        "request-extracted-slow-from-zero-ss-m40c-mid.json": (["ss"], -40.0),
    }
    # The generator directories, relative to sim/, whose every request takes
    # the harness grid through ``harness/klt_drive.py``: the PEX pair, both
    # post-layout facets' nominal and stretch tiers, and the oxide-safety
    # facet. Their requests carry the nine processes above beside the edited
    # temperatures and, per tier, the rail points below.
    GRID_DIRECTORIES = frozenset({
        "gate-driver-core-drive-with-uvlo/klt/pex",
        "gate-driver-core-drive-postlayout/klt",
        "gate-driver-core-drive-with-uvlo-postlayout/klt",
        "level-shifter-oxide-safety-postlayout/klt",
        "gate-driver-package-inductance/klt",
    })
    # The one of those whose checks are tier-independent, so each of its
    # requests carries the whole grid -- the nominal and the stretch rail
    # points together -- rather than one tier per file.
    WHOLE_GRID = frozenset({"level-shifter-oxide-safety-postlayout/klt"})
    # The rail arrays of each tier under the edited rails: +/-5 % around each
    # nominal; the two opt-in ``vdrv`` stretch points with ``vlogic`` held at
    # its nominal; and, for the oxide-safety requests, the two concatenated
    # per rail, nominal first.
    SUPPLY_V = {
        "nominal": {
            "vsup_logic": [3.135, 3.3, 3.465],
            "vsup_drv": [4.75, 5.0, 5.25],
        },
        "stretch": {"vsup_logic": [3.3, 3.3], "vsup_drv": [6.0, 6.6]},
        "whole": {
            "vsup_logic": [3.135, 3.3, 3.465, 3.3, 3.3],
            "vsup_drv": [4.75, 5.0, 5.25, 6.0, 6.6],
        },
    }

    def _regenerate_under_full(self) -> pathlib.Path:
        """Regenerate under the edited harness grid; return the sandbox.

        The sandbox mirrors ``sim/`` with the default corner set ``full``,
        the default temperatures ``TEMPERATURES``, and the rails rebuilt on a
        +/-5 % tolerance with a second opt-in ``vdrv`` stretch point. The
        rails are rebuilt rather than the tolerance alone overridden: the
        module's own ``DEFAULT_RAILS`` bound the committed tolerance where it
        was defined, so the override would not reach them otherwise.
        """
        tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(tmpdir.cleanup)
        tmp = pathlib.Path(tmpdir.name)
        _mirror_generators(tmp)

        corners = tmp / "harness" / "corners.py"
        corners.write_text(
            corners.read_text()
            + '\nDEFAULT_CORNER_SET = "full"\n'
            f"\nDEFAULT_TEMPERATURES_C = {tuple(self.TEMPERATURES)!r}\n"
            "\nDEFAULT_SUPPLY_TOLERANCE = 0.05\n"
            "\nDEFAULT_RAILS = (\n"
            '    Rail("vlogic", 3.3, DEFAULT_SUPPLY_TOLERANCE),\n'
            '    Rail("vdrv", 5.0, DEFAULT_SUPPLY_TOLERANCE, extra_v=(6.0, 6.6)),\n'
            ")\n"
        )

        for script in SCRIPTS:
            proc = _run_generator(tmp, script)
            self.assertEqual(
                proc.returncode,
                0,
                f"{script} failed to run under the edited harness grid:\n"
                f"{proc.stdout}\n{proc.stderr}",
            )
        return tmp

    @staticmethod
    def _process_names(path: pathlib.Path) -> list[str]:
        request = json.loads(path.read_text())
        return [entry["name"] for entry in request["corners"]["process"]]

    def _assert_grid_axes(self, tmp: pathlib.Path, rel: str) -> None:
        """Hold one unsharded request's temperature and supply axes to the edit.

        The tier is per file for the PEX and post-layout requests --
        ``stretch`` where the file name says so, ``nominal`` otherwise -- and
        the two concatenated, nominal first, for the oxide-safety requests,
        whose checks are tier-independent.
        """
        if pathlib.Path(rel).parent.as_posix() in self.WHOLE_GRID:
            tier = "whole"
        else:
            name = pathlib.Path(rel).name
            tier = "stretch" if "request-stretch" in name else "nominal"
        axes = json.loads((tmp / rel).read_text())["corners"]
        self.assertEqual(
            axes["temperature_c"],
            self.TEMPERATURES,
            f"{rel} takes the harness default temperatures and must follow "
            "corners.DEFAULT_TEMPERATURES_C, but did not",
        )
        self.assertEqual(
            axes["supply_v"],
            self.SUPPLY_V[tier],
            f"{rel} takes the harness rails and must follow corners.DEFAULT_RAILS "
            f"at the {tier} tier, but did not",
        )

    def test_a_default_key_edit_moves_exactly_the_requests_that_take_it(self) -> None:
        """One regeneration under the edited harness grid
        classifies every request.

        Each tracked request is read back off the one sandbox in one of three
        groups, each under its own ``subTest``: a request that takes the
        default carries the nine ``full`` processes, and a request of one of
        the four unsharded generators also the edited temperatures and the
        rail points of its tier; a schematic shard that names its corners
        keeps its committed bytes; and the requests in FIXED_POINTS keep
        their named processes and temperature or temperatures.
        """
        tracked = sorted(rel for files in _tracked_requests().values() for rel in files)
        tmp = self._regenerate_under_full()
        self.assertEqual(_written_requests(tmp), tracked)
        moved = [
            rel
            for rel in tracked
            if pathlib.Path(rel).parent.as_posix() not in self.NAMES_ITS_CORNERS
            and rel not in self.FIXED_POINTS
        ]
        self.assertTrue(moved)
        grid = set()
        for rel in moved:
            with self.subTest(request=rel):
                self.assertEqual(
                    self._process_names(tmp / rel),
                    self.FULL,
                    f"{rel} takes the harness default process set and must follow "
                    "corners.DEFAULT_CORNER_SET, but did not",
                )
                directory = pathlib.Path(rel).parent.as_posix()
                if directory in self.GRID_DIRECTORIES:
                    grid.add(directory)
                    self._assert_grid_axes(tmp, rel)
        self.assertEqual(
            grid,
            self.GRID_DIRECTORIES,
            "every unsharded generator directory must own a tracked request read "
            "back under the edited grid",
        )
        kept = [
            rel
            for rel in tracked
            if pathlib.Path(rel).parent.as_posix() in self.NAMES_ITS_CORNERS
        ]
        self.assertTrue(kept)
        for rel in kept:
            with self.subTest(request=rel):
                self.assertEqual(
                    (tmp / rel).read_bytes(),
                    (SIM / rel).read_bytes(),
                    f"{rel} names its own corners and must not follow the harness "
                    "default, but changed under it",
                )
        for rel, (processes, temperature) in self.FIXED_POINTS.items():
            with self.subTest(request=rel):
                axes = json.loads((tmp / rel).read_text())["corners"]
                self.assertEqual(
                    [entry["name"] for entry in axes["process"]], processes
                )
                self.assertEqual(
                    axes["temperature_c"],
                    [temperature] if isinstance(temperature, float) else temperature,
                )

    def test_the_mirror_diagnostic_keeps_ss_when_the_default_omits_it(self) -> None:
        """The diagnostic names its process rather than filtering the default.

        ``full`` contains ``ss``, so only a default without it can tell the
        two apart. The ordinary budget request follows the same edit.
        """

        def default_to_tt(tmp: pathlib.Path) -> None:
            corners = tmp / "harness" / "corners.py"
            corners.write_text(corners.read_text() + '\nDEFAULT_CORNER_SET = "tt"\n')

        tmp = _run_in_sandbox(
            self, "uvlo-reference-study/klt/gen_startup_requests.py", default_to_tt
        )
        klt = tmp / "uvlo-reference-study" / "klt"
        self.assertEqual(
            self._process_names(klt / "request-bandgap-pdk-r-budget.json"), ["tt"]
        )
        mirror = json.loads((klt / "request-bandgap-pdk-r-mirror.json").read_text())
        committed = json.loads(
            (SIM / "uvlo-reference-study/klt/request-bandgap-pdk-r-mirror.json")
            .read_text()
        )
        # Process sections, temperature and all seven mirror points.
        self.assertEqual(mirror["corners"], committed["corners"])
        self.assertEqual(len(mirror["corners"]["params"]["mirror_delta"]), 7)


class DriveGeneratorsShareTheHarnessResolver(EditedManifestSandbox):
    """Both drive paths resolve bounds with the harness's one function.

    ``PostlayoutDriveRequestsMatchTheirManifests`` restates the inheritance
    rule on purpose, as an oracle for the committed bytes. This pins the
    structure behind it: the schematic and the post-layout drive builders --
    both ``harness/klt_drive.py``'s -- and ``report.evaluate_checks``, which
    judges the local evidence, each take a check's bound from
    ``harness.testbench.effective_limits``, so one edit to the rule moves a
    request and its record together.

    Verified by output, not by import identity: a check that the bound
    objects *are* the resolver's own fails a consumer reaching the same
    function through the ``testbench`` module -- grading the same numbers --
    on an attribute error, and never runs a call site. The sandbox copy of
    ``harness/testbench.py``
    gets its resolver wrapped, its edit appended to a mirrored module the
    way the transient-argument and sweep-axis edits are: ``WRAPPER``
    resolves the manifests' nominal ``COMMITTED_FLOOR_A`` source-current
    floor to ``MOVED_FLOOR_A``. The three drive CLIs run in that sandbox --
    the schematic one, and each post-layout bench's -- and the
    ``ipeak_source_a`` floor is read back off the three nominal requests in
    ``REQUESTS``, the ones no decision record overrides (DR-0020 lowers
    ``request-nominal-ss-cold-low.json``'s). Then ``EVALUATOR`` runs
    ``report.evaluate_checks`` from the same sandbox in a fresh process on
    one nominal result measured at ``MEASURED_A`` -- between the two floors,
    so it clears the committed one and misses the wrapped one -- graded by
    the plain drive bench's manifest, and its failures are read back. A
    path that re-types the rule, or reads it from a module of its own,
    leaves its floor at 0.5 A or its verdict empty and fails here; how a
    path imports the resolver is no concern of this test. The resolver's own
    contract stays with ``test_harness_checks.py``'s ``EffectiveLimitsTests``.

    The sandbox stages those three generators alone -- the keys of
    ``REQUESTS``, the tuple the test launches -- rather than all seven
    registered: an unavailable UVLO startup script, which no drive CLI
    reads, would otherwise fail this test at setup before any of the three
    ran.
    """

    SCHEMATIC = "gate-driver-core-drive-with-uvlo"
    DRIVE = "gate-driver-core-drive-postlayout"
    UVLO = "gate-driver-core-drive-with-uvlo-postlayout"
    REQUESTS = {
        f"{SCHEMATIC}/klt/gen_requests.py": f"{SCHEMATIC}/klt/request-nominal-main.json",
        f"{DRIVE}/klt/gen_requests.py": f"{DRIVE}/klt/request-nominal.json",
        f"{UVLO}/klt/gen_requests.py": f"{UVLO}/klt/request-nominal.json",
    }
    COMMITTED_FLOOR_A = 0.5
    MOVED_FLOOR_A = 0.625
    MEASURED_A = 0.6
    WRAPPER = f"""
_committed = effective_limits


def effective_limits(check, stretch):
    limits = _committed(check, stretch)
    if not stretch and limits.get("min") == {COMMITTED_FLOOR_A!r}:
        limits["min"] = {MOVED_FLOOR_A!r}
    return limits
"""
    EVALUATOR = """
import json
import pathlib
import sys

sim = pathlib.Path(sys.argv[1]).resolve()
sys.path.insert(0, str(sim))
from harness import report
from harness.corners import CORNERS, PvtPoint, Rail
from harness.runner import PointResult

manifest = json.loads((sim / sys.argv[2] / "testbench" / "tb.json").read_text())
point = PvtPoint(
    corner=CORNERS["tt"], temp_c=27.0, supplies={"vlogic": 3.3, "vdrv": 5.0}
)
measured = PointResult(
    point=point,
    status="ok",
    measurements={"ipeak_source_a": float(sys.argv[3])},
)
rails = (Rail("vlogic", 3.3, 0.10), Rail("vdrv", 5.0, 0.10, extra_v=(6.0,)))
print(json.dumps(report.evaluate_checks(
    {"ipeak_source_a": manifest["checks"]["ipeak_source_a"]}, [measured], {}, rails)))
"""

    def _wrap_resolver(self, sim: pathlib.Path) -> None:
        """Give the sandbox's resolver module its temporary input."""
        testbench = sim / "harness" / "testbench.py"
        testbench.write_text(testbench.read_text() + self.WRAPPER)

    def _floor(self, sim: pathlib.Path, request: str):
        """The ``ipeak_source_a`` limits of the sandbox ``request``."""
        rows = {
            row["name"]: row
            for row in json.loads((sim / request).read_text())["measurements"]
        }
        return rows["ipeak_source_a"].get("limits")

    def _verdict(self, sim: pathlib.Path, slug: str) -> list[dict]:
        """The local evaluator's failures on the nominal point."""
        proc = subprocess.run(
            [
                sys.executable,
                "-c",
                self.EVALUATOR,
                str(sim),
                slug,
                str(self.MEASURED_A),
            ],
            capture_output=True,
            text=True,
            check=False,
            cwd=sim,
        )
        self.assertEqual(
            proc.returncode,
            0,
            "report.evaluate_checks failed to run in the sandbox:\n"
            f"{proc.stdout}{proc.stderr}",
        )
        return json.loads(proc.stdout)

    def test_the_resolved_floor_reaches_each_drive_request_and_the_local_verdict(
        self,
    ) -> None:
        _, sim = self._sandbox(scripts=self.REQUESTS)
        self._wrap_resolver(sim)
        for script in self.REQUESTS:
            self._generate_ok(sim, script)
        for request in self.REQUESTS.values():
            with self.subTest(request=request):
                self.assertEqual(
                    self._floor(sim, request), {"min": self.MOVED_FLOOR_A}
                )
        with self.subTest(consumer="report.evaluate_checks"):
            self.assertEqual(
                self._verdict(sim, self.DRIVE),
                [
                    {
                        "measurement": "ipeak_source_a",
                        "kind": "min",
                        "bound": "nominal",
                        "limit": self.MOVED_FLOOR_A,
                        "value": self.MEASURED_A,
                        "at": "tt_27c_vlogic3p30v-vdrv5p00v",
                    }
                ],
            )


class DriveRequestsFollowTheManifestUvloProbes(
    DriveTransientEdit, EditedManifestSandbox
):
    """The drive requests sample UVLO where their manifest samples.

    The classes above read every bound, sweep axis and transient command of
    a drive request back to its manifest. The UVLO probes -- the rows every
    with-uvlo request reports under the fixed names ``uvlo_lockout_at_in_high``
    and friends -- take their ``FIND`` commands through the ``meas tran``
    lines ``measure`` aliases the probes to in each with-uvlo manifest, the
    lines the harness renders into every local deck: ``uvlo_probes`` reads
    each probe's command through its manifest alias, so a manifest's sample
    time cannot move and leave the requests reporting the same names for a
    different instant of the input pulse. These tests edit a sandbox sample
    time, regenerate, and read the probes back off the requests. The four
    attribution controls take that edit and ``DriveTransientEdit``'s
    transient edit through the one CLI run; the seventeen drive requests
    take both through the one sandbox and the four generator runs as well,
    each read back for its ``analysis`` and its probes on its own, and the
    schematic manifest's source-current bounds are tightened in that
    sandbox too, each read back for its graded rows as well. The class
    stands on ``DriveTransientEdit`` for that edit and for the facets'
    names.

    The same run reads the shared transient parser's reach off each of the
    17 requests, as ``OxideSafetyRequestsFollowTheManifestMeasCards`` does
    for the oxide-safety pair. Calling the two builders in process under a
    patched ``transient_analysis``, holding them to an exact call list and
    reading the patch back off what they returned, left the writer that
    serializes a builder's result and every emitted request outside it, so
    a writer that assembled the same ``analysis`` off the manifest without
    the parser passed every test. The sandbox's ``harness/klt_drive.py``
    instead wraps the real parser to add ``PARSER_MARK`` to the
    ``analysis`` it returns, and each request's ``analysis`` must be
    ``WRAPPED``: the moved command under that field. A harmless ``let``
    grading command stands first in each edited manifest, where the
    committed ones carry the ``tran`` command first, so the output still
    shows the local grading lines staying out of the ``analysis``.
    """

    #: The test-only field the sandbox's parser wrapper adds to the
    #: ``analysis`` it returns, and the ``analysis`` every request carries
    #: in the combined run: the edited manifests supply the kind and the
    #: stop time, the wrapper its mark.
    PARSER_MARK = "_test_shared_parser"
    WRAPPED = {**DriveTransientEdit.MOVED, PARSER_MARK: True}
    #: A grading line the local harness renders into every deck and a
    #: request leaves out of ``analysis``. It is put first in each edited
    #: manifest, ahead of the ``tran`` command the committed manifests
    #: carry first, so a request that took its command from the manifest's
    #: first line shows it.
    GRADING = "let grading_stays_local = 1"
    #: Each bench's probes as its requests carry them -- (fleet measurement
    #: name, probed node) -- typed out on purpose: the expectation must not
    #: be read off the generator or the manifest under test. The schematic
    #: bench reports lockout on the hierarchical node and OUT; the extracted
    #: bench all three, its lockout node the flat one.
    SCHEMATIC_PROBES = (
        ("uvlo_lockout_at_in_high", "x3.lockout"),
        ("uvlo_vout_at_in_high_v", "OUT"),
    )
    EXTRACTED_PROBES = (
        ("uvlo_lockout_at_in_high", "x3_lockout"),
        ("uvlo_vout_at_in_high_v", "OUT"),
        ("uvlo_vdrv_at_in_high_v", "VDD_DRV"),
    )
    #: What the shared filter leaves of the schematic rows for the PEX pair
    #: and the attribution controls: the hierarchical lockout probe is
    #: dropped, OUT stays.
    FLAT_PROBES = SCHEMATIC_PROBES[1:]
    #: The sample times the edits move each manifest's probes to.
    SCHEMATIC_AT = "225n"
    EXTRACTED_AT = "250n"
    #: The ``ipeak_source_a`` limits a schematic request carries under the
    #: edit at its tier, and the one shard whose ratified floor stays
    #: beneath the new ceiling -- typed out on purpose like the probes, so
    #: the expectation is read neither off the manifest under test nor off
    #: the generator. DR-0020 keeps the 0.45 A floor of the ss / -40 C
    #: low-line shard; DR-0016's 0.85 A sink floor on the hot slow stretch
    #: shard is no part of the edit, the sink row being untouched, and stays
    #: the committed one.
    TIGHTENED_SOURCE = {
        "nominal": {"min": 0.6, "max": 2.0},
        "stretch": {"min": 1.1, "max": 2.0},
    }
    DR_0020_SHARD = "request-nominal-ss-cold-low.json"
    DR_0020_SOURCE = {"min": 0.45, "max": 2.0}

    def _resample(self, tb, at: str) -> None:
        """The edit: the three probe commands' sample time -> ``at``.

        Only the ``meas tran`` FIND lines move; the ``tran`` command, the
        timing rows and the ``measure`` aliases stay as committed. A probe
        card is found and rewritten by its tokens, the way ``meas_card``
        reads them: the ``FIND`` kind without regard to case, the ``AT=``
        argument whatever its value, and whatever whitespace separates the
        tokens. Matching the committed spelling instead would let a
        respelled manifest -- ``fInD``, a tab before ``At=`` -- leave every
        generated request byte-identical while both probe tests fail here,
        at the card count.
        """

        def is_probe(command):
            tokens = command.split()
            return (
                [token.lower() for token in tokens[:2]] == ["meas", "tran"]
                and len(tokens) > 3
                and tokens[3].lower() == "find"
            )

        def resampled(command):
            tokens = command.split()
            ats = [
                index
                for index, token in enumerate(tokens[5:], start=5)
                if token.lower().startswith("at=")
            ]
            self.assertEqual(len(ats), 1, f"{command!r}: one AT= argument")
            tokens[ats[0]] = f"AT={at}"
            return " ".join(tokens)

        probes = [command for command in tb["analyses"] if is_probe(command)]
        self.assertEqual(len(probes), 3)
        tb["analyses"] = [
            resampled(command) if is_probe(command) else command
            for command in tb["analyses"]
        ]

    def _schematic_sample(self, tb) -> None:
        """The schematic edit: the probes' sample time, 200 ns -> 225 ns."""
        self._resample(tb, self.SCHEMATIC_AT)

    def _extracted_sample(self, tb) -> None:
        """The extracted edit: the probes' sample time, 200 ns -> 250 ns."""
        self._resample(tb, self.EXTRACTED_AT)

    def _tighten(self, tb) -> None:
        """The edit: the source-current floor raised at both tiers and a
        ceiling added -- 0.5 A -> 0.6 A nominal, 1.0 A -> 1.1 A stretch,
        2.0 A at both. Only ``checks`` move: the ``analyses`` lines the
        other two edits rewrite stay as committed. The ceiling applies on
        the DR-0020 shard too, under its own floor."""
        tb["checks"]["ipeak_source_a"].update(min=0.6, max=2.0, stretch={"min": 1.1})

    def _grade(self, tb) -> None:
        """The edit: a harmless ``let`` grading command first in ``analyses``.

        No request may show it: a request carries the simulation alone, and
        the ``let`` / ``meas`` lines that grade the local sweep stay with the
        local harness. Standing ahead of the ``tran`` command, it is what a
        request assembling its ``analysis`` off the manifest's first line
        would run.
        """
        tb["analyses"].insert(0, self.GRADING)

    @classmethod
    def _wrap_parser(cls, sim: pathlib.Path) -> None:
        """Wrap ``transient_analysis`` in the sandbox's ``harness/klt_drive.py``.

        The wrapper calls the real parser and adds ``PARSER_MARK`` to the
        ``analysis`` it returns, so a request whose ``analysis`` carries the
        field took its command through that module's parser -- bound by
        ``from harness.klt_drive import transient_analysis`` or read off the
        module at the call, the wrapper being the name both resolve to once
        the module has run -- and one whose ``analysis`` was assembled off
        the manifest, or anywhere but that function, did not, its bytes
        matching or not.
        """
        klt_drive = sim / "harness" / "klt_drive.py"
        klt_drive.write_text(
            klt_drive.read_text()
            + "\n\n_transient_analysis = transient_analysis\n"
            "\n\n"
            "def transient_analysis(tb):\n"
            "    analysis = _transient_analysis(tb)\n"
            f"    return {{**analysis, {cls.PARSER_MARK!r}: True}}\n"
        )

    @classmethod
    def _probe_rows(cls, probes, at: str) -> dict:
        """The probe rows a request carries when its manifest samples at ``at``."""
        return {
            name: f".meas tran {name} FIND v({node}) AT={at}" for name, node in probes
        }

    @staticmethod
    def _probes(request: dict) -> dict:
        """A request's probe rows: ``{measurement name: spice}``."""
        return {
            m["name"]: m.get("spice")
            for m in request["measurements"]
            if m["name"].startswith("uvlo_")
        }

    @staticmethod
    def _limits(request: dict) -> dict:
        """A request's graded rows: ``{measurement name: limits}``."""
        return {
            m["name"]: m["limits"] for m in request["measurements"] if "limits" in m
        }

    @classmethod
    def _source_limits(cls, rel: str) -> dict:
        """The graded rows the request ``rel`` carries differently under
        the edit: the schematic bench's ``ipeak_source_a`` at its tier,
        DR-0020's shard keeping its ratified floor; none for the post-layout
        benches, whose manifests the sandbox leaves as committed."""
        if not rel.startswith(f"{cls.SCHEMATIC}/"):
            return {}
        name = pathlib.Path(rel).name
        if name == cls.DR_0020_SHARD:
            return {"ipeak_source_a": cls.DR_0020_SOURCE}
        tier = "stretch" if name.startswith("request-stretch") else "nominal"
        return {"ipeak_source_a": cls.TIGHTENED_SOURCE[tier]}

    @staticmethod
    def _normalized_measurements(request: dict) -> list:
        """A request's measurements with their probe commands blanked, so
        two requests that differ only in where the probes sample compare
        equal."""
        return [
            {**m, "spice": ""} if m["name"].startswith("uvlo_") else m
            for m in request["measurements"]
        ]

    @classmethod
    def _edited(cls, committed: dict, probes: dict, limits: dict) -> dict:
        """A committed request under the three edits: the ``analysis``
        moved and marked, the probe rows carrying ``probes`` and the graded
        rows named in ``limits`` carrying those, so a regenerated request
        that moved anything else compares unequal."""

        def edited(row):
            if row["name"] in probes:
                return {**row, "spice": probes[row["name"]]}
            if row["name"] in limits:
                return {**row, "limits": limits[row["name"]]}
            return row

        return {
            **committed,
            "analysis": cls.WRAPPED,
            "measurements": [edited(m) for m in committed["measurements"]],
        }

    def test_a_longer_command_later_samples_and_tighter_limits_move_every_drive_request(
        self,
    ) -> None:
        """Three edits, three manifests, all 17 requests -- each through the
        shared transient parser.

        One sandbox carries ``DriveTransientEdit``'s lengthening on all three
        manifests -- the stop time, 700 ns -> 800 ns -- this class's
        resampling on the two with-uvlo ones -- the schematic bench's probes
        to 225 ns, the extracted bench's to 250 ns -- and the schematic
        manifest's source-current bounds tightened: the floor 0.5 A -> 0.6 A
        nominal and 1.0 A -> 1.1 A stretch, a 2.0 A ceiling at both tiers.
        The four generators run once. Each of the seven shards, the two PEX
        requests and the eight post-layout requests is read back for its
        ``analysis``, its probes and its graded rows on their own, three
        output fields, and then held whole to its committed document under
        those three edits, so a corner, another bound, an option or the PEX
        pair's host count that moved besides them fails here. The nine
        schematic requests take the tightened ``ipeak_source_a`` row at their
        tier: DR-0020's shard keeps its ratified 0.45 A floor under the
        ceiling, and DR-0016's hot slow stretch shard its 0.85 A sink floor,
        the sink row being no part of the edit. The post-layout benches'
        manifests are not edited, so their graded rows stay the committed
        ones. The PEX pair keeps the flat OUT probe alone, and the plain
        drive facet's manifest carries no probe: there the analysis is the
        only change.

        The sandbox's ``harness/klt_drive.py`` wraps ``transient_analysis``
        -- the real parser, its result given a test-only field -- and a
        harmless ``let`` grading command stands first in each edited
        manifest, ahead of the ``tran`` command. Every request's
        ``analysis`` must be ``WRAPPED``, the moved command under that
        field: one assembled off the manifest without the parser leaves the
        field off, its bytes matching or not, and one that let a grading
        line in shows it here.

        The sandbox stages those four generators alone -- ``GENERATORS``
        flattened into the one tuple the launch loop runs -- not all seven
        registered, so an unavailable UVLO startup script, which none of the
        four reads, cannot fail the run at setup.
        """
        scripts = tuple(
            script for facet in self.GENERATORS.values() for script in facet
        )
        _, sim = self._sandbox(
            (self.SCHEMATIC, self._lengthen),
            (self.SCHEMATIC, self._schematic_sample),
            (self.SCHEMATIC, self._tighten),
            (self.SCHEMATIC, self._grade),
            (self.DRIVE, self._lengthen),
            (self.DRIVE, self._grade),
            (self.UVLO, self._lengthen),
            (self.UVLO, self._extracted_sample),
            (self.UVLO, self._grade),
            scripts=scripts,
        )
        self._wrap_parser(sim)
        for script in scripts:
            self._generate_ok(sim, script)

        shards = f"{self.SCHEMATIC}/klt"
        expected = {
            shards: self._probe_rows(self.SCHEMATIC_PROBES, self.SCHEMATIC_AT),
            f"{shards}/pex": self._probe_rows(self.FLAT_PROBES, self.SCHEMATIC_AT),
            f"{self.UVLO}/klt": self._probe_rows(
                self.EXTRACTED_PROBES, self.EXTRACTED_AT
            ),
            f"{self.DRIVE}/klt": {},
        }
        tracked = _tracked_requests()
        moved = 0
        for directory, probes in expected.items():
            for rel in tracked[directory]:
                moved += 1
                with self.subTest(request=rel):
                    regenerated = json.loads((sim / rel).read_text())
                    committed = json.loads((SIM / rel).read_text())
                    limits = self._source_limits(rel)
                    self.assertEqual(
                        regenerated["analysis"],
                        self.WRAPPED,
                        "the request must take its command through "
                        "harness/klt_drive's transient_analysis, which the "
                        "sandbox wraps to mark the analysis it returns",
                    )
                    self.assertEqual(self._probes(regenerated), probes)
                    self.assertEqual(
                        self._limits(regenerated), {**self._limits(committed), **limits}
                    )
                    # and nothing but the three edits moves
                    self.assertEqual(
                        regenerated, self._edited(committed, probes, limits)
                    )
        # 7 schematic shards + 2 PEX + 4 + 4 post-layout requests
        self.assertEqual(moved, 17)

    def _generate_attribution(
        self, *edits
    ) -> tuple[pathlib.Path, subprocess.CompletedProcess]:
        """The attribution CLI's output directory and its run on the edited
        schematic manifest.

        No registered generator is staged (``scripts=()``): the CLI is the
        sandbox's one launch, and ``_mirror_attribution`` stages the
        schematic bench's manifest, circuit body and switch deck before the
        edits rewrite the manifest, so an unavailable sibling generator,
        which it never runs, cannot fail the setup.
        """
        root, _ = self._sandbox(
            *((self.SCHEMATIC, edit) for edit in edits),
            attribution=True,
            scripts=(),
        )
        out = root / "attribution-out"
        return out, _run_attribution(root, out)

    def test_the_attribution_controls_follow_the_schematic_manifest(self) -> None:
        """The four controls stand on the schematic bench's request builder.

        Both manifest edits reach them through the one CLI run: the sweep
        lengthened to 800 ns and the probes resampled to 225 ns, on disjoint
        ``analyses`` lines. Through the shared filter they keep one probe --
        OUT, never the hierarchical lockout node -- and it must follow the
        schematic manifest the way the PEX pair's does. The stop time and
        the probe command are output fields of their own, so each is read
        back on its own for every leg, beside the comparisons the two edits
        share with the committed PEX control.
        """
        out, proc = self._generate_attribution(self._lengthen, self._schematic_sample)
        self.assertEqual(
            proc.returncode,
            0,
            f"gen_attribution_requests.py failed:\n{proc.stdout}{proc.stderr}",
        )
        self.assertEqual(len(list(out.glob("request-*.json"))), 4)
        # the envelope and every graded row are the committed PEX control's;
        # the corner is the controls' own ss / 27 C stretch point
        stretch = json.loads((CORE_KLT / "pex/request-stretch.json").read_text())
        expected = self._probe_rows(self.FLAT_PROBES, self.SCHEMATIC_AT)
        for leg in "abcd":
            with self.subTest(leg=leg):
                req = json.loads((out / f"request-{leg}.json").read_text())
                self.assertEqual(req["analysis"], self.MOVED)
                self.assertEqual(self._probes(req), expected)
                self.assertEqual(
                    self._normalized_measurements(req),
                    self._normalized_measurements(stretch),
                )
                for key in ("engine", "models", "options"):
                    self.assertEqual(req[key], stretch[key], key)
                self.assertEqual(
                    req["corners"],
                    {
                        "process": [
                            entry
                            for entry in stretch["corners"]["process"]
                            if entry["name"] == "ss"
                        ],
                        "temperature_c": [27.0],
                        "supply_v": stretch["corners"]["supply_v"],
                    },
                )

    def test_generation_refuses_a_probe_without_exactly_one_find_command(
        self,
    ) -> None:
        """No, two, or not a FIND ``meas tran`` command behind an alias stops
        generation before writing requests.

        The PEX and attribution generators validate the lockout probe even
        though they filter it out of their requests. The lockout card is
        found, removed and replaced by its tokens the way ``meas_card``
        reads them: the first three whitespace-separated tokens without
        regard to case, label included. Matching the committed spelling
        instead would let a respelled manifest -- ``MeAs tRaN`` -- keep its
        card through the missing edit, which the generator then accepted,
        and hide it from the duplicated, crossing and mixed-kind edits,
        which failed at their own card count.

        The attribution CLI runs on the mixed-kind edit too, from the tree
        the schematic CLIs have just refused in (``_attribution_refuses``).
        It must refuse, and its output directory must hold no file at all,
        the derived DUT included -- read off ``_written_files``, the listing
        ``Item7GeneratorsShareTheSourceIncludeLookup``'s deck refusals read
        too. Each sandbox stages the facet's generators alone, the tuple the
        case launches.
        """
        lockout = ["meas", "tran", "lockout_at_in_high"]

        def is_lockout(command):
            return [token.lower() for token in command.split()[:3]] == lockout

        def commands(tb):
            return [command for command in tb["analyses"] if is_lockout(command)]

        def missing(tb):
            tb["analyses"] = [
                command for command in tb["analyses"] if not is_lockout(command)
            ]

        def duplicated(tb):
            self.assertEqual(len(commands(tb)), 1)
            tb["analyses"].append(commands(tb)[0])

        def crossing(tb):
            # a TRIG/TARG delay under the probe's label, not a FIND sample
            self.assertEqual(len(commands(tb)), 1)
            delay = (
                "meas tran lockout_at_in_high TRIG v(IN) VAL=1.65 RISE=1 "
                "TARG v(OUT) VAL=2.5 RISE=1"
            )
            tb["analyses"] = [
                delay if is_lockout(command) else command
                for command in tb["analyses"]
            ]

        def mixed_kind(tb):
            # A mixed-case TRIG/TARG delay sharing the FIND sample's label.
            self.assertEqual(len(commands(tb)), 1)
            tb["analyses"].append(
                "MeAs TrAn Lockout_At_In_High TrIg v(IN) VAL=1.65 RISE=1 "
                "TaRg v(OUT) VAL=2.5 RISE=1"
            )

        def unaliased(tb):
            del tb["measure"]["uvlo_lockout_at_in_high"]

        for case, edit in (
            ("missing", missing),
            ("duplicated", duplicated),
            ("crossing", crossing),
            ("mixed_kind", mixed_kind),
            ("unaliased", unaliased),
        ):
            for slug in (self.SCHEMATIC, self.UVLO):
                with self.subTest(case=case, facet=slug):
                    root, sim = self._sandbox(
                        (slug, edit), scripts=self.GENERATORS[slug]
                    )
                    for script in self.GENERATORS[slug]:
                        proc = _run_generator(sim, script)
                        self.assertNotEqual(
                            proc.returncode,
                            0,
                            f"a {case} lockout probe command must fail {script}, "
                            f"but it exited 0:\n{proc.stdout}{proc.stderr}",
                        )
                        self.assertIn("uvlo_lockout_at_in_high", proc.stderr)
                    written = _written_requests(sim, f"{slug}/klt")
                    self.assertEqual(
                        written, [], "a refused generator must write nothing"
                    )
                    if case == "mixed_kind" and slug == self.SCHEMATIC:
                        with self.subTest(generator="gen_attribution_requests.py"):
                            self._attribution_refuses(
                                root,
                                "uvlo_lockout_at_in_high",
                                "a mixed-kind lockout probe command",
                            )

if __name__ == "__main__":
    unittest.main()
