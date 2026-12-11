#!/usr/bin/env python3
"""Detect a non-atomic recording publication using git history only (offline, deterministic).

For REV (default HEAD) find the latest commit touching recordings/matches/** and the latest commit
touching each regenerated output (data/readiness.json, and data/authoring/ when it exists at REV). The
publication is atomic when every output's latest commit IS or CONTAINS the recording commit. Otherwise
main holds recording sources newer than the readiness and authoring bundle a consumer would trust
(a direct push without regeneration, before the CI fallback commit lands).

Exit 0 atomic, 1 non_atomic_recording_publication, 2 usage or git error.
Needs full history of the path (CI: fetch-depth 0; connectors: commits API with the path filter).
"""
import argparse
import subprocess
import sys

SOURCES = "recordings/matches"
OUTPUTS = ("data/readiness.json", "data/authoring")


def git(root, *args, check=True):
    r = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True)
    if check and r.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)}: {r.stderr.strip()}")
    return r


def latest(root, rev, path):
    return git(root, "log", "-1", "--format=%H", rev, "--", path).stdout.strip() or None


def exists(root, rev, path):
    return git(root, "cat-file", "-e", f"{rev}:{path}", check=False).returncode == 0


def check(root, rev="HEAD"):
    """Return (ok, details dict). Raises RuntimeError on git failure."""
    git(root, "rev-parse", "--verify", "--quiet", rev + "^{commit}")
    rec = latest(root, rev, SOURCES)
    details = {"rev": rev, "recordings_commit": rec, "outputs": {}}
    if rec is None:
        return True, details
    ok = True
    for out in OUTPUTS:
        if out != "data/readiness.json" and not exists(root, rev, out):
            continue
        commit = latest(root, rev, out)
        fresh = commit is not None and git(root, "merge-base", "--is-ancestor", rec, commit, check=False).returncode == 0
        details["outputs"][out] = {"commit": commit, "contains_recordings_commit": fresh}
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
    lines = [f"rev={d['rev']} recordings_commit={short(d['recordings_commit'])}"] + [
        f"{o}: latest={short(v['commit'])} {'ok' if v['contains_recordings_commit'] else 'OLDER than the recordings commit'}"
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
