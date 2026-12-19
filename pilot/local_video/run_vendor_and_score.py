"""Run the vendored court-aware analyser per camera segment and score it against the verified score flow.

Usage: run_vendor_and_score.py WORK_OUT RALLIES_CSV [--players players_v1.json] [--sets 1,2]
  WORK_OUT must hold geometry.json, full/m2017474/ball.csv and vendor/court_<seg>.json.
Writes WORK_OUT/vendor/tracks_<seg>/ and WORK_OUT/vendor/scored.json, prints the metrics.
Side -> team: HS11 is the near (camera) side in every set of 2017474; this is checked from shirt
colours by evaluate_engine.py and must be re-checked for any other match.
"""
import argparse
import collections
import csv
import glob
import json
import os
import subprocess

ap = argparse.ArgumentParser()
ap.add_argument("work"); ap.add_argument("rallies")
ap.add_argument("--players", default=None); ap.add_argument("--sets", default=None)
ap.add_argument("--vendor", default=None); ap.add_argument("--skip-run", action="store_true")
a = ap.parse_args()
W = a.work
vendor = a.vendor or os.path.join(os.path.dirname(W), "vendor", "fast-volleyball-tracking-inference")
players = a.players or f"{W}/vendor/players_v1.json"
FPS = 30.0
geometry = json.load(open(f"{W}/geometry.json"))
truth = [r for r in csv.DictReader(open(a.rallies))]
sets = set(map(int, a.sets.split(","))) if a.sets else None
NEAR_TEAM = "us"


def seg_of(t):
    for g in geometry:
        if g["start"] - 5 <= t <= g["end"] + 10:
            return g
    return None


tracks = []
for g in geometry:
    name = f"{g['start']}_{g['end']}"
    out = f"{W}/vendor/tracks_{name}"
    if not a.skip_run:
        os.makedirs(out, exist_ok=True)
        for f in glob.glob(f"{out}/*.json"):
            os.remove(f)
        subprocess.run([f"{vendor}/.venv/bin/python", f"{vendor}/src/track_calculator_with_court.py",
                        "--csv_path", f"{W}/ball_full.csv", "--court_json_path", f"{W}/vendor/court_{name}.json",
                        "--players_json_path", players, "--fps", "30",
                        "--frame_start", str(int(g["start"] * FPS)), "--frame_end", str(int(g["end"] * FPS)),
                        "--tracks_dir", out], cwd=vendor, check=True, capture_output=True)
    for f in glob.glob(f"{out}/track_*.json"):
        d = json.load(open(f))
        s, e = d["start_frame"] / FPS, d["last_frame"] / FPS
        if not (g["start"] - 1 <= s <= g["end"] + 1):
            continue
        rc = d.get("rally_classification", {})
        summ = d.get("player_interaction", {}).get("summary", {})
        tracks.append({"seg": name, "start": s, "end": e, "is_rally": rc.get("is_rally"),
                       "label": rc.get("label"), "conf": rc.get("rally_confidence"),
                       "serve_side": d.get("trajectory_analysis", {}).get("serve_side"),
                       "first_contact_side": summ.get("first_contact_side"),
                       "last_contact_side": summ.get("last_contact_side"),
                       "end_side": summ.get("end_side"), "contacts": summ.get("contact_count"),
                       "attacks": summ.get("attack_count"), "blocks": summ.get("block_count"),
                       "score_event": d.get("score_event"),
                       "camera": d.get("court_info", {}).get("camera_position")})
tracks.sort(key=lambda t: t["start"])

m = collections.Counter()
scored = []
used = set()
for r in truth:
    if sets and int(r["set"]) not in sets:
        continue
    tc = float(r["t_score_change"])
    m["gold"] += 1
    cands = [i for i, t in enumerate(tracks) if t["is_rally"] and i not in used and t["start"] < tc and tc - 14 <= t["end"] <= tc + 1.5]
    rec = {"set": int(r["set"]), "rally": int(r["rally"]), "tc": tc, "gold_serving": r["serving"], "gold_winner": r["winner"]}
    if cands:
        i = max(cands, key=lambda i: tracks[i]["end"] - tracks[i]["start"])
        used.add(i); t = tracks[i]; m["matched"] += 1
        rec.update(t)
        side = t["serve_side"] if t["serve_side"] in ("near", "far") else None
        if side:
            m["serve_n"] += 1
            m["serve_ok"] += (NEAR_TEAM if side == "near" else "them") == r["serving"]
        ev = t["score_event"] or {}
        ws = ev.get("winner_side") or ev.get("point_to") or ev.get("side")
        if ws in ("near", "far"):
            m["win_n"] += 1
            m["win_ok"] += (NEAR_TEAM if ws == "near" else "them") == r["winner"]
            rec["pred_winner_side"] = ws
    scored.append(rec)
extra = sum(1 for i, t in enumerate(tracks) if t["is_rally"] and i not in used)
json.dump({"tracks": tracks, "scored": scored}, open(f"{W}/vendor/scored.json", "w"), indent=1)
print(f"verified rallies: {m['gold']}; matched by a vendor rally track: {m['matched']} ({m['matched']/max(m['gold'],1):.0%}); unmatched rally tracks: {extra}")
print(f"serve side: {m['serve_ok']}/{m['serve_n']} ({m['serve_ok']/max(m['serve_n'],1):.0%}) on {m['serve_n']/max(m['matched'],1):.0%} of matched")
print(f"winner: {m['win_ok']}/{m['win_n']} ({m['win_ok']/max(m['win_n'],1):.0%}) on {m['win_n']/max(m['matched'],1):.0%} of matched")
print("score_event example:", next((t["score_event"] for t in tracks if t["score_event"]), None))
