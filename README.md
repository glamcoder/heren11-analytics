# Nevobo championship intelligence

Spaarnestad HS11 · Heren 2e Klasse C · Regio West · 2026/27.

## For agents and contributors

Start with [`AGENTS.md`](AGENTS.md). Accepted decisions live in [`docs/decisions/`](docs/decisions/) ([ADR 0001](docs/decisions/0001-analytical-harness.md) controls where older instructions conflict); the collaboration protocol is [`docs/agent-collaboration.md`](docs/agent-collaboration.md). Work is tracked in GitHub issues under epic [#1](https://github.com/glamcoder/heren11-analytics/issues/1).

## Nightly data pipeline

`Sync Nevobo` is scheduled daily at 00:10 UTC plus extra Monday slots, but GitHub often starts runs hours late; dispatch it manually from Actions when needed. GitHub fetches and validates five official Nevobo RSS feeds and archives scoreboard logs; Python calculates deterministic league metrics. Each run publishes one atomic commit of inputs, analytics and `data/readiness.json`; a failed run commits nothing.

- `raw/*.xml`: archived RSS source evidence.
- `data/*.json`: lossless structural feed representations and normalized competition data.
- `data/overlay/`: scoreboard catalogue, per-game logs, latest log and archive coverage.
- `data/analytics/current.json`: current calculated metrics and fixture lists.
- `data/analytics/history/2026-27/`: reconstructed weekly snapshots, Monday-exclusive cutoff in Europe/Amsterdam.
- `data/readiness.json`: machine-readable freshness and readiness status (`scripts/readiness.py`).
- `scripts/sync.py`, `scripts/analyze.py`, `scripts/readiness.py`, `scripts/publish_sync.sh` and their regression tests: active pipeline.

`data/metadata.json` records last **content change**, not last successful fetch. Verify freshness from `data/readiness.json` (`ready`, `report_week`, `blocking`), not from Action logs; field semantics, publication model and the Monday procedure are in `docs/data-freshness.md`. Historical rankings have provisional tie ordering; challenge index is heuristic, not a calibrated probability. Never infer point-level patterns from missing scoreboard events.

## Weekly intelligence

ChatGPT is the report author and analyst. It retrieves pinned deterministic metrics, checks freshness, produces complete championship analysis and tactical recommendations, and publishes responsive HTML reports, with direct links and a Telegram-ready caption delivered in chat.

The repository archives text sources only:

```
reports/2026-27/YYYY-Www/
  metrics.json     # frozen weekly metrics, fixtures, source revision
  report.html      # authoritative self-contained interactive web report
  report.md        # full searchable analytical narrative
  metadata.json    # week, source revision, hashes, QA provenance
```

PDF generation is discontinued. No PDF renderer, PDF-specific pagination or report-rendering workflow is required. Preserve exact historical HTML, metrics and metadata; new reports are designed and inspected as responsive web pages.

The approved Week 50 report is the quality benchmark. Experimental report composers and duplicate acceptance archives were retired through ordinary commits; Git history was not rewritten. Historical PDF metadata is retained for provenance only; new delivery is web-only.

## Report archive website

`scripts/build_site.py` builds a static archive homepage, newest report first and grouped by season. Only complete archives with verified SHA-256 hashes and matching source revisions are published. Original report HTML files are preserved unchanged in Git; the deployed copies receive responsive screen styling and navigation; raw data, metrics, metadata and Markdown are not published as separate files. The generated site is a workflow artifact, not committed to main.

Preview locally from the repository root:

```sh
python3 scripts/build_site.py
python3 -m http.server 8000 --directory _site
```

To enable deployment, open Settings → Pages, select GitHub Actions as the publishing source, and create the repository Actions variable `PUBLISH_REPORTS=true` under Settings → Secrets and variables → Actions → Variables. Run Publish report archive once manually. Subsequent report and website changes automatically rebuild and deploy. Without the variable, builds run but deployment is skipped.

**Privacy:** The source repository is public. GitHub Pages reports and committed source artifacts are publicly accessible; robots exclusion is not access control. Do not commit raw footage, identifiable images, private player assessments or local working files; see docs/public-data-policy.md for what may and may not be public. The published report site is https://h11.glamcoder.org/; confirm deployments in Actions.


## Post-match reviews

The Monday intelligence agent also authors recording-backed match reviews when validated data is available. See `docs/match-review-contract.md`. Canonical sources live in `match-reviews/<season>/<Nevobo match ID>/` with `report.html`, `report.md`, `metrics.json` and `metadata.json`. Pages indexes and publishes only hash-verified HTML at `/matches/<season>/<id>/report.html`. Restricted evidence remains clearly labelled; the public recording exports remain team-level and independent accepted player evidence is supported; HS11 shirt-number publication consent is recorded in ADR 0002, and future recording assessments must include per-player analytics under `docs/player-analytics-standard.md`. New reports follow `docs/report-style-guide.md` and declare `<meta name="hs11-layout" content="responsive">`, so Pages adds only navigation (`site/report-nav.css`) instead of the legacy override layer. `scripts/score_flow_insights.py` derives runs, set starts, score-phase splits and service turns from a published match file, never bridging gaps and emitting rates only for eligible matches.

## Recording processors (ADR 0004)
Local/replaceable recording processors run the volleyball-match-analysis skill or implement the same data contract. They publish structured evidence and deterministic team/player/rotation data only. `scripts/analyze_recordings.py --bind-player-evidence <id>` generates `data/analytics/video/player-analysis/<id>.json` alongside team analytics; ordinary CI regeneration needs no video or report. ChatGPT reads these products independently and authors reports. See docs/decisions/0004-separate-processing-and-authoring.md.

## Versioned authoring skills

The scheduled ChatGPT task reads `.claude/skills/weekly-championship-intelligence/SKILL.md` and `.claude/skills/post-match-review/SKILL.md` at a pinned main revision. These are repository instructions, not executable GitHub Actions. Update them by normal reviewed commits; the scheduled task remains a small dispatcher. The archive homepage provides search and type/result/evidence filters without external services. Existing frozen report HTML is preserved; deployed copies have a mobile-friendly presentation layer.

## Local match recordings

### Local video filenames and discovery

Name new recordings `YYYYMMDD-Home Team Name-vs-Guest Team Name.mp4`, using the actual game date in Europe/Amsterdam and the official Nevobo home/guest team names (including squad number). For split recordings, suffix **every** part with `-part-1`, `-part-2`, etc. before `.mp4`; numbers are chronological, contiguous from 1, with no leading zero. Preserve spaces and punctuation; reserve `-vs-` and `-part-` as delimiters. Example: `20261211-Croonenburg HS 2-vs-Spaarnestad HS 11-part-1.mp4`. Do not use upload date or camera-side order.

From the repo root, run `python3 scripts/discover_videos.py "recordings/video/20261211-Croonenburg HS 2-vs-Spaarnestad HS 11-part-1.mp4"` to find sibling parts, or `python3 scripts/discover_videos.py --match-id 2017564` to discover a match recursively in the ignored local archive. Optional `--directory` chooses another local archive and `--normalized` chooses the pinned normalized snapshot. The tool matches date, home and away names against official results/fixtures (only case, Unicode composition and whitespace normalized); it deduplicates matching IDs, rejects ambiguous identities and mixed/duplicate/missing parts, and sorts numerically. A named part does not prove that the final part exists; check recording coverage visually. A fixture candidate does not prove a played result. Verify the match and footage independently before analytics/publication; refresh official data if necessary.

The tool is read-only and its path output is private. Do not commit filenames or local mappings. For new evidence use suggested IDs part1, part2, etc.; preserve already established video IDs and timestamps for existing evidence. Legacy filenames and non-MP4 sources remain supported by explicitly supplied files in confirmed order and independent match identity verification; do not silently fall back on ambiguous canonical names. Do not rename existing files or move them automatically. For a requested YouTube acquisition, retain the downloaded original and apply the convention to a verified local copy only if appropriate (never relabel a non-MP4 container as MP4).

Report authors publish through ordinary report PRs using the existing finalizer and CI; see [report publication](docs/report-publication.md). No dedicated archive publisher or required repository secret. Existing Pages deployment and Monday schedule remain unchanged.
