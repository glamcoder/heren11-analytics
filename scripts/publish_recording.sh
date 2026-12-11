#!/usr/bin/env bash
# Publish a human-approved recording export together with its regenerated analytics and readiness
# as ONE commit, delegating push/conflict handling to scripts/publish_sync.sh (bounded
# recompute-on-conflict, never force). CI regeneration (.github/workflows/recordings.yml) stays the
# fallback for exports pushed without this tool.
#
# Usage: scripts/publish_recording.sh [--dry-run] <export-dir-or-file>...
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
# Only the selected export, data/analytics/video/** and data/readiness.json are ever staged.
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
out_re='^(data/analytics/video/.*|data/readiness\.json)$'

default_check="python3 $(printf %q "$here/analyze_recordings.py") --check \"\$1\" >/dev/null"
check_cmd="${PUBLISH_RECORDING_CHECK_CMD:-$default_check}"
default_regen="python3 $(printf %q "$here/analyze_recordings.py") && { python3 $(printf %q "$here/readiness.py") --carry-fetched-at || [ \$? -eq 10 ]; }"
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
  regenerate_and_verify "${dirs[@]}"
  exit 0
fi

dry_run=0
args=()
for a in "$@"; do
  case "$a" in
    --dry-run) dry_run=1 ;;
    -*) echo "PUBLISH_RECORDING unknown option $a" >&2; exit 2 ;;
    *) args+=("$a") ;;
  esac
done
if [ "${#args[@]}" -eq 0 ]; then
  echo "usage: publish_recording.sh [--dry-run] <recordings/matches/season/id[/file]>..." >&2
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
in_selection() {
  local d
  for d in "${dirs[@]}"; do case "$1" in "$d"/*) return 0 ;; esac; done
  return 1
}
while IFS= read -r p; do
  [ -z "$p" ] && continue
  in_selection "$p" || refuse "change outside the selected export(s): $p (commit, stash or discard it first)"
done < <({ git diff --name-only HEAD; git ls-files --others --exclude-standard -- recordings/matches data; })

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

# 3. Stage exactly the selection plus what regeneration wrote or removed, and nothing else.
add_paths="${dirs[*]} data/analytics/video data/readiness.json"
# shellcheck disable=SC2086
git add -A -- $add_paths
bad=0
while IFS= read -r p; do
  if in_selection "$p" && [[ "$p" =~ $allowed_re ]]; then continue; fi
  if [[ "$p" =~ $out_re ]]; then continue; fi
  echo "PUBLISH_RECORDING disallowed staged path: $p" >&2; bad=1
done < <(git diff --cached --name-only)
staged="$(git diff --cached --name-only)"
git reset -q
[ "$bad" -eq 0 ] || refuse "staged paths outside the selection and generated outputs; nothing committed"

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
