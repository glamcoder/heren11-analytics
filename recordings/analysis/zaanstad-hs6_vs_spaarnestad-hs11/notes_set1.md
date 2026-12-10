# Set 1 notes: Zaanstad HS 6 25 - 18 Spaarnestad HS 11 (we are on the right of the overlay, guest)

Score in rallies_set1.csv is us-them; final row 18-25. 43 rallies (set ~0:18:10 first serve to ~0:38:05 last point; set-summary card "1:0" at 0:38:20).

## Visibility and method (be sceptical of this log)
- Camera: low far corner, 720p. Our court is the near half and is clearly visible (formation, who serves, receive stance, huddles). Opponent court is tiny (~25 px per player). The net and ball contacts are NOT readable at the sampling used.
- The overlay is updated by hand every 2-3 points, so 21 checkpoints (score/changes.csv) fix the score only at 0:18:31, 0:18:50, 0:20:08, 0:20:25, 0:23:11, 0:23:59, 0:24:14, 0:25:55, 0:27:05, 0:27:59, 0:28:46, 0:29:48, 0:30:12, 0:31:28, 0:32:55, 0:33:22, 0:34:05, 0:34:26, 0:37:56, 0:38:11.
- Every rally therefore got: winner (by the side-out logic, i.e. who serves next, checked against checkpoints; the order of points inside a checkpoint gap is inferred from where our server stands at the right end line and from net huddles at rally ends), approximate times (+-10 s, many are interpolated), and outcome=unknown. I sampled the whole set at 1 frame/2.5 s on a court crop, not per-rally zoom passes.
- Rows with confidence low: order of points inside a gap and times are estimates. Rows with confidence med: we saw our serve toss or a huddle at the stated time. No row is "high".
- Shirt numbers: none read with enough certainty per rally, so `player` is empty everywhere. Seen at least once: libero #200 (green, readable close to the camera at ~0:36-0:38), #262 on court around 0:31:30-0:32:50 (large back-row player, readable), subs/bench #36 and #63 on the sideline in front of the camera, a long-haired server close to the camera at the right end line (number partly visible, looks like 1x1/12x, not logged). Recommend a higher, centred camera and a zoomed second pass.

## Patterns (reliable ones, from the score)
- Zaanstad run 1-1 to 10-2 (9 of 10 points, 0:18:50 to ~0:23:00). Our time-out around 0:21:30 (huddle 1290-1322 s) came at 2-8 and did not stop the run: two more Zaanstad points followed (9-2, 10-2). First sign of life only at 0:23:50 (4-10).
- Our best stretches: 4-10 to 7-12 (we gained 5 of 8 points, 0:23:00-0:27:00) and 13-21 to 18-22 (we won 5 of the last 9 points before the end). Zaanstad's 21-12 to 21-15 gap came from our service runs (serving points 14-21, 15-21).
- Zaanstad finished 24-18 to 25-18 with three straight points (rallies 41-43) after our long rally at ~0:37:02-0:37:32 (rally 41, 30 s, lost).
- Side-out versus break point (inferred, indicative only): when we served (19 rallies) we won 9 (47%); when Zaanstad served (24 rallies) they won 15 (63%), so our side-out rate was only 9/24 (38%) and Zaanstad side-out 10/19 (53%). Zaanstad held their serve far more often than we held ours.
- Early deficit decided the set: 1-1 to 2-10 is a 9-1 run. Receive errors/serve pressure cannot be separated from this footage; the near court shows us in a standard W receive with libero #200 front-left.
- Libero #200 left the court between about 0:34:00 and 0:36:00 (not seen during 2040-2157 s) and came back at ~0:36:00 (seen #200 at 2222 s); we were 15-21 then 18-22 in that stretch.
- Substitutes (#36, #63, others) wait at the near sideline; no substitution moment was caught reliably.

## Timestamps worth a look (h:mm:ss)
- 0:18:10 first serve by us (jump serve).
- 0:20:07 and 0:20:22 Zaanstad huddles; 0:21:30 our time-out at 2-8.
- 0:23:44-0:24:00 first back-to-back scores (3-10, 4-10).
- 0:26:55-0:27:05 5-12 to 7-12 service run.
- 0:32:30-0:34:00 21-12 to 15-21 mini comeback (service points at ~0:33:50 and ~0:34:10).
- 0:37:02-0:37:32 long rally ending in 18-23 (also libero #200 on court).
- 0:38:07 set ends 18-25.

## Could not see
- How any rally ended (kill, block, error). All outcomes are unknown.
- Which of our players served, scored or erred (numbers unreadable at distance).
- Zaanstad's rotation and server order; our rotation order (not tracked).
