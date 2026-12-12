"""Derive authoring insights from one published recording-analytics match file.

Read-only helper for report authors. It never changes recording evidence and
never fills gaps: every derived figure is computed inside contiguous validated
segments, and anything touching a gap is flagged as an observed lower bound.
Rates (side-out, break-point) are only emitted when the match is eligible for
season rate aggregation (v1.2 analytical_eligibility); restricted matches get
score-flow facts only. Standard library only.

    python3 scripts/score_flow_insights.py data/analytics/video/matches/2017479.json
    python3 scripts/score_flow_insights.py data/analytics/video/matches/*.json --cutoff 2026-12-01T00:00:00+01:00

`--cutoff` drops matches not yet known (match date or availability after it); restricted matches stay because score flow is still valid for them. Matches held by reconciliation or quarantine are dropped (`--dir` points at the analytics directory when the files are not under its `matches/`).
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


def insights(match):
    elig = match["analytical_eligibility"]
    eligible = bool(elig.get("season_rate_aggregation"))
    sets = [set_insights(s, eligible) for s in match["sets"]]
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
    a = p.parse_args()
    raws = [f.read_bytes() for f in a.match_json]
    matches = [json.loads(raw) for raw in raws]
    if a.cutoff is not None:
        from recording_aggregate import known_at, parse_cutoff
        try:
            cutoff = parse_cutoff(a.cutoff)
        except argparse.ArgumentTypeError as ex:
            p.error(str(ex))
        from recording_aggregate import usable_ids
        dirs = {a.dir or f.resolve().parent.parent for f in a.match_json}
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
            if not snap_file.is_file() or hashlib.sha256(snap_file.read_bytes()).hexdigest() != hashlib.sha256(raw).hexdigest():
                p.error(f"{f} is not byte-identical to {snap_file}; the reconciliation state cannot vouch for it")
        matches = [m for m in matches if str(m.get("match_id")) in usable
                   and not [r for r in known_at(m, cutoff) if not r.startswith("not_eligible")]]
    out = [insights(m) for m in matches]
    print(json.dumps(out[0] if len(a.match_json) == 1 and len(out) == 1 else out, indent=1))
