"""Recompute pooled team-level recording rates as they were knowable at a cutoff.

Read-only. Reads the published per-match analytics (`matches/*.json`) and the
reconciliation index in `data/analytics/video/` and pools them with the same
functions `analyze_recordings.py` uses, so report authors never aggregate by hand.
A match contributes only if its `match_date` (date part) and `available_at` are
at or before the cutoff, `analytical_eligibility.season_rate_aggregation` is true
and its `reconciliation.json` state is `verified` (not quarantined). Anything
missing or malformed is excluded with a reason, never included. Standard library only.

    python3 scripts/recording_aggregate.py --cutoff 2026-12-11T12:00:00+01:00 [--season 2026-27]
    python3 scripts/recording_aggregate.py --cutoff 2099-01-01T00:00:00+00:00 --check-current
"""
import argparse
import datetime as dt
import hashlib
import json
import subprocess
import sys
from pathlib import Path

from analyze_recordings import summarize, rate, timestamp
from score_flow_insights import PHASES, phase_of, serve_rates

SCHEMA_VERSION = "1.0"


def parse_cutoff(value):
    try:
        return timestamp(value)
    except (ValueError, AttributeError, TypeError) as ex:
        raise argparse.ArgumentTypeError(f"cutoff must be ISO 8601 with a UTC offset: {ex}")


def known_at(match, cutoff):
    """Reasons (empty list = knowable and rate-eligible) why a published match is not usable at cutoff."""
    reasons = []
    try:
        if dt.date.fromisoformat(match["match_date"]) > cutoff.date():
            reasons.append("match_date_after_cutoff")
    except (KeyError, ValueError, TypeError):
        reasons.append("match_date_missing_or_invalid")
    try:
        if timestamp(match["available_at"]) > cutoff:
            reasons.append("available_at_after_cutoff")
    except (KeyError, ValueError, AttributeError, TypeError):
        reasons.append("available_at_missing_or_invalid")
    elig = match.get("analytical_eligibility")
    if not isinstance(elig, dict) or elig.get("season_rate_aggregation") is not True:
        reasons.append("not_eligible_for_season_rate_aggregation")
    return reasons


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def source_revision(root):
    try:
        out = subprocess.run(["git", "rev-parse", "HEAD"], cwd=root, capture_output=True, text=True, timeout=10)
        return out.stdout.strip() if out.returncode == 0 and out.stdout.strip() else None
    except (OSError, subprocess.SubprocessError):
        return None


def aggregate(video_dir, cutoff, season=None):
    video_dir = Path(video_dir)
    inputs = {}

    def load(path):
        inputs[path.relative_to(video_dir).as_posix()] = sha256(path)
        return json.loads(path.read_text())

    recon = load(video_dir / "reconciliation.json")
    states = {r["match_id"]: r for r in recon.get("matches", []) if isinstance(r, dict) and "match_id" in r}
    quarantined = set()
    current_path = video_dir / "current.json"
    if current_path.exists():
        quarantined = set(load(current_path).get("quarantined_match_ids", []))

    contributing, excluded, by_season = [], [], {}
    for path in sorted((video_dir / "matches").glob("*.json")):
        match = load(path)
        mid = str(match.get("match_id", path.stem))
        if season is not None and match.get("season") != season:
            continue
        reasons = known_at(match, cutoff)
        state = states.get(mid, {}).get("state")
        if state is None:
            reasons.append("reconciliation_state_missing")
        elif state != "verified":
            reasons.append(f"reconciliation_{state}")
        if mid in quarantined:
            reasons.append("quarantined")
        if reasons:
            excluded.append({"match_id": mid, "reasons": reasons})
        else:
            contributing.append(mid)
            by_season.setdefault(match["season"], []).append(match)

    seasons = {}
    for s, matches in sorted(by_season.items()):
        result = summarize(matches)
        result["contributing_match_ids"] = [m["match_id"] for m in matches]
        result["contributing_coverage"] = rate(sum(m["logged_rallies"] for m in matches),
                                               sum(m["expected_rallies"] for m in matches))
        tl = [r for m in matches for st in m["sets"] for r in st["score_timeline"]]
        result["by_score_phase"] = {name: serve_rates([r for r in tl if phase_of(r) == name]) for name, _, _ in PHASES}
        seasons[s] = result
    if season is not None and season not in seasons:
        seasons[season] = dict(summarize([]), contributing_match_ids=[], contributing_coverage=rate(0, 0),
                               by_score_phase={name: serve_rates([]) for name, _, _ in PHASES})
    return {"schema_version": SCHEMA_VERSION, "cutoff": cutoff.isoformat(), "season": season,
            "source_revision": source_revision(video_dir),
            "reconciliation_status": recon.get("status"),
            "inputs": [{"path": k, "sha256": v} for k, v in sorted(inputs.items())],
            "seasons": seasons, "contributing": sorted(contributing),
            "excluded": sorted(excluded, key=lambda e: e["match_id"])}


def compare_current(result, video_dir):
    """Differences between the pooled result and the published season_metrics (empty list = equal)."""
    published = json.loads((Path(video_dir) / "current.json").read_text())["season_metrics"]
    diffs = []
    for s in sorted(set(published) | set(result["seasons"])):
        pub, mine = published.get(s), result["seasons"].get(s)
        if pub is None or mine is None:
            diffs.append(f"{s}: present only in {'result' if pub is None else 'current.json'}")
            continue
        for key in sorted(set(mine) - {"by_score_phase"}):
            a, b = mine[key], pub.get(key)
            if key == "contributing_match_ids":
                a, b = sorted(a), sorted(b or [])
            if a != b:
                diffs.append(f"{s}.{key}: aggregate={a!r} current={b!r}")
    return diffs


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--cutoff", required=True, type=parse_cutoff, help="ISO 8601 datetime with UTC offset")
    p.add_argument("--season", help="Restrict to one season, e.g. 2026-27")
    p.add_argument("--dir", type=Path, default=Path("data/analytics/video"), help="Published analytics directory")
    p.add_argument("--out", type=Path, help="Write JSON here instead of stdout")
    p.add_argument("--check-current", action="store_true",
                   help="Exit 1 if the pooled values differ from current.json season_metrics")
    a = p.parse_args(argv)
    result = aggregate(a.dir, a.cutoff, a.season)
    text = json.dumps(result, indent=1, sort_keys=True) + "\n"
    if a.out:
        a.out.write_text(text)
    else:
        sys.stdout.write(text)
    if a.check_current:
        diffs = compare_current(result, a.dir)
        for d in diffs:
            print("MISMATCH " + d, file=sys.stderr)
        if diffs:
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
