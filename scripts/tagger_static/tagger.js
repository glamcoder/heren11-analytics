/* HS11 local video tagger. Talks only to scripts/tagger_server.py on 127.0.0.1. */
"use strict";

const T = {
  en: {
    tagger: "tagger", compile: "Compile & validate", pickTitle: "Pick a match to tag",
    pickHint: "Only published matches are listed. Video is read from recordings/video/ on this computer and never leaves it.",
    date: "Date", opponent: "Opponent", sets: "Sets", rallies: "Rallies logged", tagged: "Tagged", video: "Video",
    noVideo: "Video file not found in recordings/video/ (matched by duration). Add it, or map it in recordings/work/<id>/tagging/videos.json.",
    replay: "Replay", autoStop: "stop at point", serveMark: "Serve", endMark: "End",
    howEnded: "How did the point end?", reception: "Reception on their serve", unsure: "Not sure (U)",
    clear: "Clear", saveNext: "Save & next ⏎", rotation: "Our rotation", lineup: "Starting six (L)",
    sub: "Substitution (B)", timeout: "Timeout (T)", keys: "Keyboard",
    kSpace: "play / pause", kR: "replay this rally", kArrows: "−2 s / +2 s (with Shift: 0.5 s)",
    kUpDown: "previous / next rally", kSE: "mark serve / end of rally at the current frame",
    kDigits: "choose how the point ended", kNumber: "then type a shirt number and press Enter, or click it",
    kTab: "switch which player the number pad fills", kQ: "cycle reception grade", kU: "mark not sure",
    kEnter: "save and go to the next rally", kLBT: "starting six, substitution, timeout", kSpeed: "slower / faster",
    set: "Set", rally: "Rally", serving: "serving", us: "us", them: "them", won: "won by",
    o_kill: "kill", o_ace: "ace", o_block: "block", o_attack_error: "attack error", o_serve_error: "serve error",
    o_reception_error: "reception error", o_ball_handling: "ball handling", o_net_fault: "net fault",
    o_line_fault: "line fault", o_rotation_fault: "rotation fault", o_other_error: "other error",
    our: "Our", their: "Their",
    f_player: "Player", f_server: "Server", f_receiver: "Receiver",
    p_serve: "Server", p_attack: "Attacker", p_block: "Blocker", p_reception: "Receiver",
    p_reception_opt: "Our player aced (optional)", p_attack_opt: "Our blocked attacker (optional)",
    g_positive: "good pass", g_difficult: "hard pass", g_error: "pass error", g_none: "not graded",
    noNumberNeeded: "No shirt number for this outcome.", typeNumber: "Typing #",
    notOnRoster: "is not on the match roster", saved: "Saved", saving: "Saving…", saveFailed: "Save failed",
    lineupTitle: "Starting six, set", zone: "zone", setter: "Setter", libero: "Libero (optional)",
    liberoFor: "replaces at first serve", firstServe: "First serve", atTime: "Taken at video time",
    cancel: "Cancel", save: "Save", subTitle: "Substitution before rally", out: "Out", in: "In",
    timeoutTitle: "Timeout before rally", needLineup: "Enter the starting six (L) to get server suggestions.",
    gap: "Missing rallies here: rotation tracking stops until the next set.",
    existing: "This rally already has {n} coded actions; saving a tag replaces them.",
    oldOutcome: "Published outcome", compiling: "Compiling…", compileOk: "Candidate is valid",
    compileBad: "Validation failed", progress: "{t} of {n} logged rallies tagged",
    needServeMark: "Mark the serve (S) to record our server.", none: "none",
    recConflict: "A pass error ends the point: choose \"Our reception error\" or \"Their ace\", or change the grade.",
  },
  ru: {
    tagger: "разметка", compile: "Собрать и проверить", pickTitle: "Выберите матч для разметки",
    pickHint: "Показаны только опубликованные матчи. Видео читается из recordings/video/ на этом компьютере и никуда не уходит.",
    date: "Дата", opponent: "Соперник", sets: "Партии", rallies: "Розыгрышей в логе", tagged: "Размечено", video: "Видео",
    noVideo: "Видео не найдено в recordings/video/ (поиск по длительности). Добавьте файл или укажите путь в recordings/work/<id>/tagging/videos.json.",
    replay: "Повтор", autoStop: "стоп на очке", serveMark: "Подача", endMark: "Конец",
    howEnded: "Чем закончилось очко?", reception: "Приём на их подаче", unsure: "Не уверен (U)",
    clear: "Очистить", saveNext: "Сохранить и далее ⏎", rotation: "Наша расстановка", lineup: "Стартовая шестёрка (L)",
    sub: "Замена (B)", timeout: "Тайм-аут (T)", keys: "Клавиатура",
    kSpace: "пуск / пауза", kR: "повтор розыгрыша", kArrows: "−2 с / +2 с (с Shift: 0,5 с)",
    kUpDown: "предыдущий / следующий розыгрыш", kSE: "отметить подачу / конец розыгрыша на текущем кадре",
    kDigits: "выбрать, чем закончилось очко", kNumber: "затем номер игрока и Enter, или клик",
    kTab: "переключить, кого заполняет цифровая панель", kQ: "оценка приёма", kU: "отметить «не уверен»",
    kEnter: "сохранить и перейти дальше", kLBT: "стартовая шестёрка, замена, тайм-аут", kSpeed: "медленнее / быстрее",
    set: "Партия", rally: "Розыгрыш", serving: "подаёт", us: "мы", them: "они", won: "очко:",
    o_kill: "атака", o_ace: "эйс", o_block: "блок", o_attack_error: "ошибка в атаке", o_serve_error: "ошибка подачи",
    o_reception_error: "ошибка приёма", o_ball_handling: "ошибка касания", o_net_fault: "касание сетки",
    o_line_fault: "заступ", o_rotation_fault: "ошибка расстановки", o_other_error: "другая ошибка",
    our: "Мы:", their: "Они:",
    f_player: "Игрок", f_server: "Подающий", f_receiver: "Принимающий",
    p_serve: "Подающий", p_attack: "Атакующий", p_block: "Блокирующий", p_reception: "Принимающий",
    p_reception_opt: "Кого «проэйсили» (необязательно)", p_attack_opt: "Кого заблокировали (необязательно)",
    g_positive: "хороший приём", g_difficult: "трудный приём", g_error: "ошибка приёма", g_none: "без оценки",
    noNumberNeeded: "Для этого исхода номер не нужен.", typeNumber: "Номер #",
    notOnRoster: "нет в заявке на матч", saved: "Сохранено", saving: "Сохранение…", saveFailed: "Ошибка сохранения",
    lineupTitle: "Стартовая шестёрка, партия", zone: "зона", setter: "Связующий", libero: "Либеро (необязательно)",
    liberoFor: "заменяет на первой подаче", firstServe: "Первая подача", atTime: "Время в видео",
    cancel: "Отмена", save: "Сохранить", subTitle: "Замена перед розыгрышем", out: "Ушёл", in: "Вошёл",
    timeoutTitle: "Тайм-аут перед розыгрышем", needLineup: "Введите стартовую шестёрку (L), чтобы видеть подающего.",
    gap: "Здесь пропущены розыгрыши: расстановка не отслеживается до конца партии.",
    existing: "У розыгрыша уже {n} размеченных действий; сохранение их заменит.",
    oldOutcome: "Опубликованный исход", compiling: "Сборка…", compileOk: "Кандидат прошёл проверку",
    compileBad: "Проверка не пройдена", progress: "Размечено {t} из {n} розыгрышей в логе",
    needServeMark: "Отметьте подачу (S), чтобы записать нашего подающего.", none: "нет",
    recConflict: "Ошибка приёма заканчивает очко: выберите «Мы: ошибка приёма» или «Они: эйс», либо смените оценку.",
  },
};

const EARNED = ["kill", "ace", "block"];
const ERRORS = ["attack_error", "serve_error", "reception_error", "ball_handling", "net_fault", "other_error", "line_fault", "rotation_fault"];
const KEYS = ["1", "2", "3", "4", "5", "6", "7", "8", "9", "0", "-"];
const GRADES = ["positive", "difficult", "error"];
const LABEL_BY_SETTER_ZONE = { 1: "R1", 6: "R2", 5: "R3", 4: "R4", 3: "R5", 2: "R6" };

let lang = localStorage.getItem("tagger.lang") || "en";
const t = (k, vars) => (T[lang][k] ?? T.en[k] ?? k).replace(/\{(\w+)\}/g, (_, v) => vars?.[v] ?? "");
const $ = (s) => document.querySelector(s);
const el = (tag, attrs = {}, ...kids) => {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "class") n.className = v;
    else if (k.startsWith("on")) n.addEventListener(k.slice(2), v);
    else if (v !== false && v != null) n.setAttribute(k, v === true ? "" : v);
  }
  for (const c of kids.flat()) if (c != null) n.append(c);
  return n;
};
const fmt = (s) => {
  if (s == null || Number.isNaN(s)) return "–";
  const m = Math.floor(s / 60), r = s - m * 60;
  return `${m}:${r.toFixed(1).padStart(4, "0")}`;
};
const key = (r) => `${r.set}:${r.rally}`;
const num = (v) => (v === "" || v == null ? null : Number(v));

const S = {
  match: null, rows: [], idx: 0, state: null, draft: null, target: "player", typed: "",
  stopAt: null, video: null, currentVideo: null,
};

/* ---------------- i18n ---------------- */
function applyLang() {
  document.documentElement.lang = lang;
  document.querySelectorAll("[data-i18n]").forEach((n) => { n.textContent = t(n.dataset.i18n); });
  $("#langBtn").textContent = lang === "en" ? "RU" : "EN";
  if (S.match) renderAll();
}

/* ---------------- API ---------------- */
async function api(path, body) {
  const res = await fetch(path, body === undefined ? {} : {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || res.statusText);
  return data;
}

// Events are sent in order through one queue so fast typing never races a save.
let queue = Promise.resolve();
let pending = 0;
function sendEvent(ev) {
  const st = $("#saveState");
  pending++;
  st.className = "save-state"; st.textContent = t("saving");
  const p = queue.then(() => api(`/api/match/${S.match.match_id}/event`, ev)).then(
    () => { if (--pending === 0 && !st.classList.contains("err")) st.textContent = t("saved"); return true; },
    (e) => { pending--; st.className = "save-state err"; st.textContent = `${t("saveFailed")}: ${e.message}`; return false; });
  queue = p;
  return p;
}

/* ---------------- picker ---------------- */
async function showPicker() {
  $("#picker").hidden = false;
  const rows = await api("/api/matches");
  const tb = $("#matchRows");
  tb.replaceChildren(...rows.map((m) => el("tr", { onclick: () => { location.search = `?m=${m.match_id}`; } },
    el("td", {}, m.date), el("td", {}, m.opponent),
    el("td", {}, m.sets.map((s) => s.join("–")).join("  ")),
    el("td", {}, `${m.logged_rallies} / ${m.expected_rallies}`),
    el("td", {}, `${m.tagged}${m.lineups ? ` · ${m.lineups} ✓6` : ""}`),
    el("td", {}, m.videos_found === m.videos ? "✓" : `${m.videos_found}/${m.videos}`))));
}

/* ---------------- rotation tracking ---------------- */
// Per set: walk logged rallies in order from the starting six. Rotate when we
// win a rally on their serve. Stops at the first gap in the rally log.
function rotationFor(set) {
  const lineup = S.state.lineups[String(set)];
  const out = {};
  if (!lineup) return out;
  let zones = lineup.zones.slice();
  const subs = Object.values(S.state.subs).filter((s) => s.set === set);
  const rows = S.rows.filter((r) => r.set === set);
  let expect = 1;
  for (const r of rows) {
    if (r.rally !== expect) break;
    for (const sb of subs.filter((x) => x.before_rally === r.rally)) {
      const i = zones.indexOf(sb.out);
      if (i >= 0) zones[i] = sb.in;
    }
    const serving = r.serving === "unknown" ? null : r.serving;
    const setterZone = zones.indexOf(lineup.setter) + 1;
    out[r.rally] = {
      zones: zones.slice(), server: serving === "us" ? zones[0] : null,
      label: setterZone ? LABEL_BY_SETTER_ZONE[setterZone] : null,
    };
    if (r.winner === "us" && r.serving === "them") zones = zones.slice(1).concat(zones[0]);
    expect = r.rally + 1;
  }
  return out;
}

/* ---------------- rally timing ---------------- */
function anchor(r) {
  for (const k of ["t_score_change", "t_end"]) if (r[k] !== "" && r[k] != null) return Number(r[k]);
  return null;
}
function window_(i) {
  const r = S.rows[i];
  const tag = S.state.rallies[key(r)];
  const a = anchor(r) ?? interpolate(i);
  if (a == null) return null;
  const prev = S.rows[i - 1];
  let start = a - 25;
  if (prev && prev.set === r.set && prev.video_id === r.video_id && prev.rally === r.rally - 1) {
    const pa = anchor(prev) ?? interpolate(i - 1);
    if (pa != null && pa < a) start = Math.max(pa + 1, a - 45);
  }
  if (tag?.t_serve != null) start = Math.min(start, tag.t_serve - 3);
  return { start: Math.max(0, start), end: a + 2 };
}
function interpolate(i) {
  const r = S.rows[i];
  let lo = i - 1, hi = i + 1;
  while (lo >= 0 && (S.rows[lo].set !== r.set || anchor(S.rows[lo]) == null)) lo--;
  while (hi < S.rows.length && (S.rows[hi].set !== r.set || anchor(S.rows[hi]) == null)) hi++;
  if (lo < 0 || hi >= S.rows.length || S.rows[lo].set !== r.set || S.rows[hi].set !== r.set) return null;
  const a = anchor(S.rows[lo]), b = anchor(S.rows[hi]);
  return a + ((b - a) * (r.rally - S.rows[lo].rally)) / (S.rows[hi].rally - S.rows[lo].rally);
}

/* ---------------- outcomes ---------------- */
function actorOf(outcome, winner) {
  if (EARNED.includes(outcome)) return winner;
  return winner === "us" ? "them" : "us";
}
function playerRole(outcome, actor) {
  if (actor === "us") {
    return { ace: "serve", serve_error: "serve", kill: "attack", block: "block", attack_error: "attack", reception_error: "reception" }[outcome] || null;
  }
  return { ace: "reception_opt", block: "attack_opt" }[outcome] || null;
}
function outcomeOptions(r) {
  const loser = r.winner === "us" ? "them" : "us";
  const list = [];
  for (const o of [...EARNED, ...ERRORS]) {
    const actor = actorOf(o, r.winner);
    if (r.serving !== "unknown") {
      if ((o === "ace" || o === "serve_error") && r.serving !== actor) continue;
      if (o === "reception_error" && r.serving === actor) continue;
    }
    list.push({ o, actor });
  }
  void loser;
  return list.map((x, i) => ({ ...x, key: KEYS[i] }));
}
function outcomeLabel(o, actor) {
  return `${actor === "us" ? t("our") : t("their")} ${t("o_" + o)}`;
}

/* ---------------- current rally ---------------- */
function cur() { return S.rows[S.idx]; }
function loadDraft() {
  const r = cur();
  const saved = S.state.rallies[key(r)];
  S.draft = saved ? JSON.parse(JSON.stringify(saved)) : {
    type: "rally", set: r.set, rally: r.rally, outcome: null, player: null, server: null,
    reception: null, t_serve: null, t_end: null, unsure: false,
  };
  const rot = rotationFor(r.set)[r.rally];
  if (!saved && rot?.server != null) S.draft.server = rot.server;
  S.typed = "";
  S.target = "player";
}
function targetsFor(r, d) {
  const list = [];
  const role = d.outcome ? playerRole(d.outcome, actorOf(d.outcome, r.winner)) : null;
  if (role && !(role === "serve")) list.push("player");
  // Our ace or serve error shows we served even when the published log doesn't know.
  const weServed = r.serving === "us" || (r.serving === "unknown" && role === "serve");
  if (weServed) list.push("server");
  if (r.serving === "them" && !(d.outcome === "ace") && !(d.outcome === "reception_error" && actorOf(d.outcome, r.winner) === "us")
      && !(d.outcome === "serve_error")) list.push("receiver");
  return list;
}
function setNumber(n) {
  const r = cur(), d = S.draft;
  const roster = S.match.roster;
  if (roster && !roster.numbers.includes(n)) {
    warn(`#${n} ${t("notOnRoster")}`); return;
  }
  const role = d.outcome ? playerRole(d.outcome, actorOf(d.outcome, r.winner)) : null;
  if (S.target === "server" || (S.target === "player" && role === "serve")) {
    d.server = n;
    if (role === "serve") d.player = n;
  } else if (S.target === "receiver") {
    d.reception = { player: n, grade: d.reception?.grade || "positive" };
  } else if (S.target === "player") {
    d.player = n;
  }
  S.typed = "";
  renderRally();
}

async function saveRally(advance = true) {
  const d = S.draft;
  if (!d.outcome) { if (advance) go(S.idx + 1); return; }
  const r = cur();
  const role = playerRole(d.outcome, actorOf(d.outcome, r.winner));
  const ev = {
    type: "rally", set: r.set, rally: r.rally, outcome: d.outcome,
    player: role ? d.player : null,
    server: r.serving === "us" || role === "serve" ? d.server : null,
    reception: r.serving === "them" && d.reception?.player != null ? d.reception : null,
    t_serve: d.t_serve, t_end: d.t_end, unsure: !!d.unsure,
  };
  if (ev.t_serve != null && ev.t_end != null && ev.t_serve > ev.t_end) ev.t_serve = null;
  if (role === "serve") ev.player = ev.server = d.server ?? d.player;
  const recEnds = (d.outcome === "reception_error" && actorOf(d.outcome, r.winner) === "us")
    || (d.outcome === "ace" && actorOf(d.outcome, r.winner) === "them");
  if (ev.reception?.grade === "error" && !recEnds) { warn(t("recConflict")); return; }
  // Optimistic: move on now; restore the previous tag if the save fails.
  const k = key(r), before = S.state.rallies[k];
  S.state.rallies[k] = ev;
  if (advance) go(S.idx + 1); else renderAll();
  if (!(await sendEvent(ev))) {
    if (before) S.state.rallies[k] = before; else delete S.state.rallies[k];
    renderList();
  }
}
async function clearRally() {
  const r = cur();
  if (S.state.rallies[key(r)] && await sendEvent({ type: "rally", set: r.set, rally: r.rally, outcome: null })) {
    delete S.state.rallies[key(r)];
  }
  loadDraft(); renderAll();
}

function go(i) {
  if (i < 0 || i >= S.rows.length) return;
  S.idx = i;
  loadDraft();
  renderAll();
  playRally();
}

/* ---------------- video ---------------- */
function ensureVideo(r) {
  const v = S.match.videos.find((x) => x.video_id === r.video_id);
  $("#noVideo").hidden = !!v?.available;
  if (!v?.available) return false;
  if (S.currentVideo !== r.video_id) {
    S.video.src = `/video/${S.match.match_id}/${encodeURIComponent(r.video_id)}`;
    S.currentVideo = r.video_id;
  }
  return true;
}
function playRally() {
  const r = cur();
  if (!ensureVideo(r)) return;
  const w = window_(S.idx);
  if (!w) return;
  S.stopAt = w.end;
  const seek = () => { S.video.currentTime = w.start; S.video.play().catch(() => {}); };
  if (S.video.readyState >= 1) seek(); else S.video.addEventListener("loadedmetadata", seek, { once: true });
}
function nudge(d) { S.video.currentTime = Math.max(0, S.video.currentTime + d); }
function setRate(m) {
  const rates = [0.25, 0.5, 0.75, 1, 1.25, 1.5, 2];
  let i = rates.indexOf(S.video.playbackRate); if (i < 0) i = 3;
  S.video.playbackRate = rates[Math.max(0, Math.min(rates.length - 1, i + m))];
  $("#rate").textContent = `${S.video.playbackRate}×`;
}

/* ---------------- render ---------------- */
function warn(msg) { const w = $("#warn"); w.hidden = !msg; w.textContent = msg || ""; }

function renderAll() {
  renderSetPanel();
  renderList();
  renderRally();
}

function renderRally() {
  const r = cur(), d = S.draft;
  const sc = (u, th) => `${u}–${th}`;
  $("#rallyTitle").replaceChildren(
    `${t("set")} ${r.set} · ${t("rally")} ${r.rally} · ${sc(r.score_us_before, r.score_them_before)} → `,
    el("span", { class: r.winner }, sc(r.score_us_after, r.score_them_after)));
  const old = r.outcome !== "unknown" ? ` · ${t("oldOutcome")}: ${outcomeLabel(r.outcome, r.actor)}` : "";
  $("#rallyMeta").textContent = `${t("serving")}: ${t(r.serving === "unknown" ? "none" : r.serving)} · ${t("won")} ${t(r.winner)}${old}`;
  $("#tServe").textContent = fmt(d.t_serve);
  $("#tEnd").textContent = fmt(d.t_end);

  const opts = outcomeOptions(r);
  $("#outcomes").replaceChildren(...opts.map((x) => el("button", {
    class: `btn outcome ${x.actor}${d.outcome === x.o ? " on" : ""}`,
    onclick: () => chooseOutcome(x.o),
  }, el("span", { class: "kbd" }, x.key), outcomeLabel(x.o, x.actor))));

  const targets = targetsFor(r, d);
  if (!targets.includes(S.target)) S.target = targets[0] || "player";
  const role = d.outcome ? playerRole(d.outcome, actorOf(d.outcome, r.winner)) : null;
  const tl = {
    player: role ? t("p_" + role) : t("f_player"), server: t("f_server"), receiver: t("f_receiver"),
  };
  const tv = { player: d.player, server: d.server, receiver: d.reception?.player };
  $("#targets").replaceChildren(...targets.map((k) => el("button", {
    class: `btn target${S.target === k ? " on" : ""}`, onclick: () => { S.target = k; renderRally(); },
  }, `${tl[k]}: `, el("b", {}, tv[k] != null ? `#${tv[k]}` : "–"))));

  const rot = rotationFor(r.set)[r.rally];
  const onCourt = new Set(rot?.zones || []);
  const roster = S.match.roster;
  const numbers = roster ? roster.numbers : [...onCourt];
  const liberos = new Set(roster?.liberos || []);
  $("#numpad").replaceChildren(...numbers.map((n) => el("button", {
    class: `btn num${liberos.has(n) ? " libero" : ""}${onCourt.has(n) ? " oncourt" : ""}${tv[S.target] === n ? " on" : ""}`,
    onclick: () => setNumber(n),
  }, String(n))));
  let hint = "";
  if (S.typed) hint = `${t("typeNumber")}${S.typed}`;
  else if (!targets.length && d.outcome) hint = t("noNumberNeeded");
  else if (r.serving === "us" && d.server != null && d.t_serve == null && !["ace", "serve_error"].includes(d.outcome)) hint = t("needServeMark");
  else if (!S.state.lineups[String(r.set)]) hint = t("needLineup");
  $("#numHint").textContent = hint;

  $("#receptionStep").hidden = r.serving !== "them";
  const g = d.reception?.grade || null;
  $("#grades").replaceChildren(...[...GRADES, null].map((x) => el("button", {
    class: `btn${g === x ? " on" : ""}`,
    onclick: () => {
      if (x == null) d.reception = null;
      else d.reception = { player: d.reception?.player ?? null, grade: x };
      S.target = "receiver"; renderRally();
    },
  }, t("g_" + (x || "none")))));
  $("#unsure").checked = !!d.unsure;

  const n = S.match.existing_actions[key(r)];
  warn(n && !S.state.rallies[key(r)] ? t("existing", { n }) : "");
  $("#rallyList .cur")?.classList.remove("cur");
  const li = $(`#rallyList li[data-i="${S.idx}"]`);
  if (li) { li.classList.add("cur"); li.scrollIntoView({ block: "nearest" }); }
  renderCourt(rot);
}

function chooseOutcome(o) {
  const d = S.draft;
  d.outcome = o;
  if (d.t_end == null && S.video.currentTime) markEnd(d, S.video.currentTime);
  const r = cur();
  if (playerRole(o, actorOf(o, r.winner)) === "serve") S.target = "server";
  else S.target = "player";
  renderRally();
}
const round = (x) => Math.round(x * 100) / 100;
// An end mark before the serve mark means the serve mark is stale (e.g. after a replay): drop it.
function markServe(d, time) {
  d.t_serve = round(time);
  if (d.t_end != null && d.t_end < d.t_serve) d.t_end = null;
}
function markEnd(d, time) {
  d.t_end = round(time);
  if (d.t_serve != null && d.t_serve > d.t_end) d.t_serve = null;
}

function renderCourt(rot) {
  const z = rot?.zones;
  const order = [4, 3, 2, 5, 6, 1];
  $("#court").replaceChildren(...order.map((zone) => el("div", { class: zone === 1 && rot?.server ? "srv" : "" },
    el("small", {}, String(zone)), z ? String(z[zone - 1]) : "·")));
  $("#rotLabel").textContent = rot?.label || "";
}

function renderSetPanel() {
  const r = cur();
  const nsets = S.match.sets.length;
  $("#setTabs").replaceChildren(...Array.from({ length: nsets }, (_, i) => i + 1).map((s) => el("button", {
    class: `btn${s === r.set ? " on" : ""}`,
    onclick: () => { const i = S.rows.findIndex((x) => x.set === s); if (i >= 0) go(i); },
  }, `${s}: ${S.match.sets[s - 1].join("–")}`)));
  const chips = [];
  for (const sb of Object.values(S.state.subs).filter((x) => x.set === r.set).sort((a, b) => a.before_rally - b.before_rally)) {
    chips.push(el("span", { class: "chip" }, `⇄ R${sb.before_rally}: #${sb.out} → #${sb.in}`,
      el("button", { onclick: () => removeEvent(sb.id, "subs") }, "×")));
  }
  for (const to of Object.values(S.state.timeouts).filter((x) => x.set === r.set).sort((a, b) => a.before_rally - b.before_rally)) {
    chips.push(el("span", { class: "chip" }, `⏸ R${to.before_rally}: ${t(to.team)}`,
      el("button", { onclick: () => removeEvent(to.id, "timeouts") }, "×")));
  }
  $("#setEvents").replaceChildren(...chips);
}

function renderList() {
  const total = S.rows.length;
  const done = S.rows.filter((r) => S.state.rallies[key(r)]).length;
  $("#progressBar").style.width = `${(100 * done) / Math.max(1, total)}%`;
  $("#progressText").textContent = t("progress", { t: done, n: total });
  const items = S.rows.map((r, i) => {
    const tag = S.state.rallies[key(r)];
    const prev = S.rows[i - 1];
    const gap = prev && prev.set === r.set && prev.rally !== r.rally - 1;
    const dot = tag ? (tag.unsure ? "dot unsure" : "dot done") : r.outcome !== "unknown" ? "dot old" : "dot";
    const what = tag ? `${outcomeLabel(tag.outcome, actorOf(tag.outcome, r.winner))}${tag.player != null ? ` #${tag.player}` : ""}` : "";
    return el("li", { "data-i": i, class: `${i === S.idx ? "cur" : ""}${gap ? " gap" : ""}`, title: gap ? t("gap") : "", onclick: () => go(i) },
      el("span", { class: "muted" }, `${r.set}.${r.rally}`),
      el("span", { class: `w-${r.winner}` }, `${r.score_us_after}–${r.score_them_after}`),
      el("span", { class: "small" }, what), el("span", { class: dot }));
  });
  $("#rallyList").replaceChildren(...items);
}

/* ---------------- dialogs ---------------- */
function dialog(title, body, onSave) {
  const dlg = $("#dlg"), form = $("#dlgForm");
  form.replaceChildren(el("h2", {}, title), ...body,
    el("div", { class: "actions" },
      el("button", { class: "btn", value: "cancel", formnovalidate: true }, t("cancel")),
      el("button", { class: "btn primary", value: "save" }, t("save"))));
  dlg.onclose = async () => { if (dlg.returnValue === "save") await onSave(new FormData(form)); renderAll(); };
  dlg.returnValue = "";  // Escape keeps the previous value; never let it count as Save
  dlg.showModal();
}
function shirtInput(name, value, required = true) {
  const roster = S.match.roster;
  if (roster) {
    return el("select", { name, required },
      el("option", { value: "" }, "–"),
      ...roster.numbers.map((n) => el("option", { value: n, selected: n === value }, `#${n}${roster.liberos.includes(n) ? " L" : ""}`)));
  }
  return el("input", { type: "number", name, min: 0, max: 999, value: value ?? "", required });
}

function lineupDialog() {
  const r = cur();
  const old = S.state.lineups[String(r.set)];
  const first = S.rows.find((x) => x.set === r.set && x.rally === 1);
  const now = round(S.video.currentTime || 0);
  const zoneCell = (z) => el("label", {}, `${t("zone")} ${z}`, shirtInput(`z${z}`, old?.zones[z - 1]));
  dialog(`${t("lineupTitle")} ${r.set}`, [
    el("div", { class: "zones" }, ...[4, 3, 2, 5, 6, 1].map(zoneCell)),
    el("div", { class: "row" }, `${t("setter")}:`, shirtInput("setter", old?.setter)),
    el("div", { class: "row" }, `${t("libero")}:`, shirtInput("libero", old?.libero, false),
      t("liberoFor"), shirtInput("libero_for", old?.libero_for, false)),
    el("div", { class: "row" }, `${t("firstServe")}:`,
      el("select", { name: "first_server" }, ...["us", "them"].map((s) => el("option", {
        value: s, selected: (old?.first_server || (first?.serving !== "unknown" ? first?.serving : "us")) === s,
      }, t(s))))),
    el("div", { class: "row muted small" }, `${t("atTime")}: ${fmt(old?.time ?? now)} (${r.video_id})`),
  ], async (f) => {
    const zones = [1, 2, 3, 4, 5, 6].map((z) => num(f.get(`z${z}`)));
    const ev = {
      type: "lineup", set: r.set, zones, setter: num(f.get("setter")),
      libero: num(f.get("libero")), libero_for: num(f.get("libero_for")),
      first_server: f.get("first_server"), video_id: r.video_id, time: old?.time ?? now,
    };
    if (ev.libero == null) ev.libero_for = null;
    if (await sendEvent(ev)) { S.state.lineups[String(r.set)] = ev; loadDraft(); }
  });
}
function subDialog() {
  const r = cur();
  dialog(`${t("subTitle")} ${r.set}.${r.rally}`, [
    el("div", { class: "row" }, `${t("out")}:`, shirtInput("out"), `${t("in")}:`, shirtInput("in")),
  ], async (f) => {
    const ev = { type: "sub", id: `sub-${Date.now()}`, set: r.set, before_rally: r.rally, out: num(f.get("out")), in: num(f.get("in")) };
    if (await sendEvent(ev)) { S.state.subs[ev.id] = ev; loadDraft(); }
  });
}
function timeoutDialog() {
  const r = cur();
  dialog(`${t("timeoutTitle")} ${r.set}.${r.rally}`, [
    el("div", { class: "row" }, el("select", { name: "team" }, ...["us", "them"].map((s) => el("option", { value: s }, t(s))))),
  ], async (f) => {
    const ev = { type: "timeout", id: `to-${Date.now()}`, set: r.set, before_rally: r.rally, team: f.get("team") };
    if (await sendEvent(ev)) S.state.timeouts[ev.id] = ev;
  });
}
async function removeEvent(id, bucket) {
  if (await sendEvent({ type: "remove", id })) { delete S.state[bucket][id]; loadDraft(); renderAll(); }
}

async function compileNow() {
  const btn = $("#compileBtn");
  if (btn.disabled) return;
  btn.disabled = true;
  try { await compileOnce(); } finally { btn.disabled = false; }
}
async function compileOnce() {
  const st = $("#saveState");
  st.textContent = t("compiling");
  await queue;  // compile only after every queued save has reached the log
  try {
    const res = await api(`/api/match/${S.match.match_id}/compile`, {});
    st.textContent = res.valid ? t("compileOk") : t("compileBad");
    dialog(res.valid ? t("compileOk") : t("compileBad"), [
      el("pre", { class: "report" }, JSON.stringify({ candidate: res.candidate, ...res.report, validation: res.validation, error: res.error }, null, 2)),
    ], async () => {});
  } catch (e) {
    st.className = "save-state err"; st.textContent = e.message;
  }
}

/* ---------------- keyboard ---------------- */
function onKey(e) {
  if (document.querySelector("dialog[open]")) return;
  if (e.target.matches("input, select, textarea")) return;
  const r = cur(), d = S.draft;
  const k = e.key;
  const digit = /^[0-9]$/.test(k);
  if (S.typed && (digit || k === "Backspace" || k === "Enter" || k === "Escape")) {
    e.preventDefault();
    if (digit && S.typed.length < 3) S.typed += k;
    else if (k === "Backspace") S.typed = S.typed.slice(0, -1);
    else if (k === "Escape") S.typed = "";
    else if (k === "Enter") return setNumber(Number(S.typed));
    return renderRally();
  }
  if (k === "#" || (digit && d.outcome && targetsFor(r, d).length && !e.altKey)) {
    // After an outcome is chosen, digits type a shirt number.
    e.preventDefault();
    S.typed = digit ? k : "";
    return renderRally();
  }
  const opt = outcomeOptions(r).find((x) => x.key === k);
  if (opt) { e.preventDefault(); return chooseOutcome(opt.o); }
  switch (k) {
    case " ": e.preventDefault(); S.video.paused ? S.video.play() : S.video.pause(); break;
    case "r": case "R": playRally(); break;
    case "ArrowLeft": e.preventDefault(); nudge(e.shiftKey ? -0.5 : -2); break;
    case "ArrowRight": e.preventDefault(); nudge(e.shiftKey ? 0.5 : 2); break;
    case "ArrowUp": e.preventDefault(); go(S.idx - 1); break;
    case "ArrowDown": e.preventDefault(); go(S.idx + 1); break;
    case "s": case "S": markServe(d, S.video.currentTime); renderRally(); break;
    case "e": case "E": markEnd(d, S.video.currentTime); renderRally(); break;
    case "u": case "U": d.unsure = !d.unsure; renderRally(); break;
    case "q": case "Q": {
      if (r.serving !== "them") break;
      const i = GRADES.indexOf(d.reception?.grade);
      d.reception = i === GRADES.length - 1 ? null : { player: d.reception?.player ?? null, grade: GRADES[i + 1] };
      S.target = "receiver"; renderRally(); break;
    }
    case "Tab": {
      e.preventDefault();
      const ts = targetsFor(r, d);
      if (ts.length) S.target = ts[(ts.indexOf(S.target) + 1) % ts.length];
      renderRally(); break;
    }
    case "Enter": e.preventDefault(); saveRally(true); break;
    case "Delete": clearRally(); break;
    case "l": case "L": lineupDialog(); break;
    case "b": case "B": subDialog(); break;
    case "t": case "T": timeoutDialog(); break;
    case "[": setRate(-1); break;
    case "]": setRate(1); break;
    case "?": $("#help").showModal(); break;
    default: return;
  }
}

/* ---------------- boot ---------------- */
async function boot() {
  $("#langBtn").onclick = () => { lang = lang === "en" ? "ru" : "en"; localStorage.setItem("tagger.lang", lang); applyLang(); };
  $("#helpBtn").onclick = () => $("#help").showModal();
  applyLang();
  const id = new URLSearchParams(location.search).get("m");
  if (!id) return showPicker();
  S.match = await api(`/api/match/${id}`);
  S.state = S.match.state;
  S.rows = S.match.rows.map((r) => ({ ...r, set: Number(r.set), rally: Number(r.rally) }));
  S.video = $("#video");
  $("#app").hidden = false;
  $("#compileBtn").hidden = false;
  $("#compileBtn").onclick = compileNow;
  $("#matchTitle").textContent = `${S.match.date} · ${S.match.opponent} · ${S.match.sets.map((s) => s.join("–")).join(", ")}`;
  document.addEventListener("keydown", onKey);
  // Unsent saves live only in this page's queue: warn before leaving while any are pending.
  window.addEventListener("beforeunload", (e) => { if (pending > 0) { e.preventDefault(); e.returnValue = ""; } });
  document.querySelectorAll("[data-act]").forEach((b) => b.addEventListener("click", () => (b.blur(), {
    replay: playRally, back: () => nudge(-2), fwd: () => nudge(2),
    play: () => (S.video.paused ? S.video.play() : S.video.pause()),
    slower: () => setRate(-1), faster: () => setRate(1),
    prev: () => go(S.idx - 1), next: () => go(S.idx + 1),
    markServe: () => { markServe(S.draft, S.video.currentTime); renderRally(); },
    markEnd: () => { markEnd(S.draft, S.video.currentTime); renderRally(); },
    save: () => saveRally(true), clear: clearRally,
    lineup: lineupDialog, sub: subDialog, timeout: timeoutDialog,
  })[b.dataset.act]?.()));
  $("#unsure").onchange = (e) => { S.draft.unsure = e.target.checked; };
  S.video.addEventListener("timeupdate", () => {
    $("#clock").textContent = fmt(S.video.currentTime);
    if ($("#autoStop").checked && S.stopAt != null && S.video.currentTime >= S.stopAt) {
      S.video.pause(); S.stopAt = null;
    }
  });
  const firstOpen = S.rows.findIndex((r) => !S.state.rallies[key(r)]);
  S.idx = firstOpen >= 0 ? firstOpen : 0;
  loadDraft();
  renderAll();
  playRally();
}
boot().catch((e) => { document.body.append(el("pre", { class: "warn" }, String(e))); });
