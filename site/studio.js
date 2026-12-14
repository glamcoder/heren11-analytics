(() => {
  "use strict";

  const D = document;
  const R = D.documentElement;
  const LANG_KEY = "hs11-lang";
  const dataNode = D.getElementById("hs11-studio-data");
  const root = D.getElementById("studio-root");
  if (!dataNode || !root) return;

  let DATA;
  try {
    DATA = JSON.parse(dataNode.textContent || "{}");
  } catch (err) {
    return;
  }

  const VALID_TABS = new Set(["hub", "warroom", "court", "momentum", "squad"]);
  const GAMEPLAN_PHASES = [
    {
      id: "serve",
      en: "1. Serve",
      ru: "1. Подача",
      ruleEn: "In-play target serve (<=1 error per 10 serves), aiming into the Zone 1/5 seam to pull the setter off the net.",
      ruleRu: "Надёжная подача в игру (<=1 ошибки на 10 подач) в стык зон 1/5, чтобы усложнить выход связующему.",
      triggerEn: "After 2 straight serve errors -> switch immediately to safe float into middle Zone 6.",
      triggerRu: "После 2 ошибок на подаче подряд -> переход на надёжный планер в центр (зона 6).",
      drillEn: "Serve-and-sprint into base defence before the ball crosses the net.",
      drillRu: "Подача и быстрый выход в базовую защиту до перехода мяча."
    },
    {
      id: "receive",
      en: "2. Receive",
      ru: "2. Приём",
      ruleEn: "Priority for R1 & R2: call seam early between Libero and Outside; keep pass 2–3 m off the net rather than forcing tight overpasses.",
      ruleRu: "Приоритет в №1 и №2: ранняя команда на стыке между либеро и доигровщиком; высокий довод в 2–3 м от сетки.",
      triggerEn: "On 2 aces or overpasses in a row -> drop outside hitter 1 step deeper and target middle court.",
      triggerRu: "При 2 эйсах/переходящих подряд -> доигровщик на шаг глубже, приём в центр площадки.",
      drillEn: "2-passer pressure serve-receive starting from a 0–4 deficit.",
      drillRu: "Приём под давлением вдвоём со счёта 0–4."
    },
    {
      id: "attack1",
      en: "3. First Attack",
      ru: "3. Первая атака",
      ruleEn: "Against a set double block, tool high off the outside hand or roll/tip behind the block instead of hitting straight into the seam.",
      ruleRu: "Против двойного блока — отыгрыш от крайнего блокирующего или скидка за блок вместо удара в блок.",
      triggerEn: "2 blocked first attacks -> raise set height to Zone 4/2 and mix pipe.",
      triggerRu: "2 блока подряд -> поднять высоту передачи в зоны 4/2 и подключить заднюю линию.",
      drillEn: "Out-of-system high-ball tooling against 2 blockers.",
      drillRu: "Атака с высокой передачи и отыгрыш от двойного блока."
    },
    {
      id: "block",
      en: "4. Block",
      ru: "4. Блок",
      ruleEn: "Middle closes the pin late after reading setter shoulders; wings hold disciplined hands over the net without reaching laterally.",
      ruleRu: "Центральный закрывает край по плечам связующего; крайние держат жёсткие кисти над сеткой.",
      triggerEn: "If opponent hits cross freely -> shift Zone 5 defender 2 steps inside.",
      triggerRu: "Если соперник легко бьёт по ходу/диагонали -> защитник зоны 5 на 2 шага внутрь.",
      drillEn: "Read-and-close pin-to-pin middle block footwork.",
      drillRu: "Перемещение центрального блокирующего по чтению связующего."
    },
    {
      id: "transition",
      en: "5. Transition",
      ru: "5. Доигровка",
      ruleEn: "Call 'second ball!' immediately whenever the setter digs first contact so the backup setter steps in cleanly.",
      ruleRu: "Голосовая команда «второй мяч!» сразу, когда связующий играет первым касанием в защите.",
      triggerEn: "3 unforced transition giveaways -> simplify second ball to a high set in Zone 4.",
      triggerRu: "3 потерянные доигровки -> упрощаем вторую передачу на высокий мяч в зону 4.",
      drillEn: "10–5 & 10–9 Set 5 sequence: playable dig into structured 2nd contact.",
      drillRu: "Игровая серия со счёта 10–5 / 10–9: качественная защита -> понятный 2-й мяч."
    },
    {
      id: "endgame",
      en: "6. Endgame 16+",
      ru: "6. Концовка 16+",
      ruleEn: "Play side-out first with zero hero serves when leading late (22–18 or 10–4 in Set 5). Protect the first contact.",
      ruleRu: "При преимуществе в концовке (22–18 или 10–4 в 5-м) играем от съёма без лишнего риска на подаче.",
      triggerEn: "Mandatory timeout after ANY 2-point opponent run past 18–18 (do not wait for 4–0!).",
      triggerRu: "Обязательный тайм-аут после 2 проигранных очков подряд после 18–18.",
      drillEn: "Wash-game sets starting at 16–16, 22–18, and 10–4.",
      drillRu: "Тренировочные концовки со счёта 16–16, 22–18 и 10–4."
    }
  ];

  const ROT_NOTES = {
    R1: {
      en: "Receiving exception: OPP attacks Zone 4 (left) and OH1 attacks Zone 2 (right) while Setter penetrates from Zone 1. Focus on high mid-court pass.",
      ru: "Особенность №1 на приёме: диагональный атакует из зоны 4, доигровщик 1 — из зоны 2, связующий выходит из зоны 1."
    },
    R2: {
      en: "Setter penetrates from front-right stack. Keep OH2/OPP spacing clear so the setter's release lane is open.",
      ru: "Связующий выходит с передней линии справа. Важно сохранять дистанцию между крайними для чистого выхода."
    },
    R3: {
      en: "Three front-row attacking options (MB1, OPP, OH2). On serve, MB2 serves so the Libero steps off court.",
      ru: "Три атакующих на сетке (ЦБ1, Диаг., Доигр. 2). На подаче подаёт ЦБ2, либеро вне площадки."
    },
    R4: {
      en: "Setter starts front-left (Zone 4) and moves across to target; OPP hides deep right in receive.",
      ru: "Связующий в зоне 4 на сетке, диагональный прячется глубоко справа на приёме."
    },
    R5: {
      en: "Setter starts near Zone 2/3 with short run distance; watch seam coverage between back-row OH1 and Libero.",
      ru: "Короткий выход связующего в зону 2/3; внимание стыку между задним доигровщиком и либеро."
    },
    R6: {
      en: "HS11 receiving start convention: Setter starts in Zone 2 right-front with zero penetration run.",
      ru: "Стандартный старт HS11 на приёме: связующий сразу в зоне 2 на передней линии без лишнего бега."
    }
  };

  const ROLE_LABELS = {
    All: { en: "All", ru: "Все" },
    Setter: { en: "Setter", ru: "Связующий" },
    Libero: { en: "Libero", ru: "Либеро" },
    Opposite: { en: "Opposite", ru: "Диагональный" },
    Outside: { en: "Outside", ru: "Доигровщик" },
    Middle: { en: "Middle", ru: "Центральный" },
    Squad: { en: "Squad", ru: "Состав" }
  };

  const state = {
    lang: R.lang === "ru" ? "ru" : "en",
    mode: "analyst", // analyst | locker
    tab: "hub",
    standingsSort: "pos", // pos | ppm | rdiff
    simScores: {}, // fixtureIdx -> "4-0"|"3-1"|...
    selectedFixtureId: (DATA.upcoming_fixtures && DATA.upcoming_fixtures[0]?.id) || "",
    selectedPhaseId: "receive",
    selectedRot: "R1",
    courtMode: "receive",
    momMatchId: (DATA.matches && DATA.matches[0]?.match_id) || "",
    momSetIdx: 0,
    momPinIdx: 0,
    squadRole: "All",
    squadSearch: ""
  };

  function esc(v) {
    return String(v ?? "").replace(/[&<>"']/g, c => ({
      "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
    }[c]));
  }

  function bi(en, ru) {
    return state.lang === "ru" ? ru : en;
  }

  function roleLabel(role) {
    const r = ROLE_LABELS[role];
    return r ? bi(r.en, r.ru) : role;
  }

  function fmtDateShort(iso) {
    if (!iso) return "";
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return String(iso).slice(0, 16);
    const monthsEn = ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"];
    const monthsRu = ["янв","фев","мар","апр","мая","июн","июл","авг","сен","окт","ноя","дек"];
    const m = state.lang === "ru" ? monthsRu[d.getMonth()] : monthsEn[d.getMonth()];
    const hh = String(d.getHours()).padStart(2, "0");
    const mm = String(d.getMinutes()).padStart(2, "0");
    return iso.includes("T") ? `${d.getDate()} ${m} · ${hh}:${mm}` : `${d.getDate()} ${m}`;
  }

  // =========================================================================
  // HASH ROUTING & HEADER I18N SYNC
  // =========================================================================
  function applyHash() {
    const h = (location.hash || "").replace(/^#/, "");
    if (h === "locker") {
      state.mode = "locker";
    } else if (VALID_TABS.has(h)) {
      state.mode = "analyst";
      state.tab = h;
    }
  }

  function setHash(target) {
    try {
      const u = new URL(location.href);
      u.hash = target;
      history.replaceState(null, "", u);
    } catch (e) {}
  }

  function syncHeaderLang(lang) {
    state.lang = lang === "ru" ? "ru" : "en";
    R.lang = state.lang;
    for (const btn of D.querySelectorAll("[data-set-lang]")) {
      btn.setAttribute("aria-pressed", String(btn.dataset.setLang === state.lang));
    }
  }

  for (const btn of D.querySelectorAll("[data-set-lang]")) {
    btn.addEventListener("click", () => {
      const lang = btn.dataset.setLang;
      if (lang !== "en" && lang !== "ru") return;
      try { localStorage.setItem(LANG_KEY, lang); } catch (e) {}
      try {
        const u = new URL(location.href);
        u.searchParams.set("lang", lang);
        history.replaceState(null, "", u);
      } catch (e) {}
      syncHeaderLang(lang);
      render();
    });
  }

  window.addEventListener("hashchange", () => {
    applyHash();
    render();
  });

  // =========================================================================
  // RIGHT-HAND SLIDE-OVER DRAWER
  // =========================================================================
  const backdrop = D.getElementById("studio-drawer-backdrop");
  const drawer = D.getElementById("studio-drawer");
  const drawerKicker = D.getElementById("studio-drawer-kicker");
  const drawerTitle = D.getElementById("studio-drawer-title");
  const drawerBody = D.getElementById("studio-drawer-body");
  const drawerClose = D.getElementById("studio-drawer-close");

  function openDrawer(kicker, title, bodyHtml) {
    if (!drawer || !backdrop) return;
    drawerKicker.textContent = kicker;
    drawerTitle.textContent = title;
    drawerBody.innerHTML = bodyHtml;
    backdrop.hidden = false;
    drawer.hidden = false;
    requestAnimationFrame(() => drawer.classList.add("is-open"));
    drawerClose?.focus();
  }

  function closeDrawer() {
    if (!drawer || !backdrop) return;
    drawer.classList.remove("is-open");
    backdrop.hidden = true;
    drawer.hidden = true;
  }

  drawerClose?.addEventListener("click", closeDrawer);
  backdrop?.addEventListener("click", closeDrawer);
  D.addEventListener("keydown", e => {
    if (e.key === "Escape" && drawer && !drawer.hidden) closeDrawer();
  });

  function openTeamDrawer(teamName) {
    const t = (DATA.standings || []).find(s => s.team === teamName);
    if (!t) return;
    const rdiff = (t.rf || 0) - (t.ra || 0);
    const formBadges = (t.form || []).map(c =>
      `<span class="form-pill ${c === "W" ? "st-badge-win" : "st-badge-err"}">${esc(c)}</span>`
    ).join("");

    const compLabels = {
      season: bi("Season (40%)", "Сезон (40%)"),
      form: bi("Recent Form (25%)", "Форма (25%)"),
      rally: bi("Rally Ratio (20%)", "Мячи (20%)"),
      h2h: bi("Head-to-Head (15%)", "Личные встречи (15%)")
    };
    const compBars = t.components ? Object.entries(compLabels).map(([k, lbl]) => {
      const val = Math.round(((t.components[k] || 0) * 100));
      return `
        <div class="stack-xs">
          <div class="drawer-row" style="border:0;padding:0">
            <span class="studio-sub" style="margin:0">${esc(lbl)}</span>
            <strong class="tabular-nums">${val}%</strong>
          </div>
          <div class="meter-track"><div class="meter-fill-so" style="width:${val}%"></div></div>
        </div>`;
    }).join("") : `<p class="studio-sub">${bi("HS11 baseline team.", "Базовая команда HS11.")}</p>`;

    const h2h = t.h2h;
    const h2hHtml = h2h ? `
      <div class="drawer-list-box">
        <div class="studio-kicker">${bi("HS11 Head-to-Head (from Team perspective)", "Личные встречи с HS11")}</div>
        <div><strong>${h2h.played ? `${h2h.wins}W–${h2h.losses}L · ${bi("Sets", "Сеты")} ${h2h.sets_won}–${h2h.sets_lost} · ${bi("Rallies", "Мячи")} ${h2h.rally_for}–${h2h.rally_against}` : bi("First league meeting upcoming", "Первая встреча впереди")}</strong></div>
      </div>` : "";

    openDrawer(
      bi("Team Scouting Dossier", "Досье команды"),
      `${t.pos}. ${t.team}`,
      `
        <div class="drawer-stat-grid">
          <div class="drawer-stat"><span>${bi("Points", "Очки")}</span><strong>${esc(t.pts)}</strong></div>
          <div class="drawer-stat"><span>PPM</span><strong>${Number(t.ppm || 0).toFixed(2)}</strong></div>
          <div class="drawer-stat"><span>${bi("Rally +/-", "Мячи +/-")}</span><strong>${rdiff >= 0 ? "+" + rdiff : rdiff}</strong></div>
        </div>
        <div class="drawer-list-box">
          <div class="drawer-row"><span>${bi("Home / Away", "Дома / Гости")}</span><strong class="tabular-nums">H ${esc(t.home_record)} · A ${esc(t.away_record)}</strong></div>
          <div class="drawer-row"><span>${bi("Sets Won–Lost", "Партии")}</span><strong class="tabular-nums">${esc(t.sw)}–${esc(t.sl)}</strong></div>
          <div class="drawer-row"><span>${bi("Recent Form", "Форма")}</span><div class="form-pills">${formBadges || "—"}</div></div>
          <div class="drawer-row"><span>${bi("Next vs HS11", "След. с HS11")}</span><strong>${esc(t.next_vs_hs11)}</strong></div>
        </div>
        ${h2hHtml}
        <div class="drawer-list-box">
          <div class="drawer-row" style="border:0;padding:0">
            <span class="studio-kicker">${bi("Challenge Index", "Индекс сложности")}</span>
            ${t.difficulty != null ? `<span class="st-badge st-badge-primary">${Number(t.difficulty).toFixed(2)} / 10</span>` : ""}
          </div>
          ${compBars}
        </div>
      `
    );
  }

  function formatSkillSummary(sk) {
    if (!sk) return "—";
    const o = sk.outcomes || {};
    const bits = [];
    for (const [k, v] of Object.entries(o)) {
      bits.push(`${v} ${k.replace("_", " ")}`);
    }
    const base = sk.eligible != null ? `${sk.eligible} el` : `${sk.observed || 0} obs`;
    return bits.length ? `${base} (${bits.join(", ")})` : base;
  }

  function openPlayerDrawer(num) {
    const p = (DATA.players || []).find(x => x.number === num);
    if (!p) return;
    const skillLabels = {
      serve: bi("Serve", "Подача"),
      reception: bi("Reception", "Приём"),
      attack: bi("Attack", "Атака"),
      set: bi("Set", "Передача"),
      block: bi("Block", "Блок"),
      dig: bi("Dig", "Защита")
    };
    const matchBlocks = (p.matches || []).map(m => {
      const oc = m.on_court;
      const ocLine = oc ? `<div class="drawer-row"><span>${bi("On-court (+/-)", "Баланс на площадке")}</span><strong class="tabular-nums">${oc.points_for}–${oc.points_against} / ${oc.rallies}</strong></div>` : "";
      const skRows = Object.entries(skillLabels).map(([skKey, skLbl]) => {
        const sk = m.skills?.[skKey];
        if (!sk) return "";
        return `<div class="drawer-row"><span>${esc(skLbl)}</span><strong class="tabular-nums">${esc(formatSkillSummary(sk))}</strong></div>`;
      }).join("");
      const badge = m.restricted
        ? `<span class="st-badge st-badge-warn">${bi("Restricted sample", "Ограниченная выборка")}</span>`
        : `<span class="st-badge st-badge-win">${bi("Eligible", "Полный расчёт")}</span>`;
      return `
        <div class="drawer-list-box">
          <div class="drawer-row" style="border:0;padding:0">
            <strong>${esc(m.match_date)} · vs ${esc(m.opponent)} (${esc(m.match_id)})</strong>
            ${badge}
          </div>
          ${ocLine}
          ${skRows || `<div class="studio-sub">${bi("Observed on court with 0 classified actions.", "Зафиксирован на площадке без размеченных касаний.")}</div>`}
        </div>`;
    }).join("");

    openDrawer(
      bi("Privacy-Safe Player Dossier", "Карточка игрока (по номеру)"),
      `#${p.number} · ${roleLabel(p.role)}`,
      `
        <p class="studio-sub" style="margin:0">${bi("Counts show directly observed actions in reviewed rallies; small samples (n < 10) carry high variance.", "Указаны наблюдаемые действия в проверенных розыгрышах; малые выборки (n < 10) носят ориентировочный характер.")}</p>
        ${matchBlocks}
      `
    );
  }

  // =========================================================================
  // SUB-NAVIGATION BAR
  // =========================================================================
  function renderSubbar() {
    const tabs = [
      ["hub", bi("1. Week Hub & What-If", "1. Таблица и симулятор")],
      ["warroom", bi("2. Next Match & Rematches", "2. След. матч и реванши")],
      ["court", bi("3. Court & Rotations", "3. Площадка №1–6")],
      ["momentum", bi("4. Match Momentum", "4. Ход матчей")],
      ["squad", bi("5. Squad Dossiers", "5. Карточки игроков")]
    ];
    const tabHtml = tabs.map(([id, lbl]) =>
      `<button type="button" class="studio-subtab" data-st-tab="${id}" aria-selected="${String(state.mode === "analyst" && state.tab === id)}">${esc(lbl)}</button>`
    ).join("");

    return `
      <div class="studio-subbar">
        <div class="studio-subtabs" role="tablist" aria-label="${esc(bi("Analytics workspaces", "Разделы студии"))}">${tabHtml}</div>
        <div class="studio-mode-group" role="group" aria-label="${esc(bi("View mode", "Режим просмотра"))}">
          <button type="button" class="studio-mode-btn" data-st-mode="analyst" aria-pressed="${String(state.mode === "analyst")}">${esc(bi("Analyst", "Аналитик"))}</button>
          <button type="button" class="studio-mode-btn" data-st-mode="locker" aria-pressed="${String(state.mode === "locker")}">${esc(bi("60-Sec Locker Room", "Раздевалка 60с"))}</button>
        </div>
      </div>`;
  }

  // =========================================================================
  // MODULE 1: LOCKER ROOM (60-SEC PRE-GAME CARD)
  // =========================================================================
  function renderLockerRoom() {
    const next = (DATA.upcoming_fixtures || [])[0];
    const rotRates = DATA.rotations?.source?.per_rotation || {};
    const r6 = rotRates.R6;
    const r1 = rotRates.R1;
    const r6Txt = r6 ? `${r6.receive_won}/${r6.receive_attempts} (${Math.round(r6.receive_rate * 100)}%)` : "R6";
    const r1Txt = r1 ? `${r1.receive_won}/${r1.receive_attempts} (${Math.round(r1.receive_rate * 100)}%)` : "R1";

    const matchHead = next
      ? `${next.home ? "Spaarnestad HS 11 vs " + next.opponent : next.opponent + " vs Spaarnestad HS 11"}`
      : "Spaarnestad HS 11";

    return `
      ${renderSubbar()}
      <div class="locker-wrap stack-md">
        <article class="studio-card stack-md">
          <div class="studio-card-head" style="border-bottom:1px solid var(--border);padding-bottom:12px">
            <div>
              <div class="studio-kicker">${bi("60-SEC LOCKER-ROOM CARD", "КАРТОЧКА В РАЗДЕВАЛКУ · 60 СЕК")}</div>
              <h1 style="margin:4px 0 2px;font-size:20px">${esc(matchHead)}</h1>
              <p class="studio-sub">${next ? `${esc(fmtDateShort(next.date))} · ${esc(next.venue)}` : ""}</p>
            </div>
            ${next?.difficulty != null ? `<span class="st-badge st-badge-primary">${bi("Index", "Индекс")} ${Number(next.difficulty).toFixed(2)}/10</span>` : ""}
          </div>

          <div class="locker-priorities">
            <div class="locker-tile">
              <strong style="color:var(--primary);font-size:13px">1. ${bi("Coin Toss: Receive (R6)", "Жребий: Приём (№6)")}</strong>
              <p class="studio-sub" style="margin:0;color:var(--fg);line-height:1.45">${bi(`Start in R6 where HS11 converted ${r6Txt} vs R1 ${r1Txt} (2017479) and #243 starts right-front.`, `Старт в №6: съём ${r6Txt} против ${r1Txt} в №1 (2017479), связующий сразу у сетки.`)}</p>
            </div>
            <div class="locker-tile">
              <strong style="color:var(--warning);font-size:13px">2. ${bi("18–18 Timeout Rule", "Тайм-аут после 18–18")}</strong>
              <p class="studio-sub" style="margin:0;color:var(--fg);line-height:1.45">${bi("Call timeout after ANY 2-point opponent run past 18–18. Do not wait for 4–0 or 10–4 -> 10–10.", "Тайм-аут после 2 проигранных мячей подряд после 18–18. Не ждать серий.")}</p>
            </div>
            <div class="locker-tile">
              <strong style="color:var(--success);font-size:13px">3. ${bi("2nd Ball & Double Block", "2-й мяч и блок")}</strong>
              <p class="studio-sub" style="margin:0;color:var(--fg);line-height:1.45">${bi("Shout 'second ball!' when #243 digs. Tool or tip against a set double block instead of forcing into seam.", "Команда «второй мяч!» при защите #243; отыгрыш или скидка против двойного блока.")}</p>
            </div>
          </div>

          <div class="callout-box is-primary stack-xs">
            <div><strong>${bi("Table Stakes:", "Турнирный контекст:")}</strong> ${bi(`HS11 is #${DATA.meta?.hs11_pos}/${DATA.meta?.hs11_total} with ${DATA.meta?.hs11_pts} pts. A 3–1 (+4) or 4–0 (+5) win moves HS11 immediately above mid-table rivals.`, `HS11 на ${DATA.meta?.hs11_pos}-м месте (${DATA.meta?.hs11_pts} очк.). Победа 3–1 (+4) или 4–0 (+5) поднимает команду в таблице.`)}</div>
            <div class="pill-strip">
              <button type="button" class="pill-btn" data-st-mode="analyst">${bi("Open Full Workbench", "Открыть полную студию")}</button>
              <a class="studio-pill" href="${esc(DATA.meta?.latest_weekly_href || "index.html")}">${bi("Full Weekly Report →", "Полный отчёт недели →")}</a>
            </div>
          </div>
        </article>
      </div>`;
  }

  // =========================================================================
  // MODULE 2: WEEK HUB & LIVE WHAT-IF STANDINGS SIMULATOR
  // =========================================================================
  function computeSimulatedStandings() {
    const rows = (DATA.standings || []).map(r => ({ ...r, simPos: r.pos, deltaPos: 0, deltaPts: 0 }));
    const ptsMap = { "4-0": [5, 0, 4, 0], "3-1": [4, 1, 3, 1], "3-2": [3, 2, 3, 2], "2-3": [2, 3, 2, 3], "1-3": [1, 4, 1, 3], "0-4": [0, 5, 0, 4] };
    (DATA.this_week_fixtures || []).forEach((fx, idx) => {
      const sc = state.simScores[idx];
      if (!sc || !ptsMap[sc]) return;
      const [p1, p2, s1, s2] = ptsMap[sc];
      const hRow = rows.find(r => r.team === fx.home);
      const aRow = rows.find(r => r.team === fx.away);
      if (hRow) { hRow.pts += p1; hRow.mp += 1; hRow.sw += s1; hRow.sl += s2; hRow.deltaPts += p1; hRow.ppm = hRow.mp ? hRow.pts / hRow.mp : 0; }
      if (aRow) { aRow.pts += p2; aRow.mp += 1; aRow.sw += s2; aRow.sl += s1; aRow.deltaPts += p2; aRow.ppm = aRow.mp ? aRow.pts / aRow.mp : 0; }
    });

    rows.sort((a, b) => {
      if (state.standingsSort === "ppm") return (b.pts / Math.max(1, b.mp)) - (a.pts / Math.max(1, a.mp));
      if (state.standingsSort === "rdiff") return (b.rf - b.ra) - (a.rf - a.ra);
      return (b.pts - a.pts) || (a.mp - b.mp) || ((b.sw / Math.max(1, b.sl)) - (a.sw / Math.max(1, a.sl)));
    });
    rows.forEach((r, idx) => {
      r.simPos = idx + 1;
      if (state.standingsSort === "pos" && typeof r.pos === "number") {
        r.deltaPos = r.pos - r.simPos;
      }
    });
    return rows;
  }

  function renderHub() {
    const m = DATA.meta || {};
    const rows = computeSimulatedStandings();
    const rdiffTeam = (m.hs11_rf != null && m.hs11_ra != null) ? (m.hs11_rf - m.hs11_ra) : 0;

    const posDeltaHtml = m.pos_delta ? `<span class="st-badge ${m.pos_delta > 0 ? "st-badge-win" : "st-badge-err"}">${m.pos_delta > 0 ? "+" : ""}${m.pos_delta}</span>` : "";
    const ptsDeltaHtml = m.pts_delta ? `<span class="st-badge st-badge-win">+${m.pts_delta} ${bi("pts", "очк.")}</span>` : "";
    const rDeltaHtml = m.rally_diff_delta ? `<span class="st-badge ${m.rally_diff_delta > 0 ? "st-badge-win" : "st-badge-warn"}">${m.rally_diff_delta > 0 ? "+" : ""}${m.rally_diff_delta}</span>` : "";

    const trHtml = rows.map(r => {
      const rdiff = (r.rf || 0) - (r.ra || 0);
      const posArrow = r.deltaPos > 0 ? `<span style="color:var(--success)">▲${r.deltaPos}</span>` : r.deltaPos < 0 ? `<span style="color:var(--error)">▼${Math.abs(r.deltaPos)}</span>` : "";
      const ptsAdd = r.deltaPts > 0 ? `<span style="color:var(--success)">+${r.deltaPts}</span>` : "";
      const rowCls = r.is_ours ? "row-ours" : r.is_next ? "row-next" : "";
      const badges = `${r.is_ours ? `<span class="st-badge st-badge-solid">HS11</span>` : ""}${r.is_next ? `<span class="st-badge st-badge-warn">${bi("NEXT", "СЛЕД.")}</span>` : ""}`;
      return `
        <tr data-team="${esc(r.team)}" class="${rowCls}">
          <td class="tabular-nums"><strong>${r.simPos}</strong> ${posArrow}</td>
          <td><div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap"><span>${esc(r.team)}</span>${badges}</div></td>
          <td class="num">${esc(r.mp)}</td>
          <td class="num"><strong>${esc(r.pts)}</strong> ${ptsAdd}</td>
          <td class="num">${Number(r.ppm || 0).toFixed(2)}</td>
          <td class="num hide-sm">${esc(r.sw)}–${esc(r.sl)}</td>
          <td class="num">${rdiff >= 0 ? "+" + rdiff : rdiff}</td>
          <td class="num hide-sm">${esc((r.form || []).join(""))}</td>
        </tr>`;
    }).join("");

    const simBoxes = (DATA.this_week_fixtures || []).map((fx, idx) => {
      const btns = ["4-0", "3-1", "3-2", "2-3", "1-3", "0-4"].map(sc =>
        `<button type="button" class="score-btn" data-sim-idx="${idx}" data-sim-sc="${sc}" aria-pressed="${String(state.simScores[idx] === sc)}">${sc}</button>`
      ).join("");
      return `
        <div class="sim-box">
          <div class="sim-match-title">${esc(fx.home)} vs ${esc(fx.away)}</div>
          <div class="sim-match-meta">${esc(fmtDateShort(fx.date))}</div>
          <div class="score-btn-grid">${btns}</div>
        </div>`;
    }).join("");

    const recapHtml = (DATA.recent_results || []).map(r => {
      const setsStr = (r.set_scores || []).map(s => `${s[0]}–${s[1]}`).join(", ");
      const scoreTxt = r.home_sets != null ? `${r.home_sets}–${r.away_sets}` : bi("Pending", "Ожидается");
      return `
        <div class="recap-card ${r.is_ours ? "is-ours" : ""}">
          <div class="drawer-row" style="border:0;padding:0">
            <span class="studio-sub" style="margin:0">${esc(fmtDateShort(r.date))}</span>
            <strong>${esc(scoreTxt)}</strong>
          </div>
          <strong>${esc(r.home)} vs ${esc(r.away)}</strong>
          <span class="studio-sub tabular-nums">${esc(setsStr || bi("Awaiting official Nevobo set scores", "Ожидание официального протокола Nevobo"))}</span>
        </div>`;
    }).join("");

    return `
      ${renderSubbar()}
      <div class="studio-kpis">
        <div class="studio-kpi"><div class="studio-kpi-label">${bi("Official Position", "Место в таблице")}</div><div class="studio-kpi-val">#${esc(m.hs11_pos)}<small>/${esc(m.hs11_total)}</small> ${posDeltaHtml}</div></div>
        <div class="studio-kpi"><div class="studio-kpi-label">${bi("League Points", "Очки в сезоне")}</div><div class="studio-kpi-val">${esc(m.hs11_pts)} ${ptsDeltaHtml}</div></div>
        <div class="studio-kpi"><div class="studio-kpi-label">${bi("Pace (Pts / Match)", "Темп (очки / матч)")}</div><div class="studio-kpi-val">${Number(m.hs11_ppm || 0).toFixed(2)}</div></div>
        <div class="studio-kpi"><div class="studio-kpi-label">${bi("Rally Diff", "Разница мячей")} (${esc(m.hs11_rf)}–${esc(m.hs11_ra)})</div><div class="studio-kpi-val">${rdiffTeam >= 0 ? "+" + rdiffTeam : rdiffTeam} ${rDeltaHtml}</div></div>
      </div>

      <div class="studio-grid-12">
        <div class="col-8 studio-card-flush">
          <div class="studio-card-head studio-card-head-pad">
            <div>
              <h2 class="studio-title">${bi("Interactive Standings · Click any row for Team Dossier", "Интерактивная таблица · Нажмите на команду для досье")}</h2>
              <p class="studio-sub">${esc(m.week)} (${esc(m.date_range)}) · ${bi("Sort by Points, PPM pace, or Rally +/-", "Сортировка по очкам, темпу О/И и разнице мячей")}</p>
            </div>
            <div class="seg-group">
              <button type="button" class="seg-btn" data-sort="pos" aria-pressed="${String(state.standingsSort === "pos")}">${bi("Points", "Очки")}</button>
              <button type="button" class="seg-btn" data-sort="ppm" aria-pressed="${String(state.standingsSort === "ppm")}">PPM</button>
              <button type="button" class="seg-btn" data-sort="rdiff" aria-pressed="${String(state.standingsSort === "rdiff")}">${bi("Rally +/-", "Мячи +/-")}</button>
            </div>
          </div>
          <div class="studio-table-wrap">
            <table class="studio-table">
              <thead>
                <tr>
                  <th>#</th>
                  <th>${bi("Team", "Команда")}</th>
                  <th class="num">${bi("MP", "И")}</th>
                  <th class="num">${bi("Pts", "О")}</th>
                  <th class="num">PPM</th>
                  <th class="num hide-sm">${bi("Sets", "Сеты")}</th>
                  <th class="num">+/-</th>
                  <th class="num hide-sm">${bi("Form", "Форма")}</th>
                </tr>
              </thead>
              <tbody>${trHtml}</tbody>
            </table>
          </div>
        </div>

        <div class="col-4 studio-card stack-sm">
          <div class="studio-card-head">
            <div>
              <div class="studio-kicker">${bi("WHAT-IF SIMULATOR", "СИМУЛЯТОР НЕДЕЛИ")}</div>
              <h3 class="studio-title">${bi("This Week's Fixtures", "Матчи этой недели")}</h3>
            </div>
            <button type="button" id="sim-reset" class="sim-reset-btn">${bi("Reset", "Сброс")}</button>
          </div>
          <p class="studio-sub" style="margin:0">${bi("Nevobo scale: 4–0 = 5/0, 3–1 = 4/1, 3–2 = 3/2. Tap outcomes to re-rank the table live:", "Шкала Nevobo: 4–0 = 5/0, 3–1 = 4/1, 3–2 = 3/2. Выберите счёт для пересчёта таблицы:")}</p>
          ${simBoxes || `<p class="studio-sub">${bi("No upcoming fixtures in current week window.", "На этой неделе нет запланированных матчей.")}</p>`}
        </div>
      </div>

      ${recapHtml ? `<div class="stack-xs"><div class="studio-kicker">${bi("Last Week's League Results", "Результаты лиги за прошлую неделю")}</div><div class="recap-grid">${recapHtml}</div></div>` : ""}
    `;
  }

  // =========================================================================
  // MODULE 3: NEXT MATCH & REMATCH WAR ROOM
  // =========================================================================
  function renderWarroom() {
    const fixtures = DATA.upcoming_fixtures || [];
    const fix = fixtures.find(f => f.id === state.selectedFixtureId) || fixtures[0];
    if (!fix) {
      return `${renderSubbar()}<div class="studio-card"><p class="studio-sub">${bi("No upcoming fixtures scheduled.", "Нет запланированных матчей.")}</p></div>`;
    }

    const fixPills = fixtures.map(f => {
      const badge = f.is_next ? bi("NEXT", "СЛЕД.") : f.kind === "REMATCH" ? bi("REMATCH", "РЕВАНШ") : bi("1ST LEG", "1-Я ИГРА");
      return `
        <button type="button" class="fix-pill" data-fix-id="${esc(f.id)}" aria-pressed="${String(f.id === fix.id)}">
          <div class="fix-pill-top"><span>${esc(f.opponent)}</span><span class="st-badge st-badge-muted">${esc(badge)}</span></div>
          <div class="fix-pill-meta">${esc(fmtDateShort(f.date))} · ${f.home ? bi("Home", "Дома") : bi("Away", "Гости")}</div>
        </button>`;
    }).join("");

    const phaseBtns = GAMEPLAN_PHASES.map(p =>
      `<button type="button" class="pill-btn" data-phase-id="${p.id}" aria-pressed="${String(p.id === state.selectedPhaseId)}">${esc(bi(p.en, p.ru))}</button>`
    ).join("");
    const phase = GAMEPLAN_PHASES.find(p => p.id === state.selectedPhaseId) || GAMEPLAN_PHASES[0];

    const leg1 = fix.leg1;
    const leg1Sets = (leg1?.set_scores || []).map(s => `${s[0]}–${s[1]}`).join(", ");
    const leg1Card = leg1 ? `
      <div class="callout-box is-warn stack-xs">
        <div class="studio-kicker" style="color:var(--warning)">${bi("Leg 1 Rematch Baseline", "База первого круга для реванша")} · ${esc(leg1.date)}</div>
        <div><strong>${leg1.home ? `HS11 ${leg1.won}–${leg1.lost} ${esc(fix.opponent)}` : `${esc(fix.opponent)} ${leg1.lost}–${leg1.won} HS11`}</strong> (${esc(leg1.points)} ${bi("pts", "очк.")})</div>
        <div class="studio-sub tabular-nums" style="margin:0;color:var(--fg)">${leg1Sets ? `${bi("Sets:", "Сеты:")} ${esc(leg1Sets)} · ` : ""}${bi("Rallies:", "Мячи:")} ${esc(leg1.rally_for)}–${esc(leg1.rally_against)}</div>
        ${fix.leg1_review_href ? `<div><a href="${esc(fix.leg1_review_href)}">${bi("Open Leg 1 Match Review →", "Открыть разбор 1-го матча →")}</a></div>` : ""}
      </div>` : `
      <div class="callout-box is-primary">
        <strong>${bi("First League Meeting:", "Первая встреча в сезоне:")}</strong> ${bi("No direct H2H match yet; prepare using Home/Away form and set-by-set split below.", "Очных встреч ещё не было — ориентируйтесь на баланс Дома/Гости и статистику по сетам ниже.")}
      </div>`;

    const setSplitHtml = (fix.opp_by_set || []).length ? `
      <div class="drawer-list-box">
        <div class="studio-kicker">${bi("Opponent Win Rate by Set", "Процент побед соперника по сетам")}</div>
        <div class="pill-strip">${fix.opp_by_set.map(s => `<span class="st-badge st-badge-muted">S${s.number}: ${s.wins}/${s.played} (${Math.round((s.win_ratio || 0) * 100)}%)</span>`).join("")}</div>
      </div>` : "";

    const r6 = DATA.rotations?.source?.per_rotation?.R6;
    const r1 = DATA.rotations?.source?.per_rotation?.R1;
    const r6Txt = r6 ? `${r6.receive_won}/${r6.receive_attempts} (${Math.round(r6.receive_rate * 100)}%)` : "—";
    const r1Txt = r1 ? `${r1.receive_won}/${r1.receive_attempts} (${Math.round(r1.receive_rate * 100)}%)` : "—";

    return `
      ${renderSubbar()}
      <div class="stack-xs">
        <div class="studio-kicker">${bi("Select Upcoming Fixture or Rematch", "Выберите предстоящий матч или реванш")}</div>
        <div class="pill-scroll">${fixPills}</div>
      </div>

      <div class="studio-grid-12">
        <div class="col-5 studio-card stack-sm">
          <div class="studio-card-head">
            <div>
              <div class="studio-kicker">${esc(fix.kind)} · ${fix.home ? bi("HOME", "ДОМА") : bi("AWAY", "ГОСТИ")}</div>
              <h2 class="studio-title" style="font-size:18px;margin-top:2px">${esc(fix.opponent)}</h2>
              <p class="studio-sub">${esc(fmtDateShort(fix.date))} · ${esc(fix.venue)}</p>
            </div>
            ${fix.difficulty != null ? `<span class="st-badge st-badge-primary">${Number(fix.difficulty).toFixed(2)} / 10</span>` : ""}
          </div>

          <div class="drawer-list-box">
            <div class="drawer-row"><span>${bi("Opponent Home / Away", "Соперник Дома / Гости")}</span><strong class="tabular-nums">H ${esc(fix.opp_home)} · A ${esc(fix.opp_away)}</strong></div>
            <div class="drawer-row"><span>${bi("Season Rally Totals", "Мячи в сезоне")}</span><strong class="tabular-nums">${esc(fix.opp_rally_for)}–${esc(fix.opp_rally_against)}</strong></div>
            <div class="drawer-row"><span>${bi("Recent 5 Form", "Последние 5 игр")}</span><strong class="tabular-nums">${esc((fix.opp_form || []).join("") || "—")}</strong></div>
          </div>

          ${leg1Card}
          ${setSplitHtml}
        </div>

        <div class="col-7 stack-md">
          <div class="studio-card stack-sm">
            <div class="studio-card-head">
              <h3 class="studio-title">${bi("6-Phase Tactical Plan & Captain Triggers", "План на 6 фаз игры и триггеры капитана")}</h3>
            </div>
            <div class="pill-strip">${phaseBtns}</div>
            <div class="callout-box stack-xs">
              <div><span class="studio-kicker">${bi("Court Rule", "Правило на площадке")}</span><div style="margin-top:4px">${esc(bi(phase.ruleEn, phase.ruleRu))}</div></div>
              <div class="callout-box is-warn" style="padding:10px 12px"><strong>${bi("Captain Trigger:", "Триггер капитана:")}</strong> ${esc(bi(phase.triggerEn, phase.triggerRu))}</div>
              <div class="studio-sub" style="margin:0"><strong>${bi("Practice Drill:", "Упражнение:")}</strong> ${esc(bi(phase.drillEn, phase.drillRu))}</div>
            </div>
          </div>

          <div class="studio-card stack-sm">
            <div class="studio-card-head">
              <h3 class="studio-title">${bi("Coin-Toss Advisor: Receive (R6) vs Serve (R1)", "Выбор жребия: Приём (№6) или Подача (№1)")}</h3>
              <span class="st-badge st-badge-win">${bi("Recommend: Receive (R6)", "Рекомендация: Приём (№6)")}</span>
            </div>
            <div class="studio-grid-12">
              <div class="col-6 callout-box is-win">
                <strong>${bi("Receive First (R6)", "Приём первым (№6)")}</strong>
                <p class="studio-sub" style="margin:4px 0 0;color:var(--fg)">${bi(`Verified R6 side-out: ${r6Txt}. Setter starts right-front (Zone 2) with zero penetration run.`, `Съём в №6: ${r6Txt}. Связующий сразу у сетки в зоне 2.`)}</p>
              </div>
              <div class="col-6 callout-box">
                <strong>${bi("Serve First (R1)", "Подача первым (№1)")}</strong>
                <p class="studio-sub" style="margin:4px 0 0;color:var(--fg)">${bi(`Verified R1 side-out: ${r1Txt}. Harder penetration lane when receiving next.`, `Съём в №1: ${r1Txt}. Более сложный выход связующего из 1-й зоны.`)}</p>
              </div>
            </div>
          </div>
        </div>
      </div>`;
  }

  // =========================================================================
  // MODULE 4: INTERACTIVE R1–R6 COURT & ROTATION LAB
  // =========================================================================
  function renderCourt() {
    const formations = DATA.rotations?.formations || {};
    const f = formations[state.selectedRot] || formations.R1;
    const nodes = f ? (state.courtMode === "receive" ? f.receive : f.serve) : [];
    const rotBtns = ["R1", "R2", "R3", "R4", "R5", "R6"].map(r =>
      `<button type="button" class="pill-btn" data-rot="${r}" aria-pressed="${String(state.selectedRot === r)}">${r}</button>`
    ).join("");

    const sx = x => 20 + (x / 100) * 280;
    const sy = y => 24 + (y / 100) * 260;

    const svgNodes = nodes.map(p => {
      const cx = sx(p.x).toFixed(1);
      const cy = sy(p.y).toFixed(1);
      const isS = p.r === "S";
      const isL = p.r === "L";
      const fill = isS ? "var(--primary)" : isL ? "var(--success)" : "var(--card)";
      const stroke = isS ? "var(--primary)" : isL ? "var(--success)" : "var(--fg)";
      const textFill = (isS || isL) ? "var(--primary-fg)" : "var(--fg)";
      return `<g><circle cx="${cx}" cy="${cy}" r="18" fill="${fill}" stroke="${stroke}" stroke-width="2"/><text x="${cx}" y="${(parseFloat(cy) + 4).toFixed(1)}" text-anchor="middle" fill="${textFill}" font-weight="800">${esc(p.r)}</text></g>`;
    }).join("");

    const src = DATA.rotations?.source;
    const rates = src?.per_rotation || {};
    const barsHtml = ["R1", "R2", "R3", "R4", "R5", "R6"].map(rk => {
      const v = rates[rk];
      const soPct = v ? Math.round((v.receive_rate || 0) * 100) : 0;
      const bpPct = v ? Math.round((v.serve_rate || 0) * 100) : 0;
      const soStr = v ? `${v.receive_won}/${v.receive_attempts} (${soPct}%)` : "—";
      const bpStr = v ? `${v.serve_won}/${v.serve_attempts} (${bpPct}%)` : "—";
      return `
        <button type="button" class="rot-bar-btn" data-rot="${rk}" aria-pressed="${String(state.selectedRot === rk)}">
          <div class="rot-bar-head">
            <strong>${rk}${rk === "R6" ? " · " + bi("Receive start", "Старт приём") : rk === "R1" ? " · " + bi("Serve start", "Старт подача") : ""}</strong>
            <span class="tabular-nums studio-sub" style="margin:0">SO ${esc(soStr)} · BP ${esc(bpStr)}</span>
          </div>
          <div class="rot-meters">
            <div class="meter-track"><div class="meter-fill-so" style="width:${soPct}%"></div></div>
            <div class="meter-track"><div class="meter-fill-bp" style="width:${bpPct}%"></div></div>
          </div>
        </button>`;
    }).join("");

    const note = ROT_NOTES[state.selectedRot] || { en: "", ru: "" };
    const withheld = (DATA.rotations?.withheld_match_ids || []).join(", ");

    return `
      ${renderSubbar()}
      <div class="studio-grid-12">
        <div class="col-6 studio-card stack-sm">
          <div class="studio-card-head">
            <h2 class="studio-title">${bi("HS11 Half-Court Formation", "Расстановка на площадке")} · ${esc(state.selectedRot)}</h2>
            <div class="seg-group">
              <button type="button" class="seg-btn" data-cmode="receive" aria-pressed="${String(state.courtMode === "receive")}">${bi("Receive", "Приём")}</button>
              <button type="button" class="seg-btn" data-cmode="serve" aria-pressed="${String(state.courtMode === "serve")}">${bi("Serve", "Подача")}</button>
            </div>
          </div>
          <div class="pill-strip">${rotBtns}</div>
          <div class="court-svg-wrap">
            <svg viewBox="0 0 320 336" class="court-svg" role="img" aria-label="Volleyball half-court formation">
              <line x1="16" y1="24" x2="304" y2="24" stroke="var(--primary)" stroke-width="4" />
              <text x="160" y="15" text-anchor="middle" fill="var(--muted)" font-weight="700">NET / СЕТКА</text>
              <rect x="20" y="24" width="280" height="260" fill="var(--content)" stroke="var(--border)" stroke-width="2" />
              <line x1="20" y1="110" x2="300" y2="110" stroke="var(--muted)" stroke-width="1.5" stroke-dasharray="5 4" />
              ${svgNodes}
            </svg>
          </div>
          <div class="callout-box"><strong>${esc(state.selectedRot)}:</strong> ${esc(bi(note.en, note.ru))}</div>
        </div>

        <div class="col-6 studio-card stack-sm">
          <div>
            <h3 class="studio-title">${bi("Side-Out vs Break-Point by Rotation", "Съём и брейки по расстановкам")}${src ? ` (${esc(src.match_id)})` : ""}</h3>
            <p class="studio-sub">${bi("Blue = Side-out (Receive) · Amber = Break-point (Serve). Click any row to preview its court formation.", "Синий = съём на приёме · Оранжевый = брейк на подаче. Нажмите строку.")}</p>
          </div>
          <div class="stack-xs">${barsHtml}</div>
          ${withheld ? `<p class="studio-sub">${bi(`Restricted matches withheld from rotation rates: ${withheld}.`, `Матчи с ограниченной выборкой исключены из расчёта: ${withheld}.`)}</p>` : ""}
        </div>
      </div>`;
  }

  // =========================================================================
  // MODULE 5: MATCH MOMENTUM STUDIO & TURNING-POINT PINS
  // =========================================================================
  function renderMomentum() {
    const matches = DATA.matches || [];
    const m = matches.find(x => x.match_id === state.momMatchId) || matches[0];
    if (!m) {
      return `${renderSubbar()}<div class="studio-card"><p class="studio-sub">${bi("No match reviews available.", "Нет доступных разборов матчей.")}</p></div>`;
    }

    const matchPills = matches.map(x =>
      `<button type="button" class="pill-btn" data-mom-match="${esc(x.match_id)}" aria-pressed="${String(x.match_id === m.match_id)}">${esc(x.date)} · ${esc(x.opponent)} (${x.score[0]}–${x.score[1]})</button>`
    ).join("");

    const sets = m.sets || [];
    const sObj = sets[state.momSetIdx] || sets[0];
    let chartHtml = `<p class="studio-sub">${bi("No rally timeline exported for this match.", "Для этого матча нет поминутной ленты розыгрышей.")}</p>`;
    let pinHtml = "";

    if (sObj && sObj.diffs && sObj.diffs.length > 1) {
      const diffs = sObj.diffs;
      const maxAbs = Math.max(8, ...diffs.map(Math.abs));
      const W = 640, H = 220, padL = 38, padR = 16, padT = 18, padB = 28;
      const cw = W - padL - padR, ch = H - padT - padB;
      const midY = padT + ch / 2;
      const xOf = i => padL + (i / Math.max(1, diffs.length - 1)) * cw;
      const yOf = d => midY - (d / maxAbs) * (ch / 2);

      const pts = diffs.map((d, i) => `${xOf(i).toFixed(1)},${yOf(d).toFixed(1)}`).join(" ");
      const areaPts = `${padL},${midY} ${pts} ${xOf(diffs.length - 1).toFixed(1)},${midY}`;
      const strokeVar = sObj.source === "scorecard" ? "var(--warning)" : "var(--chart-1)";

      const pins = sObj.pins || [];
      const pinsSvg = pins.map((pin, idx) => {
        const i = Math.min(diffs.length - 1, pin.rally);
        const px = xOf(i).toFixed(1), py = yOf(diffs[i]).toFixed(1);
        const selected = idx === state.momPinIdx;
        return `
          <g data-mom-pin="${idx}" style="cursor:pointer">
            <circle cx="${px}" cy="${py}" r="${selected ? 9 : 7}" fill="var(--warning)" stroke="var(--card)" stroke-width="2" />
            <text x="${px}" y="${Math.max(14, parseFloat(py) - 11).toFixed(1)}" text-anchor="middle" fill="var(--warning)" font-weight="800">R${pin.rally}</text>
          </g>`;
      }).join("");

      chartHtml = `
        <div class="mom-svg-wrap">
          <svg viewBox="0 0 ${W} ${H}" class="mom-svg" role="img" aria-label="Score differential progression">
            <line x1="${padL}" y1="${midY}" x2="${W - padR}" y2="${midY}" stroke="var(--muted)" stroke-dasharray="4 3" />
            <text x="6" y="${padT + 8}" fill="var(--success)" font-weight="700">+${maxAbs}</text>
            <text x="6" y="${midY + 4}" fill="var(--muted)">0</text>
            <text x="6" y="${H - padB}" fill="var(--error)" font-weight="700">-${maxAbs}</text>
            <polygon points="${areaPts}" fill="${strokeVar}" fill-opacity="0.14" />
            <polyline fill="none" stroke="${strokeVar}" stroke-width="2.5" stroke-linejoin="round" points="${pts}" />
            ${pinsSvg}
            <text x="${W / 2}" y="${H - 6}" text-anchor="middle" fill="var(--muted)">${sObj.source === "scorecard" ? bi("Scorecard Board Events (Fallback Trace)", "События табло (резервная лента)") : bi("Validated Video Rally Index", "Проверенные розыгрыши по видео")}</text>
          </svg>
        </div>`;

      const activePin = pins[state.momPinIdx] || pins[0];
      if (activePin) {
        pinHtml = `
          <div class="callout-box is-warn stack-xs">
            <div class="drawer-row" style="border:0;padding:0">
              <strong style="color:var(--warning)">${bi("Turning Point", "Ключевой эпизод")} · Set ${activePin.set} R${activePin.rally} (${esc(activePin.category)})</strong>
              <span class="st-badge st-badge-muted">${esc(activePin.confidence)}</span>
            </div>
            <div>${esc(activePin.finding)}</div>
            ${activePin.recommendation ? `<div class="studio-sub" style="margin:0;color:var(--fg)"><strong>${bi("Coaching:", "Рекомендация:")}</strong> ${esc(activePin.recommendation)}</div>` : ""}
          </div>`;
      }
    }

    const setBtns = sets.map((s, idx) => {
      const scLbl = s.score ? `${s.score[0]}–${s.score[1]}` : "";
      const tag = s.source === "scorecard" ? ` (${bi("board", "табло")})` : "";
      return `<button type="button" class="pill-btn" data-mom-set="${idx}" aria-pressed="${String(idx === state.momSetIdx)}">S${s.set} ${scLbl}${tag}</button>`;
    }).join("");

    // Detect rematch pairs against same opponent
    const sameOpp = matches.filter(x => x.opponent === m.opponent && x.rally_for != null && x.rally_against != null);
    let swingCard = "";
    if (sameOpp.length >= 2) {
      const older = sameOpp[sameOpp.length - 1];
      const newer = sameOpp[0];
      const dOld = older.rally_for - older.rally_against;
      const dNew = newer.rally_for - newer.rally_against;
      const swing = dNew - dOld;
      swingCard = `
        <div class="studio-card stack-xs">
          <div class="studio-kicker">${bi("Rematch Swing vs", "Сравнение матчей против")} ${esc(m.opponent)}</div>
          <div class="drawer-list-box" style="padding:10px 12px">
            <div class="drawer-row"><span>${esc(older.date)} (${older.score[0]}–${older.score[1]})</span><strong class="tabular-nums">${older.rally_for}–${older.rally_against} (${dOld >= 0 ? "+" + dOld : dOld})</strong></div>
            <div class="drawer-row"><span>${esc(newer.date)} (${newer.score[0]}–${newer.score[1]})</span><strong class="tabular-nums">${newer.rally_for}–${newer.rally_against} (${dNew >= 0 ? "+" + dNew : dNew})</strong></div>
            <div class="drawer-row"><span>${bi("Net Rally Swing", "Прогресс")}</span><strong style="color:${swing >= 0 ? "var(--success)" : "var(--error)"}">${swing >= 0 ? "+" + swing : swing}</strong></div>
          </div>
        </div>`;
    }

    const sb = DATA.season_benchmarks;
    const fmtRate = r => r && r.attempts ? `<strong>${(r.rate * 100).toFixed(1)}%</strong><span>${r.won}/${r.attempts}</span>` : "<strong>—</strong>";
    const benchHtml = sb ? `
      <div class="studio-card stack-sm">
        <div class="studio-kicker">${bi("Season Eligible Benchmarks", "Эталоны сезона (полные матчи)")}</div>
        <div class="bench-grid">
          <div class="bench-tile"><span>Side-out</span>${fmtRate(sb.sideout)}</div>
          <div class="bench-tile"><span>Break-point</span>${fmtRate(sb.breakpoint)}</div>
          <div class="bench-tile"><span>Late 16+</span>${fmtRate(sb.late)}</div>
          <div class="bench-tile"><span>Close Late</span>${fmtRate(sb.close_late)}</div>
        </div>
        <p class="studio-sub" style="margin:0">${bi("Included:", "Включены:")} ${esc((sb.contributing_match_ids || []).join(", "))}. ${bi("Excluded:", "Исключены:")} ${esc((sb.excluded_match_ids || []).join(", "))}.</p>
      </div>` : "";

    return `
      ${renderSubbar()}
      <div class="pill-scroll">${matchPills}</div>
      <div class="studio-grid-12">
        <div class="col-8 studio-card stack-sm">
          <div class="studio-card-head">
            <div>
              <h2 class="studio-title">${m.home ? `HS11 ${m.score[0]}–${m.score[1]} ${esc(m.opponent)}` : `${esc(m.opponent)} ${m.score[1]}–${m.score[0]} HS11`}</h2>
              <p class="studio-sub tabular-nums">${esc(m.date)} · ${esc(m.logged)}/${esc(m.expected)} ${bi("rallies", "розыгрышей")} · ${m.restricted ? bi("Restricted sample", "Ограниченная выборка") : bi("Performance eligible", "Полный расчёт")}</p>
            </div>
            <a class="studio-pill" href="${esc(m.report_href)}">${bi("Full Match Review →", "Полный разбор →")}</a>
          </div>
          <div class="pill-strip">${setBtns}</div>
          ${chartHtml}
          ${pinHtml}
        </div>
        <div class="col-4 stack-md">
          ${swingCard}
          ${benchHtml}
        </div>
      </div>`;
  }

  // =========================================================================
  // MODULE 6: FILTERABLE SQUAD TABLE + SIDE-PANEL DOSSIERS
  // =========================================================================
  function latestSkillSummary(player, skillKey) {
    const parts = [];
    for (const m of player.matches || []) {
      const sk = m.skills?.[skillKey];
      if (!sk) continue;
      const o = sk.outcomes || {};
      const keyStat = o.kill ? `${o.kill}k` : o.positive ? `${o.positive}pos` : o.playable ? `${o.playable}pl` : o.controlled ? `${o.controlled}ctrl` : "";
      const denom = sk.eligible != null ? sk.eligible : sk.observed;
      parts.push(`${denom}${keyStat ? " (" + keyStat + ")" : ""} [${m.match_id.slice(-3)}]`);
    }
    return parts.length ? parts.join(" · ") : "—";
  }

  function renderSquad() {
    const roles = ["All", "Setter", "Libero", "Opposite", "Outside", "Middle"];
    const q = state.squadSearch.trim().toLowerCase();
    const filtered = (DATA.players || []).filter(p => {
      if (state.squadRole !== "All" && p.role !== state.squadRole) return false;
      if (!q) return true;
      const hay = `#${p.number} ${p.role} ${roleLabel(p.role)}`.toLowerCase();
      return hay.includes(q);
    });

    const rolePills = roles.map(r =>
      `<button type="button" class="pill-btn" data-role="${r}" aria-pressed="${String(state.squadRole === r)}">${esc(roleLabel(r))}</button>`
    ).join("");

    const rowsHtml = filtered.map(p => {
      const ocMatch = (p.matches || []).find(m => m.on_court);
      const ocStr = ocMatch ? `${ocMatch.on_court.points_for}–${ocMatch.on_court.points_against}/${ocMatch.on_court.rallies}` : "—";
      return `
        <tr data-pnum="${p.number}">
          <td><strong>#${p.number}</strong></td>
          <td>${esc(roleLabel(p.role))}</td>
          <td class="tabular-nums">${esc(ocStr)}</td>
          <td class="tabular-nums">${esc(latestSkillSummary(p, "serve"))}</td>
          <td class="tabular-nums">${esc(latestSkillSummary(p, "reception"))}</td>
          <td class="tabular-nums">${esc(latestSkillSummary(p, "attack"))}</td>
          <td class="num" style="color:var(--primary);font-weight:700">${bi("Dossier →", "Карточка →")}</td>
        </tr>`;
    }).join("");

    return `
      ${renderSubbar()}
      <div class="studio-card-flush">
        <div class="studio-card-head studio-card-head-pad">
          <div>
            <h2 class="studio-title">${bi("Privacy-Safe HS11 Squad Explorer · Shirt Numbers Only", "Состав HS11 · По номерам (без имён)")}</h2>
            <p class="studio-sub">${bi("Filter by role and click any row to inspect per-match skill counts in the side panel.", "Фильтруйте по амплуа и нажмите строку для подробной карточки игрока.")}</p>
          </div>
          <input id="squad-search" class="squad-search" type="search" value="${esc(state.squadSearch)}" placeholder="${esc(bi("Filter # or role...", "Поиск # или амплуа..."))}">
        </div>
        <div style="padding:10px 18px;border-bottom:1px solid var(--border);background:var(--content)" class="pill-strip">${rolePills}</div>
        <div class="studio-table-wrap">
          <table class="studio-table">
            <thead>
              <tr>
                <th>#</th>
                <th>${bi("Role", "Амплуа")}</th>
                <th>${bi("On-Court", "Баланс")}</th>
                <th>${bi("Serve", "Подача")}</th>
                <th>${bi("Receive", "Приём")}</th>
                <th>${bi("Attack", "Атака")}</th>
                <th class="num">${bi("Details", "Детали")}</th>
              </tr>
            </thead>
            <tbody>${rowsHtml || `<tr><td colspan="7" class="studio-sub">${bi("No matching players.", "Игроки не найдены.")}</td></tr>`}</tbody>
          </table>
        </div>
      </div>`;
  }

  // =========================================================================
  // MAIN RENDER & EVENT WIRING
  // =========================================================================
  function render() {
    if (state.mode === "locker") {
      root.innerHTML = renderLockerRoom();
    } else if (state.tab === "warroom") {
      root.innerHTML = renderWarroom();
    } else if (state.tab === "court") {
      root.innerHTML = renderCourt();
    } else if (state.tab === "momentum") {
      root.innerHTML = renderMomentum();
    } else if (state.tab === "squad") {
      root.innerHTML = renderSquad();
    } else {
      root.innerHTML = renderHub();
    }

    // Wire subbar
    root.querySelectorAll("[data-st-tab]").forEach(b => b.addEventListener("click", () => {
      state.mode = "analyst";
      state.tab = b.dataset.stTab;
      setHash(state.tab);
      render();
    }));
    root.querySelectorAll("[data-st-mode]").forEach(b => b.addEventListener("click", () => {
      state.mode = b.dataset.stMode;
      setHash(state.mode === "locker" ? "locker" : state.tab);
      render();
    }));

    // Wire Hub
    root.querySelectorAll("[data-sort]").forEach(b => b.addEventListener("click", () => {
      state.standingsSort = b.dataset.sort;
      render();
    }));
    root.querySelectorAll("[data-sim-idx]").forEach(b => b.addEventListener("click", () => {
      const idx = b.dataset.simIdx;
      const sc = b.dataset.simSc;
      state.simScores[idx] = state.simScores[idx] === sc ? null : sc;
      render();
    }));
    D.getElementById("sim-reset")?.addEventListener("click", () => {
      state.simScores = {};
      render();
    });
    root.querySelectorAll("tr[data-team]").forEach(tr => tr.addEventListener("click", () => openTeamDrawer(tr.dataset.team)));

    // Wire War Room
    root.querySelectorAll("[data-fix-id]").forEach(b => b.addEventListener("click", () => {
      state.selectedFixtureId = b.dataset.fixId;
      render();
    }));
    root.querySelectorAll("[data-phase-id]").forEach(b => b.addEventListener("click", () => {
      state.selectedPhaseId = b.dataset.phaseId;
      render();
    }));

    // Wire Court
    root.querySelectorAll("[data-rot]").forEach(b => b.addEventListener("click", () => {
      state.selectedRot = b.dataset.rot;
      render();
    }));
    root.querySelectorAll("[data-cmode]").forEach(b => b.addEventListener("click", () => {
      state.courtMode = b.dataset.cmode;
      render();
    }));

    // Wire Momentum
    root.querySelectorAll("[data-mom-match]").forEach(b => b.addEventListener("click", () => {
      state.momMatchId = b.dataset.momMatch;
      state.momSetIdx = 0;
      state.momPinIdx = 0;
      render();
    }));
    root.querySelectorAll("[data-mom-set]").forEach(b => b.addEventListener("click", () => {
      state.momSetIdx = parseInt(b.dataset.momSet, 10);
      state.momPinIdx = 0;
      render();
    }));
    root.querySelectorAll("[data-mom-pin]").forEach(g => bBindPin(g));

    // Wire Squad
    root.querySelectorAll("[data-role]").forEach(b => b.addEventListener("click", () => {
      state.squadRole = b.dataset.role;
      render();
    }));
    const searchInput = D.getElementById("squad-search");
    if (searchInput) {
      searchInput.addEventListener("input", e => {
        const pos = e.target.selectionStart;
        state.squadSearch = e.target.value;
        render();
        const nextInput = D.getElementById("squad-search");
        if (nextInput) {
          nextInput.focus();
          try { nextInput.setSelectionRange(pos, pos); } catch (err) {}
        }
      });
    }
    root.querySelectorAll("tr[data-pnum]").forEach(tr => tr.addEventListener("click", () => {
      openPlayerDrawer(parseInt(tr.dataset.pnum, 10));
    }));
  }

  function bBindPin(g) {
    g.addEventListener("click", () => {
      state.momPinIdx = parseInt(g.dataset.momPin, 10);
      render();
    });
  }

  applyHash();
  syncHeaderLang(R.lang);
  render();
})();
