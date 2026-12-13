# Full-match and player analytics standard

Mandatory for each new recording assessment and the Croonenburg pilot (#44). The `volleyball-match-analysis` skill owns collection; deterministic tools own counts, denominators, coverage and eligibility; report author interprets. Read ADR 0002, public-data-policy.md, recording-data-contract.md and hs11-rotation-reference.md. This is a collection and output standard, not a deployed schema or permission to invent metrics.

## Collection

Survey the whole match once, covering every set and ordinary points as well as decisive runs. Prioritize serving, reception and attack; add other skills, rotations and lineups where visible and useful. Targeted refinement is optional, not an exhaustive second pass. Disclose the actual reviewed sample. Timebox unresolvable imagery and record why. Maintain resumable work by absolute set/rally and contact index; partial work may be delivered but never labelled complete. Identify actual participants and substitutions/libero replacements, stable match/season/team/number identity and role when verified. Don't infer jersey numbers from generic formation, assume the same number denotes the same player across matches, or assign a team event to a player by guesswork.

For each action selected for analysis retain side, action type, player identifier or unknown, outcome/grade or unknown, set/rally/contact index, video ID and timestamp, observation/inference status, confidence and visibility. Separate scored points from replays/corrections, non-contact responsibility from contact evidence, and unknown from zero. Multiple contacts may occur in one rally. Record opportunities with unclear actor/outcome too, to expose missingness. Opponent identity capture and statistics remain local unless separately authorized; public scouting may use team-level or non-identifying role tendencies.

## Required deliverables

Every recording processor delivers validated team evidence, structured per-action evidence and rotation anchors, deterministic per-player/rotation summaries for documented HS11 participants, factual clip references, coverage and unresolved evidence. Do not author tactical intelligence or coaching recommendations. Sample-based results and explicit unavailable metrics are valid deliverables. ChatGPT independently turns these data into individual strengths, improvement priorities, opponent scouting, coaching and bilingual match/weekly reports under the reporting skills. Do not stop at score/service reconstruction when visible individual observations are available.

The following are metric semantics for the existing deterministic calculators and observation collection.

| Skill | Required observations and outputs where supported |
|---|---|
| Serving / Подача | Actual attempts, aces, errors, in-play serves, target zone if visible; ace and error rates over classified eligible serves; team points during service turns separate from serve quality. |
| Reception / Приём | Actual reception attempts, positive/controlled, difficult/limited attack options, direct reception errors, unknown grades. Use documented grade rubric and count by grade, positive/error rates over grade-known attempts; show all observed and unknown attempts separately. |
| Attack / Атака | Actual attack attempts, kills, errors including terminal blocks against, continued play, unknown; kill rate and (kills minus terminal errors)/classified eligible attempts. Do not count nonterminal blocked balls as terminal errors or count a block error twice. Separate first attack and later attacks, direction/zone if visible. |
| Setting / Передача | Observable set attempts, destination/attacker, first attack options, set errors if attributable; resulting attack outcomes separately, not proof of setter causation. |
| Blocking / Блок | Observable block attempts where a consistent attempt definition is supported, terminal blocks, controlled touches, errors; do not assign joint blocks to one player without evidence or add duplicate team points. |
| Defence / Защита | Observable dig attempts, controlled digs, errors when responsibility is clear; no inferred fault for unseen coverage. |
| On-court impact | Verified on-court rallies, serve/receive split and points for/against while on court, lineup/rotation/substitution context; descriptive association only, not causal player contribution or ranking. |

For every metric expose numerator, eligible denominator, observed/unknown counts, match/sets reviewed, attribution confidence, restrictions and selection bias. Do not label missing attempts as errors or zero, extrapolate selected samples, or claim reliability from a small sample. Use match/role appropriate feedback; no unsupported MVP or rankings. Team score-rate restrictions do not suppress reliable observed individual skill rates; on-court score associations remain restricted. Keep identity and action eligibility separate from scoreboard validity; no rate when denominator/attribution is unreliable.

## Publication and authoring

Owner consent for HS11 number-based sport performance is standing per ADR 0002; no repeated privacy permission request. The public report must include the same substantive individual and team content in EN/RU when verified player metrics are available through the approved publication contract. Keep working evidence private. After evidence review, the processor publishes the standalone data product under data/analytics/video/player-analysis/<id>.json (ADR 0004). ChatGPT consumes it independently and delivers number-based results through the individual edition in docs/match-review-contract.md. Existing team-only archives remain valid. Do not hand-edit generated files, smuggle player data through team-only fields, or claim a private file was published. State technical blockers and prioritize fixing them. Do not automatically revise older archives; authorized revisions keep prior evidence in Git.

When the approved recording has observed_chronology, use actual chronological set/rally IDs and observed expected totals for all player and rotation annotations and denominators; official competition results stay separate (docs/reconciliation.md). Camera movement within a set does not reset score, service order or rotation. Reconfirm orientation and any uncertain anchors after relocation.
