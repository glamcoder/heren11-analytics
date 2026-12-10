#!/usr/bin/env python3
"""Privacy tripwire for tracked files.

Scans tracked text files (index blobs and working tree, or a given revision) and
file paths for (a) terms from a private, gitignored denylist and (b) built-in
health/injury keywords. Output gives file:line, source and match CATEGORY only;
matched terms are never printed, and path segments matching the denylist are
redacted. This is a tripwire, not a privacy guarantee. CI cannot run the
denylist check because the list is private.

Exit status: 1 if any denylist hit, otherwise 0 (health keywords are warnings).
"""
import argparse
import re
import subprocess
import sys
import unicodedata
from pathlib import Path

DEFAULT_DENYLIST = ".private/denylist.txt"
MAX_BYTES = 2 * 1024 * 1024
# files that necessarily contain the built-in keywords
SELF_FILES = {"scripts/check_public_privacy.py", "scripts/test_check_public_privacy.py"}
HEALTH_TERMS = [
    "injured", "injury", "injuries", "blessure", "blessures", "geblesseerd",
    "medical", "medisch", "ziek", "surgery", "operatie",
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


def git(root, *args):
    return subprocess.run(["git", *args], cwd=root, check=True, capture_output=True).stdout


def list_paths(root, rev):
    if rev:
        out = git(root, "ls-tree", "-r", "-z", "--name-only", rev)
    else:
        out = git(root, "ls-files", "-z")
    return [p for p in out.decode("utf-8", "surrogateescape").split("\0") if p]


def blob_bytes(root, rel, source, rev):
    try:
        if source == "worktree":
            p = Path(root) / rel
            if p.stat().st_size > MAX_BYTES:
                return "big"
            return p.read_bytes()
        spec = f"{rev}:{rel}" if rev else f":{rel}"
        size = int(git(root, "cat-file", "-s", spec).strip())
        if size > MAX_BYTES:
            return "big"
        return git(root, "cat-file", "blob", spec)
    except (OSError, subprocess.CalledProcessError, ValueError):
        return None


def redact_path(rel, deny):
    if not deny:
        return rel
    return "/".join("<redacted>" if deny.search(norm(seg)) else seg for seg in rel.split("/"))


def scan(root, denylist_path=DEFAULT_DENYLIST, rev=None):
    """Return dict with hits, warns (shown_path, line, source, category), checked, skipped."""
    root = Path(root)
    dpath = Path(denylist_path)
    if not dpath.is_absolute():
        dpath = root / dpath
    checked = dpath.is_file()
    deny = build_pattern(load_denylist(dpath)) if checked else None
    health = build_pattern(HEALTH_TERMS)
    sources = ["index", "worktree"] if not rev else [rev]
    hits, warns, skipped = [], [], []
    for rel in list_paths(root, rev):
        shown = redact_path(rel, deny)
        if deny and deny.search(norm(rel)):
            hits.append((shown, 0, "path", "denylist-path"))
        for source in sources:
            kind = "worktree" if source == "worktree" else "index"
            data = blob_bytes(root, rel, kind, rev)
            if isinstance(data, str):
                skipped.append((shown, source))
                continue
            if data is None or b"\0" in data:
                continue
            text = norm(data.decode("utf-8", "replace"))
            for n, line in enumerate(text.splitlines(), 1):
                if deny and deny.search(line):
                    hits.append((shown, n, source, "denylist-term"))
                if rel not in SELF_FILES and health.search(line):
                    warns.append((shown, n, source, "health-keyword"))
    return {"hits": hits, "warns": warns, "checked": checked, "skipped": skipped}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--root", default=".")
    ap.add_argument("--denylist", default=DEFAULT_DENYLIST)
    ap.add_argument("--rev", help="scan this commit instead of index and working tree")
    args = ap.parse_args(argv)
    r = scan(args.root, args.denylist, args.rev)
    if not r["checked"]:
        print(f"NOTICE: denylist not found at {args.denylist}; denylist check skipped.")
    for shown, source in r["skipped"]:
        print(f"NOTICE: {shown} source={source} skipped (larger than {MAX_BYTES} bytes)")
    for level, items in (("ERROR", r["hits"]), ("WARNING", r["warns"])):
        for shown, n, source, cat in sorted(set(items)):
            loc = shown if n == 0 else f"{shown}:{n}"
            print(f"{level} {loc} source={source} category={cat}")
    print(f"summary: denylist_hits={len(r['hits'])} health_warnings={len(r['warns'])} "
          f"skipped_large={len(r['skipped'])}")
    return 1 if r["hits"] else 0


if __name__ == "__main__":
    sys.exit(main())
