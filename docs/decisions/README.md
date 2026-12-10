# Decision records

Accepted architecture and policy decisions. A later ADR supersedes an earlier one only by saying so; material policy changes need a linked owner decision.

| ADR | Title | Status |
|---|---|---|
| [0001](0001-analytical-harness.md) | Analytical harness direction | Accepted, 10 December 2026 |

## Register of older instructions that conflict with ADR 0001

Recorded during engineering acceptance in [#2](https://github.com/glamcoder/heren11-analytics/issues/2). Until the owning issue resolves an entry, the ADR governs and the older text must be read in its light.

| # | Older instruction | Conflict | Resolution |
|---|---|---|---|
| C1 | Weekly skill, "ARCHIVE": the scheduled author commits report archives directly to `main`. | Protocol step 7: no merge without independent review and owner authorization or a recorded merge policy. | Resolved by owner decision on #2: scheduled direct publication of report archives is authorized; corrections follow the delegated merge policy. |
| C2 | Weekly skill: flag data older than 30 hours; README: verify freshness from Action logs because `data/metadata.json` records content change. | Issue #7 asks for an explicit readiness status, a configurable Monday freshness target and fetch freshness separate from `changed_at`. | Partly resolved: tooling done in #7 (PR #17; `data/readiness.json`, `docs/data-freshness.md`). Open until the weekly skill adopts the readiness gate instead of Action logs and the 30-hour rule (analytical lead; proposal on #7). |
| C3 | `docs/recording-data-contract.md`: do not commit player names or numbers, or roster information. | ADR 2 treats shirt numbers as pseudonymous, not anonymous, and makes public number-based attribution a *future* capability. It does not change current exports: v1 recording exports stay free of player-level data until a #9 contract and owner approval. Whether numbers and roles may appear in tracked non-export files (for video recognition) is decided by the #4 policy. | Resolved by #4 (PR #11): `docs/public-data-policy.md`; the owner approved the public number-to-position mapping. Attribution waits for #9. |
| C4 | `docs/match-review-contract.md`, player statistics: disclosure needs explicit approval by the relevant people. | ADR 2: the owner reports team consent; agents must verify consent *scope*, identity, attribution and denominators before publishing individual performance. | Resolved by #4 (PR #11). |
| C5 | `docs/recording-data-contract.md` and sync/recording analytics check overlay identity and final scores, but do not record that overlay video and scoreboard API share one origin. | ADR 1: they are one observational source, never independent confirmation; conflicts are preserved, not resolved silently. Changed evidence needs explicit reconciliation, yet `analyze_recordings.py` deletes a previously published match output when its inputs change and validation fails, recording only a `rejected` entry. | Resolved by #6 (PR #16): `docs/reconciliation.md`. |
| C6 | `docs/report-depth-standard.md`, post-match skill: "restricted burst decomposition" is presented as an allowed analytical pattern without qualification. | ADR 4: phase and patterns are not proven cause. Bursts are selected after seeing the score flow, so the decomposition is descriptive and post hoc. | Resolved by PRs #12 and #14. |
| C7 | Sync and recording workflows commit raw data and derived analytics in separate pushes to `main`. | ADR 1 and #7: no mixed input/output publication; preserve evidence on partial failure. | Partly resolved. Sync path: atomic since #7 (PR #17). Recording path: a human-approved export commit and its regenerated analytics remain separate pushes, so the window is not closed but is detected; until regeneration, readiness blocks with `artifact_stale:data/analytics/video/matches/<id>.json`. Owner-authorized deterministic regeneration (#2). |
| C8 | Weekly and post-match skills assign telemetry validation, rate reaggregation at a cutoff and archive finalization (hashes, read-back) to the authoring run, and allow the author to reproduce score-flow logic, without a deterministic tool. | ADR 3: deterministic tooling owns validation, derived calculations, provenance, source pinning and archive finalization. | #15. |
| C9 | `docs/recording-data-contract.md`: no retrospective edits to archived weekly reports. | ADR 5 and `docs/report-depth-standard.md` allow explicitly authorized editorial revisions that keep prior editions in Git history with provenance (as in #5). | Resolved: `docs/recording-data-contract.md` and `docs/match-review-contract.md` now defer to the explicitly authorized revised-edition rules. |

Entries are closed by the PR that resolves them; update this table in that PR.
