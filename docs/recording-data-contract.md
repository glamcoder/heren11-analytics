# Recording analytics v1 — team-level pilot

This is a deliberately small, versioned contract. The local video agent observes; Python validates and calculates; the weekly agent interprets. No video processing on CI. Do not mix the legacy recordings/analysis CSV format with this one.

## Locations and publication

Use recordings/video/ for video and recordings/work/<match-id>/ for private working data, images, detailed player notes and provisional CSVs. Both are ignored. Only an explicitly human-approved, anonymized export goes in recordings/matches/<season>/<Nevobo match ID>/. The repository is public; do not commit player names/numbers, identifiable images, video links, local filenames, roster information, or personal assessments in the v1 export. The team-facing detailed report stays local unless separately approved. Existing legacy recordings remain untouched pending a reversible local migration and privacy review. Ignoring files does not remove previously tracked files or history.

The public export contains exactly manifest.json, rallies.csv and observations.json. Optional sanitized report.md may be retained after explicit approval but is not consumed by CI or Pages. A finalized manifest is the commit marker: publish the files together in one commit, after human review.

## Manifest example (Croonenburg, 4 December 2026)

The following is a template, NOT a completed dataset; replace placeholders after inspecting actual footage. The official match is 2017479, overlay game 16, 1–3 (21–25, 19–25, 25–21, 9–25), 170 expected rallies. Overlay has no point events.

    {
      "schema_version": "1.0",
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
      "videos": [{"video_id":"part1","duration_seconds":0}],
      "sha256": {"rallies.csv":"<actual SHA-256>","observations.json":"<actual SHA-256>"}
    }

Each video ID is a non-identifying token, each duration positive from ffprobe. Use additional entries for each part. Keep original filename/video hash mapping privately in work/. Scores always HS11 perspective. Set status finalized for local validation; leave approval false until human approves export. available_at records actual analysis availability, not match date. Never backdate it.

## rallies.csv

Exact header:

    set,rally,video_id,t_serve,t_end,score_us_before,score_them_before,score_us_after,score_them_after,serving,serving_source,winner,outcome,actor,score_confidence,outcome_confidence,timing_confidence,visibility

One row per confirmed scored point from the recording, sorted by set then **absolute** rally index = sum of post-point scores. If a clip begins at 6–3, the next scored point is rally 10, not 1. Do not invent missing rows. Gaps are derived from missing absolute indices and official set totals. Partial first/last rallies may have blank timestamp(s); no phantom durations. All timestamps in seconds relative to video_id, not a concatenated clock. Each logged point has before and after score and one +1 increment. Replays/corrections are not scored points. Deuce is supported. Preserve ambiguous score states locally until resolved; only high/medium score confidence enters this contract.

serving: us/them/unknown. serving_source: observed/inferred/unknown. Winner-serves-next inference allowed only across known contiguous scored points; no inference across gaps or at initial serve without evidence. winner: us/them. outcome: ace/kill/block/serve_error/reception_error/attack_error/ball_handling/net_fault/line_fault/rotation_fault/other_error/unknown. actor: winner for earned outcomes, losing side for errors, unknown otherwise. Confidence: high/medium/low/unknown (score high/medium only). visibility: full/partial/score_only. Do not classify score_only endings. Low-confidence classifications are hypotheses, not confirmed counts. Use Python csv.DictWriter with the exact header from scripts/analyze_recordings.py; never manually concatenate CSV. No names or shirt numbers, tags, or free-text notes in the public rally log. Detailed personal evidence stays local.

## observations.json

A JSON array (empty [] permitted). Each item has exactly id (unique), category, finding, confidence (high/medium/low), evidence (nonempty array of {"set":3,"rally":12} references to actual logged absolute rallies), recommendation. Only team-level anonymized observations. Separate observation from recommendation; no causal claims without evidence. The report agent can look up timestamps, score states and visibility from match analytics. Do not use team-level outcome counts to claim individual performance.

## Local validation

From repo root:
    python3 scripts/analyze_recordings.py --check recordings/work/2017479/export
This writes nothing, prints the validated per-match JSON. The local agent may redirect it to private work/stats.json. Set official scores from normalized.json, verify video identity and overlay independently. Update hashes with Python hashlib.sha256(path.read_bytes()).hexdigest() after final edits, never guess. Revalidate after setting approval true and before committing. Do not manually edit generated data/analytics/video files.

## Metrics

Official result is always sourced from Nevobo. Logged and missing rallies are separate from official total. Side-out = wins / known opposing serves; break-point = wins / known own serves. Known serving includes inferred service order; separately report observed coverage. Late = pre-score either team >=20 (10 fifth); close late additionally absolute margin <=2. Next side-out after losing serve requires contiguous rallies and known serving side. Runs and lead changes are observed within contiguous segments only, never across missing points. Duration sample excludes partial/score-only or uncertain timings. Outcome counts are descriptive classifications, not confirmed true totals; confidence distributions accompany them. No attack efficiency, reception grade, individual rankings, rotation analytics or automated video/overlay point-event fusion in v1. Overlay identity and final set scores are checked; conflicts are explicitly flagged and official Nevobo remains authoritative. Never assume a recording log is independently verified footage.

JSON output is deterministic and includes hashes. A failed dataset is excluded from summaries and listed in coverage.json; official sync remains independent. No retrospective edits to archived weekly reports.
