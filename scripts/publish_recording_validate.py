#!/usr/bin/env python3
"""Validation helpers for scripts/publish_recording.sh (stdlib only).

  export <dir>      human approval, exact file set and manifest hashes of one export directory
  reconciled <dir>  after regeneration: the match is `verified` in data/analytics/video/reconciliation.json

Exit 0 on success; exit 1 with one PUBLISH_RECORDING reason on stderr otherwise.
"""
import hashlib
import json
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


def check_export(folder):
    if folder.is_symlink() or not folder.is_dir():
        fail(f"{folder} is not a directory")
    entries = {p.name: p for p in folder.iterdir()}
    for name, p in entries.items():
        if name not in ALLOWED or p.is_symlink() or not p.is_file():
            fail(f"{folder}/{name} is not an allowed export file")
    for name in REQUIRED:
        if name not in entries:
            fail(f"{folder}/{name} is missing")
    meta = load_manifest(folder)
    if meta.get("status") != "finalized":
        fail(f"{folder} manifest status is not 'finalized'")
    if meta.get("approved_for_publication") is not True:
        fail(f"{folder} is not approved_for_publication (human approval required)")
    mid, season = meta.get("nevobo_match_id"), meta.get("season")
    if not isinstance(mid, str) or folder.name != mid or folder.parent.name != season:
        fail(f"{folder} does not match manifest season/match id")
    hashes = meta.get("sha256")
    if not isinstance(hashes, dict):
        fail(f"{folder} manifest has no sha256 map")
    for name in ("rallies.csv", "observations.json"):
        digest = hashlib.sha256(entries[name].read_bytes()).hexdigest()
        if hashes.get(name) != digest:
            fail(f"{folder}/{name} sha256 does not match the manifest")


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
    if len(argv) != 3 or argv[1] not in ("export", "reconciled"):
        print(__doc__, file=sys.stderr)
        return 2
    (check_export if argv[1] == "export" else check_reconciled)(Path(argv[2]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
