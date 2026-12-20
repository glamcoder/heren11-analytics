"""Deterministic league analytics. No network or LLM dependencies."""
import argparse
import datetime as dt
import hashlib
import json
import statistics
from pathlib import Path
from zoneinfo import ZoneInfo
from sync import write_json

TEAM = "Spaarnestad HS 11"
TZ = ZoneInfo("Europe/Amsterdam")
VERSION = "1.0"
def ratio(a,b):
    return round(a/b, 4) if b else None

def day(m):
    return dt.datetime.fromisoformat(m["date"]).astimezone(TZ).date()

def perspective(m,t):
    home = m["home"] == t
    a,b = ("home","away") if home else ("away","home")
    scores = [list(s if home else s[::-1]) for s in m.get("set_scores",[])]
    won,lost = m[a+"_sets"],m[b+"_sets"]
    valid = len(scores)==won+lost and sum(x>y for x,y in scores)==won and sum(x<y for x,y in scores)==lost
    return dict(date=m["date"],url=m["url"],opponent=m[b],home=home,won=won,lost=lost,
                points=won+int(won>lost and won+lost==4),result="W" if won>lost else "L",
                scores=scores if valid else None,
                rally_for=sum(x for x,y in scores) if valid else None,
                rally_against=sum(y for x,y in scores) if valid else None)

def aggregate(g):
    complete=[m for m in g if m["scores"] is not None]
    sw=sum(m["won"] for m in g); sl=sum(m["lost"] for m in g)
    rf=sum(m["rally_for"] for m in complete); ra=sum(m["rally_against"] for m in complete)
    margins=[x-y for m in complete for x,y in m["scores"]]
    return dict(played=len(g),wins=sum(m["result"]=="W" for m in g),losses=sum(m["result"]=="L" for m in g),
        points=sum(m["points"] for m in g),points_per_match=ratio(sum(m["points"] for m in g),len(g)),
        sets_won=sw,sets_lost=sl,set_diff=sw-sl,set_win_ratio=ratio(sw,sw+sl),
        rally_for=rf,rally_against=ra,rally_diff=rf-ra,rally_win_ratio=ratio(rf,rf+ra),
        rally_coverage=len(complete),set_margin_sd=round(statistics.pstdev(margins),3) if margins else None,
        heavy_set_losses=sum(x<=-10 for x in margins),recent_form=[m["result"] for m in g[-5:]][::-1])

def difficulty(opponent, head):
    # Transparent heuristic, not a probability. Neutral prior for missing evidence.
    def neutral(x): return .5 if x is None else x
    def ppm(x): return None if x is None else x/5
    def dominance(x): return None if x is None else max(0,min(1,.5+3*(x-.5)))
    components={"season":neutral(ppm(opponent["season"]["points_per_match"])),
                "form":neutral(ppm(opponent["last5"]["points_per_match"])),
                "rally":neutral(dominance(opponent["season"]["rally_win_ratio"])),
                "head_to_head":neutral(head["set_win_ratio"])}
    weights={"season":.4,"form":.25,"rally":.2,"head_to_head":.15}
    return {"score":round(1+9*sum(weights[k]*v for k,v in components.items()),2),
            "components":components,"weights":weights,"model":"heuristic-v1","head_to_head_matches":head["played"]}

def calculate(data, cutoff=None):
    names=sorted(r["team"] for r in data["standings"])
    games=sorted({m["url"]:m for m in data["results"] if m.get("home") in names and m.get("away") in names and "home_sets" in m and m["home_sets"]!=m["away_sets"] and (cutoff is None or day(m)<cutoff)}.values(),key=lambda m:(m["date"],m["url"]))
    teams={}
    for t in names:
        g=[perspective(m,t) for m in games if t in (m["home"],m["away"])]
        streak=0
        for m in reversed(g):
            if m["result"]!=g[-1]["result"]: break
            streak+=1
        teams[t]={"season":aggregate(g),"last3":aggregate(g[-3:]),"last5":aggregate(g[-5:]),
                  "home":aggregate([m for m in g if m["home"]]),"away":aggregate([m for m in g if not m["home"]]),
                  "streak":{"result":g[-1]["result"] if g else None,"length":streak},
                  "by_set":[{"number":i+1,"played":len(s),"wins":sum(x>y for x,y in s),"win_ratio":ratio(sum(x>y for x,y in s),len(s))} for i in range(5) for s in [[m["scores"][i] for m in g if m["scores"] and len(m["scores"])>i]]],
                  "deciding_sets":aggregate([m for m in g if m["won"]+m["lost"]==5]),"matches":g}
    ranking=sorted(names,key=lambda t:(-teams[t]["season"]["points"],-teams[t]["season"]["set_diff"],-teams[t]["season"]["rally_diff"],t))
    for i,t in enumerate(ranking,1): teams[t]["reconstructed_position"]=i
    ratings={}
    for t in names:
        if t==TEAM: continue
        head=aggregate([m for m in teams[t]["matches"] if m["opponent"]==TEAM])
        ratings[t]=difficulty(teams[t],head)
        ratings[t]["head_to_head"]=head
    return {"teams":teams,"reconstructed_ranking":ranking,"difficulty":ratings,"completed_matches":len(games)}

def build(data):
    current=calculate(data)
    current["official_standings"]=data["standings"]
    current["warnings"]=list(data.get("warnings",[]))
    for r in data["standings"]:
        s=current["teams"][r["team"]]["season"]
        for k in ("played","points","sets_won","sets_lost","rally_for","rally_against"):
            if s[k]!=r[k]: current["warnings"].append(f"{r['team']}: reconstructed {k} differs from official")
    current["fixtures"]=sorted(data["fixtures"],key=lambda m:m["date"])
    current["hs11_fixtures"]=sorted(data["hs11_fixtures"],key=lambda m:m["date"])
    return current

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--date",type=dt.date.fromisoformat,default=dt.datetime.now(TZ).date())
    p.add_argument("--all-weeks", action="store_true", help="reconstruct all weekly cutoffs")
    args=p.parse_args()
    source=Path("data/normalized.json")
    data=json.loads(source.read_text())
    root=Path("data/analytics")
    history=root/"history"/"2026-27"
    history.mkdir(parents=True,exist_ok=True)
    current=build(data)
    current.update(schema_version=VERSION,source_sha256=hashlib.sha256(source.read_bytes()).hexdigest())
    write_json(root/"current.json",current)
    monday=args.date-dt.timedelta(days=args.date.weekday())
    first=min(day(m) for m in data["results"] if "home_sets" in m)
    cutoff=first-dt.timedelta(days=first.weekday())+dt.timedelta(days=7)
    if not args.all_weeks:
        cutoff=max(cutoff,monday-dt.timedelta(days=7))
    previous=None
    while cutoff<=monday:
        snapshot=calculate(data,cutoff)
        snapshot.update(schema_version=VERSION,source_sha256=current["source_sha256"],cutoff_exclusive=cutoff.isoformat(),provenance="reconstructed from current result archive; tie order provisional")
        if previous:
            snapshot["weekly_changes"]={t:{"position_delta":previous["teams"][t]["reconstructed_position"]-v["reconstructed_position"],
                "points_delta":v["season"]["points"]-previous["teams"][t]["season"]["points"],
                "rally_diff_delta":v["season"]["rally_diff"]-previous["teams"][t]["season"]["rally_diff"]} for t,v in snapshot["teams"].items()}
            for t,v in snapshot["difficulty"].items(): v["delta"]=round(v["score"]-previous["difficulty"][t]["score"],2)
        y,w,_=cutoff.isocalendar()
        if args.all_weeks or cutoff == monday:
            write_json(history/f"{y}-W{w:02}.json",snapshot)
        previous=snapshot
        cutoff+=dt.timedelta(days=7)
    print("ANALYTICS_CHECK",json.dumps({"schema":VERSION,"matches":current["completed_matches"],"warnings":current["warnings"]},sort_keys=True))

if __name__=="__main__":
    main()
