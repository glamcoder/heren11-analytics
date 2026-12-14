# Report Guide

Authoritative specification for weekly championship intelligence, pre-game briefings, post-match reviews, bilingual presentation, and PR publication.

## 1. Language, Audience & Bilingual UX

- **Audience:** HS11 is an amateur team of native Russian speakers. Start with the finding and practical court implication. Use short sentences, plain volleyball terms, and realistic coaching actions. Always show counts and denominators (`won/attempts`); never present raw percentages without attempts or hide uncertainty.
- **Equivalent EN/RU content:** Every new weekly report, pre-game briefing, and post-match review must provide the **same substantive analysis, tables, charts, labels, limitations, and recommendations** in both English and Russian.
- **Single-page EN/RU toggle:**
  - Declare `<meta name="hs11-i18n" content="en ru">` so `scripts/build_site.py` localizes the injected navigation.
  - Default to Russian (`<html lang="ru">`) on first visit; honor `?lang=en|ru` (or `#lang=`), then `localStorage` (`hs11-lang`), ignoring storage errors; preserve scroll/section position when switching; render both languages readably when JavaScript is disabled.
- **Preferred terminology:**
  - `Rotation R1–R6` / `Расстановка №1–6` (service-order formation per `docs/hs11-rotation-reference.md`, not court zone)
  - `Side-out` / `Выигрыш очка на приёме`
  - `Break-point` / `Выигрыш очка на своей подаче`
  - `First-ball side-out` / `Съём с первой атаки`
  - `Serve reception` / `Приём подачи`
  - `Transition` / `Доигровка`
  - `Scoring run` / `Серия выигранных очков`
  - `Setter` / `Связующий`, `Opposite` / `Диагональный`, `Outside hitter` / `Доигровщик`, `Middle blocker` / `Центральный блокирующий`, `Libero` / `Либеро`.

## 2. Visual, Chrome & Two-Layer Progressive-Disclosure Standard

- **Self-contained web-only HTML:** Inline CSS, SVG, and optional JS only — no external fetches, no PDF generation, no paper pagination. Include `<meta name="viewport" content="width=device-width, initial-scale=1">` and `<meta name="hs11-layout" content="responsive">`. Do **not** hardcode a duplicate `HS11 archive` link at the top of `<main>` — `scripts/build_site.py` injects the compact sticky `.hs11-top-bar`.
- **Two-layer information hierarchy:** Every report must serve both a 30-second casual reader on top and a deep researcher below:
  1. Keep the top summary strip clean: lead with the outcome, deltas, standings snapshot, and 3 concrete priorities — never put pipeline timestamps, freshness windows, or audit hashes above the fold or between `Overview` and key takeaways.
  2. Collapse secondary deep-dive tables, per-set detailed SVG charts, raw scorecard/rally tables, and edition provenance inside native `<details>` / `<summary>` drawers (no heading tags inside `<summary>`; style `.chevron` cleanly with `prefers-reduced-motion` respected).
  3. Apply `.tscroll.fit` on narrow 2–4 column tables so phones never force horizontal table scrolling unnecessarily.
- **Colour system:** Page `#faf6ee`, ink `#17283d`, navy `#17304d`, HS11 blue `#2a64a8`, opponent amber `#c8692c`, status green `#187653` / red `#b43e48`, ordinal phase ramp in blues (unknown = grey). Minimum 12 px rendered text (17 px body), at least 44 px touch targets for primary controls, and no horizontal document overflow at desktop or 360 / 390 / 402 / 430 CSS px.
- **Weekly report destination order (5):**
  1. `Overview` (Hero + 4 KPIs with week-over-week deltas + 2-card *Past Week Recap* / *Next Match Focus* strip with venue, time, 3 courtside priorities, and link to latest match review; omit operational retrieval timestamps here)
  2. `League` (placed ahead of the deep playbook: compact Nevobo standings + normalized PPM rank, mid-table race, and last week's completed results)
  3. `Next match` (complete pre-game briefing — set-comparison visual + *Why difficult / Why winnable* + 5-line courtside card visible on top; heavy comparison matrices, 6-phase plan, captain triggers, and point scenario tables inside `<details>` drawers)
  4. `Team performance` (zero-centred official rally-differential chart, cutoff-eligible pooled recording summary, match evidence cards)
  5. `Opponents` (spotlight next opponent and direct mid-table rivals on top; collapse remaining league opponents into `<details>`) + footer `<details>` for data freshness, cutoffs, and verification logs.
- **Match review destination order (4):**
  1. `Overview` (Hero with official score, `.hero .sets` set-score pills highlighting HS11 wins, 1-sentence takeaway, and a muted revision/coverage pill linking to the footer drawer; Match-Story KPIs such as table points, rally balance, rematch swing, and key leads + 2×2 key moments + single-line evidence caveat)
  2. `Coaching` (placed directly after `Overview`: 3 priorities, phase action plan, decision triggers, baseline-to-target objectives, drills)
  3. `Players` (scannable summary table + `.player-nav` chips + addressable `#player-<number>` cards/drawers for all documented HS11 participants from `player-analysis/<id>.json`, exact counts/denominators, film references, limitations; opponent scouting stays team/role-level)
  4. `Analysis` (common-scale multi-set score-flow overview SVG visible on top; detailed per-set SVGs with unbridged gaps hatched + rally scrubber, static tables, grouped rotation bars, and edition history/audit methodology collapsed inside `<details>` drawers)
- **Scorecard fallback (`#78`):** When a set has incomplete verified video and a `scorecard` object in the authoring bundle, plot the full board trace with explicit source labels, corrections, board endpoint, chronological reference, and official Nevobo score separately; never relabel board events as video rallies.

## 3. Analytical Depth & Evidence Rules

- **Facts vs. hypotheses:** Separate observed facts, derived metrics, hypotheses, and coaching recommendations. Write **phase** (`serve`, `reception`, `first_attack`, `transition`), never **cause**, unless footage directly establishes causation. Cite video ID, set, and absolute rally (`t_score_change` labelled as scoreboard-update time).
- **Decisive patterns (`scripts/score_flow_insights.py` / authoring bundle):**
  - **Side-out duel:** HS11 side-out vs. opponent side-out (`(bp_attempts - bp_won) / bp_attempts`) per set.
  - **Runs & service turns:** All runs of 4+ (`before → after`, rallies served by run-winner) and opponent service turns.
  - **Set starts & score phases:** Points in first 10 rallies; side-out/break-point in `0–7`, `8–15`, `16+`.
  - **Points system:** `4–0` = 5/0, `3–1` = 4/1, `3–2` = 3/2 (including deciding fifth set). Scenario tables must show both teams' totals.
  - **Restricted matches (`season_rate_aggregation: false`):** Use **restricted burst decomposition** (points inside retrospectively selected bursts vs. residual, explicitly labelled descriptive/post hoc), never team rates or `observed_subset_rates`. If `technical_observations=false`, omit phase/outcome counts too. Eligible individual observed-contact rates remain usable with explicit denominators.
- **Official vs. chronological scores:** Nevobo is authoritative for official standings and results. If an approved export uses `observed_chronology`, show both official and observed sequences in EN/RU and use `observed_score` for chronological charts and recording denominators.

## 4. Archive Format & Single-Pass PR Publication

- **Locations:**
  - Weekly report: `reports/<season>/<YYYY-Www>/` (`2026-W50` is the visual/depth benchmark)
  - Post-match review: `match-reviews/<season>/<nevobo_match_id>/`
- **Required files:** `report.html`, `metrics.json`, and `metadata.json` (`report.md` is optional; legacy archives retaining `report.md` and `sha256` remain valid).
- **Required `metadata.json` fields:**
  - Weekly: `week`, `edition` (`"original"` or `"revised"`), `source_revision`, `knowledge_cutoff` (ISO 8601 with offset), `generated_at`, `authoring_skill_revision` (40-char commit SHA), plus `qa`.
  - Match review: `match_id`, `source_revision`, `recording_sha256`, `publication_scope` (`"team_only"` or `"team_and_hs11_players"`), `edition`, `evidence_cutoff` (ISO 8601 with offset), `generated_at`, `authoring_skill_revision`, plus `qa`.
  - Do **not** hand-compute per-file SHA-256 hashes.
- **Single-pass PR workflow:**
  1. Pin `main` and read deterministic inputs (`data/readiness.json`, `data/authoring/<season>/<week>.json`, `data/analytics/current.json`, `data/analytics/video/matches/<id>.json`, `data/analytics/video/player-analysis/<id>.json`).
  2. Write `report.html`, `metrics.json` (copying exact pinned data plus `source_revision`; for matches also `recording_sha256` and `player_analysis` if available), and `metadata.json` (locally you may run `python3 scripts/finalize_archive.py <folder> ...`).
  3. Open a scoped PR. `Pull request validation` (`ci.yml`) runs `finalize_archive.py --check-pr`, unit tests, `--check --all`, `build_site.py`, and `check_public_privacy.py` in a single pass. Once green, merge and confirm GitHub Pages deployment (`pages.yml`).
- **Explicit revisions:** Only revise an existing archive when explicitly requested. Set `edition: "revised"`, `previous_revision` (weekly) or `previous_report_revision` (match), `editorial_reason`, and state on the page what changed. Weekly `metrics.json` revisions may only add new top-level keys; match `metrics.json` revisions may only update for a new pinned recording or `player_analysis`.
