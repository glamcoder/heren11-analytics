---
name: post-match-review
description: Author a standalone recording-backed HS11 match review with tactical analysis, evidence and forward coaching priorities.
---

# Post-match review — v1.8

Follow AGENTS.md and docs/agent-collaboration.md for budget-aware execution and incremental delivery. Reuse the parent match-analysis branch/PR if applicable; otherwise claim scoped work and start a clean branch with a draft PR at the first safe substantive increment. Consume approved deterministic evidence rather than reannotating video. Save compact private checkpoints as sections are completed; restart from those files and pinned inputs rather than replaying a long transcript. Push only complete approved public increments; keep each four-file archive atomic and preserve scheduled/remote publication contracts.

Read docs/report-language-policy.md and docs/hs11-rotation-reference.md at the pinned revision. Apply plain-language bilingual reporting and team rotation conventions; no unsupported rotation/player attribution.

Read docs/match-review-contract.md, docs/briefing-agent-contract.md and docs/recording-data-contract.md at the same verified repository revision. For manual backfill use current knowledge; for scheduled runs obey weekly cutoff. Inspect current.json, the complete match JSON and source manifest, official result and relevant league context. Check existing archive and source hashes before authoring. Use the existing weekly visual benchmark and the detailed Croonenburg analytical benchmark in docs/report-depth-standard.md. Do not treat the first-generation historical match pages as a depth benchmark.

## Analysis workflow
1. Verify match identity, result, score coverage, eligibility and warnings. Separate recorded observations from inferences. Use the official result even when overlay conflicts; analyse only reconciled sets. Never quote restricted subset rates or unverified bounds. Follow docs/briefing-agent-contract.md for the technical_observations distinction in restricted evidence. Use exact counts, denominators, and confidence.
2. Reconstruct per-set score flow from validated rows; when observed_set_scores exists, show both official and reviewed chronological scores in EN/RU, use observed_score for analytical endpoints and all technical/player/rotation denominators, and retain Nevobo for official results. Never align chronological sets by reordering footage to match the official entry; split charts at gaps, mark official endpoint separately when necessary. Include relevant lead/deficit, scoring runs, late points and recovery metrics when eligible. Do not equate score pattern with technique.
3. Author specific strengths, failures, alternative explanations, decisive sequences, what to repeat/change, and forward coaching plan with observable success criteria. Use phase classifications only within their actual reviewed sample and only where `technical_observations` is true. Reference video_id and absolute set/rally, with scoreboard times labelled as such. Include at least one concrete evidence reference per major claim. Explicitly abstain where evidence cannot establish technical causes. Require individual deliverable under docs/player-analytics-standard.md; use the approved match-review player_analysis results for bilingual shirt-number sections. Report missing evidence explicitly.
4. Author self-contained HTML, equivalent Markdown and exact match analytics JSON with source_revision and recording_sha256. Apply the match review layout in docs/report-style-guide.md using docs/report-kit.md. Provide Overview, Players, Coaching and Analysis anchors, a phone-width overview plus detailed score-flow charts, and shirt-number navigation for approved assessments. Include grouped rotation comparisons and their coverage. Link to the archive and verified related reviews. Use the exact evidence and skill denominators, distinguish targeted phase reviews from individual rally surveys, and check team interpretations against approved findings on the same sequences.
5. Archive atomically following docs/match-review-contract.md. Metadata includes skill path and pinned revision, actual generation time, hashes and the publication scope defined by the match-review contract. Verify exact UTF-8 bytes and source identity, run website checks where available and inspect deployed URLs. Report any deployment or visual verification limitations. Do not create PDFs or install PDF renderers. The website is the sole distribution medium.

Routine local match release follows ADR 0003: use the parent match branch, analyst-accepted evidence and green CI; no manual approval or separate reviewer. Missing eligible rates or rotation sets must be shown as unavailable, not a report blocker.

## Output
Return the published URL, result, key lessons, scope limitations and status. Reuse an existing review for unchanged source hashes. New reports may use knowledge available today, but identify the match date and review date separately. Do not pretend to have watched original footage.


## Mandatory analytical depth gate
Read docs/report-depth-standard.md. Place the substantive analysis in the main reading flow, not only in expandable source observations. Include comparative per-set KPI charts, decisive-run phase breakdowns, positive/negative contrasts, exact evidence counts, tactical playbook, decision triggers and baseline-to-target measurements whenever supported. Derive and verify these from the full validated timeline. Evidence limitations constrain claims, not the effort spent explaining them. For explicit editorial upgrades, retain old edition in Git history, update metadata with previous revision and editorial reason; same recording hashes do not prohibit an explicitly requested quality revision.


## v1.3 additions: derivation, presentation, revisions
- **Derive before writing.** Run `python3 scripts/score_flow_insights.py --cutoff <knowledge cutoff> data/analytics/video/matches/<id>.json` at the pinned revision; `--cutoff` enforces availability, reconciliation and quarantine at that cutoff. Never derive runs, service turns or side-out figures by hand; if you cannot run it, request an agent with repository access to run it. It gives:
  - runs with before → after scores and the run-winner's serving count;
  - first-ten-rally scores and segments around gaps;
  - for eligible matches only: score-phase side-out and break-point, opponent service turns and implied opponent side-out.

  Assert the figures you quote against its output.
- **Lead with the side-out duel** (HS11 vs opponent side-out per set; rate-eligible matches only, see Restricted matches below), runs of 4+ and set starts, then the reviewed phase sequences (only where `technical_observations` is true; see docs/briefing-agent-contract.md). A review that only restates the exported observations fails the depth standard.
- **Restricted matches.** Use burst decomposition from validated checkpoints (docs/report-depth-standard.md § Analytical patterns that proved decisive (added 10 December 2026), Restricted burst decomposition). Never use restricted team score rates or team `observed_subset_rates`. Eligible individual observed-contact rates remain usable from finalized player_analysis with actual denominators and coverage; do not generalize them to full-match or season performance. For any match (restricted or not) where `technical_observations` is false, never use phase or outcome counts.
- **Presentation.** Follow docs/report-style-guide.md (page architecture including the `hs11-layout` meta, charts, scroll regions on phones). For ordinary match content using established report-kit components, check one mobile and desktop view if available; full browser matrix applies to layout/component changes. Report unavailable visual QA without blocking routine release.
- **Orientation.** Title the review with the official orientation: home team first, scores as on the Nevobo result.
- **Revised editions.** Add `edition`, `evidence_cutoff`, `previous_report_revision` and `editorial_reason` to metadata. Show a visible "Revised edition" callout naming the evidence cutoff.

## Deterministic tools (v1.5)
Use these instead of hand calculation (ADR 0001 decision 3). If your environment cannot run repository scripts (for example a read-only connector), say so and ask an agent with repository access to run them at the pinned revision. Never hand-compute hashes or reaggregated rates.
- **Recording rates at a cutoff:** `python3 scripts/recording_aggregate.py --season <season> --match-date-before <report week cutoff date, YYYY-MM-DD> --cutoff <knowledge cutoff> --revision <pinned revision>` gives eligible numerators and denominators, contributing and excluded match IDs with reasons, and score-phase splits. It respects reconciliation state at that revision. Quote its output; see `docs/recording-data-contract.md`.
- **Score flow, runs, set starts, service turns:** `scripts/score_flow_insights.py`.
- **Archive finalization:** `python3 scripts/finalize_archive.py <archive folder> [edition fields]` writes `metadata.json` (source revision, cutoffs, edition fields, SHA-256 of the exact bytes), verifies read-back and refuses inconsistent overwrites. Run `--check <folder>` before announcing a URL.
- **Shared charts and page shell:** `scripts/report_kit/` (`docs/report-kit.md`). These are reusable components, not a template: composition stays yours.
