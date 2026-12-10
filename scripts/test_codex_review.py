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
if cfg.get("probe_hang") and (argv[:1] == ["--version"] if cfg["probe_hang"] == "version" else argv[:2] == ["login", "status"]):
    time.sleep(30)
if argv[:2] == ["login", "status"]:
    m = cfg.get("auth", "chatgpt")
    if m == "chatgpt":  # real codex-cli 0.175.0 behaviour: status on stderr, stdout empty
        sys.stderr.write("Logged in using ChatGPT\n"); sys.exit(0)
    if m == "chatgpt_stdout":
        print("Logged in using ChatGPT"); sys.exit(0)
    if m == "mixed":
        sys.stderr.write("Logged in using ChatGPT\n"); print("Logged in using an API key - sk-...abcd"); sys.exit(0)
    if m == "ambiguous":
        print("Logged in using ChatGPT or an API key"); sys.exit(0)
    if m == "notlogged":
        print("Not logged in (previously: Logged in using ChatGPT)"); sys.exit(0)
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
sys.stderr.write("model: %s\nreasoning effort: high\n" % cfg.get("reported_model", argv[argv.index("--model") + 1]))
json.dump(rec, open(cfg["record"], "w"))
mode = cfg["mode"]
out = argv[argv.index("-o") + 1]
if mode == "orphan":
    import subprocess
    subprocess.Popen([sys.executable, "-c", "import time; time.sleep(8)"], start_new_session=True)
    time.sleep(60)
elif mode == "sleep":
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
                   base=None, codex_bin=None, cfg_extra=None):
        cfg = self.work / "cfg.json"
        cfg.write_text(json.dumps({"mode": mode, "payload": payload or GOOD,
                                   "record": str(self.record), "auth": auth,
                                   **(cfg_extra or {})}))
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
        self.assertEqual(j["requested_model"], "gpt-6.2-sol")
        self.assertEqual(j["model_used"], "gpt-6.2-sol")
        self.assertEqual(j["effort_used"], "high")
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
        for p in ("recordings/a.webp", "recordings/matches/s/1/extra.json", "recordings/x/y.txt",
                  "recordings/matches/s/1/2/manifest.json", "a/../recordings/b"):
            self.assertTrue(cr.is_private(p), p)
        for p in ("recordings/matches/2026-27/123/manifest.json",
                  "recordings/matches/2026-27/123/rallies.csv",
                  "recordings/matches/2026-27/123/observations.json",
                  "recordings/matches/2026-27/123/report.md"):
            self.assertFalse(cr.is_private(p), p)
        for p in ("docs/x.png", "scripts/a.py"):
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

    def test_allowlist_blocks_webp_and_other_recordings_files(self):
        h = self.commit_files({"recordings/matches/2026-27/1/extra.webp": "x"})
        self.assertEqual(self.run_review(base=self.head, head=h), 2)
        h = self.commit_files({"recordings/notes.txt": "x"})
        self.assertEqual(self.run_review(base=self.head, head=h), 2)
        self.assertFalse(self.record.exists())

    def test_binary_in_diff_refused_unless_allowed(self):
        (self.repo / "img.bin").write_bytes(b"\x00\x01\x02data")
        self.git("add", ".")
        self.git("commit", "-qm", "bin")
        h = self.git("rev-parse", "HEAD")
        self.assertEqual(self.run_review(base=self.head, head=h), 2)
        self.assertFalse(self.record.exists())
        h2 = self.commit_files({"later.txt": "text\n"})  # binary now only in head tree
        self.assertEqual(self.run_review(base=h, head=h2), 2)
        self.assertEqual(self.run_review(base=h, head=h2, extra=["--allow-binary", "*.bin"]), 0)
        # empty text file is not binary
        h3 = self.commit_files({"empty.txt": ""})
        self.assertEqual(self.run_review(base=h2, head=h3, extra=["--allow-binary", "*.bin"]), 0)

    def test_rewritten_rename_requires_deleted_excluded(self):
        old = "".join(f"private line {i}\n" for i in range(40))
        h0 = self.commit_files({"old_doc.md": old})
        self.git("rm", "-q", "old_doc.md")
        h1 = self.commit_files({"new_doc.md": "completely different sanitized text\n" * 5})
        self.assertEqual(self.run_review(base=h0, head=h1, extra=["--exclude-path", "new_doc.md"]), 2)
        self.assertNotIn(str(self.repo), json.dumps(self.review_json()["reason"]))
        self.assertFalse(self.record.exists())
        self.assertEqual(self.run_review(base=h0, head=h1, extra=[
            "--exclude-path", "new_doc.md", "--exclude-path", "old_doc.md"]), 2)  # diff now empty
        h2 = self.commit_files({"other.txt": "o\n"})
        self.assertEqual(self.run_review(base=h0, head=h2, extra=[
            "--exclude-path", "new_doc.md", "--exclude-path", "old_doc.md"]), 0)
        diff = json.loads(self.record.read_text())["diff"]
        self.assertNotIn("private line", diff)

    def test_git_hooks_do_not_run(self):
        marker = self.work / "hook-ran"
        hooks = self.repo / "hooks"
        hooks.mkdir()
        hook = hooks / "post-checkout"
        hook.write_text(f"#!/bin/sh\ntouch {marker}\n")
        hook.chmod(0o755)
        self.git("add", ".")
        self.git("commit", "-qm", "hooks")
        self.git("config", "core.hooksPath", str(hooks))
        control = self.work / "control-wt"
        self.git("worktree", "add", "--detach", str(control), "HEAD")
        self.assertTrue(marker.exists(), "control: hook should run with plain git")
        self.git("worktree", "remove", "--force", str(control))
        marker.unlink()
        h = self.commit_files({"z.txt": "z\n"})
        self.assertEqual(self.run_review(base=self.head, head=h), 0)
        self.assertFalse(marker.exists())

    def test_symlink_out_refused(self):
        target = self.work / "real_out"
        target.mkdir()
        link = self.work / "link_out"
        link.symlink_to(target)
        self.assertEqual(self.run_review(out=link), 2)
        self.assertEqual(list(target.iterdir()), [])

    def test_symlink_review_file_refused(self):
        self.out.mkdir()
        victim = self.work / "victim.txt"
        victim.write_text("keep")
        (self.out / "review.md").symlink_to(victim)
        self.assertEqual(self.run_review(), 2)
        self.assertEqual(victim.read_text(), "keep")
        # write-time race: nofollow helper fails closed
        with self.assertRaises(OSError):
            cr.write_nofollow(self.out / "review.md", "x")
        self.assertEqual(victim.read_text(), "keep")

    def test_redaction_with_spaces(self):
        r = cr.redact("see /Users/Jane Doe/My Projects/x.py for details, `ok`", [])
        self.assertNotIn("Jane", r)
        self.assertNotIn("My Projects", r)
        r = cr.redact("home /Users/A B/c d and (/tmp/x y/z) end", [])
        self.assertNotIn("A B", r)
        self.assertNotIn("x y", r)
        r = cr.redact("in /opt/my dir/sub", ["/opt/my dir"])
        self.assertNotIn("my dir", r)

    def test_orphan_holding_pipes_does_not_hang(self):
        import time
        old = cr.KILL_DRAIN_TIMEOUT
        cr.KILL_DRAIN_TIMEOUT = 1
        self.addCleanup(setattr, cr, "KILL_DRAIN_TIMEOUT", old)
        t = time.time()
        self.assertEqual(self.run_review("orphan", extra=["--timeout", "1"]), 3)
        self.assertLess(time.time() - t, 7)
        self.assertEqual(self.review_json()["status"], "timeout")

    def test_auth_ambiguous_not_chatgpt(self):
        self.assertEqual(self.run_review(auth="ambiguous"), 2)
        self.assertEqual(self.run_review(auth="notlogged", extra=["--allow-api-key"]), 2)
        self.assertFalse(self.record.exists())

    def test_auth_status_on_stderr_or_stdout_is_chatgpt(self):
        # codex-cli 0.175.0 writes "Logged in using ChatGPT" to stderr (found in a live run).
        self.assertEqual(self.run_review(auth="chatgpt"), 0)
        self.assertEqual(self.review_json()["auth_mode"], "chatgpt")
        self.assertEqual(self.run_review(auth="chatgpt_stdout"), 0)
        self.assertEqual(self.review_json()["auth_mode"], "chatgpt")

    def test_probe_timeouts_are_structured_not_crashes(self):
        old = cr.PROBE_TIMEOUT
        cr.PROBE_TIMEOUT = 1
        self.addCleanup(setattr, cr, "PROBE_TIMEOUT", old)
        # --version hangs: version recorded as unknown, review still runs.
        self.assertEqual(self.run_review(cfg_extra={"probe_hang": "version"}), 0)
        self.assertEqual(self.review_json()["codex_version"], "unknown")
        # login status hangs: structured refusal, artifacts written, codex exec never invoked.
        if self.record.exists():
            self.record.unlink()
        self.assertEqual(self.run_review(cfg_extra={"probe_hang": "login"}), 2)
        j = self.review_json()
        self.assertEqual(j["status"], "refused")
        self.assertTrue((self.out / "review.md").exists())
        self.assertFalse(self.record.exists())

    def test_auth_mixed_streams_refused(self):
        self.assertEqual(self.run_review(auth="mixed"), 2)

    def test_model_used_from_stderr_header(self):
        self.assertEqual(self.run_review(cfg_extra={"reported_model": "gpt-actual"}), 0)
        j = self.review_json()
        self.assertEqual(j["requested_model"], "gpt-6.2-sol")
        self.assertEqual(j["model_used"], "gpt-actual")
        self.assertIn("Model used: `gpt-actual` (requested `gpt-6.2-sol`)",
                      (self.out / "review.md").read_text())
        self.assertEqual(self.run_review(base="nope"), 2)
        self.assertIsNone(self.review_json()["model_used"])

    def test_brief_too_large(self):
        self.brief.write_text("x" * 100)
        self.assertEqual(self.run_review(extra=["--max-brief-bytes", "10"]), 2)
        self.assertFalse(self.record.exists())

    def test_cleanup_failure_status(self):
        real = cr.git

        def fake_git(repo, *args, check=True):
            if args[:2] in (("worktree", "remove"), ("worktree", "prune")):
                return subprocess.CompletedProcess(args, 1, "", "nope")
            return real(repo, *args, check=check)

        cr.git = fake_git
        try:
            self.assertEqual(self.run_review(), 4)
        finally:
            cr.git = real
        self.assertEqual(self.review_json()["status"], "cleanup_failed")
        self.git("worktree", "prune")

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
