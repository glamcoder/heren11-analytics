# Authoring rule map

Each authoring rule has one source. Other files point to it, or keep a verbatim copy only where a skill must stay executable without opening the link. Change a rule in its source and check the linking places. This page records where rules live; it adds no rule.

Ownership: contracts own data and archive rules; `docs/report-depth-standard.md` owns analytical depth and evidence language; `docs/report-style-guide.md` owns layout and visual rules; skills own the workflow.

| Rule | Single source | Linking places |
|---|---|---|
| Evidence language: facts versus hypotheses and recommendations, "phase" not "cause", evidence citation form | `docs/report-depth-standard.md` § Evidence language | `docs/report-style-guide.md` § Editorial rules, weekly skill (INTELLIGENCE) |
| Meaning of rally phase and scoreboard-update time | `docs/briefing-agent-contract.md` § v1.1 additions | `docs/report-depth-standard.md` § Evidence language |
| Cutoff filtering, reaggregation of numerators and denominators, analytical eligibility, restricted matches and subset rates | `docs/briefing-agent-contract.md` §§ Weekly intelligence input, v1.2 analytical eligibility | weekly skill (RECORDING ANALYTICS, post-match archive), post-match skill, `docs/report-style-guide.md` § Editorial rules |
| Side-out duel, runs, set starts, score phases, burst decomposition, points system | `docs/report-depth-standard.md` § Analytical patterns | post-match skill (v1.3), pre-game skill (v1.2 item 8), `docs/report-style-guide.md` § Editorial rules |
| Revised editions: metadata fields and on-page statement | `docs/report-depth-standard.md` § Explicitly requested revised editions | weekly skill (v1.3), `docs/match-review-contract.md` |
| Player statistics and public team-only scope | `docs/match-review-contract.md` § Player statistics, with `docs/public-data-policy.md` | weekly skill (post-match archive), `docs/briefing-agent-contract.md`, `docs/report-depth-standard.md` |
| Match review archive layout, idempotency, hashes | `docs/match-review-contract.md` | post-match skill step 5, weekly skill (post-match archive) |
| Page architecture, `hs11-layout` meta, colour, charts, targets display | `docs/report-style-guide.md` | weekly skill (v1.3), post-match skill (step 4, v1.3), pre-game skill (v1.2), `docs/match-review-contract.md` § Visual standard |
| Web-only delivery, no PDFs, browser QA and QA limitations | `docs/report-style-guide.md` § Web-only delivery | `docs/report-depth-standard.md`, weekly skill (REPORT AND DELIVERY, web-only), post-match skill step 5, pre-game skill |
| Data, provenance and freshness | `docs/data-freshness.md` and the weekly skill DATA AND PROVENANCE paragraph (not changed here) | none |
| Workflow order: weekly run, post-match steps, pre-game steps | The three skills | `docs/report-depth-standard.md` § Quality gates |

## Kept duplicates

- Post-match skill v1.3 "Revised editions" keeps its own metadata field list (see the open conflict in the pull request for #24).
- The weekly skill keeps "Use team-level anonymized observations only, no private player data" next to the recording rules so the skill stays executable on its own. The source is `docs/public-data-policy.md`.
- Rate display ("always show numerators and denominators") appears in the style guide (display), the briefing contract (data) and the skills (workflow). These are the same rule seen from each role and are not merged.
