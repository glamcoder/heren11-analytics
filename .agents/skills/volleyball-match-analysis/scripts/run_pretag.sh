#!/usr/bin/env bash
# Pre-tag a match for the video tagger with an agent CLI (references/ai-pretag.md).
#   run_pretag.sh <match_id> [sets, e.g. 1 or 1,2]   (default: all sets)
# Env: PRETAG_ENGINE codex (default) or claude; PRETAG_MODEL (default gpt-6.3-astra
# for codex, claude-opus-5-5 for claude); PRETAG_SEASON (default 2026-27).
# The agent does all the video work itself: it reads the prompt, cuts frames, looks
# at them and writes data/<season>/matches/<id>/ai-tags.jsonl. Its log goes to
# recordings/work/<id>/ai-pretag/<engine>.log (private).
# Needs the match's team sheet (SKILL.md, Stage 0b): the agent here cannot ask anyone.
# PRETAG_WITHOUT_SHEET=1 runs without it, only when the user said they cannot answer.
set -euo pipefail
id=${1:?usage: run_pretag.sh <match_id> [sets]}
sets=${2:-}
engine=${PRETAG_ENGINE:-codex}
case $engine in
  codex) model=${PRETAG_MODEL:-gpt-6.3-astra} ;;
  claude) model=${PRETAG_MODEL:-claude-opus-5-5} ;;
  *) echo "PRETAG_ENGINE must be codex or claude" >&2; exit 2 ;;
esac
season=${PRETAG_SEASON:-2026-27}
[[ $id =~ ^[0-9]+$ ]] || { echo "match id must be digits" >&2; exit 2; }
[[ $season =~ ^[0-9]{4}-[0-9]{2}$ ]] || { echo "season must look like 2026-27" >&2; exit 2; }
[[ -z $sets || $sets =~ ^[1-5](,[1-5])*$ ]] || { echo "sets must look like 1 or 1,2" >&2; exit 2; }
repo=$(cd "$(dirname "$0")/../../../.." && pwd)
work="$repo/recordings/work/$id/ai-pretag"
mkdir -p "$work"
if [ "${PRETAG_WITHOUT_SHEET:-}" != 1 ]; then
  open=$(python3 "$repo/scripts/team_sheet.py" questions --match-id "$id" --season "$season" |
    python3 -c 'import json,sys; want=[s for s in sys.argv[1].split(",") if s]; print(" ".join(s for s in json.load(sys.stdin)["sets_to_ask"] if not want or s in want))' "$sets")
  if [ -n "$open" ]; then
    echo "No team sheet for set(s) $open. Ask the user first: python3 scripts/team_sheet.py questions --match-id $id" >&2
    exit 4
  fi
fi
scope="all sets"
ctx="--match-id $id --season $season"
if [ -n "$sets" ]; then scope="sets $sets only"; ctx="$ctx --sets $sets"; fi

prompt="Pre-tag match $id (season $season), $scope, for the video tagger.
Follow .agents/skills/volleyball-match-analysis/references/ai-pretag.md exactly: read it first.
Start with: python3 .agents/skills/volleyball-match-analysis/scripts/ai_tags.py context $ctx
Your model id for the \"model\" field: $model.
Append to the output file; existing lines for other sets must stay as they are."

cd "$repo"
if [ "$engine" = codex ]; then
  codex exec -m "$model" -s workspace-write --skip-git-repo-check -C "$repo" \
    -o "$work/last-message.md" "$prompt" 2>&1 | tee "$work/codex.log"
else
  # Headless Claude Code with only the tools the procedure needs: Python (frames.py,
  # ai_tags.py, appending lines), ffmpeg/ffprobe, reading files and images, writing files.
  claude -p "$prompt" --model "$model" --output-format text \
    --allowedTools "Bash(python3:*)" "Bash(ffmpeg:*)" "Bash(ffprobe:*)" "Bash(mkdir:*)" "Bash(ls:*)" \
      "Bash(cat:*)" "Bash(head:*)" "Bash(tail:*)" "Bash(wc:*)" Read Write Edit Glob Grep \
    2>&1 | tee "$work/claude.log"
  tail -n 40 "$work/claude.log" > "$work/last-message.md"
fi
python3 .agents/skills/volleyball-match-analysis/scripts/ai_tags.py validate --match-id "$id" --season "$season"
