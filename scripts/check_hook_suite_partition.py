#!/usr/bin/env python3
"""Hook-suite partition check: every ``.loom/hooks/tests/test-*.sh`` suite is
either run by CI or named as not run (issue #625).

The ``Hook regression suites`` step of ``.github/workflows/ci.yml`` runs the
vendored hook regression suites this runner can execute and, in its own YAML
comment, names the ones it deliberately does not, each with a one-line reason
(#620). That partition is hand-maintained prose: nothing failed when a suite
was in neither list -- the silent coverage gap #620 measured -- or in both,
which is what happens when a PR wires a suite and leaves its "deliberately
NOT run" line behind. This script is the forcing function. It re-derives
three sets from the repository:

* on disk: regular files named ``test-*.sh`` under ``.loom/hooks/tests/``;
* wired: ``bash .loom/hooks/tests/<name>`` on a non-comment line of the
  step's ``run:`` block;
* documented: ``#   <name>: <reason>`` lines in the step's comment.

and fails naming each offender when an on-disk suite is in neither wired nor
documented, is in both, or when a name in either set has no file on disk.
A documented entry with no reason after the colon is reported too.

Fail closed: a workflow that cannot be read, a step that cannot be found
(renamed, duplicated) or that has no ``run:`` block is an error, never a
pass. The workflow is parsed as text, not YAML, so the check needs nothing
beyond the python3 stdlib the ``lint`` job already has.

    python3 scripts/check_hook_suite_partition.py [--root REPO]

Exit codes: 0 the partition is consistent; 1 it is not, or it cannot be
derived.
"""

from __future__ import annotations

import argparse
import re
import sys
from collections import namedtuple
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ".github/workflows/ci.yml"
TESTS_DIR = ".loom/hooks/tests"
# Matched as a `- name:` prefix with a word boundary, so the step's
# "(guard-destructive-generic.sh)" suffix may change without the check losing
# its target, while a real rename fails closed.
STEP_NAME = "Hook regression suites"
RUN_KEY = "run:"

_NAME = r"test-[\w.-]+\.sh"
STEP_RE = re.compile(
    r"^[ ]*-[ ]+name:[ ]*" + re.escape(STEP_NAME) + r"(?![\w-])")
WIRED_RE = re.compile(
    r"(?<![\w.-])bash\s+" + re.escape(TESTS_DIR) + r"/(?P<name>" + _NAME + r")(?![\w.-])")
DOCUMENTED_RE = re.compile(r"^#\s+(?P<name>" + _NAME + r"):\s+\S")
REASONLESS_RE = re.compile(r"^#\s+(?P<name>" + _NAME + r"):\s*$")

Partition = namedtuple("Partition", "wired documented reasonless")


class PartitionError(Exception):
    """The partition cannot be derived from the workflow text."""


def _indent(line):
    return len(line) - len(line.lstrip(" "))


def _dedent_at(lines, start, indent):
    """Index of the first non-blank line at ``start`` or later whose
    indentation is ``indent`` or less -- where a nested block ends."""
    return next((i for i in range(start, len(lines))
                 if lines[i].strip() and _indent(lines[i]) <= indent), len(lines))


def parse_step(text):
    """Return the wired / documented / reasonless name sets of the step.

    ``text`` is the workflow file's content. Raises PartitionError when the
    step is missing, ambiguous, or has no ``run:`` block.
    """
    lines = text.splitlines()
    starts = [i for i, line in enumerate(lines) if STEP_RE.match(line)]
    if not starts:
        raise PartitionError(
            f'cannot locate the step named "{STEP_NAME}" -- renamed? '
            f"update STEP_NAME in {Path(__file__).name}")
    if len(starts) > 1:
        raise PartitionError(
            f'{len(starts)} steps are named "{STEP_NAME}"; expected exactly one')
    start = starts[0]
    step = lines[start:_dedent_at(lines, start + 1, _indent(lines[start]))]

    run_at = next((i for i, line in enumerate(step)
                   if _indent(line) > _indent(step[0])
                   and line.lstrip().startswith(RUN_KEY)), None)
    if run_at is None:
        raise PartitionError(f'the step "{STEP_NAME}" has no {RUN_KEY} block')
    value = step[run_at].lstrip()[len(RUN_KEY):].strip()
    if value[:1] in ("|", ">"):
        # Block scalar: the body is every following line indented deeper
        # than the key; the step's YAML comment is everything else.
        body_end = _dedent_at(step, run_at + 1, _indent(step[run_at]))
        body, comment = step[run_at + 1:body_end], step[:run_at] + step[body_end:]
    else:
        body, comment = [value], step[:run_at] + step[run_at + 1:]

    wired, documented, reasonless = set(), set(), set()
    for line in body:
        stripped = line.strip()
        if not stripped.startswith("#"):
            wired.update(m.group("name") for m in WIRED_RE.finditer(stripped))
    for line in comment:
        stripped = line.strip()
        if not stripped.startswith("#"):
            continue
        documented.update(m.group("name") for m in DOCUMENTED_RE.finditer(stripped))
        reasonless.update(m.group("name") for m in REASONLESS_RE.finditer(stripped))
    return Partition(wired, documented, reasonless)


def audit(ondisk, part):
    """Return one line per offender; empty means the partition is consistent."""
    problems = []
    for name in sorted(ondisk - part.wired - part.documented - part.reasonless):
        problems.append(f"unaccounted: {name} -- neither run by the step "
                        "nor named in its comment")
    for name in sorted(part.wired & part.documented):
        problems.append(f"both wired and documented: {name} -- run by the step "
                        "AND listed as deliberately NOT run")
    for name in sorted(part.wired - ondisk):
        problems.append(f"wired but not on disk: {name} -- the step runs a "
                        f"suite that does not exist in {TESTS_DIR}/")
    for name in sorted(part.documented - ondisk):
        problems.append(f"documented but not on disk: {name} -- listed as NOT "
                        f"run, but no such suite exists in {TESTS_DIR}/")
    for name in sorted(part.reasonless):
        problems.append(f"documented without a reason: {name} -- "
                        f'"#   {name}: <reason>" needs the reason')
    return problems


def list_suites(tests_dir):
    """Names of the on-disk suites: regular files matching test-*.sh."""
    return {entry.name for entry in tests_dir.iterdir()
            if entry.is_file()
            and entry.name.startswith("test-") and entry.name.endswith(".sh")}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--root", type=Path, default=ROOT,
                    help="repository root (default: the one this script lives in)")
    args = ap.parse_args(argv)
    workflow = args.root / WORKFLOW
    tests_dir = args.root / TESTS_DIR

    try:
        text = workflow.read_text(encoding="utf-8")
    except OSError as exc:
        print(f"FAIL: cannot read {workflow}: {exc}", file=sys.stderr)
        return 1
    if not tests_dir.is_dir():
        print(f"FAIL: {tests_dir}: no such directory -- cannot list the suites "
              "on disk", file=sys.stderr)
        return 1
    try:
        part = parse_step(text)
    except PartitionError as exc:
        print(f"FAIL: {workflow}: {exc}", file=sys.stderr)
        return 1

    ondisk = list_suites(tests_dir)
    problems = audit(ondisk, part)
    if problems:
        print(f'FAIL: {workflow}: the {TESTS_DIR} partition of the '
              f'"{STEP_NAME}" step is inconsistent:', file=sys.stderr)
        for problem in problems:
            print(f"  {problem}", file=sys.stderr)
        print("every test-*.sh there must appear in exactly one of:\n"
              f"  - a `bash {TESTS_DIR}/<name>` line of the step's run block\n"
              '  - a `#   <name>: <reason>` line of the step\'s comment under '
              '"Deliberately NOT run:"', file=sys.stderr)
        return 1
    print(f"OK: {len(ondisk)} suite(s) on disk under {TESTS_DIR}/: "
          f"{len(part.wired)} wired, {len(part.documented)} documented as not run")
    return 0


if __name__ == "__main__":
    sys.exit(main())
