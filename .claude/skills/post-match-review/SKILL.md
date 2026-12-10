---
name: post-match-review
description: Author a standalone recording-backed HS11 match review with tactical analysis, evidence and forward coaching priorities.
---

# Post-match review — v1.1

Read docs/match-review-contract.md, docs/briefing-agent-contract.md and docs/recording-data-contract.md at the same verified repository revision. For manual backfill use current knowledge; for scheduled runs obey weekly cutoff. Inspect current.json, the complete match JSON and source manifest, official result and relevant league context. Check existing archive and source hashes before authoring. Use the existing weekly visual benchmark and the detailed Croonenburg analytical benchmark in docs/report-depth-standard.md. Do not treat the first-generation historical match pages as a depth benchmark.

## Analysis workflow
1. Verify match identity, result, score coverage, eligibility and warnings. Separate recorded observations from inferences. Use the official result even when overlay conflicts; analyse only reconciled sets. Never quote restricted subset rates or unverified bounds. Use exact counts, denominators, and confidence.
2. Reconstruct per-set score flow from validated rows; split charts at gaps, mark official endpoint separately when necessary. Include relevant lead/deficit, scoring runs, late points and recovery metrics when eligible. Do not equate score pattern with technique.
3. Author specific strengths, failures, alternative explanations, decisive sequences, what to repeat/change, and forward coaching plan with observable success criteria. Use phase classifications only within their actual reviewed sample. Reference video_id and absolute set/rally, with scoreboard times labelled as such. Include at least one concrete evidence reference per major claim. Explicitly abstain where evidence cannot establish technical causes. Do not create individual numbers or ratings from team data; follow public player policy in contract.
4. Author complete self-contained HTML and equivalent Markdown, plus exact match analytics JSON with source_revision and recording_sha256. Use responsive CSS, mobile navigation, accessible charts, visible keyboard focus, native details/summary for evidence, optional touch/keyboard interactive charts with static fallback, print styles. No external fetches. At 320–430 CSS pixels, use stacked cards and horizontally scrollable tables, not fixed print widths. Include link back to archive and relevant other reviews only if verified available. Use a clear provenance section and scope warning.
5. Archive atomically following docs/match-review-contract.md. Metadata includes skill path and pinned revision, actual generation time, hashes and team_only publication scope. Verify exact UTF-8 bytes and source identity, run website checks where available and inspect deployed URLs. Report any deployment or visual verification limitations. Do not create PDF by default for individual reviews; weekly PDF remains separate.

## Output
Return the published URL, result, key lessons, scope limitations and status. Reuse an existing review for unchanged source hashes. New reports may use knowledge available today, but identify the match date and review date separately. Do not pretend to have watched original footage.


## Mandatory analytical depth gate
Read docs/report-depth-standard.md. Place the substantive analysis in the main reading flow, not only in expandable source observations. Include comparative per-set KPI charts, decisive-run phase breakdowns, positive/negative contrasts, exact evidence counts, tactical playbook, decision triggers and baseline-to-target measurements whenever supported. Derive and verify these from the full validated timeline. Evidence limitations constrain claims, not the effort spent explaining them. For explicit editorial upgrades, retain old edition in Git history, update metadata with previous revision and editorial reason; same recording hashes do not prohibit an explicitly requested quality revision.
