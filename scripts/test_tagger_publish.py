import csv
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import authoring_bundle
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "apps/tagger"))
import tagger_publish as tp  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
SEASON, MATCH = "2026-27", "2017474"
TOKEN = "github_pat_TESTSECRET123"


def git(*args, cwd):
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=True).stdout.strip()


def without_ai_pretags(bare, sha, tmp):
    """A commit like sha but without AI pre-tag files: these tests are about people's tags only
    (AI pre-tags with high confidence would publish on their own)."""
    (tmp / "no-worktree").mkdir(exist_ok=True)  # update-index wants a work tree; it reads no files here
    env = {"GIT_INDEX_FILE": str(tmp / "index"), "GIT_DIR": str(bare), "GIT_WORK_TREE": str(tmp / "no-worktree"),
           "PATH": os.environ["PATH"],
           "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@x", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@x"}
    run = lambda *a: subprocess.run(["git", *a], env=env, capture_output=True, text=True, check=True).stdout.strip()
    run("read-tree", sha)
    paths = run("ls-files", "--", "recordings/ai-tags", "data/*/matches/*/ai-tags.jsonl").splitlines()
    if not paths:
        return sha
    run("update-index", "--force-remove", "--", *paths)
    return run("commit-tree", run("write-tree"), "-p", sha, "-m", "test: no AI pre-tags")


class FakeGitHub:
    def __init__(self, fail_posts=0):
        self.calls, self.prs, self.fail_posts = [], [], fail_posts

    def __call__(self, method, path, body=None):
        self.calls.append((method, path, body))
        if method == "GET":
            return list(self.prs)
        if self.fail_posts:
            self.fail_posts -= 1
            raise tp.PublishError("GitHub POST: 502 bad gateway")
        pr = {"html_url": f"https://github.example/pr/{len(self.prs) + 1}", "head": body["head"]}
        self.prs.append(pr)
        return pr


class PublishTest(unittest.TestCase):
    """The whole publish job against a local bare repository standing in for GitHub."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.origin = self.tmp / "origin.git"
        git("clone", "--quiet", "--bare", "--no-tags", str(REPO), str(self.origin), cwd=self.tmp)
        self.main_sha = without_ai_pretags(self.origin, git("rev-parse", "HEAD", cwd=REPO), self.tmp)
        git("update-ref", "refs/heads/main", self.main_sha, cwd=self.origin)
        self.live = Path(tempfile.mkdtemp(dir=self.tmp))
        self.work = self.live / "recordings/work" / MATCH / "tagging"
        self.work.mkdir(parents=True)
        self.api = FakeGitHub()
        self.pub = tp.Publisher(self.live, SEASON, TOKEN, "owner/repo", self.tmp / f"clone-{self.live.name}",
                                remote_url=str(self.origin), api=self.api,
                                env={"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "commit.gpgsign",
                                     "GIT_CONFIG_VALUE_0": "false"})

    def tag_one_rally(self, outcome="attack_error"):
        with (REPO / "data" / SEASON / "matches" / MATCH / "rallies.csv").open(encoding="utf-8") as fh:
            rows = list(csv.DictReader(fh))
        r = next(r for r in rows if r["winner"] == "us" and r["serving"] == "us")
        ev = {"type": "rally", "set": int(r["set"]), "rally": int(r["rally"]), "outcome": outcome,
              "player": None, "server": None, "reception": None, "t_serve": None, "t_end": None,
              "unsure": False, "by": "ZQ", "at": "2026-12-20T10:00:00.000001+00:00"}
        (self.work / "tags.jsonl").write_text(json.dumps(ev) + "\n")

    def test_publish_opens_pr_then_reports_nothing_new(self):
        self.tag_one_rally()
        st = self.pub.start(MATCH, "ZQ", background=False)
        self.assertEqual(st["state"], "done", st.get("error"))
        self.assertEqual(st["pr_url"], "https://github.example/pr/1")
        branch = f"refs/heads/tagger/{MATCH}"
        self.assertEqual(git("rev-parse", "main", cwd=self.origin), self.main_sha)  # base untouched
        self.assertEqual(git("log", "-1", "--format=%an", branch, cwd=self.origin), "HS11 tagger")
        files = git("diff", "--name-only", f"main...{branch}", cwd=self.origin).splitlines()
        base = f"data/{SEASON}/matches/{MATCH}/"
        self.assertIn(base + "rallies.csv", files)
        self.assertIn(base + "statistics.json", files)
        indexes = {f"data/analytics/video/{name}.json" for name in (
            "current", "coverage", "opponents", "reconciliation")}
        allowed = indexes | {"data/readiness.json"}
        self.assertIn("data/analytics/video/current.json", files)
        self.assertIn("data/readiness.json", files)
        params, _ = authoring_bundle.params_from_readiness(self.pub.workdir)
        if params is not None:
            bundle = authoring_bundle.bundle_path(params["season"], params["report_week"])
            self.assertIn(bundle, files)
            allowed.add(bundle)
        self.assertTrue(all(f.startswith(base) or f in allowed for f in files), files)
        self.assertEqual(git("status", "--porcelain", cwd=self.pub.workdir), "")
        check = self.pub.run_py("scripts/authoring_bundle.py", "--check-latest")
        self.assertEqual(check.returncode, 0, check.stderr)
        committed = git("show", branch, cwd=self.origin)
        self.assertNotIn(TOKEN, committed)
        self.assertNotIn('"by"', committed)  # tagger initials stay private
        post = [c for c in self.api.calls if c[0] == "POST"]
        self.assertEqual(post[0][2]["base"], "main")
        self.assertEqual(post[0][2]["head"], f"tagger/{MATCH}")

        again = self.pub.start(MATCH, "ZQ", background=False)
        self.assertEqual(again["state"], "done", again.get("error"))
        self.assertFalse(again["changed"])
        self.assertEqual(again["pr_url"], "https://github.example/pr/1")
        self.assertEqual(len([c for c in self.api.calls if c[0] == "POST"]), 1)

    def test_other_match_statistics_change_blocks_inconsistent_publish(self):
        self.tag_one_rally()
        original = self.pub.run_py

        def install_with_another_product_change(*args):
            result = original(*args)
            if args[:2] == (tp.HELPER, "install") and result.returncode == 0:
                other = next(path for path in self.pub.workdir.glob("data/*/matches/*/statistics.json")
                             if path.parent.name != MATCH)
                other.write_text(other.read_text() + "\n")
            return result

        self.pub.run_py = install_with_another_product_change
        before = git("for-each-ref", cwd=self.origin)
        st = self.pub.start(MATCH, None, background=False)
        self.assertEqual(st["state"], "failed")
        self.assertIn("regeneration changed files outside this match", st["error"])
        self.assertEqual(git("for-each-ref", cwd=self.origin), before)
        self.assertFalse(self.api.calls)

    def test_failed_pr_call_is_recovered_by_publishing_again(self):
        self.tag_one_rally()
        self.pub.api = self.api = FakeGitHub(fail_posts=1)
        first = self.pub.start(MATCH, None, background=False)
        self.assertEqual(first["state"], "failed")
        self.assertIn(f"tagger/{MATCH}", git("for-each-ref", "--format=%(refname)", cwd=self.origin))  # pushed
        again = self.pub.start(MATCH, None, background=False)
        self.assertEqual((again["state"], again["changed"]), ("done", False), again.get("error"))
        self.assertEqual(again["pr_url"], "https://github.example/pr/1")

    def test_tags_for_unknown_rallies_push_nothing(self):
        (self.work / "tags.jsonl").write_text(json.dumps(
            {"type": "rally", "set": 5, "rally": 999, "outcome": "kill", "player": 999}) + "\n")
        before = git("for-each-ref", cwd=self.origin)
        st = self.pub.start(MATCH, None, background=False)
        self.assertEqual((st["state"], st["changed"]), ("done", False))  # nothing applicable to publish...
        self.assertTrue(st["report"]["skipped"])                         # ...and the page says why
        self.assertEqual(git("for-each-ref", cwd=self.origin), before)  # nothing pushed
        self.assertFalse([c for c in self.api.calls if c[0] == "POST"])

    def test_no_tags_and_busy(self):
        self.assertEqual(self.pub.start(MATCH, None, background=False)["state"], "failed")
        self.pub._running = "2017479"
        with self.assertRaises(tp.PublishError):
            self.pub.start(MATCH, None, background=False)

    def test_token_scrubbed(self):
        import base64
        b64 = base64.b64encode(f"x-access-token:{TOKEN}".encode()).decode()
        self.assertNotIn("TESTSECRET", self.pub.scrub(f"fatal: {TOKEN} and {b64}"))


if __name__ == "__main__":
    unittest.main()
