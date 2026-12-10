---
name: volleyball-match-analysis
description: Analyse volleyball match video from local file(s) or YouTube; produce a private evidence-backed coaching report and validated team-level recording analytics export.
---

# Volleyball match analysis — v1 pilot

Act as a constructive volleyball coach. Separate observations, hypotheses and recommendations. Never invent a score, player, action, rotation or technical cause. Use actual timestamps and scores for findings. Read the repository's docs/recording-data-contract.md first; it is authoritative for the export.

## 0. Match identity and privacy

Work from repository root. Read team-profile.md (or local private profile if supplied), data/normalized.json and the matching data/overlay/game-*.json. Confirm the exact Nevobo match ID, local date, team orientation and official set scores; never join solely by opponent. Use the actual roster for that match; a libero shirt number may represent different people. Check official and overlay identity and discrepancies. Official result is Nevobo, not a tally of partial footage.

The repository is public. Work in recordings/work/<nevobo-id>/, use recordings/video/ for source files, keep images, detailed player data, original filenames, video URLs and the coach report local. Only a human-approved anonymized export may enter recordings/matches/<season>/<nevobo-id>/. Do not commit or push without explicit user review.

## 1. Acquire and survey

Use existing local video parts if supplied. For a requested YouTube download, use bash "$SKILL_DIR/scripts/fetch_video.sh" "<URL>" ./recordings/video hd1080 (SKILL_DIR is this skill directory); if tool missing/download fails, ask user to download manually, do not bypass restrictions. Wait for a stable file size before analysing.

Use ffprobe for each part's duration, resolution and video ID. Generate overview sheets with python3 -I "$SKILL_DIR/scripts/frames.py" VIDEO --every 30 --cols 4 --rows 4 --width 480 --out <work>/overview/<video-id>. Survey all parts, identify set boundaries, missing footage, score overlay changes, camera sides and crop boxes. Confirm HS11 orientation each set; do not assume overlay left/right. Save layout.md privately. Sample about five rallies per camera configuration; determine whether scores, serving team, contact outcome and player identity are separately visible.

### Camera configurations and team-relative orientation

Explicitly distinguish a fixed camera from a **team-following camera**. In the latter configuration, the operator moves to the other end when HS11 changes ends, so HS11 remains the near team and the opponent the far team (as in the Croonenburg recording of 4 December 2026). Confirm this visually from the kit, court and players at each relocation, including a possible deciding-set change of ends; never assume it applies to other recordings. Recheck after interruptions, zooms or significant pans.

For each stable camera segment, record in private layout.md: video_id, time range, set(s), camera configuration, near/far team, confirmed scoreboard left/right mapping, crop boxes, and visibility limits. Track physical court orientation and scoreboard orientation independently: the scoreboard may swap sides even when HS11 remains nearest to the camera. Recalibrate geometry and crops after relocation rather than reuse pixel coordinates blindly.

Use team-relative court zones when describing actions: orient each team's court as viewed by that team facing the net (zones 4/3/2 front left/centre/right; 5/6/1 back left/centre/right). For a view from behind HS11 facing the net, the near team's left/right generally matches image left/right; the far team's left/right is reversed. Verify perspective and landmarks before assigning zones, especially with oblique views. Do not equate image coordinates with court zones or assume rotation/player identity from camera placement. If geometry, contact or identity is unclear, record uncertainty. A team-following view can improve observation of HS11's first contact, defensive positioning and attack approach, but does not establish that individual actions are visible.

Use this mapping consistently when comparing sets and selecting targeted rally windows. Preserve the existing v1 public export schema; the additional calibration and evidence notes stay in the local workspace.

## 2. Establish score timeline

If a complete scoreboard event history exists, verify match, orientation, resets, corrections, sequence and final scores. Align the events to actual video parts using visible score states. In v1, the export represents only points covered by video, not the entire external event stream. Never insert an unrecorded rally merely to fill a gap. If events are absent (e.g. Croonenburg 4 December 2026), read the video scoreboard instead.

Use python3 -I "$SKILL_DIR/scripts/score_changes.py" VIDEO --start T --end T --crop <our digits> --crop <their digits> --board-crop <board> --out <work>/score/<video-id>/set<N> for each stable layout. Inspect sheets to read real score transitions. A scored point increments one side by one; distinguish correction, replay, sponsor card and gap. Official score totals determine expected points, including deuce (target 25 or 15, with two-point margin). If no usable board, use whistles.py as hints and inspect visual evidence; uncertain points remain private until resolved.

For every scored point that can be reconciled, record absolute rally index (sum of post-rally score), before/after score, video_id, video-relative times (blank when unavailable), winner, serving and serving source. Infer serving only from the previous contiguous scored point; never across a gap or at initial serve. Preserve unrecorded intervals, do not invent outcomes. Partial first/last rally may be logged if score transition is known, but must be marked partial or score_only; no fabricated durations.

## 3. Observe actions adaptively

Use frames.py for rally windows, typically 2 fps overview and 4–6 fps zoom on uncertain visible endings. Reassess visibility after camera changes. Where contacts are unreadable, log score-only observations with outcome=unknown and avoid spending time on useless zoom passes. For higher quality footage, inspect point-ending actions and optionally retain detailed contacts/rotations privately. The public v1 CSV contains team-level data only. Do not infer shirt numbers or player roles from ambiguous imagery. Do not force MVP. Unknown action is not a fault.

Use Python csv.DictWriter with the exact FIELDS from scripts/analyze_recordings.py. Write private rows incrementally, resume by (set, absolute rally), merge parallel subagent output deterministically and validate ordering and duplicates. Keep local evidence references for audit.

## 4. Validate and report

Write recordings/work/<id>/export/{manifest.json,rallies.csv,observations.json} exactly per docs/recording-data-contract.md. Manifest records actual available_at with timezone, final official scores, video IDs/durations and SHA-256 of exact file bytes; status finalized, approved_for_publication false until human approval. Observations must reference real logged rally IDs, contain anonymized team-level findings, confidence and recommendations. Empty observations are acceptable.

Run from repository root:
    python3 scripts/analyze_recordings.py --check recordings/work/<id>/export > recordings/work/<id>/stats.json

Fix validation errors before delivering; explain remaining overlay warnings, recording gaps, inferred serving and outcome-confidence limitations. Use validated JSON rather than the legacy match_stats.py (which assumes complete sets and is not compatible with v1). The old references/rally-log.md describes legacy data only; the new contract supersedes it. The coaching framework and report template remain qualitative guides, not mandatory metric requirements. No efficiency metric without an attempt denominator. No causal inference from score patterns alone.

Write private work/<id>/report.md: official result, observed coverage, match flow, strengths, evidence-based technical problems, opponent scouting, training priorities and timestamped clips. Cite video_id, time, set and score. Make a player assessment or MVP only if evidence is sufficient, otherwise explicitly abstain. Describe incomplete recordings, low confidence and hypotheses. Give the user a concise summary, paths and validation results.

## 5. Optional publication after explicit approval

Review the three export files for personal data and actual video evidence. Human must approve public team-level export; then set approved_for_publication true, revalidate, copy to recordings/matches/<season>/<id>/, and commit all three files together. No video, images, local roster details, private report, generated JSON or PDF in the commit. The Analyze recordings workflow builds deterministic aggregates; weekly briefing reads the published data. Do not overwrite any historical weekly report.
