import io
import subprocess
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

import check_public_privacy as cpp


def make_repo(files, denylist=None):
    d = tempfile.TemporaryDirectory()
    root = Path(d.name)
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    for name, content in files.items():
        p = root / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(content if isinstance(content, bytes) else content.encode())
    if denylist is not None:
        (root / ".private").mkdir()
        (root / ".private/denylist.txt").write_text(denylist)
    (root / ".gitignore").write_text(".private/\n")
    subprocess.run(["git", "add", "."], cwd=root, check=True)
    return d, root


def run(root):
    buf = io.StringIO()
    with redirect_stdout(buf):
        code = cpp.main(["--root", str(root)])
    return code, buf.getvalue()


class PrivacyCheckTests(unittest.TestCase):
    def test_denylist_hit_fails_without_echoing_term(self):
        d, root = make_repo({"a.md": "ok\nTestname Alpha plays\n"}, "# c\nAlpha\n")
        with d:
            code, out = run(root)
        self.assertEqual(code, 1)
        self.assertIn("a.md:2", out)
        self.assertIn("denylist-term", out)
        self.assertNotIn("Alpha", out)

    def test_missing_denylist_prints_notice_and_passes(self):
        d, root = make_repo({"a.md": "Testname Alpha\n"})
        with d:
            code, out = run(root)
        self.assertEqual(code, 0)
        self.assertIn("NOTICE", out)
        self.assertIn("skipped", out)

    def test_health_keyword_warns_without_failing(self):
        d, root = make_repo({"a.md": "x\nplayer is Geblesseerd\n"}, "Zed\n")
        with d:
            code, out = run(root)
        self.assertEqual(code, 0)
        self.assertIn("WARNING a.md:2 source=index category=health-keyword", out)
        self.assertNotIn("eblesseerd", out)

    def test_binary_and_large_files_skipped(self):
        big = b"Alpha " * (cpp.MAX_BYTES // 6 + 10)
        d, root = make_repo({"b.bin": b"\0Alpha\0", "big.txt": big}, "Alpha\n")
        with d:
            code, out = run(root)
        self.assertEqual(code, 0)
        self.assertIn("denylist_hits=0", out)

    def test_whole_word_matching(self):
        d, root = make_repo({"a.md": "Alphabet soup\nAlpha-beta\n"}, "Alpha\n")
        with d:
            code, out = run(root)
        self.assertEqual(code, 1)
        self.assertIn("a.md:2", out)
        self.assertNotIn("a.md:1", out)

    def test_path_hit_detected_and_redacted(self):
        d, root = make_repo({"Alpha/notes.md": "clean\n", "Alpha_x.md": "clean\n"}, "Alpha\n")
        with d:
            code, out = run(root)
        self.assertEqual(code, 1)
        self.assertIn("denylist-path", out)
        self.assertIn("<redacted>/notes.md", out)
        self.assertNotIn("Alpha", out)

    def test_underscore_and_unicode_normalization(self):
        import unicodedata
        nfd = unicodedata.normalize("NFD", "Zo\u00eb")
        d, root = make_repo({"a.md": "_Alpha_ here\n", "b.md": f"hi {nfd}\n"}, "Alpha\nZo\u00eb\n")
        with d:
            code, out = run(root)
        self.assertEqual(code, 1)
        self.assertIn("a.md:1", out)
        self.assertIn("b.md:1", out)

    def test_staged_term_detected_when_worktree_cleaned(self):
        d, root = make_repo({"a.md": "Alpha\n"}, "Alpha\n")
        with d:
            (root / "a.md").write_text("clean\n")
            code, out = run(root)
        self.assertEqual(code, 1)
        self.assertIn("source=index", out)
        self.assertNotIn("Alpha", out)

    def test_rev_scans_commit(self):
        d, root = make_repo({"a.md": "Alpha\n"}, "Alpha\n")
        with d:
            env = ["-c", "user.name=t", "-c", "user.email=t@example.com"]
            subprocess.run(["git", *env, "commit", "-qm", "x"], cwd=root, check=True)
            (root / "a.md").write_text("clean\n")
            subprocess.run(["git", "add", "."], cwd=root, check=True)
            buf = io.StringIO()
            with redirect_stdout(buf):
                code = cpp.main(["--root", str(root), "--rev", "HEAD"])
        self.assertEqual(code, 1)
        self.assertIn("source=HEAD", buf.getvalue())

    def test_large_file_notice_and_count(self):
        big = b"x " * (cpp.MAX_BYTES // 2 + 10)
        d, root = make_repo({"big.txt": big}, "Alpha\n")
        with d:
            code, out = run(root)
        self.assertEqual(code, 0)
        self.assertIn("NOTICE: big.txt", out)
        self.assertIn("skipped_large=2", out)


if __name__ == "__main__":
    unittest.main()
