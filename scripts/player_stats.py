"""Counts per set for the website: playing time, points, errors, serve, reception, rotations.

Input is one match: its rally log, contacts, team sheet, anchors and published player statistics.
Output holds counts only, set by set, so any choice of sets can be added up. Every count says what
was tagged; it is never a share of everything that happened. Shirts that are not in the team
profile get no line of their own. Standard library only.
"""
import csv
import hashlib
import io
import json
from collections import Counter, defaultdict

import team_sheet
from player_analytics import reliable

# Counters of one player in one set. `run` is a maximum, everything else adds up.
COURT = ("on", "won", "lost")  # rallies on court and how they ended
SERVE = ("serves", "ace", "serve_error", "turns_won", "run")
RECEPTION = ("received", "clean", "difficult", "reception_error")
ATTACK = ("attacks", "kill", "attack_error", "blocked", "continued")  # the rest of `attacks` has no known outcome
FIELDS = (*COURT, *SERVE, *RECEPTION, *ATTACK, "block")
_CONTACT = {("serve", "ace"): "ace", ("serve", "error"): "serve_error",
            ("reception", "positive"): "clean", ("reception", "difficult"): "difficult",
            ("reception", "error"): "reception_error", ("attack", "kill"): "kill", ("attack", "error"): "attack_error",
            ("attack", "blocked_terminal"): "blocked", ("attack", "continued"): "continued", ("block", "point"): "block"}
_TOTAL = {"serve": "serves", "reception": "received", "attack": "attacks"}
_ROLE = {"setter": "setter", "outside_1": "outside", "outside_2": "outside", "middle_1": "middle",
         "middle_2": "middle", "opposite": "opposite"}
# Names in docs/hs11-rotation-reference.md.
_SLOT = {"setter": "S", "opposite": "OPP", "outside_1": "OH1", "outside_2": "OH2", "middle_1": "MB1", "middle_2": "MB2"}
SOURCES = ("attack", "ace", "block", "error", "unknown")
CAUSES = ("reception", "own_attack", "own_serve", "their_attack", "other", "unknown")
# What a player should train: compared with the team average over the last matches played.
FOCUS_MATCHES = 3
FOCUS_ERRORS = 2  # more errors than the average gives
FOCUS_CLEAN = 3  # fewer clean passes than the average gives


def source(outcome):
    """How the side that won the rally got its point."""
    return {"kill": "attack", "ace": "ace", "block": "block", "unknown": "unknown"}.get(outcome, "error")


def cause(outcome):
    """What cost us a rally we lost."""
    return {"ace": "reception", "reception_error": "reception", "attack_error": "own_attack", "block": "own_attack",
            "serve_error": "own_serve", "kill": "their_attack", "unknown": "unknown"}.get(outcome, "other")


def on_court(state):
    """The six on court before the serve, with the libero in for the player they replace."""
    six = [p for p in state["zones"] if p is not None]
    if state["libero"] is not None and state["libero_for"] in six:
        six[six.index(state["libero_for"])] = state["libero"]
    return six


def _serve_turns(rows, servers, players):
    """Points won in a row by one server. A rally that is not logged ends the turn."""
    turn = None
    for r in rows:
        server, n = servers.get(r["rally"]), int(r["rally"])
        if server is None or turn is None or turn["server"] != server or turn["next"] != n:
            turn = server and {"server": server, "won": 0}
        if turn:
            turn["next"] = n + 1
            if r["winner"] == "us":
                turn["won"] += 1
                players[server]["turns_won"] += 1
                players[server]["run"] = max(players[server]["run"], turn["won"])


def set_stats(number, rows, contacts, states, rotation, listed, role_of):
    """One set. rows: its rallies in order; contacts: {rally: our reliable contacts};
    rotation: {rally: (serving side, rotation)} as published, for the rallies where both are known."""
    lines = defaultdict(lambda: dict.fromkeys(FIELDS, 0))
    points = {"won": Counter(), "lost": Counter()}
    lost_by = Counter()
    rotations, lineups, servers, roles = {}, Counter(), {}, {}
    for r in rows:
        key, won = r["rally"], r["winner"] == "us"
        points["won" if won else "lost"][source(r["outcome"])] += 1
        if not won:
            lost_by[cause(r["outcome"])] += 1
        state = states.get(f"{number}:{key}")
        if state:
            for shirt in on_court(state):
                lines[shirt]["on"] += 1
                lines[shirt]["won" if won else "lost"] += 1
            servers[key] = state["server"]
            if state["roles"]:
                worn = {_SLOT[k]: v if v in listed else None for k, v in state["roles"].items()}
                worn["L"] = state["libero"] if state["libero"] in listed else None
                lineups[json.dumps(worn, sort_keys=True)] += 1
        serving, name = rotation.get(int(key), (None, None))
        if name:
            cell = rotations.setdefault(name, {"receive": [0, 0], "serve": [0, 0], "lost": Counter()})
            pair = cell["serve" if serving == "us" else "receive"]
            pair[0] += won
            pair[1] += 1
            if not won:
                cell["lost"][cause(r["outcome"])] += 1
        for a in contacts.get(int(key), []):
            shirt, field = a["actor"], _CONTACT.get((a["skill"], a["outcome"]))
            if shirt is None:
                continue
            if a["skill"] in _TOTAL:
                lines[shirt][_TOTAL[a["skill"]]] += 1
            if field:
                lines[shirt][field] += 1
            if a["skill"] == "attack":
                worn = next((k for k, v in ((state or {}).get("roles") or {}).items() if v == shirt), None)
                role = _ROLE.get(worn) or role_of.get(shirt)
                if role:
                    cell = roles.setdefault(role, dict.fromkeys(ATTACK, 0))
                    cell["attacks"] += 1
                    if field:
                        cell[field] += 1
    _serve_turns(rows, servers, lines)
    players = {str(n): line for n, line in sorted(lines.items()) if n in listed}
    team = {f: sum(line[f] for line in lines.values()) for f in (*SERVE[:3], *RECEPTION, *ATTACK, "block")}
    return {
        "number": number, "rallies": len(rows), "court": sum(f"{number}:{r['rally']}" in states for r in rows),
        "tagged": sum(bool(contacts.get(int(r["rally"]))) for r in rows),
        "points": {side: {k: c[k] for k in SOURCES} for side, c in points.items()},
        "lost_by": {k: lost_by[k] for k in CAUSES},
        "rotations": {n: {**c, "lost": {k: c["lost"][k] for k in CAUSES}} for n, c in sorted(rotations.items())},
        "lineups": [{"shirts": json.loads(k), "rallies": n} for k, n in lineups.most_common()],
        "roles": roles, "team": team, "players": players,
    }


def match_stats(rallies_csv, actions_json, sheet, anchors, analysis, listed, role_of):
    """Stats of one match, or None when the contacts are not the ones behind the published statistics.

    rallies_csv and actions_json are bytes; sheet and anchors are parsed; analysis is `player_analysis`."""
    published = (analysis or {}).get("players") or {}
    if not published.get("performance_allowed"):
        return None
    digest = {"actions": hashlib.sha256(actions_json).hexdigest(), "rallies": hashlib.sha256(rallies_csv).hexdigest()}
    if digest != {"actions": published["action_sha256"], "rallies": published["source_sha256"]["rallies.csv"]}:
        return None
    rows = list(csv.DictReader(io.StringIO(rallies_csv.decode("utf-8"))))
    contacts = {(r["set"], r["rally"]): [a for a in r["actions"] if a["side"] == "us" and reliable(a)]
                for r in json.loads(actions_json)["rallies"]}
    states = team_sheet.all_states(sheet, rows, team_sheet.seen_rotations(anchors))
    labels = ((analysis.get("rotations") or {}).get("sets")) or {}
    out = []
    for n in sorted({int(r["set"]) for r in rows}):
        mine = sorted((r for r in rows if int(r["set"]) == n), key=lambda r: int(r["rally"]))
        out.append(set_stats(n, mine, {k[1]: v for k, v in contacts.items() if k[0] == n}, states,
                             {rally: (serving, name) for rally, serving, name, _ in (labels.get(str(n)) or {}).get("rows", [])
                              if "unknown" not in (serving, name)}, listed, role_of))
    return out


def total(sets, number):
    """One player over several sets."""
    out = dict.fromkeys(FIELDS, 0)
    for s in sets:
        for k, v in (s["players"].get(str(number)) or {}).items():
            out[k] = max(out[k], v) if k == "run" else out[k] + v
    return out


def focus(number, season):
    """Where a player gives away most compared with the team average, or None.

    season: [(match id, sets)], oldest first. The average is that of the whole team this season."""
    team = Counter()
    for _, sets in season:
        for s in sets:
            team.update(s["team"])
    # Contacts count even where the line-up does not show the player on court.
    played = [(mid, sets) for mid, sets in season if any(total(sets, number).values())][-FOCUS_MATCHES:]
    if not played:
        return None
    mine = total([s for _, sets in played for s in sets], number)
    found = []
    for skill, tries, parts, least in (("serve", "serves", ("serve_error",), FOCUS_ERRORS),
                                       ("reception", "received", ("reception_error",), FOCUS_ERRORS),
                                       ("attack", "attacks", ("attack_error", "blocked"), FOCUS_ERRORS),
                                       ("clean", "received", ("clean",), FOCUS_CLEAN)):
        if not mine[tries] or not team[tries]:
            continue
        count, usual = sum(mine[p] for p in parts), mine[tries] * sum(team[p] for p in parts) / team[tries]
        gap = usual - count if skill == "clean" else count - usual
        if gap >= least:
            found.append((gap, {"skill": skill, "count": count, "attempts": mine[tries], "usual": round(usual)}))
    best = max(found, key=lambda x: x[0], default=(0, None))[1]
    return {"match_ids": [mid for mid, _ in played], "weakest": best,
            "tagged": mine["serves"] + mine["received"] + mine["attacks"]}
