# Set 4 notes: Spaarnestad HS 11 (us) vs Zaanstad HS 6, lost 18-25 (match 0-4)

Set runs about 1:24:00 to 1:43:27 (final score card on screen at 1:43:27 / 6207 s). Spaarnestad on the LEFT of the board, Zaanstad RIGHT. 43 rallies in `rallies_set4.csv`, last row 18-25.

## How the log was built (read this first)
- Board checkpoints (score/changes.csv #75-#98, read from board_005-007) give the score every 1-3 points; the board lagged the real rally end by about 1-20 s.
- Rally winners inside multi-point blocks were ordered by who was serving: next server = winner of the previous point. Zaanstad's server stands at the RIGHT end of the picture (readable Zaanstad numbers #2, #3, #6, #12 on shirts). Whistle times (audio/whistles.csv) were used to place serve and end times.
- Blocks where both teams scored and the order was inferred: 4-1 to 6-3 (T,T,U,U), 8-11 to 9-14 (U,T,T,T), 9-15 to 10-17 (T,T,U), 11-20 to 12-21 (U,T), 12-21 to 14-22 (U,U,T). Treat these orderings as medium/low confidence.
- All times are approximate (+/- 5-10 s). All rows: confidence=low, outcome=unknown.

## Visibility: poor
- Camera sits at the Zaanstad end/side, low corner, far from the net. Our team plays on the far side, players are a few pixels tall, the net and attack contact are not visible, and our 3-digit shirt numbers are unreadable. Even Zaanstad's 1-2 digit numbers are only readable on the server at the right edge.
- Therefore no kill/ace/block/error classification, no player attribution, and no tags. Only winners, serving side, runs, time-outs and long rallies are reliable. Recommend a camera on the end line / elevated behind our bench side, or from the scorer's table height.

## Match flow
- Start: 0-1, 1-1, then 3-0 run to 4-1 (1:26:16) on our serve. 6-3 at 1:28:04 (our best lead, +3).
- Zaanstad levelled 6-6/6-7 on #6 serving (3 straight, 1:29:31-1:29:56), we answered 7-7, 8-7, then lost 8-8, 8-9, 8-10, 8-11 (3 straight again, 1:31:30-1:32:31).
- Zaanstad huddle/time-out ~1:32:38-1:33:20 at 8-11 (players #6, #2, #11 gathered).
- Turning point: from 9-11 to 9-17 Zaanstad won 6 straight (about 1:34:30-1:36:40), most of it on #3's serve (long serving stint, #3 visible at the right end from about 1:34:10 to 1:36:45). We broke #3's serve once (10-17, ~1:36:40) then lost 10-18, then #12 served 10-19, 10-20 (1:37:12-1:37:50). Set effectively lost here.
- Zaanstad huddle ~1:38:00-1:38:35 at 10-20.
- Late: we won 11-20, 12-20, lost 12-21, 13-21, 14-21, 14-22, then Zaanstad 14-24 (7 set points at 1:41:18). We saved with 4 straight points (15-24, 16-24, 17-24, 18-24, 1:41:50-1:43:00) but lost the last rally (~1:43:08-1:43:24).

## Patterns (from score and serve side, medium reliability)
- Side-out (Zaanstad serving, we win the rally): 8/25 = 32%. This is the main problem. Zaanstad's serving runs: 0-6 (9-11 to 9-17), 0-3 (8-8 to 8-11), 0-3 (6-4 to 6-7), 0-3 (10-17 to 10-20), 0-2 at the end. The #3 and #6 servers were not broken for several rallies in a row; this suggests reception or first-ball problems, but the camera does not show who was receiving.
- Break points (we serve, we win): 10/18 = 56%, healthy. Three of our four runs were 3-4 straight. Our serving was not the issue.
- Of our 18 serves we lost the rally 8 times (Zaanstad side-out 44%).
- Our longest run: 4 (14-24 to 18-24). Their longest: 6.
- Long rallies (above ~20 s): rally 7 (5206-5233, 4-3 for them), rally 21 (5616-5640, with Zaanstad libero diving), rally 13, rally 37, rally 39. Zaanstad libero (yellow #11) is visible digging often.
- Rotation / receivers: could not be read (no numbers on our players visible); no per-receiver targeting claims possible.

## What could not be seen
- Rally endings, contacts, who erred, our shirt numbers (including libero 200 and setter 243), our rotation, blocks.
- Whether the Zaanstad huddles were time-outs or substitution breaks; who called them.
- Exact serve/end times (board lags, only whistles to anchor).

## Highlights flagged
- Rally 39 (6088-6110): set-point save at 14-24, start of 4-0 run.
- Rally 43 (6188-6204): final point, set and match over.
