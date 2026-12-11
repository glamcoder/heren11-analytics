#!/usr/bin/env bash
# Publish a human-approved recording export together with its regenerated analytics and readiness
# as ONE commit, delegating push/conflict handling to scripts/publish_sync.sh (bounded
# recompute-on-conflict, never force). CI regeneration (.github/workflows/recordings.yml) stays the
# fallback for exports pushed without this tool.
#
# Usage: scripts/publish_recording.sh [--dry-run] <export-dir-or-file>...
#   Each argument is recordings/matches/<season>/<id>/ or one of its allowlisted files
#   (manifest.json, rallies.csv, observations.json, report.md). Only those files are published.
#
# Steps: refuse unsafe state -> validate each export (analyze_recordings.py --check) -> regenerate
# analytics + readiness exactly as the workflow does -> commit export + outputs once and push.
# Any failure before the push publishes nothing. --dry-run stops after regeneration, prints the
# would-be commit file list and runs a strict reconciliation check, and commits nothing (regenerated
# files stay in the working tree, unstaged; `git checkout -- data` + `git clean` to discard).
#
# Environment (all optional; the first two exist for tests):
#   PUBLISH_RECORDING_CHECK_CMD  validation command, receives the export dir as $1
#   PUBLISH_RECORDING_REGEN_CMD  regeneration command (default: as recordings.yml)
#   PUBLISH_MAX_ATTEMPTS, PUBLISH_REMOTE, PUBLISH_BRANCH  as for publish_sync.sh
set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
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
refuse() { echo "PUBLISH_RECORDING refused: $*" >&2; exit 1; }

cd "$(git rev-parse --show-toplevel)"
remote="${PUBLISH_REMOTE:-origin}"
branch="${PUBLISH_BRANCH:-main}"
allowed_re='^recordings/matches/[^/]+/[^/]+/(manifest\.json|rallies\.csv|observations\.json|report\.md)$'
dir_re='^recordings/matches/[^/]+/[^/]+$'
out_re='^(data/analytics/video/.*|data/readiness\.json)$'

# Normalize arguments to export directories and collect the allowlisted files that exist.
dirs=()
files=()
for a in "${args[@]}"; do
  rel="${a#./}"; rel="${rel%/}"
  case "$rel" in /*|*..*) refuse "path must be repo-relative without '..': $a" ;; esac
  if [[ "$rel" =~ $dir_re ]]; then d="$rel"
  elif [[ "$rel" =~ $allowed_re ]]; then d="$(dirname "$rel")"
  else refuse "$a is not an allowlisted export path (recordings/matches/<season>/<id>/{manifest.json,rallies.csv,observations.json,report.md})"
  fi
  [ -d "$d" ] && [ ! -L "$d" ] || refuse "$d is not a directory"
  [ -f "$d/manifest.json" ] || refuse "$d has no manifest.json"
  dirs+=("$d")
  for f in manifest.json rallies.csv observations.json report.md; do
    if [ -e "$d/$f" ] && [ -L "$d/$f" ]; then refuse "$d/$f is a symlink"; fi
    if [ -f "$d/$f" ]; then files+=("$d/$f"); fi
  done
done
# De-duplicate (portable: no mapfile on macOS bash 3.2).
uniq_lines() { printf '%s\n' "$@" | sort -u; }
sorted="$(uniq_lines "${dirs[@]}")"; dirs=(); while IFS= read -r l; do dirs+=("$l"); done <<< "$sorted"
sorted="$(uniq_lines "${files[@]}")"; files=(); while IFS= read -r l; do files+=("$l"); done <<< "$sorted"

# Safe starting state: nothing staged, on the publish branch, tip current, no unrelated tracked edits
# (publish_sync.sh may hard-reset to the new tip on conflict).
[ -z "$(git diff --cached --name-only)" ] || refuse "index is not empty; unstage or commit first"
[ "$(git symbolic-ref --short -q HEAD || true)" = "$branch" ] || refuse "must be on branch $branch"
git fetch -q "$remote" "$branch"
[ "$(git rev-parse HEAD)" = "$(git rev-parse FETCH_HEAD)" ] || refuse "HEAD is not at $remote/$branch; pull first"
while IFS= read -r p; do
  [ -z "$p" ] && continue
  if [[ "$p" =~ $allowed_re || "$p" =~ $out_re ]]; then continue; fi
  refuse "tracked change outside the allowlist: $p"
done < <(git diff --name-only HEAD)

# 1. Validate every export; nothing has been written or committed yet.
default_check="python3 $(printf %q "$here/analyze_recordings.py") --check \"\$1\" >/dev/null"
check_cmd="${PUBLISH_RECORDING_CHECK_CMD:-$default_check}"
for d in "${dirs[@]}"; do
  bash -c "$check_cmd" _ "$d" || refuse "validation failed for $d; nothing committed"
done

# 2. Regenerate exactly as the recordings workflow does.
default_regen="python3 $(printf %q "$here/analyze_recordings.py") && { python3 $(printf %q "$here/readiness.py") --carry-fetched-at || [ \$? -eq 10 ]; }"
regen_cmd="${PUBLISH_RECORDING_REGEN_CMD:-$default_regen}"
bash -c "$regen_cmd" || refuse "regeneration failed; nothing committed"

# 3. Everything that would be committed must be allowlisted.
add_paths="${files[*]} data/analytics/video data/readiness.json"
# shellcheck disable=SC2086
git add -A -- $add_paths
bad=0
while IFS= read -r p; do
  if [[ "$p" =~ $allowed_re || "$p" =~ $out_re ]]; then continue; fi
  echo "PUBLISH_RECORDING disallowed staged path: $p" >&2; bad=1
done < <(git diff --cached --name-only)
staged="$(git diff --cached --name-only)"
git reset -q
[ "$bad" -eq 0 ] || refuse "staged paths outside the allowlist; nothing committed"
case "$staged" in *recordings/video/*|*recordings/work/*|*.private/*) refuse "private path staged" ;; esac

if [ "$dry_run" -eq 1 ]; then
  echo "PUBLISH_RECORDING dry run; would commit ${staged:+$(echo "$staged" | wc -l | tr -d ' ')} file(s):"
  echo "$staged" | sed 's/^/  /'
  if [ -z "${PUBLISH_RECORDING_REGEN_CMD:-}" ]; then
    rc=0
    python3 "$here/analyze_recordings.py" --strict >/dev/null || rc=$?
    [ "$rc" -eq 0 ] || { echo "PUBLISH_RECORDING strict reconciliation check did not pass (exit $rc)" >&2; exit 3; }
    echo "PUBLISH_RECORDING strict reconciliation check passed"
  fi
  exit 0
fi

manifest="$(mktemp)"
printf '%s\n' "${files[@]}" > "$manifest"
export PUBLISH_MESSAGE="Publish recording export and regenerated analytics (${dirs[*]##*/})"
export PUBLISH_ADD_PATHS="$add_paths"
export PUBLISH_INPUT_MANIFEST="$manifest"
export PUBLISH_RECOMPUTE_CMD="$regen_cmd"
rc=0
bash "$here/publish_sync.sh" || rc=$?
rm -f "$manifest"
exit "$rc"
