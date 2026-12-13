# Report style guide

Applies to new weekly intelligence, pre-game briefings and post-match reviews. Use the existing [report kit](report-kit.md) for shared presentation. Week 50 and the December 4 Croonenburg review are frozen benchmarks for density, analytical depth and visual identity. Use local copies when testing a redesign.

Follow the [report language policy](report-language-policy.md) for equivalent English and Russian content and accessible language switching.

## Page architecture

- Deliver self-contained HTML with inline CSS, SVG and optional JavaScript. Keep the viewport declaration and `<meta name="hs11-layout" content="responsive">`. This lets Pages add archive navigation without applying the legacy screen overrides.
- Lead with a compact archive link and language control, then a short navy hero. Show the result or league position and one actionable takeaway. Place a short edition or scope notice next to it. Keep the historical snapshot and relevant cutoff visible. Use labelled native details for revision history, provenance and extended methodological notes.
- Put the primary section links immediately after the opening. Use short labels and wrap them across lines so every destination is visible. Keep navigation in the reading flow. Provide a visible keyboard focus indicator, at least 44 CSS px for major controls, and enough clearance at anchor targets for the sticky language switch. Reflect the selected anchor if the page enhances navigation with JavaScript.
- Use subsection headings for supporting analyses. Show the finding, its evidence and its courtside implication together. Keep substantive interpretation in the main reading flow and use details for reference data and secondary columns.
- Stack narrative cards on phones. Keep KPI grids to two columns when values and labels remain readable.

### Weekly intelligence

Use five primary destinations in this order. Translate labels and keep stable anchors.

1. **Overview.** Show HS11's official position and the main weekly implication. Lead into the next fixture with verified time and venue, labelled challenge heuristic and three courtside priorities. Link directly to the full briefing section and last available match review.
2. **Next match.** Keep the complete pre-game brief, tactical triggers, baseline-to-target measurements, competition-point scenarios and courtside card. Show HS11's points and the gap in the primary scenario columns. Preserve other teams' conditions and both teams' scenario totals. State explicitly when no fixture is scheduled.
3. **League.** Show rank, movement, team, matches played, points and points per match in the compact standings. Keep Nevobo order and separate the normalized PPM rank. Make form, set and rally stats available in expanded detail. Show the relevant mid-table race with matches played and points gaps. Games in hand are fixtures with uncertain outcomes. Use chronological phone-friendly result cards with official set scores and review links where available.
4. **Team performance.** Use a zero-centred signed chart for official rally differential, with the Nevobo label and exact values. Summarize recording lessons once and link the deeper match analysis. Distinguish matches reviewed from matches rate-eligible, and show coverage, pooled numerator/denominator and exclusions with rationale. Use compact evidence cards per match with review links. Label values as of the weekly knowledge cutoff. Link later editions as later evidence. Include individual insights only from eligible reviewed match-specific evidence and link to the relevant player section.
5. **Opponents.** Show the all-opponent challenge chart and compact cards for the next opponent and direct rivals. Keep the remaining assessments in labelled details. Cover all nine with current and previous scores or change, model rationale, confidence and upcoming fixture where known. Label challenge as a heuristic. Keep season player comparisons at team level.

### Match review

Use four primary destinations in this order. Translate labels and keep stable anchors.

1. **Overview.** Include a result and set score strip, the eligible side-out duel difference, decisive sequences with evidence and three practical priorities. Use association language when the cause is uncertain.
2. **Players.** Link documented HS11 shirt numbers to compact, individually addressable cards. Use approved match-specific evidence for exact counts, eligible attempts, outcome distributions, strengths, practical feedback and timecoded observations. Explain uncertainty and any unavailable metrics. Include every documented participant, state whether the roster is complete and keep full comparison tables available. Avoid rankings based on small samples. Where individual data are unavailable, explain the evidence scope.
3. **Coaching.** Keep practical priorities, detailed action plan and triggers, comparable baseline-to-target objectives and training drills.
4. **Analysis.** Include a common-scale score-flow overview, detailed set charts, rate and phase comparisons, runs, full rotation evidence and source/provenance details. Use grouped side-out and break-point bars by rotation with exact fractions, supported per-set detail, coverage of anchors and a clear observed/inferred split. Show timestamps as minutes and seconds (hours when needed) while retaining the exact source seconds, video ID, set and absolute rally. Label action time separately from scoreboard-update time.

## Colour and type
- Use the navy/blue/cream system: page `#faf6ee`, ink `#17283d`, navy `#17304d`, accent blue `#2a64a8`.
- HS11 is always blue `#2a64a8`. The opponent is always amber `#c8692c`. This pair passes the CVD validator (ΔE 21.4). Text never uses series colours.
- Status colours (green `#187653`, red `#b43e48`) are reserved for good and bad, and for win and loss pills. Cards use them only as a top border.
- Rally phases are ordinal (serve → reception → first attack → transition). Show them in one light-to-dark blue ramp with direct count labels. "Not identified" is grey.
- Body text is 17 px on screen. Nothing smaller than 12 px, including inside SVGs on phones.

## Charts
- **Score flow:** plot the HS11-minus-opponent point differential against the absolute rally number.
  - Split the line at every gap and draw the gap as a hatched band labelled "not validated". Never bridge a gap.
  - Shade decisive runs and label them with their before → after scores. Stagger labels so they never overlap.
  - Mark technically reviewed rallies with dots under the axis.
  - If the recording ends in a gap, show the official final score as a hollow circle.
  - Add the progressive rally scrubber: a range input plus previous/next buttons and an `aria-live` readout. The static chart and caption must stand on their own without it.
- **Comparisons:** draw rates as HTML bar rows (label | bar | `won/attempts · rate`). Pair HS11 and opponent rows per set, with spacing between sets.
- **Phase breakdowns:** draw a stacked row per sequence with the count in each segment. A caption must separate phase from cause.
- **Targets:** draw bullet bars with the baseline as a grey bar and the target as a green tick. Label every target "illustrative, not a forecast".
- Always show numerators and denominators. Never show a rate without its attempts.
- Every chart has a title stating what it shows, a subtitle with the encoding, and a caption with scope or caveats.
- Every chart is accessible: it has an accessible name and an equivalent data description (SVG `<title>` and `<desc>`, or an adjacent caption or table) that conveys the same figures without sight.
- Show the full score-flow overview at phone width on first view. Use common rally-number and differential axes across the sets, including every validated point. Keep unvalidated gaps visible and disconnected. Use short labels and size text for the rendered width. Keep the wider labelled SVG, detailed scrubber and static rally data available from the overview. Where reviewed chronology differs, keep official Nevobo scores separately labelled and plot the reviewed chronological endpoint.
- Primary table columns must fit at 360–430 CSS px. Keep short numbers compact and move long notes and secondary data to cards or details. For genuinely wide tables use an explicitly labelled, focusable horizontal scroll region with a visible scrolling hint. Keep captions outside the region and use a sticky row identifier where it helps comparisons. Preserve all desktop data and semantic header scopes.

## Web-only delivery
- The website is the sole distribution medium. Do not paginate for paper, generate PDFs or record rendering metadata. A small `@media print` block that hides interactive controls is optional.
- Browser QA is mandatory where available:
  - desktop and 360, 390/402 and 430 CSS px layouts in both available languages
  - no horizontal document overflow, clipped destinations or unreachable columns
  - readable type (at least 12 px at rendered size), captions and exact chart values
  - links and anchors, keyboard focus, touch scrolling, language switching, player links and scrubber where applicable, plus the static no-JavaScript view

  Record what was checked in `metadata.qa`. Disclose any QA limitations.

## Editorial rules
- Identify official league results as Nevobo data and distinguish reviewed chronology, targeted team-phase review, and individual visual surveys. Use each sample's own scope and eligible denominator. Unknown evidence and zero eligible attempts have distinct meanings.
- Check team interpretations against approved, cutoff-eligible individual findings for the same set. Keep competing observations with source and scope when they differ, and describe the remaining uncertainty. Preserve frozen numbers and the cutoff. Compare future measurements using the same metric definitions and show each period's actual denominator.
- Evidence language (facts versus hypotheses, "phase" versus "cause", evidence citations) follows `docs/report-depth-standard.md` § Evidence language.
- For restricted matches, follow `docs/briefing-agent-contract.md` § v1.2 analytical eligibility — mandatory, including its distinction by `technical_observations`. Never display restricted match-wide or diagnostic subset rates, or include them in pooled rates.
- Derive run, start, score-phase and serve-turn figures with `scripts/score_flow_insights.py` (see `docs/report-depth-standard.md` § Analytical patterns that proved decisive (added 10 December 2026)), then assert key numbers in the authoring code before publishing.

## Scorecard fallback for incomplete video sets (#78)
Use the existing score_flow_insights output (authoring bundle match_insights.<id>.insights.sets[].scorecard) whenever a set has incomplete verified video score coverage and a full linked, hash-verified scorecard event history. This is a separate observational display timeline, not a reconstruction of actual rallies. Prefer complete verified video; otherwise show the whole scorecard event trace as the primary scoring-movement view, retaining the video chart and its gaps separately. Include scorecard endpoint, accepted chronological reference and official Nevobo result separately; disclose mismatches and corrections in both languages. Never discard a usable board history merely because its endpoint differs from Nevobo. Label event indices as events, not rallies, and scorecard timestamps as board-relative, not clip times. Use displayed leads/deficits and correction-resolved recorded scoring runs only as scorecard observations, not verified rally counts or technical causes; unresolved corrections suppress run claims. Never splice a scorecard trace into the video ledger, infer servers/rotations or individual actions from it, or change team/season-rate eligibility. If unavailable, retain the partial video view and official reference. In the shared report kit attach the exact derived `scorecard` object to a copy of the corresponding set object before calling `add_flow_overview` and `add_flow_chart`: the overview uses the full event trace with a distinct source label and the detailed chart includes the event table and original video gaps. Connector-only authors render equivalent source-labelled charts and bilingual tables from the precomputed bundle, including corrections and exact denominators; do not hand-reconstruct points. Weekly/pre-game analysis must use these observations where relevant, including the won sets, not just incomplete video samples. Raw scorecard input hashes are bound into bundle inputs; verify the bundle at pinned main and respect cutoffs. No historical archive is silently rewritten.
