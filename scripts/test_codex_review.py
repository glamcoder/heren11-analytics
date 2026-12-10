import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "agent"))
import codex_review as cr  # noqa: E402

GOOD = {
    "verdict": "comment",
    "summary": "Looks fine.",
    "findings": [
        {"severity": "nit", "category": "style", "file": "a.txt", "line": None,
         "title": "Nit", "rationale": "r | pipe", "reproduction": "n/a"},
        {"severity": "high", "category": "bug", "file": "a.txt", "line": 3,
         "title": "Bad", "rationale": "because", "reproduction": "run it"},
    ],
    "checks_performed": ["read diff"],
    "limitations": ["tests not run"],
}

FAKE = r'''#!/usr/bin/env python3
import json, os, sys, time
cfg = json.load(open(os.environ["FAKE_CFG"]))
argv = sys.argv[1:]
rec = {"argv": argv, "cwd": os.getcwd(), "stdin": sys.stdin.read()}
_pk = os.path.join(os.getcwd(), ".codex-review")
if os.path.isdir(_pk):
    rec["diff"] = open(os.path.join(_pk, "diff.patch")).read()
    rec["meta"] = json.load(open(os.path.join(_pk, "meta.json")))
if "--version" in argv:
    print("codex-cli 0.0.0-fake"); sys.exit(0)
json.dump(rec, open(cfg["record"], "w"))
mode = cfg["mode"]
out = argv[argv.index("-o") + 1]
if mode == "sleep":
    time.sleep(60)
elif mode == "fail":
    sys.stderr.write("boom"); sys.exit(1)
elif mode == "badjson":
    open(out, "w").write("not json")
elif mode == "ok":
    open(out, "w").write(json.dumps(cfg["payload"]))
'''


class ReviewTests(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.addCleanup(self.td.cleanup)
        root = Path(self.td.name).resolve()
        self.repo = root / "repo"
        self.repo.mkdir()
        self.work = root / "work"
        self.work.mkdir()
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.email", "t@example.com")
        self.git("config", "user.name", "t")
        (self.repo / "a.txt").write_text("one\n")
        self.git("add", ".")
        self.git("commit", "-q", "-m", "base")
        self.base = self.git("rev-parse", "HEAD")
        (self.repo / "a.txt").write_text("one\ntwo\n")
        self.git("commit", "-qam", "change")
        self.head = self.git("rev-parse", "HEAD")
        self.brief = self.work / "brief.md"
        self.brief.write_text("# brief\n")
        self.fake = self.work / "fake_codex.py"
        self.fake.write_text(FAKE)
        self.fake.chmod(0o755)
        self.record = self.work / "record.json"
        self.out = self.work / "out"

    def git(self, *args):
        return subprocess.run(["git", "-C", str(self.repo), *args], check=True,
                              capture_output=True, text=True).stdout.strip()

    def run_review(self, mode="ok", payload=None, extra=(), head=None, out=None):
        cfg = self.work / "cfg.json"
        cfg.write_text(json.dumps({"mode": mode, "payload": payload or GOOD,
                                   "record": str(self.record)}))
        os.environ["FAKE_CFG"] = str(cfg)
        self.addCleanup(os.environ.pop, "FAKE_CFG", None)
        args = ["--base", self.base, "--head", head or self.head, "--brief", str(self.brief),
                "--out", str(out or self.out), "--codex-bin", str(self.fake),
                "--repo", str(self.repo), *extra]
        with contextlib.redirect_stdout(io.StringIO()):
            return cr.main(args)

    def review_json(self):
        return json.loads((self.out / "review.json").read_text())

    def worktrees(self):
        return self.git("worktree", "list").splitlines()

    def test_ok_path(self):
        self.assertEqual(self.run_review(), 0)
        j = self.review_json()
        self.assertEqual(j["status"], "ok")
        self.assertEqual(j["model"], "gpt-6.2-sol")
        self.assertEqual(j["codex_version"], "codex-cli 0.0.0-fake")
        self.assertEqual(j["head"], self.head)
        self.assertEqual(cr.validate_review(j["review"]), [])
        md = (self.out / "review.md").read_text()
        self.assertIn("Verdict: comment", md)
        self.assertLess(md.index("| high |"), md.index("| nit |"))
        self.assertIn("`a.txt:3`", md)
        self.assertIn("r \\| pipe", md)
        self.assertIn("Reviewer ran read-only; it did not edit, commit or merge", md)
        self.assertEqual(len(self.worktrees()), 1)

    def test_argv_and_stdin(self):
        self.run_review()
        rec = json.loads(self.record.read_text())
        argv = rec["argv"]
        self.assertEqual(argv[0], "exec")
        for flag in ("--ephemeral", "--ignore-user-config"):
            self.assertIn(flag, argv)
        self.assertEqual(argv[argv.index("--sandbox") + 1], "read-only")
        self.assertEqual(argv[argv.index("-c") + 1], "model_reasoning_effort=high")
        self.assertTrue(argv[argv.index("--output-schema") + 1].endswith("codex_review_schema.json"))
        joined = " ".join(argv)
        for bad in ("danger", "full-auto", "bypass", "workspace-write", "--yolo"):
            self.assertNotIn(bad, joined)
        self.assertEqual(rec["stdin"], "")
        self.assertEqual(Path(argv[argv.index("--cd") + 1]).name, "wt")

    def test_timeout(self):
        self.assertEqual(self.run_review("sleep", extra=["--timeout", "1"]), 3)
        self.assertEqual(self.review_json()["status"], "timeout")
        self.assertEqual(len(self.worktrees()), 1)

    def test_codex_error(self):
        self.assertEqual(self.run_review("fail"), 4)
        j = self.review_json()
        self.assertEqual(j["status"], "codex_error")
        self.assertIn("boom", j["diagnostics"])
        self.assertNotIn("boom", (self.out / "review.md").read_text())

    def test_invalid_json(self):
        self.assertEqual(self.run_review("badjson"), 4)
        self.assertEqual(self.review_json()["status"], "invalid_output")
        self.assertEqual(len(self.worktrees()), 1)

    def test_schema_violation(self):
        bad = json.loads(json.dumps(GOOD))
        bad["findings"][0]["severity"] = "critical"
        self.assertEqual(self.run_review(payload=bad), 4)
        self.assertEqual(self.review_json()["status"], "invalid_output")

    def test_extra_key_rejected(self):
        bad = dict(GOOD, extra=1)
        self.assertNotEqual(cr.validate_review(bad), [])

    def test_exclude_path_leaves_file_out_of_packet(self):
        (self.repo / "secret.md").write_text("removed-content\n")
        (self.repo / "keep.txt").write_text("kept\n")
        self.git("add", ".")
        self.git("commit", "-qm", "two files")
        head = self.git("rev-parse", "HEAD")
        self.assertEqual(self.run_review(head=head, extra=["--exclude-path", "secret.md"]), 0)
        rec = json.loads(self.record.read_text())
        self.assertNotIn("secret.md", rec["diff"])
        self.assertNotIn("removed-content", rec["diff"])
        self.assertIn("keep.txt", rec["diff"])
        self.assertEqual(rec["meta"]["excluded_from_diff"], ["secret.md"])
        self.assertIn("secret.md", (self.out / "review.md").read_text())

    def test_diff_too_large(self):
        self.assertEqual(self.run_review(extra=["--max-diff-bytes", "10"]), 2)
        self.assertEqual(self.review_json()["status"], "refused")
        self.assertFalse(self.record.exists())

    def test_private_path_refused(self):
        (self.repo / "recordings" / "video").mkdir(parents=True)
        (self.repo / "recordings" / "video" / "x.txt").write_text("x")
        self.git("add", "-f", ".")
        self.git("commit", "-qm", "private")
        self.assertEqual(self.run_review(head=self.git("rev-parse", "HEAD")), 2)
        self.assertFalse(self.record.exists())
        self.assertTrue(cr.is_private("recordings/shots/a.PNG"))
        self.assertTrue(cr.is_private("sub/team-profile.local.md"))
        self.assertFalse(cr.is_private("docs/a.png"))

    def test_round_3_rejected(self):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as cm:
            self.run_review(extra=["--round", "3"])
        self.assertEqual(cm.exception.code, 2)

    def test_effort_ultra_refused(self):
        self.assertEqual(self.run_review(extra=["--effort", "ultra"]), 2)
        self.assertFalse(self.record.exists())

    def test_out_inside_repo_refused(self):
        inside = self.repo / "out"
        self.assertEqual(self.run_review(out=inside), 2)
        self.assertFalse(inside.exists())

    def test_head_not_descendant(self):
        # base is ancestor of head; swapping makes the diff empty -> refused
        args = ["--base", self.head, "--head", self.base, "--brief", str(self.brief),
                "--out", str(self.out), "--codex-bin", str(self.fake), "--repo", str(self.repo)]
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cr.main(args), 2)


if __name__ == "__main__":
    unittest.main()
