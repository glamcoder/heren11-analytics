# Extraction Schemas

Compact reference for the files produced under `recordings/work/<id>/` and installed to `data/<season>/matches/<id>/`. Full pipeline contracts live in `docs/data-contract.md`.

## 1. `export/manifest.json` (schema v1.2)

- Required keys: `schema_version` (`"1.2"`), `season`, `nevobo_match_id`, `overlay_game_id` (`int` or `null`), `match_date` (`YYYY-MM-DD`), `team` (`"Spaarnestad HS 11"`), `opponent`, `official_set_scores` (`[[us, them], ...]`), `available_at` (ISO 8601 with offset), `status` (`"finalized"`), `approved_for_publication` (`false` while drafting, `true` on install), `analytical_eligibility` (`{"score_flow": true, "season_rate_aggregation": bool, "technical_observations": bool, "reason": "<=500 chars"}`), `videos` (`[{"video_id": "part1", "duration_seconds": float}]`), `sha256` (`{"rallies.csv": "<hex>", "observations.json": "<hex>"}`).
- Optional keys:
  - `reconciliation_decisions`: `[{"kind": "overlay_conflict", "overlay_sha256": "<hex>", "rallies_sha256": "<hex>", "official_set_scores": [...], "decision": "restrict_rates" | "retain_eligibility", "reason": "..."}]`
  - `observed_chronology`: `{"set_scores": [[us, them], ...], "overlay_sha256": "<hex>" | null, "rallies_sha256": "<hex>", "reason": "..."}` (use when footage proves a different chronological set order/totals with the same match winner and set count).

## 2. `export/rallies.csv` (`FIELDS_V11`)

Header (22 columns, sorted by `(set, rally)`):
`set,rally,video_id,t_serve,t_end,score_us_before,score_them_before,score_us_after,score_them_after,serving,serving_source,winner,outcome,actor,score_confidence,outcome_confidence,timing_confidence,visibility,review_status,t_score_change,phase,phase_confidence`

- `rally`: 1-based absolute index (`score_us_after + score_them_after`). Never renumber after a gap.
- `t_serve`, `t_end`, `t_score_change`: seconds relative to `video_id` (blank if unmeasured; `t_score_change` non-decreasing per set/video).
- `serving`: `us` | `them` | `unknown`; `serving_source`: `observed` | `inferred` | `unknown` (infer only across contiguous scored rows).
- `winner`: `us` | `them`; `actor`: `us` | `them` | `unknown` (winner for earned points, team at fault for errors, `unknown` iff `outcome == "unknown"`).
- `outcome`: `ace` | `kill` | `block` | `serve_error` | `reception_error` | `attack_error` | `ball_handling` | `net_fault` | `line_fault` | `rotation_fault` | `other_error` | `unknown`.
- `score_confidence`: `high` | `medium`; `outcome_confidence`, `timing_confidence`, `phase_confidence`: `high` | `medium` | `low` | `unknown`.
- `visibility`: `full` | `partial` | `score_only`; `review_status`: `reviewed` | `not_reviewed` | `unknown`.
- `phase`: `serve` | `reception` | `first_attack` | `transition` | `unknown` (`unknown` unless `review_status == "reviewed"` and `visibility != "score_only"`).

## 3. `export/observations.json`

JSON array (`[]` allowed). Each entry has exact keys:
`{"id": "obs-1", "category": "serve|reception|attack|block_defense|transition|rotation|other", "finding": "...", "confidence": "high|medium|low", "evidence": [{"set": 1, "rally": 12}], "recommendation": "..."}`
Keep prose strictly team-level and anonymized (no player names, shirt numbers, or coaching advice beyond factual observations).

## 4. `player-evidence/player-actions.json` (schema `"1.0"`)

- Root (exact keys): `schema_version` (`"1.0"`), `season`, `match_id`, `team` (`"Spaarnestad HS 11"`), `source_sha256` (auto-bound by `export_helper.py`), `participants` (distinct observed HS11 shirt ints `0..999`; must be on the official DWF roster when `context.json.roster` is set), `participants_complete` (bool), `rallies`, `replay_windows` (`[{"video_id": "part1", "start": float, "end": float}]`). Optional: `positions_by_set` (`{"1": {"36": "setter"}}`; `setter` | `outside` | `middle` | `opposite` | `libero`). Older files have `positions`, one per shirt for the whole match.
- Per rally: `set`, `rally`, `review` (`not_reviewed` | `partial` | `complete`), `coverage` (all 6 keys `serve`, `reception`, `attack`, `set`, `block`, `dig` -> `not_reviewed` | `partial` | `complete`), `actions`, `on_court` (`null` or `{"players": [6 distinct ints], "video_id": "part1", "time": float, "observation": "observed", "confidence": "high"|"medium"}`).
- Per action: `contact` (1-based), `side` (`us` | `them`), `skill` (`serve` | `reception` | `attack` | `set` | `block` | `dig`), `actor` (int shirt number or `null`), `outcome` (or `null`), `video_id`, `time` (action timestamp, not scoreboard update), `visibility` (`full` | `partial`), `observation` (`observed` | `inferred`), `confidence` (`high` | `medium` | `low` | `unknown`), optional `attack_phase` (`first` | `transition` | `null`), `target_zone` (`1..6` | `null`), `set_destination` (int | `null`).
- More optional fields per action, only when clearly seen (absent means "not recorded"; meanings in `ai-pretag.md`, "Optional details"): on `serve`: `serve_type` (`float` | `force`); on `serve` and `attack` with outcome `error`: `miss` (`net` | `out`); on `reception`: `overpass` (`true`); on `attack`: `attack_type` (`spike` | `tip` | `setter_dump` | `free_ball`), `attack_from` (`left` | `middle` | `right` | `back`, from the attacking team's own side), `touches` (`1..3`), and with outcome `kill`: `undefended` (`true`); on `dig`: `cover` (`true`, after a block on our own attack). Do not write `tagged`: the video tagger sets it.
- After a `kill`, the other team's `block` (`touch`, `no_touch`, `null`) and `dig` (`error`, `null`) may follow: a defence that did not stop the ball.
- **Outcome rubric:** `serve` (`ace`, `error`, `in_play`), `reception` (`positive`, `difficult`, `error`), `attack` (`kill`, `error`, `blocked_terminal`, `continued`), `set` (`playable`, `limited`, `error`), `block` (`point`, `touch`, `error`, `no_touch`), `dig` (`controlled`, `difficult`, `error`). A `positive` reception goes towards the setter's place at the net, between zones 2 and 3; it need not reach the setter's hands.

## 5. `player-evidence/anchors.json` (schema `"pilot-0.2"`)

- Root (exact keys): `schema_version` (`"pilot-0.2"`), `match_id`, `source_sha256` (auto-bound by `export_helper.py`), `sets` (`{"1": {...}}`).
- Per set (exact keys): `first_server` (`{"team": "us"|"them"|"unknown", "source": "observed"|"derived"|"unknown", "evidence": ...}`), `start_rotation` (`{"label": "R1".."R6"|"unknown", "source": ..., "evidence": ...}`), `checkpoints` (`[{"rally": int, "label": "R1".."R6", "source": ..., "serving": "us"|"them" (optional), "evidence": ...}]`).
- `evidence`: `null` when `source == "unknown"`, else `{"video_id": "part1", "time": float, "basis": ..., "confidence": "high"|"medium"}`.
  - Observed bases: `visible_first_serve`, `visible_formation`, `visible_zone_one`.
  - Derived bases: `verified_service_order`, `verified_lineup`.

## 6. `checkpoint.json` (local only)

`{"match_id": "...", "season": "...", "stage": "survey|refinement|ready", "completed_sets": [1, 2], "next_action": "...", "open_questions": [...]}`

## 7. `team-sheet.json` (schema `"1.0"`, written by `scripts/team_sheet.py save`)

What the team told us before the analysis. Answers passed to `save` hold only `kit` and `sets`; the script adds the rest. New answers for a set replace that set.

```json
{"kit": {"us": "black/red/blue", "libero": "green", "them": "white/navy"},
 "sets": {"1": {"zones": [1, 2, 3, 4, 5, 6], "setter": 2, "libero": 9, "libero_for": [1, 4],
                "first_server": "them", "camera_corner": "right",
                "substitutions": [{"out": 5, "in": 7, "at_score": [12, 15]}, {"out": 7, "in": 5, "at_score": null}]}}}
```

- `zones`: the six in zone order 1–6 at the first serve of the set, without the libero. `libero_for`: the one or two players the libero replaces in the back row. No libero: `null` and `[]`.
- `at_score`: `[us, them]` when the player came on, or `null` when unknown. Then that place in the rotation stays unknown for the whole set.
- `camera_corner`: `left`, `right`, `centre` or `other`, seen from behind our team, or `null`. `kit`: colours in lower-case English, or `null`. There is no field for notes: the file is public.
