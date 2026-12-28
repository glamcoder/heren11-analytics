---
name: pre-game-briefing
description: Produce a complete evidence-backed HS11 tactical match preview for each upcoming fixture.
---

# Pre-game briefing

Follow `AGENTS.md`, `docs/data-contract.md`, `docs/report-guide.md`, and `docs/hs11-rotation-reference.md` at the pinned `main` revision. Reuse the parent weekly branch/PR rather than opening a separate PR. Read approved deterministic outputs and prior eligible match evidence — do not re-annotate video.

## Briefing requirements & structure

In a week without an HS11 fixture, write the shorter preparation form in `docs/report-guide.md` section 2 instead of a briefing.

For each upcoming HS11 fixture in the Monday–Sunday window (weekly runs inherit the weekly cutoff; manual supplements use current knowledge and date the supplement explicitly), produce a complete standalone-quality `Next match` section in EN/RU with:

1. **Fixture facts & competitive rhythm:** Verified date/time, venue, Nevobo match ID, heuristic challenge score, **and days since each team's last completed league match** (flagging postponements/layoffs vs recent match sharpness).
2. **Team comparison table:** PPM, **PPM rank vs official rank**, win/set/rally share, last five form, home/away record, heavy set losses, matches played, and games in hand (official Nevobo figures).
3. **"Why winnable / why difficult" cards (visible above drawers):** Evidence-backed strengths and risks synthesized from **match-by-match trajectories** in `teams.<opp>.matches` — specifically calling out signature set wins/collapses against top or bottom teams (e.g., taking Set 1 off the undefeated leader or dropping Set 4 to a bottom-two team) and pairing the opponent's set-by-set curve with HS11's to define a concrete **set-by-set match-arc strategy**. State once that challenge is a heuristic, not a probability.
4. **Previous-meeting & opponent diagnosis:** Review every eligible prior head-to-head recording and opponent observations (`data/analytics/video/opponents.json`, `authoring_bundle`). Show side-out duel, decisive scoring runs, set starts, phase breakdowns (only where `technical_observations=true`), `#78` scorecard fallback traces where available, and official vs. `observed_chronology` scores when applicable. Keep opponent scouting team/role-level; label observed tendencies separately from hypotheses to test. **When there is no prior head-to-head or video for the upcoming opponent**, state that crisply in one line and focus on observable match-log patterns plus first-rotation live-scouting checks — **never** place an unrelated prior opponent's review inside the upcoming opponent's playbook under a `"Previous meeting"` heading (keep HS11's own recent match baseline in `Team performance`).
5. **Tactical plan by phase:** Base our side on the season counts by rotation and by cause of lost points (`docs/report-guide.md` section 3). Concrete actions for serve, reception, attack, block-defence, transition, and mindset, specifying opening rotations (`R1`–`R6`), responses after 2–3 conceded points, late-set decisions, and fallback options. State once that opponent-specific items are hypotheses to test rather than repeating disclaimers in every row.
6. **Decision-trigger table:** `Situation → Trigger → Response` (including when the initial tactic fails). Keep the column name `Trigger`: the website turns the table into if/then rules.
7. **Baseline → target dashboard:** Comparable metrics with actual historical denominators (`illustrative, not a forecast`). Name the last column `Target` and the rows `Side-out`, `Immediate recovery`, `Break-point` and `Conceded run`: Train and Team read them.
8. **Competition-point scenario table:** Official points system (`4–0` = 5/0, `3–1` = 4/1, `3–2` = 3/2) showing both teams' resulting totals and any concurrent same-week fixture that affects the race.
9. **Short plan (`plan` in the weekly `editorial`):** One to three actions for this match, each with one reason, in the plain words of `docs/report-guide.md` section 1. Train shows it as the plan for the match.
10. **Five-line courtside card (visible above drawers):** Highlighting the top three priorities surfaced in `Overview` plus concrete trigger rules a captain can read in 10 seconds on a phone.

Follow `docs/report-guide.md` and `schemas/weekly-editorial.schema.json`: inside weekly reports, author `Next match` as `next_match.blocks` in `editorial` combining deterministic widgets (`set_win_curve`, `team_comparison`, `set_conversion_table`, `point_scenarios`) with `card_grid`, `courtside_card`, `table`, and `drawer` blocks (**keeping the `set_win_curve` widget, `Why difficult / Why winnable` cards, and 5-line `courtside_card` outside drawers**, and heavy comparison/tactical/scenario blocks inside `drawer` blocks).
