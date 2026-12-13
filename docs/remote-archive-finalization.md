# Remote archive finalization

How an author that has only repository connector operations (ChatGPT) gets a weekly report or match review finalized and published without running any local tool. Implements issue #32 on top of `scripts/finalize_archive.py`.

The author commits the three source files and a request file to an `archive/...` branch and opens a pull request. Trusted code on `main` validates the candidate, computes `metadata.json`, and either returns it on the branch (dry run) or publishes one commit to `main`. The author never writes `metadata.json`, hashes or any computed field.

## Threat model

| Actor or event | Assumption | Control |
|---|---|---|
| ChatGPT connector holding an owner token | Can create refs, blobs, trees, commits and PRs, and update refs. Treated as a prompt-injectable author, not as trusted code. | Candidate content is data. Only the fixed file set below is accepted, and only trusted code on `main` computes anything. |
| Shared identity | The connector, the owner and the bot may be the same GitHub login, so "who opened it" proves little. | The authorization is content-based (allow-listed paths, ancestry, evidence checks), not identity-based. The PR author must still equal the repository owner and the head must be in this repository. |
| Prompt-injected author | Instructions in match data, issue text or a web page make the author add files or fields. | Any path outside the archive folder plus `archive-request.json` is rejected, request fields are allow-listed, and computed fields are refused. No workflow, script, skill or data file can be changed this way. |
| Arbitrary PR content | A PR may contain HTML with scripts, symlinks, huge or non-UTF-8 files, odd paths, or code at `scripts/`. | Files are read with `git cat-file` as bytes. Nothing from the candidate is executed or imported, and no workflow checks it out. Symlinks, executables, submodules, files over 3 MB, invalid UTF-8 and NUL bytes are rejected. Error messages are fixed strings plus a sanitized repo-relative path, never file content. HTML is data that is published as-is, see Limits. |
| Bot recursion | The bot pushes to `main` and to the candidate branch. | Pushes with `GITHUB_TOKEN` do not trigger workflows. Stage 1 runs only on `pull_request`, and Pages is dispatched explicitly. The bot never opens PRs. |
| Races | Main moves, the author pushes again, two candidates run together. | There is deliberately no concurrency group (a group keeps one pending run and could drop a valid candidate). Correctness comes from the stale-head checks, the no-force retry and idempotent publication. Publication re-fetches the tip, re-validates and re-finalizes against it, checks that the commit parent equals that tip, and pushes without force, retrying a bounded number of times. Immediately before each push, `publish` checks via `git ls-remote` that the candidate branch still points at the validated SHA (`--candidate-branch`) and, through `gh api` (`--pr N --github-repo owner/name`, injectable in tests), that the PR is open, targets `main` and has that head sha and ref. A sub-second window remains between that check and the push; the push is of a commit that was fully validated against exactly that candidate, so the residual risk is publishing a candidate that was withdrawn within that window. Closing the PR is conditional on the same head, and the branch is deleted with `--force-with-lease=<branch>:<sha>`. A dry-run push uses a lease on the validated SHA. |
| Recovery after a partial publication | The archive reached `main` but the Pages dispatch or the PR hand-off failed. | `publish` is idempotent: if the folder already exists on `main` with the candidate's three files byte-identical and metadata matching the request, it reports the existing commit and succeeds, so a rerun dispatches Pages, comments and closes. Any other existing folder is rejected. Validation itself reports such a candidate as `ok` with `already_published: true` and the existing commit, so the workflow's validate step does not block the rerun; a dry run never writes to an already published candidate. |
| Historical mutation | An author tries to change a published archive. | The archive folder must not exist on `main` or at `base_revision`, and the diff may only add the three files. Revised editions are refused remotely. |

Trust boundary: stage 1 (`archive-validate.yml`) is **not** a security boundary. GitHub runs a `pull_request` workflow from the PR's merge ref, so a same-repository author can edit its YAML, including its token permissions. That credential can already push to `main`, so this grants nothing new. Stage 1 exists to give the author early feedback, and its result is never trusted. The boundary is stage 2, the default-branch `workflow_run` publisher: it requires `workflow_run.path` to be `.github/workflows/archive-validate.yml`, trusts nothing from stage 1, re-validates from scratch, and rejects any candidate that touches a path outside the archive folder (including workflow files). Stage 1 as written has `contents: read` and no secrets. Stage 2 (`archive-publish.yml`) runs from the default branch via `workflow_run`, so its definition cannot be changed by a PR. It never uses `pull_request_target`, never checks out a candidate and passes PR-derived values only through environment variables after a strict regex check.

Accepted residual risk (stage 1): any credential that can push workflow files can already run arbitrary workflows with write access, so the editable stage-1 workflow adds no exposure; its result is feedback only. **Owner verification item:** confirm that the ChatGPT GitHub connector/app does not hold the Workflows write permission. Without it GitHub rejects a pushed change to `.github/workflows`.

Privacy denylist: the private denylist exists only outside the repository. The publisher reads it from the Actions secret `PRIVACY_DENYLIST` (newline-separated terms, same format as `.private/denylist.txt`), writes it to a file under `RUNNER_TEMP` and passes only the file path through the environment (`ARCHIVE_PRIVACY_DENYLIST_FILE`); it never appears on a command line or in logs. Stage 1 never receives the secret as designed, but because a same-repository PR can tamper with the stage-1 workflow definition, such a PR could read repository secrets; this is covered by the accepted residual risk above (any credential that can push workflow files already has that power). In a dry run a missing denylist is a warning. `publish` refuses with `privacy denylist unavailable; publication refused`, so **the owner must set the `PRIVACY_DENYLIST` secret before enabling `ARCHIVE_PUBLISH`**. Rejected results (artifact and comments) never contain metadata or content-derived text.

## Candidate layout

One commit (or several; only the final tree matters) on a branch `archive/<season>/<YYYY-Www | match id>`, cut from the current `main` tip, containing exactly:

- `reports/<YYYY-YY>/<YYYY-Www>/{report.html,report.md,metrics.json}` or `match-reviews/<YYYY-YY>/<match id>/{report.html,report.md,metrics.json}`. No `metadata.json`.
- `archive-request.json` at the repository root. It is never copied to `main`.

```json
{
  "schema_version": "1.0",
  "archive": "reports/2026-27/2026-W51",
  "base_revision": "<40-hex main commit the branch started from>",
  "mode": "validate",
  "fields": {
    "knowledge_cutoff": "2026-12-14T00:00:00+01:00",
    "checked_at": "2026-12-14T06:05:00Z",
    "generated_at": "2026-12-14T07:30:00Z",
    "authoring_skill_revision": "<40-hex commit of the skill file on main>",
    "qa": {"note": "free-form object, at most 8 KB"}
  }
}
```

Rules:

- Unknown top-level keys are rejected. `fields` allows only `knowledge_cutoff` (weekly) or `evidence_cutoff` (match), `checked_at`, `generated_at`, `authoring_skill`, `authoring_skill_revision` and `qa`. `edition` may only be `"original"`. Everything the finalizer computes (`sha256`, `source_revision`, `week`, `match_id`, `recording_sha256`, `publication_scope`, revision-chain fields) is refused. `knowledge_cutoff` (weekly) or `evidence_cutoff` (match), `generated_at` and `authoring_skill_revision` are required so that the result is reproducible.
- Timestamps must be offset-aware ISO 8601. `authoring_skill_revision` and `base_revision` must be full commit hashes on `main` and `base_revision` also an ancestor of the candidate.
- The diff from `base_revision` to the candidate contains only additions of the three files and an added or modified `archive-request.json`. All files are regular (mode 100644), at most 3 MB, UTF-8.
- `source_revision`, `authoring_skill_revision` and `base_revision` must be on the first-parent history of `main`, so a commit that only lives on a merged side branch is not accepted as evidence.
- Cutoffs must not be in the future (relative to the validator's clock, with five minutes of skew).
- Weekly: an embedded `knowledge_cutoff` equals the request's. Every value `build_site.py` renders on the homepage (`reconstructed_position`, `season.points`, `season.points_per_match`) and `cutoff_exclusive` must equal `data/analytics/history/<season>/<week>.json` at `source_revision` exactly (type and value). In addition every top-level key present in both `metrics.json` and that snapshot must deep-equal it with identical JSON types, with one exception: numbers compare by exact decimal value (JSON is parsed without float rounding), so an authored `4` equals a snapshot `4.0`, while `4.1`, `"4"`, `true` or `null` never do; mismatching key names (taken from the trusted snapshot) are reported. `build_site.py` additionally HTML-escapes all metrics-derived values.
- Non-finite numbers (`NaN`, `Infinity`, overflowing exponents such as `1e400`) are rejected in the request and in `metrics.json`.
- Match: `metrics.json` without `source_revision` and `recording_sha256` equals `data/analytics/video/matches/<id>.json` at `source_revision`, `recording_sha256` equals its `source_sha256`, for an individual edition, `player_analysis` must exactly equal the standalone data product at source_revision when evidence_revision is null (legacy commit-pinned products remain supported), and the product's last-change commit must be no later than evidence_cutoff. The match is `verified` in `reconciliation.json` at that revision, and it is not in `quarantined_match_ids` there or on `main`. The pinned match's `available_at` must be at or before the request's `evidence_cutoff`.
- Then, on a throwaway checkout of `main`: `finalize_archive.py`, `finalize_archive.py --check`, `build_site.py` (the archive must be built and listed) and the privacy tripwire over the three files and the computed metadata. A denylist hit blocks. Health keywords only warn. The denylist is private. The publisher supplies it from the `PRIVACY_DENYLIST` secret; in stage 1 and in any run without the secret the denylist part is skipped with a warning, and `publish` refuses without it.

## Modes and the author's steps

Rejection messages never repeat request keys or values; unknown keys are reported only as a count.

The dry-run metadata commit is built with git plumbing only (a temporary index, `read-tree`, `update-index --cacheinfo`, `commit-tree`); the candidate tree is never checked out in the privileged job.

Using only connector operations:

1. Read `main`'s tip SHA. Create the ref `refs/heads/archive/<season>/<id>` from it.
2. Create blobs for the three files and `archive-request.json`, a tree on top of the main tree, and a commit whose parent is the main tip. Update the branch ref to that commit. (Or the connector's equivalent single-commit file write.)
3. Open a PR from the branch to `main`.
4. For ordinary new reports choose publish mode from the start; read the actual check results and PR comments (the bot posts the outcome) and the PR files.
5. Dry run (`"mode": "validate"`, also the behaviour whenever `ARCHIVE_PUBLISH` is not `true`): the bot adds one commit with only `<archive>/metadata.json` to the branch. Read that file from the branch to see the finalized output and hashes. Nothing touches `main`.
6. To publish, set `"mode": "publish"`. The branch now holds the bot's `metadata.json`, which is not allowed in a candidate, so create a new commit whose tree deletes that file and changes the request, update the branch to it (fast-forward), and wait for the next run. (Alternatively close the PR, recreate the branch from the main tip and reopen.)
7. On success the bot comments the `main` commit, the hashes and the page URL, then closes the PR and deletes the branch. Read `<archive>/metadata.json` from `main` to confirm. The page URL is `https://h11.glamcoder.org/reports/<season>/<week>/report.html` or `https://h11.glamcoder.org/matches/<season>/<id>/report.html`, live after the Pages build.

Enabling publication: the owner sets the repository Actions variable `ARCHIVE_PUBLISH=true`. Without it every candidate is a dry run, even with `"mode": "publish"`. Set the `PRIVACY_DENYLIST` secret first (publication refuses without it). Publication also needs the existing `PUBLISH_REPORTS=true` for the Pages deploy.

## Failure and retry

- A rejected candidate gets a PR comment listing fixed-string errors with repo-relative paths. Fix the content and push a new commit to the same branch: the PR is re-validated. Closing and reopening also re-validates.
- A comment saying "Stale candidate" means the branch moved after the run; the newer run handles the current head.
- If `main` moves, publication retries up to three times against the new tip. If an archive for the same folder appeared meanwhile, it is rejected and nothing is overwritten.
- A failed publication leaves `main` untouched, because a push is the last step. A rerun of the failed job is safe.

## Provenance

The `main` commit message carries `Archive-Candidate: <candidate sha>` and `Archive-Base: <base_revision>`. `metadata.json` records what `finalize_archive.py` always records: week or match id, source revision, cutoffs, `checked_at`, `generated_at`, authoring skill and revision, `qa`, and SHA-256 of the exact bytes of the three files. The bot's PR comment repeats the hashes. The commit author is `github-actions[bot]`.

## Limits

- Original editions only. A revised or corrected edition stays a local, explicitly requested path (`finalize_archive.py --edition revised`).
- HTML and Markdown are data. They are checked for size, encoding and the privacy tripwire, but not sanitized or rendered, and the stage-1 and stage-2 checks cannot prove the HTML is safe or good. Authors follow `docs/report-style-guide.md`.
- Browser QA recorded in `qa` is the author's statement. It is not equivalent to a check the pipeline performed.
- The tripwire is a tripwire, not a privacy guarantee; see `docs/public-data-policy.md`.
- The PR author must equal the repository owner's login, so the setup assumes a user-owned repository.

## Proposed snippet for the authoring skills (owned by the analytical lead)

Replace the direct-commit part of the ARCHIVE paragraphs with:

> ARCHIVE (remote finalization): do not write `metadata.json`. Commit exactly `report.html`, `report.md` and `metrics.json` in the new archive folder plus `archive-request.json` (see `docs/remote-archive-finalization.md`) to a branch `archive/<season>/<id>` cut from the pinned `main` tip, open a PR to `main`, and read the bot's comment. Use `"mode": "publish"` directly for ordinary complete new reports; optional validate mode is for troubleshooting, not a prerequisite. Report the resulting `main` commit and hashes. Never change files outside the archive folder, never edit an existing archive, and fall back to the local finalizer only for revised editions.
