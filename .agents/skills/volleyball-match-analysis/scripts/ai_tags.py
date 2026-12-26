#!/usr/bin/env python3
"""Context and validation for AI pre-tags (data/<season>/matches/<id>/ai-tags.jsonl).

The video tagger shows these to people: high confidence = done (green, "AI"),
low confidence = verify (yellow, with the doubts), missing = tag by hand (red).
Format and rules: references/ai-pretag.md.

  python3 ai_tags.py context --match-id 2017335 [--sets 1,2]   # what to analyse, as JSON
  python3 ai_tags.py validate --match-id 2017335                # check the file; prints a summary
"""
import argparse
import csv
import json
import sys
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
sys.path[:0] = [str(REPO / "scripts"), str(REPO / "apps/tagger")]

import rally_details  # noqa: E402
import tag_compile  # noqa: E402
import tagger_server  # noqa: E402
import team_sheet  # noqa: E402


def _paths(season, match_id):
    return tag_compile.paths(REPO, season, match_id)


def _seen(p):
    path = p["published"] / "anchors.json"
    return team_sheet.seen_rotations(json.loads(path.read_text(encoding="utf-8"))) if path.is_file() else {}


def context(season, match_id, sets=None):
    p = _paths(season, match_id)
    manifest = json.loads((p["published"] / "manifest.json").read_text(encoding="utf-8"))
    with (p["published"] / "rallies.csv").open(newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    roster = tag_compile.load_roster(REPO, season, match_id)
    found = tagger_server.find_videos(manifest, match_id, repo=REPO)
    num = lambda v: float(v) if v not in ("", None) else None
    sheet = team_sheet.load(p["sheet"], match_id, roster)
    lineups = team_sheet.all_states(sheet, rows, _seen(p))
    rallies = []
    for r in rows:
        if sets and int(r["set"]) not in sets:
            continue
        rallies.append({
            "set": int(r["set"]), "rally": int(r["rally"]), "video_id": r["video_id"],
            "t_serve": num(r["t_serve"]), "t_end": num(r["t_end"]), "t_score_change": num(r["t_score_change"]),
            "score_before": [int(r["score_us_before"]), int(r["score_them_before"])],
            "score_after": [int(r["score_us_after"]), int(r["score_them_after"])],
            "serving": r["serving"], "winner": r["winner"],
            "line_up": lineups.get(f"{r['set']}:{r['rally']}")})
    return {
        "match_id": match_id, "season": season, "date": manifest["match_date"],
        "team": manifest["team"], "opponent": manifest["opponent"],
        "official_set_scores": manifest["official_set_scores"],
        "roster": roster,
        "team_sheet": {"kit": sheet["kit"], "camera_corner": {s: v["camera_corner"] for s, v in sheet["sets"].items()}}
        if sheet else None,
        "videos": [{"video_id": v["video_id"], "duration_seconds": v["duration_seconds"],
                    "local_path": str(found[v["video_id"]]) if v["video_id"] in found else None}
                   for v in manifest["videos"]],
        "youtube_url": manifest.get("youtube_url"),
        "output": str(p["ai"].relative_to(REPO)),
        "work_dir": f"recordings/work/{match_id}/ai-pretag",
        "rallies": rallies,
    }


def fit_problems(state, rows):
    """AI rally tags that contradict the official score log (rows: "s:r" -> rallies.csv row)."""
    problems = []
    for key, ev in sorted(state["rallies"].items()):
        row = rows.get(key)
        if row is None:
            problems.append(f"rally {key} is not in the published rally log")
            continue
        actor = tag_compile.our_actor(ev["outcome"], row["winner"])
        serving = row["serving"]
        # An ace or serve error is always the serving team's: ace = server won, serve error = server lost.
        if ev["outcome"] in ("ace", "serve_error") and serving in ("us", "them") and actor != serving:
            problems.append(f"rally {key}: {ev['outcome']} does not fit who served ({serving}) and won ({row['winner']})")
        if ev.get("server") is not None and serving == "them":
            problems.append(f"rally {key}: server #{ev['server']} given but the opponent served")
        if ev.get("reception") is not None and serving == "us":
            problems.append(f"rally {key}: reception given but we served")
    return problems


def detail_problems(text, rows, roster):
    """What is wrong with the optional details, line by line. The tagger would silently leave these out."""
    problems = []
    numbers, liberos = (set(roster["numbers"]), set(roster["liberos"])) if roster else (None, set())
    for n, line in enumerate(text.splitlines(), 1):
        ev = json.loads(line) if line.strip() else {}
        if ev.get("type") != "rally" or "details" not in ev:
            continue
        where = f"line {n}, rally {ev['set']}:{ev['rally']}"
        details, dropped = rally_details.clean(ev["details"])
        problems += [f"{where}: details.{name} is not valid" for name in dropped]
        details, notes = rally_details.usable(details, numbers, liberos)
        problems += [f"{where}: details: {note}" for note in notes]
        details, row = details or {}, rows.get(f"{ev['set']}:{ev['rally']}")
        if "received" in details and row and row["serving"] == "them":
            problems.append(f"{where}: details.received is about our serve, but the opponent served")
        if ev["outcome"] in ("ace", "serve_error") and set(details) - {"serve"}:
            problems.append(f"{where}: the serve ended the rally, so details can only hold the serve")
        elif "end" in details and ev["outcome"] not in ("kill", "attack_error", "block"):
            problems.append(f"{where}: details.end needs a rally that an attack ended")
    return problems


def line_up_problems(state, lineups):
    """AI rally tags that contradict the team sheet (lineups: team_sheet.all_states)."""
    problems = []
    for key, ev in sorted(state["rallies"].items()):
        now = lineups.get(key)
        if now is None or None in now["zones"]:
            continue
        on_court = set(now["zones"]) | ({now["libero"]} - {None})
        shirts = {"player": ev.get("player"), "server": ev.get("server"),
                  "reception": (ev.get("reception") or {}).get("player")}
        for field, shirt in shirts.items():
            if shirt is not None and shirt not in on_court:
                problems.append(f"rally {key}: {field} #{shirt} is not on court according to the team sheet")
        if now["server"] is not None and ev.get("server") not in (None, now["server"]):
            problems.append(f"rally {key}: server #{ev['server']}, but the rotation gives #{now['server']}")
    return problems


def validate(season, match_id):
    """Returns (ok, summary)."""
    p = _paths(season, match_id)
    if not p["ai"].is_file():
        return False, {"error": f"{p['ai'].relative_to(REPO)} does not exist"}
    roster = tag_compile.load_roster(REPO, season, match_id)
    try:
        state = tag_compile.load_ai_state(p["ai"], roster)
    except tag_compile.TagError as exc:
        return False, {"error": str(exc)}
    with (p["published"] / "rallies.csv").open(newline="", encoding="utf-8") as fh:
        rows = {f"{r['set']}:{r['rally']}": r for r in csv.DictReader(fh)}
    problems = fit_problems(state, rows) + detail_problems(p["ai"].read_text(encoding="utf-8"), rows, roster)
    try:
        lineups = team_sheet.all_states(team_sheet.load(p["sheet"], match_id, roster), list(rows.values()), _seen(p))
        problems += line_up_problems(state, lineups)
    except team_sheet.SheetError as exc:
        problems.append(f"team sheet: {exc}")
    by_set = {}
    for key, ev in state["rallies"].items():
        s = key.split(":")[0]
        by_set.setdefault(s, Counter())[ev["confidence"]] += 1
    for key in rows:
        s = key.split(":")[0]
        by_set.setdefault(s, Counter())
        if key not in state["rallies"]:
            by_set[s]["untagged"] += 1
    summary = {"file": str(p["ai"].relative_to(REPO)),
               "sets": {s: dict(c) for s, c in sorted(by_set.items())},
               "with_details": sum("details" in ev for ev in state["rallies"].values()),
               "lineups": {s: ev["confidence"] for s, ev in sorted(state["lineups"].items())},
               "problems": problems}
    return not problems, summary


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=("context", "validate"))
    ap.add_argument("--match-id", required=True)
    ap.add_argument("--season", default="2026-27")
    ap.add_argument("--sets", help="comma-separated set numbers (context only)")
    a = ap.parse_args(argv)
    if a.command == "context":
        sets = {int(x) for x in a.sets.split(",")} if a.sets else None
        print(json.dumps(context(a.season, a.match_id, sets), indent=1))
        return 0
    ok, summary = validate(a.season, a.match_id)
    print(json.dumps(summary, indent=1))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
