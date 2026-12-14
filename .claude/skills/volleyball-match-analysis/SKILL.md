---
name: volleyball-match-analysis
description: Extract validated volleyball recording data and publish structured evidence and deterministic statistics, without report authoring.
---

# Volleyball match analysis

Local recording processor skill (ADR 0003 / ADR 0004). You extract and validate structured, public-safe match evidence and deterministic statistics — **do not** author editorial reports, coaching advice, HTML/Markdown reports, or `site/` changes. Complete the data-only PR and merge once CI is green.

## 1. Identify & prepare

Read `AGENTS.md`, `docs/data-contract.md`, `docs/public-data-policy.md`, and `docs/hs11-rotation-reference.md`. Create/use a scoped branch and keep footage (`recordings/video/`) and working files (`recordings/work/<id>/`) strictly local and gitignored.

- Discover match recordings and sibling parts with `python3 scripts/discover_videos.py --match-id <id>` (see `docs/data-contract.md` §2 for filename conventions). Never commit local paths or video hashes.
- Use `ffprobe` and `.claude/skills/volleyball-match-analysis/scripts/` (`frames.py`, `score_changes.py`, `whistles.py`). Sample small cropped sheets rather than repeated full-resolution dumps.
- Verify match identity, competitive start/end, score orientation, and camera relocations (a relocation within a set is not a new set). Exclude warmup, replays, and dead-ball play. Nevobo is authoritative for official results; API and overlay are one observational source. For chronological set-order discrepancies backed by footage, use `observed_chronology` (`docs/data-contract.md` §4).

## 2. Survey & calculate

Run one whole-match survey across all sets (ordinary and decisive rallies), with targeted refinement only where useful. Prioritize score flow, serving, reception, and attack, then rotations, setting, blocking, and defence where clearly visible. Use at most two concurrent vision annotators in small batches (5–10 rallies), checkpointing locally in `recordings/work/<id>/`.

- Build the three-file export in `recordings/work/<id>/export/` (`manifest.json` schema v1.2 with `status: "finalized"` and `approved_for_publication: false` while drafting, `rallies.csv` using `FIELDS_V11`, `observations.json`). Leave unknown actors/outcomes unknown; never fabricate rallies or infer across gaps.
- Build `player-actions.json` (schema `"1.0"`) and `anchors.json` (`"pilot-0.2"`) in `recordings/work/<id>/pilot/` per `docs/data-contract.md` §5. Omitted rally rows default to `not_reviewed`.
- Validate and calculate locally after each set:
  ```sh
  python3 scripts/analyze_recordings.py --check "$work/export" > "$work/stats.json"
  python3 scripts/player_analytics.py --candidate --bind --actions "$work/pilot/player-actions.json" --rallies "$work/export/rallies.csv" --manifest "$work/export/manifest.json" --match "$work/stats.json"
  python3 scripts/rotation_pilot.py --bind --rallies "$work/export/rallies.csv" --anchors "$work/pilot/anchors.json" --match-json "$work/stats.json" --out "$work/pilot/rotation-statistics.json"
  ```
  (Exit code 3 on `--check` means a held/reconciliation-blocked snapshot — inspect and resolve or declare appropriate `analytical_eligibility` / `reconciliation_decisions` before release.)

## 3. Publish data & stop

1. Perform one evidence and privacy check (`docs/public-data-policy.md`): no names, opponent identifiers, private notes, or local paths.
2. Set `approved_for_publication: true` and exact `sha256` hashes in `manifest.json`, and install:
   - `recordings/matches/<season>/<id>/{manifest.json,rallies.csv,observations.json}`
   - `recordings/player-evidence/<season>/<id>/{player-actions.json,anchors.json}` (optional if player evidence is unavailable)
3. Bind and regenerate deterministic analytics:
   ```sh
   python3 scripts/analyze_recordings.py --bind-player-evidence <id>
   python3 scripts/regenerate.py --mode recordings
   python3 scripts/check_public_privacy.py
   ```
4. Inspect `data/analytics/video/matches/<id>.json` and `data/analytics/video/player-analysis/<id>.json` (confirm `verified` status in `reconciliation.json`).
5. Commit accepted exports and regenerated `data/` outputs on your scoped PR, verify exact-head CI is green, mark ready and merge. Return the merged revision, paths, coverage, unknowns, and any reconciliation restrictions.
