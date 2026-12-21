"""Derive authoring insights from one published recording-analytics match file.

Read-only helper for report authors. It never changes recording evidence and
never fills video gaps with invented rallies: video figures are computed inside contiguous validated
segments, and anything touching a gap is flagged as an observed lower bound.
Rates (side-out, break-point) are only emitted when the match is eligible for
season rate aggregation (v1.2 analytical_eligibility); restricted matches get
score-flow facts only. Incomplete video sets may also carry a separate, source-labelled scorecard display history. Standard library only.

    python3 scripts/score_flow_insights.py data/2026-27/matches/2017479/statistics.json
    python3 scripts/score_flow_insights.py data/2026-27/matches/*/statistics.json --cutoff 2026-12-01T00:00:00+01:00

`--cutoff` drops matches not yet known (match date or availability after it); restricted matches stay because score flow is still valid for them. Matches held by reconciliation are dropped (`--dir` points at the analytics directory when the files are not under its `matches/`).
"""
import argparse
import hashlib
import json
from pathlib import Path

PHASES = (("opening", 0, 7), ("middle", 8, 15), ("closing", 16, 99))


def ratio(won, attempts):
    return {"won": won, "attempts": attempts, "rate": round(won / attempts, 4) if attempts else None}


def winner(r):
    return "us" if r["after"][0] > r["before"][0] else "them"


def segments(timeline):
    """Split a set timeline into contiguous runs of rally numbers."""
    out, cur = [], []
    for r in timeline:
        if cur and (r["rally"] != cur[-1]["rally"] + 1 or r["before"] != cur[-1]["after"]):
            out.append(cur)
            cur = []
        cur.append(r)
    if cur:
        out.append(cur)
    return out


def runs(timeline, expected, minimum=3):
    found = []
    segs = segments(timeline)
    for si, seg in enumerate(segs):
        i = 0
        while i < len(seg):
            j = i
            while j + 1 < len(seg) and winner(seg[j + 1]) == winner(seg[i]):
                j += 1
            n = j - i + 1
            if n >= minimum:
                side = winner(seg[i])
                bounded = (i == 0 and seg[0]["rally"] != 1) or (j == len(seg) - 1 and seg[-1]["rally"] != expected)
                found.append({
                    "side": side, "length": n, "lower_bound": bounded,
                    "from_rally": seg[i]["rally"], "to_rally": seg[j]["rally"],
                    "before": seg[i]["before"], "after": seg[j]["after"],
                    "on_own_serve": sum(1 for r in seg[i:j + 1] if r["serving"] == side),
                    "serving_known": sum(1 for r in seg[i:j + 1] if r["serving"] in ("us", "them")),
                })
            i = j + 1
    return sorted(found, key=lambda x: (-x["length"], x["from_rally"]))


def phase_of(r):
    lead = max(r["before"])
    for name, lo, hi in PHASES:
        if lo <= lead <= hi:
            return name
    return "closing"


def serve_rates(rallies):
    so = [r for r in rallies if r["serving"] == "them"]
    bp = [r for r in rallies if r["serving"] == "us"]
    return {"sideout": ratio(sum(winner(r) == "us" for r in so), len(so)),
            "breakpoint": ratio(sum(winner(r) == "us" for r in bp), len(bp))}


def opponent_serve_streaks(timeline):
    """Length of each uninterrupted opponent service turn (points they scored before HS11 sided out)."""
    streaks = []
    for seg in segments(timeline):
        k = 0
        while k < len(seg):
            r = seg[k]
            if r["serving"] == "them":
                n = 0
                while k < len(seg) and seg[k]["serving"] == "them" and winner(seg[k]) == "them":
                    n += 1
                    k += 1
                closed = k < len(seg) and seg[k]["serving"] == "them" and winner(seg[k]) == "us"
                if closed:
                    streaks.append(n)
                    k += 1
                elif n:
                    streaks.append(n)  # ended at a gap or set end: lower bound
            else:
                k += 1
    return streaks


def set_insights(s, eligible):
    tl = s["score_timeline"]
    expected = s["logged_rallies"] + s["missing_rallies"]
    out = {"set": s["set"], "official_score": s["official_score"], "logged": len(tl), "expected": expected,
           "gaps": s["gaps"], "segments": [[g[0]["rally"], g[-1]["rally"]] for g in segments(tl)],
           "runs": runs(tl, expected)}
    if "observed_score" in s:
        out["observed_score"] = s["observed_score"]
    first = [r for r in tl if r["rally"] <= 10]
    if len(first) == 10 and first[-1]["rally"] == 10:
        out["first_10"] = {"us": sum(winner(r) == "us" for r in first), "them": sum(winner(r) == "them" for r in first),
                           "score_after": first[-1]["after"]}
    reviewed = [r for r in tl if r.get("review_status") == "reviewed"]
    out["reviewed_phase_counts"] = {}
    for r in reviewed:
        key = f'{winner(r)}:{r.get("phase", "unknown")}'
        out["reviewed_phase_counts"][key] = out["reviewed_phase_counts"].get(key, 0) + 1
    if eligible:
        out["by_score_phase"] = {name: serve_rates([r for r in tl if phase_of(r) == name]) for name, _, _ in PHASES}
        streaks = opponent_serve_streaks(tl)
        out["opponent_serve_turns"] = {"count": len(streaks), "scored_0": streaks.count(0),
                                       "scored_1": streaks.count(1), "scored_2plus": sum(1 for x in streaks if x >= 2),
                                       "max": max(streaks) if streaks else 0}
    return out


def scorecard_set(raw_set, home, official_reference):
    """Display-state history, not a reconstruction of actual rallies.

    Keep corrections in the trace. Derive scoring runs only when each correction
    can be resolved as an immediate reversal of the preceding increment.
    """
    def score(value):
        if not isinstance(value, list) or len(value) != 2 or any(
                type(x) is not int or not 0 <= x <= 99 for x in value):
            raise ValueError("invalid scorecard score")
        return value if home else value[::-1]

    if raw_set.get("history") != "full" or not raw_set.get("events"):
        raise ValueError("scorecard history incomplete")
    expected = score(raw_set["score"])
    before, last = [0, 0], -1
    trace, points = [], []
    corrections = 0
    resolved = True
    for index, event in enumerate(raw_set["events"], 1):
        after, offset, kind = score(event["score"]), event["offsetMs"], event["type"]
        if type(offset) is not int or offset < 0 or offset < last:
            raise ValueError("scorecard events out of order")
        delta = [a-b for a, b in zip(after, before)]
        if kind == "point":
            side = "us" if delta == [1, 0] else "them" if delta == [0, 1] else None
            expected_team = ("home" if home else "guest") if side == "us" else ("guest" if home else "home")
            if side is None or event.get("team") != expected_team:
                raise ValueError("invalid scorecard increment")
            points.append({"event": index, "before": before, "after": after, "side": side})
        elif kind == "correction":
            if delta not in ([-1, 0], [0, -1], [1, 0], [0, 1]):
                raise ValueError("invalid scorecard correction")
            corrections += 1
            if (resolved and points and points[-1]["after"] == before
                    and points[-1]["before"] == after
                    and trace[-1]["type"] == "point"):
                points.pop()
            else:
                resolved = False
        elif kind == "side_switch":
            if after != before:
                raise ValueError("side switch changes score")
        else:
            raise ValueError("unknown scorecard event type")
        trace.append({"event": index, "offset_ms": offset, "type": kind, "before": before, "after": after})
        before, last = after, offset
    if before != expected:
        raise ValueError("scorecard history does not reach its declared endpoint")
    # Only use the normalized point path if all reversals are explainable.
    # This still describes recorded board increments, never confirmed rallies.
    streaks = []
    if resolved:
        i = 0
        while i < len(points):
            j = i + 1
            while j < len(points) and points[j]["side"] == points[i]["side"]:
                j += 1
            if j-i >= 3:
                streaks.append({"side": points[i]["side"], "length": j-i,
                                "from_event": points[i]["event"], "to_event": points[j-1]["event"],
                                "before": points[i]["before"], "after": points[j-1]["after"]})
            i = j
    return {"source": "scorecard_api", "axis": "scorecard_event", "timeline": trace,
            "scorecard_final": expected, "chronological_reference_final": official_reference,
            "endpoint_conflict": expected != official_reference, "corrections": corrections,
            "runs": sorted(streaks, key=lambda x: (-x["length"], x["from_event"])) if resolved else None,
            "corrections_resolved": resolved,
            "largest_displayed_lead": max([0] + [e["after"][0]-e["after"][1] for e in trace]),
            "largest_displayed_deficit": max([0] + [e["after"][1]-e["after"][0] for e in trace])}


def scorecard_fallback(match, overlay_dir, cutoff=None, inputs=None):
    """Read only the exact linked overlay snapshot accepted with this match.

    A conflicting endpoint is not a reason to discard the board's display
    history. It is also not a reason to relax any recording/rate eligibility.
    Missing/invalid logs or sets simply leave the verified video view in place.
    """
    gid = match.get("overlay_game_id")
    if type(gid) is not int or gid <= 0 or not isinstance(match.get("home"), bool):
        return {}
    path = Path(overlay_dir) / f"game-{gid}.json"
    try:
        raw = path.read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        if inputs is not None:
            inputs[f"data/overlay/{path.name}"] = digest
        if digest != match.get("inputs", {}).get("overlay_sha256"):
            return {}
        game = json.loads(raw)
        if game["id"] != gid or game["status"] != "finished":
            return {}
        from recording_aggregate import parse_cutoff
        if cutoff is not None and (parse_cutoff(game["end"]) > cutoff
                                   or parse_cutoff(match["available_at"]) > cutoff):
            return {}
        sets = game["sets"]
        if not isinstance(sets, list) or len({s["number"] for s in sets}) != len(sets):
            return {}
    except (OSError, ValueError, KeyError, TypeError, AttributeError, IndexError, argparse.ArgumentTypeError):
        return {}
    out = {}
    for s in match["sets"]:
        if not s.get("missing_rallies"):
            continue
        try:
            row = next(x for x in sets if x["number"] == s["set"])
            reference = s.get("observed_score", s["official_score"])
            card = scorecard_set(row, match["home"], reference)
            card["overlay_game_id"] = gid
            card["overlay_sha256"] = digest
            card["video_logged"] = s["logged_rallies"]
            card["video_expected"] = s["logged_rallies"] + s["missing_rallies"]
            out[s["set"]] = card
        except (StopIteration, ValueError, KeyError, TypeError, AttributeError, IndexError):
            continue
    return out


def insights(match, *, overlay_dir=None, cutoff=None, inputs=None):
    elig = match["analytical_eligibility"]
    eligible = bool(elig.get("season_rate_aggregation"))
    sets = [set_insights(s, eligible) for s in match["sets"]]
    if overlay_dir is not None:
        fallback = scorecard_fallback(match, overlay_dir, cutoff, inputs)
        for s in sets:
            if s["set"] in fallback:
                s["scorecard"] = fallback[s["set"]]
                s["display_source"] = "scorecard_api"
    result = {"match_id": match["match_id"], "opponent": match["opponent"], "match_date": match["match_date"],
              "rate_eligible": eligible, "technical_observations": bool(elig.get("technical_observations")),
              "sets": sets}
    if eligible:
        tl = [r for s in match["sets"] for r in s["score_timeline"]]
        result["by_score_phase"] = {name: serve_rates([r for r in tl if phase_of(r) == name]) for name, _, _ in PHASES}
        so = match["sideout"]; bp = match["breakpoint"]
        result["opponent_sideout_implied"] = ratio(bp["attempts"] - bp["won"], bp["attempts"])
        result["opponent_breakpoint_implied"] = ratio(so["attempts"] - so["won"], so["attempts"])
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("match_json", type=Path, nargs="+", help="one or more published match files")
    p.add_argument("--cutoff", help="ISO 8601 datetime with offset; skip matches not knowable then (see recording_aggregate.py)")
    p.add_argument("--dir", type=Path, help="analytics directory holding reconciliation.json (default: parent of the match files' directory)")
    p.add_argument("--overlay-dir", type=Path, default=Path("data/overlay"), help="linked raw scorecard logs")
    a = p.parse_args()
    raws = [f.read_bytes() for f in a.match_json]
    matches = []
    for path, raw in zip(a.match_json, raws):
        doc = json.loads(raw)
        matches.append(doc["team"] if path.name == "statistics.json" else doc)
    if a.cutoff is not None:
        from recording_aggregate import known_at, parse_cutoff
        try:
            cutoff = parse_cutoff(a.cutoff)
        except argparse.ArgumentTypeError as ex:
            p.error(str(ex))
        from recording_aggregate import usable_ids
        dirs = {a.dir or (f.resolve().parents[3] / "analytics/video" if f.name == "statistics.json"
                          else f.resolve().parent.parent) for f in a.match_json}
        if len(dirs) != 1:
            p.error("match files come from different analytics directories; pass --dir")
        analytics_dir = dirs.pop()
        usable = usable_ids(analytics_dir)
        if usable is None:
            p.error("reconciliation.json not found; cannot tell whether matches are held (use --dir)")
        snapshot_dir = Path(analytics_dir)
        for f, raw, m in zip(a.match_json, raws, matches):
            if str(m.get("match_id")) not in usable:
                continue
            # Bind the verification to these exact bytes: the supplied file must be the snapshot's published file.
            snap_file = snapshot_dir / "matches" / f"{m.get('match_id')}.json"
            if f.name == "statistics.json":
                snap_file = snapshot_dir.parent.parent / m["season"] / "matches" / m["match_id"] / "statistics.json"
            if not snap_file.is_file() or hashlib.sha256(snap_file.read_bytes()).hexdigest() != hashlib.sha256(raw).hexdigest():
                p.error(f"{f} is not byte-identical to {snap_file}; the reconciliation state cannot vouch for it")
        matches = [m for m in matches if str(m.get("match_id")) in usable
                   and not [r for r in known_at(m, cutoff) if not r.startswith("not_eligible")]]
    out = [insights(m, overlay_dir=a.overlay_dir, cutoff=cutoff if a.cutoff is not None else None) for m in matches]
    print(json.dumps(out[0] if len(a.match_json) == 1 and len(out) == 1 else out, indent=1))
