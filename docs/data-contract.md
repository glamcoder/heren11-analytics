# Data Contract

Authoritative contract for Nevobo league sync, match recordings, player/rotation evidence, reconciliation, freshness, and precomputed authoring bundles.

## 1. Sources & Authority

| Source | Role | Stored at |
|---|---|---|
| Nevobo RSS | Authoritative for official results, set scores, competition points, standings, and fixtures. | `raw/*.xml`, `data/normalized.json`, `data/analytics/` |
| Scoreboard API & video overlay | **One** observational source (same app); never independent confirmation of each other. | `data/overlay/game-<id>.json` |
| Scoreboard message log | The same scoreboard app, as the messages it posted during the match. Use it when the API kept only the set scores (`history: "none"`). Move its clock to the video, read the on-screen board after every award, and say in `review_notes` that the log was the source. | `recordings/video/*_LOG.txt` (local) |
| Recording export | Analyst-accepted team-level evidence and rally timeline. | `data/<season>/matches/<id>/` |
| Player & rotation evidence | Analyst-accepted HS11 shirt-number actions and rotation anchors. | `data/<season>/matches/<id>/` |
| Nevobo DWF match form | Authoritative for who was on each team's official match form (shirt numbers, libero, captain). **Not** a score source: DWF scoresheets are usually filled in after the match. | `data/<season>/matches/<id>/roster.json` |

Never edit official scores, fabricate rallies, or bridge gaps. Keep raw footage (`recordings/video/`), working files (`recordings/work/`), `team-profile.local.md`, and `.private/` strictly local and gitignored.

## 2. Local Video Discovery & Filenames

- Name new recordings `YYYYMMDD-Home Team Name-vs-Guest Team Name.mp4` (Europe/Amsterdam game date, official Nevobo team names with squad number). For split parts, suffix **every** part with `-part-1`, `-part-2`, etc. (contiguous from 1, no leading zero).
- Discover parts from repo root (read-only; never commit local paths):
  ```sh
  python3 scripts/discover_videos.py "recordings/video/20261211-Croonenburg HS 2-vs-Spaarnestad HS 11-part-1.mp4"
  python3 scripts/discover_videos.py --match-id 2017564
  ```

## 3. Match Data Directory (`data/<season>/matches/<id>/`)

Each directory is identified by the season and Nevobo match ID. Files exist only when their outputs or evidence are available.

| File | Role |
|---|---|
| `manifest.json`, `rallies.csv`, `observations.json` | Accepted team recording export |
| `player-actions.json`, `anchors.json` | Accepted player and rotation evidence |
| `roster.json` | Public-safe DWF match roster |
| `ai-tags.jsonl` | Proposed tags for manual review |
| `published-tags.json` | Which video-tagger tags the published rallies and line-ups include |
| `team-sheet.json` | Line-ups, substitutions and camera corner, as told by the team |
| `statistics.json` | Deterministic verified analytics (`team`, optional analysis in `player_analysis` or `null`, and `player_inputs` fingerprints) |

The `team` and `player_analysis` objects retain their analytical shapes, evidence hashes, and eligibility flags. Historical pins before the migration retain their original paths in Git. Team and player evidence validation can materialize those older layouts internally.

### Team recording export

Public exports contain `manifest.json`, `rallies.csv`, and `observations.json` (no player names, shirt numbers, opponent identifiers, or private notes).

- **`manifest.json` (schema v1.2):** `schema_version`, `season`, `nevobo_match_id`, `overlay_game_id` (int or null), `match_date` (`YYYY-MM-DD`), `team` (`"Spaarnestad HS 11"`), `opponent`, `official_set_scores` (`[[us, them], ...]`), `available_at` (ISO 8601 with offset — actual availability, never backdated), `status` (`"finalized"`), `approved_for_publication` (`true` when accepted), `analytical_eligibility` (`{"score_flow": true, "season_rate_aggregation": bool, "technical_observations": bool, "reason": "..."}`), `videos` (`[{"video_id": "part1", "duration_seconds": ...}]`), optional `youtube_url` (public `https://` YouTube URL of the match's live stream or uploaded recording — public game metadata, validated on `--check`; omit when unavailable), `sha256` (`{"rallies.csv": ..., "observations.json": ...}`).
- **`rallies.csv` (`FIELDS_V11`):**
  `set,rally,video_id,t_serve,t_end,score_us_before,score_them_before,score_us_after,score_them_after,serving,serving_source,winner,outcome,actor,score_confidence,outcome_confidence,timing_confidence,visibility,review_status,t_score_change,phase,phase_confidence`
  - `rally` is the **1-based absolute rally index** (`sum` of post-point scores). Timestamps are seconds relative to `video_id`.
  - `serving`: `us`/`them`/`unknown`; `serving_source`: `observed`/`inferred`/`unknown` (infer only across contiguous rows, never across gaps).
  - `outcome`: `ace`/`kill`/`block`/`serve_error`/`reception_error`/`attack_error`/`ball_handling`/`net_fault`/`line_fault`/`rotation_fault`/`other_error`/`unknown`.
  - `phase`: `serve`/`reception`/`first_attack`/`transition`/`unknown`. Do not classify outcomes or phases on `score_only` or unreviewed rows.
- **`observations.json`:** JSON array of `{id, category, finding, confidence ("high"/"medium"/"low"), evidence: [{"set": int, "rally": int}], recommendation}`.
- **Restricted matches (`season_rate_aggregation: false`):** Match-level and set-level performance rates (`sideout`, `breakpoint`, `late`, `close_late`, `next_sideout_after_lost_serve`) are `null`; raw subset diagnostics live under `observed_subset_rates` and must never enter public rate comparisons or pooled season aggregates. If `technical_observations` is `false`, restrict scouting to confirmed score-flow and checkpoints only.

## 4. Reconciliation & Chronological Exception

`scripts/analyze_recordings.py` validates every finalized export against `data/normalized.json` and `data/overlay/game-<id>.json` and regenerates per-match `statistics.json` along with `data/analytics/video/{current,coverage,opponents,reconciliation}.json`:

- **States in `reconciliation.json`:**
  - `verified`: export valid, official scores match manifest, and overlay agrees, is unlinked/absent (when not linked), or has a valid covering decision / `season_rate_aggregation=false`. Published as `statistics.json.team`.
  - `pending_review`: source drift or uncovered conflict (`official_changed`, `official_missing`, `overlay_conflict`, `overlay_identity_mismatch`, `overlay_malformed`, `decision_stale`, `overlay_missing`). Excluded from verified statistics and listed in `blocking`.
  - `invalid`: validation failure (`export_invalid`). Excluded from verified statistics and listed in `blocking`.
- **Overlay normalization:** Trailing `[0, 0]` unplayed overlay sets beyond official set count are ignored and recorded in `overlay_notes`.
- **Overlay conflict decisions:** Manifest `reconciliation_decisions` entries contain `{kind: "overlay_conflict", overlay_sha256, rallies_sha256, official_set_scores, decision: "restrict_rates"|"retain_eligibility", reason}`. Binding any changed input clears the decision (`decision_stale`).
- **Reviewed chronological exception (`observed_chronology`):** Optional manifest field `{set_scores, overlay_sha256, rallies_sha256, reason}` when footage proves a different chronological set order/totals with the same match winner and set count. Official Nevobo totals remain authoritative for league standings; analytics expose `observed_set_scores` and per-set `observed_score` for chronological score flow, denominators, and player/rotation calculations.

Validate locally before committing:
```sh
python3 scripts/analyze_recordings.py --check recordings/work/<id>/export
```

## 5. Player Action & Rotation Evidence (`data/<season>/matches/<id>/`)

HS11 individual and rotation analytics (`statistics.json.player_analysis`) are optional per match. Invalid or missing sidecars leave that section `null` without blocking team analytics. The sibling `player_inputs` records SHA-256 hashes of `player-actions.json`, `anchors.json` and `roster.json`, with `null` for each absent file. Keep these fingerprints out of report metrics. A `player_inputs_stale:<statistics path>` blocker withholds only that match’s player and rotation analysis until regeneration. The verified IDs in reconciliation must exactly match the published statistics. A missing or extra product blocks the recording bundle until the indexes agree.

- **`player-actions.json` (schema `"1.0"`):**
  - Root: `season`, `match_id`, `team` (`"Spaarnestad HS 11"`), `schema_version`, `source_sha256` (`match.json`, `manifest.json`, `rallies.csv`), `participants` (observed HS11 shirt numbers `0..999`; must be a subset of the DWF roster when `data/<season>/matches/<id>/roster.json` exists, section 5a), `participants_complete` (bool), `rallies`, `replay_windows`. Optional `positions_by_set` (`{"<set>": {"<shirt>": "setter"|"outside"|"middle"|"opposite"|"libero"}}`): who played where in each set, because a player can change position between sets. Older files have `positions` instead (`{"<shirt>": ...}`, one position for the whole match); a file never has both. In `statistics.json` a player has `positions_by_set`, and `position` when it was the same in every known set.
  - Per-rally: `set`, `rally`, `review` (`not_reviewed`/`partial`/`complete`), `coverage` (all 6 skills: `serve`, `reception`, `attack`, `set`, `block`, `dig`), `actions`, `on_court` (null or `{players: [6 distinct ints], video_id, time, observation, confidence}`).
  - Per-action: `contact` (1-based), `side` (`us`/`them`), `skill`, `actor` (int shirt number or null), `outcome` (null if unknown), `video_id`, `time`, `visibility` (`full`/`partial`), `observation` (`observed`/`inferred`), `confidence` (`high`/`medium`/`low`/`unknown`), plus optional `attack_phase` (`first`/`transition`/null), `target_zone` (1–6/null), `set_destination` (int/null).
  - **Optional contact details.** An absent field means "not recorded", never "no", and nothing requires one. `scripts/rally_details.py` holds the vocabulary.
    - `serve`: `serve_type` (`float`/`force`), `miss` (`net`/`out`, only with `error`). `target_zone` is a zone of the receiving team.
    - `reception`: `overpass` (`true`: the ball went straight back over the net).
    - `attack`: `attack_type` (`spike`/`tip`/`setter_dump`/`free_ball`), `attack_from` (`left`/`middle`/`right`/`back`, from the attacking team's own side), `touches` (1–3, a block touch does not count), `miss` (only with `error`), `undefended` (`true`, only with `kill`: nobody went for the ball).
    - `dig`: `cover` (`true`: the ball came back from a block on our own attack).
    - any: `tagged`, set by the video tagger only: `new` (the contact exists because of a tag) or `filled` (a tag completed or confirmed a contact that was already there).
  - Counts of these values are in `statistics.json` under each player's skill `context` (`types`, `from`, `touches`, `misses`, `covers`), only where something was recorded. Compare them with the number of contacts before you call one a share.
  - **Outcome rubric:** `serve` (`ace`, `error`, `in_play`), `reception` (`positive`, `difficult`, `error`), `attack` (`kill`, `error`, `blocked_terminal`, `continued`), `set` (`playable`, `limited`, `error`), `block` (`point`, `touch`, `error`, `no_touch`), `dig` (`controlled`, `difficult`, `error`). After a `kill`, the other team's `block` (`touch`, `no_touch`, null) and `dig` (`error`, null) may follow: a defence that did not stop the ball. A `positive` reception goes towards the setter's place at the net, between zones 2 and 3; it need not reach the setter's hands.
  - **Eligibility:** Only directly `observed` `high`/`medium` confidence contacts in complete skill-rallies enter skill rate denominators. `technical_observations=true` enables individual skill rates even on team-restricted matches; on-court score associations remain suppressed when `season_rate_aggregation=false`.
- **`anchors.json` (schema `"pilot-0.2"`):** `{schema_version, match_id, source_sha256: {rallies.csv, match.json}, sets: {"1": {first_server, start_rotation, checkpoints}}}` using HS11 rotations `R1`–`R6` (`docs/hs11-rotation-reference.md`). Serving/rotation contradictions void that set's rotation rates.
- **Manual tagging:** [`docs/video-tagger.md`](video-tagger.md) produces both files (plus tagged `rallies.csv` columns) as a candidate in `recordings/work/<id>/tagging/candidate/` for the commands below.
- **Commands:**
  ```sh
  python3 .agents/skills/volleyball-match-analysis/scripts/export_helper.py validate recordings/work/<id>
  python3 .agents/skills/volleyball-match-analysis/scripts/export_helper.py install recordings/work/<id>
  python3 scripts/player_analytics.py --candidate --bind --actions ... --rallies ... --manifest ... --match ...
  python3 scripts/rotation_pilot.py --bind --rallies ... --anchors ... --match-json ... --out ...
  python3 scripts/analyze_recordings.py --bind-player-evidence <match_id>
  ```

## 5b. AI Pre-tags (`data/<season>/matches/<id>/ai-tags.jsonl`)

Proposed tags from the video-analysis skill for the video tagger (`.agents/skills/volleyball-match-analysis/references/ai-pretag.md`). One JSON object per line, in the tagger's `rally` or `lineup` event shape, plus `source: "ai"`, `confidence` (`high` or `low`), `doubts` (`[{field, note}]`, required for `low`; notes up to 300 characters, shirt numbers only, no names), and optional `model` and `details` (section 5e). The last line for a rally or set wins. A rally with no line is untagged.

They are not published evidence. They enter `rallies.csv`, `player-actions.json`, and `anchors.json` only through the tagger's compile: a human tag wins, and where there is none the AI's rally tag counts. A `low` one counts provisionally (owner's decision, 28 December 2026): it is published like a `high` one, with `outcome_confidence` `medium`, and the tagger keeps asking a person to check it. A `low` line-up waits for a human. `scripts/tag_compile.py` (`validate_ai_event`, `load_ai_state`, `effective_state`) is the reference. `ai_tags.py validate` also checks the roster and that each outcome fits who served and won.

## 5c. Team Sheet (`data/<season>/matches/<id>/team-sheet.json`)

What the team tells us about a match, before its analysis (`team_sheet.py save`) or in the tagger (sent with the tags): per set the six by zone, setter, libero and the players they replace, first server, substitutions with their score, and the camera corner; per match the shirt colours. Shirt numbers only, no names and no free text. `scripts/team_sheet.py` (`questions`, `save`, `show`, `check`) is the reference; the field list is in the skill's `references/extraction-schemas.md` §7.

- With the score log it gives the on-court six, server, rotation and usual passers for every rally up to the first gap in the log (`team_sheet.states`). It never bridges a gap and never changes a score or who served.
- It is told, not observed. On compile a set's line-up becomes an `anchors.json` entry with source `derived` and basis `verified_lineup`. It never fills `on_court` or player actions on its own.
- A line-up entered by a person in the tagger replaces the sheet's for that set, and the sheet's comes before an AI one. An invalid sheet is reported (`sheet_error`) and ignored; it never blocks tags.

## 5d. Published Tags (`data/<season>/matches/<id>/published-tags.json`)

`{schema_version: "1.0", match_id, rallies: {"<set>:<rally>": id}, lineups: {"<set>": id}, sheets: {"<set>": id}}`, written by the tagger's compile (`scripts/tag_compile.py`: `tag_id`, `is_published`). An id is the time a person saved the tag, or a `sha256:` digest of the content for AI pre-tags and the team sheet. `sheets` lists the sets of `team-sheet.json` that came from the tagger, with the time of their last change there. It never says who tagged.

A listed tag is not applied again, so a reviewed correction of `rallies.csv`, `player-actions.json`, `anchors.json` or `team-sheet.json` stays until someone tags that rally again. Leave this file alone when you correct a match. It is not evidence, and no analysis reads it. `export_helper.py install` removes it when the candidate was not compiled from tags. See [`docs/video-tagger.md`](video-tagger.md#corrections-outside-the-tagger).

## 5e. Tag Details

A `rally` tag may carry `details`, in the tagger's log and in `ai-tags.jsonl`: `serve` `{type, zone, miss, side}` (`side` only when the score log does not say who served), `received` (how the opponent received our serve), `received_dig` `{player, grade}` (only with `received: "overpass"`: who of us played the ball that came straight back; it becomes a `dig` after their reception), `end` (the attack that ended the rally), `attacks` (the attacks before it) and `all_attacks`. The field list is in the skill's `references/ai-pretag.md`, "Optional details". On compile they become contacts in `player-actions.json` (`scripts/rally_details.py`). In `end` and in each of `attacks`, `t` is the second of the hit, on the timeline of the rally's `video_id`.

- **Never blocking.** An invalid value, a shirt that is not on the roster or a blocking libero is left out and listed under `details_skipped`. The rest of the tag is published.
- **A person decides.** Details of an AI tag are shown in the tagger, but only a person's save publishes them, also for a `high` tag.
- **Times.** An attack with a `t` keeps it, if it lies between the serve and end marks, after the attack before it, and outside replays. Every other contact between those marks is spaced evenly between the known times, and nothing in `player-actions.json` tells the two apart. So use the order of the contacts, not their times.
- **`all_attacks: true`** makes attack coverage `complete`. Only such rallies enter attack rates, so a long rally with a few tagged attacks does not skew them.
- **Earlier contacts are kept.** A tag completes and corrects the contacts a video analysis recorded for the rally, and the tag wins where they differ. With `attacks` or `all_attacks`, the tag's list replaces the contacts between reception and ending.
- **Coverage follows the contacts.** A skill that was `complete` stays so only while all its recorded contacts are still there. A list of attacks without `all_attacks` always leaves attack coverage `partial`.

## 5a. DWF Match Rosters (`data/<season>/matches/<id>/roster.json`)

`scripts/dwf_rosters.py` (nightly sync step, `DWF_USERNAME`/`DWF_PASSWORD` repository secrets) logs in to the Nevobo DWF (`dwf.nevobo.nl/graphql` via `login.nevobo.nl`) and writes one public-safe file per **finished** HS11 match. Without credentials it is a no-op; a DWF failure never blocks the Nevobo sync.

- Matching: DWF matches are tied to Nevobo match IDs by exact (home, away, kickoff instant) against `data/normalized.json` HS11 results/fixtures. Unmatched matches are skipped, never guessed.
- Root: `schema_version` (1), `source` (`"nevobo-dwf"`), `match_id`, `dwf_reference` (e.g. `H2C-GE`, Nevobo code without the `3000` prefix), `kickoff` (UTC), `home`, `away`.
- `hs11`: `team`, `roster_size`, `numbers` (sorted shirt numbers), `players[]` with `number`, `libero`, `captain`, `marked_played` (DWF `hasPlayed`, scorer-maintained and often left at its default), `approval` (`approved`/`delayed`/...).
- `opponent`: `team`, `roster_size`, `libero_count` only. No opponent shirt numbers or per-player roles (public-data-policy: no opponent player attribution).
- Never written: names or any other person field. Built from an allowlist, so new DWF fields cannot leak in. Local runs may add `--private-out .private/rosters` for the full name roster; the script refuses any directory that is not gitignored.
- Scope: DWF serves a match only to its scoresheet owner or members of one of the playing clubs, so there is no third-party scouting. Opponent rosters on planned matches stay empty until match day.
- Use in recording analysis (authoritative for HS11 identity, never for scores or contacts; loader `scripts/roster.py`):
  - `export_helper.py init` copies the roster summary (numbers, liberos, captain) into `recordings/work/<id>/context.json` so extraction resolves doubtful shirt reads against it.
  - `player_analytics.py --roster` (used by `export_helper.py validate`) and the unified recording regeneration (CI) reject evidence whose `participants` include a shirt that is not on the roster; the match's player product is withheld (`PLAYER_ANALYTICS_UNAVAILABLE <id>: participant not on official DWF roster: #n`) until the evidence is corrected. A roster file that exists but fails validation also withholds the product; it never silently disables the checks.
  - With a roster, `statistics.json.player_analysis` gets a record for every rostered shirt (unobserved ones carry `null` skills unless coverage proves zero) plus `players.roster` (`numbers`, `not_observed`) and per-player `roster` flags (`observed_participant`, `libero`, `captain`, `marked_played`). Without a roster the product is unchanged byte-for-byte.
  - Website: match pages name registered players without observed actions, and Team and player pages count the matches on the form. Both use match-directory `roster.json` files at build time. Existing report documents retain their archived `metrics` objects.
- Not used: DWF set/point logs, `servingPlayerId`, lineups, substitutions. Observed scoresheets carry post-match set scores or batch-entered points (sub-second taps, 20+ point runs), which are not rally evidence. Scores stay with Nevobo RSS and the scoreboard API (section 1).

## 6. Freshness, Readiness & Authoring Bundle

- **`data/metadata.json`** records `last_changed_at` (last content change, NOT retrieval freshness).
- **`data/readiness.json`** (written by `scripts/readiness.py`):
  - `report_week`: ISO week of the Monday on or before the local `Europe/Amsterdam` date; pairs with `data/analytics/history/2026-27/<report_week>.json` (`cutoff_exclusive` = that Monday).
  - Freshness target: **6 hours** on Monday (`--monday-hours 6.0`), **30 hours** otherwise, measured from `last_successful_fetch_at` to `fresh_until`.
  - `ready`: `true` iff `blocking` is empty. Recording-only blockers (`recording_reconciliation_attention`, `recording_reconciliation_unavailable`, `artifact_*:data/analytics/video/...` or `artifact_*:data/<season>/matches/<id>/statistics.json`) do not invalidate verified league data; isolated `recording_reconciliation_attention` excludes only held matches.
- **Unified regeneration:**
  ```sh
  python3 scripts/regenerate.py --mode recordings                         # after recording changes
  python3 scripts/regenerate.py --mode sync --fetched-at <ISO-8601-UTC>   # after Nevobo sync
  ```
- **League storage:** The five Nevobo RSS feeds are retained as XML in `raw/`; their duplicate mirrors are removed. `data/normalized.json` remains the canonical normalized feed. Overlay metadata and individual game logs remain in `data/overlay/`. The latest-game reference is available in the overlay index (`games.json`) rather than a duplicate `latest.json`.
- **Active-week storage:** Keep the active weekly history snapshot and bundle on `main`, plus the retained W51 historical products for compatibility. Reconstruct older league snapshots locally with `scripts/analyze.py --date YYYY-MM-DD` or `--all-weeks`; use Git provenance for the exact historical input when authoring or reviewing frozen editions.
- **Authoring bundle (`data/authoring/<season>/<YYYY-Www>.json`):** Precomputed by `scripts/authoring_bundle.py` from `recording_aggregate.aggregate()` + `score_flow_insights.insights()` at `readiness.checked_at` and `snapshot.cutoff_exclusive`, with input and tool SHA-256 hashes.
  - Cutoff rules: a match contributes only if `match_date < match_date_before` (exclusive Monday bound), `available_at <= knowledge_cutoff`, and `reconciliation.json` state is `verified`.
  - **Scorecard fallback (`#78`):** When a set has incomplete verified video coverage and a full linked `data/overlay/game-<id>.json` event history, `match_insights.<id>.insights.sets[].scorecard` provides the board trace, endpoints, corrections, and resolved runs. Keep board events labelled separately from video rallies; never infer servers, rotations, or technical causes from board events or splice them into `rallies.csv`.
- **On-demand historical checks:**
  ```sh
  python3 scripts/recording_aggregate.py --season 2026-27 --match-date-before YYYY-MM-DD --cutoff <ISO> --revision <SHA>
  python3 scripts/analyze.py --date YYYY-MM-DD
  python3 scripts/analyze.py --all-weeks
  python3 scripts/authoring_bundle.py --check-latest
  ```
