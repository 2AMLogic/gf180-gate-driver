"""The Git index query shared by ``scripts/run_tests.py`` and the generator
tests' tracked-fixture selectors (``sim/gen_requests_testlib.py``).

Stdlib only.
"""

import os
import subprocess

# Inherited overrides that change what a pathspec matches (literal matching
# silently matches nothing).
PATHSPEC_OVERRIDES = (
    "GIT_LITERAL_PATHSPECS",
    "GIT_GLOB_PATHSPECS",
    "GIT_NOGLOB_PATHSPECS",
    "GIT_ICASE_PATHSPECS",
)


def tracked_paths(*pathspecs, cwd=None):
    """The paths git tracks that ``pathspecs`` select, in git's order and
    relative to ``cwd`` (the inherited working directory when ``None``).

    Inherited ``PATHSPEC_OVERRIDES`` are dropped, so pathspec magic is
    honoured and matching stays case-sensitive. A failing git raises
    ``subprocess.CalledProcessError``.
    """
    env = {k: v for k, v in os.environ.items() if k not in PATHSPEC_OVERRIDES}
    listing = subprocess.run(
        ["git", "ls-files", "-z", "--", *pathspecs],
        cwd=cwd, capture_output=True, check=True, env=env,
    )
    return [os.fsdecode(path) for path in listing.stdout.split(b"\0") if path]
