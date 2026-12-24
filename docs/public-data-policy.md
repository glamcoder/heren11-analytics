# Public data policy

Implements decision 2 of `docs/decisions/0001-analytical-harness.md`. Owner approval is required to change this policy.

## Scope

- There is one public repository, one public website (`heren11.nl`) and one team website behind sign-in (`team.heren11.nl`). The team website is built from the public repository, so this policy covers it too. Anything tracked, published, or posted in issues, PRs, commits or review logs is public.
- On 11 December 2026 the owner explicitly confirmed consent to use and publish HS11 individual performance data (ADR 0002). This is standing consent within the shirt-number/role scope, not independently verified signatures or opponent consent. No repeated consent check for covered HS11 metrics.

## Allowed in tracked files

- Team identity, how to recognise the team on video, shirt numbers, and non-sensitive positions or roles (setter, libero, captain, mid blocker, ...), as in `team-profile.md`.
- Team-level recording exports. Shirt numbers stay out of rally and observation exports in the v1 recording contract.
- Evidence-backed HS11 shirt-number performance statistics and constructive volleyball-specific feedback are authorized by the owner, under the implemented player-evidence/validation/publication contract and ADR 0003; do not put player data into v1 team-only fields.

Shirt numbers are pseudonymous, not anonymous: in a small team they can identify a person.

## Not allowed

- Player names, number-to-name mappings, health or injury information, availability reasons, or sensitive personal notes, in tracked files, reports, issues, PRs, commits or review logs.
- Identifiable opponent player attribution without separately established consent scope; non-identifying team/role scouting is permitted. No unsupported individual attribution, rankings or MVP claims. Consent does not override evidence, technical eligibility or archive integrity.

## Private material

Keep it in gitignored paths only: `recordings/video/`, `recordings/work/`, `team-profile.local.md`, `.private/`. Skills read `team-profile.local.md` when present and `team-profile.md` otherwise.

## Tripwire

`scripts/check_public_privacy.py` scans tracked text files for terms in the private `.private/denylist.txt` (one term per line) and for built-in English and Dutch health keywords (warnings). It reports file:line and a category, never the matched term. It is a tripwire, not a privacy guarantee: it misses spelling variants, nicknames and indirect identification. CI cannot run the denylist check because the list is private; run it locally before pushing.

## Exposure and history

Git history of a public repository may already contain material that is now removed. Untracking or editing a file does not erase it. No history rewrite and no visibility change happens without owner approval.

If you find an exposure, report only the file path, line number and category, for example "tracked file X line N contains a roster-name match". Do not quote or restate the sensitive content in the issue, PR, commit or chat. Remove it in a normal commit and tell the owner.
