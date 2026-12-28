# Weekly Authoring Run Prompt

Canonical execution procedure for scheduled and on-demand Spaarnestad HS 11 weekly championship intelligence and post-match review runs (`glamcoder/heren11-analytics`). Keep detailed analytical, schema, and layout rules in the referenced skills and docs rather than duplicating them here.

## Execution Procedure

The active week snapshot and bundle are retained on `main`. For a historical revision, recover the pinned input from Git or regenerate the requested league snapshot locally with `scripts/analyze.py --date YYYY-MM-DD`, respecting the original knowledge cutoff. Each authored archive is one JSON document with exactly three top-level objects, `editorial`, `metrics` and `metadata`.

1. **Pin `main` and load contracts:** Resolve the latest commit on `main`, pin all reads to that exact SHA, and follow:
   - `AGENTS.md`
   - `docs/data-contract.md`
   - `docs/report-guide.md`
   - `docs/public-data-policy.md`
   - `docs/hs11-rotation-reference.md`
   - `.claude/skills/weekly-championship-intelligence/SKILL.md`
   - `.claude/skills/post-match-review/SKILL.md`
   - `.claude/skills/pre-game-briefing/SKILL.md`
2. **Verify freshness & readiness:** Check `data/readiness.json`, `data/metadata.json`, `data/analytics/current.json`, `data/analytics/history/2026-27/<report_week>.json`, and `data/authoring/2026-27/<report_week>.json`.
   - Confirm matching `report_week`, Monday-exclusive `cutoff_exclusive` (`Europe/Amsterdam`), `ready: true`, zero league blockers, and current time `<= fresh_until` (6-hour Monday target from `last_successful_fetch_at`).
   - If stale, not ready, or if `fresh_until` expires mid-run: trigger `sync.yml` via `workflow_dispatch` (if supported), poll boundedly up to 60 minutes, and re-pin all reads and metadata to the refreshed `main` sync commit; otherwise stop, report the exact blocker, and link `https://github.com/glamcoder/heren11-analytics/actions/workflows/sync.yml`.
   - If only recording-specific blockers exist, proceed with verified league data and unaffected verified recordings while disclosing held matches.
3. **Audit recordings & author archives:**
   - Inspect all verified recordings eligible by the cutoff (`match_date < match_date_before`, `available_at <= knowledge_cutoff`), including updates to the `player_analysis` object in `data/<season>/matches/<id>/statistics.json` for backlog matches (contract upgrades or refreshed hashes). Author or update `reports/2026-27/matches/<id>.json` (`editorial` matching `schemas/match-editorial.schema.json`, `metrics`, `metadata`) per `post-match-review/SKILL.md`; reuse truly unchanged reviews. When comparing reviews, treat the legacy and current evidence paths for the same match as equivalent per the post-match skill. For `player_inputs_stale:<statistics path>`, keep the verified team analysis and withhold that match’s player and rotation claims. If any of the three player inputs changed after the pinned statistics were generated, wait for regeneration before using that player product, even if the previous bundle still looks ready.
   - Author `reports/2026-27/weeks/<report_week>.json` (`editorial` matching `schemas/weekly-editorial.schema.json`, `metrics`, `metadata`) per `weekly-championship-intelligence/SKILL.md`, `pre-game-briefing/SKILL.md`, and `docs/report-guide.md`.
   - Match the depth of the benchmark reports named in `docs/report-guide.md` section 4, including the season tables in `team_performance_blocks`. The site builds the coach tables, the match picture and the half-season page from data; do not write them.
   - Use exact deterministic figures from pinned JSON products; do not hand-compute rates or per-file SHA-256 hashes; obey `docs/public-data-policy.md` strictly.
4. **Validate, open one scoped PR, and publish:**
   - Open a single scoped branch and PR containing the weekly archive and any new/updated match reviews (running local `finalize_archive.py`, unit tests, website build and check (`npm ci --prefix website && npm run build --prefix website && python3 scripts/check_site.py`), `check_public_privacy.py`, and browser QA when shell/browser tools are available).
   - Confirm `Pull request validation` for the PR head (`ci.yml`) is green, merge into `main`, confirm that the `cloudflare` job of `pages.yml` succeeded, open and verify each direct live report page, and return direct live URLs (`https://team.heren11.nl/weeks/<yyyy>-w<ww>/`, `https://team.heren11.nl/matches/<id>/`) plus an EN/RU Telegram-ready caption (never post automatically). For a newly recorded match, also check that `https://team.heren11.nl/matches/<id>/poster/` exists and that `/coach/` lists the match; if not, report it. Report pages need sign-in: open them if you have access, and otherwise say that you confirmed the deploy but did not open the page.

---

## Scheduler Setup (for humans — not part of the run)

Paste this thin trigger once into ChatGPT's scheduled task or another scheduler so future workflow updates ship via git without editing the scheduler:

```text
Run the weekly Spaarnestad HS 11 championship intelligence and post-match review workflow for repository `glamcoder/heren11-analytics`.

Resolve the latest commit on `main`, pin all reads to that exact revision, read `docs/weekly-run-prompt.md` (and the docs and skills it references) at that SHA, and execute end to end.
```

### Optional Run Overrides

Append to the trigger only when running a non-standard pass:

- **Dry-run / pipeline verification test:** *"Treat this as an end-to-end dry-run test for `<YYYY-Www>` and `<match_id>` (`edition: "revised"`, `editorial_reason: "Pipeline authoring verification test"`). Open a DRAFT PR only — DO NOT merge into `main` and DO NOT deploy the website. Confirm `Pull request validation` passes on the draft PR head and report the PR URL + CI summary."*
- **Explicit editorial revision:** Specify target archive(s), `edition: "revised"`, `editorial_reason`, and whether to merge/deploy after green CI.
