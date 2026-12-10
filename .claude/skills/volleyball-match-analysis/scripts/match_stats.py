#!/usr/bin/env python3
"""Turn the rally log (rallies.csv, schema in references/rally-log.md) into match statistics.

Example
  python3 -I match_stats.py analysis/<match>/rallies.csv > analysis/<match>/stats.md

Also checks the log for consistency (score progression, serve order) and prints warnings at
the top of the output: fix the log and re-run until there are none (or explain them).
"""
import csv
import sys
from collections import Counter, defaultdict

EARNED = {"ace", "kill", "block"}
ERRORS = {"serve_error", "attack_error", "ball_handling", "net_fault", "line_fault",
          "rotation_fault", "reception_error", "other_error"}
ALL = EARNED | ERRORS | {"unknown"}


def pct(a, b):
    return f"{100 * a / b:.0f}% ({a}/{b})" if b else "–"


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    with open(sys.argv[1], newline="") as f:
        rows = [r for r in csv.DictReader(f) if (r.get("set") or "").strip() and not r["set"].startswith("#")]
    if not rows:
        sys.exit("error: no rallies in log")

    warn = []
    by_set = defaultdict(list)
    for r in rows:
        for k in ("serving", "winner", "actor"):
            r[k] = (r.get(k) or "").strip().lower()
        r["outcome"] = (r.get("outcome") or "unknown").strip().lower()
        if r["outcome"] not in ALL:
            warn.append(f"set {r['set']} rally {r.get('rally')}: unknown outcome '{r['outcome']}'")
        if r["winner"] not in ("us", "them"):
            warn.append(f"set {r['set']} rally {r.get('rally')}: winner must be us/them")
        by_set[r["set"]].append(r)

    out = []
    tot = Counter()
    player = defaultdict(Counter)
    runs_all = []
    sets_won = Counter()
    clutch = Counter()
    our_err = Counter()
    our_err_player = defaultdict(Counter)
    opp_err = Counter()
    earned_us = Counter()
    earned_them = Counter()

    set_rows = []
    for s in sorted(by_set, key=lambda x: int(x) if x.isdigit() else x):
        rs = by_set[s]
        us = them = 0
        so_opp = so_won = bp_opp = bp_won = 0
        prev_winner = None
        run_team, run_len, run_start = None, 0, None
        best = {"us": (0, ""), "them": (0, "")}
        for r in rs:
            if prev_winner and r["serving"] and r["serving"] != prev_winner:
                warn.append(f"set {s} rally {r.get('rally')}: serving={r['serving']} but previous rally "
                            f"was won by {prev_winner} (winner of a rally serves next)")
            if r["serving"] == "them":
                so_opp += 1
                so_won += r["winner"] == "us"
            elif r["serving"] == "us":
                bp_opp += 1
                bp_won += r["winner"] == "us"
            before = f"{us}-{them}"
            # Tight finish: the rally starts with either team on 20+ (10+ in set 5)
            if max(us, them) >= (10 if s == "5" else 20):
                clutch[r["winner"]] += 1
            if r["winner"] == "us":
                us += 1
            elif r["winner"] == "them":
                them += 1
            su, st = (r.get("score_us") or "").strip(), (r.get("score_them") or "").strip()
            if su and st and (int(su), int(st)) != (us, them):
                warn.append(f"set {s} rally {r.get('rally')}: log says {su}-{st} after the rally, "
                            f"counting winners gives {us}-{them}")
            # Point sources
            o, actor, num = r["outcome"], r["actor"], (r.get("player") or "").strip()
            if o in EARNED:
                (earned_us if r["winner"] == "us" else earned_them)[o] += 1
                if r["winner"] == "us" and num:
                    player[num][o] += 1
            elif o in ERRORS:
                if actor == "us" or (not actor and r["winner"] == "them"):
                    our_err[o] += 1
                    if num:
                        player[num]["err:" + o] += 1
                        our_err_player[num][o] += 1
                else:
                    opp_err[o] += 1
            else:
                tot["unknown"] += 1
            # Tags like "200:+dig 243:-set"
            for tag in (r.get("tags") or "").split():
                if ":" in tag:
                    n, t = tag.split(":", 1)
                    if t[:1] in "+-":
                        player[n.strip()][("+" if t[0] == "+" else "-")] += 1
                        player[n.strip()][t] += 1
            # Runs
            if r["winner"] == run_team:
                run_len += 1
            else:
                if run_team and run_len > best[run_team][0]:
                    best[run_team] = (run_len, run_start)
                run_team, run_len, run_start = r["winner"], 1, before
            prev_winner = r["winner"]
        if run_team and run_len > best[run_team][0]:
            best[run_team] = (run_len, run_start)
        winner = "us" if us > them else "them"
        sets_won[winner] += 1
        set_rows.append((s, us, them, so_won, so_opp, bp_won, bp_opp, best))
        tot["so_won"] += so_won
        tot["so_opp"] += so_opp
        tot["bp_won"] += bp_won
        tot["bp_opp"] += bp_opp
        tot["rallies"] += len(rs)
        tot["us"] += us
        tot["them"] += them

    if warn:
        out.append("## ⚠ Log warnings (fix or explain)\n")
        out += [f"- {w}" for w in warn]
        out.append("")

    out.append(f"## Result: {sets_won['us']}-{sets_won['them']} in sets "
               f"(points {tot['us']}-{tot['them']}, {tot['rallies']} rallies logged)\n")
    out.append("| Set | Score (us-them) | Side-out % (they serve, we win) | Break-point % (we serve, we win) "
               "| Our longest run | Their longest run |")
    out.append("|---|---|---|---|---|---|")
    for s, us, them, sw, so, bw, bo, best in set_rows:
        def run(b):
            return f"{b[0]} (from {b[1]})" if b[0] else "–"
        out.append(f"| {s} | {us}-{them} | {pct(sw, so)} | {pct(bw, bo)} | {run(best['us'])} | {run(best['them'])} |")
    out.append(f"| **All** | **{tot['us']}-{tot['them']}** | **{pct(tot['so_won'], tot['so_opp'])}** | "
               f"**{pct(tot['bp_won'], tot['bp_opp'])}** | | |\n")

    gifted_us = sum(opp_err.values())
    gifted_them = sum(our_err.values())
    out.append("## Where the points came from\n")
    out.append("| | Us | Them |")
    out.append("|---|---|---|")
    for o in ("kill", "ace", "block"):
        out.append(f"| {o} | {earned_us[o]} | {earned_them[o]} |")
    out.append(f"| opponent errors (gifts) | {gifted_us} | {gifted_them} |")
    out.append(f"| unknown | {tot['unknown']} | |")
    out.append(f"| rallies won from 20+ (10+ in set 5) | {clutch['us']} | {clutch['them']} |\n")

    out.append("## Our errors by type\n")
    out.append("| Error | Count |")
    out.append("|---|---|")
    for o, c in our_err.most_common():
        out.append(f"| {o} | {c} |")
    out.append("")

    if player:
        out.append("## Player tally (from logged outcomes and tags)\n")
        out.append("| # | Kills | Aces | Blocks | Point errors | + tags | - tags | Net | Notable |")
        out.append("|---|---|---|---|---|---|---|---|---|")

        def net(c):
            pts = c["kill"] + c["ace"] + c["block"]
            errs = sum(v for k, v in c.items() if k.startswith("err:"))
            return pts - errs + c["+"] - c["-"], pts, errs

        for n, c in sorted(player.items(), key=lambda kv: -net(kv[1])[0]):
            score, pts, errs = net(c)
            notable = ", ".join(f"{k}×{v}" for k, v in c.most_common()
                                if k not in ("kill", "ace", "block", "+", "-") and v >= 2)[:80]
            out.append(f"| {n} | {c['kill']} | {c['ace']} | {c['block']} | {errs} | {c['+']} | {c['-']} | "
                       f"{score:+d} | {notable} |")
        out.append("\n_Net = points scored − point errors + positive tags − negative tags. A guide for the "
                   "MVP choice, not the decision itself._")
    print("\n".join(out))


if __name__ == "__main__":
    main()
