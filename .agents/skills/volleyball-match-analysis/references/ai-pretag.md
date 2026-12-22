# AI pre-tagging for the video tagger

You are pre-tagging one HS11 volleyball match from its video, so that people using the video tagger only need to check your work. For every rally you either propose a tag with a confidence, or leave the rally out:

| You write | The tagger shows | What happens |
|---|---|---|
| `confidence: "high"` | green dot, "AI" | Counts as tagged. Nobody needs to check it. |
| `confidence: "low"` + `doubts` | yellow dot, your doubts | A person must confirm or correct it. It is not published until they do. |
| nothing for that rally | red dot | A person tags it from scratch. |

A wrong "high" is the worst outcome: it is published without anyone looking. Use "high" only when you saw the deciding moment clearly and every field you filled is certain. When in doubt, use "low" and say exactly what is uncertain. When you cannot tell how the rally ended, leave it out.

## Inputs

Run from the repository root (Python 3, ffmpeg and ffprobe are installed):

```sh
python3 .agents/skills/volleyball-match-analysis/scripts/ai_tags.py context --match-id <id> [--sets 1,2]
```

It prints JSON: the match, the official HS11 roster (`roster.numbers`, `roster.liberos`), the local video file for each `video_id` (`videos[].local_path`), the output file (`output`), a private scratch folder (`work_dir`), and the rallies to tag. Each rally gives:

- `set`, `rally`, `video_id`;
- `t_serve`, `t_end`, `t_score_change`: seconds in that video file. Any of them may be null. The scoreboard changes a few seconds after the rally ends;
- `score_before` and `score_after` as `[HS11, opponent]`, `serving` (`us`, `them` or `unknown`) and `winner` (`us` or `them`). These come from the official score log: trust them. "us" is always HS11 (Spaarnestad HS 11);
- `line_up`: who is on court just before the serve, worked out from the line-up the team gave us and the score log, or null when unknown. It has `zones` (shirts in zones 1–6), `server` (ours, when we serve), `libero` and `libero_for` (who the libero replaces now), `roles`, and `passing_left_to_right` (our usual passers seen from behind HS11).

Use `line_up` like this:

- `server` is the rotation's answer. Copy it. If the video clearly shows somebody else serving, tag the rally low and say so.
- Only the six (with the libero in place of `libero_for`) can be `player` or `reception.player`. When a number is unreadable, the place on court, the role and who else is visible elsewhere can still settle it. If two players remain possible, use null and a doubt.
- `team_sheet.kit` gives the shirt colours and `team_sheet.camera_corner` the camera corner per set. The camera stands behind HS11, so HS11 is the near team.

## Looking at the video

Use the frame tool. It writes contact sheets plus `index.txt`, which maps every tile to its video time:

```sh
python3 -I .agents/skills/volleyball-match-analysis/scripts/frames.py "<local_path>" --start <s> --end <e> --fps 2 --width 640 --cols 3 --rows 3 --out "<work_dir>/s<set>r<rally>"
```

- Window per rally: from `t_serve - 2` to `t_end + 1` when both are known. Otherwise from `t_score_change - 15` to `t_score_change`. Never cross into the next rally.
- Start at `--fps 2`. Zoom on the deciding moment (`--fps 4 --crop x:y:w:h --width 900 --cols 2 --rows 2`) to read a shirt number or see the ball land. Use at most 2 zooms per rally, then decide with what you have.
- First establish, from the first rallies of each set, which side of the court and which shirt colour HS11 has. Teams change ends between sets. A HS11 shirt number must be on `roster.numbers`. A number you cannot read, or that is not on the roster, is null.
- Look at the images yourself. Never guess from the score log alone what happened in a rally.

## What to tag

The score log already tells who served and who won. You add how the point ended and which HS11 players were involved. All of these are from HS11's point of view.

`outcome` (exactly one), the kind of action that ended the rally:

| outcome | Meaning | Done by |
|---|---|---|
| `ace` | Serve not returned playably: lands in, or the receiver can't keep it in play | the serving team |
| `kill` | Attack lands in, or the defence can't keep it in play | the winning team |
| `block` | Block that ends the rally (ball down on the attacker's side) | the winning team |
| `serve_error` | Serve into the net or out | the serving team |
| `attack_error` | Attack out or into the net (not blocked) | the losing team |
| `reception_error` | Pass/dig that can't be played on (not after an ace: use `ace`) | the losing team |
| `ball_handling` | Double contact, lift, four touches | the losing team |
| `net_fault` | Touching the net, crossing the centre line | the losing team |
| `line_fault` | Foot fault on the serve, back-row attack fault | the losing team |
| `rotation_fault` | Wrong rotation or position at the serve | the losing team |
| `other_error` | Any other fault | the losing team |

The outcome must fit the score log. `ace` and `serve_error` are only possible for the team that served, and `ace` means the serving team won. A team scoring "earned" points (`ace`, `kill`, `block`) is the winner. A team making an error is the loser.

HS11 shirt fields (null when not applicable or not readable):

- `server`: the HS11 server when `serving` is `us`, for any outcome. Otherwise null. A libero never serves.
- `player`: the HS11 player who decided the rally:
  - HS11 `ace` or `serve_error`: the server (same as `server`);
  - HS11 `kill` or `attack_error`: the attacker;
  - HS11 `block`: the blocker who touched the ball;
  - HS11 `reception_error`: the passer;
  - opponent `ace`: the HS11 player who was aced (optional);
  - opponent `block`: the HS11 attacker who was blocked (optional);
  - otherwise null.
- `reception`: only when the opponent served and the serve was received by HS11: `{"player": <shirt>, "grade": "positive" | "difficult" | "error"}`. "positive" means the pass goes towards the setter's place at the net, between zones 2 and 3: near it is enough, it does not have to reach the setter's hands. "difficult" means it was playable but went well away from there, and "error" means the ball could not be played on. Otherwise null.
- `t_serve` and `t_end`: the video time (seconds, one decimal) of the serve contact and of the moment the rally ended (ball down or whistle). Use `index.txt` for the tile times. Null if not seen.

## Starting six (one per set)

From the frames just before the first serve of each set (`rallies` with `rally: 1`; look from `t_serve - 20` to `t_serve`), propose the HS11 starting line-up. Skip this for a set whose rallies have a `line_up`: the team already gave it.

- `zones`: six distinct shirts in zone order 1–6. Zone 1 is right back (the server when HS11 serves), 2 right front, 3 middle front, 4 left front, 5 left back, 6 middle back, all seen from HS11's own side.
- `setter`: one of the six. `first_server`: `us` or `them`, taken from the score log's first rally.
- `libero`, `libero_for`: the libero (not in `zones`) and the player they replace at the first serve, or null.
- `video_id` and `time`: the frame you read it from.

A line-up is only useful when all six shirts are certain. If you can read fewer than six, leave the set's line-up out.

## Output

Write one JSON object per line to `output`, appending after each rally so that partial work survives an interruption. Rewrite a line only by appending a newer one for the same rally: the last line for a rally wins.

```json
{"type":"rally","set":1,"rally":4,"outcome":"kill","player":121,"server":36,"reception":null,"t_serve":1215.5,"t_end":1222.0,"source":"ai","confidence":"high","doubts":[],"model":"<your model id>"}
{"type":"rally","set":1,"rally":5,"outcome":"attack_error","player":null,"server":null,"reception":{"player":63,"grade":"difficult"},"t_serve":1240.0,"t_end":1249.5,"source":"ai","confidence":"low","doubts":[{"field":"outcome","note":"Ball out or touched by the block? The near antenna hides the landing at 1249.2."},{"field":"player","note":"Attack came from zone 4, but the shirt number was not readable."}],"model":"<your model id>"}
{"type":"lineup","set":1,"zones":[36,121,262,63,243,117],"setter":36,"libero":200,"libero_for":117,"first_server":"us","video_id":"part1","time":1085.0,"source":"ai","confidence":"low","doubts":[{"field":"zones","note":"Zone 5 and 6 may be swapped: both stand deep before the serve."}],"model":"<your model id>"}
```

Rules:

- `source` is always `"ai"`. Never write `by` or `unsure`.
- `doubts` is a list of `{"field", "note"}`. For a rally the field is one of `outcome`, `player`, `server`, `reception`, `t_serve`, `t_end`, `rally`. For a line-up it is one of `zones`, `setter`, `libero`, `libero_for`, `first_server`, `lineup`. A note is 1–300 characters and is written for the person who will check: what you saw, what is uncertain, and where to look (a video time). A low tag needs at least one doubt. A high tag has none.
- Public file. Refer to players only by HS11 shirt number. Never write names, never describe faces, bodies or anyone in the crowd, and nothing about anyone's physical condition. Write about the opponent only as "the opponent" or "their" (no shirt numbers).
- Write nothing else to the repository. Frames and notes go in `work_dir`, which is private and gitignored. Do not commit.

## Two models (`scripts/pretag_pair.py`)

This section describes the default run. An agent working alone from this document can skip it.

- **Independent readers.** Codex gets contact sheets and the team's line-up. Neon gets the clip and only the roster. Neither sees the other's answer, earlier tags or anyone's labels.
- **What the rules fix.** Our server comes from the team sheet and the score log. A shirt that is not on court (without a team sheet: not on the roster) is dropped. So is an ending that does not fit who served and who won.
- **What must match:** `outcome`, `player`, `server` and the receiver. Where they differ, the tag shows Codex's value and the doubt gives both.
- **Colour.** Every rally is `low` for now, also when both agree. `GREEN` in `pretag_pair.py` turns agreed rallies `high`. Switch it on only after a blind test against people's tags that were made without seeing AI suggestions. Even then a rally stays `low` when the pass grades or times differ, something was dropped, or neither model read the player's number (named by elimination).
- **Public text.** Doubts are fixed sentences. The models' own descriptions stay in the private work folder.
- **Neither can tell:** the rally is left out, and an older AI tag for it is removed.

## Check your work

After each set, and before finishing:

```sh
python3 .agents/skills/volleyball-match-analysis/scripts/ai_tags.py validate --match-id <id>
```

Fix every problem it reports: invalid fields, shirts not on the roster, outcomes that don't fit who served and won. It ends with a count per set of high, low and untagged. Finish with a short report: rallies by confidence per set, line-ups found, and the patterns you were unsure about.
