import concurrent.futures
import datetime
import hashlib
import json
import pathlib
import os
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

FETCHED = []  # files whose content came from this run's fetches; listed in SYNC_FETCHED_MANIFEST

def record(path):
    path = pathlib.PurePath(path).as_posix()
    if path not in FETCHED:
        FETCHED.append(path)

def write_manifest():
    target = os.environ.get("SYNC_FETCHED_MANIFEST")
    if target:
        pathlib.Path(target).write_text("".join(p+"\n" for p in sorted(FETCHED)), encoding="utf-8")

def staging_dir():
    target = os.environ.get("SYNC_STAGING_DIR")
    if not target and os.environ.get("RUNNER_TEMP"):
        target = os.path.join(os.environ["RUNNER_TEMP"], "sync-staging")
    return pathlib.Path(target) if target else None

def stage(name, raw, url):
    """Keep every successfully fetched response outside the repo tree, before any validation."""
    folder = staging_dir()
    if folder is None:
        return
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{name}.xml").write_bytes(raw)
    meta = {"name": name, "source": url, "sha256": hashlib.sha256(raw).hexdigest(),
            "fetched_at": datetime.datetime.now(datetime.timezone.utc).isoformat()}
    (folder / f"{name}.meta.json").write_text(json.dumps(meta, indent=2, sort_keys=True)+"\n", encoding="utf-8")

def write_json(path, value):
    path = pathlib.Path(path)
    if path.exists():
        try:
            if json.loads(path.read_text(encoding="utf-8")) == value:
                return False
        except (ValueError, OSError):
            pass
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True)+"\n", encoding="utf-8")
    return True

def rss_semantic(raw):
    root = ET.fromstring(raw)
    channel = root.find("channel")
    for child in list(channel):
        if child.tag == "lastBuildDate":
            channel.remove(child)
    return ET.canonicalize(ET.tostring(root, encoding="unicode"), strip_text=True)

def diagnostic(label, value):
    line = label + " " + json.dumps(value, sort_keys=True)
    print(line, flush=True)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as out:
            out.write("\n```\n"+line+"\n```\n")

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
    stage(name, raw, url)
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
            write_json(folder / filename, data)
            record(folder / filename)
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
    diagnostic("OVERLAY_CHECK", status)
    write_overlay_status(folder, status["attempted_at"], status["errors"])
    keep = staging_dir()
    if keep is not None:
        keep.mkdir(parents=True, exist_ok=True)
        (keep / "overlay-status.json").write_text(json.dumps({"attempted_at": status["attempted_at"], "errors": status["errors"]}, sort_keys=True)+"\n", encoding="utf-8")

def write_overlay_status(folder, attempted_at, errors):
    """Coverage is generated from the files present in the tree, so it is recomputed, never restored."""
    folder = pathlib.Path(folder)
    cached = sorted(p.stem[5:] for p in folder.glob("game-*.json"))
    catalogue = json.loads((folder/"games.json").read_text()) if (folder/"games.json").exists() else {}
    rows = catalogue if isinstance(catalogue,list) else catalogue.get("games",[])
    listed = [str(r["id"]) for r in rows if isinstance(r,dict) and "id" in r]
    write_json(folder/"status.json", {"attempted_at":attempted_at,"errors":errors,"source":OVERLAY,"listed_ids":listed,"archived_ids":cached,"missing_ids":[i for i in listed if i not in cached]})

def overlay_coverage_only(folder="data/overlay", status_from=None):
    folder = pathlib.Path(folder)
    source = pathlib.Path(status_from) if status_from else folder/"status.json"
    saved = json.loads(source.read_text()) if source.exists() else {}
    write_overlay_status(folder, saved.get("attempted_at"), saved.get("errors", {}))

def main():
    # Submit every feed and let all finish before raising: Executor.map would cancel
    # feeds not yet started once an earlier one fails, so their staging would be lost.
    with concurrent.futures.ThreadPoolExecutor(max_workers=len(FEEDS)) as pool:
        futures = [pool.submit(fetch, item) for item in FEEDS.items()]
    results = [f.result() for f in futures]
    normalized = normalize(results)
    for folder in ("raw", "data"):
        pathlib.Path(folder).mkdir(exist_ok=True)
    changed = False
    for name, raw, parsed in results:
        raw_path = pathlib.Path(f"raw/{name}.xml")
        json_path = pathlib.Path(f"data/{name}.json")
        record(raw_path)
        record(json_path)
        if not raw_path.exists() or rss_semantic(raw_path.read_bytes()) != rss_semantic(raw):
            raw_path.write_bytes(raw)
            changed = True
        # Keep parsed JSON consistent with the archived raw snapshot.
        parsed["rss"] = node(ET.fromstring(raw_path.read_bytes()))
        changed = write_json(json_path, parsed) or changed
    changed = write_json("data/normalized.json", normalized) or changed
    record("data/normalized.json")
    record("data/metadata.json")
    meta_path = pathlib.Path("data/metadata.json")
    old = json.loads(meta_path.read_text()) if meta_path.exists() else {}
    now = datetime.datetime.now(datetime.timezone.utc).isoformat()
    feeds = {name: {"source": parsed["source"], "item_count": parsed["item_count"]} for name, _, parsed in results}
    write_json(meta_path, {"last_changed_at": now if changed or old.get("feeds") != feeds else old.get("last_changed_at",old.get("retrieved_at",now)), "feeds":feeds})
    diagnostic("NEVOBO_CHECK", {"checked_at":now,"feeds":feeds,"changed":changed})

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--overlay-coverage-only", action="store_true",
                        help="recompute data/overlay/status.json coverage from the tree (no network)")
    parser.add_argument("--status-from", help="JSON with this run's attempted_at and errors to preserve")
    args = parser.parse_args()
    if args.overlay_coverage_only:
        overlay_coverage_only(status_from=args.status_from)
    else:
        main()
        sync_overlay()
        write_manifest()
