#!/usr/bin/env python3
"""Run every tracked test_*.py module.

    python3 scripts/run_tests.py

`npm test` calls this, and so does the `test` job of
.github/workflows/ci.yml: the module set is discovered from `git ls-files`,
so local and CI run the identical set and a newly tracked test_*.py is
picked up with no workflow edit and no second list to maintain.
Stdlib only, no virtualenv required.
"""

import subprocess
import sys

from tracked_paths import tracked_paths

# The same selection .github/workflows/ci.yml tells maintainers to compare
# the run's headers against.
TEST_PATHSPECS = (":(glob)**/test_*.py", ":!.loom", ":!.claude", ":!.agents")


def tracked_test_modules():
    return tracked_paths(*TEST_PATHSPECS)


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
