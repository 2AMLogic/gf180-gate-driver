#!/usr/bin/env python3
"""Format checker for the append-only evidence records under ``sim/``.

Ported from `2AMLogic/gf180-bandgap` (sim/harness/evidence_lint.py). The
corner-id grammar's supply field is adapted for this repo's two-rail sweep:
one or more ``<rail><volts>v`` tokens joined by ``-`` (see
``sim/harness/corners.py``'s ``PvtPoint.corner_id`` and ``sim/README.md``),
in place of the source harness's single, optionally-named ``<volts>v`` /
``<node><volts>v`` token.

``sim/README.md`` is the authoritative convention for evidence records; this
module is its enforcement. It is deliberately independent of the code that
*writes* records (``sim/harness/report.py``) -- a checker that shared the
producer's rendering helpers could not notice the producer drifting away from
the ratified format.

    python3 sim/check_records.py                     # check the whole repo
    python3 sim/check_records.py --require-append-only

Run as step 4 of ``.github/scripts/lint.sh`` (so both ``npm run lint`` and the
CI ``lint`` job execute it). Stdlib only, no venv, matching the harness rule.

What is checked, per ``sim/<slug>/records/<record-id>.md``:

- the nine required fields from ``sim/README.md`` are present and non-empty;
- the filename is a well-formed ``<YYYYMMDD>-<HHMMSS>-<short-sha>`` and the
  **Record ID** field repeats it exactly;
- ``netlist-snapshots/<record-id>.spice`` and ``corners/<record-id>/`` exist,
  the latter holding at least one log;
- every ``corners/<record-id>/<corner-id>.log`` name parses under the
  corner-id grammar documented in ``sim/README.md`` (see ``parse_corner_id``);
- a **Supersedes** value that is not a "(none)" form names a record that
  exists in the same experiment directory;
- a record that cites one or more committed `klt sim` reports
  (`sim/<slug>/klt/envelopes/*.json`, the issue #559 batch route) is
  **envelope-backed**: each cited envelope must exist, parse, carry corners,
  and its `environment.netlist_closure` must contain the (DUT path, sha256)
  pair the record's **Netlist provenance** states -- and a record with at
  least one fully-validating envelope is exempt from the snapshot and
  per-corner-log requirements below (the envelope is its evidence; see
  `sim/README.md` "Envelope-backed records");
- a record that is the *current head* of its supersession chain (nothing
  else in the experiment names it in a **Supersedes** field) carries at
  least as many ``corners/<record-id>/*.log`` files as the predecessor its
  own **Supersedes** field names -- a head record with fewer raw logs than
  the evidence it supersedes is not hand-checkable on its own terms, even
  though the directory itself is non-empty. A record that has since been
  superseded by a later head is not re-checked against this rule: once a
  fresh head exists, that is where a reader is directed for current,
  self-supporting evidence, and evidence is append-only (a defect in an
  already-committed, already-superseded record is fixed by minting a new
  head, not by editing the old one);
- nothing under ``records/``, ``netlist-snapshots/`` or ``corners/``, and no
  ``manifests/artifacts/*.manifest.json``, has been modified or deleted
  relative to the merge base -- evidence is append-only. The manifests are in
  scope because for a stored run the manifest *is* the record's netlist
  snapshot and per-corner logs (the bytes are not in git), so an edited
  manifest repoints committed evidence at different bytes.

What is deliberately *not* checked: the prose inside a field (a record is a
human/agent-written argument, not a form), and files under ``corners/<id>/``
that are not ``*.log`` (the layout in ``sim/README.md`` names the logs; it
does not forbid a future sidecar artefact, and a checker that guessed here
would block legitimate evidence).
"""

from __future__ import annotations

import argparse
import datetime as _dt
import functools
import json
import os
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

# Evidence directories from sim/README.md, also used by the record writer.
RECORDS_DIR = "records"
SNAPSHOT_DIR = "netlist-snapshots"
CORNERS_DIR = "corners"

RECORD_SUFFIX = ".md"
SNAPSHOT_SUFFIX = ".spice"
MANIFEST_DIR = "manifests/artifacts"
MANIFEST_SUFFIX = ".manifest.json"
LOG_SUFFIX = ".log"

#: The nine fields of the summary record format, in ``sim/README.md`` order.
REQUIRED_FIELDS: tuple[str, ...] = (
    "Record ID",
    "Claim",
    "Netlist provenance",
    "Corner matrix run",
    "Statistical convention",
    "Result",
    "Links",
    "Timestamp / author",
    "Supersedes",
)

#: ``<YYYYMMDD>-<HHMMSS>-<short-git-sha>``.
_RECORD_ID_PATTERN = r"(?P<date>\d{8})-(?P<time>\d{6})-(?P<sha>[0-9a-f]{7,40})"
RECORD_ID_RE = re.compile(rf"^{_RECORD_ID_PATTERN}$")
#: The same shape, found inside free text (used to read a Supersedes value).
#: It has capture groups, so take whole matches (``group(0)``), not ``findall``.
RECORD_ID_IN_TEXT_RE = re.compile(_RECORD_ID_PATTERN)

#: A top-level record field: ``- **Name**: value``. Nested bullets (two-space
#: indented) are continuation of the field above, not new fields.
FIELD_RE = re.compile(r"^- \*\*(?P<name>[^*]+?)\*\*:(?P<value>.*)$")

#: Values that mean "this record supersedes nothing".
_NO_SUPERSESSION_RE = re.compile(r"^\(?\s*(none|n/?a)\b", re.IGNORECASE)

#: A committed `klt sim` report cited by an envelope-backed record (issue
#: #559's batch route): ``sim/<slug>/klt/envelopes/<file>.json``. A record
#: whose text cites at least one of these (normally in **Links**) is checked
#: against the envelope instead of against a netlist snapshot and per-corner
#: logs -- the envelope is its machine-checkable evidence, the citation
#: contract `sim/README.md` "Envelope-backed records" defines.
ENVELOPE_RE = re.compile(
    r"sim/(?P<slug>[a-z0-9-]+)/klt/envelopes/(?P<name>[A-Za-z0-9._-]+\.json)"
)

# --- corner-id grammar (sim/README.md) --------------------------------------
#
# `<process>_<temp>c_<supply>`, split on the *last two* underscores so the
# process field may itself carry a device-family prefix (`bjt_ff`,
# `res_typical`). The process vocabulary is deliberately open: gf180mcu names
# a model section per device family, so a device-level testbench selects
# `typical` / `bjt_ff` / `res_ss` rather than one of the harness's five MOS
# corner names.
_PROCESS_TOKEN_RE = re.compile(r"^[a-z][a-z0-9]*$")
#: Signed junction temperature in degrees C: `-40c`, `27c`, `125c`.
_TEMP_RE = re.compile(r"^-?\d+(?:\.\d+)?c$")
#: One named-rail token: `vlogic3p30v`, `vdrv5p00v` (`p` stands in for the
#: decimal point so a multi-rail supply field, several of these joined by
#: `-`, stays a single underscore-free token -- see corners.py's
#: `PvtPoint.corner_id`). This repo always names the rail (unlike
#: gf180-bandgap's single implicit `vdd`, which allowed a bare `2.97v`).
_RAIL_TOKEN_RE = r"[a-z]+\d+(?:[.p]\d+)?v"
#: One or more rail tokens joined by `-`: `vlogic3p30v-vdrv5p00v`.
_SUPPLY_RE = re.compile(rf"^{_RAIL_TOKEN_RE}(?:-{_RAIL_TOKEN_RE})*$")
#: A testbench with no supply rail to sweep (device testbenches drive the DUT
#: from an ideal source). The record's Corner matrix run field must say why.
NO_SUPPLY = "nosupply"

#: The directory prefix is enough to identify run outputs for Git provenance.
EVIDENCE_PATH_PREFIX_RE = re.compile(
    r"^sim/(?P<slug>[^/]+)/(?P<kind>%s)/"
    % "|".join(re.escape(d) for d in (RECORDS_DIR, SNAPSHOT_DIR, CORNERS_DIR))
)
#: Lint also needs the path within the evidence directory.
EVIDENCE_PATH_RE = re.compile(EVIDENCE_PATH_PREFIX_RE.pattern + r"(?P<rest>.+)$")

#: ``manifests/artifacts/<name>.manifest.json`` -- one stored-evidence
#: manifest. Anchored on the suffix, and on a single path segment, so the
#: directory's own ``README.md`` stays editable prose rather than append-only
#: evidence.
MANIFEST_PATH_RE = re.compile(
    r"^%s/[^/]+%s$" % (re.escape(MANIFEST_DIR), re.escape(MANIFEST_SUFFIX))
)


def manifest_relpath(bench: str, rid: str) -> str:
    """Repository-relative POSIX path of one run's stored-evidence manifest.

    Pure formatting, shared with the writer (``evidence_store.manifest_path``,
    which validates the identifiers first). Nothing is validated here: lint
    formats the names it finds on disk and diagnoses bad ones itself.
    """
    return f"{MANIFEST_DIR}/{bench}-{rid}{MANIFEST_SUFFIX}"


@dataclass(frozen=True)
class Problem:
    """One failure, reported as ``<path>: <message>``."""

    path: str
    message: str

    def __str__(self) -> str:
        return f"{self.path}: {self.message}" if self.path else self.message


@dataclass
class RecordField:
    """One ``- **Name**: value`` field plus its indented continuation lines."""

    line: int
    parts: list[str] = field(default_factory=list)  # trimmed, nonempty

    @property
    def value(self) -> str:
        return "\n".join(self.parts)


@dataclass
class Experiment:
    """The evidence tree of one ``sim/<slug>/`` experiment directory."""

    slug: str
    records: dict = field(default_factory=dict)      # record-id -> repo path
    snapshots: dict = field(default_factory=dict)    # record-id -> repo path
    corner_files: dict = field(default_factory=dict)  # record-id -> [basename]
    strays: list = field(default_factory=list)       # [Problem]


@dataclass
class LoadedRecord:
    """One ``records/<record-id>.md`` as read and parsed once per lint run.

    ``error`` is set when the file could not be read; ``citations``, ``fields``
    and ``duplicates`` are then empty, the record contributes no supersession
    link, and ``check_record`` reports it in record order.

    ``predecessor`` and ``supersedes_problems`` are what one scan of the
    **Supersedes** field found (see ``_check_supersedes``).

    ``citations`` is the sorted, unique ``(slug, filename)`` envelope pairs
    found anywhere in the record; the text itself is not retained.
    """

    citations: list = field(default_factory=list)    # [(slug, filename)]
    fields: dict = field(default_factory=dict)       # name -> RecordField
    duplicates: list[str] = field(default_factory=list)
    error: str | None = None
    predecessor: str | None = None
    supersedes_problems: list = field(default_factory=list)  # [Problem]


# --- parsing ----------------------------------------------------------------


def parse_fields(text: str) -> tuple[dict, list[str]]:
    """Split a record body into its top-level fields.

    Returns ``(fields, duplicate_names)``. A field's value is its inline text
    plus every indented line up to the next top-level line, so multi-line
    fields (Corner matrix run, Result, Links) are read whole.
    """
    fields: dict = {}
    duplicates: list[str] = []
    current: RecordField | None = None
    for number, line in enumerate(text.splitlines(), start=1):
        match = FIELD_RE.match(line)
        if match:
            name = match.group("name").strip()
            if name in fields:
                duplicates.append(name)
                current = None  # its continuation lines are discarded
            else:
                inline = match.group("value").strip()
                current = RecordField(line=number, parts=[inline] if inline else [])
                fields[name] = current
            continue
        text_part = line.strip()
        if current is None or not text_part:
            continue
        if line[:1].isspace():
            current.parts.append(text_part)
        else:
            current = None  # a heading, rule, or paragraph ends the field block
    return fields, duplicates


def validate_record_id(record_id: str) -> str | None:
    """``None`` if ``record_id`` is well formed, else why it is not."""
    match = RECORD_ID_RE.match(record_id)
    if not match:
        return (
            f"{record_id!r} is not a <YYYYMMDD>-<HHMMSS>-<short-git-sha> record id"
        )
    try:
        _dt.datetime.strptime(match.group("date") + match.group("time"), "%Y%m%d%H%M%S")
    except ValueError:
        return f"{record_id!r} carries an impossible date/time"
    return None


def parse_corner_id(corner_id: str) -> str | None:
    """``None`` if ``corner_id`` parses, else why it does not.

    The grammar is the one documented in ``sim/README.md``::

        <corner-id> ::= <process> "_" <temp> "c" "_" <supply>
        <process>   ::= token ("_" token)*        # tt, ss, bjt_ff, res_typical
        <temp>      ::= "-"? digits ("." digits)? # -40c, 27c, 125c
        <supply>    ::= "nosupply" | <rail> ("-" <rail>)*
        <rail>      ::= name volts "v"            # vlogic3p30v, vdrv5p00v

    Splitting on the *last two* underscores is what lets the process field
    carry a device-family prefix; neither temp nor supply may contain one.
    """
    parts = corner_id.split("_")
    if len(parts) < 3:
        return (
            f"{corner_id!r} does not parse as <process>_<temp>c_<supply> "
            "(see the corner-id grammar in sim/README.md)"
        )
    process, temp, supply = parts[:-2], parts[-2], parts[-1]
    if not all(_PROCESS_TOKEN_RE.match(token) for token in process):
        return (
            f"{corner_id!r}: process field {'_'.join(process)!r} is not one or more "
            "lowercase alphanumeric tokens (tt, ss, bjt_ff, res_typical, ...)"
        )
    if not _TEMP_RE.match(temp):
        return (
            f"{corner_id!r}: temperature field {temp!r} is not a signed number "
            "followed by 'c' (-40c, 27c, 125c)"
        )
    if supply != NO_SUPPLY and not _SUPPLY_RE.match(supply):
        return (
            f"{corner_id!r}: supply field {supply!r} is neither one or more "
            "<rail><volts>v tokens joined by '-' (vlogic3p30v, "
            f"vlogic3p30v-vdrv5p00v) nor the literal {NO_SUPPLY!r}"
        )
    return None


# --- collection -------------------------------------------------------------


def collect_experiments(paths) -> dict:
    """Group repo-relative paths into per-experiment evidence trees."""
    experiments: dict = {}
    for path in sorted(paths):
        match = EVIDENCE_PATH_RE.match(path)
        if not match:
            continue
        slug = match.group("slug")
        experiment = experiments.get(slug)
        if experiment is None:
            experiment = Experiment(slug)
            experiments[slug] = experiment
        kind, rest = match.group("kind"), match.group("rest")
        if kind == CORNERS_DIR:
            parts = rest.split("/")
            if len(parts) != 2:
                experiment.strays.append(
                    Problem(
                        path,
                        f"{CORNERS_DIR}/ holds one <record-id>/ directory of logs per run",
                    )
                )
            else:
                experiment.corner_files.setdefault(parts[0], []).append(parts[1])
            continue
        if kind == RECORDS_DIR:
            suffix, index = RECORD_SUFFIX, experiment.records
        else:
            suffix, index = SNAPSHOT_SUFFIX, experiment.snapshots
        if "/" in rest:
            experiment.strays.append(
                Problem(path, f"{kind}/ holds one flat <record-id>{suffix} per run")
            )
        elif rest.endswith(suffix):
            index[rest[: -len(suffix)]] = path
    return experiments


def list_evidence_paths(root: Path) -> tuple[list, str]:
    """Repo-relative evidence paths, plus a one-word description of the source.

    Tracked files only (``git ls-files``, same exclusions as ``collect()`` in
    ``.github/scripts/lint.sh``) so generated or ignored artefacts are never
    linted. Falls back to a filesystem walk outside a git checkout.
    """
    completed = _git(
        root,
        "ls-files",
        "-z",
        "--",
        "sim",
        ":!:.loom/**",
        ":!:.claude/**",
    )
    if completed is not None and completed.returncode == 0:
        paths = [p for p in completed.stdout.split("\0") if p]
        return paths, "tracked files"
    sim_dir = root / "sim"
    paths = [
        str(p.relative_to(root)).replace(os.sep, "/")
        for p in sorted(sim_dir.rglob("*"))
        if p.is_file()
    ]
    return paths, "filesystem walk (not a git checkout)"


# --- record checks ----------------------------------------------------------


def load_records(root: Path, experiment: Experiment) -> dict:
    """Read and parse every record of ``experiment`` exactly once.

    Both the supersession prepass (``_superseded_record_ids``) and the
    per-record validation (``check_record``) work from this one collection,
    so chain membership and diagnostics always reflect the same version of a
    record: reading each file twice per run let the two disagree whenever a
    record changed in between (issue #870). A record that could not be read
    is still an entry -- with ``error`` set -- so it is reported in record
    order rather than silently dropped.
    """
    loaded: dict = {}  # record-id -> LoadedRecord
    for record_id, path in experiment.records.items():
        try:
            text = (root / path).read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            loaded[record_id] = LoadedRecord(error=str(exc))
            continue
        fields, duplicates = parse_fields(text)
        record = LoadedRecord(
            citations=sorted(set(ENVELOPE_RE.findall(text))),
            fields=fields,
            duplicates=duplicates,
        )
        supersedes = fields.get("Supersedes")
        if supersedes is not None and supersedes.parts:
            record.predecessor, record.supersedes_problems = _check_supersedes(
                path, experiment, record_id, supersedes.value
            )
        loaded[record_id] = record
    return loaded


def _superseded_record_ids(loaded: dict) -> set[str]:
    """Record ids that are some *other* record's **Supersedes** predecessor.

    A record in this set is no longer the head of its supersession chain --
    a later record has already taken over as the current, citable evidence
    for the claim, so the log-count-vs-predecessor check in ``check_record``
    does not re-litigate it (see that check's docstring note on why). An
    unreadable record names nothing: a successor whose text cannot be read
    cannot exempt its predecessor from the head rule.
    """
    return {record.predecessor for record in loaded.values() if record.predecessor}


def _read_envelope(root: Path, slug: str, name: str) -> tuple[str | None, tuple]:
    """Read one cited envelope; return (diagnostic, closure_pairs).

    ``diagnostic`` says why the file itself cannot back any record (missing,
    unreadable, or without corner-identified units) and is ``None`` otherwise,
    when ``closure_pairs`` holds the usable ``(path, sha256)`` entries of its
    ``environment.netlist_closure``. Only these are returned so that a caller
    memoizing this function does not retain the measurement arrays.
    """
    epath = root / "sim" / slug / "klt" / "envelopes" / name
    try:
        doc = json.loads(epath.read_text(encoding="utf-8"))
    except OSError:
        return f"cites a missing envelope: {epath} does not exist", ()
    except ValueError as exc:
        return f"cited envelope {epath} is unreadable: {exc}", ()
    corners = doc.get("corners")
    if (
        not isinstance(corners, list)
        or not corners
        or not all(isinstance(c, dict) and isinstance(c.get("corner_id"), str)
                   for c in corners)
    ):
        return (
            f"cited envelope klt/envelopes/{name} carries no corners[] "
            "of corner-identified units",
            (),
        )
    closure = doc.get("environment", {})
    closure = closure.get("netlist_closure", []) if isinstance(closure, dict) else []
    if not isinstance(closure, list):
        closure = []
    return None, tuple(
        (entry["path"], entry["sha256"])
        for entry in closure
        if isinstance(entry, dict)
        and isinstance(entry.get("path"), str)
        and isinstance(entry.get("sha256"), str)
        and entry["path"] != ""
        and len(entry["sha256"]) == 64
    )


def _check_cited_envelopes(
    experiment,
    path: str,
    citations: list,
    fields: dict,
    read_envelope,
) -> tuple[list, bool]:
    """Validate every envelope a record cites; return (problems, backed).

    ``backed`` is True when at least one cited envelope fully validates: the
    file exists under this experiment's ``klt/envelopes/``, parses, carries a
    non-empty ``corners[]`` of corner-identified units, and its
    ``environment.netlist_closure`` contains a ``(path, sha256)`` pair the
    record's **Netlist provenance** field states in full -- the #558 citation
    rule's DUT-hash leg, so a record claiming an extraction the envelope never
    ran fails here rather than passing on prose. An envelope-backed record is
    exempt from the snapshot / per-corner-log requirements (see
    ``sim/README.md`` "Envelope-backed records").

    ``read_envelope(slug, name)`` is ``_read_envelope`` bound to the repo root
    and memoized for one lint run, so records sharing a report are judged
    against the same read of it.
    """
    problems: list = []
    backed = False
    provenance = fields.get("Netlist provenance")
    provenance_text = provenance.value if provenance is not None else ""
    for slug, name in citations:
        if slug != experiment.slug:
            problems.append(
                Problem(
                    path,
                    f"cites the {slug} facet's envelope klt/envelopes/{name} -- "
                    "an envelope-backed record cites its own experiment's "
                    "envelopes only",
                )
            )
            continue
        diagnostic, closure_pairs = read_envelope(slug, name)
        if diagnostic is not None:
            problems.append(Problem(path, diagnostic))
            continue
        stated = any(
            dut_path in provenance_text and sha256 in provenance_text
            for dut_path, sha256 in closure_pairs
        )
        if not stated:
            problems.append(
                Problem(
                    path,
                    f"cited envelope klt/envelopes/{name} ran, but the record's "
                    "**Netlist provenance** states no (DUT path, sha256) pair "
                    "from its environment.netlist_closure -- say the extraction "
                    "the envelope actually used (the #558 citation rule)",
                )
            )
            continue
        backed = True
    return problems, backed


def check_record(
    experiment: Experiment,
    record_id: str,
    record: LoadedRecord,
    *,
    is_chain_head: bool,
    read_envelope,
) -> list:
    """Every problem with one ``records/<record-id>.md`` and its siblings.

    ``record`` is the one copy ``load_records`` read -- the same the
    supersession prepass saw -- so an unreadable record is reported here, in
    record order, and never re-read. ``is_chain_head`` is False when another
    record supersedes this one, which exempts it from the log-count rule.
    """
    path = experiment.records[record_id]
    problems: list = []

    reason = validate_record_id(record_id)
    if reason:
        problems.append(Problem(path, f"filename: {reason}"))

    if record.error is not None:
        return problems + [Problem(path, f"unreadable: {record.error}")]

    fields = record.fields
    for name in record.duplicates:
        problems.append(Problem(path, f"field **{name}** appears more than once"))
    for name in REQUIRED_FIELDS:
        found = fields.get(name)
        if found is None:
            problems.append(
                Problem(path, f"missing required field **{name}** (see sim/README.md)")
            )
        elif not found.parts:
            problems.append(
                Problem(path, f"required field **{name}** is empty (line {found.line})")
            )

    declared = fields.get("Record ID")
    declared_id = declared.value if declared is not None else ""
    if declared_id and declared_id != record_id:
        problems.append(
            Problem(
                path,
                f"**Record ID** is {declared_id!r} but the filename says {record_id!r}",
            )
        )

    problems += record.supersedes_problems

    envelope_problems, envelope_backed = _check_cited_envelopes(
        experiment, path, record.citations, fields, read_envelope
    )
    problems += envelope_problems

    if envelope_backed:
        # An envelope-backed record's machine-checkable evidence is the
        # committed `klt sim` report it cites (validated above): the frozen
        # netlist snapshot and per-corner log requirements do not apply, and
        # so the head-record log-count rule (which counts those logs) does
        # not either.
        return problems

    if record_id not in experiment.snapshots:
        problems.append(
            Problem(
                path,
                f"no frozen netlist at sim/{experiment.slug}/{SNAPSHOT_DIR}/"
                f"{record_id}{SNAPSHOT_SUFFIX}",
            )
        )

    corner_dir = f"sim/{experiment.slug}/{CORNERS_DIR}/{record_id}/"
    names = experiment.corner_files.get(record_id, [])
    logs = sorted(name for name in names if name.endswith(LOG_SUFFIX))
    if not names:
        problems.append(Problem(path, f"no raw per-corner logs at {corner_dir}"))
    elif not logs:
        problems.append(
            Problem(path, f"{corner_dir} holds no <corner-id>{LOG_SUFFIX} file")
        )
    for name in logs:
        reason = parse_corner_id(name[: -len(LOG_SUFFIX)])
        if reason:
            problems.append(Problem(corner_dir + name, reason))

    predecessor = record.predecessor
    if is_chain_head and predecessor is not None:
        predecessor_log_count = sum(
            name.endswith(LOG_SUFFIX)
            for name in experiment.corner_files.get(predecessor, [])
        )
        if len(logs) < predecessor_log_count:
            problems.append(
                Problem(
                    path,
                    f"{corner_dir} holds {len(logs)} log(s), fewer than its "
                    f"Supersedes predecessor {predecessor} "
                    f"({predecessor_log_count} log(s)) -- the current head "
                    "of a supersession chain must carry at least as many "
                    "raw per-corner logs as the record it supersedes, so it "
                    "stays hand-checkable on its own (sim/README.md); mint "
                    "a fresh record with the missing logs rather than "
                    "editing this one (evidence is append-only)",
                )
            )

    return problems


def _check_supersedes(
    path: str, experiment: Experiment, record_id: str, value: str
) -> tuple[str | None, list]:
    """Scan one **Supersedes** value; return (predecessor, problems).

    ``predecessor`` is the first record id cited that names another record of
    ``experiment``, or ``None`` if there is none. Every self-reference or
    missing record is a problem even when a valid predecessor is also cited.
    """
    if _NO_SUPERSESSION_RE.match(value):
        return None, []
    referenced = [m.group(0) for m in RECORD_ID_IN_TEXT_RE.finditer(value)]
    if not referenced:
        return None, [
            Problem(
                path,
                "**Supersedes** names no <record-id>; say '(none)' when this "
                "record supersedes nothing",
            )
        ]
    predecessor = None
    problems = []
    for other in referenced:
        if other == record_id:
            problems.append(Problem(path, "**Supersedes** points at this record itself"))
        elif other not in experiment.records:
            problems.append(
                Problem(
                    path,
                    f"**Supersedes** names {other}, which has no record at "
                    f"sim/{experiment.slug}/{RECORDS_DIR}/{other}{RECORD_SUFFIX}",
                )
            )
        elif predecessor is None:
            predecessor = other
    return predecessor, problems


def merge_manifest_evidence(root: Path, experiment: Experiment) -> list:
    """Fold manifest-backed runs into ``experiment``'s snapshot/log listings.

    A run stored through the artifact store (``sim/harness/evidence_store.py``)
    commits only ``records/<record-id>.md`` plus
    ``manifests/artifacts/<slug>-<record-id>.manifest.json``; the snapshot and
    per-corner logs are the manifest's ``name`` entries. Where that manifest
    exists, its names stand in for the files on disk, so the same checks apply
    (snapshot present, at least one parseable ``.log``, head-record log count).
    Legacy records with committed bytes have no manifest and lint as before.
    Returns problems for an unreadable manifest.
    """
    problems: list = []
    prefix = f"sim/{experiment.slug}/"
    for record_id in sorted(experiment.records):
        mpath = manifest_relpath(experiment.slug, record_id)
        full = root / mpath
        if not full.is_file():
            continue
        try:
            entries = json.loads(full.read_text(encoding="utf-8"))["entries"]
            names = [e["name"] for e in entries]
            if not all(isinstance(n, str) for n in names):
                raise TypeError("entry name is not a string")
        except (OSError, ValueError, KeyError, TypeError) as exc:
            problems.append(Problem(mpath, f"unreadable manifest: {exc}"))
            continue
        for name in names:
            if not name.startswith(prefix):
                continue
            rest = name[len(prefix):]
            if rest == f"{SNAPSHOT_DIR}/{record_id}{SNAPSHOT_SUFFIX}":
                experiment.snapshots.setdefault(record_id, name)
            elif rest.startswith(f"{CORNERS_DIR}/{record_id}/"):
                leaf = rest[len(f"{CORNERS_DIR}/{record_id}/"):]
                if leaf and "/" not in leaf:
                    experiment.corner_files.setdefault(record_id, []).append(leaf)
    return problems


def check_experiments(root: Path, experiments: dict) -> list:
    """Every problem across every experiment, in a stable order."""
    problems: list = []
    # One cache per call, so a later run sees edited envelopes.
    read_envelope = functools.cache(functools.partial(_read_envelope, root))
    for slug in sorted(experiments):
        experiment = experiments[slug]
        problems += experiment.strays
        problems += merge_manifest_evidence(root, experiment)
        loaded = load_records(root, experiment)
        superseded_ids = _superseded_record_ids(loaded)
        for record_id in sorted(experiment.records):
            problems += check_record(
                experiment,
                record_id,
                loaded[record_id],
                is_chain_head=record_id not in superseded_ids,
                read_envelope=read_envelope,
            )
        # Orphans: evidence with no record is evidence nobody can cite.
        for record_id in sorted(experiment.snapshots):
            if record_id not in experiment.records:
                problems.append(
                    Problem(
                        experiment.snapshots[record_id],
                        f"orphan: no summary record at sim/{slug}/{RECORDS_DIR}/"
                        f"{record_id}{RECORD_SUFFIX}",
                    )
                )
        for record_id in sorted(experiment.corner_files):
            if record_id not in experiment.records:
                problems.append(
                    Problem(
                        f"sim/{slug}/{CORNERS_DIR}/{record_id}/",
                        f"orphan: no summary record at sim/{slug}/{RECORDS_DIR}/"
                        f"{record_id}{RECORD_SUFFIX}",
                    )
                )
    return problems


# --- append-only check ------------------------------------------------------


def _git(root: Path, *args: str) -> subprocess.CompletedProcess | None:
    """Run a git subcommand, or ``None`` if git itself could not be invoked.

    Shared with ``sim/harness/report.py`` (imported from there), which is why
    this returns the full ``CompletedProcess`` rather than just stdout: this
    module's callers need to distinguish "git is not available" (``None``)
    from "git ran but the command failed" (non-zero ``.returncode``), a
    distinction ``report.py``'s callers collapse to a stripped-stdout string.
    """
    try:
        return subprocess.run(
            ("git", *args),
            cwd=str(root),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            check=False,
        )
    except OSError:
        return None


def default_base_ref() -> str:
    """The ref a PR is diffed against: the PR base branch, else origin/main.

    A merge queue's trial merge (``GITHUB_EVENT_NAME=merge_group``) has no
    base branch name -- ``GITHUB_BASE_REF`` is empty there -- so the base is
    the event's ``merge_group.base_sha``, exported as ``MERGE_GROUP_BASE_SHA``
    by the CI lint step. Falling back to ``origin/main`` on that event would
    diff the append-only check against the wrong range, so a missing base
    fails closed (the same posture as ``--require-append-only``).
    """
    if os.environ.get("GITHUB_EVENT_NAME", "").strip() == "merge_group":
        base = os.environ.get("MERGE_GROUP_BASE_SHA", "").strip()
        if not base:
            raise SystemExit(
                "merge_group event without MERGE_GROUP_BASE_SHA: the append-only "
                "check has no base to diff against -- set it to the event's "
                "merge_group.base_sha; refusing to fall back to origin/main"
            )
        return base
    base = os.environ.get("GITHUB_BASE_REF", "").strip()
    return f"origin/{base}" if base else "origin/main"


def _no_merge_base_reason(root: Path, base_ref: str) -> str:
    """Why ``git merge-base`` ran but found no base; the probe order matters."""
    inside = _git(root, "rev-parse", "--is-inside-work-tree")
    if inside is None:
        return "git is not available"
    if inside.returncode != 0:
        return f"{root} is not a git checkout"
    head = _git(root, "rev-parse", "--verify", "--quiet", "HEAD^{commit}")
    if head is None or head.returncode != 0:
        return "no commits to compare (unborn HEAD)"
    resolved = _git(root, "rev-parse", "--verify", "--quiet", f"{base_ref}^{{commit}}")
    if resolved is None or resolved.returncode != 0:
        return (
            f"{base_ref} does not resolve here (shallow clone, or no such remote "
            "branch) -- run `git fetch origin main` for the full check"
        )
    return f"no merge base between HEAD and {base_ref}"


def check_append_only(root: Path, base_ref: str) -> tuple[list, str | None]:
    """Evidence modified or deleted since the merge base with ``base_ref``.

    Returns ``(problems, skip_reason)``; ``skip_reason`` is set when the check
    could not run at all (no git, no such ref, unrelated histories) so the
    caller can decide between SKIP and failing.

    The comparison is merge-base vs the *working tree*, not vs ``base_ref``
    itself: unrelated commits landing on main after this branch's point must
    not read as this branch modifying evidence, and an uncommitted edit to a
    committed record is exactly the mistake this check exists to catch.
    """
    # A successful lookup proves both revisions resolve to commits in a
    # repository, so the probes that name a failure run only after one.
    merge_base = _git(
        root, "merge-base", "--", f"{base_ref}^{{commit}}", "HEAD^{commit}"
    )
    if merge_base is None:
        return [], "git is not available"
    if merge_base.returncode != 0:
        return [], _no_merge_base_reason(root, base_ref)
    base_sha = merge_base.stdout.strip()

    # --no-renames so a rename surfaces as delete+add and trips the D filter;
    # git's rename detection would otherwise hide it behind an R status.
    # -z so paths come NUL-delimited and verbatim: git's display format
    # C-quotes any non-ASCII or control-character path, and the quoted form
    # fails the anchored regexes below (issue #577).
    diff = _git(
        root,
        "diff",
        "--name-status",
        "-z",
        "--no-renames",
        "--diff-filter=MD",
        base_sha,
        "--",
        "sim",
        MANIFEST_DIR,
    )
    if diff is None or diff.returncode != 0:
        return [], "git diff against the merge base failed"

    verb = {"M": "modified", "D": "deleted"}
    #: Both kinds are append-only, but they are superseded differently: a
    #: committed record is replaced by minting a new one, whereas a manifest is
    #: replaced by storing a fresh run and adding that run's manifest.
    remedies = (
        (
            EVIDENCE_PATH_RE,
            "sim/ evidence is append-only: mint a new <record-id> and reference "
            "the old one via **Supersedes** (sim/README.md)",
        ),
        (
            MANIFEST_PATH_RE,
            "stored-evidence manifests are append-only: the manifest IS the run's "
            "netlist snapshot and per-corner logs, so changing one rewrites "
            "recorded evidence -- store a fresh run and add its manifest "
            "instead (manifests/artifacts/README.md)",
        ),
    )
    problems = []
    # -z records are strictly <status>\0<path>\0 pairs: --no-renames and
    # --diff-filter=MD rule out the R/C statuses that would add a second
    # path field. Paths are used verbatim -- never .strip()ed or unquoted.
    fields = iter(diff.stdout.split("\0"))
    for status in fields:
        if not status:
            continue
        path = next(fields, "")
        if not path:
            continue
        for pattern, remedy in remedies:
            if pattern.match(path):
                problems.append(
                    Problem(
                        path,
                        f"{verb.get(status[:1], status)} since {base_sha[:7]} -- {remedy}",
                    )
                )
                break
    return problems, None


# --- CLI --------------------------------------------------------------------


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        prog="check_records.py",
        description="Check sim/ evidence records against sim/README.md.",
    )
    parser.add_argument(
        "--root", default=None, help="repo root to check (default: this checkout)"
    )
    parser.add_argument(
        "--base-ref",
        default=None,
        help="ref the append-only check diffs against (default: the "
        "merge_group base sha on a merge_group event, else $GITHUB_BASE_REF, "
        "else origin/main)",
    )
    parser.add_argument(
        "--require-append-only",
        action="store_true",
        help="fail, instead of skipping, when the append-only check cannot run",
    )
    parser.add_argument(
        "--quiet", action="store_true", help="do not list the records that were checked"
    )
    args = parser.parse_args(argv)

    root = Path(args.root).resolve() if args.root else Path(__file__).resolve().parents[2]
    paths, source = list_evidence_paths(root)
    experiments = collect_experiments(paths)
    record_count = sum(len(e.records) for e in experiments.values())
    print(
        f"{record_count} record(s) across {len(experiments)} experiment(s) "
        f"[{source}]"
    )
    if not args.quiet:
        for slug in sorted(experiments):
            for record_id in sorted(experiments[slug].records):
                print(f"  {experiments[slug].records[record_id]}")

    problems = check_experiments(root, experiments)

    base_ref = args.base_ref or default_base_ref()
    append_only_problems, skip_reason = check_append_only(root, base_ref)
    if skip_reason is None:
        if not append_only_problems:
            print(f"append-only: clean against the merge base with {base_ref}")
    elif args.require_append_only:
        problems.append(
            Problem("", f"append-only check could not run: {skip_reason}")
        )
    else:
        print(f"SKIP: append-only check -- {skip_reason}")
    problems += append_only_problems

    for problem in problems:
        print(problem)
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
