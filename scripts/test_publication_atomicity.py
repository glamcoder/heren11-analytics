"""Tests for scripts/check_publication_atomicity.py and the scripts/hooks/pre-push guard."""
import json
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
READY, VIDEO, BUNDLE = "data/readiness.json", "data/analytics/video/matches/m1.json", "data/authoring/2026-27/2026-W50.json"
README = "data/authoring/README.md"


def ready(n, usable=True, cutoff="2026-12-07"):
    """readiness.json text; revision n makes distinct bytes. usable=False: no league snapshot (bundle generator skips)."""
    snap = {"exists": usable, "path": "data/analytics/history/2026-27/2026-W50.json", "cutoff_exclusive": cutoff}
    return json.dumps({"report_week": "2026-W50", "snapshot": snap, "n": n, "checked_at": "2026-12-10T22:50:21+01:00"})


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
        commit(self.work, {SRC: "v0", READY: ready(0), VIDEO: "a0", BUNDLE: "b0", README: "x"}, "base")
        git(self.work, "push", "-q", "origin", "main")


class CheckerTests(Base):
    def test_atomic_commit_passes(self):
        commit(self.work, {SRC: "v1", READY: ready(1), VIDEO: "a1", BUNDLE: "b1"})
        ok, _ = checker.check(self.work)
        self.assertTrue(ok)

    def test_direct_push_is_non_atomic_then_fallback_commit_restores(self):
        commit(self.work, {SRC: "v1"}, "direct push")
        ok, d = checker.check(self.work)
        self.assertFalse(ok)
        self.assertFalse(d["outputs"][READY]["contains_recordings_tree"])
        self.assertFalse(d["outputs"][BUNDLE]["contains_recordings_tree"])
        r = subprocess.run([sys.executable, str(SCRIPTS / "check_publication_atomicity.py"), "--root", str(self.work)],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 1)
        self.assertIn("non_atomic_recording_publication", r.stderr)
        commit(self.work, {READY: ready(1), VIDEO: "a1", BUNDLE: "b1"}, "ci fallback")
        self.assertTrue(checker.check(self.work)[0])

    def test_readiness_only_is_not_enough_when_bundle_exists(self):
        commit(self.work, {SRC: "v1"})
        commit(self.work, {READY: ready(1)})
        self.assertFalse(checker.check(self.work)[0])

    def test_unrelated_authoring_file_does_not_satisfy_bundle_freshness(self):
        commit(self.work, {SRC: "v1"})
        commit(self.work, {READY: ready(1), README: "newer"})  # weekly bundle not regenerated
        ok, d = checker.check(self.work)
        self.assertFalse(ok)
        self.assertFalse(d["outputs"][BUNDLE]["contains_recordings_tree"])

    def test_no_usable_snapshot_checks_only_readiness(self):
        commit(self.work, {SRC: "v1", READY: ready(1, usable=False)})
        self.assertTrue(checker.check(self.work)[0])

    def test_merge_restoring_older_sources_is_non_atomic(self):
        git(self.work, "checkout", "-q", "-b", "feature")
        commit(self.work, {"docs/x.md": "doc"})
        git(self.work, "checkout", "-q", "main")
        commit(self.work, {SRC: "v1", READY: ready(1), VIDEO: "a1", BUNDLE: "b1"}, "B atomic")
        self.assertTrue(checker.check(self.work)[0])
        git(self.work, "merge", "-q", "--no-ff", "--no-commit", "feature")
        git(self.work, "checkout", "-q", "HEAD~0", "--", ".")  # keep B's tree for non-recording paths
        Path(self.work, SRC).write_text("v0")  # the merge restores the feature branch's older sources
        git(self.work, "add", SRC)
        git(self.work, "commit", "-q", "-m", "M")
        ok, _ = checker.check(self.work)
        self.assertFalse(ok)

    def test_snapshot_with_wrong_cutoff_means_generator_skips(self):
        commit(self.work, {SRC: "v1", READY: ready(1, cutoff="2026-12-08")})  # Tuesday: generator skips
        self.assertTrue(checker.check(self.work)[0])

    def test_deleting_the_final_export_is_non_atomic(self):
        git(self.work, "rm", "-q", "-r", "recordings")
        git(self.work, "commit", "-q", "-m", "delete exports")
        self.assertFalse(checker.check(self.work)[0])
        git(self.work, "rm", "-q", "-r", "recordings", check=False)
        commit(self.work, {READY: ready(1), VIDEO: "a1", BUNDLE: "b1"}, "regenerate")
        self.assertTrue(checker.check(self.work)[0])

    def test_deleting_export_and_readiness_with_bundle_left_is_non_atomic(self):
        git(self.work, "rm", "-q", "-r", "recordings", READY)
        git(self.work, "commit", "-q", "-m", "delete exports and readiness")
        self.assertFalse(checker.check(self.work)[0])

    def test_leftover_outputs_detected_from_a_subdirectory(self):
        import os
        git(self.work, "rm", "-q", "-r", "recordings", READY)
        git(self.work, "commit", "-q", "-m", "delete exports and readiness")
        sub = Path(self.work) / "sub"
        sub.mkdir()
        cwd = os.getcwd()
        try:
            os.chdir(sub)
            self.assertFalse(checker.check(str(sub))[0])
        finally:
            os.chdir(cwd)

    def test_merge_taking_second_parents_artifacts_is_non_atomic(self):
        other = "recordings/matches/2026-27/m2/rallies.csv"
        git(self.work, "checkout", "-q", "-b", "branch2")
        commit(self.work, {other: "x", READY: ready(2), BUNDLE: "b2"}, "atomic on branch2")
        git(self.work, "checkout", "-q", "main")
        commit(self.work, {SRC: "v1", READY: ready(1), BUNDLE: "b1"}, "atomic on main")
        git(self.work, "merge", "-q", "--no-ff", "--no-commit", "branch2", check=False)
        git(self.work, "checkout", "-q", "branch2", "--", READY, BUNDLE)  # take branch2's artifacts
        git(self.work, "add", "-A")
        git(self.work, "commit", "-q", "-m", "merge")
        ok, _ = checker.check(self.work)
        self.assertFalse(ok)

    def test_shallow_clone_is_refused(self):
        commit(self.work, {SRC: "v1"})
        git(self.work, "push", "-q", "--no-verify", "origin", "main")
        shallow = self.tmp / "shallow"
        git(self.tmp, "clone", "-q", "--depth", "1", f"file://{self.origin}", str(shallow))
        r = subprocess.run([sys.executable, str(SCRIPTS / "check_publication_atomicity.py"), "--root", str(shallow)],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 2)
        self.assertIn("shallow", r.stderr)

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
        commit(self.work, {SRC: "v1", READY: ready(1), VIDEO: "a1", BUNDLE: "b1"})
        self.assertEqual(self.push().returncode, 0)

    def test_report_only_commit_needs_no_video_output(self):
        commit(self.work, {"recordings/matches/2026-27/m1/report.md": "x", READY: ready(1), BUNDLE: "b1"})
        self.assertEqual(self.push().returncode, 0)

    def test_bundle_not_required_when_generator_would_skip(self):
        commit(self.work, {SRC: "v1", READY: ready(1, usable=False), VIDEO: "a1"})
        self.assertEqual(self.push().returncode, 0)

    def test_bundle_required_means_the_specific_weekly_file(self):
        commit(self.work, {SRC: "v1", READY: ready(1), VIDEO: "a1", README: "other"})
        self.assertNotEqual(self.push().returncode, 0)

    def test_creating_main_from_remote_feature_branch_is_checked(self):
        git(self.work, "checkout", "-q", "-b", "feature")
        commit(self.work, {SRC: "v1"})
        self.assertEqual(self.push("feature").returncode, 0)
        git(self.work, "fetch", "-q", "origin")
        git(self.work, "push", "-q", "origin", "--delete", "main", check=False)  # remote main absent
        git(self.work, "update-ref", "-d", "refs/remotes/origin/main", check=False)
        self.assertNotEqual(self.push("main").returncode, 0)

    def test_stale_tracking_ref_does_not_exempt_a_recreated_main(self):
        bad = commit(self.work, {SRC: "v1"})
        git(self.work, "push", "-q", "--no-verify", "origin", "main")
        git(self.origin, "update-ref", "-d", "refs/heads/main")  # main deleted on the server
        git(self.work, "update-ref", "refs/remotes/origin/main", bad)  # tracking ref left stale
        self.assertNotEqual(self.push("main").returncode, 0)

    def test_non_atomic_refused_and_origin_unchanged(self):
        before = git(self.origin, "rev-parse", "main").stdout
        commit(self.work, {SRC: "v1"})
        r = self.push()
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("refused", r.stderr)
        self.assertIn("not server-side enforcement", r.stderr)
        self.assertEqual(git(self.origin, "rev-parse", "main").stdout, before)

    def test_missing_one_output_refused_even_if_later_commit_fixes_it(self):
        commit(self.work, {SRC: "v1", READY: ready(1), VIDEO: "a1"})  # no authoring bundle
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
