---
name: gemini-video-evidence
description: Collect private structured visual evidence from YouTube with Gemini for the existing volleyball-match-analysis workflow.
---

Read AGENTS.md and the volleyball-match-analysis skill before processing. This is an optional evidence collector, not an alternative publication contract. Never publish raw candidate evidence or video URLs.

Run from repository root with GEMINI_API_KEY set privately:

    uv run --with google-genai scripts/gemini_youtube_analysis.py --url "$VIDEO_URL" --match-id "$MATCH_ID" --model "$MODEL" --start 24:40 --end 27:40 --run-id gemini-v2

The compact prompt.md and typed schema in the script define independent visual contacts, scoreboard transitions, rally segments, orientation, lineups and rotation evidence. No previous ledger is sent to the model. Default medium thinking, 5 fps, 180-second cores with 15-second context on either side, clipped to requested range. Use --thinking-level default for models without thinking-level support. Change --run-id when changing parameters or prompt/schema. Resume identical commands; --assemble-only rebuilds private raw-evidence.json from existing checkpoints without API calls. --dry-run previews core windows.

Raw chunks retain overlapping evidence; core ownership and exact duplicate removal are deterministic, but near-boundary disagreements are not resolved automatically. Do not equate reported confidence with verified accuracy. Compare overlap evidence and inspect disputed footage. A raw rally segment is not a canonical scored point. Do not infer identity or repair scoreboard contradictions mechanically.

After verification use the existing volleyball-match-analysis skill to reconcile against official scores and the recording ledger, map timestamps to absolute rally IDs, convert supported actions to player-actions.json and rotation evidence to anchors.json, and run the existing deterministic calculators. Reception grade 3 maps to positive, 2/1 to difficult and 0 to error only when the observed definitions match; otherwise null. Tracked identity requires verified continuous tracking, not inferred attribution. Leave incomplete skill coverage partial. Never promote raw observations to accepted evidence automatically. Automatic canonical conversion and calculator invocation are not yet implemented.

Keep all actual evidence, logs and URL parameters inside ignored recordings/work/. No production schema or reporting changes.
