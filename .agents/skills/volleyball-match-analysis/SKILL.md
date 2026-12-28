---
name: volleyball-match-analysis
description: Extract validated volleyball recording data and publish structured evidence and deterministic statistics, without report authoring.
---

# Volleyball match analysis

Agent-agnostic local recording processor (ADR 0003 / ADR 0004). Extract and validate structured, public-safe match evidence and deterministic statistics — **never** author coaching prose, MVP picks, HTML/Markdown reports, or `website/` changes. Complete the data-only PR and merge once CI is green.

Read `AGENTS.md`, `docs/data-contract.md`, `docs/public-data-policy.md`, `docs/hs11-rotation-reference.md`, and `references/extraction-schemas.md` in this skill directory. Keep raw footage (`recordings/video/`) and working files (`recordings/work/<id>/`) local and gitignored.

## Stage 0 — Deterministic init (zero vision tokens)

Run from repository root:
```sh
python3 .agents/skills/volleyball-match-analysis/scripts/export_helper.py init --match-id <id>
```
This discovers sibling video parts via `scripts/discover_videos.py`, probes durations, checks `data/overlay/` for a matching game, writes `<work>/context.json` + `<work>/overlay-hint.json` (when full board events exist — advisory reference only, never unverified `rallies.csv` rows), and scaffolds schema-exact files under `recordings/work/<id>/{export,player-evidence}/` plus `checkpoint.json`.

Inspect `context.json`, `team-profile.md` (and `team-profile.local.md` if present), and `overlay-hint.json` before inspecting any video frames.

**Official roster (`context.json.roster`):** When the nightly sync has fetched the Nevobo DWF match form (`data/<season>/matches/<id>/roster.json`), `context.json` lists the registered HS11 shirt `numbers`, `liberos` and `captain`. Treat it as reliable data whenever a read is in doubt:
- Only rostered shirts can appear in `participants`, `actor`, `on_court.players` or `set_destination`. `validate` rejects any other number.
- A partially readable shirt (e.g. `1?7`) may be resolved to the single rostered number it fits; if several fit, record `null`. Never add a number that is not on the roster.
- A libero shirt cannot serve, attack above the net or block; contacts that look like it are a misread.
- The roster says who was registered, not who played or touched the ball: it never fills `participants_complete`, lineups or contacts on its own.
- `roster: null` means no DWF form was fetched; shirt numbers then stay video-only and `validate` reports them as unverified.

**YouTube recording link:** If the user provides the YouTube URL of the match's live stream or uploaded recording, add it to the work manifest (`recordings/work/<id>/export/manifest.json`) as a top-level `youtube_url` string before Stage 4. It is public game metadata: it must be a public `https://` YouTube video URL (`youtube.com/watch`, `youtu.be`, `/shorts/`, `/live/`), it is validated by `export_helper.py validate` / `analyze_recordings.py --check`, and it flows into `data/<season>/matches/<id>/manifest.json` on install. Never invent or guess a URL; omit the field when none is provided.

## Stage 0b — Ask the team first (before every analysis)

Never look at video, or start a pre-tag run, before the user has been asked what they know. Shirt numbers are the weak spot of every video model; the line-up settles most of them for free.

1. Run `python3 scripts/team_sheet.py questions --match-id <id>`. It lists the sets still to ask about, the questions, the roster, and the season's latest other sheet.
2. Ask the user those questions and **wait for the answers**. Use the question tool if you have one (`AskUserQuestion`), otherwise ask in chat. Ask one set at a time, or all sets in one message if the user prefers to type. Offer the previous set's or previous match's six as something to confirm. Never fill in an answer yourself.
3. Turn the answers into JSON and store them: `python3 scripts/team_sheet.py save --match-id <id> --answers <file>`. This validates them against the roster and the score log and writes `data/<season>/matches/<id>/team-sheet.json` (public: shirt numbers only). Format: `references/extraction-schemas.md` §7.
4. If it refuses, or `show` contradicts what you see later (another server, a player who is not on court), tell the user and ask. Do not work around it.
5. Put the YouTube link in the manifest (Stage 0). Keep "anything unusual" in `recordings/work/<id>/`, which is private; it may contain names.

If the user does not know something: leave the whole set out when the six, the setter or the first server is unknown; use `at_score: null` for a substitution without a known score. Sets left out are asked again next time. Stage 5 stops while a set has no answers (`PRETAG_WITHOUT_SHEET=1` overrides it, only when the user said they cannot answer).

Commit `team-sheet.json` with the match's data PR (Stage 4), or with the pre-tags when the match is already published.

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

Prioritize in order: (1) verified score flow & set boundaries, (2) serving / reception / first attack, (3) rotation anchors (`docs/hs11-rotation-reference.md`), (4) setting / blocking / defence where clearly visible, (5) the optional contact fields (attack type and direction, serve type and zone, touches, block cover; `references/extraction-schemas.md` §4) where they cost no extra look. Never fabricate rallies, infer serving across gaps, or guess unreadable shirt numbers.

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
This sets `approved_for_publication: true`, installs accepted files into `data/<season>/matches/<id>/`, binds included player evidence with `analyze_recordings.py --bind-player-evidence <id>`, runs `regenerate.py --mode recordings`, and runs `check_public_privacy.py`. Pass `--no-player-evidence` if evidence is unavailable and the match has no accepted player evidence yet. If the match already has accepted player evidence, include a complete validated replacement pair in the candidate before reinstalling.

Confirm generated `data/analytics/video/reconciliation.json` shows `state: "verified"` for `<id>`, commit the accepted exports and regenerated statistics from that match directory on a scoped branch/PR, verify exact-head CI is green, merge, and return the merged revision, paths, coverage, unknowns, and any reconciliation restrictions.

## Stage 5 — Pre-tags for the video tagger

The video tagger ([`docs/video-tagger.md`](../../../docs/video-tagger.md)) is where people finish what the analysis could not decide. For a match whose rally log is published, write the analysis's per-rally judgement as **AI pre-tags** in the tagger's event format: `data/<season>/matches/<id>/ai-tags.jsonl` (public, shirt numbers only). The tagger shows each rally as green (AI, high confidence: no check needed), yellow (AI, low confidence: a person verifies, guided by your `doubts`) or red (no AI tag: a person tags it).

- **Format, rules and procedure:** [`references/ai-pretag.md`](references/ai-pretag.md). It is also the exact prompt given to a single agent that does the work unattended.
- **Check the log first:** when the scoreboard bot's message log is in `recordings/video/*_LOG.txt`, run `scripts/score_log.py --match-id <id>`. It compares every published rally with the log, lists the scorer's corrections, and lists our serves without a known server. Score, serve order and rotation come from the log and the line-up, also where the video is missing.
- **Look at one frame per set** and write `view.json` (which side HS11 is on, where the court is in the picture); see "Several models" in the reference. The prompts are wrong for a set in which HS11 plays on the far side when this is missing.
- **Run it (default: two models):** `scripts/run_pretag.sh <id> [sets]`. Sonnet first finds the serve and end of every rally (`PRETAG_LOCATE=0` leaves that out), Codex reads frames of every rally, Gemini Neon watches a short clip of it (Antigravity CLI), and fixed rules compare the answers ("Several models" in the reference). `PRETAG_READERS=opus,sonnet,neon` chooses other readers, for example when Codex is out of quota. It needs the local video, `ffmpeg`, and the CLIs signed in. A full match takes more than one 5-hour Codex window: exit code 75 means a limit was reached, so run the same command again later (finished rallies are skipped), or set `PRETAG_WAIT=1` to let it sleep. Answers and logs stay in `recordings/work/<id>/ai-pretag/pair/` (private); clips are deleted once both models have read them.
- **Test it against people:** have a person tag rallies with **Hide AI suggestions** on in the tagger (or `&blind=1` in the link), then run `scripts/pretag_pair.py compare --match-id <id> --rallies 2:1-40 [--tags <tags.jsonl>]`. Read those rallies with `pretag_pair.py run` only; do not `merge` or commit before the person is done.
- **One model instead:** `PRETAG_ENGINE=codex scripts/run_pretag.sh <id> [sets]` runs `codex exec` (default model `gpt-6.3-astra`, `PRETAG_MODEL` to change) with that prompt. Codex cuts frames, looks at them and writes the file itself, then the script validates it. Set `PRETAG_ENGINE=claude` to run Claude Code (default model `claude-opus-5-6`, overridable with `PRETAG_MODEL`). The log goes to `recordings/work/<id>/ai-pretag/` (private).
- **Any other agent:** follow the reference by hand. `scripts/ai_tags.py context --match-id <id>` lists the rallies, video and roster, and `scripts/ai_tags.py validate --match-id <id>` must pass before you commit the file.
- **Optional details:** serve type and zone, attack types and directions, earlier attacks of long rallies, digs and block cover ("Optional details" in the reference). `PRETAG_DETAILS=1 scripts/run_pretag.sh <id> [sets]` asks for them. They are off by default because no model has been tested on them, and they need more reading per rally. To test: have people tag rallies with details in blind mode, run the same rallies with `PRETAG_DETAILS=1`, then look at `details` in `pretag_pair.py compare`. An AI's details are never published without a person's save, also on a green rally.
- **What it changes:** a person's tag always wins. Without one, the AI's rally tags count when the tagger compiles or publishes, low ones provisionally: they stay yellow until a person checks them. A low line-up is never published until a person confirms it. The file itself changes no published data, so commit it on its own (scoped branch and PR) so the hosted tagger can **Pull from GitHub**.
