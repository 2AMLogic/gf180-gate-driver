"""Regression tests for scripts/check_hook_suite_partition.py (issue #625).

Every ``.loom/hooks/tests/test-*.sh`` suite is either run by the
``Hook regression suites`` step of ``.github/workflows/ci.yml`` or named in
that step's comment with a one-line reason (#620). That partition used to be
prose only: a suite in neither list, or in both, turned nothing red. The
check re-derives the three sets (on disk, ``bash .loom/hooks/tests/<name>``
lines of the ``run:`` block, ``#   <name>: <reason>`` comment lines) and
fails naming each offender.

The fixtures below are ci.yml-shaped strings, so no test depends on the live
workflow -- except ``test_repository_tree_passes``, which runs the real check
the way the ``lint`` job does. Stdlib only.
"""

import contextlib
import importlib.util
import io
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location(
    "check_hook_suite_partition", ROOT / "scripts" / "check_hook_suite_partition.py")
chk = importlib.util.module_from_spec(spec)
spec.loader.exec_module(chk)

STEP_NAME = "Hook regression suites (guard-destructive-generic.sh)"

# The step exactly as PR #623 left it on main (21 on disk: 16 wired, 5
# documented). A snapshot, so this case keeps meaning "the post-#623 tree"
# after #618/#619 move a documented suite into the run list.
POST_623_WIRED = (
    "test-guard-destructive-worktree-confinement.sh",
    "test-guard-git-clean-scope.sh",
    "test-strip-literal-text-bsq.sh",
    "test-guard-catastrophic-rm-heredoc.sh",
    "test-guard-catastrophic-body-prose.sh",
    "test-guard-background-subagents.sh",
    "test-guard-decision-log-suppress.sh",
    "test-guard-loom-workspace.sh",
    "test-methodology-inject.sh",
    "test-skill-router.sh",
    "test-guard-worktree-paths.sh",
    "test-guard-heredoc-interpreter-masking.sh",
    "test-guard-destructive-sed-bsd-inplace.sh",
    "test-guard-sql-ddl-jq-prose.sh",
    "test-guard-force-push-literal-masking.sh",
    "test-guard-readonly-fastpath-pipe.sh",
)
POST_623_DOCUMENTED = {
    "test-guard-mcp-tools.sh": "needs a built loom-daemon; this runner has none.",
    "test-hook-wiring.sh": "settings.json wires each PreToolUse guard directly (#621).",
    "test-roll-pause.sh": "pinned guard-background-subagents.sh lacks the deferral (#622).",
    "test-guard-secret-scan.sh": "4/8 until #616 ports the scan block; that PR wires it.",
    "test-guard-installed-file-writes.sh": "52/75 until #617 lands; that PR wires it.",
}


def workflow(run=(), documented=(), name=STEP_NAME, extra_run=(), extra_comment=(),
             run_key="        run: |\n"):
    """A ci.yml-shaped text with one hook-suites step. ``run`` and
    ``documented`` are the two halves of the partition; ``extra_run`` /
    ``extra_comment`` are raw lines appended to the run body / the comment."""
    lines = [
        "name: CI",
        "jobs:",
        "  test:",
        "    runs-on: ubuntu-latest",
        "    steps:",
        "      - uses: actions/checkout@v7",
        f"      - name: {name}",
        "        # .loom/hooks/ is vendored; its suites run here with no PDK.",
        "        #",
        "        # Every .loom/hooks/tests/*.sh suite is either run below or named",
        "        # here with the reason it is not (#620). Deliberately NOT run:",
    ]
    lines += [f"        #   {suite}: {reason}" for suite, reason in documented]
    lines += [f"        # {line}" if line else "        #" for line in extra_comment]
    lines.append(run_key.rstrip("\n"))
    lines += [f"          bash .loom/hooks/tests/{suite}" for suite in run]
    lines += [f"          {line}" for line in extra_run]
    lines += [
        "",
        "  next-job:",
        "    runs-on: ubuntu-latest",
        "    steps:",
        "      - run: echo bye",
    ]
    return "\n".join(lines) + "\n"


def parse(text):
    return chk.parse_step(text)


def audit(ondisk, text):
    return chk.audit(set(ondisk), parse(text))


def run_check(root, *args):
    """Run ``main --root <tmpdir>``, returning (exit code, stdout, stderr) --
    FAIL lines go to stderr, OK to stdout, as in check_artifact_manifests.py."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = chk.main(["--root", str(root), *args])
    return code, out.getvalue(), err.getvalue()


def scratch_root(workflow_text, suites):
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / ".github" / "workflows").mkdir(parents=True)
        (root / ".github" / "workflows" / "ci.yml").write_text(workflow_text)
        tests = root / ".loom" / "hooks" / "tests"
        tests.mkdir(parents=True)
        for suite in suites:
            (tests / suite).write_text("#!/usr/bin/env bash\n")
        yield root


A, B, C = "test-a.sh", "test-b.sh", "test-c.sh"
REASON = "needs a built loom-daemon; this runner has none."


class ParseTests(unittest.TestCase):

    def test_post_623_step_parses_to_16_wired_5_documented(self):
        text = workflow(run=POST_623_WIRED, documented=POST_623_DOCUMENTED.items())
        part = parse(text)
        self.assertEqual(part.wired, set(POST_623_WIRED))
        self.assertEqual(part.documented, set(POST_623_DOCUMENTED))
        self.assertEqual(part.reasonless, set())

    def test_run_block_comment_lines_are_not_wired(self):
        # A commented-out bash line does not run anything, so it must not
        # count as wired (same rule as lint.sh step 5/5).
        part = parse(workflow(run=[A], extra_run=[f"# bash .loom/hooks/tests/{B}"]))
        self.assertEqual(part.wired, {A})

    def test_run_body_is_not_read_as_a_yaml_comment(self):
        # A `#   <name>: <reason>` line inside the run block is a shell
        # comment, not part of the step's YAML comment.
        part = parse(workflow(run=[A], extra_run=[f"#   {C}: {REASON}"]))
        self.assertEqual(part.documented, set())

    def test_comment_line_with_extra_whitespace_is_tolerated(self):
        text = workflow(run=[A]).replace(
            "        # here with the reason it is not (#620). Deliberately NOT run:\n",
            "        # here with the reason it is not (#620). Deliberately NOT run:\n"
            f"        #      {C}:    {REASON}  \n")
        part = parse(text)
        self.assertEqual(part.documented, {C})

    def test_documented_name_without_a_reason_is_reasonless(self):
        text = workflow(run=[A]).replace(
            "Deliberately NOT run:\n", f"Deliberately NOT run:\n        #   {C}:\n")
        part = parse(text)
        self.assertEqual(part.documented, set())
        self.assertEqual(part.reasonless, {C})

    def test_inline_run_value_is_the_body(self):
        text = workflow(run_key=f"        run: bash .loom/hooks/tests/{A}\n")
        self.assertEqual(parse(text).wired, {A})

    def test_folded_block_scalar_is_the_body(self):
        text = workflow(run=[A], run_key="        run: >-\n")
        self.assertEqual(parse(text).wired, {A})

    def test_step_is_bounded_by_the_next_step(self):
        # A documented-style comment in a *later* step belongs to that step.
        text = workflow(run=[A]) + (
            "      - name: Other\n"
            f"        #   {C}: {REASON}\n"
            "        run: echo other\n")
        self.assertEqual(parse(text).documented, set())

    def test_name_match_is_a_prefix_with_a_word_boundary(self):
        self.assertEqual(parse(workflow(run=[A], name="Hook regression suites")).wired, {A})
        with self.assertRaises(chk.PartitionError):
            parse(workflow(run=[A], name="Hook regression suites-legacy"))
        with self.assertRaises(chk.PartitionError):
            parse(workflow(run=[A], name="Hook regression suitex"))


class AuditTests(unittest.TestCase):

    def test_post_623_tree_passes(self):
        text = workflow(run=POST_623_WIRED, documented=POST_623_DOCUMENTED.items())
        ondisk = set(POST_623_WIRED) | set(POST_623_DOCUMENTED)
        self.assertEqual(len(ondisk), 21)
        self.assertEqual(audit(ondisk, text), [])

    def test_unaccounted_suite_fails_naming_it(self):
        problems = audit([A, B, C], workflow(run=[A], documented=[(B, REASON)]))
        self.assertEqual(len(problems), 1, problems)
        self.assertIn("unaccounted", problems[0])
        self.assertIn(C, problems[0])

    def test_wired_and_documented_suite_fails_naming_it(self):
        problems = audit([A, B], workflow(run=[A, B], documented=[(B, REASON)]))
        self.assertEqual(len(problems), 1, problems)
        self.assertIn("both", problems[0])
        self.assertIn(B, problems[0])

    def test_stale_wired_name_fails_naming_it(self):
        problems = audit([A], workflow(run=[A, "test-gone.sh"]))
        self.assertEqual(len(problems), 1, problems)
        self.assertIn("test-gone.sh", problems[0])
        self.assertIn("wired", problems[0])

    def test_stale_documented_name_fails_naming_it(self):
        problems = audit([A], workflow(run=[A], documented=[("test-gone.sh", REASON)]))
        self.assertEqual(len(problems), 1, problems)
        self.assertIn("test-gone.sh", problems[0])
        self.assertIn("documented", problems[0])

    def test_reasonless_entry_fails_naming_it_once(self):
        text = workflow(run=[A]).replace(
            "Deliberately NOT run:\n", f"Deliberately NOT run:\n        #   {C}:\n")
        problems = audit([A, C], text)
        self.assertEqual(len(problems), 1, problems)
        self.assertIn(C, problems[0])
        self.assertIn("reason", problems[0])

    def test_every_offender_is_named(self):
        problems = audit(
            [A, B, C],
            workflow(run=[A, B, "test-gone-wired.sh"],
                     documented=[(B, REASON), ("test-gone-documented.sh", REASON)]))
        self.assertEqual(len(problems), 4, problems)
        for name in (B, C, "test-gone-wired.sh", "test-gone-documented.sh"):
            self.assertTrue(any(name in p for p in problems), (name, problems))

    def test_offenders_are_sorted_by_kind_then_name(self):
        problems = audit([A], workflow(run=[A, "test-z.sh", "test-b.sh"]))
        self.assertEqual([p.split(": ", 1)[1].split(" --")[0] for p in problems],
                         ["test-b.sh", "test-z.sh"])


class FailClosedTests(unittest.TestCase):

    def test_missing_step_is_an_error(self):
        with self.assertRaises(chk.PartitionError):
            parse(workflow(run=[A], name="Some other step"))

    def test_missing_workflow_text_is_an_error(self):
        with self.assertRaises(chk.PartitionError):
            parse("name: CI\njobs: {}\n")

    def test_step_without_run_block_is_an_error(self):
        text = workflow(run=[A]).replace("        run: |\n", "")
        with self.assertRaises(chk.PartitionError):
            parse(text)

    def test_two_steps_with_the_name_is_an_error(self):
        text = workflow(run=[A]) + workflow(run=[B])
        with self.assertRaises(chk.PartitionError):
            parse(text)


class MainTests(unittest.TestCase):

    def test_repository_tree_passes(self):
        # The real check the lint job runs: the live tree is a consistent
        # partition. The counts are not pinned -- #618/#619 legitimately move
        # a documented suite into the run list -- only the verdict is.
        code, out, err = run_check(ROOT)
        self.assertEqual(code, 0, err)
        self.assertEqual(err, "")
        self.assertTrue(out.startswith("OK: "), out)

    def test_ok_line_reports_the_three_counts(self):
        text = workflow(run=[A, B], documented=[(C, REASON)])
        for root in scratch_root(text, [A, B, C]):
            code, out, err = run_check(root)
        self.assertEqual(code, 0, err)
        self.assertEqual(err, "")
        self.assertIn("3 suite(s) on disk", out)
        self.assertIn("2 wired", out)
        self.assertIn("1 documented", out)

    def test_unaccounted_suite_exits_1_and_names_it(self):
        for root in scratch_root(workflow(run=[A], documented=[(B, REASON)]), [A, B, C]):
            code, out, err = run_check(root)
        self.assertEqual(code, 1, err)
        self.assertEqual(out, "")
        self.assertIn(C, err)
        self.assertIn("unaccounted", err)

    def test_wired_and_documented_suite_exits_1_and_names_it(self):
        for root in scratch_root(workflow(run=[A, B], documented=[(B, REASON)]), [A, B]):
            code, _out, err = run_check(root)
        self.assertEqual(code, 1, err)
        self.assertIn(B, err)
        self.assertIn("both", err)

    def test_stale_name_exits_1_and_names_it(self):
        for root in scratch_root(workflow(run=[A], documented=[("test-gone.sh", REASON)]), [A]):
            code, _out, err = run_check(root)
        self.assertEqual(code, 1, err)
        self.assertIn("test-gone.sh", err)

    def test_missing_workflow_file_exits_1(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / ".loom" / "hooks" / "tests").mkdir(parents=True)
            code, _out, err = run_check(tmp)
        self.assertEqual(code, 1, err)
        self.assertIn("ci.yml", err)

    def test_missing_tests_dir_exits_1(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / ".github" / "workflows").mkdir(parents=True)
            (Path(tmp) / ".github" / "workflows" / "ci.yml").write_text(workflow(run=[A]))
            code, _out, err = run_check(tmp)
        self.assertEqual(code, 1, err)
        self.assertIn(chk.TESTS_DIR, err)

    def test_only_test_dash_sh_files_are_on_disk_suites(self):
        for root in scratch_root(workflow(run=[A]), [A]):
            tests = root / ".loom" / "hooks" / "tests"
            (tests / "helper.sh").write_text("")
            (tests / f"{B}.bak").write_text("")
            (tests / "README.md").write_text("")
            (tests / f"{C}.d").mkdir()
            code, _out, err = run_check(root)
        self.assertEqual(code, 0, err)


if __name__ == "__main__":
    unittest.main()
