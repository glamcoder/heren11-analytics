---
name: volleyball-match-analysis
description: Extract validated volleyball recording data and publish structured evidence and deterministic statistics, without report authoring.
---

# Volleyball match analysis

Agent-agnostic local recording processor (ADR 0003 / ADR 0004). Extract and validate structured, public-safe match evidence and deterministic statistics — **never** author coaching prose, MVP picks, HTML/Markdown reports, or `site/` changes. Complete the data-only PR and merge once CI is green.

Read `AGENTS.md`, `docs/data-contract.md`, `docs/public-data-policy.md`, `docs/hs11-rotation-reference.md`, and `references/extraction-schemas.md` in this skill directory. Keep raw footage (`recordings/video/`) and working files (`recordings/work/<id>/`) local and gitignored.

## Stage 0 — Deterministic init (zero vision tokens)

Run from repository root:
```sh
python3 .agents/skills/volleyball-match-analysis/scripts/export_helper.py init --match-id <id>
```
This discovers sibling video parts via `scripts/discover_videos.py`, probes durations, checks `data/overlay/` for a matching game, writes `<work>/context.json` + `<work>/overlay-hint.json` (when full board events exist — advisory reference only, never unverified `rallies.csv` rows), and scaffolds schema-exact files under `recordings/work/<id>/{export,player-evidence}/` plus `checkpoint.json`.

Inspect `context.json`, `team-profile.md` (and `team-profile.local.md` if present), and `overlay-hint.json` before inspecting any video frames.

**Official roster (`context.json.roster`):** When the nightly sync has fetched the Nevobo DWF match form (`data/rosters/<season>/<id>.json`), `context.json` lists the registered HS11 shirt `numbers`, `liberos` and `captain`. Treat it as reliable data whenever a read is in doubt:
- Only rostered shirts can appear in `participants`, `actor`, `on_court.players` or `set_destination`. `validate` rejects any other number.
- A partially readable shirt (e.g. `1?7`) may be resolved to the single rostered number it fits; if several fit, record `null`. Never add a number that is not on the roster.
- A libero shirt cannot serve, attack above the net or block; contacts that look like it are a misread.
- The roster says who was registered, not who played or touched the ball: it never fills `participants_complete`, lineups or contacts on its own.
- `roster: null` means no DWF form was fetched; shirt numbers then stay video-only and `validate` reports them as unverified.

**YouTube recording link:** If the user provides the YouTube URL of the match's live stream or uploaded recording, add it to the work manifest (`recordings/work/<id>/export/manifest.json`) as a top-level `youtube_url` string before Stage 4. It is public game metadata: it must be a public `https://` YouTube video URL (`youtube.com/watch`, `youtu.be`, `/shorts/`, `/live/`), it is validated by `export_helper.py validate` / `analyze_recordings.py --check`, and it flows into `recordings/matches/<season>/<id>/manifest.json` on install. Never invent or guess a URL; omit the field when none is provided.

## Stage 1 — Coarse timeline via CPU first

Use local scripts under `.agents/skills/volleyball-match-analysis/scripts/` before loading dense imagery:
- **Visible scoreboard:** Run `score_changes.py VIDEO --out "$work/score" --crop ...` (find crop coordinates from a single full frame first).
- **No scoreboard:** Run `whistles.py VIDEO --out "$work/audio"` to bracket serve/end candidates.
- **Coarse overview:** Run `frames.py VIDEO --every 30 --width 360 --cols 4 --rows 4 --out "$work/overview"`.

From the coarse pass, confirm match identity, home/away orientation, set start/end times, camera relocations (a relocation within a set is not a new set), and first server. Exclude warmups, replays, and dead-ball play. If footage proves a different chronological set order/totals with the same match winner and set count, use `observed_chronology` (`docs/data-contract.md` §4).

## Stage 2 — Modality-aware batched survey

Survey all sets once (ordinary rallies as well as decisive runs), then do targeted refinement only where useful:

- **Image-capable models:** Sample compact contact sheets (`frames.py VIDEO --start S --end E --fps 0.5 --width 480 --cols 4 --rows 3 --quality 5`) in batches of **5–10 rallies**. Reserve zoomed crops (`--crop x:y:w:h --width 720 --quality 3 --fps 2`) strictly for unreadable jersey numbers or disputed terminal touches — **timebox max 2 zooms per contact**, then record `unknown` / `null` and move on.
- **Video-native models:** Trim zero-transcode clips per set or 2–5 min window (`ffmpeg -ss START -to END -i VIDEO -c copy "$work/clips/s1_a.mp4"`) instead of generating contact sheets, writing the exact same JSON/CSV outputs.

Prioritize in order: (1) verified score flow & set boundaries, (2) serving / reception / first attack, (3) rotation anchors (`docs/hs11-rotation-reference.md`), (4) setting / blocking / defence where clearly visible. Never fabricate rallies, infer serving across gaps, or guess unreadable shirt numbers.

## Stage 3 — Incremental checkpoint & compact validation

After every set (or batch), update `export/rallies.csv`, `player-evidence/player-actions.json`, `player-evidence/anchors.json`, and `checkpoint.json`, then run:
```sh
python3 .agents/skills/volleyball-match-analysis/scripts/export_helper.py validate "recordings/work/$id"
```
This rehashes `manifest.json`, checks CSV sorting, runs `analyze_recordings.py --check`, `player_analytics.py --candidate --bind`, and `rotation_pilot.py --bind` (writing full JSONs to `$work/*stats.json`), and prints one compact summary to stdout. **Do not** load full `stats.json` into context. If interrupted, start a fresh session from `checkpoint.json` without replaying old images.

## Stage 4 — Privacy check & release

Set `analytical_eligibility` (`score_flow`, `season_rate_aggregation`, `technical_observations`, concise `reason`) and `observations.json` (factual team-level items only; no names, shirt numbers, or coaching advice), then install and regenerate:
```sh
python3 .agents/skills/volleyball-match-analysis/scripts/export_helper.py install "recordings/work/$id"
```
This sets `approved_for_publication: true`, installs accepted files into `recordings/matches/<season>/<id>/` and `recordings/player-evidence/<season>/<id>/` (pass `--no-player-evidence` if unavailable), runs `analyze_recordings.py --bind-player-evidence <id>`, `regenerate.py --mode recordings`, and `check_public_privacy.py`.

Confirm `reconciliation.json` shows `state: "verified"` for `<id>`, commit accepted exports + regenerated `data/` outputs on a scoped branch/PR, verify exact-head CI is green, merge, and return the merged revision, paths, coverage, unknowns, and any reconciliation restrictions.
