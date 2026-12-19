# Local video analysis pilot (2017474, December 2026)

Question: can a fully local, open-weight pipeline (no paid API) extract reliable rally-level
volleyball evidence from our single-camera recordings, as an alternative to frontier models
(Claude, Gemini)?

Test match: 2017474 (HS11 vs MOVE HS 3, 1080p30, 1 h 51 min, 193 verified rallies).
Ground truth: the verified score flow in `recordings/matches/2026-27/2017474/rallies.csv`
(the winner of every rally, and the serving team, which follows from the previous winner).
Nothing here changes any tracked data. Raw outputs stay in `recordings/work/cv-pilot/`, which git ignores.

## Pipeline

| Step | Tool | Script |
|---|---|---|
| Ball tracking | VballNetV4c (ONNX, MIT), `asigatchov/fast-volleyball-tracking-inference` | vendor `src/inference_onnx_seq_gray_v2.py`; `merge_ball_csv.py` stitches pieces |
| Camera segments + empty-court plates | OpenCV ORB/SIFT, temporal median | inline in the session; plates feed `court_lines.py` |
| Court geometry (court→image homography per segment) | hand constraints on 2 reference plates + SIFT image→image | `court_lines.py`, `build_geometry.py` |
| Player detection + tracking | Ultralytics YOLO11m + ByteTrack (MPS) | `detect_players.py` |
| Rally events (rules) | own engine | `rally_engine.py`, `evaluate_engine.py` |
| Rally events (vendor rules) | vendor `track_calculator_with_court.py` | `to_vendor_inputs.py`, `run_vendor_and_score.py` |
| Serve detection (ball only) | own | `serve_flights.py` |
| Rally timing cross-check | referee whistles from audio | `.agents/skills/volleyball-match-analysis/scripts/whistles.py` |
| Local video-language judges | Qwen3-VL-8B-Instruct-4bit, Molmo2-8B-4bit via `mlx-vlm` | CLI only |

The vendor repository is not copied into this repo. Clone it (and run `uv sync`) into
`recordings/work/cv-pilot/vendor/` to reproduce.

## Findings

Geometry and tracking (these work):

- **Camera.** The camera moves: 10 stable segments in 2 views. Sets 1 and 3 use a corner view; sets 2, 4 and 5 are filmed from behind the HS11 endline. The camera follows HS11, and shirt colour confirms HS11 is on the camera side in sets 1, 2 and 4. Set 5 is not checked yet.
- **Court homography.** The end view fits within 5 px on 6 court points, and predicts the post bases 1 m outside the sidelines within 5 px. The corner view fits within 1 px on 5 constraints; only the post that people hide is off. One segment (2030–2150 s, the first rallies of set 2) has a poor link to its view.
- **Ball tracking.** VballNetV4c runs at about 65–75 fps on the M1 Pro CPU, and its trajectories are clean (an overlay shows complete arcs). A home-made colour+motion detector gave an earlier 82–89% rally recall; the generic COCO YOLO ball class finds the ball in only 4% of frames. Known issue: the vendor runner stops silently at random frames, so long videos must be run in chunks and stitched.

Rally-level semantics, scored against the verified score flow:

| Signal | Method | Result |
|---|---|---|
| Rally present | vendor rally classifier on VballNet tracks | set 1: 38/47 (81%) with 108 extra "rally" tracks; full match: 128/193 (66%) with 132 extra |
| Serving side | vendor trajectory serve-side classifier | 32/39 (82%), decided on 20% of rallies |
| Serve timing | first long flight after a whistle | median 2.3 s after the serve whistle (rules allow 8 s) |
| Serving side, all rallies | ball-only serve flight (size trend + court side) | 60/91 correct (66%); decided on 47% of rallies |
| Serving side, whistle-anchored | same | 41/57 (72%) |
| Serving side, high-confidence gate | whistle-anchored and strong size change | 20/21 (95%), about 11% coverage |
| Serving side | server position (player beyond end line) | about 50%: back-row receivers stand almost as deep |
| Touch side and touch sequence | own engine / vendor contacts on YOLO boxes | about 50% (chance): near/far players overlap in 2D |
| Point winner | final floor bounce in court coordinates | 3/4 correct, but only 8% coverage |
| Touches | vendor RAVEL-VB-013 player+ball+touch model | 0 touches detected in 105 s of play (beach-trained, does not transfer) |
| Actions (serve/receive/set/spike/block) | `masouduut94/volleyball_analytics` YOLOv8 action detector (GPL-2.0, broadcast-trained; weights pickle-scanned before loading) | rallies 1–15: serve side 8/12 (67%) with a near-side bias (21–23 false "serve" boxes in single rallies); 2 spikes, 15 sets, 23 receives in 345 s of play, so most touches are missed |

Local video-language models as rally judges (same 5 rally windows Gemini judged):

| Model | Serving team | Winner | Notes |
|---|---|---|---|
| Qwen3-VL-8B (MLX 4-bit) | 1/5 | 3/5 | says HS11 served every time (right only on the one HS11 serve); names the libero as server; invents off-roster numbers; 3–4 min per rally |
| Molmo2-8B (MLX 4-bit) | 1/1 tested | 1/1 | no native video in mlx-vlm (16 stills); nonsense timestamps; invented shirt; 7 min |
| Gemini 3.8 Flash (YouTube clip, 5 fps, earlier run) | 5/5 | 5/5 | for comparison only; not local |

## Verdict

Local, off-the-shelf models are reliable here for geometry and timing only:

- camera segments
- court homography
- ball trajectories
- rally windows
- serve timing anchored on whistles

They are not reliable for rally semantics on this footage:

- serving side: 66–82%, or 95% at low coverage
- who touched the ball, or how often
- end type
- shirt numbers

Local open video-language models are clearly worse than Gemini on the same clips.

Getting local semantics to "reliable" needs training on our own camera setup. The closest starting point is the `volleyball_analytics` action detector: its labelled datasets are published, so a fine-tune on its data plus a few hundred of our own labelled frames is the cheapest route. The open tooling exists: VAA for annotation, and the VballNet and RAVEL training code. The cost is labelling: roughly 1–2 matches of touch-level labels (several hundred contacts) to fine-tune a touch/side model, then measuring on a held-out match.

## Recommended use

1. **Keep the local layer.** Ball tracking, court geometry and rally windows run at no cost. Use them to cut rally clips, provide timestamps and serve windows, and draw court-coordinate overlays.
2. **Send semantics to a judge that measures well.** Either Gemini on the locally cut rally clips at 5 fps (paid tier), or a short human tagging pass on the pre-cut clips.
3. **Treat a local touch model as a training project** with its own labelled data budget, not an off-the-shelf swap.

## Gemini 4 on the paid API (same match, set 1 rallies 1–15)

Scripts: `gemini_eval.py` (public YouTube URL only, spending cap, per-request token ledger) and
`score_gemini_eval.py`. Prices are the Standard paid tier (aistudio.google.com/docs/pricing, read 2026-12-19). Thinking tokens bill at the output rate.

| Model / mode | Rallies found | Serving team | Winner | Cost (15 rallies) | $ per rally | Time |
|---|---|---|---|---|---|---|
| 3.8 Flash, YouTube only (6 min window, 2 fps, 1 request) | 15/15 | 15/15 | 15/15 | $0.061 | $0.004 | 41 s |
| Neon, YouTube only (thinking cap 4096) | 15/15 | 15/15 | 15/15 | $0.343 | $0.023 | 60 s |
| Carbon, YouTube only | 15/15 | 15/15 | 15/15 | $0.412 | $0.027 | 64 s |
| 3.8 Flash, judge on locally cut rally windows (5 fps) | 15/15 | **9/15** | 15/15 | $0.144 | $0.010 | 190 s |
| Neon, judge (9 disputed rallies only) | 9/9 | 9/9 | 9/9 | $0.547 | $0.061 | 172 s |
| Carbon, judge (9 disputed rallies only) | 9/9 | 9/9 | 9/9 | $0.530 | $0.059 | 123 s |

- **Serving team and winner.** The scoreboard overlay is visible, so these two are easy whenever the model sees a long window: every model reports the score after each rally.
- **Flash in judge mode.** With only one rally in view, Flash mislabelled 6 HS11 serves as MOVE serves, all marked "high" confidence. In the set 1 corner view the HS11 server is often out of frame. Neon and Carbon got all 9 short clips right.
- **How the point ended.** There is no ground truth yet. Neon and Carbon agree on 11/15 rallies in YouTube-only mode, and Flash and Carbon on 9/15. All three agree that the current export's "kill" label is wrong for at least rallies 2 (ace), 3 (ace for Neon and Carbon) and 9 (attack error). A human check of the 9 disputed rallies decides between the models.
- **Neon thinking.** With no thinking cap, Neon spent its whole 12k output allowance on thinking and returned nothing ($0.38 wasted). Even with a 4,096 cap it used about 7k thinking tokens.
- **Judge mode cost.** Cutting the video locally and judging rally by rally costs 2–2.5x more per rally than one long YouTube request with Gemini 4. It only helped where a rally needed closer viewing.

Full-match estimate at these rates (193 rallies): Carbon YouTube-only ≈ $5, Neon ≈ $4.5, 3.8 Flash ≈ $0.8 (≈ $1.6 after the 2027-01-01 price rise).
Judge mode with Carbon or Neon would cost ≈ $11–12 per match.

### End type against human labels (9 disputed rallies, owner-labelled 2026-12-19)

| Model | YouTube only | Judge on local rally windows |
|---|---|---|
| 3.8 Flash | 1/9 | 4/9 |
| Neon | **7/9** | 8/9 |
| Carbon | 6/9 | 8/9 |

- **The other 6 rallies** were labelled identically by all three models in YouTube-only mode. If those 6 are right, Neon YouTube-only scores about 13/15 and Carbon about 12/15.
- **Neon's two YouTube-only misses** are an attack error and an attack kill that it called block points. In both, the right team still gets the point.
- **Self-reported confidence does not flag errors.** Neon's misses were marked "high", so confidence cannot be used to pick rallies for a second look.
- **Verdict on price and value:** Gemini 4 Neon on the YouTube link only, with a thinking cap. That's about $0.023 per rally, roughly $4.50 per match. Rally-by-rally judging adds one more correct rally out of 9 at 2.6 times the cost.
- **Not suitable:** 3.8 Flash is too unreliable for end types.

## Gemini 4: individual player actions (same match, set 1 rallies 1, 3, 4, 5, 8, 11)

Mode `actions` in `gemini_eval.py`: one request per rally on the locally cut window of the public YouTube video.
- Settings: 5 fps, HIGH media resolution (to read shirt numbers), thinking capped at 6000 (loosely enforced).
- The HS11 roster numbers and libero go in the prompt.
- Every contact is coded with team, skill, shirt (only if readable) and outcome, using the repo's player-evidence rubric.

Automatic checks are in `score_actions.py`. There is no contact-level ground truth yet; an owner check is pending.

| | Neon | Carbon |
|---|---|---|
| Cost | $1.06 ($0.177/rally) | $0.89 ($0.149/rally; far fewer thinking tokens) |
| Serving team / winner | 6/6 / 6/6 | 6/6 / 6/6 |
| Contacts coded | 39 (6.5/rally) | 41 (6.8/rally) |
| Illegal touch sequences | 0 | 0 |
| HS11 contacts with a shirt read | 11/21 (52%) | 14/21 (67%) |
| HS11 shirts on the official roster | 11/11 | 14/14 |
| Same HS11 server within one service turn | yes | yes |
| Opponent shirts read | 0 | 0 |
| HS11 lineup at serve | not given | not given |

- **Agreement between the models:** 38 contacts align by time and team. The skill matches on 36 of 38; where both read a shirt, it matches on 10 of 10.
- **Shared flag:** both models credit the libero with a point-winning "attack". The prompt counted free balls sent over as attacks, so this may be a free ball rather than a rule violation.
- **Price:** high-resolution, rally-by-rally coding costs about $0.15–0.18 per rally, roughly $30 per match, with Carbon cheaper than Neon here.

### Player actions against owner labels (same 6 rallies, labelled 2026-12-19)

The owner labels cover four things: the HS11 server, the HS11 receiver and reception grade on opponent serves, the terminal action, and the player who made it. Sets, digs and blocks are not labelled.

| Check | Neon | Carbon |
|---|---|---|
| HS11 server shirt (3 HS11 serves) | 3/3 | 3/3 |
| Terminal action type (all 6) | 6/6 | 6/6 |
| Terminal HS11 player shirt (3) | 2/3 (1 not read) | 1/3 (2 not read) |
| HS11 receiver shirt on opponent serves (3) | 0/3 (none read) | 0/3 (**2 wrong numbers**) |
| Reception grade (3) | 2/3 | 2/3 |
| Shirt numbers read that can be checked: right / wrong | 5 / 0 | 4 / 2 |

- **Libero attack.** The owner labels confirm the libero's point-winning attack in rally 5, so it was not a rule violation.
- **Shirt numbers.** Neon never gave a wrong number among those that could be checked; it leaves numbers out when unsure. Carbon reads more numbers but named a wrong receiver twice.
- **Verdict.** For player statistics a wrong name is worse than a missing one, so Neon is the better choice despite Carbon's lower cost here.
- **Weak spots (both models):** identifying the receiver on opponent serves, and opponent numbers. HS11 line-ups at the serve were never given.
