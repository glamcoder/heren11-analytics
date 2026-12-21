# ADR 0005 — Match-centered data and document archives

**Status:** Accepted, 20 December 2026.

## Decision

Co-locate public-safe accepted match evidence, roster and deterministic statistics in `data/<season>/matches/<nevobo_match_id>/`. Consolidate team and optional player products into `statistics.json` with `team` and `player_analysis` objects (the latter may be `null`). Retain the league inputs, overlay logs and aggregate products. Generate the active weekly history snapshot and authoring bundle, with historical data recoverable from Git and reconstruction commands.

Store a weekly edition in `reports/<season>/weeks/<week>.json` and a match edition in `reports/<season>/matches/<id>.json`, each containing `editorial`, `metrics` and `metadata`. Render the static website through Astro with the deterministic Python charts and editorial renderers. Deploy automatically after successful sync/recording workflows and report changes. Keep the existing public report URL paths on `https://heren11.nl/`.

The public privacy boundary, analytical eligibility, source hierarchy, edition revision guards and separation of processing and independent authoring remain in force. This ADR supersedes the storage-path references in ADR 0004 and earlier ADRs. Historical report HTML, Markdown and pinned source documents remain available through their original Git revisions, including the migration base commit `cc3f0c47bb6831107afa259d411242457157575b`.
