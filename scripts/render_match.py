"""Deterministic HTML renderer for post-match editorial.json reviews.

Standard library only. Enforces hard analytical_eligibility rate-gating,
renders score-flow scrubbers, #78 scorecard traces, rotation charts, and
player observation tables using site/report-base.css + site/report-base.js.
"""
import argparse
import datetime as dt
import html
import json
import re
import sys
import subprocess
import tempfile
from pathlib import Path

from report_blocks import (
    EditorialError,
    bi_html,
    render_blocks,
    render_table_html,
    validate_bi_text,
    validate_blocks,
)
from score_flow_insights import insights as compute_insights

TEAM = "Spaarnestad HS 11"
MATCH_KPI_METRICS = frozenset({
    "table_points",
    "rally_balance",
    "coverage",
    "side_out",
    "break_point",
    "immediate_recovery",
    "longest_conceded_run",
})
RATE_GATED_KPIS = frozenset({"side_out", "break_point", "immediate_recovery"})
KPI_TONES = frozenset({"neutral", "primary", "good", "warn", "accent"})
NOTE_TONES = frozenset({"neutral", "up", "down"})
MATCH_WIDGETS = frozenset({
    "score_flow_overview",
    "set_flow_scrubbers",
    "sideout_duel",
    "score_phase_rates",
    "opponent_serve_turns",
    "rotation_analysis",
    "player_skills_audit",
    "chronology_summary",
})
RATE_GATED_WIDGETS = frozenset({"sideout_duel", "score_phase_rates", "opponent_serve_turns"})
FILTER_ROLES = frozenset({"serve", "receive", "set"})

_EN_MONTHS = ("", "Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
_RU_MONTHS = ("", "янв.", "фев.", "мар.", "апр.", "мая", "июн.", "июл.", "авг.", "сен.", "окт.", "нояб.", "дек.")
_RU_MONTHS_LONG = ("", "января", "февраля", "марта", "апреля", "мая", "июня",
                   "июля", "августа", "сентября", "октября", "ноября", "декабря")

_ROLE_BADGES = (
    ("setter", {"en": "(S)", "ru": "(Связ.)"}),
    ("outside hitter", {"en": "(OH)", "ru": "(Доигр.)"}),
    ("mid blocker", {"en": "(MB)", "ru": "(ЦБ)"}),
    ("diagonal", {"en": "(OPP)", "ru": "(Диаг.)"}),
    ("libero", {"en": "(L)", "ru": "(Либ.)"}),
)


def _signed(val):
    if val is None:
        return "0"
    return f"+{val}" if val > 0 else ("−" + str(abs(val)) if val < 0 else "0")


def _fmt_num_ru(val_str):
    return val_str.replace(".", ",")


def _nevobo_points(hs11_sets, opp_sets):
    return {(4, 0): 5, (3, 1): 4, (3, 2): 3, (2, 3): 2, (1, 3): 1, (0, 4): 0}.get((hs11_sets, opp_sets))


def _short_date_bi(d):
    return {"en": f"{d.day} {_EN_MONTHS[d.month]}", "ru": f"{d.day} {_RU_MONTHS[d.month]}"}


def _long_date_bi(d):
    return {"en": f"{d.day} {_EN_MONTHS[d.month]} {d.year}", "ru": f"{d.day} {_RU_MONTHS_LONG[d.month]} {d.year}"}


def _format_clock(seconds):
    if seconds is None:
        return ""
    sec = int(round(float(seconds)))
    m, s = divmod(sec, 60)
    h, m = divmod(m, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def _json_script_payload(data):
    raw = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    return raw.replace("</", "<\\/")


def _load_role_map(profile_path):
    roles = {}
    if not profile_path or not Path(profile_path).is_file():
        return roles
    for line in Path(profile_path).read_text(encoding="utf-8").splitlines():
        m = re.match(r"^\|\s*(\d+)\s*\|\s*([^|]+?)\s*\|", line)
        if not m:
            continue
        num = int(m.group(1))
        desc = m.group(2).lower()
        badge = {"en": "(role unlisted)", "ru": "(роль не указана)"}
        for kw, pair in _ROLE_BADGES:
            if kw in desc:
                badge = pair
                break
        roles[num] = badge
    return roles


def _iter_widget_blocks(blocks):
    for b in blocks:
        if b.get("type") == "widget":
            yield b
        elif b.get("type") == "drawer":
            yield from _iter_widget_blocks(b.get("blocks") or [])


def _iter_widgets(blocks):
    for b in _iter_widget_blocks(blocks):
        yield b["widget"]


def validate_match_editorial(editorial, metrics=None):
    """Validate match editorial.json payload and enforce eligibility gating."""
    if not isinstance(editorial, dict):
        raise EditorialError("editorial.json must contain a JSON object")
    allowed_top = {"schema_version", "kind", "hero", "overview_blocks", "coaching", "players", "analysis", "edition_notes"}
    required_top = {"schema_version", "kind", "hero", "overview_blocks", "coaching", "analysis"}
    missing = [k for k in sorted(required_top) if k not in editorial]
    if missing:
        raise EditorialError(f"editorial.json missing required field(s): {', '.join(missing)}")
    unknown = set(editorial.keys()) - allowed_top
    if unknown:
        raise EditorialError(f"editorial.json has unsupported field(s): {', '.join(sorted(unknown))}")
    if editorial["schema_version"] != 1:
        raise EditorialError(f"Unsupported schema_version: {editorial['schema_version']!r}")
    if editorial["kind"] != "match":
        raise EditorialError(f"Expected kind='match', got {editorial['kind']!r}")

    hero = editorial["hero"]
    if not isinstance(hero, dict) or set(hero.keys()) - {"lede", "kpis"} or "lede" not in hero or "kpis" not in hero:
        raise EditorialError("hero must contain exact required fields 'lede' and 'kpis'")
    validate_bi_text(hero["lede"], "hero.lede", require_bilingual=True)
    kpis = hero["kpis"]
    if not isinstance(kpis, list) or not (2 <= len(kpis) <= 4):
        raise EditorialError("hero.kpis must contain 2 to 4 items")
    used_kpi_metrics = []
    for idx, item in enumerate(kpis):
        kpath = f"hero.kpis[{idx}]"
        if not isinstance(item, dict):
            raise EditorialError(f"{kpath}: expected object")
        if "metric" in item:
            if set(item.keys()) - {"metric", "tone"}:
                raise EditorialError(f"{kpath}: metric KPI allows only 'metric' and 'tone'")
            if item["metric"] not in MATCH_KPI_METRICS:
                raise EditorialError(f"{kpath}.metric: unknown metric {item['metric']!r}")
            if item.get("tone", "neutral") not in KPI_TONES:
                raise EditorialError(f"{kpath}.tone: invalid value {item['tone']!r}")
            used_kpi_metrics.append(item["metric"])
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

    validate_blocks(editorial["overview_blocks"], allowed_widgets=MATCH_WIDGETS, path="overview_blocks")

    coaching = editorial["coaching"]
    if not isinstance(coaching, dict) or set(coaching.keys()) - {"subtitle", "blocks"} or "blocks" not in coaching:
        raise EditorialError("coaching must contain 'blocks' (and optional 'subtitle')")
    if "subtitle" in coaching:
        validate_bi_text(coaching["subtitle"], "coaching.subtitle", require_bilingual=True)
    validate_blocks(coaching["blocks"], allowed_widgets=MATCH_WIDGETS, path="coaching.blocks")

    if "players" in editorial:
        pl = editorial["players"]
        if not isinstance(pl, dict) or set(pl.keys()) - {"subtitle", "caveat", "notes", "extra_blocks"} or "notes" not in pl:
            raise EditorialError("players must contain 'notes' (and optional 'subtitle', 'caveat', 'extra_blocks')")
        if "subtitle" in pl:
            validate_bi_text(pl["subtitle"], "players.subtitle", require_bilingual=True)
        if "caveat" in pl:
            validate_bi_text(pl["caveat"], "players.caveat", require_bilingual=True)
        notes = pl["notes"]
        if not isinstance(notes, dict):
            raise EditorialError("players.notes must be an object keyed by shirt number")
        for num_key, nobj in notes.items():
            npath = f"players.notes[{num_key!r}]"
            if not re.fullmatch(r"\d+", str(num_key)):
                raise EditorialError(f"{npath}: key must be a numeric shirt number")
            if not isinstance(nobj, dict) or set(nobj.keys()) - {"focus", "takeaway", "detail", "filter_roles"}:
                raise EditorialError(f"{npath}: unsupported fields")
            for req in ("focus", "takeaway", "detail"):
                if req not in nobj:
                    raise EditorialError(f"{npath}: missing {req!r}")
                validate_bi_text(nobj[req], f"{npath}.{req}", require_bilingual=True)
            if "filter_roles" in nobj:
                fr = nobj["filter_roles"]
                if not isinstance(fr, list) or any(r not in FILTER_ROLES for r in fr):
                    raise EditorialError(f"{npath}.filter_roles: invalid role filter")
        if "extra_blocks" in pl:
            validate_blocks(pl["extra_blocks"], allowed_widgets=MATCH_WIDGETS, path="players.extra_blocks")

    an = editorial["analysis"]
    if not isinstance(an, dict) or set(an.keys()) - {"subtitle", "blocks"} or "blocks" not in an:
        raise EditorialError("analysis must contain 'blocks' (and optional 'subtitle')")
    if "subtitle" in an:
        validate_bi_text(an["subtitle"], "analysis.subtitle", require_bilingual=True)
    validate_blocks(an["blocks"], allowed_widgets=MATCH_WIDGETS, path="analysis.blocks")

    if "edition_notes" in editorial:
        enotes = editorial["edition_notes"]
        if not isinstance(enotes, list):
            raise EditorialError("edition_notes must be a list")
        for i, note in enumerate(enotes):
            validate_bi_text(note, f"edition_notes[{i}]", require_bilingual=True)

    all_widget_blocks = (
        list(_iter_widget_blocks(editorial["overview_blocks"]))
        + list(_iter_widget_blocks(coaching["blocks"]))
        + (list(_iter_widget_blocks(editorial["players"]["extra_blocks"])) if "players" in editorial and "extra_blocks" in editorial["players"] else [])
        + list(_iter_widget_blocks(an["blocks"]))
    )
    for wb in all_widget_blocks:
        if wb["widget"] == "set_flow_scrubbers":
            snotes = (wb.get("params") or {}).get("set_notes")
            if snotes is not None:
                if not isinstance(snotes, dict):
                    raise EditorialError("set_flow_scrubbers.params.set_notes must be an object keyed by set number")
                for skey, sval in snotes.items():
                    if not re.fullmatch(r"\d+", str(skey)):
                        raise EditorialError(f"set_notes key {skey!r} must be a numeric set number")
                    validate_bi_text(sval, f"set_flow_scrubbers.params.set_notes[{skey!r}]", require_bilingual=True)

    # Enforce hard eligibility gating against metrics.json when provided
    if isinstance(metrics, dict):
        elig = metrics.get("analytical_eligibility") or {}
        eligible = bool(elig.get("season_rate_aggregation"))
        all_widgets = [wb["widget"] for wb in all_widget_blocks]

        if not eligible:
            bad_kpis = [k for k in used_kpi_metrics if k in RATE_GATED_KPIS]
            if bad_kpis:
                raise EditorialError(f"Rate-gated KPI(s) {bad_kpis} forbidden for restricted match")
            bad_widgets = [w for w in all_widgets if w in RATE_GATED_WIDGETS]
            if bad_widgets:
                raise EditorialError(f"Rate-gated widget(s) {bad_widgets} forbidden for restricted match")

        if "player_analysis" not in metrics:
            for w in all_widgets:
                if w in ("player_skills_audit", "rotation_analysis"):
                    raise EditorialError(f"Widget {w!r} requires player_analysis in metrics.json")

    return editorial


def _official_rally_totals(metrics):
    sets = metrics.get("official_set_scores") or []
    us = sum(int(s[0]) for s in sets if len(s) == 2)
    them = sum(int(s[1]) for s in sets if len(s) == 2)
    return us, them


def _max_conceded_run(insights_data):
    best = None
    for s in insights_data.get("sets") or []:
        for r in s.get("runs") or []:
            if r.get("side") == "them":
                if best is None or r["length"] > best["length"]:
                    best = {"set": s["set"], **r}
    return best


def _render_hero_kpis(hero, metrics, insights_data):
    res = metrics["official_result"]
    pts = _nevobo_points(res[0], res[1])
    us_r, them_r = _official_rally_totals(metrics)
    diff = us_r - them_r
    is_home = bool(metrics.get("home", True))
    logged = int(metrics.get("logged_rallies") or 0)
    expected = int(metrics.get("expected_rallies") or 0)
    sets_n = res[0] + res[1]
    cards = []

    for item in hero["kpis"]:
        tone = item.get("tone", "neutral")
        cls = "kpi" if tone == "neutral" else f"kpi {('tint-primary' if tone == 'primary' else tone)}"
        if "metric" in item:
            m = item["metric"]
            if m == "table_points":
                label = {"en": "Table Points", "ru": "Очки в таблицу"}
                val_html = f"+{pts}" if pts is not None else "—"
                side_en, side_ru = ("home" if is_home else "away"), ("дома" if is_home else "на выезде")
                note = {"en": f"{res[0]}–{res[1]} {side_en} ({sets_n} sets)", "ru": f"{res[0]}–{res[1]} {side_ru} ({sets_n} с.)"}
                ncls = "note"
            elif m == "rally_balance":
                label = {"en": "Rally Balance", "ru": "Баланс мячей"}
                val_html = _signed(diff)
                note = {"en": f"{us_r}–{them_r} official pts", "ru": f"{us_r}–{them_r} официальный счёт"}
                ncls = "note"
            elif m == "coverage":
                pct = (logged / expected * 100.0) if expected else 0.0
                label = {"en": "Film Coverage", "ru": "Покрытие видео"}
                val_html = f"{logged}/{expected}"
                note = {"en": f"{pct:.1f}% logged rallies", "ru": f"{_fmt_num_ru(f'{pct:.1f}%')} записей"}
                ncls = "note"
            elif m == "side_out":
                so = metrics["sideout"]
                pct = float(so["rate"]) * 100.0
                label = {"en": "Side-out", "ru": "Съём"}
                val_html = f"{pct:.1f}%"
                opp_so = insights_data.get("opponent_sideout_implied") or {}
                opp_pct = float(opp_so.get("rate") or 0.0) * 100.0
                note = {
                    "en": f"{so['won']}/{so['attempts']} vs opp {opp_so.get('won', 0)}/{opp_so.get('attempts', 0)} ({opp_pct:.1f}%)",
                    "ru": f"{so['won']}/{so['attempts']} против {opp_so.get('won', 0)}/{opp_so.get('attempts', 0)} ({_fmt_num_ru(f'{opp_pct:.1f}%')})",
                }
                ncls = "note"
            elif m == "break_point":
                bp = metrics["breakpoint"]
                pct = float(bp["rate"]) * 100.0
                label = {"en": "Break-point", "ru": "Очки на подаче"}
                val_html = f"{pct:.1f}%"
                opp_bp = insights_data.get("opponent_breakpoint_implied") or {}
                opp_pct = float(opp_bp.get("rate") or 0.0) * 100.0
                note = {
                    "en": f"{bp['won']}/{bp['attempts']} vs opp {opp_bp.get('won', 0)}/{opp_bp.get('attempts', 0)} ({opp_pct:.1f}%)",
                    "ru": f"{bp['won']}/{bp['attempts']} против {opp_bp.get('won', 0)}/{opp_bp.get('attempts', 0)} ({_fmt_num_ru(f'{opp_pct:.1f}%')})",
                }
                ncls = "note"
            elif m == "immediate_recovery":
                rec = metrics["next_sideout_after_lost_serve"]
                pct = float(rec["rate"]) * 100.0
                label = {"en": "Immediate Recovery", "ru": "Первый съём"}
                val_html = f"{pct:.1f}%"
                note = {"en": f"{rec['won']}/{rec['attempts']} after lost serve", "ru": f"{rec['won']}/{rec['attempts']} после потери подачи"}
                ncls = "note"
            elif m == "longest_conceded_run":
                run = _max_conceded_run(insights_data)
                label = {"en": "Longest Conceded Run", "ru": "Макс. серия соперника"}
                if run:
                    val_html = str(run["length"])
                    note = {
                        "en": f"S{run['set']} {run['before'][0]}–{run['before'][1]} → {run['after'][0]}–{run['after'][1]}",
                        "ru": f"С{run['set']} {run['before'][0]}–{run['before'][1]} → {run['after'][0]}–{run['after'][1]}",
                    }
                else:
                    val_html = "—"
                    note = {"en": "No 3+ conceded runs", "ru": "Без серий 3+"}
                ncls = "note"
            else:
                raise EditorialError(f"Unsupported match KPI metric: {m!r}")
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


def _skill_sample_badge(skills):
    """Compact deterministic sample summary for the scannable top player table."""
    parts_en, parts_ru = [], []
    sv = skills.get("serve") or {}
    sv_obs = sv.get("observed_attempts") or 0
    sv_el = sv.get("eligible_attempts") or 0
    if sv_obs:
        rate_ip = ((sv.get("rates") or {}).get("in_play") or {})
        num = rate_ip.get("numerator")
        den = rate_ip.get("denominator")
        has_rate = (isinstance(num, int) and not isinstance(num, bool)
                    and isinstance(den, int) and not isinstance(den, bool) and den > 0)
        if has_rate:
            parts_en.append(f"{num}/{den} in play" if sv_obs == sv_el else f"{sv_obs} sv ({num}/{den} in play)")
            parts_ru.append(f"{num}/{den} в игру" if sv_obs == sv_el else f"{sv_obs} под. ({num}/{den} в игру)")
        elif sv_el and sv_obs == sv_el:
            in_play = ((sv.get("outcomes") or {}).get("in_play")) or 0
            parts_en.append(f"{in_play}/{sv_el} in play")
            parts_ru.append(f"{in_play}/{sv_el} в игру")
        else:
            in_play = ((sv.get("outcomes") or {}).get("in_play")) or 0
            # Observed and eligible counts differ and no deterministic rate
            # covers the gap: present the raw observed counts without
            # implying an eligible-contact ratio.
            parts_en.append(f"{sv_obs} sv ({in_play} in play)")
            parts_ru.append(f"{sv_obs} под. ({in_play} в игру)")

    rc = skills.get("reception") or {}
    rc_obs = rc.get("observed_attempts") or 0
    if rc_obs:
        parts_en.append(f"{rc_obs} rec")
        parts_ru.append(f"{rc_obs} приём")

    ak = skills.get("attack") or {}
    ak_obs = ak.get("observed_attempts") or 0
    if ak_obs:
        parts_en.append(f"{ak_obs} att")
        parts_ru.append(f"{ak_obs} ат.")

    st = skills.get("set") or {}
    st_obs = st.get("observed_attempts") or 0
    if st_obs:
        parts_en.append(f"{st_obs} set")
        parts_ru.append(f"{st_obs} пер.")

    dg = skills.get("dig") or {}
    dg_obs = dg.get("observed_attempts") or 0
    if dg_obs:
        parts_en.append(f"{dg_obs} dig")
        parts_ru.append(f"{dg_obs} защ.")

    bk = skills.get("block") or {}
    bk_obs = bk.get("observed_attempts") or 0
    if bk_obs and not (sv_obs or rc_obs or ak_obs or st_obs or dg_obs):
        parts_en.append(f"{bk_obs} blk")
        parts_ru.append(f"{bk_obs} бл.")

    if not parts_en:
        return {"en": "0 contacts", "ru": "0 касаний"}
    return {"en": " · ".join(parts_en[:3]), "ru": " · ".join(parts_ru[:3])}


def _derive_filter_roles(skills):
    roles = set()
    if (skills.get("serve") or {}).get("observed_attempts") or 0:
        roles.add("serve")
    if ((skills.get("reception") or {}).get("observed_attempts") or 0) or ((skills.get("dig") or {}).get("observed_attempts") or 0):
        roles.add("receive")
    if ((skills.get("set") or {}).get("observed_attempts") or 0) or ((skills.get("attack") or {}).get("observed_attempts") or 0):
        roles.add("set")
    return sorted(roles)


def _player_skill_lines(skills):
    names = (
        ("serve", "Serve", "Подача"),
        ("reception", "Reception", "Приём"),
        ("attack", "Attack", "Атака"),
        ("set", "Setting", "Передача"),
        ("block", "Block", "Блок"),
        ("dig", "Defence", "Защита"),
    )
    lines = []
    for key, en_name, ru_name in names:
        sk = skills.get(key) or {}
        obs = sk.get("observed_attempts")
        if not obs:
            continue
        cls_att = sk.get("classified_attempts") or 0
        elig = sk.get("eligible_attempts") or 0
        lines.append(
            "<p>"
            + bi_html({
                "en": f"{en_name} — {obs} observed, {cls_att} graded, {elig} eligible",
                "ru": f"{ru_name} — видно {obs}, оценено {cls_att}, в расчёте {elig}",
            })
            + "</p>"
        )
    return "".join(lines)


def _render_players_section(editorial, metrics, role_map, widget_renderer):
    pl_ed = editorial.get("players")
    pa = metrics.get("player_analysis")
    if not pl_ed or not isinstance(pa, dict):
        return ""
    pdata = (pa.get("players") or {})
    # Roster-only shirts (registered, never observed) belong in the roster
    # section, not among observed participants.
    plist = [p for p in pdata.get("players") or []
             if (p.get("roster") or {}).get("observed_participant", True)]
    if not plist:
        return ""

    notes = pl_ed.get("notes") or {}
    cov = pdata.get("coverage") or {}
    rev = cov.get("review") or {}
    subtitle = pl_ed.get("subtitle") or {
        "en": f"{rev.get('partial', 0) + rev.get('complete', 0)} reviewed clips — observational notes paired with public profile roles (team-profile.md).",
        "ru": f"{rev.get('partial', 0) + rev.get('complete', 0)} разобранных эпизодов — наблюдения с ролями из публичного профиля (team-profile.md).",
    }

    active = []
    zero_contact = []
    for p in plist:
        skills = p.get("skills") or {}
        total_obs = sum((sk.get("observed_attempts") or 0) for sk in skills.values() if isinstance(sk, dict))
        if total_obs > 0:
            active.append(p)
        else:
            zero_contact.append(p)

    filter_chips = (
        '<div class="filter-chips" role="group" aria-label="Filter player roles">'
        f'<button type="button" class="pfilter" data-player-filter="all" aria-pressed="true">{bi_html({"en": f"All ({len(active)})", "ru": f"Все ({len(active)})"})}</button>'
        f'<button type="button" class="pfilter" data-player-filter="serve" aria-pressed="false">{bi_html({"en": "Serve", "ru": "Подача"})}</button>'
        f'<button type="button" class="pfilter" data-player-filter="receive" aria-pressed="false">{bi_html({"en": "Receive", "ru": "Приём"})}</button>'
        f'<button type="button" class="pfilter" data-player-filter="set" aria-pressed="false">{bi_html({"en": "Set / Attack", "ru": "Передача / Атака"})}</button>'
        "</div>"
    )

    rows_html = []
    for p in active:
        num = int(p["number"])
        snum = str(num)
        n = notes.get(snum) or {}
        badge = role_map.get(num, {"en": "(role unlisted)", "ru": "(роль не указана)"})
        skills = p.get("skills") or {}
        roles_attr = " ".join(n.get("filter_roles") or _derive_filter_roles(skills))
        focus_bi = n.get("focus") or {"en": "Observed participation", "ru": "Участие в эпизодах"}
        takeaway_bi = n.get("takeaway") or {"en": "Included in retained sample.", "ru": "Есть в сохранённой выборке."}
        sample_bi = _skill_sample_badge(skills)
        rows_html.append(
            f'<tr data-roles="{html.escape(roles_attr, quote=True)}">'
            f'<th scope="row"><a href="#player-{num}">#{num}</a> <span class="muted">{bi_html(badge)}</span></th>'
            f'<td><strong>{bi_html(focus_bi)}</strong></td>'
            f'<td class="muted" style="white-space:nowrap">{bi_html(sample_bi)}</td>'
            f"<td>{bi_html(takeaway_bi)}</td>"
            "</tr>"
        )
    summary_tbl = (
        '<div class="tscroll fit" tabindex="0" role="region" aria-label="Player summary">'
        "<table><thead><tr>"
        f'<th scope="col">{bi_html({"en": "# · Role", "ru": "№ · Роль"})}</th>'
        f'<th scope="col">{bi_html({"en": "Observed Focus", "ru": "Фокус"})}</th>'
        f'<th scope="col">{bi_html({"en": "Sample", "ru": "Выборка"})}</th>'
        f'<th scope="col">{bi_html({"en": "Key Takeaway", "ru": "Вывод"})}</th>'
        f'</tr></thead><tbody>{"".join(rows_html)}</tbody></table></div>'
    )

    zero_banner = ""
    if zero_contact:
        znums = ", ".join(f"#{int(p['number'])}" for p in zero_contact)
        zero_banner = (
            f'<p class="muted">{bi_html({"en": f"Additional documented participant(s) ({znums}) had 0 released contacts on retained rallies and appear inside the detail drawer below.", "ru": f"Дополнительные указанные участники ({znums}) не имеют опубликованных касаний в сохранённых розыгрышах и вынесены в карточку подробностей ниже."})}</p>'
        )

    caveat_html = ""
    if pl_ed.get("caveat"):
        caveat_html = f'<div class="callout warn"><p>{bi_html(pl_ed["caveat"])}</p></div>'

    pnav = (
        '<nav class="player-nav" aria-label="Choose a shirt number / Выберите игровой номер" '
        'data-i18n-label-en="Choose a shirt number" data-i18n-label-ru="Выберите игровой номер">'
        + "".join(f'<a href="#player-{int(p["number"])}">#{int(p["number"])}</a>' for p in plist)
        + "</nav>"
    )

    cards_html = []
    for p in plist:
        num = int(p["number"])
        snum = str(num)
        n = notes.get(snum) or {}
        badge = role_map.get(num, {"en": "(role unlisted)", "ru": "(роль не указана)"})
        focus_bi = n.get("focus") or {"en": "Participant", "ru": "Участник"}
        detail_bi = n.get("detail") or n.get("takeaway") or {"en": "Documented in retained sample.", "ru": "Отмечен в сохранённой выборке."}
        cards_html.append(
            f'<article class="card player-card" id="player-{num}" aria-labelledby="player-{num}-h" tabindex="-1">'
            f'<h3 id="player-{num}-h">#{num} <span class="muted">{bi_html(badge)}</span> · {bi_html(focus_bi)}</h3>'
            f"<p>{bi_html(detail_bi)}</p>"
            f"{_player_skill_lines(p.get('skills') or {})}"
            "</article>"
        )

    audit_drawer = (
        "<details><summary>"
        f'<span>{bi_html({"en": "Sample counts by volleyball skill & verification status", "ru": "Выборка по элементам и статус проверки"})}</span>'
        f'<span class="summary-meta">{bi_html({"en": "Audit table", "ru": "Таблица выборки"})}</span>'
        f'</summary><div class="drawer-body">{_widget_player_skills_audit({"metrics": metrics}, {}, None)}</div></details>'
    )

    all_nums = [int(p["number"]) for p in plist]
    meta_pill = {"en": f"{len(plist)} cards + audit", "ru": f"{len(plist)} карт. + аудит"}
    drawer_summary = {
        "en": f"Detailed per-player clip logs (#{min(all_nums)}–#{max(all_nums)}), review caveats & skill denominators",
        "ru": f"Подробные карточки игроков (№{min(all_nums)}–№{max(all_nums)}), ограничения и выборка по элементам",
    }
    detail_drawer = (
        "<details><summary>"
        f"<span>{bi_html(drawer_summary)}</span>"
        f'<span class="summary-meta">{bi_html(meta_pill)}</span>'
        f'</summary><div class="drawer-body">{caveat_html}{pnav}{"".join(cards_html)}{audit_drawer}</div></details>'
    )

    extra_html = render_blocks(pl_ed.get("extra_blocks") or [], widget_renderer)
    return (
        '<section class="section-card" id="players" aria-labelledby="players-h">'
        '<div class="section-bar"><div>'
        f'<h2 id="players-h">{bi_html({"en": "Player Observations (Public Shirt Numbers)", "ru": "Наблюдения по игрокам (игровые номера)"})}</h2>'
        f'<p class="muted" style="margin:2px 0 0">{bi_html(subtitle)}</p>'
        f"</div>{filter_chips}</div>"
        f"{summary_tbl}{zero_banner}{detail_drawer}{extra_html}"
        "</section>"
    )


def _load_match_roster(data_root, season, match_id):
    """Public DWF roster for this match, or None (never fails the page)."""
    if not data_root:
        return None
    import roster as roster_mod
    try:
        return roster_mod.load_path(roster_mod.data_roster_path(data_root, season, match_id), match_id)
    except roster_mod.RosterError:
        return None


def _render_roster_section(roster, metrics, role_map):
    """Official match-form roster: HS11 shirt numbers & public roles only."""
    if not roster:
        return ""
    import roster as roster_mod
    listed = roster_mod.by_number(roster)
    pa = metrics.get("player_analysis")
    pdata = (pa or {}).get("players") or {} if isinstance(pa, dict) else {}
    observed = set()
    for p in pdata.get("players") or []:
        if not isinstance(p, dict) or type(p.get("number")) is not int:
            continue
        flag = p.get("roster")
        if flag is None or flag.get("observed_participant"):
            observed.add(p["number"])
    has_video = bool(observed)

    chips = []
    for num in sorted(listed):
        entry = listed[num]
        badge = role_map.get(num, {"en": "(role unlisted)", "ru": "(роль не указана)"})
        marks = []
        if entry["captain"]:
            marks.append(f'<span class="pill primary" title="Captain / Капитан">{bi_html({"en": "C", "ru": "К"})}</span>')
        if entry["libero"]:
            marks.append(f'<span class="pill good" title="Libero / Либеро">{bi_html({"en": "L", "ru": "Л"})}</span>')
        status = ""
        if has_video and num not in observed:
            status = f'<span class="roster-note">{bi_html({"en": "no video contacts", "ru": "нет касаний на видео"})}</span>'
        elif not entry["marked_played"]:
            status = f'<span class="roster-note">{bi_html({"en": "not marked as played", "ru": "не отмечен как игравший"})}</span>'
        link = f'<a href="#player-{num}">#{num}</a>' if num in observed else f"<strong>#{num}</strong>"
        chips.append(
            f'<li class="roster-chip">{link} <span class="muted">{bi_html(badge)}</span>'
            f'{"".join(marks)}{status}</li>'
        )

    unlisted = sorted(observed - set(listed))
    warn = ""
    if unlisted:
        nums = ", ".join(f"#{n}" for n in unlisted)
        warn = (f'<div class="callout warn"><p>{bi_html({"en": f"Video evidence in this edition lists {nums}, which is not on the official match form; treat those contacts as misread shirts.", "ru": f"В видеоданных этой версии указаны {nums}, которых нет в официальном протоколе; считайте эти касания ошибкой чтения номера."})}</p></div>')

    opp_size = (roster.get("opponent") or {}).get("roster_size")
    n = len(listed)
    sub = {"en": f"{n} HS11 shirts registered on the Nevobo match form (DWF)", "ru": f"{n} номеров HS11 в официальном протоколе Nevobo (DWF)"}
    if type(opp_size) is int:
        sub = {"en": sub["en"] + f" · opponent listed {opp_size}", "ru": sub["ru"] + f" · у соперника {opp_size}"}
    legend = {"en": "C captain · L libero. The match form is the authority for who was registered; video evidence supplies contacts.",
              "ru": "К капитан · Л либеро. Протокол определяет заявленных игроков; видео даёт касания."}
    return (
        '<section class="section-card" id="roster" aria-labelledby="roster-h">'
        '<div class="section-bar"><div>'
        f'<h2 id="roster-h">{bi_html({"en": "Official Match Roster", "ru": "Официальная заявка на матч"})}</h2>'
        f'<p class="muted" style="margin:2px 0 0">{bi_html(sub)}</p>'
        "</div></div>"
        f'<ul class="roster-grid" aria-label="HS11 roster">{"".join(chips)}</ul>'
        f'{warn}<p class="muted" style="margin:0;font-size:12px">{bi_html(legend)}</p>'
        "</section>"
    )


def _widget_score_flow_overview(ctx, params, caption):
    ins = ctx["insights"]
    sets = ins.get("sets") or []
    # Shared vertical scale: one common limit across all panels so equal
    # heights represent equal point swings in adjacent overview panels
    # (docs/report-guide.md common-scale multi-set overview requirement).
    per_set = []
    all_margins = []
    for s in sets:
        sc = s.get("scorecard")
        if sc and sc.get("timeline"):
            tl = sc["timeline"]
            margins = [0] + [int(ev["after"][0]) - int(ev["after"][1]) for ev in tl]
            per_set.append(("scorecard", s, margins))
        else:
            raw_set = next(x for x in ctx["metrics"]["sets"] if int(x["set"]) == int(s["set"]))
            tl = raw_set.get("score_timeline") or []
            margins = [0] + [int(r["after"][0]) - int(r["after"][1]) for r in tl]
            per_set.append(("rally", s, margins))
        all_margins.extend(abs(x) for x in per_set[-1][2])
    limit = max(8, max(all_margins)) if all_margins else 8
    panels = []
    for kind, s, margins in per_set:
        snum = int(s["set"])
        sc = s.get("scorecard")
        expected = int(s.get("expected") or 1)
        if kind == "scorecard":
            tl = sc["timeline"]
            total_ev = max(len(tl), 1)
            pts = " ".join(
                f"{29.0 + (idx / total_ev) * 202.0:.2f},{43.5 - (m / limit) * 38.5:.2f}"
                for idx, m in enumerate(margins)
            )
            sc_fin = sc.get("scorecard_final") or [0, 0]
            svg = (
                f'<svg viewBox="0 0 250 104" aria-hidden="true">'
                f'<line x1="29" x2="231" y1="82" y2="82" stroke="var(--border)"/>'
                f'<text fill="var(--muted)" x="25" y="86" text-anchor="end" font-size="12">-{limit}</text>'
                f'<line x1="29" x2="231" y1="43.5" y2="43.5" stroke="var(--muted)"/>'
                f'<text fill="var(--muted)" x="25" y="47.5" text-anchor="end" font-size="12">0</text>'
                f'<line x1="29" x2="231" y1="5" y2="5" stroke="var(--border)"/>'
                f'<text fill="var(--muted)" x="25" y="12" text-anchor="end" font-size="12">+{limit}</text>'
                f'<polyline points="{pts}" fill="none" stroke="var(--fg)" stroke-width="1.8" stroke-linejoin="round"/>'
                f'<text x="29" y="99" text-anchor="middle" font-size="12" fill="var(--fg)">0</text>'
                f'<text x="130" y="99" text-anchor="middle" font-size="12" fill="var(--fg)">{len(tl)//2}</text>'
                f'<text x="231" y="99" text-anchor="middle" font-size="12" fill="var(--fg)">{len(tl)}</text>'
                f"</svg>"
            )
            off_sc = s["official_score"]
            panels.append(
                f'<div class="flow-overview-panel">'
                f'<a href="#set{snum}-scorecard">{bi_html({"en": f"Set {snum} · scorecard events", "ru": f"Сет {snum} · события табло"})}</a>'
                f'{svg}<p>{bi_html({"en": f"Board {sc_fin[0]}–{sc_fin[1]} (ref {off_sc[0]}–{off_sc[1]})", "ru": f"Табло {sc_fin[0]}–{sc_fin[1]} (офиц. {off_sc[0]}–{off_sc[1]})"})}</p>'
                f"</div>"
            )
            continue

        raw_set = next(x for x in ctx["metrics"]["sets"] if int(x["set"]) == snum)
        tl = raw_set.get("score_timeline") or []
        margins = [0] + [int(r["after"][0]) - int(r["after"][1]) for r in tl]
        denom = max(expected, 1)

        # Build contiguous polylines across segments (0..N)
        polys = []
        cur_pts = []
        last_rally = 0
        for r in tl:
            rnum = int(r["rally"])
            if cur_pts and rnum != last_rally + 1:
                polys.append(" ".join(cur_pts))
                cur_pts = []
            if not cur_pts and rnum == 1:
                cur_pts.append(f"29.00,43.50")
            elif not cur_pts:
                m0 = int(r["before"][0]) - int(r["before"][1])
                cur_pts.append(f"{29.0 + ((rnum - 1) / denom) * 202.0:.2f},{43.5 - (m0 / limit) * 38.5:.2f}")
            m1 = int(r["after"][0]) - int(r["after"][1])
            cur_pts.append(f"{29.0 + (rnum / denom) * 202.0:.2f},{43.5 - (m1 / limit) * 38.5:.2f}")
            last_rally = rnum
        if cur_pts:
            polys.append(" ".join(cur_pts))

        gap_rects = []
        for g in s.get("gaps") or []:
            gx0 = 29.0 + ((int(g[0]) - 1) / denom) * 202.0
            gx1 = 29.0 + (int(g[1]) / denom) * 202.0
            gap_rects.append(f'<rect x="{gx0:.2f}" y="5" width="{max(2.0, gx1 - gx0):.2f}" height="77" fill="url(#ov-gap-{snum})"/>')

        fin = s.get("observed_score") or s.get("official_score") or [0, 0]
        svg = (
            f'<svg viewBox="0 0 250 104" aria-hidden="true">'
            f'<defs><pattern id="ov-gap-{snum}" width="5" height="5" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">'
            f'<rect width="5" height="5" fill="var(--content)"/><path d="M0 0V5" stroke="var(--muted)" stroke-width="2"/></pattern></defs>'
            f'{"".join(gap_rects)}'
            f'<path d="M29 5.00H231" stroke="var(--border)"/><text x="25" y="12.00" text-anchor="end" font-size="12" fill="var(--fg)">+{limit}</text>'
            f'<path d="M29 43.50H231" stroke="var(--muted)"/><text x="25" y="47.50" text-anchor="end" font-size="12" fill="var(--fg)">0</text>'
            f'<path d="M29 82.00H231" stroke="var(--border)"/><text x="25" y="86.00" text-anchor="end" font-size="12" fill="var(--fg)">-{limit}</text>'
            + "".join(f'<polyline points="{p}" fill="none" stroke="var(--fg)" stroke-width="1.8" stroke-linejoin="round"/>' for p in polys)
            + f'<text x="29" y="99" text-anchor="middle" font-size="12" fill="var(--fg)">0</text>'
            f'<text x="130" y="99" text-anchor="middle" font-size="12" fill="var(--fg)">{denom//2}</text>'
            f'<text x="231" y="99" text-anchor="middle" font-size="12" fill="var(--fg)">{denom}</text>'
            "</svg>"
        )
        panels.append(
            f'<div class="flow-overview-panel">'
            f'<a href="#set{snum}">{bi_html({"en": f"Set {snum} · rally detail", "ru": f"Партия {snum} · розыгрыши"})}</a>'
            f'{svg}<p>{bi_html({"en": f"Reviewed final {fin[0]}–{fin[1]}", "ru": f"Итог по видео {fin[0]}–{fin[1]}"})}</p>'
            f"</div>"
        )

    cap_txt = caption or {"en": "Rally number or board event · HS11 point differential", "ru": "Номер розыгрыша или событие табло · разница очков HS11"}
    return (
        '<figure id="score-overview"><figcaption>'
        f'<strong>{bi_html({"en": "Score flow across sets", "ru": "Ход счёта по партиям"})}</strong><br>'
        f'{bi_html(cap_txt)}</figcaption>'
        f'<div class="flow-overview">{"".join(panels)}</div></figure>'
    )


def _render_single_scrubber(raw_set, s_ins, opponent, set_note=None, tech_ok=True):
    snum = int(raw_set["set"])
    opp_short = opponent.split()[0]
    tl = raw_set.get("score_timeline") or []
    expected = int(s_ins.get("expected") or len(tl) or 1)
    logged = int(s_ins.get("logged") or len(tl))
    margins = [int(r["after"][0]) - int(r["after"][1]) for r in tl]
    limit = max(8, max([abs(m) for m in margins] + [0]))

    x0, x1 = 44.0, 656.0
    ymid, yspan = 110.0, 86.0
    denom = max(expected, 1)

    polys = []
    area_polys = []
    cur_pts = []
    cur_first_x = None
    cur_last_x = None
    last_rally = 0
    json_points = []
    review_dots = []
    rally_rows = []
    reviewed_cnt = 0

    for r in tl:
        rnum = int(r["rally"])
        if cur_pts and rnum != last_rally + 1:
            polys.append(" ".join(cur_pts))
            if cur_first_x is not None and cur_last_x is not None:
                area_polys.append(f"{cur_first_x:.1f},{ymid:.1f} " + " ".join(cur_pts) + f" {cur_last_x:.1f},{ymid:.1f}")
            cur_pts = []
            cur_first_x = None
        if not cur_pts:
            if rnum == 1:
                cur_first_x = x0
                cur_pts.append(f"{x0:.1f},{ymid:.1f}")
            else:
                m0 = int(r["before"][0]) - int(r["before"][1])
                cur_first_x = x0 + ((rnum - 1) / denom) * (x1 - x0)
                cur_pts.append(f"{cur_first_x:.1f},{ymid - (m0 / limit) * yspan:.1f}")
        m1 = int(r["after"][0]) - int(r["after"][1])
        px = x0 + (rnum / denom) * (x1 - x0)
        py = ymid - (m1 / limit) * yspan
        cur_pts.append(f"{px:.1f},{py:.1f}")
        cur_last_x = px
        last_rally = rnum

        b_str = f"{r['before'][0]}–{r['before'][1]}"
        a_str = f"{r['after'][0]}–{r['after'][1]}"
        w_side = "us" if r["after"][0] > r["before"][0] else "them"
        w_en = "HS11" if w_side == "us" else opp_short
        s_code = r.get("serving") or "unknown"
        s_en = "HS11 serving" if s_code == "us" else (f"{opp_short} serving" if s_code == "them" else "serve unknown")
        s_ru = "Подача HS11" if s_code == "us" else (f"Подача {opp_short}" if s_code == "them" else "подача незв.")
        t_str = _format_clock(r.get("t_score_change") or r.get("t_serve"))
        is_rev = r.get("review_status") == "reviewed"
        if is_rev:
            reviewed_cnt += 1
            review_dots.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="3" fill="var(--chart-1)"/>')
        ru_txt = f"Розыгрыш {rnum} · {b_str} → {a_str} · очко: {w_en} · {s_ru}" + (f" · {t_str}" if t_str else "")
        json_points.append({
            "n": rnum,
            "b": b_str,
            "a": a_str,
            "w": w_en,
            "s": s_en,
            "t": t_str,
            "x": round(px, 1),
            "y": round(py, 1),
            "ru": ru_txt,
        })
        ph = r.get("phase") or "unknown"
        oc = r.get("outcome") or "unknown"
        if is_rev and tech_ok and (ph != "unknown" or oc != "unknown"):
            det_bi = {"en": f"{ph} / {oc}", "ru": f"{ph} / {oc}"}
        elif is_rev:
            det_bi = {"en": "reviewed", "ru": "просмотрен"}
        else:
            det_bi = {"en": "score log", "ru": "ход счёта"}
        rally_rows.append([
            str(rnum),
            f"{b_str} → {a_str}",
            w_en,
            {"en": s_en, "ru": s_ru},
            t_str or "—",
            det_bi,
        ])
    if cur_pts:
        polys.append(" ".join(cur_pts))
        if cur_first_x is not None and cur_last_x is not None:
            area_polys.append(f"{cur_first_x:.1f},{ymid:.1f} " + " ".join(cur_pts) + f" {cur_last_x:.1f},{ymid:.1f}")

    gaps = s_ins.get("gaps") or []
    gap_rects = []
    for g in gaps:
        gx0 = x0 + ((int(g[0]) - 1) / denom) * (x1 - x0)
        gx1 = x0 + (int(g[1]) / denom) * (x1 - x0)
        gap_rects.append(f'<rect x="{gx0:.1f}" y="20" width="{max(2.0, gx1 - gx0):.1f}" height="180" fill="url(#set{snum}-gap)"/>')

    area_fills = []
    for apoly in area_polys:
        area_fills.append(f'<polygon points="{apoly}" fill="var(--chart-1)" opacity=".20" clip-path="url(#set{snum}-up)"/>')
        area_fills.append(f'<polygon points="{apoly}" fill="var(--chart-2)" opacity=".22" clip-path="url(#set{snum}-dn)"/>')

    svg = (
        f'<svg class="flow-svg" viewBox="0 0 680 235" role="img" aria-label="Set {snum} score flow">'
        f'<defs>'
        f'<pattern id="set{snum}-gap" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">'
        f'<rect width="6" height="6" fill="var(--content)"/><line x1="0" y1="0" x2="0" y2="6" stroke="var(--muted)" stroke-width="2"/></pattern>'
        f'<clipPath id="set{snum}-up"><rect x="0" y="0" width="680" height="{ymid:.1f}"/></clipPath>'
        f'<clipPath id="set{snum}-dn"><rect x="0" y="{ymid:.1f}" width="680" height="{235 - ymid:.1f}"/></clipPath>'
        f'</defs>'
        f'{"".join(gap_rects)}'
        f'{"".join(area_fills)}'
        f'<line x1="{x0}" y1="{ymid - yspan}" x2="{x1}" y2="{ymid - yspan}" stroke="var(--border)" stroke-dasharray="3 3"/>'
        f'<line x1="{x0}" y1="{ymid}" x2="{x1}" y2="{ymid}" stroke="var(--muted)"/>'
        f'<line x1="{x0}" y1="{ymid + yspan}" x2="{x1}" y2="{ymid + yspan}" stroke="var(--border)" stroke-dasharray="3 3"/>'
        f'<text x="36" y="{ymid - yspan + 4}" text-anchor="end" font-size="12" fill="var(--muted)">+{limit}</text>'
        f'<text x="36" y="{ymid + 4}" text-anchor="end" font-size="12" fill="var(--muted)">0</text>'
        f'<text x="36" y="{ymid + yspan + 4}" text-anchor="end" font-size="12" fill="var(--muted)">-{limit}</text>'
        + "".join(f'<polyline points="{p}" fill="none" stroke="var(--fg)" stroke-width="2" stroke-linejoin="round"/>' for p in polys)
        + "".join(review_dots)
        + f'<line class="vline" x1="{x0}" y1="20" x2="{x0}" y2="200" stroke="var(--primary)" stroke-dasharray="3 3" style="display:none"/>'
        f'<circle class="cursor" cx="{x0}" cy="{ymid}" r="5" fill="var(--primary)" style="display:none"/>'
        f'<text x="{x0}" y="224" text-anchor="middle" font-size="12" fill="var(--muted)">0</text>'
        f'<text x="{(x0 + x1)/2}" y="224" text-anchor="middle" font-size="12" fill="var(--muted)">{denom//2}</text>'
        f'<text x="{x1}" y="224" text-anchor="middle" font-size="12" fill="var(--muted)">{denom}</text>'
        "</svg>"
    )

    legend_items = [
        f'<span><i style="background:var(--chart-1);opacity:.5"></i> {bi_html({"en": "HS11 ahead", "ru": "HS11 ведёт"})}</span>',
        f'<span><i style="background:var(--chart-2);opacity:.5"></i> {bi_html({"en": f"{opp_short} ahead", "ru": f"{opp_short} ведёт"})}</span>',
        f'<span><i style="background:var(--chart-1);border-radius:50%;width:8px;height:8px"></i> {bi_html({"en": "technically reviewed rally" if tech_ok else "reviewed rally", "ru": "розыгрыш просмотрен"})}</span>',
    ]
    if gaps:
        legend_items.append(f'<span><i style="background:var(--muted);opacity:.6"></i> {bi_html({"en": "unrecorded gap", "ru": "нет видео"})}</span>')
    legend_html = f'<div class="legend">{"".join(legend_items)}</div>'

    f10 = s_ins.get("first_10") or {}
    f10_sc = f10.get("score_after")
    f10_en = f"First 10: {f10_sc[0]}–{f10_sc[1]} · " if f10_sc else ""
    f10_ru = f"Первые 10: {f10_sc[0]}–{f10_sc[1]} · " if f10_sc else ""
    lead_v = int(raw_set.get("largest_observed_lead") or 0)
    def_v = int(raw_set.get("largest_observed_deficit") or 0)
    lc_v = int(raw_set.get("observed_lead_changes") or 0)
    stats_line = bi_html({
        "en": f"{f10_en}Lead +{lead_v} · Deficit −{def_v} · Lead changes {lc_v} · Reviewed {reviewed_cnt}/{logged}",
        "ru": f"{f10_ru}Макс. отрыв +{lead_v} · Отставание −{def_v} · Смены лидера {lc_v} · Просмотрено {reviewed_cnt}/{logged}",
    })

    runs_list = s_ins.get("runs") or []
    runs_html = ""
    if runs_list:
        rrows = []
        for r in runs_list:
            side_bi = "HS11" if r["side"] == "us" else opp_short
            b, a = r["before"], r["after"]
            lb = "+" if r.get("lower_bound") else ""
            rrows.append([side_bi, f"{r['length']}{lb}", f"r{r['from_rally']}–{r['to_rally']}", f"{b[0]}–{b[1]} → {a[0]}–{a[1]}"])
        runs_html = render_table_html(
            [{"en": "Side", "ru": "Сторона"}, {"en": "Pts", "ru": "Очки"}, {"en": "Rallies", "ru": "Розыгр."}, {"en": "Score", "ru": "Счёт"}],
            rrows,
            fit=True,
            aria_label={"en": f"Set {snum} scoring runs", "ru": f"Серии в сете {snum}"},
        )

    rally_drawer = ""
    if rally_rows:
        rtbl = render_table_html(
            [
                {"en": "#", "ru": "№"},
                {"en": "Score", "ru": "Счёт"},
                {"en": "Point", "ru": "Очко"},
                {"en": "Serve", "ru": "Подача"},
                {"en": "Time", "ru": "Время"},
                {"en": "Detail", "ru": "Детали"},
            ],
            rally_rows,
            fit=True,
            aria_label={"en": f"Observed rally data set {snum}", "ru": f"Данные розыгрышей сет {snum}"},
        )
        rally_drawer = (
            "<details><summary>"
            f'<span>{bi_html({"en": "Observed rally data", "ru": "Данные розыгрышей"})}</span>'
            f'<span class="summary-meta">{len(rally_rows)}</span>'
            f'</summary><div class="drawer-body">{rtbl}</div></details>'
        )

    obs = raw_set.get("observed_score") or raw_set.get("official_score") or [0, 0]
    fin_note = f"{obs[0]}–{obs[1]}"
    sub = {"en": f"{logged}/{expected} confirmed rallies · HS11 first", "ru": f"{logged}/{expected} подтверждённых розыгрышей · HS11 первым"}
    note_html = f"<p>{bi_html(set_note)}</p>" if set_note else ""
    scrub_html = (
        '<div class="scrub noprint">'
        '<button type="button" aria-label="Previous rally">◀</button>'
        f'<input type="range" min="0" max="{max(0, len(json_points) - 1)}" value="{max(0, len(json_points) - 1)}" aria-label="Select rally">'
        '<button type="button" aria-label="Next rally">▶</button>'
        '</div><div class="readout" aria-live="polite"></div>'
        f'<script type="application/json">{_json_script_payload({"r": json_points})}</script>'
    )
    fig = (
        f"{note_html}"
        f'<figure data-flow id="set{snum}">'
        f'<p class="ftitle">{bi_html({"en": f"Set {snum}", "ru": f"Сет {snum}"})}</p>'
        f'<p class="fsub">{bi_html(sub)}</p>'
        f'<p class="muted">{stats_line}</p>'
        f"{legend_html}"
        f'<div class="chartscroll" tabindex="0" role="region" aria-label="Set {snum} score flow">{svg}</div>'
        f"{scrub_html}{runs_html}{rally_drawer}"
        f'<figcaption>{bi_html({"en": f"Reviewed score {fin_note}", "ru": f"Счёт по видео {fin_note}"})}</figcaption>'
        "</figure>"
    )
    return fig, len(runs_list)


def _render_scorecard_detail(snum, s_ins, opponent, set_note=None):
    sc = s_ins["scorecard"]
    tl = sc.get("timeline") or []
    margins = [0] + [int(ev["after"][0]) - int(ev["after"][1]) for ev in tl]
    limit = max(8, max(abs(x) for x in margins))
    total_ev = max(len(tl), 1)
    pts, dots = [], []
    ev_rows = []
    for idx, m in enumerate(margins):
        x = 38.0 + (idx / total_ev) * 580.0
        y = 100.0 - (m / limit) * 80.0
        pts.append(f"{x:.1f},{y:.1f}")
        if idx > 0:
            ev = tl[idx - 1]
            etype = ev.get("type") or "point"
            if etype == "correction":
                dots.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4" fill="var(--chart-2)"/>')
            eb, ea = ev["before"], ev["after"]
            t_lbl = {"en": "Correction", "ru": "Исправление"} if etype == "correction" else {"en": "Point", "ru": "Очко"}
            oms = ev.get("offset_ms")
            clk = _format_clock(oms / 1000.0) if isinstance(oms, (int, float)) else "—"
            ev_rows.append([str(ev.get("event") or idx), t_lbl, f"{eb[0]}–{eb[1]} → {ea[0]}–{ea[1]}", clk])
    sc_fin = sc.get("scorecard_final") or [0, 0]
    ref_fin = sc.get("chronological_reference_final") or [0, 0]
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
        "</svg>"
    )
    corr = int(sc.get("corrections") or 0)
    defi = int(sc.get("largest_displayed_deficit") or 0)
    lead = int(sc.get("largest_displayed_lead") or 0)
    vlog, vexp = int(sc.get("video_logged") or 0), int(sc.get("video_expected") or 0)
    ep_en = "Endpoint conflict is retained, no rate promotion." if sc.get("endpoint_conflict") else "No endpoint conflict."
    ep_ru = "Расхождение итогов сохранено, показатели не повышены." if sc.get("endpoint_conflict") else "Расхождения итогов нет."
    desc = bi_html({
        "en": f"Set {snum}: {len(tl)} board events, {corr} corrections (orange), largest displayed deficit {defi}, lead {lead}; video {vlog}/{vexp}. Horizontal axis is event number, not rally number. {ep_en}",
        "ru": f"Сет {snum}: {len(tl)} событий табло, {corr} исправлений (оранжевые метки), максимальное отставание {defi}, преимущество {lead}; видео {vlog}/{vexp}. Ось X — номер события, не розыгрыша. {ep_ru}",
    })
    runs_html = ""
    if sc.get("runs") is None:
        runs_html = f"<p>{bi_html({'en': 'Run counts withheld because a correction cannot be resolved locally.', 'ru': 'Число очков в серии не рассчитывается: одно исправление не разрешается локально.'})}</p>"
    elif sc.get("runs"):
        rrows = []
        opp_short = opponent.split()[0]
        for r in sc["runs"]:
            b, a = r["before"], r["after"]
            side_lbl = "HS11" if r["side"] == "us" else opp_short
            rrows.append([side_lbl, f"{b[0]}–{b[1]} → {a[0]}–{a[1]}", str(r["length"])])
        runs_html = render_table_html(
            [{"en": "Side", "ru": "Сторона"}, {"en": "From → to", "ru": "От → до"}, {"en": "Entries", "ru": "Записи"}],
            rrows,
            fit=True,
            aria_label={"en": f"Set {snum} scorecard runs", "ru": f"Записи табло Сет {snum}"},
            caption={"en": "Correction-resolved scoring entries, not verified video rallies", "ru": "Записи очков с учётом исправлений, не подтверждённые видео розыгрыши"},
        )
    ev_drawer = ""
    if ev_rows:
        etbl = render_table_html(
            [{"en": "Event", "ru": "Событие"}, {"en": "Type", "ru": "Тип"}, {"en": "Board score", "ru": "Счёт табло"}, {"en": "Clock", "ru": "Таймер"}],
            ev_rows,
            fit=True,
            aria_label={"en": f"Scorecard event table set {snum}", "ru": f"Таблица событий табло сет {snum}"},
        )
        ev_drawer = (
            "<details><summary>"
            f'<span>{bi_html({"en": "Scorecard event table", "ru": "Таблица событий табло"})}</span>'
            f'<span class="summary-meta">{len(ev_rows)}</span>'
            f'</summary><div class="drawer-body">{etbl}</div></details>'
        )
    note_html = f"<p>{bi_html(set_note)}</p>" if set_note else ""
    fig = (
        f"{note_html}"
        f'<figure id="set{snum}-scorecard">'
        f'<figcaption>{bi_html({"en": f"Set {snum} · scorecard {sc_fin[0]}–{sc_fin[1]}; reference {ref_fin[0]}–{ref_fin[1]}", "ru": f"Сет {snum} · табло {sc_fin[0]}–{sc_fin[1]}; справочно {ref_fin[0]}–{ref_fin[1]}"})}</figcaption>'
        f'<div class="tscroll" tabindex="0">{svg}</div>'
        f"<p>{desc}</p>{runs_html}{ev_drawer}</figure>"
    )
    return fig


def _widget_set_flow_scrubbers(ctx, params, caption):
    metrics = ctx["metrics"]
    ins_map = {int(s["set"]): s for s in (ctx["insights"].get("sets") or [])}
    req_sets = set(int(s) for s in params["sets"]) if "sets" in params else None
    as_drawers = bool(params.get("as_drawers", True))
    set_notes = params.get("set_notes") or {}
    opp = str(metrics.get("opponent") or "Opponent")
    tech_ok = bool((metrics.get("analytical_eligibility") or {}).get("technical_observations"))
    blocks = []

    for raw_s in metrics.get("sets") or []:
        snum = int(raw_s["set"])
        if req_sets and snum not in req_sets:
            continue
        s_ins = ins_map.get(snum, {})
        snote = set_notes.get(str(snum))
        parts = []
        if raw_s.get("score_timeline"):
            fig, nruns = _render_single_scrubber(raw_s, s_ins, opp, set_note=snote, tech_ok=tech_ok)
            parts.append(fig)
            snote = None  # Avoid repeating note if both video scrubber and scorecard appear in same set
        if isinstance(s_ins.get("scorecard"), dict):
            parts.append(_render_scorecard_detail(snum, s_ins, opp, set_note=snote))
        if not parts:
            if not snote:
                continue
            # No retained rally trace and no scorecard for this set: still
            # render the authored set note (conflict explanations, coverage
            # limits) and keep the #set<snum> overview destination alive.
            obs = s_ins.get("observed_score") or s_ins.get("official_score") or [0, 0]
            meta_txt = f"{obs[0]}–{obs[1]} · {s_ins.get('logged', 0)}/{s_ins.get('expected', 0)}"
            title_bi = {
                "en": f"Set {snum} · {obs[0]}–{obs[1]} · No retained rally trace",
                "ru": f"Сет {snum} · {obs[0]}–{obs[1]} · Нет сохранённых розыгрышей",
            }
            body = f"<p>{bi_html(snote)}</p>"
            if as_drawers:
                blocks.append(
                    f'<details id="set{snum}"><summary><span>{bi_html(title_bi)}</span>'
                    f'<span class="summary-meta">{meta_txt}</span></summary>'
                    f'<div class="drawer-body">{body}</div></details>'
                )
            else:
                blocks.append(f'<div id="set{snum}">{body}</div>')
            continue
        content = "".join(parts)
        if as_drawers:
            obs = s_ins.get("observed_score") or s_ins.get("official_score") or [0, 0]
            meta_txt = f"{obs[0]}–{obs[1]} · {s_ins.get('logged', 0)}/{s_ins.get('expected', 0)}"
            if isinstance(s_ins.get("scorecard"), dict):
                title_bi = {"en": f"Set {snum} · {obs[0]}–{obs[1]} · Scorecard trace & {s_ins.get('logged', 0)}-rally log", "ru": f"Сет {snum} · {obs[0]}–{obs[1]} · История табло и {s_ins.get('logged', 0)} видеорозыгрышей"}
            else:
                title_bi = {"en": f"Set {snum} · {obs[0]}–{obs[1]} · Detailed score flow & {s_ins.get('logged', 0)} rallies", "ru": f"Сет {snum} · {obs[0]}–{obs[1]} · График хода счёта и {s_ins.get('logged', 0)} розыгрышей"}
            blocks.append(
                f"<details><summary><span>{bi_html(title_bi)}</span>"
                f'<span class="summary-meta">{meta_txt}</span></summary>'
                f'<div class="drawer-body">{content}</div></details>'
            )
        else:
            blocks.append(content)
    if caption:
        blocks.append(f'<p class="small">{bi_html(caption)}</p>')
    return "".join(blocks)


def _widget_sideout_duel(ctx, params, caption):
    metrics = ctx["metrics"]
    ins_map = {int(s["set"]): s for s in (ctx["insights"].get("sets") or [])}
    brows = []
    trows = []
    for raw_s in metrics.get("sets") or []:
        snum = int(raw_s["set"])
        so = raw_s.get("sideout") or {}
        bp = raw_s.get("breakpoint") or {}
        if not so or not bp:
            continue
        us_r = float(so.get("rate") or 0.0) * 100.0
        opp_won = int(bp.get("attempts") or 0) - int(bp.get("won") or 0)
        opp_att = int(bp.get("attempts") or 0)
        opp_r = (opp_won / opp_att * 100.0) if opp_att else 0.0
        bp_r = float(bp.get("rate") or 0.0) * 100.0
        brows.append(
            f'<div class="brow"><span class="bl">{bi_html({"en": f"Set {snum} · HS11 SO", "ru": f"Сет {snum} · Съём HS11"})}</span>'
            f'<span class="bt"><i class="bf us" style="width:{us_r:.1f}%"></i></span>'
            f'<span class="bv">{so.get("won", 0)}/{so.get("attempts", 0)} ({us_r:.1f}%)</span></div>'
            f'<div class="brow"><span class="bl">{bi_html({"en": f"Set {snum} · Opp SO", "ru": f"Сет {snum} · Съём соп."})}</span>'
            f'<span class="bt"><i class="bf them" style="width:{opp_r:.1f}%"></i></span>'
            f'<span class="bv">{opp_won}/{opp_att} ({opp_r:.1f}%)</span></div>'
        )
        sc = raw_s.get("observed_score") or raw_s.get("official_score") or [0, 0]
        f10 = ((ins_map.get(snum) or {}).get("first_10") or {}).get("score_after")
        f10_txt = f"{f10[0]}–{f10[1]}" if f10 else "—"
        runs = raw_s.get("longest_observed_runs") or {}
        runs_txt = f"+{runs.get('us', 0)} / −{runs.get('them', 0)}"
        lc_txt = str(raw_s.get("observed_lead_changes") if raw_s.get("observed_lead_changes") is not None else "—")
        trows.append([
            {"en": f"Set {snum}", "ru": f"Сет {snum}"},
            f"{sc[0]}–{sc[1]}",
            f10_txt,
            f"{so.get('won', 0)}/{so.get('attempts', 0)} ({us_r:.1f}%)",
            f"{opp_won}/{opp_att} ({opp_r:.1f}%)",
            f"{bp.get('won', 0)}/{bp.get('attempts', 0)} ({bp_r:.1f}%)",
            runs_txt,
            lc_txt,
        ])
    so_all = metrics.get("sideout") or {}
    opp_all = ctx["insights"].get("opponent_sideout_implied") or {}
    if so_all and opp_all:
        u_tot = float(so_all.get("rate") or 0.0) * 100.0
        o_tot = float(opp_all.get("rate") or 0.0) * 100.0
        brows.append(
            f'<div class="brow"><span class="bl"><strong>{bi_html({"en": "Match · HS11 SO", "ru": "Матч · Съём HS11"})}</strong></span>'
            f'<span class="bt"><i class="bf us" style="width:{u_tot:.1f}%"></i></span>'
            f'<span class="bv"><strong>{so_all.get("won", 0)}/{so_all.get("attempts", 0)} ({u_tot:.1f}%)</strong></span></div>'
            f'<div class="brow"><span class="bl"><strong>{bi_html({"en": "Match · Opp SO", "ru": "Матч · Съём соп."})}</strong></span>'
            f'<span class="bt"><i class="bf them" style="width:{o_tot:.1f}%"></i></span>'
            f'<span class="bv"><strong>{opp_all.get("won", 0)}/{opp_all.get("attempts", 0)} ({o_tot:.1f}%)</strong></span></div>'
        )
    summary_tbl = ""
    if trows:
        summary_tbl = render_table_html(
            [
                {"en": "Set", "ru": "Сет"},
                {"en": "Score", "ru": "Счёт"},
                {"en": "First 10", "ru": "Первые 10"},
                {"en": "HS11 SO", "ru": "Съём HS11"},
                {"en": "Opp SO", "ru": "Съём соп."},
                {"en": "HS11 BP", "ru": "Подача HS11"},
                {"en": "Max runs", "ru": "Серии"},
                {"en": "Lead chg", "ru": "Смены"},
            ],
            trows,
            fit=True,
            aria_label={"en": "Set-by-set side-out and run summary", "ru": "Сводная таблица по партиям"},
        )
    cap_html = f'<figcaption>{bi_html(caption)}</figcaption>' if caption else ""
    return (
        '<figure><p class="ftitle">'
        f'{bi_html({"en": "Side-out duel & set summary", "ru": "Дуэль на приёме и сводка по сетам"})}</p>'
        f'<div class="bars">{"".join(brows)}</div>{summary_tbl}{cap_html}</figure>'
    )


def _widget_score_phase_rates(ctx, params, caption):
    phases = ctx["insights"].get("by_score_phase") or {}
    labels = (
        ("opening", {"en": "Opening 0–7", "ru": "Начало 0–7"}),
        ("middle", {"en": "Middle 8–15", "ru": "Середина 8–15"}),
        ("closing", {"en": "Closing 16+", "ru": "Концовка 16+"}),
    )
    trows = []
    for key, lbl in labels:
        p = phases.get(key) or {}
        so = p.get("sideout") or {}
        bp = p.get("breakpoint") or {}
        trows.append([
            lbl,
            f"{so.get('won', 0)}/{so.get('attempts', 0)} · {float(so.get('rate') or 0.0)*100:.1f}%",
            f"{bp.get('won', 0)}/{bp.get('attempts', 0)} · {float(bp.get('rate') or 0.0)*100:.1f}%",
        ])
    return render_table_html(
        [{"en": "Score phase", "ru": "Фаза счёта"}, {"en": "Side-out", "ru": "Съём"}, {"en": "Break-point", "ru": "Очки на подаче"}],
        trows,
        fit=True,
        aria_label={"en": "Rates by score phase", "ru": "Показатели по фазам счёта"},
        caption=caption,
    )


def _widget_opponent_serve_turns(ctx, params, caption):
    trows = []
    for s in ctx["insights"].get("sets") or []:
        ost = s.get("opponent_serve_turns")
        if not ost:
            continue
        trows.append([
            {"en": f"Set {s['set']}", "ru": f"Сет {s['set']}"},
            str(ost["count"]),
            str(ost["scored_0"]),
            str(ost["scored_1"]),
            str(ost["scored_2plus"]),
            str(ost["max"]),
        ])
    return render_table_html(
        [
            {"en": "Set", "ru": "Сет"},
            {"en": "Turns", "ru": "Серии"},
            "0",
            "1",
            "2+",
            {"en": "Max", "ru": "Макс."},
        ],
        trows,
        fit=True,
        aria_label={"en": "Opponent service turns", "ru": "Подходы соперника на подаче"},
        caption=caption,
    )


def _widget_rotation_analysis(ctx, params, caption):
    pa = (ctx["metrics"].get("player_analysis") or {})
    rot = pa.get("rotations") or {}
    elig = bool((rot.get("eligibility") or {}).get("rates_allowed"))
    per = rot.get("per_rotation") or {}

    if elig:
        avg_so = float((ctx["metrics"].get("sideout") or {}).get("rate") or 0.0) * 100.0
        avg_bp = float((ctx["metrics"].get("breakpoint") or {}).get("rate") or 0.0) * 100.0
        rec_rows, sv_rows = [], []
        for rname in ("R1", "R2", "R3", "R4", "R5", "R6"):
            rd = per.get(rname) or {}
            ra = int(rd.get("receive_attempts") or 0)
            rw = int(rd.get("receive_won") or 0)
            rr = float(rd.get("receive_rate") or 0.0) * 100.0
            rec_rows.append(
                f'<div class="brow"><span class="bl">{rname}</span>'
                f'<span class="bt"><i class="bf us" style="width:{rr:.1f}%"></i><i class="ref" style="left:{avg_so:.1f}%"></i></span>'
                f'<span class="bv">{rw}/{ra} ({rr:.1f}%)</span></div>'
            )
            sa = int(rd.get("serve_attempts") or 0)
            sw = int(rd.get("serve_won") or 0)
            sr = float(rd.get("serve_rate") or 0.0) * 100.0
            sv_rows.append(
                f'<div class="brow"><span class="bl">{rname}</span>'
                f'<span class="bt"><i class="bf them" style="width:{sr:.1f}%"></i><i class="ref" style="left:{avg_bp:.1f}%"></i></span>'
                f'<span class="bv">{sw}/{sa} ({sr:.1f}%)</span></div>'
            )
        cap_html = f"<figcaption>{bi_html(caption)}</figcaption>" if caption else ""
        return (
            f'<figure><p class="ftitle">{bi_html({"en": "Rotation receive side-out vs match average", "ru": "Съём по расстановкам (R1–R6) и средний уровень"})}</p>'
            f'<div class="bars">{"".join(rec_rows)}</div>'
            f'<p class="ftitle" style="margin-top:14px">{bi_html({"en": "Rotation serve break-point vs match average", "ru": "Очки на своей подаче по расстановкам"})}</p>'
            f'<div class="bars">{"".join(sv_rows)}</div>{cap_html}</figure>'
        )

    # Restricted match: descriptive starting rotations & checkpoints only (no efficiency rates)
    ap = rot.get("anchor_provenance") or {}
    trows = []
    for snum_str in sorted(ap.keys(), key=lambda k: int(k)):
        info = ap[snum_str] or {}
        fs = (info.get("first_server") or {}).get("team") or "unknown"
        fs_bi = {"en": "HS11", "ru": "HS11"} if fs == "us" else ({"en": "Opponent", "ru": "Соперник"} if fs == "them" else "?")
        sr = info.get("start_rotation") or {}
        sr_lbl = sr.get("label") or "—"
        sr_src = sr.get("source") or ""
        cps = info.get("checkpoints") or []
        cp_txt = ", ".join(f"{c.get('label')}@r{c.get('rally')}" for c in cps) if cps else "—"
        trows.append([{"en": f"Set {snum_str}", "ru": f"Сет {snum_str}"}, fs_bi, f"{sr_lbl} ({sr_src})" if sr_src else sr_lbl, cp_txt])
    cov = rot.get("coverage") or {}
    cap = caption or {
        "en": f"Descriptive rotation alignment only ({cov.get('known_rotation', 0)}/{cov.get('official_rallies', 0)} rallies labelled; rotation rates withheld for restricted match).",
        "ru": f"Только описательная привязка расстановок ({cov.get('known_rotation', 0)}/{cov.get('official_rallies', 0)} розыгрышей; показатели эффективности скрыты).",
    }
    return render_table_html(
        [
            {"en": "Set", "ru": "Сет"},
            {"en": "First serve", "ru": "Первая подача"},
            {"en": "Start rotation", "ru": "Стартовая расстановка"},
            {"en": "Verified checkpoints", "ru": "Подтверждённые точки"},
        ],
        trows,
        fit=True,
        aria_label={"en": "Descriptive rotation provenance", "ru": "Описательная привязка расстановок"},
        caption=cap,
    )


def _widget_player_skills_audit(ctx, params, caption):
    pa = (ctx["metrics"].get("player_analysis") or {})
    skills = (pa.get("players") or {}).get("skills") or {}
    names = (
        ("serve", {"en": "Serve", "ru": "Подача"}),
        ("reception", {"en": "Reception", "ru": "Приём"}),
        ("attack", {"en": "Attack", "ru": "Атака"}),
        ("set", {"en": "Setting", "ru": "Передача"}),
        ("block", {"en": "Block", "ru": "Блок"}),
        ("dig", {"en": "Defence", "ru": "Защита"}),
    )
    trows = []
    for key, bi_name in names:
        sk = skills.get(key) or {}
        trows.append([
            bi_name,
            str(sk.get("observed", 0)),
            str(sk.get("attributed", 0)),
            str(sk.get("classified", 0)),
            str(sk.get("eligible", 0)),
            str(sk.get("unknown_actor", 0)),
            str(sk.get("unknown_outcome", 0)),
        ])
    return render_table_html(
        [
            {"en": "Skill", "ru": "Элемент"},
            {"en": "Seen", "ru": "Видно"},
            {"en": "Attributed", "ru": "Игрок изв."},
            {"en": "Graded", "ru": "Оценено"},
            {"en": "Eligible", "ru": "В расчёте"},
            {"en": "Unk. actor", "ru": "Игрок незв."},
            {"en": "Unk. grade", "ru": "Исход незв."},
        ],
        trows,
        fit=False,
        aria_label={"en": "Sample by volleyball skill", "ru": "Выборка по элементам"},
        caption=caption,
    )


def _widget_chronology_summary(ctx, params, caption):
    metrics = ctx["metrics"]
    is_home = bool(metrics.get("home", True))
    inp = metrics.get("inputs") or {}
    off_sets = inp.get("official_set_scores") or metrics.get("official_set_scores") or []
    obs_sets = inp.get("observed_set_scores")

    def home_str(pairs):
        return " · ".join(f"{s[0]}–{s[1]}" if is_home else f"{s[1]}–{s[0]}" for s in pairs if len(s) == 2)

    parts = []
    url = html.escape(str(metrics.get("official_url") or ""), quote=True)
    link_en = f' <a href="{url}">Official result</a>.' if url else ""
    link_ru = f' <a href="{url}">Официальный результат</a>.' if url else ""
    parts.append(
        f"<p><b>{bi_html({'en': 'Nevobo, home first', 'ru': 'Nevobo, хозяева первыми'})}</b> — {home_str(off_sets)}."
        + (f'<span lang="en" data-lang="en">{link_en}</span><span lang="ru" data-lang="ru">{link_ru}</span>' if url else "")
        + "</p>"
    )
    if obs_sets:
        parts.append(
            f"<p><b>{bi_html({'en': 'Recording order, home first', 'ru': 'Порядок записи, хозяева первыми'})}</b> — {home_str(obs_sets)}.</p>"
        )

    trows = []
    for raw_s in metrics.get("sets") or []:
        snum = int(raw_s["set"])
        sc = raw_s.get("observed_score") or raw_s.get("official_score") or [0, 0]
        logged = int(raw_s.get("logged_rallies") or 0)
        exp = logged + int(raw_s.get("missing_rallies") or 0)
        trows.append([str(snum), f"{sc[0]}–{sc[1]}", f"{logged}/{exp}"])
    parts.append(
        render_table_html(
            [{"en": "Set", "ru": "Сет"}, {"en": "HS11–Opp", "ru": "HS11–Соп."}, {"en": "Retained", "ru": "Сохранено"}],
            trows,
            fit=True,
            aria_label={"en": "Set scores and coverage", "ru": "Счёт и покрытие по сетам"},
            caption=caption,
        )
    )
    return "".join(parts)


def _render_widget(block, ctx):
    wname = block["widget"]
    params = block.get("params") or {}
    caption = block.get("caption")
    dispatch = {
        "score_flow_overview": _widget_score_flow_overview,
        "set_flow_scrubbers": _widget_set_flow_scrubbers,
        "sideout_duel": _widget_sideout_duel,
        "score_phase_rates": _widget_score_phase_rates,
        "opponent_serve_turns": _widget_opponent_serve_turns,
        "rotation_analysis": _widget_rotation_analysis,
        "player_skills_audit": _widget_player_skills_audit,
        "chronology_summary": _widget_chronology_summary,
    }
    return dispatch[wname](ctx, params, caption)


def _render_edition_footer(editorial, metrics, meta):
    edition = str(meta.get("edition") or "original")
    ed_bi = {
        "original": {"en": "Original", "ru": "Исходная"},
        "revised": {"en": "Revised", "ru": "Обновлено"},
        "reconstructed": {"en": "Reconstructed", "ru": "Восстановлено"},
    }.get(edition, {"en": edition.title(), "ru": edition})
    gen_date = str(meta.get("generated_at") or "")[:10]
    src_rev = str(metrics.get("source_revision") or meta.get("source_revision") or "")
    cutoff = str(meta.get("evidence_cutoff") or "")
    scope = str(meta.get("publication_scope") or "team_only")
    meta_pill = {"en": f"{ed_bi['en']} · {gen_date}", "ru": f"{ed_bi['ru']} · {gen_date}"} if gen_date else ed_bi

    reason = meta.get("editorial_reason")
    reason_en = f" ({reason})" if reason else ""
    reason_ru = f" ({reason})" if reason else ""
    p1_en = f"**{ed_bi['en']} edition{reason_en}:** Source snapshot `{src_rev}` (cutoff `{cutoff}`, scope `{scope}`)."
    p1_ru = f"**Версия {ed_bi['ru']}{reason_ru}:** срез `{src_rev}` (граница `{cutoff}`, режим `{scope}`)."

    notes_html = [f"<p>{bi_html({'en': p1_en, 'ru': p1_ru})}</p>"]
    for note in editorial.get("edition_notes") or []:
        notes_html.append(f"<p>{bi_html(note)}</p>")

    url = str(metrics.get("official_url") or "")
    links = [f'<a href="{html.escape(url, quote=True)}">{bi_html({"en": "Official Nevobo match", "ru": "Протокол Nevobo"})}</a>'] if url else []
    links_html = f'<p>{" · ".join(links)}</p>' if links else ""
    return (
        '<footer class="report-footer"><details id="edition-history"><summary>'
        f'<span>{bi_html({"en": "Evidence scope, cutoffs & edition history", "ru": "Границы данных, срез и история версий"})}</span>'
        f'<span class="summary-meta">{bi_html(meta_pill)}</span>'
        f'</summary><div class="drawer-body">{"".join(notes_html)}{links_html}</div></details></footer>'
    )


def _pinned_match_inputs(metrics, meta):
    """Resolve archive-time public inputs. Old and consolidated revisions coexist."""
    root = Path(__file__).resolve().parent.parent
    revision = meta.get("source_revision")
    if not isinstance(revision, str) or not re.fullmatch(r"[0-9a-f]{7,64}", revision):
        return None
    if subprocess.run(["git", "cat-file", "-e", f"{revision}^{{commit}}"], cwd=root,
                      capture_output=True).returncode:
        return None

    def load(*paths):
        for path in paths:
            probe = subprocess.run(["git", "show", f"{revision}:{path}"], cwd=root, capture_output=True)
            if probe.returncode == 0:
                return probe.stdout
        return None

    season, mid = metrics["season"], metrics["match_id"]
    gid = metrics.get("overlay_game_id")
    overlay = load(f"data/overlay/game-{gid}.json") if type(gid) is int else None
    roster = load(f"data/{season}/matches/{mid}/roster.json", f"data/rosters/{season}/{mid}.json")
    profile = load("team-profile.md")
    return overlay, roster, profile


def render_match_report(folder, metrics, meta, *, data_root=None, profile_path=None):
    """Render a complete responsive post-match HTML report from editorial.json + metrics.json.

    When meta.source_revision resolves to a commit, the overlay, roster and team profile are read
    from that revision so the page reproduces what the author saw; data_root and profile_path are
    fallbacks for a missing overlay or profile. A missing or invalid pinned roster is omitted.
    If the revision cannot be resolved, all three inputs use the supplied local paths."""
    ed_path = Path(folder) / "editorial.json"
    editorial = json.loads(ed_path.read_text(encoding="utf-8"))
    validate_match_editorial(editorial, metrics)

    overlay_dir = (Path(data_root) / "overlay") if data_root else None
    pinned = _pinned_match_inputs(metrics, meta)
    if pinned is None:
        roster = _load_match_roster(data_root, metrics.get("season"), metrics.get("match_id"))
        ins = compute_insights(metrics, overlay_dir=overlay_dir)
        role_map = _load_role_map(profile_path or (Path(folder).resolve().parents[2] / "team-profile.md"))
    else:
        overlay, roster_bytes, profile = pinned
        import roster as roster_mod
        try:
            roster = roster_mod.validate(json.loads(roster_bytes), metrics["match_id"]) if roster_bytes else None
        except ValueError:  # JSON decoding and roster validation errors
            roster = None
        with tempfile.TemporaryDirectory(prefix="hs11-pinned-match-") as temp:
            pinned_root = Path(temp)
            if overlay is not None:
                (pinned_root / f"game-{metrics['overlay_game_id']}.json").write_bytes(overlay)
            if profile is not None:
                (pinned_root / "team-profile.md").write_bytes(profile)
            ins = compute_insights(metrics, overlay_dir=pinned_root if overlay is not None else overlay_dir)
            role_map = _load_role_map(
                pinned_root / "team-profile.md" if profile is not None
                else (profile_path or (Path(folder).resolve().parents[2] / "team-profile.md")))

    ctx = {
        "metrics": metrics,
        "meta": meta,
        "insights": ins,
        "role_map": role_map,
    }
    w_renderer = lambda b: _render_widget(b, ctx)

    mdate = dt.date.fromisoformat(metrics["match_date"])
    d_bi = _short_date_bi(mdate)
    is_home = bool(metrics.get("home", True))
    venue_en = "Home" if is_home else "Away"
    venue_ru = "Дома" if is_home else "Выезд"
    eyebrow = {"en": f"Post-Match Review · {d_bi['en']} {mdate.year} · {venue_en}", "ru": f"Разбор матча · {d_bi['ru']} {mdate.year} · {venue_ru}"}

    ed_str = str(meta.get("edition") or "original").title()
    ed_ru = {"Original": "Исходная", "Revised": "Обновлено", "Reconstructed": "Восстановлено"}.get(ed_str, ed_str)
    elig = bool((metrics.get("analytical_eligibility") or {}).get("season_rate_aggregation"))
    logged = int(metrics.get("logged_rallies") or 0)
    exp = int(metrics.get("expected_rallies") or 0)
    scope_en = "Accepted video" if elig else "Restricted film"
    scope_ru = "Полная запись" if elig else "Ограниченная запись"
    if "player_analysis" in metrics and elig:
        scope_en += " & player evidence"
        scope_ru += " и данные игроков"
    gen_date = str(meta.get("generated_at") or "")
    gen_str = f" {_short_date_bi(dt.date.fromisoformat(gen_date[:10]))['en']}" if len(gen_date) >= 10 else ""
    gen_ru = f" {_short_date_bi(dt.date.fromisoformat(gen_date[:10]))['ru']}" if len(gen_date) >= 10 else ""
    prov_pill = {
        "en": f"{ed_str}{gen_str} · {scope_en} ({logged}/{exp})",
        "ru": f"{ed_ru}{gen_ru} · {scope_ru} ({logged}/{exp})",
    }

    opp = str(metrics["opponent"])
    res = metrics["official_result"]
    if is_home:
        h1_html = f'{html.escape(TEAM)} <span class="score-accent">{res[0]}–{res[1]}</span> {html.escape(opp)}'
        page_title = html.escape(f"{TEAM} {res[0]}–{res[1]} {opp} · Match review")
    else:
        h1_html = f'{html.escape(opp)} <span class="score-accent">{res[1]}–{res[0]}</span> {html.escape(TEAM)}'
        page_title = html.escape(f"{opp} {res[1]}–{res[0]} {TEAM} · Match review")

    inp = metrics.get("inputs") or {}
    chrono_sets = inp.get("observed_set_scores") or inp.get("official_set_scores") or metrics.get("official_set_scores") or []
    set_pills = []
    for i, sc in enumerate(chrono_sets, start=1):
        if len(sc) != 2:
            continue
        win = int(sc[0]) > int(sc[1])
        cls_attr = ' class="w"' if win else ""
        chk = " ✓" if win else ""
        set_pills.append(f'<span{cls_attr}>{bi_html({"en": f"S{i} {sc[0]}–{sc[1]}{chk}", "ru": f"С{i} {sc[0]}–{sc[1]}{chk}"})}</span>')

    hero = editorial["hero"]
    hero_html = (
        '<article class="hero-card">'
        f'<div class="hero-top"><p class="eyebrow">{bi_html(eyebrow)}</p><a class="prov-pill" href="#edition-history">{bi_html(prov_pill)}</a></div>'
        f"<h1>{h1_html}</h1>"
        f'<div class="sets" aria-label="Set scores">{"".join(set_pills)}</div>'
        f'<p class="lede">{bi_html(hero["lede"])}</p>'
        f'{_render_hero_kpis(hero, metrics, ins)}'
        "</article>"
    )
    overview_html = (
        '<section class="accordion-stack" id="overview" aria-label="Match overview">'
        f'{hero_html}{render_blocks(editorial["overview_blocks"], w_renderer)}'
        "</section>"
    )

    ch = editorial["coaching"]
    ch_sub = ch.get("subtitle") or {"en": "Actionable habits & courtside triggers", "ru": "Практический фокус и решения на площадке"}
    coaching_html = (
        '<section class="section-card" id="coaching" aria-labelledby="coaching-h">'
        '<div class="section-bar">'
        f'<h2 id="coaching-h">{bi_html({"en": "Coaching Priorities", "ru": "Приоритеты тренировок"})}</h2>'
        f'<span class="muted">{bi_html(ch_sub)}</span>'
        "</div>"
        f'{render_blocks(ch["blocks"], w_renderer)}'
        "</section>"
    )

    players_html = _render_players_section(editorial, metrics, role_map, w_renderer)
    roster_html = _render_roster_section(
        roster, metrics, role_map)

    an = editorial["analysis"]
    an_sub = an.get("subtitle") or {"en": "Score overview stays visible; set charts, scrubbers & methodology open on demand.", "ru": "Общий ход счёта виден сразу; детальные графики, расстановки и методика открываются по клику."}
    toggle_btn = (
        '<button type="button" class="btn-outline" data-toggle-all="analysis" aria-expanded="false">'
        f'<span class="exp-lbl">{bi_html({"en": "Expand all", "ru": "Развернуть все"})}</span>'
        f'<span class="col-lbl" hidden>{bi_html({"en": "Collapse all", "ru": "Свернуть все"})}</span>'
        "</button>"
    )
    analysis_html = (
        '<section class="accordion-stack" id="analysis" aria-labelledby="analysis-h">'
        '<div class="section-bar">'
        f'<div><h2 id="analysis-h">{bi_html({"en": "Deep Match & Score-Flow Analysis", "ru": "Глубокий анализ счёта и розыгрышей"})}</h2>'
        f'<p class="muted" style="margin:2px 0 0">{bi_html(an_sub)}</p></div>'
        f"{toggle_btn}"
        "</div>"
        f'{render_blocks(an["blocks"], w_renderer)}'
        "</section>"
    )

    footer_html = _render_edition_footer(editorial, metrics, meta)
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
        f"{overview_html}{coaching_html}{roster_html}{players_html}{analysis_html}{footer_html}"
        "</main></body></html>\n"
    )


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("folder", type=Path, help="match-reviews/<season>/<match_id> containing editorial.json + metrics.json + metadata.json")
    ap.add_argument("--output", type=Path, help="optional output HTML path (defaults to stdout)")
    ap.add_argument("--data", type=Path, default=Path("data"), help="data directory (default: data)")
    ap.add_argument("--profile", type=Path, default=Path("team-profile.md"), help="team profile path (default: team-profile.md)")
    args = ap.parse_args(argv)
    metrics = json.loads((args.folder / "metrics.json").read_text(encoding="utf-8"))
    meta_path = args.folder / "metadata.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.is_file() else {"match_id": args.folder.name}
    out_html = render_match_report(args.folder, metrics, meta, data_root=args.data, profile_path=args.profile)
    if args.output:
        args.output.write_text(out_html, encoding="utf-8")
    else:
        sys.stdout.write(out_html)
    return 0


if __name__ == "__main__":
    sys.exit(main())
