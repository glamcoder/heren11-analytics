"""Deterministic Monday-readiness status. Stdlib only; no network.

Writes data/readiness.json. Exit codes: 0 ready, 10 not ready (file still written),
2 or anything else = crash/usage error (nothing written).
"""
import argparse
import datetime as dt
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

import storage

TZ = ZoneInfo("Europe/Amsterdam")
VERSION = "1.0"
EXIT_READY, EXIT_NOT_READY, EXIT_CRASH = 0, 10, 2
FUTURE_SKEW = dt.timedelta(minutes=5)
OVERLAY_SKEW = dt.timedelta(minutes=15)  # overlay refresh runs seconds before the fetch time is recorded
SEASON = "2026-27"
REQUIRED = ("data/normalized.json", "data/analytics/current.json", "data/analytics/video/current.json")


def parse_time(text):
    value = dt.datetime.fromisoformat(text.replace("Z", "+00:00"))
    if value.tzinfo is None:
        raise ValueError("timestamp needs a UTC offset: " + text)
    return value.astimezone(dt.timezone.utc)


def report_week(now_local):
    """Monday on or before the local date: the cutoff analyze.py names the snapshot after."""
    monday = now_local.date() - dt.timedelta(days=now_local.weekday())
    year, week, _ = monday.isocalendar()
    return monday, f"{year}-W{week:02}"


def load(path):
    """Return (state, value): state is 'missing', 'invalid' or 'ok'."""
    if not path.is_file():
        return "missing", None
    try:
        return "ok", json.loads(path.read_text(encoding="utf-8"))
    except (ValueError, OSError):
        return "invalid", None


def git_revision(root):
    try:
        out = subprocess.run(["git", "rev-parse", "HEAD"], cwd=root, capture_output=True, text=True, check=True)
        return out.stdout.strip() or None
    except (OSError, subprocess.CalledProcessError):
        return None


def recording_stale_codes(root):
    """artifact_stale codes for published recording sources that data/analytics/video does not reflect:
    a changed, corrected or removed export (hash differs from the match file), an added export,
    or a consolidated match product inconsistent with reconciliation.json. Pure and offline;
    also used by authoring_bundle."""
    blocking = set()
    sha = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
    consolidated = (root / "data/layout.json").is_file()
    pattern = "data/????-??/matches/*/statistics.json" if consolidated else "data/analytics/video/matches/*.json"
    index_stale = "artifact_stale:data/analytics/video/reconciliation.json"
    product_ids = set()
    for match_file in sorted(root.glob(pattern)):
        st, m = load(match_file)
        if consolidated:
            if isinstance(m, dict) and storage.player_inputs_stale(match_file.parent, m):
                blocking.add("player_inputs_stale:" + match_file.relative_to(root).as_posix())
            m = m.get("team") if isinstance(m, dict) else None
            mid = m.get("match_id") if isinstance(m, dict) else None
            if not isinstance(mid, str) or not mid.isdecimal() or mid != match_file.parent.name \
                    or m.get("season") != match_file.parent.parent.parent.name or mid in product_ids:
                blocking.add(index_stale)
            else:
                product_ids.add(mid)
        declared = m.get("source_sha256") if isinstance(m, dict) else None
        if st != "ok" or not isinstance(declared, dict) or not declared:
            continue
        folder = match_file.parent if consolidated else root / "recordings/matches" / str(m.get("season")) / match_file.stem
        ok = all((folder / name).is_file() and sha(folder / name) == digest for name, digest in declared.items())
        if not ok:
            blocking.add("artifact_stale:" + match_file.relative_to(root).as_posix())

    # Added export: an export directory the analyzer has not processed was pushed without regeneration (the
    # per-match check above cannot see it: no match file yet). A directory is known when the analyzer recorded
    # it in coverage.json `rejected` (paths relative to recordings/matches; drafts and unverified exports) or a
    # published match file declares this very manifest. Judged by directory, so a duplicate match ID is not hidden.
    rec_state, rec_index = load(root / "data/analytics/video/reconciliation.json")
    rows = rec_index.get("matches") if isinstance(rec_index, dict) else None
    if consolidated:
        verified_ids, indexed_ids = set(), set()
        if not isinstance(rows, list):
            blocking.add(index_stale)
        else:
            for row in rows:
                mid = row.get("match_id") if isinstance(row, dict) else None
                if not isinstance(mid, str) or not mid or mid in indexed_ids \
                        or row.get("state") not in ("verified", "pending_review", "invalid"):
                    blocking.add(index_stale)
                    continue
                indexed_ids.add(mid)
                if row["state"] == "verified":
                    verified_ids.add(mid)
            if product_ids != verified_ids:
                blocking.add(index_stale)
    if rec_state == "ok" and isinstance(rows, list):
        _, cov = load(root / "data/analytics/video/coverage.json")
        prefix = "recordings/matches/"
        seen_rejected = {str(r.get("path")).replace("\\", "/").removeprefix(prefix) for r in (cov.get("rejected") or []) if isinstance(r, dict)} \
            if isinstance(cov, dict) and isinstance(cov.get("rejected"), list) else set()
        pattern = "data/????-??/matches/*/manifest.json" if consolidated else "recordings/matches/*/*/manifest.json"
        for manifest in sorted(root.glob(pattern)):
            folder = manifest.parent
            season = folder.parent.parent.name if consolidated else folder.parent.name
            if f"{season}/{folder.name}" in seen_rejected:
                continue
            # Published exports live at recordings/matches/<season>/<match_id>/ and analytics at matches/<match_id>.json,
            # so only the file named after this directory can vouch for it: a copied export under another name is new.
            known = False
            for stem in (folder.name,):
                if consolidated:
                    st, doc = load(folder / "statistics.json")
                    m = doc.get("team") if isinstance(doc, dict) else None
                else:
                    st, m = load(root / "data/analytics/video/matches" / f"{stem}.json")
                declared = m.get("source_sha256") if isinstance(m, dict) else None
                if st == "ok" and isinstance(declared, dict) and declared.get("manifest.json") == sha(manifest) \
                        and str(m.get("season")) == season:
                    known = True
            if not known:
                blocking.add(index_stale)
                break

    return blocking


def compute(root, now, fetched_at=None, source_revision=None, monday_hours=6.0, default_hours=30.0, env=None):
    env = os.environ if env is None else env
    now = now.astimezone(dt.timezone.utc)
    now_local = now.astimezone(TZ)
    monday, week = report_week(now_local)
    blocking, warnings = set(), set()

    snap_rel = f"data/analytics/history/{SEASON}/{week}.json"
    state, snap = load(root / snap_rel)
    if state != "ok":
        blocking.add("snapshot_missing" if state == "missing" else "snapshot_invalid")
    snapshot = {"path": snap_rel, "exists": state == "ok",
                "cutoff_exclusive": snap.get("cutoff_exclusive") if isinstance(snap, dict) else None}
    if state == "ok" and snapshot["cutoff_exclusive"] != monday.isoformat():
        blocking.add("snapshot_cutoff_mismatch")
    normalized = root / "data/normalized.json"
    if state == "ok" and normalized.is_file() and (
            not isinstance(snap, dict)
            or snap.get("source_sha256") != hashlib.sha256(normalized.read_bytes()).hexdigest()):
        blocking.add("snapshot_stale")

    age = None
    if fetched_at is None:
        blocking.add("fetch_time_unknown")
    else:
        age = round((now - fetched_at).total_seconds() / 3600, 2)
    target = monday_hours if now_local.weekday() == 0 else default_hours
    if fetched_at is not None:
        if fetched_at > now + FUTURE_SKEW:
            blocking.add("fetch_time_in_future")
        elif now > fetched_at + dt.timedelta(hours=target):  # exact, not the rounded age
            blocking.add("stale_fetch")

    artifacts = []
    for rel in REQUIRED:
        st, _ = load(root / rel)
        artifacts.append({"path": rel, "exists": st != "missing"})
        if st == "missing":
            blocking.add("artifact_missing:" + rel)
        elif st == "invalid":
            blocking.add("artifact_invalid:" + rel)
    artifacts.append({"path": snap_rel, "exists": snapshot["exists"]})

    sha = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
    cur_state, cur = load(root / "data/analytics/current.json")
    norm = root / "data/normalized.json"
    if cur_state == "ok" and norm.is_file() and isinstance(cur, dict) and cur.get("source_sha256") != sha(norm):
        blocking.add("artifact_stale:data/analytics/current.json")
    blocking.update(recording_stale_codes(root))

    _, meta = load(root / "data/metadata.json")
    _, current = load(root / "data/analytics/current.json")
    league_warnings = list(current.get("warnings", [])) if isinstance(current, dict) else []
    if league_warnings:
        warnings.add("league_warnings_present")

    rstate, recon = load(root / "data/analytics/video/reconciliation.json")
    if rstate == "ok" and isinstance(recon, dict):
        rec_status = recon.get("status", "unavailable")
        rec_blocking = list(recon.get("blocking", []))
    else:
        rec_status, rec_blocking = "unavailable", []
    if rec_status == "attention":
        blocking.add("recording_reconciliation_attention")
    elif rec_status != "ok":
        blocking.add("recording_reconciliation_unavailable")

    _, overlay = load(root / "data/overlay/status.json")
    if isinstance(overlay, dict):
        if overlay.get("errors"):
            warnings.add("overlay_refresh_errors")
        if overlay.get("missing_ids"):
            warnings.add("overlay_coverage_incomplete")
        try:
            attempted = parse_time(overlay["attempted_at"])
        except (KeyError, ValueError, TypeError):
            attempted = None
        if attempted is None or (fetched_at is not None and attempted < fetched_at - OVERLAY_SKEW):
            warnings.add("overlay_status_stale")

    return {
        "schema_version": VERSION,
        "checked_at": now.isoformat(),
        "now_local": now_local.isoformat(),
        "report_week": week,
        "snapshot": snapshot,
        "last_successful_fetch_at": fetched_at.isoformat() if fetched_at else None,
        "fetch_age_hours": age,
        "fresh_until": (fetched_at + dt.timedelta(hours=target)).isoformat() if fetched_at else None,
        "freshness_target_hours": target,
        "data_last_changed_at": meta.get("last_changed_at") if isinstance(meta, dict) else None,
        "source_revision": source_revision or git_revision(root),
        "run": {"id": env.get("GITHUB_RUN_ID"), "event": env.get("GITHUB_EVENT_NAME"),
                "attempt": env.get("GITHUB_RUN_ATTEMPT"), "workflow": env.get("GITHUB_WORKFLOW")},
        "league": {"warnings": league_warnings,
                   "completed_matches": current.get("completed_matches") if isinstance(current, dict) else None},
        "recording": {"status": rec_status, "blocking": rec_blocking},
        "required_artifacts": artifacts,
        "ready": not blocking,
        "blocking": sorted(blocking),
        "warnings": sorted(warnings),
    }


def run(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, default=Path("."))
    p.add_argument("--now", type=parse_time, default=None, help="ISO time with offset (tests)")
    p.add_argument("--fetched-at", type=parse_time, default=None, help="time of THIS run's successful fetch")
    p.add_argument("--carry-fetched-at", action="store_true",
                   help="workflows that do not fetch: reuse last_successful_fetch_at from the existing data/readiness.json")
    p.add_argument("--source-revision", default=None)
    p.add_argument("--monday-hours", type=float, default=6.0)
    p.add_argument("--default-hours", type=float, default=30.0)
    p.add_argument("--no-write", action="store_true")
    args = p.parse_args(argv)
    now = args.now or dt.datetime.now(dt.timezone.utc)
    fetched_at = args.fetched_at
    if fetched_at is None and args.carry_fetched_at:
        _, previous = load(args.root / "data" / "readiness.json")
        value = previous.get("last_successful_fetch_at") if isinstance(previous, dict) else None
        fetched_at = parse_time(value) if value else None
    result = compute(args.root, now, fetched_at, args.source_revision, args.monday_hours, args.default_hours)
    if not args.no_write:
        out = args.root / "data" / "readiness.json"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    summary = {k: result[k] for k in ("ready", "report_week", "blocking", "warnings", "fetch_age_hours", "freshness_target_hours")}
    print("READINESS_CHECK", json.dumps(summary, sort_keys=True), flush=True)
    return EXIT_READY if result["ready"] else EXIT_NOT_READY


def main(argv=None):
    try:
        return run(argv)
    except SystemExit:
        raise
    except Exception as exc:  # crash: distinct from "not ready", nothing written
        print(f"READINESS_CRASH {type(exc).__name__}: {exc}", file=sys.stderr)
        return EXIT_CRASH


if __name__ == "__main__":
    raise SystemExit(main())
