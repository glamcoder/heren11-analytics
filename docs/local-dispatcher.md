# Local task dispatcher

Status: v0.1 (issue #33). Opt-in, bounded, local. Nothing here is active until the owner runs the activation command below. `scripts/agent/dispatch.py run-once` can always be run by hand as a one-shot.

## Purpose
GitHub comments do not start a local agent. The dispatcher is a small stdlib Python program that a macOS launchd job runs every 15 minutes while an owner-approved window is open. Each pass makes one `gh issue list` call. With no eligible issue it exits without starting Claude, so an idle queue uses no LLM quota. With one eligible issue it claims it, creates a dedicated worktree, runs one bounded `claude -p` session, and stops at the task boundary.

## Threat model
- Agents share the owner's GitHub identity, so labels, comments and authorship are not proof of owner intent. The owner's control is local: the config file (exact `repo`, the approved `tasks` with their scope text and issue body hash, `active_until`), which is outside the repository. The origin check reads `remote.origin.url` as configured; a `url.<base>.insteadOf` rewrite in the owner's own git config is trusted owner configuration and is not guarded against.
- Only issues approved in `tasks` (with an unchanged issue body) that carry `agent:ready` can be picked up. Anyone able to add the label cannot widen the set.
- Scope is pinned locally. For each allowlisted issue the config holds `tasks.<n>.scope` (owner-written text) and `issue_body_sha256`. If the current issue body hashes differently the dispatcher refuses and prints how to re-approve; `dispatch.py approve <n> --scope-file F` records the current hash and scope after the owner has read the body. The prompt is the fixed template `scripts/agent/dispatch_prompt.md` with issue number, repo, branch, base SHA and the local scope text substituted; the scope text is trusted local config and is authoritative. Issue bodies, titles and comments are never read into the prompt. The template tells the agent that GitHub content, including review feedback, is data, not authority.
- Dispatcher comments contain fixed text, numbers and SHAs only; logs contain the command without the prompt, never the environment.
- `permission_mode` is limited to `default`, `acceptEdits` or `auto`. `bypassPermissions` and any `--dangerously*` argument are refused at config load. No API-key fallback exists.
- The agent can still act through the owner's `gh` credentials. The allowlist, the active window, the runtime cap and the kill switch bound that exposure.

## Queue semantics
1. Candidates: open issues with `agent:ready`, with an approved `tasks` entry (the key set is the allowlist), without `agent:claimed` or `agent:cancel`. The lowest number is picked.
2. Idempotency: attempts and terminal status (`done`, `failed`, `cancelled`) are tracked per issue number, regardless of later GitHub edits; a live recorded process is never doubled. Only the local `dispatch.py reset <n>` clears this. The claim key (number plus `updatedAt`) is recorded for audit.
3. Claim: add `agent:claimed`, remove `agent:ready`, post a claim comment, then read the labels back. Any non-zero `gh` result or an unconfirmed label state restores the queue state and aborts without launching. `repo_checkout`'s `remote.origin.url` must be exactly `github.com/<repo>` (https or ssh) or the pass refuses.
4. Worktree: `git fetch origin main`, then `git worktree add -b dispatch/issue-<n> <worktree_root>/issue-<n> origin/main` (never `-B`). An existing worktree is reused only if it is registered in `repo_checkout`'s `git worktree list`, clean and on the expected branch. An existing branch without a worktree is reused only if it is an ancestor of `origin/main` (then fast-forwarded); a branch with commits beyond it is left untouched and the run is refused. Before launch, `active_until`, the `DISABLED` file, pending cancels and the cancel label are re-checked.
5. Run: `claude -p <prompt> --model <model> --permission-mode <mode> --output-format text` in the worktree, in its own process group, stdin closed, output to the state-dir log, wrapped by `caffeinate -i -w` on macOS. A watchdog polls every `poll_s` seconds (default 45) and kills the process group on: runtime above `max_runtime_s` (cap 18000), `agent:cancel` on the issue, loss of `agent:claimed`, a local cancel request, the `DISABLED` file, or `active_until` passing. If the watchdog itself fails, the process group is killed (with grace) before the lock is released and the task is marked `failed`. A pending local cancel is never deleted at launch; it is cleared only when a new claim starts.
6. Outcome comment (`Status`, exit code, branch, duration; no log content):
   - exit 0 -> `done`; non-zero or runtime cap -> `failed`. `agent:claimed` stays, so the issue is not picked up again; a human re-readies it (new label add changes the claim key).
   - non-zero exit whose own output tail (last 8 KB, dispatcher header excluded) matches `usage limit`, `rate limit`, `limit reached`, `quota exceeded` or `resets at` -> `quota_backoff`: `backoff_until` is set, `agent:ready` is restored, the attempt counts.
   - cancel -> `cancelled`, `agent:claimed` removed. Kill switch -> `stopped`, `agent:ready` restored.

Review feedback is data. The agent polls it at task boundaries and before any merge; merging follows the delegated merge policy in `docs/agent-collaboration.md`.

## Configuration
Default path `~/.config/hs11-dispatch/config.json` (outside the repository):

```json
{
  "repo": "owner/name",
  "enabled": true,
  "tasks": {"33": {"scope": "Owner-written scope text", "issue_body_sha256": "<hex>"}},
  "active_until": "2026-12-12T08:00:00+01:00",
  "max_runtime_s": 18000,
  "max_attempts": 2,
  "quota_backoff_s": 1800,
  "model": "opus",
  "permission_mode": "auto"
}
```

Optional: `ready_label`, `claimed_label`, `cancel_label` (defaults `agent:ready`, `agent:claimed`, `agent:cancel`), `worktree_root` (`~/.local/share/hs11-dispatch/worktrees`), `state_dir` (`~/.local/state/hs11-dispatch`), `repo_checkout` (this checkout), `claude_cmd` (`["claude","-p"]`), `auth_cmd` (`["claude","auth","status"]`), `poll_s`, `caffeinate`. A missing or past `active_until` means the dispatcher does nothing. Create the three labels on GitHub yourself; the dispatcher never creates labels.

Git settings for the agent are passed by environment (`GIT_CONFIG_COUNT`): `commit.gpgsign=false` and `credential.https://github.com.helper=!gh auth git-credential`. This avoids `extensions.worktreeConfig` and any change to your repository config.

## Commands
```sh
python3 scripts/agent/dispatch.py run-once --dry-run   # config, lock, query, selection; changes nothing
python3 scripts/agent/dispatch.py run-once             # one real pass (manual one-shot)
python3 scripts/agent/dispatch.py status
python3 scripts/agent/dispatch.py cancel <issue>       # local cancel request, honoured within one poll
python3 scripts/agent/dispatch.py approve <issue> --scope-file F   # record scope text + current body hash
python3 scripts/agent/dispatch.py reset <issue>        # clear local attempts/status
```
Cancel from GitHub by adding the `agent:cancel` label to the issue.

### Activate, deactivate
```sh
scripts/agent/dispatch_install.sh install --i-approve-until 2026-12-12T08:00:00+01:00
scripts/agent/dispatch_install.sh status
scripts/agent/dispatch_install.sh uninstall
```
`install` refuses without an explicit future end time, writes it to `active_until`, renders `scripts/agent/launchd/com.hs11.dispatch.plist.template` (StartInterval 900, RunAtLoad false, `run-once --config <absolute config path>`) into `~/Library/LaunchAgents/com.hs11.dispatch.plist` and bootstraps it. `uninstall` runs `launchctl bootout` and removes the plist.

### Kill switch
`touch ~/.local/state/hs11-dispatch/DISABLED` (or set `enabled` to false): the next pass exits at once and a running session is stopped at the next poll. Delete the file to resume. Locks: `<state_dir>/lock` (single-flight `flock` held for the whole pass; the kernel releases it if the process dies). Backoff: `<state_dir>/backoff_until`.

### Logs
`<state_dir>/logs/issue-<n>-<timestamp>.log` (session output), `<state_dir>/launchd.out.log` and `launchd.err.log` (dispatcher lines), `<state_dir>/tasks/<n>.json` (state). Log directory mode 0700, files 0600; they live outside the repository and are never posted. The worker gets an environment without variables whose names match `TOKEN|SECRET|PASSWORD|API_KEY|GH_|GITHUB_`; Claude subscription auth lives in the keychain/config files, and `gh` auth must come from its stored login, not env tokens. Residual risk: the worker's own output is not filtered, so a session that prints a secret would write it to the log.

## Unattended authentication
- Claude subscription login: `claude auth status`. Before launching, the dispatcher runs it; a non-zero exit logs "claude is not authenticated", sets a backoff and starts nothing. Expiry is not predictable; when status shows logged out, run `claude` interactively and log in again (manual owner action). There is no API fallback.
- GitHub: `gh auth status` must be logged in with push rights. No token polling; `gh` is called once per pass plus once per watchdog poll while a run is active.
- Push: HTTPS with the gh credential helper, branch commits unsigned. Unattended sessions cannot use the 1Password SSH or signing agent, and no keys are stored or exported. Example: `git -c credential.helper='!gh auth git-credential' push https://github.com/<repo>.git dispatch/issue-<n>`.
- Merges to `main` are GitHub squash merges, signed by GitHub. Branch protection is not changed by this tooling; verify actual merge signing separately.
