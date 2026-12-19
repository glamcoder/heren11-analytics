"""Gemini video evaluation on a public YouTube recording, with a hard spending cap.

Two modes, both reading the public YouTube video (no local footage is uploaded):
  standalone  one request over a whole time window; Gemini finds and labels every rally itself
  judge       one request per rally window cut by the local pipeline (serve time / ball-dead time,
              falling back to the score-change window), at a higher frame rate

Every request is appended to LEDGER (jsonl) with token counts, latency and cost; the run stops
before a request when the ledger total would exceed --budget (worst case assumed for the request).

Usage:
  gemini_eval.py standalone MODEL --url URL --start S --end E --fps 2 --out OUT.json --ledger L.jsonl --budget 3
  gemini_eval.py judge MODEL --url URL --windows WINDOWS.json --fps 5 --outdir DIR --ledger L.jsonl --budget 3
The API key is read from GEMINI_API_KEY by the SDK; it is never written anywhere.
"""
import argparse
import json
import os
import time

from google import genai
from google.genai import types

PRICES = {  # USD per 1M tokens, paid Standard tier, aistudio.google.com/docs/pricing read 2026-12-19
    "gemini-4-carbon": (4.00, 20.00),
    "gemini-4-neon": (3.00, 15.00),
    "gemini-4-hydrogen": (1.50, 7.50),
    "gemini-3.8-flash": (0.75, 3.75),  # through 2026-12-31; doubles on 2027-01-01
}
TOKENS_PER_SECOND_PER_FPS = 70 + 0  # video ~66-70 tokens per frame at default resolution
AUDIO_TOKENS_PER_SECOND = 32
MAX_OUTPUT = 12000

TEAMS = """Teams:
- HS11 (home): black shirts with red shoulders and blue side panels, red numbers; their libero wears a green shirt.
- MOVE (guest): navy/dark-blue shirts with white panels, or white shirts.
Identify teams by shirt colour, never by side of the net: the sides change between sets.
Ignore people outside the court (bench players, spectators in the foreground, the neighbouring court).
A scoreboard overlay is visible at the top; it updates a few seconds after each rally."""

END_TYPES = """end_type values: ace (serve not returned playably), serve_error (serve into the net or out),
attack_kill (attack lands or is unreturnable), attack_error (attack out or into the net),
block_point (blocked ball lands on the attacker's side), other_error (net touch, ball-handling,
free-ball, dig or set error), unknown."""

STANDALONE_PROMPT = f"""You are a volleyball statistician watching an indoor amateur men's match filmed by one fixed camera.
{TEAMS}

List EVERY rally in this clip in order, from serve to dead ball. Report only what you can see; use "unknown"
or null when unsure. Do not guess shirt numbers. Timestamps are seconds from the start of the CLIP.
{END_TYPES}

Return JSON: {{"rallies": [{{"serve_time_s": number, "end_time_s": number, "serving_team": "HS11"|"MOVE"|"unknown",
"winner": "HS11"|"MOVE"|"unknown", "end_type": "...", "terminal_team": "HS11"|"MOVE"|"unknown",
"net_crossings": integer|null, "reception_quality": 0|1|2|3|null, "score_after": "HS11-MOVE as shown on the scoreboard, or null",
"confidence": "high"|"medium"|"low", "evidence": "one short sentence with clip timestamps"}}]}}"""

JUDGE_PROMPT = f"""You are a volleyball statistician. This clip was cut automatically around ONE rally of an indoor amateur
men's match filmed by one fixed camera. {{hint}}
{TEAMS}

Watch the rally contact by contact. Report only what you can see; use "unknown" or null when unsure. Do not guess
shirt numbers. Timestamps are seconds from the start of the CLIP.
{END_TYPES}

Return JSON: {{{{"rally_present": true|false, "serve_time_s": number|null, "end_time_s": number|null,
"serving_team": "HS11"|"MOVE"|"unknown", "winner": "HS11"|"MOVE"|"unknown", "end_type": "...",
"terminal_team": "HS11"|"MOVE"|"unknown", "net_crossings": integer|null, "reception_quality": 0|1|2|3|null,
"confidence": "high"|"medium"|"low", "evidence": "one or two short sentences with clip timestamps"}}}}"""


def ledger_total(path):
    if not os.path.exists(path):
        return 0.0
    return sum(json.loads(l)["cost_usd"] for l in open(path) if l.strip())


def worst_case(model, seconds, fps):
    pin, pout = PRICES[model]
    tin = seconds * (fps * TOKENS_PER_SECOND_PER_FPS + AUDIO_TOKENS_PER_SECOND) + 2000
    return (tin * pin + MAX_OUTPUT * pout) / 1e6


def call(client, model, url, start, end, fps, prompt, ledger, budget, tag):
    spent = ledger_total(ledger)
    wc = worst_case(model, end - start, fps)
    if spent + wc > budget:
        raise SystemExit(f"STOP: budget ${budget:.2f} would be exceeded (spent ${spent:.3f}, next up to ${wc:.3f})")
    part = types.Part(file_data=types.FileData(file_uri=url),
                      video_metadata=types.VideoMetadata(start_offset=f"{start:.1f}s", end_offset=f"{end:.1f}s", fps=fps))
    cfg = types.GenerateContentConfig(response_mime_type="application/json", temperature=0, max_output_tokens=MAX_OUTPUT,
                                      thinking_config=types.ThinkingConfig(thinking_budget=THINKING_BUDGET) if THINKING_BUDGET else None)
    t0 = time.time()
    for attempt in range(4):
        try:
            resp = client.models.generate_content(model=model, contents=types.Content(parts=[part, types.Part(text=prompt)]), config=cfg)
            break
        except Exception as e:  # transient 429/5xx
            msg = str(e)
            if attempt == 3 or not any(c in msg for c in ("429", "500", "503", "UNAVAILABLE")):
                raise
            time.sleep(15 * 2 ** attempt)
    u = resp.usage_metadata
    tin = u.prompt_token_count or 0
    tout = u.candidates_token_count or 0
    tthink = u.thoughts_token_count or 0
    pin, pout = PRICES[model]
    cost = (tin * pin + (tout + tthink) * pout) / 1e6
    rec = {"tag": tag, "model": model, "start": start, "end": end, "fps": fps, "seconds": round(time.time() - t0, 1),
           "tokens_in": tin, "tokens_out": tout, "tokens_thinking": tthink, "cost_usd": round(cost, 5),
           "modality_in": [{"modality": str(d.modality), "tokens": d.token_count} for d in (u.prompt_tokens_details or [])]}
    with open(ledger, "a") as f:
        f.write(json.dumps(rec) + "\n")
    try:
        result = json.loads(resp.text)
    except Exception:
        result = {"parse_error": True, "raw": resp.text[:4000]}
    return rec, result


ap = argparse.ArgumentParser()
ap.add_argument("mode", choices=["standalone", "judge"]); ap.add_argument("model")
ap.add_argument("--url", required=True); ap.add_argument("--fps", type=float, default=2)
ap.add_argument("--start", type=float); ap.add_argument("--end", type=float); ap.add_argument("--out")
ap.add_argument("--windows"); ap.add_argument("--outdir")
ap.add_argument("--ledger", required=True); ap.add_argument("--budget", type=float, required=True)
ap.add_argument("--thinking-budget", type=int, default=0, help="cap thinking tokens (0 = model default)")
a = ap.parse_args()
THINKING_BUDGET = a.thinking_budget
client = genai.Client()

if a.mode == "standalone":
    rec, result = call(client, a.model, a.url, a.start, a.end, a.fps, STANDALONE_PROMPT, a.ledger, a.budget,
                       f"standalone:{a.start}-{a.end}")
    json.dump({"meta": rec, "result": result}, open(a.out, "w"), indent=1)
    print(json.dumps(rec))
else:
    os.makedirs(a.outdir, exist_ok=True)
    for w in json.load(open(a.windows)):
        out = f"{a.outdir}/r{w['set']}_{w['rally']:02d}.json"
        if os.path.exists(out):
            continue
        hint = (f"The local tracker estimates the serve at about {w['serve_hint_s']:.1f} s into the clip."
                if w.get("serve_hint_s") is not None else "")
        rec, result = call(client, a.model, a.url, w["start"], w["end"], a.fps, JUDGE_PROMPT.format(hint=hint),
                           a.ledger, a.budget, f"judge:{w['set']}:{w['rally']}")
        json.dump({"meta": rec, "window": w, "result": result}, open(out, "w"), indent=1)
        print(w["rally"], rec["tokens_in"], rec["tokens_out"] + rec["tokens_thinking"], f"${rec['cost_usd']:.4f}", f"{rec['seconds']}s", flush=True)
