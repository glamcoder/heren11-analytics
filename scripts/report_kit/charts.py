"""Parameterised score-flow chart (inline SVG plus a small scrubber).

Team labels are passed in; nothing is hard-coded. Gaps in the rally timeline are
drawn as hatched bands and never bridged.
"""
import html as H
import json
import re

from .i18n import i18n_text, i18n_attrs
from .render import AWAY_COLOR as THEM, HOME_COLOR as US, PHASE_LABEL, esc


_SID = re.compile(r"[A-Za-z][A-Za-z0-9_-]*\Z")
CONF_WORD = {"low", "medium", "high"}


def _check_sid(sid):
    if not isinstance(sid, str) or not _SID.match(sid):
        raise ValueError(f"sid must be an HTML-id-safe string, got {sid!r}")


RU_PHASE = {"serve":"подача","reception":"приём","first_attack":"первая атака","transition":"доигровка","unknown":"не определена"}
RU_SOURCE = {"observed":"наблюдение","inferred":"выведено","unknown":"неизвестно"}
RU_CONF = {"high":"высокая уверенность","medium":"средняя уверенность","low":"низкая уверенность"}

def phase_tag(r, lang="en"):
    """Visible/accessible text for a reviewed rally; uncertainty is shown, unknown stays unknown."""
    if r.get("review_status") != "reviewed":
        return ""
    ph = r.get("phase", "unknown")
    if lang == "ru":
        if ph == "unknown":
            return "просмотрено: фаза не определена"
        return f'просмотрено: {RU_PHASE.get(ph,"не определена")} ({RU_CONF.get(r.get("phase_confidence"),"уверенность неизвестна")})'
    if ph == "unknown":
        return "reviewed: phase not identified"
    conf = r.get("phase_confidence", "unknown")
    cw = f"{conf} confidence" if conf in CONF_WORD else "confidence unknown"
    return f"reviewed: decided in {PHASE_LABEL.get(ph, ph).lower()} ({cw})"


def _official_end(set_obj, official_end):
    """Explicit official_end wins; otherwise use the set's own published official_score."""
    return official_end if official_end else set_obj.get("official_score")


def _geometry(set_obj, official_end, highlights, checkpoints):
    """Plot extents computed from every plotted point: rallies, gaps, highlights, checkpoints, official end."""
    tl = set_obj["score_timeline"]
    expected = set_obj["logged_rallies"] + set_obj["missing_rallies"]
    ns = [expected, 1] + [r["rally"] for r in tl] + [b for _, b in set_obj["gaps"]] + [h["to"] for h in highlights] + [c["rally"] for c in checkpoints]
    n_max = max(ns)
    diffs = [0]
    for r in tl:
        diffs += [r["before"][0] - r["before"][1], r["after"][0] - r["after"][1]]
    if official_end:
        diffs.append(official_end[0] - official_end[1])
    diffs += [c["score"][0] - c["score"][1] for c in checkpoints]
    m = max(4, max(abs(x) for x in diffs))
    m = int(m + (4 - m % 4) % 4)
    return tl, expected, n_max, m


def _all_gaps(set_obj, tl, expected):
    """Declared gaps plus every unobserved rally number up to the expected total (leading, middle, trailing)."""
    missing = set()
    for a, b in set_obj["gaps"]:
        missing.update(range(a, b + 1))
    seen = {r["rally"] for r in tl}
    missing.update(n for n in range(1, expected + 1) if n not in seen)
    out = []
    for n in sorted(missing):
        if out and n == out[-1][1] + 1:
            out[-1][1] = n
        else:
            out.append([n, n])
    return out


def flow_chart(sid, set_obj, away_label, highlights=(), title=None, sub=None, caption=None, official_end=None, home_label="Home", checkpoints=(), ru=None):
    """Point-differential worm for one set; gaps drawn as hatched bands, never bridged.

    set_obj: dict with score_timeline (rallies with rally, before, after, serving,
    serving_source, optional review_status/phase/phase_confidence), logged_rallies,
    missing_rallies, gaps. Lines are drawn only inside contiguous observed segments;
    leading, middle and trailing gaps are hatched. sid must be a unique, HTML-id-safe
    string. Every text argument (title, sub, caption, labels) is escaped here; pass plain text.
    highlights: dicts with from, to, label, optional side == "them".
    checkpoints: dicts with rally, score [home, away]; drawn as hollow circles inside the range.
    """
    _check_sid(sid)
    highlights, checkpoints = list(highlights), list(checkpoints)
    official_end = _official_end(set_obj, official_end)
    opp_short = away_label
    bilingual = ru is not None
    ru = ru or {}
    def txt(en, russian, tag="span"):
        return i18n_text(en,russian,tag=tag) if bilingual else esc(en)
    def attrs(en,russian):
        return i18n_attrs(en,russian) if bilingual else f'aria-label="{esc(en)}"'
    def svgattrs(en,russian):
        return f' data-i18n-en="{esc(en)}" data-i18n-ru="{esc(russian)}"' if bilingual else ""
    def svgtext(en,russian):
        return esc(f"{en} / {russian}" if bilingual else en)
    rhome, raway = ru.get("home_label",home_label), ru.get("away_label",away_label)
    rt, rs, rc = ru.get("title","Ход счёта"),ru.get("sub",""),ru.get("caption","")
    en_title, en_caption = title or "Score flow", caption or ""
    tl, expected, n_max, m = _geometry(set_obj, official_end, highlights, checkpoints)
    W, Hh, L, R, T, B = 680, 250, 40, 56, 40, 30
    xs = lambda n: L + (W - L - R) * n / max(n_max, 1)
    ys = lambda v: T + (Hh - T - B) * (m - v) / (2 * m)
    p = [f'<svg class="flow-svg" viewBox="0 0 {W} {Hh}" role="img" aria-labelledby="{sid}-t {sid}-d"><title id="{sid}-t"{svgattrs(en_title,rt)}>{svgtext(en_title,rt)}</title><desc id="{sid}-d"{svgattrs(en_caption,rc)}>{svgtext(en_caption,rc)}</desc>']
    p.append(f'<defs><pattern id="{sid}-h" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><rect width="6" height="6" fill="#f3f5f8"/><line x1="0" y1="0" x2="0" y2="6" stroke="#c6cfda" stroke-width="2"/></pattern>'
             f'<clipPath id="{sid}-up"><rect x="0" y="0" width="{W}" height="{ys(0):.1f}"/></clipPath><clipPath id="{sid}-dn"><rect x="0" y="{ys(0):.1f}" width="{W}" height="{Hh}"/></clipPath></defs>')
    step = 4 if m <= 8 else (5 if m <= 15 else 10)
    v = -m
    while v <= m:
        if v % step == 0:
            y = ys(v)
            p.append(f'<line x1="{L}" x2="{W-R}" y1="{y:.1f}" y2="{y:.1f}" stroke="{"#9aa9ba" if v==0 else "#e6ebf1"}" stroke-width="{1.4 if v==0 else 1}"/>')
            p.append(f'<text x="{L-6}" y="{y+4:.1f}" font-size="12" text-anchor="end" fill="#56677c">{"+" if v>0 else ""}{v}</text>')
        v += 1
    gaps = _all_gaps(set_obj, tl, expected)
    for a, b in gaps:
        x0, x1 = xs(a - 1), xs(b)
        p.append(f'<rect x="{x0:.1f}" y="{T}" width="{max(x1-x0,3):.1f}" height="{Hh-T-B}" fill="url(#{sid}-h)"/>')
        if x1 - x0 > 56:
            p.append(f'<text x="{(x0+x1)/2:.1f}" y="{T+14}" font-size="12" text-anchor="middle" fill="#56677c"{svgattrs("not validated","нет данных")}>{svgtext("not validated","нет данных")}</text>')
    placed = []
    for hi, h in enumerate(highlights):
        hr = ru.get("highlight_labels", [x["label"] for x in highlights])[hi]
        x0, x1 = xs(h["from"] - 1), xs(h["to"])
        col = THEM if h.get("side") == "them" else US
        p.append(f'<rect x="{x0:.1f}" y="{T}" width="{x1-x0:.1f}" height="{Hh-T-B}" fill="{col}" opacity=".09"/>')
        cx = (x0 + x1) / 2
        half = 3.8 * max(len(h["label"]),len(hr)) if bilingual else 3.8 * len(h["label"])
        cx = min(max(cx, L + half), W - 4 - half)
        row = 0
        while any(r == row and abs(cx - px) < half + ph + 6 for px, ph, r in placed):
            row += 1
        placed.append((cx, half, row))
        p.append(f'<text x="{cx:.1f}" y="{T-22+row*14:.1f}" font-size="12" font-weight="700" text-anchor="middle" fill="{"#8a4416" if h.get("side")=="them" else "#1f4f8a"}"{svgattrs(h["label"],hr)}>{svgtext(h["label"],hr)}</text>')
    # lines only inside contiguous observed segments
    segs, cur, prev = [], [], None
    for r in tl:
        if cur and (r["rally"] != prev["rally"] + 1 or r["before"] != prev["after"]):
            segs.append(cur); cur = []
        cur.append(r); prev = r
    if cur: segs.append(cur)
    for seg in segs:
        pts = [(xs(seg[0]["rally"] - 1), ys(seg[0]["before"][0] - seg[0]["before"][1]))] + [(xs(r["rally"]), ys(r["after"][0] - r["after"][1])) for r in seg]
        d = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)
        area = f'{pts[0][0]:.1f},{ys(0):.1f} ' + d + f' {pts[-1][0]:.1f},{ys(0):.1f}'
        p.append(f'<polygon points="{area}" fill="{US}" opacity=".16" clip-path="url(#{sid}-up)"/><polygon points="{area}" fill="{THEM}" opacity=".18" clip-path="url(#{sid}-dn)"/>')
        p.append(f'<polyline points="{d}" fill="none" stroke="#17304d" stroke-width="2" stroke-linejoin="round"/>')
    for r in tl:
        if r.get("review_status") == "reviewed":
            p.append(f'<circle cx="{xs(r["rally"]):.1f}" cy="{Hh-B+6}" r="2.2" fill="#5f8fca"/>')
    for c in checkpoints:
        p.append(f'<circle class="checkpoint" cx="{xs(c["rally"]):.1f}" cy="{ys(c["score"][0]-c["score"][1]):.1f}" r="4.5" fill="#fff" stroke="#17304d" stroke-width="2"/>')
    last = tl[-1] if tl else None
    if official_end:
        # official final score: hollow circle at the end of the set, never joined to the observed line
        ex, ey = xs(n_max), ys(official_end[0] - official_end[1])
        if not (last and last["rally"] == n_max and list(last["after"]) == list(official_end)):
            p.append(f'<circle cx="{ex:.1f}" cy="{ey:.1f}" r="5" fill="#fff" stroke="#17304d" stroke-width="2"/>')
        p.append(f'<text x="{ex+6:.1f}" y="{ey+4:.1f}" font-size="13" font-weight="800" text-anchor="start" fill="#17304d">{esc(official_end[0])}–{esc(official_end[1])}</text>')
    elif last:
        # label the last OBSERVED score where it was observed, not at the end of a trailing gap
        ex, ey = xs(last["rally"]), ys(last["after"][0] - last["after"][1])
        p.append(f'<text x="{ex+6:.1f}" y="{ey+4:.1f}" font-size="13" font-weight="800" text-anchor="start" fill="#17304d">{esc(last["after"][0])}–{esc(last["after"][1])}</text>')
    for k in range(0, n_max + 1, 10):
        p.append(f'<text x="{xs(k):.1f}" y="{Hh-4}" font-size="12" text-anchor="middle" fill="#56677c">{k}</text>')
    p.append(f'<line class="vline" x1="0" x2="0" y1="{T}" y2="{Hh-B}" stroke="#17304d" stroke-dasharray="3 3" style="display:none"/><circle class="cursor" r="5.5" fill="#fff" stroke="#17304d" stroke-width="2.4" style="display:none"/></svg>')
    data = {"r": []}
    for r in tl:
        sv = {"us": f"{home_label} serving", "them": f"{opp_short} serving"}.get(r["serving"], "server unknown")
        if r["serving"] in ("us", "them"):
            sv += f' ({r["serving_source"]})'
        data["r"].append({"n": r["rally"], "b": f'{r["before"][0]}–{r["before"][1]}', "a": f'{r["after"][0]}–{r["after"][1]}',
                          "w": home_label if r["after"][0] > r["before"][0] else opp_short, "s": sv, "t": phase_tag(r),
                          "x": round(xs(r["rally"]), 1), "y": round(ys(r["after"][0] - r["after"][1]), 1)})
        if bilingual:
            rsrv = {"us":f"Подаёт {rhome}","them":f"Подаёт {raway}"}.get(r["serving"],"Подающий неизвестен")
            if r["serving"] in ("us","them"):
                rsrv += f' ({RU_SOURCE.get(r["serving_source"],"неизвестно")})'
            rw = rhome if r["after"][0] > r["before"][0] else raway
            phase = phase_tag(r,"ru")
            a = data["r"][-1]
            a["ru"] = f'Розыгрыш {a["n"]} · {a["b"]} → {a["a"]} · очко: {rw} · {rsrv}' + (" · "+phase if phase else "")
    payload = json.dumps(data, separators=(",", ":")).replace("<", "\\u003c")
    legend = (f'<span><i style="background:{US};opacity:.45"></i>{txt(home_label+" ahead",rhome+": ведёт")}</span><span><i style="background:{THEM};opacity:.5"></i>{txt(opp_short+" ahead",raway+": ведёт")}</span>'
              + (f'<span><i style="background:repeating-linear-gradient(45deg,#f3f5f8 0 3px,#c6cfda 3px 5px)"></i>{txt("not validated (gap)","нет подтверждённых данных")}</span>' if gaps else "")
              + (f'<span><i style="background:#5f8fca;border-radius:50%;width:7px;height:7px"></i>{txt("technically reviewed rally","розыгрыш просмотрен")}</span>' if any(r.get("review_status") == "reviewed" for r in tl) else ""))
    equivalent = ""
    if bilingual:
        # Native details/table offers keyboard access to the same observed points
        # even when JavaScript or interactive SVG is unavailable.
        heads = [("Rally","Розыгрыш"),("Before","До"),("After","После"),("Observation","Наблюдение")]
        equivalent = ('<details><summary>' + txt("Observed rally data","Данные розыгрышей") +
                      '</summary><div class="tscroll" tabindex="0" role="region" ' +
                      attrs("Observed rally data","Данные розыгрышей") + '><table><thead><tr>' +
                      "".join('<th scope="col">'+txt(e,r)+'</th>' for e,r in heads) +
                      '</tr></thead><tbody>')
        for entry in data["r"]:
            eng = f'Point: {entry["w"]}; {entry["s"]}' + ("; "+entry["t"] if entry["t"] else "")
            equivalent += (f'<tr><td>{entry["n"]}</td><td>{entry["b"]}</td><td>{entry["a"]}</td>'
                           f'<td>{txt(eng,entry["ru"])}</td></tr>')
        equivalent += '</tbody></table></div></details>'
    return (f'<figure data-flow id="{sid}">' + (f'<p class="ftitle">{txt(title,rt)}</p>' if title else "") + (f'<p class="fsub">{txt(sub,rs)}</p>' if sub else "")
            + f'<div class="legend">{legend}</div><div class="chartscroll" tabindex="0" role="region" {attrs("Score-flow chart, scroll sideways on small screens","График счёта, прокрутите по горизонтали на узком экране")}>' + "".join(p) + '</div>'
            + f'<script type="application/json">{payload}</script>'
            + f'<div class="scrub noprint"><button type="button" {attrs("Previous rally","Предыдущий розыгрыш")}>‹</button><input type="range" min="0" value="0" {attrs("Step through rallies of "+(title or "this set"),"Розыгрыши: "+rt)}><button type="button" {attrs("Next rally","Следующий розыгрыш")}>›</button></div><div class="readout noprint" aria-live="polite"></div>'
            + equivalent + (f"<figcaption>{txt(caption,rc)}</figcaption>" if caption else "") + "</figure>")


def _md(s):
    return H.escape(str(s), quote=False).replace("|", "/").replace("\n", " ")


def flow_chart_md(set_obj, away_label, highlights=(), title=None, sub=None, caption=None, official_end=None, home_label="Home", checkpoints=(), lang="en"):
    """Markdown equivalent of flow_chart: every observed rally, gaps, checkpoints and the official end."""
    highlights, checkpoints = list(highlights), list(checkpoints)
    official_end = _official_end(set_obj, official_end)
    tl, expected, n_max, _ = _geometry(set_obj, official_end, highlights, checkpoints)
    ru = lang == "ru"
    out = [f"**{_md(title or ('Ход счёта' if ru else 'Score flow'))}**" + (f" — {_md(sub)}" if sub else ""), "",
           ("| Розыгрыш | Счёт до | Счёт после | Очко | Подаёт | Просмотр |" if ru else "| Rally | Score before | Score after | Point to | Server | Review |"), "| --- | --- | --- | --- | --- | --- |"]
    for r in tl:
        sv = {"us": home_label, "them": away_label}.get(r["serving"], "неизвестно" if ru else "unknown")
        if r["serving"] in ("us", "them"):
            sv += f' ({RU_SOURCE.get(r["serving_source"],"неизвестно") if ru else r["serving_source"]})'
        out.append(f'| {r["rally"]} | {r["before"][0]}–{r["before"][1]} | {r["after"][0]}–{r["after"][1]} | '
                   f'{_md(home_label if r["after"][0] > r["before"][0] else away_label)} | {_md(sv)} | {_md(phase_tag(r,lang) or "-")} |')
    gaps = _all_gaps(set_obj, tl, expected)
    out.append("")
    out.append(("Неподтверждённые розыгрыши (пропуск): " if ru else "Not validated rallies (gap, not connected): ") + (", ".join(f"{a}–{b}" if a != b else str(a) for a, b in gaps) if gaps else ("нет" if ru else "none")) + ".")
    for h in highlights:
        out.append(f'- {"Выделенная серия, розыгрыши" if ru else "Highlighted run, rallies"} {h["from"]}–{h["to"]}: {_md(h["label"])}')
    for c in checkpoints:
        out.append(f'- {"Контрольный счёт, розыгрыш" if ru else "Checkpoint at rally"} {c["rally"]}: {c["score"][0]}–{c["score"][1]}')
    if official_end:
        out.append(f"- {'Официальный итоговый счёт' if ru else 'Official final score'}: {official_end[0]}–{official_end[1]}")
    if caption:
        out += ["", f"_{_md(caption)}_"]
    return "\n".join(out) + "\n"


def add_flow_chart(doc, sid, set_obj, away_label, **kw):
    """Add the chart and its Markdown equivalent to a Doc together, so the two outputs stay in parity.

    The set's own official_score is used as the official end unless official_end is passed."""
    for k in ("highlights", "checkpoints"):
        if k in kw:
            kw[k] = list(kw[k])
    ru = kw.pop("ru", None)
    if not doc.bilingual:
        doc.add(flow_chart(sid, set_obj, away_label, **kw), flow_chart_md(set_obj, away_label, **kw))
        return
    ru = dict(ru or {})
    for key in ("title","sub","caption"):
        if kw.get(key) and not ru.get(key):
            raise ValueError("Bilingual chart needs Russian " + key)
    highlights = kw.get("highlights", [])
    if highlights and len(ru.get("highlight_labels", [])) != len(highlights):
        raise ValueError("Bilingual chart needs Russian highlight labels")
    rkw = dict(kw)
    for key in ("title","sub","caption","home_label"):
        if key in ru: rkw[key] = ru[key]
    if highlights:
        rkw["highlights"] = [dict(h,label=label) for h,label in zip(highlights,ru["highlight_labels"])]
    doc.add(flow_chart(sid,set_obj,away_label,ru=ru,**kw),
            flow_chart_md(set_obj,away_label,**kw),
            flow_chart_md(set_obj,ru.get("away_label",away_label),lang="ru",**rkw))
