"""Automatic checks for per-contact player-action extraction (gemini_eval.py actions mode).

No contact-level ground truth exists, so this reports what can be checked without one:
  * serving team / winner vs the verified score flow
  * volleyball legality of the touch sequence (<= 3 touches per side, block not counted; serve first)
  * HS11 shirt numbers: share read, share on the official roster, libero rule violations
  * server consistency: the same HS11 server for consecutive HS11 serves within one service turn
  * cross-model agreement: contacts aligned by time (+-0.8 s) and team; same skill; same shirt when both read one
Usage: score_actions.py RALLIES_CSV ROSTER_JSON DIR_A DIR_B [--sheet OUT.md --url URL]
"""
import argparse
import collections
import csv
import glob
import json

ap = argparse.ArgumentParser()
ap.add_argument("rallies"); ap.add_argument("roster"); ap.add_argument("dirs", nargs="+")
ap.add_argument("--sheet"); ap.add_argument("--url")
a = ap.parse_args()
TEAM = {"us": "HS11", "them": "MOVE"}
truth = {int(r["rally"]): r for r in csv.DictReader(open(a.rallies)) if r["set"] == "1"}
roster = json.load(open(a.roster))["roster"]
numbers, liberos = set(roster["numbers"]), set(roster["liberos"])

runs = {}
for d in a.dirs:
    res = {}
    for f in glob.glob(f"{d}/r1_*.json"):
        j = json.load(open(f)); res[j["window"]["rally"]] = j
    runs[d.rstrip("/").split("actions_")[-1]] = res


def legal(contacts):
    side, n, bad = None, 0, 0
    for i, c in enumerate(contacts):
        if i == 0 and c["skill"] != "serve":
            bad += 1
        if c["skill"] == "block":
            side, n = c["team"], 0  # a block touch does not count; next touch is the 1st
            continue
        if c["team"] == side:
            n += 1
            if n > 3:
                bad += 1
        else:
            side, n = c["team"], 1
    return bad


for name, res in runs.items():
    c = collections.Counter(); cost = 0.0
    servers = {}
    for n, j in sorted(res.items()):
        r, g = truth[n], j["result"]; cost += j["meta"]["cost_usd"]
        cs = g.get("contacts") or []
        c["rallies"] += 1; c["contacts"] += len(cs)
        c["serve_ok"] += g.get("serving_team") == TEAM[r["serving"]]
        c["win_ok"] += g.get("winner") == TEAM[r["winner"]]
        c["illegal"] += legal(cs)
        for x in cs:
            if x["team"] == "HS11":
                c["hs11"] += 1
                if x.get("shirt") is not None:
                    c["hs11_read"] += 1
                    c["hs11_onroster"] += x["shirt"] in numbers
                    if x["shirt"] in liberos and x["skill"] in ("serve", "block") or (x["shirt"] in liberos and x["skill"] == "attack" and x.get("outcome") == "kill"):
                        c["libero_violation"] += 1
            elif x.get("shirt") is not None:
                c["move_read"] += 1
        sv = next((x for x in cs if x["skill"] == "serve"), None)
        if sv and sv["team"] == "HS11":
            servers[n] = sv.get("shirt")
        oc = g.get("hs11_on_court")
        c["lineup_given"] += bool(oc)
    print(f"\n== {name}: {c['rallies']} rallies, ${cost:.3f} (${cost/max(c['rallies'],1):.3f}/rally)")
    print(f"  serving {c['serve_ok']}/{c['rallies']}, winner {c['win_ok']}/{c['rallies']}, contacts {c['contacts']} "
          f"({c['contacts']/max(c['rallies'],1):.1f}/rally), illegal-sequence flags {c['illegal']}")
    print(f"  HS11 contacts {c['hs11']}: shirt read {c['hs11_read']} ({c['hs11_read']/max(c['hs11'],1):.0%}), on roster "
          f"{c['hs11_onroster']}/{c['hs11_read']}, libero rule violations {c['libero_violation']}; MOVE shirts read {c['move_read']}; "
          f"HS11 lineups given {c['lineup_given']}")
    print(f"  HS11 servers by rally: {servers}")

names = list(runs)
if len(names) == 2:
    A, B = runs[names[0]], runs[names[1]]
    m = collections.Counter()
    for n in sorted(set(A) & set(B)):
        ca, cb = A[n]["result"].get("contacts") or [], B[n]["result"].get("contacts") or []
        used = set()
        for x in ca:
            k = min((i for i, y in enumerate(cb) if i not in used and y["team"] == x["team"] and abs(y["t"] - x["t"]) <= 0.8),
                    key=lambda i: abs(cb[i]["t"] - x["t"]), default=None)
            if k is None:
                continue
            used.add(k); y = cb[k]; m["aligned"] += 1
            m["skill_same"] += x["skill"] == y["skill"]
            if x.get("shirt") is not None and y.get("shirt") is not None:
                m["both_shirt"] += 1; m["shirt_same"] += x["shirt"] == y["shirt"]
        m["a"] += len(ca); m["b"] += len(cb)
    print(f"\n== agreement {names[0]} vs {names[1]}: contacts {m['a']} vs {m['b']}; aligned {m['aligned']}; same skill "
          f"{m['skill_same']}/{m['aligned']}; both read a shirt {m['both_shirt']}, same shirt {m['shirt_same']}/{m['both_shirt']}")

if a.sheet:
    L = ["# 2017474 set 1 — player actions check (private)", "",
         "For each rally, open the link and mark each contact line: OK, or write the correction (team / skill / shirt / outcome).",
         "Times are seconds after the link start. Contacts a model missed: add them as a new line.", ""]
    first = runs[names[0]]
    for n in sorted(first):
        w = first[n]["window"]; t0 = int(w["start"])
        L.append(f"## Rally {n} — [{t0//60}:{t0%60:02d}]({a.url}&t={t0}s) — score after {truth[n]['score_us_after']}-{truth[n]['score_them_after']}")
        L.append("")
        L.append("| model | t | team | skill | shirt | outcome | your check |")
        L.append("|---|---|---|---|---|---|---|")
        for name in names:
            for x in runs[name].get(n, {}).get("result", {}).get("contacts") or []:
                L.append(f"| {name.replace('gemini-4-', '')} | {x['t']:.1f} | {x['team']} | {x['skill']} | {x.get('shirt') if x.get('shirt') is not None else ''} | {x.get('outcome')} | |")
        L.append("")
    open(a.sheet, "w").write("\n".join(L) + "\n")
    print("\nsheet written:", a.sheet)
