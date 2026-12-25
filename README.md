# Nevobo championship intelligence

Spaarnestad HS11 · Heren 2e Klasse C · Regio West · 2026/27.

Start with [`AGENTS.md`](AGENTS.md) and [`docs/decisions/README.md`](docs/decisions/README.md).

## Nightly & recording data pipelines

- **Sync Nevobo** ([`.github/workflows/sync.yml`](.github/workflows/sync.yml)): Scheduled daily at 00:10 UTC plus extra Monday slots (and manual `workflow_dispatch`). Fetches and validates five official Nevobo RSS feeds and scoreboard API logs (`scripts/sync.py`), fetches public-safe HS11 match rosters from the Nevobo DWF (`scripts/dwf_rosters.py`, secrets `DWF_USERNAME`/`DWF_PASSWORD`, non-blocking), then runs `scripts/regenerate.py --mode sync` to update `data/analytics/`, `data/readiness.json`, and `data/authoring/`. Commits when data changes, on Mondays, or on manual dispatch (skipping no-op non-Monday heartbeats).
- **Analyze recordings** ([`.github/workflows/recordings.yml`](.github/workflows/recordings.yml)): Runs `scripts/regenerate.py --mode recordings` whenever accepted exports or recording scripts change on `main`, updating the per-match statistics, `data/analytics/video/`, `data/readiness.json`, and the active `data/authoring/` bundle.
- **Freshness:** `data/metadata.json` records `last_changed_at` (content change). Verify retrieval freshness from `data/readiness.json` (`ready`, `report_week`, `fresh_until`, `blocking`). See [`docs/data-contract.md`](docs/data-contract.md).

## Weekly reports, match reviews & website

ChatGPT independently consumes pinned deterministic outputs (`data/readiness.json`, `data/authoring/`, `data/analytics/`) and authors bilingual EN/RU web reports (see [`docs/report-guide.md`](docs/report-guide.md)):

```text
reports/2026-27/weeks/YYYY-Www.json
reports/2026-27/matches/<Nevobo match ID>.json
```

Each document contains `editorial` (bilingual structured report), `metrics` (frozen pinned evidence), and `metadata` (edition, cutoff, source and authoring revisions, QA). Historical HTML and Markdown are retained in Git history. Match inputs and derived products are co-located under `data/<season>/matches/<id>/` as specified in the data contract.

- **Single-pass PR validation** ([`.github/workflows/ci.yml`](.github/workflows/ci.yml)) runs the archive revision guard, unit tests, `finalize_archive.py --check --all`, the website build, the site check and public privacy scan.
- **Website** ([`.github/workflows/pages.yml`](.github/workflows/pages.yml)) runs the same build and site check and deploys two sites, the public [heren11.nl](https://heren11.nl/) and the team site [team.heren11.nl](https://team.heren11.nl/) behind sign-in, following successful sync and recording workflows and report changes on `main`. If anything fails, the live sites stay as they are. A push with new recordings waits for "Analyze recordings", so old statistics are never published. `heren11.nl` is on GitHub Pages, `team.heren11.nl` on Cloudflare Pages ([hosting](website/README.md#hosting)). How the site is made: [`website/README.md`](website/README.md). Publication is complete after the deployment succeeds and the direct live report pages have been checked.

Preview locally from the repo root.

```sh
npm ci --prefix website
npm run build --prefix website
python3 scripts/check_site.py
python3 -m http.server 8000 --directory _site          # team site
python3 -m http.server 8001 --directory _site_public   # public site
```

## Local video discovery & processing (ADR 0004)

Local recording processors follow [`.agents/skills/volleyball-match-analysis/SKILL.md`](.agents/skills/volleyball-match-analysis/SKILL.md) (symlinked at `.claude/skills/volleyball-match-analysis`) and [`docs/data-contract.md`](docs/data-contract.md):

- Name new recordings `YYYYMMDD-Home Team Name-vs-Guest Team Name.mp4` (suffix split parts `-part-1`, `-part-2`, ...).
- Discover sibling parts or match directories locally via `python3 scripts/discover_videos.py --match-id <id>`.
- Keep raw footage (`recordings/video/`) and working files (`recordings/work/`) local and gitignored; commit only sanitized exports and deterministic data products.

**Privacy:** This repository and its website are public. Never commit player names, name-to-number mappings, health notes, raw footage, or identifiable images. See [`docs/public-data-policy.md`](docs/public-data-policy.md).
