"""Serve flight detection from the ball track alone, scored against the verified score flow.

Per verified rally (window ending at its scoreboard change) find the serve: the first long, smooth,
fast ball flight of the rally episode (pre-serve handling - passing the ball to the server, bouncing
it - is short and slow). The serving side comes from the flight direction:
  * apparent ball size grows when the ball comes toward the camera (far side served), and
  * the flight's start/end image points projected to the court plane (only an approximation: the
    ball is in the air, but at serve contact and near the receiver it is low enough to tell the
    half of the court).
Also reports rally start (serve contact) and ball-dead time for the timing check against whistles.

Usage: serve_flights.py BALL_CSV GEOMETRY_JSON RALLIES_CSV OUT.json [--whistles whistles.csv]
"""
import argparse
import bisect
import csv
import json
from collections import Counter

import numpy as np

ap = argparse.ArgumentParser()
ap.add_argument("ball"); ap.add_argument("geometry"); ap.add_argument("rallies"); ap.add_argument("out")
ap.add_argument("--whistles", default=None); ap.add_argument("--fps", type=float, default=30.0)
a = ap.parse_args()
FPS = a.fps

ball = {}
for r in csv.DictReader(open(a.ball)):
    if r["Visibility"] == "1":
        ball[int(r["Frame"])] = (float(r["X"]), float(r["Y"]), float(r.get("Radius") or 0))
frames = sorted(ball)
geometry = json.load(open(a.geometry))
for g in geometry:
    g["Hinv"] = np.linalg.inv(np.array(g["H"]))
whistles = sorted(float(r["t_start"]) for r in csv.DictReader(open(a.whistles))) if a.whistles else []


def geom_at(t):
    return next((g for g in geometry if g["start"] - 5 <= t <= g["end"] + 10), None)


def window(t0, t1):
    i, j = bisect.bisect_left(frames, int(t0 * FPS)), bisect.bisect_right(frames, int(t1 * FPS))
    return [(f, *ball[f]) for f in frames[i:j]]


def pieces(samples, max_gap=6, max_step=120):
    out, cur = [], []
    for s in samples:
        if cur and (s[0] - cur[-1][0] > max_gap or np.hypot(s[1] - cur[-1][1], s[2] - cur[-1][2]) > max_step * (s[0] - cur[-1][0])):
            out.append(cur); cur = []
        cur.append(s)
    if cur:
        out.append(cur)
    return [p for p in out if len(p) >= 5]


def split_at_contacts(p, k=3, thresh=0.5):
    """Cut a continuous piece where the velocity changes abruptly (a touch)."""
    if len(p) < 2 * k + 2:
        return [p]
    f = np.array([s[0] for s in p], float); x = np.array([s[1] for s in p]); y = np.array([s[2] for s in p])
    cuts = []
    for i in range(k, len(p) - k):
        vb = np.array([(x[i] - x[i - k]) / (f[i] - f[i - k]), (y[i] - y[i - k]) / (f[i] - f[i - k])])
        va = np.array([(x[i + k] - x[i]) / (f[i + k] - f[i]), (y[i + k] - y[i]) / (f[i + k] - f[i])])
        dv = np.linalg.norm(va - vb)
        if dv > 5 and dv / max(np.linalg.norm(va), np.linalg.norm(vb), 1) > thresh and (not cuts or i - cuts[-1] > 6):
            cuts.append(i)
    out, s0 = [], 0
    for c in cuts:
        out.append(p[s0:c + 1]); s0 = c
    out.append(p[s0:])
    return [q for q in out if len(q) >= 5]


def flight_features(fl, g):
    f = np.array([s[0] for s in fl], float); x = np.array([s[1] for s in fl]); y = np.array([s[2] for s in fl])
    r = np.array([s[3] for s in fl])
    dur = (f[-1] - f[0]) / FPS
    disp = float(np.hypot(x[-1] - x[0], y[-1] - y[0]))
    speed = disp / max(dur, 1e-3)
    k = max(2, len(r) // 4)
    size_trend = float(np.median(r[-k:]) - np.median(r[:k])) if (r > 0).sum() >= 6 else 0.0
    p0 = g["Hinv"] @ [x[0], y[0], 1.0]; p1 = g["Hinv"] @ [x[-1], y[-1], 1.0]
    return {"t0": f[0] / FPS, "t1": f[-1] / FPS, "dur": dur, "disp": disp, "speed": speed, "size_trend": size_trend,
            "v0": float(p0[1] / p0[2]), "v1": float(p1[1] / p1[2]), "y_trend": float(y[-1] - y[0])}


rows = list(csv.DictReader(open(a.rallies)))
res, c = [], Counter()
prev = -1.0
for r in rows:
    tc = float(r["t_score_change"])
    w0 = max(tc - 25, prev); prev = tc + 1.0
    g = geom_at(tc)
    rec = {"set": int(r["set"]), "rally": int(r["rally"]), "tc": tc, "gold_serving": r["serving"], "gold_winner": r["winner"]}
    c["gold"] += 1
    if g is None:
        res.append(rec); continue
    ps = pieces(window(w0, tc + 0.5))
    flights = [q for p in ps for q in split_at_contacts(p)]
    feats = [flight_features(q, g) for q in flights]
    # ball-dead: end of the last flight before the scoreboard change; rally episode = flights chained
    # back from it with gaps < 1.6 s
    live = [ft for ft in feats if ft["t1"] <= tc + 0.5]
    if not live:
        res.append(rec); continue
    qualifies = lambda ft: ft["dur"] >= 0.5 and ft["disp"] >= 220 and ft["speed"] >= 350
    serve, anchor = None, None
    # the live chain: flights linked back from the last one before the scoreboard change with
    # gaps < 2.5 s (the ball is hidden at most briefly during play; before the serve it is held)
    j = len(live) - 1
    while j > 0 and live[j]["t0"] - live[j - 1]["t1"] < 2.5:
        j -= 1
    chain = live[j:]
    serve = next((ft for ft in chain if qualifies(ft)), None)
    if serve is not None:
        prior = [w for w in whistles if serve["t0"] - 8.5 <= w <= serve["t0"] + 0.3]
        anchor = prior[-1] if prior else None
    episode = [ft for ft in live if serve is None or ft["t0"] >= serve["t0"] - 0.05]
    rec.update({"episode_start": round(episode[0]["t0"], 2), "ball_dead": round(episode[-1]["t1"], 2),
                "n_flights": len(episode), "serve_anchor": "whistle" if anchor is not None else "activity"})
    if serve:
        votes = []
        if abs(serve["size_trend"]) >= 0.6:
            votes.append("far" if serve["size_trend"] > 0 else "near")
        if serve["v0"] * serve["v1"] < 0 and abs(serve["v0"]) < 14 and abs(serve["v1"]) < 14:
            votes.append("far" if serve["v0"] > 0 else "near")
        side = votes[0] if votes and len(set(votes)) == 1 else (None if not votes else votes[1])
        rec.update({"serve_t": round(serve["t0"], 2), "serve_side": side, "serve_votes": votes,
                    "serve_flight": {k: round(v, 2) for k, v in serve.items()}})
        if anchor is not None:
            rec["whistle_to_serve"] = round(serve["t0"] - anchor, 2)
        if side:
            c["serve_n"] += 1
            c["serve_ok"] += ("us" if side == "near" else "them") == r["serving"]
    res.append(rec)
json.dump(res, open(a.out, "w"), indent=1)
n = c["gold"]
print(f"rallies {n}; serve flight found {sum(1 for x in res if 'serve_t' in x)}; side decided {c['serve_n']}")
print(f"serving side correct: {c['serve_ok']}/{c['serve_n']} ({c['serve_ok']/max(c['serve_n'],1):.0%})  [near side = HS11, checked by shirt colour]")
if whistles:
    d = [x["whistle_to_serve"] for x in res if x.get("whistle_to_serve") is not None]
    print(f"serves anchored on a whistle: {len(d)}/{n}; median whistle->serve {np.median(d):.1f}s")
    for anc in ("whistle", "activity"):
        xs = [x for x in res if x.get("serve_anchor") == anc and x.get("serve_side")]
        ok = sum(("us" if x["serve_side"] == "near" else "them") == x["gold_serving"] for x in xs)
        print(f"  serving side when anchored by {anc}: {ok}/{len(xs)} ({ok/max(len(xs),1):.0%})")
