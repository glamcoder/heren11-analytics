#!/usr/bin/env python3
"""Detect a non-atomic recording publication using git only (offline, deterministic).

For REV (default HEAD): the recording tree is `recordings/matches` at REV. Each regenerated artifact
(data/readiness.json, and the one authoring bundle data/authoring/<season>/<report_week>.json that
readiness points at, when the bundle generator would write one) must come from a commit whose own
recording tree equals the tree at REV (an absent tree counts as a value). The commit is found by walking
back while a parent holds the identical artifact blob, so a direct push, a deleted export or a merge that
takes one side's artifact is reported as mixed evidence.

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
    """data/authoring/<season>/<week>.json when the bundle generator would write one for this readiness
    (its own parsing and skip logic: authoring_bundle.params_from_ready), else None. Unusable checked_at
    makes the generator fail, so a bundle is then required."""
    import authoring_bundle
    try:
        ready = json.loads(text)
    except (ValueError, TypeError):
        return None
    if not isinstance(ready, dict):
        return None
    try:
        params, _ = authoring_bundle.params_from_ready(ready)
    except authoring_bundle.BundleError:
        snap = ready.get("snapshot") if isinstance(ready.get("snapshot"), dict) else {}
        m = SNAPSHOT_RE.match(snap.get("path") or "")
        return authoring_bundle.bundle_path(m.group(1), ready.get("report_week")) if m else None
    return authoring_bundle.bundle_path(params["season"], params["report_week"]) if params else None


def tree(root, rev, path=SOURCES):
    """Tree id of path at rev; None when absent (an absent tree is a value to compare, not an exemption)."""
    r = git(root, "rev-parse", "--verify", "--quiet", f"{rev}:{path}", check=False)
    return r.stdout.strip() or None


def parents(root, commit):
    return git(root, "rev-list", "--parents", "-n", "1", commit).stdout.split()[1:]


def artifact_commit(root, rev, path, limit=5000):
    """The commit that last generated `path` as it is at rev: walk back while a parent holds the identical
    blob (at a merge, the parent whose blob it equals, first parent preferred), so a merge that merely takes
    one side's artifact is attributed to that side's commit."""
    blob = tree(root, rev, path)
    c = rev
    for _ in range(limit):
        same = [p for p in parents(root, c) if tree(root, p, path) == blob]
        if not same:
            return c
        c = same[0]
    raise RuntimeError(f"history of {path} deeper than {limit} commits")


def check(root, rev="HEAD"):
    """Return (ok, details dict). Raises RuntimeError on git failure or a shallow clone."""
    if git(root, "rev-parse", "--is-shallow-repository").stdout.strip() == "true":
        raise RuntimeError("shallow clone: full history is required (git fetch --unshallow)")
    git(root, "rev-parse", "--verify", "--quiet", rev + "^{commit}")
    want = tree(root, rev)
    details = {"rev": rev, "recordings_tree": want, "outputs": {}}
    paths = [READINESS]
    ready = git(root, "show", f"{rev}:{READINESS}", check=False)
    if want is None and ready.returncode != 0:
        outputs = [x for x in git(root, "ls-tree", "-r", "--full-tree", "--name-only", rev, "--", "data/authoring",
                                   "data/analytics/video").stdout.splitlines() if not x.endswith("README.md")]
        if not outputs:
            return True, details  # nothing was ever published here (no recordings, no readiness, no outputs)
        details["outputs"][READINESS] = {"commit": None, "contains_recordings_tree": False}
        return False, details  # outputs remain without readiness: a deletion that was not regenerated
    bundle = bundle_rel_from_readiness(ready.stdout) if ready.returncode == 0 else None
    if bundle:
        paths.append(bundle)
    ok = True
    for path in paths:
        if tree(root, rev, path) is None:
            details["outputs"][path] = {"commit": None, "contains_recordings_tree": False}
            ok = False
            continue
        commit = artifact_commit(root, rev, path)
        fresh = tree(root, commit) == want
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
