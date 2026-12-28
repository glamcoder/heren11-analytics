# Website

One build makes two static sites ([ADR 0006](../docs/decisions/0006-website-view-model.md), [ADR 0007](../docs/decisions/0007-public-and-team-site.md)):

| Site | Address | For | Source | Output |
|---|---|---|---|---|
| Public site | [heren11.nl](https://heren11.nl/) | everyone: news from results, standings, coming matches, results, match videos | `src-public/` | `_site_public/` |
| Team site | [team.heren11.nl](https://team.heren11.nl/) | the team, after sign-in: everything else | `src/` | `_site/` |

```sh
npm ci --prefix website
npm run build --prefix website      # writes _site/ and _site_public/
python3 scripts/check_site.py       # checks both
```

1. `scripts/site_model.py` reads the repository, applies every data rule and writes one validated JSON model. A broken rule stops the build with a message that names the match, week or file.
2. Astro renders the team site from that model. New weeks, matches, fixtures and players get their pages from the data.
3. `public_model()` in the same script copies named Nevobo fields into a second, small model. Astro renders the public site from that file alone.

| Where | What |
|---|---|
| `src-public/` | the public site: its page, its 404 page and its frame. It shares components and styles with `src/` |
| `src/pages/` | one file per page type of the team site: Home, `matches/`, `train`, `league`, `team/`, `weeks/`, `card` (courtside), `coach` (tables with filters), `half-season` (blocks for slides), `matches/<id>/poster` (one match in one picture) |
| `src/components/blocks/` | one form per report block type and weekly widget |
| `src/components/match/` | charts and player drawers of a match |
| `src/lib/answers.ts` | every rule-based headline and answer, in Russian and English |
| `src/lib/stats.ts` | adds up the counts per set and lists the columns of every statistics table; the browser runs it too, for the filters |
| `src/lib/routes.ts` | internal addresses; report text that points to a missing page loses the link, not the words |
| `src/styles/hs11.css` | the design: colours, type, spacing, components. Copied from the design file; do not add other colours |
| `src/styles/site.css` | small layout glue |
| `legacy-urls.txt` | addresses from before the rebuild. Each gets a redirect page that keeps `?query` and `#anchor`. The list is fixed |

**Rules**

- The public site shows only what [the Nevobo team page](https://www.volleybal.nl/competitie/vereniging/clk5c5a/heren/11) shows to everyone, and links to our match videos on YouTube (`youtube_url` in a match `manifest.json`). A video loads only after a tap. A new field needs a line in `PUBLIC_TEAM` or `PUBLIC_MATCH` in `site_model.py`; a new page or outside link needs one in `check_site.py`.
- The match plan and our weak spots stay off Home, which guests see first. It links to Train.
- Headlines use plain words: "on receive", not "side-out" (`съём`).
- Put data rules into `site_model.py`, never into a component.
- Counts per player, set and rotation come from `scripts/player_stats.py`. They count tagged actions, so attack and block never get a percentage, and each table says how many rallies are tagged. A review page uses the match files of its own `source_revision`. A restricted match has no such counts.
- Every visible text has Russian and English. Percentages show their counts.
- Mark player shirts with `data-shirt` and team or rotation rates with `data-rates`. The site check uses both.
- Pages work without JavaScript. Scripts exist for language and theme, the rally replay, What if, the team filter, the rotation court and opening a drawer from a link.

`check_site.py` checks links and anchors, old addresses, both languages, broken values, `noindex`, substitute shirts and rates on restricted matches. On the public site it also allows only the listed pages, file types and outside links, and no players or team rates. CI and the Pages workflow run the same build and the same check; a problem stops both deploys.

`HS11_SITE_OUTPUT` selects another empty output directory; the public site goes next to it, with `_public` added to the name. `HS11_SITE_NOW` (ISO 8601) sets the build time, for example to look at a match week.

## Hosting

`pages.yml` builds and checks both sites once, then publishes them. The two deploys are independent.

| Site | Host | Job | Access |
|---|---|---|---|
| `heren11.nl` | GitHub Pages | `deploy`, from `_site_public/` | public |
| `team.heren11.nl` | Cloudflare Pages, project `heren11` | `cloudflare`, from `_site/` | sign-in with Cloudflare Access |

**Old links.** Until December 2026 the whole site was on `heren11.nl`. Its 404 page sends every address of a team page, also from before the rebuild, to the same address on `team.heren11.nl`.

**Private means the website only.** This repository is public, so the reports and data behind the team site can still be read here, and each run keeps the built team site as a workflow artifact for one day. [Public data policy](../docs/public-data-policy.md) applies to both sites.

**Cloudflare settings** (in the dashboard, not in this repository):

- The project type is Direct Upload. Do not connect it to Git, because that would build the site a second time without the checks.
- Repository secrets: `CLOUDFLARE_API_TOKEN` (one permission: Account, Cloudflare Pages, Edit) and `CLOUDFLARE_ACCOUNT_ID`. Repository variable: `CLOUDFLARE_PAGES_PROJECT`, the project name. Without the variable the `cloudflare` job is skipped and the team site stays as it is.
- An Access application protects `team.heren11.nl`.
- Every deploy also gets addresses on `pages.dev`. An account-level Bulk Redirect sends `heren11.pages.dev` and its subdomains to `team.heren11.nl`, and the Access policy of the project covers the addresses of single deploys. Keep both, or the team site is open there.

Addresses that end in `.html` first redirect (308) to the same address without it. To see the team site as Cloudflare serves it, run `npx wrangler pages dev _site` after a build.

## Scheduled updates

GitHub can pause scheduled workflows after 60 days without activity in the repository. If the site stops updating in summer, enable "Sync Nevobo" again in the Actions tab.
