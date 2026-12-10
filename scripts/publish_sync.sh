#!/usr/bin/env bash
# Publish one atomic commit (inputs + generated outputs) with bounded, recompute-on-conflict retry.
#
# The caller has already produced the files in the working tree. This script commits them as ONE
# commit and pushes without force, but only when that commit sits directly on top of the freshly
# fetched remote tip (so commits from a dispatching branch can never be fast-forwarded into main).
# If the tip moved or the push is rejected:
#   1. the files fetched in THIS run (listed in PUBLISH_INPUT_MANIFEST) are kept aside,
#   2. the new branch tip is fetched and hard-reset onto (generated files are never rebased),
#   3. fetched files are restored, except where the new base changed a file that we also changed
#      relative to our checkout base (true three-way conflict: fail, publish nothing; the run
#      artifact keeps the evidence); a file changed only by the other writer is kept as theirs,
#   4. all outputs are RECOMPUTED from the merged inputs, recommitted, and retried.
# At most PUBLISH_MAX_ATTEMPTS pushes (1..10, default 3). Never --force.
#
# Environment:
#   PUBLISH_MESSAGE         commit message (required)
#   PUBLISH_ADD_PATHS       space-separated paths to stage (required)
#   PUBLISH_INPUT_MANIFEST  file with one fetched-input path per line (optional)
#   PUBLISH_RECOMPUTE_CMD   shell command that regenerates outputs in the current tree (required)
#   PUBLISH_MAX_ATTEMPTS    default 3
#   PUBLISH_REMOTE          default origin
#   PUBLISH_BRANCH          default main
set -euo pipefail

: "${PUBLISH_MESSAGE:?PUBLISH_MESSAGE is required}"
: "${PUBLISH_ADD_PATHS:?PUBLISH_ADD_PATHS is required}"
: "${PUBLISH_RECOMPUTE_CMD:?PUBLISH_RECOMPUTE_CMD is required}"
manifest="${PUBLISH_INPUT_MANIFEST:-}"
max_attempts="${PUBLISH_MAX_ATTEMPTS-3}"
remote="${PUBLISH_REMOTE:-origin}"
branch="${PUBLISH_BRANCH:-main}"

if ! [[ "$max_attempts" =~ ^[1-9][0-9]?$ ]] || [ "$max_attempts" -gt 10 ]; then
  echo "PUBLISH invalid PUBLISH_MAX_ATTEMPTS='$max_attempts' (need integer 1..10)" >&2
  exit 2
fi

aside="$(mktemp -d)"
trap 'rm -rf "$aside"' EXIT
base="$(git rev-parse HEAD)"

paths=()
if [ -n "$manifest" ] && [ -f "$manifest" ]; then
  while IFS= read -r p; do
    if [ -n "$p" ]; then paths+=("$p"); fi
  done < "$manifest"
fi
for p in "${paths[@]+"${paths[@]}"}"; do
  if [ -f "$p" ]; then
    mkdir -p "$aside/ours/$(dirname "$p")"
    cp "$p" "$aside/ours/$p"
  fi
done

# Restore this run's fetched files onto the new base. Existence is part of a file's version:
# a file deleted on the new base counts as changed there. Fail on a true three-way conflict.
restore_inputs() {
  local p ours="$aside/ours" tmp="$aside/blob"
  for p in "${paths[@]+"${paths[@]}"}"; do
    [ -f "$ours/$p" ] || continue
    if [ -f "$p" ] && cmp -s "$p" "$ours/$p"; then continue; fi        # new base already has our bytes
    if git cat-file -e "$base:$p" 2>/dev/null; then
      git show "$base:$p" > "$tmp"
      if cmp -s "$tmp" "$ours/$p"; then continue; fi                    # we did not change it: keep theirs (even a deletion)
      if [ -f "$p" ] && cmp -s "$tmp" "$p"; then                        # they did not change it: ours wins
        cp "$ours/$p" "$p"; continue
      fi
    elif [ ! -f "$p" ]; then                                            # added by us only
      mkdir -p "$(dirname "$p")"; cp "$ours/$p" "$p"; continue
    fi
    echo "PUBLISH conflict: $p changed both by this run and on $remote/$branch; nothing published" >&2
    return 1
  done
}

attempt=1
while true; do
  # shellcheck disable=SC2086  # intentional word splitting of the path list
  git add -A -- $PUBLISH_ADD_PATHS
  if git diff --cached --quiet; then
    echo "PUBLISH nothing to commit"
    exit 0
  fi
  git commit -q -m "$PUBLISH_MESSAGE"
  git fetch -q "$remote" "$branch"
  tip="$(git rev-parse FETCH_HEAD)"
  if [ "$(git rev-parse HEAD^)" = "$tip" ] && git push "$remote" "HEAD:refs/heads/$branch"; then
    echo "PUBLISH pushed on attempt $attempt"
    exit 0
  fi
  if [ "$attempt" -ge "$max_attempts" ]; then
    echo "PUBLISH failed: not published after $attempt attempts; nothing published" >&2
    exit 1
  fi
  echo "PUBLISH tip moved or push rejected (attempt $attempt); recomputing on new $remote/$branch" >&2
  git reset -q --hard "$tip"
  restore_inputs
  bash -c "$PUBLISH_RECOMPUTE_CMD"
  attempt=$((attempt + 1))
done
