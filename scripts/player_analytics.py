#!/usr/bin/env python3
"""Deterministic scored-rally player analytics; see docs/data-contract.md."""
import argparse
import csv
import hashlib
import io
import json
import math
import sys
from collections import Counter
from pathlib import Path

from rally_details import ATTACK_FROM, ATTACK_TYPES, MISSES, POSITIONS, SERVE_TYPES

TEAM = "Spaarnestad HS 11"
OUTCOMES = {
    "serve": ("ace", "error", "in_play"),
    "reception": ("positive", "difficult", "error"),
    "attack": ("kill", "error", "blocked_terminal", "continued"),
    "set": ("playable", "limited", "error"),
    "block": ("point", "touch", "error", "no_touch"),
    "dig": ("controlled", "difficult", "error"),
}
TERMINAL = {("serve", "ace"): True, ("attack", "kill"): True,
            ("block", "point"): True, ("attack", "blocked_terminal"): False}
PAIRS = [frozenset((("serve", "ace"), ("reception", "error"))),
         frozenset((("attack", "blocked_terminal"), ("block", "point")))]
# Contacts that tried to stop an attack that scored anyway: they may follow the kill.
LOST_DEFENCE = {("block", "touch"), ("block", "no_touch"), ("block", None), ("dig", "error"), ("dig", None)}
# Optional contact fields: the skills they belong to, and what they may hold.
OPTIONAL = {
    "attack_phase": (("attack",), ("first", "transition")),
    "target_zone": (("serve", "attack"), range(1, 7)),
    "set_destination": (("set",), range(0, 1000)),
    "serve_type": (("serve",), SERVE_TYPES),
    "miss": (("serve", "attack"), MISSES),
    "overpass": (("reception",), (True,)),
    "attack_type": (("attack",), ATTACK_TYPES),
    "attack_from": (("attack",), ATTACK_FROM),
    "touches": (("attack",), range(1, 4)),
    "undefended": (("attack",), (True,)),
    "cover": (("dig",), (True,)),
    "tagged": (("serve", "reception", "attack", "set", "block", "dig"), ("new", "filled")),
}
REVIEW = ("not_reviewed", "partial", "complete")
GOOD = ("high", "medium")
CONFIDENCE = (*GOOD, "low", "unknown")


class Invalid(ValueError):
    pass


def require(ok, label):
    if not ok:
        raise Invalid(label)


def exact(obj, fields, label, optional=()):
    require(isinstance(obj, dict) and set(obj) - set(optional) == set(fields.split()), label)


def allowed_value(value, values):
    """In values, of the same type: True is not 1."""
    return any(type(value) is type(v) and value == v for v in values)


def integer(value, low, high):
    return type(value) is int and low <= value <= high


def number(value, low, high):
    return type(value) in (int, float) and math.isfinite(value) and low <= value <= high


def digest(data):
    return hashlib.sha256(data).hexdigest()


def strict_json(raw):
    def pairs(items):
        obj = dict(items)
        require(len(obj) == len(items), "duplicate JSON key")
        return obj
    def bad(_):
        raise Invalid("non-finite JSON")
    return json.loads(raw, object_pairs_hook=pairs, parse_constant=bad)


def rate(n, d):
    return {"numerator": n, "denominator": d, "rate": n / d if d else None}


def reliable(a):
    return a["observation"] == "observed" and a["confidence"] in GOOD


def roster_numbers(roster):
    """Numbered HS11 entries of a validated DWF roster (see scripts/roster.py)."""
    return {p["number"]: p for p in roster["hs11"]["players"] if p["number"] is not None}


def calculate(actions_bytes, rallies_bytes, manifest_bytes, match_bytes, *, candidate=False, roster=None):
    doc, manifest, match = map(strict_json, (actions_bytes, manifest_bytes, match_bytes))
    exact(doc, "schema_version season match_id team source_sha256 participants participants_complete rallies replay_windows", "action document fields", optional=("positions", "positions_by_set"))
    require(doc["schema_version"] == "1.0" and doc["team"] == TEAM, "schema/team")
    require(isinstance(manifest, dict) and isinstance(match, dict), "source shapes")
    require(type(doc["season"]) is str and type(doc["match_id"]) is str
            and doc["match_id"].isdigit() and
            doc["match_id"] == str(manifest["nevobo_match_id"]) == match["match_id"]
            and doc["season"] == manifest["season"] == match["season"]
            and manifest["team"] == TEAM, "source identity")
    hashes = {"match.json": digest(match_bytes), "manifest.json": digest(manifest_bytes),
              "rallies.csv": digest(rallies_bytes)}
    require(doc["source_sha256"] == hashes, "annotation source hash mismatch")
    require(all(match["source_sha256"].get(k) == hashes[k]
                for k in ("manifest.json", "rallies.csv"))
            and manifest["sha256"].get("rallies.csv") == hashes["rallies.csv"],
            "approved source hash mismatch")
    require(manifest["status"] == "finalized" and
            (manifest["approved_for_publication"] is True or
             (candidate and manifest["approved_for_publication"] is False)),
            "source not approved")
    if candidate:
        require(match.get("reconciliation", {}).get("state") == "verified" or
                (match.get("reconciliation", {}).get("state") == "pending_review"
                 and match.get("effective_rate_eligibility") is False
                 and isinstance(match.get("sets"), list)
                 and bool(match["reconciliation"].get("reasons"))),
                "candidate requires a validated local score snapshot (--check)")
    flags = match["analytical_eligibility"]
    require(all(type(flags[k]) is bool for k in
                ("score_flow", "technical_observations", "season_rate_aggregation"))
            and flags["score_flow"], "invalid source eligibility")
    allowed = flags["technical_observations"]
    scores = manifest["official_set_scores"]
    require(scores == match["inputs"]["official_set_scores"]
            and isinstance(scores, list) and len(scores) in (3, 4, 5)
            and all(isinstance(s, list) and len(s) == 2
                    and all(integer(x, 0, 999) for x in s) for s in scores),
            "official set scores")
    chronology = manifest.get("observed_chronology")
    if chronology is not None:
        scores = chronology["set_scores"]
        require(scores == match.get("observed_set_scores") == match["inputs"].get("observed_set_scores"),
                "observed chronology mismatch")
    else:
        require("observed_set_scores" not in match, "observed chronology mismatch")
    expected = sum(map(sum, scores))
    require(expected == match["expected_rallies"], "official rally total")
    videos = {}
    for v in manifest["videos"]:
        require(type(v["video_id"]) is str and v["video_id"] not in videos
                and number(v["duration_seconds"], 0.001, 1e9), "source video")
        videos[v["video_id"]] = v["duration_seconds"]

    def timestamp(v, t, label):
        require(type(v) is str and v in videos and number(t, 0, videos[v]), label)

    rows = {}
    reader = csv.DictReader(io.StringIO(rallies_bytes.decode("utf-8"), newline=""))
    for row in reader:
        key = int(row["set"]), int(row["rally"])
        require(1 <= key[0] <= len(scores) and 1 <= key[1] <= sum(scores[key[0]-1])
                and key not in rows and row["winner"] in ("us", "them")
                and row["serving"] in ("us", "them", "unknown"), "invalid source rally")
        rows[key] = row
    require(len(rows) == match["logged_rallies"], "source logged count")
    participants = doc["participants"]
    require(isinstance(participants, list) and all(integer(p, 0, 999) for p in participants)
            and len(set(participants)) == len(participants)
            and type(doc["participants_complete"]) is bool, "participants")
    people = set(participants)
    listed = None
    if roster is not None:
        # The official match form is the authority on who could play: a shirt
        # read from video that is not on it is a misread, never a new player.
        require(roster.get("match_id") == doc["match_id"], "roster identity")
        listed = roster_numbers(roster)
        unlisted = sorted(people - set(listed))
        require(not unlisted, "participant not on official DWF roster: "
                + ", ".join(f"#{n}" for n in unlisted))
    positions = doc.get("positions", {})
    # Older files give one position per shirt for the whole match, newer ones one per set.
    by_set = doc.get("positions_by_set", {})
    require(isinstance(by_set, dict) and not (positions and by_set), "positions")
    require(set(by_set) <= {str(n + 1) for n in range(len(manifest["official_set_scores"]))}, "positions: set")
    for here in (positions, *by_set.values()):
        require(isinstance(here, dict) and all(k.isascii() and k.isdigit() and str(int(k)) == k and int(k) <= 999
                                               and v in POSITIONS for k, v in here.items()), "positions")
        require(listed is None or all(int(k) in listed for k in here), "position not on official DWF roster")
    replays = doc["replay_windows"]
    require(isinstance(replays, list), "replay windows")
    replay_by_video = {}
    for i, r in enumerate(replays):
        label = f"replay window {i}"
        exact(r, "video_id start end", label)
        timestamp(r["video_id"], r["start"], label)
        timestamp(r["video_id"], r["end"], label)
        require(r["start"] < r["end"], label)
        replay_by_video.setdefault(r["video_id"], []).append((r["start"], r["end"]))
    for windows in replay_by_video.values():
        windows.sort()
        require(all(a[1] < b[0] for a, b in zip(windows, windows[1:])), "overlapping replays")

    coverage = {s: Counter() for s in OUTCOMES}
    skill_actions = {s: [] for s in OUTCOMES}
    eligible = {s: [] for s in OUTCOMES}
    lineup = {p: Counter() for p in people}
    review = Counter()
    seen = set()
    last_key = (0, 0)
    last_times = {}
    verified_lineups = 0
    prior_ends = {}
    sets = {i: Counter() for i in range(1, len(scores)+1)}
    require(isinstance(doc["rallies"], list), "rallies")
    for i, r in enumerate(doc["rallies"]):
        label = f"rally record {i}"
        exact(r, "set rally review coverage actions on_court", label)
        require(type(r["set"]) is int and type(r["rally"]) is int, label)
        key = r["set"], r["rally"]
        require(key in rows and key > last_key and key not in seen, label + ": ordering/source")
        last_key = key
        seen.add(key)
        source = rows[key]
        review_status = r["review"]
        require(review_status in REVIEW, label + ": review")
        review[review_status] += 1
        sets[key[0]][review_status] += 1
        require(isinstance(r["coverage"], dict) and set(r["coverage"]) == set(OUTCOMES)
                and all(v in REVIEW for v in r["coverage"].values()), label + ": coverage")
        # A partial rally may have fully reviewed skills, such as its single serve.
        if review_status == "not_reviewed":
            require(all(v == "not_reviewed" for v in r["coverage"].values()),
                    label + ": coverage exceeds review")
        require(isinstance(r["actions"], list), label + ": actions")
        on = r["on_court"]
        players = None
        timing_reliable = source.get("timing_confidence") in GOOD
        # Explicit video evidence can refine low-confidence scoreboard timings;
        # on-court counts still need a defensible before-serve boundary.
        observed_serve_times = [a["time"] for a in r["actions"] if isinstance(a, dict)
             and a.get("skill") == "serve" and a.get("observation") == "observed"
             and a.get("confidence") in GOOD and a.get("video_id") == source["video_id"]
             and number(a.get("time"), 0, videos.get(source["video_id"], 0))]
        serve_bound = (float(source["t_serve"]) if timing_reliable and source.get("t_serve")
                       else min(observed_serve_times) if observed_serve_times else None)
        if on is not None:
            exact(on, "players video_id time observation confidence", label + ": lineup")
            timestamp(on["video_id"], on["time"], label)
            require(review_status != "not_reviewed" and on["observation"] == "observed"
                    and on["confidence"] in GOOD and isinstance(on["players"], list)
                    and len(on["players"]) == 6
                    and all(integer(p, 0, 999) and p in people for p in on["players"])
                    and len(set(on["players"])) == 6, label + ": lineup")
            require(on["video_id"] == source["video_id"], label + ": lineup video")
            require(serve_bound is not None and on["time"] <= serve_bound
                    and on["time"] >= prior_ends.get(on["video_id"], 0),
                    label + ": lineup not established pre-rally")
            require(not any(lo <= on["time"] <= hi for lo, hi in replay_by_video.get(on["video_id"], [])),
                    label + ": lineup replay")
            players = set(on["players"])
            verified_lineups += 1
            sets[key[0]]["verified_lineups"] += 1
            for p in players:
                lineup[p]["rallies"] += 1
                lineup[p]["points_for" if source["winner"] == "us" else "points_against"] += 1
                phase = {"us": "serve", "them": "receive", "unknown": "unknown_serving"}[source["serving"]]
                lineup[p][phase] += 1
                lineup[p][phase + ("_won" if source["winner"] == "us" else "_lost")] += 1
        terminals = []
        reliable_end = None
        served = False
        by_skill = {s: [] for s in OUTCOMES}
        for j, a in enumerate(r["actions"], 1):
            al = f"{label} contact {j}"
            mandatory = set("contact side skill actor outcome video_id time visibility observation confidence".split())
            require(isinstance(a, dict) and mandatory <= set(a)
                    and set(a) <= mandatory | set(OPTIONAL), al)
            require(type(a["contact"]) is int and a["contact"] == j, al + ": index")
            require(a["side"] in ("us", "them") and a["skill"] in OUTCOMES
                    and a["visibility"] in ("full", "partial")
                    and a["observation"] in ("observed", "inferred")
                    and a["confidence"] in CONFIDENCE, al + ": enums")
            s = a["skill"]
            for field in set(a) & set(OPTIONAL):
                skills, values = OPTIONAL[field]
                require(s in skills and (a[field] is None or allowed_value(a[field], values)),
                        f"{al}: {field.replace('_', ' ')}")
            require(a.get("miss") is None or a["outcome"] == "error", al + ": miss without an error")
            require(a.get("undefended") is None or a["outcome"] == "kill", al + ": undefended without a kill")
            if "set_destination" in a:
                require(a["set_destination"] is None or a["observation"] == "observed", al + ": inferred destination")
                if a["side"] == "us" and a["set_destination"] is not None:
                    require(a["set_destination"] in people and (players is None or a["set_destination"] in players), al + ": destination participant")
            require(r["coverage"][s] != "not_reviewed", al + ": unreviewed action")
            require(a["outcome"] is None or a["outcome"] in OUTCOMES[s], al + ": outcome")
            require(a["actor"] is None or integer(a["actor"], 0, 999), al + ": actor")
            require(a["actor"] is None or a["observation"] == "observed", al + ": inferred actor")
            if a["side"] == "us" and a["actor"] is not None:
                require(a["actor"] in people and (players is None or a["actor"] in players), al + ": participant")
                if listed is not None and s in ("serve", "block"):
                    require(not listed[a["actor"]]["libero"], al + f": rostered libero #{a['actor']} cannot {s}")
            timestamp(a["video_id"], a["time"], al)
            require(a["video_id"] == source["video_id"], al + ": source video")
            require(a["time"] >= last_times.get(a["video_id"], -1), al + ": chronology")
            last_times[a["video_id"]] = a["time"]
            require(not any(lo <= a["time"] <= hi for lo, hi in replay_by_video.get(a["video_id"], [])), al + ": replay")
            for field, op in (("t_serve", lambda x,y: x >= y), ("t_end", lambda x,y: x <= y)):
                if timing_reliable and source.get(field):
                    require(op(a["time"], float(source[field])), al + ": outside recorded rally")
            if s == "serve":
                require(j == 1 and not served and source["serving"] in ("unknown", a["side"]), al + ": serve contradiction")
                served = True
            outcome = a["outcome"]
            term = TERMINAL.get((s, outcome), False if outcome == "error" else None)
            # A complementary observation is permitted even at low confidence.
            # Only reliable terminals constrain the official winner; a low/
            # inferred unpaired hypothesis still cannot establish an ending.
            if (len(terminals) == 1 and terminals[0]["skill"] == "attack" and terminals[0]["outcome"] == "kill"
                    and a["side"] != terminals[0]["side"] and (s, outcome) in LOST_DEFENCE):
                pass
            elif terminals:
                prev = terminals[-1]
                require(term is not None and len(terminals) == 1
                        and prev["side"] != a["side"]
                        and frozenset(((prev["skill"], prev["outcome"]), (s, outcome))) in PAIRS,
                        al + ": incompatible terminal events" if term is not None else al + ": action after terminal")
                if reliable(a):
                    require((a["side"] == source["winner"]) == term, al + ": terminal winner contradiction")
                terminals.append(a)
            elif reliable(a) and term is not None:
                require((a["side"] == source["winner"]) == term, al + ": terminal winner contradiction")
                terminals.append(a)
            if reliable(a):
                reliable_end = a["time"]
            if a["side"] == "us":
                by_skill[s].append(a)
        if timing_reliable and source.get("t_end"):
            prior_ends[source["video_id"]] = float(source["t_end"])
        elif reliable_end is not None:
            prior_ends[source["video_id"]] = reliable_end
        for s, acts in by_skill.items():
            status = r["coverage"][s]
            coverage[s][status] += 1
            sets[key[0]][s + "_" + status] += 1
            skill_actions[s].extend(acts)
            # Scoped attempts from complete reviewed skill-rallies with no uncertain
            # attribution or classification; a partially reviewed rally contributes
            # observations, not a denominator.
            if allowed and status == "complete" and all(
                    reliable(a) and a["actor"] is not None and a["outcome"] is not None for a in acts):
                coverage[s]["eligible_rallies"] += 1
                sets[key[0]][s + "_eligible_rallies"] += 1
                eligible[s].extend(acts)
    # Omitted records are unreviewed, not zero attempts.
    for key in set(rows) - seen:
        review["not_reviewed"] += 1
        sets[key[0]]["not_reviewed"] += 1
        for skill in OUTCOMES:
            coverage[skill]["not_reviewed"] += 1
            sets[key[0]][skill + "_not_reviewed"] += 1
    skill_summary = {}
    for s, acts in skill_actions.items():
        obs = [a for a in acts if reliable(a)]
        attributed = [a for a in obs if a["actor"] is not None]
        skill_summary[s] = {
            "records": len(acts), "observed": len(obs), "attributed": len(attributed),
            "classified": sum(a["outcome"] is not None for a in attributed) if allowed else None,
            "eligible": len(eligible[s]) if allowed else None,
            "unknown_actor": sum(a["actor"] is None for a in obs),
            "unknown_outcome": sum(a["outcome"] is None for a in obs),
            "low_or_inferred": len(acts)-len(obs),
            "confidence": dict(sorted(Counter(a["confidence"] for a in acts).items())),
            "coverage": {**{k: coverage[s][k] for k in REVIEW},
                         "eligible_rallies": coverage[s]["eligible_rallies"] if allowed else None,
                         "official_rallies": expected},
        }

    result = []
    # With a roster, every registered shirt gets a record so per-player
    # products share one identity set across the season.
    for p in sorted(people | set(listed or ())):
        skills = {}
        for s in OUTCOMES:
            acts = [a for a in skill_actions[s] if a["actor"] == p and reliable(a)]
            classified = Counter(a["outcome"] for a in acts if a["outcome"] is not None)
            es = [a for a in eligible[s] if a["actor"] == p]
            ec = Counter(a["outcome"] for a in es)
            d = len(es)
            complete = (doc["participants_complete"] and coverage[s]["eligible_rallies"] == expected)
            known = bool(acts) or complete
            metrics = {}
            if allowed and d:
                metrics = {o: rate(ec[o], d) for o in OUTCOMES[s]}
                if s == "attack":
                    metrics["terminal_errors"] = rate(ec["error"] + ec["blocked_terminal"], d)
                    metrics["efficiency"] = rate(ec["kill"]-ec["error"]-ec["blocked_terminal"], d)
            detail = None
            if allowed and known:
                if s == "attack":
                    detail = {"by_phase": {phase: dict(Counter(a["outcome"] or "unknown"
                              for a in acts if (a.get("attack_phase") or "unknown") == phase))
                              for phase in ("first", "transition", "unknown")}}
                if s in ("serve", "attack"):
                    detail = detail or {}
                    detail["target_zones"] = dict(Counter(str(a.get("target_zone") or "unknown") for a in acts))
                    # Counted among the contacts where it was recorded; absent when it never was.
                    for name, field in (("types", s + "_type"), ("from", "attack_from"), ("touches", "touches"), ("misses", "miss")):
                        seen_values = Counter(str(a[field]) for a in acts if a.get(field) is not None)
                        if seen_values:
                            detail[name] = dict(seen_values)
                if s == "dig" and any(a.get("cover") for a in acts):
                    detail = {"covers": sum(bool(a.get("cover")) for a in acts)}
                if s == "set":
                    detail = {"destination_counts": dict(Counter(str(a["set_destination"]) if a.get("set_destination") is not None else "unknown" for a in acts))}
            skills[s] = {"observed_attempts": len(acts) if known and allowed else None,
                         "classified_attempts": sum(classified.values()) if known and allowed else None,
                         "unknown_outcome": len(acts)-sum(classified.values()) if known and allowed else None,
                         "eligible_attempts": d if known and allowed else None,
                         "outcomes": {o: classified[o] for o in OUTCOMES[s]} if known and allowed else None,
                         "confidence": dict(sorted(Counter(a["confidence"] for a in acts).items())) if allowed else None,
                         "rates": metrics or None, "context": detail}
        context = lineup.get(p, Counter())
        record = {"number": p, "skills": skills,
                       "on_court": {k: context[k] for k in
                         ("rallies", "points_for", "points_against", "serve", "receive", "unknown_serving",
                          "serve_won", "serve_lost", "receive_won", "receive_lost",
                          "unknown_serving_won", "unknown_serving_lost")}
                       if allowed and flags["season_rate_aggregation"] and
                       (not candidate or match["reconciliation"]["state"] == "verified") and
                       (context or verified_lineups == expected) else None}
        in_sets = {s: here[str(p)] for s, here in sorted(by_set.items()) if str(p) in here}
        names = set(in_sets.values()) or {positions.get(str(p))} - {None}
        if len(names) == 1:
            record["position"] = names.pop()
        if in_sets:
            record["positions_by_set"] = in_sets
        if listed is not None:
            entry = listed[p]
            record["roster"] = {"observed_participant": p in people, "libero": entry["libero"],
                                "captain": entry["captain"], "marked_played": entry["marked_played"]}
        result.append(record)
    output = {"schema_version": "1.0", "scope": ("private_unaccepted_candidate" if candidate else "private_scored_rally_observed_sample"),
            "season": doc["season"], "match_id": doc["match_id"], "team": TEAM,
            "source_sha256": hashes, "action_sha256": digest(actions_bytes),
            "performance_allowed": allowed, "participants_complete": doc["participants_complete"],
            "coverage": {"official_rallies": expected, "logged_rallies": len(rows),
                         "missing_rallies": expected-len(rows),
                         "review": {k: review[k] for k in REVIEW},
                         "verified_lineups": verified_lineups, "replay_windows": len(replays)},
            "sets": [{"set": i, "official_rallies": sum(scores[i-1]),
                      "review": {k: c[k] for k in REVIEW},
                      "verified_lineups": c["verified_lineups"],
                      "skill_coverage": {s: {**{k: c[s+"_"+k] for k in REVIEW},
                         "eligible_rallies": c[s+"_eligible_rallies"] if allowed else None}
                         for s in OUTCOMES}}
                     for i, c in sets.items()],
            "skills": skill_summary, "players": result}
    if listed is not None:
        output["roster"] = {"source": "nevobo-dwf", "dwf_reference": roster.get("dwf_reference"),
                            "numbers": sorted(listed),
                            "not_observed": sorted(set(listed) - people)}
    return output


def calculate_evidence(export, source, evidence_dir, *, bind=False, roster=None):
    """Shared data-only product; existing player_analysis interchange, no report needed.

    Binding is explicit on the processor's working tree only. Regeneration is
    read-only over accepted evidence and never silently reassigns rallies.
    """
    from rotation_pilot import build

    export, source, evidence_dir = map(Path, (export, source, evidence_dir))
    manifest, rallies = export / "manifest.json", export / "rallies.csv"
    actions, anchors = evidence_dir / "player-actions.json", evidence_dir / "anchors.json"
    ab, rb, mb, sb = (p.read_bytes() for p in (actions, rallies, manifest, source))
    if bind:
        doc = strict_json(ab)
        old = doc.get("source_sha256", {})
        require(not old or old.get("rallies.csv") == digest(rb),
                "rally mapping changed: check annotations before clearing source_sha256")
        doc["source_sha256"] = {"rallies.csv": digest(rb), "manifest.json": digest(mb), "match.json": digest(sb)}
        ab = (json.dumps(doc, sort_keys=True, indent=2, allow_nan=False) + "\n").encode()
    players = calculate(ab, rb, mb, sb, roster=roster)
    rotations = build(rallies, anchors, source, bind=bind)
    if bind:
        actions.write_bytes(ab)
    return {
        "evidence_revision": None,
        "evidence_directory": f"recordings/player-evidence/{players['season']}/{players['match_id']}",
        "calculator_sha256": {name: digest(Path(__file__).with_name(name).read_bytes())
                              for name in ("player_analytics.py", "rotation_pilot.py")},
        "players": players, "rotations": rotations,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("actions", "rallies", "manifest", "match"):
        parser.add_argument("--" + name, required=True, type=Path)
    parser.add_argument("--bind", action="store_true", help="bind annotation hashes to current source after validating unchanged rally mapping")
    parser.add_argument("--candidate", action="store_true", help="calculate privately from a validated, not-yet-accepted local export")
    parser.add_argument("--roster", type=Path, help="public DWF roster (data/<season>/matches/<id>/roster.json); evidence must agree with it")
    args = parser.parse_args()
    try:
        ab, rb, mb, sb = (getattr(args, name).read_bytes() for name in ("actions", "rallies", "manifest", "match"))
        if args.bind:
            doc = strict_json(ab)
            old = doc.get("source_sha256", {})
            require(not old or old.get("rallies.csv") == digest(rb), "rally mapping changed: check annotations against new rows before clearing source_sha256 and binding")
            doc["source_sha256"] = {"rallies.csv": digest(rb), "manifest.json": digest(mb), "match.json": digest(sb)}
            ab = (json.dumps(doc, sort_keys=True, indent=2, allow_nan=False) + "\n").encode()
        roster = None
        if args.roster:
            from roster import RosterError, validate
            try:
                roster = validate(strict_json(args.roster.read_bytes()))
            except RosterError as exc:
                raise Invalid(str(exc)) from exc
        output = calculate(ab, rb, mb, sb, candidate=args.candidate, roster=roster)
        if args.bind:
            args.actions.write_bytes(ab)
    except (Invalid, ValueError, KeyError, TypeError, OSError, AttributeError, OverflowError) as exc:
        # Only our own validation labels are safe to display.
        print("Invalid player evidence: " + (str(exc) if isinstance(exc, Invalid) else "malformed input"), file=sys.stderr)
        return 2
    print(json.dumps(output, indent=2, sort_keys=True, allow_nan=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
