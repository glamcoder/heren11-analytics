#!/usr/bin/env python3
"""Load and validate the public DWF match roster (data/<season>/matches/<id>/roster.json).

The roster is the official match form: it is the authority for which HS11
shirt numbers were registered for a match. Recording evidence must agree with
it; it never supplies scores, rallies or contacts.
"""
import json
from pathlib import Path

TEAM = "Spaarnestad HS 11"
PLAYER_FIELDS = {"number", "libero", "captain", "marked_played", "approval"}


class RosterError(ValueError):
    pass


def roster_path(rosters_dir, season, match_id):
    """An explicitly supplied directory always contains <season>/<id>.json."""
    return Path(rosters_dir) / str(season) / f"{match_id}.json"


def data_roster_path(data_root, season, match_id, *, for_write=False):
    """Resolve repository storage from its data root. Only reads may fall back to legacy files."""
    root = Path(data_root)
    legacy = roster_path(root / "rosters", season, match_id)
    if not (root / "layout.json").is_file():
        return legacy
    modern = root / str(season) / "matches" / str(match_id) / "roster.json"
    return legacy if not for_write and not modern.is_file() and legacy.is_file() else modern


def validate(doc, match_id=None):
    """Return the validated public roster record or raise RosterError."""
    def need(ok, label):
        if not ok:
            raise RosterError(f"roster {match_id or '?'}: {label}")
    need(isinstance(doc, dict) and doc.get("schema_version") == 1
         and doc.get("source") == "nevobo-dwf", "schema/source")
    need(match_id is None or doc.get("match_id") == str(match_id), "match identity")
    hs11 = doc.get("hs11")
    need(isinstance(hs11, dict) and hs11.get("team") == TEAM, "team")
    players = hs11.get("players")
    need(isinstance(players, list) and players, "players")
    for p in players:
        need(isinstance(p, dict) and set(p) == PLAYER_FIELDS
             and all(type(p[k]) is bool for k in ("libero", "captain", "marked_played")), "player fields")
        need(p["number"] is None or (type(p["number"]) is int and 0 <= p["number"] <= 999), "shirt number")
    numbers = [p["number"] for p in players if p["number"] is not None]
    need(len(set(numbers)) == len(numbers) and hs11.get("numbers") == sorted(numbers), "numbers")
    return doc


def load(rosters_dir, season, match_id):
    """Validated roster for a match, or None when no roster has been fetched."""
    return load_path(roster_path(rosters_dir, season, match_id), match_id)


def load_path(path, match_id):
    if not path.is_file():
        return None
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as exc:
        raise RosterError(f"roster {match_id}: unreadable JSON") from exc
    return validate(doc, match_id)


def by_number(roster):
    """{shirt: player} for numbered HS11 roster entries."""
    return {p["number"]: p for p in roster["hs11"]["players"] if p["number"] is not None}


def summary(roster):
    """Compact public roster view used by the recording skill and the website."""
    return {
        "source": "nevobo-dwf",
        "dwf_reference": roster.get("dwf_reference"),
        "numbers": list(roster["hs11"]["numbers"]),
        "liberos": [p["number"] for p in roster["hs11"]["players"] if p["libero"] and p["number"] is not None],
        "captain": next((p["number"] for p in roster["hs11"]["players"] if p["captain"]), None),
        "marked_played": [p["number"] for p in roster["hs11"]["players"] if p["marked_played"] and p["number"] is not None],
        "unnumbered_entries": sum(1 for p in roster["hs11"]["players"] if p["number"] is None),
        "opponent_roster_size": (roster.get("opponent") or {}).get("roster_size"),
    }
