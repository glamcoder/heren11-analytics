"""Score the rally engine against the verified score flow.

Ground truth used (all from the verified rallies.csv, i.e. the scoreboard-backed score flow):
  winner of every rally, and serving team (winner of the previous rally; first serve of a set
  is only known where it was observed).
Side -> team mapping is measured per set from torso colours (HS11 shirts are red, MOVE shirts are
white/navy); it is reported so a wrong mapping is visible, never silently assumed.

Usage: evaluate_engine.py ENGINE.json PLAYERS.jsonl RALLIES_CSV GEOMETRY.json [--only-with-players]
"""
import argparse
import collections
import csv
import json

import numpy as np

ap = argparse.ArgumentParser()
ap.add_argument("engine"); ap.add_argument("players"); ap.add_argument("rallies"); ap.add_argument("geometry")
ap.add_argument("--only-with-players", action="store_true")
a = ap.parse_args()

geometry = json.load(open(a.geometry))
for g in geometry:
    g["Hinv"] = np.linalg.inv(np.array(g["H"]))


def side_of(t, box):
    for g in geometry:
        if g["start"] - 5 <= t <= g["end"] + 10:
            p = g["Hinv"] @ [(box[0] + box[2]) / 2, box[3], 1]
            u, v = p[0] / p[2], p[1] / p[2]
            if -1.5 <= u <= 10.5 and -12 <= v <= 12:
                return "near" if v < 0 else "far"
    return None


red = collections.defaultdict(lambda: {"near": [], "far": []})
for line in open(a.players):
    d = json.loads(line)
    for p in d["p"]:
        s = side_of(d["t"], p)
        if s and p[4] > 0.5:
            red[d["set"]][s].append(p[6] - p[7])  # red minus white fraction
mapping = {}
for s, v in sorted(red.items()):
    near, far = np.mean(v["near"]) if v["near"] else 0, np.mean(v["far"]) if v["far"] else 0
    mapping[s] = {"near": "us" if near > far else "them", "far": "them" if near > far else "us"}
    print(f"set {s}: red-white near {near:+.3f} far {far:+.3f} -> HS11 is {'near' if near > far else 'far'}")

truth = {(int(r["set"]), int(r["rally"])): r for r in csv.DictReader(open(a.rallies))}
E = json.load(open(a.engine))
c = collections.Counter(); types = collections.Counter(); by_status = collections.Counter()
confusion = collections.Counter()
for e in E:
    key = (e["set"], e["rally"])
    if a.only_with_players and not e.get("n_player_frames"):
        continue
    by_status[e.get("status")] += 1
    if e.get("status") != "ok" or e["set"] not in mapping:
        continue
    m, t = mapping[e["set"]], truth[key]
    c["n"] += 1
    if e["serve_side"]:
        src = e.get("serve_side_source")
        c["serve_n"] += 1; c["serve_ok"] += m[e["serve_side"]] == t["serving"]
        c[f"serve_n_{src}"] += 1; c[f"serve_ok_{src}"] += m[e["serve_side"]] == t["serving"]
    wb = e.get("winner_from_bounce")
    if wb:
        c["wb_n"] += 1; c["wb_ok"] += m[wb] == t["winner"]
    if e["winner_side"]:
        c["win_n"] += 1; c["win_ok"] += m[e["winner_side"]] == t["winner"]
    types[e["end_type"]] += 1
    confusion[(t["outcome"], e["end_type"])] += 1
print("status:", dict(by_status))
n = max(c["n"], 1)
print(f"reconstructed rallies: {c['n']}")
print(f"serving side: {c['serve_ok']}/{c['serve_n']} correct ({c['serve_ok']/max(c['serve_n'],1):.0%}); coverage {c['serve_n']/n:.0%}")
for src in ("server_position", "ball_size_trend"):
    print(f"  serve via {src}: {c['serve_ok_'+src]}/{c['serve_n_'+src]} ({c['serve_ok_'+src]/max(c['serve_n_'+src],1):.0%})")
print(f"winner from final bounce: {c['wb_ok']}/{c['wb_n']} ({c['wb_ok']/max(c['wb_n'],1):.0%}); coverage {c['wb_n']/n:.0%}")
print(f"winner (rule v1): {c['win_ok']}/{c['win_n']} correct ({c['win_ok']/max(c['win_n'],1):.0%}); coverage {c['win_n']/n:.0%}")
print("end types:", dict(types))
print("export outcome -> engine end type:", dict(sorted(confusion.items(), key=lambda kv: -kv[1])[:12]))
