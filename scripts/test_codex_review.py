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
if argv[:2] == ["login", "status"]:
    m = cfg.get("auth", "chatgpt")
    if m == "chatgpt":
        print("Logged in using ChatGPT"); sys.exit(0)
    if m == "apikey":
        print("Logged in using an API key - sk-...abcd"); sys.exit(0)
    sys.stderr.write("Not logged in"); sys.exit(1)
rec = {"argv": argv, "cwd": os.getcwd(), "stdin": sys.stdin.read()}
_pk = os.path.join(os.getcwd(), ".codex-review")
if os.path.isdir(_pk):
    rec["diff"] = open(os.path.join(_pk, "diff.patch")).read()
    rec["meta"] = json.load(open(os.path.join(_pk, "meta.json")))
if "--version" in argv:
    print("codex-cli 0.0.0-fake"); sys.exit(0)
rec["pid"] = os.getpid()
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

    def run_review(self, mode="ok", payload=None, extra=(), head=None, out=None, auth="chatgpt",
                   base=None, codex_bin=None):
        cfg = self.work / "cfg.json"
        cfg.write_text(json.dumps({"mode": mode, "payload": payload or GOOD,
                                   "record": str(self.record), "auth": auth}))
        os.environ["FAKE_CFG"] = str(cfg)
        self.addCleanup(os.environ.pop, "FAKE_CFG", None)
        args = ["--base", base or self.base, "--head", head or self.head, "--brief", str(self.brief),
                "--out", str(out or self.out), "--codex-bin", str(codex_bin or self.fake),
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

    def commit_files(self, files, remove=()):
        for rel, text in files.items():
            f = self.repo / rel
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(text)
        for rel in remove:
            self.git("rm", "-q", rel)
        self.git("add", "-f", ".")
        self.git("commit", "-qm", "c")
        return self.git("rev-parse", "HEAD")

    def test_private_gate_extended(self):
        for p in ("recordings/analysis/a.md", "recordings/reports/r.html", "recordings/x/a.JPEG",
                  "recordings/a/b.WebM", "recordings/c.heic", "recordings/c.m4a", "recordings/c.gif",
                  "recordings/c.mkv", "recordings/Video/z.txt", ".private/k", "recordings/work"):
            self.assertTrue(cr.is_private(p), p)
        for p in ("docs/x.png", "recordings/data.json", "scripts/a.py"):
            self.assertFalse(cr.is_private(p), p)

    def test_redaction_in_md(self):
        bad = json.loads(json.dumps(GOOD))
        bad["summary"] = "see /Users/someone/proj/x.py and ~/secret and C:\\Users\\a\\b"
        bad["checks_performed"] = ["ran in /private/var/folders/ab/T/x and /tmp/foo"]
        bad["limitations"] = [f"repo at {self.repo}"]
        self.assertEqual(self.run_review(payload=bad), 0)
        md = (self.out / "review.md").read_text()
        for frag in ("/Users/someone", "~/secret", "C:\\Users", "/private/var", "/tmp/foo",
                     str(self.repo)):
            self.assertNotIn(frag, md)
        self.assertIn("<path>", md)

    def test_refusal_reason_has_no_git_stderr(self):
        self.assertEqual(self.run_review(base="no-such-rev"), 2)
        j = self.review_json()
        self.assertNotIn(str(self.repo), j["reason"])
        self.assertNotIn(str(self.repo), (self.out / "review.md").read_text())

    def test_invalid_effort_with_inrepo_out_writes_nothing(self):
        inside = self.repo / "o2"
        self.assertEqual(self.run_review(out=inside, extra=["--effort", "bogus"]), 2)
        self.assertEqual(self.run_review(out=inside, extra=["--timeout", "0"]), 2)
        self.assertFalse(inside.exists())

    def test_rename_from_private_refused(self):
        self.commit_files({"recordings/work/n.txt": "private-old\n"})
        base = self.git("rev-parse", "HEAD")
        self.git("mv", "-f", "recordings/work/n.txt", "docs_moved.txt")
        self.git("commit", "-qm", "mv")
        self.assertEqual(self.run_review(base=base, head=self.git("rev-parse", "HEAD")), 2)
        self.assertFalse(self.record.exists())

    def test_exclude_rename_pair_excludes_source(self):
        body = "".join(f"line {i}\n" for i in range(30))
        self.commit_files({"old_name.md": body})
        base = self.git("rev-parse", "HEAD")
        self.git("mv", "old_name.md", "new_name.md")
        self.git("commit", "-qm", "mv")
        head = self.git("rev-parse", "HEAD")
        (self.repo / "other.txt").write_text("o\n")
        head = self.commit_files({"other.txt": "o\n"})
        self.assertEqual(self.run_review(base=base, head=head,
                                         extra=["--exclude-path", "new_name.md"]), 0)
        diff = json.loads(self.record.read_text())["diff"]
        self.assertNotIn("line 5", diff)
        self.assertNotIn("old_name.md", diff)
        self.assertIn("other.txt", diff)

    def test_tracked_private_at_head_refused(self):
        head = self.commit_files({"recordings/reports/old.html": "x"})
        self.assertEqual(self.run_review(base=head, head=self.commit_files({"n.txt": "n"})), 2)
        self.assertFalse(self.record.exists())

    def test_validator_fuzz(self):
        for bad in ([], {}, [1], None, 5, {"a": 1}):
            d = json.loads(json.dumps(GOOD))
            d["verdict"] = bad
            self.assertNotEqual(cr.validate_review(d), [])
            d = json.loads(json.dumps(GOOD))
            d["findings"][0]["severity"] = bad
            self.assertNotEqual(cr.validate_review(d), [])
        for junk in (None, [], "x", 3, {"findings": 1}):
            self.assertNotEqual(cr.validate_review(junk), [])

    def test_auth_modes(self):
        self.assertEqual(self.run_review(auth="apikey"), 2)
        self.assertFalse(self.record.exists())
        self.assertEqual(self.run_review(auth="error"), 2)
        self.assertEqual(self.run_review(auth="apikey", extra=["--allow-api-key"]), 0)
        self.assertEqual(self.review_json()["auth_mode"], "api_key")
        self.assertEqual(self.run_review(), 0)
        self.assertEqual(self.review_json()["auth_mode"], "chatgpt")
        self.assertIn("Auth mode: `chatgpt`", (self.out / "review.md").read_text())

    def test_keyboard_interrupt_kills_reviewer(self):
        import time

        class P(subprocess.Popen):
            def __init__(self, *a, **k):
                self._guard = bool(k.get("start_new_session"))
                super().__init__(*a, **k)

            def communicate(self, *a, **k):
                if self._guard:
                    deadline = time.time() + 10
                    while not Path(os.environ["FAKE_REC"]).exists() and time.time() < deadline:
                        time.sleep(0.05)
                    raise KeyboardInterrupt
                return super().communicate(*a, **k)

        os.environ["FAKE_REC"] = str(self.record)
        self.addCleanup(os.environ.pop, "FAKE_REC", None)
        orig = cr.subprocess.Popen
        cr.subprocess.Popen = P
        try:
            with self.assertRaises(KeyboardInterrupt):
                self.run_review("sleep")
        finally:
            cr.subprocess.Popen = orig
        pid = json.loads(self.record.read_text())["pid"]
        for _ in range(50):
            try:
                os.kill(pid, 0)
            except ProcessLookupError:
                break
            time.sleep(0.1)
        else:
            self.fail("reviewer still running")
        self.assertEqual(len(self.worktrees()), 1)

    def test_missing_codex_binary(self):
        self.assertEqual(self.run_review(codex_bin=self.work / "nope"), 4)
        j = self.review_json()
        self.assertEqual(j["status"], "codex_error")
        self.assertEqual(j["reason"], "codex executable not found or not runnable")
        self.assertIn("codex login", (self.out / "review.md").read_text())

    def test_output_write_failure_exit_4(self):
        (self.work / "blocker").write_text("file")
        self.assertEqual(self.run_review(out=self.work / "blocker" / "sub"), 4)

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
