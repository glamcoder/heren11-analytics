#!/usr/bin/env python3
"""Privacy tripwire for tracked files.

Scans tracked text files (index blobs and working tree, or a given commit) and
file paths for (a) terms from a private, gitignored denylist and (b) built-in
health/injury keywords. Output gives file:line, source and match CATEGORY only;
matched terms are never printed, and any path matching the denylist is replaced
by <redacted-path:ID>. This is a tripwire, not a privacy guarantee. CI cannot
run the denylist check because the list is private.

Exit status: 1 if any denylist hit or scan error, 2 for bad arguments, else 0
(health keywords are warnings).
"""
import argparse
import hashlib
import os
import re
import stat
import subprocess
import sys
import unicodedata
from collections import Counter
from pathlib import Path

DEFAULT_DENYLIST = ".private/denylist.txt"
MAX_BYTES = 2 * 1024 * 1024
# files that necessarily contain the built-in keywords
SELF_FILES = {"scripts/check_public_privacy.py", "scripts/test_check_public_privacy.py"}
HEALTH_TERMS = [
    "injured", "injury", "injuries", "blessure", "blessures", "geblesseerd",
    "medical", "medisch", "ziek", "surgery", "operatie",
]
BOMS = [  # UTF-32 before UTF-16: the LE BOMs share a prefix
    (b"\xff\xfe\x00\x00", "utf-32"), (b"\x00\x00\xfe\xff", "utf-32"),
    (b"\xef\xbb\xbf", "utf-8-sig"), (b"\xff\xfe", "utf-16"), (b"\xfe\xff", "utf-16"),
]


def norm(s):
    return unicodedata.normalize("NFC", s).casefold()


def build_pattern(terms):
    """Match normalized terms on letter/digit boundaries (underscore is a boundary)."""
    if not terms:
        return None
    alt = "|".join(re.escape(norm(t)) for t in sorted(terms, key=len, reverse=True))
    return re.compile(r"(?<![^\W_])(?:%s)(?![^\W_])" % alt)


def load_denylist(path):
    terms = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            terms.append(line)
    return terms


def git(top, *args):
    return subprocess.run(["git", *args], cwd=top, check=True, capture_output=True).stdout


def toplevel(root):
    out = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=root,
                         check=True, capture_output=True).stdout
    return Path(out.decode("utf-8", "surrogateescape").strip())


def resolve_rev(top, rev):
    if rev.startswith("-"):
        return None
    try:
        out = git(top, "rev-parse", "--verify", "--quiet", rev + "^{commit}")
    except subprocess.CalledProcessError:
        return None
    return out.decode().strip()


def list_entries(top, sha):
    """Return [(mode, blob, path)] for the index (sha None) or a commit, repo-root relative."""
    if sha:
        raw = git(top, "ls-tree", "-r", "-z", "--full-tree", sha)
    else:
        raw = git(top, "ls-files", "-s", "-z", "--full-name")
    entries = []
    for rec in raw.decode("utf-8", "surrogateescape").split("\0"):
        if not rec:
            continue
        meta, _, path = rec.partition("\t")
        fields = meta.split()  # ls-tree: mode, type, blob; ls-files: mode, blob, stage
        mode, blob = fields[0], fields[2 if sha else 1]
        entries.append((mode, blob, path))
    return entries


class Blobs:
    """Reads blobs through one git process: one process per file made a scan take 12 s instead of 1."""

    def __init__(self, top):
        self.proc = subprocess.Popen(["git", "cat-file", "--batch"], cwd=top, stdin=subprocess.PIPE,
                                     stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.proc.communicate()

    def read(self, blob):
        """Return the blob's bytes, or raise OSError/ValueError."""
        self.proc.stdin.write(blob.encode() + b"\n")
        self.proc.stdin.flush()
        head = self.proc.stdout.readline().split()  # "<name> <type> <size>" or "<name> missing"
        if len(head) != 3:
            raise ValueError("blob could not be read")
        size = int(head[2])
        data = self.proc.stdout.read(size + 1)  # git ends the contents with a newline
        if len(data) != size + 1:
            raise ValueError("blob could not be read")
        return data[:-1]


def read_source(top, rel, kind, blob, blobs):
    """Return bytes, ("big", None) or raise OSError/ValueError."""
    if kind == "worktree":
        p = top / rel
        st = os.lstat(p)
        if stat.S_ISLNK(st.st_mode):  # scan the link string only, never the target
            return os.fsencode(os.readlink(p))
        if not stat.S_ISREG(st.st_mode):
            return b""
        if st.st_size > MAX_BYTES:
            return ("big", None)
        return p.read_bytes()
    data = blobs.read(blob)
    return ("big", None) if len(data) > MAX_BYTES else data


def decode(data):
    """Return text, or None if the data is binary (NUL bytes and no BOM)."""
    for bom, enc in BOMS:
        if data.startswith(bom):
            return data.decode(enc, "replace")
    if b"\0" in data:
        return None
    return data.decode("utf-8", "replace")


def scan(root, denylist_path=DEFAULT_DENYLIST, rev=None):
    top = toplevel(root)
    dpath = Path(denylist_path)
    if not dpath.is_absolute():
        dpath = top / dpath
    checked = dpath.is_file()
    deny = build_pattern(load_denylist(dpath)) if checked else None
    health = build_pattern(HEALTH_TERMS)
    sha = None
    if rev:
        sha = resolve_rev(top, rev)
        if sha is None:
            raise ValueError("revision could not be resolved to a commit")
    kinds = ["commit"] if sha else ["index", "worktree"]
    labels = {"index": "index", "worktree": "worktree",
              "commit": "commit:" + (sha[:8] if sha else "")}

    def label(rel):
        if deny and deny.search(norm(rel)):
            return "<redacted-path:%s>" % hashlib.sha256(rel.encode("utf-8", "surrogateescape")).hexdigest()[:8]
        return rel

    findings = []  # (path label, line, source label, category, level)
    notices = []
    with Blobs(top) as blobs:
        for mode, blob, rel in list_entries(top, sha):
            if mode == "160000":  # submodule pointer, no blob
                continue
            shown = label(rel)
            if deny and deny.search(norm(rel)):
                findings.append((shown, 0, "path", "denylist-path", "ERROR"))
            if health.search(norm(rel)):
                findings.append((shown, 0, "path", "health-path", "WARNING"))
            for kind in kinds:
                src = labels[kind]
                try:
                    data = read_source(top, rel, kind, blob, blobs)
                except FileNotFoundError:
                    if kind == "worktree":  # tracked file deleted locally
                        continue
                    findings.append((shown, 0, src, "scan-error", "ERROR"))
                    continue
                except (OSError, ValueError):
                    findings.append((shown, 0, src, "scan-error", "ERROR"))
                    continue
                if isinstance(data, tuple):
                    notices.append(("large", shown, src))
                    continue
                text = decode(data)
                if text is None:
                    notices.append(("binary", shown, src))
                    continue
                for n, line in enumerate(norm(text).splitlines(), 1):
                    if deny and deny.search(line):
                        findings.append((shown, n, src, "denylist-term", "ERROR"))
                    if rel not in SELF_FILES and health.search(line):
                        findings.append((shown, n, src, "health-keyword", "WARNING"))
    return {"findings": sorted(set(findings)), "notices": notices, "checked": checked}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--root", default=".")
    ap.add_argument("--denylist", default=DEFAULT_DENYLIST)
    ap.add_argument("--rev", help="scan this commit instead of index and working tree")
    args = ap.parse_args(argv)
    try:
        r = scan(args.root, args.denylist, args.rev)
    except ValueError as e:
        print(f"ERROR {e}")
        return 2
    if not r["checked"]:
        print(f"NOTICE: denylist not found at {args.denylist}; denylist check skipped.")
    for kind, shown, src in r["notices"]:
        why = f"larger than {MAX_BYTES} bytes" if kind == "large" else "binary"
        print(f"NOTICE: {shown} source={src} skipped ({why})")
    for shown, n, src, cat, level in r["findings"]:
        loc = shown if n == 0 else f"{shown}:{n}"
        print(f"{level} {loc} source={src} category={cat}")
    def uniq(level):
        return {(s, n, c) for s, n, _, c, lv in r["findings"] if lv == level}
    def per_source(cats):
        c = Counter(src for _, _, src, cat, _ in r["findings"] if cat in cats)
        return ",".join(f"{k}={v}" for k, v in sorted(c.items())) or "none"
    hits = {(s, n, c) for s, n, _, c, _ in r["findings"] if c in ("denylist-term", "denylist-path")}
    errors = {(s, n, c) for s, n, _, c, _ in r["findings"] if c == "scan-error"}
    warns = uniq("WARNING")
    print(f"summary: denylist_hits={len(hits)} ({per_source({'denylist-term', 'denylist-path'})}) "
          f"health_warnings={len(warns)} ({per_source({'health-keyword', 'health-path'})}) "
          f"scan_errors={len(errors)} "
          f"skipped_large={sum(k == 'large' for k, _, _ in r['notices'])} "
          f"skipped_binary={sum(k == 'binary' for k, _, _ in r['notices'])}")
    return 1 if hits or errors else 0


if __name__ == "__main__":
    sys.exit(main())
