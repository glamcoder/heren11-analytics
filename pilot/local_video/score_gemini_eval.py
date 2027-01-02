"""Score gemini_eval.py outputs against the verified score flow, with cost.

Usage: score_gemini_eval.py RALLIES_CSV SET N_RALLIES --standalone FILE.json [...] --judge DIR [...] --ledger L.jsonl
Truth: serving team and winner of each rally (scoreboard-backed score flow). End type has no ground
truth here; its agreement across models and with the current export is reported for information.
"""
import argparse
import collections
import csv
import glob
import json

ap = argparse.ArgumentParser()
ap.add_argument("rallies"); ap.add_argument("set"); ap.add_argument("n", type=int)
ap.add_argument("--standalone", nargs="*", default=[]); ap.add_argument("--judge", nargs="*", default=[])
ap.add_argument("--ledger")
a = ap.parse_args()
TEAM = {"us": "HS11", "them": "MOVE"}
gold = [r for r in csv.DictReader(open(a.rallies)) if r["set"] == a.set][:a.n]
bounds, prev = [], gold[0] and float(gold[0]["t_score_change"]) - 40
for r in gold:
    tc = float(r["t_score_change"]); bounds.append((prev, tc)); prev = tc
rows = []


def absolute_time(t, start, end):
    """Models answer in clip seconds, absolute video seconds, or mm:ss written as a number
    (1059.7 = 10:59.7). Pick the reading that falls inside the clip."""
    mmss = int(t // 100) * 60 + (t % 100) if t >= 100 and (t % 100) < 60 else None
    for cand in (start + t, t, (start + mmss) if mmss is not None else None, mmss):
        if cand is not None and start - 2 <= cand <= end + 2:
            return cand
    return start + t


def score(name, preds, cost, secs):
    """preds: {rally_no: prediction dict} with serving_team / winner / end_type."""
    c = collections.Counter()
    for r in gold:
        n = int(r["rally"]); p = preds.get(n)
        c["n"] += 1
        if not p:
            continue
        c["found"] += 1
        c["serve_ok"] += p.get("serving_team") == TEAM[r["serving"]]
        c["win_ok"] += p.get("winner") == TEAM[r["winner"]]
        c["serve_unknown"] += p.get("serving_team") not in ("HS11", "MOVE")
    rows.append((name, c, cost, secs, {n: p.get("end_type") for n, p in preds.items()}))


ledger = [json.loads(l) for l in open(a.ledger)] if a.ledger else []
for f in a.standalone:
    d = json.load(open(f)); m = d["meta"]
    preds = {}
    extra = 0
    by_score = {f"{r['score_us_after']}-{r['score_them_after']}": i for i, r in enumerate(gold)}
    for p in d["result"].get("rallies", []) if isinstance(d["result"], dict) else []:
        k = by_score.get(str(p.get("score_after") or "").replace(" ", ""))
        if k is None:
            t = absolute_time(float(p.get("serve_time_s") or p.get("end_time_s") or 0), m["start"], m["end"])
            k = next((i for i, (lo, hi) in enumerate(bounds) if lo - 1 < t <= hi), None)
        if k is None or int(gold[k]["rally"]) in preds:
            extra += 1; continue
        preds[int(gold[k]["rally"])] = p
    score(f"standalone {m['model']}", preds, m["cost_usd"], m["seconds"])
    rows[-1][1]["extra"] = extra
for dname in a.judge:
    preds, cost, secs, model = {}, 0.0, 0.0, None
    for f in glob.glob(f"{dname}/r{a.set}_*.json"):
        d = json.load(open(f)); preds[d["window"]["rally"]] = d["result"]
        cost += d["meta"]["cost_usd"]; secs += d["meta"]["seconds"]; model = d["meta"]["model"]
    score(f"judge {model} ({len(preds)} calls)", preds, cost, secs)

print(f"{'run':44s} found  serving  winner  cost    $/rally  time")
for name, c, cost, secs, _ in rows:
    n = c["n"]
    print(f"{name:44s} {c['found']:2d}/{n}  {c['serve_ok']:2d}/{n}    {c['win_ok']:2d}/{n}   ${cost:.3f}  ${cost/max(c['found'],1):.3f}   {secs:.0f}s"
          + (f"  extra={c['extra']}" if c.get("extra") else "") + (f"  serving_unknown={c['serve_unknown']}" if c['serve_unknown'] else ""))
export = {int(r["rally"]): r["outcome"] for r in gold}
print("\nend_type per rally (export outcome first):")
for r in gold:
    n = int(r["rally"])
    print(f"  R{n:2d} export={export[n]:12s} " + "  ".join(f"{name.split()[1][7:]}:{et.get(n)}" for name, _, _, _, et in rows))
if ledger:
    print(f"\nledger total ${sum(x['cost_usd'] for x in ledger):.3f} over {len(ledger)} requests")
