import concurrent.futures
import datetime
import json
import pathlib
import urllib.request
import xml.etree.ElementTree as ET

BASE = "https://api.nevobo.nl/export/"
POOL = "poule/regio-west/competitie-seniorencompetitie-1/regio-west-h2c-12/"
TEAM = "team/CLK5C5A/heren/11/"
FEEDS = {
    "standings": POOL + "stand.rss",
    "results": POOL + "resultaten.rss",
    "fixtures": POOL + "programma.rss",
    "hs11-results": TEAM + "resultaten.rss",
    "hs11-fixtures": TEAM + "programma.rss",
}

def node(e):
    return {"tag": e.tag, "attributes": e.attrib, "text": e.text,
            "tail": e.tail, "children": [node(c) for c in e]}

def fetch(pair):
    name, path = pair
    url = BASE + path
    req = urllib.request.Request(url, headers={"User-Agent": "NevoboCompetitionSync/1.0", "Accept": "application/rss+xml, application/xml, text/xml"})
    with urllib.request.urlopen(req, timeout=30) as r:
        raw = r.read(10_000_001)
    if len(raw) > 10_000_000:
        raise ValueError(f"{name}: response too large")
    root = ET.fromstring(raw)
    channel = root.find("channel")
    if root.tag != "rss" or channel is None:
        raise ValueError(f"{name}: not RSS")
    items = channel.findall("item")
    if name == "standings" and not items:
        raise ValueError("Empty standings")
    print(f"{name}: {len(items)} items", flush=True)
    return name, raw, {"source": url, "item_count": len(items), "rss": node(root)}

import re
from email.utils import parsedate_to_datetime

def normalize(results):
    feeds = {name: ET.fromstring(raw).find("channel") for name, raw, _ in results}
    ns = "{https://www.nevobo.nl/competitie/}"
    standings = []
    for r in feeds["standings"].findall(ns+"ranking"):
        row = {"team": r.findtext(ns+"team")}
        for key, tag in {"position":"nummer","played":"wedstrijden","points":"punten","sets_won":"setsvoor","sets_lost":"setstegen","rally_for":"puntenvoor","rally_against":"puntentegen"}.items():
            row[key] = int(r.findtext(ns+tag))
        row["set_diff"] = row["sets_won"]-row["sets_lost"]
        row["rally_diff"] = row["rally_for"]-row["rally_against"]
        row["points_per_match"] = round(row["points"]/row["played"],3) if row["played"] else None
        standings.append(row)
    if not standings:
        raise ValueError("No structured standings")
    def matches(name):
        out = []
        for i in feeds[name].findall("item"):
            title = i.findtext("title") or ""
            desc = i.findtext("description") or ""
            row = {"title":title,"description":desc,"url":i.findtext("link"),"date":parsedate_to_datetime(i.findtext("pubDate")).isoformat(),"status":i.findtext("{https://www.api.nevobo.nl/rss/}status")}
            m = re.fullmatch(r"(.+?) - (.+?), Uitslag: (\d+)-(\d+)",title)
            if m:
                row.update(home=m[1],away=m[2],home_sets=int(m[3]),away_sets=int(m[4]))
                s = re.search(r"Setstanden:\s*(.*)",desc)
                scores = [[int(a),int(b)] for a,b in re.findall(r"(\d+)-(\d+)",s[1])] if s else []
                row["set_scores"] = scores
                if scores and len(scores)==row["home_sets"]+row["away_sets"]:
                    row["home_rally"] = sum(a for a,b in scores)
                    row["away_rally"] = sum(b for a,b in scores)
            else:
                m = re.fullmatch(r".+?:\s+(.+?) - (.+)",title)
                if m:
                    row.update(home=m[1],away=m[2])
                if "Speellocatie:" in desc:
                    row["venue"] = desc.split("Speellocatie:",1)[1].strip()
            out.append(row)
        return out
    played = matches("results")
    warnings = []
    for row in standings:
        team = row["team"]
        games = [m for m in played if team in (m.get("home"),m.get("away")) and "home_sets" in m]
        games.sort(key=lambda m:m["date"],reverse=True)
        form = ["W" if (m["home_sets"]>m["away_sets"]) == (m["home"]==team) else "L" for m in games if m["home_sets"]!=m["away_sets"]]
        row.update(wins=form.count("W"),losses=form.count("L"),recent_form=form[:5],result_coverage=len(form))
        if len(form)!=row["played"]:
            warnings.append(team+": result coverage differs from standings")
    for a,b in [("sets_won","sets_lost"),("rally_for","rally_against")]:
        if sum(r[a] for r in standings)!=sum(r[b] for r in standings):
            warnings.append("Official standings totals differ: "+a+" vs "+b)
    return {"standings":standings,"results":played,"fixtures":matches("fixtures"),"hs11_results":matches("hs11-results"),"hs11_fixtures":matches("hs11-fixtures"),"warnings":warnings}

OVERLAY = "https://heren14-overlay.smith3v.com/api/v1/"
def sync_overlay():
    from urllib.parse import quote
    folder = pathlib.Path("data/overlay")
    folder.mkdir(parents=True, exist_ok=True)
    status = {"attempted_at": datetime.datetime.now(datetime.timezone.utc).isoformat(), "source": OVERLAY, "errors": {}, "logs": {}}
    def get(endpoint, filename):
        try:
            req = urllib.request.Request(OVERLAY + endpoint, headers={"Accept":"application/json","User-Agent":"NevoboCompetitionSync/1.0"})
            with urllib.request.urlopen(req, timeout=15) as response:
                raw = response.read(10_000_001)
            if len(raw)>10_000_000:
                raise ValueError("Response too large")
            data = json.loads(raw)
            (folder / filename).write_text(json.dumps(data,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
            return data
        except Exception as e:
            status["errors"][endpoint] = str(e)
            return None
    games = get("games","games.json")
    latest = get("games/latest/log","latest.json")
    status["games_ok"] = games is not None
    status["latest_ok"] = latest is not None
    rows = games if isinstance(games,list) else next((games[k] for k in ("games","data","items","results") if isinstance(games,dict) and isinstance(games.get(k),list)),None)
    if games is not None and rows is None:
        status["errors"]["schema"] = "Unrecognized games list; inspect games.json"
    ids = []
    for row in rows or []:
        if isinstance(row,dict):
            value = row.get("id",row.get("game_id",row.get("gameId")))
            if isinstance(value,(str,int)) and re.fullmatch(r"[A-Za-z0-9_-]{1,128}",str(value)):
                ids.append(str(value))
    status["listed_ids"] = list(dict.fromkeys(ids))
    # Refresh recent games; backfill older games without cached logs.
    pending = [i for n,i in enumerate(status["listed_ids"]) if n<3 or not (folder / ("game-"+i+".json")).exists()][:12]
    for i in pending:
        status["logs"][i] = get("games/"+quote(i,safe="")+"/log","game-"+i+".json") is not None
    (folder/"status.json").write_text(json.dumps(status,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print("Overlay sync:",status,flush=True)

def main():
    with concurrent.futures.ThreadPoolExecutor(max_workers=5) as pool:
        results = list(pool.map(fetch, FEEDS.items()))
    normalized = normalize(results)
    for folder in ("raw", "data"):
        pathlib.Path(folder).mkdir(exist_ok=True)
    for name, raw, parsed in results:
        pathlib.Path(f"raw/{name}.xml").write_bytes(raw)
        pathlib.Path(f"data/{name}.json").write_text(json.dumps(parsed, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    pathlib.Path("data/normalized.json").write_text(json.dumps(normalized, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    pathlib.Path("data/metadata.json").write_text(json.dumps({
        "retrieved_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "feeds": {name: {"source": parsed["source"], "item_count": parsed["item_count"]} for name, _, parsed in results}
    }, indent=2)+"\n", encoding="utf-8")

if __name__ == "__main__":
    main()
    sync_overlay()
