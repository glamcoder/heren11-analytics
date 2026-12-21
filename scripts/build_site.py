"""Publish only completed HTML reports. Standard library only."""
import argparse
import csv
import datetime as dt
import hashlib
import html
import json
import re
import shutil
import tempfile
from pathlib import Path

import storage

TEAM = "Spaarnestad HS 11"
ARCHIVE_FILES = ("report.html", "metrics.json")

def verify_files(folder, label="", allow_editorial=False):
    m = folder / "metrics.json"
    if m.is_symlink() or not m.is_file():
        raise ValueError(f"Missing archived {label}source: {m}")
    html_p = folder / "report.html"
    ed_p = folder / "editorial.json"
    if allow_editorial:
        has_html = html_p.is_file() and not html_p.is_symlink()
        has_ed = ed_p.is_file() and not ed_p.is_symlink()
        if html_p.is_symlink():
            raise ValueError(f"Missing archived {label}source: {html_p}")
        if ed_p.is_symlink():
            raise ValueError(f"Missing archived {label}source: {ed_p}")
        if not has_html and not has_ed:
            raise ValueError(f"Missing archived {label}source: {html_p}")
    else:
        if html_p.is_symlink() or not html_p.is_file():
            raise ValueError(f"Missing archived {label}source: {html_p}")

def verify_week(folder, meta):
    """Enforce the weekly archive invariants; return the parsed metrics.json."""
    if meta["week"] != folder.name:
        raise ValueError(f"Week mismatch: {folder}")
    verify_files(folder, allow_editorial=True)
    metrics = json.loads((folder / "metrics.json").read_text())
    if metrics["source_revision"] != meta["source_revision"]:
        raise ValueError(f"Source mismatch: {folder}")
    y, w = map(int, folder.name.split("-W"))
    if metrics["cutoff_exclusive"] != dt.date.fromisocalendar(y, w, 1).isoformat():
        raise ValueError(f"Cutoff mismatch: {folder}")
    ed_path = folder / "editorial.json"
    if ed_path.is_file():
        from render_weekly import validate_weekly_editorial
        editorial = json.loads(ed_path.read_text(encoding="utf-8"))
        validate_weekly_editorial(editorial, metrics)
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
    verify_files(folder, "match ", allow_editorial=True)
    dt.date.fromisoformat(metrics["match_date"])
    score = metrics["official_result"]
    if not isinstance(score, list) or len(score) != 2 or any(type(x) is not int or x < 0 for x in score):
        raise ValueError(f"Invalid match score: {folder}")
    ed_path = folder / "editorial.json"
    if ed_path.is_file():
        from render_match import validate_match_editorial
        editorial = json.loads(ed_path.read_text(encoding="utf-8"))
        validate_match_editorial(editorial, metrics)
    return metrics

def _clean_text(fragment):
    text = re.sub(r"<[^>]+>", " ", fragment)
    return re.sub(r"\s+", " ", html.unescape(text)).strip()


def extract_lede(folder):
    """Extract optional (en, ru) hero lede strings from editorial.json or report.html."""
    ed_path = folder / "editorial.json"
    if ed_path.is_file():
        try:
            editorial = json.loads(ed_path.read_text(encoding="utf-8"))
            lede = (editorial.get("hero") or {}).get("lede")
            if isinstance(lede, dict):
                en_txt = _clean_text(str(lede.get("en") or ""))
                ru_txt = _clean_text(str(lede.get("ru") or ""))
                return en_txt or ru_txt, ru_txt or en_txt
            if isinstance(lede, str):
                plain = _clean_text(lede)
                return plain, plain
        except (ValueError, TypeError, AttributeError):
            pass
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


def collect(root, *, compact=False):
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
            season=folder.parent.name, week=folder.name, monday=monday, folder=folder, meta=meta,
            edition=meta.get("edition", "original"), position=pos, total_teams=total_teams or None,
            points=season["points"], ppm=season["points_per_match"],
            pos_delta=changes.get("position_delta") if isinstance(changes, dict) else None,
            pts_delta=changes.get("points_delta") if isinstance(changes, dict) else None,
            neighborhood=standings_neighborhood(metrics, next_fix["opponent"] if next_fix else None),
            next_fixture=next_fix, last_match=last_hs11_match(metrics, monday),
            lede_en=lede_en, lede_ru=lede_ru, metrics=None if compact else metrics,
        ))
    return sorted(reports, key=lambda r: r["monday"], reverse=True)


def collect_matches(root, *, compact=False):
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
            folder=folder, season=folder.parent.name, match_id=folder.name, date=date, meta=meta,
            opponent=metrics["opponent"], score=score, home=metrics["home"],
            logged=metrics["logged_rallies"], expected=metrics["expected_rallies"],
            restricted=not metrics["analytical_eligibility"]["season_rate_aggregation"],
            edition=meta.get("edition", "original"), set_scores=set_scores,
            rally_for=rally_for, rally_against=rally_against,
            points_earned=nevobo_points(score[0], score[1]),
            lede_en=lede_en, lede_ru=lede_ru, metrics=None if compact else metrics,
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
        ("studio", f"{prefix}studio.html", "Studio", "Студия"),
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
        f'<a class="hs11-brand" href="{e(home_href)}"><span class="hs11-mark">HS11</span>'
        '<span class="hs11-brand-text"><span class="hs11-brand-sub">Spaarnestad HS11 · Regio West</span>'
        f'<span class="hs11-brand-title">{brand_title}</span></span></a>'
        f'{nav_tag}'
        '<div class="hs11-actions">'
        f'<button type="button" class="hs11-theme-btn" data-toggle-theme aria-label="Toggle light/dark theme" title="Light / Dark">{_SUN_MOON_SVG}</button>'
        f'{lang_btns}'
        '</div>'
        '</div></header>'
    )


def _favicon_tag(prefix, versions):
    if not (versions or {}).get("favicon.svg"):
        return ""
    href = _with_version(f"{prefix}favicon.svg", versions, "favicon.svg")
    return f'<link rel="icon" type="image/svg+xml" href="{href}">'


def _date_range_ru(monday):
    ru_months = ("янв", "фев", "мар", "апр", "мая", "июн", "июл", "авг", "сен", "окт", "ноя", "дек")
    end = monday + dt.timedelta(days=6)
    return f"{monday.day} {ru_months[monday.month - 1]} – {end.day} {ru_months[end.month - 1]} {end.year}"


def web_edition_html(raw, dest, nav, versions=None):
    # Presentation-only asset/header injection on verified or rendered HTML text. nav is a string or a callable(mode).
    if callable(nav):
        nav = nav(report_language(raw))
    viewport = '<meta name="viewport" content="width=device-width, initial-scale=1">'
    fav = _favicon_tag("../../../", versions)
    if native_layout(raw):
        # Responsive-native reports inherit the canonical base design system, shared behaviors, and site header.
        base_href = _with_version("../../../report-base.css", versions, "report-base.css")
        nav_href = _with_version("../../../report-nav.css", versions, "report-nav.css")
        base_js_href = _with_version("../../../report-base.js", versions, "report-base.js")
        extra = (
            f'{fav}{_THEME_HEAD_SCRIPT}'
            f'<link rel="stylesheet" href="{base_href}">'
            f'<link rel="stylesheet" href="{nav_href}" media="screen">'
            f'<script src="{base_js_href}" defer></script>'
        )
    else:
        scr_css = _with_version("../../../report-screen.css", versions, "report-screen.css")
        scr_js = _with_version("../../../report-screen.js", versions, "report-screen.js")
        extra = f'{fav}{_THEME_HEAD_SCRIPT}<link rel="stylesheet" href="{scr_css}" media="screen"><script src="{scr_js}" defer></script>'
    if not re.search(r'<meta\b[^>]*name=["\']viewport["\']', raw, re.I):
        extra = viewport + extra
    if re.search(r'</head\s*>', raw, re.I):
        raw = re.sub(r'</head\s*>', lambda m: extra + m.group(), raw, count=1, flags=re.I)
    else:
        raw = re.sub(r'<body\b', lambda m: extra + m.group(), raw, count=1, flags=re.I)
    raw = re.sub(r'<body\b[^>]*>', lambda m: m.group() + nav, raw, count=1, flags=re.I)
    dest.write_text(raw, encoding="utf-8")


def web_edition(source, dest, nav, versions=None):
    # Archive bytes are verified before this presentation-only transformation. nav is a string or a callable(mode).
    web_edition_html(source.read_text(encoding="utf-8"), dest, nav, versions=versions)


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


STUDIO_ROTATION_FORMATIONS = {
    "R1": {
        "receive": [{"r": "OPP", "x": 20, "y": 14}, {"r": "MB2", "x": 25, "y": 26}, {"r": "OH2", "x": 20, "y": 60}, {"r": "L", "x": 50, "y": 74}, {"r": "OH1", "x": 78, "y": 61}, {"r": "S", "x": 81, "y": 83}],
        "serve": [{"r": "OH1", "x": 18, "y": 9}, {"r": "MB2", "x": 50, "y": 9}, {"r": "OPP", "x": 78, "y": 9}, {"r": "L", "x": 22, "y": 72}, {"r": "OH2", "x": 50, "y": 72}, {"r": "S", "x": 80, "y": 104}],
    },
    "R2": {
        "receive": [{"r": "OPP", "x": 72, "y": 14}, {"r": "S", "x": 60, "y": 22}, {"r": "MB2", "x": 72, "y": 32}, {"r": "OH2", "x": 20, "y": 61}, {"r": "L", "x": 50, "y": 74}, {"r": "OH1", "x": 78, "y": 74}],
        "serve": [{"r": "OH2", "x": 22, "y": 9}, {"r": "MB2", "x": 50, "y": 9}, {"r": "OPP", "x": 78, "y": 9}, {"r": "S", "x": 70, "y": 37}, {"r": "L", "x": 25, "y": 70}, {"r": "OH1", "x": 80, "y": 104}],
    },
    "R3": {
        "receive": [{"r": "MB1", "x": 20, "y": 14}, {"r": "OPP", "x": 76, "y": 14}, {"r": "S", "x": 40, "y": 32}, {"r": "OH2", "x": 28, "y": 62}, {"r": "OH1", "x": 50, "y": 76}, {"r": "L", "x": 77, "y": 76}],
        "serve": [{"r": "OH2", "x": 22, "y": 9}, {"r": "MB1", "x": 50, "y": 9}, {"r": "OPP", "x": 78, "y": 9}, {"r": "S", "x": 70, "y": 36}, {"r": "OH1", "x": 50, "y": 70}, {"r": "MB2", "x": 80, "y": 104}],
    },
    "R4": {
        "receive": [{"r": "S", "x": 15, "y": 8}, {"r": "MB1", "x": 23, "y": 19}, {"r": "OH2", "x": 30, "y": 62}, {"r": "OH1", "x": 50, "y": 72}, {"r": "L", "x": 77, "y": 72}, {"r": "OPP", "x": 83, "y": 90}],
        "serve": [{"r": "OH2", "x": 22, "y": 9}, {"r": "MB1", "x": 50, "y": 9}, {"r": "S", "x": 78, "y": 9}, {"r": "L", "x": 20, "y": 73}, {"r": "OH1", "x": 50, "y": 73}, {"r": "OPP", "x": 80, "y": 104}],
    },
    "R5": {
        "receive": [{"r": "S", "x": 70, "y": 8}, {"r": "MB1", "x": 83, "y": 19}, {"r": "OH1", "x": 20, "y": 61}, {"r": "OH2", "x": 78, "y": 62}, {"r": "L", "x": 50, "y": 72}, {"r": "OPP", "x": 62, "y": 86}],
        "serve": [{"r": "OH1", "x": 20, "y": 9}, {"r": "MB1", "x": 50, "y": 9}, {"r": "S", "x": 78, "y": 9}, {"r": "L", "x": 20, "y": 74}, {"r": "OPP", "x": 78, "y": 74}, {"r": "OH2", "x": 80, "y": 104}],
    },
    "R6": {
        "receive": [{"r": "MB2", "x": 20, "y": 14}, {"r": "S", "x": 78, "y": 14}, {"r": "OH1", "x": 30, "y": 50}, {"r": "OH2", "x": 50, "y": 61}, {"r": "L", "x": 78, "y": 61}, {"r": "OPP", "x": 40, "y": 86}],
        "serve": [{"r": "OH1", "x": 19, "y": 9}, {"r": "MB2", "x": 50, "y": 9}, {"r": "S", "x": 78, "y": 9}, {"r": "OH2", "x": 50, "y": 61}, {"r": "OPP", "x": 78, "y": 61}, {"r": "MB1", "x": 80, "y": 104}],
    },
}


def _safe_json_script(data):
    """Serialize JSON safely for embedding inside an HTML <script type='application/json'> tag."""
    return (
        json.dumps(data, ensure_ascii=False, separators=(",", ":"))
        .replace("</", "<\\/")
        .replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
    )


def parse_public_roles(profile_path):
    """Parse shirt-number -> public role from team-profile.md without reading private files."""
    if not profile_path:
        return {}
    path = Path(profile_path)
    if not path.is_file():
        return {}
    roles = {}
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        m = re.match(r"^\|\s*(\d+)\s*\|\s*([^|]+?)\s*\|$", line.strip())
        if not m:
            continue
        num = int(m.group(1))
        desc = m.group(2).lower()
        if "setter" in desc:
            roles[num] = "Setter"
        elif "libero" in desc and "outside" not in desc and "mid" not in desc:
            roles[num] = "Libero"
        elif "diagonal" in desc or "opposite" in desc:
            roles[num] = "Opposite"
        elif "outside" in desc:
            roles[num] = "Outside"
        elif "mid" in desc:
            roles[num] = "Middle"
        else:
            roles[num] = "Squad"
    return roles


def _record_str(split_dict, matches_list=None, is_home=True):
    if isinstance(split_dict, dict) and isinstance(split_dict.get("wins"), int) and isinstance(split_dict.get("losses"), int):
        return f"{split_dict['wins']}-{split_dict['losses']}"
    if isinstance(matches_list, list):
        sub = [m for m in matches_list if isinstance(m, dict) and bool(m.get("home")) is is_home]
        wins = sum(1 for m in sub if (m.get("won") or 0) > (m.get("lost") or 0))
        return f"{wins}-{len(sub) - wins}"
    return "—"


def _read_rally_diffs(csv_path):
    """Read per-set score differentials [0, us-them, ...] from a validated rallies.csv."""
    if not csv_path or not csv_path.is_file():
        return {}
    by_set = {}
    with csv_path.open(encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            try:
                s = int(row["set"])
                diff = int(row["score_us_after"]) - int(row["score_them_after"])
            except (KeyError, TypeError, ValueError):
                continue
            by_set.setdefault(s, [0]).append(diff)
    return by_set


def _read_observations(obs_path):
    """Read public-safe turning-point observations from observations.json."""
    if not obs_path or not obs_path.is_file():
        return []
    try:
        items = json.loads(obs_path.read_text(encoding="utf-8"))
    except ValueError:
        return []
    out = []
    for item in items if isinstance(items, list) else []:
        ev = item.get("evidence") or []
        first = ev[0] if ev and isinstance(ev[0], dict) else {}
        if type(first.get("set")) is not int or type(first.get("rally")) is not int:
            continue
        out.append({
            "id": str(item.get("id") or ""),
            "set": first["set"],
            "rally": first["rally"],
            "category": str(item.get("category") or ""),
            "confidence": str(item.get("confidence") or ""),
            "finding": str(item.get("finding") or ""),
            "recommendation": str(item.get("recommendation") or ""),
        })
    return out


def _live_studio_inputs(data_root, reports, reviews):
    """Use current deterministic analytics for Studio, keeping archive URLs optional."""
    if not data_root:
        return (reports[0] if reports else None), reviews, {}
    root = Path(data_root)
    league_path = root / "analytics" / "current.json"
    video_path = root / "analytics" / "video" / "current.json"
    current_video = json.loads(video_path.read_text()) if video_path.is_file() else {}
    latest = reports[0] if reports else None
    if league_path.is_file():
        league = json.loads(league_path.read_text())
        readiness_path = root / "readiness.json"
        ready = json.loads(readiness_path.read_text()) if readiness_path.is_file() else {}
        history = sorted((root / "analytics" / "history").glob("*/*-W*.json"))
        snapshot = next((p for p in reversed(history) if p.stem == ready.get("report_week")), history[-1] if history else None)
        if snapshot:
            y, w = map(int, snapshot.stem.split("-W"))
            snapshot_data = json.loads(snapshot.read_text())
            league["weekly_changes"] = snapshot_data.get("weekly_changes", {})
            latest = dict(week=snapshot.stem, season=snapshot.parent.name,
                          monday=dt.date.fromisocalendar(y, w, 1), metrics=league,
                          next_fixture=next_hs11_fixture(league))
    if not video_path.is_file():
        return latest, reviews, current_video
    return latest, _studio_matches(root, reviews, current_video), current_video


def _studio_matches(root, reviews, current_video):
    """Read each detailed match only when forming its Studio entry."""
    archive_by_id = {(r["season"], r["match_id"]): r for r in reviews}
    video_root = root / "analytics" / "video"
    entries = sorted(current_video.get("matches", []),
                     key=lambda row: (row.get("match_date", ""), row["match_id"]), reverse=True)
    for entry in entries:
        mid, season = entry["match_id"], entry["season"]
        if (root / "layout.json").is_file():
            metrics_path = root / season / "matches" / mid / "statistics.json"
            if not metrics_path.is_file():
                continue
            statistics = json.loads(metrics_path.read_text())
            metrics = statistics["team"]
            if statistics.get("player_analysis") is not None and not storage.player_inputs_stale(
                    metrics_path.parent, statistics):
                metrics["player_analysis"] = statistics["player_analysis"]
        else:
            metrics_path = video_root / "matches" / f"{mid}.json"
            if not metrics_path.is_file():
                continue
            metrics = json.loads(metrics_path.read_text())
            analysis_path = video_root / "player-analysis" / f"{mid}.json"
            if analysis_path.is_file():
                metrics["player_analysis"] = json.loads(analysis_path.read_text())
        if metrics["season"] != season or metrics["match_id"] != mid:
            raise ValueError(f"Current Studio match identity mismatch: {metrics_path}")
        archived = archive_by_id.get((season, mid))
        score = metrics["official_result"]
        set_scores = metrics.get("observed_set_scores") or metrics.get("official_set_scores") or []
        yield dict(season=season, match_id=mid, date=dt.date.fromisoformat(metrics["match_date"]),
                            opponent=metrics["opponent"], home=metrics["home"], score=score,
                            logged=metrics["logged_rallies"], expected=metrics["expected_rallies"],
                            restricted=not metrics["analytical_eligibility"]["season_rate_aggregation"],
                            set_scores=set_scores,
                            rally_for=sum(a for a, _ in set_scores) if set_scores else None,
                            rally_against=sum(b for _, b in set_scores) if set_scores else None,
                            metrics=metrics, published_review=bool(archived))


def build_studio_payload(reports, reviews, data_root=None, recordings_root=None, profile_path=None):
    """Assemble verified, privacy-safe JSON payload for studio.html."""
    latest_archive_week = reports[0] if reports else None
    latest_match = reviews[0] if reviews else None
    latest_weekly, studio_matches, current_video = _live_studio_inputs(data_root, reports, reviews)
    w_metrics = latest_weekly.get("metrics", {}) if latest_weekly else {}
    if w_metrics is None:
        w_metrics = verify_week(latest_weekly["folder"], latest_weekly["meta"])
    teams_map = w_metrics.get("teams") if isinstance(w_metrics.get("teams"), dict) else {}
    diff_map = w_metrics.get("difficulty") if isinstance(w_metrics.get("difficulty"), dict) else {}
    changes_map = w_metrics.get("weekly_changes") if isinstance(w_metrics.get("weekly_changes"), dict) else {}
    hs11_changes = changes_map.get(TEAM, {}) if isinstance(changes_map.get(TEAM), dict) else {}

    normalized = {}
    if data_root:
        norm_path = Path(data_root) / "normalized.json"
        if norm_path.is_file():
            try:
                normalized = json.loads(norm_path.read_text(encoding="utf-8"))
            except ValueError:
                normalized = {}

    authoring = {}
    if data_root and latest_weekly:
        auth_path = Path(data_root) / "authoring" / latest_weekly["season"] / f"{latest_weekly['week']}.json"
        if auth_path.is_file():
            try:
                authoring = json.loads(auth_path.read_text(encoding="utf-8"))
            except ValueError:
                authoring = {}

    # Upcoming HS11 fixtures index by opponent for standings table + war room
    raw_hs11_fix = w_metrics.get("hs11_fixtures")
    if not isinstance(raw_hs11_fix, list) or not raw_hs11_fix:
        raw_hs11_fix = [
            f for f in (w_metrics.get("fixtures") or [])
            if isinstance(f, dict) and TEAM in (f.get("home"), f.get("away"))
        ]

    next_vs_opp = {}
    for f in raw_hs11_fix:
        if not isinstance(f, dict):
            continue
        is_home = f.get("home") == TEAM
        opp = f.get("away") if is_home else f.get("home")
        if opp and opp not in next_vs_opp:
            next_vs_opp[opp] = f"{str(f.get('date', ''))[:10]} ({'H' if is_home else 'A'})"

    next_opponent_name = None
    if latest_weekly and latest_weekly.get("next_fixture"):
        next_opponent_name = latest_weekly["next_fixture"].get("opponent")

    # Standings list
    standings = []
    official = w_metrics.get("official_standings")
    if isinstance(official, list) and official:
        raw_rows = official
    else:
        raw_rows = []
        for idx, name in enumerate(w_metrics.get("reconstructed_ranking") or list(teams_map.keys()), start=1):
            t_info = teams_map.get(name, {})
            s_info = t_info.get("season", {}) if isinstance(t_info, dict) else {}
            raw_rows.append({
                "position": t_info.get("reconstructed_position", idx),
                "team": name,
                "played": s_info.get("played", 0),
                "wins": s_info.get("wins", 0),
                "losses": s_info.get("losses", 0),
                "points": s_info.get("points", 0),
                "sets_won": s_info.get("sets_won", 0),
                "sets_lost": s_info.get("sets_lost", 0),
                "rally_for": s_info.get("rally_for", 0),
                "rally_against": s_info.get("rally_against", 0),
                "recent_form": s_info.get("recent_form", []),
            })

    for entry in raw_rows:
        if not isinstance(entry, dict) or "team" not in entry:
            continue
        name = str(entry["team"])
        t_info = teams_map.get(name, {}) if isinstance(teams_map.get(name), dict) else {}
        t_matches = t_info.get("matches") if isinstance(t_info.get("matches"), list) else []
        d_info = diff_map.get(name, {}) if isinstance(diff_map.get(name), dict) else {}
        mp = entry.get("played") or 0
        pts = entry.get("points") or 0
        standings.append({
            "pos": entry.get("position"),
            "team": name,
            "mp": mp,
            "w": entry.get("wins", 0),
            "l": entry.get("losses", 0),
            "pts": pts,
            "ppm": round(pts / mp, 2) if mp else 0.0,
            "sw": entry.get("sets_won", 0),
            "sl": entry.get("sets_lost", 0),
            "rf": entry.get("rally_for", 0),
            "ra": entry.get("rally_against", 0),
            "home_record": _record_str(t_info.get("home"), t_matches, True),
            "away_record": _record_str(t_info.get("away"), t_matches, False),
            "form": list(entry.get("recent_form") or (t_info.get("season", {}).get("recent_form") if isinstance(t_info.get("season"), dict) else []) or []),
            "difficulty": d_info.get("score"),
            "components": d_info.get("components"),
            "h2h": d_info.get("head_to_head"),
            "next_vs_hs11": "Us" if name == TEAM else next_vs_opp.get(name, "Done"),
            "is_ours": name == TEAM,
            "is_next": name == next_opponent_name,
        })

    # This week's fixtures for What-If simulator
    this_week_fixtures = []
    if latest_weekly:
        wk_start = latest_weekly["monday"].isoformat()
        wk_end = (latest_weekly["monday"] + dt.timedelta(days=7)).isoformat()
        for f in w_metrics.get("fixtures") or []:
            if not isinstance(f, dict):
                continue
            d_str = str(f.get("date", ""))[:10]
            if wk_start <= d_str < wk_end:
                this_week_fixtures.append({
                    "home": str(f.get("home") or ""),
                    "away": str(f.get("away") or ""),
                    "date": str(f.get("date") or ""),
                    "venue": str(f.get("venue") or ""),
                })
        if not this_week_fixtures:
            for f in (w_metrics.get("fixtures") or [])[:2]:
                if isinstance(f, dict):
                    this_week_fixtures.append({
                        "home": str(f.get("home") or ""),
                        "away": str(f.get("away") or ""),
                        "date": str(f.get("date") or ""),
                        "venue": str(f.get("venue") or ""),
                    })

    # Recent league results from previous week
    recent_results = []
    if latest_weekly:
        prev_start = (latest_weekly["monday"] - dt.timedelta(days=7)).isoformat()
        prev_end = latest_weekly["monday"].isoformat()
        for res in normalized.get("results") or []:
            if not isinstance(res, dict):
                continue
            d_str = str(res.get("date") or "")[:10]
            if prev_start <= d_str < prev_end:
                recent_results.append({
                    "date": str(res.get("date") or ""),
                    "home": str(res.get("home") or ""),
                    "away": str(res.get("away") or ""),
                    "home_sets": res.get("home_sets"),
                    "away_sets": res.get("away_sets"),
                    "set_scores": res.get("set_scores") or [],
                    "is_ours": TEAM in (res.get("home"), res.get("away")),
                })

    # Index completed HS11 league matches (with set_scores from normalized if available)
    norm_hs11_by_key = {}
    for res in normalized.get("hs11_results") or []:
        if not isinstance(res, dict):
            continue
        is_h = res.get("home") == TEAM
        opp = res.get("away") if is_h else res.get("home")
        if opp:
            norm_hs11_by_key[(str(res.get("date") or "")[:10], opp)] = res

    hs11_played_by_opp = {}
    hs11_team_matches = (teams_map.get(TEAM, {}) or {}).get("matches") or []
    for m in hs11_team_matches:
        if not isinstance(m, dict):
            continue
        opp = str(m.get("opponent") or "")
        d10 = str(m.get("date") or "")[:10]
        nres = norm_hs11_by_key.get((d10, opp), {})
        set_scores = nres.get("set_scores") or []
        hs11_played_by_opp.setdefault(opp, []).append({
            "date": d10,
            "home": bool(m.get("home", True)),
            "won": m.get("won"),
            "lost": m.get("lost"),
            "points": m.get("points"),
            "rally_for": m.get("rally_for"),
            "rally_against": m.get("rally_against"),
            "set_scores": set_scores,
        })

    review_by_opp = {}
    for rv in reviews:
        review_by_opp.setdefault(rv["opponent"], []).append(rv)

    upcoming_fixtures = []
    for idx, f in enumerate(raw_hs11_fix):
        if not isinstance(f, dict):
            continue
        is_home = f.get("home") == TEAM
        opp = str(f.get("away") if is_home else f.get("home") or "")
        if not opp:
            continue
        t_info = teams_map.get(opp, {}) if isinstance(teams_map.get(opp), dict) else {}
        t_season = t_info.get("season", {}) if isinstance(t_info.get("season"), dict) else {}
        t_matches = t_info.get("matches") if isinstance(t_info.get("matches"), list) else []
        d_info = diff_map.get(opp, {}) if isinstance(diff_map.get(opp), dict) else {}
        prev_list = hs11_played_by_opp.get(opp, [])
        rev_list = review_by_opp.get(opp, [])

        opp_played_by_rival = {}
        for om in t_matches:
            if not isinstance(om, dict):
                continue
            r_name = str(om.get("opponent") or "")
            if r_name and r_name != TEAM:
                opp_played_by_rival.setdefault(r_name, []).append({
                    "home": bool(om.get("home", True)),
                    "won": om.get("won"),
                    "lost": om.get("lost"),
                    "rally_for": om.get("rally_for"),
                    "rally_against": om.get("rally_against"),
                })
        common_opps = []
        for shared in sorted(set(hs11_played_by_opp.keys()) & set(opp_played_by_rival.keys())):
            common_opps.append({
                "opponent": shared,
                "hs11": [
                    {
                        "home": x["home"],
                        "won": x["won"],
                        "lost": x["lost"],
                        "rally_for": x["rally_for"],
                        "rally_against": x["rally_against"],
                    }
                    for x in hs11_played_by_opp[shared]
                ],
                "opp": opp_played_by_rival[shared],
            })

        upcoming_fixtures.append({
            "id": f"fix-{idx}",
            "date": str(f.get("date") or ""),
            "opponent": opp,
            "home": is_home,
            "venue": str(f.get("venue") or ""),
            "difficulty": d_info.get("score"),
            "opp_home": _record_str(t_info.get("home"), t_matches, True),
            "opp_away": _record_str(t_info.get("away"), t_matches, False),
            "opp_rally_for": t_season.get("rally_for"),
            "opp_rally_against": t_season.get("rally_against"),
            "opp_form": list(t_season.get("recent_form") or []),
            "opp_by_set": t_info.get("by_set") or [],
            "common_opponents": common_opps,
            "kind": "REMATCH" if prev_list else "FIRST MEETING",
            "is_next": idx == 0,
            "leg1": prev_list[-1] if prev_list else None,
            "leg1_review_href": f"matches/{rev_list[0]['season']}/{rev_list[0]['match_id']}/report.html" if rev_list else None,
        })

    # Matches (Momentum Studio) + Rotations + Players
    match_insights = authoring.get("match_insights") if isinstance(authoring.get("match_insights"), dict) else {}
    matches_payload = []
    rot_source = None
    rot_withheld = []
    players_by_num = {}
    public_roles = parse_public_roles(profile_path)
    import roster as roster_mod

    def player_record(num):
        return players_by_num.setdefault(num, {
            "number": num,
            "role": public_roles.get(num, "Squad"),
            "rostered": [],
            "matches": [],
        })

    for rv in studio_matches:
        mid = rv["match_id"]
        season = rv["season"]
        mm = rv.get("metrics", {})
        if mm is None:
            mm = verify_match(rv["folder"], rv["meta"])
        match_roster = None
        if data_root:
            try:
                match_roster = roster_mod.load_path(roster_mod.data_roster_path(data_root, season, mid), mid)
            except roster_mod.RosterError:
                match_roster = None
        if match_roster:
            # The official match form fixes the season identity set: every
            # registered shirt counts as an appearance, filmed or not.
            for num, entry in sorted(roster_mod.by_number(match_roster).items()):
                player_record(num)["rostered"].append({
                    "match_id": mid, "match_date": rv["date"].isoformat(), "opponent": rv["opponent"],
                    "libero": entry["libero"], "captain": entry["captain"],
                })
        if data_root and (Path(data_root) / "layout.json").is_file():
            rec_dir = Path(data_root) / season / "matches" / mid
        else:
            rec_dir = Path(recordings_root) / "matches" / season / mid if recordings_root else None
        diffs_by_set = _read_rally_diffs(rec_dir / "rallies.csv") if rec_dir else {}
        obs_pins = _read_observations(rec_dir / "observations.json") if rec_dir else []
        if current_video:
            from score_flow_insights import insights as current_insights
            mi_sets = current_insights(mm, overlay_dir=Path(data_root) / "overlay").get("sets") or []
        else:
            mi_sets = ((match_insights.get(mid) or {}).get("insights") or {}).get("sets") or []
        mi_by_set = {s.get("set"): s for s in mi_sets if isinstance(s, dict) and type(s.get("set")) is int}

        set_scores = rv.get("set_scores") or []
        sets_out = []
        for s_num in range(1, max(len(set_scores), max(diffs_by_set.keys(), default=0), max(mi_by_set.keys(), default=0)) + 1):
            sc_pair = set_scores[s_num - 1] if s_num - 1 < len(set_scores) else None
            mi_s = mi_by_set.get(s_num, {})
            scorecard = mi_s.get("scorecard") if isinstance(mi_s, dict) else None
            v_diffs = diffs_by_set.get(s_num)
            if scorecard and isinstance(scorecard.get("timeline"), list) and scorecard.get("video_logged", 0) < scorecard.get("video_expected", 0):
                sc_diffs = [0] + [
                    (pt["after"][0] - pt["after"][1])
                    for pt in scorecard["timeline"]
                    if isinstance(pt, dict) and isinstance(pt.get("after"), list) and len(pt["after"]) == 2
                ]
                diffs = sc_diffs
                source = "scorecard"
                sc_final = scorecard.get("scorecard_final")
            elif v_diffs:
                diffs = v_diffs
                source = "video"
                sc_final = None
            else:
                continue
            pins = [p for p in obs_pins if p["set"] == s_num]
            sets_out.append({
                "set": s_num,
                "score": list(sc_pair) if sc_pair else None,
                "source": source,
                "scorecard_final": sc_final,
                "diffs": diffs,
                "pins": pins,
            })

        matches_payload.append({
            "match_id": mid,
            "season": season,
            "date": rv["date"].isoformat(),
            "opponent": rv["opponent"],
            "home": rv["home"],
            "score": rv["score"],
            "set_scores": [list(s) for s in set_scores],
            "rally_for": rv.get("rally_for"),
            "rally_against": rv.get("rally_against"),
            "logged": rv["logged"],
            "expected": rv["expected"],
            "restricted": rv["restricted"],
            "report_href": f"matches/{season}/{mid}/report.html" if rv.get("published_review", True) else None,
            "sets": sets_out,
            "observations": obs_pins,
            "roster": roster_mod.summary(match_roster) if match_roster else None,
        })

        pa = mm.get("player_analysis")
        if isinstance(pa, dict):
            rot = pa.get("rotations") or {}
            elig = rot.get("eligibility") or {}
            if elig.get("rates_allowed") is True and rot_source is None:
                rot_source = {
                    "match_id": mid,
                    "match_date": rv["date"].isoformat(),
                    "opponent": rv["opponent"],
                    "per_rotation": rot.get("per_rotation") or {},
                }
            elif elig.get("rates_allowed") is False:
                rot_withheld.append(mid)

            pl = pa.get("players") or {}
            perf_allowed = bool(pl.get("performance_allowed"))
            for p_entry in pl.get("players") or []:
                if not isinstance(p_entry, dict) or type(p_entry.get("number")) is not int:
                    continue
                if not (p_entry.get("roster") or {}).get("observed_participant", True):
                    continue  # registered only; shown via "rostered", not as observed
                num = p_entry["number"]
                prec = player_record(num)
                skills_clean = {}
                for sk_name, sk_val in (p_entry.get("skills") or {}).items():
                    if not isinstance(sk_val, dict):
                        continue
                    el = sk_val.get("eligible_attempts")
                    ob = sk_val.get("observed_attempts")
                    if (el or 0) == 0 and (ob or 0) == 0:
                        continue
                    outcomes = {k: v for k, v in (sk_val.get("outcomes") or {}).items() if v}
                    skills_clean[sk_name] = {
                        "eligible": el,
                        "observed": ob,
                        "outcomes": outcomes,
                    }
                prec["matches"].append({
                    "match_id": mid,
                    "match_date": rv["date"].isoformat(),
                    "opponent": rv["opponent"],
                    "restricted": rv["restricted"],
                    "performance_allowed": perf_allowed,
                    "on_court": p_entry.get("on_court"),
                    "skills": skills_clean,
                })

    # Season recording benchmarks
    season_bench = None
    rec_ana = w_metrics.get("recording_analytics")
    if isinstance(rec_ana, dict) and latest_weekly:
        s_map = rec_ana.get("seasons") or {}
        s_data = s_map.get(latest_weekly["season"])
        if isinstance(s_data, dict):
            season_bench = {
                "sideout": s_data.get("sideout"),
                "breakpoint": s_data.get("breakpoint"),
                "late": s_data.get("late"),
                "close_late": s_data.get("close_late"),
                "next_sideout_after_lost_serve": s_data.get("next_sideout_after_lost_serve"),
                "contributing_match_ids": rec_ana.get("contributing") or [],
                "excluded_match_ids": [x.get("match_id") for x in (rec_ana.get("excluded") or []) if isinstance(x, dict)],
            }

    if current_video and latest_weekly:
        season_data = current_video.get("season_metrics", {}).get(latest_weekly["season"])
        if season_data:
            season_bench = {key: season_data.get(key) for key in (
                "sideout", "breakpoint", "late", "close_late", "next_sideout_after_lost_serve",
                "contributing_match_ids", "excluded_match_ids",
            )}

    hs11_st = next((s for s in standings if s["is_ours"]), None)
    hs11_by_set = (teams_map.get(TEAM, {}) or {}).get("by_set") or []
    archive_ppm = (latest_weekly or {}).get("ppm")
    meta_out = {
        "week": latest_weekly["week"] if latest_weekly else "",
        "season": latest_weekly["season"] if latest_weekly else "",
        "date_range": f"{latest_weekly['monday']:%d %b %Y} – {latest_weekly['monday'] + dt.timedelta(days=6):%d %b %Y}" if latest_weekly else "",
        "date_range_ru": _date_range_ru(latest_weekly["monday"]) if latest_weekly else "",
        "latest_weekly_href": f"reports/{latest_archive_week['season']}/{latest_archive_week['week']}/report.html" if latest_archive_week else None,
        "latest_match_href": f"matches/{latest_match['season']}/{latest_match['match_id']}/report.html" if latest_match else "index.html",
        "hs11_pos": hs11_st["pos"] if hs11_st else (latest_weekly or {}).get("position"),
        "hs11_total": len(standings) or (latest_weekly.get("total_teams") if latest_weekly else None),
        "hs11_pts": hs11_st["pts"] if hs11_st else (latest_weekly or {}).get("points"),
        "hs11_ppm": hs11_st["ppm"] if hs11_st else (round(archive_ppm, 2) if archive_ppm is not None else None),
        "hs11_rf": hs11_st["rf"] if hs11_st else None,
        "hs11_ra": hs11_st["ra"] if hs11_st else None,
        "pos_delta": hs11_changes.get("position_delta"),
        "pts_delta": hs11_changes.get("points_delta"),
        "rally_diff_delta": hs11_changes.get("rally_diff_delta"),
    }

    return {
        "meta": meta_out,
        "hs11_by_set": hs11_by_set,
        "standings": standings,
        "this_week_fixtures": this_week_fixtures,
        "recent_results": recent_results,
        "upcoming_fixtures": upcoming_fixtures,
        "rotations": {
            "formations": STUDIO_ROTATION_FORMATIONS,
            "source": rot_source,
            "withheld_match_ids": rot_withheld,
        },
        "matches": matches_payload,
        "season_benchmarks": season_bench,
        "players": sorted(players_by_num.values(), key=lambda p: p["number"]),
    }


def render_studio_page(payload, versions, top_header):
    """Render the self-contained Interactive Analytics Studio page."""
    style_href = _with_version("style.css", versions, "style.css")
    studio_css = _with_version("studio.css", versions, "studio.css")
    studio_js = _with_version("studio.js", versions, "studio.js")
    fav_tag = _favicon_tag("", versions)
    data_json = _safe_json_script(payload)
    return (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        '<meta name="robots" content="noindex,nofollow">'
        '<meta name="hs11-i18n" content="en ru">'
        '<title>HS11 Interactive Analytics Studio</title>'
        f'{fav_tag}{_HEAD_I18N_SCRIPT}{_THEME_HEAD_SCRIPT}'
        f'<link rel="stylesheet" href="{style_href}">'
        f'<link rel="stylesheet" href="{studio_css}">'
        f'<script src="{studio_js}" defer></script></head>'
        f'<body>{top_header}'
        '<main id="studio-root" class="studio-main">'
        '<p class="studio-noscript">'
        '<span lang="en" data-lang="en">Enable JavaScript to use the interactive standings simulator, rotation court lab, and player dossiers, or browse the static weekly and match reports above.</span>'
        '<span lang="ru" data-lang="ru">Включите JavaScript для работы с интерактивным симулятором таблицы, площадкой расстановок и карточками игроков.</span>'
        '</p>'
        '</main>'
        '<div id="studio-drawer-backdrop" class="studio-drawer-backdrop" hidden></div>'
        '<aside id="studio-drawer" class="studio-drawer" role="dialog" aria-modal="true" aria-labelledby="studio-drawer-title" hidden>'
        '<div class="studio-drawer-head">'
        '<div class="studio-drawer-head-text"><div id="studio-drawer-kicker" class="studio-drawer-kicker"></div>'
        '<h2 id="studio-drawer-title" class="studio-drawer-title"></h2></div>'
        '<button type="button" id="studio-drawer-close" class="studio-drawer-close">Esc · Close</button>'
        '</div>'
        '<div id="studio-drawer-body" class="studio-drawer-body"></div>'
        '</aside>'
        f'<script id="hs11-studio-data" type="application/json">{data_json}</script>'
        '</body></html>'
    )


def build(root, output, assets, match_root=Path("match-reviews"), data_root=None, recordings_root=None, profile_path=None, astro_manifest=None):
    compact = bool(data_root and (Path(data_root) / "layout.json").is_file())
    reports = collect(root, compact=compact)
    reviews = collect_matches(match_root, compact=compact)

    def report_metrics(row):
        if row["metrics"] is not None:
            return row["metrics"]
        return json.loads((row["folder"] / "metrics.json").read_bytes())

    if output.exists():
        raise ValueError("Output directory must not already exist")
    output.mkdir(parents=True)
    versions = {}
    for name in ("style.css", "archive.js", "report-base.css", "report-base.js", "report-screen.css", "report-screen.js", "report-nav.css", "studio.css", "studio.js", "favicon.svg"):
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

    if astro_manifest:
        shell = {
            "versions": versions,
            "weekly": {"season": latest_weekly["season"], "week": latest_weekly["week"]} if latest_weekly else None,
            "match": {"season": latest_match["season"], "match_id": latest_match["match_id"]} if latest_match else None,
            "themeScript": _THEME_HEAD_SCRIPT.removeprefix("<script>").removesuffix("</script>"),
            "languageScript": _HEAD_I18N_SCRIPT.removeprefix("<script>").removesuffix("</script>"),
        }
        astro_manifest.write_text(json.dumps(shell), encoding="utf-8")

    for r in reports:
        dest = output / link(r)
        dest.parent.mkdir(parents=True, exist_ok=True)
        nav_fn = lambda mode: app_header(mode, active_tab="weekly", prefix="../../../", weekly_item=latest_weekly, match_item=latest_match)
        if (r["folder"] / "editorial.json").is_file():
            from render_weekly import render_weekly_report
            rendered = render_weekly_report(r["folder"], report_metrics(r), r["meta"], data_root=data_root, reviews=reviews)
            web_edition_html(rendered, dest, nav_fn, versions=versions)
        else:
            web_edition(r["folder"] / "report.html", dest, nav_fn, versions=versions)

    for r in reviews:
        dest = output / match_link(r)
        dest.parent.mkdir(parents=True, exist_ok=True)
        nav_fn = lambda mode: app_header(mode, active_tab="match", prefix="../../../", weekly_item=latest_weekly, match_item=latest_match)
        if (r["folder"] / "editorial.json").is_file():
            from render_match import render_match_report
            rendered = render_match_report(r["folder"], report_metrics(r), r["meta"], data_root=data_root, profile_path=profile_path or Path("team-profile.md"))
            web_edition_html(rendered, dest, nav_fn, versions=versions)
        else:
            web_edition(r["folder"] / "report.html", dest, nav_fn, versions=versions)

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

    studio_links = [
        ("studio.html#locker", "60-Sec Locker Room", "Раздевалка 60 сек", True),
        ("studio.html#hub", "What-If & Season", "Таблица и сезон", False),
        ("studio.html#warroom", "Tale of the Tape", "Сравнение и реванши", False),
        ("studio.html#court", "R1–R6 Court Lab", "Площадка №1–6", False),
        ("studio.html#momentum", "Rally Scrubber", "Ход матчей", False),
        ("studio.html#squad", "Squad Dossiers", "Карточки игроков", False),
        ("studio.html#practice", "Practice Builder", "План тренировки", False),
    ]
    studio_strip = (
        '<section class="studio-strip" aria-label="Interactive Analytics Studio">'
        '<div class="studio-strip-copy">'
        f'<span class="studio-strip-kicker">{_bi("INTERACTIVE WORKBENCH", "ИНТЕРАКТИВНАЯ СТУДИЯ")}</span>'
        f'<strong>{_bi("Explore live simulators, R1–R6 court formations, rematch plans &amp; player dossiers", "Симулятор таблицы, расстановки на площадке, план реваншей и карточки игроков")}</strong>'
        '</div>'
        '<div class="studio-strip-links">'
        + "".join(
            f'<a class="studio-pill{" is-primary" if primary else ""}" href="{href}">{_bi(en_lbl, ru_lbl)}</a>'
            for href, en_lbl, ru_lbl, primary in studio_links
        )
        + '</div></section>'
    )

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
    fav_tag = _favicon_tag("", versions)
    page = (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        '<meta name="robots" content="noindex,nofollow">'
        '<meta name="hs11-i18n" content="en ru">'
        '<title>HS11 Championship Intelligence</title>'
        f'{fav_tag}{_HEAD_I18N_SCRIPT}{_THEME_HEAD_SCRIPT}'
        f'<link rel="stylesheet" href="{style_href}">'
        f'<script src="{archive_src}" defer></script></head>'
        f'<body>{top_header}<main>{bento_hero}{studio_strip}{archive_shell}'
        f'<footer>{_bi("Weekly report archive · HTML editions · Positions reflect each archived snapshot.", "Архив отчётов · HTML-версии · Места соответствуют зафиксированному срезу недели.")}</footer>'
        '</main></body></html>'
    )
    (output / "index.html").write_text(page, encoding="utf-8")

    studio_header = app_header("bilingual", active_tab="studio", prefix="", weekly_item=latest_weekly, match_item=latest_match)
    studio_payload = build_studio_payload(reports, reviews, data_root=data_root, recordings_root=recordings_root, profile_path=profile_path)
    (output / "studio.html").write_text(render_studio_page(studio_payload, versions, studio_header), encoding="utf-8")

    (output / "robots.txt").write_text("User-agent: *\nDisallow: /\n", encoding="utf-8")
    print(f"PAGES_BUILD: {len(reports)} verified weekly reports, {len(reviews)} verified match reviews")

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--reports",type=Path,default=Path("reports"))
    p.add_argument("--output",type=Path,default=Path("_site"))
    p.add_argument("--assets",type=Path,default=Path("site"))
    p.add_argument("--match-reviews",type=Path,default=Path("match-reviews"))
    p.add_argument("--data",type=Path,default=Path("data"))
    p.add_argument("--recordings",type=Path,default=Path("recordings"))
    p.add_argument("--profile",type=Path,default=Path("team-profile.md"))
    p.add_argument("--astro-manifest", type=Path, help=argparse.SUPPRESS)
    a = p.parse_args()
    if a.reports == Path("reports") and a.match_reviews == Path("match-reviews"):
        from report_storage import materialize
        with tempfile.TemporaryDirectory(prefix="hs11-reports-") as temp:
            archives = Path(temp)
            materialize(Path.cwd(), archives)
            build(archives / "reports", a.output, a.assets, archives / "match-reviews", a.data, a.recordings, a.profile, a.astro_manifest)
    else:
        build(a.reports, a.output, a.assets, a.match_reviews, a.data, a.recordings, a.profile, a.astro_manifest)
