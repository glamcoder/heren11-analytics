# ADR 0006 — Website view model and Astro rendering

**Status:** Accepted, 22 December 2026. In use on `https://team.heren11.nl/` since [ADR 0007](0007-public-and-team-site.md).

## Context

Python renderers wrote finished HTML and Astro only wrapped it. Data rules were repeated in three renderers and two visual systems.

## Decision

`scripts/site_model.py` turns the repository into one validated JSON view model. Astro components render that model and hold no data rules. `npm run build --prefix website` stays the only build command and writes `_site/`.

The model enforces these rules. A violation fails the build, so the live site stays as it was.

- **Results.** Results, standings and league points come from Nevobo. Set and point analysis uses `observed_chronology` when a match has it.
- **Restricted matches.** Without `season_rate_aggregation`, team and rotation rates are absent from the model, not hidden by a component.
- **Players.** The table in the current `team-profile.md` is the player list. A row with several shirts is one player. Other shirts are substitutes and appear in no list, chart or count. Two shirts of one player in one match are a data error.
- **Player percentages.** They use rate-eligible actions. Outcome totals also contain ineligible contacts.
- **Player counts** (added 27 December 2026). Playing time, points, errors, serve, reception and attack also exist as plain counts of tagged actions, set by set. They are shown with the number of tagged rallies and are not rates. Restricted matches have none.
- **Published reports are frozen.** A report uses its own metrics, and the overlay log, match form and authoring bundle at its `source_revision`. There is no fallback to a newer file. Player identity is the one exception: it follows the current profile.
- **A Nevobo correction never blocks the site.** The new result is shown at once. Statistics with the old result are left out of season pages until they are regenerated, and a review with the old result is marked until it is revised.
- **An odd Nevobo row never blocks the site.** A row without readable teams is left out. A played match without a possible result waits for one. A published review whose result disappears keeps its page with a note, and the season numbers leave the match out. The build prints a warning for each.
- **Season pages** (home, league, team, players) use current data. A match page with a review can therefore show older numbers than a player page; `newer_data` marks this.

New weeks, matches, fixtures and players get pages from the data, without code changes.

`scripts/report_verify.py` holds the archive and editorial validation. `scripts/report_facts.py` holds facts derived from a report's own metrics. Both are free of rendering code.

## Consequences

- This ADR supersedes the sentences in ADR 0005 about Python charts and editorial renderers and about public report URL paths. The storage layout of ADR 0005 is unchanged.
- Pages have short addresses (`/weeks/2026-w52/`, `/matches/2017479/`). Every address from before the rebuild stays alive as a static redirect page (`website/legacy-urls.txt`).
- Builds need the full git history, because pinned inputs are read with `git show`.
- Report JSON is never edited for the website. Links written for the old site are translated when the model is built.
