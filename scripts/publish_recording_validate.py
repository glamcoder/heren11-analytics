#!/usr/bin/env python3
"""Validation helpers for scripts/publish_recording.sh (stdlib only).

  export <dir>      analyst acceptance, exact file set and manifest hashes of one export directory
  staged <dir>      the INDEX blobs of one export directory (after `git add`): exact file set equal to the
                    directory on disk, approval, and manifest hashes against the staged bytes
  reconciled <dir>  after regeneration: the match is `verified` in data/analytics/video/reconciliation.json

Exit 0 on success; exit 1 with one PUBLISH_RECORDING reason on stderr otherwise.
"""
import hashlib
import json
import subprocess
import sys
from pathlib import Path

REQUIRED = ("manifest.json", "rallies.csv", "observations.json")
ALLOWED = REQUIRED + ("report.md",)
RECON = Path("data/analytics/video/reconciliation.json")


def fail(msg):
    print(f"PUBLISH_RECORDING refused: {msg}", file=sys.stderr)
    sys.exit(1)


def load_manifest(folder):
    try:
        meta = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        fail(f"{folder}/manifest.json unreadable")
    if not isinstance(meta, dict):
        fail(f"{folder}/manifest.json is not an object")
    return meta


def check_contents(folder, contents):
    """Approval and hashes of an export given its {file name: bytes} (disk or staged)."""
    for name in contents:
        if name not in ALLOWED:
            fail(f"{folder}/{name} is not an allowed export file")
    for name in REQUIRED:
        if name not in contents:
            fail(f"{folder}/{name} is missing")
    try:
        meta = json.loads(contents["manifest.json"].decode("utf-8"))
    except ValueError:
        fail(f"{folder}/manifest.json unreadable")
    if not isinstance(meta, dict):
        fail(f"{folder}/manifest.json is not an object")
    if meta.get("status") != "finalized":
        fail(f"{folder} manifest status is not 'finalized'")
    if meta.get("approved_for_publication") is not True:
        fail(f"{folder} is not approved_for_publication (accepted evidence required)")
    mid, season = meta.get("nevobo_match_id"), meta.get("season")
    if not isinstance(mid, str) or folder.name != mid or folder.parent.name != season:
        fail(f"{folder} does not match manifest season/match id")
    hashes = meta.get("sha256")
    if not isinstance(hashes, dict):
        fail(f"{folder} manifest has no sha256 map")
    for name in ("rallies.csv", "observations.json"):
        if hashes.get(name) != hashlib.sha256(contents[name]).hexdigest():
            fail(f"{folder}/{name} sha256 does not match the manifest")


def check_export(folder):
    if folder.is_symlink() or not folder.is_dir():
        fail(f"{folder} is not a directory")
    contents = {}
    for p in folder.iterdir():
        if p.name not in ALLOWED or p.is_symlink() or not p.is_file():
            fail(f"{folder}/{p.name} is not an allowed export file")
        contents[p.name] = p.read_bytes()
    check_contents(folder, contents)


def check_staged(folder):
    """Validate what git actually staged (line-ending conversion, ignore rules) rather than the disk."""
    out = subprocess.run(["git", "ls-files", "-s", "-z", "--", str(folder)], capture_output=True)
    if out.returncode != 0:
        fail("git ls-files failed")
    contents = {}
    for rec in out.stdout.decode("utf-8", "surrogateescape").split("\0"):
        if not rec:
            continue
        meta, _, path = rec.partition("\t")
        mode, _, stage = meta.split()
        if mode != "100644" or stage != "0" or "/" in path[len(str(folder)) + 1:]:
            fail(f"{path} is not a regular staged export file")
        blob = subprocess.run(["git", "show", f":{path}"], capture_output=True)
        if blob.returncode != 0:
            fail(f"cannot read staged {path}")
        contents[Path(path).name] = blob.stdout
    on_disk = {p.name for p in folder.iterdir()} if folder.is_dir() else set()
    if set(contents) != on_disk:
        missing = sorted(on_disk - set(contents))
        fail(f"{folder}: staged files differ from the directory (not staged, e.g. ignored: {missing})")
    check_contents(folder, contents)


def check_reconciled(folder):
    mid = load_manifest(folder).get("nevobo_match_id")
    try:
        recon = json.loads(RECON.read_text(encoding="utf-8"))
        state = {m["match_id"]: m.get("state") for m in recon["matches"]}.get(mid)
    except (OSError, ValueError, KeyError, TypeError):
        fail(f"{RECON} unreadable after regeneration")
    if state != "verified":
        fail(f"match {mid} reconciliation state is {state!r}, not 'verified'")


def main(argv):
    if len(argv) != 3 or argv[1] not in ("export", "staged", "reconciled"):
        print(__doc__, file=sys.stderr)
        return 2
    {"export": check_export, "staged": check_staged, "reconciled": check_reconciled}[argv[1]](Path(argv[2]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
