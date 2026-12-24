# Website

[heren11.nl](https://heren11.nl/) is a static site. Architecture: [ADR 0006](../docs/decisions/0006-website-view-model.md).

```sh
npm ci --prefix website
npm run build --prefix website      # writes _site/
python3 scripts/check_site.py       # checks _site/
```

1. `scripts/site_model.py` reads the repository, applies every data rule and writes one validated JSON model. A broken rule stops the build with a message that names the match, week or file.
2. Astro renders that model. New weeks, matches, fixtures and players get their pages from the data.

| Where | What |
|---|---|
| `src/pages/` | one file per page type: Home, `matches/`, `train`, `league`, `team/`, `weeks/`, `card` |
| `src/components/blocks/` | one form per report block type and weekly widget |
| `src/components/match/` | charts and player drawers of a match |
| `src/lib/answers.ts` | every rule-based headline and answer, in Russian and English |
| `src/lib/routes.ts` | internal addresses; report text that points to a missing page loses the link, not the words |
| `src/styles/hs11.css` | the design: colours, type, spacing, components. Copied from the design file; do not add other colours |
| `src/styles/site.css` | small layout glue |
| `legacy-urls.txt` | addresses from before the rebuild. Each gets a redirect page that keeps `?query` and `#anchor`. The list is fixed |

**Rules**

- The match plan and our weak spots stay off Home, which guests see first. It links to Train.
- Headlines use plain words: "on receive", not "side-out" (`съём`).
- Put data rules into `site_model.py`, never into a component.
- Every visible text has Russian and English. Percentages show their counts.
- Mark player shirts with `data-shirt` and team or rotation rates with `data-rates`. The site check uses both.
- Pages work without JavaScript. Scripts exist for language and theme, the rally replay, What if, the team filter, the rotation court and opening a drawer from a link.

`check_site.py` checks links and anchors, old addresses, both languages, broken values, `noindex`, substitute shirts and rates on restricted matches. CI and the Pages workflow run the same build and the same check; a problem stops the deploy.

`HS11_SITE_OUTPUT` selects another empty output directory. `HS11_SITE_NOW` (ISO 8601) sets the build time, for example to look at a match week.

## Hosting

`pages.yml` builds and checks the site once, then publishes that build to two hosts. The two deploys are independent.

| Host | Job | Address |
|---|---|---|
| GitHub Pages | `deploy` | `heren11.nl`, the public address |
| Cloudflare Pages | `cloudflare` | `<project>.pages.dev`, for comparison until the switch |

**Set up Cloudflare Pages (once).** The `cloudflare` job is skipped until step 4.

1. Create the project in the Cloudflare account that holds the `heren11.nl` zone. Its type is Direct Upload; do not connect it to Git, because that would build the site a second time without the checks.

   ```sh
   npx wrangler login
   npx wrangler pages project create heren11 --production-branch main
   ```

2. In Cloudflare, create an account API token with one permission: Account, Cloudflare Pages, Edit.
3. Save it as the repository secret `CLOUDFLARE_API_TOKEN`, and the account ID as the secret `CLOUDFLARE_ACCOUNT_ID`.
4. Set the repository variable `CLOUDFLARE_PAGES_PROJECT` to the project name, then run "Publish report archive" by hand.

To pause the Cloudflare deploy, delete the variable.

**Differences on Cloudflare.** Addresses that end in `.html` first redirect (308) to the same address without it. The old report addresses still work, with their `?query` and `#anchor`. To see the site as Cloudflare serves it, run `npx wrangler pages dev _site` after a build.

**Switch `heren11.nl` to Cloudflare (later).**

1. Compare the two sites, including a few addresses from `legacy-urls.txt`.
2. Remove the custom domain in the GitHub Pages settings, and add `heren11.nl` under Custom domains of the Cloudflare project. Check that its DNS record now points to the project.
3. Redirect `www.heren11.nl` to `heren11.nl` with a Cloudflare redirect rule. GitHub Pages does this today.
4. Remove the `deploy` job, the `upload-pages-artifact` step and the `pages` and `id-token` permissions from `pages.yml`. Replace "GitHub Pages" in `docs/report-guide.md`, `docs/weekly-run-prompt.md` and the weekly skill.

## Scheduled updates

GitHub can pause scheduled workflows after 60 days without activity in the repository. If the site stops updating in summer, enable "Sync Nevobo" again in the Actions tab.
