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
- `fresh_until`: `last_successful_fetch_at` + target. Readers compare their own verification time with it.
- `data_last_changed_at`: copy of `metadata.last_changed_at` (content change, not freshness).
- `source_revision`: git revision the inputs were read from (the parent of the commit that stores this file). Pin reads to the commit that contains the file, then check this value is its parent.
- `run`: `{id, event, attempt, workflow}` from `GITHUB_*` (null locally).
- `league`: `{warnings, completed_matches}` from `data/analytics/current.json`.
- `recording`: `{status, blocking}` from `data/analytics/video/reconciliation.json`; `unavailable` (blocking) when that file is absent.
- `required_artifacts`: existence of the normalized data, current analytics, recording analytics and snapshot.
- `ready`: true iff `blocking` is empty. `blocking` codes: `stale_fetch`, `fetch_time_unknown`, `snapshot_missing`, `snapshot_invalid`, `snapshot_cutoff_mismatch`, `snapshot_stale` (snapshot `source_sha256` differs from `normalized.json`, e.g. after a corrected earlier result), `fetch_time_in_future` (fetch time more than 5 minutes ahead of `checked_at`), `artifact_missing:<path>`, `artifact_invalid:<path>`, `artifact_stale:<path>` (`current.json` `source_sha256` differs from `normalized.json`, or a recording match output's declared source hashes differ from `recordings/`), `recording_reconciliation_attention`, `recording_reconciliation_unavailable`. `warnings` codes (never blocking): `league_warnings_present`, `overlay_refresh_errors` (this run's overlay requests failed, from `data/overlay/status.json` `errors`), `overlay_status_stale` (`attempted_at` absent or older than the fetch), `overlay_coverage_incomplete` (`missing_ids`).
- Exit codes of `readiness.py`: 0 ready, 10 not ready (file written), anything else is a crash and nothing is written.

Weekly snapshots (`data/analytics/history/2026-27/YYYY-Www.json`)
- `cutoff_exclusive`: Monday (local); only results dated before it count. Week number is the ISO week of that Monday.
- Positions are **reconstructed** from archived results (`reconstructed_position`), not official; official standings exist only for "now" in `current.json` (`official_standings`), and differences become warnings. Tie order is provisional (`provenance` says so).
- `recent_form` (in `data/normalized.json`) lists results newest first, at most five, W/L only.

## Publication model

One workflow run is one transaction: tests, fetch and validate, league analytics, recording analytics, readiness, then a single commit of raw data, analytics and `data/readiness.json` (even when nothing else changed, so each run leaves a verifiable heartbeat). A failure in any earlier step commits nothing; fetched `raw/` and `data/overlay/` are kept as the artifact `sync-inputs-<run_id>-<attempt>` (30 days; every fetched response is staged outside the repo before validation, so a sibling-feed failure loses nothing). Workflows always build on `main`, and `scripts/publish_sync.sh` pushes only a single commit directly on the freshly fetched tip, so a dispatch from another branch cannot publish branch commits. If the tip moved or the push is rejected, it resets onto the new `main`, restores only the files this run fetched (`SYNC_FETCHED_MANIFEST`; a file changed or deleted on one side and changed on the other fails the run with nothing published) and recomputes overlay coverage (`sync.py --overlay-coverage-only`) from the merged tree, recomputes all outputs and retries, at most 3 pushes (`PUBLISH_MAX_ATTEMPTS`, 1-10), never forcing. Not ready is a status, not a failure: the commit is still published. Outcomes appear once per run in the job summary; there are no notifications.

## Schedule reality

Cron is not punctual: in December 2026 scheduled runs started 10-14 hours late, and Monday needed manual dispatches. Monday has extra crons (03:17, 05:17, 07:17 UTC) plus `workflow_dispatch`.

## Monday procedure for the weekly author

1. Read `data/readiness.json` at a pinned revision. Accept only `ready=true` with `report_week` equal to the report week and verification time (now) not later than `fresh_until`. `checked_at` is when the file was computed, not proof that it is still fresh.
2. If not ready: record the time T, then request a dispatch of `sync.yml` (`gh workflow run sync.yml`, by the owner or any agent that can). Do not assume the ChatGPT connector can dispatch. Then poll, bounded (every 5 minutes for at most 60 minutes), reading `data/readiness.json` at the current `main` until it shows the dispatched sync: `run.id` equal to the dispatched run when known; otherwise `run.workflow` = `Sync Nevobo`, `run.event` = `workflow_dispatch` and `checked_at` >= T. A readiness file written by the recordings workflow never satisfies the poll. Search the history of `data/readiness.json` on `main` since T (e.g. `git log --since=T -- data/readiness.json`), not only the tip, because the recordings workflow may republish readiness after the sync; read the file at the sync's own publication commit. Then re-pin the latest `main` and confirm current artifacts and freshness before authoring: an earlier successful sync alone is not current readiness. Only that file counts; apply step 1 to it. If the poll times out, go to step 3.
3. If still not ready: produce the report anyway with an explicit freshness limitation quoting `blocking`, `fetch_age_hours` and `checked_at`. Never present stale data as current.
