"""Rally event engine: ball track + player boxes + court geometry -> per-rally events.

For each verified rally window (from the score flow) it reports:
  serve time and serving side, contacts (time, side, player box, height class), net crossings,
  possessions, last contact, ball end point (court coordinates when known), and a rule-based
  outcome: winner side and end type (ace / serve_error / attack_kill / attack_error / block_point /
  other / unknown) with the evidence behind it.

Usage: rally_engine.py BALL_CSV PLAYERS_JSONL GEOMETRY_JSON RALLIES_CSV OUT.json [--fps 30]
Sides are camera-relative: 'near' (v < 0) and 'far' (v > 0). Mapping sides to teams is done
afterwards from team colours, never assumed.
"""
import argparse
import bisect
import csv
import json
from collections import defaultdict

import numpy as np

ap = argparse.ArgumentParser()
ap.add_argument("ball"); ap.add_argument("players"); ap.add_argument("geometry"); ap.add_argument("rallies")
ap.add_argument("out"); ap.add_argument("--fps", type=float, default=30.0)
ap.add_argument("--pre", type=float, default=25.0); ap.add_argument("--post", type=float, default=1.5)
a = ap.parse_args()
FPS = a.fps
G = 9.81

# ---------------------------------------------------------------- inputs
ball = {}
for r in csv.DictReader(open(a.ball)):
    if r["Visibility"] == "1":
        ball[int(r["Frame"])] = (float(r["X"]), float(r["Y"]), float(r.get("Radius") or 0))
ball_frames = sorted(ball)

players = defaultdict(list)  # rally -> [(t, boxes)]
for line in open(a.players):
    d = json.loads(line)
    players[(d["set"], d["rally"])].append((d["t"], d["p"]))

geometry = json.load(open(a.geometry))
for g in geometry:
    g["H"] = np.array(g["H"]); g["Hinv"] = np.linalg.inv(g["H"])


def geom_at(t):
    for g in geometry:
        if g["start"] - 5 <= t <= g["end"] + 10:
            return g
    return None


def to_court(g, x, y):
    p = g["Hinv"] @ [x, y, 1.0]
    return p[0] / p[2], p[1] / p[2]


def to_image(g, u, v):
    p = g["H"] @ [u, v, 1.0]
    return p[0] / p[2], p[1] / p[2]


# ---------------------------------------------------------------- ball segments
def ball_window(t0, t1):
    f0, f1 = int(t0 * FPS), int(t1 * FPS)
    i, j = bisect.bisect_left(ball_frames, f0), bisect.bisect_right(ball_frames, f1)
    return [(f, *ball[f]) for f in ball_frames[i:j]]


def split_tracks(samples, max_gap=8, max_step=140):
    """Continuous pieces of ball track: frame gap <= max_gap and plausible jump."""
    tracks, cur = [], []
    for s in samples:
        if cur and (s[0] - cur[-1][0] > max_gap or np.hypot(s[1] - cur[-1][1], s[2] - cur[-1][2]) > max_step * (s[0] - cur[-1][0])):
            tracks.append(cur); cur = []
        cur.append(s)
    if cur:
        tracks.append(cur)
    return [t for t in tracks if len(t) >= 4]


def activity_episodes(tracks, max_pause=0.9):
    """Group tracks into play episodes separated by > max_pause seconds without the ball."""
    eps = []
    for tr in tracks:
        if eps and (tr[0][0] - eps[-1][-1][-1][0]) / FPS <= max_pause:
            eps[-1].append(tr)
        else:
            eps.append([tr])
    return eps


def episode_stats(ep):
    pts = [s for tr in ep for s in tr]
    xs = np.array([s[1] for s in pts]); ys = np.array([s[2] for s in pts])
    path = sum(np.hypot(np.diff([s[1] for s in tr]), np.diff([s[2] for s in tr])).sum() for tr in ep)
    return {"t0": pts[0][0] / FPS, "t1": pts[-1][0] / FPS, "n": len(pts), "path": float(path),
            "xr": float(np.ptp(xs)), "yr": float(np.ptp(ys))}


# ---------------------------------------------------------------- players
def boxes_at(rally_players, t):
    if not rally_players:
        return []
    ts = [p[0] for p in rally_players]
    i = bisect.bisect_left(ts, t)
    cands = [k for k in (i - 1, i) if 0 <= k < len(ts)]
    k = min(cands, key=lambda k: abs(ts[k] - t))
    return rally_players[k][1] if abs(ts[k] - t) < 0.25 else []


def on_court_player(g, box, margin_u=1.5, margin_v=3.5):
    x1, y1, x2, y2 = box[:4]
    u, v = to_court(g, (x1 + x2) / 2, y2)
    return -margin_u <= u <= 9 + margin_u and -9 - margin_v <= v <= 9 + margin_v, u, v


# ---------------------------------------------------------------- contacts
def contacts_in(ep, rally_players, g):
    """A contact is a break in the flight: residual velocity change after removing gravity-like
    curvature, at a ball position within reach of an on-court player."""
    out = []
    for tr in ep:
        f = np.array([s[0] for s in tr], float); x = np.array([s[1] for s in tr]); y = np.array([s[2] for s in tr])
        n = len(tr)
        k = 4
        for i in range(k, n - k):
            tb, ta = f[i - k:i + 1], f[i:i + k + 1]
            if tb[-1] - tb[0] > 2 * k or ta[-1] - ta[0] > 2 * k:
                continue
            vxb, vyb = np.polyfit(tb, x[i - k:i + 1], 1)[0], np.polyfit(tb, y[i - k:i + 1], 1)[0]
            vxa, vya = np.polyfit(ta, x[i:i + k + 1], 1)[0], np.polyfit(ta, y[i:i + k + 1], 1)[0]
            dv = np.hypot(vxa - vxb, vya - vyb)
            speed = max(np.hypot(vxb, vyb), np.hypot(vxa, vya), 1.0)
            if dv > 6 and dv / speed > 0.45:
                out.append({"frame": int(f[i]), "x": float(x[i]), "y": float(y[i]), "dv": float(dv),
                            "v_before": (float(vxb), float(vyb)), "v_after": (float(vxa), float(vya))})
        # track ends are contacts or deaths; the start of a piece after a gap is often a contact too
        out.append({"frame": int(f[0]), "x": float(x[0]), "y": float(y[0]), "dv": 0.0, "edge": "start",
                    "v_after": (float((x[min(3, n - 1)] - x[0]) / max(f[min(3, n - 1)] - f[0], 1)),
                                float((y[min(3, n - 1)] - y[0]) / max(f[min(3, n - 1)] - f[0], 1)))})
    # non-maximum suppression in 0.3 s
    out.sort(key=lambda c: -c["dv"])
    kept = []
    for c in out:
        if all(abs(c["frame"] - k["frame"]) > 0.3 * FPS for k in kept):
            kept.append(c)
    kept.sort(key=lambda c: c["frame"])
    # attribute to the nearest on-court player within reach
    res = []
    for c in kept:
        t = c["frame"] / FPS
        best = None
        for b in boxes_at(rally_players, t):
            ok, u, v = on_court_player(g, b)
            if not ok:
                continue
            x1, y1, x2, y2 = b[:4]
            h = y2 - y1; w = x2 - x1
            cx = (x1 + x2) / 2
            # reach ellipse: arms up ~0.6 h above head, ~0.7 h sideways
            dx = (c["x"] - cx) / (0.5 * w + 0.6 * h)
            top, bottom = y1 - 0.6 * h, y2
            dy = 0 if top <= c["y"] <= bottom else min(abs(c["y"] - top), abs(c["y"] - bottom)) / (0.5 * h)
            d = np.hypot(dx, dy)
            if d < 1.0 and (best is None or d < best[0]):
                rel = (c["y"] - y1) / h  # 0 = top of head, 1 = feet
                best = (d, u, v, rel, b)
        if best is None:
            continue
        d, u, v, rel, b = best
        c.update({"t": round(t, 2), "side": "near" if v < 0 else "far", "player_u": round(u, 1), "player_v": round(v, 1),
                  "height": "above_head" if rel < 0 else ("overhead" if rel < 0.25 else ("low" if rel > 0.95 else "mid")),
                  "reach": round(d, 2), "box": b[:4]})
        res.append(c)
    return res


def serve_side_from_server(ep, rally_players, g):
    """The server stands behind an end line when the serve is struck: find, around the start of the
    rally's first flight, an on-court-ish player whose feet project beyond |v| = 8 and who is close to
    the ball in the image."""
    tr = ep[0]
    f0, x0, y0 = tr[0][0], tr[0][1], tr[0][2]
    best = None
    for dt in (0.0, -0.2, 0.2, -0.4, 0.4, -0.7):
        for b in boxes_at(rally_players, f0 / FPS + dt):
            x1, y1, x2, y2 = b[:4]
            p = g["Hinv"] @ [(x1 + x2) / 2, y2, 1.0]
            u, v = p[0] / p[2], p[1] / p[2]
            if not (-2.5 <= u <= 11.5 and 7.5 <= abs(v) <= 16):
                continue
            h = y2 - y1
            d = np.hypot(x0 - (x1 + x2) / 2, max(0, y1 - h - y0, y0 - y2)) / h
            if d < 2.5 and (best is None or d < best[0]):
                best = (d, "near" if v < 0 else "far", round(u, 1), round(v, 1))
        if best:
            break
    return best


def serve_side_from_radius(ep):
    """Ball apparent size over the first flight: growing = coming toward the camera = far side served."""
    tr = ep[0][:20]
    r = np.array([s[3] for s in tr if s[3] > 0])
    if len(r) < 6:
        return None
    k = max(2, len(r) // 3)
    a_, b_ = np.median(r[:k]), np.median(r[-k:])
    if abs(b_ - a_) < 0.8:
        return None
    return "far" if b_ > a_ else "near"


def final_bounce(ep, g, rally_players):
    """Last floor bounce of the rally: a sharp downward->upward reversal of the image y velocity
    that is not inside a player's reach box. Its image point is on the floor, so it projects to
    court coordinates."""
    pts = [s for tr in ep for s in tr]
    best = None
    for i in range(3, len(pts) - 3):
        f = pts[i][0]
        if pts[i + 3][0] - pts[i - 3][0] > 9:
            continue
        vy_b = (pts[i][2] - pts[i - 3][2]) / (pts[i][0] - pts[i - 3][0])
        vy_a = (pts[i + 3][2] - pts[i][2]) / (pts[i + 3][0] - pts[i][0])
        if vy_b > 3 and vy_a < -1.5 and pts[i][2] >= max(p[2] for p in pts[i - 3:i + 4]) - 1:
            x, y = pts[i][1], pts[i][2]
            near_hand = False
            for b in boxes_at(rally_players, f / FPS):
                x1, y1, x2, y2 = b[:4]
                if x1 - 10 <= x <= x2 + 10 and y1 - 10 <= y <= y2 - 0.25 * (y2 - y1):
                    near_hand = True
            if near_hand:
                continue
            p = g["Hinv"] @ [x, y, 1.0]
            best = {"t": round(f / FPS, 2), "x": round(x), "y": round(y), "u": round(p[0] / p[2], 1), "v": round(p[1] / p[2], 1)}
    return best


def ball_court_end(ep, g):
    """Where the last visible ball sample is, in court coordinates, if it looks like it is on the floor
    (moving down then stopping / bouncing)."""
    tr = ep[-1]
    tail = tr[-6:]
    f, x, y = tail[-1][0], tail[-1][1], tail[-1][2]
    vy = (tail[-1][2] - tail[0][2]) / max(tail[-1][0] - tail[0][0], 1)
    u, v = to_court(g, x, y)
    return {"t": round(f / FPS, 2), "x": round(x), "y": round(y), "u": round(u, 1), "v": round(v, 1), "falling": bool(vy > 2)}


# ---------------------------------------------------------------- rally reconstruction
rows = list(csv.DictReader(open(a.rallies)))
results = []
prev_end = -1.0
for r in rows:
    key = (int(r["set"]), int(r["rally"]))
    tc = float(r["t_score_change"])
    w0, w1 = max(tc - a.pre, prev_end), tc + a.post
    prev_end = w1
    g = geom_at(tc)
    rec = {"set": key[0], "rally": key[1], "t_score_change": tc, "window": [round(w0, 1), round(w1, 1)],
           "geometry": g["view"] if g else None}
    if g is None:
        rec["status"] = "no_geometry"; results.append(rec); continue
    eps = activity_episodes(split_tracks(ball_window(w0, w1)))
    stats = [episode_stats(e) for e in eps]
    # the rally: the substantial episode with the longest ball path that ends shortly before the
    # scoreboard changed, extended over neighbouring episodes separated by short dropouts
    cand = [i for i, s in enumerate(stats) if tc - 14 <= s["t1"] <= tc + 0.5 and s["n"] >= 15 and (s["path"] > 600 or s["t1"] - s["t0"] > 1.5)]
    if not cand:
        rec["status"] = "no_ball_episode"; results.append(rec); continue
    i = max(cand, key=lambda k: stats[k]["path"])
    lo = hi = i
    while lo > 0 and stats[lo]["t0"] - stats[lo - 1]["t1"] < 1.6 and stats[lo - 1]["n"] >= 8:
        lo -= 1
    while hi + 1 < len(stats) and stats[hi + 1]["t0"] - stats[hi]["t1"] < 1.6 and stats[hi + 1]["t1"] <= tc + 0.5:
        hi += 1
    ep = [tr for k in range(lo, hi + 1) for tr in eps[k]]
    st = episode_stats(ep)
    rp = players.get(key, [])
    cons = contacts_in(ep, rp, g)
    # side sequence / crossings
    seq = [c["side"] for c in cons]
    crossings = sum(1 for p, q in zip(seq, seq[1:]) if p != q)
    serve = cons[0] if cons else None
    end = ball_court_end(ep, g)
    last = cons[-1] if cons else None
    srv = serve_side_from_server(ep, rp, g)
    srv_side, srv_src = (srv[1], "server_position") if srv else (serve_side_from_radius(ep), "ball_size_trend")
    if srv_side is None:
        srv_src = None
    bounce = final_bounce(ep, g, rp)
    if bounce and abs(bounce["v"]) <= 13 and -4 <= bounce["u"] <= 13:
        land = "near" if bounce["v"] < 0 else "far"
        inside = -0.25 <= bounce["u"] <= 9.25 and -9.25 <= bounce["v"] <= 9.25
        rec["bounce"] = dict(bounce, inside=bool(inside))
        rec["winner_from_bounce"] = ("far" if land == "near" else "near") if inside else None
    # winner rule from where the ball died
    winner, why = None, ""
    if end["falling"] or abs(end["v"]) <= 11:
        land_side = "near" if end["v"] < 0 else "far"
        inside = -0.3 <= end["u"] <= 9.3 and -9.3 <= end["v"] <= 9.3
        if last and last["side"] != land_side:
            winner = last["side"] if inside else land_side
            why = f"last touch {last['side']}, ball ends {'in' if inside else 'out'} on {land_side} side"
        elif last:
            winner = "far" if land_side == "near" else "near"
            why = f"ball ends on {land_side} side after its own touch"
        else:
            winner = "far" if land_side == "near" else "near"
            why = f"ball ends on {land_side} side"
    # end type
    end_type = "unknown"
    if winner and serve:
        n_touch_receiver = sum(1 for c in cons[1:] if c["side"] != serve["side"])
        if len(set(seq)) == 1 and winner != serve["side"]:
            end_type = "serve_error"
        elif winner == serve["side"] and crossings <= 1 and n_touch_receiver <= 1:
            end_type = "ace"
        elif last and last["side"] == winner and last["height"] == "above_head" and abs(last["player_v"]) < 2.0 and len(cons) >= 2 and cons[-2]["side"] != last["side"]:
            end_type = "block_point"
        elif last and last["side"] == winner and last["height"] in ("above_head", "overhead"):
            end_type = "attack_kill"
        elif last and last["side"] != winner and last["height"] in ("above_head",):
            end_type = "attack_error"
        else:
            end_type = "other"
    rec.update({"status": "ok", "rally_start": round(st["t0"], 2), "rally_end": round(st["t1"], 2),
                "episodes_in_window": len(eps), "contacts": [{k: c[k] for k in ("t", "side", "height", "player_u", "player_v", "reach")} for c in cons],
                "n_contacts": len(cons), "net_crossings_est": crossings,
                "serve_side": srv_side, "serve_side_source": srv_src, "server": srv[2:] if srv else None,
                "first_contact_side": serve["side"] if serve else None, "serve_t": serve["t"] if serve else None,
                "serve_player_v": serve["player_v"] if serve else None,
                "ball_end": end, "winner_side": winner, "winner_reason": why, "end_type": end_type,
                "n_player_frames": len(rp)})
    results.append(rec)
json.dump(results, open(a.out, "w"), indent=1)
ok = [x for x in results if x.get("status") == "ok"]
print(f"rallies {len(results)}, reconstructed {len(ok)}")
