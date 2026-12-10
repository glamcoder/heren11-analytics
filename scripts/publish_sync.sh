#!/usr/bin/env bash
# Publish one atomic commit (inputs + generated outputs) with bounded, recompute-on-conflict retry.
#
# The caller has already produced the files in the working tree. This script commits them as ONE
# commit and pushes without force. If the push is rejected (another writer advanced the branch):
#   1. keep the freshly fetched inputs aside (tar),
#   2. fetch the new branch tip and hard-reset onto it (generated files are never rebased),
#   3. restore the fetched inputs and RECOMPUTE all generated outputs from the merged inputs,
#   4. recommit and retry. At most PUBLISH_MAX_ATTEMPTS pushes; then fail. Never --force.
#
# Environment:
#   PUBLISH_MESSAGE         commit message (required)
#   PUBLISH_ADD_PATHS       space-separated paths to stage (required)
#   PUBLISH_INPUT_PATHS     space-separated fetched-input paths restored after a reset (default: none)
#   PUBLISH_RECOMPUTE_CMD   shell command that regenerates outputs in the current tree (required)
#   PUBLISH_MAX_ATTEMPTS    default 3
#   PUBLISH_REMOTE          default origin
#   PUBLISH_BRANCH          default main
set -euo pipefail

: "${PUBLISH_MESSAGE:?PUBLISH_MESSAGE is required}"
: "${PUBLISH_ADD_PATHS:?PUBLISH_ADD_PATHS is required}"
: "${PUBLISH_RECOMPUTE_CMD:?PUBLISH_RECOMPUTE_CMD is required}"
input_paths="${PUBLISH_INPUT_PATHS:-}"
max_attempts="${PUBLISH_MAX_ATTEMPTS:-3}"
remote="${PUBLISH_REMOTE:-origin}"
branch="${PUBLISH_BRANCH:-main}"

aside="$(mktemp -d)"
trap 'rm -rf "$aside"' EXIT

if [ -n "$input_paths" ]; then
  existing=()
  for p in $input_paths; do
    if [ -e "$p" ]; then existing+=("$p"); fi
  done
  if [ "${#existing[@]}" -gt 0 ]; then
    tar -cf "$aside/inputs.tar" "${existing[@]}"
  fi
fi

attempt=1
while true; do
  # shellcheck disable=SC2086  # intentional word splitting of the path list
  git add -A -- $PUBLISH_ADD_PATHS
  if git diff --cached --quiet; then
    echo "PUBLISH nothing to commit"
    exit 0
  fi
  git commit -q -m "$PUBLISH_MESSAGE"
  if git push "$remote" "HEAD:refs/heads/$branch"; then
    echo "PUBLISH pushed on attempt $attempt"
    exit 0
  fi
  if [ "$attempt" -ge "$max_attempts" ]; then
    echo "PUBLISH failed: push rejected $attempt times; nothing published" >&2
    exit 1
  fi
  echo "PUBLISH push rejected (attempt $attempt); recomputing on new $remote/$branch" >&2
  git fetch "$remote" "$branch"
  git reset -q --hard "FETCH_HEAD"
  if [ -f "$aside/inputs.tar" ]; then
    tar -xf "$aside/inputs.tar"
  fi
  bash -c "$PUBLISH_RECOMPUTE_CMD"
  attempt=$((attempt + 1))
done
