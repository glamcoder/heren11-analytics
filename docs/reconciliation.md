# Source reconciliation for recording analytics

Status: v1, issue #6. Implements ADR 0001 decision 1 for `scripts/analyze_recordings.py`. Applies to recording exports v1.0–v1.2; it does not change the export schema except for the optional `reconciliation_decisions` field below.

## Sources and authority

| Source | Role | Stored as |
|---|---|---|
| Nevobo RSS | Authoritative for official results, set scores, points, standings. | `raw/*.xml`, `data/normalized.json` |
| Scoreboard API and video overlay | **One** observational source (same app). Never independent confirmation of each other. | `data/overlay/game-<id>.json` |
| Recording export | Observational, analyst-accepted team-level evidence. | `recordings/matches/<season>/<id>/` |

Nothing in this pipeline edits official results or recording evidence. Raw bytes are retained by Git: every input file is committed, and every output records the SHA-256 of the inputs it was computed from, so the exact prior input is recoverable from history.

## The approved baseline

A published export is approved against the official set scores in its manifest (`official_set_scores`) and, if linked, a particular overlay log. Each analytics run compares the current inputs with that baseline.

## Reconciliation states (per match)

| State | Meaning | Effect |
|---|---|---|
| `verified` | Export valid; Nevobo set scores equal the manifest's; overlay agrees, is unavailable or unlinked, **or** its conflict is covered by the manifest's declared restriction or by a matching decision. | Published in `matches/<id>.json`; contributes to aggregates per its eligibility. |
| `pending_review` | Inputs changed since approval and no approval covers the change. | Not in current aggregates. Last-known-good kept in `quarantine/<id>.json`. Run status `attention`. |
| `invalid` | The export itself fails validation (hash mismatch, malformed rows). | As `pending_review` if previously published; otherwise rejected as today. |

Reason codes for `pending_review`: `official_changed` (Nevobo set scores differ from the manifest), `official_missing` (match absent or malformed in the feed, including a missing `set_scores` or `url`), `overlay_conflict` (overlay disagrees with Nevobo and the match is rate-eligible with no covering decision), `overlay_identity_mismatch` (teams or date disagree), `overlay_malformed` (overlay set scores are not integer pairs in 0..99, so no comparison is made), `decision_stale` (the manifest carries a decision whose `overlay_sha256` differs from the current overlay file, even if the overlay now agrees; the analyst must update or remove the decision), `overlay_missing` (the manifest links an overlay game but the file is absent; absence never clears a conflict or lifts a restriction).

Reason codes for `invalid`: `quarantine_unreadable` (a quarantine file for the match was unreadable; see Outputs), `export_invalid` (the export fails validation, a decision entry is malformed, the manifest is withdrawn or the match ID is duplicated; the message is kept in `detail`) and `export_removed` (a previously published or quarantined match no longer has a manifest directory). Only `pending_review` states, and `invalid` states of matches that have a previous published output, are listed in `blocking`; a never-published invalid export is only listed under `rejected` in `coverage.json`.

A disagreement never silently flips eligibility. Before v1 of this document, an overlay conflict forced `season_rate_aggregation=false` without review, and an official correction deleted the published file. Both are now explicit `pending_review` states.

## Overlay normalization

The overlay may append unplayed sets as `[0,0]`. Trailing `[0,0]` sets beyond the official set count are ignored and recorded as `overlay_notes: ["placeholder_sets_ignored: N"]`. Any other difference is a conflict. No other normalization is applied.

`validate_match` (and `--check`) never flips eligibility for an uncovered overlay conflict: it keeps the declared eligibility, adds a warning, and the build holds the match as `pending_review/overlay_conflict`.

## Approval transitions

- **Official correction.** The analyst reviews the new Nevobo scores against the recording, updates the manifest's `official_set_scores` (and the export if rallies change), recomputes hashes and re-approves. The run then returns to `verified`. If the recording cannot be reconciled with the new official score, the export's eligibility is restricted in its manifest with a reason.
- **Overlay conflict.** The analyst adds a decision to the manifest:
  ```json
  "reconciliation_decisions": [
    {"kind": "overlay_conflict", "overlay_sha256": "<hash of game-<id>.json>",
     "rallies_sha256": "<manifest sha256 of rallies.csv>",
     "official_set_scores": [[25, 20], [25, 18]],
     "decision": "restrict_rates", "reason": "<why>"}
  ]
  ```
  `decision` is `restrict_rates` (eligibility forced off, as before) or `retain_eligibility`. `retain_eligibility` must justify why the recording, not the overlay, is reliable for the disputed sets (ADR 0001: disputed metrics need explicit justification). A decision applies only while all three bindings match the current inputs: the overlay file hash, the manifest's `sha256["rallies.csv"]` and the current official set scores. A change to any of them leaves the conflict uncovered (`pending_review/overlay_conflict`) and requires a new review. A decision entry must have exactly the keys shown; anything else makes the export `invalid`. The `reason` is analyst-written, lives only in the manifest and must be public-scope with no personal data. Outputs never copy it: `decision_applied` is `{decision, overlay_sha256, reason_sha256}` and the eligibility reason and warnings use fixed strings.
- Manifests that already declare `season_rate_aggregation=false` cover overlay conflicts (existing restricted matches stay `verified`).

## Reviewed chronological score exception (#56)

Nevobo remains authoritative for every official league calculation. Recording analytics normally use the same set endpoints, but an explicitly reviewed recording can retain a different chronological order or point totals when visible gameplay supports it. The API and overlay are supporting observations of one app, not independent evidence; do not infer a corrected timeline from an API discrepancy alone.

Optional manifest field (v1.2; no change to CSV):

```json
"observed_chronology": {
  "set_scores": [[28,30],[18,25],[25,19],[25,21],[13,15]],
  "overlay_sha256": "<exact linked overlay hash, or null if unlinked>",
  "rallies_sha256": "<exact manifest CSV hash>",
  "reason": "<reviewed video evidence and reason for retaining chronological scores>"
}
```

The example shows the API candidate for 2017564, **not approved video results**. The official manifest scores stay exactly as retrieved. Require legal chronological endpoints, same set count and match win/loss count, and explicit analyst acceptance (ADR 0003) of the exception and export. Bind the decision to exact CSV and overlay bytes; changes hold the match as decision_stale. Changes to official scores still require review (official_changed). No automatic reorder, rate upgrade or score correction. The manifest's eligibility declaration still governs; unresolved disputed chronology stays private or restricted under the existing rules. A conflict with different match winner/count is not supported by this narrow exception and requires separate review.

For an approved exception only, analytics expose observed_set_scores at top level and in inputs; each set retains official_score at its official ordinal and adds observed_score at its actual chronological ordinal. expected_rallies, missing_rallies, score timeline, individual/rotation denominators and score-flow calculations use observed endpoints. Legacy calculator fields named official_rallies denote analytical expected rallies for this exception; report them as observed expected rallies, not official totals. inputs.chronology_review records the decision and reason hash, and reconciliation records the observed scores. All existing ordinary outputs keep their shape. Reports show official and observed scores separately in both languages and identify any differences, never replacing official championship data. A later source change requires re-approval and regeneration; no historical archive rewrite.

## Outputs (`data/analytics/video/`)

- `matches/<id>.json`: verified matches only, unchanged format plus `inputs` (`official_set_scores`, `official_record_sha256`, `overlay_sha256`, `overlay_notes`). `official_record_sha256` is the SHA-256 of the canonical JSON (sorted keys, separators `,` and `:`, UTF-8) of the Nevobo match row in `data/normalized.json`. Retrieval times are not recorded here; they are owned by the readiness checks (issue #7).
- `quarantine/<id>.json`: `{"state", "reasons", "current_inputs", "last_known_good": <previous verified match JSON, byte-for-byte content>, "last_known_good_sha256"}`. Never deleted by a run except when the match returns to `verified`. Agents must not quote it as current evidence; it is history.
- `coverage.json`/`current.json` quarantine fields: `quarantined_match_ids` (sorted) and `quarantined_reasons` (id to reason codes).
- Published values are shape-validated: scores must be lists of integer pairs, hashes 64 hex characters, overlay IDs positive integers. Anything else is emitted as `null` with a fixed code in `input_flags` (`approved_scores_malformed`, `overlay_id_malformed`, `official_unavailable`, `overlay_malformed`). `detail` is only ever one of this pipeline's own fixed messages or `Malformed export (<ExceptionType>)`; manifest, CSV and overlay content is never copied into it.
- A feed row that cannot be read is skipped in `coverage.json`, counted in `reconciliation.json` `warnings` (`official_rows_malformed: N`) and never stops the build; every `official_missing` is still reported per match.
- Unreadable quarantine files are renamed to `quarantine/<id>.unreadable.json` (kept as history), the match is quarantined normally from its current `matches/<id>.json`, and from then on the match is held as `invalid/quarantine_unreadable` (excluded from aggregates, listed in `blocking`) for as long as an `.unreadable.json` file exists for it. The analyst resolves it by inspecting and removing that file. If the aside name is already taken, the run keeps the current `matches/<id>.json` untouched, writes nothing for the match, excludes it from all aggregates and blocks the same way.
- Each input (manifest, `rallies.csv`, `observations.json`, overlay file) is read once per run; hashes and parsed content come from the same bytes.
- `--check <dir>` prints the validated export with a `reconciliation` block (`state`, `reasons`). If the state is not `verified` it also sets `effective_rate_eligibility: false`, moves rates to `observed_subset_rates` as for restricted matches and exits 3, so a held match is never mistaken for a verified one. An unreadable feed makes `--check` fail.
- If `data/normalized.json` is missing or unreadable, or has no `results` list, every match becomes `official_missing`, `reconciliation.json` is still written with status `attention` and the blocking code `feed_unreadable`, `RECONCILIATION_CHECK` is printed, and the process exits 1 (also without `--strict`) so a workflow fails before committing anything while the status stays visible in the log. Feed rows without valid `set_scores` are skipped from `coverage.json` and counted in `official_rows_malformed`.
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

## Migration

The first run on this version adds the `inputs` block to each published match and the new top-level fields (`reconciliation.json`, `quarantined_match_ids`, `quarantined_reasons`). No evidence, rate or eligibility value changes. Verify with `python3 scripts/analyze_recordings.py --strict` (exit 0, `RECONCILIATION_CHECK` status `ok`) and by diffing `data/analytics/video` against the previous commit: only additions are expected.

## Rollback

Revert the commit that introduced this behaviour. `quarantine/*.json` files are history: keep them committed (they hold the last verified bytes) or move them out by hand. The old script ignores them. Verify by re-running the old script and confirming `matches/<id>.json` exists for every approved export; restore any missing file from `last_known_good` in its quarantine file (its `last_known_good_sha256` is the hash of the bytes to restore).

## Operator procedure per code

| Code | Check | Resolve |
|---|---|---|
| `official_changed` | Compare `approved_official_set_scores` and `current_official_set_scores` in `reconciliation.json` against the recording. | Update the manifest scores, hashes and rallies if needed and re-approve; or restrict eligibility in the manifest with a reason. |
| `official_missing` | Is the match in `data/normalized.json` and well formed? Run the sync. | Wait for or fix the feed; the match returns to `verified` on its own once the feed row matches the manifest again. |
| `overlay_conflict` | Compare `overlay_set_scores_normalized` with the official scores. | Add a `restrict_rates` or `retain_eligibility` decision bound to the current hashes and scores, or restrict eligibility in the manifest. |
| `overlay_identity_mismatch` | Is the right overlay game linked? | Correct `overlay_game_id` or restore the overlay file. |
| `overlay_missing` | Is `data/overlay/game-<id>.json` present? | Restore the file, or unlink the overlay with a reviewed manifest change. |
| `export_invalid` | Read `detail` and run `--check <dir>`. | Fix the export and hashes, then re-approve. |
| `export_removed` | Was the export deleted on purpose? | Restore the export directory; otherwise keep the quarantine file as history. |
| `quarantine_unreadable` | Inspect `quarantine/<id>.json` and `quarantine/<id>.unreadable.json`. | Move one aside by hand; the next run then proceeds. |

## Source snapshot availability

No input snapshots are stored by this pipeline. The time at which a committed input became available is the commit time of the input file at the analytics revision:

```
git log -1 --format=%cI <analytics-rev> -- <input-path>
```

for `data/normalized.json`, `data/overlay/game-<id>.json` and `recordings/matches/<season>/<id>/*`. The sync commits changed inputs atomically with the outputs computed from them (issue #7), so the inputs at a revision are exactly those the outputs at that revision were computed from. `official_record_sha256` and `overlay_sha256` identify them. Feed and overlay fetch times are carried by the readiness checks (issue #7), not by these outputs.
