import base64
import csv
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import authoring_bundle
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "apps/tagger"))
import tagger_publish as tp  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
SEASON, MATCH = "2026-27", "2017474"
TOKEN = "github_pat_TESTSECRET123"

_CONFIG = ("commit.gpgsign", "maintenance.auto", "receive.autogc")
GIT_ENV = {"GIT_CONFIG_COUNT": str(len(_CONFIG)), **{f"GIT_CONFIG_KEY_{i}": k for i, k in enumerate(_CONFIG)},
           **{f"GIT_CONFIG_VALUE_{i}": "false" for i in range(len(_CONFIG))}}


class GitError(AssertionError):
    pass


def git(*args, cwd):
    r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=False)
    if r.returncode:
        raise GitError(f"git {' '.join(args)}: {r.stderr.strip()}")
    return r.stdout.strip()


def without_ai_pretags(bare, sha, tmp):
    (tmp / "no-worktree").mkdir(exist_ok=True)
    env = {"GIT_INDEX_FILE": str(tmp / "index"), "GIT_DIR": str(bare), "GIT_WORK_TREE": str(tmp / "no-worktree"),
           "PATH": os.environ["PATH"],
           "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@x", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@x"}
    run = lambda *a: subprocess.run(["git", *a], env=env, capture_output=True, text=True, check=True).stdout.strip()
    run("read-tree", sha)
    paths = run("ls-files", "--", "recordings/ai-tags", "data/*/matches/*/ai-tags.jsonl",
                "data/*/matches/*/team-sheet.json", "data/*/matches/*/published-tags.json").splitlines()
    if not paths:
        return sha
    run("update-index", "--force-remove", "--", *paths)
    return run("commit-tree", run("write-tree"), "-p", sha, "-m", "test: no AI pre-tags")


class FakeGitHub:
    def __init__(self, fail_posts=0):
        self.calls, self.prs, self.fail_posts = [], [], fail_posts

    def __call__(self, method, path, body=None):
        self.calls.append((method, path, body))
        single = re.search(r"/pulls/(\d+)$", path)
        if single:
            pr = self.prs[int(single[1]) - 1]
            if method == "PATCH":
                pr.update(body)
            return dict(pr)
        if method == "GET":
            branch = path.split("head=owner:")[1]
            return [dict(pr) for pr in self.prs if pr["head"] == branch]
        if self.fail_posts:
            self.fail_posts -= 1
            raise tp.PublishError("GitHub POST: 502 bad gateway")
        n = len(self.prs) + 1
        pr = {"html_url": f"https://github.example/pr/{n}", "number": n, "state": "open",
              "head": body["head"], "title": body["title"], "body": body["body"]}
        self.prs.append(pr)
        return dict(pr)


class PublishUnitTest(unittest.TestCase):
    def test_token_scrubbed_and_busy_guard(self):
        with tempfile.TemporaryDirectory() as tmp:
            pub = tp.Publisher(Path(tmp), SEASON, TOKEN, "owner/repo", Path(tmp) / "clone",
                               remote_url="file:///none", api=FakeGitHub(), env=GIT_ENV)
            b64 = base64.b64encode(f"x-access-token:{TOKEN}".encode()).decode()
            self.assertNotIn("TESTSECRET", pub.scrub(f"fatal: {TOKEN} and {b64}"))
            pub.job = {"state": "running"}
            with self.assertRaises(tp.PublishError):
                pub.start(background=False)


class PublishTest(unittest.TestCase):
    FILES = f"data/{SEASON}/matches/{MATCH}/"

    @classmethod
    def setUpClass(cls):
        cls._tpl_dir = Path(tempfile.mkdtemp())
        cls._template = cls._tpl_dir / "origin.git"
        with mock.patch.dict(os.environ, GIT_ENV):
            git("clone", "--quiet", "--bare", "--no-tags", str(REPO), str(cls._template), cwd=cls._tpl_dir)
            for key in _CONFIG:
                git("config", key, "false", cwd=cls._template)
            cls._main_sha = without_ai_pretags(cls._template, git("rev-parse", "HEAD", cwd=REPO), cls._tpl_dir)
            git("update-ref", "refs/heads/main", cls._main_sha, cwd=cls._template)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls._tpl_dir, ignore_errors=True)

    def setUp(self):
        quiet = mock.patch.dict(os.environ, GIT_ENV)
        quiet.start()
        self.addCleanup(quiet.stop)
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.origin = self.tmp / "origin.git"
        shutil.copytree(self._template, self.origin, symlinks=True)
        self.main_sha = self._main_sha
        self.live = Path(tempfile.mkdtemp(dir=self.tmp))
        self.work = self.live / "recordings/work" / MATCH / "tagging"
        self.work.mkdir(parents=True)
        self.api = FakeGitHub()
        self.pub = tp.Publisher(self.live, SEASON, TOKEN, "owner/repo", self.tmp / f"clone-{self.live.name}",
                                remote_url=str(self.origin), api=self.api, env=GIT_ENV)

    def kills(self):
        with (REPO / self.FILES / "rallies.csv").open(encoding="utf-8") as fh:
            return {(int(r["set"]), int(r["rally"])): float(r["t_score_change"]) - 1
                    for r in csv.DictReader(fh) if r["winner"] == "us" and r["t_score_change"]}

    def tag(self, where, player, at, **kw):
        ev = {"type": "rally", "set": where[0], "rally": where[1], "outcome": "kill", "player": player,
              "server": None, "reception": None, "t_serve": None, "t_end": self.kills()[where], "unsure": False,
              "by": "ZQ", "at": f"2026-12-20T{at}:00.000001+00:00", **kw}
        with (self.work / "tags.jsonl").open("a") as fh:
            fh.write(json.dumps(ev) + "\n")

    def tag_one_rally(self, outcome="attack_error"):
        with (REPO / self.FILES / "rallies.csv").open(encoding="utf-8") as fh:
            r = next(r for r in csv.DictReader(fh) if r["winner"] == "us" and r["serving"] == "us")
        ev = {"type": "rally", "set": int(r["set"]), "rally": int(r["rally"]), "outcome": outcome,
              "player": None, "server": None, "reception": None, "t_serve": None, "t_end": None,
              "unsure": False, "by": "ZQ", "at": "2026-12-20T10:00:00.000001+00:00"}
        (self.work / "tags.jsonl").write_text(json.dumps(ev) + "\n")

    def send(self):
        st = self.pub.start("ZQ", background=False)
        self.assertEqual(st["state"], "done", st.get("error"))
        return st

    def attacker(self, ref, where):
        doc = json.loads(git("show", f"{ref}:{self.FILES}player-actions.json", cwd=self.origin))
        rec = next(r for r in doc["rallies"] if (r["set"], r["rally"]) == where)
        return next(a["actor"] for a in rec["actions"] if a["outcome"] == "kill")

    def merge(self, number):
        pr = self.api.prs[number - 1]
        tree = git("merge-tree", "--write-tree", "main", pr["head"], cwd=self.origin)
        sha = git("-c", "user.name=t", "-c", "user.email=t@x", "commit-tree", tree, "-p", "main", "-m", "squash",
                  cwd=self.origin)
        git("update-ref", "refs/heads/main", sha, cwd=self.origin)
        pr["state"] = "closed"

    def correct(self, branch, where, player, path=None, text=None):
        clone = Path(tempfile.mkdtemp(dir=self.tmp))
        git("clone", "--quiet", "--branch", branch, str(self.origin), str(clone), cwd=self.tmp)
        if path:
            (clone / path).write_text(text)
        else:
            f = clone / self.FILES / "player-actions.json"
            doc = json.loads(f.read_text(encoding="utf-8"))
            rec = next(r for r in doc["rallies"] if (r["set"], r["rally"]) == where)
            next(a for a in rec["actions"] if a["outcome"] == "kill")["actor"] = player
            f.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        git("-c", "user.name=t", "-c", "user.email=t@x", "-c", "commit.gpgsign=false", "commit", "--quiet", "-am",
            "correction", cwd=clone)
        git("push", "--quiet", "origin", branch, cwd=clone)

    def test_pr_lifecycle_privacy_corrections_and_guards(self):
        # Empty tags & unrostered shirt fail cleanly.
        st = self.pub.start(background=False)
        self.assertEqual((st["state"], st["kind"]), ("failed", "empty"))
        a, b, c = list(self.kills())[:3]
        self.tag(a, 999, "10:00")
        st = self.pub.start(background=False)
        self.assertEqual((st["state"], st["kind"]), ("failed", "tags"))
        self.assertIn("#999 is not on the DWF match roster", st["error"])
        (self.work / "tags.jsonl").unlink()

        # Unexpected change outside the match blocks publishing.
        self.tag(a, 121, "10:00")
        original = self.pub.run_py
        def mutate_other(*args):
            res = original(*args)
            if args[:2] == (tp.HELPER, "install") and res.returncode == 0:
                other = next(p for p in self.pub.workdir.glob("data/*/matches/*/statistics.json") if p.parent.name != MATCH)
                other.write_text(other.read_text() + "\n")
            return res
        before = git("for-each-ref", cwd=self.origin)
        with mock.patch.object(self.pub, "run_py", mutate_other):
            st = self.pub.start(background=False)
        self.assertEqual(st["state"], "failed")
        self.assertIn("regeneration changed files outside the sent matches", st["error"])
        self.assertEqual(git("for-each-ref", cwd=self.origin), before)

        # Opens PR with lineups, scrubs secrets/author emails, and stays idempotent.
        six = {"type": "lineup", "set": 1, "zones": [63, 102, 117, 121, 54, 112], "setter": 102, "libero": 200, "libero_for": 63,
               "first_server": "them", "video_id": "part1", "time": 672.24, "by": "x@y.example", "at": "2026-12-27T10:01:00+00:00"}
        change = {"type": "sub", "id": "s1", "set": 1, "before_rally": 10, "out": 54, "in": 262, "by": "x@y.example", "at": "2026-12-27T10:02:00+00:00"}
        with (self.work / "tags.jsonl").open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(six) + "\n" + json.dumps(change) + "\n")
        st = self.send()
        self.assertEqual(st["pr_url"], "https://github.example/pr/1")
        branch = "refs/heads/tagger/tags"
        self.assertEqual(git("rev-parse", "main", cwd=self.origin), self.main_sha)
        files = git("diff", "--name-only", f"main...{branch}", cwd=self.origin).splitlines()
        allowed = {f"data/analytics/video/{n}.json" for n in ("current", "coverage", "opponents", "reconciliation")} | {"data/readiness.json"}
        params, _ = authoring_bundle.params_from_readiness(self.pub.workdir)
        if params is not None:
            allowed.add(authoring_bundle.bundle_path(params["season"], params["report_week"]))
        self.assertTrue(all(f.startswith(self.FILES) or f in allowed for f in files), files)
        self.assertEqual(self.pub.run_py("scripts/authoring_bundle.py", "--check-latest").returncode, 0)
        sheet = json.loads(git("show", f"tagger/tags:{self.FILES}team-sheet.json", cwd=self.origin))["sets"]
        self.assertEqual([(x["out"], x["in"]) for x in sheet["1"]["substitutions"]], [(54, 262)])
        committed = git("show", branch, cwd=self.origin)
        for secret in (TOKEN, '"by"', "y.example"):
            self.assertNotIn(secret, committed)
        again = self.pub.start("ZQ", background=False)
        self.assertEqual((again["state"], again["changed"]), ("done", False))
        self.assertEqual(len([x for x in self.api.calls if x[0] == "POST"]), 1)

        # After merge, a new PR keeps reviewer corrections on main and reports deliberate overrides.
        self.merge(1)
        self.correct("main", a, 54)
        self.tag(b, 117, "11:00")
        self.assertEqual(self.send()["pr_url"], "https://github.example/pr/2")
        self.assertEqual((self.attacker("tagger/tags-2", a), self.attacker("tagger/tags-2", b)), (54, 117))
        self.assertNotIn("#54", self.api.prs[1]["body"])
        self.merge(2)
        self.tag(a, 121, "12:00")
        self.send()
        self.assertEqual(self.attacker("tagger/tags-3", a), 121)
        self.assertIn(f"- Set {a[0]}, rally {a[1]}: deciding player #54 → #121", self.api.prs[2]["body"])
        self.api.prs[2]["state"] = "closed"
        self.tag(c, 63, "13:00")
        self.send()
        self.assertEqual(self.attacker("tagger/tags-4", a), 121)

    def test_conflict_free_update_and_merge_race(self):
        a, b, c = list(self.kills())[:3]
        self.tag(a, 121, "10:00")
        self.tag(b, 117, "10:01")
        self.send()
        branch = "tagger/tags"
        self.correct(branch, b, 63)
        self.api.prs[0]["body"] = "Reviewer's note\n\n" + self.api.prs[0]["body"] + "\n\nAfter"
        doc = json.loads(git("show", f"{branch}:{self.FILES}player-actions.json", cwd=self.origin))
        rec = next(r for r in doc["rallies"] if (r["set"], r["rally"]) == a)
        rec["actions"][-1]["actor"] = 54
        base = json.loads(git("show", f"main:{self.FILES}player-actions.json", cwd=self.origin))
        base["rallies"] = sorted([r for r in base["rallies"] if (r["set"], r["rally"]) != a] + [rec],
                                 key=lambda r: (r["set"], r["rally"]))
        self.correct("main", None, None, self.FILES + "player-actions.json",
                     json.dumps(base, ensure_ascii=False, indent=2) + "\n")
        before = git("rev-parse", branch, cwd=self.origin)
        self.tag(c, 277, "11:00")
        self.assertEqual(self.send()["pr_url"], "https://github.example/pr/1")
        self.assertEqual([self.attacker(branch, x) for x in (a, b, c)], [54, 63, 277])
        self.assertEqual(git("log", "-1", "--format=%P", branch, cwd=self.origin).split(),
                         [before, git("rev-parse", "main", cwd=self.origin)])
        body = self.api.prs[0]["body"]
        self.assertTrue(body.startswith("Reviewer's note") and body.endswith("After"))
        self.assertEqual(body.count(tp.BODY_START), 1)

        # Unrelated hand edit on open PR branch is never dropped.
        self.correct(branch, None, None, "README.md", "a change made by hand\n")
        before_refs = git("for-each-ref", cwd=self.origin)
        st = self.pub.start(background=False)
        self.assertEqual((st["state"], st["kind"]), ("failed", None))
        self.assertIn("README.md", st["error"])
        self.assertEqual(git("for-each-ref", cwd=self.origin), before_refs)

        # Merge during publish starts a fresh PR instead of pushing to closed branch.
        self.merge(1)
        self.tag(a, 117, "12:00")
        self.send()
        real = self.pub._commit
        def merged_meanwhile(*args):
            self.pub._commit = real
            self.merge(2)
            return real(*args)
        self.pub._commit = merged_meanwhile
        self.tag(c, 277, "13:00")
        st = self.send()
        self.assertEqual((st["pr_url"], self.attacker("tagger/tags-3", c)), ("https://github.example/pr/3", 277))

    def test_every_match_in_one_pull_request(self):
        other = "2017479"
        def tag_other(player, at):
            folder = f"data/{SEASON}/matches/{other}/"
            with (REPO / folder / "rallies.csv").open(encoding="utf-8") as fh:
                row = next(r for r in csv.DictReader(fh) if r["winner"] == "us" and r["t_score_change"])
            tags = self.live / "recordings/work" / other / "tagging"
            tags.mkdir(parents=True, exist_ok=True)
            with (tags / "tags.jsonl").open("a") as fh:
                fh.write(json.dumps({"type": "rally", "set": int(row["set"]), "rally": int(row["rally"]), "outcome": "kill",
                                     "player": player, "server": None, "reception": None, "t_serve": None,
                                     "t_end": float(row["t_score_change"]) - 1, "unsure": False, "by": "ZQ",
                                     "at": f"2026-12-20T{at}:00.000001+00:00"}) + "\n")
            return folder

        # A match with a wrong tag is left out; the other one is still sent.
        a, b = list(self.kills())[:2]
        self.tag(a, 121, "10:00")
        folder = tag_other(999, "10:00")
        st = self.send()
        self.assertEqual((len(st["matches"]), [(m["match_id"], m["kind"]) for m in st["failed"]]), (1, [(other, "tags")]))
        held = lambda: git("diff", "--name-only", "main...tagger/tags", cwd=self.origin)
        self.assertNotIn(folder, held())

        # Once fixed it joins the same pull request, which keeps the first match.
        tag_other(121, "11:00")
        st = self.send()
        self.assertEqual((st["pr_url"], len(st["matches"]), st["failed"]), ("https://github.example/pr/1", 1, []))
        self.assertIn(folder, held())
        self.assertIn(self.FILES, held())
        self.assertEqual(self.attacker("tagger/tags", a), 121)
        pr = self.api.prs[0]
        self.assertEqual((len(self.api.prs), pr["title"]), (1, f"Tags: 2 matches ({other}, {MATCH})"))
        self.assertTrue(f"({other})\n" in pr["body"] and f"({MATCH})\n" in pr["body"])
        self.assertEqual(self.pub.run_py("scripts/authoring_bundle.py", "--check-latest").returncode, 0)
        self.assertFalse(self.send()["changed"])

        # A match already in the pull request can't be left out of it: nothing is sent, and it is named.
        self.tag(b, 117, "12:00")
        tag_other(999, "12:00")
        before = git("rev-parse", "tagger/tags", cwd=self.origin)
        st = self.pub.start(background=False)
        self.assertEqual((st["state"], st["kind"]), ("failed", "tags"))
        self.assertIn("2026-12-04", st["error"])
        self.assertEqual(git("rev-parse", "tagger/tags", cwd=self.origin), before)


if __name__ == "__main__":
    unittest.main()
