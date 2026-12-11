# HS11 rotation pilot

Status: **pilot, pending analytical approval** (issue #44; metric approval and production schema belong to #9). The output is a candidate artefact for authoring only. It changes no v1.x export and models no substitutions and no opponent rotation. Rotation figures may be quoted only from this tool's output together with its eligibility diagnostics, never computed by hand. Conventions: [`hs11-rotation-reference.md`](hs11-rotation-reference.md).

## Definitions

1. **Serving before each rally.** Recomputed per set from `first_server` plus winner-serves-next, using the CSV winners in rally order. Rows must be contiguous (rally numbers consecutive, and each `score_before` equals the previous `score_after`). A discontinuity starts a new segment whose first rally has unknown serving unless an anchor says otherwise. The CSV `serving` column is compared and reported as a diagnostic, never used as an override.
2. **Rotation before each rally (R1..R6).** Propagated from `start_rotation`, or forward from any checkpoint. R(k) advances to R(k+1) (R6 to R1) only when HS11 wins a rally in which the opponent served. Substitutions change the player in a slot, not the rotation.
   - `observed`: start row or checkpoint row.
   - `inferred`: propagated between consistent anchors, or backward-filled before the first anchor of a segment when serving is known for every intervening rally.
   - `unknown`: otherwise. A propagated label that disagrees with a later checkpoint (or a serving anchor that disagrees with derived serving) makes the whole set `unknown` and is listed under `conflicts` (rally, expected, observed).
3. **Counts per rotation** over rows with known rotation and serving: `receive_attempts`/`receive_won` (opponent served, side-out) and `serve_attempts`/`serve_won` (HS11 served, break-point). Per set and totalled across sets in the match.
4. **Eligibility.** Rates (4 decimals) are emitted only when `analytical_eligibility.season_rate_aggregation` is true and the cell has at least 5 attempts; otherwise `null` and `*_small_sample` is true when attempts < 5. Restricted matches get counts only. No cross-match pooling.
5. The opponent's rotation is not modelled.

## Anchors file

Sanitized JSON, rotation labels and evidence references only. No player names or numbers: evidence containing `#` followed by digits is refused. Unknown keys, labels other than `R1`..`R6` and checkpoint rallies absent from the CSV are rejected.

```json
{"schema_version": "pilot-0.1", "match_id": "<id>", "sets": {"1": {
  "first_server": {"team": "us|them|unknown", "source": "observed|unknown", "evidence": "free text ref"},
  "start_rotation": {"label": "R1..R6|unknown", "source": "observed|unknown", "evidence": "..."},
  "checkpoints": [{"rally": 12, "label": "R3", "source": "observed", "evidence": "...", "serving": "us"}]}}}
```

`serving` on a checkpoint is optional. Rotation and serving anchors are kept separate: a checkpoint implies serving only when it states it. `match_id` must equal the match JSON's.

## CLI

```sh
python3 scripts/rotation_pilot.py --rallies recordings/matches/2026-27/<id>/rallies.csv \
  --anchors <anchors.json> --match-json data/analytics/video/matches/<id>.json --out <out.json>
```

Output (sorted keys, deterministic): `eligibility` flags and `rates_allowed`; per set `coverage`, `checkpoints`, `conflicts`, `first_server`, `serving_diagnostics`, `rows` as `[rally, serving, rotation, status]`; `per_rotation`; `per_set_per_rotation` (counts only); sha256 of each input.
