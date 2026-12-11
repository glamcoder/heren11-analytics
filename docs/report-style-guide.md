# Report style guide

Applies to weekly intelligence, pre-game briefings and post-match reviews. Reference implementations: `reports/2026-27/2026-W50/report.html` (revised edition) and `match-reviews/2026-27/2017479/report.html`. Reuse their CSS and chart patterns. Do not reinvent the design system for each report.

Read and apply [report language policy](report-language-policy.md): plain language for an amateur team and equivalent English/Russian content, including chart descriptions and mobile/keyboard QA in both languages.

## Page architecture
- Use one self-contained HTML file with inline CSS, SVG and an optional small inline script. It must make no external requests.
- Put `<meta name="hs11-layout" content="responsive">` in the `<head>` of every new report. With this marker, Pages injects only the site navigation (`site/report-nav.css`). Without it, the legacy `report-screen.css` override layer is applied, which restyles headings, cards and grids with `!important`.
- Order the page as follows:
  1. A navy hero with the result or headline and a one-sentence verdict.
  2. An edition or scope callout.
  3. A horizontally scrollable section nav.
  4. Numbered sections, each with an eyebrow (`01 · Verdict`), an h2 and a one-line kicker.
- Open with conclusions. A section starts with what was found, then shows the chart that proves it, then explains the implication. Never put a KPI grid without interpretation.
- Write card titles as claims ("Set 4 broke in transition, not reception"), not as labels ("Set 4").
- Match grid columns to item count so no card is left orphaned: 4 or 2 items use 2 columns, 3 or 6 items use 3 columns. All grids collapse to one column below 860 px. KPI grids go to two columns on phones.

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
- On phones, wrap SVG charts in a horizontally scrollable container (`min-width: 600px`) instead of shrinking the text. Wrap tables in a focusable, labelled scroll region.

## Web-only delivery
- The website is the sole distribution medium. Do not paginate for paper, generate PDFs or record rendering metadata. A small `@media print` block that hides interactive controls is optional.
- Browser QA is mandatory where available:
  - desktop and 360/430 CSS px layouts;
  - no element overflowing outside a scroll region;
  - no text under 12 px;
  - scrubber, keyboard focus and links working.

  Record what was checked in `metadata.qa`. Disclose any QA limitations.

## Editorial rules
- Evidence language (facts versus hypotheses, "phase" versus "cause", evidence citations) follows `docs/report-depth-standard.md` § Evidence language.
- For restricted matches, follow `docs/briefing-agent-contract.md` § v1.2 analytical eligibility — mandatory, including its distinction by `technical_observations`. Never display restricted match-wide or diagnostic subset rates, or include them in pooled rates.
- Derive run, start, score-phase and serve-turn figures with `scripts/score_flow_insights.py` (see `docs/report-depth-standard.md` § Analytical patterns that proved decisive (added 10 December 2026)), then assert key numbers in the authoring code before publishing.
