(() => {
  "use strict";
  const D = document;
  const R = D.documentElement;
  const LANG_KEY = "hs11-lang";

  // Bilingual EN/RU switching synced with report pages via localStorage
  function syncLangButtons(lang) {
    for (const btn of D.querySelectorAll("[data-set-lang]")) {
      btn.setAttribute("aria-pressed", String(btn.dataset.setLang === lang));
    }
    const q = D.getElementById("archive-search");
    if (q) {
      q.placeholder = lang === "ru"
        ? "Поиск по сопернику, неделе или дате"
        : "Search opponent, date or week";
    }
  }

  for (const btn of D.querySelectorAll("[data-set-lang]")) {
    btn.addEventListener("click", () => {
      const lang = btn.dataset.setLang;
      if (lang !== "en" && lang !== "ru") return;
      R.lang = lang;
      try { localStorage.setItem(LANG_KEY, lang); } catch (e) {}
      try {
        const u = new URL(location.href);
        u.searchParams.set("lang", lang);
        history.replaceState(null, "", u);
      } catch (e) {}
      syncLangButtons(lang);
      applyFilters();
    });
  }

  const panel = D.getElementById("filters");
  const toggleBtn = D.getElementById("filters-toggle");
  const q = D.getElementById("archive-search");
  const kind = D.getElementById("archive-kind");
  const result = D.getElementById("archive-result");
  const scope = D.getElementById("archive-scope");
  const count = D.getElementById("archive-count");
  const entries = [...D.querySelectorAll(".entry[data-kind]")];

  if (toggleBtn && panel) {
    toggleBtn.addEventListener("click", () => {
      const nextOpen = panel.hidden;
      panel.hidden = !nextOpen;
      toggleBtn.setAttribute("aria-expanded", String(nextOpen));
    });
  }

  function applyFilters() {
    if (!q || !kind || !result || !scope || !count) return;
    const terms = q.value.trim().toLowerCase().split(/\s+/).filter(Boolean);
    let shown = 0;
    for (const entry of entries) {
      const ok =
        terms.every(t => entry.textContent.toLowerCase().includes(t)) &&
        (!kind.value || entry.dataset.kind === kind.value) &&
        (!result.value || entry.dataset.result === result.value) &&
        (!scope.value || entry.dataset.scope === scope.value);
      entry.hidden = !ok;
      if (ok) shown += 1;
    }
    for (const section of D.querySelectorAll(".archive-section")) {
      const list = [...section.querySelectorAll(".entry")];
      section.hidden = list.length > 0 && list.every(el => el.hidden);
    }
    const lang = R.lang === "ru" ? "ru" : "en";
    count.textContent = lang === "ru"
      ? `Показано ${shown} из ${entries.length} материалов`
      : `${shown} of ${entries.length} reports`;
  }

  if (q && kind && result && scope) {
    q.addEventListener("input", applyFilters);
    for (const sel of [kind, result, scope]) {
      sel.addEventListener("change", applyFilters);
    }
    D.getElementById("archive-reset")?.addEventListener("click", () => {
      q.value = kind.value = result.value = scope.value = "";
      applyFilters();
      q.focus();
    });
  }

  syncLangButtons(R.lang === "ru" ? "ru" : "en");
  applyFilters();
})();
