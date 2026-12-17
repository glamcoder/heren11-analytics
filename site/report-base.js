(() => {
  const D = document;
  const R = D.documentElement;
  R.classList.remove('no-js');

  const inlineCode = [...D.querySelectorAll('script:not([src])')]
    .filter((s) => !s.type || s.type === 'text/javascript' || s.type === 'application/javascript')
    .map((s) => s.textContent || '')
    .join('\n');

  const onReady = (fn) => {
    if (D.readyState === 'loading') D.addEventListener('DOMContentLoaded', fn);
    else fn();
  };

  // 1. Bilingual EN/RU switcher (skipped if inline script already initialized i18n-js)
  if (!R.classList.contains('i18n-js') && (D.querySelector('meta[name="hs11-i18n"]') || D.querySelector('[data-lang]'))) {
    const K = 'hs11-lang';
    const ok = (v) => v === 'en' || v === 'ru';
    const urlLang = () => {
      const q = new URLSearchParams(location.search).get('lang');
      if (ok(q)) return q;
      const h = /^#lang=(en|ru)$/.exec(location.hash);
      return h ? h[1] : null;
    };
    const saved = () => {
      try {
        const v = localStorage.getItem(K);
        return ok(v) ? v : null;
      } catch (e) {
        return null;
      }
    };
    let cur = urlLang() || saved() || 'ru';
    R.classList.add('i18n-js');
    R.lang = cur;

    const vis = (e) => e.getClientRects().length > 0;
    const anchor = () => {
      if (window.scrollY < 80) return null;
      let best = null;
      for (const e of D.querySelectorAll('h1,h2,h3,h4,section[id],article[id],figure[id]')) {
        const k = e.dataset.pair || e.id;
        if (!k || !vis(e)) continue;
        const t = e.getBoundingClientRect().top;
        if (t <= 80) best = { k, t };
      }
      return best;
    };
    const find = (k) => {
      for (const e of D.querySelectorAll('[data-pair]')) {
        if (e.dataset.pair === k && vis(e)) return e;
      }
      const e = D.getElementById(k);
      return e && vis(e) ? e : null;
    };
    const apply = (lang, keep) => {
      const a = keep ? anchor() : null;
      cur = lang;
      R.lang = lang;
      for (const e of D.querySelectorAll('[data-lang]')) {
        const off = e.dataset.lang !== lang;
        e.hidden = off;
        if (off) e.setAttribute('aria-hidden', 'true');
        else e.removeAttribute('aria-hidden');
      }
      for (const e of D.querySelectorAll('[data-i18n-en]')) {
        const v = e.getAttribute('data-i18n-' + lang);
        if (v !== null) e.textContent = v;
      }
      for (const e of D.querySelectorAll('[data-i18n-label-en]')) {
        const v = e.getAttribute('data-i18n-label-' + lang);
        if (v !== null) e.setAttribute('aria-label', v);
      }
      for (const b of D.querySelectorAll('[data-set-lang]')) {
        b.setAttribute('aria-pressed', String(b.dataset.setLang === lang));
      }
      D.dispatchEvent(new Event('hs11-language-change'));
      if (a) {
        const t = find(a.k);
        if (t) window.scrollBy({ top: t.getBoundingClientRect().top - a.t, behavior: 'instant' });
      }
    };

    onReady(() => {
      apply(cur, false);
      for (const b of D.querySelectorAll('[data-set-lang]')) {
        b.addEventListener('click', () => {
          const l = b.dataset.setLang;
          if (!ok(l)) return;
          if (l !== cur) apply(l, true);
          try {
            localStorage.setItem(K, l);
          } catch (e) {}
          try {
            const u = new URL(location.href);
            u.searchParams.set('lang', l);
            if (/^#lang=/.test(u.hash)) u.hash = '';
            history.replaceState(null, '', u);
          } catch (e) {}
        });
      }
    });
  }

  onReady(() => {
    // 2. Auto-open ancestor <details> when jumping to internal #anchors
    if (!inlineCode.includes('openTarget')) {
      const openTarget = (h) => {
        if (!h || h.length < 2) return;
        let p = D.getElementById(decodeURIComponent(h.slice(1)));
        while (p) {
          if (p.tagName === 'DETAILS') p.open = true;
          p = p.parentElement;
        }
      };
      window.addEventListener('hashchange', () => openTarget(location.hash));
      D.addEventListener('click', (e) => {
        const a = e.target.closest('a[href^="#"]');
        if (a) openTarget(a.hash);
      });
      openTarget(location.hash);
    }

    // 3. Highlight active chip in .toc / .player-nav
    if (!inlineCode.includes('aria-current')) {
      for (const nav of D.querySelectorAll('.toc,.player-nav')) {
        const mark = () => {
          for (const link of nav.querySelectorAll('a[href^="#"]')) {
            if (link.hash === location.hash) link.setAttribute('aria-current', 'location');
            else link.removeAttribute('aria-current');
          }
        };
        mark();
        window.addEventListener('hashchange', mark);
      }
    }

    // 4. Expand / collapse all drawers inside a container via [data-toggle-all]
    if (!inlineCode.includes('data-toggle-all')) {
      const targetDetails = (box) => {
        const direct = [...box.querySelectorAll(':scope > details')];
        return direct.length ? direct : [...box.querySelectorAll('details')];
      };
      D.addEventListener('click', (e) => {
        const tb = e.target.closest('[data-toggle-all]');
        if (!tb) return;
        const box = D.getElementById(tb.dataset.toggleAll);
        if (!box) return;
        const expand = tb.getAttribute('aria-expanded') !== 'true';
        for (const d of targetDetails(box)) d.open = expand;
        tb.setAttribute('aria-expanded', String(expand));
        const ex = tb.querySelector('.exp-lbl');
        const co = tb.querySelector('.col-lbl');
        if (ex) ex.hidden = expand;
        if (co) co.hidden = !expand;
      });
      D.addEventListener(
        'toggle',
        (e) => {
          if (!e.target.matches('details')) return;
          for (const tb of D.querySelectorAll('[data-toggle-all]')) {
            const box = D.getElementById(tb.dataset.toggleAll);
            if (!box || !box.contains(e.target)) continue;
            const list = targetDetails(box);
            const allOpen = list.length > 0 && list.every((d) => d.open);
            tb.setAttribute('aria-expanded', String(allOpen));
            const ex = tb.querySelector('.exp-lbl');
            const co = tb.querySelector('.col-lbl');
            if (ex) ex.hidden = allOpen;
            if (co) co.hidden = !allOpen;
          }
        },
        { capture: true }
      );
    }

    // 5. Player role filter chips ([data-player-filter])
    if (!inlineCode.includes('data-player-filter')) {
      D.addEventListener('click', (e) => {
        const pf = e.target.closest('[data-player-filter]');
        if (!pf) return;
        const role = pf.dataset.playerFilter;
        for (const b of D.querySelectorAll('.pfilter,[data-player-filter]')) {
          b.setAttribute('aria-pressed', String(b === pf));
        }
        // Only rows explicitly tagged with data-roles (player summary rows)
        // participate in filtering; untagged tables nested in #players (e.g.
        // the skill audit table) must stay visible under every filter.
        for (const tr of D.querySelectorAll('[data-roles]')) {
          if (tr.tagName !== 'TR') continue;
          const roles = (tr.dataset.roles || '').split(/\s+/);
          tr.hidden = !(role === 'all' || roles.includes(role));
        }
      });
    }

    // 6. Score-flow interactive rally scrubbers (figure[data-flow])
    if (!inlineCode.includes('figure[data-flow]')) {
      for (const fig of D.querySelectorAll('figure[data-flow]')) {
        const jsonEl = fig.querySelector('script[type="application/json"]');
        if (!jsonEl) continue;
        let d;
        try {
          d = JSON.parse(jsonEl.textContent);
        } catch (e) {
          continue;
        }
        if (!d || !Array.isArray(d.r) || !d.r.length) continue;
        const svg = fig.querySelector('.flow-svg');
        const out = fig.querySelector('.readout');
        const inp = fig.querySelector('input[type=range]');
        if (!svg || !out || !inp) continue;
        const dot = svg.querySelector('.cursor');
        const vline = svg.querySelector('.vline');
        const btns = fig.querySelectorAll('.scrub button');
        const reveal = () => {
          if (!dot || !dot.getClientRects().length || !svg.parentElement) return;
          const cursor = dot.getBoundingClientRect();
          const scroll = svg.parentElement;
          const view = scroll.getBoundingClientRect();
          if (cursor.left < view.left || cursor.right > view.right) {
            scroll.scrollLeft += cursor.left - view.left - view.width / 2;
          }
        };
        const show = (i) => {
          const r = d.r[i];
          if (!r) return;
          inp.value = i;
          if (dot) {
            dot.setAttribute('cx', r.x);
            dot.setAttribute('cy', r.y);
            dot.style.display = '';
          }
          if (vline) {
            vline.setAttribute('x1', r.x);
            vline.setAttribute('x2', r.x);
            vline.style.display = '';
          }
          out.textContent =
            R.lang === 'ru' && r.ru
              ? r.ru
              : `Rally ${r.n} · ${r.b} → ${r.a} · point ${r.w} · ${r.s}${r.t ? ' · ' + r.t : ''}`;
        };
        inp.max = String(d.r.length - 1);
        inp.addEventListener('input', () => {
          show(+inp.value);
          reveal();
        });
        if (btns.length >= 2) {
          btns[0].addEventListener('click', () => {
            show(Math.max(0, +inp.value - 1));
            reveal();
          });
          btns[1].addEventListener('click', () => {
            show(Math.min(d.r.length - 1, +inp.value + 1));
            reveal();
          });
        }
        svg.addEventListener('pointermove', (e) => {
          if (e.pointerType !== 'mouse' || !svg.getScreenCTM) return;
          const p = svg.createSVGPoint();
          p.x = e.clientX;
          p.y = e.clientY;
          const ctm = svg.getScreenCTM();
          if (!ctm) return;
          const q = p.matrixTransform(ctm.inverse());
          let best = 0;
          let bd = 1e9;
          d.r.forEach((r, idx) => {
            const dd = Math.abs(r.x - q.x);
            if (dd < bd) {
              bd = dd;
              best = idx;
            }
          });
          show(best);
        });
        D.addEventListener('hs11-language-change', () => show(+inp.value));
        show(d.r.length - 1);
      }
    }
  });
})();
