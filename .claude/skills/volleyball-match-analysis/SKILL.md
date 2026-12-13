---
name: volleyball-match-analysis
description: Extract validated volleyball recording data and publish structured evidence and deterministic statistics, without report authoring.
---

# Volleyball match analysis — v3.0

The owner launches this skill once. Complete the data release yourself under ADR 0003 and ADR 0004. This is a replaceable evidence processor, not the editorial analyst. Do not write intelligence, coaching advice, report HTML/Markdown or site files. No human JSON approval, second agent, separate recording publication, local dispatcher or new infrastructure. Use the existing branch and private checkpoints when resuming. Aim for useful coaching insights, not exhaustive annotation or a measured 90% accuracy guarantee.

## 1. Identify and prepare

Work from repository root; read AGENTS.md, ADR 0003, public-data-policy.md, recording-data-contract.md and player-analytics-standard.md. Claim a match issue, use one scoped branch and open a draft PR at the first public-safe increment. Keep source video and working notes in ignored recordings/video/ and recordings/work/<id>/. Never publish private images, names, name mappings, opponent identities or private logs. HS11 shirt-number performance is already authorized.

### Local video filenames and discovery

Name new recordings `YYYYMMDD-Home Team Name-vs-Guest Team Name.mp4`, using the actual game date in Europe/Amsterdam and the official Nevobo home/guest team names (including squad number). For split recordings, suffix **every** part with `-part-1`, `-part-2`, etc. before `.mp4`; numbers are chronological, contiguous from 1, with no leading zero. Preserve spaces and punctuation; reserve `-vs-` and `-part-` as delimiters. Example: `20261211-Croonenburg HS 2-vs-Spaarnestad HS 11-part-1.mp4`. Do not use upload date or camera-side order.

From the repo root, run `python3 scripts/discover_videos.py "recordings/video/20261211-Croonenburg HS 2-vs-Spaarnestad HS 11-part-1.mp4"` to find sibling parts, or `python3 scripts/discover_videos.py --match-id 2017564` to discover a match recursively in the ignored local archive. Optional `--directory` chooses another local archive and `--normalized` chooses the pinned normalized snapshot. The tool matches date, home and away names against official results/fixtures (only case, Unicode composition and whitespace normalized); it deduplicates matching IDs, rejects ambiguous identities and mixed/duplicate/missing parts, and sorts numerically. A named part does not prove that the final part exists; check recording coverage visually. A fixture candidate does not prove a played result. Verify the match and footage independently before analytics/publication; refresh official data if necessary.

The tool is read-only and its path output is private. Do not commit filenames or local mappings. For new evidence use suggested IDs part1, part2, etc.; preserve already established video IDs and timestamps for existing evidence. Legacy filenames and non-MP4 sources remain supported by explicitly supplied files in confirmed order and independent match identity verification; do not silently fall back on ambiguous canonical names. Do not rename existing files or move them automatically. For a requested YouTube acquisition, retain the downloaded original and apply the convention to a verified local copy only if appropriate (never relabel a non-MP4 container as MP4).


Use ffprobe and existing frames.py / score_changes.py / whistles.py in this skill's scripts directory. Sample small cropped sheets, not repeated full-resolution sheets. Verify match identity, competitive start/end, score orientation and camera relocation from footage; exclude warmup, replay and dead-ball play. A relocation within a set is not a new set. Use official Nevobo for championship facts. Use scoreboard events as a starting timeline where present, verify representative transitions and disputes visually; API and overlay are one source. Preserve actual chronological set order and discrepancies; use observed_chronology and reconciliation decisions from docs/reconciliation.md where needed. Omit ambiguous points, never fabricate a rally or infer serving across a gap.

## 2. Survey and calculate

One whole-match survey, then targeted refinement only where useful. Prioritize score flow, serving, reception and attack; then rotations, setting, blocking and defence when visible. Collect actual participants and clear contacts; do not require an exhaustive contact census, full lineups or a mandatory second pass. Sample all sets and ordinary as well as decisive rallies. A representative usable sample is sufficient; label coverage and uncertainty, never rank tiny samples or treat unknown as zero.

Use one annotator, at most two concurrently, least expensive suitable vision model. Batch 5–10 rallies or smaller; save evidence and a short checkpoint after each batch/set, before quota exhaustion and context reset. Fresh session from checkpoint, never replay a huge transcript. Check quota when available; stop redundant refinement. Use local extraction/calculation tools, not model tokens for mechanical work. Push each accepted public-safe increment; never push private candidates to a public draft.

Use the existing three-file team export in recordings/work/<id>/export (manifest status finalized, approved_for_publication false). Record actual availability, source hashes and official scores. Write player-actions.json and anchors.json using docs/player-action-pilot.md and docs/rotation-pilot.md. Omitted player rally records are unreviewed automatically; no placeholders required. Skill coverage is complete only if the relevant opportunities were actually inspected. Unknown actors/outcomes remain unknown. Use a defensible rotation anchor when available; conflicting sets have no rotation rates.

After each set run:
```sh
python3 scripts/analyze_recordings.py --check "$export" > "$work/stats.json"
python3 scripts/player_analytics.py --candidate --bind --actions "$work/pilot/player-actions.json" --rallies "$export/rallies.csv" --manifest "$export/manifest.json" --match "$work/stats.json"
python3 scripts/rotation_pilot.py --bind --rallies "$export/rallies.csv" --anchors "$work/pilot/anchors.json" --match-json "$work/stats.json" --out "$work/pilot/rotation-statistics.json"
```
Save player stdout privately. The check can exit 3 with a full validated held snapshot (e.g. overlay conflict or stale overlay decision); in that case restrict team/rotation rates, use only supported individual contacts and resolve or restrict the score discrepancy before public release. Error-only diagnostics and hard identity/source failures are not usable calculation inputs. Binding computes hashes; if the CSV changes, check actual rally mappings before clearing old annotation source_sha256 and binding again. Prefer a stable score ledger across the survey. Do not wait for publication to calculate. Technical observations must reflect actual reviewed footage, not inferred from scoreboard.

## 3. Publish data, then stop

Perform one quick evidence/privacy check. Set approved_for_publication true for accepted structured evidence. Install only manifest.json, rallies.csv and observations.json under recordings/matches/<season>/<id>/; observations are factual, evidence-linked records, not tactical interpretation or recommendations. Sanitize player-actions.json and anchors.json into recordings/player-evidence/<season>/<id>/. Never publish opponent identifiers, private notes or footage.

Run `python3 scripts/analyze_recordings.py --bind-player-evidence <id>` to validate the match, bind compatible sidecars and generate team and individual/rotation data. The ordinary `python3 scripts/analyze_recordings.py` regenerates from already-bound accepted evidence. Confirm this match is verified and inspect `data/analytics/video/matches/<id>.json` and `data/analytics/video/player-analysis/<id>.json`. A genuinely unavailable individual product is an explicit limitation, not a reason to block valid team evidence. An empty anchors sets object is sufficient when rotations are unknown. Do not invent actions or anchors. Existing private checkpoints remain resumable.

Stage only the accepted recording/player evidence and generated data, inspect privacy scope, commit/push the same scoped PR, verify exact-head CI, mark ready and merge under the existing routine authorization. Verify recording regeneration where available. Do not invoke post-match-review, finalize_archive, build_site or Pages publication; CI may build the unchanged site as a regression check. No report is a prerequisite. Do not write under reports/, match-reviews/ or site/.

Return the merged data revision, exact data paths, coverage, unknowns, reconciliation restrictions and actual CI status. This is the complete processor deliverable. ChatGPT's independent weekly/post-match authoring skills consume these data products; no dependency on Claude/Codex or any specific vision model. No further handoff action by the owner is required for the existing scheduled weekly run.
