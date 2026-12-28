# MCP server

Lets an LLM such as Claude or ChatGPT answer questions about our matches: "who played most", "how many points did we win with #112 on court", "where do we end up if we win the next game". It runs at `mcp.heren11.nl/mcp`, is read-only, and only the team can sign in.

```
Claude, ChatGPT ──HTTPS──▶ Cloudflare Access (sign-in) ──tunnel──▶ mcp :8768 ──▶ SQLite, built from data/ and reports/
```

## Tools

| Tool | Answers |
|---|---|
| `get_overview` | What data there is, how complete it is, what the terms mean. Called first. |
| `list_matches`, `get_match` | Results and coming matches; one match in detail |
| `get_standings`, `simulate_standings`, `get_team` | League table now or earlier; "what if" results; one opponent |
| `list_players`, `get_player_stats` | Matches on the form and on court; tagged counts per player |
| `get_rally_stats` | Points won and lost for any slice: players on or off court, rotation, serve, set, score, line-up |
| `find_rallies` | The rallies behind a number, with YouTube links |
| `get_lineup` | Who was on court at a score, server, libero, substitutions |
| `search_reports` | Match reviews and weekly reports |
| `query_data` | One read-only SQL `SELECT` for everything else |

**What it can't say**

- Names. Players are shirt numbers, as everywhere in this repository. #200 is a shirt that different people wear, so "who was the libero" ends at #200.
- Shares of everything a player did. Contacts are tagged incompletely; the tools give counts and say so.
- Anything about single players of other teams.

## How it works

| File | Role |
|---|---|
| `apps/mcp/store.py` | Builds one SQLite file from the published data. `SCHEMA` describes every table; the LLM reads the same text. |
| `apps/mcp/queries.py` | The answers. Standard library only. |
| `apps/mcp/sqlbox.py` | Runs one SQL query of `query_data` in a separate, limited process. |
| `apps/mcp/server.py` | The MCP tools (official Python SDK), the sign-in check, and the refresh. |

- **No second set of rules.** Line-ups, counts per player, rotations and league points come from the same scripts as the website. Only verified recordings are used, and a match without `season_rate_aggregation` stays out of percentages.
- **Fresh data.** Every 15 minutes the server looks at `main` on GitHub and rebuilds when something changed. No deploy is needed for new matches. It needs no token. A match whose recording just changed is left out until its statistics are updated too, usually a few minutes. If new data can't be read, the version in use stays; `deploy.sh logs` says why.
- **Video links** use the YouTube alignment saved in the tagger. Without one, the link is marked as inexact.

Try it on this computer, without sign-in:

```sh
python3 -m venv .venv-mcp && .venv-mcp/bin/pip install --require-hashes -r apps/mcp/requirements.txt
.venv-mcp/bin/python apps/mcp/server.py
claude mcp add --transport http hs11-local http://127.0.0.1:8768/mcp
```

Tests: `python3 -m unittest discover -s scripts -p 'test_mcp_data.py'` and, with the SDK, `.venv-mcp/bin/python apps/mcp/test_server.py`.

## Host it on the NAS

It is part of the same Docker project as the tagger and the roster app ([first-time setup](video-tagger.md#hosting)). Until `MCP_ACCESS_AUD` is set, the server runs but answers nobody. So protect the address first:

1. In Cloudflare Zero Trust, under **Access controls > Applications**, create a self-hosted application for `mcp.heren11.nl`. Give it the same Allow policy as the tagger.
2. In its **Advanced settings**, turn on **Managed OAuth**. Under **Allowed redirect URIs**, add the callback of each LLM app: `https://claude.ai/api/mcp/auth_callback` for Claude. ChatGPT shows its own when you add the connector. For Claude Code, turn on **Allow localhost clients** and **Allow loopback clients**.
3. Copy the application's audience tag to `MCP_ACCESS_AUD` in `apps/deploy/.env`.
4. Run `apps/deploy/deploy.sh check`, then `apps/deploy/deploy.sh deploy`. If only the MCP server fails to start, the deploy warns and keeps the other apps running.
5. In the Cloudflare tunnel, add the public hostname `mcp.heren11.nl` with service **`http://mcp:8768`**.

If a sign-in works but every question fails with 401, the audience tag belongs to another application.

## Connect

- **Claude** (web, desktop, phone): **Settings > Connectors > Add custom connector**, address `https://mcp.heren11.nl/mcp`. Claude opens the Cloudflare sign-in, which emails a code.
- **Claude Code:** `claude mcp add --transport http hs11 https://mcp.heren11.nl/mcp`, then `/mcp` to sign in.
- **ChatGPT:** add it as a custom MCP server with OAuth. Which plans allow this changes; see OpenAI's help.

## Protection

- **Cloudflare Access is the login.** The server checks the signed pass on every request itself (`apps/tagger/access.py`), so it stays closed if the Access application is removed. To remove someone, delete their address from the policy, then revoke them under **Team & Resources > Users**.
- **No secret in the address.** Addresses end up in logs and histories, and one shared secret can't be taken away from one person.
- **SQL is boxed in.** The database file is opened read-only, only `SELECT` on the described tables passes, and it runs in a process of its own with limited rows, time and memory. The database holds what is published in this repository, plus the YouTube links and offsets saved in the tagger.
- **The log** (`deploy.sh logs`) has the email address of who asked, never the question. It stays on the NAS.

## Adding tools that change something

There are none yet. When they come:

- Keep them apart from the read-only tools, off by default behind their own setting, and allow only listed people. `Gate` in `server.py` knows the signed-in address; it still has to be passed on to the tool.
- Let them open a pull request, as the tagger does (`apps/tagger/tagger_publish.py`). The data in this repository stays the only source.
- Mark them `read_only_hint=False`, so that LLM apps ask before they run.

## Updating the SDK

Change the version in `apps/mcp/requirements.in`, then:

```sh
cd apps/mcp && uv pip compile --universal --python-version 3.12 --generate-hashes --no-header --no-annotate requirements.in -o requirements.txt
```
