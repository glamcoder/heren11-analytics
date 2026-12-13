# Authoring bundle

A deterministic, precomputed file of recording evidence for one report week, for authors that can read the repository but cannot run code (the scheduled ChatGPT run reads it through the connector). It contains no calculation of its own: `scripts/authoring_bundle.py` calls `recording_aggregate.aggregate()`, `known_at()`, `usable_ids()` and `score_flow_insights.insights()` in-process and copies their results. Values must be quoted from the bundle, never recomputed or adjusted by hand. Independent match-specific individual and rotation products are read separately from data/analytics/video/player-analysis/<id>.json at the same pinned revision (ADR 0004); no report archive is required. Check match source hashes, reconciliation and the product's last-change commit date against the reporting cutoff. Historical archived metrics are historical evidence, not a substitute for a stale current product.

## Path and lifecycle

`data/authoring/<season>/<YYYY-Www>.json` (`data/authoring/README.md` is a tracked pointer so the directory pathspec always matches; it is not a bundle), for example `data/authoring/2026-27/2026-W50.json`. The week and its exclusive Monday bound are the readiness `report_week` and `snapshot.cutoff_exclusive`.

`sync.yml` and `recordings.yml` generate it right after `readiness.py`, run `--check-latest`, and publish it in the same atomic commit as the evidence it summarises (`data/authoring` is in `PUBLISH_ADD_PATHS` and the generator is part of `PUBLISH_RECOMPUTE_CMD`, so a retry on a moved tip regenerates it and runs `--check-latest` again; `scripts/publish_recording.sh` regenerates it too). A bundle therefore always describes the commit that contains it. It never records its own commit hash; the revision a consumer pinned is the revision of the bundle.

Failure policy: when `data/readiness.json` has no existing league snapshot, or its parameters are unusable (snapshot cutoff not a Monday, week mismatch), the generator prints `AUTHORING_BUNDLE_SKIPPED <reason>`, writes nothing and exits 0, so a not-ready week never breaks the sync. A missing or malformed `readiness.json`, a malformed input that the tools cannot isolate, or inputs changing mid-run are internal errors: exit 2, the run fails before publishing. Individual malformed match files are not errors; they are excluded with `match_file_malformed`.

## Fields

| Field | Meaning |
|---|---|
| `schema_version`, `kind` | `"1.0"`, `"hs11_authoring_bundle"` |
| `season`, `report_week` | e.g. `2026-27`, `2026-W50` |
| `match_date_before` | exclusive Amsterdam Monday bound on `match_date` |
| `knowledge_cutoff` | the instant used to filter `available_at` (offset-aware) |
| `cutoff_basis` | `publication_snapshot` (pipeline: the readiness `checked_at` of the same publication) or `explicit` (on demand `--cutoff`) |
| `fetched_at` | league fetch time copied from readiness `last_successful_fetch_at` (may be null) |
| `latest_published_available_at` | maximum `available_at` over all parseable published match files; null when none or blocked |
| `recording` | `{status: "ok"\|"blocked", blocking: [...]}`; blocking lists the readiness recording codes (isolated reconciliation attention is advisory) (`recording_reconciliation_attention`, `recording_reconciliation_unavailable`, `artifact_*:data/analytics/video/...`) |
| `readiness` | reference to `data/readiness.json`: `sha256`, `ready`, `report_week`, `checked_at`, `fresh_until`, `source_revision`, `blocking`, `warnings`, snapshot `path` and `cutoff_exclusive` |
| `league` | `{current, snapshot}` each `{path, sha256}` (or null) for `data/analytics/current.json` and the week's league snapshot |
| `aggregate` | output of `recording_aggregate.aggregate()` at (`knowledge_cutoff`, `match_date_before`, `season`): pooled rates, `contributing`, `excluded` with reasons. The snapshot-dependent fields `dirty`, `snapshot` and `source_revision` are removed; its `inputs` paths are repo-relative. Omitted when blocked |
| `match_insights` | `{match_id: {match_date, available_at, analytical_eligibility, rate_eligible, insights}}` for every match that is verified, not quarantined, with `available_at <= knowledge_cutoff` and `match_date < match_date_before`. `insights` is the `score_flow_insights` output. Restricted matches are included as score flow only (`rate_eligible` false, no rates). Omitted when blocked |
| `excluded` | `{match_id: [reasons]}` for every other match of the season: `known_at` reasons, `reconciliation_not_verified_or_quarantined`, `match_file_malformed`. Omitted when blocked |
| `inputs` | `{path, sha256}` of every file read, repo-relative and sorted |
| `tools` | `{path, sha256}` of `authoring_bundle.py`, `recording_aggregate.py`, `score_flow_insights.py`, `analyze_recordings.py` (content hashes) |
| `consumer_notes` | short static reminders of the rules below |

## Cutoff semantics

Each match obeys its own `available_at`, so an older backlog match published after its match week appears only in bundles whose cutoff is at or after that time. A precomputed cutoff never looks live: `knowledge_cutoff` is the explicit instant, not "now". If a report has a later knowledge cutoff than the bundle, the bundle is still valid for it only when both hold at the pinned revision: every `inputs` hash is unchanged, and `latest_published_available_at` is at or before `knowledge_cutoff` (so no recording the later cutoff would admit is missing). Otherwise regenerate (below) or use the league-only fallback.

## Verification by a consumer without a shell

1. Pin one commit (the pinned main revision). Read `data/readiness.json` and the bundle at that same commit.
2. The bundle's `readiness` block must agree with the file: `report_week`, `checked_at`, `fresh_until` and `source_revision` equal. A connector cannot hash files, so compare these fields rather than `readiness.sha256`.
3. The bundle's `report_week` must be the week being authored and `match_date_before` the exclusive Monday bound.
4. Cutoff: all of (a) the report's knowledge cutoff is at or after the bundle's `knowledge_cutoff`, and (b) `latest_published_available_at` is at or before the bundle's `knowledge_cutoff` (every published recording was knowable at the bundle cutoff, so nothing the report may know is missing), and (c) the history check in step 6 passes. Otherwise the bundle is unusable for that report: request an on-demand bundle at the report's cutoff from an agent with repository access.
5. `recording.status` must be `ok` to use `aggregate` and `match_insights`. A recording_reconciliation_attention warning does not block the bundle: only held matches are excluded, and unaffected verified evidence remains usable. If `blocked`, write league-only content from `data/analytics/` and say recording evidence is unavailable; never substitute older values.
6. Inputs unchanged: for each path in `inputs` and each path in `tools` (so a changed analytical tool is detected before the bundle is regenerated), the most recent commit touching it at the pinned commit (commits API with a path filter) must be the commit that last touched the bundle file, or one of its ancestors. The pipeline commits the bundle atomically with the evidence it summarises, so no input may have changed after the latest commit touching the bundle. List `data/analytics/video/matches/` as well: a match file not in `inputs` means the bundle is not for this revision.
7. Restricted matches are score-flow only and are never pooled.

Residual limit: the connector cannot recompute hashes. Step 6 detects a changed or added input by history, not by content, and trusts that the publishing commit passed `--check-latest` (the pipeline runs it on every publication, including retries). A bundle hand-edited in a normal commit would not be detected through the connector.

## Regenerating locally

```sh
python3 scripts/authoring_bundle.py --from-readiness     # parameters from data/readiness.json (what CI runs)
python3 scripts/authoring_bundle.py --check-latest       # exit 0 current, 1 stale or parameters differ from readiness, 2 error
python3 scripts/authoring_bundle.py --check data/authoring/2026-27/2026-W50.json
```

`--check` regenerates from the bundle's own recorded parameters against the working tree and compares bytes; on a mismatch it names the changed inputs, tools or fields (exit 1).

## On-demand historical bundles

An agent with repository access can build a bundle for an earlier cutoff (for example to reproduce a past week):

```sh
python3 scripts/authoring_bundle.py --season 2026-27 --report-week 2026-W49 \
  --match-date-before 2026-11-30 --cutoff 2026-12-02T09:00:00+01:00 --out /tmp/w49.json
```

The cutoff must carry a UTC offset, and `match_date_before` must be the Monday that starts the stated `report_week`. The bundle is labelled `cutoff_basis: "explicit"`. Exact reproduction of a past publication needs the evidence at that publication's revision (check that revision out first); a bundle built on a later tree reflects later corrections. The readiness block always reflects the current working tree.

## Mixed evidence after a direct push

The bundle is atomic with the evidence only when published by the pipeline. A direct push of `recordings/matches/**` leaves the bundle and `data/readiness.json` older than the sources until `recordings.yml` regenerates them. `authoring_bundle.py --check` detects stale recording sources live (the check fails, and a regeneration is `recording.status: blocked`). A connector consumer checks the same with the commits API: the bundle file readiness points at (`data/authoring/<season>/<report_week>.json`, never the directory) must have been last changed on a commit whose `recordings/matches` tree equals the tree at the pinned revision; otherwise the bundle is not for this revision, so use league-only content. Git-side equivalent: `python3 scripts/check_publication_atomicity.py --rev <pinned commit>` (`non_atomic_recording_publication` on failure). See `docs/data-freshness.md`.

## Scorecard fallback for incomplete video sets (#78)
Use the existing score_flow_insights output (authoring bundle match_insights.<id>.insights.sets[].scorecard) whenever a set has incomplete verified video score coverage and a full linked, hash-verified scorecard event history. This is a separate observational display timeline, not a reconstruction of actual rallies. Prefer complete verified video; otherwise show the whole scorecard event trace as the primary scoring-movement view, retaining the video chart and its gaps separately. Include scorecard endpoint, accepted chronological reference and official Nevobo result separately; disclose mismatches and corrections in both languages. Never discard a usable board history merely because its endpoint differs from Nevobo. Label event indices as events, not rallies, and scorecard timestamps as board-relative, not clip times. Use displayed leads/deficits and correction-resolved recorded scoring runs only as scorecard observations, not verified rally counts or technical causes; unresolved corrections suppress run claims. Never splice a scorecard trace into the video ledger, infer servers/rotations or individual actions from it, or change team/season-rate eligibility. If unavailable, retain the partial video view and official reference. In the shared report kit attach the exact derived `scorecard` object to a copy of the corresponding set object before calling `add_flow_overview` and `add_flow_chart`: the overview uses the full event trace with a distinct source label and the detailed chart includes the event table and original video gaps. Connector-only authors render equivalent source-labelled charts and bilingual tables from the precomputed bundle, including corrections and exact denominators; do not hand-reconstruct points. Weekly/pre-game analysis must use these observations where relevant, including the won sets, not just incomplete video samples. Raw scorecard input hashes are bound into bundle inputs; verify the bundle at pinned main and respect cutoffs. No historical archive is silently rewritten.
