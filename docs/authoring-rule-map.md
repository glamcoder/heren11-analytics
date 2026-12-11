# Authoring rule map

Each authoring rule has one source. Other files point to it, or keep a verbatim copy only where a skill must stay executable without opening the link. Change a rule in its source and check the linking places. This page records where rules live; it adds no rule.

Ownership: contracts own data and archive rules; `docs/report-depth-standard.md` owns analytical depth and evidence language; `docs/report-style-guide.md` owns layout and visual rules; skills own the workflow.

| Rule | Single source | Linking places |
|---|---|---|
| Evidence language: facts versus hypotheses and recommendations, "phase" not "cause", evidence citation form | `docs/report-depth-standard.md` § Evidence language | `docs/report-style-guide.md` § Editorial rules, weekly skill (INTELLIGENCE) |
| Meaning of rally phase and scoreboard-update time | `docs/briefing-agent-contract.md` § v1.1 additions | `docs/report-depth-standard.md` § Evidence language |
| Cutoff filtering, reaggregation of numerators and denominators, analytical eligibility, restricted matches and subset rates | `docs/briefing-agent-contract.md` § v1.2 analytical eligibility — mandatory (and the cutoff filter paragraph under the page title, "Weekly intelligence input") | weekly skill (RECORDING ANALYTICS keeps the filter and reaggregation sentences verbatim; post-match archive), post-match skill, `docs/report-style-guide.md` § Editorial rules (restricted-match wording differs, see below) |
| Side-out duel, runs, set starts, score phases, burst decomposition, points system | `docs/report-depth-standard.md` § Analytical patterns that proved decisive (added 10 December 2026) | post-match skill (v1.3), pre-game skill (v1.2 item 8), `docs/report-style-guide.md` § Editorial rules |
| Revised editions: metadata fields and on-page statement | `docs/report-depth-standard.md` § Explicitly requested revised editions | weekly skill (v1.3, keeps its field list verbatim), `docs/match-review-contract.md` § Visual standard |
| Player statistics and public team-only scope | `docs/match-review-contract.md` § Player statistics, with `docs/public-data-policy.md` | weekly skill (post-match archive), `docs/briefing-agent-contract.md`, `docs/report-depth-standard.md` |
| Match review archive layout, idempotency, hashes | `docs/match-review-contract.md` | post-match skill step 5, weekly skill (post-match archive) |
| Page architecture, `hs11-layout` meta, colour, charts, targets display | `docs/report-style-guide.md` | weekly skill (v1.3), post-match skill (step 4, v1.3), pre-game skill (v1.2), `docs/match-review-contract.md` § Visual standard |
| Web-only delivery, no PDFs, browser QA and QA limitations | `docs/report-style-guide.md` § Web-only delivery | `docs/report-depth-standard.md` § Web-only delivery, weekly skill (REPORT AND DELIVERY, Web-only distribution (v1.2)), post-match skill step 5, pre-game skill (the PDF prohibitions are kept verbatim in each) |
| Data, provenance and freshness | `docs/data-freshness.md` and the weekly skill DATA AND PROVENANCE paragraph (not changed here) | none |
| Workflow order: weekly run, post-match steps, pre-game steps | The three skills | `docs/report-depth-standard.md` § Quality gates |

## Kept duplicates

- Weekly skill v1.3 "Explicitly requested revised editions" and post-match skill v1.3 "Revised editions" keep their own metadata field lists, because the two lists differ (see below).
- The PDF prohibitions (no PDF files, no installing or invoking PDF renderers) stay verbatim in the weekly, post-match and pre-game skills and in the depth standard.
- "Separate facts, inference, hypotheses and recommendations" stays verbatim in the weekly skill (INTELLIGENCE), next to the source wording in § Evidence language.
- The weekly skill keeps "Use team-level anonymized observations only, no private player data" next to the recording rules so the skill stays executable on its own. The source is `docs/public-data-policy.md`.
- Rate display ("always show numerators and denominators") appears in the style guide (display), the briefing contract (data) and the skills (workflow). These are the same rule seen from each role and are not merged.

## Conflicts needing analytical-lead decision

These are open. Neither copy was changed.

- Restricted-match rules are not equivalent. `docs/report-style-guide.md` § Editorial rules says to use only score flow and checkpoint totals for restricted matches. `docs/briefing-agent-contract.md` and the post-match skill v1.3 add a condition on `technical_observations` (score-flow facts only where it is false, phase and outcome counts never used there).
- Revised-edition metadata names: post-match skill uses `evidence_cutoff` and `previous_report_revision`; the depth standard and weekly skill use `knowledge_cutoff` and `previous_revision`.
- Mobile verification widths: 360 and 430 CSS px (style guide, post-match v1.3) versus no overflow at 320 to 430 CSS px (weekly Web presentation, post-match step 4).
- Benchmark: weekly introduction, weekly v1.3 and the depth standard name different benchmarks.
- Freshness (C2): the freshness rule is being settled in PR #19 and is out of scope here. `docs/data-freshness.md` and the weekly DATA AND PROVENANCE paragraph are untouched.
