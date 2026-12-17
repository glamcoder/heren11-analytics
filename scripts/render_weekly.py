"""Deterministic HTML renderer for weekly championship editorial.json reports.

Standard library only. Combines a fixed nevobo/metrics spine with composable
editorial blocks rendered via site/report-base.css components.
"""
import argparse
import datetime as dt
import html
import json
import subprocess
import sys
from pathlib import Path

from report_blocks import (
    _WEEKLY_BLOCK_TYPES,
    EditorialError,
    bi_html,
    bi_plain_label,
    render_blocks,
    render_inline,
    render_table_html,
    validate_bi_text,
    validate_blocks,
)

TEAM = "Spaarnestad HS 11"
KPI_METRICS = frozenset({"position", "points", "rally_margin", "ppm", "next_match"})
KPI_TONES = frozenset({"neutral", "primary", "good", "warn", "accent"})
NOTE_TONES = frozenset({"neutral", "up", "down"})
WEEKLY_WIDGETS = frozenset({
    "set_win_curve",
    "team_comparison",
    "set_conversion_table",
    "point_scenarios",
    "rally_diff_chart",
    "pooled_score_phases",
    "scorecard_fallback",
    "opponent_challenge_table",
})

_EN_MONTHS = ("", "Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
_EN_MONTHS_LONG = ("", "January", "February", "March", "April", "May", "June",
                   "July", "August", "September", "October", "November", "December")
_RU_MONTHS = ("", "янв.", "фев.", "мар.", "апр.", "мая", "июн.", "июл.", "авг.", "сен.", "окт.", "нояб.", "дек.")
_RU_MONTHS_LONG = ("", "января", "февраля", "марта", "апреля", "мая", "июня",
                   "июля", "августа", "сентября", "октября", "ноября", "декабря")
_EN_DAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
_RU_DAYS = ("Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс")


def _signed(val):
    if val is None:
        return "0"
    return f"+{val}" if val > 0 else ("−" + str(abs(val)) if val < 0 else "0")


def _signed_ascii(val):
    if val is None:
        return "0"
    return f"+{val}" if val > 0 else str(val)


def _fmt_num_ru(val_str):
    return val_str.replace(".", ",")


def _week_dates(week_str):
    y, w = map(int, week_str.split("-W"))
    monday = dt.date.fromisocalendar(y, w, 1)
    return monday, monday + dt.timedelta(days=6)


def _date_range_bi(monday, sunday):
    if monday.month == sunday.month and monday.year == sunday.year:
        en = f"{monday.day}–{sunday.day} {_EN_MONTHS_LONG[monday.month]} {monday.year}"
        ru = f"{monday.day}–{sunday.day} {_RU_MONTHS_LONG[monday.month]} {monday.year}"
    elif monday.year == sunday.year:
        en = f"{monday.day} {_EN_MONTHS[monday.month]} – {sunday.day} {_EN_MONTHS[sunday.month]} {sunday.year}"
        ru = f"{monday.day} {_RU_MONTHS[monday.month]} – {sunday.day} {_RU_MONTHS[sunday.month]} {sunday.year}"
    else:
        en = f"{monday.day} {_EN_MONTHS[monday.month]} {monday.year} – {sunday.day} {_EN_MONTHS[sunday.month]} {sunday.year}"
        ru = f"{monday.day} {_RU_MONTHS[monday.month]} {monday.year} – {sunday.day} {_RU_MONTHS[sunday.month]} {sunday.year}"
    return {"en": en, "ru": ru}


def _short_date_bi(d):
    return {
        "en": f"{d.day} {_EN_MONTHS[d.month]}",
        "ru": f"{d.day} {_RU_MONTHS[d.month]}",
    }


def _dt_bi(iso_str, *, include_tz=False):
    parsed = dt.datetime.fromisoformat(iso_str)
    tz = ""
    if include_tz and parsed.utcoffset() is not None:
        hrs = int(parsed.utcoffset().total_seconds() // 3600)
        tz = " CEST" if hrs == 2 else (" CET" if hrs == 1 else "")
    en = f"{_EN_DAYS[parsed.weekday()]} {parsed.day} {_EN_MONTHS[parsed.month]} · {parsed:%H:%M}{tz}"
    ru = f"{_RU_DAYS[parsed.weekday()]} {parsed.day} {_RU_MONTHS[parsed.month]} · {parsed:%H:%M}{tz}"
    return {"en": en, "ru": ru}


def _short_venue(venue):
    if not venue:
        return ""
    return venue.split(",")[0].strip()


def validate_weekly_editorial(editorial, metrics=None):
    """Validate weekly editorial.json payload strictly against block contract."""
    if not isinstance(editorial, dict):
        raise EditorialError("editorial.json must contain a JSON object")
    allowed_top = {
        "schema_version", "kind", "hero", "overview_blocks", "league",
        "next_match", "team_performance_blocks", "opponents_blocks", "edition_notes",
    }
    required_top = {
        "schema_version", "kind", "hero", "overview_blocks", "league",
        "next_match", "team_performance_blocks", "opponents_blocks",
    }
    missing = [k for k in sorted(required_top) if k not in editorial]
    if missing:
        raise EditorialError(f"editorial.json missing required field(s): {', '.join(missing)}")
    unknown = set(editorial.keys()) - allowed_top
    if unknown:
        raise EditorialError(f"editorial.json has unsupported field(s): {', '.join(sorted(unknown))}")
    if editorial["schema_version"] != 1:
        raise EditorialError(f"Unsupported schema_version: {editorial['schema_version']!r}")
    if editorial["kind"] != "weekly":
        raise EditorialError(f"Expected kind='weekly', got {editorial['kind']!r}")

    hero = editorial["hero"]
    if not isinstance(hero, dict):
        raise EditorialError("hero must be an object")
    unknown_hero = set(hero.keys()) - {"title", "lede", "kpis"}
    if unknown_hero:
        raise EditorialError(f"hero has unsupported field(s): {', '.join(sorted(unknown_hero))}")
    for req in ("title", "lede", "kpis"):
        if req not in hero:
            raise EditorialError(f"hero missing required field {req!r}")
    validate_bi_text(hero["title"], "hero.title", require_bilingual=True)
    validate_bi_text(hero["lede"], "hero.lede", require_bilingual=True)
    kpis = hero["kpis"]
    if not isinstance(kpis, list) or not (2 <= len(kpis) <= 4):
        raise EditorialError("hero.kpis must contain 2 to 4 items")
    for idx, item in enumerate(kpis):
        kpath = f"hero.kpis[{idx}]"
        if not isinstance(item, dict):
            raise EditorialError(f"{kpath}: expected object")
        if "metric" in item:
            if set(item.keys()) - {"metric", "tone"}:
                raise EditorialError(f"{kpath}: metric KPI allows only 'metric' and 'tone'")
            if item["metric"] not in KPI_METRICS:
                raise EditorialError(f"{kpath}.metric: unknown metric {item['metric']!r}")
            if item.get("tone", "neutral") not in KPI_TONES:
                raise EditorialError(f"{kpath}.tone: invalid value {item['tone']!r}")
        else:
            if "label" not in item or "value" not in item:
                raise EditorialError(f"{kpath}: custom KPI requires 'label' and 'value'")
            if set(item.keys()) - {"label", "value", "note", "tone", "note_tone"}:
                raise EditorialError(f"{kpath}: unsupported KPI fields")
            validate_bi_text(item["label"], f"{kpath}.label", require_bilingual=True)
            validate_bi_text(item["value"], f"{kpath}.value", require_bilingual=False)
            if "note" in item:
                validate_bi_text(item["note"], f"{kpath}.note", require_bilingual=False)
            if item.get("tone", "neutral") not in KPI_TONES:
                raise EditorialError(f"{kpath}.tone: invalid value {item['tone']!r}")
            if item.get("note_tone", "neutral") not in NOTE_TONES:
                raise EditorialError(f"{kpath}.note_tone: invalid value {item['note_tone']!r}")

    validate_blocks(editorial["overview_blocks"], allowed_widgets=WEEKLY_WIDGETS, allowed_types=_WEEKLY_BLOCK_TYPES, path="overview_blocks")

    league = editorial["league"]
    if not isinstance(league, dict):
        raise EditorialError("league must be an object")
    if "commentary" not in league:
        raise EditorialError("league missing required field 'commentary'")
    if set(league.keys()) - {"commentary", "fixture_notes", "schedule_note", "extra_blocks"}:
        raise EditorialError("league has unsupported field(s)")
    validate_bi_text(league["commentary"], "league.commentary", require_bilingual=True)
    if "fixture_notes" in league:
        notes = league["fixture_notes"]
        if not isinstance(notes, dict):
            raise EditorialError("league.fixture_notes must be an object")
        for key, val in notes.items():
            validate_bi_text(val, f"league.fixture_notes[{key!r}]", require_bilingual=True)
    if "schedule_note" in league:
        validate_bi_text(league["schedule_note"], "league.schedule_note", require_bilingual=True)
    if "extra_blocks" in league:
        validate_blocks(league["extra_blocks"], allowed_widgets=WEEKLY_WIDGETS, allowed_types=_WEEKLY_BLOCK_TYPES, path="league.extra_blocks")

    nm = editorial["next_match"]
    if not isinstance(nm, dict):
        raise EditorialError("next_match must be an object")
    if "blocks" not in nm:
        raise EditorialError("next_match missing required field 'blocks'")
    if set(nm.keys()) - {"title", "subtitle", "blocks"}:
        raise EditorialError("next_match has unsupported field(s)")
    if "title" in nm:
        validate_bi_text(nm["title"], "next_match.title", require_bilingual=True)
    if "subtitle" in nm:
        validate_bi_text(nm["subtitle"], "next_match.subtitle", require_bilingual=True)
    validate_blocks(nm["blocks"], allowed_widgets=WEEKLY_WIDGETS, allowed_types=_WEEKLY_BLOCK_TYPES, path="next_match.blocks")

    validate_blocks(editorial["team_performance_blocks"], allowed_widgets=WEEKLY_WIDGETS, allowed_types=_WEEKLY_BLOCK_TYPES, path="team_performance_blocks")
    validate_blocks(editorial["opponents_blocks"], allowed_widgets=WEEKLY_WIDGETS, allowed_types=_WEEKLY_BLOCK_TYPES, path="opponents_blocks")

    if "edition_notes" in editorial:
        notes = editorial["edition_notes"]
        if not isinstance(notes, list):
            raise EditorialError("edition_notes must be a list")
        for i, note in enumerate(notes):
            validate_bi_text(note, f"edition_notes[{i}]", require_bilingual=True)

    return editorial


def _next_hs11_fixture(metrics, opponent=None):
    fixtures = metrics.get("hs11_fixtures")
    if not isinstance(fixtures, list) or not fixtures:
        fixtures = [
            f for f in (metrics.get("fixtures") or [])
            if isinstance(f, dict) and TEAM in (f.get("home"), f.get("away"))
        ]
    candidates = [f for f in (fixtures or []) if isinstance(f, dict)]
    if opponent:
        for f in candidates:
            if opponent in (f.get("home"), f.get("away")):
                return f
    return candidates[0] if candidates else None


def _fixture_info(fixture):
    if not fixture:
        return None
    home_team = fixture.get("home", "")
    away_team = fixture.get("away", "")
    is_home = home_team == TEAM
    opponent = away_team if is_home else home_team
    url = str(fixture.get("url") or "")
    match_id = url.rstrip("/").split("/")[-1] if url else ""
    return {
        "opponent": str(opponent),
        "home": is_home,
        "home_team": str(home_team),
        "away_team": str(away_team),
        "date": str(fixture.get("date") or ""),
        "venue": str(fixture.get("venue") or ""),
        "short_venue": _short_venue(str(fixture.get("venue") or "")),
        "match_id": match_id,
        "url": url,
    }


def _standings_rows(metrics, next_opp=None):
    teams = metrics.get("teams") or {}
    changes = metrics.get("weekly_changes") or {}
    official = metrics.get("official_standings")
    raw_rows = []
    if isinstance(official, list) and official:
        for entry in official:
            if not isinstance(entry, dict) or "team" not in entry:
                continue
            name = str(entry["team"])
            t = teams.get(name, {})
            season = t.get("season", {}) if isinstance(t, dict) else {}
            ppm = float(entry.get("points_per_match") if entry.get("points_per_match") is not None else (season.get("points_per_match") or 0.0))
            played = int(entry.get("played") if entry.get("played") is not None else (season.get("played") or 0))
            wins = int(entry.get("wins") if entry.get("wins") is not None else (season.get("wins") or 0))
            losses = int(entry.get("losses") if entry.get("losses") is not None else (season.get("losses") or 0))
            sets_won = int(entry.get("sets_won") if entry.get("sets_won") is not None else (season.get("sets_won") or 0))
            sets_lost = int(entry.get("sets_lost") if entry.get("sets_lost") is not None else (season.get("sets_lost") or 0))
            set_diff = int(entry.get("set_diff") if entry.get("set_diff") is not None else (sets_won - sets_lost))
            r_for = int(entry.get("rally_for") if entry.get("rally_for") is not None else (season.get("rally_for") or 0))
            r_ag = int(entry.get("rally_against") if entry.get("rally_against") is not None else (season.get("rally_against") or 0))
            r_diff = int(entry.get("rally_diff") if entry.get("rally_diff") is not None else (r_for - r_ag))
            form = list(entry.get("recent_form") or season.get("recent_form") or [])
            ch = changes.get(name, {}) if isinstance(changes, dict) else {}
            raw_rows.append({
                "pos": int(entry.get("position") or 0),
                "pos_delta": int(ch.get("position_delta") or 0),
                "pts_delta": int(ch.get("points_delta") or 0),
                "rally_delta": int(ch.get("rally_diff_delta") or 0),
                "team": name,
                "played": played,
                "wins": wins,
                "losses": losses,
                "points": int(entry.get("points") if entry.get("points") is not None else (season.get("points") or 0)),
                "ppm": ppm,
                "sets_won": sets_won,
                "sets_lost": sets_lost,
                "set_diff": set_diff,
                "rally_for": r_for,
                "rally_against": r_ag,
                "rally_diff": r_diff,
                "heavy_losses": int(season.get("heavy_set_losses") or 0),
                "form": form,
                "is_ours": name == TEAM,
                "is_opp": bool(next_opp and name == next_opp),
            })
    else:
        ranking = metrics.get("reconstructed_ranking") or list(teams.keys())
        for idx, name in enumerate(ranking, start=1):
            t = teams.get(name, {})
            season = t.get("season", {}) if isinstance(t, dict) else {}
            ch = changes.get(name, {}) if isinstance(changes, dict) else {}
            raw_rows.append({
                "pos": int(t.get("reconstructed_position") or idx),
                "pos_delta": int(ch.get("position_delta") or 0),
                "pts_delta": int(ch.get("points_delta") or 0),
                "rally_delta": int(ch.get("rally_diff_delta") or 0),
                "team": str(name),
                "played": int(season.get("played") or 0),
                "wins": int(season.get("wins") or 0),
                "losses": int(season.get("losses") or 0),
                "points": int(season.get("points") or 0),
                "ppm": float(season.get("points_per_match") or 0.0),
                "sets_won": int(season.get("sets_won") or 0),
                "sets_lost": int(season.get("sets_lost") or 0),
                "set_diff": int(season.get("set_diff") or 0),
                "rally_for": int(season.get("rally_for") or 0),
                "rally_against": int(season.get("rally_against") or 0),
                "rally_diff": int(season.get("rally_diff") or 0),
                "heavy_losses": int(season.get("heavy_set_losses") or 0),
                "form": list(season.get("recent_form") or []),
                "is_ours": name == TEAM,
                "is_opp": bool(next_opp and name == next_opp),
            })
    ppm_sorted = sorted(raw_rows, key=lambda r: (-round(r["ppm"], 4), -r["points"], -r["set_diff"], -r["rally_diff"], r["pos"]))
    for rank, row in enumerate(ppm_sorted, start=1):
        row["ppm_rank"] = rank
    return raw_rows


def _last_week_matches(metrics, monday):
    start = monday - dt.timedelta(days=7)
    seen = {}
    for team_name, tdata in (metrics.get("teams") or {}).items():
        for m in (tdata.get("matches") or []):
            dstr = str(m.get("date") or "")
            if not dstr:
                continue
            mday = dt.datetime.fromisoformat(dstr).date()
            if not (start <= mday < monday):
                continue
            opp = str(m.get("opponent") or "")
            is_home = bool(m.get("home", True))
            scores = m.get("scores") or []
            if is_home:
                home_t, away_t = team_name, opp
                home_sets, away_sets = int(m.get("won") or 0), int(m.get("lost") or 0)
                pairs = [(int(s[0]), int(s[1])) for s in scores if len(s) == 2]
            else:
                home_t, away_t = opp, team_name
                home_sets, away_sets = int(m.get("lost") or 0), int(m.get("won") or 0)
                pairs = [(int(s[1]), int(s[0])) for s in scores if len(s) == 2]
            key = (mday.isoformat(), home_t, away_t)
            if key not in seen:
                seen[key] = {
                    "date": dstr,
                    "day": mday,
                    "home": home_t,
                    "away": away_t,
                    "home_sets": home_sets,
                    "away_sets": away_sets,
                    "scores": pairs,
                    "is_ours": TEAM in (home_t, away_t),
                }
    return sorted(seen.values(), key=lambda x: (x["date"], not x["is_ours"], x["home"]))


def _week_fixtures(metrics, monday):
    sunday = monday + dt.timedelta(days=7)
    out = []
    for f in (metrics.get("fixtures") or []):
        dstr = str(f.get("date") or "")
        if not dstr:
            continue
        fdt = dt.datetime.fromisoformat(dstr)
        if monday <= fdt.date() < sunday:
            url = str(f.get("url") or "")
            mid = url.rstrip("/").split("/")[-1] if url else ""
            out.append({
                "date": dstr,
                "dt": fdt,
                "home": str(f.get("home") or ""),
                "away": str(f.get("away") or ""),
                "venue": str(f.get("venue") or ""),
                "match_id": mid,
                "is_ours": TEAM in (f.get("home"), f.get("away")),
            })
    return sorted(out, key=lambda x: (x["date"], not x["is_ours"], x["home"]))


def _days_since_last(metrics, team_name, ref_date):
    matches = ((metrics.get("teams") or {}).get(team_name) or {}).get("matches") or []
    dated = []
    for m in matches:
        dstr = str(m.get("date") or "")
        if dstr:
            dated.append((dt.datetime.fromisoformat(dstr).date(), m))
    dated = [pair for pair in dated if pair[0] <= ref_date]
    if not dated:
        return None, None
    dated.sort(key=lambda x: x[0])
    last_day = dated[-1][0]
    return (ref_date - last_day).days, last_day


def _render_hero_kpis(hero, metrics, rows, next_fix, week_num):
    hs11_row = next((r for r in rows if r["is_ours"]), None)
    hs11 = (metrics.get("teams") or {}).get(TEAM, {})
    season = hs11.get("season", {})
    changes = (metrics.get("weekly_changes") or {}).get(TEAM, {})
    total_teams = len(rows) or 10
    prev_w = f"W{max(1, int(week_num) - 1)}"
    cards = []

    for item in hero["kpis"]:
        tone = item.get("tone", "neutral")
        cls = "kpi" if tone == "neutral" else f"kpi {('tint-primary' if tone == 'primary' else tone)}"
        if "metric" in item:
            m = item["metric"]
            if m == "position":
                pos = hs11_row["pos"] if hs11_row else hs11.get("reconstructed_position", "?")
                pdelta = int(changes.get("position_delta") or 0)
                if pdelta > 0:
                    note = {"en": f"+{pdelta} place vs {prev_w}", "ru": f"+{pdelta} место к {prev_w}"}
                    ncls = "note up"
                elif pdelta < 0:
                    note = {"en": f"{pdelta} place vs {prev_w}", "ru": f"{pdelta} место к {prev_w}"}
                    ncls = "note down"
                else:
                    note = {"en": f"PPM #{hs11_row['ppm_rank'] if hs11_row else '?'}", "ru": f"№{hs11_row['ppm_rank'] if hs11_row else '?'} по О/И"}
                    ncls = "note"
                label = {"en": "Position", "ru": "Место"}
                val_html = f"{pos}/{total_teams}"
            elif m == "points":
                pts = season.get("points", hs11_row["points"] if hs11_row else "?")
                delta = int(changes.get("points_delta") or 0)
                note = {"en": f"{_signed_ascii(delta)} this week", "ru": f"{_signed(delta)} за неделю"}
                ncls = "note up" if delta > 0 else "note"
                label = {"en": "Points", "ru": "Очки"}
                val_html = html.escape(str(pts))
            elif m == "rally_margin":
                rd = int(season.get("rally_diff") or 0)
                rdelta = int(changes.get("rally_diff_delta") or 0)
                rshare = float(season.get("rally_win_ratio") or 0.0) * 100.0
                note = {
                    "en": f"{_signed_ascii(rdelta)} this week · {rshare:.1f}% share",
                    "ru": f"{_signed(rdelta)} за неделю · {_fmt_num_ru(f'{rshare:.1f}%')}",
                }
                ncls = "note up" if rdelta > 0 else ("note down" if rdelta < 0 else "note")
                label = {"en": "Rally margin", "ru": "Разница мячей"}
                val_html = _signed(rd)
            elif m == "ppm":
                ppm = float(season.get("points_per_match") or 0.0)
                rank = hs11_row["ppm_rank"] if hs11_row else "?"
                note = {"en": f"PPM rank #{rank}/{total_teams}", "ru": f"№{rank}/{total_teams} по О/И"}
                ncls = "note"
                label = {"en": "Points / Match", "ru": "Очков за игру"}
                val_html = bi_html({"en": f"{ppm:.2f}", "ru": _fmt_num_ru(f"{ppm:.2f}")})
            elif m == "next_match":
                label = {"en": "Next Match", "ru": "Следующий матч"}
                if next_fix:
                    dt_bi = _dt_bi(next_fix["date"])
                    side_en = "Home" if next_fix["home"] else "Away"
                    side_ru = "Дома" if next_fix["home"] else "В гостях"
                    note = {"en": f"{dt_bi['en']} · {side_en}", "ru": f"{dt_bi['ru']} · {side_ru}"}
                    val_html = f'<span style="font-size:20px">{html.escape(next_fix["opponent"])}</span>'
                else:
                    note = {"en": "No fixture scheduled", "ru": "Матчей не запланировано"}
                    val_html = "—"
                ncls = "note"
            else:
                raise EditorialError(f"Unsupported metric KPI: {m!r}")
            cards.append(
                f'<div class="{cls}">'
                f'<div class="label">{bi_html(label)}</div>'
                f'<div class="value">{val_html}</div>'
                f'<div class="{ncls}">{bi_html(note)}</div>'
                f"</div>"
            )
        else:
            ntone = item.get("note_tone", "neutral")
            ncls = "note" if ntone == "neutral" else f"note {ntone}"
            note_html = f'<div class="{ncls}">{bi_html(item["note"])}</div>' if "note" in item else ""
            cards.append(
                f'<div class="{cls}">'
                f'<div class="label">{bi_html(item["label"])}</div>'
                f'<div class="value">{bi_html(item["value"])}</div>'
                f"{note_html}"
                f"</div>"
            )
    return f'<div class="kpis">{"".join(cards)}</div>'


def _widget_set_win_curve(ctx, params, caption):
    metrics = ctx["metrics"]
    opp = params.get("opponent") or (ctx["next_fix"]["opponent"] if ctx["next_fix"] else None)
    if not opp or opp not in (metrics.get("teams") or {}):
        raise EditorialError(f"set_win_curve: opponent {opp!r} missing from metrics.teams")
    hs11_t = metrics["teams"][TEAM]
    opp_t = metrics["teams"][opp]
    hs11_mp = int((hs11_t.get("season") or {}).get("played") or 0)
    opp_mp = int((opp_t.get("season") or {}).get("played") or 0)
    hs_sets = {int(s["number"]): s for s in (hs11_t.get("by_set") or [])}
    op_sets = {int(s["number"]): s for s in (opp_t.get("by_set") or [])}

    chart_top, chart_bottom = 20, 140
    height = chart_bottom - chart_top
    xs = [112, 224, 336, 448, 560]
    svg_parts = [
        f'<line x1="48" y1="{chart_top}" x2="620" y2="{chart_top}" stroke="var(--border)" stroke-dasharray="3 3"/>',
        f'<line x1="48" y1="80" x2="620" y2="80" stroke="var(--border)" stroke-dasharray="3 3"/>',
        f'<line x1="48" y1="{chart_bottom}" x2="620" y2="{chart_bottom}" stroke="var(--border)"/>',
        '<text x="10" y="24" fill="var(--muted)" font-size="12">100%</text>',
        '<text x="18" y="84" fill="var(--muted)" font-size="12">50%</text>',
        '<text x="26" y="144" fill="var(--muted)" font-size="12">0%</text>',
    ]
    for snum, cx in zip(range(1, 6), xs):
        s1 = hs_sets.get(snum, {"wins": 0, "played": 0, "win_ratio": 0.0})
        s2 = op_sets.get(snum, {"wins": 0, "played": 0, "win_ratio": 0.0})
        r1 = float(s1.get("win_ratio") or 0.0)
        r2 = float(s2.get("win_ratio") or 0.0)
        h1, h2 = round(r1 * height), round(r2 * height)
        y1, y2 = chart_bottom - h1, chart_bottom - h2
        w1 = "700" if r1 > r2 + 0.1 else "600"
        w2 = "700" if r2 > r1 + 0.1 else "600"
        x1 = cx - 34
        x2 = cx + 2
        svg_parts.append(
            f'<rect x="{x1}" y="{y1}" width="32" height="{h1}" rx="4" fill="var(--chart-1)"/>'
            f'<text x="{x1 + 16}" y="{y1 - 6}" text-anchor="middle" fill="var(--fg)" font-size="12" font-weight="{w1}">{r1 * 100:.1f}%</text>'
            f'<rect x="{x2}" y="{y2}" width="32" height="{h2}" rx="4" fill="var(--chart-2)"/>'
            f'<text x="{x2 + 16}" y="{y2 - 6}" text-anchor="middle" fill="var(--fg)" font-size="12" font-weight="{w2}">{r2 * 100:.1f}%</text>'
            f'<text x="{cx}" y="162" text-anchor="middle" fill="var(--muted)" font-size="12" font-weight="600" '
            f'data-i18n-en="Set {snum} ({s1["wins"]}/{s1["played"]} · {s2["wins"]}/{s2["played"]})" '
            f'data-i18n-ru="Сет {snum} ({s1["wins"]}/{s1["played"]} · {s2["wins"]}/{s2["played"]})">'
            f'S{snum} ({s1["wins"]}/{s1["played"]} · {s2["wins"]}/{s2["played"]})</text>'
        )

    title_bi = {"en": f"Set Win Rate by Set: HS11 vs {opp}", "ru": f"Процент побед по сетам: HS11 против {opp}"}
    aria = html.escape(f"Set win percentage comparison HS11 vs {opp}", quote=True)
    cap_html = f'<p class="muted">{bi_html(caption)}</p>' if caption else ""
    return (
        '<div class="chart-card"><div class="section-bar">'
        f"<h3>{bi_html(title_bi)}</h3>"
        '<div class="legend">'
        f'<span><i style="background:var(--chart-1)"></i> {bi_html({"en": f"HS11 ({hs11_mp} MP)", "ru": f"HS11 ({hs11_mp} игр)"})}</span>'
        f'<span><i style="background:var(--chart-2)"></i> {bi_html({"en": f"{opp} ({opp_mp} MP)", "ru": f"{opp} ({opp_mp} игр)"})}</span>'
        "</div></div>"
        f'<div class="chartscroll"><svg viewBox="0 0 640 185" style="min-width:460px" role="img" aria-label="{aria}">{"".join(svg_parts)}</svg></div>'
        f"{cap_html}</div>"
    )


def _widget_team_comparison(ctx, params, caption):
    metrics = ctx["metrics"]
    opp = params.get("opponent") or (ctx["next_fix"]["opponent"] if ctx["next_fix"] else None)
    if not opp or opp not in (metrics.get("teams") or {}):
        raise EditorialError(f"team_comparison: opponent {opp!r} missing")
    rows_map = {r["team"]: r for r in ctx["rows"]}
    r1, r2 = rows_map[TEAM], rows_map[opp]
    t1, t2 = metrics["teams"][TEAM], metrics["teams"][opp]
    s1, s2 = t1["season"], t2["season"]
    ref_day = dt.datetime.fromisoformat(ctx["next_fix"]["date"]).date() if ctx["next_fix"] and ctx["next_fix"].get("date") else ctx["monday"]
    d1, ld1 = _days_since_last(metrics, TEAM, ref_day)
    d2, ld2 = _days_since_last(metrics, opp, ref_day)

    def rec_bi(t):
        h = t.get("home") or {}
        a = t.get("away") or {}
        hw, hl, hrd = int(h.get("wins") or 0), int(h.get("losses") or 0), _signed(int(h.get("rally_diff") or 0))
        aw, al, ard = int(a.get("wins") or 0), int(a.get("losses") or 0), _signed(int(a.get("rally_diff") or 0))
        return {
            "en": f"Home {hw}–{hl} ({hrd}) · Away {aw}–{al} ({ard})",
            "ru": f"Дома {hw}–{hl} ({hrd}) · Гости {aw}–{al} ({ard})",
        }

    def form_bi(t, s):
        f = s.get("recent_form") or []
        l5 = t.get("last5") or {}
        l5ppm = float(l5.get("points_per_match") or 0.0)
        en_f = " ".join(f)
        ru_f = " ".join("В" if x == "W" else "П" for x in f)
        return {"en": f"{en_f} · {l5ppm:.2f}", "ru": f"{ru_f} · {_fmt_num_ru(f'{l5ppm:.2f}')}"}

    def days_bi(days, lday):
        if days is None or lday is None:
            return "—"
        sd = _short_date_bi(lday)
        return {"en": f"{days} days ({sd['en']})", "ru": f"{days} дн. ({sd['ru']})"}

    trows = [
        [
            {"en": "Official rank · PPM rank", "ru": "Место · Место по О/И"},
            {"en": f"#{r1['pos']} · PPM #{r1['ppm_rank']}", "ru": f"#{r1['pos']} · №{r1['ppm_rank']} О/И"},
            {"en": f"#{r2['pos']} · PPM #{r2['ppm_rank']}", "ru": f"#{r2['pos']} · №{r2['ppm_rank']} О/И"},
        ],
        [
            {"en": "Matches / wins · Points", "ru": "Игры / победы · Очки"},
            f"{r1['played']} / {r1['wins']} · {r1['points']}",
            f"{r2['played']} / {r2['wins']} · {r2['points']}",
        ],
        [
            {"en": "Points per match (PPM)", "ru": "Очки за матч (О/И)"},
            {"en": f"{r1['ppm']:.2f}", "ru": _fmt_num_ru(f"{r1['ppm']:.2f}")},
            {"en": f"{r2['ppm']:.2f}", "ru": _fmt_num_ru(f"{r2['ppm']:.2f}")},
        ],
        [
            {"en": "Set share · Rally share", "ru": "Доля сетов · Доля мячей"},
            f"{float(s1.get('set_win_ratio') or 0)*100:.1f}% ({r1['sets_won']}–{r1['sets_lost']}) · {float(s1.get('rally_win_ratio') or 0)*100:.1f}%",
            f"{float(s2.get('set_win_ratio') or 0)*100:.1f}% ({r2['sets_won']}–{r2['sets_lost']}) · {float(s2.get('rally_win_ratio') or 0)*100:.1f}%",
        ],
        [{"en": "Rally differential", "ru": "Разница мячей"}, _signed(r1["rally_diff"]), _signed(r2["rally_diff"])],
        [{"en": "Home / Away record", "ru": "Дома / В гостях"}, rec_bi(t1), rec_bi(t2)],
        [{"en": "Last five · Last5 PPM", "ru": "5 игр · О/И за 5 игр"}, form_bi(t1, s1), form_bi(t2, s2)],
        [
            {"en": "Heavy set losses · Set SD", "ru": "Крупн. поражения · Разброс"},
            f"{r1['heavy_losses']} · {float(s1.get('set_margin_sd') or 0):.3f}",
            f"{r2['heavy_losses']} · {float(s2.get('set_margin_sd') or 0):.3f}",
        ],
        [{"en": "Days since last match", "ru": "Дней без игры"}, days_bi(d1, ld1), days_bi(d2, ld2)],
    ]
    return render_table_html(
        [{"en": "Metric", "ru": "Показатель"}, "HS11", opp],
        trows,
        fit=True,
        aria_label={"en": f"Team comparison HS11 vs {opp}", "ru": f"Сравнение HS11 и {opp}"},
        caption=caption,
    )


def _widget_set_conversion_table(ctx, params, caption):
    metrics = ctx["metrics"]
    opp = params.get("opponent") or (ctx["next_fix"]["opponent"] if ctx["next_fix"] else None)
    if not opp or opp not in (metrics.get("teams") or {}):
        raise EditorialError(f"set_conversion_table: opponent {opp!r} missing")
    s1 = {int(s["number"]): s for s in (metrics["teams"][TEAM].get("by_set") or [])}
    s2 = {int(s["number"]): s for s in (metrics["teams"][opp].get("by_set") or [])}
    trows = []
    for n in range(1, 6):
        a = s1.get(n, {"wins": 0, "played": 0, "win_ratio": 0.0})
        b = s2.get(n, {"wins": 0, "played": 0, "win_ratio": 0.0})
        trows.append([
            str(n),
            f"{a['wins']}/{a['played']} · {float(a.get('win_ratio') or 0)*100:.1f}%",
            f"{b['wins']}/{b['played']} · {float(b.get('win_ratio') or 0)*100:.1f}%",
        ])
    return render_table_html(
        [{"en": "Set", "ru": "Сет"}, "HS11", opp],
        trows,
        fit=True,
        aria_label={"en": f"Set conversion table vs {opp}", "ru": f"Конверсия по сетам против {opp}"},
        caption=caption,
    )


def _widget_point_scenarios(ctx, params, caption):
    opp = params.get("opponent") or (ctx["next_fix"]["opponent"] if ctx["next_fix"] else None)
    rows_map = {r["team"]: r for r in ctx["rows"]}
    if not opp or opp not in rows_map:
        raise EditorialError(f"point_scenarios: opponent {opp!r} missing")
    p_us = rows_map[TEAM]["points"]
    p_them = rows_map[opp]["points"]
    outcomes = ((4, 0, 5, 0), (3, 1, 4, 1), (3, 2, 3, 2), (2, 3, 2, 3), (1, 3, 1, 4), (0, 4, 0, 5))
    trows = []
    for a, b, pa, pb in outcomes:
        nu, nt = p_us + pa, p_them + pb
        trows.append([f"{a}–{b}", str(nu), str(nt), _signed(nu - nt)])
    short_opp = opp.split()[0]
    return render_table_html(
        [
            {"en": f"Result HS11–{short_opp}", "ru": f"Счёт HS11–{short_opp}"},
            "HS11",
            opp,
            {"en": f"Gap HS11−{short_opp}", "ru": f"Разница HS11−{short_opp}"},
        ],
        trows,
        fit=True,
        aria_label={"en": f"Competition-point scenarios vs {opp}", "ru": f"Сценарии очков против {opp}"},
        caption=caption,
    )


def _widget_rally_diff_chart(ctx, params, caption):
    rows = ctx["rows"]
    max_abs = max([abs(r["rally_diff"]) for r in rows] + [1])
    cap = caption or {"en": "Nevobo official signed rally differential across all 10 teams", "ru": "Официальная разница мячей по всем 10 командам (Nevobo)"}
    lines = []
    for r in rows:
        diff = r["rally_diff"]
        w = max(0.5, (abs(diff) / max_abs) * 105.0)
        if diff >= 0:
            x = 110.0
            fill = "var(--chart-1)"
        else:
            x = 110.0 - w
            fill = "var(--chart-2)"
        s = _signed_ascii(diff)
        label = html.escape(f"{r['team']} {s}", quote=True)
        name_html = f"<strong>{html.escape(r['team'])}</strong>" if r["is_ours"] else html.escape(r["team"])
        lines.append(
            f'<div class="rd-row">'
            f"<span>{name_html}</span>"
            f'<svg viewBox="0 0 220 20" role="img" aria-label="{label}">'
            f'<line x1="110" y1="0" x2="110" y2="20" stroke="var(--muted)"/>'
            f'<rect x="{x:.3f}" y="3" width="{w:.3f}" height="14" rx="2" fill="{fill}"/>'
            f"</svg>"
            f"<strong>{s}</strong>"
            f"</div>"
        )
    return f'<figure><figcaption>{bi_html(cap)}</figcaption><div>{"".join(lines)}</div></figure>'


def _widget_pooled_score_phases(ctx, params, caption):
    metrics = ctx["metrics"]
    season_key = ctx["season"]
    seasons = (metrics.get("recording_analytics") or {}).get("seasons") or {}
    sdata = seasons.get(season_key) or (next(iter(seasons.values())) if seasons else {})
    phases = sdata.get("by_score_phase")
    if not isinstance(phases, dict):
        raise EditorialError("pooled_score_phases: recording_analytics.seasons.by_score_phase missing")
    labels = (
        ("opening", {"en": "Opening 0–7", "ru": "Начало 0–7"}),
        ("middle", {"en": "Middle 8–15", "ru": "Середина 8–15"}),
        ("closing", {"en": "Closing 16+", "ru": "Концовка 16+"}),
    )
    trows = []
    for key, bi_lbl in labels:
        p = phases.get(key) or {}
        so = p.get("sideout") or {}
        bp = p.get("breakpoint") or {}
        trows.append([
            bi_lbl,
            f"{so.get('won', 0)}/{so.get('attempts', 0)} · {float(so.get('rate') or 0)*100:.1f}%",
            f"{bp.get('won', 0)}/{bp.get('attempts', 0)} · {float(bp.get('rate') or 0)*100:.1f}%",
        ])
    return render_table_html(
        [
            {"en": "Score phase", "ru": "Фаза по счёту"},
            {"en": "Side-out", "ru": "Съём"},
            {"en": "Break-point", "ru": "Очки на подаче"},
        ],
        trows,
        fit=True,
        aria_label={"en": "Score phase breakdown", "ru": "Сводка фаз по счёту"},
        caption=caption,
    )


def _widget_scorecard_fallback(ctx, params, caption):
    bundle = ctx["bundle"]
    if not isinstance(bundle, dict):
        raise EditorialError("scorecard_fallback requires authoring bundle under data/authoring/<season>/<week>.json")
    if not ctx.get("bundle_pinned"):
        # Unpinned (working-tree) bundle: refuse when it carries knowledge newer
        # than the report's pinned cutoff, which would silently change an
        # already published report on the next site build.
        bcut = str(bundle.get("knowledge_cutoff") or "")
        mcut = str((ctx.get("meta") or {}).get("knowledge_cutoff") or "")
        if bcut and mcut and bcut > mcut:
            raise EditorialError(
                "scorecard_fallback: the working-tree authoring bundle (knowledge_cutoff "
                f"{bcut}) is newer than this report's pinned cutoff {mcut}; rendering it "
                "would change an already published report. Read the bundle at the archive's "
                "source_revision (full git history) or archive the exact bundle used."
            )
    mi = bundle.get("match_insights") or {}
    req_mid = str(params.get("match_id") or "")
    req_sets = set(int(s) for s in params["sets"]) if "sets" in params else None
    mids = [req_mid] if req_mid else sorted(mi.keys())
    figures = []
    all_runs = []

    for mid in mids:
        ins = (mi.get(mid) or {}).get("insights") or {}
        for s in (ins.get("sets") or []):
            snum = int(s.get("set") or 0)
            if req_sets and snum not in req_sets:
                continue
            sc = s.get("scorecard")
            if not isinstance(sc, dict):
                continue
            tl = sc.get("timeline") or []
            if not tl:
                continue
            margins = [0] + [int(ev["after"][0]) - int(ev["after"][1]) for ev in tl]
            limit = max(8, max(abs(x) for x in margins))
            y_mid = 100.0
            y_span = 80.0
            x_left, x_right = 38.0, 618.0
            total_ev = max(len(tl), 1)
            pts = []
            dots = []
            for idx, m in enumerate(margins):
                x = x_left + (idx / total_ev) * (x_right - x_left)
                y = y_mid - (m / limit) * y_span
                pts.append(f"{x:.1f},{y:.1f}".rstrip("0").rstrip(".") if "." in f"{x:.1f}" else f"{x:.1f},{y:.1f}")
                if idx > 0 and tl[idx - 1].get("type") == "correction":
                    dots.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4" fill="var(--chart-2)"/>')
            sc_fin = sc.get("scorecard_final") or [0, 0]
            ref_fin = sc.get("chronological_reference_final") or [0, 0]
            fig_cap = {
                "en": f"Set {snum} · scorecard {sc_fin[0]}–{sc_fin[1]}; reference {ref_fin[0]}–{ref_fin[1]}",
                "ru": f"Сет {snum} · табло {sc_fin[0]}–{sc_fin[1]}; справочно {ref_fin[0]}–{ref_fin[1]}",
            }
            svg = (
                f'<svg viewBox="0 0 650 210" style="min-width:650px" role="img" aria-label="Scorecard set {snum}">'
                f'<line x1="38" y1="100" x2="618" y2="100" stroke="var(--muted)"/>'
                f'<text fill="var(--muted)" x="30" y="184" font-size="12" text-anchor="end">-{limit}</text>'
                f'<text fill="var(--muted)" x="30" y="104" font-size="12" text-anchor="end">0</text>'
                f'<text fill="var(--muted)" x="30" y="24" font-size="12" text-anchor="end">+{limit}</text>'
                f'<polyline points="{" ".join(pts)}" fill="none" stroke="var(--fg)" stroke-width="2"/>'
                f'{"".join(dots)}'
                f'<text fill="var(--muted)" x="38" y="200" font-size="12" text-anchor="middle">0</text>'
                f'<text fill="var(--muted)" x="328" y="200" font-size="12" text-anchor="middle">{len(tl)//2}</text>'
                f'<text fill="var(--muted)" x="618" y="200" font-size="12" text-anchor="middle">{len(tl)}</text>'
                f"</svg>"
            )
            figures.append(f'<figure><figcaption>{bi_html(fig_cap)}</figcaption><div class="tscroll" tabindex="0">{svg}</div></figure>')

            corr = int(sc.get("corrections") or 0)
            defi = int(sc.get("largest_displayed_deficit") or 0)
            lead = int(sc.get("largest_displayed_lead") or 0)
            vlog, vexp = int(sc.get("video_logged") or 0), int(sc.get("video_expected") or 0)
            ep_en = "Endpoint conflict is retained, no rate promotion." if sc.get("endpoint_conflict") else "No endpoint conflict."
            ep_ru = "Расхождение итогов сохранено, показатели не повышены." if sc.get("endpoint_conflict") else "Расхождения итогов нет."
            figures.append(
                f"<p>{bi_html({'en': f'Set {snum}: {len(tl)} board events, {corr} corrections (orange), largest displayed deficit {defi}, lead {lead}; video {vlog}/{vexp}. Horizontal axis is event number, not rally number. {ep_en}', 'ru': f'Сет {snum}: {len(tl)} событий табло, {corr} исправлений (оранжевые метки), максимальное отставание {defi}, преимущество {lead}; видео {vlog}/{vexp}. Ось X — номер события, не розыгрыша. {ep_ru}'})}</p>"
            )
            runs = sc.get("runs")
            if runs is None:
                figures.append(
                    f"<p>{bi_html({'en': 'Run counts withheld because a correction cannot be resolved locally. Display checkpoints remain useful.', 'ru': 'Число очков в серии не рассчитывается: одно исправление не разрешается локально. Показания табло остаются полезными.'})}</p>"
                )
            elif isinstance(runs, list):
                opp_short = str(ins.get("opponent") or "Opponent").split()[0]
                for r in runs:
                    side_bi = {"en": "HS11" if r["side"] == "us" else opp_short, "ru": "HS11" if r["side"] == "us" else opp_short}
                    b = r["before"]
                    a = r["after"]
                    all_runs.append([side_bi, f"{b[0]}–{b[1]} → {a[0]}–{a[1]}", str(r["length"])])

    if not figures:
        raise EditorialError("scorecard_fallback: no scorecard sets found in authoring bundle")
    if all_runs:
        figures.append(
            render_table_html(
                [{"en": "Side", "ru": "Сторона"}, {"en": "From → to", "ru": "От → до"}, {"en": "Entries", "ru": "Записи"}],
                all_runs,
                fit=True,
                aria_label={"en": "Correction-resolved scoring entries", "ru": "Записи очков с учётом исправлений"},
                caption={"en": "Correction-resolved scoring entries, not verified video rallies", "ru": "Записи очков с учётом исправлений, не подтверждённые видео розыгрыши"},
            )
        )
    if caption:
        figures.append(f'<p class="small">{bi_html(caption)}</p>')
    return "".join(figures)


def _widget_opponent_challenge_table(ctx, params, caption):
    metrics = ctx["metrics"]
    diff = metrics.get("difficulty") or {}
    teams = metrics.get("teams") or {}
    next_opp = ctx["next_fix"]["opponent"] if ctx["next_fix"] else None
    next_dates = {}
    for f in (metrics.get("hs11_fixtures") or []):
        opp = f["away"] if f.get("home") == TEAM else f.get("home")
        if opp and opp not in next_dates and f.get("date"):
            next_dates[opp] = str(f["date"])[:10]

    ordered = sorted(diff.items(), key=lambda kv: (-float(kv[1].get("score") or 0), kv[0]))
    trows = []
    for name, d in ordered:
        score = float(d.get("score") or 0.0)
        delta = float(d.get("delta") or 0.0)
        prior = score - delta
        t = teams.get(name) or {}
        ppm = float((t.get("season") or {}).get("points_per_match") or 0.0)
        l5 = float((t.get("last5") or {}).get("points_per_match") or 0.0)
        nd = next_dates.get(name, "—")
        row = {"cells": [name, f"{score:.2f}", f"{prior:.2f}", f"{delta:+.2f}", f"{ppm:.2f}", f"{l5:.2f}", nd]}
        if next_opp and name == next_opp:
            row["row_class"] = "row-opp"
        trows.append(row)
    return render_table_html(
        [
            {"en": "Opponent", "ru": "Соперник"},
            {"en": "Now", "ru": "Сейчас"},
            {"en": "Prior", "ru": "Ранее"},
            "Δ",
            {"en": "PPM", "ru": "О/И"},
            {"en": "Last5 PPM", "ru": "О/И 5"},
            {"en": "Next vs HS11", "ru": "След. с HS11"},
        ],
        trows,
        fit=True,
        aria_label={"en": "9-team challenge heuristic table", "ru": "Таблица индекса сложности 9 соперников"},
        caption=caption,
    )


def _render_widget(block, ctx):
    wname = block["widget"]
    params = block.get("params") or {}
    caption = block.get("caption")
    dispatch = {
        "set_win_curve": _widget_set_win_curve,
        "team_comparison": _widget_team_comparison,
        "set_conversion_table": _widget_set_conversion_table,
        "point_scenarios": _widget_point_scenarios,
        "rally_diff_chart": _widget_rally_diff_chart,
        "pooled_score_phases": _widget_pooled_score_phases,
        "scorecard_fallback": _widget_scorecard_fallback,
        "opponent_challenge_table": _widget_opponent_challenge_table,
    }
    return dispatch[wname](ctx, params, caption)


def _render_league_section(editorial, ctx):
    metrics = ctx["metrics"]
    monday = ctx["monday"]
    week_str = ctx["week"]
    week_num = int(week_str.split("-W")[1])
    prev_w = f"W{max(1, week_num - 1)}"
    w_short = f"W{week_num}"
    rows = ctx["rows"]
    completed = metrics.get("completed_matches")

    st_rows = []
    for r in rows:
        delta = _signed_ascii(r["pos_delta"])
        row = {
            "cells": [
                str(r["pos"]),
                delta,
                r["team"],
                str(r["played"]),
                str(r["points"]),
                f"{r['ppm']:.2f}",
                f"#{r['ppm_rank']}",
            ]
        }
        if r["is_ours"]:
            row["row_class"] = "ours"
        elif r["is_opp"]:
            row["row_class"] = "row-opp"
        st_rows.append(row)
    standings_html = render_table_html(
        [
            {"en": "#", "ru": "№"},
            "Δ",
            {"en": "Team", "ru": "Команда"},
            {"en": "MP", "ru": "И"},
            {"en": "Pts", "ru": "О"},
            {"en": "PPM", "ru": "О/И"},
            {"en": "PPM #", "ru": "№ О/И"},
        ],
        st_rows,
        fit=False,
        aria_label={"en": "League standings with official rank and PPM rank", "ru": "Турнирная таблица с официальным местом и местом по О/И"},
    )

    lw_matches = _last_week_matches(metrics, monday)
    lw_items = []
    for m in lw_matches:
        li_cls = ' class="lw-ours"' if m["is_ours"] else ""
        sets_str = " · ".join(f"{a}–{b}" for a, b in m["scores"])
        lw_items.append(
            f'<li{li_cls}><div><span class="lw-match">{html.escape(m["home"])} — {html.escape(m["away"])}</span>'
            f'<span class="lw-sets">{sets_str}</span></div>'
            f'<span class="lw-score">{m["home_sets"]}–{m["away_sets"]}</span></li>'
        )
    lw_card = (
        '<div class="lw-card">'
        f'<h3>{bi_html({"en": f"Last Week Matches ({prev_w})", "ru": f"Матчи прошлой недели ({prev_w})"})}</h3>'
        f'<ul class="lw-list">{"".join(lw_items)}</ul>'
        f'<div class="muted"><p>{bi_html(editorial["league"]["commentary"])}</p></div>'
        "</div>"
    )

    ext_rows = []
    for r in rows:
        en_f = " ".join(r["form"])
        ru_f = " ".join("В" if x == "W" else "П" for x in r["form"])
        row = {
            "cells": [
                r["team"],
                f"{r['wins']}–{r['losses']}",
                _signed_ascii(r["set_diff"]),
                _signed_ascii(r["rally_diff"]),
                str(r["heavy_losses"]),
                {"en": en_f, "ru": ru_f},
            ]
        }
        if r["is_ours"]:
            row["row_class"] = "ours"
        elif r["is_opp"]:
            row["row_class"] = "row-opp"
        ext_rows.append(row)
    ext_table = render_table_html(
        [
            {"en": "Team", "ru": "Команда"},
            {"en": "W–L", "ru": "В–П"},
            {"en": "Set Δ", "ru": "Δ сетов"},
            {"en": "Rally Δ", "ru": "Δ мячей"},
            {"en": "Heavy losses", "ru": "Крупн. пор."},
            {"en": "Last 5", "ru": "5 игр"},
        ],
        ext_rows,
        fit=True,
        aria_label={"en": "Extended team metrics", "ru": "Расширенные показатели 10 команд"},
    )

    f_notes = editorial["league"].get("fixture_notes") or {}
    w_fixtures = _week_fixtures(metrics, monday)
    fix_rows = []
    for fx in w_fixtures:
        dt_str = fx["dt"].strftime("%Y-%m-%d %H:%M")
        match_lbl = f"{fx['home']} — {fx['away']}"
        key1 = fx["match_id"]
        key2 = f"{fx['home']} - {fx['away']}"
        key3 = f"{fx['home']} — {fx['away']}"
        note = f_notes.get(key1) or f_notes.get(key2) or f_notes.get(key3) or {"en": _short_venue(fx["venue"]), "ru": _short_venue(fx["venue"])}
        row = {"cells": [dt_str, match_lbl, note]}
        if fx["is_ours"]:
            row["row_class"] = "ours"
        fix_rows.append(row)

    fix_html = ""
    if fix_rows:
        dr_bi = _date_range_bi(monday, ctx["sunday"])
        dr_en, dr_ru = dr_bi["en"], dr_bi["ru"]
        fix_html = (
            f'<p class="small">{bi_html({"en": f"Monday–Sunday {w_short} fixtures ({dr_en})", "ru": f"Расписание {w_short} ({dr_ru})"})}</p>'
            + render_table_html(
                [
                    {"en": "Date / time CET", "ru": "Дата / время CET"},
                    {"en": "Match", "ru": "Матч"},
                    {"en": "Race impact & venue", "ru": "Влияние на таблицу и зал"},
                ],
                fix_rows,
                fit=True,
                aria_label={"en": f"{w_short} fixtures", "ru": f"Расписание {w_short}"},
            )
        )
    sched_note = editorial["league"].get("schedule_note")
    sched_html = f'<p class="muted">{bi_html(sched_note)}</p>' if sched_note else ""
    extra_html = render_blocks(editorial["league"].get("extra_blocks") or [], lambda b: _render_widget(b, ctx))
    cutoff_bi = _short_date_bi(dt.date.fromisoformat(metrics["cutoff_exclusive"]))
    cut_en, cut_ru = cutoff_bi["en"], cutoff_bi["ru"]
    comp_txt = f" ({completed} matches)" if completed is not None else ""
    comp_ru = f" ({completed} матч)" if completed is not None else ""
    cnt_tbl = "2 tables" if fix_rows else "1 table"
    cnt_ru = "2 таблицы" if fix_rows else "1 таблица"

    return (
        '<section class="card" id="league" aria-labelledby="league-h">'
        '<div class="section-bar">'
        f'<h2 id="league-h">{bi_html({"en": "League Standings & Past Week Results", "ru": "Турнирная таблица и матчи недели"})}</h2>'
        f'<span class="muted">{bi_html({"en": f"Official Nevobo order · {cut_en} cutoff{comp_txt}", "ru": f"Порядок Nevobo · срез {cut_ru}{comp_ru}"})}</span>'
        "</div>"
        f'<div class="league-grid"><div>{standings_html}</div>{lw_card}</div>'
        "<details><summary>"
        f'<span>{bi_html({"en": f"Extended 10-team metrics (W–L, sets, rallies, heavy losses, form) & {w_short} schedule", "ru": f"Расширенные показатели 10 команд и расписание недели {w_short}"})}</span>'
        f'<span class="summary-meta">{bi_html({"en": cnt_tbl, "ru": cnt_ru})}</span>'
        f'</summary><div class="drawer-body">{ext_table}{fix_html}{sched_html}</div></details>'
        f"{extra_html}"
        "</section>"
    )


def _render_edition_footer(editorial, metrics, meta, week_str):
    edition = str(meta.get("edition") or "original")
    ed_bi = {
        "original": {"en": "Original", "ru": "Исходная"},
        "revised": {"en": "Revised", "ru": "Обновлено"},
        "reconstructed": {"en": "Reconstructed", "ru": "Восстановлено"},
    }.get(edition, {"en": edition.title(), "ru": edition})
    gen_date = str(meta.get("generated_at") or "")[:10]
    src_rev = str(metrics.get("source_revision") or meta.get("source_revision") or "")
    cutoff = str(meta.get("knowledge_cutoff") or metrics.get("knowledge_cutoff") or "")
    completed = metrics.get("completed_matches", "?")
    meta_pill = {"en": f"{ed_bi['en']} · {gen_date}", "ru": f"{ed_bi['ru']} · {gen_date}"} if gen_date else ed_bi

    reason = meta.get("editorial_reason")
    reason_en = f" ({reason})" if reason else ""
    reason_ru = f" ({reason})" if reason else ""
    p1_en = f"**{ed_bi['en']} edition{reason_en}:** Source snapshot `{src_rev}` (cutoff `{cutoff}`, {completed} completed matches)."
    p1_ru = f"**Версия {ed_bi['ru']}{reason_ru}:** срез `{src_rev}` (граница `{cutoff}`, {completed} завершённых матчей)."

    notes_html = [f"<p>{bi_html({'en': p1_en, 'ru': p1_ru})}</p>"]
    rv = metrics.get("revision_verification")
    if isinstance(rv, dict) and rv.get("pinned_main_sha"):
        rsha = rv["pinned_main_sha"]
        rc = rv.get("readiness_checked_at") or rv.get("verified_at") or ""
        notes_html.append(
            f"<p>{bi_html({'en': f'**Verification pin:** `{rsha}` ({rc}).', 'ru': f'**Подтверждённая ревизия:** `{rsha}` ({rc}).'})}</p>"
        )
    for note in (editorial.get("edition_notes") or []):
        notes_html.append(f"<p>{bi_html(note)}</p>")

    season = f"{dt.date.fromisoformat(metrics['cutoff_exclusive']).year}-{(dt.date.fromisoformat(metrics['cutoff_exclusive']).year + 1) % 100:02d}" if "season" not in meta else meta["season"]
    snap_url = f"https://github.com/glamcoder/heren11-analytics/blob/{src_rev}/data/analytics/history/2026-27/{week_str}.json" if src_rev else ""
    links = []
    if snap_url:
        links.append(f'<a href="{html.escape(snap_url, quote=True)}">{bi_html({"en": "Pinned league snapshot", "ru": "Срез лиги"})}</a>')
    links_html = f'<p>{" · ".join(links)}</p>' if links else ""

    return (
        '<footer class="report-footer"><details id="edition-history"><summary>'
        f'<span>{bi_html({"en": "Data freshness, cutoffs & edition history", "ru": "Свежесть данных, границы среза и история версий"})}</span>'
        f'<span class="summary-meta">{bi_html(meta_pill)}</span>'
        f'</summary><div class="drawer-body">{"".join(notes_html)}{links_html}</div></details></footer>'
    )


def render_weekly_report(folder, metrics, meta, *, data_root=None, reviews=None):
    """Render a complete responsive weekly HTML report from editorial.json + metrics.json."""
    ed_path = Path(folder) / "editorial.json"
    editorial = json.loads(ed_path.read_text(encoding="utf-8"))
    validate_weekly_editorial(editorial, metrics)

    week_str = str(meta.get("week") or Path(folder).name)
    season = Path(folder).parent.name
    monday, sunday = _week_dates(week_str)
    next_fix = _fixture_info(_next_hs11_fixture(metrics))
    rows = _standings_rows(metrics, next_fix["opponent"] if next_fix else None)

    bundle = None
    bundle_pinned = False
    bpath = (Path(data_root) / "authoring" / season / f"{week_str}.json") if data_root else None
    src_rev = str(meta.get("source_revision") or "")
    if src_rev:
        # Pin the authoring bundle to the archive's source revision so a later
        # `authoring_bundle.py --from-readiness` regeneration of the same weekly
        # path can never silently change an already published report.
        pinned_bytes = None
        bundle_rel = f"data/authoring/{season}/{week_str}.json"
        # Prefer the repository that owns the rendered archive; fall back to the
        # repository this renderer ships in (same project in practice).
        for git_cwd in (Path(folder).resolve(), Path(__file__).resolve().parent.parent):
            probe = subprocess.run(
                ["git", "show", f"{src_rev}:{bundle_rel}"],
                capture_output=True,
                cwd=git_cwd,
            )
            if probe.returncode == 0:
                pinned_bytes = probe.stdout
                break
        if pinned_bytes is not None:
            try:
                bundle = json.loads(pinned_bytes)
                bundle_pinned = True
            except ValueError as exc:
                raise EditorialError(f"Pinned authoring bundle at {src_rev} is unreadable: {exc}")
    if bundle is None and bpath is not None and bpath.is_file():
        bundle = json.loads(bpath.read_text(encoding="utf-8"))

    ctx = {
        "metrics": metrics,
        "meta": meta,
        "week": week_str,
        "season": season,
        "monday": monday,
        "sunday": sunday,
        "next_fix": next_fix,
        "rows": rows,
        "bundle": bundle,
        "bundle_pinned": bundle_pinned,
        "reviews": reviews or [],
    }
    w_renderer = lambda b: _render_widget(b, ctx)

    w_num = int(week_str.split("-W")[1])
    eyebrow = {"en": f"Championship Intelligence · {week_str}", "ru": f"Аналитика чемпионата · {week_str}"}
    drange = _date_range_bi(monday, sunday)
    hero = editorial["hero"]
    hero_html = (
        '<article class="hero-card">'
        f'<div class="hero-top"><p class="eyebrow">{bi_html(eyebrow)}</p><span class="muted">{bi_html(drange)}</span></div>'
        f'<h1>{bi_html(hero["title"])}</h1>'
        f'<p class="lede">{bi_html(hero["lede"])}</p>'
        f'{_render_hero_kpis(hero, metrics, rows, next_fix, w_num)}'
        "</article>"
    )
    overview_html = (
        '<section class="accordion-stack" id="overview" aria-label="Weekly overview">'
        f'{hero_html}{render_blocks(editorial["overview_blocks"], w_renderer)}'
        "</section>"
    )

    league_html = _render_league_section(editorial, ctx)

    nm = editorial["next_match"]
    opp_name = next_fix["opponent"] if next_fix else "Upcoming Opponent"
    nm_title = nm.get("title") or {"en": f"Next Match Briefing · vs {opp_name}", "ru": f"Подготовка к следующему матчу · против {opp_name}"}
    if "subtitle" in nm:
        nm_sub = nm["subtitle"]
    elif next_fix:
        dt_bi = _dt_bi(next_fix["date"], include_tz=True)
        diff_score = ((metrics.get("difficulty") or {}).get(opp_name) or {}).get("score")
        sc_en = f" · Challenge {diff_score:.2f}/10 (heuristic, not a win probability)." if diff_score is not None else "."
        sc_ru = f" · Сложность {_fmt_num_ru(f'{diff_score:.2f}')}/10 (эвристика, не вероятность исхода)." if diff_score is not None else "."
        mid_txt = f"Nevobo {next_fix['match_id']} · " if next_fix["match_id"] else ""
        nm_sub = {
            "en": f"{mid_txt}{dt_bi['en']} · {next_fix['short_venue']}{sc_en}",
            "ru": f"{mid_txt}{dt_bi['ru']} · зал {next_fix['short_venue']}{sc_ru}",
        }
    else:
        nm_sub = {"en": "No HS11 fixture in this window.", "ru": "В эту неделю матчей HS11 нет."}
    nm_blocks = render_blocks(nm["blocks"], w_renderer)
    toggle_btn = (
        '<button type="button" class="btn-outline" data-toggle-all="next-match" aria-expanded="false">'
        f'<span class="exp-lbl">{bi_html({"en": "Expand all", "ru": "Развернуть все"})}</span>'
        f'<span class="col-lbl" hidden>{bi_html({"en": "Collapse all", "ru": "Свернуть все"})}</span>'
        "</button>"
    )
    next_match_html = (
        '<section class="accordion-stack" id="next-match" aria-labelledby="next-match-h">'
        '<div class="section-bar">'
        f'<div><h2 id="next-match-h">{bi_html(nm_title)}</h2>'
        f'<p class="muted" style="margin:2px 0 0">{bi_html(nm_sub)}</p></div>'
        f"{toggle_btn}"
        "</div>"
        f"{nm_blocks}"
        "</section>"
    )

    ra = metrics.get("recording_analytics") or {}
    contrib_n = len(ra.get("contributing") or [])
    excluded_n = len(ra.get("excluded") or [])
    tot_rec = contrib_n + excluded_n
    perf_sub = {
        "en": f"{tot_rec} verified recordings · {contrib_n} rate-eligible pooled",
        "ru": f"{tot_rec} подтверждённых записей · {contrib_n} в пуле показателей",
    }
    team_perf_html = (
        '<section class="card" id="team-performance" aria-labelledby="perf-h">'
        '<div class="section-bar">'
        f'<h2 id="perf-h">{bi_html({"en": "Team Performance & Verified Recording Evidence", "ru": "Игра команды и подтверждённые видеозаписи"})}</h2>'
        f'<span class="muted">{bi_html(perf_sub)}</span>'
        "</div>"
        f'{render_blocks(editorial["team_performance_blocks"], w_renderer)}'
        "</section>"
    )

    opp_count = len(metrics.get("difficulty") or {})
    opp_sub = {
        "en": "Challenge heuristic (40% PPM, 25% form, 20% rally, 15% H2H) · Not a win probability",
        "ru": "Эвристика сложности (40% О/И, 25% форма, 20% мячи, 15% очные) · Не прогноз",
    }
    opponents_html = (
        '<section class="card" id="opponents" aria-labelledby="opp-h">'
        '<div class="section-bar">'
        f'<h2 id="opp-h">{bi_html({"en": f"Opponents Scouting · All {opp_count} League Teams", "ru": f"Скаутинг соперников · Все {opp_count} команд лиги"})}</h2>'
        f'<span class="muted">{bi_html(opp_sub)}</span>'
        "</div>"
        f'{render_blocks(editorial["opponents_blocks"], w_renderer)}'
        "</section>"
    )

    footer_html = _render_edition_footer(editorial, metrics, meta, week_str)
    page_title = html.escape(f"Week {w_num} · HS11 championship intelligence", quote=False)
    skip = bi_html({"en": "Skip to report", "ru": "К отчёту"})

    return (
        '<!doctype html><html lang="ru" class="no-js"><head>'
        '<meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        '<meta name="robots" content="noindex,nofollow">'
        '<meta name="hs11-layout" content="responsive">'
        '<meta name="hs11-i18n" content="en ru">'
        f"<title>{page_title}</title></head>"
        f'<body><main class="wrap" id="report-content" tabindex="-1">'
        f'<a href="#report-content" class="skip-link">{skip}</a>'
        f"{overview_html}{league_html}{next_match_html}{team_perf_html}{opponents_html}{footer_html}"
        "</main></body></html>\n"
    )


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("folder", type=Path, help="reports/<season>/<YYYY-Www> containing editorial.json + metrics.json + metadata.json")
    ap.add_argument("--output", type=Path, help="optional output HTML path (defaults to stdout)")
    ap.add_argument("--data", type=Path, default=Path("data"), help="data directory (default: data)")
    args = ap.parse_args(argv)
    metrics = json.loads((args.folder / "metrics.json").read_text(encoding="utf-8"))
    meta_path = args.folder / "metadata.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.is_file() else {"week": args.folder.name}
    out_html = render_weekly_report(args.folder, metrics, meta, data_root=args.data)
    if args.output:
        args.output.write_text(out_html, encoding="utf-8")
    else:
        sys.stdout.write(out_html)
    return 0


if __name__ == "__main__":
    sys.exit(main())
