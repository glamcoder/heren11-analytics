import io
import os
import subprocess
import tempfile
import unicodedata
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


def run(root, *extra):
    buf = io.StringIO()
    with redirect_stdout(buf):
        code = cpp.main(["--root", str(root), *extra])
    return code, buf.getvalue()


class PrivacyCheckTests(unittest.TestCase):
    def test_missing_denylist_matching_unicode_utf16_and_skips(self):
        d, root = make_repo({"a.md": "Testname Alpha\n"})
        with d:
            code, out = run(root)
        self.assertEqual((code, "NOTICE" in out and "skipped" in out), (0, True))

        nfd = unicodedata.normalize("NFD", "Zo\u00eb")
        big = b"Alpha " * (cpp.MAX_BYTES // 6 + 10)
        d, root = make_repo(
            {"a.md": "Alphabet soup\nAlpha-beta\n_Alpha_ here\n", "b.md": f"hi {nfd}\n",
             "u.txt": "Alpha here\n".encode("utf-16"), "b.bin": b"\0Alpha\0", "big.txt": big},
            "# c\nAlpha\nZo\u00eb\n",
        )
        with d:
            outside = root / "ignored.txt"; outside.write_text("Alpha\n")
            os.symlink("ignored.txt", root / "link")
            subprocess.run(["git", "add", "link"], cwd=root, check=True)
            code, out = run(root)
        self.assertEqual(code, 1)
        for token in ("denylist-term", "a.md:2", "a.md:3", "b.md:1", "u.txt:1", "NOTICE: b.bin", "NOTICE: big.txt"):
            self.assertIn(token, out)
        for absent in ("a.md:1", "Alpha", "b.bin:", "big.txt:", "link"):
            self.assertNotIn(absent, out)

    def test_path_redaction_and_health_warnings(self):
        d, root = make_repo(
            {"Alpha/notes.md": "clean\n", "Alpha/Beta/x.md": "clean\n",
             "injury-notes.md": "player is Geblesseerd\n", "Alpha injury.md": "clean\n"},
            "Alpha\nAlpha/Beta\n",
        )
        with d:
            code, out = run(root)
        self.assertEqual(code, 1)
        for token in ("denylist-path", "<redacted-path:", "WARNING injury-notes.md:1 source=index category=health-keyword",
                      "WARNING injury-notes.md source=path category=health-path", "WARNING <redacted-path:"):
            self.assertIn(token, out)
        for leaked in ("Alpha", "Beta", "x.md", "eblesseerd"):
            self.assertNotIn(leaked, out)

    def test_git_index_rev_ref_safety_and_scan_error(self):
        d, root = make_repo({"sub/a.md": "Alpha\n"}, "Alpha\n")
        with d:
            env = ["-c", "commit.gpgsign=false", "-c", "user.name=t", "-c", "user.email=t@example.com"]
            subprocess.run(["git", *env, "commit", "-qm", "x"], cwd=root, check=True)
            subprocess.run(["git", "branch", "worktree"], cwd=root, check=True)
            (root / "sub/a.md").write_text("clean\n")
            code_idx, out_idx = run(root / "sub")
            self.assertEqual((code_idx, "source=index" in out_idx, "Alpha" in out_idx), (1, True, False))
            subprocess.run(["git", "add", "."], cwd=root, check=True)
            code_wt, out_wt = run(root, "--rev", "worktree")
            self.assertEqual((code_wt, "source=commit:" in out_wt, "worktree" in out_wt), (1, True, False))
            code_bad, out_bad = run(root, "--rev", "no-such-Alpha")
            self.assertEqual((code_bad, "Alpha" in out_bad), (2, False))
            subprocess.run(["git", "update-index", "--cacheinfo",
                            "100644,1111111111111111111111111111111111111111,sub/a.md"],
                           cwd=root, check=True, capture_output=True)
            code_err, out_err = run(root)
        self.assertEqual((code_err, "category=scan-error" in out_err), (1, True))


if __name__ == "__main__":
    unittest.main()
