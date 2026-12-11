"""Parameterised score-flow chart (inline SVG plus a small scrubber).

Team labels are passed in; nothing is hard-coded. Gaps in the rally timeline are
drawn as hatched bands and never bridged.
"""
import json

from .render import AWAY_COLOR as THEM, HOME_COLOR as US, PHASE_LABEL, esc


def flow_chart(sid, set_obj, away_label, highlights=(), title=None, sub=None, caption=None, official_end=None, home_label="Home"):
    """Point-differential worm for one set; gaps drawn as hatched bands, never bridged.

    set_obj: dict with score_timeline (rallies with rally, before, after, serving,
    serving_source, optional review_status/phase), logged_rallies, missing_rallies, gaps.
    sid must be a unique, HTML-id-safe string. title/caption/labels are escaped;
    sub is trusted HTML. highlights: dicts with from, to, label, optional side == "them".
    """
    opp_short = away_label
    tl = set_obj["score_timeline"]
    expected = set_obj["logged_rallies"] + set_obj["missing_rallies"]
    W, Hh, L, R, T, B = 680, 250, 40, 56, 40, 30
    diffs = [0] + [r["after"][0] - r["after"][1] for r in tl] + ([official_end[0] - official_end[1]] if official_end else [])
    m = max(4, max(abs(x) for x in diffs))
    m = int(m + (4 - m % 4) % 4)
    xs = lambda n: L + (W - L - R) * n / max(expected, 1)
    ys = lambda v: T + (Hh - T - B) * (m - v) / (2 * m)
    p = [f'<svg class="flow-svg" viewBox="0 0 {W} {Hh}" role="img" aria-labelledby="{sid}-t {sid}-d"><title id="{sid}-t">{esc(title or "Score flow")}</title><desc id="{sid}-d">{esc(caption or "")}</desc>']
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
    for a, b in set_obj["gaps"]:
        x0, x1 = xs(a - 1), xs(b)
        p.append(f'<rect x="{x0:.1f}" y="{T}" width="{max(x1-x0,3):.1f}" height="{Hh-T-B}" fill="url(#{sid}-h)"/>')
        if x1 - x0 > 46:
            p.append(f'<text x="{(x0+x1)/2:.1f}" y="{T+12}" font-size="11" text-anchor="middle" fill="#56677c">not validated</text>')
    placed = []
    for h in highlights:
        x0, x1 = xs(h["from"] - 1), xs(h["to"])
        col = THEM if h.get("side") == "them" else US
        p.append(f'<rect x="{x0:.1f}" y="{T}" width="{x1-x0:.1f}" height="{Hh-T-B}" fill="{col}" opacity=".09"/>')
        cx = (x0 + x1) / 2
        half = 3.4 * len(h["label"])
        cx = min(max(cx, L + half), W - 4 - half)
        row = 0
        while any(r == row and abs(cx - px) < half + ph + 6 for px, ph, r in placed):
            row += 1
        placed.append((cx, half, row))
        p.append(f'<text x="{cx:.1f}" y="{T-22+row*14:.1f}" font-size="11.5" font-weight="700" text-anchor="middle" fill="{"#8a4416" if h.get("side")=="them" else "#1f4f8a"}">{esc(h["label"])}</text>')
    # segments
    segs, cur = [], []
    prev = None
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
    last = tl[-1] if tl else None
    end = official_end or (last["after"] if last else [0, 0])
    if official_end and last and (last["rally"] != expected):
        x, y = xs(expected), ys(end[0] - end[1])
        p.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="5" fill="#fff" stroke="#17304d" stroke-width="2"/>')
    ex = xs(expected); ey = ys(end[0] - end[1])
    p.append(f'<text x="{ex+6:.1f}" y="{ey+4:.1f}" font-size="13" font-weight="800" text-anchor="start" fill="#17304d">{end[0]}–{end[1]}</text>')
    for k in range(0, expected + 1, 10):
        p.append(f'<text x="{xs(k):.1f}" y="{Hh-4}" font-size="11.5" text-anchor="middle" fill="#56677c">{k}</text>')
    p.append(f'<line class="vline" x1="0" x2="0" y1="{T}" y2="{Hh-B}" stroke="#17304d" stroke-dasharray="3 3" style="display:none"/><circle class="cursor" r="5.5" fill="#fff" stroke="#17304d" stroke-width="2.4" style="display:none"/></svg>')
    data = {"r": []}
    for r in tl:
        sv = {"us": f"{home_label} serving", "them": f"{opp_short} serving"}.get(r["serving"], "server unknown")
        if r["serving"] in ("us", "them"):
            sv += f' ({r["serving_source"]})'
        tag = ""
        if r.get("review_status") == "reviewed":
            ph = r.get("phase", "unknown")
            tag = "reviewed" + (f": decided in {PHASE_LABEL.get(ph, ph).lower()}" if ph != "unknown" else "")
        data["r"].append({"n": r["rally"], "b": f'{r["before"][0]}–{r["before"][1]}', "a": f'{r["after"][0]}–{r["after"][1]}',
                          "w": home_label if r["after"][0] > r["before"][0] else opp_short, "s": sv, "t": tag,
                          "x": round(xs(r["rally"]), 1), "y": round(ys(r["after"][0] - r["after"][1]), 1)})
    payload = json.dumps(data, separators=(",", ":")).replace("<", "\\u003c")
    fig = (f'<figure data-flow id="{sid}">' + (f'<p class="ftitle">{esc(title)}</p>' if title else "") + (f'<p class="fsub">{sub}</p>' if sub else "")
           + f'<div class="legend"><span><i style="background:{US};opacity:.45"></i>{esc(home_label)} ahead</span><span><i style="background:{THEM};opacity:.5"></i>{esc(opp_short)} ahead</span>' + ('<span><i style="background:repeating-linear-gradient(45deg,#f3f5f8 0 3px,#c6cfda 3px 5px)"></i>not validated (gap)</span>' if set_obj["gaps"] else "") + ('<span><i style="background:#5f8fca;border-radius:50%;width:7px;height:7px"></i>technically reviewed rally</span>' if any(r.get("review_status")=="reviewed" for r in tl) else "") + '</div>' + '<div class="chartscroll" tabindex="0" role="region" aria-label="Score-flow chart, scroll sideways on small screens">' + "".join(p) + '</div>' + f'<script type="application/json">{payload}</script>'
           + f'<div class="scrub noprint"><button type="button" aria-label="Previous rally">‹</button><input type="range" min="0" value="0" aria-label="Step through rallies of {esc(title or "this set")}"><button type="button" aria-label="Next rally">›</button></div><div class="readout noprint" aria-live="polite"></div>'
           + (f"<figcaption>{caption}</figcaption>" if caption else "") + "</figure>")
    return fig

