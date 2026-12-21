"""Precompute the deterministic recording-evidence bundle a report author reads for one report week.

Read-only over the evidence. It calls `recording_aggregate.aggregate()` / `known_at()` / `usable_ids()` and
`score_flow_insights.insights()` in-process and implements no calculation of its own, so a scheduled author
(without a shell) reads the same numbers a local author would compute. The bundle is bound to the exact input bytes
(`inputs`) and tool sources (`tools`) by SHA-256; it never records its own commit.

    python3 scripts/authoring_bundle.py --from-readiness            # pipeline: parameters come from data/readiness.json
    python3 scripts/authoring_bundle.py --season 2026-27 --report-week 2026-W50 --match-date-before 2026-12-07 \\
        --cutoff 2026-12-10T22:50:21+01:00 [--out PATH]              # on demand (explicit cutoff)
    python3 scripts/authoring_bundle.py --check data/authoring/2026-27/2026-W50.json   # exit 1 if stale
    python3 scripts/authoring_bundle.py --check-latest                # check the bundle readiness points at

Exit codes: 0 ok (or pipeline skip: readiness has no usable snapshot, nothing written); 1 bundle stale/different;
2 usage error, malformed input or internal error. Standard library only. See docs/data-contract.md.
"""
import argparse
import datetime as dt
import hashlib
import json
import os
import re
import sys
import unicodedata
from pathlib import Path

from analyze_recordings import timestamp
from readiness import recording_stale_codes
from recording_aggregate import aggregate, known_at, parse_cutoff, usable_ids, well_formed
from score_flow_insights import insights

SCHEMA_VERSION = "1.0"
KIND = "hs11_authoring_bundle"
VIDEO = "data/analytics/video"
READINESS = "data/readiness.json"
CURRENT = "data/analytics/current.json"
TOOLS = ("scripts/authoring_bundle.py", "scripts/recording_aggregate.py",
         "scripts/score_flow_insights.py", "scripts/analyze_recordings.py",
         "scripts/storage.py", "scripts/readiness.py")
BOOL_FLAGS = ("score_flow", "season_rate_aggregation", "technical_observations")
GUARDED = ("recordings", "scripts", "reports", "match-reviews", ".github")
SEASON_RE = re.compile(r"^\d{4}-\d{2}$")
WEEK_RE = re.compile(r"^\d{4}-W\d{2}$")
SNAPSHOT_RE = re.compile(r"^data/analytics/history/(\d{4}-\d{2})/(\d{4}-W\d{2})\.json$")
RECORDING_CODES = ("recording_reconciliation_attention", "recording_reconciliation_unavailable")
NOTES = [
    "Use this bundle for a report only if the report cutoff is at or after knowledge_cutoff, latest_published_available_at is at or before knowledge_cutoff (every published recording was then knowable) and no input or tool path changed after the commit that last touched the bundle; otherwise request an on-demand bundle at the report cutoff or use the league-only fallback.",
    "Restricted matches (rate_eligible false) are score-flow only and are never pooled into rates.",
    "A reconciliation warning excludes held matches only; use the remaining verified recording evidence. If recording.status is blocked, do not use recording aggregates.",
    "For player_inputs_stale entries in recording.blocking, omit player and rotation analysis for that match until regenerated. Verified team evidence remains usable.",
    "Every match obeys its own available_at: a backlog match published after its match week is included only for cutoffs at or after that time.",
    "Values are copied from the deterministic tools; do not recompute or adjust them by hand.",
]


class BundleError(Exception):
    """Usage error, malformed input or inconsistent state (exit 2)."""


def sha256(raw):
    return hashlib.sha256(raw).hexdigest()


def read_json_file(path, what):
    try:
        raw = path.read_bytes()
    except OSError as ex:
        raise BundleError(f"cannot read {what}: {ex}")
    try:
        return raw, json.loads(raw)
    except ValueError as ex:
        raise BundleError(f"{what} is not valid JSON: {ex}")


def parse_instant(value, what):
    try:
        return parse_cutoff(value)
    except (argparse.ArgumentTypeError, ValueError, AttributeError, TypeError) as ex:
        raise BundleError(f"{what} must be ISO 8601 with a UTC offset: {ex}")


def parse_monday(value):
    try:
        day = dt.date.fromisoformat(value)
    except (ValueError, TypeError) as ex:
        raise BundleError(f"match_date_before must be a YYYY-MM-DD date: {ex}")
    if day.weekday() != 0:
        raise BundleError(f"match_date_before must be a Monday, got {value}")
    return day


def week_label(monday):
    year, week, _ = monday.isocalendar()
    return f"{year}-W{week:02}"


def validate_params(season, report_week, match_date_before):
    if not isinstance(season, str) or not SEASON_RE.match(season):
        raise BundleError(f"season must look like 2026-27, got {season!r}")
    if not isinstance(report_week, str) or not WEEK_RE.match(report_week):
        raise BundleError(f"report_week must look like 2026-W50, got {report_week!r}")
    monday = parse_monday(match_date_before)
    if week_label(monday) != report_week:
        raise BundleError(f"report_week {report_week} does not match match_date_before {match_date_before} ({week_label(monday)})")
    return monday


def bundle_path(season, report_week):
    return f"data/authoring/{season}/{report_week}.json"


def ref(root, rel):
    """{path, sha256} for an existing repo file, else None."""
    p = root / rel
    return {"path": rel, "sha256": sha256(p.read_bytes())} if p.is_file() else None


def load_readiness(root):
    raw, data = read_json_file(root / READINESS, READINESS)
    if not isinstance(data, dict):
        raise BundleError(f"{READINESS} must be a JSON object")
    return raw, data


def params_from_readiness(root, season_arg=None):
    """(params, None) or (None, reason) when readiness has no usable snapshot (pipeline skip, not a failure)."""
    _, ready = load_readiness(root)
    return params_from_ready(ready, season_arg)


def params_from_ready(ready, season_arg=None):
    """Same as params_from_readiness for an already parsed readiness dict (also used by the publication guards)."""
    snap = ready.get("snapshot")
    if not isinstance(snap, dict) or snap.get("exists") is not True:
        return None, "readiness has no existing league snapshot"
    cutoff_excl, week = snap.get("cutoff_exclusive"), ready.get("report_week")
    match = SNAPSHOT_RE.match(snap.get("path") or "")
    season = season_arg or (match.group(1) if match else None)
    if season is None:
        return None, "season unknown (snapshot path unrecognised and no --season)"
    try:
        validate_params(season, week, cutoff_excl)
    except BundleError as ex:
        return None, f"readiness parameters unusable: {ex}"
    checked_at = ready.get("checked_at")
    try:
        cutoff = parse_cutoff(checked_at)
    except (argparse.ArgumentTypeError, ValueError, AttributeError, TypeError):
        raise BundleError(f"{READINESS} checked_at is missing or has no UTC offset: {checked_at!r}")
    return {"season": season, "report_week": week, "match_date_before": cutoff_excl,
            "cutoff": cutoff, "cutoff_basis": "publication_snapshot"}, None


def read_matches(root):
    """Stream verified products without retaining season-wide rally timelines."""
    packed = (root / "data/layout.json").is_file()
    pattern = "data/????-??/matches/*/statistics.json" if packed else f"{VIDEO}/matches/*.json"
    for path in sorted(root.glob(pattern)):
        raw = path.read_bytes()
        try:
            parsed = json.loads(raw)
            if packed and isinstance(parsed, dict):
                parsed = parsed.get("team")
        except ValueError:
            parsed = None
        yield path.relative_to(root).as_posix(), raw, parsed


def recording_blocking(ready):
    blocking = ready.get("blocking")
    if not isinstance(blocking, list):
        raise BundleError(f"{READINESS} blocking must be a list")
    return sorted(c for c in blocking if isinstance(c, str)
                  and (c in RECORDING_CODES or
                       re.fullmatch(r"(?:artifact_(?:missing|invalid|stale)|player_inputs_stale):data/\d{4}-\d{2}/matches/\d+/statistics.json", c) or
                       c.startswith(("artifact_missing:" + VIDEO, "artifact_invalid:" + VIDEO,
                                                              "artifact_stale:" + VIDEO))))


def build(root, season, report_week, match_date_before, cutoff, cutoff_basis):
    """The bundle as a dict. Reads the working tree under `root`; the wall clock is never consulted."""
    monday = validate_params(season, report_week, match_date_before)
    readiness_raw, ready = load_readiness(root)
    inputs = {READINESS: sha256(readiness_raw)}
    for rel in (CURRENT,):
        r = ref(root, rel)
        if r:
            inputs[rel] = r["sha256"]
    snap_rel = f"data/analytics/history/{season}/{report_week}.json"
    snap_ref = ref(root, snap_rel)
    if snap_ref:
        inputs[snap_rel] = snap_ref["sha256"]
    snapshot = ready.get("snapshot") if isinstance(ready.get("snapshot"), dict) else {}

    # Live check, independent of the (possibly older) readiness.json: published recording sources that
    # data/analytics/video does not reflect (a direct push without regeneration) block the bundle.
    blocking = sorted(set(recording_blocking(ready)) | recording_stale_codes(root))
    video = root / VIDEO
    usable = None
    # A verified index already isolates held matches. Only structural/staleness failures block all.
    fatal = [code for code in blocking if code != "recording_reconciliation_attention"
             and not code.startswith("player_inputs_stale:")]
    if not fatal:
        try:
            usable = usable_ids(video)
        except (ValueError, OSError) as ex:
            raise BundleError(f"cannot read reconciliation index: {ex}")
        if usable is None:
            blocking = sorted(set(blocking + ["recording_reconciliation_unavailable"]))
            fatal = ["recording_reconciliation_unavailable"]

    recording = {"status": "blocked" if fatal else "ok", "blocking": blocking}
    out = {
        "schema_version": SCHEMA_VERSION, "kind": KIND, "season": season, "report_week": report_week,
        "match_date_before": monday.isoformat(), "knowledge_cutoff": cutoff.isoformat(), "cutoff_basis": cutoff_basis,
        "fetched_at": ready.get("last_successful_fetch_at"),
        "recording": recording,
        "readiness": {"path": READINESS, "sha256": inputs[READINESS], "ready": ready.get("ready"),
                      "report_week": ready.get("report_week"), "checked_at": ready.get("checked_at"),
                      "fresh_until": ready.get("fresh_until"), "source_revision": ready.get("source_revision"),
                      "blocking": ready.get("blocking"), "warnings": ready.get("warnings"),
                      "snapshot": {"path": snapshot.get("path"), "cutoff_exclusive": snapshot.get("cutoff_exclusive")}},
        "league": {"current": ref(root, CURRENT), "snapshot": snap_ref},
        "consumer_notes": NOTES,
    }

    latest = latest_text = None
    if not fatal:
        agg = aggregate(video, cutoff, season=season, revision=None, match_date_before=monday)
        for key in ("dirty", "snapshot", "source_revision"):
            agg.pop(key, None)
        for item in agg["inputs"]:
            if not item["path"].startswith("data/"):
                item["path"] = f"{VIDEO}/{item['path']}"
        agg_hashes = {i["path"]: i["sha256"] for i in agg["inputs"]}
        mine = {name: sha256(raw) for name, raw, _ in read_matches(root)}
        for rel in ("reconciliation.json", "current.json"):
            r = ref(root, f"{VIDEO}/{rel}")
            if r:
                mine[r["path"]] = r["sha256"]
        if mine != agg_hashes:
            raise BundleError("analytics inputs changed while the bundle was being generated; rerun")
        inputs.update(agg_hashes)

        match_insights, excluded = {}, {}
        for name, raw, match in read_matches(root):
            if mine.get(name) != sha256(raw):
                raise BundleError("analytics inputs changed during insight generation")
            mid = Path(name).parent.name if name.endswith("/statistics.json") else Path(name).stem
            if not isinstance(match, dict):
                excluded[mid] = ["match_file_malformed"]
                continue
            mid = str(match.get("match_id", mid))
            try:
                published = timestamp(match["available_at"])
                if latest is None or published > latest:
                    latest, latest_text = published, match["available_at"]
            except (KeyError, ValueError, AttributeError, TypeError):
                pass
            if match.get("season") != season:
                continue
            reasons = [r for r in known_at(match, cutoff, monday) if r != "not_eligible_for_season_rate_aggregation"]
            if mid not in usable:
                reasons.append("reconciliation_not_verified")
            eligible = isinstance(match.get("analytical_eligibility"), dict) and \
                match["analytical_eligibility"].get("season_rate_aggregation") is True
            if not reasons and eligible and not well_formed(match):
                reasons.append("match_file_malformed")
            if not reasons:
                try:
                    if isinstance(match.get("analytical_eligibility"), dict):
                        # Strict booleans, so per-match rate_eligible equals the pooled decision (insights() uses truthiness).
                        match = {**match, "analytical_eligibility": {k: (v is True if k in BOOL_FLAGS else v) for k, v in match["analytical_eligibility"].items()}}
                    derived = insights(match, overlay_dir=root / 'data/overlay', cutoff=cutoff, inputs=inputs)
                except (KeyError, TypeError, ValueError, AttributeError, IndexError, ZeroDivisionError):
                    reasons.append("match_file_malformed")
            if reasons:
                excluded[mid] = reasons
                continue
            match_insights[mid] = {"match_date": match["match_date"], "available_at": match["available_at"],
                                   "analytical_eligibility": match["analytical_eligibility"],
                                   "rate_eligible": derived["rate_eligible"], "insights": derived}
        out["aggregate"] = agg
        out["match_insights"] = match_insights
        out["excluded"] = excluded
        out["latest_published_available_at"] = latest_text if latest is not None else None
    else:
        out["latest_published_available_at"] = None

    out["inputs"] = [{"path": k, "sha256": v} for k, v in sorted(inputs.items())]
    here = Path(__file__).resolve().parent
    out["tools"] = [{"path": rel, "sha256": sha256((here / Path(rel).name).read_bytes())} for rel in TOOLS]
    return out


def render(bundle):
    return json.dumps(bundle, sort_keys=True, indent=1, ensure_ascii=False, allow_nan=False) + "\n"


def write_atomic(root, out, text):
    """Atomic replace through an exclusive no-follow temp file; refuses symlinked output or parents below `root`."""
    path = Path(os.path.abspath(out))
    root = Path(os.path.abspath(root))
    real = path.parent.resolve() / path.name
    # Containment is decided by file identity (device, inode), not by spelling: on case-insensitive
    # filesystems a differently cased path names the same directory. Inside the repository only
    # data/authoring/ is writable.
    authoring = root / "data" / "authoring"
    inside = [a for a in real.parents if a.exists() and os.path.samefile(a, root)]
    if inside:
        rel = real.relative_to(inside[0]).parts
        folded = tuple(unicodedata.normalize("NFC", part).casefold() for part in rel)
        under_authoring = any(a.exists() and authoring.exists() and os.path.samefile(a, authoring) for a in real.parents)
        if folded[:2] != ("data", "authoring") or len(folded) < 3 or not (under_authoring or not authoring.exists()):
            raise BundleError(f"output inside the repository must be under data/authoring/: {'/'.join(rel)}")
    if os.path.islink(path):
        raise BundleError("output must not be a symlink")
    below = []  # lexical ancestors of the output strictly below the repository root (found by identity)
    for q in path.parents:
        if q.exists() and os.path.samefile(q, root):
            break
        below.append(q)
    else:
        below = []
    if any(os.path.islink(q) for q in below):
        raise BundleError("output must not sit under a symlinked directory")
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o644)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
    return path


def describe_difference(old, new):
    """Short human reasons why two bundles differ (inputs and tools by path, then other top-level keys)."""
    lines = []
    for key in ("inputs", "tools"):
        a = {i.get("path"): i.get("sha256") for i in old.get(key, []) if isinstance(i, dict)}
        b = {i.get("path"): i.get("sha256") for i in new.get(key, [])}
        for p in sorted(set(a) | set(b)):
            if a.get(p) != b.get(p):
                state = "added" if p not in a else "removed" if p not in b else "changed"
                lines.append(f"{key[:-1]} {state}: {p}")
    for k in sorted((set(old) | set(new)) - {"inputs", "tools"}):
        if old.get(k) != new.get(k):
            lines.append(f"field differs: {k}")
    return lines or ["bytes differ (formatting)"]


def check(root, path, expected=None):
    """0 identical, 1 stale/different; BundleError (2) when the bundle cannot be read."""
    try:
        raw = Path(path).read_bytes()
    except OSError as ex:
        raise BundleError(f"cannot read bundle: {ex}")
    try:
        old = json.loads(raw)
    except ValueError as ex:
        raise BundleError(f"bundle is not valid JSON: {ex}")
    if not isinstance(old, dict) or old.get("kind") != KIND or old.get("schema_version") != SCHEMA_VERSION:
        raise BundleError(f"not a {KIND} {SCHEMA_VERSION} bundle")
    if expected is not None:
        want = {**expected, "cutoff": expected["cutoff"].isoformat()}
        got = {"season": old.get("season"), "report_week": old.get("report_week"),
               "match_date_before": old.get("match_date_before"), "cutoff": old.get("knowledge_cutoff"),
               "cutoff_basis": old.get("cutoff_basis")}
        wrong = sorted(k for k in want if want[k] != got[k])
        if wrong:
            for k in wrong:
                print(f"AUTHORING_BUNDLE_STALE parameter differs from readiness: {k} bundle={got[k]!r} readiness={want[k]!r}", file=sys.stderr)
            return 1
    try:
        cutoff = parse_instant(old["knowledge_cutoff"], "knowledge_cutoff")
        new = build(root, old["season"], old["report_week"], old["match_date_before"], cutoff, old["cutoff_basis"])
    except KeyError as ex:
        raise BundleError(f"bundle is missing parameter {ex}")
    if render(new).encode("utf-8") == raw:
        print(f"AUTHORING_BUNDLE_CHECK ok {path}")
        return 0
    for line in describe_difference(old, new):
        print(f"AUTHORING_BUNDLE_STALE {line}", file=sys.stderr)
    print(f"AUTHORING_BUNDLE_CHECK stale {path}: regenerate with scripts/authoring_bundle.py", file=sys.stderr)
    return 1


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--root", type=Path, default=Path("."), help="repository root (default .)")
    p.add_argument("--from-readiness", "--cutoff-from-readiness", dest="from_readiness", action="store_true",
                   help="take report week, exclusive Monday bound and cutoff (checked_at) from data/readiness.json")
    p.add_argument("--season", help="season, e.g. 2026-27 (required unless the snapshot path in readiness names it)")
    p.add_argument("--report-week", help="ISO week label, e.g. 2026-W50")
    p.add_argument("--match-date-before", help="exclusive Amsterdam Monday bound, YYYY-MM-DD")
    p.add_argument("--cutoff", help="knowledge cutoff, ISO 8601 with UTC offset")
    p.add_argument("--out", type=Path, help="output path (default data/authoring/<season>/<report_week>.json under --root)")
    p.add_argument("--check", type=Path, metavar="PATH", help="exit 1 if PATH differs from a regeneration of its own parameters")
    p.add_argument("--check-latest", action="store_true", help="--check the bundle data/readiness.json points at")
    a = p.parse_args(argv)
    root = a.root
    try:
        if a.check is not None:
            return check(root, a.check)
        if a.check_latest or a.from_readiness:
            params, reason = params_from_readiness(root, a.season)
            if params is None:
                print(f"AUTHORING_BUNDLE_SKIPPED {reason}; nothing written")
                return 0
            if a.check_latest:
                return check(root, root / bundle_path(params["season"], params["report_week"]), expected=params)
        else:
            missing = [n for n in ("season", "report_week", "match_date_before", "cutoff") if getattr(a, n) is None]
            if missing:
                p.error("explicit mode needs --" + ", --".join(m.replace("_", "-") for m in missing) + " (or use --from-readiness)")
            params = {"season": a.season, "report_week": a.report_week, "match_date_before": a.match_date_before,
                      "cutoff": parse_instant(a.cutoff, "--cutoff"), "cutoff_basis": "explicit"}
        bundle = build(root, **params)
        out = a.out or root / bundle_path(params["season"], params["report_week"])
        written = write_atomic(root, out, render(bundle))
        print(f"AUTHORING_BUNDLE_WRITTEN {written} recording={bundle['recording']['status']} basis={params['cutoff_basis']}")
        return 0
    except BundleError as ex:
        print(f"AUTHORING_BUNDLE_ERROR {ex}", file=sys.stderr)
        return 2
    except Exception as ex:  # internal error: distinct from "stale" (1)
        print(f"AUTHORING_BUNDLE_CRASH {type(ex).__name__}: {ex}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
