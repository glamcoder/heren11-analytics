/* HS11 video tagger. Talks only to apps/tagger/tagger_server.py; video comes from YouTube or that server. */
"use strict";

const T = {
  en: {
    tagger: "tagger", compile: "Compile & validate", pickTitle: "Pick a match to tag",
    matchesLoading: "Loading matches…",
    pull: "Pull from GitHub", pullRunning: "Pulling the latest matches from GitHub ({step})…",
    pullDone: "Up to date with GitHub.", pullNew: "Updated from GitHub.", pullFailed: "Pull failed",
    pullData: "Match data: {source} {sha}, committed {date}.", pullSourceGithub: "GitHub main", pullSourceDeploy: "deployed copy",
    publish: "Send tags", publishConfirm: "Send everyone's tags for this match for review?\nThey appear on the website after the review. You can keep tagging and send again later.",
    publishRunning: "Sending the tags… You can keep tagging.", publishDone: "Sent for review.", publishPr: "See it on GitHub",
    publishNoChange: "Nothing new to send.", publishEmpty: "This match has no tags to send yet.",
    publishBusy: "Tags are already being sent. Try again in a minute.",
    publishFix: "Not sent yet: a tag needs a fix. {e}",
    publishFailed: "Your tags are saved, but sending them failed. Please tell {who}.", publishWho: "whoever runs the tagger",
    publishDetails: "Technical details", publishSkipped: "Not included:",
    corrected: "This rally was corrected after its tag was published. You see the corrected values.",
    pickHint: "Only published matches are listed. Video plays from the match's unlisted YouTube upload, or from the file in recordings/video/ on the server.",
    date: "Date", opponent: "Opponent", sets: "Sets", rallies: "Rallies logged", tagged: "Tagged", video: "Video",
    noVideo: "No video for this part: no YouTube link in the manifest and no file in recordings/video/ (matched by duration). Map one in recordings/work/<id>/tagging/videos.json.",
    srcYoutube: "YouTube", srcFile: "File", ytLength: "The YouTube video is {d} s {dir} than the recording, so it was probably trimmed: rallies may play at the wrong moment.",
    ytLengthFix: "If the start was cut, try offset {o} s, then fine-tune with Align (A).", tryOffset: "Use {o} s",
    ytOffset: "YouTube offset {o} s", align: "Align (A)",
    ytSetLabel: "YouTube, set {set}:", ytOwn: "offset {o} s", ytFromPart: "offset {o} s (part default)", ytUnaligned: "not aligned",
    ytSkipped: "not in the YouTube video", setStart: "Set start here (Y)", skipSet: "Not on YouTube", unskipSet: "It is on YouTube",
    setStartHow: "Switch the source to YouTube, pause at the first serve of set {set}, then press Set start (Y).",
    setStartConfirm: "Set {set} starts here?\nYouTube {yt} = recording {ref}, the first serve of rally {rally}{approx}.\nSaves offset {o} s for set {set}, for everyone. Fine-tune with Align (A).",
    approx: " (estimated: no serve time recorded)", skipConfirm: "Mark set {set} as missing from the YouTube video, for everyone? Its rallies will play from the file.",
    noVideoSkipped: "Set {set} is not in the YouTube video, and there is no local file for {part}.", setSaved: "Saved for set {set}.",
    ytMultipart: "This match has {n} recording parts and one YouTube video, so each part needs its own offset. {part} is not aligned yet: seek YouTube to the scoreboard change of a rally in this part and press Align (A). Until then, rallies play at the wrong moment; the File source plays them correctly.",
    alignHow: "Seek the YouTube video to the moment the scoreboard changes after this rally (set {set}, rally {rally}), then press Align (A).",
    alignConfirm: "Set the YouTube offset for everyone to {o} s?\nRecording {ref} = YouTube {yt}.", alignNoRef: "This rally has no recorded score-change time: pick another rally to align on.",
    alignSaved: "YouTube offset saved: {o} s",
    longer: "longer", shorter: "shorter", ytFailed: "YouTube player could not load", askInitials: "Your initials (saved with every tag you make):",
    initialsTitle: "Tagging as (click to change)",
    replay: "Replay", autoStop: "stop at point", serveMark: "Serve", endMark: "End",
    howEnded: "How did the point end?", reception: "Reception on their serve", unsure: "Not sure (U)",
    clear: "Clear", saveNext: "Save & next ⏎", rotation: "Our rotation", lineup: "Starting six (L)",
    sub: "Substitution (B)", timeout: "Timeout (T)", keys: "Keyboard",
    kSpace: "play / pause", kR: "replay this rally", kArrows: "−2 s / +2 s (with Shift: 0.5 s)", kPage: "−30 s / +30 s",
    kA: "align YouTube: press at the scoreboard change of this rally",
    kY: "set start: press at the first serve of this set on YouTube",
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
    progressAi: "{t} of {n} rallies done ({h} by people, {a} by AI) · {v} to verify · {o} to tag",
    lgHuman: "tagged", lgAi: "AI, no check needed", lgVerify: "AI, verify", lgTodo: "to tag",
    kN: "next rally that needs you (red or yellow)",
    tutorial: "Tutorial",
    blindOff: "Hide AI suggestions", blindOn: "AI suggestions hidden",
    blindTitle: "Tag without seeing what the AI suggested. Click again to show it.",
    aiHigh: "AI suggestion, high confidence: no check needed. Enter keeps it as your tag; change anything to correct it.",
    aiLow: "AI suggestion to verify. Check, correct if needed, then Enter. In doubt:",
    aiLineupHigh: "AI line-up (high confidence) used for this set. L to check or change it.",
    aiLineupLow: "AI line-up to verify: press L. In doubt: {d}",
    aiError: "AI pre-tags could not be read: {e}",
    df_outcome: "outcome", df_player: "player", df_server: "server", df_reception: "reception",
    df_t_serve: "serve time", df_t_end: "end time", df_rally: "rally", df_zones: "zones", df_setter: "setter",
    df_libero: "libero", df_libero_for: "libero replaces", df_first_server: "first server", df_lineup: "line-up",
    aiCol: "AI: {h} ✓ · {l} ? · {o} to tag",
    needServeMark: "Mark the serve (S) to record our server.", none: "none",
    recConflict: "A pass error ends the point: choose \"Our reception error\" or \"Their ace\", or change the grade.",
  },
  ru: {
    tagger: "разметка", compile: "Собрать и проверить", pickTitle: "Выберите матч для разметки",
    matchesLoading: "Загружаю матчи…",
    pull: "Обновить с GitHub", pullRunning: "Загружаю свежие матчи с GitHub ({step})…",
    pullDone: "Данные совпадают с GitHub.", pullNew: "Обновлено с GitHub.", pullFailed: "Обновление не удалось",
    pullData: "Данные матчей: {source} {sha}, коммит от {date}.", pullSourceGithub: "GitHub main", pullSourceDeploy: "развёрнутая копия",
    publish: "Отправить разметку", publishConfirm: "Отправить общую разметку этого матча на проверку?\nНа сайте она появится после проверки. Можно размечать дальше и отправить ещё раз позже.",
    publishRunning: "Отправляю разметку… Можно размечать дальше.", publishDone: "Отправлено на проверку.", publishPr: "Открыть на GitHub",
    publishNoChange: "Нового для отправки нет.", publishEmpty: "В этом матче пока нечего отправлять.",
    publishBusy: "Разметка уже отправляется. Попробуйте через минуту.",
    publishFix: "Пока не отправлено: нужно исправить разметку. {e}",
    publishFailed: "Ваша разметка сохранена, но отправить её не удалось. Кому сообщить: {who}.", publishWho: "администратор разметки",
    publishDetails: "Технические подробности", publishSkipped: "Не вошло:",
    corrected: "Этот розыгрыш исправили после публикации разметки. Показаны исправленные значения.",
    pickHint: "Показаны только опубликованные матчи. Видео идёт с закрытой (по ссылке) загрузки на YouTube или из файла в recordings/video/ на сервере.",
    date: "Дата", opponent: "Соперник", sets: "Партии", rallies: "Розыгрышей в логе", tagged: "Размечено", video: "Видео",
    noVideo: "Для этой части нет видео: в манифесте нет ссылки YouTube, а в recordings/video/ нет файла (поиск по длительности). Укажите его в recordings/work/<id>/tagging/videos.json.",
    srcYoutube: "YouTube", srcFile: "Файл", ytLength: "Видео на YouTube на {d} с {dir} записи, видимо, его обрезали: розыгрыши могут играть не с того места.",
    ytLengthFix: "Если обрезано начало, попробуйте сдвиг {o} с, затем уточните кнопкой «Выровнять» (A).", tryOffset: "Сдвиг {o} с",
    ytOffset: "Сдвиг YouTube {o} с", align: "Выровнять (A)",
    ytSetLabel: "YouTube, партия {set}:", ytOwn: "сдвиг {o} с", ytFromPart: "сдвиг {o} с (общий для части)", ytUnaligned: "не выровнено",
    ytSkipped: "нет в видео YouTube", setStart: "Начало партии здесь (Y)", skipSet: "Нет на YouTube", unskipSet: "Есть на YouTube",
    setStartHow: "Переключите источник на YouTube, поставьте на паузу на первой подаче партии {set} и нажмите «Начало партии» (Y).",
    setStartConfirm: "Партия {set} начинается здесь?\nYouTube {yt} = запись {ref}, первая подача розыгрыша {rally}{approx}.\nСохранить сдвиг {o} с для партии {set} для всех? Уточнить можно кнопкой «Выровнять» (A).",
    approx: " (оценка: время подачи не записано)", skipConfirm: "Отметить, что партии {set} нет в видео YouTube (для всех)? Её розыгрыши будут играть из файла.",
    noVideoSkipped: "Партии {set} нет в видео YouTube, а локального файла для {part} нет.", setSaved: "Сохранено для партии {set}.",
    ytMultipart: "В этом матче {n} части записи и одно видео YouTube, поэтому у каждой части свой сдвиг. {part} ещё не выровнена: перемотайте YouTube на смену счёта любого розыгрыша этой части и нажмите «Выровнять» (A). До этого розыгрыши играют не с того места; источник «Файл» показывает их верно.",
    alignHow: "Перемотайте видео YouTube на момент, когда табло меняется после этого розыгрыша (партия {set}, розыгрыш {rally}), и нажмите «Выровнять» (A).",
    alignConfirm: "Установить сдвиг YouTube {o} с для всех?\nЗапись {ref} = YouTube {yt}.", alignNoRef: "У этого розыгрыша нет времени смены счёта: выберите другой розыгрыш для выравнивания.",
    alignSaved: "Сдвиг YouTube сохранён: {o} с",
    longer: "длиннее", shorter: "короче", ytFailed: "Не удалось загрузить плеер YouTube", askInitials: "Ваши инициалы (сохраняются с каждой разметкой):",
    initialsTitle: "Размечает (нажмите, чтобы сменить)",
    replay: "Повтор", autoStop: "стоп на очке", serveMark: "Подача", endMark: "Конец",
    howEnded: "Чем закончилось очко?", reception: "Приём на их подаче", unsure: "Не уверен (U)",
    clear: "Очистить", saveNext: "Сохранить и далее ⏎", rotation: "Наша расстановка", lineup: "Стартовая шестёрка (L)",
    sub: "Замена (B)", timeout: "Тайм-аут (T)", keys: "Клавиатура",
    kSpace: "пуск / пауза", kR: "повтор розыгрыша", kArrows: "−2 с / +2 с (с Shift: 0,5 с)", kPage: "−30 с / +30 с",
    kA: "выровнять YouTube: нажмите в момент смены счёта этого розыгрыша",
    kY: "начало партии: нажмите на первой подаче этой партии на YouTube",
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
    progressAi: "Готово {t} из {n} ({h} людьми, {a} ИИ) · {v} проверить · {o} разметить",
    lgHuman: "размечено", lgAi: "ИИ, проверка не нужна", lgVerify: "ИИ, проверить", lgTodo: "разметить",
    kN: "следующий розыгрыш, где нужны вы (красный или жёлтый)",
    tutorial: "Видеоурок",
    blindOff: "Скрыть подсказки ИИ", blindOn: "Подсказки ИИ скрыты",
    blindTitle: "Размечать, не видя подсказок ИИ. Нажмите ещё раз, чтобы показать их.",
    aiHigh: "Предложение ИИ, высокая уверенность: проверка не нужна. Enter сохранит как вашу разметку; измените что-то, чтобы исправить.",
    aiLow: "Предложение ИИ на проверку. Проверьте, исправьте при необходимости и нажмите Enter. Сомнения:",
    aiLineupHigh: "Расстановка ИИ (высокая уверенность) используется для партии. L — проверить или изменить.",
    aiLineupLow: "Расстановка ИИ на проверку: нажмите L. Сомнения: {d}",
    aiError: "Не удалось прочитать разметку ИИ: {e}",
    df_outcome: "исход", df_player: "игрок", df_server: "подающий", df_reception: "приём",
    df_t_serve: "время подачи", df_t_end: "время конца", df_rally: "розыгрыш", df_zones: "зоны", df_setter: "связующий",
    df_libero: "либеро", df_libero_for: "либеро вместо", df_first_server: "первая подача", df_lineup: "расстановка",
    aiCol: "ИИ: {h} ✓ · {l} ? · {o} разметить",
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
  stopAt: null, player: null, players: {}, config: { user: null },
  ai: { rallies: {}, lineups: {} },
  sheet: { lineups: {}, subs: {} },
  by: localStorage.getItem("tagger.by") || null,
};

/* ---------------- i18n ---------------- */
// Hides every AI suggestion and earlier published ending, for tags that will test the AI.
// Remembered in this browser; ?blind=1 or ?blind=0 in a link sets it.
function setBlind(on) {
  S.blind = on;
  localStorage.setItem("tagger.blind", on ? "1" : "");
  if (S.match) S.ai = (!on && S.match.ai) || { rallies: {}, lineups: {} };
  renderBlind();
}
function renderBlind() {
  const b = $("#blindBtn");
  b.textContent = t(S.blind ? "blindOn" : "blindOff");
  b.title = t("blindTitle");
  b.className = `btn ${S.blind ? "on" : "ghost"}`;
  b.setAttribute("aria-pressed", String(!!S.blind));
}

function applyLang() {
  document.documentElement.lang = lang;
  document.querySelectorAll("[data-i18n]").forEach((n) => { n.textContent = t(n.dataset.i18n); });
  $("#langBtn").textContent = lang === "en" ? "RU" : "EN";
  renderBlind();
  if (S.match) renderAll();
}

/* ---------------- API ---------------- */
async function api(path, body) {
  const res = await fetch(path, body === undefined ? {} : {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
  });
  const data = await res.json();
  if (!res.ok) throw Object.assign(new Error(data.error || res.statusText), { status: res.status });
  return data;
}

/* save-tracker:start */
// Per-rally bookkeeping for optimistic saves. Saves complete in queue order, so
// `confirmed` is the last tag the server accepted (null = untagged). done()
// returns {restore} only when a failed save is still the newest edit of its rally.
function makeSaveTracker() {
  const confirmed = {}, latest = {};
  let seq = 0;
  return {
    begin(k, current) {
      if (!(k in confirmed)) confirmed[k] = current ?? null;
      latest[k] = ++seq;
      return seq;
    },
    done(k, id, ev, ok) {
      if (ok) { confirmed[k] = ev; return null; }
      return latest[k] === id ? { restore: confirmed[k] } : null;
    },
    isLatest: (k, id) => latest[k] === id,
  };
}
/* save-tracker:end */
const saves = makeSaveTracker();

// Events are sent in order through one queue so fast typing never races a save.
let queue = Promise.resolve();
let pending = 0;
function sendEvent(ev) {
  const st = $("#saveState");
  pending++;
  st.className = "save-state"; st.textContent = t("saving");
  if (S.by) ev = { ...ev, by: S.by };
  const p = queue.then(() => api(`/api/match/${S.match.match_id}/event`, ev)).then(
    () => { if (--pending === 0 && !st.classList.contains("err")) st.textContent = t("saved"); return true; },
    (e) => { pending--; st.className = "save-state err"; st.textContent = `${t("saveFailed")}: ${e.message}`; return false; });
  queue = p;
  return p;
}

/* ---------------- picker ---------------- */
async function showPicker() {
  $("#picker").hidden = false;
  if (S.config.update) {
    $("#pullBtn").hidden = false;
    $("#pullBtn").onclick = pullNow;
    pollPull(false);  // show what the data is, or follow a pull already running
  }
  await renderMatches();
}

async function pullNow() {
  const btn = $("#pullBtn");
  if (btn.disabled) return;
  btn.disabled = true;
  try {
    showPull(await api("/api/update", { by: S.by }));
  } catch (e) {
    showPull({ state: "failed", error: e.message });
  }
  pollPull(true);
}

async function pollPull(reload) {
  let st;
  try { st = await api("/api/update"); } catch (e) { st = { state: "failed", error: e.message }; }
  showPull(st);
  if (st.state === "running") { $("#pullBtn").disabled = true; return setTimeout(() => pollPull(true), 1500); }
  $("#pullBtn").disabled = false;
  if (reload && st.state === "done") await renderMatches();
}

function showPull(st) {
  const box = $("#pullState");
  box.hidden = false;
  box.className = `pull-state small${st.state === "failed" ? " err" : " muted"}`;
  const cur = st.current?.sha ? t("pullData", {
    source: t(st.current.source === "github" ? "pullSourceGithub" : "pullSourceDeploy"),
    sha: st.current.sha.slice(0, 7), date: (st.current.date || "?").slice(0, 16).replace("T", " "),
  }) : "";
  if (st.state === "running") return box.replaceChildren(t("pullRunning", { step: st.step }));
  if (st.state === "failed") return box.replaceChildren(`${t("pullFailed")}: ${st.error} `, cur);
  if (st.state === "done") return box.replaceChildren(`${t(st.changed ? "pullNew" : "pullDone")} `, cur);
  box.replaceChildren(cur);
  box.hidden = !cur;
}

async function renderMatches() {
  const tb = $("#matchRows");  // holds the loading row until the first list arrives
  let rows;
  try { rows = await api("/api/matches"); } catch (e) { tb.querySelector(".loading")?.remove(); throw e; }
  // Which matches also have a video file comes later: finding out can be slow.
  const cells = rows.map((m) => [m, el("td", {})]);
  const showVideo = (found) => cells.forEach(([m, td]) => {
    const n = found?.[m.match_id] || 0;
    const parts = [m.youtube === m.videos ? "YouTube" : m.youtube ? `YouTube ${m.youtube}/${m.videos}` : null,
      n === m.videos ? t("srcFile") : n ? `${t("srcFile")} ${n}/${m.videos}` : null].filter(Boolean).join(" · ");
    td.replaceChildren(parts || (found ? "–" : el("span", { class: "spinner" })));
  });
  showVideo(null);
  tb.replaceChildren(...cells.map(([m, video]) => el("tr", { onclick: () => { location.search = `?m=${m.match_id}`; } },
    el("td", {}, m.date), el("td", {}, m.opponent),
    el("td", {}, m.sets.map((s) => s.join("–")).join("  ")),
    el("td", {}, `${m.logged_rallies} / ${m.expected_rallies}`),
    el("td", {}, `${m.tagged}${m.lineups ? ` · ${m.lineups} ✓6` : ""}`,
      m.has_ai ? el("div", { class: "small muted" }, t("aiCol", { h: m.ai_high, l: m.ai_low, o: m.todo })) : ""),
    video)));
  api("/api/videos").catch(() => ({})).then(showVideo);
}

/* ---------------- rotation tracking ---------------- */
// Per set: walk logged rallies in order from the starting six. Rotate when we
// win a rally on their serve. Stops at the first gap in the rally log.
// The set's starting six: one entered here, else the team sheet's, else an AI one with high confidence.
function lineupFor(set) {
  const own = S.state.lineups[String(set)] || S.sheet.lineups[String(set)];
  if (own) return own;
  const ai = S.ai.lineups[String(set)];
  return ai?.confidence === "high" ? ai : null;
}
// Substitutions entered here, plus the team sheet's (same rule as tag_compile.with_sheet).
function subsFor(set) {
  const own = Object.values(S.state.subs).filter((s) => s.set === set);
  if (S.state.lineups[String(set)]) return own;
  return own.concat(Object.values(S.sheet.subs).filter((s) => s.set === set
    && !own.some((o) => o.out === s.out && o.in === s.in)));
}
function rotationFor(set) {
  const lineup = lineupFor(set);
  const out = {};
  if (!lineup) return out;
  let zones = lineup.zones.slice();
  const subs = subsFor(set);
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
const RALLY_SECONDS = 30; // typical time from one score change to the next
// Estimate the score-change time of a rally without one: between the nearest timed
// rallies of the same set and video part, or 30 s per rally from one side
// (e.g. rally 1 of a set, whose first score change was not recorded).
function interpolate(i) {
  const r = S.rows[i];
  const same = (x) => x.set === r.set && x.video_id === r.video_id && anchor(x) != null;
  let lo = i - 1, hi = i + 1;
  while (lo >= 0 && S.rows[lo].set === r.set && !same(S.rows[lo])) lo--;
  while (hi < S.rows.length && S.rows[hi].set === r.set && !same(S.rows[hi])) hi++;
  const L = lo >= 0 && same(S.rows[lo]) ? S.rows[lo] : null;
  const H = hi < S.rows.length && same(S.rows[hi]) ? S.rows[hi] : null;
  if (L && H) return anchor(L) + ((anchor(H) - anchor(L)) * (r.rally - L.rally)) / (H.rally - L.rally);
  if (H) return Math.max(0, anchor(H) - RALLY_SECONDS * (H.rally - r.rally));
  if (L) return anchor(L) + RALLY_SECONDS * (r.rally - L.rally);
  return null;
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

/* ---------------- AI pre-tags ---------------- */
// human: a person tagged it. ai: AI high confidence, counts as done. verify: AI low.
// todo: nothing yet (red). A person's tag always wins over the AI's.
// The AI's tag for a rally, unless a person cleared the rally (rejecting it).
const aiFor = (r) => (S.state.cleared?.[key(r)] ? null : S.ai.rallies[key(r)]);
function statusOf(r) {
  if (S.state.rallies[key(r)]) return "human";
  const ai = aiFor(r);
  return ai ? (ai.confidence === "high" ? "ai" : "verify") : "todo";
}
const needsYou = (r) => ["verify", "todo"].includes(statusOf(r));
function nextNeedingYou() {
  for (let n = 1; n <= S.rows.length; n++) {
    const i = (S.idx + n) % S.rows.length;
    if (needsYou(S.rows[i])) return go(i);
  }
}
const AI_KEYS = ["source", "confidence", "doubts", "model", "at"];
function doubtsText(doubts) {
  return (doubts || []).map((x) => `${t("df_" + x.field)}: ${x.note}`).join("; ");
}

/* ---------------- current rally ---------------- */
function cur() { return S.rows[S.idx]; }
function loadDraft() {
  const r = cur();
  const saved = S.state.rallies[key(r)] || aiFor(r);
  S.draft = saved ? JSON.parse(JSON.stringify(saved)) : {
    type: "rally", set: r.set, rally: r.rally, outcome: null, player: null, server: null,
    reception: null, t_serve: null, t_end: null, unsure: false,
  };
  for (const k of AI_KEYS) delete S.draft[k];
  S.draft.unsure = !!S.draft.unsure;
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
  // Optimistic: move on now. A failed save rolls back only if it is still the
  // newest edit of this rally, and then to the last tag the server confirmed.
  const k = key(r), id = saves.begin(k, S.state.rallies[k]);
  // A clear the server has recorded (rejecting the AI tag) only lifts once this save lands.
  const tomb = S.state.cleared?.[k];
  S.state.rallies[k] = ev;
  if (tomb) delete S.state.cleared[k];
  if (advance) go(S.idx + 1); else renderAll();
  const undo = saves.done(k, id, ev, await sendEvent(ev));
  if (undo) {
    if (undo.restore) S.state.rallies[k] = undo.restore;
    else { delete S.state.rallies[k]; if (tomb) S.state.cleared[k] = tomb; }
    renderList();
  }
}
async function clearRally() {
  const r = cur();
  const k = key(r);
  // Clearing also rejects the AI's tag for this rally: it turns red until someone tags it.
  if (S.state.rallies[k] || aiFor(r)) {
    const id = saves.begin(k, S.state.rallies[k]);
    const clear = { type: "rally", set: r.set, rally: r.rally, outcome: null };
    const ok = await sendEvent(clear);
    const undo = saves.done(k, id, null, ok);
    if (ok) {
      // A tag saved after this clear was queued is newer: keep it.
      if (saves.isLatest(k, id)) { delete S.state.rallies[k]; (S.state.cleared ||= {})[k] = clear; }
    } else if (undo) {
      // Failed and still the newest edit: show the last tag the server confirmed.
      if (undo.restore) S.state.rallies[k] = undo.restore; else delete S.state.rallies[k];
    }
  }
  if (key(cur()) === k) loadDraft(); // don't reset a draft on another rally
  renderAll();
}

function go(i) {
  if (i < 0 || i >= S.rows.length) return;
  S.idx = i;
  loadDraft();
  renderAll();
  playRally();
}

/* ---------------- video ---------------- */
// Both players speak recording time (the manifest timeline the rally log uses).
// For YouTube, player time = recording time + offset.
function filePlayer(v) {
  return {
    kind: "file", node: v,
    load(src) { if (v.getAttribute("src") !== src) v.src = src; },
    ready(cb) { if (v.readyState >= 1) cb(); else v.addEventListener("loadedmetadata", cb, { once: true }); },
    time: () => v.currentTime || 0,
    seek: (x) => { v.currentTime = Math.max(0, x); },
    play: () => v.play().catch(() => {}),
    pause: () => v.pause(),
    paused: () => v.paused,
    rate(r) { if (r != null) v.playbackRate = r; return v.playbackRate; },
  };
}
let ytApi = null;
function youtubeApi() {
  ytApi ??= new Promise((resolve, reject) => {
    window.onYouTubeIframeAPIReady = () => resolve(window.YT);
    const sc = document.createElement("script");
    sc.src = "https://www.youtube.com/iframe_api";
    sc.onerror = () => { ytApi = null; reject(new Error(t("ytFailed"))); };
    document.head.append(sc);
  });
  return ytApi;
}
function youtubePlayer(wrap) {
  let yt = null, id = null, offset = 0, ready = null, rate = 1;
  const live = () => yt && typeof yt.getCurrentTime === "function";
  return {
    kind: "youtube", node: wrap,
    load(videoId, off) {
      offset = off || 0;
      if (videoId === id) return;
      id = videoId;
      ready = youtubeApi().then((YT) => new Promise((resolve) => {
        if (yt) { yt.cueVideoById(videoId); resolve(); return; }
        yt = new YT.Player("yt", {
          videoId, host: "https://www.youtube-nocookie.com",
          playerVars: { controls: 0, disablekb: 1, rel: 0, playsinline: 1, iv_load_policy: 3, fs: 0 },
          events: { onReady: () => resolve() },
        });
      }));
      ready.catch((e) => warn(e.message));
    },
    ready(cb) { ready?.then(cb, () => {}); },
    time: () => (live() ? Math.max(0, yt.getCurrentTime() - offset) : 0),
    rawTime: () => (live() ? yt.getCurrentTime() : 0),
    setOffset(off) { offset = off; },
    seek: (x) => live() && yt.seekTo(Math.max(0, x + offset), true),
    play: () => live() && yt.playVideo(),
    pause: () => live() && yt.pauseVideo(),
    paused: () => !live() || ![1, 3].includes(yt.getPlayerState()),
    rate(r) { if (r != null && live()) { yt.setPlaybackRate(r); rate = r; } return live() ? yt.getPlaybackRate() : rate; },
    duration: () => (live() ? yt.getDuration() - offset : NaN),
  };
}
// YouTube timing for one set of a part: the set's own offset, else the part's;
// null when the set is marked as missing from the upload.
function ytFor(v, set) {
  if (!v?.youtube) return null;
  const own = v.youtube.sets?.[String(set)];
  if (own?.skip) return null;
  return { id: v.youtube.id, offset: own?.offset ?? v.youtube.offset, own: own?.offset != null,
           aligned: own?.offset != null || v.youtube.aligned };
}
function sourcesFor(v, set) { return [ytFor(v, set) && "youtube", v?.available && "file"].filter(Boolean); }
const videoOf = (r) => S.match.videos.find((x) => x.video_id === r.video_id);
function ensureVideo(r) {
  const v = videoOf(r), yt = ytFor(v, r.set);
  const srcs = sourcesFor(v, r.set);
  $("#noVideo").hidden = srcs.length > 0;
  $("#noVideo").textContent = v?.youtube && !yt ? t("noVideoSkipped", { set: r.set, part: r.video_id }) : t("noVideo");
  const sel = $("#source");
  sel.hidden = srcs.length < 2;
  sel.replaceChildren(...srcs.map((k) => el("option", { value: k }, t(k === "youtube" ? "srcYoutube" : "srcFile"))));
  if (!srcs.length) {
    // No video for this rally: drop the previous player so its position can't
    // become this rally's serve or end mark.
    S.player?.pause();
    for (const p of Object.values(S.players)) p.node.hidden = true;
    S.player = null;
    $("#alignBtn").hidden = $("#ytOffset").hidden = true;
    return false;
  }
  const kind = srcs.includes(localStorage.getItem("tagger.source")) ? localStorage.getItem("tagger.source") : srcs[0];
  sel.value = kind;
  const next = S.players[kind];
  if (S.player && S.player !== next) S.player.pause();
  for (const p of Object.values(S.players)) p.node.hidden = p !== next;
  const rate = S.player?.rate();
  S.player = next;
  if (kind === "youtube") next.load(yt.id, yt.offset);
  else next.load(`/video/${S.match.match_id}/${encodeURIComponent(r.video_id)}`);
  $("#alignBtn").hidden = $("#ytOffset").hidden = kind !== "youtube";
  if (kind === "youtube") $("#ytOffset").textContent = t("ytOffset", { o: signed(yt.offset) }) + (yt.own ? ` · ${r.set}` : "");
  $("#srcNote").hidden = true;
  if (kind === "youtube") next.ready(() => {
    // duration() is already in recording time, so d is what the offset leaves unexplained.
    const d = next.duration() - v.duration;
    if (yt.aligned || Object.keys(v.youtube.sets || {}).length || S.player !== next) return;
    const note = $("#srcNote"), o = Math.round((yt.offset + d) * 10) / 10;
    if (S.match.videos.length > 1) {  // one upload, several parts: no length guess applies
      note.replaceChildren(t("ytMultipart", { n: S.match.videos.length, part: v.video_id }));
      note.hidden = false;
      return;
    }
    if (Math.abs(d) <= 2) return;
    note.replaceChildren(t("ytLength", { d: Math.abs(d).toFixed(1), dir: t(d > 0 ? "longer" : "shorter") }), " ",
      ...(d < 0 ? [t("ytLengthFix", { o: signed(o) }), " ",
        el("button", { class: "btn", onclick: (e) => { e.currentTarget.blur(); saveOffset(v, o); } }, t("tryOffset", { o: signed(o) }))] : []));
    note.hidden = false;
  });
  if (rate && rate !== 1) next.ready(() => next.rate(rate));
  return true;
}
function playRally() {
  const r = cur();
  if (!ensureVideo(r)) return;
  const w = window_(S.idx);
  if (!w) return;
  S.stopAt = w.end;
  const p = S.player;
  p.ready(() => { p.seek(w.start); p.play(); });
}
const signed = (x) => (x > 0 ? `+${x}` : `${x}`);
async function saveYoutube(v, body, msg) {
  const res = await api(`/api/match/${S.match.match_id}/youtube-offset`, { video_id: v.video_id, by: S.by, ...body });
  v.youtube = res.youtube;
  $("#srcNote").hidden = true;
  renderSetPanel();
  playRally();  // reloads the source and offset for the current set
  warn(msg);
}
const saveOffset = (v, offset) => saveYoutube(v, { offset }, t("alignSaved", { o: signed(offset) })).catch((e) => warn(e.message));
// Align: the user has put YouTube on the scoreboard change of the current rally.
async function alignHere() {
  const r = cur(), v = S.match.videos.find((x) => x.video_id === r.video_id);
  if (S.player?.kind !== "youtube" || !v?.youtube) return;
  const ref = num(r.t_score_change);
  if (ref == null) return warn(t("alignNoRef"));
  S.player.pause();
  const yt = S.player.rawTime(), o = Math.round((yt - ref) * 100) / 100;
  if (!confirm(t("alignConfirm", { o: signed(o), ref: fmt(ref), yt: fmt(yt) }))) return warn(t("alignHow", { set: r.set, rally: r.rally }));
  try { await saveYoutube(v, { set: r.set, offset: o }, t("alignSaved", { o: signed(o) }) + " " + t("setSaved", { set: r.set })); }
  catch (e) { warn(e.message); }
}
// Set start: the user has paused YouTube at the first serve of the current set.
async function setStartHere() {
  const r = cur(), v = videoOf(r);
  if (!v?.youtube) return;
  if (S.player?.kind !== "youtube") return warn(t("setStartHow", { set: r.set }));
  const i = S.rows.findIndex((x) => x.set === r.set && x.video_id === r.video_id), first = S.rows[i];
  const served = num(S.state.rallies[key(first)]?.t_serve) ?? num(first.t_serve);
  const est = anchor(first) ?? interpolate(i);
  const ref = served ?? (est == null ? null : Math.max(0, est - 12));  // serve is ~12 s before the score change
  if (ref == null) return warn(t("alignNoRef"));
  S.player.pause();
  const yt = S.player.rawTime(), o = Math.round((yt - ref) * 100) / 100;
  if (!confirm(t("setStartConfirm", { set: r.set, yt: fmt(yt), ref: fmt(ref), rally: first.rally,
                                      approx: served == null ? t("approx") : "", o: signed(o) }))) return;
  try { await saveYoutube(v, { set: r.set, offset: o }, t("setSaved", { set: r.set })); go(i); }
  catch (e) { warn(e.message); }
}
async function toggleSkipSet() {
  const r = cur(), v = videoOf(r);
  if (!v?.youtube) return;
  const skip = !v.youtube.sets?.[String(r.set)]?.skip;
  if (skip && !confirm(t("skipConfirm", { set: r.set }))) return;
  try { await saveYoutube(v, { set: r.set, skip }, t("setSaved", { set: r.set })); } catch (e) { warn(e.message); }
}
function togglePlay() { if (S.player) S.player.paused() ? S.player.play() : S.player.pause(); }
function now() { return S.player ? S.player.time() : null; }  // null: no video for this rally
function nudge(d) {
  if (!S.player) return;
  const x = Math.max(0, (now() ?? 0) + d);
  if (S.stopAt != null && x >= S.stopAt) S.stopAt = null; // moved past the rally end by hand
  S.player.seek(x);
}
function setRate(m) {
  if (!S.player) return;
  const rates = [0.25, 0.5, 0.75, 1, 1.25, 1.5, 2];
  let i = rates.indexOf(S.player.rate()); if (i < 0) i = 3;
  const r = rates[Math.max(0, Math.min(rates.length - 1, i + m))];
  S.player.rate(r);
  $("#rate").textContent = `${r}×`;
}
function tick() {
  if (!S.player) return;
  const x = S.player.time();
  $("#clock").textContent = fmt(x);
  const bar = $("#seek"), v = S.match.videos.find((y) => y.video_id === cur()?.video_id);
  if (v && !S.seeking) { bar.max = String(Math.round(v.duration)); bar.value = String(Math.round(x)); }
  if ($("#autoStop").checked && S.stopAt != null && x >= S.stopAt && !S.player.paused()) {
    S.player.pause(); S.stopAt = null;
  }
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
  const old = r.outcome !== "unknown" && !S.blind ? ` · ${t("oldOutcome")}: ${outcomeLabel(r.outcome, r.actor)}` : "";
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
  const ai = !S.state.rallies[key(r)] ? aiFor(r) : null;
  const doubted = new Set((ai?.doubts || []).map((x) => (x.field === "reception" ? "receiver" : x.field)));
  renderAiBox(ai, r);
  $("#targets").replaceChildren(...targets.map((k) => el("button", {
    class: `btn target${S.target === k ? " on" : ""}${doubted.has(k) ? " doubt" : ""}`, onclick: () => { S.target = k; renderRally(); },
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
  else if (!lineupFor(r.set)) hint = S.ai.lineups[String(r.set)]
    ? t("aiLineupLow", { d: doubtsText(S.ai.lineups[String(r.set)].doubts) }) : t("needLineup");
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
  const tag = S.state.rallies[key(r)];
  warn(tag?.corrected ? t("corrected") : n && !tag ? t("existing", { n }) : "");
  $("#rallyList .cur")?.classList.remove("cur");
  const li = $(`#rallyList li[data-i="${S.idx}"]`);
  if (li) { li.classList.add("cur"); li.scrollIntoView({ block: "nearest" }); }
  renderCourt(rot);
}

function renderAiBox(ai, r) {
  const box = $("#aiBox");
  const lineup = S.ai.lineups[String(r.set)];
  const lineupNote = !S.state.lineups[String(r.set)] && !S.sheet.lineups[String(r.set)] && lineup?.confidence === "high" && r.rally === 1 ? t("aiLineupHigh") : "";
  if (S.match.ai_error) {
    box.hidden = false; box.className = "ai-box low";
    return box.replaceChildren(t("aiError", { e: S.match.ai_error }));
  }
  if (!ai) { box.hidden = !lineupNote; box.className = "ai-box"; return box.replaceChildren(lineupNote); }
  const low = ai.confidence !== "high";
  box.hidden = false;
  box.className = `ai-box${low ? " low" : ""}`;
  box.replaceChildren(
    el("span", { class: `ai-tag${low ? " low" : ""}` }, "AI"), t(low ? "aiLow" : "aiHigh"),
    low ? el("ul", {}, ...(ai.doubts || []).map((x) => el("li", {},
      el("span", { class: "doubt-field" }, `${t("df_" + x.field)}: `), x.note))) : "",
    lineupNote ? el("div", { class: "small" }, lineupNote) : "");
}

function chooseOutcome(o) {
  const d = S.draft;
  d.outcome = o;
  const at = now();
  if (d.t_end == null && at) markEnd(d, at);
  const r = cur();
  if (playerRole(o, actorOf(o, r.winner)) === "serve") S.target = "server";
  else S.target = "player";
  renderRally();
}
const round = (x) => Math.round(x * 100) / 100;
// An end mark before the serve mark means the serve mark is stale (e.g. after a replay): drop it.
function markServe(d, time) {
  if (time == null) return;  // no video, nothing to mark
  d.t_serve = round(time);
  if (d.t_end != null && d.t_end < d.t_serve) d.t_end = null;
}
function markEnd(d, time) {
  if (time == null) return;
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

function setCounts(s) {
  const rows = S.rows.filter((x) => x.set === s);
  const todo = rows.filter((x) => statusOf(x) === "todo").length;
  const verify = rows.filter((x) => statusOf(x) === "verify").length;
  if (!todo && !verify) return el("span", { class: "counts" }, "✓");
  return el("span", { class: "counts" },
    verify ? el("b", { class: "c-verify" }, `${verify}?`) : "", verify && todo ? " " : "",
    todo ? el("b", { class: "c-todo" }, `${todo}●`) : "");
}
function renderSetPanel() {
  const r = cur();
  const nsets = S.match.sets.length;
  $("#setTabs").replaceChildren(...Array.from({ length: nsets }, (_, i) => i + 1).map((s) => el("button", {
    class: `btn${s === r.set ? " on" : ""}`,
    onclick: () => { const i = S.rows.findIndex((x) => x.set === s); if (i >= 0) go(i); },
  }, `${s}: ${S.match.sets[s - 1].join("–")}`, setCounts(s))));
  const chips = [];
  for (const sb of subsFor(r.set).sort((a, b) => a.before_rally - b.before_rally)) {
    chips.push(el("span", { class: "chip" }, `⇄ R${sb.before_rally}: #${sb.out} → #${sb.in}`,
      sb.source === "sheet" ? "" : el("button", { onclick: () => removeEvent(sb.id, "subs") }, "×")));
  }
  for (const to of Object.values(S.state.timeouts).filter((x) => x.set === r.set).sort((a, b) => a.before_rally - b.before_rally)) {
    chips.push(el("span", { class: "chip" }, `⏸ R${to.before_rally}: ${t(to.team)}`,
      el("button", { onclick: () => removeEvent(to.id, "timeouts") }, "×")));
  }
  $("#setEvents").replaceChildren(...chips);
  const v = videoOf(r), box = $("#setYoutube");
  box.hidden = !v?.youtube;
  if (!v?.youtube) return;
  const own = v.youtube.sets?.[String(r.set)], yt = ytFor(v, r.set);
  const state = !yt ? t("ytSkipped") : own?.offset != null ? t("ytOwn", { o: signed(yt.offset) })
    : v.youtube.aligned ? t("ytFromPart", { o: signed(yt.offset) }) : t("ytUnaligned");
  const btn = (label, fn) => el("button", { class: "btn", onclick: (e) => { e.currentTarget.blur(); fn(); } }, label);
  box.replaceChildren(el("span", { class: "muted" }, t("ytSetLabel", { set: r.set })), " ", el("b", {}, state), " ",
    ...(yt ? [btn(t("setStart"), setStartHere), " "] : []), btn(t(yt ? "skipSet" : "unskipSet"), toggleSkipSet));
}

function renderList() {
  const total = S.rows.length;
  const st = S.rows.map(statusOf);
  const count = (x) => st.filter((y) => y === x).length;
  const done = count("human") + count("ai");
  $("#progressBar").style.width = `${(100 * done) / Math.max(1, total)}%`;
  const hasAi = Object.keys(S.ai.rallies).length > 0;
  $("#progressText").textContent = hasAi
    ? t("progressAi", { t: done, n: total, h: count("human"), a: count("ai"), v: count("verify"), o: count("todo") })
    : t("progress", { t: done, n: total });
  document.querySelector(".legend").hidden = !hasAi;
  const items = S.rows.map((r, i) => {
    const tag = S.state.rallies[key(r)] || aiFor(r);
    const prev = S.rows[i - 1];
    const gap = prev && prev.set === r.set && prev.rally !== r.rally - 1;
    const s = st[i];
    const dot = s === "human" ? (tag.unsure ? "dot unsure" : "dot done")
      : hasAi ? `dot ${s}` : r.outcome !== "unknown" && !S.blind ? "dot old" : "dot";
    const what = tag ? `${outcomeLabel(tag.outcome, actorOf(tag.outcome, r.winner))}${tag.player != null ? ` #${tag.player}` : ""}` : "";
    const aiTag = s === "ai" || s === "verify" ? el("span", { class: `ai-tag${s === "verify" ? " low" : ""}` }, "AI") : "";
    return el("li", { "data-i": i, class: `${i === S.idx ? "cur" : ""}${gap ? " gap" : ""}`, title: gap ? t("gap") : "", onclick: () => go(i) },
      el("span", { class: "muted" }, `${r.set}.${r.rally}`),
      el("span", { class: `w-${r.winner}` }, `${r.score_us_after}–${r.score_them_after}`),
      el("span", { class: "small" }, aiTag, what), el("span", { class: dot }));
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
  const told = S.state.lineups[String(r.set)] || S.sheet.lineups[String(r.set)];
  const ai = told ? null : S.ai.lineups[String(r.set)];
  const old = told || ai;
  const first = S.rows.find((x) => x.set === r.set && x.rally === 1);
  const at = round(now() ?? 0);
  const doubted = new Set(ai?.confidence === "low" ? ai.doubts.map((x) => x.field) : []);
  const mark = (input, field) => { if (doubted.has(field)) input.classList.add("doubt"); return input; };
  const zoneCell = (z) => el("label", {}, `${t("zone")} ${z}`, mark(shirtInput(`z${z}`, old?.zones[z - 1]), "zones"));
  dialog(`${t("lineupTitle")} ${r.set}`, [
    ...(ai ? [el("div", { class: `ai-box${ai.confidence === "high" ? "" : " low"}` },
      el("span", { class: `ai-tag${ai.confidence === "high" ? "" : " low"}` }, "AI"),
      ai.confidence === "high" ? t("aiLineupHigh") : doubtsText(ai.doubts))] : []),
    el("div", { class: "zones" }, ...[4, 3, 2, 5, 6, 1].map(zoneCell)),
    el("div", { class: "row" }, `${t("setter")}:`, mark(shirtInput("setter", old?.setter), "setter")),
    el("div", { class: "row" }, `${t("libero")}:`, shirtInput("libero", old?.libero, false),
      t("liberoFor"), shirtInput("libero_for", old?.libero_for, false)),
    el("div", { class: "row" }, `${t("firstServe")}:`,
      el("select", { name: "first_server" }, ...["us", "them"].map((s) => el("option", {
        value: s, selected: (old?.first_server || (first?.serving !== "unknown" ? first?.serving : "us")) === s,
      }, t(s))))),
    el("div", { class: "row muted small" }, `${t("atTime")}: ${fmt(old?.time ?? at)} (${r.video_id})`),
  ], async (f) => {
    const zones = [1, 2, 3, 4, 5, 6].map((z) => num(f.get(`z${z}`)));
    const ev = {
      type: "lineup", set: r.set, zones, setter: num(f.get("setter")),
      libero: num(f.get("libero")), libero_for: num(f.get("libero_for")),
      first_server: f.get("first_server"), video_id: r.video_id, time: old?.time ?? at,
    };
    if (ev.libero == null) ev.libero_for = null;
    if (await sendEvent(ev)) { S.state.lineups[String(r.set)] = ev; loadDraft(); renderAll(); }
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

/* ---------------- publish ---------------- */
async function publishNow() {
  const btn = $("#publishBtn");
  if (btn.disabled || !confirm(t("publishConfirm"))) return;
  btn.disabled = true;
  await queue;  // publish only after every queued save has reached the log
  try {
    await api(`/api/match/${S.match.match_id}/publish`, { by: S.by });
  } catch (e) {
    btn.disabled = false;
    return showPublish({ state: "failed", error: e.message, kind: e.status === 409 ? "busy" : null });
  }
  pollPublish();
}
async function pollPublish() {
  let st;
  try { st = await api(`/api/match/${S.match.match_id}/publish`); } catch (e) { st = { state: "failed", error: e.message }; }
  showPublish(st);
  if (st.state === "running") setTimeout(pollPublish, 2000);
  else $("#publishBtn").disabled = false;
}
function showPublish(st) {
  const box = $("#publishState");
  box.hidden = st.state === "idle";
  box.className = `publish-state small${st.state === "failed" ? " err" : ""}`;
  box.title = st.state === "running" ? st.step || "" : "";
  if (st.state === "running") return box.replaceChildren(t("publishRunning"));
  if (st.state === "failed") {
    // What the person can act on, in plain words; anything else goes to whoever runs the tagger.
    if (st.kind === "busy") return box.replaceChildren(t("publishBusy"));
    if (st.kind === "empty") return box.replaceChildren(t("publishEmpty"));
    if (st.kind === "tags") return box.replaceChildren(t("publishFix", { e: st.error }));
    return box.replaceChildren(t("publishFailed", { who: S.config.contact || t("publishWho") }),
      el("details", {}, el("summary", {}, t("publishDetails")), el("p", {}, st.error)));
  }
  if (st.state === "done") {
    const link = st.pr_url ? el("a", { href: st.pr_url, target: "_blank", rel: "noopener noreferrer" }, t("publishPr")) : null;
    const skipped = st.report?.skipped?.length ? ` ${t("publishSkipped")} ${st.report.skipped.join("; ")}` : "";
    box.replaceChildren(st.changed === false ? t("publishNoChange") : t("publishDone"), " ", link ?? "", skipped);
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
    case " ": e.preventDefault(); togglePlay(); break;
    case "r": case "R": playRally(); break;
    case "a": case "A": alignHere(); break;
    case "y": case "Y": setStartHere(); break;
    case "PageUp": e.preventDefault(); nudge(-30); break;
    case "PageDown": e.preventDefault(); nudge(30); break;
    case "ArrowLeft": e.preventDefault(); nudge(e.shiftKey ? -0.5 : -2); break;
    case "ArrowRight": e.preventDefault(); nudge(e.shiftKey ? 0.5 : 2); break;
    case "ArrowUp": e.preventDefault(); go(S.idx - 1); break;
    case "ArrowDown": e.preventDefault(); go(S.idx + 1); break;
    case "n": case "N": nextNeedingYou(); break;
    case "s": case "S": markServe(d, now()); renderRally(); break;
    case "e": case "E": markEnd(d, now()); renderRally(); break;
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

/* ---------------- who is tagging ---------------- */
function askInitials() {
  const v = (prompt(t("askInitials"), S.by || "") || "").trim();
  if (/^[\p{L}\p{N}._-]{1,16}$/u.test(v)) { S.by = v; localStorage.setItem("tagger.by", v); }
}
function renderInitials() {
  const b = $("#byBtn");
  const user = S.config.user;  // signed in through Cloudflare: the server sets the author
  b.hidden = !S.by;
  b.disabled = !!user;
  b.textContent = user ? user.split("@")[0] : `✎ ${S.by}`;
  b.title = user || t("initialsTitle");
}

/* ---------------- boot ---------------- */
async function boot() {
  $("#langBtn").onclick = () => { lang = lang === "en" ? "ru" : "en"; localStorage.setItem("tagger.lang", lang); applyLang(); };
  $("#helpBtn").onclick = () => $("#help").showModal();
  const link = new URLSearchParams(location.search).get("blind");
  setBlind(link == null ? localStorage.getItem("tagger.blind") === "1" : link === "1");
  $("#blindBtn").onclick = (e) => {
    e.currentTarget.blur();
    setBlind(!S.blind);
    if (S.match) { loadDraft(); renderAll(); }
  };
  applyLang();
  S.config = await api("/api/config");
  if (S.config.tutorial) Object.assign($("#tutorialLink"), { href: S.config.tutorial, hidden: false });
  const id = new URLSearchParams(location.search).get("m");
  if (!id) return showPicker();
  S.match = await api(`/api/match/${id}`);
  if (S.config.user) S.by = S.config.user;
  renderInitials();
  S.state = S.match.state;
  setBlind(S.blind);  // now that the match and its AI tags are loaded
  S.sheet = S.match.sheet || { lineups: {}, subs: {} };
  S.rows = S.match.rows.map((r) => ({ ...r, set: Number(r.set), rally: Number(r.rally) }));
  S.players = { file: filePlayer($("#video")), youtube: youtubePlayer($("#ytWrap")) };
  $("#source").onchange = (e) => { localStorage.setItem("tagger.source", e.target.value); e.target.blur(); playRally(); };
  $("#ytShield").onclick = togglePlay;
  $("#alignBtn").onclick = (e) => { e.currentTarget.blur(); alignHere(); };
  $("#alignBtn").title = t("alignHow", { set: "…", rally: "…" });
  $("#byBtn").onclick = () => { askInitials(); renderInitials(); };
  $("#app").hidden = false;
  $("#compileBtn").hidden = false;
  $("#compileBtn").onclick = compileNow;
  if (S.config.publish) {
    $("#publishBtn").hidden = false;
    $("#publishBtn").onclick = (e) => { e.currentTarget.blur(); publishNow(); };
    pollPublish();  // show the last result, or follow a job already running
  }
  $("#matchTitle").textContent = `${S.match.date} · ${S.match.opponent} · ${S.match.sets.map((s) => s.join("–")).join(", ")}`;
  document.addEventListener("keydown", onKey);
  // Unsent saves live only in this page's queue: warn before leaving while any are pending.
  window.addEventListener("beforeunload", (e) => { if (pending > 0) { e.preventDefault(); e.returnValue = ""; } });
  document.querySelectorAll("[data-act]").forEach((b) => b.addEventListener("click", () => (b.blur(), {
    replay: playRally, back: () => nudge(-2), fwd: () => nudge(2),
    play: togglePlay,
    slower: () => setRate(-1), faster: () => setRate(1),
    prev: () => go(S.idx - 1), next: () => go(S.idx + 1),
    markServe: () => { markServe(S.draft, now()); renderRally(); },
    markEnd: () => { markEnd(S.draft, now()); renderRally(); },
    save: () => saveRally(true), clear: clearRally,
    lineup: lineupDialog, sub: subDialog, timeout: timeoutDialog,
  })[b.dataset.act]?.()));
  $("#unsure").onchange = (e) => { S.draft.unsure = e.target.checked; };
  setInterval(tick, 100);
  // Seek bar: the YouTube frame takes no clicks (keys stay with the page), so this is how to scrub.
  const bar = $("#seek");
  bar.addEventListener("input", () => { S.seeking = true; $("#clock").textContent = fmt(Number(bar.value)); });
  bar.addEventListener("change", () => {
    S.seeking = false; bar.blur();
    if (S.stopAt != null && Number(bar.value) >= S.stopAt) S.stopAt = null;
    S.player?.seek(Number(bar.value));
  });
  // ?m=<id>&r=<set>.<rally> opens that rally (a link to send a teammate); else the first one that needs you.
  const [ls, lr] = (new URLSearchParams(location.search).get("r") || "").split(".").map(Number);
  const linked = S.rows.findIndex((r) => r.set === ls && r.rally === lr);
  const firstOpen = S.rows.findIndex(needsYou);
  S.idx = linked >= 0 ? linked : firstOpen >= 0 ? firstOpen : 0;
  loadDraft();
  renderAll();
  playRally();
}
boot().catch((e) => { document.body.append(el("pre", { class: "warn" }, String(e))); });
