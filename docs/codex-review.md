# Local Claude-Codex independent review

Purpose: after the lead's own review (protocol steps 5-6 in `docs/agent-collaboration.md`), a second model, OpenAI Codex, reviews the same diff independently and read-only. It reports findings; it never edits, commits or merges. LLM review is advisory evidence, not proof.

## Prerequisites

- Codex CLI installed (`codex --version`).
- Signed in with the ChatGPT account: `codex login`; verify with `codex login status`. No API keys, no billing changes.

## Model selection

Use the strongest listed model that responds. Default `gpt-6.2-sol` (verified 10 Dec 2026 with codex-cli 0.175.0); `gpt-6.2-astra` also responds. Default effort `high`; `low|medium|high|xhigh|max` are accepted. `ultra` is forbidden because it delegates to sub-agents (no recursion). The actual model, effort and CLI version are recorded in the `review.md` header and `review.json`.

## Invocation

Write a brief first: issue link, acceptance criteria, contracts to check, test evidence.

```sh
python3 scripts/agent/codex_review.py \
  --base origin/main --head HEAD \
  --brief /path/outside/repo/brief.md \
  --out /path/outside/repo/review-r1 \
  --round 1
```

Options: `--model`, `--effort`, `--timeout` (default 900, max 1800 s), `--max-diff-bytes` (default 300000), `--codex-bin` (or env `CODEX_BIN`), `--repo`, `--exclude-path GLOB` (repeatable). Exit codes: 0 ok, 2 refused, 3 timeout, 4 codex error or invalid output. Outputs: `review.json` (findings plus run metadata, truncated stderr tail under `diagnostics`) and `review.md` (sanitized, for the PR).

## Safety defaults

- Codex runs with `--sandbox read-only --ephemeral --ignore-user-config`, stdin closed, in its own process group (killed on timeout).
- It sees a detached `git worktree` of the head commit: tracked content only, no ignored private files. The worktree is always removed.
- The review packet (`.codex-review/brief.md`, `diff.patch`, `meta.json`) lives only in that temporary worktree.
- Gates: refuses diffs that touch `recordings/video/`, `recordings/work/`, `team-profile.local.md`, `.private/` or media under `recordings/`; refuses oversized or empty diffs; refuses `--out` inside the repository; head must descend from the merge-base (three-dot diff).
- Raw codex stderr and session logs never enter `review.md`.
- `--exclude-path` keeps a file's diff out of the packet while its head version stays readable. Use it when a deletion diff contains material that must not be sent to the reviewer (for example removed personal data), or to keep large generated HTML under the size gate. The reviewer is told not to read earlier versions of excluded paths; this is an instruction, not an enforced control.

## Bounded loop

Maximum two review rounds (`--round 1|2`). After round 2, unresolved high or medium findings, or disagreements between lead and reviewer, are escalated on the issue to the owner or analytical lead. There is no automatic re-invocation. The reviewer never edits, commits or merges; the lead decides what to fix.

## Posting to the PR

Read `review.md` for private content first, then:

```sh
gh pr comment N --body-file /path/outside/repo/review-r1/review.md
```

## Limitations

- ChatGPT subscription rate limits may cause errors or delays.
- The read-only sandbox may stop the reviewer running tests; it must say so under limitations.
- The reviewer sees only the diff and tracked files, and can miss or invent defects. Treat each finding as a claim to verify.
- **Reads are not sandboxed.** The read-only sandbox blocks writes, not reads: Codex could read files elsewhere on the machine by absolute path, including gitignored private material in the main checkout, and whatever it reads is sent to OpenAI. The detached worktree keeps private files out of the packet; it does not make them unreachable. The prompt confines it to the working directory. Do not run reviews on a machine where that residual risk is unacceptable without a stronger sandbox, such as a separate user account or container.
