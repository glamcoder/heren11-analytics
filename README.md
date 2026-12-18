# Nevobo championship intelligence

Spaarnestad HS11 · Heren 2e Klasse C · Regio West · 2026/27.

Start with [`AGENTS.md`](AGENTS.md) and [`docs/decisions/README.md`](docs/decisions/README.md).

## Nightly & recording data pipelines

- **Sync Nevobo** ([`.github/workflows/sync.yml`](.github/workflows/sync.yml)): Scheduled daily at 00:10 UTC plus extra Monday slots (and manual `workflow_dispatch`). Fetches and validates five official Nevobo RSS feeds and scoreboard API logs (`scripts/sync.py`), fetches public-safe HS11 match rosters from the Nevobo DWF (`scripts/dwf_rosters.py`, secrets `DWF_USERNAME`/`DWF_PASSWORD`, non-blocking), then runs `scripts/regenerate.py --mode sync` to update `data/analytics/`, `data/readiness.json`, and `data/authoring/`. Commits when data changes, on Mondays, or on manual dispatch (skipping no-op non-Monday heartbeats).
- **Analyze recordings** ([`.github/workflows/recordings.yml`](.github/workflows/recordings.yml)): Runs `scripts/regenerate.py --mode recordings` whenever accepted exports or recording scripts change on `main`, updating `data/analytics/video/`, `data/readiness.json`, and `data/authoring/`.
- **Freshness:** `data/metadata.json` records `last_changed_at` (content change). Verify retrieval freshness from `data/readiness.json` (`ready`, `report_week`, `fresh_until`, `blocking`). See [`docs/data-contract.md`](docs/data-contract.md).

## Weekly reports, match reviews & website

ChatGPT independently consumes pinned deterministic outputs (`data/readiness.json`, `data/authoring/`, `data/analytics/`) and authors bilingual EN/RU web reports (see [`docs/report-guide.md`](docs/report-guide.md)):

```text
reports/2026-27/YYYY-Www/
  report.html      # authoritative self-contained interactive web report
  metrics.json     # frozen weekly metrics + source_revision
  metadata.json    # week, edition, source_revision, knowledge_cutoff, generated_at, authoring_skill_revision, qa
  report.md        # optional narrative Markdown (present in historical editions)

match-reviews/2026-27/<Nevobo match ID>/
  report.html      # standalone bilingual match review
  metrics.json     # exact match analytics + source_revision + recording_sha256 + optional player_analysis
  metadata.json    # match_id, source_revision, recording_sha256, publication_scope, edition, evidence_cutoff, ...
```

- **Single-pass PR validation** ([`.github/workflows/ci.yml`](.github/workflows/ci.yml)): Runs `finalize_archive.py --check-pr`, unit tests, `finalize_archive.py --check --all`, `build_site.py`, and `check_public_privacy.py --rev HEAD`.
- **Website** ([`.github/workflows/pages.yml`](.github/workflows/pages.yml)): `scripts/build_site.py` builds the static archive homepage into `_site/` (deployed to `https://h11.glamcoder.org/` when `PUBLISH_REPORTS=true`).

Preview locally from the repo root:

```sh
python3 scripts/build_site.py
python3 -m http.server 8000 --directory _site
```

## Local video discovery & processing (ADR 0004)

Local recording processors follow [`.agents/skills/volleyball-match-analysis/SKILL.md`](.agents/skills/volleyball-match-analysis/SKILL.md) (symlinked at `.claude/skills/volleyball-match-analysis`) and [`docs/data-contract.md`](docs/data-contract.md):

- Name new recordings `YYYYMMDD-Home Team Name-vs-Guest Team Name.mp4` (suffix split parts `-part-1`, `-part-2`, ...).
- Discover sibling parts or match directories locally via `python3 scripts/discover_videos.py --match-id <id>`.
- Keep raw footage (`recordings/video/`) and working files (`recordings/work/`) local and gitignored; commit only sanitized exports and deterministic data products.

**Privacy:** This repository and its GitHub Pages site are public. Never commit player names, name-to-number mappings, health notes, raw footage, or identifiable images. See [`docs/public-data-policy.md`](docs/public-data-policy.md).
