#!/usr/bin/env bash
# Pre-tag a match for the video tagger with the Codex CLI (references/ai-pretag.md).
#   run_pretag.sh <match_id> [sets, e.g. 1 or 1,2]   (default: all sets)
# Env: PRETAG_MODEL (default gpt-6.3-astra), PRETAG_SEASON (default 2026-27).
# Codex does all the video work itself: it reads the prompt, cuts frames, looks
# at them and writes data/<season>/matches/<id>/ai-tags.jsonl. Its log goes to
# recordings/work/<id>/ai-pretag/codex.log (private).
set -euo pipefail
id=${1:?usage: run_pretag.sh <match_id> [sets]}
sets=${2:-}
model=${PRETAG_MODEL:-gpt-6.3-astra}
season=${PRETAG_SEASON:-2026-27}
[[ $id =~ ^[0-9]+$ ]] || { echo "match id must be digits" >&2; exit 2; }
[[ $season =~ ^[0-9]{4}-[0-9]{2}$ ]] || { echo "season must look like 2026-27" >&2; exit 2; }
[[ -z $sets || $sets =~ ^[1-5](,[1-5])*$ ]] || { echo "sets must look like 1 or 1,2" >&2; exit 2; }
repo=$(cd "$(dirname "$0")/../../../.." && pwd)
work="$repo/recordings/work/$id/ai-pretag"
mkdir -p "$work"
scope="all sets"
ctx="--match-id $id --season $season"
if [ -n "$sets" ]; then scope="sets $sets only"; ctx="$ctx --sets $sets"; fi

prompt="Pre-tag match $id (season $season), $scope, for the video tagger.
Follow .agents/skills/volleyball-match-analysis/references/ai-pretag.md exactly: read it first.
Start with: python3 .agents/skills/volleyball-match-analysis/scripts/ai_tags.py context $ctx
Your model id for the \"model\" field: $model.
Append to the output file; existing lines for other sets must stay as they are."

cd "$repo"
codex exec -m "$model" -s workspace-write --skip-git-repo-check -C "$repo" \
  -o "$work/last-message.md" "$prompt" 2>&1 | tee "$work/codex.log"
python3 .agents/skills/volleyball-match-analysis/scripts/ai_tags.py validate --match-id "$id" --season "$season"
