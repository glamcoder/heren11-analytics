"""Deterministic Monday-readiness status. Stdlib only; no network.

Writes data/readiness.json. Exit 0 when ready, 1 when not ready (file is still written).
"""
import argparse
import datetime as dt
import json
import os
import subprocess
from pathlib import Path
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Europe/Amsterdam")
VERSION = "1.0"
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

    age = None
    if fetched_at is None:
        blocking.add("fetch_time_unknown")
    else:
        age = round((now - fetched_at).total_seconds() / 3600, 2)
    target = monday_hours if now_local.weekday() == 0 else default_hours
    if age is not None and age > target:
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
        warnings.add("recording_reconciliation_unavailable")

    _, overlay = load(root / "data/overlay/status.json")
    if isinstance(overlay, dict) and (overlay.get("errors") or overlay.get("missing_ids")):
        warnings.add("overlay_errors_present")

    return {
        "schema_version": VERSION,
        "checked_at": now.isoformat(),
        "now_local": now_local.isoformat(),
        "report_week": week,
        "snapshot": snapshot,
        "last_successful_fetch_at": fetched_at.isoformat() if fetched_at else None,
        "fetch_age_hours": age,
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


def main(argv=None):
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
    return 0 if result["ready"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
