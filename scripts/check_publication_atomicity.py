#!/usr/bin/env python3
"""Detect a non-atomic recording publication using git only (offline, deterministic).

For REV (default HEAD): the recording tree is `recordings/matches` at REV. Each regenerated artifact
(data/readiness.json, and the one authoring bundle data/authoring/<season>/<report_week>.json that
readiness points at, when readiness has a usable league snapshot) must have been last changed on a
commit whose own recording tree equals the tree at REV. So any recording change after the artifact
(a direct push, or a merge that brings in other sources) is reported as mixed evidence, judged along
first parents so a merge cannot hide it.

Exit 0 atomic, 1 non_atomic_recording_publication, 2 usage or git error (a shallow clone is refused:
its boundary commit would hide history).
"""
import argparse
import json
import re
import subprocess
import sys

SOURCES = "recordings/matches"
READINESS = "data/readiness.json"
SNAPSHOT_RE = re.compile(r"^data/analytics/history/(\d{4}-\d{2})/(\d{4}-W\d{2})\.json$")


def git(root, *args, check=True):
    r = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True)
    if check and r.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)}: {r.stderr.strip()}")
    return r


def bundle_rel_from_readiness(text):
    """data/authoring/<season>/<week>.json when readiness has a usable snapshot (the generator would write
    a bundle), else None (the generator skips). Mirrors authoring_bundle.params_from_readiness."""
    try:
        ready = json.loads(text)
    except (ValueError, TypeError):
        return None
    snap = ready.get("snapshot") if isinstance(ready, dict) else None
    if not isinstance(snap, dict) or snap.get("exists") is not True:
        return None
    m = SNAPSHOT_RE.match(snap.get("path") or "")
    week = ready.get("report_week")
    if not m or not isinstance(week, str) or week != m.group(2):
        return None
    return f"data/authoring/{m.group(1)}/{week}.json"


def tree(root, rev, path=SOURCES):
    r = git(root, "rev-parse", "--verify", "--quiet", f"{rev}:{path}", check=False)
    return r.stdout.strip() or None


def last_change(root, rev, path):
    return git(root, "log", "--first-parent", "-1", "--format=%H", rev, "--", path).stdout.strip() or None


def check(root, rev="HEAD"):
    """Return (ok, details dict). Raises RuntimeError on git failure or a shallow clone."""
    if git(root, "rev-parse", "--is-shallow-repository").stdout.strip() == "true":
        raise RuntimeError("shallow clone: full history is required (git fetch --unshallow)")
    git(root, "rev-parse", "--verify", "--quiet", rev + "^{commit}")
    want = tree(root, rev)
    details = {"rev": rev, "recordings_tree": want, "outputs": {}}
    if want is None:
        return True, details
    paths = [READINESS]
    ready = git(root, "show", f"{rev}:{READINESS}", check=False)
    bundle = bundle_rel_from_readiness(ready.stdout) if ready.returncode == 0 else None
    if bundle:
        paths.append(bundle)
    ok = True
    for path in paths:
        exists = git(root, "cat-file", "-e", f"{rev}:{path}", check=False).returncode == 0
        commit = last_change(root, rev, path) if exists else None
        fresh = commit is not None and tree(root, commit) == want
        details["outputs"][path] = {"commit": commit, "contains_recordings_tree": fresh}
        ok = ok and fresh
    return ok, details


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--rev", default="HEAD")
    p.add_argument("--root", default=".")
    a = p.parse_args(argv)
    try:
        ok, d = check(a.root, a.rev)
    except RuntimeError as ex:
        print(f"ATOMICITY_CHECK_ERROR {ex}", file=sys.stderr)
        return 2
    short = lambda c: c[:12] if c else "none"
    lines = [f"rev={d['rev']} recordings_tree={short(d['recordings_tree'])}"] + [
        f"{o}: last_change={short(v['commit'])} {'ok' if v['contains_recordings_tree'] else 'recordings differ from that commit (or missing)'}"
        for o, v in d["outputs"].items()]
    if ok:
        print("ATOMICITY_CHECK ok " + "; ".join(lines))
        return 0
    print("non_atomic_recording_publication " + "; ".join(lines), file=sys.stderr)
    print("Do not trust data/readiness.json or data/authoring at this revision until the regeneration commit "
          "lands (see docs/data-freshness.md).", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
