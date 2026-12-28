# Video tagger

A browser page for adding what the score log cannot show: how each point ended, the shirt number involved, reception grades on the opponent's serve, and each set's starting six. Optional [details](#optional-details) say more: serve type and zone, type of attack, digs, and the attacks of a long rally. It is a front end on the existing recording pipeline (ADR 0004). The tagger adds nothing new to publish: its output goes through `export_helper.py validate` and `install` like any other recording export.

## Run it

```sh
python3 apps/tagger/tagger_server.py            # http://127.0.0.1:8765/
```

- Needs Python 3.11+. `ffprobe` is only needed to find local video files by duration.
- Only matches already published under `data/<season>/matches/` are listed. Rally rows, scores, serving and timing come from there. The tagger never adds, removes or rescores rallies.
- By default the server listens on `127.0.0.1` with no login. Tags and candidate files stay in gitignored paths. To share it with the team, see [Hosting](#hosting).

### Video sources

Each part of a match plays from YouTube when it has a link, otherwise from a local file. When both exist, **Sync ▾** in the video bar has a selector that switches between them (remembered per browser).

- **YouTube.** A single-part match uses the manifest's `youtube_url`. The video streams from YouTube straight to the browser and never through the server. Rally times belong to the original recording, so a trimmed upload needs an offset (YouTube time = recording time + offset); see [Aligning YouTube](#aligning-youtube).
- **Local file.** Each `video_id` is matched to the one file in `recordings/video/` (or `TAGGER_VIDEO_DIR`) whose duration agrees within 1 s. The server streams it with HTTP Range requests.
- **Overrides** go in `recordings/work/<id>/tagging/videos.json`, keyed by `video_id`. A value is a file path (relative to the video folder, or absolute), or an object with `file`, `youtube` (URL or id) and `offset`, where YouTube time = recording time + offset. A multi-part match needs this for YouTube, because one upload covers several parts:

```json
{"part1": {"youtube": "https://youtu.be/<id>", "offset": 0},
 "part2": {"youtube": "https://youtu.be/<id>", "offset": 4430.0, "file": "match-part2.mp4"}}
```

### Aligning YouTube

Uploads are often trimmed. In December 2026, 2017335 lacked its first 897 s, and other uploads were 4–21 s shorter than the recording. Until a match is aligned, the page compares the lengths. If YouTube is more than 2 s shorter, it warns and offers **Use −N s**, which assumes the start was cut. To align exactly:

1. Pick any rally that has a score-change time (most do), for example set 1, rally 1.
2. Seek the YouTube video to the moment the scoreboard changes after that rally. Use ←/→, Shift+←/→ and PgUp/PgDn (±30 s), or the **Whole recording** slider in **Sync ▾**. That menu stays open while you move the video.
3. Press **A** (or **Align** in the menu) and confirm.

The offset is saved for everyone in `recordings/work/<id>/tagging/videos.json`, with who aligned it. **Sync ▾** shows it. Check it by replaying a few rallies across the match.

**Sets cut from the upload.** Some uploads skip sets (2017651 against Jonas covers about half of the recording), so each set can have its own offset. **Sync ▾** shows the current set's YouTube status and two buttons:

- **Set start here (Y).** With YouTube as the source, pause at the first serve of the set and press Y. The offset comes from that set's first rally: its serve time when recorded, otherwise an estimate about 12 s before its score change. Fine-tune with **A** on any rally of the set.
- **Not on YouTube / It is on YouTube.** Marks a set as missing from the upload. Its rallies then play from the local file, or show that no video is available.

Align (A) also saves for the current set. A set without its own offset uses the part's offset; the first set offset saved for a part also becomes that part's offset. In `videos.json`:

```json
{"part1": {"youtube": "<id>", "offset": -971.0,
           "sets": {"2": {"offset": -971.0}, "3": {"skip": true}}}}
```

## Tagging a match

1. Pick the match. The page jumps to the first untagged rally and plays it from just after the previous point. With "stop at point" on, it pauses about 2 s after the scoreboard changed.
   - **The line under the video** is this rally only. Click or drag it to move the video. Its marks are the serve (S), each attack with a time (blue ours, orange theirs), the end, and the moments an AI tag asks about (?). Click a mark to see that moment.
   - **The page follows the window.** In a tall window the video takes the full width and the fields stand right under it. In a wide one they stand next to it. On a phone everything is in one column.
2. At the start of each set, press **L** and enter the six shirt numbers by zone, the setter, and the first server. Setter 243 and libero 200 are filled in when they are on the match roster. "Replaces at first serve" follows by itself: the middle who starts in the back row, or nobody when that middle serves first. Choose somebody else to keep your own choice; without a libero it is empty. If the score log has the wrong team serving first, choose the right one under "First serve": it corrects rally 1, and only that. **Remove the starting six** in the same window takes your entry back. When the recording starts later in the set, enter the six as they stand in the first logged rally, then place one player there (see below). If the match has a team sheet (`team-sheet.json`), the six and the substitutions are already there; press **L** only to correct them, which then replaces the sheet for that set. From then on, the page suggests our server for every rally on our serve, also where an AI tag left the server out. It tracks the rotation from the score log and substitutions. When the log does not say who served, it uses the winner of the rally before, or the first server you entered. After missing rallies it goes on if the score leaves only one possibility; otherwise enter our server once, and it continues from there.
   - **When the rotation is lost or wrong,** click a zone under "Our rotation" and choose who stands there. One player is enough, because the order never changes within a set. The page then fills in the other rallies of the set, before and after, as far as the log is clear. A rotation that was already known before this rally stays. The note stands in the rally list (⟳), where **×** takes it back. For a player who is not among the six, enter a substitution first.
3. For each rally, fill in the panel next to the video from top to bottom, in the order of the game. You can do it while the rally plays; every field is there from the start.
   - **Serve and reception.** On the opponent's serve, say how we received it (**Q**) and who received. On ours, how they received. Our server is filled in from the rotation and saved with the rally. Pressing **S** at the serve is optional: it only makes the time of the serve exact.
   - **Attacks.** Press **K** for each attack, or skip them. The page switches teams by itself. Pressed while the rally plays, **K** also saves the time of the attack.
   - **Rally end.** Choose how the point ended (**1–9**). The list only offers what fits who served and who won. This also marks the rally end at the current frame (or press **E**). If you noted attacks, the last one becomes the attack that ended the rally, so you never enter it twice. That attack stands in the same block as the result. Click the result again to take it away. When the rally was published with another result, the page says so in orange.
   - Only the rally end is needed. All other fields are [optional](#optional-details).
   - **Shirt numbers** open next to the field they fill: by themselves when a player is the next step, otherwise when you click the field (or press **Tab**). Type the number and press Enter, or click it. While the numbers are open, digits type a number; otherwise they choose the rally end. The six on court stand as on the court, the others below them; only shirts on the DWF match roster are listed. The libero counts as on court while one of the two middles is in the back row and not serving; that middle is then listed under "Others". Liberos have a dashed border, and cannot be chosen as server or blocker. **Esc** or a click elsewhere closes the numbers without a change. You can use the video controls while they are open.
   - Press **U** if unsure. The rally then gets low confidence and does not count towards rates.
   - Press **Enter** to save and move to the next rally. Saving is instant, and an ordered background queue writes to the log.
   - **Clear** (Delete) empties the rally. The same button then says **Undo clear**, until you enter or save something new in that rally.
   - If you leave a rally without saving, what you entered stays in this browser tab and the list shows "not saved". Closing the tab loses it.
   - **Wrong winner?** next to the score is for a point that the scoreboard gave to the wrong team. The page works out the scores, who served and the rotation again from there. The operator put the score right later, so the set must still end on the same score: the page says when another rally needs correcting too, and nothing can be sent until then. Tag how the corrected rally ended; its earlier tag and the AI's are dropped. A saved server, ace or serve error that no longer fits shows as **✓ !**. The list shows each correction (⚑), where **×** takes it back. Rallies that are missing from the log, or in it twice, cannot be corrected this way.
4. **B** records a substitution and **T** a timeout, both placed before the current rally. The list shows them there; × removes one.
5. The list shows what each rally needs: ✓ tagged, **?** check the AI, ○ to tag. **To do** shows only the last two, and saving then goes to the next of those.
6. **Compile & validate**, in the **⋯** menu, builds the candidate and runs the full validator chain. It shows the result.

Press **?** for all keys. **EN/RU** switches the interface language.

## Optional details

Skip any of them: an empty field means "not recorded", and nothing here stops a save or **Send tags**. When none is empty, the page says **✓ All details complete** above the save button. A touch on the block and a covered block are left out of that: they may simply not have happened.

| Where | What | Keys |
|---|---|---|
| Serve | Type: float, power | **F** |
| | Zone where it landed | **Shift** + **1–6** |
| | Serve error: into the net, or out | **M** |
| They received it | Well, badly, or straight back to us; then who of us dug that ball, and how well | **Q** |
| Each attack, also the last one | Our attacker, and who set it (after three touches) | type the number |
| | Type: spike, tip or roll shot, setter dump, free ball | **Z X C V** |
| | Where it came from: left, middle, right, back row | **Shift** + **Z X C V** |
| | How many touches; an attack error: into the net, or out | click; **M** |
| | Their attack: who touched it on the block or dug it, or that nobody went for it | click |
| | When it was hit | **K** while the video plays, or ⏱ for the moment the video is at |
| Below the attacks | Add the next attack | **K**; **Shift** + **K** for the other team |
| Next to "Not sure" | "No attack missing" | **O** |

- **Left and right are as you see them on the video.** The small court and the directions are drawn for a camera behind our team. The data stores them from each team's own side.
- **Filled in for you:** three touches (two for a setter dump) and our setter, when the starting six is known. They are saved as you see them, so change them when they are wrong. To remove a number, click its field and choose "No player".
- **Attacks.** Most rallies need only the last one, and it appears when you choose the rally end. For a longer rally, press **K** for each attack, starting with the first after the reception. The page switches teams by itself (**Us / Them** in the open attack corrects it) and asks for the next number: our attacker, or who dug their attack. For our attack, "Blocked, covered by" means that they blocked it and we kept the ball up. One attack is open at a time. Click another one to open it.
- **Tick "no attack missing" (O) when that is true.** Only those rallies count towards attack percentages.
- **Times.** An attack's time is a link: click it to see that moment. ⏱ sets it to the moment the video is at. An attack added after the rally, with the video already at its end, gets no time.
- **Positions (P)** are for the set you are in, because a player can change position between sets. They are filled in from the starting six and the substitutions. Save only to correct something: it counts for that set only.

## AI pre-tags

When the video-analysis skill has pre-tagged a match (`data/<season>/matches/<id>/ai-tags.jsonl`, see [the skill](../.agents/skills/volleyball-match-analysis/SKILL.md), Stage 5), each rally in the list gets a sign:

| Sign | Meaning | What you do |
|---|---|---|
| **AI** ✓ (green) | AI tag with high confidence | Nothing. It counts as tagged. Open it to correct it if you disagree. |
| **AI** ? (yellow) | AI tag with low confidence. It counts in the statistics until someone checks it. | Verify. The top of the fields says in one line what the AI saw, then what it doubted. A time in a doubt is a link to that moment. Correct anything wrong, then press **Enter**. |
| ○ | No AI tag | Tag it as usual. |
| ✓ | Tagged by a person | Done. A person's tag always wins over the AI's. |

- The page opens at the first rally with ? or ○, and **N** jumps to the next one. A link with `&r=<set>.<rally>` (for example `?m=2017335&r=1.6`) opens that rally, so you can send a teammate the exact one.
- Above the list you see what is left in this set ("35 to check, 3 to tag").
- **Clear** (Delete) on a green or yellow rally rejects the AI's tag: the rally turns to ○ and the AI tag is not sent. If it is already published, it stays until someone tags the rally. Tag it again to replace it, or press **Undo clear**.
- An AI starting six with high confidence is used for rotation and server suggestions. A low one shows its doubts and is prefilled when you press **L**.
- On the match list, the Tagged column adds the AI counts.
- **Compile & validate** and **Send tags** use your tags, and the green and yellow AI ones where nobody tagged. The report lists the AI tags used (`ai_used`), the yellow ones among them (`ai_provisional`), and AI line-ups with low confidence (`ai_pending`), which are not published.
- AI pre-tags can hold details too. They are shown for you to check, and are published only when you save the rally, also for a green one.
- If the AI file is invalid, the page says so and works without it.
- **Blind mode:** press **Hide AI suggestions** in the **⋯** menu to hide every AI suggestion, its signs, and the endings published earlier (some came from an AI analysis). Use it for rallies that will test the AI. The top bar then says "AI suggestions hidden". That stays on in this browser, also for other matches, until you click it. A link with `&blind=1` or `&blind=0` sets it too. It only changes what you see: compiling and publishing still use the AI tags.
- When two models pre-tagged the match, a yellow rally that starts with "Both models agree" needs only a quick look. The others say where the models differ.

## Files

| Path | What |
|---|---|
| `recordings/work/<id>/tagging/tags.jsonl` | Append-only event log, one JSON object per line, last write wins. This is the source of truth for tags. |
| `recordings/work/<id>/tagging/candidate/` | Compiled work directory (`export/`, `player-evidence/`), rebuilt on every compile. |
| `scripts/rally_details.py` | The optional details: allowed values, and how they become contacts (tested in `scripts/test_rally_details.py`). |
| `scripts/tag_compile.py` | Deterministic replay and merge (tested in `scripts/test_tag_compile.py`). |
| `apps/tagger/tagger_server.py`, `apps/tagger/static/` | Server and page (tested in `scripts/test_tagger_server.py`). |
| `data/<season>/matches/<id>/ai-tags.jsonl` | AI pre-tags from the video-analysis skill (public, read only by the tagger). |
| `data/<season>/matches/<id>/published-tags.json` | Which tags the published data already includes (public, no names; see [Corrections outside the tagger](#corrections-outside-the-tagger)). |
| `data/<season>/matches/<id>/team-sheet.json` | Line-ups and substitutions: those the team gave before the analysis, and those entered in the tagger (public). |
| `recordings/work/<id>/tagging/videos.json` | Optional video overrides: file paths, YouTube links and offsets. |
| `recordings/work/video-durations.json` | Lengths of the local video files, so they aren't read again after a restart. Safe to delete. |
| `apps/tagger/tagger_publish.py` | The **Send tags** job (tested in `scripts/test_tagger_publish.py` against a local repository). |
| `apps/deploy/` | Hosting: `Dockerfile`, `compose.yaml` (tagger, [roster app](roster-app.md) and cloudflared), `deploy.sh` (here), `nas.sh` (on the NAS), `sync_tags.py`, and the `.env`/`remote.env` examples. |

## What a tag writes

- **`rallies.csv`** (tagged rows only): `outcome`, the team `actor` (the winner for ace, kill and block; otherwise the team at fault), `outcome_confidence` (`medium`, or `low` if unsure), and `review_status=reviewed`. A `score_only` row becomes `partial`. Aces and serve errors set `phase=serve`, and reception errors set `phase=reception`. When both serve and end are marked, `t_serve`, `t_end` and `timing_confidence=medium` are also set.
- **`player-actions.json`:** one record per tagged rally, `review=partial`, built from a fixed mapping.
  - Our serve becomes `serve`: `in_play` when the serve was marked, `ace` or `error` when it ended the point.
  - The graded reception becomes `reception`.
  - The deciding contact becomes one of `attack kill`, `attack error`, `block point`, `reception error`, or our `attack blocked_terminal` plus their `block point`.
  - Opponent contacts have `actor: null`.
  - Ball handling, net, line, rotation and other faults are recorded only at team level.
  - Serve coverage is `complete` when a serve action exists, and reception coverage when our first reception is graded. Everything else is `partial` or `not_reviewed`.
  - `on_court` is written only for rally 1 of a set: the observed starting six, with the libero swapped in, when the lineup was taken before the marked serve. Later rallies keep a six that a video analysis observed, as long as it still fits the tag; otherwise they get `null`, because libero swaps are not tracked.
  - Details become fields of these contacts, or contacts of their own: our set, earlier attacks, digs, block touches ([data contract](data-contract.md), sections 5 and 5e). Our server is recorded with or without a serve mark. A rally that was published without its server gets it from its tag at the next **Send tags** (`servers_added` in the report); nothing else in it changes.
  - A tagged rally keeps the contacts a video analysis recorded for it. The tag completes and corrects them, and wins where they differ. The compile report lists these rallies (`completed_records`), and details it had to leave out (`details_skipped`).
  - What an earlier tag wrote for the rally is replaced by the new tag.
  - `positions_by_set`: who played where in each set, from the starting sixes and your corrections. A list saved before positions were per set still counts for the whole match, except for a player whose position changed between sets according to the starting sixes.
- **`anchors.json`:** per set, `first_server` and `start_rotation` (`R1`–`R6` from the setter's zone, per [`hs11-rotation-reference.md`](hs11-rotation-reference.md)), both `observed`. A player you placed under "Our rotation" becomes a checkpoint (the rotation at that rally, never the shirt number). One that contradicts the starting six and the score is left out and listed in the report (`rotations_skipped`), because it would make the rotations of the whole set unknown. A set whose first rally is not in the log gets no start, only these checkpoints (`lineups_skipped` says so). Existing checkpoints are kept.
- **`team-sheet.json`:** the starting sixes and substitutions entered here, with the score when each player came on (shirt numbers only). A set replaces what the sheet had for it; the shirt colours and the camera corner stay. Substitutions entered for a set without a starting six join the six the team gave. A set that does not fit, for example because the player who goes out is not on court, is left out and listed in the report (`sheet_skipped`), and the other tags are still sent. Taking a starting six back removes its set.
- **Kept private:** timeouts entered here, and who entered what, stay in `tags.jsonl`.

**Corrected winners** (`winners_corrected` in the report) change `winner`, the scores and `serving` in `rallies.csv`. The scoreboard's own file in `data/overlay/` and the official result stay as they are, and the pull request lists each one. Once published, take one back by correcting the winner again.

Compiling refuses: a corrected winner that leaves the set on another final score, shirts not on the DWF roster, a libero serving or blocking, an ace or serve error by the team that did not serve, and a team sheet or AI starting six that contradicts the logged first server. A starting six that a person entered corrects the log instead (`serving` of rally 1, listed as `first_serves_corrected`).

## Hosting

To let teammates tag from their own browsers, run the tagger in Docker behind a Cloudflare tunnel (`apps/deploy/`). It is set up for a NAS such as Synology, but runs on any Docker host. The same Docker project also runs the [roster app](roster-app.md) and the [MCP server](mcp-server.md), so all commands below cover all of them and their shared tunnel.

```
browser ──HTTPS──▶ Cloudflare ──tunnel──▶ cloudflared ──(internal network)──▶ tagger :8765
   └──────────── video straight from YouTube ────────────┘
```

Everything runs from your own checkout. The NAS needs only SSH, `tar` and Docker (Container Manager); it does not need git or Python.

**One-time setup**

1. In Cloudflare Zero Trust, protect the tagger's hostname first: under **Access controls > Applications**, create a self-hosted application for it, with an Allow policy that lists the team's email addresses and **One-time PIN** as the login method. Give it a long session (one month), so nobody's sign-in ends while tagging. Then create a tunnel. Add a public hostname (for example `tagger.<your domain>`) with service `http://tagger:8765`, and copy the tunnel token. The roster app gets its own hostname in the same tunnel, with service `http://roster:8766`.
2. On the NAS, enable SSH, install Container Manager, and pick a folder such as `/volume1/docker/hs11-tagger`. Docker needs `sudo` unless your user is in the `docker` group.
3. Here, copy `apps/deploy/.env.example` to `.env` and `remote.env.example` to `remote.env`, then fill both in (both are gitignored):
   - `.env`: `TAGGER_ACCESS_DOMAIN` (`<team>.cloudflareaccess.com`), `TAGGER_ACCESS_AUD` (the Access application's audience tag), `TAGGER_ORIGIN` (`https://` plus the hostname), `TUNNEL_TOKEN`, and `PUID`/`PGID` (run `id` on the NAS). Set `VIDEO_DIR` to a NAS folder only if you want the local-file fallback. `TAGGER_TUTORIAL` (optional) is the YouTube link of a how-to video; the page then shows **Tutorial** in its header.
   - `remote.env`: `NAS_SSH` (a name from `~/.ssh/config` works best), `NAS_DIR`, and `NAS_DOCKER`.
4. Run `apps/deploy/deploy.sh check`. It checks the settings, SSH, the folder and the user id, and changes nothing.
5. Optionally, run `apps/deploy/deploy.sh smoke`. It builds the image here and tests on `127.0.0.1` that the apps start and refuse strangers (needs Docker locally).
6. Run `apps/deploy/deploy.sh deploy`. To bring the tags you already made here, run `apps/deploy/sync_tags.py push` once.

**Passwords.** Each `deploy.sh` or `sync_tags.py` run logs in over SSH once and does everything through that connection. So a deploy asks for the SSH password once, then once more for `sudo`. With an SSH key on the NAS, only the `sudo` question remains.

**What `deploy` does**

1. Checks `.env`. GitHub runs the tests on every pull request, so deploy commits from `main`; `--with-tests` runs the tagger and roster tests here first.
2. Uploads the committed `HEAD` as a `git archive` to `NAS_DIR/app.new`, with its commit id in `REVISION` and its commit time in `REVISION_DATE`. Only tracked files go: uncommitted changes, video, `recordings/work/` and secrets never leave this way.
3. Writes your `.env` to `NAS_DIR/.env` (mode 600), adding the NAS paths.
4. Runs `nas.sh activate` on the NAS. It keeps the running release as `app.old`, moves `app.new` into place and runs `docker compose up -d --build` for the apps. A running tunnel is left alone, unless its settings changed or you add `--with-tunnel`. Then it waits up to 60 s for the tagger and the roster app to answer. If either doesn't, it moves the previous release back and restarts it.

The image is built on the NAS from `apps/deploy/Dockerfile`, which holds only Python and ffprobe. It is cached, so later deploys rebuild nothing unless the Dockerfile changed. The code is mounted from `app/`, so a deploy only swaps folders and restarts the two apps.

Folder layout on the NAS:

| Path | What |
|---|---|
| `NAS_DIR/app/` | Deployed code (one commit), mounted read-only. `app.old/` holds the previous release. |
| `NAS_DIR/work/` | Tags and candidates. Kept across deploys. |
| `NAS_DIR/videos/` | Default fallback video folder (or `VIDEO_DIR`). |
| `NAS_DIR/publish/` | Working clone used by **Send tags**. |
| `NAS_DIR/data/` | Match data fetched by **Pull from GitHub** (see below). Safe to delete: the tagger then uses `app/`. |
| `NAS_DIR/mcp-data/` | Match data fetched by the MCP server. Safe to delete. |
| `NAS_DIR/.env` | Settings and secrets. |

**Day to day**

| Command | What |
|---|---|
| **Pull from GitHub** (match list) | Fetch the latest matches from `main` without a deploy. |
| `apps/deploy/deploy.sh deploy` | Ship the committed `HEAD` (new tagger code, and its match data). |
| `apps/deploy/deploy.sh status` | Deployed revision, containers, whether the apps answer, and whether the tunnel runs. |
| `apps/deploy/deploy.sh logs` | Last 100 log lines of all containers. |
| `apps/deploy/deploy.sh rollback` | Swap back to the previous release. |
| `apps/deploy/deploy.sh restart` / `down` | Restart the apps, or stop everything. `restart` also brings back a missing tunnel. |
| `--with-tunnel` | Add to `deploy`, `restart` or `rollback` to restart a running tunnel too. |
| `apps/deploy/sync_tags.py status` | Tag lines on each side, and how many each side is missing. |
| `apps/deploy/sync_tags.py pull` | Bring the team's tags home (append only; add `--dry-run` to preview). |

**New matches without a deploy.** The match list has a **Pull from GitHub** button. It fetches the latest `main` (a shallow fetch, about 2 MB) into `NAS_DIR/data/` and unpacks it as a new snapshot next to the old one. When it is unpacked, the tagger switches to it in one step, so a page that is open during a pull keeps working. Below the button the page shows which commit the match data comes from.

- It only changes **match data**: published matches, player evidence, rosters, and the validation that **Compile & validate** runs. The tagger code itself still changes only with a deploy.
- Tags are never touched: they stay in `NAS_DIR/work/`.
- The tagger reads whichever is newer by commit time, the pulled snapshot or the deployed `app/`. So a deploy of a newer commit is never hidden by an older pull.
- It works without a GitHub token for this public repository. If `GITHUB_TOKEN` is set, it is sent as with publishing.

How it is protected:

- **Sign-in through Cloudflare Access.** Access emails a one-time code and lets in only the addresses on its list. It adds a signed pass to every request, and the tagger checks that pass itself (`apps/tagger/access.py`): signature, application, expiry. So if the Access application is ever removed, the tagger refuses everyone instead of standing open. The server refuses to listen on anything but loopback without these settings. To remove someone, delete their address from the policy, then revoke them under **Team & Resources > Users**.
- **Saves only from the tagger page.** A save or compile must be a JSON request from the same origin. Cross-site requests are refused, so another website cannot post through a teammate's logged-in browser.
- **Small surface.** No host port is published. The tagger container's only internet access is for GitHub (publishing and pulling). It runs as a non-root user with a read-only root filesystem and no capabilities. The checkout is mounted read-only; only `recordings/work/` (tags and candidates) and the publishing and pulled-data folders are writable. Response headers forbid framing and limit scripts to the page itself and YouTube's player.
- **Publishing goes through a pull request.** **Compile & validate** only checks. **Publish to GitHub** (optional, needs a token) opens a pull request that you review and merge. See [Publishing from the website](#publishing-from-the-website).
- **Who tagged what.** Every event is saved with the signed-in person's email address as `by`. The server sets it, so the page can't claim to be someone else. Older tags hold initials. Both stay in the gitignored `tags.jsonl` (and `aligned_by` in `videos.json`) and are never copied into the candidate or a pull request. Run locally, there is no sign-in.

Two people tagging the same rally: the last save wins. Split the work by set to avoid it.

## Publishing

```sh
python3 .agents/skills/volleyball-match-analysis/scripts/export_helper.py validate recordings/work/<id>/tagging/candidate
python3 .agents/skills/volleyball-match-analysis/scripts/export_helper.py install recordings/work/<id>/tagging/candidate
```

`install` approves the candidate, copies it over the published files, rebinds hashes, regenerates analytics and runs the privacy check. Review the diff and open a PR as for any recording change.

### Publishing from the website

With a GitHub token set up, the hosted page has a **Send tags** button. It sends everyone's new tags for review, **from all matches at once**, as one pull request. It doesn't matter which match is open, and the match list has the button too:

1. Updates a private working clone (`NAS_DIR/publish/`) and checks out the latest `main`.
2. Copies in the `tags.jsonl` and `videos.json` of every match somebody tagged. They stay gitignored, and who tagged is never committed.
3. Puts the tags on top of `main`, rally by rally: first what the tagger's open pull request already holds, then the newer tags. Then it compiles and validates. Reconciliation must be `verified`.
4. Runs `install` for each match with something new, which regenerates the analytics and runs the privacy scan.
5. Stages the accepted recording, evidence and statistics files of those matches under `data/<season>/matches/<id>/` together with the regenerated video indexes, readiness and active weekly bundle when available. If regeneration changes unrelated files, publication stops so the base data can be refreshed first.
6. Commits as "HS11 tagger" and pushes to the tagger's open pull request. If there is none, or the last one was merged or closed, it opens a new one from a new branch (`tagger/tags`, then `tagger/tags-2`, and so on). A branch whose pull request was merged or closed is never used again, so it does not matter whether you delete it.

**Why one pull request.** Every match changes the same shared files (season analytics, readiness, the weekly bundle). With a pull request per match, merging one would leave the others in conflict.

**A match that needs a fix** is left out and named on the page; the others are still sent. The exception is a match that the open pull request already holds: then nothing is sent until its tag is fixed, because leaving it out would remove it from the pull request.

Git merges nothing, so sending tags cannot run into a merge conflict. It never pushes to `main`, never force-pushes and never merges: review the pull request and its CI as usual. Any failure stops the job before the push.

**The pull request text lists, per match, every published value it would replace**, for example "Set 1, rally 7: deciding player #54 → #121". Check those first. You can write around that list; only the tagger's own part is updated.

**What people see.** "Sent for review" with the matches, "Nothing new to send", or what to do next. If a tag itself is wrong (a libero serving, a shirt not on the roster), the page names the rally. For anything else it says that the tags are saved and whom to tell (`TAGGER_CONTACT` in `.env`), with the error under **Technical details**.

### Corrections outside the tagger

You can correct published data in a normal pull request. You don't have to change the tagger's tags as well.

- `published-tags.json` in the match folder records which tag each published rally and line-up came from (the time it was saved, or a digest for AI tags; never who). It is part of the pull request, so `main` lists a tag only once it is merged.
- A tag that `main` already lists is not sent again, so your correction stays. Tagging that rally again in the tagger is a new decision: it is sent, and the pull request lists the value it replaces.
- You can also correct a rally on the tagger's open pull request, or on `main` while that pull request is open. The next send keeps both. If the same rally changed in both places, `main` wins.
- After **Pull from GitHub** or a deploy, the tagger shows the corrected values, with a note. A corrected line-up is kept in the published data, but the tagger still shows the line-up as it was entered. A corrected `team-sheet.json` stays until somebody changes that set's line-up, substitutions or point winners in the tagger.
- On the open pull request, change only rallies and line-ups of matches. If it touches files the tagger does not write, sending stops rather than drop your change: merge or close it first.
- A pull request closed without merging published nothing, so its tags are sent again next time. To drop a tag, clear or change it in the tagger.
- Installing a recording that was not compiled from tags (a new extraction) removes `published-tags.json`. All tags are then sent again, and the pull request lists what they replace.

Setup, once:

1. Create a fine-grained token on GitHub (Settings → Developer settings → Fine-grained tokens). Limit it to this repository only, with **Contents: Read and write** and **Pull requests: Read and write**.
2. Require a pull request for `main` (Settings → Rules, or branch protection), so the token cannot push there.
3. Set `GITHUB_TOKEN` in `apps/deploy/.env`, then run `apps/deploy/deploy.sh deploy`. `check` confirms the token type.

Anyone who can sign in to the tagger can open or update these pull requests, but only you can merge them. With publishing on, the tagger container has internet access so it can reach GitHub.

When the tagger is hosted without publishing, first run `apps/deploy/sync_tags.py pull` to bring its tags into this checkout. Then run `python3 scripts/tag_compile.py --match-id <id>`, followed by the two commands above. The hosted container cannot install, because its code is read-only.

Syncing never overwrites. A log is append-only, and events replay in order of their server time (`at`), so `pull` and `push` only append the lines the other side lacks. The result replays the same as one log written in order. Avoid tagging the same match here and on the NAS at the same time.
