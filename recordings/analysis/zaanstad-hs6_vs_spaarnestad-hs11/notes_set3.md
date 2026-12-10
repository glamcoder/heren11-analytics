# Set 3 notes (Spaarnestad = us, RIGHT side; Zaanstad LEFT). Result 20-25, set lost.

Rally log: rallies_set3.csv, 45 rallies (20 + 25 points). Final row 20-25.

## How the log was built (read this first)
- Scoreboard (score/changes.csv #52-#73, board_004/005) gives checkpoints only. Winners per rally were derived from the checkpoint score deltas, the rule "the team that serves next won the previous point", and video cues: our huddle at the net (= our point), our server at the right end line, whistles (audio/whistles.csv), time-outs.
- The scoreboard can lag the real score by 1-2 points, and several checkpoints add 2-3 points at once. Within such windows the order of Zaanstad/our points is inferred with the serve rule. It is consistent with every checkpoint, but low confidence.
- Timestamps t_serve/t_end are approximate (+-5-10 s), from 4 s sampling (frames every 4 s, crop 300:250:980:240).
- Outcome = `unknown` in all rows, `player` and `tags` empty. Camera is at the far side/corner at 720p: players are ~40 px tall, the ball is mostly lost, shirt numbers are unreadable (only #200 green libero is readable at times). Nothing was guessed.
- Confidence: winner+score high for the score sequence as a whole; rally order and timing low-med. Two rallies have a visible ending (R18 4208 and R26 4392: ball lands in our court) = med.

## Key facts
- Set 3 ran ~3738 (first point) to ~4975 (last point, 1:22:55). Set cards show at ~4980. Set start: scoreboard reset 0-0 at 3739 (#52).
- Us serving: 20 rallies, 10 won (50%). Zaanstad serving: 25 rallies, we won 10 (side-out 40%, i.e. Zaanstad held serve 60%). Rally 1 serve assumed Zaanstad (not seen).
- Our runs: 6 points R3-R8 (0-2 -> 6-2, 3815-3931); 3 R15-R17 (8-6 -> 11-6); 3 R19-R21 (11-7 -> 14-7). Max lead +7 at 14-7 (4262) and 15-8 (4296), 16-9.
- Zaanstad runs: 4 points 17-10 -> 17-14 (R28-R31, 4420-4518); then R33-R37 (4625-4746) 5 straight after our break, turning a +4 lead into a 18-19 deficit; 19-20 -> 19-22 (3 of 4); final 20-22 -> 20-25 (3 straight, R43-R45).
- Turning point: score 18-14 at ~4548; a long break/time-out (team huddle at our bench ~4575-4620). We then lost 5 in a row (18-19 at ~4746). Second time-out of ours ~4852-4882 at 19-22; we pulled one back (20-22) then conceded the last 3.
- Late set: we stayed in only on short side-out chances; Zaanstad held serve twice in a row to finish (R44, R45).

## Patterns (visual, low confidence)
- Our best phase: 1-2 -> 6-2 (3797-3931) with our serve holding 5 times in a row; and 8-6 -> 14-7 (4048-4262). Our serving streaks produced both leads (serve pressure worked when we kept serving). Concretely, 10 of our 20 serves won.
- Zaanstad's runs came when they held serve repeatedly; in the 17-14 and 18-19 runs we got no side-out in 4-5 attempts. We could not see what receive pattern failed (receivers unreadable). The camera does show our back row deep in the right-hand court and Zaanstad attacking from the left; two of Zaanstad's points ended with the ball on our floor deep (4208, 4392).
- Libero (green #200 readable at 3740-3760, 4300s and 4700s) is on court most of the time; green shirt on sideline at ~4144-4230 and ~4420-4440 suggest a libero/sub change or the libero resting. Not verified.
- Our huddle at the net after most side-outs (3820, 3876, 3932, 3992, 4048, 4096, 4132, 4188, 4228, 4296, 4412, 4548, 4768, 4904) is a good visual marker of our points.
- No rotation or receiver-targeting analysis possible: positions are visible but numbers are not.

## Timeline of events (h:mm:ss)
- 1:02:19 reset 0-0; 1:02:37 Zaanstad 1-0 (us 0-1); 1:03:15 s 2-1 for Zaanstad.
- 1:03:35 first jump serve seen (our server), 1:03:40 huddle.
- 1:08:30-1:09:10 (4110-4160) break before R17, possible sub.
- 1:15:30 (4530) 18-14 lead; 1:16:15-1:17:00 team huddle/time-out (4575-4620).
- 1:20:40 (4852) second time-out, 19-22.
- 1:22:55 25-20 Zaanstad (set over), set cards at 1:23:00.

## What could not be seen
Server and attacker numbers, how each point was won (kill/block/error), reception quality, set distribution. Recommend a camera at the end line or elevated behind our baseline.
