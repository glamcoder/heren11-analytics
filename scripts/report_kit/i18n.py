"""Bilingual (EN/RU) helpers: paired-content markup, toggle CSS and the inline toggle script.

Authoring contract (docs/report-kit.md): content for one language carries `lang` and `data-lang`
("en" or "ru"); shared charts and tables appear once and translate their labels with
`data-i18n-en` / `data-i18n-ru` (text) or `data-i18n-label-en` / `data-i18n-label-ru` (aria-label).
"""
import html as H

LANGS = ("en", "ru")
DEFAULT_LANG = "ru"
STORAGE_KEY = "hs11-lang"
MARKER = '<meta name="hs11-i18n" content="en ru">'


def _a(s):
    return H.escape(str(s), quote=True)


def bi(en, ru):
    """Inline pair of trusted HTML strings; the inactive language is hidden once the toggle script runs."""
    return f'<span lang="en" data-lang="en">{en}</span><span lang="ru" data-lang="ru">{ru}</span>'


def i18n_text(en, ru, tag="span"):
    """Shared element whose text is swapped by the toggle script (works on SVG <text>); plain strings, escaped.
    Without JavaScript it reads "EN / RU"."""
    return f'<{tag} data-i18n-en="{_a(en)}" data-i18n-ru="{_a(ru)}">{_a(en)} / {_a(ru)}</{tag}>'


def i18n_attrs(en, ru):
    """Attribute string giving a shared element a translated aria-label (no-JS value: "EN / RU")."""
    return f'aria-label="{_a(en)} / {_a(ru)}" data-i18n-label-en="{_a(en)}" data-i18n-label-ru="{_a(ru)}"'


def block(en_html, ru_html):
    """Paired block-level content with visible language headings in the no-JS fallback."""
    return "".join(f'<div class="i18n-block" lang="{lg}" data-lang="{lg}"><p class="i18n-tag" aria-hidden="true">{name}</p>{body}</div>'
                   for lg, name, body in (("en", "English", en_html), ("ru", "Русский", ru_html)))


def toggle_html():
    return ('<div class="i18n-bar noprint"><div class="i18n-toggle" role="group" aria-label="Language / Язык">'
            '<button type="button" data-set-lang="en" lang="en" aria-pressed="false">EN</button>'
            '<button type="button" data-set-lang="ru" lang="ru" aria-pressed="true">RU</button></div></div>')


I18N_CSS = r"""
.i18n-bar{display:flex;justify-content:flex-end;margin:0 0 8px}
.i18n-toggle{display:inline-flex;border:1px solid var(--line);border-radius:999px;overflow:hidden;background:#fff}
.i18n-toggle button{min-width:48px;min-height:44px;border:0;background:#fff;color:var(--navy);font:inherit;font-weight:750;cursor:pointer}
.i18n-toggle button[aria-pressed="true"]{background:var(--navy);color:#fff}
.i18n-toggle button:focus-visible{outline:3px solid #2f6fb5;outline-offset:-3px}
html:not(.i18n-js) .i18n-bar{display:none}
.i18n-block{margin:0 0 14px}
.i18n-tag{font-size:13px;font-weight:750;letter-spacing:.09em;text-transform:uppercase;color:#35649a;border-bottom:1px solid var(--line);margin:18px 0 8px}
span[data-lang="ru"]::before{content:" / "}
.i18n-js span[data-lang="ru"]::before{content:none}
html.i18n-js .i18n-tag{display:none}
html.i18n-js[lang="ru"] [data-lang="en"],html.i18n-js[lang="en"] [data-lang="ru"],[hidden]{display:none!important}
"""

# Runs in <head>: resolves the language (URL > saved > ru) before first paint, then wires the buttons.
I18N_JS = r"""
(()=>{const D=document,R=D.documentElement,K='hs11-lang',ok=v=>v==='en'||v==='ru';
const urlLang=()=>{const q=new URLSearchParams(location.search).get('lang');if(ok(q))return q;const h=/^#lang=(en|ru)$/.exec(location.hash);return h?h[1]:null};
const saved=()=>{try{const v=localStorage.getItem(K);return ok(v)?v:null}catch(e){return null}};
let cur=urlLang()||saved()||'ru';R.classList.add('i18n-js');R.lang=cur;
const vis=e=>e.getClientRects().length>0;
const anchor=()=>{let best=null;for(const e of D.querySelectorAll('h1,h2,h3,h4,section[id]')){const k=e.dataset.pair||e.id;if(!k||!vis(e))continue;const t=e.getBoundingClientRect().top;if(t<=80||!best)best={k,t};if(t>80)break}return best};
const find=k=>{for(const e of D.querySelectorAll('[data-pair]'))if(e.dataset.pair===k&&vis(e))return e;return D.getElementById(k)};
const apply=(lang,keep)=>{const a=keep?anchor():null;cur=lang;R.lang=lang;
 for(const e of D.querySelectorAll('[data-lang]')){const off=e.dataset.lang!==lang;e.hidden=off;if(off)e.setAttribute('aria-hidden','true');else e.removeAttribute('aria-hidden')}
 for(const e of D.querySelectorAll('[data-i18n-en]')){const v=e.getAttribute('data-i18n-'+lang);if(v!==null)e.textContent=v}
 for(const e of D.querySelectorAll('[data-i18n-label-en]')){const v=e.getAttribute('data-i18n-label-'+lang);if(v!==null)e.setAttribute('aria-label',v)}
 for(const b of D.querySelectorAll('[data-set-lang]'))b.setAttribute('aria-pressed',String(b.dataset.setLang===lang));
 if(a){const t=find(a.k);if(t)window.scrollBy(0,t.getBoundingClientRect().top-a.t)}};
D.addEventListener('DOMContentLoaded',()=>{apply(cur,false);
 for(const b of D.querySelectorAll('[data-set-lang]'))b.addEventListener('click',()=>{const l=b.dataset.setLang;if(l===cur)return;apply(l,true);
  try{localStorage.setItem(K,l)}catch(e){}
  try{const u=new URL(location.href);u.searchParams.set('lang',l);if(/^#lang=/.test(u.hash))u.hash='';history.replaceState(null,'',u)}catch(e){}})});
})();
"""
