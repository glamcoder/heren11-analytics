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

def main():
    with concurrent.futures.ThreadPoolExecutor(max_workers=5) as pool:
        results = list(pool.map(fetch, FEEDS.items()))
    for folder in ("raw", "data"):
        pathlib.Path(folder).mkdir(exist_ok=True)
    for name, raw, parsed in results:
        pathlib.Path(f"raw/{name}.xml").write_bytes(raw)
        pathlib.Path(f"data/{name}.json").write_text(json.dumps(parsed, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    pathlib.Path("data/metadata.json").write_text(json.dumps({
        "retrieved_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "feeds": {name: {"source": parsed["source"], "item_count": parsed["item_count"]} for name, _, parsed in results}
    }, indent=2)+"\n", encoding="utf-8")

if __name__ == "__main__":
    main()
