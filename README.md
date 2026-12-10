# Nevobo championship intelligence

Spaarnestad HS11 · Heren 2e Klasse C · Regio West · 2026/27.

## Nightly data pipeline

`Sync Nevobo` runs daily at 00:10 UTC (01:10 CET / 02:10 CEST), or manually from Actions. GitHub fetches and validates five official Nevobo RSS feeds and archives scoreboard logs; Python calculates deterministic league metrics. Unchanged data does not generate commits.

- `raw/*.xml`: archived RSS source evidence.
- `data/*.json`: lossless structural feed representations and normalized competition data.
- `data/overlay/`: scoreboard catalogue, per-game logs, latest log and archive coverage.
- `data/analytics/current.json`: current calculated metrics and fixture lists.
- `data/analytics/history/2026-27/`: reconstructed weekly snapshots, Monday-exclusive cutoff in Europe/Amsterdam.
- `scripts/sync.py`, `scripts/analyze.py` and their regression tests: active pipeline.

`data/metadata.json` records last **content change**, not last successful fetch. Use the newest successful Sync Nevobo action logs (`NEVOBO_CHECK`, `OVERLAY_CHECK`, `ANALYTICS_CHECK`) to verify freshness and coverage. Historical rankings have provisional tie ordering; challenge index is heuristic, not a calibrated probability. Never infer point-level patterns from missing scoreboard events.

## Weekly intelligence

ChatGPT is the report author and analyst. It retrieves pinned deterministic metrics, checks freshness, produces complete championship analysis and tactical recommendations, and generates a visually inspected PDF for delivery in chat.

The repository archives text sources only:

```
reports/2026-27/YYYY-Www/
  metrics.json     # frozen weekly metrics, fixtures, source revision
  report.html      # authoritative self-contained visual report
  report.md        # full searchable analytical narrative
  metadata.json    # week, source revision, hashes, rendering provenance
```

No PDF is committed. No report-rendering GitHub Actions workflow is needed. To recreate a PDF from an archived self-contained HTML file, use WeasyPrint locally:

```sh
python3 -m pip install weasyprint==68.0
weasyprint reports/2026-27/2026-W50/report.html /tmp/HS11-2026-W50.pdf
```

Install DejaVu Sans and platform WeasyPrint dependencies; rendering environments may differ in pagination. See report metadata for the recorded engine and font. Preserve the exact historical HTML and metrics; do not regenerate AI analysis to recreate an old report.

The approved Week 50 report is the quality benchmark. Experimental report composers and duplicate acceptance archives were retired through ordinary commits; Git history was not rewritten. PDFs delivered in chat are presentation artifacts, not repository source files.

## Report archive website

`scripts/build_site.py` builds a static archive homepage, newest report first and grouped by season. Only complete archives with verified SHA-256 hashes and matching source revisions are published. Original report HTML files are preserved unchanged in Git; the deployed copies receive responsive screen styling and navigation; raw data, metrics, metadata and Markdown are not published as separate files. The generated site is a workflow artifact, not committed to main.

Preview locally from the repository root:

```sh
python3 scripts/build_site.py
python3 -m http.server 8000 --directory _site
```

To enable deployment, open Settings → Pages, select GitHub Actions as the publishing source, and create the repository Actions variable `PUBLISH_REPORTS=true` under Settings → Secrets and variables → Actions → Variables. Run Publish report archive once manually. Subsequent report and website changes automatically rebuild and deploy. Without the variable, builds run but deployment is skipped.

**Privacy:** The source repository is public. GitHub Pages reports and committed source artifacts are publicly accessible; robots exclusion is not access control. Do not commit raw footage, identifiable images, private player assessments or local working files. The published report site is https://h11.glamcoder.org/; confirm deployments in Actions.


## Post-match reviews

The Monday intelligence agent also authors recording-backed match reviews when validated data is available. See `docs/match-review-contract.md`. Canonical sources live in `match-reviews/<season>/<Nevobo match ID>/` with `report.html`, `report.md`, `metrics.json` and `metadata.json`. Pages indexes and publishes only hash-verified HTML at `/matches/<season>/<id>/report.html`. Restricted evidence remains clearly labelled; public reviews are team-only until a separate player-data policy and contract are approved.

## Versioned authoring skills

The scheduled ChatGPT task reads `.claude/skills/weekly-championship-intelligence/SKILL.md` and `.claude/skills/post-match-review/SKILL.md` at a pinned main revision. These are repository instructions, not executable GitHub Actions. Update them by normal reviewed commits; the scheduled task remains a small dispatcher. The archive homepage provides search and type/result/evidence filters without external services. Existing frozen report HTML is preserved; deployed copies have a mobile-friendly presentation layer.
