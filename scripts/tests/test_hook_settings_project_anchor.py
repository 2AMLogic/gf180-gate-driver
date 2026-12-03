"""Path-selection regression for the `.loom/hooks/` wirings in .claude/settings.json.

Claude Code runs a hook command in its *current* directory, which can leave the
project during a session (a `cd` into another repository). Each wiring must still
locate the launcher under the project that supplied the settings
(CLAUDE_PROJECT_DIR), never under the cwd's git root; otherwise a repository with
no Loom hooks makes the wrapper exit 0 without invoking this project's guard.

Harmless by construction: the launcher in the project repo is a stub that only
prints the root it was handed. No real guard runs and no destructive payload is
used. Drives the committed command strings of all 13 wirings. Stdlib only.
"""

import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SETTINGS = ROOT / ".claude" / "settings.json"


def wiring_commands():
    data = json.loads(SETTINGS.read_text())
    out = []
    for event, groups in data.get("hooks", {}).items():
        for group in groups:
            for hook in group.get("hooks", []):
                cmd = hook.get("command", "")
                if ".loom/hooks/hook-wiring.sh" in cmd:
                    out.append((event, cmd))
    return out


def git(cwd, *args):
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
        cwd=cwd, env=env, check=True, capture_output=True)


def make_repo(path, marker):
    """A git repo whose launcher is a stub printing `<marker>:<root>`."""
    hooks = path / ".loom" / "hooks"
    hooks.mkdir(parents=True)
    (hooks / "hook-wiring.sh").write_text(
        '#!/bin/bash\nprintf "%s:%s\\n" "' + marker + '" "$LOOM_PROJECT_ROOT"\n')
    git(path, "init", "-q")
    git(path, "add", "-A")
    git(path, "commit", "-q", "-m", "init")


class ProjectAnchorTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        base = Path(self.tmp.name).resolve()
        self.project = base / "project"
        self.other = base / "other"
        self.project.mkdir()
        self.other.mkdir()
        make_repo(self.project, "PROJECT")
        make_repo(self.other, "DECOY")

    def run_cmd(self, cmd, cwd, project_dir):
        env = {k: v for k, v in os.environ.items()
               if not k.startswith(("GIT_", "LOOM_", "CLAUDE_"))}
        env["CLAUDE_PROJECT_DIR"] = str(project_dir)
        return subprocess.run(["bash", "-c", cmd], cwd=cwd, env=env, input="",
                              capture_output=True, text=True, timeout=30)

    def test_commands_found(self):
        self.assertEqual(len(wiring_commands()), 13)

    def test_cwd_in_other_repo_still_uses_project(self):
        for event, cmd in wiring_commands():
            with self.subTest(event=event, cmd=cmd[:60]):
                r = self.run_cmd(cmd, self.other, self.project)
                self.assertEqual(r.stdout.strip(), f"PROJECT:{self.project}", r.stderr)

    def test_cwd_in_project_subdir(self):
        sub = self.project / "a" / "b"
        sub.mkdir(parents=True)
        for event, cmd in wiring_commands():
            with self.subTest(event=event):
                r = self.run_cmd(cmd, sub, self.project)
                self.assertEqual(r.stdout.strip(), f"PROJECT:{self.project}", r.stderr)

    def test_linked_worktree_resolves_main_checkout(self):
        wt = Path(self.tmp.name).resolve() / "linked"
        git(self.project, "worktree", "add", "-q", "-b", "wt", str(wt))
        for event, cmd in wiring_commands():
            with self.subTest(event=event):
                # project dir is the linked worktree; cwd drifted to the other repo
                r = self.run_cmd(cmd, self.other, wt)
                self.assertEqual(r.stdout.strip(), f"PROJECT:{self.project}", r.stderr)


if __name__ == "__main__":
    unittest.main()
