#!/usr/bin/env bash
# Pre-tag a match for the video tagger (references/ai-pretag.md).
#   run_pretag.sh <match_id> [sets, e.g. 1 or 1,2]   (default: all sets)
# Env: PRETAG_ENGINE pair (default), codex or claude; PRETAG_SEASON (default 2026-27).
# PRETAG_READERS: who reads in pair mode, e.g. opus,sonnet,neon (default codex,neon).
# pair: Codex and Gemini Neon (or PRETAG_READERS) read every rally independently and fixed rules compare
#   them (pretag_pair.py). Exit 75 = a subscription limit was reached: run the same
#   command again later. PRETAG_WAIT=1 sleeps until the 5-hour window resets instead.
#   First Sonnet (Claude Code) finds serve and end of every rally, so that the clips are cut to the
#   rally. PRETAG_LOCATE=0 leaves that out.
# codex, claude: one agent does all the work itself from the prompt and writes
#   data/<season>/matches/<id>/ai-tags.jsonl. PRETAG_MODEL sets its model (default
#   gpt-6.3-astra for codex, claude-opus-5-6 for claude).
# PRETAG_DETAILS=1 also asks for the optional details (ai-pretag.md, "Optional details").
#   Off by default: nobody has tested them against people's tags yet.
# Logs go to recordings/work/<id>/ai-pretag/ (private).
# Needs the match's team sheet (SKILL.md, Stage 0b): the agent here cannot ask anyone.
# PRETAG_WITHOUT_SHEET=1 runs without it, only when the user said they cannot answer.
set -euo pipefail
id=${1:?usage: run_pretag.sh <match_id> [sets]}
sets=${2:-}
engine=${PRETAG_ENGINE:-pair}
case $engine in
  pair) model= ;;
  codex) model=${PRETAG_MODEL:-gpt-6.3-astra} ;;
  claude) model=${PRETAG_MODEL:-claude-opus-5-6} ;;
  *) echo "PRETAG_ENGINE must be pair, codex or claude" >&2; exit 2 ;;
esac
season=${PRETAG_SEASON:-2026-27}
[[ $id =~ ^[0-9]+$ ]] || { echo "match id must be digits" >&2; exit 2; }
[[ $season =~ ^[0-9]{4}-[0-9]{2}$ ]] || { echo "season must look like 2026-27" >&2; exit 2; }
[[ -z $sets || $sets =~ ^[1-5](,[1-5])*$ ]] || { echo "sets must look like 1 or 1,2" >&2; exit 2; }
repo=$(cd "$(dirname "$0")/../../../.." && pwd)
work="$repo/recordings/work/$id/ai-pretag"
mkdir -p "$work"
details=
if [ "${PRETAG_DETAILS:-}" = 1 ]; then details=1; fi
if [ "${PRETAG_WITHOUT_SHEET:-}" != 1 ]; then
  open=$(python3 "$repo/scripts/team_sheet.py" questions --match-id "$id" --season "$season" |
    python3 -c 'import json,sys; want=[s for s in sys.argv[1].split(",") if s]; print(" ".join(s for s in json.load(sys.stdin)["sets_to_ask"] if not want or s in want))' "$sets")
  if [ -n "$open" ]; then
    echo "No team sheet for set(s) $open. Ask the user first: python3 scripts/team_sheet.py questions --match-id $id" >&2
    exit 4
  fi
fi
if [ "$engine" = pair ]; then
  cd "$repo"
  here=.agents/skills/volleyball-match-analysis/scripts
  args=(--match-id "$id" --season "$season")
  if [ -n "$sets" ]; then args+=(--sets "$sets"); fi
  if [ -n "${PRETAG_READERS:-}" ]; then args+=(--readers "$PRETAG_READERS"); fi
  if [ "${PRETAG_LOCATE:-1}" != 0 ]; then
    if command -v claude >/dev/null; then
      python3 "$here/pretag_pair.py" locate "${args[@]}" || {
        code=$?; echo "Finding the rallies stopped. Run again later, or set PRETAG_LOCATE=0 to read without it." >&2; exit "$code"; }
    else
      echo "claude is not installed: reading without finding the rallies first." >&2
    fi
  fi
  code=0
  python3 "$here/pretag_pair.py" run "${args[@]}" ${PRETAG_WAIT:+--wait} ${details:+--details} || code=$?
  if [ "$code" != 0 ] && [ "$code" != 75 ]; then exit "$code"; fi
  python3 "$here/pretag_pair.py" merge "${args[@]}"
  if [ -f "data/$season/matches/$id/ai-tags.jsonl" ]; then python3 "$here/ai_tags.py" validate --match-id "$id" --season "$season"; fi
  exit "$code"
fi
scope="all sets"
extras="Leave out the optional details."
if [ -n "$details" ]; then extras="Also add the optional details, as that document describes."; fi
ctx="--match-id $id --season $season"
if [ -n "$sets" ]; then scope="sets $sets only"; ctx="$ctx --sets $sets"; fi

prompt="Pre-tag match $id (season $season), $scope, for the video tagger.
Follow .agents/skills/volleyball-match-analysis/references/ai-pretag.md exactly: read it first.
Start with: python3 .agents/skills/volleyball-match-analysis/scripts/ai_tags.py context $ctx
Your model id for the \"model\" field: $model.
$extras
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
