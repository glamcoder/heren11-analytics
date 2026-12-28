# AI pre-tagging for the video tagger

You are pre-tagging one HS11 volleyball match from its video, so that people using the video tagger only need to check your work. For every rally you either propose a tag with a confidence, or leave the rally out:

| You write | The tagger shows | What happens |
|---|---|---|
| `confidence: "high"` | green dot, "AI" | Counts as tagged. Nobody needs to check it. |
| `confidence: "low"` + `doubts` | yellow dot, your doubts | It counts in the statistics provisionally, and a person is asked to confirm or correct it. A low line-up is not published until they do. |
| nothing for that rally | red dot | A person tags it from scratch. |

A wrong "high" is the worst outcome: it is published without anyone looking. Use "high" only when you saw the deciding moment clearly and every field you filled is certain. When in doubt, use "low" and say exactly what is uncertain. A "low" tag is published too, so give the most likely reading and leave a field empty rather than guess it. When you cannot tell how the rally ended, leave it out.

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
- `team_sheet.kit` gives the shirt colours and `team_sheet.camera_corner` the camera corner per set. The camera usually stands behind HS11, so that HS11 is the near team, but not always: check one frame per set. When HS11 is on the far side, everything is mirrored: their zone 4 is on the right of the picture.

## Looking at the video

Use the frame tool. It writes contact sheets plus `index.txt`, which maps every tile to its video time:

```sh
python3 -I .agents/skills/volleyball-match-analysis/scripts/frames.py "<local_path>" --start <s> --end <e> --fps 2 --width 640 --cols 3 --rows 3 --out "<work_dir>/s<set>r<rally>"
```

- Window per rally: from `t_serve - 2` to `t_end + 1` when both are known. Otherwise from `t_score_change - 15` to `t_score_change`. Never cross into the next rally.
- `--crop` counts in pixels of the source video. If the video is 4K, crop a smaller area at the same `--width 900`: the image costs the same and shows twice the detail. Do not raise `--width`.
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

### Optional details

Only when you are asked for them. They are extra: first settle everything above, and never let a detail change it. A rally can be `high` without any detail. People see your details in the tagger as something to check, and nothing here is published until a person saves the rally.

Leave out what you did not clearly see. An absent field means "not recorded"; never write a guess, a zero or a default. Add one `details` object to the rally:

```json
"details": {
  "serve": {"type": "float", "zone": 5},
  "received": "difficult",
  "attacks": [{"side": "them", "type": "spike", "from": "left", "dig": {"player": 200, "grade": "controlled"}},
              {"side": "us", "player": 121, "type": "tip", "from": "right", "setter": 36}],
  "end": {"type": "spike", "from": "middle", "touches": 3, "setter": 36},
  "all_attacks": true
}
```

| Field | Values | Meaning |
|---|---|---|
| `serve.type` | `float`, `force` | `float`: little or no spin, the ball wobbles. `force`: hit hard with spin, usually from a jump. |
| `serve.zone` | 1–6 | Where the serve lands or is received, as a zone of the **receiving** team. In the picture (camera behind HS11; mirrored when HS11 is on the far side), HS11's court is 4 3 2 at the net and 5 6 1 at the back, left to right. The opponent's court is 1 6 5 at the back and 2 3 4 at the net. |
| `serve.miss` | `net`, `out` | Only for a serve error. |
| `received` | `positive`, `difficult`, `overpass` | How the opponent received **our** serve. `overpass`: the ball came straight back to us. |
| `received_dig` | `{"player", "grade"}` | Only with `overpass`: who of HS11 played that ball, and `controlled` or `difficult`. |
| `end` | object | The attack that ended the rally, or was blocked. Only for `kill`, `attack_error` and `block`. Its team and player are already in the tag. |
| `attacks` | list | Every earlier attack, in order, each with `side`. An attack is any time a team sends the ball over the net after the serve. |
| `all_attacks` | `true` | Only when you are certain that no attack of the rally is missing. |

In `end` and in each attack:

| Field | Values | Meaning |
|---|---|---|
| `type` | `spike`, `tip`, `setter_dump`, `free_ball` | `tip`: a soft or rolled ball instead of a hit. `setter_dump`: the setter plays the second ball over. `free_ball`: just played over, no attack. |
| `from` | `left`, `middle`, `right`, `back` | From the **attacking** team's own side: `left` is their zone 4, `back` is a back-row attack. For the opponent this is mirrored: an attack on the left of the picture is `right`. |
| `touches` | 1–3 | Touches the attacking team used. A block touch does not count. Leave it out when you did not count them. |
| `miss` | `net`, `out` | Only in `end`, for an attack error. |
| `t` | seconds | When the ball was hit, on the same timeline as `t_serve` and `t_end`. It lets people jump to that moment. |
| `setter`, `player` | HS11 shirt | Who set, and (in `attacks`) who attacked. Only for our attacks. |
| `dig` | `{"player", "grade"}` | Our player who dug their attack: `controlled` or `difficult`. In `end`, who touched the ball without saving it (no grade). |
| `block_touch` | `{"player"}` | Our blocker who touched their attack without ending it. |
| `cover` | `{"player"}` | In `attacks`: the opponent blocked our attack and this player of ours kept the ball up. |
| `undefended` | `true` | In `end`, for their kill: nobody of ours went for the ball. |

Doubts about details use the field `details`. `ai_tags.py validate` reports details that do not fit.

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
- `doubts` is a list of `{"field", "note"}`. For a rally the field is one of `outcome`, `player`, `server`, `reception`, `t_serve`, `t_end`, `rally`, `details`. For a line-up it is one of `zones`, `setter`, `libero`, `libero_for`, `first_server`, `lineup`. A note is 1–300 characters and is written for the person who will check: what you saw, what is uncertain, and where to look: a video time in seconds on the same timeline, for example `1249.2s`. The tagger turns it into a link. A low tag needs at least one doubt. A high tag has none.
- Public file. Refer to players only by HS11 shirt number. Never write names, never describe faces, bodies or anyone in the crowd, and nothing about anyone's physical condition. Write about the opponent only as "the opponent" or "their" (no shirt numbers).
- Write nothing else to the repository. Frames and notes go in `work_dir`, which is private and gitignored. Do not commit.

## Several models (`scripts/pretag_pair.py`)

This section describes the default run. An agent working alone from this document can skip it.

- **Readers.** `--readers` (or `PRETAG_READERS`) takes any of `codex`, `opus`, `sonnet` (Claude Code), `neon` and `carbon` (Antigravity); the default is `codex,neon`. Use the same list for `run`, `merge` and `compare`. Take at least one clip reader (`neon` or `carbon`): it sees movement, and it gets only the roster. The others get contact sheets and the team's line-up. None sees another one's answer, earlier tags or anyone's labels. Runs with `--only <reader>` may overlap: a clip is deleted only when no run is reading it.
- **Look first, once per match.** Take one frame per set from the local video and write `recordings/work/<id>/ai-pretag/view.json`: `{"far_sets": [2, 4], "crop": [0.84, 0.45, 0.1, 0.31]}`. `far_sets` are the sets in which HS11 plays on the far side: the prompts are then mirrored. `crop` is the part of the picture for the contact sheets, as fractions (width, height, x, y): the whole court with some air above the net, without a score banner. Without the file HS11 is near in every set and only the top 30% is cut off, which is wrong when the banner is at the bottom.
- **Find the rallies first:** `pretag_pair.py locate --match-id <id>`, after `view.json` and before `run`. The scoreboard can be about 20 seconds late, so a window counted back from the score change can miss the rally. Sonnet looks at one numbered picture per second and names the serve and the end; `run` then cuts clips and sheets to the rally only (of a rally longer than 23 seconds, the first 7 and last 12 seconds go on the sheets). On a trial of 15 rallies of 2017479, 13 were right within about a second and both misses were marked unsure. It cost about $0.23 at list prices.
- **Check what `locate` lists under `check_by_hand`** before `run`: unsure and missing times, and points entered late together (two score changes a moment apart; the strip then shows two rallies, and the second one is skipped as a correction). Look at frames with `frames.py` and correct `recordings/work/<id>/ai-pretag/pair/located.json`: `"s1r30": {"t_serve": 2280, "t_end": 2286, "sure": true}`, in seconds of the video file. An entry by hand also makes a skipped rally readable. Do this before `run`, not during it: stored answers are not read again.
- **What cannot be read** is skipped and listed: a rally whose picture stands still for more than half of its last 14 seconds, and one of less than 6 seconds between two score changes (a scorer's correction). Score, serve order and rotation of those rallies still come from the log and the line-up; see `scripts/score_log.py`.
- **Check the line-up against the first readings.** Run six rallies of a set, then read the notes in `pair/answers/`. "Line-up contradicted" from two readers means that the team sheet is probably wrong: look at the servers yourself, ask the user, correct the sheet, and read that set again. "Contradicts who served" on several rallies in a row means that the scorer swapped two points: the final score is right, but winners, servers and the rotation in between are not. Signs on video: who stands in reception, and whether the libero came on for our last server. Do not conclude that a team skipped a serve before you have checked for a swap. Ask the user, correct both winners (the tagger's **Wrong winner?**), and read those rallies again. If a team really did stand in another rotation, put it in `anchors.json` as an observed checkpoint: the line-up given to the models follows it from that rally on.
- **4K videos.** Used only when the local video is at least 2880 px wide; a 1080p video is read exactly as before. `fetch_video.sh` downloads 1080p by default, so 4K needs the original file in `recordings/video/`. The clips and contact sheets stay the same size. Only the close looks that are allowed anyway use the 4K picture: Codex cuts its zooms from it, and Neon's extra look is at the left or right half of the picture. So the number and size of the images should not grow. `pretag_pair.py run --no-4k` turns it off. Not yet compared with people's tags: 4K answers are stored with `"sharp": true`.
- **What the rules fix.** Our server comes from the team sheet and the score log. A shirt that is not on court (without a team sheet: not on the roster) is dropped. So is an ending that does not fit who served and who won.
- **What must match:** `outcome`, `player`, `server` and the receiver. Where they differ, the tag shows the whole answer that the others support most, and the doubt names what each reader said.
- **Colour.** Every rally is `low` by default, also when all agree. `merge --green` turns agreed rallies `high`. Use it only after a blind test against people's tags that were made without seeing AI suggestions. Even then a rally stays `low` when a reader could not tell, the pass grades or times differ, something was dropped, or no model read the player's number (named by elimination).
- **Public text.** Doubts are fixed sentences. The models' own descriptions stay in the private work folder.
- **Optional details** are asked for only with `PRETAG_DETAILS=1` (`pretag_pair.py run --details`). Only values that two models give alike are written. The rest is dropped without a doubt, so that the yellow notes stay about the basics.
- **After the merge, look yourself.** View every green on frames of the deciding moment, and turn it `low` when you do not see what it says. Then take the yellow rallies whose only doubt is a shirt number: cut 4 frames of about 560x420 px from the source video around the player, without scaling down. That settles most of them. Raise a rally to `high` only when you saw both the ending and the number.
- **None can tell:** the rally is left out, and an older AI tag for it is removed.

## Check your work

After each set, and before finishing:

```sh
python3 .agents/skills/volleyball-match-analysis/scripts/ai_tags.py validate --match-id <id>
```

Fix every problem it reports: invalid fields, shirts not on the roster, outcomes that don't fit who served and won. It ends with a count per set of high, low and untagged. Finish with a short report: rallies by confidence per set, line-ups found, and the patterns you were unsure about.
