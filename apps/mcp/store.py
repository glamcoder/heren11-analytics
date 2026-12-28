"""Turn the published match data into one SQLite file for the MCP server. See docs/mcp-server.md.

The repository's JSON and CSV files stay the source; the database is rebuilt whenever they change.
Counting rules are not written again here: line-ups come from scripts/team_sheet.py, counts per
player from scripts/player_stats.py, rotations from the published statistics. Standard library only.
"""
from __future__ import annotations

import csv
import hashlib
import json
import os
import re
import sqlite3
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
for folder in (REPO / "scripts", REPO / "apps/tagger"):
    if str(folder) not in sys.path:
        sys.path.append(str(folder))

import player_stats  # noqa: E402
import roster as roster_mod  # noqa: E402
import site_model  # noqa: E402
import storage  # noqa: E402
import tagger_server  # noqa: E402
import team_sheet  # noqa: E402
from player_analytics import reliable  # noqa: E402
from report_facts import nevobo_points  # noqa: E402

TEAM = site_model.TEAM
LIBERO_SHIRT = 200
VIDEO_LEAD = 5  # seconds shown before the serve
SCORE_LEAD = 15  # and before the score change, when the serve has no time
_SLOT = {"setter": "S", "opposite": "OPP", "outside_1": "OH1", "outside_2": "OH2", "middle_1": "MB1", "middle_2": "MB2"}

# Table -> (what it holds, {column: (type, meaning)}). The text is what the LLM reads before it writes SQL.
SCHEMA = {
    "matches": ("Every HS11 match, played and planned. us = Spaarnestad HS 11.", {
        "match_id": ("TEXT PRIMARY KEY", ""), "date": ("TEXT", "ISO, local time"), "opponent": ("TEXT", ""),
        "is_home": ("INTEGER", ""), "status": ("TEXT", "played|planned"),
        "competition": ("TEXT", "league|other; other = not in the league table"),
        "sets_us": ("INTEGER", "official"), "sets_them": ("INTEGER", "official"),
        "league_points": ("INTEGER", "official points for us, league only"), "venue": ("TEXT", ""),
        "youtube_url": ("TEXT", ""), "has_rallies": ("INTEGER", "1 = analysed rally by rally"),
        "rallies_logged": ("INTEGER", ""), "rallies_played": ("INTEGER", ""),
        "rates_allowed": ("INTEGER", "0 = too incomplete for win rates; leave it out of percentages")}),
    "official_sets": ("Official Nevobo set scores of our matches.", {
        "match_id": ("TEXT", ""), "set_no": ("INTEGER", ""), "us": ("INTEGER", ""), "them": ("INTEGER", "")}),
    "played_sets": ("Set scores as played, from scoreboard and video. Use with rallies: order and totals can differ from official.", {
        "match_id": ("TEXT", ""), "set_no": ("INTEGER", ""), "us": ("INTEGER", ""), "them": ("INTEGER", "")}),
    "league_matches": ("All matches of the league, all teams.", {
        "match_id": ("TEXT PRIMARY KEY", ""), "date": ("TEXT", ""), "home": ("TEXT", ""), "away": ("TEXT", ""),
        "status": ("TEXT", "played|planned"), "home_sets": ("INTEGER", ""), "away_sets": ("INTEGER", ""),
        "home_rallies": ("INTEGER", ""), "away_rallies": ("INTEGER", "")}),
    "standings": ("Official league table now.", {
        "position": ("INTEGER", ""), "team": ("TEXT", ""), "played": ("INTEGER", ""), "wins": ("INTEGER", ""),
        "losses": ("INTEGER", ""), "points": ("INTEGER", ""), "sets_won": ("INTEGER", ""), "sets_lost": ("INTEGER", ""),
        "rally_for": ("INTEGER", ""), "rally_against": ("INTEGER", "")}),
    "players": ("One row per person. player = their main shirt number.", {
        "player": ("INTEGER PRIMARY KEY", ""), "position": ("TEXT", "setter|outside|middle|opposite|libero"),
        "captain": ("INTEGER", "")}),
    "shirts": ("Every shirt number a player wears.", {"shirt": ("INTEGER PRIMARY KEY", ""), "player": ("INTEGER", "")}),
    "rosters": ("Official match forms: who was registered.", {
        "match_id": ("TEXT", ""), "shirt": ("INTEGER", ""), "player": ("INTEGER", "null = guest player"),
        "libero": ("INTEGER", ""), "captain": ("INTEGER", "")}),
    "rallies": ("One row per logged rally.", {
        "match_id": ("TEXT", ""), "set_no": ("INTEGER", ""), "rally": ("INTEGER", "1-based in the set"),
        "serving": ("TEXT", "us|them|unknown"), "winner": ("TEXT", "us|them"), "won": ("INTEGER", "1 = our point"),
        "us_before": ("INTEGER", ""), "them_before": ("INTEGER", ""), "us_after": ("INTEGER", ""),
        "them_after": ("INTEGER", ""),
        "outcome": ("TEXT", "how it ended: ace|kill|block are by the winner; *_error, *_fault and ball_handling are by the loser; unknown = not tagged"),
        "rotation": ("TEXT", "ours, R1..R6, null = unknown"), "server": ("INTEGER", "our serving shirt, null when they serve or unknown"),
        "lineup_known": ("INTEGER", "1 = on_court has our six"), "video_url": ("TEXT", "null = no link"),
        "video_exact": ("INTEGER", "1 = link aligned with the recording, 0 = not aligned, can be off by seconds or more")}),
    "on_court": ("Our six on court before each serve, libero included, only where lineup_known = 1.", {
        "match_id": ("TEXT", ""), "set_no": ("INTEGER", ""), "rally": ("INTEGER", ""), "shirt": ("INTEGER", ""),
        "player": ("INTEGER", "null = guest player"), "zone": ("INTEGER", "1..6, official position"),
        "slot": ("TEXT", "S|OPP|OH1|OH2|MB1|MB2|L")}),
    "substitutions": ("Substitutions as told by the team.", {
        "match_id": ("TEXT", ""), "set_no": ("INTEGER", ""), "shirt_out": ("INTEGER", ""), "shirt_in": ("INTEGER", ""),
        "us": ("INTEGER", "score at the change, null = unknown"), "them": ("INTEGER", "")}),
    "contacts": ("Our tagged ball contacts. Not every contact is tagged: use as counts.", {
        "match_id": ("TEXT", ""), "set_no": ("INTEGER", ""), "rally": ("INTEGER", ""), "contact": ("INTEGER", "order in the rally"),
        "shirt": ("INTEGER", "null = unknown"), "player": ("INTEGER", ""),
        "skill": ("TEXT", "serve|reception|attack|set|block|dig"),
        "result": ("TEXT", "serve: ace|error|in_play; reception: positive|difficult|error; attack: kill|error|blocked_terminal|continued; block: point|touch|error|no_touch; dig: controlled|difficult|error; set: playable|limited|error"),
        "serve_type": ("TEXT", "float|force"), "attack_type": ("TEXT", "spike|tip|setter_dump|free_ball"),
        "attack_from": ("TEXT", "left|middle|right|back"), "target_zone": ("INTEGER", ""), "touches": ("INTEGER", ""),
        "miss": ("TEXT", "net|out")}),
    "tag_coverage": ("Whether all contacts of one skill are tagged in a rally.", {
        "match_id": ("TEXT", ""), "set_no": ("INTEGER", ""), "rally": ("INTEGER", ""), "skill": ("TEXT", ""),
        "state": ("TEXT", "complete|partial|...; only complete rallies support percentages")}),
    "player_sets": ("Counts per player and set, the same as on the team site.", {
        "match_id": ("TEXT", ""), "set_no": ("INTEGER", ""), "player": ("INTEGER", ""),
        "on_rallies": ("INTEGER", "rallies on court"), "on_won": ("INTEGER", ""), "on_lost": ("INTEGER", ""),
        "serves": ("INTEGER", ""), "ace": ("INTEGER", ""), "serve_error": ("INTEGER", ""),
        "turns_won": ("INTEGER", "points won while serving"), "best_run": ("INTEGER", "most points in a row on serve; use max, not sum"),
        "received": ("INTEGER", ""), "clean": ("INTEGER", "good passes"), "difficult": ("INTEGER", ""),
        "reception_error": ("INTEGER", ""), "attacks": ("INTEGER", ""), "kill": ("INTEGER", ""),
        "attack_error": ("INTEGER", ""), "blocked": ("INTEGER", ""), "continued": ("INTEGER", ""), "block": ("INTEGER", "block points")}),
    "reports": ("Published match reviews and weekly reports, as text.", {
        "report_id": ("TEXT", "match:<id> or week:<YYYY-Www>"), "language": ("TEXT", "en|ru"), "title": ("TEXT", ""),
        "date": ("TEXT", ""), "body": ("TEXT", "")}),
}
_RENAMED = {"on": "on_rallies", "won": "on_won", "lost": "on_lost", "run": "best_run"}
_INDEXES = (("rallies", "match_id, set_no, rally"), ("on_court", "match_id, set_no, rally"), ("on_court", "player"),
            ("contacts", "match_id, set_no, rally"), ("player_sets", "player"))


def schema_text() -> str:
    out = []
    for table, (about, columns) in SCHEMA.items():
        cols = ", ".join(name + (f" ({text})" if text else "") for name, (_, text) in columns.items())
        out.append(f"{table} -- {about}\n  {cols}")
    return "\n".join(out)


def _json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def _insert(db, table, rows):
    names = list(SCHEMA[table][1])
    rows = [tuple(r.get(n) for n in names) for r in rows]
    db.executemany(f"INSERT INTO {table} VALUES ({','.join('?' * len(names))})", rows)


def _league(db, data):
    names = {r["team"] for r in data["standings"]}
    rows = {}
    for r in (*data["fixtures"], *data["results"]):  # a result replaces its fixture
        if r["home"] in names and r["away"] in names:
            played = r.get("home_sets") is not None and r["status"] == "gespeeld"
            rows[site_model.match_id_of(r)] = {
                "match_id": site_model.match_id_of(r), "date": r["date"], "home": r["home"], "away": r["away"],
                "status": "played" if played else "planned", "home_sets": r.get("home_sets") if played else None,
                "away_sets": r.get("away_sets") if played else None, "home_rallies": r.get("home_rally") if played else None,
                "away_rallies": r.get("away_rally") if played else None}
    _insert(db, "league_matches", rows.values())
    _insert(db, "standings", data["standings"])
    return set(rows)


def _our_matches(db, data, league):
    rows, sets = {}, {}
    for r in (*data["hs11_fixtures"], *data["hs11_results"]):
        mid, home = site_model.match_id_of(r), r["home"] == TEAM
        played = r.get("home_sets") is not None and r["status"] == "gespeeld"
        us, them = (r["home_sets"], r["away_sets"])[::1 if home else -1] if played else (None, None)
        rows[mid] = {"match_id": mid, "date": r["date"], "opponent": r["away"] if home else r["home"], "is_home": int(home),
                     "status": "played" if played else "planned", "competition": "league" if mid in league else "other",
                     "sets_us": us, "sets_them": them,
                     "league_points": nevobo_points(us, them) if played and mid in league else None,
                     "venue": r.get("venue"), "has_rallies": 0}
        sets[mid] = [{"match_id": mid, "set_no": n, "us": s[0 if home else 1], "them": s[1 if home else 0]}
                     for n, s in enumerate(r.get("set_scores") or [], 1)] if played else []
    _insert(db, "matches", rows.values())
    _insert(db, "official_sets", [s for m in sets.values() for s in m])
    return rows


def _seconds(value):
    return float(value) if value not in (None, "") else None


def _video(youtube, row):
    """(link, exact) of one rally. Without an alignment only the first part can be linked, roughly."""
    part = youtube.get(row["video_id"])
    serve, change = _seconds(row["t_serve"]), _seconds(row["t_score_change"]) or _seconds(row["t_end"])
    if not part or (serve is None and change is None) or (not part["aligned"] and row["video_id"] != "part1"):
        return None, None
    own = part["sets"].get(str(row["set"])) or {}
    if own.get("skip"):
        return None, None
    at = (serve - VIDEO_LEAD if serve is not None else change - SCORE_LEAD) + own.get("offset", part["offset"])
    if at < -VIDEO_LEAD:  # before the upload starts
        return None, None
    return f"https://www.youtube.com/watch?v={part['id']}&t={max(0, int(at))}s", int(bool(part["aligned"] or "offset" in own))


def _match(db, folder, mid, person, roles, videos):
    """Everything known from the recording of one match."""
    doc = _json(folder / "statistics.json")
    team, analysis = doc["team"], doc["player_analysis"]
    if team["match_id"] != mid:
        raise ValueError("statistics.json belongs to another match")
    raw = {n: (folder / n).read_bytes() if (folder / n).is_file() else None
           for n in ("rallies.csv", "player-actions.json", "team-sheet.json", "anchors.json", "manifest.json")}
    # New raw files reach main some minutes before the statistics made from them (recordings.yml).
    if any(hashlib.sha256((folder / name).read_bytes()).hexdigest() != digest for name, digest in team["source_sha256"].items()):
        return "the recording changed and its statistics are not updated yet"
    manifest = json.loads(raw["manifest.json"])
    rows = list(csv.DictReader(raw["rallies.csv"].decode("utf-8").splitlines()))
    if analysis and storage.player_inputs_stale(folder, doc):
        analysis = None
    # The video tagger uses the same file, so an upload aligned there is aligned here.
    config = videos / mid / "tagging/videos.json" if videos else None
    config = _json(config) if config and config.is_file() else {}
    youtube = tagger_server.find_youtube(manifest, config)

    anchors = json.loads(raw["anchors.json"]) if raw["anchors.json"] else None
    sheet = json.loads(raw["team-sheet.json"]) if raw["team-sheet.json"] else None
    if sheet:
        team_sheet.validate(sheet)
    states = team_sheet.all_states(sheet, rows, team_sheet.seen_rotations(anchors))
    labels = {(int(k), rally): name for k, s in (((analysis or {}).get("rotations") or {}).get("sets") or {}).items()
              for rally, _, name, _ in s.get("rows", []) if name != "unknown"}

    rallies, court = [], []
    for r in rows:
        at = {"match_id": mid, "set_no": int(r["set"]), "rally": int(r["rally"])}
        state = states.get(f"{r['set']}:{r['rally']}")
        # A substitution without a score leaves a place open: then the line-up is not known.
        known = bool(state) and None not in state["zones"]
        link, exact = _video(youtube, r)
        rallies.append({**at, "serving": r["serving"], "winner": r["winner"], "won": int(r["winner"] == "us"),
                        "us_before": int(r["score_us_before"]), "them_before": int(r["score_them_before"]),
                        "us_after": int(r["score_us_after"]), "them_after": int(r["score_them_after"]),
                        "outcome": r["outcome"], "rotation": labels.get((at["set_no"], at["rally"])),
                        "server": state and state["server"], "lineup_known": int(known),
                        "video_url": link, "video_exact": exact})
        if not known:
            continue
        slots = {shirt: _SLOT[k] for k, shirt in (state["roles"] or {}).items()}
        for zone, shirt in enumerate(state["zones"], 1):
            slot = slots.get(shirt)
            if state["libero"] is not None and shirt == state["libero_for"]:
                shirt, slot = state["libero"], "L"
            court.append({**at, "shirt": shirt, "player": person.get(shirt), "zone": zone, "slot": slot})
    _insert(db, "rallies", rallies)
    _insert(db, "on_court", court)
    _insert(db, "substitutions", [
        {"match_id": mid, "set_no": int(k), "shirt_out": s["out"], "shirt_in": s["in"],
         "us": (s["at_score"] or [None, None])[0], "them": (s["at_score"] or [None, None])[1]}
        for k, entry in (sheet or {"sets": {}})["sets"].items() for s in entry["substitutions"]])

    played = team.get("observed_set_scores") or team["official_set_scores"]
    _insert(db, "played_sets", [{"match_id": mid, "set_no": n, "us": s[0], "them": s[1]} for n, s in enumerate(played, 1)])
    allowed = bool(team["analytical_eligibility"]["season_rate_aggregation"])
    db.execute("UPDATE matches SET has_rallies = 1, youtube_url = ?, rallies_logged = ?, rallies_played = ?, rates_allowed = ? "
               "WHERE match_id = ?", (manifest.get("youtube_url"), len(rows), sum(map(sum, played)), int(allowed), mid))

    if not (analysis and raw["player-actions.json"]):
        return "the published player statistics are missing or older than their inputs"
    contacts, coverage = [], []
    for r in json.loads(raw["player-actions.json"])["rallies"]:
        at = {"match_id": mid, "set_no": r["set"], "rally": r["rally"]}
        coverage += [{**at, "skill": k, "state": v} for k, v in r["coverage"].items()]
        # Opponents' contacts stay out: no data about single players of other teams (docs/public-data-policy.md).
        contacts += [{**at, "contact": a["contact"], "shirt": a["actor"], "player": person.get(a["actor"]),
                      "skill": a["skill"], "result": a["outcome"],
                      **{k: a.get(k) for k in ("serve_type", "attack_type", "attack_from", "target_zone", "touches", "miss")}}
                     for a in r["actions"] if a["side"] == "us" and reliable(a)]
    _insert(db, "contacts", contacts)
    _insert(db, "tag_coverage", coverage)
    if not allowed:
        return None
    stats = player_stats.match_stats(raw["rallies.csv"], raw["player-actions.json"], sheet, anchors, analysis, person, roles)
    if stats is None:
        return "the counts per player are withheld"
    _insert(db, "player_sets", [
        {"match_id": mid, "set_no": s["number"], "player": person[int(shirt)], **{_RENAMED.get(k, k): v for k, v in line.items()}}
        for s in stats for shirt, line in s["players"].items()])
    return None


_SKIP = {"type", "widget", "url", "href", "id", "tone", "kind", "columns", "schema_version", "image", "src", "icon"}
_KEY = re.compile(r"[a-z]+(_[a-z]+)+")  # names of metrics, not text


def report_text(value, language) -> list[str]:
    """The readable text of a report in one language, in order."""
    if isinstance(value, dict):
        if isinstance(value.get("en"), str):
            return [value.get(language) or value["en"]]
        out = []
        for key, item in value.items():
            if key not in _SKIP or isinstance(item, (dict, list)):
                out += ([f"#{key}:"] if str(key).isdigit() else []) + report_text(item, language)
        return out
    if isinstance(value, list):
        if value and not any(isinstance(x, (dict, list)) and not (isinstance(x, dict) and "en" in x) for x in value):
            return [" | ".join(t for x in value for t in report_text(x, language))]  # a table row
        return [t for x in value for t in report_text(x, language)]
    if value is None or isinstance(value, bool) or (isinstance(value, str) and _KEY.fullmatch(value)):
        return []
    return [str(value)]


def _report(path):
    kind, doc = "match" if path.parent.name == "matches" else "week", _json(path)
    hero = doc["editorial"]["hero"]
    return [{"report_id": f"{kind}:{path.stem}", "language": language,
             "title": " ".join(report_text(hero.get("headline") or hero.get("title"), language)),
             "date": doc["metrics"].get("match_date") or doc["metrics"].get("cutoff_exclusive"),
             "body": "\n".join(t for t in report_text(doc["editorial"], language) if t.strip())}
            for language in ("en", "ru")]


def _reports(db, root, season, warnings):
    rows = []
    for path in sorted((root / "reports" / season).glob("*/*.json")):
        try:
            rows += _report(path)
        except (ValueError, KeyError, TypeError, AttributeError, OSError) as exc:
            warnings.append(f"report {path.stem}: can't be read ({type(exc).__name__}: {exc})")
    _insert(db, "reports", rows)
    db.execute("CREATE VIRTUAL TABLE reports_fts USING fts5(report_id UNINDEXED, language UNINDEXED, title, body)")
    db.execute("INSERT INTO reports_fts SELECT report_id, language, title, body FROM reports")


def build(root: Path, target: Path, videos: Path | None = None) -> list[str]:
    """Write the database of the data under `root` to `target`; returns what had to be left out.

    One broken match never hides the others. Without league data nothing is written."""
    root, target = Path(root), Path(target)
    data = _json(root / "data/normalized.json")
    season = _json(root / "data/layout.json")["season"]
    profile = site_model.parse_profile(root / "team-profile.md")
    person = {n: p["numbers"][0] for p in profile for n in p["numbers"]}
    roles = {n: p["role"] for p in profile for n in p["numbers"]}
    index = root / "data/analytics/video/reconciliation.json"
    verified = {m["match_id"] for m in _json(index)["matches"] if m["state"] == "verified"} if index.is_file() else set()
    warnings = []
    target.parent.mkdir(parents=True, exist_ok=True)
    handle, name = tempfile.mkstemp(dir=target.parent, prefix=".building-")
    os.close(handle)
    try:
        db = sqlite3.connect(name, isolation_level=None)
        try:
            db.execute("PRAGMA journal_mode = OFF")
            for table, (_, columns) in SCHEMA.items():
                db.execute(f"CREATE TABLE {table} ({', '.join(f'{n} {t}' for n, (t, _) in columns.items())})")
            db.execute("PRAGMA journal_mode = MEMORY")  # savepoints need a journal
            db.execute("BEGIN")
            _insert(db, "players", [{"player": p["numbers"][0], "position": p["role"], "captain": int(p["captain"])} for p in profile])
            _insert(db, "shirts", [{"shirt": s, "player": p} for s, p in person.items()])
            matches = _our_matches(db, data, _league(db, data))
            for mid in matches:
                folder = root / "data" / season / "matches" / mid
                for step in ("form", "recording"):
                    db.execute("SAVEPOINT step")
                    try:
                        if step == "form":
                            path = folder / "roster.json"
                            if not path.is_file() or not _json(path)["hs11"]["players"]:
                                form = None  # no form, or nobody was entered on it
                            else:
                                form = roster_mod.load_path(path, mid)
                            _insert(db, "rosters", [{"match_id": mid, "shirt": n, "player": person.get(n), "libero": int(p["libero"]),
                                                     "captain": int(p["captain"])} for n, p in roster_mod.by_number(form).items()] if form else [])
                        elif (folder / "statistics.json").is_file():
                            note = _match(db, folder, mid, person, roles, videos) if mid in verified else "the recording is waiting for a check"
                            if note:
                                warnings.append(f"match {mid}: {note}")
                    except (ValueError, KeyError, TypeError, IndexError, AttributeError, OSError) as exc:
                        db.execute("ROLLBACK TO step")
                        warnings.append(f"match {mid}: the {step} can't be read ({type(exc).__name__}: {exc})")
                    db.execute("RELEASE step")
            _reports(db, root, season, warnings)
            for table, columns in _INDEXES:
                db.execute(f"CREATE INDEX {table}_{columns.replace(', ', '_')} ON {table} ({columns})")
            db.execute("COMMIT")
        finally:
            db.close()
        os.replace(name, target)
    finally:
        Path(name).unlink(missing_ok=True)
    return warnings
