"""Generic rendering primitives: escaping, formatting, bars, document builder.

Composable building blocks, not a template. Report scripts decide the structure
and the wording; nothing here knows about a specific team, opponent or match.
Output is self-contained (inline CSS/JS/SVG, no external fetches).

Methods taking HTML strings (``Doc.p``, ``Doc.table`` cells, ...) trust their
input: pass untrusted text through ``esc()`` first.
"""
import html as H
import re

from .i18n import i18n_text, I18N_CSS, I18N_JS, MARKER, bi, block as i18n_block, i18n_attrs, toggle_html, project

# Validated colour pair for the two sides of a chart, plus an ordinal ramp for rally phases.
HOME_COLOR, AWAY_COLOR = "#2a64a8", "#c8692c"
PHASE_COLORS = {"serve": ("#dbe7f5", "#17283d"), "reception": ("#a9c6e8", "#17283d"),
                "first_attack": ("#5f8fca", "#ffffff"), "transition": ("#1f4f8a", "#ffffff"),
                "unknown": ("#d9dde3", "#17283d")}
PHASE_LABEL = {"serve": "Serve", "reception": "Reception", "first_attack": "First attack",
               "transition": "Transition", "unknown": "Not identified"}

CSS = r"""
:root{--navy:#17304d;--ink:#17283d;--muted:#56677c;--blue:#2a64a8;--blue-2:#5f8fca;--sky:#e9f1fb;--cream:#faf6ee;--sand:#f1e8d8;--line:#dfe6ee;--amber:#c8692c;--amber-bg:#fbefe4;--green:#187653;--green-bg:#e2f2ea;--red:#b43e48;--red-bg:#f9e3e5}
*{box-sizing:border-box}
html{-webkit-text-size-adjust:100%;text-size-adjust:100%;scroll-behavior:smooth}
body{margin:0;background:var(--cream);color:var(--ink);font:17px/1.6 system-ui,-apple-system,"Segoe UI",Roboto,"DejaVu Sans",sans-serif;overflow-wrap:break-word}
.wrap{max-width:1040px;margin:0 auto;padding:20px clamp(14px,3.2vw,34px) 48px}
a{color:#1f5797;text-underline-offset:2px}
h1{font-size:clamp(30px,5.6vw,48px);line-height:1.08;letter-spacing:-.02em;margin:6px 0 10px}
h2{font-size:clamp(24px,3.6vw,32px);line-height:1.18;letter-spacing:-.01em;margin:0 0 6px}
h3{font-size:19px;line-height:1.3;margin:0 0 6px}
p{margin:0 0 12px}
.eyebrow{font-size:13px;font-weight:750;letter-spacing:.09em;text-transform:uppercase;color:#35649a;margin:0}
.kicker{color:var(--muted);margin:0 0 18px;font-size:16px}
.hero{background:var(--navy);color:#fff;border-radius:20px;padding:clamp(20px,4vw,36px);margin:8px 0 18px;position:relative;overflow:hidden}
.hero .eyebrow{color:#b9d3ee}.hero p{color:#e3edf7}.hero a{color:#fff}
.hero .result{display:flex;flex-wrap:wrap;align-items:baseline;gap:6px 18px;margin:6px 0 6px}
.hero .big{font-size:clamp(44px,10vw,76px);font-weight:800;line-height:1;letter-spacing:-.03em}
.hero .sets{display:flex;flex-wrap:wrap;gap:6px;margin:10px 0 14px}
.hero .sets span{background:rgba(255,255,255,.12);border-radius:8px;padding:3px 10px;font-weight:700;font-variant-numeric:tabular-nums}
.hero .sets span.w{background:#2f6fb5}
.hero .lede{font-size:clamp(18px,2.4vw,21px);line-height:1.5;max-width:60ch;color:#fff}
.edition{display:inline-block;background:var(--sand);color:#5b4527;border-radius:999px;padding:4px 12px;font-size:14px;font-weight:700;margin:0 0 6px}
.toc,.player-nav{display:flex;flex-wrap:wrap;gap:6px;padding:4px 2px 10px;margin:0 0 8px;scrollbar-width:thin}
.toc a,.player-nav a{max-width:100%;display:inline-flex;align-items:center;min-height:44px;padding:6px 12px;border-radius:999px;background:#fff;border:1px solid var(--line);text-decoration:none;color:var(--navy);font-weight:650;font-size:15px}
.toc a[aria-current="location"],.player-nav a[aria-current="location"]{background:var(--navy);color:#fff}
.skip-link{position:absolute;top:8px;left:14px;z-index:10;background:#fff;padding:8px 12px}
.skip-link:not(:focus){clip-path:inset(50%);width:1px;height:1px;overflow:hidden;padding:0}
[id]{scroll-margin-top:64px}
.player-card{margin:10px 0}
.player-card:target{border-color:var(--blue)}
section.part{padding:30px 0 8px;border-top:1px solid var(--line);margin-top:22px}
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:12px;margin:14px 0 18px}
.kpi{background:#fff;border:1px solid var(--line);border-radius:14px;padding:14px 16px;min-width:0}
.kpi .label{font-size:14px;font-weight:700;color:var(--muted);letter-spacing:.02em}
.kpi .value{font-size:clamp(28px,4.4vw,36px);font-weight:800;line-height:1.15;font-variant-numeric:tabular-nums;color:var(--navy)}
.kpi .note{font-size:14px;color:var(--muted);line-height:1.45}
.kpi.accent{background:var(--sky);border-color:#c7dbf2}
.kpi.warn{background:var(--amber-bg);border-color:#f0d2b8}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(270px,1fr));gap:12px;margin:12px 0 18px}
.card{background:#fff;border:1px solid var(--line);border-radius:14px;padding:16px 18px;min-width:0}
.card h3{color:var(--navy)}
.card .tag{display:inline-block;font-size:12px;font-weight:800;letter-spacing:.08em;text-transform:uppercase;color:#35649a;margin-bottom:4px}
.card.good{border-top:4px solid var(--green)}.card.bad{border-top:4px solid var(--red)}.card.plan{border-top:4px solid var(--blue)}.card.open{border-top:4px solid #9aa7b6}
.callout{border-left:5px solid var(--blue);background:#fff;border-radius:0 14px 14px 0;padding:14px 18px;margin:14px 0 18px}
.callout.warn{border-left-color:var(--amber);background:var(--amber-bg)}
.callout.key{border-left-color:var(--navy);background:var(--sky)}
.callout h3{margin-bottom:4px}
figure{margin:14px 0 20px;background:#fff;border:1px solid var(--line);border-radius:14px;padding:14px 16px 12px;min-width:0}
figcaption{font-size:14.5px;color:var(--muted);line-height:1.45;margin-top:6px}
figure .ftitle{font-weight:750;font-size:16px;color:var(--navy);margin:0 0 2px}
figure .fsub{font-size:14px;color:var(--muted);margin:0 0 8px}
svg{display:block;width:100%;height:auto;max-width:100%}
.flow-overview{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px}
.flow-overview-panel{background:#f7f9fb;border-radius:10px;padding:8px;min-width:0}
.flow-overview-panel a{display:inline-flex;align-items:center;min-height:44px}
.flow-overview-panel svg{max-width:360px;margin:auto}
.flow-overview-panel p{font-size:14px;margin:0}
.scroll-hint,.table-caption{font-size:14px;color:var(--muted);margin:0 0 4px}
.scroll-hint{margin-bottom:6px}
.flow-svg text{font-family:inherit}.chartscroll{overflow-x:auto;overscroll-behavior-inline:contain}.chartscroll .flow-svg{min-width:680px}@media (max-width:640px){.chartscroll{margin:0 -6px;padding-bottom:6px}}
.scrub{display:flex;align-items:center;gap:10px;margin-top:6px}
.scrub input{flex:1;min-width:0;min-height:44px;accent-color:var(--blue)}
.scrub button{min-width:44px;min-height:44px;border:1px solid #b7c5d4;border-radius:10px;background:#fff;color:var(--navy);font:inherit;font-weight:700;cursor:pointer}
.readout{font-size:15px;background:var(--sky);border-radius:10px;padding:8px 12px;margin-top:6px;font-variant-numeric:tabular-nums;min-height:44px}
.no-js .scrub,.no-js .readout,.empty-flow .scrub,.empty-flow .readout{display:none}
.legend{display:flex;flex-wrap:wrap;gap:6px 16px;font-size:14px;color:var(--muted);margin:4px 0 6px}
.legend i{display:inline-block;width:12px;height:12px;border-radius:3px;margin-right:6px;vertical-align:-1px}
.bars{display:grid;gap:8px;margin:6px 0}
.brow{display:grid;grid-template-columns:minmax(92px,150px) 1fr minmax(92px,auto);gap:10px;align-items:center;font-size:15px}
.brow .bl{font-weight:650;color:var(--ink);line-height:1.25}
.brow .bt{display:block;height:14px;background:#edf1f5;border-radius:7px;position:relative;overflow:hidden}
.brow .bf{display:block;position:absolute;left:0;top:0;bottom:0;border-radius:7px;background:#2a64a8}
.brow .bf.them{background:#c8692c}.brow .bf.muted{background:#9fb2c6}
.brow .bv{font-variant-numeric:tabular-nums;color:var(--ink);text-align:right;white-space:nowrap;font-size:14.5px}
.brow .ref{position:absolute;top:-3px;bottom:-3px;width:2px;background:var(--navy)}
.brow.gap{margin-top:8px}.kpis.k3{grid-template-columns:repeat(3,minmax(0,1fr))}.kpis.k4{grid-template-columns:repeat(4,minmax(0,1fr))}.cards.c2{grid-template-columns:repeat(2,minmax(0,1fr))}.cards.c3{grid-template-columns:repeat(3,minmax(0,1fr))}
@media (max-width:860px){.cards.c3,.cards.c2{grid-template-columns:1fr}.kpis.k3,.kpis.k4{grid-template-columns:repeat(2,minmax(0,1fr))}}
.bgroup{margin:4px 0 14px}.bgroup h4{margin:10px 0 4px;font-size:15px;color:var(--navy)}
.stack{display:flex;height:30px;border-radius:8px;overflow:hidden;gap:2px;background:#fff}
.stack span{display:flex;align-items:center;justify-content:center;font-size:13.5px;font-weight:750;min-width:26px}
.srow{margin:10px 0 12px}.srow .sl{font-size:15px;font-weight:650;margin-bottom:4px}.srow .sn{font-size:13.5px;color:var(--muted);margin-top:3px}
.bullet{display:grid;grid-template-columns:minmax(120px,190px) 1fr;gap:10px;align-items:center;margin:10px 0}
.bullet .track{position:relative;height:26px;background:#edf1f5;border-radius:6px}
.bullet .base{position:absolute;top:6px;height:14px;left:0;background:#9fb2c6;border-radius:4px}
.bullet .tgt{position:absolute;top:-2px;bottom:-2px;width:3px;background:var(--green)}
.bullet .lbl{font-size:13.5px;color:var(--muted);margin-top:2px}
.tscroll{overflow-x:auto;margin:10px 0 18px;border:1px solid var(--line);border-radius:12px;background:#fff}
table{border-collapse:collapse;width:100%;font-size:15px;font-variant-numeric:tabular-nums}
.tscroll table{min-width:560px}.tscroll.fit table{min-width:0}
.tscroll.sticky-column th:first-child{position:sticky;left:0;background:#f7f9fb;box-shadow:1px 0 var(--line)}
.tscroll.sticky-column .ours th:first-child{background:var(--sky)}
.table-caption+.tscroll,.scroll-hint+.tscroll{margin-top:0}
tbody th[scope="row"]{color:inherit;background:#fff;letter-spacing:normal;font-size:inherit}
.brow.signed .bt{background:linear-gradient(to right,#edf1f5 49.5%,#56677c 49.5% 50.5%,#edf1f5 50.5%)}
.brow.signed .bf.negative{background:var(--amber)}

caption{caption-side:bottom;text-align:left;font-size:13.5px;color:var(--muted);padding:8px 12px}
th{text-align:left;font-size:13px;letter-spacing:.03em;color:var(--muted);font-weight:750;padding:10px 12px;border-bottom:1px solid #cdd7e2;background:#f7f9fb}
td{padding:9px 12px;border-bottom:1px solid #edf1f5;vertical-align:top}
tr.ours td,tr.ours th{background:var(--sky);font-weight:700}
.pill{display:inline-block;min-width:22px;text-align:center;padding:1px 6px;border-radius:6px;font-size:12.5px;font-weight:800;margin:1px}
.pill.w{background:var(--green-bg);color:var(--green)}.pill.l{background:var(--red-bg);color:var(--red)}
.up{color:var(--green);font-weight:700}.down{color:var(--red);font-weight:700}
ol.plan,ul.plain{padding-left:22px;margin:6px 0 14px}ol.plan li,ul.plain li{margin-bottom:8px}
details{background:#fff;border:1px solid var(--line);border-radius:12px;padding:4px 16px;margin:10px 0}
summary{cursor:pointer;font-weight:700;min-height:44px;display:list-item;padding:10px 0;color:var(--navy)}
details[open]{padding-bottom:12px}
.small{font-size:14px;color:var(--muted)}
.evid{font-size:14px;color:var(--muted)}
.prov{font-size:14px;color:var(--muted);border-top:1px solid var(--line);margin-top:28px;padding-top:14px}
.prov a{overflow-wrap:anywhere}
a:focus-visible,button:focus-visible,input:focus-visible,summary:focus-visible,[tabindex]:focus-visible{outline:3px solid #2f6fb5;outline-offset:3px}
@media (max-width:640px){body{font-size:17px}.wrap{padding:12px 14px 40px}.hero{border-radius:16px}.brow{grid-template-columns:minmax(78px,108px) 1fr auto;gap:8px}.bullet{grid-template-columns:1fr}.kpis{grid-template-columns:repeat(2,minmax(0,1fr))}.kpi{padding:12px}.kpi .value{font-size:26px}section.part{padding-top:24px}}
@media (max-width:640px){
 .flow-overview{grid-template-columns:1fr;gap:8px}
 .hs11-web-nav:first-child{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:4px;padding:8px 14px 0}
 .hs11-web-nav:first-child a{justify-content:center;text-align:center;padding:4px 5px;font-size:13px;line-height:1.2}
 h1{font-size:clamp(27px,6.8vw,33px)}
 .hero{padding:16px;margin-bottom:12px}
 .hero .lede{font-size:17px;margin-bottom:0}
 .hero .sets{gap:4px}
 .hero .sets span{padding:3px 7px;font-size:14px}
 th,td{padding:5px 6px}
 .tscroll.fit table{font-size:14px}
 .tscroll.fit th{letter-spacing:normal}
 .brow{grid-template-columns:minmax(0,1fr) auto;gap:4px 8px}
 .brow .bt{grid-row:2;grid-column:1/-1}
}
@media (prefers-reduced-motion:reduce){html{scroll-behavior:auto}}
@media print{.toc,.scrub,.readout,.noprint{display:none!important}body{background:#fff}}
"""

JS = r"""
(()=>{document.documentElement.classList.remove('no-js');
for(const nav of document.querySelectorAll('.toc,.player-nav')){
 const mark=()=>{for(const link of nav.querySelectorAll('a[href^="#"]')){
  if(link.hash===location.hash)link.setAttribute('aria-current','location');
  else link.removeAttribute('aria-current');
 }};
 mark();window.addEventListener('hashchange',mark);
}
for(const fig of document.querySelectorAll('figure[data-flow]')){
 const d=JSON.parse(fig.querySelector('script[type="application/json"]').textContent);
 if(!d.r.length)continue;
 const svg=fig.querySelector('.flow-svg'),dot=svg.querySelector('.cursor'),vline=svg.querySelector('.vline'),out=fig.querySelector('.readout'),inp=fig.querySelector('input[type=range]');
 const btns=fig.querySelectorAll('.scrub button');
 const reveal=()=>{if(!dot.getClientRects().length)return;const cursor=dot.getBoundingClientRect(),scroll=svg.parentElement,view=scroll.getBoundingClientRect();
  if(cursor.left<view.left||cursor.right>view.right)scroll.scrollLeft+=cursor.left-view.left-view.width/2;};
 const show=i=>{const r=d.r[i];if(!r)return;inp.value=i;dot.setAttribute('cx',r.x);dot.setAttribute('cy',r.y);vline.setAttribute('x1',r.x);vline.setAttribute('x2',r.x);dot.style.display=vline.style.display='';
  out.textContent=`Rally ${r.n} · ${r.b} → ${r.a} · point ${r.w} · ${r.s}${r.t?' · '+r.t:''}`;};
 inp.max=d.r.length-1;inp.addEventListener('input',()=>{show(+inp.value);reveal();});
 btns[0].addEventListener('click',()=>{show(Math.max(0,+inp.value-1));reveal();});btns[1].addEventListener('click',()=>{show(Math.min(d.r.length-1,+inp.value+1));reveal();});
 svg.addEventListener('pointermove',e=>{if(e.pointerType!=='mouse')return;const p=svg.createSVGPoint();p.x=e.clientX;p.y=e.clientY;const q=p.matrixTransform(svg.getScreenCTM().inverse());let best=0,bd=1e9;d.r.forEach((r,i)=>{const dd=Math.abs(r.x-q.x);if(dd<bd){bd=dd;best=i}});show(best)});
 show(d.r.length-1);}})();
"""


BI_JS = JS.replace("out.textContent=`Rally", "out.textContent=(document.documentElement.lang==='ru'&&r.ru)?r.ru:`Rally").replace(
    "show(d.r.length-1);", "document.addEventListener('hs11-language-change',()=>show(+inp.value));show(d.r.length-1);")


def esc(s):
    """HTML-escape any value (quotes included)."""
    return H.escape(str(s), quote=True)


def md_inline(s, lang=None):
    """Convert the small inline-HTML subset used by Doc (a, b/strong, i/em, br) to Markdown text."""
    s = project(s, lang)
    s = re.sub(r'<a href="([^"]+)">(.*?)</a>', r'[\2](\1)', s)
    s = re.sub(r'</?(b|strong)>', '**', s)
    s = re.sub(r'</?(i|em)>', '_', s)
    s = re.sub(r'<br\s*/?>', ' ', s)
    s = re.sub(r'<[^>]+>', '', s)
    # decoded text is literal: keep `<`, `>` and entity-like `&x;` from becoming markup in Markdown
    s = H.unescape(s)
    s = re.sub(r"&(?=#?\w+;)", "&amp;", s)
    return s.replace("<", "&lt;").replace(">", "&gt;")


def md_from_html(s, lang=None):
    s = project(s, lang)
    s = re.sub(r"<li>", "\n- ", s)
    s = re.sub(r"</p>\s*<p>", "\n\n", s)
    return md_inline(s).strip()


def pct(won, att, digits=1):
    """Percentage text; an em dash when there were no attempts."""
    return "—" if not att else f"{100 * won / att:.{digits}f}%"


def frac(won, att):
    """'won/att' plus the percentage when att is non-zero."""
    return f"{won}/{att}" + (f" · {pct(won, att)}" if att else "")


def ratio_txt(d):
    """frac() for a dict with 'won' and 'attempts'."""
    return frac(d["won"], d["attempts"])


def rate(d):
    """won/attempts as a float, or None when there were no attempts."""
    return d["won"] / d["attempts"] if d["attempts"] else None



def bar_rows(rows, maxv=1.0, ref=None):
    """rows: (label, value 0..1 or None, text, cls)."""
    out = ['<div class="bars">']
    for label, val, text, cls in rows:
        w = 0 if val is None else max(0, min(1, val / maxv)) * 100
        r = f'<span class="ref" style="left:{100*ref/maxv:.1f}%" title="reference"></span>' if ref is not None else ""
        out.append(f'<div class="brow{" gap" if "gap" in cls else ""}"><span class="bl">{label}</span><span class="bt"><span class="bf {cls}" style="width:{w:.1f}%"></span>{r}</span><span class="bv">{text}</span></div>')
    out.append("</div>")
    return "".join(out)


def bar_rows_md(rows, ref=None):
    """Markdown equivalent of bar_rows: label and value text per row (labels/text are inline HTML)."""
    out = [f"- {md_inline(label)}: {md_inline(text)}" for label, _val, text, _cls in rows]
    if ref is not None:
        out.append(f"- Reference line at {ref}")
    return "\n".join(out) + "\n"


def stack_row_md(label, parts, note=""):
    segs = ", ".join(f"{PHASE_LABEL[k]} {n}" for k, n in parts if n) or "no rallies"
    return f"- {md_inline(label)}: {segs}" + (f" ({md_inline(note)})" if note else "") + "\n"


def stack_row(label, parts, note=""):
    tot = sum(n for _, n in parts) or 1
    segs = []
    for key, n in parts:
        if not n: continue
        bg, fg = PHASE_COLORS[key]
        segs.append(f'<span style="flex:{n} 1 0;background:{bg};color:{fg}" title="{PHASE_LABEL[key]}: {n}">{n}</span>')
    return f'<div class="srow"><div class="sl">{label}</div><div class="stack" role="img" aria-label="{esc(label)}: ' + ", ".join(f"{PHASE_LABEL[k]} {n}" for k, n in parts if n) + f'">{"".join(segs)}</div>' + (f'<div class="sn">{note}</div>' if note else "") + "</div>"


def phase_legend(keys):
    return '<div class="legend">' + "".join(f'<span><i style="background:{PHASE_COLORS[k][0]};border:1px solid #b9c6d4"></i>{PHASE_LABEL[k]}</span>' for k in keys) + "</div>"



# ---------------------------------------------------------------- document
class Doc:
    def __init__(self, title, bilingual=False):
        """bilingual=True renders an EN/RU toggle page (default Russian) and a sequential EN-then-RU Markdown;
        see docs/report-kit.md. The default keeps the single-language output unchanged."""
        self.title = title
        self.bilingual = bilingual
        self.h, self.m, self.toc = [], [], []
        self._m_ru = []
        self._first_section = None
        self._ids = set()

    def add(self, html_part, md_part, ru_md=None):
        """Add a raw block. md_part is required so HTML and Markdown keep analytical parity;
        pass "" only for purely decorative markup."""
        if not isinstance(md_part, str):
            raise TypeError("Doc.add needs a Markdown equivalent (md_part); pass '' only for decorative markup")
        self.h.append(html_part)
        self.m.append(md_part)
        self._m_ru.append(md_part if ru_md is None else ru_md)

    def _localized(self, html_part, markdown):
        if self.bilingual:
            self.add(html_part, markdown("en"), markdown("ru"))
        else:
            self.add(html_part, markdown(None))

    def add_bilingual(self, en_html, ru_html, en_md, ru_md):
        """Paired language blocks (bilingual docs only). Markdown parts go to their own language version."""
        if not self.bilingual:
            raise ValueError("add_bilingual needs Doc(..., bilingual=True)")
        if not (isinstance(en_md, str) and isinstance(ru_md, str)):
            raise TypeError("add_bilingual needs Markdown for both languages")
        self.h.append(i18n_block(en_html, ru_html))
        self.m.append(en_md)
        self._m_ru.append(ru_md)

    def bi_section(self, sid, eyebrow, title, kicker="", **kw):
        """Section whose eyebrow, title, kicker and nav label are (en, ru) pairs of trusted HTML."""
        if not self.bilingual:
            raise ValueError("bi_section needs Doc(..., bilingual=True)")
        self.section(sid, bi(*eyebrow) if any(eyebrow) else "", bi(*title), bi(*kicker) if kicker else "", **kw)
        labels = [esc(md_inline(e.split("·", 1)[-1].strip() if "·" in e else t)) for e, t in zip(eyebrow, title)]
        self.toc[-1] = (sid, bi(*labels), True)
        self.m[-1] = f"\n## {md_inline(title[0])}\n\n" + (f"_{md_inline(kicker[0])}_\n" if kicker else "")
        self._m_ru[-1] = f"\n## {md_inline(title[1])}\n\n" + (f"_{md_inline(kicker[1])}_\n" if kicker else "")
    def bars(self, rows, maxv=1.0, ref=None):
        """Bar rows with a Markdown list of the same labels and values."""
        rows = list(rows)
        self._localized(bar_rows(rows, maxv, ref), lambda lang: bar_rows_md([(project(l,lang), v, project(t,lang), c) for l,v,t,c in rows], ref))

    def stack(self, label, parts, note=""):
        """Stacked phase row with its counts in Markdown."""
        parts = list(parts)
        self.add(stack_row(label, parts, note), stack_row_md(label, parts, note))

    def hero(self, eyebrow, title, lede, extra_html="", extra_md=""):
        self._localized(f'<header class="hero"><p class="eyebrow">{eyebrow}</p><h1>{title}</h1>{extra_html}<p class="lede">{lede}</p></header>',
                 lambda lang: f"# {md_inline(title,lang)}\n\n_{md_inline(eyebrow,lang)}_\n\n{extra_md}{md_inline(lede,lang)}\n")

    def section(self, sid, eyebrow, title, kicker="", flow=False, keep=False):
        if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]*", sid or ""):
            raise ValueError(f"section id must be HTML-id-safe, got {sid!r}")
        if sid in self._ids:
            raise ValueError(f"duplicate section id {sid!r}")
        hid = f"{sid}-h"
        n = 1
        while hid in self._ids or hid == sid:
            n += 1
            hid = f"{sid}-h{n}"
        self._ids.update((sid, hid))
        opening = "</section>" if self._first_section is not None else ""
        if self._first_section is None:
            self._first_section = len(self.h)
        self.toc.append((sid, eyebrow.split("·", 1)[-1].strip() if "·" in eyebrow else title))
        eyebrow_html = f'<p class="eyebrow">{eyebrow}</p>' if eyebrow else ""
        self.add(opening + f'<section class="part{" flow" if flow else ""}{" keep" if keep else ""}" id="{sid}" aria-labelledby="{hid}" tabindex="-1">{eyebrow_html}<h2 id="{hid}">{title}</h2>' + (f'<p class="kicker">{kicker}</p>' if kicker else ""),
                 f"\n## {md_inline(title)}\n\n" + (f"_{md_inline(kicker)}_\n" if kicker else ""))

    def p(self, text, cls=None):
        self._localized(f'<p{f" class={chr(34)}{cls}{chr(34)}" if cls else ""}>{text}</p>', lambda lang: md_inline(text, lang) + "\n")

    def h3(self, text):
        self._localized(f"<h3>{text}</h3>", lambda lang: f"\n### {md_inline(text, lang)}\n")

    def kpis(self, items):
        items = list(items)
        hs = [f'<div class="kpis {"k3" if len(items)%3==0 and len(items)>4 else "k4" if len(items)%4==0 else ""}">']
        for it in items:
            label, value, note = it[:3]
            cls = it[3] if len(it) > 3 else ""
            hs.append(f'<div class="kpi {cls}"><div class="label">{label}</div><div class="value">{value}</div><div class="note">{note}</div></div>')
        hs.append("</div>")
        self._localized("".join(hs), lambda lang: "\n".join(f"- **{md_inline(it[0],lang)}:** {md_inline(it[1],lang)} — {md_inline(it[2],lang)}" for it in items) + "\n")

    def cards(self, items):
        items = list(items)
        n = len(items)
        hs = [f'<div class="cards {"c3" if n%3==0 else "c2" if n%2==0 else ""}">']
        for it in items:
            tag, title, body = it[:3]
            cls = it[3] if len(it) > 3 else ""
            hs.append(f'<div class="card {cls}">' + (f'<span class="tag">{tag}</span>' if tag else "") + f"<h3>{title}</h3>{body if body.startswith('<') else '<p>'+body+'</p>'}</div>")
        hs.append("</div>")
        self._localized("".join(hs), lambda lang: "\n\n".join(f"**{(md_inline(it[0],lang) + ' · ') if it[0] else ''}{md_inline(it[1],lang)}.** {md_from_html(it[2],lang)}" for it in items) + "\n")

    def callout(self, title, body, kind=""):
        self._localized(f'<div class="callout {kind}"><h3>{title}</h3>{body if body.startswith("<") else "<p>"+body+"</p>"}</div>',
                 lambda lang: f"> **{md_inline(title,lang)}** {md_from_html(body,lang)}\n")

    def table(self, headers, rows, caption="", row_cls=None, md_rows=None, *, compact=None, row_header=False):
        """Use compact tables for short primary columns; use row_header for identifying first columns."""
        headers, rows = list(headers), [list(r) for r in rows]
        md_rows = rows if md_rows is None else [list(r) for r in md_rows]
        compact = len(headers) <= 3 if compact is None else compact
        classes = "tscroll fit" if compact else "tscroll" + (" sticky-column" if row_header else "")
        name = md_inline(caption, "en") or "Data table"
        label = (i18n_attrs(name, md_inline(caption,"ru") or "Таблица данных")
                 if self.bilingual else f'aria-label="{esc(name)}"')
        hs = [f'<p class="table-caption">{caption}</p>'] if caption else []
        if not compact:
            hint = "Scroll sideways for more columns when needed."
            if self.bilingual:
                hint = bi(hint, "Если столбцы не помещаются, прокрутите таблицу вбок.")
            hs.append(f'<p class="scroll-hint">{hint}</p>')
        hs.append(f'<div class="{classes}" tabindex="0" role="region" {label}><table {label}>')
        hs.append("<thead><tr>" + "".join(f'<th scope="col">{h}</th>' for h in headers) + "</tr></thead><tbody>")
        for i, row in enumerate(rows):
            cls = esc((row_cls or {}).get(i, ""))
            hs.append(f'<tr class="{cls}">')
            for j, value in enumerate(row):
                hs.append(f'<th scope="row">{value}</th>' if j == 0 and row_header else f"<td>{value}</td>")
            hs.append("</tr>")
        hs.append("</tbody></table></div>")
        def markdown(lang):
            ms = "| " + " | ".join(md_inline(h,lang) for h in headers) + " |\n| " + " | ".join("---" for _ in headers) + " |\n"
            ms += "\n".join("| " + " | ".join(md_inline(str(x),lang).replace("|", "/") for x in r) + " |" for r in md_rows)
            if caption: ms += f"\n\n_{md_inline(caption,lang)}_"
            return ms + "\n"
        self._localized("".join(hs), markdown)

    def players(self, entries):
        """Add shirt-number anchor links and bilingual-ready cards from trusted author content.

        Entries are (shirt_number, heading, body_html). Include only documented participants.
        """
        links, cards = [], []
        for number, heading, body in entries:
            if type(number) is not int or not 0 <= number <= 999:
                raise ValueError(f"invalid shirt number {number!r}")
            target = f"player-{number}"
            hid = f"{target}-h"
            if self._ids.intersection((target, hid)):
                raise ValueError(f"duplicate player anchor {target}")
            self._ids.update((target, hid))
            links.append(f'<a href="#{target}">#{number}</a>')
            cards.append((f'<article class="card player-card" id="{target}" aria-labelledby="{hid}" tabindex="-1">'
                          f'<h3 id="{hid}">#{number} · {heading}</h3>{body}</article>',
                          number, heading, body))
        label = i18n_attrs("Choose a shirt number", "Выберите игровой номер") if self.bilingual else 'aria-label="Choose a shirt number"'
        if links:
            self._localized(f'<nav class="player-nav" {label}>{"".join(links)}</nav>'
                            + "".join(card[0] for card in cards),
                            lambda lang: "\n\n".join(f"### #{number} · {md_inline(heading, lang)}\n\n{md_from_html(body, lang)}"
                                                       for _, number, heading, body in cards))

    def signed_bars(self, rows):
        """Plot signed values on a common zero-centred scale with a text equivalent."""
        rows = list(rows)
        scale = max((abs(value) for _, value in rows), default=0) or 1
        html = ['<div class="bars">']
        for label, value in rows:
            width = 50 * abs(value) / scale
            left = 50 - width if value < 0 else 50
            cls = " negative" if value < 0 else ""
            html.append(f'<div class="brow signed"><span class="bl">{label}</span>'
                        f'<span class="bt" aria-hidden="true"><span class="bf{cls}" style="left:{left:.2f}%;width:{width:.2f}%"></span></span>'
                        f'<span class="bv">{value:+d}</span></div>')
        self._localized("".join(html) + "</div>",
                        lambda lang: "\n".join(f"- {md_inline(label, lang)}: {value:+d}" for label, value in rows))

    def figure(self, inner_html, md, title="", sub="", caption=""):
        self._localized(f'<figure>' + (f'<p class="ftitle">{title}</p>' if title else "") + (f'<p class="fsub">{sub}</p>' if sub else "") + inner_html + (f"<figcaption>{caption}</figcaption>" if caption else "") + "</figure>",
                 lambda lang: (f"**{md_inline(title,lang)}**" + (f" — {md_inline(sub,lang)}" if sub else "") + "\n\n" if title else "") + md + ("\n\n_" + md_inline(caption,lang) + "_" if caption else "") + "\n")

    def ol(self, items, cls="plan"):
        items = list(items)
        self._localized(f'<ol class="{cls}">' + "".join(f"<li>{i}</li>" for i in items) + "</ol>", lambda lang: "\n".join(f"{n}. {md_inline(i,lang)}" for n, i in enumerate(items, 1)) + "\n")

    def ul(self, items):
        items = list(items)
        self._localized('<ul class="plain">' + "".join(f"<li>{i}</li>" for i in items) + "</ul>", lambda lang: "\n".join(f"- {md_inline(i,lang)}" for i in items) + "\n")

    def details(self, summary, inner_html, md):
        self._localized(f"<details><summary>{summary}</summary>{inner_html}</details>", lambda lang: f"\n**{md_inline(summary,lang)}**\n\n{md}\n")

    def render(self, meta_lines_html=""):
        """Full self-contained HTML page. meta_lines_html (trusted HTML) goes after the body, e.g. a footer."""
        toc_aria = i18n_attrs("Sections", "Разделы") if self.bilingual else 'aria-label="Sections"'
        toc = f'<nav class="toc noprint" {toc_aria}>' + "".join(
            f'<a href="#{e[0]}">{e[1] if len(e) > 2 else esc(md_inline(e[1]))}</a>' for e in self.toc) + "</nav>"
        # the nav goes right before the first Doc.section(); custom raw markup (even a raw <section>) cannot shift it
        k = self._first_section
        if k is None:
            body = toc + "".join(self.h)
        else:
            body = "".join(self.h[:k]) + toc + "".join(self.h[k:]) + "</section>"
        skip = (i18n_text("Skip to report", "К отчёту") if self.bilingual else "Skip to report")
        if self.bilingual:
            body = toggle_html() + body
        body = f'<a href="#report-content" class="skip-link">{skip}</a>' + body
        lang, extra_head, extra_css = ("ru", MARKER, I18N_CSS) if self.bilingual else ("en", "", "")
        extra_head += f"<script>{I18N_JS}</script>" if self.bilingual else ""
        return (f'<!doctype html><html lang="{lang}" class="no-js"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
                f'<meta name="robots" content="noindex,nofollow"><meta name="hs11-layout" content="responsive">{extra_head}'
                f"<title>{esc(self.title)}</title><style>{CSS}{extra_css}</style></head>"
                f'<body><main class="wrap" id="report-content" tabindex="-1">{body}{meta_lines_html}</main><script>{BI_JS if self.bilingual else JS}</script></body></html>')

    def markdown(self):
        """Markdown equivalent of everything added so far."""
        def join(parts):
            return re.sub(r"\n{3,}", "\n\n", "\n".join(parts)).strip() + "\n"
        if not self.bilingual:
            return join(self.m)
        return join(["_English version_\n", *self.m]) + "\n---\n\n" + join(["_Русская версия_\n", *self._m_ru])

