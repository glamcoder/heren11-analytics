#!/usr/bin/env python3
"""Privacy tripwire for tracked files.

Scans `git ls-files` text files for (a) terms from a private, gitignored denylist
and (b) built-in health/injury keywords. Output gives file:line and the match
CATEGORY only; matched terms are never printed. This is a tripwire, not a
privacy guarantee. CI cannot run the denylist check because the list is private.

Exit status: 1 if any denylist hit, otherwise 0 (health keywords are warnings).
"""
import argparse
import re
import subprocess
import sys
from pathlib import Path

DEFAULT_DENYLIST = ".private/denylist.txt"
MAX_BYTES = 2 * 1024 * 1024
# files that necessarily contain the built-in keywords
SELF_FILES = {"scripts/check_public_privacy.py", "scripts/test_check_public_privacy.py"}
HEALTH_TERMS = [
    "injured", "injury", "injuries", "blessure", "blessures", "geblesseerd",
    "medical", "medisch", "ziek", "surgery", "operatie",
]


def build_pattern(terms):
    if not terms:
        return None
    alt = "|".join(re.escape(t) for t in sorted(terms, key=len, reverse=True))
    return re.compile(r"(?<!\w)(?:%s)(?!\w)" % alt, re.IGNORECASE)


def load_denylist(path):
    terms = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            terms.append(line)
    return terms


def tracked_files(root):
    out = subprocess.run(
        ["git", "ls-files", "-z"], cwd=root, check=True, capture_output=True
    ).stdout
    return [p for p in out.decode("utf-8", "surrogateescape").split("\0") if p]


def read_text(path):
    try:
        if path.stat().st_size > MAX_BYTES:
            return None
        data = path.read_bytes()
    except OSError:
        return None
    if b"\0" in data:
        return None
    return data.decode("utf-8", "replace")


def scan(root, denylist_path=DEFAULT_DENYLIST):
    """Return (denylist_hits, health_warnings, denylist_checked)."""
    root = Path(root)
    dpath = Path(denylist_path)
    if not dpath.is_absolute():
        dpath = root / dpath
    deny = build_pattern(load_denylist(dpath)) if dpath.is_file() else None
    checked = dpath.is_file()
    health = build_pattern(HEALTH_TERMS)
    hits, warns = [], []
    for rel in tracked_files(root):
        text = read_text(root / rel)
        if text is None:
            continue
        for n, line in enumerate(text.splitlines(), 1):
            if deny and deny.search(line):
                hits.append((rel, n))
            if rel not in SELF_FILES and health.search(line):
                warns.append((rel, n))
    return hits, warns, checked


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--root", default=".")
    ap.add_argument("--denylist", default=DEFAULT_DENYLIST)
    args = ap.parse_args(argv)
    hits, warns, checked = scan(args.root, args.denylist)
    if not checked:
        print(f"NOTICE: denylist not found at {args.denylist}; denylist check skipped.")
    for rel, n in hits:
        print(f"ERROR {rel}:{n} category=denylist-term")
    for rel, n in warns:
        print(f"WARNING {rel}:{n} category=health-keyword")
    print(f"summary: denylist_hits={len(hits)} health_warnings={len(warns)}")
    return 1 if hits else 0


if __name__ == "__main__":
    sys.exit(main())
