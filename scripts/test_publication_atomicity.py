"""Tests for scripts/check_publication_atomicity.py and the scripts/hooks/pre-push guard."""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import check_publication_atomicity as checker

SCRIPTS = Path(__file__).resolve().parent
HOOK = SCRIPTS / "hooks" / "pre-push"
ENV = {**os.environ, "GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "commit.gpgsign", "GIT_CONFIG_VALUE_0": "false",
       "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
       "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid"}
for k in ("HS11_ALLOW_NONATOMIC_RECORDING_PUSH", "HS11_NONATOMIC_REASON"):
    ENV.pop(k, None)
SRC = "recordings/matches/2026-27/m1/rallies.csv"
READY, VIDEO, BUNDLE = "data/readiness.json", "data/analytics/video/matches/m1.json", "data/authoring/2026-27/w.json"


def git(cwd, *args, env=None, check=True):
    r = subprocess.run(["git", *args], cwd=cwd, env=env or ENV, capture_output=True, text=True)
    if check and r.returncode:
        raise AssertionError(r.stderr)
    return r


def commit(cwd, files, msg="c"):
    for rel, text in files.items():
        p = Path(cwd) / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
        git(cwd, "add", rel)
    git(cwd, "commit", "-q", "-m", msg)
    return git(cwd, "rev-parse", "HEAD").stdout.strip()


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.origin = self.tmp / "origin.git"
        self.work = self.tmp / "work"
        git(self.tmp, "init", "-q", "--bare", "-b", "main", str(self.origin))
        git(self.tmp, "clone", "-q", str(self.origin), str(self.work))
        git(self.work, "checkout", "-q", "-b", "main")
        git(self.work, "config", "core.hooksPath", str(HOOK.parent))
        commit(self.work, {SRC: "v0", READY: "r0", VIDEO: "a0", BUNDLE: "b0"}, "base")
        git(self.work, "push", "-q", "origin", "main")


class CheckerTests(Base):
    def test_atomic_commit_passes(self):
        commit(self.work, {SRC: "v1", READY: "r1", VIDEO: "a1", BUNDLE: "b1"})
        ok, _ = checker.check(self.work)
        self.assertTrue(ok)

    def test_direct_push_is_non_atomic_then_fallback_commit_restores(self):
        commit(self.work, {SRC: "v1"}, "direct push")
        ok, d = checker.check(self.work)
        self.assertFalse(ok)
        self.assertFalse(d["outputs"][READY]["contains_recordings_commit"])
        self.assertFalse(d["outputs"]["data/authoring"]["contains_recordings_commit"])
        r = subprocess.run([sys.executable, str(SCRIPTS / "check_publication_atomicity.py"), "--root", str(self.work)],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 1)
        self.assertIn("non_atomic_recording_publication", r.stderr)
        commit(self.work, {READY: "r1", VIDEO: "a1", BUNDLE: "b1"}, "ci fallback")
        self.assertTrue(checker.check(self.work)[0])

    def test_readiness_only_is_not_enough_when_bundle_exists(self):
        commit(self.work, {SRC: "v1"})
        commit(self.work, {READY: "r1"})
        self.assertFalse(checker.check(self.work)[0])

    def test_rev_argument_checks_an_older_revision(self):
        good = git(self.work, "rev-parse", "HEAD").stdout.strip()
        commit(self.work, {SRC: "v1"})
        self.assertTrue(checker.check(self.work, good)[0])
        self.assertFalse(checker.check(self.work, "HEAD")[0])

    def test_no_recordings_and_bad_rev(self):
        empty = self.tmp / "e"
        empty.mkdir()
        git(empty, "init", "-q")
        commit(empty, {"x": "1"})
        self.assertTrue(checker.check(empty)[0])
        self.assertEqual(checker.main(["--root", str(self.work), "--rev", "nope"]), 2)


class HookTests(Base):
    def push(self, ref="main", extra_env=None):
        env = {**ENV, **(extra_env or {})}
        return git(self.work, "push", "origin", f"HEAD:refs/heads/{ref}", env=env, check=False)

    def test_atomic_commit_allowed(self):
        commit(self.work, {SRC: "v1", READY: "r1", VIDEO: "a1", BUNDLE: "b1"})
        self.assertEqual(self.push().returncode, 0)

    def test_report_only_commit_needs_no_video_output(self):
        commit(self.work, {"recordings/matches/2026-27/m1/report.md": "x", READY: "r1", BUNDLE: "b1"})
        self.assertEqual(self.push().returncode, 0)

    def test_non_atomic_refused_and_origin_unchanged(self):
        before = git(self.origin, "rev-parse", "main").stdout
        commit(self.work, {SRC: "v1"})
        r = self.push()
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("refused", r.stderr)
        self.assertIn("not server-side enforcement", r.stderr)
        self.assertEqual(git(self.origin, "rev-parse", "main").stdout, before)

    def test_missing_one_output_refused_even_if_later_commit_fixes_it(self):
        commit(self.work, {SRC: "v1", READY: "r1", VIDEO: "a1"})  # no authoring bundle
        commit(self.work, {BUNDLE: "b1"})
        self.assertNotEqual(self.push().returncode, 0)

    def test_override_needs_reason_and_warns(self):
        commit(self.work, {SRC: "v1"})
        flag = {"HS11_ALLOW_NONATOMIC_RECORDING_PUSH": "1"}
        r = self.push(extra_env=flag)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("HS11_NONATOMIC_REASON", r.stderr)
        r = self.push(extra_env={**flag, "HS11_NONATOMIC_REASON": "legacy import repair"})
        self.assertEqual(r.returncode, 0)
        self.assertIn("WARNING", r.stderr)
        self.assertIn("legacy import repair", r.stderr)

    def test_non_main_branch_unaffected(self):
        commit(self.work, {SRC: "v1"})
        self.assertEqual(self.push("feature").returncode, 0)

    def test_unrelated_commit_to_main_allowed(self):
        commit(self.work, {"docs/x.md": "x"})
        self.assertEqual(self.push().returncode, 0)


if __name__ == "__main__":
    unittest.main()
