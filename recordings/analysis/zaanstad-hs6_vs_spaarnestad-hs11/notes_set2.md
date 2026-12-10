# Set 2 notes: Spaarnestad HS 11 (us, LEFT) vs Zaanstad HS 6 (RIGHT). Result 21-25 (we lost)

Files: `rallies_set2.csv` (46 rallies, last row 21-25). Set span on video: pre-set 0:39:54 (board 0-0), first serve ~0:40:36, last point ~1:00:02, handshakes/set card from ~1:00:06.

## How the log was built (read this first)
- Camera: low far corner, 720p. Zaanstad (right side, near the camera: black/navy shirts, yellow libero #11, single-digit numbers 2-6, 11, 12) is readable. **We are on the far left at the net and are 15-20 px tall: no shirt number (not even #200 / #243) could be read at any point.** The `player` column is empty in every row. Our own serves happen at the far-left end line, off the useful part of the frame, and are not visible.
- Scoreboard is hand-updated every 2-3 points, lags the real rally by 1-12 s, and sometimes skips (checkpoints: 0-0 at 0:39:54, then 0-1, 1-1, 1-4, 1-5, 4-6, 5-7, 6-7, 6-8, 7-9, 8-9, 8-10, 10-10, 10-11, 11-13, 11-14, 12-15, 14-18, 15-19, 15-20, 17-20, 18-20, 18-21, 19-24, 20-24, 21-24).
- Every rally got an overview pass (0.5 fps court crop, 36 s per sheet) over the whole set. Endings (ace / kill / block / error) were **not identifiable**, so every row has `outcome=unknown` and empty `actor`. Winner comes from the score; serving team = winner of the previous rally.
- Confidence:
  - rallies 1-10 (0:40:36 to ~0:44:30), `med` or `low`: serve times seen on video (Zaanstad server waiting right of the court with the ball, whistle at serve), points cross-checked with board.
  - rallies 11-45 `low`/`med`: derived from board checkpoints. A single-point checkpoint gives a certain winner (`med`, timing +-5 s). Where a checkpoint block holds 2+ points (e.g. 14-18, 19-24, 11-13) **the order of winners and the times are inferred** (evenly interleaved) and so `serving` for those rows is also inferred. Team-level stats below are therefore indicative only.
  - Last point (rally 46): 21-25 per the set summary card (25-21 home-guest). The board showed 22-25 at 1:00:12 (change #49); this is a scorer error/correction, the set card and the brief say 21-25.
- Rally 7 detail: the board still said 1-5 at 0:43:26 while the video shows Zaanstad serving at ~0:42:54-0:43:02, so the board lagged by ~1 point there.

## Patterns (reliable at checkpoint level)
- Zaanstad led from 0-1 to the end, except ties at 1-1 and 10-10. We never led.
- Worst phase: 1-1 to 1-6 (0:41:25 to 0:43:15): five straight Zaanstad points while they served (3 serves seen back to back: 0:42:44, 0:42:54, 0:43:02; Zaanstad server holds long, short rallies, so serve + first-ball problems on our reception). Best phase right after: rallies 8-10 (~0:43:26 to 0:44:30) we win 3 in a row from 1-6 to 4-6, started by a ~30 s rally (0:43:26-0:43:58, ball lands in the Zaanstad court) that ended our deficit run.
- Mid-set battle: 4-6 to 10-10 (0:44:30-0:48:36) we outscored them 6-4. We equalised 10-10 at ~0:48:30 (board 0:48:36, two quick points) and that was the high point of the set.
- Zaanstad pulled away in the 11-13 to 14-18 stretch (0:50:40 to 0:53:40) and 17-20 to 19-24: they took 3 of the 4 points between 18-21 (board 0:57:13) and 19-24 (board 0:58:24), i.e. the set was decided in ~70 s. Only 21-24 and 20-24 were saved before the final point.
- Side-out / break-point (inferred ordering, so +-3 points): when Zaanstad served we won about 56% of rallies (14 of 25 serves); when we served we won about 33% (7 of 21). So our reception/side-out was acceptable; our own serve and break-point phase (serve pressure, block-defence) is the gap: Zaanstad held serve more easily than we did.
- Longest streaks: Zaanstad 5 in a row (rallies 3-7, 1-1 to 1-6, observed); ours 3 in a row (rallies 8-10, 1-6 to 4-6, observed). Later streaks are only visible at checkpoint level: Zaanstad +3 vs our +1 from 18-21 to 19-24, +3 vs +2 from 12-15 to 14-18; ours +2 from 8-10 to 10-10 and +2 from 15-20 to 17-20.
- Zaanstad's serving: a bald server in black holds serve for several points in the opening stretch; their yellow libero #11 and navy #3/#5/#6 are the visible passers and net players. Nothing more specific could be read about their rotation.
- Pauses: dead time 0:39:54 to ~0:40:36 before the first serve (0-0); a stoppage with Zaanstad players gathered round a red-shirted coach near the bench at ~0:59:54-1:00:00 (21-24), probably a Zaanstad time-out, not confirmed.

## What could not be seen
- Shirt numbers of our players: none. No individual attributions, no rotation/receiver observations for us.
- Point-ending actions for both teams (net, far court and our back court are hidden by the camera angle and distance). `outcome=unknown` everywhere, `tags` empty.
- Our service sequence (out of frame), our time-outs (not confirmed).

## Recommendation
For the next match place the camera behind our end line or at mid-court height (raised, on a tripod) so both teams are the same size and the net is visible, otherwise the individual analysis stays impossible.
