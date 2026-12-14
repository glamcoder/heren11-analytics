---
name: weekly-championship-intelligence
description: Author the weekly HS11 championship intelligence, coordinate recording-backed post-match reviews, and archive and deliver the verified report.
---

# Weekly championship intelligence

Follow `AGENTS.md`, `docs/data-contract.md`, `docs/report-guide.md`, and `docs/hs11-rotation-reference.md` at the pinned `main` revision. ChatGPT independently owns analysis and report authoring (ADR 0004). Consume the pinned authoring bundle, league analytics, team match JSONs, and standalone `data/analytics/video/player-analysis/<id>.json` products rather than re-reading video or recomputing rates by hand.

## Execution & publication flow

This is an execution task whose deliverable is the deployed report on `https://h11.glamcoder.org/`, including the weekly report and any newly available post-match reviews.

1. **Pin & verify readiness:** Resolve latest `main` and pin all reads to that revision. Read `data/readiness.json` and `data/authoring/2026-27/<report_week>.json` alongside `data/metadata.json` (`last_changed_at` is content change, not retrieval freshness), `data/analytics/current.json`, and the week's `data/analytics/history/2026-27/YYYY-Www.json` (Monday-exclusive cutoff in `Europe/Amsterdam`).
   - Accept league data as current only with matching `report_week`, matching snapshot `cutoff_exclusive`, `ready=true`, no blocking codes, and verification time `<= fresh_until` (enforcing the 6-hour Monday target from `last_successful_fetch_at`).
   - If stale or not ready: request `sync.yml` `workflow_dispatch` if supported and poll boundedly (up to 60 min); otherwise disclose the blocker and link `https://github.com/glamcoder/heren11-analytics/actions/workflows/sync.yml`.
   - If the only blockers are recording-only (`recording_reconciliation_attention`, `recording_reconciliation_unavailable`, or `artifact_*:data/analytics/video/...`), treat league data as verified current; use unaffected verified recording evidence when the bundle `recording.status == "ok"` (disclosing held matches), otherwise fall back to league-only.
2. **Verify bundle & cutoffs:** Confirm `authoring_bundle` `readiness` fields, `recording.status == "ok"`, `knowledge_cutoff`, and `match_date_before`. Filter recordings by `season`, `match_date < match_date_before`, and `available_at <= knowledge_cutoff`. Never pool restricted matches (`season_rate_aggregation: false`). With shell access you can run `recording_aggregate.py` / `score_flow_insights.py` directly; connector-only authors read the precomputed bundle verbatim.
3. **Author weekly archive & post-match reviews:**
   - Open one scoped branch/PR at the first complete public-safe archive (`reports/2026-27/YYYY-Www/` containing `report.html`, `metrics.json`, `metadata.json`; `report.md` is optional).
   - In the same run, check all verified recordings available by the knowledge cutoff (including backlog) and execute `.claude/skills/post-match-review/SKILL.md` for any missing or newly updated match review (`match-reviews/2026-27/<id>/`). Reuse unchanged reviews.
   - Follow `.claude/skills/pre-game-briefing/SKILL.md` for the complete `Next match` section inside the weekly report.
4. **Validate & deploy (single-pass PR):**
   - Supply all required `metadata.json` fields (`week`, `edition`, `source_revision`, `knowledge_cutoff`, `generated_at`, `authoring_skill`, `authoring_skill_revision`, `qa`) without manual SHA-256 hashes (locally you may run `python3 scripts/finalize_archive.py <folder>`).
   - `Pull request validation` (`ci.yml`) verifies the archive, tests, site build, and privacy in one pass. Merge once exact-head CI is green, confirm GitHub Pages deployment, and deliver direct URLs plus an EN/RU Telegram-ready caption in chat (never post automatically).

## Analytical & presentation requirements

- **League & opponents:** Cover all 10 teams (standings with MP, points, W/L, set/rally differential, PPM, form, weekly movement; HS8 is a newly formed young team), all prior-week results and consequences, all 9 opponents (current/previous challenge score, delta, rationale, confidence, upcoming fixture), HS11 scenarios, and full pre-game briefings for every HS11 fixture in the Monday–Sunday week.
- **Evidence & telemetry:** Nevobo is authoritative for official results/standings. Check `data/overlay/status.json`, `games.json`, `latest.json`, and `game-<id>.json` when relevant. For incomplete video sets with a `scorecard` object in the bundle, apply the `#78` scorecard fallback (separate board trace, endpoints, corrections, and runs without inventing rallies or splicing into video logs). For an approved `observed_chronology` match, disclose both official and observed sequences in EN/RU.
- **Bilingual web UX:** Follow `docs/report-guide.md` (single self-contained HTML with `<meta name="hs11-layout" content="responsive">` and `<meta name="hs11-i18n" content="en ru">`, Russian default, navy/blue/cream palette, two-layer progressive disclosure: 30-second `Overview` → `League` → `Next match` with secondary tables in `<details>` → `Team performance` → spotlighted `Opponents` + footer freshness `<details>`; accessible charts/tables with `.tscroll.fit` on narrow tables, no duplicate top archive link, no PDFs). Run browser QA at desktop and 360/390/402/430 CSS px widths when available and record actual checks in `metadata.qa`.
- **Revisions:** Only revise an existing historical archive when explicitly requested (`edition: "revised"`, `previous_revision`, `editorial_reason`, additive-only `metrics.json`, on-page revision notice).
