# Authoring rule map

Each authoring rule has one source. Other files point to it, or keep a verbatim copy only where a skill must stay executable without opening the link. Change a rule in its source and check the linking places. This page records where rules live; it adds no rule.

Ownership: contracts own data and archive rules; `docs/report-depth-standard.md` owns analytical depth and evidence language; `docs/report-style-guide.md` owns layout and visual rules; skills own the workflow.

| Rule | Single source | Linking places |
|---|---|---|
| Team rotation numbering, starting lineups, visual formation reference | `docs/hs11-rotation-reference.md` | recording contract, weekly/post-match/pre-game skills, AGENTS.md |
| Plain language, equivalent English and Russian reports | `docs/report-language-policy.md` | style guide, match-review contract, weekly/post-match/pre-game skills, AGENTS.md |
| Evidence language: facts versus hypotheses and recommendations, "phase" not "cause", evidence citation form | `docs/report-depth-standard.md` § Evidence language | `docs/report-style-guide.md` § Editorial rules, weekly skill (INTELLIGENCE) |
| Meaning of rally phase and scoreboard-update time | `docs/briefing-agent-contract.md` § v1.1 additions | `docs/report-depth-standard.md` § Evidence language |
| Cutoff filtering, reaggregation of numerators and denominators, analytical eligibility, restricted matches and subset rates | `docs/briefing-agent-contract.md` § v1.2 analytical eligibility — mandatory (and the cutoff filter paragraph under the page title, "Weekly intelligence input") | weekly skill (RECORDING ANALYTICS keeps the filter sentence and states the conditional reaggregation rule in matching wording; post-match archive), post-match skill, `docs/report-style-guide.md` § Editorial rules (references controlling eligibility rule) |
| Side-out duel, runs, set starts, score phases, burst decomposition, points system | `docs/report-depth-standard.md` § Analytical patterns that proved decisive (added 10 December 2026) | post-match skill (v1.3), pre-game skill (v1.2 item 8), `docs/report-style-guide.md` § Editorial rules |
| Revised editions: metadata fields and on-page statement | `docs/report-depth-standard.md` § Explicitly requested revised editions | weekly skill (v1.3, keeps its field list verbatim), `docs/match-review-contract.md` § Visual standard |
| Mandatory full-match and per-player collection and outputs | `docs/player-analytics-standard.md` and ADR 0002 | volleyball-match-analysis skill, AGENTS.md, recording and match-review contracts |
| Player statistics and public scope (team-only and approved HS11 shirt-number editions) | `docs/match-review-contract.md` § Player statistics, with `docs/public-data-policy.md` | weekly skill (post-match archive), `docs/briefing-agent-contract.md`, `docs/report-depth-standard.md` |
| Role separation and data-only producer output | ADR 0004 and docs/recording-data-contract.md | AGENTS.md, recording skill, weekly and post-match skills, match-review contract |
| Match review archive layout, idempotency, hashes | `docs/match-review-contract.md` | post-match skill step 5, weekly skill (post-match archive) |
| Weekly, match-review and briefing layout, `hs11-layout` meta, colour, charts, targets display | `docs/report-style-guide.md` | weekly skill (Web presentation), post-match skill (step 4), pre-game skill (Briefing structure), `docs/match-review-contract.md` § Visual standard |
| Web-only delivery, no PDFs, browser QA and QA limitations | `docs/report-style-guide.md` § Web-only delivery | `docs/report-depth-standard.md` § Web-only delivery, weekly skill (REPORT AND DELIVERY, Web-only distribution (v1.2)), post-match skill step 5, pre-game skill (the PDF prohibitions are kept verbatim in each) |
| Data, provenance and freshness | `docs/data-freshness.md` and the weekly skill DATA AND PROVENANCE paragraph (active readiness gate, PR #19) | none |
| Workflow order: weekly run, post-match steps, pre-game steps | The three skills | `docs/report-depth-standard.md` § Quality gates |

## Kept duplicates

- Weekly skill v1.3 "Explicitly requested revised editions" and post-match skill v1.3 "Revised editions" keep their own metadata field lists, because the archive-specific serialized fields deliberately differ; see the depth standard.
- The PDF prohibitions (no PDF files, no installing or invoking PDF renderers) stay verbatim in the weekly, post-match and pre-game skills and in the depth standard.
- "Separate facts, inference, hypotheses and recommendations" stays verbatim in the weekly skill (INTELLIGENCE), next to the source wording in § Evidence language.
- The weekly skill summarizes public player scope and v1 limitations next to recording rules; controlling sources are `docs/public-data-policy.md` and ADR 0002.
- Rate display ("always show numerators and denominators") appears in the style guide (display), the briefing contract (data) and the skills (workflow). These are the same rule seen from each role and are not merged.

## Resolved analytical-lead decisions

Decisions recorded in issue #24, comment 7613490478, on 11 December 2026.

- Restricted match evidence: the briefing contract controls; the style guide and skills refer to its distinction by technical_observations. No restricted rate pooling or subset rate reporting.
- Revised editions: deliberately retain weekly knowledge_cutoff and match evidence_cutoff with the same knowledge-deadline semantics, documented in the depth standard. No archive migration.
- Freshness: PR #19 merged; the weekly skill consumes the readiness gate in docs/data-freshness.md. No old Action-log freshness rule.
