# HS11 rotation calculation

Production team-level rotation calculation using the existing pilot-0.2 interchange. Routine analyst acceptance under ADR 0003; no separate reviewer, substitution model or opponent rotations. Conventions: hs11-rotation-reference.md.

## Definitions

- Serving follows first-server evidence and winner-serves-next within contiguous
  score rows. Gaps reset; no automatic alternation prior. Compare against known
  CSV serving before invalidating. Any unresolved serving/rotation contradiction
  voids the entire set; diagnostics remain, performance cells are absent.
- Advance R1→R2→…→R6→R1 only on HS11 side-out. Directly visible formation/zone
  checkpoints are observed. Verified service-order-derived anchors and propagated
  state are inferred. No role labels or player attribution. Backward fill only
  across contiguous rows with known serving.
- Coverage gives official rally count, logged count, observed/inferred/unknown
  rotation and eligible count (known rotation AND known serving, no conflicts).
  Official totals derive from the matched analytics file, including missing sets.
- For eligible matches aggregate receive attempts/wins and serve attempts/wins
  within the match. Cells below five attempts retain counts only; this is a display
  threshold, not a reliability threshold. Restricted matches suppress the
  performance numerator/denominator breakdowns entirely. Held private snapshots also suppress rates even if the manifest declares season eligibility.
- For technical-observations-eligible AND rate-eligible matches optionally count
  reviewed HS11 serves per rotation, classified (medium/high) outcomes, aces,
  serve errors and classification confidence. A classified non-serve ending
  (kill/block/attack error) indicates in-play serve; ambiguous reception errors,
  unknown and low-confidence endings are not classified serve outcomes.
  These are scoped counts from the approved CSV, not exhaustive serve quality
  or newly annotated unapproved contacts. Report classified and reviewed
  denominators, not team serve attempts as ace/error rate denominator.

## Sanitized anchor interchange (pilot-0.2)

Bind to exact validated rally export AND exact match analytics bytes with SHA-256; --bind performs this mechanically for unchanged CSV or empty source_sha256 after checking mapping.
The calculator reads each source once, checks the match's own CSV source hash,
and refuses mismatched anchors. A revised source requires regenerated anchors
and validation, not copying a stale hash onto old rally indices.

Example (synthetic; replace hashes with actual SHA-256):
```json
{
  "schema_version":"pilot-0.2",
  "match_id":"999999999",
  "source_sha256":{"rallies.csv":"<sha256>","match.json":"<sha256>"},
  "sets":{"1":{
    "first_server":{"team":"them","source":"observed",
      "evidence":{"video_id":"synthetic","time":1.0,"basis":"visible_first_serve","confidence":"high"}},
    "start_rotation":{"label":"R6","source":"observed",
      "evidence":{"video_id":"synthetic","time":1.0,"basis":"visible_formation","confidence":"high"}},
    "checkpoints":[{"rally":12,"label":"R3","source":"derived","serving":"us",
      "evidence":{"video_id":"synthetic","time":62.0,"basis":"verified_service_order","confidence":"medium"}}]
  }}
}
```

Unknown first server/rotation: source unknown, team/label unknown, evidence null.
Observed basis: visible_first_serve, visible_formation or visible_zone_one.
Derived basis: verified_service_order or verified_lineup. Evidence confidence
medium/high only; lower-confidence hypotheses stay private. Set opening anchors
require logged rally 1; checkpoint references must exist and video_id match
the row. Time is video-relative, a locator (duration not in match JSON).
No free text or player identifiers. Optional checkpoint serving is independent
of rotation label. The output retains the anchor provenance and all input hashes.

```sh
python3 scripts/rotation_pilot.py --rallies recordings/matches/2026-27/<id>/rallies.csv \
  --anchors recordings/work/<id>/pilot/anchors.json \
  --match-json data/analytics/video/matches/<id>.json \
  --out recordings/work/<id>/pilot/rotation-statistics.json
```

For private incremental calculation, use the local validated --check match JSON and local CSV with matching anchor hashes. Outputs remain candidates until analyst acceptance. Conflicting sets are excluded by the calculator, not a reason to block other sets or the report.
