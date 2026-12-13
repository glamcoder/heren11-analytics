# Analytical depth standard

The 10 December 2026 Croonenburg rematch briefing is the benchmark for analytical richness, not a word-count target. A report that merely lists KPIs and hides source observations in expandable details fails the standard. Main body must interpret evidence through comparisons and explain what changes on court. Scale the depth to available evidence, never fabricate to satisfy a section.

## Post-match minimum when evidence supports it
- Result and competitive context, points won/lost, decomposition of deficit by set, comparison with previous team baseline where eligible.
- All sets: interactive or static score-flow charts, gaps explicit; per-set side-out, break-point and immediate recovery comparison with numerator/denominator, runs and lead/deficit, late-point context. Explain why sets differed and what remains unknown.
- Decisive sequences: concrete before/after scores, absolute rally references; phase breakdown as counts and visual bars. Contrast a successful sample with an unsuccessful one; separate phase from cause. For Croonenburg: S1 16–16→16–21 (serve 1/reception 2/first attack 2); S4 0–9 (transition 6/first attack 1/reception 1/unknown 1); S3 early receiving transition 3/3 vs S4 0/6. Do not present targeted samples as overall efficiency. The exact classifications may have uncertainty.
- Explain the findings in visible narrative. Include what went well, what went poorly, plausible competing explanations, opponent implications and targeted follow-up review.
- Tactical plan by phase (serve, reception, attack, block-defense, transition, reset), courtside decision triggers, measurable goals with previous values where justified and practical training scenarios. Not every category has evidence; distinguish coaching suggestions.
- Evidence: technical review scope, known/observed serving, outcome/phase confidence, match date, actual availability and source hashes. Selected useful clip ranges in main text; full source detail may be expandable. Player statistics: `docs/match-review-contract.md` § Player statistics.
- Restricted evidence: follow the technical-observation eligibility distinction in `docs/briefing-agent-contract.md` § v1.2 analytical eligibility — mandatory. No diagnostic subset rate comparison or invented order. Explain source conflicts and coverage; use supported lessons and propose targeted next observations.

## Pre-game minimum
Include the preceding-match diagnosis at comparable depth when prior recording exists, comparative league and venue metrics, opponent challenge score and rationale, action-specific tactical plan, response triggers, baseline→target dashboard and competition-point scenarios. For the Croonenburg rematch the baseline was SO 46/94=48.9%, BP 27/74=36.5%, immediate recovery 21/44=47.7%, longest conceded run 9. Proposed targets 55%, 40%, 60%, ≤3 respectively. These are illustrative goals, not calibrated forecasts or universal thresholds. Include a compact set comparison and phase chart where available. The weekly report contains the complete pre-game brief, not merely a link.

## Quality gates
Read the full validated source, recompute derived figures, ensure claims agree with deterministic counts, distinguish evidence cutoff from generation date, verify public privacy scope and HTML/Markdown analytical parity. Do not silently overwrite historical weekly reports. Explicitly dated supplements may use newly available evidence. Authoring skills version the standards; editorial revisions of match reviews may be explicitly requested independently of source changes.

## Evidence language
- Separate observed facts, derived figures, hypotheses and recommendations. Write "phase" when that is what the data shows, never "cause".
- Cite evidence as video id, set and absolute rally, using "scoreboard-update time" labels (see `docs/briefing-agent-contract.md`, v1.1 additions).

## Web-only delivery
The website is the authoritative report and distribution medium. Do not constrain layout to printed pages, generate PDFs, or require PDF rendering. Verify responsive browser presentation and interactive functionality where possible, and disclose QA limitations as required by `docs/report-style-guide.md` § Web-only delivery.

## Analytical patterns that proved decisive (added 10 December 2026)
- **Side-out duel.** Opponent side-out = HS11 break-point attempts minus wins, over attempts. Show HS11 and opponent side-out per set side by side; it explains set outcomes better than either team's rates alone (Croonenburg: HS11 48.9% vs Croonenburg 63.5%; HS11 out-sided them only in the set it won).
- **Runs and service turns.** List every run of four or more with before → after scores and how many rallies the run-winner served. Count opponent service turns by points scored before HS11 sided out. "Seven runs of 4+ against one" is a coaching fact; "HS11 lost the momentum" is not.
- **Set starts and score phases.** Report points in the first ten rallies of each set, and side-out/break-point in score phases 0–7, 8–15 and 16+.
- **Restricted burst decomposition.** For restricted matches, split the official margin into bursts bounded by validated checkpoints and "everything else". Totals are order-independent, so they are allowed even where rally order is not. The bursts are chosen after seeing the score flow, so the split is descriptive and post hoc: say so, do not present it as a mechanism or cause, and do not treat the residual as an independent baseline. Example (HS11 first): 4–37 inside four retrospectively selected bursts against Zaanstad, 73–63 elsewhere, totalling the official 77–100.
- **Points system.** Each set won is one competition point, including a deciding fifth set; a team that wins the match without a fifth set gets one extra point (4–0 = 5/0, 3–1 = 4/1, 3–2 = 3/2). Scenario tables must use this system and show both teams' totals.
- Compute all of these with `scripts/score_flow_insights.py`. It never bridges gaps and emits rates only for eligible matches. Presentation rules are in `docs/report-style-guide.md`.

## Explicitly requested revised editions
A revision may replace an archived weekly report or match review only when the user explicitly asks. The new edition must:
- state that it is a revised edition, on the page and in metadata (`edition: "revised"`);
- state the revised knowledge deadline separately from the unchanged league cutoff and actual generation time: weekly metadata uses `knowledge_cutoff` (`--knowledge-cutoff`), match-review metadata uses `evidence_cutoff` (`--evidence-cutoff`). Both have the same knowledge-deadline semantics; preserve archive-specific field names and existing metadata (no migration or duplicate alias required);
- name the previous edition's Git revision (`previous_revision` or `previous_report_revision`) and give an `editorial_reason`;
- leave the league data and challenge scores unchanged unless they actually changed.

The previous bytes remain in Git history.

## Archive finalizer
Authoring runs write `metadata.json` with `scripts/finalize_archive.py <archive folder>` instead of by hand; connector-only authors use the same finalizer in ordinary PR CI (docs/report-publication.md). It hashes the exact bytes of `report.html`, `report.md` and `metrics.json`, copies `source_revision` (and, for match reviews, `recording_sha256`) from `metrics.json`, enforces the same invariants as `scripts/build_site.py`, writes atomically and re-reads the result to verify. It is idempotent for unchanged content. It refuses changed content, and refuses a missing `metadata.json` for an archive tracked at HEAD, unless `--edition revised` is given with `--editorial-reason`, the cutoff and `--previous-revision`. That commit must contain the archive's `metadata.json`, which must match the prior edition on disk, and `metrics.json` must stay byte-identical to it (a weekly revised edition may instead add new top-level keys, such as `recording_analytics`, provided every existing top-level key stays JSON-equal; a match review may replace it only when its `recording_sha256` changed, and then the recording export and `data/analytics/video/matches/<id>.json` at `source_revision` must match it); an existing `original_revision` is never replaced. It creates only original and revised editions; legacy `reconstructed` editions are verify-only. `--check` (or `--check --all`, which also fails archives missing `metadata.json`) verifies archives without writing. It adds no methodology; the rules above still apply.
