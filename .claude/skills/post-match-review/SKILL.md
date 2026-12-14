---
name: post-match-review
description: Author a standalone recording-backed HS11 match review with tactical analysis, evidence and forward coaching priorities.
---

# Post-match review

Follow `AGENTS.md`, `docs/data-contract.md`, `docs/report-guide.md`, and `docs/hs11-rotation-reference.md` at the pinned `main` revision. ChatGPT is the independent editorial analyst (ADR 0004). Consume accepted deterministic data (`data/analytics/video/matches/<id>.json`, `data/analytics/video/player-analysis/<id>.json`, `data/authoring/<season>/<week>.json`, and accepted `recordings/` exports/sidecars) — never private footage or previous narratives as ground truth.

## Analysis & authoring workflow

1. **Verify identity & eligibility:** Check `reconciliation.json` (`state == "verified"`), `analytical_eligibility` (`score_flow`, `season_rate_aggregation`, `technical_observations`), `rate_scope`, coverage, and warnings. Do not generate technical reviews from official scores alone.
   - Check `data/analytics/video/player-analysis/<id>.json` at the pinned revision (and its last-change commit against `evidence_cutoff` during scheduled weekly runs). Use `publication_scope: "team_and_hs11_players"` when included, or `"team_only"` when unavailable (disclosing the limitation).
   - Check existing `match-reviews/<season>/<id>/`: if `recording_sha256` and `player_analysis` hashes/revision are unchanged and no editorial revision was requested, reuse the existing review.
2. **Reconstruct score flow & decisive patterns:**
   - Use `score_flow_insights` from the authoring bundle (or `python3 scripts/score_flow_insights.py --cutoff <cutoff> data/analytics/video/matches/<id>.json`) — never calculate runs, service turns, or phase splits by hand.
   - Lead with the **side-out duel** (for rate-eligible matches), **runs of 4+**, and **set starts**, followed by reviewed phase breakdowns (only where `technical_observations` is `true`).
   - For **restricted matches** (`season_rate_aggregation: false`), use **restricted burst decomposition** (explicitly labelled descriptive/post hoc), never team rates or `observed_subset_rates`. Eligible individual observed-contact rates remain usable from `player_analysis` with exact denominators and coverage.
   - For incomplete video sets with a derived `scorecard` object, apply the `#78` scorecard fallback alongside separate video coverage.
   - For an approved `observed_chronology` match, show official Nevobo and reviewed chronological scores separately in EN/RU and use `observed_score` for chronological timelines and denominators.
3. **Write bilingual analysis & coaching plan:**
   - Deliver equivalent English and Russian depth in a single self-contained HTML page (`docs/report-guide.md`: `<meta name="hs11-layout" content="responsive">`, `<meta name="hs11-i18n" content="en ru">`, two-layer destination order: Hero with `.sets` pills & compact muted provenance badge → `Overview` with match-story KPIs → `Coaching` → scannable `Players` with `#player-<number>` cards and exact denominators/film refs → `Analysis` with common-scale score-flow overview SVG visible on top and detailed per-set charts, scrubbers, static tables, and edition provenance inside `<details>`).
   - Separate observed facts, derived figures, hypotheses, and coaching recommendations; cite `video_id`, set, and absolute rally (`t_score_change` labelled as scoreboard-update time).
4. **Archive & publish (single-pass PR):**
   - Save under `match-reviews/<season>/<id>/`: `report.html`, `metrics.json` (exact team analytics + `source_revision` + `recording_sha256` + `player_analysis` when available), and `metadata.json` (`match_id`, `source_revision`, `recording_sha256`, `publication_scope`, `edition`, `evidence_cutoff`, `generated_at`, `authoring_skill`, `authoring_skill_revision`, `qa`; `report.md` is optional; no manual SHA-256 hashes).
   - For explicitly requested revisions, set `edition: "revised"`, `previous_report_revision`, `editorial_reason`, and state on the page what changed.
   - Open/update the scoped PR, verify exact-head CI passes, merge, confirm Pages URL (`https://h11.glamcoder.org/matches/<season>/<id>/report.html`), and return URL, result, key lessons, and limitations.
