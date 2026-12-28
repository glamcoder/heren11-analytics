# Report Guide

Authoritative specification for weekly championship intelligence, pre-game briefings, post-match reviews, bilingual presentation, and PR publication.

## 1. Language, Audience & Bilingual UX

- **Audience:** HS11 is an amateur team of native Russian speakers. Start with the finding and practical court implication. Use short sentences, plain volleyball terms, and realistic coaching actions. Always show counts and denominators (`won/attempts`); never present raw percentages without attempts or hide uncertainty.
- **Equivalent EN/RU content & 100% localization:** Every new weekly report, pre-game briefing, and post-match review must provide the **same substantive analysis, tables, charts, labels, limitations, and recommendations** in both English and Russian. Translate **every** visible label — including date pills (`11 Dec` / `11 дек.`), card eyebrow tags, player sample cells (`4/4 in play` / `4/4 в игру`), and nested `<summary>` labels — with zero stray English headers or un-toggled dual-language `EN / RU` strings when JavaScript is active.
- **Coaching clarity without disclaimer bloat:** Epistemological honesty is non-negotiable, but state each methodological boundary **once cleanly** per section (a compact scope note or banner) rather than repeating hedging sentences inside every coaching bullet, player card, or opponent profile. Lead with the volleyball finding and the concrete court action.
- **Language switch:** The website shows Russian first and keeps the reader's choice. Both languages are in every page, so an author only writes the `{en, ru}` pairs.
- **Plain words in the plan:** the `plan` of a weekly report (section 2) is for every player, not only the coach. Say who does what, and when. Use words a new player knows: "on their serve", "in a row", "who takes the ball between two passers". Do not use `side-out` / `съём`, `break-point`, `first ball` / `съём с первой атаки`, `seam` / `стык`, `transition` / `доигровка`, rotation codes such as `R1`, or drill counts there. Those terms belong in the drills and tables below it.
- **Preferred terminology** (everywhere else):
  - `Rotation R1–R6` / `Расстановка №1–6` (service-order formation per `docs/hs11-rotation-reference.md`, not court zone)
  - `Side-out` / `Выигрыш очка на приёме`
  - `Break-point` / `Выигрыш очка на своей подаче`
  - `First-ball side-out` / `Съём с первой атаки`
  - `Serve reception` / `Приём подачи`
  - `Transition` / `Доигровка`
  - `Scoring run` / `Серия выигранных очков`
  - `Setter` / `Связующий`, `Opposite` / `Диагональный`, `Outside hitter` / `Доигровщик`, `Middle blocker` / `Центральный блокирующий`, `Libero` / `Либеро`.

## 2. How a Report Becomes a Page

Authors write structured content; the website decides how it looks. Never write HTML, CSS, SVG or scripts into a report. The website (`website/src/`) renders `editorial` and `metrics` with one design, in light and dark, for phone and laptop. See [ADR 0006](decisions/0006-website-view-model.md).

- **Addresses:** reports are on the team site, behind sign-in. A weekly report is `https://team.heren11.nl/weeks/<yyyy>-w<ww>/` (for example `/weeks/2026-w52/`), a match review is `https://team.heren11.nl/matches/<nevobo_match_id>/`. Addresses from before the rebuild (`…/report.html`, `studio.html`) redirect. In report text, link to the new addresses, for example `/matches/2017479/#coaching`. Old relative links in published reports are translated by the build; a relative link without a page stops it.
- **Where else a report appears:** Train, League, the page of the next match and the courtside card (`/card/`) read the newest weekly report. Keep these parts in the form below, or they stay empty there:
  - `plan` (top-level, write it in every new weekly report): one to three items `{action, why}`. `action` is one thing to do, at most 90 characters; `why` is one fact behind it, at most 140, with counts. Both limits hold for EN and RU and stop the build. It is the first thing on Train and in the report; drills, targets and rules fold behind it. For example: "Agree who takes the ball between two passers before every serve." / "On their serve we won only 7 of 24 in set 2 against MOVE."
  - `courtside_card`: the card and, in a match week without a `plan`, the plan on Train.
  - `card_grid` in `next_match.blocks`: cards with accent `warn`, `bad` or `good` are the opponent outlook. A grid without those accents is the list of priorities: the drills behind the `plan`, or the plan itself in a report without one.
  - A table whose last column is called `Target` (or `Training target`) with the rows `Side-out`, `Immediate recovery`, `Break-point` and `Conceded run`: the targets on Train and Team. Write values as `≥55%` and `≤3`.
  - A three-column table whose second column is called `Trigger` or `Signal`: if/then rules.
  - Opponent cards in `opponents_blocks`: name the team in full in the title (`MOVE HS 3`), or start with a club that has one team in the league (`MOVE · two points ahead`). The card then also appears on League and on the page of the next match.
- **Match headline (`hero.headline`, optional):** one short sentence in EN and RU that says why the match went that way, without a full stop, up to about 60 characters. It is the first answer on the match page and on Home. Without it the site uses a rule or the first sentence of the lede.
- **Why we lost a set:** the match page writes this itself for every lost set with video, above the charts (`site_model.set_reasons`). It names up to three facts, each only when it is large enough: at least 3 points below our season average on receive or on serve (the larger of the two), a run of 4 or more, and a rotation that lost at least 4 more points than it won. Restricted matches show runs only. Do not repeat these lines in a review; explain them.
- **What the site counts by itself:** points by cause, playing time, points and errors, attack, serve, reception and rotations per player and set. They appear on the match page, its picture (`/matches/<id>/poster/`), `/coach/`, `/half-season/` and the player pages as soon as the match data is on `main`. Do not copy these tables into a review. Use the counts to explain what happened and what to train (section 3, "Counts behind the coach tables").
- **Home shows no plan:** guests see Home first, so it only links to Train.
- **Block types:** `prose`, `callout`, `courtside_card`, `priority_list`, `card_grid`, `table`, `bar_chart`, `phase_stack`, `drawer`, `widget`, and `video_embed` in match reviews. `video_embed` becomes a link; nothing loads from YouTube until someone taps. A block type or widget without a component stops the build, so a new one needs its schema and its component in the same PR.
- **Match charts have a fixed place.** The match page draws score flow, side-out duel, phases, rotations, runs, serve turns, set scores, the rally replay and player actions itself. List the match widgets to attach a `caption` or per-set notes (`set_flow_scrubbers` → `params.set_notes`); their position in the report does not matter.
- **Frozen numbers:** a published report keeps its own `metrics` and the inputs at its `source_revision`. If newer data exists, the page says so. To update a reviewed match page, publish a revised review.
- **Players:** `team-profile.md` is the player list. Notes for other shirts are not shown. A row such as `45, 54` is one player.
- **Two-layer information hierarchy:** serve a 30-second reader on top and a careful reader below. Lead with the outcome and up to four priorities. Put heavy tables into `drawer` blocks. Never put timestamps or audit details into the hero or `Overview`.
- **Weekly report order** (the five sections of the page, with the anchors `#overview`, `#league`, `#next-match`, `#team-performance`, `#opponents`):
  1. `overview_blocks`: *Past week* and *Next match focus* cards, with venue, time, three priorities and a link to the latest review.
  2. `league`: race, results and what they mean. The site adds the table, results and fixtures of that week.
  3. `next_match`: the full briefing. Set comparison, *Why difficult / Why winnable* and the five-line courtside card stay outside drawers; comparison, six-phase plan, triggers and point scenarios go into drawers. Never place an unrelated earlier opponent under "Previous meeting".
  4. `team_performance_blocks`, in this order and in every weekly report with eligible recordings, also in a week without a match:
     1. `card_grid`: the latest match, and the season pattern that costs most points, each with counts and one action.
     2. `rally_diff_chart`.
     3. One `callout`: date of the data, season points won on receive and on serve, and how many endings are tagged.
     4. Table `HS11 by match`: one row per eligible match with a link to its review. Columns: endings, receive, serve, aces, serve errors, kills, attack errors, point blocks.
     5. Table `Points from known rotations`: `R1`–`R6`, receive and serve, summed over the eligible matches.
     6. The targets table described above, with season counts as the baseline.
  5. `opponents_blocks`: challenge table, cards for the next, the recent and the direct rivals, the others in a drawer.
- **A week without an HS11 match:** the title of `next_match` says that it is preparation, not a briefing. Name the next fixture with date and venue, then what the last meeting showed, what to train until then, and the courtside card. The full briefing comes in the week of the match. The `plan` and all of `team_performance_blocks` stay.
- **Match review order** (anchors `#overview`, `#coaching`, `#replay`, `#players`, `#analysis`, plus `#set<n>` and `#player-<number>`):
  1. `overview_blocks`: the four key moments as one `card_grid`, the video, one evidence caveat.
  2. `coaching`: three or four drill cards as one `card_grid`, each with reps, starting score and a bullet or sentence that starts with `Target` / `Цель` (it becomes the short line of the priority), then the decision-trigger table and the baseline → target table.
  3. `players.notes`: `focus`, `takeaway` and `detail` per shirt, with counts. `takeaway` is the one thing that mattered most for this player in this match, not always the serve. `detail` is a drill for that finding. Do not give several players the same sentence unless they share the same finding.
  4. `analysis`: widgets with captions and set notes, plus prose and tables that the site does not calculate.
- **Scorecard fallback (`#78`):** for sets with incomplete video the site draws the scoreboard as recorded, dashed, and names an ending that differs from the match form. Never relabel board events as video rallies.

## 3. Analytical Depth & Evidence Rules

- **Facts vs. hypotheses:** Separate observed facts, derived metrics, hypotheses, and coaching recommendations. Write **phase** (`serve`, `reception`, `first_attack`, `transition`), never **cause**, unless footage directly establishes causation. Cite video ID, set, and absolute rally (`t_score_change` labelled as scoreboard-update time).
- **Decisive patterns (`scripts/score_flow_insights.py` / authoring bundle):**
  - **Side-out duel:** HS11 side-out vs. opponent side-out (`(bp_attempts - bp_won) / bp_attempts`) per set.
  - **Runs & service turns:** All runs of 4+ (`before → after`, rallies served by run-winner) and opponent service turns.
  - **Set starts & score phases:** Points in first 10 rallies; side-out/break-point in `0–7`, `8–15`, `16+`.
  - **Points system:** `4–0` = 5/0, `3–1` = 4/1, `3–2` = 3/2 (including deciding fifth set). Scenario tables must show both teams' totals.
  - **Restricted matches (`season_rate_aggregation: false`):** Use **restricted burst decomposition** (points inside retrospectively selected bursts vs. residual, explicitly labelled descriptive/post hoc), never team rates or `observed_subset_rates`. If `technical_observations=false`, omit phase/outcome counts too. Eligible individual observed-contact rates remain usable with explicit denominators.
- **Counts behind the coach tables:** use the same numbers as the site, so that a report and `/coach/` never disagree.
  - From the pinned JSON files:

    | Number | Where |
    |---|---|
    | Season points on receive, on serve, after losing serve | bundle `aggregate.seasons.<season>`: `sideout`, `breakpoint`, `next_sideout_after_lost_serve` |
    | The same for one match, and tagged endings | `statistics.json` `team`: also `classified_outcomes` |
    | Our aces, kills, point blocks | `team.outcomes`: `us:ace`, `us:kill`, `us:block` |
    | Our serve errors, attack errors | `team.outcomes`: `them:serve_error`, `them:attack_error` (the prefix is the side that won the rally) |
    | Rotations | `player_analysis.rotations.per_rotation`: `receive_won/receive_attempts`, `serve_won/serve_attempts` |
    | One player in one match | `player_analysis.players.players[].skills.<skill>.outcomes` |

  - With a shell, `python3 scripts/site_model.py --output <file outside the repository>` also gives the rest: `stats.matches[].sets[]` has `lost_by` (what cost us the points), `roles`, `lineups`, rotations with causes, and playing time per player. `players[].focus` compares a player's last three matches with the team average. Before you use it, check that `stats.periods.season` holds only matches in the bundle's `contributing_match_ids`.
  - Without a shell, leave out what only the second source has. Never estimate it.
  - Adding up counts is fine. Do not calculate a rate that the products do not have.
- **Attack and block have counts, never a percentage:** the tags mostly hold contacts that ended the rally, so a share would be wrong. Serve and reception may have a share, with its attempts. Tagged endings are observations and can change after review: say once per report how many are tagged.
- **Plus and minus on court belong to six players.** Do not use them to judge one player. No MVP and no ranking of players ([public data policy](public-data-policy.md)).
- **Official vs. chronological scores:** Nevobo is authoritative for official standings and results. If an approved export uses `observed_chronology`, show both official and observed sequences in EN/RU and use `observed_score` for chronological charts and recording denominators.

## 4. Archive Format & Single-Pass PR Publication

- **Locations:**
  - Weekly report: `reports/<season>/weeks/<YYYY-Www>.json` (depth benchmarks: `2026-W50` for a match-week briefing, `2026-W52` for the plan, the team tables and a week without a match)
  - Post-match review: `reports/<season>/matches/<nevobo_match_id>.json`
- **Required document shape:**
  - Each weekly report or post-match review is a single JSON object with exactly three top-level objects: `editorial` (matching `schemas/weekly-editorial.schema.json` or `schemas/match-editorial.schema.json`), `metrics`, and `metadata` (the website renders the page at build time; historical HTML remains accessible in Git).
- **Required `metadata` fields:**
  - Weekly: `week`, `edition` (`"original"` or `"revised"`), `source_revision`, `knowledge_cutoff` (ISO 8601 with offset), `generated_at`, `authoring_skill_revision` (40-char commit SHA), plus `qa`.
  - Match review: `match_id`, `source_revision`, `recording_sha256`, `publication_scope` (`"team_only"` or `"team_and_hs11_players"`), `edition`, `evidence_cutoff` (ISO 8601 with offset), `generated_at`, `authoring_skill_revision`, plus `qa`.
  - Do **not** hand-compute per-file SHA-256 hashes.
- **Single-pass PR workflow:**
  1. Pin `main` and read deterministic inputs (`data/readiness.json`, `data/authoring/<season>/<week>.json`, `data/analytics/current.json`, `data/<season>/matches/<id>/statistics.json` (`team` and `player_analysis`)).
  2. Write a single JSON document with `editorial`, `metrics` (copying exact pinned data plus `source_revision`; for matches also `recording_sha256` and `player_analysis` if available), and `metadata` (locally you may initialize `metadata` to `{}` and run `python3 scripts/finalize_archive.py <document> ...`).
  3. Open a scoped PR. `Pull request validation` (`ci.yml`) runs `finalize_archive.py --check-pr`, unit tests, `--check --all`, the website build (`npm ci --prefix website && npm run build --prefix website`), the site check (`python3 scripts/check_site.py`), and `check_public_privacy.py` in a single pass. Once green, merge and confirm that the `cloudflare` job of `pages.yml` succeeded. Verify the newly published editions on `https://team.heren11.nl/` before returning the result. Report pages need sign-in: open them if you have access, and otherwise say that you confirmed the deploy but did not open the page.
- **Explicit revisions:** Only revise an existing archive when explicitly requested (or when a match's `recording_sha256` or `player_analysis` contract/hashes changed, except for a new video link: see the post-match skill). Set `edition: "revised"`, `previous_revision` (weekly) or `previous_report_revision` (match), `editorial_reason`, and state on the page what changed. Weekly `metrics` revisions may only add new keys directly inside `metrics` (use an additive `revision_verification` object to record re-pinned `main` SHA, fresh readiness check, and revised match reviews when frozen `source_revision`/`knowledge_cutoff` cannot change); match `metrics` revisions may only update for a new pinned recording or `player_analysis`.
