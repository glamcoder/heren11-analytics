---
name: pre-game-briefing
description: Produce a complete evidence-backed HS11 tactical match preview for each upcoming fixture.
---

# Pre-game briefing — v1.4

Follow AGENTS.md and docs/agent-collaboration.md for budget-aware execution and incremental delivery. Reuse the parent weekly task's branch/checkpoints rather than opening a separate PR for a subsection. Read only relevant approved match evidence and deterministic outputs; do not reannotate video. Save completed briefing sections and a compact continuation note with pinned inputs and cutoff. Commit/push only as part of a complete approved archive or other coherent public-safe increment, preserving existing scheduled publication routes.

Read docs/report-language-policy.md and docs/hs11-rotation-reference.md at the pinned revision. Use the team's rotation numbering and deliver equivalent English and Russian practical coaching advice.

Read docs/report-depth-standard.md, docs/briefing-agent-contract.md and relevant match review contract at the pinned revision. For weekly use inherit Monday–Sunday fixture window and knowledge cutoff; for a manual update use actual current knowledge time and label it a supplement. Verify schedule, venue, league snapshot freshness, opponent challenge and model limits.

1. Compare both teams by PPM, win/set/rally share, last five, venue-specific record, games in hand and relevant head-to-head evidence. Explain why the match is winnable or difficult; challenge is not a probability.
2. Keep official league comparisons on Nevobo. Where an approved recording exposes observed_set_scores, use its actual chronological set endpoints for tactical analysis and label differences from the official sequence. Review every eligible prior head-to-head recording and relevant opponent observations. Show previous score and per-set progression with gaps, side-out/break-point/immediate recovery comparison, decisive scoring runs, phase breakdowns for reviewed subsets, successful contrasting sequences, and exact counts and confidence. Avoid unsupported technical claims; distinguish all receiving rallies from first-ball side-out. If no head-to-head recording, use league evidence and clearly labelled opening scouting questions.
3. Translate evidence into a concrete serve, receive, attack, block-defense, transition and mindset plan. Specify opening rotations, response after two/three conceded points, late-set and lead-protection decisions, and alternatives if the initial tactic fails.
4. Give measurable baseline-to-target objectives (not predictions), championship points scenarios and concise courtside priorities. Include exact rally/video references where available. Use reliably attributed HS11 shirt-number performance where supported by the approved #9 publication contract and standing owner consent (ADR 0002). Opponent public scouting remains non-identifying; v1 archives remain team-only.
5. Produce substantive standalone-quality section in weekly HTML/Markdown, not a short link or generic summary. Use responsive comparative bars/tables, charts and visual emphasis. Follow report-depth-standard.md; match review links supplement, not replace, the briefing. For manual supplements keep the original historical report unchanged and date new evidence explicitly.


Web-only: publish the briefing within the weekly HTML report. Do not generate PDFs or install PDF renderers.

## v1.2 additions
- **Briefing structure:**
  1. fixture facts with the Nevobo match id;
  2. a two-column team comparison table (points per match, set and rally share, last five, venue record, heavy set losses, matches played);
  3. "why winnable / why difficult" cards;
  4. the previous-meeting diagnosis with the side-out duel and decisive-run phase stacks;
  5. a tactical plan by phase (serve, reception, attack, block-defence, transition, mindset);
  6. a decision-trigger table (situation → trigger → response, including "tactic not working");
  7. a baseline → target bullet dashboard;
  8. a championship-point scenario table using the league points system in docs/report-depth-standard.md § Analytical patterns that proved decisive (added 10 December 2026) (Points system: 4–0 = 5/0, 3–1 = 4/1, 3–2 = 3/2) with both teams' totals;
  9. a five-line courtside card.
- Label observed opponent tendencies (for example one-server runs, blocked first attacks, transition strength) separately from hypotheses to test (rotation weaknesses, server targets).
- Use the Next match anchor, starting with verified fixture facts, the challenge heuristic and the three courtside priorities surfaced in the weekly overview. Keep the full tactical plan, response triggers, targets and scenario conditions together. Use the same metric definitions when comparing new measurements, with their actual sample sizes.
- Follow the shared charts, compact primary columns and desktop/mobile QA in docs/report-style-guide.md and use the primitives in docs/report-kit.md.

## Scorecard fallback for incomplete video sets (#78)
Use the existing score_flow_insights output (authoring bundle match_insights.<id>.insights.sets[].scorecard) whenever a set has incomplete verified video score coverage and a full linked, hash-verified scorecard event history. This is a separate observational display timeline, not a reconstruction of actual rallies. Prefer complete verified video; otherwise show the whole scorecard event trace as the primary scoring-movement view, retaining the video chart and its gaps separately. Include scorecard endpoint, accepted chronological reference and official Nevobo result separately; disclose mismatches and corrections in both languages. Never discard a usable board history merely because its endpoint differs from Nevobo. Label event indices as events, not rallies, and scorecard timestamps as board-relative, not clip times. Use displayed leads/deficits and correction-resolved recorded scoring runs only as scorecard observations, not verified rally counts or technical causes; unresolved corrections suppress run claims. Never splice a scorecard trace into the video ledger, infer servers/rotations or individual actions from it, or change team/season-rate eligibility. If unavailable, retain the partial video view and official reference. In the shared report kit attach the exact derived `scorecard` object to a copy of the corresponding set object before calling `add_flow_overview` and `add_flow_chart`: the overview uses the full event trace with a distinct source label and the detailed chart includes the event table and original video gaps. Connector-only authors render equivalent source-labelled charts and bilingual tables from the precomputed bundle, including corrections and exact denominators; do not hand-reconstruct points. Weekly/pre-game analysis must use these observations where relevant, including the won sets, not just incomplete video samples. Raw scorecard input hashes are bound into bundle inputs; verify the bundle at pinned main and respect cutoffs. No historical archive is silently rewritten.
