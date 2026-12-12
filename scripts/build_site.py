"""Publish only completed, hash-verified HTML reports. Standard library only."""
import argparse
import datetime as dt
import hashlib
import html
import json
import re
import shutil
from pathlib import Path

TEAM = "Spaarnestad HS 11"
def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

ARCHIVE_FILES=("report.html","report.md","metrics.json")

def verify_hashes(folder,meta,label=""):
    for name in ARCHIVE_FILES:
        p=folder/name
        if not p.is_file() or digest(p)!=meta["sha256"][name]:
            raise ValueError(f"Missing or changed archived {label}source: {p}")

def verify_week(folder,meta):
    """Enforce the weekly archive invariants; return the parsed metrics.json."""
    if meta["week"]!=folder.name:
        raise ValueError(f"Week mismatch: {folder}")
    verify_hashes(folder,meta)
    metrics=json.loads((folder/"metrics.json").read_text())
    if metrics["source_revision"]!=meta["source_revision"]:
        raise ValueError(f"Source mismatch: {folder}")
    y,w=map(int,folder.name.split("-W"))
    if metrics["cutoff_exclusive"]!=dt.date.fromisocalendar(y,w,1).isoformat():
        raise ValueError(f"Cutoff mismatch: {folder}")
    return metrics

def player_analysis_digest(extension):
    raw = json.dumps(extension, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()

def verify_match(folder,meta):
    """Enforce the match-review archive invariants; return the parsed metrics.json."""
    metrics=json.loads((folder/"metrics.json").read_text())
    if meta["match_id"]!=folder.name or metrics["match_id"]!=folder.name or metrics["season"]!=folder.parent.name:
        raise ValueError(f"Match identity mismatch: {folder}")
    if metrics["source_revision"]!=meta["source_revision"] or metrics["recording_sha256"]!=meta["recording_sha256"]:
        raise ValueError(f"Match source mismatch: {folder}")
    scope = "team_only"
    if "player_analysis" in metrics:
        scope = "team_and_hs11_players"
        # Finalization reproduces these exact outputs. An archived edition must
        # remain readable after a calculator or the current recording changes.
        analysis = metrics["player_analysis"]
        if meta.get("player_analysis_sha256") != player_analysis_digest(analysis):
            raise ValueError(f"Player analysis differs from the finalized digest: {folder}")
        players, rotations = analysis["players"], analysis["rotations"]
        flags = metrics["analytical_eligibility"]
        if (set(analysis) != {"players", "rotations", "calculator_sha256", "evidence_directory", "evidence_revision"}
                or players["match_id"] != folder.name or rotations["match_id"] != folder.name
                or players["season"] != folder.parent.name or players["team"] != TEAM
                or players.get("scope") != "private_scored_rally_observed_sample"
                or flags.get("score_flow") is not True
                or any(type(flags.get(k)) is not bool for k in ("technical_observations", "season_rate_aggregation"))
                or type(players["performance_allowed"]) is not bool
                or (players["performance_allowed"] and not flags["technical_observations"])
                or rotations["eligibility"]["rates_allowed"] is not flags["season_rate_aggregation"]
                or any(metrics["recording_sha256"].get(k) != players["source_sha256"][k]
                       for k in ("manifest.json", "rallies.csv"))
                or rotations["inputs"]["rallies_sha256"] != players["source_sha256"]["rallies.csv"]
                or rotations["inputs"]["match_json_sha256"] != players["source_sha256"]["match.json"]):
            raise ValueError(f"Mismatch in finalized player evidence identity or eligibility: {folder}")
    elif "player_analysis_sha256" in meta:
        raise ValueError(f"Unexpected player analysis digest for team-only archive: {folder}")
    if meta.get("publication_scope") != scope:
        raise ValueError(f"Unsupported publication scope: {folder}")
    verify_hashes(folder,meta,"match ")
    dt.date.fromisoformat(metrics["match_date"])
    score=metrics["official_result"]
    if not isinstance(score,list) or len(score)!=2 or any(type(x) is not int or x<0 for x in score):
        raise ValueError(f"Invalid match score: {folder}")
    return metrics

def collect(root):
    reports=[]
    for folder in sorted(root.glob("*/*")):
        if not folder.is_dir() or not re.fullmatch(r"\d{4}-\d{2}",folder.parent.name) or not re.fullmatch(r"\d{4}-W\d{2}",folder.name):
            continue
        if not (folder/"metadata.json").is_file():
            print("Skipping incomplete archive:",folder)
            continue
        meta=json.loads((folder/"metadata.json").read_text())
        metrics=verify_week(folder,meta)
        y,w=map(int,folder.name.split("-W"))
        monday=dt.date.fromisocalendar(y,w,1)
        team=metrics["teams"][TEAM]
        reports.append(dict(season=folder.parent.name,week=folder.name,monday=monday,
            folder=folder,edition=meta.get("edition","original"),position=team["reconstructed_position"],points=team["season"]["points"],
            ppm=team["season"]["points_per_match"]))
    return sorted(reports,key=lambda r:r["monday"],reverse=True)

def collect_matches(root):
    reviews=[]
    for folder in sorted(root.glob("*/*")):
        if not folder.is_dir() or not re.fullmatch(r"\d{4}-\d{2}",folder.parent.name) or not re.fullmatch(r"\d+",folder.name):
            continue
        if not (folder/"metadata.json").is_file():
            print("Skipping incomplete match review:",folder)
            continue
        meta=json.loads((folder/"metadata.json").read_text())
        metrics=verify_match(folder,meta)
        date=dt.date.fromisoformat(metrics["match_date"])
        score=metrics["official_result"]
        reviews.append(dict(folder=folder,season=folder.parent.name,match_id=folder.name,date=date,
            opponent=metrics["opponent"],score=score,home=metrics["home"],logged=metrics["logged_rallies"],
            expected=metrics["expected_rallies"],restricted=not metrics["analytical_eligibility"]["season_rate_aggregation"]))
    return sorted(reviews,key=lambda r:(r["date"],r["match_id"]),reverse=True)

def native_layout(raw):
    """Reports declaring <meta name="hs11-layout" content="responsive"> opt out of the legacy override layer."""
    return bool(re.search(r'<meta\b[^>]*name=["\']hs11-layout["\'][^>]*content=["\']responsive["\']',raw,re.I))

def report_language(raw):
    """"bilingual" for <meta name="hs11-i18n" content="en ru"> (the report kit's toggle page), otherwise "en".
    A page that is only <html lang="ru"> (even with a hand-authored toggle) gets the English navigation, explicitly lang="en"."""
    m=re.search(r'<meta\b[^>]*name=["\']hs11-i18n["\'][^>]*content=["\']([^"\']*)["\']',raw,re.I)
    if m and {"en","ru"}<=set(m.group(1).lower().split()):
        return "bilingual"
    return "en"

NAV_TEXT={ # key -> (English, Russian)
    "label":("Report navigation","Навигация по отчёту"),
    "archive":("← Archive","← Архив"),
    "matches":("Match reviews","Разборы матчей"),
    "weekly":("Weekly reports","Недельные отчёты"),
    "related":("Related match reviews","Связанные разборы матчей"),
    "later":("Later recording analysis:","Позднее — анализ по записи:"),
    "review":("{} review","Разбор: {}"),
}

def report_nav(mode,related=()):
    """Injected navigation. Every other page keeps the English labels, always tagged lang="en" so they never inherit the
    page language; bilingual pages get paired spans and aria-labels that follow the page's own EN/RU toggle."""
    e=html.escape
    def text(key,name=""):
        en,ru=NAV_TEXT[key]; en,ru=e(en.format(name) if name else en),e(ru.format(name) if name else ru)
        if mode=="bilingual":
            return f'<span lang="en" data-lang="en">{en}</span><span lang="ru" data-lang="ru">{ru}</span>'
        return en
    def nav(key,body):
        en,ru=NAV_TEXT[key]
        if mode=="bilingual":
            return f'<nav class="hs11-web-nav" aria-label="{e(en)} / {e(ru)}" data-i18n-label-en="{e(en)}" data-i18n-label-ru="{e(ru)}">{body}</nav>'
        return f'<nav class="hs11-web-nav" lang="en" aria-label="{e(en)}">{body}</nav>'
    out=nav("label",f'<a href="../../../index.html">{text("archive")}</a><a href="../../../index.html#match-reviews">{text("matches")}</a><a href="../../../index.html#weekly-reports">{text("weekly")}</a>')
    if related:
        links="".join(f'<a href="{e(href)}">{text("review",name)}</a>' for href,name in related)
        out+=nav("related",f'<span>{text("later")}</span>{links}')
    return out

def web_edition(source, dest, nav):
    # Archive bytes are verified before this presentation-only transformation. nav is a string or a callable(mode).
    raw=source.read_text(encoding="utf-8")
    if callable(nav):
        nav=nav(report_language(raw))
    viewport='<meta name="viewport" content="width=device-width, initial-scale=1">'
    if native_layout(raw):
        # Responsive-native reports keep their own layout; only the site navigation is styled.
        extra='<link rel="stylesheet" href="../../../report-nav.css" media="screen">'
    else:
        extra='<link rel="stylesheet" href="../../../report-screen.css" media="screen"><script src="../../../report-screen.js" defer></script>'
    if not re.search(r'<meta\b[^>]*name=["\']viewport["\']',raw,re.I):
        extra=viewport+extra
    if re.search(r'</head\s*>',raw,re.I):
        raw=re.sub(r'</head\s*>',lambda m:extra+m.group(),raw,count=1,flags=re.I)
    else:
        raw=re.sub(r'<body\b',lambda m:extra+m.group(),raw,count=1,flags=re.I)
    raw=re.sub(r'<body\b[^>]*>',lambda m:m.group()+nav,raw,count=1,flags=re.I)
    dest.write_text(raw,encoding="utf-8")

def build(root,output,assets,match_root=Path("match-reviews")):
    reports=collect(root)
    reviews=collect_matches(match_root)
    if output.exists():
        raise ValueError("Output directory must not already exist")
    output.mkdir(parents=True)
    shutil.copyfile(assets/"style.css",output/"style.css")
    if (assets/"archive.js").is_file():
        shutil.copyfile(assets/"archive.js",output/"archive.js")
    for name in ("report-screen.css","report-screen.js","report-nav.css"):
        if (assets/name).is_file(): shutil.copyfile(assets/name,output/name)
    (output/".nojekyll").touch()
    e=html.escape
    def link(r):
        return f"reports/{r['season']}/{r['week']}/report.html"
    def date(r):
        start=r["monday"]; end=start+dt.timedelta(days=6)
        return f"{start:%d %b %Y} – {end:%d %b %Y}"
    def edition(r):
        return {"reconstructed":"Reconstructed","revised":"Revised"}.get(r["edition"],"Original")
    def metrics(r):
        ppm=r["ppm"]
        return f'<div class="metrics"><div><strong>{e(str(r["position"]))}</strong><span>Position</span></div><div><strong>{e(str(r["points"]))}</strong><span>Points</span></div><div><strong>{ppm:.2f}</strong><span>Points / match</span></div></div>' if ppm is not None else ""
    def fixture(r):
        # Home team first, as on the official result; HS11's sets are r["score"][0].
        a,b=r["score"]
        return f'HS11 {e(str(a))}–{e(str(b))} {e(r["opponent"])}' if r["home"] else f'{e(r["opponent"])} {e(str(b))}–{e(str(a))} HS11'
    latest_match = f'../../../matches/{reviews[0]["season"]}/{reviews[0]["match_id"]}/report.html' if reviews else None
    for r in reports:
        dest=output/link(r)
        dest.parent.mkdir(parents=True,exist_ok=True)
        related=[m for m in reviews if m["season"]==r["season"] and m["date"]<r["monday"] and m["date"]>=r["monday"]-dt.timedelta(days=7)]
        rel=[(f'../../../matches/{m["season"]}/{m["match_id"]}/report.html',m["opponent"]) for m in related]
        web_edition(r["folder"]/"report.html",dest,lambda mode:report_nav(mode,rel))
    def match_link(r):
        return f"matches/{r['season']}/{r['match_id']}/report.html"
    for r in reviews:
        dest=output/match_link(r)
        dest.parent.mkdir(parents=True,exist_ok=True)
        web_edition(r["folder"]/"report.html",dest,report_nav)
    content=[]
    if reviews:
        r=reviews[0]
        content.append(f'<section class="hero latest-match"><p class="eyebrow">LATEST MATCH REVIEW · {r["date"]:%d %b %Y}</p><h2>{fixture(r)}</h2><p>{e(str(r["logged"]))}/{e(str(r["expected"]))} validated rallies · {"Restricted evidence" if r["restricted"] else "Observed performance"}</p><a class="read" href="{match_link(r)}">Read match analysis &rarr;</a></section>')
    if reports:
        r=reports[0]
        content.append(f'<section class="hero"><p class="eyebrow">LATEST INTELLIGENCE · {e(r["week"])} · {edition(r)}</p><h2>{e(date(r))}</h2>{metrics(r)}<a class="read" href="{link(r)}">Read latest report &rarr;</a></section>')
    else:
        content.append("<section class='empty'>No completed reports yet.</section>")
    content.append('<section id="match-reviews" class="archive-section"><h2>Post-match analysis</h2><p class="sub">Recording-backed reviews, tactical findings and improvement priorities.</p><div class="archive">')
    if not reviews:
        content.append('<p class="empty">No completed recording reviews yet.</p>')
    for r in reviews:
        venue="Home" if r["home"] else "Away"
        status="Restricted evidence" if r["restricted"] else "Observed performance"
        content.append(f'<a class="entry" data-kind="match" data-season="{e(r["season"])}" data-result="{"win" if r["score"][0]>r["score"][1] else "loss"}" data-scope="{"restricted" if r["restricted"] else "eligible"}" href="{match_link(r)}"><div><strong>{fixture(r)}</strong><span>{r["date"]:%d %b %Y} · {venue} · {e(str(r["logged"]))}/{e(str(r["expected"]))} rallies · {status}</span></div><span class="arrow" aria-hidden="true">&rarr;</span></a>')
    content.append("</div></section>")
    content.append('<div id="weekly-reports"></div>')
    for season in sorted({r["season"] for r in reports},reverse=True):
        content.append(f'<section class="archive-section" id="weekly-{e(season)}"><h2>Weekly reports · Season {e(season.replace("-","/"))}</h2><div class="archive">')
        for r in reports:
            if r["season"]==season:
                content.append(f'<a class="entry" data-kind="weekly" data-season="{e(r["season"])}" href="{link(r)}"><div><strong>Week {e(r["week"].split("-W")[1])} · Championship intelligence</strong><span>{e(date(r))} · {edition(r)}</span></div><span class="arrow" aria-hidden="true">&rarr;</span></a>')
        content.append("</div></section>")
    filters='''<nav class="jump" aria-label="Archive sections"><a href="#match-reviews">Match reviews</a><a href="#weekly-reports">Weekly reports</a></nav><section id="filters" class="filter-panel" hidden><label for="archive-search">Search reports</label><input id="archive-search" type="search" placeholder="Opponent, date or week"><div class="filter-grid"><label>Type<select id="archive-kind"><option value="">All reports</option><option value="match">Match reviews</option><option value="weekly">Weekly reports</option></select></label><label>Match result<select id="archive-result"><option value="">Any result</option><option value="win">Wins</option><option value="loss">Losses</option></select></label><label>Evidence<select id="archive-scope"><option value="">All evidence</option><option value="eligible">Performance eligible</option><option value="restricted">Restricted</option></select></label></div><div class="filter-bottom"><output id="archive-count" aria-live="polite"></output><button type="button" id="archive-reset">Clear filters</button></div></section>'''
    page='''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><meta name="robots" content="noindex,nofollow"><title>HS11 Championship Intelligence</title><link rel="stylesheet" href="style.css"><script src="archive.js" defer></script></head><body><main><header><div class="mark">S11</div><div><p class="eyebrow">SPAARNESTAD HS11 · REGIO WEST</p><h1>Championship intelligence</h1><p class="sub">Weekly intelligence, post-match analysis and match briefings.</p></div></header>'''+"".join(content[:1])+filters+"".join(content[1:])+'''<footer>Weekly report archive · HTML editions · Positions reflect each archived snapshot.</footer></main></body></html>'''
    (output/"index.html").write_text(page,encoding="utf-8")
    (output/"robots.txt").write_text("User-agent: *\nDisallow: /\n",encoding="utf-8")
    print(f"PAGES_BUILD: {len(reports)} verified weekly reports, {len(reviews)} verified match reviews")
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--reports",type=Path,default=Path("reports"))
    p.add_argument("--output",type=Path,default=Path("_site"))
    p.add_argument("--assets",type=Path,default=Path("site"))
    p.add_argument("--match-reviews",type=Path,default=Path("match-reviews"))
    a=p.parse_args();build(a.reports,a.output,a.assets,a.match_reviews)
