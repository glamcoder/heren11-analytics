# Recording analytics v1.2 — team-level pilot

New exports use schema 1.2. Existing schema 1.0 and 1.1 exports remain supported unchanged; the output analytics schema is 1.2. The original source schema is recorded separately. Do not silently upgrade existing published observations or fabricate additional fields.

For team-specific formation recognition and future rotation annotation, read `docs/hs11-rotation-reference.md`. The reference does not add fields to v1.x or authorize individual attribution.

Every new recording assessment must also follow `docs/player-analytics-standard.md` and ADR 0002, collecting full-match player evidence and producing per-player analysis. The standing HS11 consent does not change this v1.x team-only export schema: use the existing separate player-evidence directory and match-review contract for accepted public player statistics.

This is a deliberately small, versioned contract. The local video agent observes; Python validates and calculates; the weekly agent interprets. No video processing on CI. Do not mix the legacy rally-log CSV format (local-only legacy analyses) with this one.

## Locations and publication

Use recordings/video/ for video and recordings/work/<match-id>/ for private working data, images, detailed player notes and provisional CSVs. Both are ignored. Only an analyst-accepted, anonymized export goes in recordings/matches/<season>/<Nevobo match ID>/. The repository is public; do not commit identifiable images, video links, local filenames or personal assessments, and keep the v1 export free of player-level data (no shirt numbers or names in rally or observation exports). The shirt-number and role policy for tracked files is in docs/public-data-policy.md. The team-facing detailed report stays local unless separately approved. The legacy analyses (recordings/analysis/) and coaching reports (recordings/reports/) were migrated to recordings/matches/ and are no longer tracked; both paths are ignored and kept only locally, with a checksummed archive in recordings/work/legacy/. Untracking does not remove them from Git history.

The public export contains exactly manifest.json, rallies.csv and observations.json. Legacy sanitized report.md may remain as historical evidence but is not consumed by CI or Pages. New processors do not author it (ADR 0004). A finalized manifest is the commit marker: publish the files together in one commit, after the lightweight analyst check (ADR 0003).

## Manifest example (Croonenburg, 4 December 2026)

The following is a template, NOT a completed dataset; replace placeholders after inspecting actual footage. The official match is 2017479, overlay game 16, 1–3 (21–25, 19–25, 25–21, 9–25), 170 expected rallies. Overlay has no point events.

    {
      "schema_version": "1.2",
      "season": "2026-27",
      "nevobo_match_id": "2017479",
      "overlay_game_id": 16,
      "match_date": "2026-12-04",
      "team": "Spaarnestad HS 11",
      "opponent": "Croonenburg HS 2",
      "official_set_scores": [[21,25],[19,25],[25,21],[9,25]],
      "available_at": "<actual ISO-8601 timestamp with timezone when finalized>",
      "status": "finalized",
      "approved_for_publication": false,
      "analytical_eligibility": {"score_flow":true,"season_rate_aggregation":true,"technical_observations":true,"reason":"Complete reconciled score timeline; targeted technical sample"},
      "videos": [{"video_id":"part1","duration_seconds":0}],
      "sha256": {"rallies.csv":"<actual SHA-256>","observations.json":"<actual SHA-256>"}
    }

Each video ID is a non-identifying token, each duration positive from ffprobe. Use additional entries for each part. Keep original filename/video hash mapping privately in work/. Scores always HS11 perspective. Set status finalized for local validation; leave approval false until the analyst accepts the export. available_at records actual analysis availability, not match date. Never backdate it.

## rallies.csv

Exact header for schema 1.1 and 1.2 exports (`FIELDS_V11`):

    set,rally,video_id,t_serve,t_end,score_us_before,score_them_before,score_us_after,score_them_after,serving,serving_source,winner,outcome,actor,score_confidence,outcome_confidence,timing_confidence,visibility,review_status,t_score_change,phase,phase_confidence

Schema 1.0 uses the same header without the final four columns (`FIELDS_V1` / legacy `FIELDS`).

One row per confirmed scored point from the recording, sorted by set then **absolute** rally index = sum of post-point scores. If a clip begins at 6–3, the next scored point is rally 10, not 1. Do not invent missing rows. Gaps are derived from missing absolute indices and approved chronological set totals (normally official; see docs/reconciliation.md for observed_chronology). Partial first/last rallies may have blank timestamp(s); no phantom durations. All timestamps in seconds relative to video_id, not a concatenated clock. Each logged point has before and after score and one +1 increment. Replays/corrections are not scored points. Deuce is supported. Preserve ambiguous score states locally until resolved; only high/medium score confidence enters this contract.

serving: us/them/unknown. serving_source: observed/inferred/unknown. Winner-serves-next inference allowed only across known contiguous scored points; no inference across gaps or at initial serve without evidence. winner: us/them. outcome: ace/kill/block/serve_error/reception_error/attack_error/ball_handling/net_fault/line_fault/rotation_fault/other_error/unknown. actor: winner for earned outcomes, losing side for errors, unknown otherwise. Confidence: high/medium/low/unknown (score high/medium only). visibility: full/partial/score_only. Do not classify score_only endings. Low-confidence classifications are hypotheses, not confirmed counts. Use Python csv.DictWriter with the exact version-specific header from scripts/analyze_recordings.py; never manually concatenate CSV. No names or shirt numbers, tags, or free-text notes in the public rally log. Detailed personal evidence stays local.

## Review status, phase and scoreboard time (v1.1)

- review_status: reviewed / not_reviewed / unknown. Reviewed means the action footage was actually examined, even if the ending is unknown. Not reviewed means only score flow was reconstructed. Unknown is for migration where scope cannot be established. Visibility is separate: full / partial / score_only describes the available evidence, not the effort expended. A reviewed score_only row is possible when a clip was inspected but reveals only score. Do not classify outcomes or phases for unreviewed/unknown review status or score_only visibility.
- t_score_change: optional video-relative seconds when the scoreboard displays the final accepted post-rally score after any correction or replay. It may lag the actual rally ending; do not substitute it for t_end or use it to calculate duration. Leave blank where not observed. If a correction is needed, use the accepted corrected state and retain raw transitions privately. Times must be within the identified clip and nondecreasing within a set/video. A timestamp locates evidence, not a confirmed contact.
- phase: serve / reception / first_attack / transition / unknown. Describe the phase of the rally in which the deciding point occurred, from the serving/receiving team's observable sequence; transition means play continued beyond the receiving team's first attack (or a clear subsequent exchange), not a proven technical cause. A serve error is serve; a direct serve point/reception failure is reception; a point decided on the receiving team's first attack is first_attack. Do not infer phase solely from score or duration. If the point phase cannot be established, use unknown. Phase is independent of outcome; an unknown outcome can have a known phase.
- phase_confidence: high / medium / low / unknown; unknown iff phase unknown. Low/medium findings must remain qualified. Report counts for the reviewed sample only, not an estimate of the full match. Do not extrapolate selected scoring runs.
- Optional manifest review_notes object records the review scope and method; if reviewed_rallies, reviewed_classified, reviewed_unclassified or not_reviewed are supplied, they must match validated row counts. Avoid personal details. Legacy v1.0 rows default to unknown review scope except classified outcomes and a documented explicit visibility convention (as in Croonenburg); do not infer missing phase or scoreboard timestamps from narrative.
- For new writers import FIELDS_V11, not FIELDS. Retain the three-file export and hash exact bytes.

## Analytical eligibility (v1.2)

New manifests must declare exactly:

    "analytical_eligibility": {
      "score_flow": true,
      "season_rate_aggregation": false,
      "technical_observations": false,
      "reason": "Ambiguous rally order leaves a non-representative validated subset"
    }

All three flags are JSON booleans and reason is a nonempty anonymized explanation of at most 500 characters. Accepted exports must contain usable reconciled score-flow evidence, so score_flow must be true. Technical observations require reviewed rallies; false means use only factual score-flow observations, not technical hypotheses. The flag is a analyst-reviewed scope declaration, not a semantic verification of observation prose. Validity does not imply statistical representativeness.

Use season_rate_aggregation=false when score-source conflict or systematically missing rally order makes observed rate denominators misleading. A missing recording interval may still support qualified observed-sample rates when explicitly justified; no universal coverage threshold. An unresolved overlay/official set-score conflict cannot enter pooled rates. A reviewed observed_chronology exception under docs/reconciliation.md may retain declared eligibility for independently verified video chronology; it never alters official scores. Only export reconciled rows; do not fabricate or reshape conflicting scores. Older v1.0/v1.1 sources without a declaration retain legacy observed-sample eligibility for backward compatibility unless the overlay conflicts.

For restricted datasets, the match-level sideout, breakpoint, late, close_late and next_sideout_after_lost_serve are null; raw validated-subset diagnostics remain under observed_subset_rates, at match and set level, NOT full-match metrics. Set-level raw rates are moved into that diagnostic object. Never use these for public performance comparisons. Unrestricted incomplete datasets are marked observed_sample, not full_match. All valid datasets contribute to coverage and remain available for opponent observations; season_metrics includes only rate-eligible matches and lists contributing/excluded IDs and contributing coverage. Explicitly apply these eligibility flags when reaggregating a historical cutoff. A bounds estimate from incomplete score order needs reproducible evidence, assumptions about starting/ending serves, and verified enumeration; v1.2 does not compute or certify such bounds.

## observations.json

A JSON array (empty [] permitted). Each item has exactly id (unique), category, finding, confidence (high/medium/low), evidence (nonempty array of {"set":3,"rally":12} references to actual logged absolute rallies), recommendation. Only team-level anonymized observations. Separate observation from recommendation; no causal claims without evidence. The report agent can look up timestamps, score states and visibility from match analytics. Do not use team-level outcome counts to claim individual performance.

### Local video filenames and discovery

Name new recordings `YYYYMMDD-Home Team Name-vs-Guest Team Name.mp4`, using the actual game date in Europe/Amsterdam and the official Nevobo home/guest team names (including squad number). For split recordings, suffix **every** part with `-part-1`, `-part-2`, etc. before `.mp4`; numbers are chronological, contiguous from 1, with no leading zero. Preserve spaces and punctuation; reserve `-vs-` and `-part-` as delimiters. Example: `20261211-Croonenburg HS 2-vs-Spaarnestad HS 11-part-1.mp4`. Do not use upload date or camera-side order.

From the repo root, run `python3 scripts/discover_videos.py "recordings/video/20261211-Croonenburg HS 2-vs-Spaarnestad HS 11-part-1.mp4"` to find sibling parts, or `python3 scripts/discover_videos.py --match-id 2017564` to discover a match recursively in the ignored local archive. Optional `--directory` chooses another local archive and `--normalized` chooses the pinned normalized snapshot. The tool matches date, home and away names against official results/fixtures (only case, Unicode composition and whitespace normalized); it deduplicates matching IDs, rejects ambiguous identities and mixed/duplicate/missing parts, and sorts numerically. A named part does not prove that the final part exists; check recording coverage visually. A fixture candidate does not prove a played result. Verify the match and footage independently before analytics/publication; refresh official data if necessary.

The tool is read-only and its path output is private. Do not commit filenames or local mappings. For new evidence use suggested IDs part1, part2, etc.; preserve already established video IDs and timestamps for existing evidence. Legacy filenames and non-MP4 sources remain supported by explicitly supplied files in confirmed order and independent match identity verification; do not silently fall back on ambiguous canonical names. Do not rename existing files or move them automatically. For a requested YouTube acquisition, retain the downloaded original and apply the convention to a verified local copy only if appropriate (never relabel a non-MP4 container as MP4).

## Local validation

From repo root:
    python3 scripts/analyze_recordings.py --check recordings/work/2017479/export
This writes nothing, prints the validated per-match JSON. The local agent may redirect it to private work/stats.json. Set official scores from normalized.json, verify video identity and overlay independently, and follow docs/reconciliation.md for any reviewed chronological exception. Update hashes with Python hashlib.sha256(path.read_bytes()).hexdigest() after final edits, never guess. Revalidate after setting approval true and before committing. Do not manually edit generated data/analytics/video files.

## Routine publication (ADR 0003)

Use the same match branch/PR as analysis. Validate local candidate inputs before acceptance, install sanitized accepted exports, regenerate with `python3 scripts/analyze_recordings.py --bind-player-evidence <id>` when sidecars are available (ordinary regeneration otherwise), and merge evidence and derived data. Stop there; the independent ChatGPT author owns report archives. CI and existing recording regeneration refresh downstream artifacts. No direct-main publisher or manual approval is required. Never expose private evidence.

## Optional legacy atomic publication

After analyst acceptance and local validation, publish an export with its regenerated outputs as one commit:

    scripts/publish_recording.sh [--dry-run] recordings/matches/<season>/<id>

The tool publishes only the explicitly selected export directory and refuses (nothing committed) unless: nothing else under `recordings/matches/` or `data/` differs from HEAD (staged, unstaged or untracked) and the index is empty, on `main` at `origin/main`; the export directory contains exactly `manifest.json`, `rallies.csv`, `observations.json` and optional `report.md`; the manifest has `status` `finalized`, `approved_for_publication` exactly `true` and matching `sha256`; `analyze_recordings.py --check` exits 0; and after regeneration the match is `verified` in `reconciliation.json`. It regenerates `data/analytics/video`, `data/readiness.json` and the authoring bundle `data/authoring/**` (`docs/authoring-bundle.md`) as `.github/workflows/recordings.yml` does, and commits the export (deletions included, so a removed `report.md` is removed) plus those outputs once via `scripts/publish_sync.sh` (no force; on a moved tip it resets onto the new tip, re-runs all of the validation above and recomputes the outputs, at most `PUBLISH_MAX_ATTEMPTS` times). Only the selected export, `data/analytics/video/**`, `data/readiness.json` and `data/authoring/**` are ever staged; `recordings/video`, `recordings/work` and `.private` never are. `--dry-run` validates, regenerates and lists the files that would be committed, but commits nothing; regenerated files stay in the working tree unstaged. CI regeneration remains the fallback for exports pushed without the tool.

Legacy direct-main recovery paths (legacy import or emergency repair): push normally (the optional `scripts/hooks/pre-push` only warns; no override exists or is needed), let `recordings.yml` regenerate analytics, readiness and the authoring bundle, then verify with `python3 scripts/check_publication_atomicity.py` (exit 0) and a ready `data/readiness.json`. Until then readiness reports `artifact_stale` and the authoring bundle is quarantined. This is detection, not prevention: GitHub does not block direct pushes here. Audit and consumer check: `docs/data-freshness.md` ("Recording publication atomicity").

## Metrics

Official result is always sourced from Nevobo. Logged and missing rallies are separate from official total. Side-out = wins / known opposing serves; break-point = wins / known own serves. Known serving includes inferred service order; separately report observed coverage. Late = pre-score either team >=20 (10 fifth); close late additionally absolute margin <=2. Next side-out after losing serve requires contiguous rallies and known serving side. Runs and lead changes are observed within contiguous segments only, never across missing points. Duration sample excludes partial/score-only or uncertain timings. Outcome counts are descriptive classifications, not confirmed true totals; confidence distributions accompany them. Phase counts are grouped by rally winner and confidence; review scope, score-update coverage, observed largest lead/deficit and phase coverage accompany them. No attack efficiency, reception grade, individual rankings, rotation analytics or automated video/overlay point-event fusion in v1.1. Overlay identity and final set scores are checked; conflicts are explicitly flagged and official Nevobo remains authoritative. Never assume a recording log is independently verified footage.

JSON output is deterministic and includes hashes. A failed dataset is excluded from summaries and listed in coverage.json; official sync remains independent. Archived weekly reports are not edited retrospectively except as explicitly authorized revised or corrected editions, which follow the rules in docs/report-depth-standard.md ("Explicitly requested revised editions") and keep prior editions in Git history.

Source reconciliation (Nevobo, overlay and recording drift, quarantine of last-known-good outputs, optional `reconciliation_decisions` in the manifest) is specified in `docs/reconciliation.md`.

Pooled rates as known at a past cutoff: `python3 scripts/recording_aggregate.py --cutoff <ISO 8601 datetime with offset> [--match-date-before <YYYY-MM-DD>] [--season <season>] [--check-current]` recomputes the season pooled rates from the published per-match files, counting only matches whose match date is on or before the cutoff's Europe/Amsterdam calendar date and whose `available_at` is at or before the cutoff (the knowledge deadline), also with `--match-date-before` the match date must be strictly before that date (the exclusive report-week bound, an Amsterdam calendar date; both bounds are applied and the output records `cutoff` and `match_date_before`), whose `analytical_eligibility.season_rate_aggregation` is true and whose `reconciliation.json` state is `verified`; a match file that is not valid JSON, not an object, or (when otherwise eligible) lacks the field shapes the pooling reads (`season`, rally counts, `sets` with rate, counter and `score_timeline` fields) is excluded with `match_file_malformed`; every other match is listed under `excluded` with reasons. The cutoff filters one snapshot (the working tree, or a pinned commit with `--revision <commit>`); exact historical reproduction requires `--revision <the report's pinned source_revision>`, because later corrections can change the files for an earlier cutoff. Reconciliation state is read from the same snapshot: the pinned revision must contain `reconciliation.json`, and only matches `verified` there (and not in that revision's `current.json` `quarantined_match_ids`) contribute. A revision that predates `reconciliation.json` is not an error: every match is excluded with `reconciliation_index_absent_at_revision` and the output carries `reconciliation_index: absent_at_revision`, so such a revision cannot reproduce rates; use a revision that has the index. `--check-current` also requires `season_metrics.<season>.contributing_match_ids` and `excluded_match_ids` in `current.json`, and reports a mismatch if either is missing. `--out` refuses symlinked or input-resolving paths and writes atomically. Report authors use it instead of aggregating by hand; `--check-current` exits non-zero if the result differs from `current.json`. `score_flow_insights.py --cutoff` checks, for each supplied match whose ID is `verified` and not quarantined in `<dir>`, that the file is byte-identical to `<dir>/matches/<match_id>.json` (the snapshot the reconciliation state belongs to), and exits 2 if any such file differs or that snapshot file is absent. Supplied matches that are held or quarantined are dropped without that check (exit 0, possibly with empty output), so a zero exit does not mean every input was accepted.

Precomputed authoring bundle: the pipeline publishes `data/authoring/<season>/<YYYY-Www>.json`, which wraps this aggregate and the per-match `score_flow_insights` output for one report week with input and tool hashes, so a consumer without a shell reads the same values. Contract: `docs/authoring-bundle.md`.

Exclusion reason codes emitted by `recording_aggregate.py` (a match may carry several):
- `match_file_malformed`: file is not a JSON object or lacks the fields the pooling reads.
- `match_date_missing_or_invalid`: `match_date` absent or not an ISO date.
- `match_date_after_cutoff`: match date is after the `--cutoff` Amsterdam calendar date.
- `match_date_not_before_bound`: match date is on or after `--match-date-before`.
- `available_at_missing_or_invalid`: `available_at` absent or not a datetime with offset.
- `available_at_after_cutoff`: recording was not available by the knowledge cutoff.
- `not_eligible_for_season_rate_aggregation`: `analytical_eligibility.season_rate_aggregation` is not true.
- `reconciliation_index_absent_at_revision`: the snapshot has no `reconciliation.json`.
- `reconciliation_state_missing`: the match has no entry in `reconciliation.json`.
- `reconciliation_<state>`: the state is not `verified` (for example `reconciliation_held`).
- `quarantined`: the match is in `quarantined_match_ids`.
- `quarantine_index_malformed`: `quarantined_match_ids` is unreadable, so quarantine cannot be ruled out.
- `no_published_match_file`: no published match file exists for this match. Its hold or quarantine status is only established when `quarantined`, a `reconciliation_<state>` reason or a well-formed quarantine index accompanies it; together with `quarantine_index_malformed` the status is unknown, and must be reported as unknown.
- `published_match_file_missing`: a verified, unquarantined match has no published file.


## Independent processor output (ADR 0004)
Any processor can produce the same existing manifest/rally/observation and player-actions/anchors interchange. Public outputs are data only. Run `python3 scripts/analyze_recordings.py --bind-player-evidence <id>` after accepting and installing one match's sidecars; binding checks unchanged rally mappings. Regular regeneration is read-only over evidence. The generated team JSON in data/analytics/video/matches/<id>.json and optional independent player/rotation extension in data/analytics/video/player-analysis/<id>.json are report-independent inputs. Missing or invalid individual evidence omits that product, without blocking verified team data or other matches. Never write report archives or tactical recommendations as part of this processor. The report author uses separate skills and the existing archive publisher.
