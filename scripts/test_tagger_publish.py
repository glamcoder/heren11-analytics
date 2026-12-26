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


# No signing, and no repack in the background: it breaks a clone made meanwhile, and writes to folders being deleted.
_CONFIG = ("commit.gpgsign", "maintenance.auto", "receive.autogc")
GIT_ENV = {"GIT_CONFIG_COUNT": str(len(_CONFIG)), **{f"GIT_CONFIG_KEY_{i}": k for i, k in enumerate(_CONFIG)},
           **{f"GIT_CONFIG_VALUE_{i}": "false" for i in range(len(_CONFIG))}}


class GitError(AssertionError):
    """A git command of the test itself failed; says what git said."""


def git(*args, cwd):
    r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=False)
    if r.returncode:
        raise GitError(f"git {' '.join(args)}: {r.stderr.strip()}")
    return r.stdout.strip()


def without_ai_pretags(bare, sha, tmp):
    """A commit like sha but without AI pre-tag files, team sheets and records of published tags: these tests
    are about people's tags only (AI pre-tags with high confidence and team sheets would publish on their own),
    and start from a match no tag was published for."""
    (tmp / "no-worktree").mkdir(exist_ok=True)  # update-index wants a work tree; it reads no files here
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
              "head": body["head"], "body": body["body"]}
        self.prs.append(pr)
        return dict(pr)


class PublishTest(unittest.TestCase):
    """The whole publish job against a local bare repository standing in for GitHub."""

    def setUp(self):
        quiet = mock.patch.dict(os.environ, GIT_ENV)
        quiet.start()
        self.addCleanup(quiet.stop)
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.origin = self.tmp / "origin.git"
        git("clone", "--quiet", "--bare", "--no-tags", str(REPO), str(self.origin), cwd=self.tmp)
        for key in _CONFIG:  # a push does not hand the settings above to the repository it goes to
            git("config", key, "false", cwd=self.origin)
        self.main_sha = without_ai_pretags(self.origin, git("rev-parse", "HEAD", cwd=REPO), self.tmp)
        git("update-ref", "refs/heads/main", self.main_sha, cwd=self.origin)
        self.live = Path(tempfile.mkdtemp(dir=self.tmp))
        self.work = self.live / "recordings/work" / MATCH / "tagging"
        self.work.mkdir(parents=True)
        self.api = FakeGitHub()
        self.pub = tp.Publisher(self.live, SEASON, TOKEN, "owner/repo", self.tmp / f"clone-{self.live.name}",
                                remote_url=str(self.origin), api=self.api,
                                env=GIT_ENV)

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
        self.assertIn(base + "published-tags.json", files)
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
        self.assertFalse([c for c in self.api.calls if c[0] != "GET"])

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

    def test_line_up_and_substitutions_are_sent(self):
        log = self.work / "tags.jsonl"
        six = {"type": "lineup", "set": 1, "zones": [63, 102, 117, 121, 54, 112], "setter": 102, "libero": 200, "libero_for": 63,
               "first_server": "them", "video_id": "part1", "time": 672.24, "by": "x@y.example", "at": "2026-12-27T10:01:00+00:00"}
        change = {"type": "sub", "id": "s1", "set": 1, "before_rally": 10, "out": 54, "in": 262, "by": "x@y.example", "at": "2026-12-27T10:02:00+00:00"}
        path = f"data/{SEASON}/matches/{MATCH}/team-sheet.json"
        sheet = lambda: json.loads(git("show", f"tagger/{MATCH}:{path}", cwd=self.origin))["sets"]
        log.write_text(json.dumps(six) + "\n", encoding="utf-8")
        self.assertEqual(self.pub.start(MATCH, None, background=False).get("changed"), True, self.pub.status(MATCH))
        self.assertEqual(sheet()["1"]["substitutions"], [])
        self.assertIn("Line-ups and substitutions updated: set 1", self.api.prs[0]["body"])
        # Entered after the pull request was opened: the substitution alone is new.
        with log.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(change) + "\n")
        self.assertEqual(self.pub.start(MATCH, None, background=False).get("changed"), True, self.pub.status(MATCH))
        self.assertEqual([(x["out"], x["in"]) for x in sheet()["1"]["substitutions"]], [(54, 262)])
        self.assertEqual(self.pub.start(MATCH, None, background=False).get("changed"), False)
        self.assertEqual(len(self.api.prs), 1)
        self.assertNotIn("y.example", git("show", f"tagger/{MATCH}", cwd=self.origin))

    # ---------------------------------------- several rounds, and edits outside the tagger
    FILES = f"data/{SEASON}/matches/{MATCH}/"

    def kills(self):
        """{(set, rally): end time} of rallies we won: a kill by one of our players fits them all."""
        with (REPO / self.FILES / "rallies.csv").open(encoding="utf-8") as fh:
            return {(int(r["set"]), int(r["rally"])): float(r["t_score_change"]) - 1
                    for r in csv.DictReader(fh) if r["winner"] == "us" and r["t_score_change"]}

    def tag(self, where, player, at, **kw):
        ev = {"type": "rally", "set": where[0], "rally": where[1], "outcome": "kill", "player": player,
              "server": None, "reception": None, "t_serve": None, "t_end": self.kills()[where], "unsure": False,
              "by": "ZQ", "at": f"2026-12-20T{at}:00.000001+00:00", **kw}
        with (self.work / "tags.jsonl").open("a") as fh:
            fh.write(json.dumps(ev) + "\n")

    def send(self):
        st = self.pub.start(MATCH, "ZQ", background=False)
        self.assertEqual(st["state"], "done", st.get("error"))
        return st

    def attacker(self, ref, where):
        doc = json.loads(git("show", f"{ref}:{self.FILES}player-actions.json", cwd=self.origin))
        rec = next(r for r in doc["rallies"] if (r["set"], r["rally"]) == where)
        return next(a["actor"] for a in rec["actions"] if a["outcome"] == "kill")

    def merge(self, number):
        """Squash-merge a pull request, leaving its branch behind."""
        pr = self.api.prs[number - 1]
        tree = git("merge-tree", "--write-tree", "main", pr["head"], cwd=self.origin)  # fails on a conflict
        sha = git("-c", "user.name=t", "-c", "user.email=t@x", "commit-tree", tree, "-p", "main", "-m", "squash",
                  cwd=self.origin)
        git("update-ref", "refs/heads/main", sha, cwd=self.origin)
        pr["state"] = "closed"

    def correct(self, branch, where, player, path=None, text=None):
        """Someone edits a branch outside the tagger: a rally's attacker, or any file."""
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

    def test_after_a_merge_a_new_pull_request_keeps_corrections(self):
        a, b, c = list(self.kills())[:3]
        self.tag(a, 121, "10:00")
        self.send()
        self.merge(1)
        self.correct("main", a, 54)  # the merged branch now conflicts with main
        self.tag(b, 117, "11:00")
        st = self.send()
        self.assertEqual(st["pr_url"], "https://github.example/pr/2")
        new = f"tagger/{MATCH}-2"
        self.assertEqual(self.api.prs[1]["head"], new)
        self.assertEqual((self.attacker(new, a), self.attacker(new, b)), (54, 117))
        self.assertNotIn("#54", self.api.prs[1]["body"])  # the correction isn't touched, so not listed
        self.merge(2)
        # Tagging the corrected rally again is a new decision: it is sent, and the reviewer sees it.
        self.tag(a, 121, "12:00")
        self.send()
        self.assertEqual(self.attacker(f"tagger/{MATCH}-3", a), 121)
        self.assertIn(f"- Set {a[0]}, rally {a[1]}: deciding player #54 → #121", self.api.prs[2]["body"])
        # Rejected: closed without merging. The tags were never published, so they are sent again.
        self.api.prs[2]["state"] = "closed"
        self.tag(c, 63, "13:00")
        self.send()
        self.assertEqual(self.attacker(f"tagger/{MATCH}-4", a), 121)

    def test_saving_a_rally_again_unchanged_does_not_undo_a_later_correction(self):
        a = next(iter(self.kills()))
        self.tag(a, 121, "10:00")
        self.send()
        self.merge(1)
        self.tag(a, 121, "11:00")  # the same values, saved again
        self.assertTrue(self.send()["changed"])
        self.merge(2)
        self.correct("main", a, 54)
        self.assertFalse(self.send()["changed"])
        self.assertEqual(len(self.api.prs), 2)

    def test_open_pull_request_is_updated_without_a_merge_conflict(self):
        a, b, c = list(self.kills())[:3]
        self.tag(a, 121, "10:00")
        self.tag(b, 117, "10:01")
        self.send()
        branch = f"tagger/{MATCH}"
        self.correct(branch, b, 63)      # a fix made while reviewing the pull request
        self.api.prs[0]["body"] = "Reviewer's note\n\n" + self.api.prs[0]["body"] + "\n\nAfter"
        # main gets another value for the same rally: the pull request can no longer be merged.
        doc = json.loads(git("show", f"{branch}:{self.FILES}player-actions.json", cwd=self.origin))
        rec = next(r for r in doc["rallies"] if (r["set"], r["rally"]) == a)
        rec["actions"][-1]["actor"] = 54
        base = json.loads(git("show", f"main:{self.FILES}player-actions.json", cwd=self.origin))
        base["rallies"] = sorted([r for r in base["rallies"] if (r["set"], r["rally"]) != a] + [rec],
                                 key=lambda r: (r["set"], r["rally"]))
        self.correct("main", None, None, self.FILES + "player-actions.json",
                     json.dumps(base, ensure_ascii=False, indent=2) + "\n")
        with self.assertRaises(GitError):
            git("merge-tree", "--write-tree", "main", branch, cwd=self.origin)
        before = git("rev-parse", branch, cwd=self.origin)

        self.tag(c, 277, "11:00")
        self.assertEqual(self.send()["pr_url"], "https://github.example/pr/1")
        self.assertEqual([self.attacker(branch, x) for x in (a, b, c)], [54, 63, 277])
        parents = git("log", "-1", "--format=%P", branch, cwd=self.origin).split()
        self.assertEqual(parents, [before, git("rev-parse", "main", cwd=self.origin)])
        body = self.api.prs[0]["body"]
        self.assertTrue(body.startswith("Reviewer's note") and body.endswith("After"), body)
        self.assertEqual(body.count(tp.BODY_START), 1)
        self.assertFalse(self.send()["changed"])  # and the corrections survive another round
        self.merge(1)
        self.assertEqual([self.attacker("main", x) for x in (a, b, c)], [54, 63, 277])
        self.assertFalse(self.send()["changed"])

    def test_a_merge_during_publishing_starts_a_new_pull_request(self):
        a, b = list(self.kills())[:2]
        self.tag(a, 121, "10:00")
        self.send()
        self.tag(b, 117, "11:00")
        real = self.pub._commit

        def merged_meanwhile(*args):
            self.pub._commit = real
            self.merge(1)
            return real(*args)

        self.pub._commit = merged_meanwhile
        st = self.send()
        self.assertEqual(st["pr_url"], "https://github.example/pr/2")
        self.assertEqual(self.attacker(f"tagger/{MATCH}-2", b), 117)

    def test_other_work_on_the_pull_request_is_never_dropped(self):
        a, b = list(self.kills())[:2]
        self.tag(a, 121, "10:00")
        self.send()
        self.correct(f"tagger/{MATCH}", None, None, "README.md", "a change made by hand\n")
        self.tag(b, 117, "11:00")
        before = git("for-each-ref", cwd=self.origin)
        st = self.pub.start(MATCH, None, background=False)
        self.assertEqual((st["state"], st["kind"]), ("failed", None))
        self.assertIn("README.md", st["error"])
        self.assertEqual(git("for-each-ref", cwd=self.origin), before)

    def test_a_tag_that_needs_a_fix_is_the_taggers_to_solve(self):
        self.tag(next(iter(self.kills())), 999, "10:00")
        st = self.pub.start(MATCH, None, background=False)
        self.assertEqual((st["state"], st["kind"]), ("failed", "tags"))
        self.assertIn("#999 is not on the DWF match roster", st["error"])

    def test_no_tags_and_busy(self):
        st = self.pub.start(MATCH, None, background=False)
        self.assertEqual((st["state"], st["kind"]), ("failed", "empty"))
        self.pub._running = "2017479"
        with self.assertRaises(tp.PublishError):
            self.pub.start(MATCH, None, background=False)

    def test_token_scrubbed(self):
        import base64
        b64 = base64.b64encode(f"x-access-token:{TOKEN}".encode()).decode()
        self.assertNotIn("TESTSECRET", self.pub.scrub(f"fatal: {TOKEN} and {b64}"))


if __name__ == "__main__":
    unittest.main()
