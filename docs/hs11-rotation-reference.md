# HS11 rotation reference / Расстановки HS11

Status: owner-confirmed team conventions, 11 December 2026; reference for future rotation analytics and video annotation. This is a tactical reference, not measured match evidence or a production recording schema change.

Source: the team owner's description and twelve distinct before-play serve/receive screenshots from [Volleyball 15 Rotation](https://volleyball-15-rotation.vercel.app/). The owner also supplied the [JavaScript bundle](https://volleyball-15-rotation.vercel.app/assets/index-B_GaCJmD.js); the tables below are transcribed from the screenshots and the owner's explanation, not extracted from the JavaScript. No app assets or player images are copied into the repository. The extra receive-R6 screenshot agrees with the first.

## Naming and service order

Use the app/team convention **R1, R2, R3, R4, R5, R6**, not the setter's official zone number. In English call these rotations; in Russian use «расстановка №1» through «расстановка №6». Zone 1 is right back, 2 right front, 3 middle front, 4 left front, 5 left back, 6 middle back, as viewed from the team's side looking toward the net.

Role codes (slots, not player identities):

| Code | English | Русский |
|---|---|---|
| S | Setter | Связующий |
| OPP | Opposite (diagonal) | Диагональный |
| OH1, OH2 | Outside hitters 1 and 2 | Доигровщики 1 и 2 |
| MB1, MB2 | Middle blockers 1 and 2 | Центральные блокирующие 1 и 2 |
| L | Libero | Либеро |

Standard underlying service-slot order: **S → OH1 → MB2 → OPP → OH2 → MB1 → S**. The official rotation slots below are derived from that order and the owner's confirmed starting setter zones; the libero replaces an eligible back-row middle, but is not a permanent additional service slot.

| Rotation | Zone 1 / service slot | Zone 2 | Zone 3 | Zone 4 | Zone 5 | Zone 6 | Libero replaces in receiving reference |
|---|---|---|---|---|---|---|---|
| R1 | S | OH1 | MB2 | OPP | OH2 | MB1 | MB1 |
| R2 | OH1 | MB2 | OPP | OH2 | MB1 | S | MB1 |
| R3 | MB2 | OPP | OH2 | MB1 | S | OH1 | MB2 |
| R4 | OPP | OH2 | MB1 | S | OH1 | MB2 | MB2 |
| R5 | OH2 | MB1 | S | OH1 | MB2 | OPP | MB2 |
| R6 | MB1 | S | OH1 | MB2 | OPP | OH2 | MB1 |

The owner's set-start convention:
- HS11 serving first: R1, setter serves from zone 1, libero on court; progress R1 → R2 → R3 → R4 → R5 → R6 → R1.
- HS11 receiving first: R6, setter in official zone 2 and libero replacing MB1 in official zone 1; progress R6 → R1 → R2 → R3 → R4 → R5 → R6.
- Advance one rotation when HS11 wins a receiving rally and gains the next serve. Retain the current rotation on a service point, loss of serve or opponent service point. Reset and verify at each set; do not assume the previous set's ending lineup persists.
- Store team rotation index, official slot, player occupying slot and actual physical/playing position as distinct concepts. Substitutions can change identities/roles occupying slots; libero replacements need separate tracking. Standard order is a reference, not proof of actual match lineup.

## Visual formations before the serve

Each row transcribes the six displayed role tokens in the supplied screenshots. Approximate center coordinates are `(x,y)` in percent of the team's playing half: x=0 left sideline, x=100 right sideline, y=0 net, y=100 end line, y>100 service area. Net is at the top in all reference views. Values are rounded visually (not exact app coordinates, player foot locations, legal overlap measurements or measured tracking data). Use relative arrangements and service identity as recognition cues, not precise pixel thresholds. The receiving team's physical position is not equivalent to official rotational zone, including front-row players dropping deep to receive. A screenshot is a before-play formation, not a reconstruction of every movement after serve.

### Receive / Приём

| Rotation | Role positions (approximate x,y) |
|---|---|
| R1 | OPP (20,14); MB2 (25,26); OH2 (20,60); L (50,74); OH1 (78,61); S (81,83) |
| R2 | OPP (72,14); S (60,22); MB2 (72,32); OH2 (20,61); L (50,74); OH1 (78,74) |
| R3 | MB1 (20,14); OPP (76,14); S (40,32); OH2 (28,62); OH1 (50,76); L (77,76) |
| R4 | S (15,8); MB1 (23,19); OH2 (30,62); OH1 (50,72); L (77,72); OPP (83,90) |
| R5 | S (70,8); MB1 (83,19); OH1 (20,61); OH2 (78,62); L (50,72); OPP (62,86) |
| R6 | MB2 (20,14); S (78,14); OH1 (30,50); OH2 (50,61); L (78,61); OPP (40,86) |

### Serve / Подача

| Rotation | Role positions (approximate x,y) |
|---|---|
| R1 | OH1 (18,9); MB2 (50,9); OPP (78,9); L (22,72); OH2 (50,72); S (80,104) |
| R2 | OH2 (22,9); MB2 (50,9); OPP (78,9); S (70,37); L (25,70); OH1 (80,104) |
| R3 | OH2 (22,9); MB1 (50,9); OPP (78,9); S (70,36); OH1 (50,70); MB2 (80,104) |
| R4 | OH2 (22,9); MB1 (50,9); S (78,9); L (20,73); OH1 (50,73); OPP (80,104) |
| R5 | OH1 (20,9); MB1 (50,9); S (78,9); L (20,74); OPP (78,74); OH2 (80,104) |
| R6 | OH1 (19,9); MB2 (50,9); S (78,9); OH2 (50,61); OPP (78,61); MB1 (80,104) |

In the standard serve reference the libero is off court when MB2 serves in R3 or MB1 serves in R6. The actual libero replacement timing and substitutions must be verified.

## Playing conventions (owner description)

- The opposite does not normally receive serve; when back row, hides from reception. The libero normally plays in zone 5 in the settled playing formation, with the back-row outside in zone 6. These are playing roles, not compulsory reception locations.
- Front-row opposite usually plays zone 2 and front-row outside zone 4. Exception: receiving in R1 (setter in official zone 1), opposite plays/attacks from zone 4 and outside plays/attacks from zone 2.
- Our serving team uses its playing formation; on receive the team respects the official rotation at service contact. Use visible receiver relative positions, setter location and hidden opposite as visual checkpoints; do not infer official slots just from settled defensive positions. This describes the owner's convention; check competition-specific rules before making rule/legality claims.
- The six roles in the diagrams describe a standard lineup. Actual role changes, different serve order, double substitutions, absences and unusual formations are possible. Record deviations instead of forcing the reference onto the video.

## Reconstruction and coaching use

1. Confirm first serving team, actual starting setter zone and initial service order at each set with visible video/lineup evidence. Owner convention is a useful prior, not an observed fact for every historical set.
2. Assign the rotation **before** a rally. A successful receiving rally advances HS11 for the next rally, never the current one. Keep the opponent's rotation as a separate state; do not assume opponents use our service order, roles, numbering or receiving formation.
3. Use a validated point sequence and server identity/relative receive positions as checkpoints. Across missing points, corrections or inconsistent evidence, mark the rotation unknown until a valid checkpoint reanchors it; no invented transitions. Label observed, inferred and unknown separately and retain evidence references.
4. Only after a rotation metric is approved under issue #9, and the match and sample are eligible for that metric under `docs/briefing-agent-contract.md`, calculate points won on receive and on serve separately for each verified rotation, with attempts, coverage and uncertainty. Verified rotation identity alone is not rate eligibility. Do not calculate or publish restricted subset rotation rates, including from reconciled portions of matches with `season_rate_aggregation=false`; use only permitted descriptive evidence. Quote rotation figures only from deterministic tooling output (`scripts/rotation_pilot.py` for the pilot, and the future #9 production calculator) together with its eligibility diagnostics; never compute them by hand. Until the metric is approved, use this reference for recognition and evidence capture, not reported rotation performance. Record starting service context and player changes; do not claim a lineup/substitution caused a result from a small observational sample. Explain in plain language and Russian/English per [report language policy](report-language-policy.md).
5. v1.x recording exports do not contain individual attribution or rotation fields. Do not edit them or fabricate historical data. Issue [#9](https://github.com/glamcoder/heren11-analytics/issues/9) owns the future approved schema. Public individual performance still requires the separate approved contract and consent scope in [public data policy](public-data-policy.md); this document grants no new player publication permissions.
