# Source reconciliation for recording analytics

Status: v1, issue #6. Implements ADR 0001 decision 1 for `scripts/analyze_recordings.py`. Applies to recording exports v1.0–v1.2; it does not change the export schema except for the optional `reconciliation_decisions` field below.

## Sources and authority

| Source | Role | Stored as |
|---|---|---|
| Nevobo RSS | Authoritative for official results, set scores, points, standings. | `raw/*.xml`, `data/normalized.json` |
| Scoreboard API and video overlay | **One** observational source (same app). Never independent confirmation of each other. | `data/overlay/game-<id>.json` |
| Recording export | Observational, human-approved team-level evidence. | `recordings/matches/<season>/<id>/` |

Nothing in this pipeline edits official results or recording evidence. Raw bytes are retained by Git: every input file is committed, and every output records the SHA-256 of the inputs it was computed from, so the exact prior input is recoverable from history.

## The approved baseline

A published export is approved against the official set scores in its manifest (`official_set_scores`) and, if linked, a particular overlay log. Each analytics run compares the current inputs with that baseline.

## Reconciliation states (per match)

| State | Meaning | Effect |
|---|---|---|
| `verified` | Export valid; Nevobo set scores equal the manifest's; overlay agrees, is unavailable or unlinked, **or** its conflict is covered by the manifest's declared restriction or by a matching decision. | Published in `matches/<id>.json`; contributes to aggregates per its eligibility. |
| `pending_review` | Inputs changed since approval and no approval covers the change. | Not in current aggregates. Last-known-good kept in `quarantine/<id>.json`. Run status `attention`. |
| `invalid` | The export itself fails validation (hash mismatch, malformed rows). | As `pending_review` if previously published; otherwise rejected as today. |

Reason codes for `pending_review`: `official_changed` (Nevobo set scores differ from the manifest), `official_missing` (match absent or malformed in the feed), `overlay_conflict` (overlay disagrees with Nevobo and the match is rate-eligible with no covering decision), `overlay_identity_mismatch` (teams or date disagree).

Reason codes for `invalid`: `export_invalid` (the export fails validation, a decision entry is malformed, the manifest is withdrawn or the match ID is duplicated; the message is kept in `detail`) and `export_removed` (a previously published or quarantined match no longer has a manifest directory). Only `pending_review` states, and `invalid` states of matches that have a previous published output, are listed in `blocking`; a never-published invalid export is only listed under `rejected` in `coverage.json`.

A disagreement never silently flips eligibility. Before v1 of this document, an overlay conflict forced `season_rate_aggregation=false` without review, and an official correction deleted the published file. Both are now explicit `pending_review` states.

## Overlay normalization

The overlay may append unplayed sets as `[0,0]`. Trailing `[0,0]` sets beyond the official set count are ignored and recorded as `overlay_notes: ["placeholder_sets_ignored: N"]`. Any other difference is a conflict. No other normalization is applied.

`validate_match` (and `--check`) never flips eligibility for an uncovered overlay conflict: it keeps the declared eligibility, adds a warning, and the build holds the match as `pending_review/overlay_conflict`.

## Approval transitions

- **Official correction.** A human reviews the new Nevobo scores against the recording, updates the manifest's `official_set_scores` (and the export if rallies change), recomputes hashes and re-approves. The run then returns to `verified`. If the recording cannot be reconciled with the new official score, the export's eligibility is restricted in its manifest with a reason.
- **Overlay conflict.** A human adds a decision to the manifest:
  ```json
  "reconciliation_decisions": [
    {"kind": "overlay_conflict", "overlay_sha256": "<hash of game-<id>.json>",
     "decision": "restrict_rates", "reason": "<why>"}
  ]
  ```
  `decision` is `restrict_rates` (eligibility forced off, as before) or `retain_eligibility`. `retain_eligibility` must justify why the recording, not the overlay, is reliable for the disputed sets (ADR 0001: disputed metrics need explicit justification). A decision applies only while the overlay hash matches; new overlay content requires a new review.
- Manifests that already declare `season_rate_aggregation=false` cover overlay conflicts (existing restricted matches stay `verified`).

## Outputs (`data/analytics/video/`)

- `matches/<id>.json`: verified matches only, unchanged format plus `inputs` (`official_set_scores`, `overlay_sha256`, `overlay_notes`).
- `quarantine/<id>.json`: `{"state", "reasons", "current_inputs", "last_known_good": <previous verified match JSON, byte-for-byte content>, "last_known_good_sha256"}`. Never deleted by a run except when the match returns to `verified`. Agents must not quote it as current evidence; it is history.
- `coverage.json`/`current.json` quarantine fields: `quarantined_match_ids` (sorted) and `quarantined_reasons` (id to reason codes).
- `reconciliation.json`: per-match state, reason codes, approved and current official scores, overlay hash and notes; top-level `status` (`ok` | `attention`) and `blocking` reason list. Deterministic: no wall-clock timestamps, so reruns are byte-identical.
- `current.json` and `coverage.json`: aggregates from verified matches only; list `quarantined_match_ids` with reasons.

`analyze_recordings.py` prints `RECONCILIATION_CHECK {...}`. `--strict` exits 3 when status is not `ok`. The workflows run non-strict so the quarantine state is published; readiness (issue #7) treats `attention` as blocking for recording analytics.

## Guarantees (regression-tested)

1. Official correction: previous output retained as last-known-good, state `pending_review/official_changed`, status `attention`, no deletion.
2. Stray `[0,0]` overlay set: no state change, eligibility unchanged, note recorded.
3. Real overlay conflict on an eligible match: `pending_review`, aggregates exclude it, explicit status, not a silent restriction.
4. Missing or malformed official match: `pending_review/official_missing`.
5. Consistent updated data and unaffected matches: byte-identical outputs.
6. Idempotent rerun: byte-identical outputs.
7. Existing restricted matches (Zaanstad, De Where): unchanged.
