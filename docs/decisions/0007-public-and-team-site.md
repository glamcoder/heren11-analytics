# ADR 0007 — Public site and team site

**Status:** Accepted, 25 December 2026.

## Context

The whole website was public on `heren11.nl`. The owner wants reviews, reports and statistics behind sign-in, and a public page with only what Nevobo already shows to everyone.

## Decision

- One build makes two sites. `heren11.nl` (GitHub Pages) is public: standings, coming matches and results. `team.heren11.nl` (Cloudflare Pages behind Cloudflare Access) is the site as it was.
- The public site is rendered from its own model. `public_model()` in `scripts/site_model.py` names every field it copies, so a new field of the full model never appears there by itself. It shows official Nevobo set scores, not scoreboard scores.
- `scripts/check_site.py` allows only listed pages, file types and outside links on the public site. A problem stops both deploys.
- Old addresses on `heren11.nl` lead to the same address on `team.heren11.nl`.

## Consequences

- The repository stays public for now, with all reports and data. The split hides pages, not data. A later split into a public and a private repository needs its own decision.
- Report links are on `team.heren11.nl`, so a reader needs access. A report author without access confirms the deploy from the workflow run.
- This ADR changes the address in ADR 0006. Its rules apply to the team site unchanged.

## Update, 27 December 2026

The owner asked for news and match videos for guests. The public page now also has short news texts, made from Nevobo results only, and links to our public match videos on YouTube. `www.youtube.com` is therefore an allowed outside link. A video plays on the page after a tap; before that, nothing loads from YouTube. Photos stay out.
