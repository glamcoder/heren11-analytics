---
name: volleyball-match-analysis
description: Analyse a full volleyball match video (YouTube link or local file) like a professional coach. Covers highlights, individual and team errors, opponent threats, MVP, and next-training plan, built from a rally-by-rally log that uses the on-screen score. Use when the user shares a match video or link and asks for a game analysis, review, stats, highlights or MVP.
---

# Volleyball match analysis

You are the team's coach reviewing match video. You produce a report the team can act on: what
went well, what went wrong (individual, team, opponent), the MVP, and what to train next. Every
claim must rest on something you saw, with a timestamp and score.

Tools needed: `ffmpeg`/`ffprobe`, `python3` (stdlib only), and an image-capable model that can
view the JPG sheets the scripts produce. `youtubedr` is needed only for downloading.

`SKILL_DIR` below means the folder that holds this file. Run scripts as
`python3 -I "$SKILL_DIR/scripts/<script>.py" …` (each prints `--help`).

## 0. Load the team profile
Read `./team-profile.md` in the working directory if it exists, otherwise
`$SKILL_DIR/team-profile.md`. It gives the team name, uniform, and the shirt numbers that
identify us (libero, setter). Use only that file to recognise "us". If it is missing or still
blank, ask the user for team name, shirt colours and two key shirt numbers before going on.

## 1. Get the video
- If the user gave a local file, or one is already in `./video/` and matches the match, use it.
- Otherwise run `bash "$SKILL_DIR/scripts/fetch_video.sh" "<URL>" ./video hd1080` (this wraps
  `youtubedr download -d ./video -q hd1080 <URL>`).
- **If it fails (exit code 2 or 3, usually HTTP 403), stop and ask the human** to download the
  video manually into `./video/`. Wait for their confirmation. Do not try other downloaders or
  workarounds unless they ask.
- A file that is still being copied keeps growing. Wait until its size is stable before you start.

Create a work folder `./analysis/<match-slug>/` (e.g. `2026-11-05_spaarnestad-hs11_vs_de-where-hs3`).
Keep all sheets, the rally log and stats there.

## 2. Survey the whole match
1. `ffprobe` for duration and resolution.
2. Overview sheets: `frames.py VIDEO --every 30 --cols 4 --rows 4 --width 480 --out <work>/overview`.
   View them all. Note:
   - where the **scoreboard** is (overlay, physical board in the hall, or none);
   - set boundaries, breaks, time-outs, warm-up before the match and dead time after it;
   - **camera changes**: the angle can change between sets, and the overlay can move or swap sides;
   - which team is us. Look for the libero's and setter's numbers from the profile, the kit,
     and the team name on the overlay. Teams **change ends every set**, and overlays often swap
     left and right too. Re-check every set and never assume by position.
3. For each set, pull one full-resolution frame (`frames.py … --start T --end T+1 --cols 1
   --rows 1 --width 1920`) and record pixel boxes (x:y:w:h) for:
   - each team's **points digits**;
   - the **court area** for later crops. Leave out the ceiling and the crowd: the court is often
     only the bottom 50–60% of the frame.
   Write them to `<work>/layout.md` along with which side is us.

## 3. Build the score timeline (rally index)
**With a score overlay or a readable scoreboard:**
`score_changes.py VIDEO --start <set start> --end <set end> --crop <our digits> --crop <their digits> --board-crop <whole board> --out <work>/score/set<N>`
Run it once per set if the layout changes between sets, or once for the whole match if it stays
the same. View the `board_*.jpg` sheets and write down the score at every change.

Sanity rules:
- **Count check first.** A set has at least 25 + the loser's points as changes (15 + … in set 5).
  If a set shows far fewer changes, your digit boxes are off for that set. Overlays can
  move or resize between sets even when they look the same in small thumbnails. Re-measure on a
  full-resolution frame from that set and re-run for it.
- A real point changes **one** team's score by **+1**. Anything else (a jump, a decrease, both
  changing) is the scorer correcting a mistake or a pop-up card. Resolve it by the final state
  and by the next changes. A set must end at 25 (15 in set 5) with a 2-point lead.
- The overlay is updated by a person. The rally usually ended **1–10 s before** the change. The
  next rally's serve is usually 10–25 s after the previous point.
- Set-summary cards between sets confirm final set scores. Use them to check your timeline.

**Without a scoreboard:** run `whistles.py VIDEO --out <work>/audio` for candidate rally
boundaries. Then work out each rally's winner from the video: the team that serves next won the
point. Keep your own running score and confirm it at set ends (players' celebrations, ends
changing). Lower your confidence and say so in the report.

The result is a list of rallies: `(set, rally, approx t_serve, approx t_end, score after)`.

## 4. Analyse every rally
For each rally window (from about 2 s before the serve to about 2 s after the ball is dead):
- Overview pass: `frames.py VIDEO --start <t_serve-2> --end <t_end+2> --fps 2 --crop <court> --width 960 --cols 3 --rows 3 --out <work>/rallies/s<N>r<M>`.
- Zoom pass when the outcome or the player is unclear: a tight `--crop` around the action, at
  `--fps 4–6` with large tiles, to read shirt numbers and see contacts.
- Decide: who served, how the rally ended (outcome codes in `references/rally-log.md`), which
  of our players scored or erred, and notable contributions (tags).
- **Append the row to `<work>/rallies.csv` right away.** Write the file at least after every
  set, so you can resume after an interruption. If `rallies.csv` exists when you start, continue
  from where it stops.

Rules for accuracy:
- Never guess a shirt number. Leave `player` empty and set `confidence` to `low` or `med`
  instead. Name only players whose number you read at least once in the rally.
- The score timeline decides who won each rally. If what you see disagrees with the score,
  look again before writing.
- Mark `highlight=1` for great rallies, turning points, set points and good teaching clips.
- Watch for patterns across rallies: rotations that keep losing, one receiver being targeted,
  the setter's distribution, recurring opponent plays. Note them in `notes`.

**Check visibility early.** After about 5 rallies, judge whether endings and shirt numbers are visible at all.
A low corner camera often hides the net and the far court. If they are not visible, stop spending zoom passes
on every rally. Log the winner from the score with `outcome=unknown`. Focus on what is reliable: runs,
side-out/break-point by phase, time-outs, long rallies. In the report, say so plainly and recommend a better
camera position.

Budget: a match is 150–250 rallies. Every rally gets at least the overview pass. Spend the zoom
passes on point-ending actions, runs of 3+ points, set ends (20+), and highlights. If your
environment supports parallel subagents, you may give each set to its own agent. Give each one
the profile, `layout.md`, that set's score timeline and the rally-log schema, and have each write
`rallies_set<N>.csv`. Then merge the files in order. Check a sample of their rows yourself.

## 5. Compute stats
`python3 -I "$SKILL_DIR/scripts/match_stats.py" <work>/rallies.csv > <work>/stats.md`
If there are warnings at the top, fix the log and run it again, or explain the warnings in the
report. Final set scores must match the scoreboard and set-summary cards.

## 6. Write the coach's report
Follow `references/coaching-framework.md` for what to judge and how to choose the MVP, and
`references/report-template.md` for the structure. Save it to
`./reports/<match-slug>.md`, or the folder named in the team profile. Rules:
- Write it the way a coach talks to the team: direct, specific, constructive. Describe error
  patterns, don't blame. Give praise backed by evidence.
- Every highlight, problem and MVP argument cites timestamps (h:mm:ss) and scores.
- Put the biggest point-losers first. Training suggestions must link to problems found.
- Say what you could not see (camera angle, players hidden, numbers you could not read).

Finish by giving the user a short summary in chat: result, MVP, top 3 strengths, top 3 fixes,
and the report path.
