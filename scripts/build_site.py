"""Publish only completed HTML reports. Standard library only."""
import argparse
import datetime as dt
import hashlib
import html
import json
import re
import shutil
from pathlib import Path

TEAM = "Spaarnestad HS 11"
ARCHIVE_FILES = ("report.html", "metrics.json")

def verify_files(folder, label=""):
    for name in ARCHIVE_FILES:
        p = folder / name
        if p.is_symlink() or not p.is_file():
            raise ValueError(f"Missing archived {label}source: {p}")

def verify_week(folder, meta):
    """Enforce the weekly archive invariants; return the parsed metrics.json."""
    if meta["week"] != folder.name:
        raise ValueError(f"Week mismatch: {folder}")
    verify_files(folder)
    metrics = json.loads((folder / "metrics.json").read_text())
    if metrics["source_revision"] != meta["source_revision"]:
        raise ValueError(f"Source mismatch: {folder}")
    y, w = map(int, folder.name.split("-W"))
    if metrics["cutoff_exclusive"] != dt.date.fromisocalendar(y, w, 1).isoformat():
        raise ValueError(f"Cutoff mismatch: {folder}")
    return metrics

def verify_match(folder, meta):
    """Enforce the match-review archive invariants; return the parsed metrics.json."""
    metrics = json.loads((folder / "metrics.json").read_text())
    if meta["match_id"] != folder.name or metrics["match_id"] != folder.name or metrics["season"] != folder.parent.name:
        raise ValueError(f"Match identity mismatch: {folder}")
    if metrics["source_revision"] != meta["source_revision"] or metrics["recording_sha256"] != meta["recording_sha256"]:
        raise ValueError(f"Match source mismatch: {folder}")
    scope = "team_only"
    if "player_analysis" in metrics:
        scope = "team_and_hs11_players"
        analysis = metrics["player_analysis"]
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
            raise ValueError(f"Mismatch in player evidence identity or eligibility: {folder}")
    if meta.get("publication_scope") != scope:
        raise ValueError(f"Unsupported publication scope: {folder}")
    verify_files(folder, "match ")
    dt.date.fromisoformat(metrics["match_date"])
    score = metrics["official_result"]
    if not isinstance(score, list) or len(score) != 2 or any(type(x) is not int or x < 0 for x in score):
        raise ValueError(f"Invalid match score: {folder}")
    return metrics

def _clean_text(fragment):
    text = re.sub(r"<[^>]+>", " ", fragment)
    return re.sub(r"\s+", " ", html.unescape(text)).strip()


def extract_lede(folder):
    """Extract optional (en, ru) hero lede strings from an archived report.html."""
    path = folder / "report.html"
    if not path.is_file():
        return "", ""
    raw = path.read_text(encoding="utf-8", errors="replace")
    m = re.search(r'<p\b[^>]*class=["\'][^"\']*\blede\b[^"\']*["\'][^>]*>(.*?)</p>', raw, re.I | re.S)
    if not m:
        return "", ""
    inner = m.group(1)
    en_m = re.search(r'<span\b[^>]*data-lang=["\']en["\'][^>]*>(.*?)</span>', inner, re.I | re.S)
    ru_m = re.search(r'<span\b[^>]*data-lang=["\']ru["\'][^>]*>(.*?)</span>', inner, re.I | re.S)
    if en_m or ru_m:
        en_txt = _clean_text(en_m.group(1)) if en_m else ""
        ru_txt = _clean_text(ru_m.group(1)) if ru_m else en_txt
        return en_txt or ru_txt, ru_txt or en_txt
    plain = _clean_text(inner)
    return plain, plain


def nevobo_points(hs11_sets, opp_sets):
    """Official Nevobo league points awarded to HS11 for a set score."""
    return {(4, 0): 5, (3, 1): 4, (3, 2): 3, (2, 3): 2, (1, 3): 1, (0, 4): 0}.get((hs11_sets, opp_sets))


def standings_neighborhood(metrics, next_opp=None):
    """Return a compact standings slice centered on TEAM (and including next_opp if nearby), or []."""
    rows = []
    official = metrics.get("official_standings")
    if isinstance(official, list) and official:
        for entry in official:
            if not isinstance(entry, dict) or "team" not in entry:
                continue
            rows.append({
                "pos": entry.get("position", "?"),
                "team": str(entry["team"]),
                "played": entry.get("played", "?"),
                "points": entry.get("points", "?"),
            })
    else:
        ranking = metrics.get("reconstructed_ranking")
        teams = metrics.get("teams")
        if isinstance(ranking, list) and isinstance(teams, dict) and ranking:
            for idx, name in enumerate(ranking, start=1):
                t = teams.get(name, {})
                season = t.get("season", {}) if isinstance(t, dict) else {}
                rows.append({
                    "pos": t.get("reconstructed_position", idx) if isinstance(t, dict) else idx,
                    "team": str(name),
                    "played": season.get("played", "?"),
                    "points": season.get("points", "?"),
                })
    if not rows:
        return []
    ours_idx = next((i for i, r in enumerate(rows) if r["team"] == TEAM), None)
    if ours_idx is None:
        return []
    start = max(0, min(ours_idx - 1, len(rows) - 3))
    end = min(len(rows), start + 3)
    if next_opp:
        next_idx = next((i for i, r in enumerate(rows) if r["team"] == next_opp), None)
        if next_idx is not None and next_idx == start - 1:
            start = next_idx
    sliced = rows[start:end]
    for r in sliced:
        r["is_ours"] = r["team"] == TEAM
        r["is_next"] = bool(next_opp and r["team"] == next_opp)
    return sliced


def next_hs11_fixture(metrics):
    """Return the first upcoming HS11 fixture dict or None."""
    fixtures = metrics.get("hs11_fixtures")
    if not isinstance(fixtures, list) or not fixtures:
        fixtures = [
            f for f in (metrics.get("fixtures") or [])
            if isinstance(f, dict) and TEAM in (f.get("home"), f.get("away"))
        ]
    if not fixtures:
        return None
    f = fixtures[0]
    if not isinstance(f, dict):
        return None
    home_team = f.get("home", "")
    away_team = f.get("away", "")
    is_home = home_team == TEAM
    opponent = away_team if is_home else home_team
    if not opponent:
        return None
    diff = metrics.get("difficulty", {})
    opp_diff = diff.get(opponent, {}) if isinstance(diff, dict) else {}
    return {
        "opponent": str(opponent),
        "date_iso": str(f.get("date", "")),
        "home": is_home,
        "venue": str(f.get("venue") or ""),
        "difficulty": opp_diff.get("score") if isinstance(opp_diff, dict) else None,
    }


def last_hs11_match(metrics, monday):
    """Return HS11's latest completed match from team match history or None."""
    teams = metrics.get("teams", {})
    team = teams.get(TEAM, {}) if isinstance(teams, dict) else {}
    matches = team.get("matches") if isinstance(team, dict) else None
    if not isinstance(matches, list) or not matches:
        return None
    candidates = [m for m in matches if isinstance(m, dict)]
    if not candidates:
        return None
    candidates.sort(key=lambda m: str(m.get("date", "")))
    m = candidates[-1]
    won = m.get("won")
    lost = m.get("lost")
    if type(won) is not int or type(lost) is not int:
        return None
    return {
        "opponent": str(m.get("opponent") or ""),
        "won": won,
        "lost": lost,
        "result": str(m.get("result") or ("W" if won > lost else "L")),
        "home": bool(m.get("home", True)),
        "points": m.get("points"),
    }


def collect(root):
    reports = []
    for folder in sorted(root.glob("*/*")):
        if not folder.is_dir() or not re.fullmatch(r"\d{4}-\d{2}", folder.parent.name) or not re.fullmatch(r"\d{4}-W\d{2}", folder.name):
            continue
        if not (folder / "metadata.json").is_file():
            print("Skipping incomplete archive:", folder)
            continue
        meta = json.loads((folder / "metadata.json").read_text())
        metrics = verify_week(folder, meta)
        y, w = map(int, folder.name.split("-W"))
        monday = dt.date.fromisocalendar(y, w, 1)
        team = metrics["teams"][TEAM]
        season = team["season"]
        official = metrics.get("official_standings") or []
        official_entry = next((x for x in official if isinstance(x, dict) and x.get("team") == TEAM), None)
        pos = official_entry.get("position") if official_entry and official_entry.get("position") is not None else team["reconstructed_position"]
        total_teams = len(official) if isinstance(official, list) and official else len(metrics.get("reconstructed_ranking") or metrics.get("teams") or {})
        changes = (metrics.get("weekly_changes") or {}).get(TEAM, {})
        next_fix = next_hs11_fixture(metrics)
        lede_en, lede_ru = extract_lede(folder)
        reports.append(dict(
            season=folder.parent.name, week=folder.name, monday=monday, folder=folder,
            edition=meta.get("edition", "original"), position=pos, total_teams=total_teams or None,
            points=season["points"], ppm=season["points_per_match"],
            pos_delta=changes.get("position_delta") if isinstance(changes, dict) else None,
            pts_delta=changes.get("points_delta") if isinstance(changes, dict) else None,
            neighborhood=standings_neighborhood(metrics, next_fix["opponent"] if next_fix else None),
            next_fixture=next_fix, last_match=last_hs11_match(metrics, monday),
            lede_en=lede_en, lede_ru=lede_ru,
        ))
    return sorted(reports, key=lambda r: r["monday"], reverse=True)


def collect_matches(root):
    reviews = []
    for folder in sorted(root.glob("*/*")):
        if not folder.is_dir() or not re.fullmatch(r"\d{4}-\d{2}", folder.parent.name) or not re.fullmatch(r"\d+", folder.name):
            continue
        if not (folder / "metadata.json").is_file():
            print("Skipping incomplete match review:", folder)
            continue
        meta = json.loads((folder / "metadata.json").read_text())
        metrics = verify_match(folder, meta)
        date = dt.date.fromisoformat(metrics["match_date"])
        score = metrics["official_result"]
        raw_sets = metrics.get("observed_set_scores") or metrics.get("official_set_scores") or []
        set_scores = [
            (s[0], s[1]) for s in raw_sets
            if isinstance(s, (list, tuple)) and len(s) == 2 and type(s[0]) is int and type(s[1]) is int
        ]
        rally_for = sum(a for a, _ in set_scores) if set_scores else None
        rally_against = sum(b for _, b in set_scores) if set_scores else None
        lede_en, lede_ru = extract_lede(folder)
        reviews.append(dict(
            folder=folder, season=folder.parent.name, match_id=folder.name, date=date,
            opponent=metrics["opponent"], score=score, home=metrics["home"],
            logged=metrics["logged_rallies"], expected=metrics["expected_rallies"],
            restricted=not metrics["analytical_eligibility"]["season_rate_aggregation"],
            edition=meta.get("edition", "original"), set_scores=set_scores,
            rally_for=rally_for, rally_against=rally_against,
            points_earned=nevobo_points(score[0], score[1]),
            lede_en=lede_en, lede_ru=lede_ru,
        ))
    return sorted(reviews, key=lambda r: (r["date"], r["match_id"]), reverse=True)


def native_layout(raw):
    """Reports declaring <meta name="hs11-layout" content="responsive"> opt out of the legacy override layer."""
    return bool(re.search(r'<meta\b[^>]*name=["\']hs11-layout["\'][^>]*content=["\']responsive["\']', raw, re.I))


def report_language(raw):
    """"bilingual" for <meta name="hs11-i18n" content="en ru"> (the report kit's toggle page), otherwise "en".
    A page that is only <html lang="ru"> (even with a hand-authored toggle) gets the English navigation, explicitly lang="en"."""
    m = re.search(r'<meta\b[^>]*name=["\']hs11-i18n["\'][^>]*content=["\']([^"\']*)["\']', raw, re.I)
    if m and {"en", "ru"} <= set(m.group(1).lower().split()):
        return "bilingual"
    return "en"


NAV_TEXT = {  # key -> (English, Russian)
    "label": ("Report navigation", "Навигация по отчёту"),
    "archive": ("← Archive", "← Архив"),
    "matches": ("Match reviews", "Разборы матчей"),
    "weekly": ("Weekly reports", "Недельные отчёты"),
    "related": ("Related match reviews", "Связанные разборы матчей"),
    "later": ("Later recording analysis:", "Позднее — анализ по записи:"),
    "review": ("{} review", "Разбор: {}"),
}


def report_nav(mode, related=()):
    """Injected navigation wrapped in a single compact sticky utility bar.
    Every non-bilingual page keeps English labels, always tagged lang="en"."""
    e = html.escape

    def text(key, name=""):
        en, ru = NAV_TEXT[key]
        en, ru = e(en.format(name) if name else en), e(ru.format(name) if name else ru)
        if mode == "bilingual":
            return f'<span lang="en" data-lang="en">{en}</span><span lang="ru" data-lang="ru">{ru}</span>'
        return en

    def nav(key, body):
        en, ru = NAV_TEXT[key]
        if mode == "bilingual":
            return f'<nav class="hs11-web-nav" aria-label="{e(en)} / {e(ru)}" data-i18n-label-en="{e(en)}" data-i18n-label-ru="{e(ru)}">{body}</nav>'
        return f'<nav class="hs11-web-nav" lang="en" aria-label="{e(en)}">{body}</nav>'

    out = nav("label", f'<a href="../../../index.html">{text("archive")}</a><a href="../../../index.html#match-reviews">{text("matches")}</a><a href="../../../index.html#weekly-reports">{text("weekly")}</a>')
    if related:
        links = "".join(f'<a href="{e(href)}">{text("review", name)}</a>' for href, name in related)
        out += nav("related", f'<span>{text("later")}</span>{links}')
    return f'<div class="hs11-top-bar"><div class="hs11-top-bar-inner">{out}</div></div>'


def asset_version(path):
    """Short content hash for cache-busting site CSS/JS assets."""
    return hashlib.sha256(path.read_bytes()).hexdigest()[:8] if path.is_file() else ""


def _with_version(href, versions, name):
    ver = (versions or {}).get(name)
    return f"{href}?v={ver}" if ver else href


_THEME_HEAD_SCRIPT = (
    "<script>(()=>{const D=document,R=D.documentElement,K='hs11-theme',ok=v=>v==='light'||v==='dark';"
    "let s=null;try{s=localStorage.getItem(K)}catch(e){}"
    "const sys=()=>window.matchMedia&&window.matchMedia('(prefers-color-scheme: dark)').matches?'dark':'light';"
    "const apply=t=>{R.dataset.theme=t;for(const b of D.querySelectorAll('[data-toggle-theme]'))b.setAttribute('aria-pressed',String(t==='dark'));};"
    "apply(ok(s)?s:sys());"
    "D.addEventListener('DOMContentLoaded',()=>{apply(R.dataset.theme||'light');"
    "for(const b of D.querySelectorAll('[data-toggle-theme]'))b.addEventListener('click',()=>{"
    "const n=R.dataset.theme==='dark'?'light':'dark';apply(n);try{localStorage.setItem(K,n)}catch(e){};});});})();</script>"
)

_SUN_MOON_SVG = (
    '<svg class="icon-sun" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">'
    '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M6.34 17.66l-1.41 1.41M19.07 4.93l-1.41 1.41"/>'
    '</svg>'
    '<svg class="icon-moon" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">'
    '<path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"/>'
    '</svg>'
)


def app_header(mode, active_tab="home", prefix="", weekly_item=None, match_item=None):
    """Unified sticky top bar shared across homepage, weekly reports, and match reviews."""
    e = html.escape

    def label(en_txt, ru_txt):
        if mode == "bilingual":
            return f'<span lang="en" data-lang="en">{e(en_txt)}</span><span lang="ru" data-lang="ru">{e(ru_txt)}</span>'
        return e(en_txt)

    home_href = f"{prefix}index.html"
    weekly_href = f"{prefix}reports/{weekly_item['season']}/{weekly_item['week']}/report.html" if weekly_item else f"{home_href}#weekly-reports"
    wk_short = weekly_item["week"].split("-W")[1] if weekly_item else ""
    weekly_en = f"Weekly W{wk_short}" if wk_short else "Weekly reports"
    weekly_ru = f"Неделя {wk_short}" if wk_short else "Недели"

    match_href = f"{prefix}matches/{match_item['season']}/{match_item['match_id']}/report.html" if match_item else f"{home_href}#match-reviews"
    mid = match_item["match_id"] if match_item else ""
    match_en = f"Match {mid}" if mid else "Match reviews"
    match_ru = f"Матч {mid}" if mid else "Матчи"

    tabs = [
        ("home", home_href, "Overview & Archive", "Обзор и архив"),
        ("weekly", weekly_href, weekly_en, weekly_ru),
        ("match", match_href, match_en, match_ru),
    ]
    tabs_html = "".join(
        f'<a href="{e(href)}" class="hs11-tab"{" aria-current=\"page\"" if key == active_tab else ""}>{label(en_t, ru_t)}</a>'
        for key, href, en_t, ru_t in tabs
    )
    brand_title = label("Championship Intelligence", "Аналитика чемпионата")
    lang_btns = (
        '<div class="hs11-lang-toggle" role="group" aria-label="Language">'
        '<button type="button" data-set-lang="en" lang="en" aria-pressed="true">EN</button>'
        '<button type="button" data-set-lang="ru" lang="ru" aria-pressed="false">RU</button>'
        '</div>'
    ) if mode == "bilingual" else ""

    nav_aria = "Primary navigation / Навигация" if mode == "bilingual" else "Primary navigation"
    nav_tag = (
        f'<nav class="hs11-tabs" aria-label="{nav_aria}">{tabs_html}</nav>'
        if mode == "bilingual"
        else f'<nav class="hs11-tabs" lang="en" aria-label="{nav_aria}">{tabs_html}</nav>'
    )
    return (
        '<header class="hs11-app-header noprint"><div class="hs11-header-inner">'
        f'<a class="hs11-brand" href="{e(home_href)}"><span class="hs11-mark">S11</span>'
        '<span class="hs11-brand-text"><span class="hs11-brand-sub">Spaarnestad HS11 · Regio West</span>'
        f'<span class="hs11-brand-title">{brand_title}</span></span></a>'
        f'{nav_tag}'
        '<div class="hs11-actions">'
        f'<button type="button" class="hs11-theme-btn" data-toggle-theme aria-label="Toggle light/dark theme" title="Light / Dark">{_SUN_MOON_SVG}</button>'
        f'{lang_btns}'
        '</div>'
        '</div></header>'
    )


def web_edition(source, dest, nav, versions=None):
    # Archive bytes are verified before this presentation-only transformation. nav is a string or a callable(mode).
    raw = source.read_text(encoding="utf-8")
    if callable(nav):
        nav = nav(report_language(raw))
    viewport = '<meta name="viewport" content="width=device-width, initial-scale=1">'
    if native_layout(raw):
        # Responsive-native reports keep their own layout; only the site navigation and theme are styled.
        nav_href = _with_version("../../../report-nav.css", versions, "report-nav.css")
        extra = f'{_THEME_HEAD_SCRIPT}<link rel="stylesheet" href="{nav_href}" media="screen">'
    else:
        scr_css = _with_version("../../../report-screen.css", versions, "report-screen.css")
        scr_js = _with_version("../../../report-screen.js", versions, "report-screen.js")
        extra = f'{_THEME_HEAD_SCRIPT}<link rel="stylesheet" href="{scr_css}" media="screen"><script src="{scr_js}" defer></script>'
    if not re.search(r'<meta\b[^>]*name=["\']viewport["\']', raw, re.I):
        extra = viewport + extra
    if re.search(r'</head\s*>', raw, re.I):
        raw = re.sub(r'</head\s*>', lambda m: extra + m.group(), raw, count=1, flags=re.I)
    else:
        raw = re.sub(r'<body\b', lambda m: extra + m.group(), raw, count=1, flags=re.I)
    raw = re.sub(r'<body\b[^>]*>', lambda m: m.group() + nav, raw, count=1, flags=re.I)
    dest.write_text(raw, encoding="utf-8")


def _bi(en_html, ru_html):
    return f'<span lang="en" data-lang="en">{en_html}</span><span lang="ru" data-lang="ru">{ru_html}</span>'


def _format_fixture_dt(date_iso):
    if not date_iso:
        return "", ""
    try:
        parsed = dt.datetime.fromisoformat(date_iso)
    except ValueError:
        return html.escape(date_iso), html.escape(date_iso)
    ru_days = ("Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс")
    ru_months = ("янв", "фев", "мар", "апр", "мая", "июн", "июл", "авг", "сен", "окт", "ноя", "дек")
    return (
        f"{parsed:%a %d %b · %H:%M}",
        f"{ru_days[parsed.weekday()]} {parsed.day} {ru_months[parsed.month - 1]} · {parsed:%H:%M}",
    )


def _format_set_pills(set_scores, large=False):
    if not set_scores:
        return ""
    cls = "set-pills" if large else "set-pills compact"
    pills = []
    for idx, (a, b) in enumerate(set_scores, start=1):
        win = ' class="set-win"' if a > b else ""
        label = f"S{idx} {a}–{b}" if large else f"{a}–{b}"
        pills.append(f"<span{win}>{label}</span>")
    return f'<div class="{cls}" aria-label="Set scores">{"".join(pills)}</div>'


_HEAD_I18N_SCRIPT = (
    "<script>(()=>{const D=document,R=D.documentElement,K='hs11-lang',ok=v=>v==='en'||v==='ru';"
    "const q=new URLSearchParams(location.search).get('lang');let s=null;"
    "try{s=localStorage.getItem(K)}catch(e){}"
    "const cur=ok(q)?q:(ok(s)?s:'en');R.classList.add('i18n-js');R.lang=cur;})();</script>"
)


def build(root, output, assets, match_root=Path("match-reviews")):
    reports = collect(root)
    reviews = collect_matches(match_root)
    if output.exists():
        raise ValueError("Output directory must not already exist")
    output.mkdir(parents=True)
    versions = {}
    for name in ("style.css", "archive.js", "report-screen.css", "report-screen.js", "report-nav.css"):
        src = assets / name
        if src.is_file():
            shutil.copyfile(src, output / name)
            versions[name] = asset_version(src)
    (output / ".nojekyll").touch()
    e = html.escape

    def link(r):
        return f"reports/{r['season']}/{r['week']}/report.html"

    def match_link(r):
        return f"matches/{r['season']}/{r['match_id']}/report.html"

    def date_range(r):
        start = r["monday"]
        end = start + dt.timedelta(days=6)
        return f"{start:%d %b %Y} – {end:%d %b %Y}"

    def edition(r):
        return {
            "reconstructed": ("Reconstructed", "Восстановлено"),
            "revised": ("Revised", "Обновлено"),
        }.get(r.get("edition", "original"), ("Original", "Оригинал"))

    def fixture(r):
        # Home team first, as on the official result; HS11's sets are r["score"][0].
        a, b = r["score"]
        return f'HS11 {e(str(a))}–{e(str(b))} {e(r["opponent"])}' if r["home"] else f'{e(r["opponent"])} {e(str(b))}–{e(str(a))} HS11'

    latest_weekly = reports[0] if reports else None
    latest_match = reviews[0] if reviews else None

    for r in reports:
        dest = output / link(r)
        dest.parent.mkdir(parents=True, exist_ok=True)
        web_edition(
            r["folder"] / "report.html",
            dest,
            lambda mode: app_header(mode, active_tab="weekly", prefix="../../../", weekly_item=latest_weekly, match_item=latest_match),
            versions=versions,
        )

    for r in reviews:
        dest = output / match_link(r)
        dest.parent.mkdir(parents=True, exist_ok=True)
        web_edition(
            r["folder"] / "report.html",
            dest,
            lambda mode: app_header(mode, active_tab="match", prefix="../../../", weekly_item=latest_weekly, match_item=latest_match),
            versions=versions,
        )

    # 2-column Bento Hero matching hs11-redesign-preview.html
    hero_cards = []
    if reports:
        r = reports[0]
        ed_en, ed_ru = edition(r)
        wk_num = e(r["week"].split("-W")[1])
        pos_str = e(str(r["position"]))
        pts_str = e(str(r["points"]))
        ppm_html = f'{r["ppm"]:.2f}' if isinstance(r["ppm"], (int, float)) else e(str(r["ppm"]))
        total_html = f'<small>/{r["total_teams"]}</small>' if isinstance(r.get("total_teams"), int) else ""
        pos_delta = r.get("pos_delta")
        pos_badge = ""
        if isinstance(pos_delta, int) and pos_delta != 0:
            cls = "delta-up" if pos_delta > 0 else "delta-down"
            sign = "+" if pos_delta > 0 else ""
            pos_badge = f'<em class="{cls}">{sign}{pos_delta}</em>'
        pts_delta = r.get("pts_delta")
        pts_badge = ""
        if isinstance(pts_delta, int) and pts_delta != 0:
            pts_badge = f'<em class="delta-up">+{pts_delta}</em>'
        kpis_html = (
            f'<div class="metrics">'
            f'<div class="metric-tile"><span>{_bi("Position", "Место")}</span><strong><span>{pos_str}{total_html}</span>{pos_badge}</strong></div>'
            f'<div class="metric-tile"><span>{_bi("Points", "Очки")}</span><strong><span>{pts_str}</span>{pts_badge}</strong></div>'
            f'<div class="metric-tile"><span>{_bi("Pts / match", "Очки / матч")}</span><strong><span>{ppm_html}</span></strong></div>'
            f'</div>'
        )
        neigh_html = ""
        if r.get("neighborhood"):
            rows_html = []
            for row in r["neighborhood"]:
                r_cls = "ours" if row["is_ours"] else ("next-opp" if row["is_next"] else "")
                tag = f' <span class="mini-tag">{_bi("Next", "След.")}</span>' if row["is_next"] else ""
                ours_tag = ' <span class="trend-up">▲1</span>' if row["is_ours"] and isinstance(pos_delta, int) and pos_delta > 0 else ""
                rows_html.append(
                    f'<tr class="{r_cls}">'
                    f'<td class="num pos">{e(str(row["pos"]))}</td>'
                    f'<td>{e(row["team"])}{tag}{ours_tag}</td>'
                    f'<td class="num">{e(str(row["played"]))} · <strong>{e(str(row["points"]))}</strong></td>'
                    f'</tr>'
                )
            neigh_html = (
                f'<div class="mini-standings">'
                f'<div class="mini-head"><span>{_bi("Mid-table snapshot", "Середина таблицы")}</span><span>{_bi("MP · Pts", "И · О")}</span></div>'
                f'<table><tbody>{"".join(rows_html)}</tbody></table>'
                f'</div>'
            )
        next_html = ""
        nf = r.get("next_fixture")
        if nf:
            dt_en, dt_ru = _format_fixture_dt(nf["date_iso"])
            loc_en = "Home" if nf["home"] else "Away"
            loc_ru = "Дома" if nf["home"] else "Гости"
            diff_html = f'<span class="diff-pill">{_bi("Index", "Индекс")} {nf["difficulty"]:.2f}/10</span>' if isinstance(nf.get("difficulty"), (int, float)) else ""
            next_html = (
                f'<div class="next-strip">'
                f'<div><span class="next-kicker">{_bi("Next Match", "Следующий матч")}</span>'
                f'<strong>{_bi(dt_en, dt_ru)} · vs {e(nf["opponent"])} ({_bi(loc_en, loc_ru)})</strong></div>'
                f'{diff_html}'
                f'</div>'
            )
        hero_cards.append(
            f'<article class="hero-card hero-weekly">'
            f'<div class="hero-body">'
            f'<div class="hero-top"><p class="eyebrow">LATEST INTELLIGENCE · W{wk_num} · {_bi(e(ed_en), e(ed_ru))}</p>'
            f'<span class="hero-date">{e(date_range(r))}</span></div>'
            f'{kpis_html}{neigh_html}{next_html}'
            f'</div>'
            f'<a class="read primary-cta" href="{link(r)}">{_bi(f"Open Week {wk_num} Report &rarr;", f"Открыть отчёт недели {wk_num} &rarr;")}</a>'
            f'</article>'
        )
    else:
        hero_cards.append('<article class="hero-card empty"><p>No completed reports yet.</p></article>')

    if reviews:
        r = reviews[0]
        is_win = r["score"][0] > r["score"][1]
        venue_en = "Home" if r["home"] else "Away"
        venue_ru = "Дома" if r["home"] else "Гости"
        pts_tag = f" (+{r['points_earned']} pts)" if r["points_earned"] is not None else ""
        res_cls = "badge-win" if is_win else "badge-loss"
        res_badge = f'<span class="status-pill {res_cls}">{_bi(venue_en, venue_ru)} · {r["score"][0]}–{r["score"][1]}{e(pts_tag)}</span>'
        a_s, b_s = r["score"]
        score_accent = f'<span class="score-accent">{a_s}–{b_s}</span>' if r["home"] else f'<span class="score-accent">{b_s}–{a_s}</span>'
        title_html = f'HS11 {score_accent} {e(r["opponent"])}' if r["home"] else f'{e(r["opponent"])} {score_accent} Spaarnestad HS 11'
        set_pills_html = _format_set_pills(r.get("set_scores"), large=True)
        rally_html = ""
        if r.get("rally_for") is not None and r.get("rally_against") is not None:
            diff = r["rally_for"] - r["rally_against"]
            sign = "+" if diff > 0 else ""
            rally_html = f'<div class="rally-meta"><span>{_bi("Rally points:", "Очки в розыгрышах:")} <strong>{r["rally_for"]}–{r["rally_against"]} ({sign}{diff})</strong></span></div>'
        lede_html = f'<p class="hero-lede">{_bi(e(r["lede_en"]), e(r["lede_ru"]))}</p>' if r.get("lede_en") else ""
        takeaway_box = f'<div class="takeaway-box">{rally_html}{lede_html}</div>' if (rally_html or lede_html) else ""
        ev_en = "Restricted evidence" if r["restricted"] else "Observed performance"
        ev_ru = "Ограниченная выборка" if r["restricted"] else "Полное покрытие"
        ed_m_en, ed_m_ru = edition(r)
        hero_cards.append(
            f'<article class="hero-card hero-match latest-match">'
            f'<div class="hero-body">'
            f'<div class="hero-top"><p class="eyebrow">LATEST MATCH REVIEW · {r["date"]:%d %b %Y}</p>{res_badge}</div>'
            f'<div><h2>{title_html}</h2>{set_pills_html}</div>'
            f'{takeaway_box}'
            f'<div class="evid-row"><span>{_bi("Film coverage:", "Видеопокрытие:")} {e(str(r["logged"]))}/{e(str(r["expected"]))} · {_bi(ev_en, ev_ru)}</span>'
            f'<span>{_bi(e(ed_m_en), e(ed_m_ru))}</span></div>'
            f'</div>'
            f'<a class="read secondary-cta" href="{match_link(r)}">{_bi("Read match analysis &rarr;", "Открыть разбор матча &rarr;")}</a>'
            f'</article>'
        )

    bento_hero = f'<section id="top" class="bento-hero" aria-label="Latest summaries">{"".join(hero_cards)}</section>'

    # Archive lists + collapsible filters BELOW the Bento Hero
    match_entries = []
    if not reviews:
        match_entries.append('<p class="empty">No completed recording reviews yet.</p>')
    for r in reviews:
        is_win = r["score"][0] > r["score"][1]
        venue = "Home" if r["home"] else "Away"
        status = "Restricted evidence" if r["restricted"] else "Observed performance"
        wl = '<span class="wl-pill wl-w">W</span>' if is_win else '<span class="wl-pill wl-l">L</span>'
        sets_str = " · ".join(f"{a}–{b}" for a, b in r.get("set_scores", []))
        sets_meta = f" · {sets_str}" if sets_str else ""
        match_entries.append(
            f'<a class="entry" data-kind="match" data-season="{e(r["season"])}" data-result="{"win" if is_win else "loss"}" data-scope="{"restricted" if r["restricted"] else "eligible"}" href="{match_link(r)}">'
            f'<div class="entry-main"><div class="entry-title">{wl}<strong>{fixture(r)}</strong></div>'
            f'<span class="entry-meta">{r["date"]:%d %b %Y} · {venue}{e(sets_meta)}</span>'
            f'<span class="entry-sub">{e(str(r["logged"]))}/{e(str(r["expected"]))} rallies · {status}</span></div>'
            f'<span class="arrow" aria-hidden="true">&rarr;</span></a>'
        )

    weekly_sections = []
    for season in sorted({r["season"] for r in reports}, reverse=True):
        rows = []
        for r in reports:
            if r["season"] != season:
                continue
            ed_en, _ = edition(r)
            rank_txt = f'#{e(str(r["position"]))}'
            pos_d = r.get("pos_delta")
            if isinstance(pos_d, int) and pos_d != 0:
                rank_txt += f' ({"+" if pos_d > 0 else ""}{pos_d})'
            rank_pill = f'<span class="rank-pill">{rank_txt}</span>'
            pts_txt = f'{e(str(r["points"]))} pts'
            lm = r.get("last_match")
            lm_pill = ""
            if lm:
                lm_cls = "wl-w" if lm["won"] > lm["lost"] else "wl-l"
                lm_pill = f' · <span class="mini-score {lm_cls}">{lm["won"]}–{lm["lost"]} vs {e(lm["opponent"])}</span>'
            wk_num = e(r["week"].split("-W")[1])
            rows.append(
                f'<a class="entry" data-kind="weekly" data-season="{e(r["season"])}" href="{link(r)}">'
                f'<div class="entry-main"><div class="entry-title">{rank_pill}<strong>Week {wk_num} · Championship intelligence</strong></div>'
                f'<span class="entry-meta">{e(date_range(r))} · {pts_txt}{lm_pill} · {e(ed_en)}</span></div>'
                f'<span class="arrow" aria-hidden="true">&rarr;</span></a>'
            )
        weekly_sections.append(
            f'<section class="archive-section" id="weekly-{e(season)}"><h3>Season {e(season.replace("-", "/"))}</h3><div class="archive">{"".join(rows)}</div></section>'
        )

    archive_shell = (
        '<section class="archive-shell" aria-label="Report archive">'
        '<div class="archive-toolbar">'
        f'<div><h2>{_bi("Archive", "Архив отчётов")}</h2><output id="archive-count" aria-live="polite"></output></div>'
        '<div class="toolbar-controls">'
        '<label for="archive-search" class="sr-only">Search reports</label>'
        '<input id="archive-search" type="search" placeholder="Search opponent, date or week">'
        '<button type="button" id="filters-toggle" aria-expanded="false" aria-controls="filters">'
        f'{_bi("Filters", "Фильтры")}'
        '</button>'
        '</div>'
        '</div>'
        '<section id="filters" class="filter-panel" hidden>'
        '<div class="filter-grid">'
        '<label>Type<select id="archive-kind"><option value="">All reports</option><option value="match">Match reviews</option><option value="weekly">Weekly reports</option></select></label>'
        '<label>Match result<select id="archive-result"><option value="">Any result</option><option value="win">Wins</option><option value="loss">Losses</option></select></label>'
        '<label>Evidence<select id="archive-scope"><option value="">All evidence</option><option value="eligible">Performance eligible</option><option value="restricted">Restricted</option></select></label>'
        '<div class="filter-actions"><button type="button" id="archive-reset">Clear filters</button></div>'
        '</div>'
        '</section>'
        '<div class="archive-columns">'
        f'<section id="match-reviews" class="archive-section"><h2>{_bi("Post-match analysis", "Разборы матчей")}</h2><p class="sub">{_bi("Recording-backed reviews, tactical findings and improvement priorities.", "Разборы по видеозаписям, тактика и приоритеты тренировок.")}</p><div class="archive">{"".join(match_entries)}</div></section>'
        f'<div id="weekly-reports" class="weekly-column"><h2>{_bi("Weekly reports", "Недельные отчёты")}</h2>{"".join(weekly_sections)}</div>'
        '</div>'
        '</section>'
    )

    top_header = app_header("bilingual", active_tab="home", prefix="", weekly_item=latest_weekly, match_item=latest_match)

    style_href = _with_version("style.css", versions, "style.css")
    archive_src = _with_version("archive.js", versions, "archive.js")
    page = (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        '<meta name="robots" content="noindex,nofollow">'
        '<meta name="hs11-i18n" content="en ru">'
        '<title>HS11 Championship Intelligence</title>'
        f'{_HEAD_I18N_SCRIPT}{_THEME_HEAD_SCRIPT}'
        f'<link rel="stylesheet" href="{style_href}">'
        f'<script src="{archive_src}" defer></script></head>'
        f'<body>{top_header}<main>{bento_hero}{archive_shell}'
        f'<footer>{_bi("Weekly report archive · HTML editions · Positions reflect each archived snapshot.", "Архив отчётов · HTML-версии · Места соответствуют зафиксированному срезу недели.")}</footer>'
        '</main></body></html>'
    )
    (output / "index.html").write_text(page, encoding="utf-8")
    (output / "robots.txt").write_text("User-agent: *\nDisallow: /\n", encoding="utf-8")
    print(f"PAGES_BUILD: {len(reports)} verified weekly reports, {len(reviews)} verified match reviews")

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--reports",type=Path,default=Path("reports"))
    p.add_argument("--output",type=Path,default=Path("_site"))
    p.add_argument("--assets",type=Path,default=Path("site"))
    p.add_argument("--match-reviews",type=Path,default=Path("match-reviews"))
    a=p.parse_args();build(a.reports,a.output,a.assets,a.match_reviews)
