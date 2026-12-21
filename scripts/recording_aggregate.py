"""Recompute pooled team-level recording rates as they were knowable at a cutoff.

Read-only. Reads the published per-match analytics (`matches/*.json`) and the
reconciliation index in `data/analytics/video/` and pools them with the same
functions `analyze_recordings.py` uses, so report authors never aggregate by hand.
The cutoff filters one snapshot of the analytics files: the working tree by default
(output carries `snapshot: working_tree` and a `dirty` flag) or, with `--revision`, a pinned git commit.
Exact historical reproduction needs `--revision <the report's pinned source_revision>`.
A revision older than `reconciliation.json` yields no contributing matches: every match is excluded with `reconciliation_index_absent_at_revision`.
A match contributes only if its `match_date` is on or before the cutoff's Europe/Amsterdam date, its `available_at` is
at or before the cutoff (the knowledge deadline), its `match_date` is before `--match-date-before` when given (exclusive report-week bound), `analytical_eligibility.season_rate_aggregation` is true
and its `reconciliation.json` state is `verified`. Anything
missing or malformed is excluded with a reason, never included. Standard library only.

    python3 scripts/recording_aggregate.py --cutoff 2026-12-11T12:00:00+01:00 [--match-date-before 2026-12-07] [--season 2026-27]
    python3 scripts/recording_aggregate.py --cutoff 2099-01-01T00:00:00+00:00 --check-current
"""
import argparse
import contextlib
import datetime as dt
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

from analyze_recordings import RATE_KEYS, summarize, rate, timestamp
from score_flow_insights import PHASES, phase_of, ratio, winner

SCHEMA_VERSION = "1.1"
TZ = ZoneInfo("Europe/Amsterdam")


def parse_cutoff(value):
    try:
        t = timestamp(value)
        t.astimezone(TZ)  # the match-date check converts to Amsterdam; reject instants that overflow
        return t
    except (ValueError, AttributeError, TypeError, OverflowError) as ex:
        raise argparse.ArgumentTypeError(f"cutoff must be ISO 8601 with a UTC offset: {ex}")


def parse_match_date_before(value):
    try:
        return dt.date.fromisoformat(value)
    except (ValueError, TypeError) as ex:
        raise argparse.ArgumentTypeError(f"match-date-before must be a YYYY-MM-DD date: {ex}")


def known_at(match, cutoff, match_date_before=None):
    """Reasons (empty list = knowable and rate-eligible) why a published match is not usable.
    `cutoff` bounds knowledge (`available_at`) and, as an Amsterdam calendar date, the match date (inclusive);
    `match_date_before` (a date, exclusive) is the separate report-week bound on the match date."""
    reasons = []
    try:
        played = dt.date.fromisoformat(match["match_date"])
        if played > cutoff.astimezone(TZ).date():
            reasons.append("match_date_after_cutoff")
        if match_date_before is not None and played >= match_date_before:
            reasons.append("match_date_not_before_bound")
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


def _num(v):
    """A count: a non-negative int (not bool, float, NaN or infinity)."""
    return type(v) is int and v >= 0


def _pair(v):
    return isinstance(v, list) and len(v) == 2 and all(_num(x) for x in v)


def _counter(v):
    return isinstance(v, dict) and all(_num(x) for x in v.values())


def well_formed(match):
    """True if every field the pooling code reads has the expected shape (never raises)."""
    try:
        if not isinstance(match.get("season"), str) or not isinstance(match.get("match_id"), str):
            return False
        if not (_num(match.get("logged_rallies")) and _num(match.get("expected_rallies"))):
            return False
        sets = match.get("sets")
        if not isinstance(sets, list):
            return False
        for st in sets:
            if not isinstance(st, dict):
                return False
            for k in RATE_KEYS:
                v = st.get(k)
                if not (isinstance(v, dict) and _num(v.get("won")) and _num(v.get("attempts"))):
                    return False
            for k in ("outcomes", "outcome_confidence", "rally_phases", "phase_confidence", "review_scope"):
                if not _counter(st.get(k)):
                    return False
            if not _num(st.get("score_update_timestamps")):
                return False
            tl = st.get("score_timeline")
            if not isinstance(tl, list):
                return False
            for r in tl:
                if not (isinstance(r, dict) and _pair(r.get("before")) and _pair(r.get("after")) and isinstance(r.get("serving"), str)):
                    return False
        return True
    except Exception:
        return False


class Snapshot:
    """One consistent set of analytics files: the working tree, or a pinned git revision."""

    def __init__(self, video_dir, revision=None):
        self.dir = Path(video_dir)
        self.packed = {}
        self.revision = None
        if revision is not None:
            self.revision = self._git("rev-parse", "--verify", revision + "^{commit}").decode().strip()

            if self.dir.parts[-3:] == ("data", "analytics", "video"):
                listing = self._git("ls-tree", "-r", "--full-tree", "--name-only", self.revision)
                for rel in listing.decode().splitlines():
                    path = Path(rel)
                    if path.match("data/????-??/matches/*/statistics.json"):
                        self.packed[f"matches/{path.parent.name}.json"] = rel
        elif self.dir.parts[-3:] == ("data", "analytics", "video"):
            root = self.dir.resolve().parents[2]
            if (root / "data/layout.json").is_file():
                for path in root.glob("data/????-??/matches/*/statistics.json"):
                    self.packed[f"matches/{path.parent.name}.json"] = path.relative_to(root).as_posix()

    def _git(self, *args):
        out = subprocess.run(["git", "-C", str(self.dir), *args], capture_output=True, timeout=30)
        if out.returncode != 0:
            raise SystemExit("git " + " ".join(args) + " failed: " + out.stderr.decode(errors="replace").strip())
        return out.stdout

    def names(self, sub):
        if self.packed and sub == "matches":
            return sorted(Path(n).name for n in self.packed)
        if self.revision is None:
            return sorted(p.name for p in (self.dir / sub).glob("*.json"))
        listing = self._git("ls-tree", "--name-only", self.revision, sub + "/").decode().splitlines()
        return sorted(Path(n).name for n in listing if n.endswith(".json"))

    def exists(self, name):
        if self.revision is None:
            return (self.dir / name).exists()
        return bool(self._git("ls-tree", "--name-only", self.revision, name).strip())

    def read(self, name):
        """Bytes of one file; hash and parse these same bytes."""
        if self.revision is None:
            if name in self.packed:
                return (self.dir.resolve().parents[2] / self.packed[name]).read_bytes()
            return (self.dir / name).read_bytes()
        if name in self.packed:
            return self._git("show", f"{self.revision}:{self.packed[name]}")
        return self._git("show", f"{self.revision}:./{name}")


def source_state(snap):
    """(source_revision, snapshot kind, dirty) for the output."""
    if snap.revision is not None:
        return snap.revision, "git_revision", None
    try:
        head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=snap.dir, capture_output=True, text=True, timeout=10)
        paths = ["."]
        if snap.dir.parts[-3:] == ("data", "analytics", "video"):
            paths.append(":(top,glob)data/*/matches/*/statistics.json")
        status = subprocess.run(["git", "status", "--porcelain", "--", *paths], cwd=snap.dir, capture_output=True, text=True, timeout=30)
        if head.returncode != 0 or not head.stdout.strip():
            return None, "working_tree", None
        return head.stdout.strip(), "working_tree", bool(status.stdout.strip()) if status.returncode == 0 else None
    except (OSError, subprocess.SubprocessError):
        return None, "working_tree", None


def usable_ids(video_dir):
    """IDs whose reconciliation state is verified; None if the index is absent."""
    snap = Snapshot(video_dir)
    if not snap.exists("reconciliation.json"):
        return None
    recon = json.loads(snap.read("reconciliation.json"))
    rows = recon.get("matches", []) if isinstance(recon, dict) else []
    return {r["match_id"] for r in (rows if isinstance(rows, list) else [])
            if isinstance(r, dict) and r.get("state") == "verified" and isinstance(r.get("match_id"), str)}


def aggregate(video_dir, cutoff, season=None, revision=None, match_date_before=None):
    return _aggregate(Snapshot(video_dir, revision), cutoff, season, match_date_before)[0]


def _aggregate(snap, cutoff, season=None, match_date_before=None):
    """(result, parsed current.json or None); the same parsed bytes feed hashes and --check-current."""
    inputs = {}

    def load(name):
        raw = snap.read(name)
        inputs[snap.packed.get(name, name)] = hashlib.sha256(raw).hexdigest()
        value = json.loads(raw)
        return value.get("team") if name in snap.packed and isinstance(value, dict) else value

    index_present = snap.exists("reconciliation.json")
    recon = load("reconciliation.json") if index_present else {}
    if not isinstance(recon, dict):
        recon = {}
    rows = recon.get("matches", [])
    states = {r["match_id"]: r for r in (rows if isinstance(rows, list) else [])
              if isinstance(r, dict) and isinstance(r.get("match_id"), str)}
    current = load("current.json") if snap.exists("current.json") else None

    contributing, excluded, by_season, known_seasons, seen, restricted = [], [], {}, set(), set(), {}
    phases = {}
    for name in snap.names("matches"):
        try:
            match = load("matches/" + name)
        except ValueError:
            match = None
        if not isinstance(match, dict):
            mid = name[:-5]
            seen.add(mid)
            excluded.append({"match_id": mid, "reasons": ["match_file_malformed"]})
            continue
        mid = str(match.get("match_id", name[:-5]))
        seen.add(mid)
        if season is not None and match.get("season") != season:
            continue
        reasons = known_at(match, cutoff, match_date_before)
        if not reasons and not well_formed(match):
            excluded.append({"match_id": mid, "reasons": ["match_file_malformed"]})
            continue
        state = states.get(mid, {}).get("state")
        if not index_present:
            reasons.append("reconciliation_index_absent_at_revision")
        elif state is None:
            reasons.append("reconciliation_state_missing")
        elif state != "verified":
            reasons.append(f"reconciliation_{state}")
        pooled_ok = not [x for x in reasons if x != "not_eligible_for_season_rate_aggregation"]
        if pooled_ok and isinstance(match.get("season"), str):
            known_seasons.add(match["season"])  # the publisher emits a summary for every season with a verified match
            if reasons:
                restricted.setdefault(match["season"], []).append(mid)
        if reasons:
            excluded.append({"match_id": mid, "reasons": reasons})
        else:
            contributing.append(mid)
            # Count rallies once, then discard the detailed timelines.
            counts = phases.setdefault(match["season"], {})
            for entry in match["sets"]:
                for rally in entry.pop("score_timeline"):
                    key = (phase_of(rally), rally["serving"])
                    tally = counts.setdefault(key, [0, 0])
                    tally[0] += winner(rally) == "us"
                    tally[1] += 1
            by_season.setdefault(match["season"], []).append(match)

    # Held matches are normally removed from matches/; still report them.
    for mid in sorted(set(states) - seen):
        reasons = []
        state = states.get(mid, {}).get("state")
        if state is not None and state != "verified":
            reasons.append(f"reconciliation_{state}")
        if state == "verified":
            reasons.append("published_match_file_missing")
        elif reasons:
            reasons.append("no_published_match_file")
        if reasons:
            excluded.append({"match_id": mid, "reasons": reasons})

    seasons = {}
    for s in sorted(known_seasons | set(by_season) | ({season} if season is not None else set())):
        matches = by_season.get(s, [])
        result = summarize(matches)
        result["contributing_match_ids"] = [m["match_id"] for m in matches]
        result["excluded_match_ids"] = sorted(restricted.get(s, []))
        result["contributing_coverage"] = rate(sum(m["logged_rallies"] for m in matches),
                                               sum(m["expected_rallies"] for m in matches))
        counts = phases.get(s, {})
        result["by_score_phase"] = {
            name: {"sideout": ratio(*counts.get((name, "them"), (0, 0))),
                   "breakpoint": ratio(*counts.get((name, "us"), (0, 0)))}
            for name, _, _ in PHASES
        }
        seasons[s] = result
    revision_out, kind, dirty = source_state(snap)
    out = {"schema_version": SCHEMA_VERSION, "cutoff": cutoff.isoformat(),
           "match_date_before": match_date_before.isoformat() if match_date_before else None, "season": season,
           "source_revision": revision_out, "snapshot": kind,
           "reconciliation_status": recon.get("status") if isinstance(recon.get("status"), str) else None,
           "inputs": [{"path": k, "sha256": v} for k, v in sorted(inputs.items())],
           "seasons": seasons, "contributing": sorted(contributing),
           "excluded": sorted(excluded, key=lambda e: e["match_id"])}
    if dirty is not None:
        out["dirty"] = dirty
    if not index_present:
        out["reconciliation_index"] = "absent_at_revision"
    return out, current


def compare_current(result, video_dir, revision=None, current=None):
    """Differences between the pooled result and the published season_metrics (empty list = equal).
    Pass the already-parsed `current` to avoid rereading; otherwise it is read from the dir or revision."""
    if current is None:
        current = json.loads(Snapshot(video_dir, revision).read("current.json"))
    published = current["season_metrics"]
    if result["season"] is not None:
        published = {k: v for k, v in published.items() if k == result["season"]}
    diffs = []
    for s in sorted(set(published) | set(result["seasons"])):
        pub, mine = published.get(s), result["seasons"].get(s)
        if pub is None or mine is None:
            diffs.append(f"{s}: present only in {'result' if pub is None else 'current.json'}")
            continue
        for key in sorted(set(mine) - {"by_score_phase"}):
            a, b = mine[key], pub.get(key)
            if key in ("contributing_match_ids", "excluded_match_ids"):
                if not isinstance(b, list):
                    diffs.append(f"{s}.{key}: required list missing from current.json (aggregate={a!r})")
                    continue
                a, b = sorted(a), sorted(b)
            if a != b:
                diffs.append(f"{s}.{key}: aggregate={a!r} current={b!r}")
    return diffs


def check_out_path(out, video_dir):
    """Reason string if `out` may not be written (symlinks, input files, analytics dir), else None."""
    path = Path(os.path.abspath(out))
    if os.path.islink(path):
        return "--out must not be a symlink"
    repo = next((q for q in [path, *path.parents] if (q / ".git").exists()), None)
    # Symlinked parents are refused inside the repository; outside one only the direct parent is checked.
    parents = [q for q in path.parents if repo is not None and (q == repo or repo in q.parents)] or [path.parent]
    if any(os.path.islink(q) for q in parents):
        return "--out must not sit under a symlinked directory"
    target, root = path.resolve(), Path(video_dir).resolve()
    if root.parts[-3:] == ("data", "analytics", "video") and target.is_relative_to(root.parents[1]):
        relative = target.relative_to(root.parents[1])
        if len(relative.parts) >= 2 and relative.parts[1] == "matches":
            return "--out must not overwrite match data"
    if target == root or root in target.parents:
        return "--out must not be inside the analytics directory (it holds the inputs)"
    for f in root.rglob("*"):
        if f.is_file() and f.resolve() == target:
            return "--out must not resolve to an input file"
    return None


def write_output(out, text):
    """Write via an exclusive, no-follow temp file in the same directory, then atomically replace."""
    path = Path(os.path.abspath(out))
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o644)
    try:
        with os.fdopen(fd, "w") as fh:
            fh.write(text)
        os.replace(tmp, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(tmp)
        raise


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--cutoff", required=True, type=parse_cutoff, help="ISO 8601 datetime with UTC offset")
    p.add_argument("--match-date-before", type=parse_match_date_before, metavar="YYYY-MM-DD",
                   help="Exclusive report-week bound on match_date (Europe/Amsterdam calendar date), applied in addition to --cutoff")
    p.add_argument("--season", help="Restrict to one season, e.g. 2026-27")
    p.add_argument("--dir", type=Path, default=Path("data/analytics/video"), help="Published analytics directory")
    p.add_argument("--revision", help="Read every input from this git commit (exact historical reproduction)")
    p.add_argument("--out", type=Path, help="Write JSON here instead of stdout")
    p.add_argument("--check-current", action="store_true",
                   help="Exit 1 if the pooled values differ from current.json season_metrics")
    a = p.parse_args(argv)
    if a.out is not None:
        problem = check_out_path(a.out, a.dir)
        if problem:
            p.error(problem)
    snap = Snapshot(a.dir, a.revision)
    result, current = _aggregate(snap, a.cutoff, a.season, a.match_date_before)
    text = json.dumps(result, indent=1, sort_keys=True, allow_nan=False) + "\n"
    if a.out:
        write_output(a.out, text)
    else:
        sys.stdout.write(text)
    if a.check_current:
        if current is None:
            print("MISMATCH current.json absent", file=sys.stderr)
            return 1
        diffs = compare_current(result, a.dir, current=current)
        for d in diffs:
            print("MISMATCH " + d, file=sys.stderr)
        if diffs:
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
