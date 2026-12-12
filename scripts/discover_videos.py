#!/usr/bin/env python3
"""Read-only local video discovery; filenames identify candidates, not verified footage."""
import argparse
from datetime import date, datetime
import json
from pathlib import Path
import re
import sys
import unicodedata
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
NAME = re.compile(r"(?P<day>[0-9]{8})-(?P<home>.+?)-vs-(?P<away>.+?)(?:-part-(?P<part>[1-9][0-9]*))?\.mp4\Z")
TEAM = "Spaarnestad HS 11"


def team_key(name):
    # Only spelling case, Unicode composition and whitespace are normalized.
    return " ".join(unicodedata.normalize("NFC", name).casefold().split())


def parse_name(path):
    name = Path(path).name
    m = NAME.fullmatch(name)
    if not m or name.count("-vs-") != 1:
        raise ValueError("expected YYYYMMDD-Home Team Name-vs-Guest Team Name[-part-N].mp4")
    day, home, away, part = m.group("day", "home", "away", "part")
    if any(not t.strip() or t != t.strip() or "-part-" in t or "/" in t or "\\" in t
           or any(ord(c) < 32 for c in t) for t in (home, away)):
        raise ValueError("invalid or ambiguous team name / part suffix")
    day = datetime.strptime(day, "%Y%m%d").date().isoformat()
    if team_key(home) == team_key(away):
        raise ValueError("home and guest must differ")
    return (day, team_key(home), team_key(away)), int(part) if part else None


def candidates(data, key):
    """Deduplicate identical match IDs across league and team feeds; reject conflicting entries."""
    found = {}
    for field in ("results", "hs11_results", "fixtures", "hs11_fixtures"):
        for row in data.get(field, []):
            stamp = datetime.fromisoformat(row["date"])
            if stamp.tzinfo is None:
                raise ValueError("official match date lacks timezone")
            actual = (stamp.astimezone(ZoneInfo("Europe/Amsterdam")).date().isoformat(),
                      team_key(row["home"]), team_key(row["away"]))
            match = re.fullmatch(r"https?://api\.nevobo\.nl/permalink/wedstrijd/([0-9]+)/?", row["url"])
            if not match:
                if actual == key:
                    raise ValueError("invalid Nevobo match URL")
                continue
            mid = match[1]
            if mid in found and found[mid] != actual:
                raise ValueError("conflicting official match identity")
            found[mid] = actual
    return sorted(mid for mid, actual in found.items() if actual == key)


def discover(data, directory, paths=(), match_id=None):
    """Return one candidate and ordered files. No guessing, renaming or public writes."""
    explicit = [Path(p) for p in paths]
    if any(not p.is_file() for p in explicit):
        raise ValueError("supplied recording does not exist")
    if len({p.resolve() for p in explicit}) != len(explicit):
        raise ValueError("duplicate supplied recording")
    if not explicit and not Path(directory).is_dir():
        raise ValueError("local archive directory does not exist")
    if explicit:
        keys = {parse_name(p)[0] for p in explicit}
        if len(keys) != 1:
            raise ValueError("supplied recordings refer to different matches")
        key = keys.pop()
        # Search only the supplied files' parent directories for sibling parts.
        files = set(explicit)
        for parent in {p.parent for p in explicit}:
            files.update(p for p in parent.iterdir() if p.is_file() and p.suffix.lower() == ".mp4")
    else:
        key = None
        files = set(p for p in Path(directory).rglob("*.mp4") if p.is_file())
    groups = {}
    for p in sorted(files):
        try:
            k, part = parse_name(p)
        except ValueError:
            if p in explicit:
                raise
            continue
        if key is not None and k != key:
            continue
        if team_key(TEAM) not in k[1:]:
            continue
        groups.setdefault(k, []).append((part, p))
    matches = []
    for k, entries in groups.items():
        ids = candidates(data, k)
        if match_id is not None:
            ids = [mid for mid in ids if mid == str(match_id)]
        if len(ids) != 1:
            if key is not None or len(ids) > 1:
                raise ValueError("filename does not resolve to one official match; check date, names and match ID")
            continue
        matches.append((ids[0], k, entries))
    if len(matches) != 1:
        raise ValueError("select one match with --match-id or a canonical video path")
    mid, k, entries = matches[0]
    parts = [n for n, _ in entries]
    if None in parts:
        if len(parts) != 1:
            raise ValueError("mixed single-file and multipart recordings or duplicate whole files")
        ordered = entries
    else:
        if sorted(parts) != list(range(1, len(parts) + 1)):
            raise ValueError("duplicate or missing recording part; expected contiguous parts from 1")
        ordered = sorted(entries)
    return {"match_id": mid, "match_date": k[0], "identity_status": "candidate_requires_footage_verification",
            "videos": [{"path": str(p), "suggested_video_id": f"part{n or 1}"} for n, p in ordered]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", nargs="*", type=Path)
    parser.add_argument("--match-id")
    parser.add_argument("--directory", type=Path, default=ROOT / "recordings/video")
    parser.add_argument("--normalized", type=Path, default=ROOT / "data/normalized.json")
    args = parser.parse_args()
    try:
        result = discover(json.loads(args.normalized.read_text(encoding="utf-8")),
                          args.directory, args.paths, args.match_id)
    except (ValueError, OSError, KeyError, TypeError) as exc:
        print(f"Video discovery failed: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
