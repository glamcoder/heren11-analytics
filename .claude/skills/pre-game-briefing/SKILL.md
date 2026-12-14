---
name: pre-game-briefing
description: Produce a complete evidence-backed HS11 tactical match preview for each upcoming fixture.
---

# Pre-game briefing

Follow `AGENTS.md`, `docs/data-contract.md`, `docs/report-guide.md`, and `docs/hs11-rotation-reference.md` at the pinned `main` revision. Reuse the parent weekly branch/PR rather than opening a separate PR. Read approved deterministic outputs and prior eligible match evidence — do not re-annotate video.

## Briefing requirements & structure

For each upcoming HS11 fixture in the Monday–Sunday window (weekly runs inherit the weekly cutoff; manual supplements use current knowledge and date the supplement explicitly), produce a complete standalone-quality `Next match` section in EN/RU with:

1. **Fixture facts:** Verified date/time, venue, Nevobo match ID, and heuristic challenge score.
2. **Team comparison table:** PPM, win/set/rally share, last five form, home/away record, heavy set losses, matches played, and games in hand (official Nevobo figures).
3. **"Why winnable / why difficult" cards:** Evidence-backed strengths and risks (challenge is a heuristic, not a probability).
4. **Previous-meeting & opponent diagnosis:** Review every eligible prior head-to-head recording and opponent observations (`data/analytics/video/opponents.json`, `authoring_bundle`). Show side-out duel, decisive scoring runs, set starts, phase breakdowns (only where `technical_observations=true`), `#78` scorecard fallback traces where available, and official vs. `observed_chronology` scores when applicable. Keep opponent scouting team/role-level; label observed tendencies separately from hypotheses to test.
5. **Tactical plan by phase:** Concrete actions for serve, reception, attack, block-defence, transition, and mindset, specifying opening rotations (`R1`–`R6`), responses after 2–3 conceded points, late-set decisions, and fallback options.
6. **Decision-trigger table:** `Situation → Trigger → Response` (including when the initial tactic fails).
7. **Baseline → target dashboard:** Comparable metrics with actual historical denominators (`illustrative, not a forecast`).
8. **Competition-point scenario table:** Official points system (`4–0` = 5/0, `3–1` = 4/1, `3–2` = 3/2) showing both teams' resulting totals.
9. **Five-line courtside card** highlighting the top three priorities surfaced in `Overview`.

Follow `docs/report-guide.md` for bilingual layout, two-layer progressive disclosure (summary visual + courtside card open on top, heavy reference/scenario tables inside `<details>`), responsive phone tables (`.tscroll.fit` for compact 2–4 column tables), and web-only delivery (no PDFs).
