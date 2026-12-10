# Decision records

Accepted architecture and policy decisions. A later ADR supersedes an earlier one only by saying so; material policy changes need a linked owner decision.

| ADR | Title | Status |
|---|---|---|
| [0001](0001-analytical-harness.md) | Analytical harness direction | Accepted, 10 December 2026 |

## Register of older instructions that conflict with ADR 0001

Recorded during engineering acceptance in [#2](https://github.com/glamcoder/heren11-analytics/issues/2). Until the owning issue resolves an entry, the ADR governs and the older text must be read in its light.

| # | Older instruction | Conflict | Resolution |
|---|---|---|---|
| C1 | Weekly skill, "ARCHIVE": the scheduled author commits report archives directly to `main`. | Protocol step 7: no merge without independent review and owner authorization or a recorded merge policy. | Owner decision requested in #2. Until then the existing scheduled publication flow continues unchanged. |
| C2 | Weekly skill: flag data older than 30 hours; README: verify freshness from Action logs because `data/metadata.json` records content change. | Issue #7 asks for an explicit readiness status, a configurable Monday freshness target and fetch freshness separate from `changed_at`. | #7. |
| C3 | `docs/recording-data-contract.md`: do not commit player names or numbers, or roster information. | ADR 2 allows shirt numbers and non-sensitive roles as pseudonymous identifiers; performance attribution still needs a verified contract. | #4 (policy), #9 (attribution contract). |
| C4 | `docs/match-review-contract.md`, player statistics: disclosure needs explicit approval by the relevant people. | ADR 2: the owner reports team consent; agents must verify consent *scope*, identity, attribution and denominators before publishing individual performance. | #4 (policy wording), #9. |
| C5 | `docs/recording-data-contract.md` and sync/recording analytics check overlay identity and final scores, but do not record that overlay video and scoreboard API share one origin. | ADR 1: they are one observational source, never independent confirmation; conflicts are preserved, not resolved silently. | #6. |
| C6 | `docs/report-depth-standard.md`, post-match skill: "restricted burst decomposition" is presented as an allowed analytical pattern without qualification. | ADR 4: phase and patterns are not proven cause. Bursts are selected after seeing the score flow, so the decomposition is descriptive and post hoc. | #5 corrects the published wording; the standard and skill wording follow once #4 has landed (both touch shared docs). |
| C7 | Sync and recording workflows commit raw data and derived analytics in separate pushes to `main`. | ADR 1 and #7: no mixed input/output publication; preserve evidence on partial failure. | #7. |

Entries are closed by the PR that resolves them; update this table in that PR.
