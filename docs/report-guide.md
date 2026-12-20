# Report Guide

Authoritative specification for weekly championship intelligence, pre-game briefings, post-match reviews, bilingual presentation, and PR publication.

## 1. Language, Audience & Bilingual UX

- **Audience:** HS11 is an amateur team of native Russian speakers. Start with the finding and practical court implication. Use short sentences, plain volleyball terms, and realistic coaching actions. Always show counts and denominators (`won/attempts`); never present raw percentages without attempts or hide uncertainty.
- **Equivalent EN/RU content & 100% localization:** Every new weekly report, pre-game briefing, and post-match review must provide the **same substantive analysis, tables, charts, labels, limitations, and recommendations** in both English and Russian. Translate **every** visible label — including date pills (`11 Dec` / `11 дек.`), card eyebrow tags, player sample cells (`4/4 in play` / `4/4 в игру`), and nested `<summary>` labels — with zero stray English headers or un-toggled dual-language `EN / RU` strings when JavaScript is active.
- **Coaching clarity without disclaimer bloat:** Epistemological honesty is non-negotiable, but state each methodological boundary **once cleanly** per section (a compact scope note or banner) rather than repeating hedging sentences inside every coaching bullet, player card, or opponent profile. Lead with the volleyball finding and the concrete court action.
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

- **Composable editorial blocks (`editorial`) + semantic web-only HTML:**
  - **Weekly reports & post-match reviews:** Author structured bilingual prose and block compositions in `editorial` validated against `schemas/weekly-editorial.schema.json` (weekly) or `schemas/match-editorial.schema.json` (match) instead of hand-writing `report.html`. Astro and the Python renderers (`scripts/render_weekly.py`, `scripts/render_match.py`, `scripts/build_site.py`) deterministically enforce `analytical_eligibility` rate-gating and render the fixed data spines, theme-aware SVGs, `#78` scorecard traces, `team-profile.md` role joins, interactive scrubbers, and composable blocks (`prose`, `callout`, `courtside_card`, `priority_list`, `card_grid`, `table`, `bar_chart`, `phase_stack`, `drawer`, `widget`; match pages additionally allow `video_embed`, which embeds the manifest's `youtube_url` recording via privacy-enhanced `youtube-nocookie` with a bilingual "Watch on YouTube" link).
  - **Existing archives (`report.html` fallback):** Legacy archives retain HTML support using `<meta name="viewport" content="width=device-width, initial-scale=1">` and `<meta name="hs11-layout" content="responsive">`, no external network fetches, no PDF generation, and no paper pagination. `scripts/build_site.py` automatically injects `site/report-base.css`, `site/report-nav.css`, and `site/report-base.js` into every responsive report at build time, plus the sticky `.hs11-app-header` — do **not** hardcode a duplicate `HS11 archive` link at the top of `<main>`, and do **not** emit a full inline `<style>` block or duplicate boilerplate i18n / drawer-toggle / player-filter / scrubber `<script>` code. Use only minimal inline CSS/JS if a page introduces a genuinely unique component not covered by the canonical class contract below:
  - Layout & heroes: `.wrap`, `.hero-card`, `.hero-top`, `.eyebrow`, `.prov-pill`, `.score-accent`, `.sets` / `.w`, `.lede`, `.report-footer`
  - KPIs & cards: `.kpis`, `.kpi` (`.tint-primary`, `.good`, `.accent`, `.warn`, `.label`, `.value`, `.note`, `.up`, `.down`), `.cards.c2`, `.card` (`.card-head`, `.accent-warn`, `.accent-bad`, `.accent-good`, `.accent-plan`, `.tag`), `.section-card`, `.section-bar`, `.courtside-card`, `.callout` (`.warn`, `.key`), `.muted-banner`, `.pill` (`.warn`, `.primary`, `.good`), `.prio-list`
  - League & tables: `.league-grid`, `.lw-card`, `.lw-list`, `.lw-ours`, `.lw-sets`, `.lw-score`, `.tscroll`, `.tscroll.fit`, `tr.ours`, `tr.row-opp`
  - Interactive controls, charts & drawers: `.btn-outline`, `[data-toggle-all]`, `.filter-chips`, `.pfilter`, `[data-player-filter]`, `.player-nav`, `.toc`, `.chart-card`, `.legend`, `.flow-overview`, `.flow-overview-panel`, `.chartscroll`, `.flow-svg`, `figure[data-flow]` (with `<script type="application/json">` payload), `.scrub`, `.readout`, `.bars` / `.brow` (`.bl`, `.bt`, `.bf.us`/`.them`/`.muted`, `.bv`, `.ref`), `.srow` / `.stack` (`.st-serve`, `.st-rec`, `.st-fa`, `.st-tr`, `.st-unk`), `details` / `.drawer-body` / `.summary-meta`, `.accordion-stack`
- **Two-layer information hierarchy:** Every report must serve both a 30-second casual reader on top and a deep researcher below:
  1. Keep the top summary strip clean: lead with the outcome, deltas, standings snapshot, and 3 concrete priorities — never put pipeline timestamps, freshness windows, or audit hashes above the fold or between `Overview` and key takeaways.
  2. Collapse secondary deep-dive tables, per-set detailed SVG charts, raw scorecard/rally tables, and edition provenance inside native `<details>` / `<summary>` drawers (no heading tags inside `<summary>`).
  3. Apply `.tscroll.fit` on narrow 2–4 column tables so phones never force horizontal table scrolling unnecessarily. `site/report-base.css` applies `min-width: 0` across grid/flex items and wraps legends/readouts cleanly so wide tables and SVGs scroll inside their container rather than overflowing `360–430 px` viewports.
  4. `site/report-base.js` automatically provides EN/RU language toggling, `[data-toggle-all]` drawer groups, `[data-player-filter]` role chips, `figure[data-flow]` scrubbers, and anchor auto-opening (`openTarget(location.hash)` so deep links such as `#edition-history`, `#player-<number>`, or `#set<n>` always open parent drawers).
- **Colour system & dark-mode-safe SVGs:** Support both light (`[data-theme="light"]`) and dark (`[data-theme="dark"]`) modes via CSS custom properties (`--bg`, `--content`, `--card`, `--border`, `--fg`, `--muted`, `--primary`, `--warning`, `--success`, `--error`, `--chart-1`, `--chart-2`). Never hardcode light-mode hex values (`#17304d`, `#17283d`, `#f3f5f8`) inside SVG strokes, axis text, or video-gap hatch patterns; reference theme CSS variables so charts and gap blocks remain high-contrast in dark mode. Minimum 12 px rendered text, at least 40–44 px touch targets for primary controls, and zero horizontal document overflow at desktop or 360 / 390 / 402 / 430 CSS px.
- **Weekly report destination order (5 distinct top-level `<section>` blocks):**
  1. `Overview` (Hero + 4 KPIs with week-over-week deltas + 2-card *Past Week Recap* / *Next Match Focus* strip with venue, time, 3 courtside priorities, and link to latest match review; omit operational retrieval timestamps here)
  2. `League` (placed ahead of the deep playbook: compact Nevobo standings with **PPM and PPM rank visible** alongside official rank, mid-table race, and last week's completed results — never inject a raw header row as a list item)
  3. `Next match` (complete pre-game briefing — set-comparison visual + *Why difficult / Why winnable* + 5-line courtside card **visible on top**; heavy comparison matrices, 6-phase plan, captain triggers, and point scenario tables inside `<details>` drawers; never nest unrelated prior opponents under `"Previous meeting"` when there is no H2H)
  4. `Team performance` (top-level section, not nested inside `#next-match`: zero-centred official rally-differential chart, cutoff-eligible pooled recording summary, match evidence cards)
  5. `Opponents` (top-level section, not nested inside `#next-match`: 9-team challenge table + spotlight cards for next opponent, recent opponent, and direct mid-table rivals openly on top; collapse remaining league opponents into `<details>`) + `<footer class="report-footer">` containing `<details id="edition-history">` for data freshness, cutoffs, and verification logs.
- **Match review destination order (4):**
  1. `Overview` (Hero with official score, `.hero .sets` set-score pills highlighting HS11 wins, 1-sentence takeaway, and a muted revision/coverage pill linking to the footer drawer; Match-Story KPIs such as table points, rally balance, rematch swing, and key leads + 2×2 key moments + single-line evidence caveat)
  2. `Coaching` (placed directly after `Overview`: 3–4 drill priorities with reps/targets/film timestamps, structured **Decision-trigger table**, and structured **Baseline → Target table**)
  3. `Players` (scannable summary table pairing shirt numbers with public roles from `team-profile.md`, omitting zero-contact evidence-limit rows from the top table + `.player-nav` chips + addressable `#player-<number>` cards/drawers for all documented HS11 participants from `statistics.json` → `player_analysis` without duplicating a second index table, exact counts/denominators, film references, single-banner limitations; opponent scouting stays team/role-level)
  4. `Analysis` (common-scale multi-set score-flow overview SVG visible on top; detailed per-set SVGs with theme-aware hatched unbridged gaps + rally scrubber, static tables, rotation coverage/bars including descriptive `R1`–`R6` context for decisive runs even when rates are restricted, and edition history/audit methodology collapsed inside `<details>` drawers)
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
  - Weekly report: `reports/<season>/weeks/<YYYY-Www>.json` (`2026-W50` is the visual/depth benchmark)
  - Post-match review: `reports/<season>/matches/<nevobo_match_id>.json`
- **Required document shape:**
  - Each weekly report or post-match review is a single JSON object with exactly three top-level objects: `editorial` (matching `schemas/weekly-editorial.schema.json` or `schemas/match-editorial.schema.json`), `metrics`, and `metadata` (`report.html` is rendered deterministically at site build time by Astro using `scripts/render_weekly.py` / `scripts/render_match.py`; historical HTML remains accessible in Git).
- **Required `metadata` fields:**
  - Weekly: `week`, `edition` (`"original"` or `"revised"`), `source_revision`, `knowledge_cutoff` (ISO 8601 with offset), `generated_at`, `authoring_skill_revision` (40-char commit SHA), plus `qa`.
  - Match review: `match_id`, `source_revision`, `recording_sha256`, `publication_scope` (`"team_only"` or `"team_and_hs11_players"`), `edition`, `evidence_cutoff` (ISO 8601 with offset), `generated_at`, `authoring_skill_revision`, plus `qa`.
  - Do **not** hand-compute per-file SHA-256 hashes.
- **Single-pass PR workflow:**
  1. Pin `main` and read deterministic inputs (`data/readiness.json`, `data/authoring/<season>/<week>.json`, `data/analytics/current.json`, `data/<season>/matches/<id>/statistics.json` (`team` and `player_analysis`)).
  2. Write a single JSON document with `editorial`, `metrics` (copying exact pinned data plus `source_revision`; for matches also `recording_sha256` and `player_analysis` if available), and `metadata` (locally you may initialize `metadata` to `{}` and run `python3 scripts/finalize_archive.py <document> ...`).
  3. Open a scoped PR. `Pull request validation` (`ci.yml`) runs `finalize_archive.py --check-pr`, unit tests, `--check --all`, Astro build (`npm ci --prefix website && npm run build --prefix website`), and `check_public_privacy.py` in a single pass. Once green, merge and confirm GitHub Pages deployment (`pages.yml`). Open the direct live report pages on `https://heren11.nl/` and verify the newly published editions before returning the result.
- **Explicit revisions:** Only revise an existing archive when explicitly requested (or when a match's `recording_sha256` or `player_analysis` contract/hashes changed). Set `edition: "revised"`, `previous_revision` (weekly) or `previous_report_revision` (match), `editorial_reason`, and state on the page what changed. Weekly `metrics` revisions may only add new keys directly inside `metrics` (use an additive `revision_verification` object to record re-pinned `main` SHA, fresh readiness check, and revised match reviews when frozen `source_revision`/`knowledge_cutoff` cannot change); match `metrics` revisions may only update for a new pinned recording or `player_analysis`. When revising legacy match reviews, upgrade their CSS/structure to full light/dark `[data-theme="dark"]` and `Coaching`-first parity.
