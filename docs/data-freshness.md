# Data freshness, publication and Monday readiness

Status: v1, issue #7. All times ISO 8601; "local" means Europe/Amsterdam.

## Field semantics

`data/metadata.json`
- `last_changed_at`: last time feed content (semantic RSS, parsed JSON, normalized data, feed item counts) **changed**. It says nothing about when data was last fetched; unchanged data keeps an old value. Never use it as freshness.

`data/readiness.json` (written by `scripts/readiness.py`, committed by every sync run)
- `schema_version`, `checked_at` (UTC), `now_local`: when and how the check ran.
- `report_week`: ISO week of the Monday on or before the local date. This names the required snapshot `data/analytics/history/2026-27/<report_week>.json`; the local calendar makes it DST-safe (Sunday 23:30 local is still the previous week).
- `snapshot`: `{path, exists, cutoff_exclusive}` (read from the file; must equal that Monday).
- `last_successful_fetch_at`: time the workflow finished a successful source fetch (`sync.py`) in that run. The recordings workflow carries the previous value over. Absent locally: blocking `fetch_time_unknown`.
- `fetch_age_hours`, `freshness_target_hours`: age at `checked_at` against 6 h on Mondays, 30 h otherwise (`--monday-hours`, `--default-hours`).
- `data_last_changed_at`: copy of `metadata.last_changed_at` (content change, not freshness).
- `source_revision`: git revision the inputs were read from (the parent of the commit that stores this file). Pin reads to the commit that contains the file, then check this value is its parent.
- `run`: `{id, event, attempt, workflow}` from `GITHUB_*` (null locally).
- `league`: `{warnings, completed_matches}` from `data/analytics/current.json`.
- `recording`: `{status, blocking}` from `data/analytics/video/reconciliation.json`; `unavailable` until that file exists.
- `required_artifacts`: existence of the normalized data, current analytics, recording analytics and snapshot.
- `ready`: true iff `blocking` is empty. `blocking` codes: `stale_fetch`, `fetch_time_unknown`, `snapshot_missing`, `snapshot_invalid`, `snapshot_cutoff_mismatch`, `artifact_missing:<path>`, `artifact_invalid:<path>`, `recording_reconciliation_attention`. `warnings` codes (never blocking): `league_warnings_present`, `recording_reconciliation_unavailable`, `overlay_errors_present`.

Weekly snapshots (`data/analytics/history/2026-27/YYYY-Www.json`)
- `cutoff_exclusive`: Monday (local); only results dated before it count. Week number is the ISO week of that Monday.
- Positions are **reconstructed** from archived results (`reconstructed_position`), not official; official standings exist only for "now" in `current.json` (`official_standings`), and differences become warnings. Tie order is provisional (`provenance` says so).
- `recent_form` (in `data/normalized.json`) lists results newest first, at most five, W/L only.

## Publication model

One workflow run is one transaction: tests, fetch and validate, league analytics, recording analytics, readiness, then a single commit of raw data, analytics and `data/readiness.json` (even when nothing else changed, so each run leaves a verifiable heartbeat). A failure in any earlier step commits nothing; fetched `raw/` and `data/overlay/` are kept as the artifact `sync-inputs-<run_id>` (30 days). If the push is rejected, `scripts/publish_sync.sh` resets onto the new `main`, restores the fetched inputs, recomputes all outputs and retries, at most 3 pushes, never forcing. Not ready is a status, not a failure: the commit is still published. Outcomes appear once per run in the job summary; there are no notifications.

## Schedule reality

Cron is not punctual: in December 2026 scheduled runs started 10-14 hours late, and Monday needed manual dispatches. Monday has extra crons (03:17, 05:17, 07:17 UTC) plus `workflow_dispatch`.

## Monday procedure for the weekly author

1. Read `data/readiness.json` at a pinned revision. Accept only `ready=true` with `report_week` equal to the report week and `checked_at` within the freshness target.
2. If not ready: request a dispatch of `sync.yml` (`gh workflow run sync.yml`, by the owner or any agent that can). Do not assume the ChatGPT connector can dispatch. Then re-read `data/readiness.json` at the new main revision.
3. If still not ready: produce the report anyway with an explicit freshness limitation quoting `blocking`, `fetch_age_hours` and `checked_at`. Never present stale data as current.
