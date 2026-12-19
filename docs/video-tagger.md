# Local video tagger

A browser page on your own computer for adding what the score log cannot show: how each point ended, the shirt number involved, reception grades on the opponent's serve, and each set's starting six. It is a front end on the existing recording pipeline (ADR 0004). The tagger adds nothing new to publish: its output goes through `export_helper.py validate` and `install` like any other recording export.

## Run it

```sh
python3 scripts/tagger_server.py            # http://127.0.0.1:8765/
```

- Needs Python 3.11+ and `ffprobe` (to match video files by duration).
- Only matches already published under `recordings/matches/<season>/` are listed. Rally rows, scores, serving and timing come from there. The tagger never adds, removes or rescores rallies.
- Video is read from `recordings/video/`. Each `video_id` in the manifest is matched to the one file whose duration agrees within 1 s. If that fails, map it by hand in `recordings/work/<id>/tagging/videos.json`, for example `{"part1": "/abs/path.mp4"}`.
- The server listens on `127.0.0.1` only. Video, tags and candidate files stay in gitignored paths.

## Tagging a match

1. Pick the match. The page jumps to the first untagged rally and plays it from just after the previous point. With "stop at point" on, it pauses about 2 s after the scoreboard changed.
2. At the start of each set, press **L** and enter the six shirt numbers by zone, the setter, and the first server. A libero and the player they replace at the first serve are optional. From then on, the page suggests our server for every rally on our serve. It tracks the rotation from the score log and substitutions, and stops at the first gap in the log.
3. For each rally:
   - Optionally press **S** at the serve. Without it, our server on a non-serve point is not recorded, because the validators need an action time.
   - Press **1–9** for how the point ended. The list only offers outcomes that fit who served and who won. Choosing one also marks the rally end at the current frame (or press **E**).
   - Type the shirt number and press Enter, or click it. The number pad shows only shirts on the DWF match roster. Liberos have a dashed border, and players on court are underlined.
   - On the opponent's serve, **Q** cycles the reception grade. Type or click the receiver's number.
   - Press **U** if unsure. The rally then gets low confidence and does not count towards rates.
   - Press **Enter** to save and move to the next rally. Saving is instant, and an ordered background queue writes to the log.
4. **B** records a substitution and **T** a timeout, both placed before the current rally.
5. **Compile & validate** builds the candidate and runs the full validator chain. It shows the result.

Press **?** for all keys. **EN/RU** switches the interface language.

## Files

| Path | What |
|---|---|
| `recordings/work/<id>/tagging/tags.jsonl` | Append-only event log, one JSON object per line, last write wins. This is the source of truth for tags. |
| `recordings/work/<id>/tagging/candidate/` | Compiled work directory (`export/`, `player-evidence/`), rebuilt on every compile. |
| `scripts/tag_compile.py` | Deterministic replay and merge (tested in `scripts/test_tag_compile.py`). |
| `scripts/tagger_server.py`, `scripts/tagger_static/` | Local server and page. |

## What a tag writes

- **`rallies.csv`** (tagged rows only): `outcome`, the team `actor` (the winner for ace, kill and block; otherwise the team at fault), `outcome_confidence` (`medium`, or `low` if unsure), and `review_status=reviewed`. A `score_only` row becomes `partial`. Aces and serve errors set `phase=serve`, and reception errors set `phase=reception`. When both serve and end are marked, `t_serve`, `t_end` and `timing_confidence=medium` are also set.
- **`player-actions.json`:** one record per tagged rally, `review=partial`, built from a fixed mapping.
  - Our serve becomes `serve`: `in_play` when the serve was marked, `ace` or `error` when it ended the point.
  - The graded reception becomes `reception`.
  - The deciding contact becomes one of `attack kill`, `attack error`, `block point`, `reception error`, or our `attack blocked_terminal` plus their `block point`.
  - Opponent contacts have `actor: null`.
  - Ball handling, net, line, rotation and other faults are recorded only at team level.
  - Serve coverage is `complete` when a serve action exists, and reception coverage when our first reception is graded. Everything else is `partial` or `not_reviewed`.
  - `on_court` is written only for rally 1 of a set: the observed starting six, with the libero swapped in, when the lineup was taken before the marked serve. Later rallies get `null`, because libero swaps are not tracked.
  - A tagged rally replaces any earlier record for that rally, and the compile report lists these. Untagged rallies keep their published records.
- **`anchors.json`:** per set, `first_server` and `start_rotation` (`R1`–`R6` from the setter's zone, per [`hs11-rotation-reference.md`](hs11-rotation-reference.md)), both `observed`. Existing checkpoints are kept.
- **Kept private:** substitutions and timeouts stay in `tags.jsonl`. No public schema exists for them yet (issue #9).

Compiling refuses: shirts not on the DWF roster, a libero serving or blocking, an ace or serve error by the team that did not serve, and a starting six that contradicts the logged first server.

## Publishing

```sh
python3 .agents/skills/volleyball-match-analysis/scripts/export_helper.py validate recordings/work/<id>/tagging/candidate
python3 .agents/skills/volleyball-match-analysis/scripts/export_helper.py install recordings/work/<id>/tagging/candidate
```

`install` approves the candidate, copies it over the published files, rebinds hashes, regenerates analytics and runs the privacy check. Review the diff and open a PR as for any recording change.
