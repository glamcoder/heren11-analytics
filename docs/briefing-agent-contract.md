# Weekly intelligence input — recording analytics v1

Use the same pinned revision as league analytics. Optional new inputs:
- data/analytics/video/coverage.json: reviewed/official match count, match IDs, rejected data.
- data/analytics/video/current.json: index of validated match files and season metrics.
- data/analytics/video/matches/<nevobo-id>.json: individual match, official result, observed timeline and gaps, source hashes, rates, observations and confidence.
- data/analytics/video/opponents.json: exact Nevobo opponent-name keys, match-scoped evidence.

If missing, stale or invalid, continue the league-only report and disclose the limitation. Compare the source manifest and hashes with generated output at the pinned revision when in doubt. Never read or publish private player profiles or local footage. Do not modify the league challenge index.

Filter by season and match_date before the report cutoff AND available_at at or before report generation/knowledge cutoff; for retrospective weekly editions use the historical knowledge cutoff, not today's timestamp. Reaggregate numerator/denominator from eligible match files when the precomputed season aggregate includes later or unavailable evidence. Never silently insert new findings into immutable historical reports.

Use coverage, classified_outcomes, serving_known, serving_observed and confidence counts to qualify technical findings. Every rate has won/attempts/rate; a null rate is no eligible observations. Outcomes are classified counts including uncertain ones, not definitive errors or skill efficiency. In a partial match use only logged points, and label runs/lead changes as observed lower bounds, never exact across a gap. Do not present an unknown ending as a fault. Score flow and technical attribution have different confidence. Use the actual video_id, set, absolute rally number, before/after score and timestamps in evidence references; timestamp may be missing. Quote only sanitized findings. For opponent scouting, cite match date, sample size, confidence and source link, and distinguish observed tendencies from suggested tactics.

Add a concise technical performance section when useful: coverage; side-out/break-point; late/close-late; run management; concrete training priorities tied to the observations; opponent-specific evidence when preparing a rematch. One match is a baseline, not a trend. If the latest match recording is not ready, state which match was analyzed instead. Keep public weekly HTML/Markdown free of personal player assessments. No video processing or PDF generation on GitHub.
