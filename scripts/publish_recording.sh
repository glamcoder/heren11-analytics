#!/usr/bin/env bash
# Publish a human-approved recording export together with its regenerated analytics and readiness
# as ONE commit, delegating push/conflict handling to scripts/publish_sync.sh (bounded
# recompute-on-conflict, never force). CI regeneration (.github/workflows/recordings.yml) stays the
# fallback for exports pushed without this tool.
#
# Usage: scripts/publish_recording.sh [--dry-run] [--no-denylist-ok] <export-dir-or-file>...
#   Each argument is recordings/matches/<season>/<id>/ or one of its allowlisted files; the whole
#   selected export directory is published and the published directory equals it exactly
#   (a removed report.md is removed from the repo too).
#
# Refuses (nothing committed) unless: the tree is clean apart from the selected export directories
# (no other path under recordings/matches/ or data/ differs from HEAD, staged, unstaged or
# untracked); each export has exactly manifest.json, rallies.csv, observations.json and optional
# report.md; manifest status is "finalized", approved_for_publication is true and sha256 matches;
# analyze_recordings.py --check exits 0; and, after regeneration, the match is "verified" in
# reconciliation.json. The same validation re-runs on every conflict retry, on the new remote tip.
# Only the selected export, data/analytics/video/**, data/readiness.json and data/authoring/** (the authoring bundle regenerated with them) are ever staged.
# Ignored files under recordings/matches or data outside the selection are refused (regeneration
# globs the working tree, so they would leak into published analytics). After staging, the STAGED
# blobs (not the working tree) are re-validated against the manifest hashes, the staged export file
# set must equal the directory, and scripts/check_public_privacy.py (index mode) must pass. When the
# private denylist .private/denylist.txt is absent the scan only reports a notice: that refuses the
# publication unless --no-denylist-ok is given.
# --dry-run stops after regeneration, prints the would-be commit file list and commits nothing
# (regenerated files stay in the working tree, unstaged; `git checkout -- data` + `git clean` to discard).
#
# Environment (all optional; the first two exist for tests):
#   PUBLISH_RECORDING_CHECK_CMD  validation command, receives the export dir as $1
#   PUBLISH_RECORDING_REGEN_CMD  regeneration command (default: as recordings.yml)
#   PUBLISH_MAX_ATTEMPTS, PUBLISH_REMOTE, PUBLISH_BRANCH  as for publish_sync.sh
set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
self="$here/publish_recording.sh"
refuse() { echo "PUBLISH_RECORDING refused: $*" >&2; exit 1; }

cd "$(git rev-parse --show-toplevel)"
remote="${PUBLISH_REMOTE:-origin}"
branch="${PUBLISH_BRANCH:-main}"
allowed_re='^recordings/matches/[^/]+/[^/]+/(manifest\.json|rallies\.csv|observations\.json|report\.md)$'
dir_re='^recordings/matches/[^/]+/[^/]+$'
out_re='^(data/analytics/video/.*|data/readiness\.json|data/authoring/.*)$'

default_check="python3 $(printf %q "$here/analyze_recordings.py") --check \"\$1\" >/dev/null"
check_cmd="${PUBLISH_RECORDING_CHECK_CMD:-$default_check}"
default_regen="python3 $(printf %q "$here/analyze_recordings.py") && { python3 $(printf %q "$here/readiness.py") --carry-fetched-at || [ \$? -eq 10 ]; } && python3 $(printf %q "$here/authoring_bundle.py") --from-readiness && python3 $(printf %q "$here/authoring_bundle.py") --check-latest"
regen_cmd="${PUBLISH_RECORDING_REGEN_CMD:-$default_regen}"

# Approval, exact file set, hashes, then the analyzer's own --check (exit 0 required).
validate_export() {
  python3 "$here/publish_recording_validate.py" export "$1" || exit 1
  bash -c "$check_cmd" _ "$1" || refuse "validation failed for $1; nothing committed"
}
# Regenerate exactly as the recordings workflow does, then require each match to be verified.
regenerate_and_verify() {
  bash -c "$regen_cmd" || refuse "regeneration failed; nothing committed"
  local d
  for d in "$@"; do python3 "$here/publish_recording_validate.py" reconciled "$d" || exit 1; done
}

in_selection() {
  local d
  for d in "${dirs[@]}"; do case "$1" in "$d"/*) return 0 ;; esac; done
  return 1
}
# Ignored files outside the selection are invisible to git but visible to regeneration.
refuse_ignored_outside_selection() {
  local p
  while IFS= read -r p; do
    [ -z "$p" ] && continue
    in_selection "$p" || refuse "ignored file outside the selected export(s): $p (remove it first; it would leak into analytics)"
  done < <(git ls-files --others --ignored --exclude-standard -- recordings/matches data)
}
# Stage selection + outputs, validate the STAGED bytes and file set and run the privacy scan on the
# index, then unstage. Sets $staged to the staged path list.
stage_and_check() {
  local p bad=0 d out
  git add -A -- "${dirs[@]}" data/analytics/video data/readiness.json
  if [ -e data/authoring ] || git ls-files --error-unmatch data/authoring >/dev/null 2>&1; then git add -A -- data/authoring; fi
  while IFS= read -r p; do
    if in_selection "$p" && [[ "$p" =~ $allowed_re ]]; then continue; fi
    if [[ "$p" =~ $out_re ]]; then continue; fi
    echo "PUBLISH_RECORDING disallowed staged path: $p" >&2; bad=1
  done < <(git diff --cached --name-only)
  staged="$(git diff --cached --name-only)"
  if [ "$bad" -ne 0 ]; then git reset -q; refuse "staged paths outside the selection and generated outputs; nothing committed"; fi
  for d in "${dirs[@]}"; do
    python3 "$here/publish_recording_validate.py" staged "$d" || { git reset -q; exit 1; }
  done
  if ! out="$(python3 "$here/check_public_privacy.py" --root .)"; then
    git reset -q; echo "$out" >&2; refuse "privacy scan failed; nothing committed"
  fi
  if [ "${PUBLISH_RECORDING_NO_DENYLIST_OK:-0}" != 1 ] && grep -q '^NOTICE: denylist not found' <<< "$out"; then
    git reset -q; refuse "private denylist not found, so the privacy scan is incomplete (use --no-denylist-ok to accept)"
  fi
  git reset -q
}

# Hidden mode used by publish_sync.sh on a conflict retry: the tree is already reset onto the new
# remote tip with the selected files restored. Make the export directories equal the selection
# (deletions), then run ALL validation again before regenerating.
if [ "${1:-}" = "--recompute" ]; then
  dirs=()
  while IFS= read -r l; do [ -n "$l" ] && dirs+=("$l"); done <<< "$PUBLISH_RECORDING_DIRS"
  for d in "${dirs[@]}"; do
    while IFS= read -r f; do
      [ -n "$f" ] || continue
      [ -e "$PUBLISH_RECORDING_SNAPSHOT/$f" ] && continue
      # Present now but not selected: only drop it if the remote did not change it since our base.
      if git cat-file -e "$PUBLISH_RECORDING_BASE:$f" 2>/dev/null &&
         [ "$(git rev-parse "HEAD:$f")" = "$(git rev-parse "$PUBLISH_RECORDING_BASE:$f")" ]; then
        git rm -q -f -- "$f"
        git reset -q
      else
        refuse "$f changed on $remote/$branch but is not part of the selected export; nothing published"
      fi
    done < <(git ls-files -- "$d")
    validate_export "$d"
  done
  refuse_ignored_outside_selection
  regenerate_and_verify "${dirs[@]}"
  stage_and_check
  exit 0
fi

dry_run=0
args=()
PUBLISH_RECORDING_NO_DENYLIST_OK=0
export PUBLISH_RECORDING_NO_DENYLIST_OK
for a in "$@"; do
  case "$a" in
    --dry-run) dry_run=1 ;;
    --no-denylist-ok) PUBLISH_RECORDING_NO_DENYLIST_OK=1 ;;
    -*) echo "PUBLISH_RECORDING unknown option $a" >&2; exit 2 ;;
    *) args+=("$a") ;;
  esac
done
if [ "${#args[@]}" -eq 0 ]; then
  echo "usage: publish_recording.sh [--dry-run] [--no-denylist-ok] <recordings/matches/season/id[/file]>..." >&2
  exit 2
fi

# Normalize arguments to export directories (the whole directory is the selection).
dirs=()
for a in "${args[@]}"; do
  rel="${a#./}"; rel="${rel%/}"
  case "$rel" in /*|*..*) refuse "path must be repo-relative without '..': $a" ;; esac
  if [[ "$rel" =~ $dir_re ]]; then d="$rel"
  elif [[ "$rel" =~ $allowed_re ]]; then d="$(dirname "$rel")"
  else refuse "$a is not an allowlisted export path (recordings/matches/<season>/<id>/{manifest.json,rallies.csv,observations.json,report.md})"
  fi
  [ -d "$d" ] && [ ! -L "$d" ] || refuse "$d is not a directory"
  dirs+=("$d")
done
# De-duplicate (portable: no mapfile on macOS bash 3.2).
sorted="$(printf '%s\n' "${dirs[@]}" | sort -u)"; dirs=(); while IFS= read -r l; do dirs+=("$l"); done <<< "$sorted"

# Safe starting state: nothing staged, on the publish branch, tip current, and no path other than
# the selected export directories differs from HEAD (tracked or untracked under recordings/matches
# or data), so the regenerated analytics reflect exactly the selected change.
[ -z "$(git diff --cached --name-only)" ] || refuse "index is not empty; unstage or commit first"
[ "$(git symbolic-ref --short -q HEAD || true)" = "$branch" ] || refuse "must be on branch $branch"
git fetch -q "$remote" "$branch"
[ "$(git rev-parse HEAD)" = "$(git rev-parse FETCH_HEAD)" ] || refuse "HEAD is not at $remote/$branch; pull first"
while IFS= read -r p; do
  [ -z "$p" ] && continue
  in_selection "$p" || refuse "change outside the selected export(s): $p (commit, stash or discard it first)"
done < <({ git diff --name-only HEAD; git ls-files --others --exclude-standard -- recordings/matches data; })

refuse_ignored_outside_selection

# 1. Validate every export; nothing has been written or committed yet.
for d in "${dirs[@]}"; do validate_export "$d"; done

# Snapshot the selection so conflict retries can restore it and detect deletions.
snapshot="$(mktemp -d)"
manifest="$(mktemp)"
trap 'rm -rf "$snapshot" "$manifest"' EXIT
files=()
for d in "${dirs[@]}"; do
  mkdir -p "$snapshot/$d"
  for f in "$d"/*; do
    [ -f "$f" ] || continue
    cp "$f" "$snapshot/$f"
    files+=("$f")
  done
done

# 2. Regenerate and require the matches to reconcile as verified.
regenerate_and_verify "${dirs[@]}"

# 3. Stage exactly the selection plus what regeneration wrote or removed (and nothing else), then
#    validate the staged blobs and run the privacy scan against the index.
add_paths="${dirs[*]} data/analytics/video data/readiness.json"
if [ -e data/authoring ] || git ls-files --error-unmatch data/authoring >/dev/null 2>&1; then add_paths="$add_paths data/authoring"; fi
stage_and_check

if [ "$dry_run" -eq 1 ]; then
  echo "PUBLISH_RECORDING dry run; would commit ${staged:+$(echo "$staged" | wc -l | tr -d ' ')} file(s):"
  # shellcheck disable=SC2001
  echo "$staged" | sed 's/^/  /'
  exit 0
fi

printf '%s\n' "${files[@]}" > "$manifest"
export PUBLISH_MESSAGE="Publish recording export and regenerated analytics (${dirs[*]##*/})"
export PUBLISH_ADD_PATHS="$add_paths"
export PUBLISH_INPUT_MANIFEST="$manifest"
PUBLISH_RECORDING_DIRS="$(printf '%s\n' "${dirs[@]}")"
export PUBLISH_RECORDING_DIRS
export PUBLISH_RECORDING_SNAPSHOT="$snapshot"
PUBLISH_RECORDING_BASE="$(git rev-parse HEAD)"
export PUBLISH_RECORDING_BASE
PUBLISH_RECOMPUTE_CMD="bash $(printf %q "$self") --recompute"
export PUBLISH_RECOMPUTE_CMD
rc=0
bash "$here/publish_sync.sh" || rc=$?
exit "$rc"
