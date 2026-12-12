# Player action evidence v1

Private candidate calculation and existing production evidence interchange; see ADR 0003 and match-review-contract.md. Read
ADR 0002 and player-analytics-standard.md from #47. No dependency on scoreboard API.
Use one JSON document per match, saved under ignored recordings/work/<id>/pilot/.
Use exact validated match analytics JSON, manifest and rallies.csv from one snapshot;
do not resolve score disputes by editing those files. Annotate disputed footage in
a separate private pending log and remap/revalidate after analyst acceptance.

## Annotation interchange (schema_version: "1.0")

Root fields:
- season, match_id (strings), team ("Spaarnestad HS 11"), schema_version.
- source_sha256: exact lowercase SHA-256 of match.json, manifest.json and rallies.csv.
  For private calculation use --candidate with the full validated JSON from analyze_recordings.py --check (including held snapshots with effective_rate_eligibility=false; error-only diagnostics are not usable); release calculation uses the accepted production snapshot. The calculator checks hash correspondence.
- participants: list of distinct HS11 integer shirt numbers (0–999; HS11 uses up to three digits), **actual
  observed participants only**, including those with zero readable contacts.
  participants_complete: boolean; false if any identities remain unresolved.
- rallies: list of records keyed by set and absolute rally (not video sequence).
  Include reviewed CSV rows once; omitted rows are automatically not_reviewed. Missing official rows
  cannot be annotated as scored points. Retain their footage privately pending
  reconciliation. Sort by set/rally.
- replay_windows: separate list of video_id, start, end (seconds); excludes replay
  contacts from scored rallies; corrections and uncertain scoring stay in pending log.

Each rally record:
- set, rally, review ("not_reviewed", "partial", "complete").
- coverage: object with all six skill keys (serve, reception, attack, set, block,
  dig), values "not_reviewed", "partial", "complete". Complete means all visible
  opportunities were examined and no known opportunity missed; use partial if
  the camera obscures opportunities. Never infer completion from a score row.
- actions: ordered list of contacts (or observable block attempts), each:
  contact (1-based contiguous order within rally); side ("us"/"them"); skill;
  actor (integer shirt number or null); outcome (see below, null if unknown);
  video_id, time (video-relative seconds); visibility ("full"/"partial");
  observation ("observed"/"inferred"); confidence ("high"/"medium"/"low"/"unknown").
  Never enter a number for inferred attribution. Confidence covers the weakest
  of action/identity/outcome; downgrade or use null if uncertain. Times locate
  the action, not scoreboard updates. High/medium source timing bounds are
  enforced; low/unknown estimates are not exact bounds. Optional typed fields: attack_phase ("first"/"transition"/null) on attack;
  target_zone (official destination zone 1–6/null) on serve or attack;
  set_destination (observed shirt number/null) on set. Do not infer a target
  or destination; keep richer notes in private log.
- on_court: null or {"players":[six distinct HS11 numbers], "video_id": "part1",
  "time": 12.3, "observation":"observed", "confidence":"high"}. Full verified
  lineup at pre-rally only, including libero. Time must be at/before reliable
  source serve time or a directly observed reliable serve timestamp, after prior
  known point evidence, and outside replay windows. Otherwise use null. Do not infer lineup from rotation.
  If an action's observed number contradicts lineup, resolve or omit lineup.
- replayed serves are excluded (not attempts in this scored-point pilot).

Outcome rubric (all skills allow null; classify only when visible):
- serve: ace (direct serve point), error (terminal), in_play (rally continues).
- reception: positive (controlled to setter with multiple attack options),
  difficult (playable but limited options), error (direct lost point).
- attack: kill, error (terminal attacker fault), blocked_terminal (opponent
  terminal block), continued (including nonterminal block). Never count a
  terminal block against twice.
- set: playable (attack possible), limited (playable but restricted options),
  error (direct setting fault). Not an assist or claim of setter causation.
- block: point, touch (nonterminal controlled touch), error (direct fault),
  no_touch (observable attempted block with no touch). Include only visible
  genuine blocking attempts, not every front-row player. Joint blocks with
  ambiguous credit: actor null. No duplicate team point.
- dig: controlled (kept playable), error (clear directly lost dig opportunity).
  Do not assign responsibility for untouched/unseen balls.

Terminal complementary pairs allowed: ace/reception error, blocked_terminal/
block point, opposite sides only. A terminal event must agree with approved CSV
winner; a team serve must agree with known serving side. No actions after a
terminal event except its complementary paired observation (same rally); low-confidence complementary
evidence is retained but excluded from performance calculations.
An incomplete rally is fine; no requirement to have a terminal observation.

## Calculations and scope

Only directly observed high/medium confidence actions with visible evidence are
eligible for attribution/classification. Unknown actor remains in skill coverage;
unknown outcome remains in attributed counts, not classified denominator.
Report per skill observed records, attributed, classified, eligible, unknown
actor/outcome, low/inferred, review coverage vs official rallies; per participant
counts, confidence and explicit null for unobserved performance. Rates are
descriptive *classified observed sample* only, not population estimates.
Require technical_observations for individual skill rates, not season_rate_aggregation. Restricted team score samples can still support observed individual contact rates on reconciled rows. On-court score associations remain suppressed when team rates are restricted.
Only complete skill-rallies with reliable, attributed and classified HS11 contacts
contribute to the eligible denominator; a partially reviewed or uncertain
skill-rally contributes observations only. No rates if no eligible denominator;
no rate for inferred action or low confidence. No ranking or cross-match pooling.
On-court counts from verified observed high/medium six-player lineups only,
serve/receive split uses approved known serving. Unknown serving is separate.
Points for/against are descriptive association, not causal contribution.

## Commands

    python3 scripts/player_analytics.py --actions recordings/work/<id>/pilot/player-actions.json \
      --rallies recordings/matches/<season>/<id>/rallies.csv \
      --manifest recordings/matches/<season>/<id>/manifest.json \
      --match data/analytics/video/matches/<id>.json \
      > recordings/work/<id>/pilot/player-statistics.json

For an incremental private run, point all three source paths at the local export and its --check JSON and add --candidate. Omit not-yet-reviewed rows; coverage counts them automatically. Use --bind to compute hashes (unchanged CSV or empty source_sha256 after checking changed rally mapping). Stdout is private for real evidence. Validation failure exits 2, no statistics;
errors identify record indices, not private content. Synthetic examples in
scripts/fixtures/player_pilot/; run tests with python3 -m unittest discover -s
scripts -p 'test_player_analytics.py'.

## Publication (#9, implemented; ADR 0003)

Use the implemented optional accepted player evidence sidecar (not a v1
rally/observation column), HS11 only, number scoped to season/team/match (no
cross-match identity assumption); scrub opponent identifiers and private notes.
The analyst accepts exact source evidence and explicit metric eligibility; standing
HS11 consent does not require repeated permission. Provenance covers exact
manifest/CSV/source snapshot, action bytes, calculator version/hash and actual
available_at. Regenerate deterministic player summaries with any
changed source; reject stale hashes for public release; private candidates can use supported rows from full validated held snapshots. Extend
archive metadata with explicit approved player scope and input hashes, preserve
team_only legacy archives byte-for-byte, include same EN/RU substantive content.
Review and test revised-edition/additive metrics rules before changing the trusted
publisher. Public sanitized HS11 evidence and results use the existing match-review contract; private candidates never enter the public repo.
