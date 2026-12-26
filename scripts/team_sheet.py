#!/usr/bin/env python3
"""Team sheet: what the team tells us about a match before its video is analysed.

data/<season>/matches/<id>/team-sheet.json holds, per set, the starting six by
zone, the setter, the libero, the first server, the substitutions and the corner
the camera stood in. From it and the score log the rules give, for every rally up
to the first gap in the log, who is on court, who serves and who should pass. It
is public: shirt numbers only, no names and no free text.

  team_sheet.py questions --match-id ID              what to ask before the analysis (JSON)
  team_sheet.py save --match-id ID --answers FILE    validate the answers and store them (- = stdin)
  team_sheet.py show --match-id ID                   on-court six and server per rally
  team_sheet.py check --match-id ID                  validate a stored sheet
"""
import argparse
import csv
import datetime as dt
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import roster as roster_mod  # noqa: E402

VERSION = "1.0"
NAME = "team-sheet.json"
CORNERS = ("left", "right", "centre", "other")
LABEL_BY_SETTER_ZONE = {1: "R1", 6: "R2", 5: "R3", 4: "R4", 3: "R5", 2: "R6"}
# Service order from the setter (docs/hs11-rotation-reference.md).
ROLES = ("setter", "outside_1", "middle_2", "opposite", "outside_2", "middle_1")
# Who passes, left to right seen from behind HS11, per rotation when receiving.
PASSING = {"R1": ("outside_2", "libero", "outside_1"), "R2": ("outside_2", "libero", "outside_1"),
           "R3": ("outside_2", "outside_1", "libero"), "R4": ("outside_2", "outside_1", "libero"),
           "R5": ("outside_1", "libero", "outside_2"), "R6": ("outside_1", "outside_2", "libero")}
BACK_ROW = (0, 4, 5)  # indexes of zones 1, 5 and 6
KIT = re.compile(r"[a-z]+(?:[ /-][a-z]+){0,3}")


class SheetError(ValueError):
    pass


def need(ok, msg):
    if not ok:
        raise SheetError(msg)


def _shirt(v):
    return type(v) is int and 0 <= v <= 999


def _keys(obj, keys, where):
    need(isinstance(obj, dict), f"{where} must be an object")
    need(set(obj) == set(keys), f"{where} needs exactly the keys {', '.join(keys)}")


def _validate_set(s, where, numbers, liberos):
    _keys(s, ("zones", "setter", "libero", "libero_for", "first_server", "camera_corner", "substitutions"), where)
    zones = s["zones"]
    need(isinstance(zones, list) and len(zones) == 6 and all(map(_shirt, zones)) and len(set(zones)) == 6,
         f"{where}: zones must be six different shirts, zone 1 to 6")
    need(s["setter"] in zones, f"{where}: the setter must be one of the starting six")
    need(s["libero"] is None or (_shirt(s["libero"]) and s["libero"] not in zones),
         f"{where}: the libero is a shirt outside the starting six, or null")
    need(isinstance(s["libero_for"], list) and len(set(s["libero_for"])) == len(s["libero_for"]) <= 2
         and all(map(_shirt, s["libero_for"])), f"{where}: libero_for lists at most two shirts")
    need(s["libero"] is not None or not s["libero_for"], f"{where}: libero_for needs a libero")
    need(s["first_server"] in ("us", "them"), f"{where}: first_server must be us or them")
    need(s["camera_corner"] is None or s["camera_corner"] in CORNERS,
         f"{where}: camera_corner must be one of {', '.join(CORNERS)}, or null")
    need(isinstance(s["substitutions"], list), f"{where}: substitutions must be a list")
    court, used, last = list(zones), set(zones), None
    for n, sub in enumerate(s["substitutions"], 1):
        at = f"{where} substitution {n}"
        _keys(sub, ("out", "in", "at_score"), at)
        need(_shirt(sub["out"]) and _shirt(sub["in"]) and sub["in"] not in court, f"{at}: the player coming in is already on court")
        need(sub["in"] != s["libero"], f"{at}: a libero change is not a substitution")
        need(sub["out"] in court, f"{at}: #{sub['out']} is not on court")
        score = sub["at_score"]
        need(score is None or (isinstance(score, list) and len(score) == 2 and all(type(x) is int and 0 <= x <= 99 for x in score)),
             f"{at}: at_score is [us, them] when it happened, or null when unknown")
        if score is not None:
            need(last is None or (score[0] >= last[0] and score[1] >= last[1]), f"{at}: list substitutions in order")
            last = score
        court[court.index(sub["out"])] = sub["in"]
        used.add(sub["in"])
    need(set(s["libero_for"]) <= used, f"{where}: libero_for names a player who was not on court")
    if numbers is not None:
        bad = sorted((used | ({s["libero"]} - {None})) - numbers)
        need(not bad, f"{where}: #{', #'.join(map(str, bad))} not on the DWF match roster")
        need(not (used & liberos), f"{where}: a registered libero cannot be in the six or substitute")


def validate(doc, match_id=None, roster=None):
    """Raise SheetError unless doc is a well-formed sheet. roster: roster.summary() or None."""
    _keys(doc, ("schema_version", "season", "match_id", "source", "confirmed_on", "kit", "sets"), "team sheet")
    need(doc["schema_version"] == VERSION, f"schema_version must be {VERSION}")
    need(isinstance(doc["season"], str) and re.fullmatch(r"\d{4}-\d{2}", doc["season"]), "season must look like 2026-27")
    need(isinstance(doc["match_id"], str) and doc["match_id"].isdecimal() and match_id in (None, doc["match_id"]),
         "match_id does not fit")
    need(doc["source"] == "team", 'source must be "team"')
    try:
        dt.date.fromisoformat(doc["confirmed_on"])
    except (TypeError, ValueError):
        raise SheetError("confirmed_on must be a date (YYYY-MM-DD)") from None
    _keys(doc["kit"], ("us", "libero", "them"), "kit")
    need(all(v is None or (isinstance(v, str) and len(v) <= 30 and KIT.fullmatch(v)) for v in doc["kit"].values()),
         "kit values are colours in lower-case English, or null")
    need(isinstance(doc["sets"], dict) and doc["sets"] and all(k in "12345" and len(k) == 1 for k in doc["sets"]),
         "sets must be keyed 1 to 5")
    numbers = set(roster["numbers"]) if roster else None
    liberos = set(roster.get("liberos") or []) if roster else set()
    for k, s in sorted(doc["sets"].items()):
        _validate_set(s, f"set {k}", numbers, liberos)
    return doc


def load(path, match_id=None, roster=None):
    """The validated sheet, or None when there is no file."""
    path = Path(path)
    if not path.is_file():
        return None
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as exc:
        raise SheetError(f"{path.name}: unreadable JSON") from exc
    return validate(doc, match_id, roster)


def states(entry, rows, seen=None):
    """{rally: state before the serve} for one set, up to the first gap in the score log.

    seen: {rally: "R1".."R6"}, rotations somebody saw on video (the checkpoints in anchors.json). From
    such a rally on they win over the order that follows from the score: a team can skip a serve.

    A slot is None from the start when a substitution there has no known score.
    Raises SheetError when the sheet and the score log disagree on the first server.
    """
    rows = sorted(rows, key=lambda r: int(r["rally"]))
    zones = list(entry["zones"])
    setter = zones.index(entry["setter"])  # the setter's place in the rotation; survives a substitution
    unclear = set()
    for sub in entry["substitutions"]:
        if sub["at_score"] is None or unclear & {sub["out"]}:
            unclear |= {sub["out"], sub["in"]}
    pending = [s for s in entry["substitutions"] if s["at_score"] is not None]
    # Standard order: the libero covers exactly the two middles.
    middles = {zones[(setter + 2) % 6], zones[(setter + 5) % 6]}
    for sub in entry["substitutions"]:
        if sub["out"] in middles:
            middles.add(sub["in"])
    standard = set(entry["libero_for"]) <= middles
    out, score, serving = {}, (0, 0), entry["first_server"]
    for r in rows:
        before = (int(r["score_us_before"]), int(r["score_them_before"]))
        if before != score:
            break
        need(r["serving"] in (serving, "unknown") or before != (0, 0),
             f"set {r['set']}: the sheet says {serving} served first, the score log says {r['serving']}")
        if r["serving"] not in (serving, "unknown"):
            break
        while pending and sum(pending[0]["at_score"]) <= sum(before):
            sub = pending.pop(0)
            if sub["out"] in zones:
                zones[zones.index(sub["out"])] = sub["in"]
        label_seen = (seen or {}).get(int(r["rally"]))
        if label_seen:
            turn = (setter + 1 - next(z for z, x in LABEL_BY_SETTER_ZONE.items() if x == label_seen)) % 6
            zones, setter = zones[turn:] + zones[:turn], (setter - turn) % 6
        known = [None if p in unclear else p for p in zones]
        serves = serving == "us"
        covered = next((known[i] for i in BACK_ROW if zones[i] in entry["libero_for"] and not (serves and i == 0)), None)
        roles = {role: known[(setter + i) % 6] for i, role in enumerate(ROLES)}
        label = LABEL_BY_SETTER_ZONE[setter + 1]
        passing = None
        if not serves and standard and entry["libero"] is not None:
            passing = [entry["libero"] if x == "libero" else roles[x] for x in PASSING[label]]
        out[int(r["rally"])] = {
            "rotation": label, "zones": known, "serving": serving, "server": known[0] if serves else None,
            "libero": entry["libero"], "libero_for": covered, "roles": roles if standard else None,
            "passing_left_to_right": passing}
        if r["winner"] == "us" and not serves:
            zones = zones[1:] + zones[:1]
            setter = (setter - 1) % 6
        serving, score = r["winner"], (int(r["score_us_after"]), int(r["score_them_after"]))
    return out


def all_states(doc, rows, seen=None):
    """{"set:rally": state} for the whole match. seen: {set: {rally: label}}, see states()."""
    out = {}
    for k, entry in (doc or {"sets": {}})["sets"].items():
        mine = [r for r in rows if str(r["set"]) == k]
        out.update({f"{k}:{n}": s for n, s in states(entry, mine, (seen or {}).get(k)).items()})
    return out


def seen_rotations(anchors):
    """{set: {rally: label}}: the rotations in anchors.json that somebody saw during a set."""
    return {k: {c["rally"]: c["label"] for c in s.get("checkpoints") or [] if c.get("source") == "observed" and c.get("label")}
            for k, s in ((anchors or {}).get("sets") or {}).items()}


def tag_events(doc, rows):
    """The sheet as tagger events: {"lineups": {set: ev}, "subs": {id: ev}}.

    A set whose first rally is not logged, or has no time, gives no line-up. A
    substitution without a score gives no event, and neither does its set's
    line-up: the rotation shown would be wrong for part of the set.
    """
    lineups, subs = {}, {}
    for k, s in (doc or {"sets": {}})["sets"].items():
        first = next((r for r in rows if str(r["set"]) == k and int(r["rally"]) == 1), None)
        at = first and (first["t_serve"] or first["t_score_change"])
        if not at or any(x["at_score"] is None for x in s["substitutions"]):
            continue
        state = states(s, [first])[1]
        lineups[k] = {"type": "lineup", "set": int(k), "zones": list(s["zones"]), "setter": s["setter"],
                      "libero": s["libero"], "libero_for": state["libero_for"], "first_server": s["first_server"],
                      "video_id": first["video_id"], "time": float(at), "source": "sheet"}
        for n, sub in enumerate(s["substitutions"], 1):
            subs[f"sheet-{k}-{n}"] = {"type": "sub", "id": f"sheet-{k}-{n}", "set": int(k),
                                      "before_rally": sum(sub["at_score"]) + 1,
                                      "out": sub["out"], "in": sub["in"], "source": "sheet"}
    return {"lineups": lineups, "subs": subs}


# ------------------------------------------------------------------ command line

def _match(repo, season, match_id):
    folder = Path(repo) / "data" / season / "matches" / match_id
    rfile = folder / "roster.json"
    roster = roster_mod.load_path(rfile, match_id)
    rows = []
    if (folder / "rallies.csv").is_file():
        with (folder / "rallies.csv").open(newline="", encoding="utf-8") as fh:
            rows = list(csv.DictReader(fh))
    return folder, roster_mod.summary(roster) if roster else None, rows


def _set_count(repo, folder, match_id):
    if (folder / "manifest.json").is_file():
        return len(json.loads((folder / "manifest.json").read_text(encoding="utf-8"))["official_set_scores"])
    from analyze_recordings import official_match
    data = json.loads((Path(repo) / "data/normalized.json").read_text(encoding="utf-8"))
    return len(official_match(data, match_id)[2])


def _previous(folder, match_id):
    """The latest other sheet of the season: a starting point to confirm, never an answer."""
    docs = []
    for path in folder.parent.glob(f"*/{NAME}"):
        if path.parent.name != match_id:
            try:
                docs.append(load(path))
            except SheetError:
                continue
    return max(docs, key=lambda d: (d["confirmed_on"], d["match_id"]), default=None)


def questions(repo, season, match_id):
    folder, roster, rows = _match(repo, season, match_id)
    sheet = load(folder / NAME, match_id, roster)
    first = {r["set"]: r["serving"] for r in rows if r["rally"] == "1" and r["serving"] in ("us", "them")}
    todo = [str(n) for n in range(1, _set_count(repo, folder, match_id) + 1) if not sheet or str(n) not in sheet["sets"]]
    previous = _previous(folder, match_id)
    ask = [
        {"id": "zones", "per_set": True, "ask": "Starting six by zone: 1 right back (serves first), 2 right front, 3 middle front, 4 left front, 5 left back, 6 middle back. Same as the previous set?"},
        {"id": "setter", "per_set": True, "ask": "Which of the six is the setter?"},
        {"id": "libero", "per_set": True, "ask": "Libero shirt, and which one or two players the libero replaces in the back row?"},
        {"id": "first_server", "per_set": True, "ask": "Who served first, us or them?"},
        {"id": "substitutions", "per_set": True, "ask": "Every substitution in order: who went out, who came in, at what score (us-them). Say so if the score is unknown. Include players who came back."},
        {"id": "camera_corner", "per_set": True, "ask": "Which corner behind our side was the camera in, seen from behind our team: left, right, centre or other?"},
        {"id": "kit", "per_set": False, "ask": "Shirt colours: ours, our libero's, the opponent's?"},
        {"id": "anything_else", "per_set": False, "ask": "Anything unusual: a borrowed or changed shirt number, a player out of position, a different line-up system, a moved camera, missing video? (Used for the analysis; not stored in the public sheet.)"},
        {"id": "youtube_url", "per_set": False, "ask": "YouTube link of the recording, if there is one?"},
    ]
    return {"match_id": match_id, "file": str((folder / NAME).relative_to(repo)), "complete": not todo,
            "sets_to_ask": todo, "roster": roster, "first_server_in_log": first,
            "previous_sheet": previous, "questions": ask if todo else []}


def save(repo, season, match_id, answers):
    """Merge answers ({"kit": ..., "sets": {...}}) into the stored sheet and write it."""
    folder, roster, rows = _match(repo, season, match_id)
    need(isinstance(answers, dict) and set(answers) <= {"kit", "sets"}, "answers may hold only kit and sets")
    old = load(folder / NAME, match_id, roster) or {"kit": {"us": None, "libero": None, "them": None}, "sets": {}}
    doc = {"schema_version": VERSION, "season": season, "match_id": match_id, "source": "team",
           "confirmed_on": dt.date.today().isoformat(),
           "kit": {**old["kit"], **(answers.get("kit") or {})},
           "sets": dict(sorted({**old["sets"], **(answers.get("sets") or {})}.items()))}
    validate(doc, match_id, roster)
    count = _set_count(repo, folder, match_id)
    need(all(int(k) <= count for k in doc["sets"]), f"this match has {count} sets")
    for k, entry in doc["sets"].items():
        for sub in entry["substitutions"]:
            mine = [r for r in rows if r["set"] == k]
            seen = {(int(r["score_us_before"]), int(r["score_them_before"])) for r in mine}
            # Only a set logged without gaps can prove that a score never happened.
            whole = bool(mine) and [int(r["rally"]) for r in mine] == list(range(1, len(mine) + 1))
            need(sub["at_score"] is None or not whole or tuple(sub["at_score"]) in seen,
                 f"set {k}: the score was never {sub['at_score']} (us-them)")
    all_states(doc, rows)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / NAME).write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
    return folder / NAME


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=("questions", "save", "show", "check"))
    ap.add_argument("--match-id", required=True)
    ap.add_argument("--season", default="2026-27")
    ap.add_argument("--answers", help="JSON file with the answers, - for stdin (save)")
    ap.add_argument("--root", default=str(HERE.parent))
    a = ap.parse_args(argv)
    try:
        if a.command == "questions":
            print(json.dumps(questions(a.root, a.season, a.match_id), indent=1))
            return 0
        if a.command == "save":
            need(a.answers, "save needs --answers")
            raw = sys.stdin.read() if a.answers == "-" else Path(a.answers).read_text(encoding="utf-8")
            print(json.dumps({"saved": str(save(a.root, a.season, a.match_id, json.loads(raw)))}))
            return 0
        folder, roster, rows = _match(a.root, a.season, a.match_id)
        doc = load(folder / NAME, a.match_id, roster)
        need(doc, f"no {NAME} for match {a.match_id}")
        st = all_states(doc, rows)
        serves = sum(r["serving"] == "us" for r in rows)
        print(json.dumps({"sets": sorted(doc["sets"]), "rallies": len(rows), "rallies_with_line_up": len(st),
                          "our_serves": serves, "servers_known": sum(s["server"] is not None for s in st.values()),
                          **({"states": st} if a.command == "show" else {})}, indent=1))
        return 0
    except (SheetError, roster_mod.RosterError, OSError, ValueError, KeyError) as exc:
        print(f"TEAM_SHEET_ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
