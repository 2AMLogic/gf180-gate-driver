#!/usr/bin/env python3
"""Run every tracked test_*.py module.

    python3 scripts/run_tests.py

`npm test` calls this, and so does the `test` job of
.github/workflows/ci.yml: the module set is discovered from `git ls-files`,
so local and CI run the identical set and a newly tracked test_*.py is
picked up with no workflow edit and no second list to maintain.
Stdlib only, no virtualenv required.
"""

import os
import subprocess
import sys

# The same selection .github/workflows/ci.yml tells maintainers to compare
# the run's headers against.
TEST_PATHSPECS = (":(glob)**/test_*.py", ":!.loom", ":!.claude", ":!.agents")
# Inherited overrides that change what those pathspecs match (literal matching
# silently matches nothing).
PATHSPEC_OVERRIDES = (
    "GIT_LITERAL_PATHSPECS",
    "GIT_GLOB_PATHSPECS",
    "GIT_NOGLOB_PATHSPECS",
    "GIT_ICASE_PATHSPECS",
)


def tracked_test_modules():
    env = {k: v for k, v in os.environ.items() if k not in PATHSPEC_OVERRIDES}
    listing = subprocess.run(
        ["git", "ls-files", "-z", "--", *TEST_PATHSPECS],
        capture_output=True, check=True, env=env,
    )
    return [os.fsdecode(path) for path in listing.stdout.split(b"\0") if path]


def main():
    modules = tracked_test_modules()
    if not modules:
        print("run_tests: no tracked test_*.py modules found", file=sys.stderr)
        return 1
    failures = []
    for module in modules:
        print(f"== {module}", flush=True)
        if subprocess.run([sys.executable, "--", module]).returncode != 0:
            failures.append(module)
    passed = len(modules) - len(failures)
    print(f"\n{passed}/{len(modules)} test module(s) passed")
    for module in failures:
        print(f"FAIL: {module}")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
