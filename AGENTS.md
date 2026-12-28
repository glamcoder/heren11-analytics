# Agent entrypoint

Read this file first before working in this repository (`CLAUDE.md` imports it).

## Reference docs

- [`docs/data-contract.md`](docs/data-contract.md): Nevobo/overlay sources, video discovery, match-centered recording & player/rotation schemas, reconciliation, readiness, and authoring bundles.
- [`docs/report-guide.md`](docs/report-guide.md): Bilingual EN/RU policy, how a report becomes a page (addresses, blocks, parts other pages read), analytical depth standards, and single-pass PR publication.
- [`website/README.md`](website/README.md): The public site heren11.nl and the team site team.heren11.nl: view model, components, design file, redirects and site checks.
- [`docs/hs11-rotation-reference.md`](docs/hs11-rotation-reference.md): HS11 rotation numbering (`R1`–`R6`) and formation conventions.
- [`docs/video-tagger.md`](docs/video-tagger.md): Browser tool for tagging outcomes, shirt numbers, receptions and starting six from match video (local, or hosted in Docker behind a Cloudflare tunnel); compiles into a validated candidate export.
- `apps/`: the hosted apps, `apps/tagger/`, `apps/roster/` and `apps/mcp/`, and `apps/deploy/`, which runs them with their Cloudflare tunnel as one Docker project. Code shared with the analysis pipeline stays in `scripts/`.
- [`docs/roster-app.md`](docs/roster-app.md): Website for setting match rosters in DWF (`dwf.heren11.nl`): personal Nevobo sign-in, read-only by default, fake DWF for development, Docker hosting.
- [`docs/mcp-server.md`](docs/mcp-server.md): MCP server (`mcp.heren11.nl`) that lets LLMs query the published data, read-only: tools, database, sign-in, hosting.
- [`docs/public-data-policy.md`](docs/public-data-policy.md): Public privacy boundaries and denylist tripwire.
- [`docs/weekly-run-prompt.md`](docs/weekly-run-prompt.md): Canonical weekly authoring launcher and thin trigger prompt for ChatGPT and other agents.
- [`docs/decisions/`](docs/decisions/README.md): Accepted architecture decisions (ADR 0001–0007).
- Skills: `.agents/skills/volleyball-match-analysis/` (agent-agnostic local data extraction; symlinked at `.claude/skills/volleyball-match-analysis`), and `.claude/skills/` (`weekly-championship-intelligence`, `post-match-review`, `pre-game-briefing` for independent report authoring; symlinked into `.agents/skills/` for agent-agnostic discovery).

## Non-negotiable boundaries

- **Public repository.** Every tracked file, commit, issue, and PR is public. Never commit or post player names, name-to-number mappings, health/injury details, private notes, credentials, raw footage, or identifiable images. Private material stays in gitignored paths (`recordings/video/`, `recordings/work/`, `team-profile.local.md`, `.private/`).
- **Evidence integrity.** Nevobo is authoritative for official results. The scoreboard API and video overlay are one observational source. Never change official scores, fabricate rallies, or bridge gaps.
- **Git hygiene.** Work on a scoped branch/PR; never force-push `main` or rewrite history. Leave unrelated local changes intact.
- **Role separation (ADR 0004).** Recording processors output validated public-safe data only (`data/<season>/matches/<id>/`, `data/analytics/video/`). Report authors consume pinned deterministic products and publish single JSON report documents under `reports/<season>/{weeks,matches}/` (web-only, no PDF generation).

## Commands

Requires Python 3.11+ (CI uses `ubuntu-latest`).

```sh
python3 -m unittest discover -s scripts -p 'test_*.py'   # full regression suite
python3 scripts/regenerate.py --mode recordings           # regenerate video analytics, readiness & bundle
python3 scripts/finalize_archive.py --check --all         # verify all report & match archives
npm ci --prefix website && npm run build --prefix website  # build _site/ (team) and _site_public/ from the validated site model
python3 scripts/check_site.py                            # check links, languages and old URLs, and that the public site holds nothing private
python3 scripts/check_public_privacy.py --rev HEAD        # public privacy scan
```
