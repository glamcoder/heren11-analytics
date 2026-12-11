# Local task dispatcher

Status: v0.1 (issue #33). Opt-in, bounded, local. Nothing here is active until the owner runs the activation command below. `scripts/agent/dispatch.py run-once` can always be run by hand as a one-shot.

## Purpose
GitHub comments do not start a local agent. The dispatcher is a small stdlib Python program that a macOS launchd job runs every 15 minutes while an owner-approved window is open. Each pass makes one `gh issue list` call. With no eligible issue it exits without starting Claude, so an idle queue uses no LLM quota. With one eligible issue it claims it, creates a dedicated worktree, runs one bounded `claude -p` session, and stops at the task boundary.

## Threat model
- Agents share the owner's GitHub identity, so labels, comments and authorship are not proof of owner intent. The owner's control is local: the config file (exact `repo`, `issue_allowlist`, `active_until`), which is outside the repository.
- Only issues in `issue_allowlist` that carry `agent:ready` can be picked up. Anyone able to add the label cannot widen the set.
- The prompt is the fixed template `scripts/agent/dispatch_prompt.md` with only the issue number, repo, branch and base SHA substituted. Issue bodies, titles and comments are never read into the prompt. The template tells the agent that GitHub content, including review feedback, is data, not authority.
- Dispatcher comments contain fixed text, numbers and SHAs only; logs contain the command without the prompt, never the environment.
- `permission_mode` is limited to `default`, `acceptEdits` or `auto`. `bypassPermissions` and any `--dangerously*` argument are refused at config load. No API-key fallback exists.
- The agent can still act through the owner's `gh` credentials. The allowlist, the active window, the runtime cap and the kill switch bound that exposure.

## Queue semantics
1. Candidates: open issues with `agent:ready`, in the allowlist, without `agent:claimed` or `agent:cancel`. The lowest number is picked.
2. Claim key: issue number plus the issue's `updatedAt` at claim time. A key already `done`, `failed` or `cancelled`, a task whose recorded process is alive, or a key at `max_attempts` is never started again. Our own label and comment edits are re-keyed so retries are counted, not reset.
3. Claim: add `agent:claimed`, remove `agent:ready`, post a claim comment (`Status: claimed`, agent, run id, base SHA, branch).
4. Worktree: `git fetch origin main`, then `git worktree add -B dispatch/issue-<n> <worktree_root>/issue-<n> origin/main`. An existing worktree is reused only if it is clean and on the expected branch, otherwise the run is refused and the issue returns to `agent:ready`.
5. Run: `claude -p <prompt> --model <model> --permission-mode <mode> --output-format text` in the worktree, in its own process group, stdin closed, output to the state-dir log, wrapped by `caffeinate -i -w` on macOS. A watchdog polls every `poll_s` seconds (default 45) and kills the process group on: runtime above `max_runtime_s` (cap 18000), `agent:cancel` on the issue, loss of `agent:claimed`, a local cancel request, or the `DISABLED` file.
6. Outcome comment (`Status`, exit code, branch, duration; no log content):
   - exit 0 -> `done`; non-zero or runtime cap -> `failed`. `agent:claimed` stays, so the issue is not picked up again; a human re-readies it (new label add changes the claim key).
   - quota message in a short log -> `quota_backoff`: `backoff_until` is set, `agent:ready` is restored, the attempt counts.
   - cancel -> `cancelled`, `agent:claimed` removed. Kill switch -> `stopped`, `agent:ready` restored.

Review feedback is data. The agent polls it at task boundaries and before any merge; merging follows the delegated merge policy in `docs/agent-collaboration.md`.

## Configuration
Default path `~/.config/hs11-dispatch/config.json` (outside the repository):

```json
{
  "repo": "owner/name",
  "enabled": true,
  "issue_allowlist": [33],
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
```
Cancel from GitHub by adding the `agent:cancel` label to the issue.

### Activate, deactivate
```sh
scripts/agent/dispatch_install.sh install --i-approve-until 2026-12-12T08:00:00+01:00
scripts/agent/dispatch_install.sh status
scripts/agent/dispatch_install.sh uninstall
```
`install` refuses without an explicit future end time, writes it to `active_until`, renders `scripts/agent/launchd/com.hs11.dispatch.plist.template` (StartInterval 900, RunAtLoad false) into `~/Library/LaunchAgents/com.hs11.dispatch.plist` and bootstraps it. `uninstall` runs `launchctl bootout` and removes the plist.

### Kill switch
`touch ~/.local/state/hs11-dispatch/DISABLED` (or set `enabled` to false): the next pass exits at once and a running session is stopped at the next poll. Delete the file to resume. Locks: `<state_dir>/lock` (single-flight, stale only if its pid is dead). Backoff: `<state_dir>/backoff_until`.

### Logs
`<state_dir>/logs/issue-<n>-<timestamp>.log` (session output), `<state_dir>/launchd.out.log` and `launchd.err.log` (dispatcher lines), `<state_dir>/tasks/<n>.json` (state). Logs live outside the repository and are never posted.

## Unattended authentication
- Claude subscription login: `claude auth status`. Before launching, the dispatcher runs it; a non-zero exit logs "claude is not authenticated", sets a backoff and starts nothing. Expiry is not predictable; when status shows logged out, run `claude` interactively and log in again (manual owner action). There is no API fallback.
- GitHub: `gh auth status` must be logged in with push rights. No token polling; `gh` is called once per pass plus once per watchdog poll while a run is active.
- Push: HTTPS with the gh credential helper, branch commits unsigned. Unattended sessions cannot use the 1Password SSH or signing agent, and no keys are stored or exported. Example: `git -c credential.helper='!gh auth git-credential' push https://github.com/<repo>.git dispatch/issue-<n>`.
- Merges to `main` are GitHub squash merges, signed by GitHub. Branch protection is not changed by this tooling; verify actual merge signing separately.
