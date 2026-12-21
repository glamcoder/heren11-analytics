#!/usr/bin/env python3
"""Load and validate the public DWF match roster (data/<season>/matches/<id>/roster.json).

The roster is the official match form: it is the authority for which HS11
shirt numbers were registered for a match. Recording evidence must agree with
it; it never supplies scores, rallies or contacts.
"""
import json
from pathlib import Path

TEAM = "Spaarnestad HS 11"
# Legacy per-season layout; consolidated repositories (data/layout.json) store
# the roster beside the match instead. Callers pass the legacy directory and
# roster_path() resolves the layout, so this default is valid in both.
DEFAULT_DIR = Path("data/rosters")
LAYOUT_MARKER = "layout.json"
PLAYER_FIELDS = {"number", "libero", "captain", "marked_played", "approval"}


class RosterError(ValueError):
    pass


def consolidated_root(rosters_dir):
    """The data root when rosters_dir is <data root>/rosters of a consolidated layout, else None."""
    directory = Path(rosters_dir)
    if directory.name == "rosters" and (directory.parent / LAYOUT_MARKER).is_file():
        return directory.parent
    return None


def roster_path(rosters_dir, season, match_id):
    """Location of a match roster. Consolidated layouts use <data>/<season>/matches/<id>/roster.json;
    a legacy file is still honoured when the consolidated one is absent."""
    legacy = Path(rosters_dir) / str(season) / f"{match_id}.json"
    data_root = consolidated_root(rosters_dir)
    if data_root is None:
        return legacy
    modern = data_root / str(season) / "matches" / str(match_id) / "roster.json"
    return legacy if not modern.is_file() and legacy.is_file() else modern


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
    path = roster_path(rosters_dir, season, match_id)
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
