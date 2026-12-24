# Roster app

A small website for HS11 to set the match roster in Nevobo's DWF (Digitaal Wedstrijdformulier): who plays, shirt numbers, captain, libero and coach, plus the team defaults. It will run at `dwf.heren11.nl`. DWF itself keeps working as before and stays the only place where rosters are stored.

**Status: read-only.** Saving is built and tested against a fake DWF, but has never been tried on the real one. It is off unless `ROSTER_WRITERS` names someone.

## How it works

```
browser ──HTTPS──▶ Cloudflare ──tunnel──▶ roster :8766 ──HTTPS──▶ dwf.nevobo.nl
```

| Part | File |
|---|---|
| Web server, sign-in, permissions, saving | `apps/roster/server.py` |
| DWF client (the queries and mutations DWF's own web app uses) | `apps/roster/dwf.py` |
| Squad rules, and which steps turn one roster into another | `apps/roster/rules.py` |
| Page | `apps/roster/static/` |
| Fake DWF for development and tests | `apps/roster/fake_dwf.py` |
| Tests | `scripts/test_roster_app.py` |

Python standard library only, no build step, no database.

**Opening an empty match** shows the team defaults as a preview. Nothing is written until someone presses Save. DWF's own site does write at that moment: opening a team there fills the match form.

**Saving** a match:

1. Reads the match again. If someone changed it in the meantime, or play has started, it stops and shows the latest roster.
2. Checks the squad against the sizes Nevobo allows for that match.
3. For an empty match, lets DWF load the defaults first (`preparation_loadDefaultTeam`).
4. Sends one request per change. DWF has no "save everything" call.
5. Reads the match back. Only what DWF really has now is reported as saved.

**Defaults** are Nevobo's own team defaults. Taking someone off the list only clears their "default" mark; nobody is deleted. Matches that already have a roster don't change.

## Access

- Everyone signs in with their own Nevobo account. The password is passed to Nevobo once. It is not stored or logged. The DWF session is kept in memory, for at most 12 hours without use; a restart signs everyone out.
- Only people on the HS11 team list get in, matched by full name within the club. That match also gives the person's relatienummer, which DWF doesn't return at sign-in. Anyone not recognised is refused and shown their DWF account number; add that number to `ROSTER_ALLOWED_USERS` to let them in. Their relatienummer stays unknown, so they can only save with `ROSTER_WRITERS=*`.
- After 5 wrong passwords for one account, sign-in for it pauses for 15 minutes.
- Accounts that need a second step to sign in don't work yet.
- The page shows names, so it is never public. Names must not end up in this repository: the fake DWF and the tests use invented ones.

## Run it here

Against the fake DWF (sign in as `emil`, password `volley`):

```sh
python3 apps/roster/fake_dwf.py
ROSTER_DWF_URL=http://127.0.0.1:8767 ROSTER_WRITERS='*' python3 apps/roster/server.py
```

Against the real DWF, read-only: `python3 apps/roster/server.py`, then open http://127.0.0.1:8766.

## Host it on the NAS

The roster, the tagger and the Cloudflare tunnel are one Docker project, deployed together with `apps/deploy/deploy.sh`. So the tunnel is always started with the apps, and one command covers everything. First-time setup: [video-tagger.md, "Hosting"](video-tagger.md#hosting).

For a NAS that already runs the tagger:

1. Optionally add the `ROSTER_` settings from `apps/deploy/.env.example` to your `apps/deploy/.env`. Without them the app uses `https://dwf.heren11.nl` and is read-only.
2. `apps/deploy/deploy.sh smoke` checks both apps in Docker on this computer.
3. `apps/deploy/deploy.sh deploy` uploads the committed `HEAD` and starts everything. If either app doesn't answer, it goes back to the previous release.
4. In the Cloudflare tunnel, add the public hostname `dwf.heren11.nl` with service **`http://roster:8766`**.

`deploy.sh status` shows whether both apps answer and the tunnel runs. `restart` starts whatever is missing, the tunnel included. A tunnel that already runs is left alone; add `--with-tunnel` to restart it too. A deploy or restart signs everyone out of the roster.

Run only one `cloudflared` for this tunnel. Cloudflare spreads visitors over every connector that uses the same token, and one outside this Docker project can't find `roster` or `tagger` by name.

## Turning saving on

1. Set `ROSTER_WRITERS` in `apps/deploy/.env` to one Nevobo relatienummer (like `ABC1D2E`) and deploy again. The app shows you yours in the banner while saving is off. Separate several with commas. Never commit real ones.
2. That person changes a real roster that needs changing anyway, then checks it in DWF. The first save of the team defaults needs its own check.
3. When both work, set `ROSTER_WRITERS=*`.

The API is unofficial and can change without notice. Every match has an **Open in DWF** link as a fallback.
